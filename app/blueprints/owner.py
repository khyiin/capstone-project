"""Property Owner blueprint.

The owner dashboard covers the whole portfolio and its operations: listings and
rooms, reservation decisions (which create the tenancy), tenants, billing and
payment records, staff accounts with granular permissions and account
settings.

Every query is scoped to the signed-in owner's own properties/records; nothing
is trusted from the client.
"""
from __future__ import annotations

import calendar
import os
from datetime import date, datetime, timedelta
from uuid import uuid4

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename

from .. import constants as C
from ..extensions import db
from ..forms import (
    AnnouncementForm,
    BillingForm,
    BudgetForm,
    ExpenseForm,
    ExtensionDecisionForm,
    PasswordChangeForm,
    ProfileForm,
    PropertyForm,
    RoomForm,
    StaffAccountForm,
    ViewingDecisionForm,
)
from ..models import (
    ActivityLog,
    Amenity,
    Announcement,
    AnnouncementRecipient,
    Expense,
    Message,
    Notification,
    OperatingBudget,
    Payment,
    Property,
    PropertyAmenity,
    PropertyStaff,
    RentalAgreement,
    Reservation,
    ReservationReview,
    Room,
    RoomOccupant,
    RoomPhoto,
    StaffPermission,
    Task,
    TenancyExtension,
    User,
    ViewingAppointment,
)
from ..security import owner_required
from ..services import analytics
from ..services.audit import notify, notify_many, record_activity
from ..services.automation import broadcast_listing, broadcast_room_available
from ..services.pagination import paginate
from ..services.reminders import run_payment_jobs
from ..services.viewings import send_due_viewing_reminders

owner_bp = Blueprint("owner", __name__, url_prefix="/owner")

PAGE_SIZE = 12


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _add_months(start: date, months: int | None) -> date | None:
    """Add whole months to a date, clamping the day to the month's length."""
    if not months:
        return None
    month_index = start.month - 1 + int(months)
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _properties() -> list[Property]:
    return Property.query.filter_by(owner_id=current_user.id).order_by(Property.created_at.desc()).all()


def _property_ids() -> list[int]:
    rows = db.session.query(Property.id).filter_by(owner_id=current_user.id).all()
    return [r[0] for r in rows]


def _owned_property(property_id: int) -> Property:
    prop = db.session.get(Property, property_id)
    if prop is None or prop.owner_id != current_user.id:
        abort(404)
    return prop


def _staff_members() -> list[User]:
    return (
        User.query.filter_by(owner_id=current_user.id, role=C.ROLE_STAFF)
        .order_by(User.first_name)
        .all()
    )


def _owned_staff(staff_id: int) -> User:
    staff = db.session.get(User, staff_id)
    if staff is None or staff.role != C.ROLE_STAFF or staff.owner_id != current_user.id:
        abort(404)
    return staff


def _tenant_ids() -> list[int]:
    rows = (
        db.session.query(RentalAgreement.tenant_id)
        .filter(RentalAgreement.property_id.in_(_property_ids() or [0]))
        .distinct()
        .all()
    )
    return [r[0] for r in rows]


def _property_tenants(prop: Property):
    """Everyone who physically occupies a room in ``prop`` (actual tenants).

    Reserved-but-not-yet-moved-in occupants are intentionally excluded here;
    they are surfaced as upcoming tenants from the reservation/agreement lists.
    """
    return [
        o.tenant
        for o in RoomOccupant.query.join(Room).filter(
            Room.property_id == prop.id,
            RoomOccupant.status == C.OCCUPANT_ACTIVE,
        ).all()
    ]


def _month_start() -> date:
    today = date.today()
    return today.replace(day=1)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@owner_bp.route("/")
@owner_required
def dashboard():
    props = _properties()
    prop_ids = [p.id for p in props]
    rooms = Room.query.filter(Room.property_id.in_(prop_ids or [0])).all()
    reservations = (
        Reservation.query.filter(Reservation.property_id.in_(prop_ids or [0]))
        .order_by(Reservation.created_at.desc())
        .all()
    )
    payments = (
        Payment.query.filter(Payment.property_id.in_(prop_ids or [0])).all()
    )
    agreements = (
        RentalAgreement.query.filter(RentalAgreement.property_id.in_(prop_ids or [0])).all()
    )
    viewings = (
        ViewingAppointment.query.filter(ViewingAppointment.property_id.in_(prop_ids or [0]))
        .order_by(ViewingAppointment.created_at.desc())
        .all()
    )

    outstanding = sum(p.balance for p in payments if not p.is_settled)
    month = _month_start()
    collected_month = sum(
        float(p.amount_paid) for p in payments
        if p.due_date and p.due_date >= month
    )
    forwarded_pending = (
        db.session.query(ReservationReview.reservation_id)
        .join(Reservation, Reservation.id == ReservationReview.reservation_id)
        .filter(Reservation.property_id.in_(prop_ids or [0]), Reservation.status == C.RESERVATION_PENDING)
        .distinct()
        .count()
    )

    active_agreements = [a for a in agreements if a.status == C.AGREEMENT_ACTIVE]
    upcoming_agreements = [a for a in agreements if a.status == C.AGREEMENT_UPCOMING]
    completed_agreements = [a for a in agreements if a.status in (C.AGREEMENT_COMPLETED, C.AGREEMENT_ENDED)]
    today = date.today()
    upcoming_viewings = [v for v in viewings if v.is_approved and v.effective_date and v.effective_date >= today]

    stats = {
        "listings": len(props),
        "rooms": len(rooms),
        "available_rooms": sum(1 for r in rooms if r.is_reservable),
        "occupied_rooms": sum(1 for r in rooms if r.status == C.ROOM_STATUS_OCCUPIED),
        "pending_reservations": sum(1 for r in reservations if r.status == C.RESERVATION_PENDING),
        "forwarded_pending": forwarded_pending,
        "upcoming_tenants": len(upcoming_agreements),
        "active_tenants": len({a.tenant_id for a in active_agreements}),
        "completed_tenancies": len(completed_agreements),
        "actual_occupants": sum(r.occupied_slots for r in rooms),
        "reserved_slots": sum(r.reserved_slots for r in rooms),
        "available_slots": sum(r.open_slots for r in rooms),
        "pending_viewings": sum(1 for v in viewings if v.status == C.VIEWING_PENDING),
        "upcoming_viewings": len(upcoming_viewings),
        "outstanding": outstanding,
        "collected_month": collected_month,
        "staff": len(_staff_members()),
        "unread_messages": Message.query.filter_by(recipient_id=current_user.id, is_read=False).count(),
    }

    return render_template(
        "owner/dashboard.html",
        stats=stats,
        reservations=reservations[:5],
        payments=payments[:5],
        rooms=rooms[:6],
        viewings=viewings[:5],
    )


# ---------------------------------------------------------------------------
# Properties
# ---------------------------------------------------------------------------
@owner_bp.route("/properties")
@owner_required
def properties():
    availability = (request.args.get("availability") or "").strip()
    items = _properties()
    sections = []
    for prop in items:
        rooms = list(prop.rooms)
        if availability == "available":
            rooms = [room for room in rooms if room.is_reservable]
        elif availability == "occupied":
            rooms = [room for room in rooms if room.availability_label == "Occupied"]
        if availability and not rooms:
            continue
        sections.append({"property": prop, "rooms": rooms})
    return render_template(
        "owner/properties.html",
        sections=sections,
        availability=availability,
    )


def _save_property_form(form: PropertyForm, prop: Property) -> None:
    prop.name = form.name.data.strip()
    prop.accommodation_type = form.accommodation_type.data
    prop.description = (form.description.data or "").strip() or None
    prop.address_line = (form.address_line.data or "").strip() or None
    prop.barangay = form.barangay.data
    prop.latitude = _to_float(form.latitude.data)
    prop.longitude = _to_float(form.longitude.data)
    prop.is_active = bool(form.is_active.data)

    selected = set(request.form.keys())
    for flag, _label in C.POLICY_FLAGS:
        setattr(prop, flag, flag in selected)
    for first, second in C.POLICY_EXCLUSIVE_PAIRS:
        if first in selected and second in selected:
            setattr(prop, second, False)


def _owned_room(room_id: int) -> Room:
    room = db.session.get(Room, room_id)
    if room is None or room.property_id not in _property_ids():
        abort(404)
    return room


def _save_room_form(form: RoomForm, room: Room, is_new: bool = False) -> None:
    room.room_number = form.room_number.data.strip()
    room.floor = (form.floor.data or "").strip() or None
    room.capacity = form.capacity.data
    room.monthly_price = form.monthly_price.data
    room.status = C.ROOM_STATUS_AVAILABLE if is_new else form.status.data
    room.description = (form.description.data or "").strip() or None


def _save_room_photos(room: Room) -> None:
    """Save newly uploaded room-specific photos (max 6 per room).

    Photos are stored in ``room_photos`` and belong exclusively to this room.
    They are never shared with other rooms in the same property.
    """
    # Remove photos the owner ticked for deletion
    remove_ids = set(request.form.getlist("remove_room_photo", type=int))
    for photo in list(room.photos):
        if photo.id in remove_ids:
            db.session.delete(photo)
    db.session.flush()

    # Count how many this room already owns (after removals)
    existing_count = sum(1 for p in room.photos if p.id not in remove_ids)
    remaining_slots = max(0, 6 - existing_count)

    new_photos_saved = 0
    for storage in request.files.getlist("room_photos")[:remaining_slots]:
        if not storage or not (storage.filename or "").strip():
            continue
        url = _store_upload(storage)
        if not url:
            continue
        is_primary = (existing_count == 0 and new_photos_saved == 0)
        db.session.add(RoomPhoto(
            room_id=room.id,
            url=url,
            is_primary=is_primary,
            sort_order=existing_count + new_photos_saved,
        ))
        new_photos_saved += 1


def _store_upload(storage) -> str | None:
    """Save an uploaded image to the uploads folder and return its public URL."""
    filename = secure_filename(storage.filename or "")
    if not filename or "." not in filename:
        return None
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in current_app.config["ALLOWED_IMAGE_EXTENSIONS"]:
        return None
    unique = f"{uuid4().hex}.{ext}"
    folder = current_app.config["UPLOAD_FOLDER"]
    os.makedirs(folder, exist_ok=True)
    storage.save(os.path.join(folder, unique))
    return f"/static/uploads/{unique}"


def _save_amenities(prop: Property) -> None:
    amenity_ids = request.form.getlist("amenities", type=int)
    for link in list(prop.amenity_links):
        db.session.delete(link)
    db.session.flush()
    for amenity_id in dict.fromkeys(amenity_ids):
        db.session.add(PropertyAmenity(property_id=prop.id, amenity_id=amenity_id))


@owner_bp.route("/properties/new", methods=["GET", "POST"])
@owner_required
def property_form():
    prop = Property(owner_id=current_user.id, city=C.MUNICIPALITY, province=C.PROVINCE,
                    postal_code=C.POSTAL_CODE, is_sample=False)
    form = PropertyForm()
    if form.validate_on_submit():
        _save_property_form(form, prop)
        db.session.add(prop)
        db.session.flush()
        _save_amenities(prop)
        record_activity("create_property", entity_type="property", entity_id=prop.id,
                        description=f"Created property {prop.name}.", commit=False)
        db.session.commit()
        if prop.is_active:
            broadcast_listing(prop)
        flash("Property created. Add its rooms to start receiving reservations.", "success")
        return redirect(url_for("owner.property_detail", property_id=prop.id))

    amenities = Amenity.query.order_by(Amenity.category, Amenity.name).all()
    grouped: dict[str, list] = {}
    for amenity in amenities:
        grouped.setdefault(amenity.category or "Other", []).append(amenity)

    return render_template(
        "owner/property_form.html",
        form=form,
        prop=None,
        grouped_amenities=grouped,
        selected_amenities=set(),
    )


@owner_bp.route("/properties/<int:property_id>/edit", methods=["GET", "POST"])
@owner_required
def property_edit(property_id):
    prop = _owned_property(property_id)
    form = PropertyForm(obj=prop)

    if form.validate_on_submit():
        was_active = prop.is_active
        _save_property_form(form, prop)
        _save_amenities(prop)
        record_activity("update_property", entity_type="property", entity_id=prop.id,
                        description=f"Updated property details for {prop.name}.", commit=False)
        db.session.commit()
        if prop.is_active:
            if not was_active:
                broadcast_listing(prop)
                for room in prop.rooms:
                    if room.is_reservable:
                        broadcast_room_available(prop, room)
        flash("Property details updated.", "success")
        return redirect(url_for("owner.property_detail", property_id=prop.id))

    amenities = Amenity.query.order_by(Amenity.category, Amenity.name).all()
    grouped: dict[str, list] = {}
    for amenity in amenities:
        grouped.setdefault(amenity.category or "Other", []).append(amenity)

    return render_template(
        "owner/property_form.html",
        form=form,
        prop=prop,
        grouped_amenities=grouped,
        selected_amenities={a.id for a in prop.amenities},
    )


@owner_bp.route("/properties/<int:property_id>")
@owner_required
def property_detail(property_id):
    prop = _owned_property(property_id)
    reservations = (
        Reservation.query.filter_by(property_id=prop.id)
        .order_by(Reservation.created_at.desc())
        .limit(6)
        .all()
    )
    return render_template(
        "owner/property_detail.html",
        prop=prop,
        rooms=sorted(prop.rooms, key=lambda room: room.room_number.lower()),
        reservations=reservations,
        tenants=_property_tenants(prop),
        maps_enabled=bool(current_app.config.get("GOOGLE_MAPS_API_KEY")),
    )


@owner_bp.route("/properties/<int:property_id>/rooms/new", methods=["GET", "POST"])
@owner_required
def room_form(property_id):
    prop = _owned_property(property_id)
    form = RoomForm()
    if form.validate_on_submit():
        room = Room(property_id=prop.id)
        _save_room_form(form, room, is_new=True)
        db.session.add(room)
        try:
            db.session.flush()
            _save_room_photos(room)
            record_activity("create_room", entity_type="room", entity_id=room.id,
                            description=f"Added Room {room.room_number} to {prop.name}.", commit=False)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.room_number.errors.append("That room number is already used in this property.")
        else:
            if prop.is_active and room.is_reservable:
                broadcast_room_available(prop, room)
            flash(f"Room {room.room_number} was added to {prop.name}.", "success")
            return redirect(url_for("owner.property_detail", property_id=prop.id))

    return render_template("owner/room_form.html", prop=prop, room=None, form=form)


@owner_bp.route("/rooms/<int:room_id>/edit", methods=["GET", "POST"])
@owner_required
def room_edit(room_id):
    room = _owned_room(room_id)
    prop = room.listing
    form = RoomForm(obj=room)
    if form.validate_on_submit():
        _save_room_form(form, room)
        _save_room_photos(room)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            form.room_number.errors.append("That room number is already used in this property.")
        else:
            if prop.is_active and room.is_reservable:
                broadcast_room_available(prop, room)
            flash(f"Room {room.room_number} was updated.", "success")
            return redirect(url_for("owner.property_detail", property_id=prop.id))
    return render_template("owner/room_form.html", prop=prop, room=room, form=form)


@owner_bp.route("/rooms/<int:room_id>/delete", methods=["POST"])
@owner_required
def room_delete(room_id):
    room = _owned_room(room_id)
    prop = room.listing
    has_history = (
        Reservation.query.filter(
            (Reservation.room_id == room.id) | (Reservation.assigned_room_id == room.id)
        ).first()
        or RentalAgreement.query.filter_by(room_id=room.id).first()
    )
    if has_history:
        room.status = C.ROOM_STATUS_UNAVAILABLE
        flash(f"Room {room.room_number} has reservation history, so it was marked unavailable instead of deleted.", "warning")
    else:
        db.session.delete(room)
        flash(f"Room {room.room_number} was deleted from {prop.name}.", "info")
    db.session.commit()
    return redirect(url_for("owner.property_detail", property_id=prop.id))


@owner_bp.route("/properties/<int:property_id>/delete", methods=["POST"])
@owner_required
def property_delete(property_id):
    prop = _owned_property(property_id)
    name = prop.name
    db.session.delete(prop)
    record_activity("delete_property", entity_type="property", entity_id=property_id,
                    description=f"Deleted listing {name}.", commit=False)
    db.session.commit()
    flash(f"Listing '{name}' was deleted.", "info")
    return redirect(url_for("owner.properties"))


@owner_bp.route("/rooms")
@owner_required
def rooms():
    return redirect(url_for("owner.properties"))


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
@owner_bp.route("/reservations")
@owner_required
def reservations():
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = Reservation.query.filter(Reservation.property_id.in_(prop_ids or [0]))
    if status in C.RESERVATION_STATUSES:
        query = query.filter(Reservation.status == status)
    if property_id:
        _owned_property(property_id)
        query = query.filter(Reservation.property_id == property_id)
    items = query.order_by(Reservation.created_at.desc()).all()

    page = paginate(items, _to_int(request.args.get("page")) or 1, PAGE_SIZE)
    counts = {
        s: Reservation.query.filter(
            Reservation.property_id.in_(prop_ids or [0]), Reservation.status == s
        ).count()
        for s in C.RESERVATION_STATUSES
    }
    return render_template(
        "owner/reservations.html",
        reservations=page.items,
        page=page,
        status=status,
        property_id=property_id,
        properties=_properties(),
        counts=counts,
    )


def _reservation_or_404(reservation_id: int) -> Reservation:
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.property_id not in _property_ids():
        abort(404)
    return reservation


@owner_bp.route("/reservations/<int:reservation_id>")
@owner_required
def reservation_detail(reservation_id):
    reservation = _reservation_or_404(reservation_id)
    room = reservation.room
    thread = (
        Message.query.filter_by(reservation_id=reservation.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    changed = False
    for message in thread:
        if message.recipient_id == current_user.id and not message.is_read:
            message.is_read = True
            message.read_at = datetime.utcnow()
            changed = True
    if changed:
        db.session.commit()
    return render_template(
        "owner/reservation_detail.html",
        reservation=reservation,
        room_available=bool(
            room and room.is_reservable and max(1, int(reservation.occupants or 1)) <= room.open_slots
        ),
        reviews=reservation.reviews,
        thread=thread,
    )


@owner_bp.route("/reservations/<int:reservation_id>/message", methods=["POST"])
@owner_required
def reservation_message(reservation_id):
    """Reply to the seeker (or staff) on a reservation thread."""
    reservation = _reservation_or_404(reservation_id)
    body = (request.form.get("body") or "").strip()
    if len(body) < 2:
        flash("Write a message before sending.", "error")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    recipient_id = _to_int(request.form.get("recipient_id")) or reservation.tenant_id
    recipient = db.session.get(User, recipient_id)
    # The seeker is always allowed; a staff member must belong to this owner.
    allowed = recipient is not None and (
        recipient.id == reservation.tenant_id
        or (recipient.role == C.ROLE_STAFF and recipient.owner_id == current_user.id)
    )
    if not allowed:
        flash("You can only reply to the seeker or one of your staff.", "error")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    db.session.add(Message(
        sender_id=current_user.id, recipient_id=recipient.id,
        reservation_id=reservation.id, property_id=reservation.property_id,
        subject=f"Reservation {reservation.reference_code}",
        category=C.MESSAGE_STATUS, body=body,
    ))
    if recipient.id == reservation.tenant_id:
        link = url_for("seeker.reservation_detail", reservation_id=reservation.id)
    else:
        link = url_for("staff.reservation_detail", reservation_id=reservation.id)
    notify(recipient.id, f"Message from {current_user.short_name}",
           message=body[:140], category="message", link=link, commit=False)
    record_activity("reply_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=f"Replied on {reservation.reference_code}.", commit=False)
    db.session.commit()
    flash("Message sent.", "success")
    return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))


@owner_bp.route("/reservations/<int:reservation_id>/decide", methods=["POST"])
@owner_required
def reservation_decide(reservation_id):
    reservation = _reservation_or_404(reservation_id)
    action = (request.form.get("action") or "").strip()
    note = (request.form.get("note") or "").strip() or None

    if reservation.status != C.RESERVATION_PENDING:
        flash("This reservation has already been decided.", "warning")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    if action == "reject":
        reservation.status = C.RESERVATION_REJECTED
        reservation.decision_note = note or "Rejected by the property owner."
        reservation.reviewed_by_id = current_user.id
        reservation.reviewed_at = datetime.utcnow()
        notify(reservation.tenant_id, "Reservation declined",
               message=f"Your reservation {reservation.reference_code} was declined.",
               category="reservation", link=url_for("seeker.reservations"), commit=False)
        record_activity("reject_reservation", entity_type="reservation", entity_id=reservation.id,
                        description=f"Declined reservation {reservation.reference_code}.", commit=False)
        db.session.commit()
        flash("Reservation declined. The tenant has been notified.", "info")
        return redirect(url_for("owner.reservations"))

    if action == "approve":
        room_id = reservation.room_id
        room = db.session.get(Room, room_id) if room_id else None
        requested = max(1, int(reservation.occupants or 1))
        if room is None or room.property_id != reservation.property_id:
            flash("Please assign a valid room for this reservation.", "error")
            return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))
        if not room.is_reservable:
            flash("That room is no longer available for new reservations.", "error")
            return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))
        if requested > room.open_slots:
            flash(
                f"Room {room.room_number} has only {room.open_slots} open slot(s) left, "
                f"but this request needs {requested}. Reduce the occupants or pick another room.",
                "error",
            )
            return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

        rent = float(room.monthly_price)
        policies = ", ".join(reservation.listing.policy_summary)
        expected_in = reservation.move_in_date or date.today()
        expected_out = _add_months(expected_in, reservation.stay_duration_months) if reservation.stay_duration_months else None

        # Approval creates an *Upcoming* tenancy: the slot is reserved but the
        # tenant is NOT yet counted as a physical occupant. Occupancy only
        # begins when staff confirm the move-in (see the staff blueprint).
        agreement = RentalAgreement(
            reservation_id=reservation.id,
            tenant_id=reservation.tenant_id,
            property_id=reservation.property_id,
            room_id=room.id,
            monthly_rent=rent,
            security_deposit=0,
            advance_payment=0,
            start_date=expected_in,
            end_date=expected_out,
            status=C.AGREEMENT_UPCOMING,
            signed_at=datetime.utcnow(),
            terms=(f"Monthly rent PHP {rent:,.2f} due on the 5th." + (f" {policies}." if policies else "")),
        )
        db.session.add(agreement)
        db.session.flush()

        db.session.add(RoomOccupant(
            room=room, tenant_id=reservation.tenant_id, agreement_id=agreement.id,
            move_in_date=expected_in, monthly_rent=rent, status=C.OCCUPANT_RESERVED,
        ))
        db.session.flush()

        # Guard against concurrent approvals consuming the same capacity: real
        # committed slots are re-checked after the reserved row is written and
        # the whole approval is rolled back if the room would be overbooked.
        if room.occupied_slots + room.reserved_slots > room.capacity:
            db.session.rollback()
            flash("This room was just filled by another approval, so this request could not be approved.", "error")
            return redirect(url_for("owner.reservation_detail", reservation_id=reservation_id))

        room.sync_status()
        reservation.status = C.RESERVATION_APPROVED
        reservation.assigned_room_id = room.id
        reservation.reviewed_by_id = current_user.id
        reservation.reviewed_at = datetime.utcnow()
        reservation.decision_note = note
        # Agreed move-in deadline (with a short grace period) after which the
        # reservation can be expired and its reserved capacity released.
        reservation.expiry_date = expected_in + timedelta(days=7)

        notify(reservation.tenant_id, "Reservation approved",
               message=(f"Your reservation {reservation.reference_code} is approved. "
                        f"Move-in is expected on {expected_in.strftime('%b %d, %Y')} "
                        "(pending move-in confirmation)."),
               category="reservation", link=url_for("seeker.reservation_detail", reservation_id=reservation.id),
               commit=False)
        _notify_property_staff(
            reservation.property_id,
            "Reservation approved",
            f"{reservation.tenant.short_name}'s approval for {reservation.reference_code} awaits move-in.",
            link=url_for("staff.reservation_detail", reservation_id=reservation.id),
        )
        record_activity("approve_reservation", entity_type="reservation", entity_id=reservation.id,
                        description=f"Approved reservation {reservation.reference_code}; upcoming tenancy reserved.", commit=False)
        db.session.commit()
        flash("Reservation approved. The room slot is reserved and the tenant's tenancy is now Upcoming "
              "until move-in is confirmed.", "success")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    flash("Choose whether to approve or reject the reservation.", "error")
    return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))


@owner_bp.route("/reservations/<int:reservation_id>/expire", methods=["POST"])
@owner_required
def reservation_expire(reservation_id):
    """Expire an approved reservation whose tenant missed the move-in deadline."""
    reservation = _reservation_or_404(reservation_id)
    if reservation.status != C.RESERVATION_APPROVED:
        flash("Only approved reservations awaiting move-in can be expired.", "warning")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    agreement = reservation.current_tenancy
    if agreement is not None and agreement.status == C.AGREEMENT_ACTIVE:
        flash("This reservation has already been checked in; use move-out instead.", "warning")
        return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

    note = (request.form.get("note") or "").strip() or "Move-in deadline missed."
    reservation.status = C.RESERVATION_EXPIRED
    reservation.decision_note = note
    reservation.reviewed_by_id = current_user.id
    reservation.reviewed_at = datetime.utcnow()
    # release_tenancy() frees the reserved slot and recalculates availability.
    reservation.release_tenancy()
    notify(reservation.tenant_id, "Reservation expired",
           message=(f"Reservation {reservation.reference_code} expired because the move-in deadline "
                    f"({reservation.expiry_date.strftime('%b %d, %Y') if reservation.expiry_date else 'the agreed date'}) "
                    "passed. The reserved slot has been released."),
           category="reservation", link=url_for("seeker.reservation_detail", reservation_id=reservation.id),
           commit=False)
    record_activity("expire_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=f"Expired reservation {reservation.reference_code}; released reserved capacity.", commit=False)
    db.session.commit()
    flash("Reservation expired. The reserved capacity has been released.", "info")
    return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))


def _notify_property_staff(property_id: int, title: str, message: str, *, link: str | None = None) -> None:
    """Notify every staff member assigned to a property (no duplicates)."""
    rows = db.session.query(PropertyStaff.staff_id).filter_by(property_id=property_id).all()
    staff_ids = [row[0] for row in rows]
    if staff_ids:
        notify_many(staff_ids, title, message=message, category="reservation", link=link, commit=False)


# ---------------------------------------------------------------------------
# Property viewing appointments
# ---------------------------------------------------------------------------
def _viewing_or_404(viewing_id: int) -> ViewingAppointment:
    viewing = db.session.get(ViewingAppointment, viewing_id)
    if viewing is None or viewing.property_id not in _property_ids():
        abort(404)
    return viewing


@owner_bp.route("/viewings")
@owner_required
def viewings():
    send_due_viewing_reminders()
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = ViewingAppointment.query.filter(ViewingAppointment.property_id.in_(prop_ids or [0]))
    if status in C.VIEWING_STATUSES:
        query = query.filter(ViewingAppointment.status == status)
    if property_id:
        _owned_property(property_id)
        query = query.filter(ViewingAppointment.property_id == property_id)
    items = query.order_by(ViewingAppointment.preferred_date.asc(), ViewingAppointment.preferred_time.asc()).all()

    counts = {
        s: ViewingAppointment.query.filter(
            ViewingAppointment.property_id.in_(prop_ids or [0]), ViewingAppointment.status == s
        ).count()
        for s in C.VIEWING_STATUSES
    }
    return render_template(
        "owner/viewings.html",
        viewings=items,
        status=status,
        property_id=property_id,
        properties=_properties(),
        counts=counts,
        viewing_status_labels=C.VIEWING_STATUS_LABELS,
    )


@owner_bp.route("/viewings/<int:viewing_id>")
@owner_required
def viewing_detail(viewing_id):
    viewing = _viewing_or_404(viewing_id)
    form = ViewingDecisionForm()
    form.assigned_staff_id.choices = [(0, "Unassigned")] + [(s.id, s.short_name) for s in _staff_members()]
    form.assigned_staff_id.data = viewing.assigned_staff_id or 0
    return render_template("owner/viewing_detail.html", viewing=viewing, form=form)


@owner_bp.route("/viewings/<int:viewing_id>/decide", methods=["POST"])
@owner_required
def viewing_decide(viewing_id):
    viewing = _viewing_or_404(viewing_id)
    form = ViewingDecisionForm()
    form.assigned_staff_id.choices = [(0, "Unassigned")] + [(s.id, s.short_name) for s in _staff_members()]
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    action = form.action.data
    note = (form.note.data or "").strip() or None
    personnel_id = form.assigned_staff_id.data or None
    if personnel_id is not None and personnel_id not in [s.id for s in _staff_members()]:
        personnel_id = None
    if personnel_id is not None:
        viewing.assigned_staff_id = personnel_id

    if viewing.status in (C.VIEWING_COMPLETED, C.VIEWING_CANCELLED):
        flash("This viewing appointment is already closed.", "warning")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    if action == "approve":
        clash = ViewingAppointment.conflicts(
            property_id=viewing.property_id,
            on_date=viewing.preferred_date,
            at_time=viewing.preferred_time,
            exclude_id=viewing.id,
            personnel_id=viewing.assigned_staff_id,
        )
        if clash is not None:
            flash("That slot clashes with another viewing appointment for this property or personnel. "
                  "Suggest an alternative instead.", "error")
            return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))
        viewing.status = C.VIEWING_APPROVED
        viewing.scheduled_date = viewing.preferred_date
        viewing.scheduled_time = viewing.preferred_time
        viewing.alternative_date = None
        viewing.alternative_time = None
        viewing.alternative_note = None
        viewing.reviewed_by_id = current_user.id
        viewing.reviewed_at = datetime.utcnow()
        viewing.decision_note = note
        _notify_viewing_tenant(viewing, "Viewing approved",
                               f"Your viewing of {viewing.listing.name} is confirmed for {viewing.schedule_label}.")
        _notify_viewing_staff(viewing, "Viewing approved",
                              f"{viewing.tenant.short_name}'s viewing of {viewing.listing.name} is confirmed for {viewing.schedule_label}.")
        record_activity("approve_viewing", entity_type="viewing", entity_id=viewing.id,
                        description=f"Approved viewing {viewing.reference_code}.", commit=False)
        db.session.commit()
        flash("Viewing approved and the tenant notified.", "success")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    if action == "alternative":
        alt_date = form.alternative_date.data
        alt_time = (form.alternative_time.data or "").strip()
        if not alt_date or not alt_time:
            flash("Provide an alternative date and time.", "error")
            return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))
        clash = ViewingAppointment.conflicts(
            property_id=viewing.property_id,
            on_date=alt_date,
            at_time=alt_time,
            exclude_id=viewing.id,
            personnel_id=viewing.assigned_staff_id,
        )
        if clash is not None:
            flash("That alternative slot also clashes with an existing appointment. Pick another.", "error")
            return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))
        viewing.alternative_date = alt_date
        viewing.alternative_time = alt_time
        viewing.alternative_note = note
        viewing.reviewed_by_id = current_user.id
        viewing.reviewed_at = datetime.utcnow()
        _notify_viewing_tenant(viewing, "Alternative viewing schedule suggested",
                               f"A new schedule for {viewing.listing.name} was suggested: {viewing.alternative_label}. "
                               "Open your viewings to accept or decline.")
        record_activity("suggest_viewing_alternative", entity_type="viewing", entity_id=viewing.id,
                        description=f"Suggested an alternative for viewing {viewing.reference_code}.", commit=False)
        db.session.commit()
        flash("Alternative schedule sent to the tenant for confirmation.", "success")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    if action == "complete":
        if viewing.status != C.VIEWING_APPROVED:
            flash("Only approved appointments can be marked completed.", "warning")
            return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))
        viewing.status = C.VIEWING_COMPLETED
        viewing.reviewed_by_id = current_user.id
        viewing.reviewed_at = datetime.utcnow()
        viewing.decision_note = note
        _notify_viewing_tenant(viewing, "Viewing completed",
                               f"Your viewing of {viewing.listing.name} was marked completed. You may now reserve if you wish.")
        record_activity("complete_viewing", entity_type="viewing", entity_id=viewing.id,
                        description=f"Marked viewing {viewing.reference_code} completed.", commit=False)
        db.session.commit()
        flash("Viewing marked as completed.", "success")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    if action == "cancel":
        viewing.status = C.VIEWING_CANCELLED
        viewing.reviewed_by_id = current_user.id
        viewing.reviewed_at = datetime.utcnow()
        viewing.decision_note = note or "Cancelled by the property team."
        _notify_viewing_tenant(viewing, "Viewing cancelled",
                               f"Your viewing of {viewing.listing.name} was cancelled.")
        record_activity("cancel_viewing", entity_type="viewing", entity_id=viewing.id,
                        description=f"Cancelled viewing {viewing.reference_code}.", commit=False)
        db.session.commit()
        flash("Viewing appointment cancelled.", "info")
        return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))

    flash("Choose a valid viewing decision.", "error")
    return redirect(url_for("owner.viewing_detail", viewing_id=viewing.id))


def _notify_viewing_tenant(viewing: ViewingAppointment, title: str, message: str) -> None:
    notify(viewing.tenant_id, title, message=message, category="viewing",
           link=url_for("seeker.viewing_detail", viewing_id=viewing.id), commit=False)


def _notify_viewing_staff(viewing: ViewingAppointment, title: str, message: str) -> None:
    rows = db.session.query(PropertyStaff.staff_id).filter_by(property_id=viewing.property_id).all()
    staff_ids = [row[0] for row in rows]
    if staff_ids:
        notify_many(staff_ids, title, message=message, category="viewing",
                    link=url_for("staff.viewing_detail", viewing_id=viewing.id), commit=False)


@owner_bp.route("/viewings/calendar")
@owner_required
def viewing_calendar():
    prop_ids = _property_ids()
    today = date.today()
    year = _to_int(request.args.get("year")) or today.year
    month = _to_int(request.args.get("month")) or today.month
    if month < 1:
        month, year = 12, year - 1
    elif month > 12:
        month, year = 1, year + 1

    items = (
        ViewingAppointment.query.filter(
            ViewingAppointment.property_id.in_(prop_ids or [0]),
            ViewingAppointment.status.in_((C.VIEWING_PENDING, C.VIEWING_APPROVED, C.VIEWING_COMPLETED)),
        ).all()
    )
    events: dict[date, list[dict]] = {}
    for viewing in items:
        day = viewing.effective_date
        if not day or day.month != month or day.year != year:
            continue
        events.setdefault(day, []).append({
            "viewing": viewing,
            "label": f"{viewing.effective_time or ''} {viewing.listing.name}".strip(),
            "tone": viewing.status,
        })

    weeks = []
    for week in calendar.Calendar(firstweekday=6).monthdatescalendar(year, month):
        weeks.append([{"date": day, "in_month": day.month == month, "is_today": day == today,
                       "events": events.get(day, [])} for day in week])

    upcoming = sorted(
        [v for v in items if v.effective_date and v.effective_date >= today],
        key=lambda v: (v.effective_date, v.effective_time or ""),
    )[:12]

    return render_template(
        "owner/viewing_calendar.html",
        weeks=weeks,
        weekdays=["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        month_label=f"{calendar.month_name[month]} {year}",
        prev=(year - 1 if month == 1 else year, 12 if month == 1 else month - 1),
        next=(year + 1 if month == 12 else year, 1 if month == 12 else month + 1),
        today=today,
        upcoming=upcoming,
    )


# ---------------------------------------------------------------------------
# Tenants
# ---------------------------------------------------------------------------
@owner_bp.route("/tenants")
@owner_required
def tenants():
    prop_ids = _property_ids()
    q = (request.args.get("q") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = RentalAgreement.query.filter(RentalAgreement.property_id.in_(prop_ids or [0]))
    if property_id:
        _owned_property(property_id)
        query = query.filter(RentalAgreement.property_id == property_id)
    agreements = query.order_by(RentalAgreement.created_at.desc()).all()
    needle = q.lower()
    sections_by_property = {}
    for agreement in agreements:
        if needle and needle not in (agreement.tenant.full_name or "").lower():
            continue
        section = sections_by_property.setdefault(agreement.property_id, {
            "property": agreement.listing,
            "rows": [],
        })
        section["rows"].append(agreement)
    tenant_sections = list(sections_by_property.values())
    return render_template(
        "owner/tenants.html",
        tenant_sections=tenant_sections,
        properties=_properties(),
        property_id=property_id,
        q=q,
    )


@owner_bp.route("/tenants/<int:tenant_id>")
@owner_required
def tenant_detail(tenant_id):
    if tenant_id not in _tenant_ids():
        abort(404)
    tenant = db.session.get(User, tenant_id)
    agreements = (
        RentalAgreement.query.filter(
            RentalAgreement.tenant_id == tenant_id,
            RentalAgreement.property_id.in_(_property_ids() or [0]),
        ).order_by(RentalAgreement.created_at.desc()).all()
    )
    payments = (
        Payment.query.filter(
            Payment.tenant_id == tenant_id,
            Payment.property_id.in_(_property_ids() or [0]),
        ).order_by(Payment.due_date.desc()).all()
    )
    agreement_ids = [a.id for a in agreements]
    extensions = (
        TenancyExtension.query.filter(TenancyExtension.agreement_id.in_(agreement_ids or [0]))
        .order_by(TenancyExtension.created_at.desc())
        .all()
    )
    pending_extensions = [e for e in extensions if e.is_pending]
    return render_template(
        "owner/tenant_detail.html",
        tenant=tenant,
        agreements=agreements,
        payments=payments,
        outstanding=sum(p.balance for p in payments if not p.is_settled),
        billing_form=BillingForm(),
        extension_form=ExtensionDecisionForm(),
        extensions=extensions,
        pending_extensions=pending_extensions,
    )


@owner_bp.route("/extensions/<int:extension_id>/decide", methods=["POST"])
@owner_required
def extension_decide(extension_id):
    """Approve or reject a tenant's tenancy extension request.

    Approving moves the agreement's expected end date forward; it never changes
    the tenant's occupancy because they are already an active occupant.
    """
    extension = db.session.get(TenancyExtension, extension_id)
    if extension is None:
        abort(404)
    agreement = extension.agreement
    if agreement is None or agreement.property_id not in _property_ids():
        abort(404)
    if not extension.is_pending:
        flash("This extension request has already been decided.", "warning")
        return redirect(url_for("owner.tenant_detail", tenant_id=extension.tenant_id))

    form = ExtensionDecisionForm()
    if not form.validate_on_submit():
        flash("Could not process the extension decision.", "error")
        return redirect(url_for("owner.tenant_detail", tenant_id=extension.tenant_id))

    note = (form.note.data or "").strip() or None
    if form.action.data == "approve":
        extension.status = C.EXTENSION_APPROVED
        extension.decision_note = note
        if agreement.status in (C.AGREEMENT_UPCOMING, C.AGREEMENT_ACTIVE):
            agreement.end_date = extension.requested_end_date
        notify(extension.tenant_id, "Tenancy extension approved",
               message=(f"Your stay at {agreement.listing.name} was extended to "
                        f"{extension.requested_end_date:%b %d, %Y}."),
               category="tenancy", link=url_for("seeker.rental_home"), commit=False)
        flash("Extension approved. The tenancy end date has been updated.", "success")
    else:
        extension.status = C.EXTENSION_REJECTED
        extension.decision_note = note
        notify(extension.tenant_id, "Tenancy extension declined",
               message=f"Your request to extend the stay at {agreement.listing.name} was declined.",
               category="tenancy", link=url_for("seeker.rental_home"), commit=False)
        flash("Extension request declined. The tenant has been notified.", "info")

    extension.decided_by_id = current_user.id
    extension.decided_at = datetime.utcnow()
    record_activity("decide_extension", entity_type="tenancy_extension", entity_id=extension.id,
                    description=f"{extension.status.title()} extension request for {agreement.listing.name}.",
                    commit=False)
    db.session.commit()
    return redirect(url_for("owner.tenant_detail", tenant_id=extension.tenant_id))


# ---------------------------------------------------------------------------
# Payments & billing
# ---------------------------------------------------------------------------
@owner_bp.route("/payments")
@owner_required
def payments():
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0
    q = (request.args.get("q") or "").strip()

    query = Payment.query.filter(Payment.property_id.in_(prop_ids or [0]))
    if property_id:
        _owned_property(property_id)
        query = query.filter(Payment.property_id == property_id)
    items = query.order_by(Payment.due_date.desc()).all()
    if status in C.PAYMENT_STATUSES:
        items = [p for p in items if p.effective_status == status]
    if q:
        needle = q.lower()
        items = [p for p in items if needle in (p.tenant.full_name or "").lower()
                 or needle in (p.period_label or p.billing_period).lower()]

    page = paginate(items, _to_int(request.args.get("page")) or 1, PAGE_SIZE)
    outstanding = [p for p in Payment.query.filter(Payment.property_id.in_(prop_ids or [0])).all() if not p.is_settled]
    return render_template(
        "owner/payments.html",
        payments=page.items,
        page=page,
        status=status,
        property_id=property_id,
        q=q,
        properties=_properties(),
        outstanding_total=sum(p.balance for p in outstanding),
        outstanding_count=len(outstanding),
    )


def _payment_or_404(payment_id: int) -> Payment:
    payment = db.session.get(Payment, payment_id)
    if payment is None or payment.property_id not in _property_ids():
        abort(404)
    return payment


@owner_bp.route("/payments/<int:payment_id>")
@owner_required
def payment_detail(payment_id):
    payment = _payment_or_404(payment_id)
    return render_template("owner/payment_detail.html", payment=payment)


@owner_bp.route("/agreements/<int:agreement_id>/billing", methods=["POST"])
@owner_required
def billing_create(agreement_id):
    agreement = db.session.get(RentalAgreement, agreement_id)
    if agreement is None or agreement.property_id not in _property_ids():
        abort(404)

    form = BillingForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("owner.tenant_detail", tenant_id=agreement.tenant_id))

    period = form.due_date.data.strftime("%Y-%m")
    existing = Payment.query.filter_by(agreement_id=agreement.id, billing_period=period).first()
    if existing:
        flash("A billing record already exists for that period.", "warning")
        return redirect(url_for("owner.tenant_detail", tenant_id=agreement.tenant_id))

    payment = Payment(
        agreement_id=agreement.id,
        tenant_id=agreement.tenant_id,
        property_id=agreement.property_id,
        billing_period=period,
        period_label=(form.period_label.data or "").strip(),
        due_date=form.due_date.data,
        amount_due=form.amount_due.data or 0,
        amount_paid=0,
        status=C.PAYMENT_PENDING,
    )
    db.session.add(payment)
    db.session.flush()
    notify(agreement.tenant_id, "New billing statement",
           message=f"{payment.period_label or period}: PHP {float(payment.amount_due):,.2f} due {payment.due_date:%b %d, %Y}.",
           category="payment", link=url_for("seeker.payments"), commit=False)
    record_activity("create_billing", entity_type="payment", entity_id=payment.id,
                    description=f"Generated billing for {payment.period_label or period}.", commit=False)
    db.session.commit()
    flash("Billing statement generated.", "success")
    return redirect(url_for("owner.tenant_detail", tenant_id=agreement.tenant_id))


# ---------------------------------------------------------------------------
# Staff & permissions
# ---------------------------------------------------------------------------
@owner_bp.route("/staff")
@owner_required
def staff():
    members = _staff_members()
    rows = []
    for member in members:
        rows.append({
            "staff": member,
            "permission": member.permission,
            "assignments": member.property_assignments,
        })
    return render_template("owner/staff.html", rows=rows)


@owner_bp.route("/staff/new", methods=["GET", "POST"])
@owner_required
def staff_form():
    form = StaffAccountForm()
    if form.validate_on_submit():
        if User.query.filter_by(email=form.email.data.lower().strip()).first():
            flash("That email address is already registered.", "error")
            return render_template("owner/staff_form.html", form=form, member=None, properties=_properties(),
                                   assignments=set(), permission=None, capability_flags=CAPABILITY_FLAGS)
        if not form.password.data:
            flash("Set a temporary password for the new staff account.", "error")
            return render_template("owner/staff_form.html", form=form, member=None, properties=_properties(),
                                   assignments=set(), permission=None, capability_flags=CAPABILITY_FLAGS)

        member = User(
            role=C.ROLE_STAFF,
            email=form.email.data.lower().strip(),
            first_name=form.first_name.data.strip(),
            middle_name=(form.middle_name.data or "").strip() or None,
            last_name=form.last_name.data.strip(),
            phone=(form.phone.data or "").strip() or None,
            owner_id=current_user.id,
            status=C.USER_STATUS_ACTIVE,
            is_verified=True,
            city=C.MUNICIPALITY,
            province=C.PROVINCE,
        )
        member.set_password(form.password.data)
        db.session.add(member)
        db.session.flush()

        permission = StaffPermission(staff_id=member.id)
        _apply_permissions(permission)
        db.session.add(permission)
        _apply_assignments(member)

        record_activity("create_staff", entity_type="user", entity_id=member.id,
                        description=f"Created staff account for {member.full_name}.", commit=False)
        db.session.commit()
        flash("Staff account created.", "success")
        return redirect(url_for("owner.staff"))

    return render_template("owner/staff_form.html", form=form, member=None, properties=_properties(),
                           assignments=set(), permission=None, capability_flags=CAPABILITY_FLAGS)


@owner_bp.route("/staff/<int:staff_id>/edit", methods=["GET", "POST"])
@owner_required
def staff_edit(staff_id):
    member = _owned_staff(staff_id)
    form = StaffAccountForm(obj=member)

    if form.validate_on_submit():
        new_email = form.email.data.lower().strip()
        clash = User.query.filter(User.email == new_email, User.id != member.id).first()
        if clash:
            flash("That email address is already registered.", "error")
            return redirect(url_for("owner.staff_edit", staff_id=member.id))

        member.first_name = form.first_name.data.strip()
        member.middle_name = (form.middle_name.data or "").strip() or None
        member.last_name = form.last_name.data.strip()
        member.email = new_email
        member.phone = (form.phone.data or "").strip() or None
        if form.password.data:
            member.set_password(form.password.data)

        permission = member.permission or StaffPermission(staff_id=member.id)
        if permission.id is None:
            db.session.add(permission)
        _apply_permissions(permission)
        _apply_assignments(member)

        record_activity("update_staff", entity_type="user", entity_id=member.id,
                        description=f"Updated staff account {member.full_name}.", commit=False)
        db.session.commit()
        flash("Staff account updated.", "success")
        return redirect(url_for("owner.staff"))

    assignments = {a.property_id for a in member.property_assignments}
    return render_template("owner/staff_form.html", form=form, member=member, properties=_properties(),
                           assignments=assignments, permission=member.permission, capability_flags=CAPABILITY_FLAGS)


def _apply_permissions(permission: StaffPermission) -> None:
    for key, _label in CAPABILITY_FLAGS:
        setattr(permission, key, key in request.form)


def _apply_assignments(member: User) -> None:
    requested = set(request.form.getlist("properties", type=int))
    valid = {p.id for p in _properties()}
    requested &= valid
    existing = {a.property_id: a for a in member.property_assignments}
    for prop_id, link in existing.items():
        if prop_id not in requested:
            db.session.delete(link)
    for prop_id in requested:
        if prop_id not in existing:
            db.session.add(PropertyStaff(property_id=prop_id, staff_id=member.id, assigned_by_id=current_user.id))


CAPABILITY_FLAGS = (
    ("can_view_reservations", "View reservation requests"),
    ("can_approve_reservations", "Approve or reject reservations"),
    ("can_manage_rooms", "Manage rooms and availability"),
    ("can_manage_tenants", "Manage tenant records"),
    ("can_record_payments", "View payment records"),
    ("can_manage_expenses", "Record operating expenses"),
)


@owner_bp.route("/staff/<int:staff_id>/delete", methods=["POST"])
@owner_required
def staff_delete(staff_id):
    member = _owned_staff(staff_id)
    name = member.full_name
    db.session.delete(member)
    record_activity("delete_staff", entity_type="user", entity_id=staff_id,
                    description=f"Removed staff account {name}.", commit=False)
    db.session.commit()
    flash(f"Staff account for {name} was removed.", "info")
    return redirect(url_for("owner.staff"))


# ---------------------------------------------------------------------------
# Messages (owner -> staff instructions, owner <-> seeker)
# ---------------------------------------------------------------------------
def _contactable_recipients() -> list[User]:
    """Staff and current tenants this owner may message."""
    staff = _staff_members()
    tenants = User.query.filter(User.id.in_(_tenant_ids() or [0])).order_by(User.first_name).all()
    return staff + tenants


def _allowed_recipient(recipient_id: int) -> User | None:
    """Return the recipient only if they belong to this owner's world."""
    recipient = db.session.get(User, recipient_id)
    if recipient is None:
        return None
    if recipient.role == C.ROLE_STAFF and recipient.owner_id == current_user.id:
        return recipient
    if recipient.id in _tenant_ids():
        return recipient
    return None


@owner_bp.route("/messages")
@owner_required
def messages():
    received = (
        Message.query.filter_by(recipient_id=current_user.id)
        .order_by(Message.created_at.desc()).limit(100).all()
    )
    sent = (
        Message.query.filter_by(sender_id=current_user.id)
        .order_by(Message.created_at.desc()).limit(100).all()
    )
    return render_template(
        "owner/messages.html",
        received=received,
        sent=sent,
        recipients=_contactable_recipients(),
        categories=C.MESSAGE_CATEGORIES,
        category_labels=C.MESSAGE_CATEGORY_LABELS,
    )


@owner_bp.route("/messages/send", methods=["POST"])
@owner_required
def message_send():
    """Send an instruction/announcement to a staff member or tenant."""
    recipient_id = _to_int(request.form.get("recipient_id"))
    body = (request.form.get("body") or "").strip()
    category = (request.form.get("category") or C.MESSAGE_INSTRUCTION).strip()
    subject = (request.form.get("subject") or "").strip() or None
    recipient = _allowed_recipient(recipient_id) if recipient_id else None
    if recipient is None:
        flash("Choose a valid recipient (a staff member or one of your tenants).", "error")
        return redirect(url_for("owner.messages"))
    if len(body) < 2:
        flash("Write a message before sending.", "error")
        return redirect(url_for("owner.messages"))
    if category not in C.MESSAGE_CATEGORIES:
        category = C.MESSAGE_INSTRUCTION

    db.session.add(Message(
        sender_id=current_user.id, recipient_id=recipient.id,
        subject=subject or "Message from your property owner",
        category=category, body=body,
    ))
    link = url_for("staff.messages") if recipient.role == C.ROLE_STAFF else url_for("seeker.notifications")
    notify(recipient.id, f"Message from {current_user.short_name}",
           message=body[:140], category="message", link=link, commit=False)
    record_activity("send_message", entity_type="user", entity_id=recipient.id,
                    description=f"Messaged {recipient.short_name}.", commit=False)
    db.session.commit()
    flash("Message sent.", "success")
    return redirect(url_for("owner.messages"))


@owner_bp.route("/messages/<int:message_id>/read", methods=["POST"])
@owner_required
def message_read(message_id):
    item = db.session.get(Message, message_id)
    if item is None or item.recipient_id != current_user.id:
        abort(404)
    item.is_read = True
    item.read_at = datetime.utcnow()
    db.session.commit()
    if item.reservation_id:
        return redirect(url_for("owner.reservation_detail", reservation_id=item.reservation_id))
    return redirect(url_for("owner.messages"))


@owner_bp.route("/staff/<int:staff_id>/activity")
@owner_required
def staff_activity(staff_id):
    """Show what an individual staff member has done on the owner's records."""
    member = _owned_staff(staff_id)
    entries = (
        ActivityLog.query.filter_by(user_id=member.id)
        .order_by(ActivityLog.created_at.desc()).limit(200).all()
    )
    return render_template("owner/staff_activity.html", member=member, entries=entries)


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------
@owner_bp.route("/notifications")
@owner_required
def notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(100)
        .all()
    )
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({"is_read": True})
    db.session.commit()
    return render_template(
        "partials/notifications_page.html",
        layout="layouts/owner.html",
        notifications=items,
        back_endpoint="owner.dashboard",
        read_endpoint="owner.notification_read",
    )


@owner_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@owner_required
def notification_read(notification_id):
    item = db.session.get(Notification, notification_id)
    if item is None or item.user_id != current_user.id:
        abort(404)
    item.is_read = True
    db.session.commit()
    return redirect(item.link or url_for("owner.notifications"))


@owner_bp.route("/profile", methods=["GET", "POST"])
@owner_required
def profile():
    form = ProfileForm(obj=current_user)

    if request.method == "POST" and request.form.get("form_name") == "profile" and form.validate_on_submit():
        current_user.first_name = form.first_name.data.strip()
        current_user.middle_name = (form.middle_name.data or "").strip() or None
        current_user.last_name = form.last_name.data.strip()
        current_user.phone = form.phone.data.strip()
        current_user.gender = form.gender.data or None
        current_user.birthdate = form.birthdate.data
        current_user.barangay = form.barangay.data or None
        current_user.address_line = (form.address_line.data or "").strip() or None
        record_activity("update_profile", entity_type="user", entity_id=current_user.id,
                        description="Updated profile details.", commit=False)
        db.session.commit()
        flash("Your profile has been updated.", "success")
        return redirect(url_for("owner.profile"))

    return render_template(
        "owner/profile.html",
        form=form,
        password_form=PasswordChangeForm(),
        password_action=url_for("owner.change_password"),
        staff=_staff_members(),
    )


@owner_bp.route("/profile/password", methods=["POST"])
@owner_required
def change_password():
    form = PasswordChangeForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Your current password is incorrect.", "error")
        else:
            current_user.set_password(form.new_password.data)
            record_activity("change_password", entity_type="user", entity_id=current_user.id,
                            description="Changed account password.", commit=False)
            db.session.commit()
            flash("Your password has been changed.", "success")
    else:
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
    return redirect(url_for("owner.profile"))


# ---------------------------------------------------------------------------
# Landlord management suite: analytics, collections, expenses, announcements
# ---------------------------------------------------------------------------
def _filter_range() -> tuple[date, date]:
    """Optional ``start`` / ``end`` query filters, normalised to a real range."""
    start = analytics._as_date(request.args.get("start"))
    end = analytics._as_date(request.args.get("end"))
    return analytics.resolve_range(start, end)


def _scoped_properties() -> tuple[list[Property], int]:
    """The owner's properties for the active filter, plus the chosen property id."""
    property_id = _to_int(request.args.get("property_id")) or 0
    props = _properties()
    if property_id:
        _owned_property(property_id)
        props = [p for p in props if p.id == property_id]
    return props, property_id


def _prop_choices(props: list[Property] | None = None) -> list[tuple[int, str]]:
    props = props if props is not None else _properties()
    return [(p.id, p.name) for p in props]


def _unique_users(users) -> list[User]:
    seen: set[int] = set()
    out: list[User] = []
    for user in users:
        if user and user.id not in seen:
            seen.add(user.id)
            out.append(user)
    return out


def _tenant_roster() -> list[dict]:
    """Every current tenant (moved-in or reserved) with the room they hold."""
    rows: list[dict] = []
    seen: set[int] = set()
    for prop in _properties():
        occupants = (
            RoomOccupant.query.join(Room)
            .filter(
                Room.property_id == prop.id,
                RoomOccupant.status.in_([C.OCCUPANT_ACTIVE, C.OCCUPANT_RESERVED]),
            )
            .all()
        )
        for occ in occupants:
            if occ.tenant_id in seen:
                continue
            seen.add(occ.tenant_id)
            rows.append({"tenant": occ.tenant, "property": prop, "room": occ.room, "status": occ.status})
    rows.sort(key=lambda r: ((r["tenant"].first_name or ""), (r["tenant"].last_name or "")))
    return rows


# --- Feature 1: occupancy & vacancy analytics ------------------------------
@owner_bp.route("/analytics")
@owner_required
def analytics_dashboard():
    props, property_id = _scoped_properties()
    start, end = _filter_range()
    ids = [p.id for p in props]

    occupancy = analytics.occupancy_snapshot(props)
    income = analytics.collected_income(ids, start, end)
    performance = sorted(
        (analytics.property_performance(p, start, end) for p in props),
        key=lambda r: r["occupancy_rate"],
        reverse=True,
    )
    vacancy = analytics.room_vacancy_analysis(props)
    flagged = [row for row in vacancy if row["flagged"]]
    series = analytics.month_series(ids, months=6, end_period=end.strftime("%Y-%m"))

    return render_template(
        "owner/analytics.html",
        occupancy=occupancy,
        income=income,
        series=series,
        properties=_properties(),
        property_id=property_id,
        start=start,
        end=end,
        performance=performance,
        vacancy=vacancy[:20],
        flagged=flagged,
        best=performance[0] if performance else None,
        worst=performance[-1] if len(performance) > 1 else None,
    )


# --- Feature 5: property performance comparison ----------------------------
@owner_bp.route("/analytics/performance")
@owner_required
def performance():
    props, property_id = _scoped_properties()
    start, end = _filter_range()
    summary = analytics.comparison_summary(props, start, end)
    return render_template(
        "owner/performance.html",
        summary=summary,
        properties=_properties(),
        property_id=property_id,
        start=start,
        end=end,
    )


# --- Feature 2: collections & automated reminders --------------------------
@owner_bp.route("/collections")
@owner_required
def collections():
    props, property_id = _scoped_properties()
    ids = [p.id for p in props]

    period = (request.args.get("period") or analytics.current_period()).strip()
    try:
        analytics.month_bounds(period)
    except ValueError:
        period = analytics.current_period()

    q = Payment.query.filter(Payment.property_id.in_(ids or [0]))
    if property_id:
        q = q.filter(Payment.property_id == property_id)
    payments = q.order_by(Payment.due_date.asc()).all()

    today = date.today()
    horizon = today + timedelta(days=C.PAYMENT_REMINDER_DAYS)
    buckets: dict[str, list[Payment]] = {"upcoming": [], "paid": [], "pending": [], "overdue": []}
    for payment in payments:
        if payment.is_settled:
            buckets["paid"].append(payment)
        elif payment.is_overdue:
            buckets["overdue"].append(payment)
        elif payment.due_date <= horizon:
            buckets["upcoming"].append(payment)
        else:
            buckets["pending"].append(payment)

    return render_template(
        "owner/collections.html",
        buckets=buckets,
        summary=analytics.monthly_collections(ids, period),
        trend=analytics.collections_series(ids, months=6, end_period=period),
        period=period,
        reminder_days=C.PAYMENT_REMINDER_DAYS,
        properties=_properties(),
        property_id=property_id,
    )


@owner_bp.route("/collections/run-reminders", methods=["POST"])
@owner_required
def run_reminders():
    """Manually run the same scheduled reminder job, scoped to this owner."""
    result = run_payment_jobs(property_ids=_property_ids())
    flash(
        f"Reminder job finished — {result['reminders']} due reminder(s) and "
        f"{result['overdue']} overdue alert(s) sent.",
        "success",
    )
    return redirect(url_for("owner.collections"))


# --- Feature 4: expenses & budgets -----------------------------------------
def _owned_expense(expense_id: int) -> Expense:
    expense = db.session.get(Expense, expense_id)
    if expense is None or expense.property_id not in (_property_ids() or [0]):
        abort(404)
    return expense


def _expense_form(form: ExpenseForm) -> ExpenseForm:
    form.property_id.choices = _prop_choices()
    return form


@owner_bp.route("/expenses")
@owner_required
def expenses():
    props, property_id = _scoped_properties()
    ids = [p.id for p in props]
    start, end = _filter_range()
    category = (request.args.get("category") or "").strip()

    q = Expense.query.filter(Expense.property_id.in_(ids or [0]))
    if property_id:
        q = q.filter(Expense.property_id == property_id)
    if category in C.EXPENSE_CATEGORIES:
        q = q.filter(Expense.category == category)
    items = (
        q.filter(Expense.expense_date >= start, Expense.expense_date <= end)
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .all()
    )

    totals = {key: 0.0 for key in C.EXPENSE_CATEGORIES}
    for expense in items:
        totals[expense.category] = totals.get(expense.category, 0.0) + float(expense.amount or 0)

    create_form = _expense_form(ExpenseForm())
    budget_form = BudgetForm()
    budget_form.property_id.choices = _prop_choices()
    budget_form.period.data = end.strftime("%Y-%m")

    return render_template(
        "owner/expenses.html",
        expenses=items,
        total=sum(totals.values()),
        totals=totals,
        create_form=create_form,
        budget_form=budget_form,
        budget_rows=analytics.budget_status(ids, end.strftime("%Y-%m")),
        properties=_properties(),
        property_id=property_id,
        category=category,
        start=start,
        end=end,
        category_labels=C.EXPENSE_CATEGORY_LABELS,
        category_icons=C.EXPENSE_CATEGORY_ICONS,
    )


@owner_bp.route("/expenses/new", methods=["POST"])
@owner_required
def expense_create():
    form = _expense_form(ExpenseForm())
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("owner.expenses"))

    prop = _owned_property(form.property_id.data)
    expense = Expense(
        property_id=prop.id,
        owner_id=current_user.id,
        recorded_by_id=current_user.id,
        category=form.category.data,
        amount=form.amount.data or 0,
        expense_date=form.expense_date.data,
        description=form.description.data.strip(),
        notes=(form.notes.data or "").strip() or None,
    )
    db.session.add(expense)
    db.session.flush()
    record_activity("record_expense", entity_type="expense", entity_id=expense.id,
                    description=f"Recorded {expense.category_label} expense for {prop.name}.", commit=False)
    db.session.commit()

    period = expense.expense_date.strftime("%Y-%m")
    for row in analytics.budget_status([prop.id], period):
        if row["over"]:
            notify(
                current_user.id,
                "Operating budget reached",
                message=(
                    f"{prop.name}: expenses for {period} have reached PHP {row['spent']:,.2f} "
                    f"against a budget of PHP {row['budget']:,.2f}."
                ),
                category="finance",
                link=url_for("owner.expenses", property_id=prop.id),
                commit=False,
            )
            flash(
                f"Heads up — expenses for {prop.name} have reached its {period} budget.",
                "warning",
            )
            db.session.commit()

    flash("Expense recorded.", "success")
    return redirect(url_for("owner.expenses", property_id=prop.id))


@owner_bp.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
@owner_required
def expense_edit(expense_id):
    expense = _owned_expense(expense_id)
    form = _expense_form(ExpenseForm(obj=expense))
    if form.validate_on_submit():
        prop = _owned_property(form.property_id.data)
        expense.property_id = prop.id
        expense.category = form.category.data
        expense.amount = form.amount.data or 0
        expense.expense_date = form.expense_date.data
        expense.description = form.description.data.strip()
        expense.notes = (form.notes.data or "").strip() or None
        record_activity("update_expense", entity_type="expense", entity_id=expense.id,
                        description=f"Updated an expense for {prop.name}.", commit=False)
        db.session.commit()
        flash("Expense updated.", "success")
        return redirect(url_for("owner.expenses", property_id=expense.property_id))
    return render_template("owner/expense_edit.html", form=form, expense=expense)


@owner_bp.route("/expenses/<int:expense_id>/delete", methods=["POST"])
@owner_required
def expense_delete(expense_id):
    expense = _owned_expense(expense_id)
    desc = expense.description
    db.session.delete(expense)
    record_activity("delete_expense", entity_type="expense", entity_id=expense_id,
                    description=f"Deleted expense '{desc}'.", commit=False)
    db.session.commit()
    flash("Expense deleted.", "info")
    return redirect(url_for("owner.expenses"))


@owner_bp.route("/budgets", methods=["POST"])
@owner_required
def budget_set():
    form = BudgetForm()
    form.property_id.choices = _prop_choices()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("owner.expenses"))

    prop = _owned_property(form.property_id.data)
    period = (form.period.data or "").strip()
    try:
        analytics.month_bounds(period)
    except ValueError:
        flash("Budget month must be written as YYYY-MM.", "error")
        return redirect(url_for("owner.expenses", property_id=prop.id))

    budget = OperatingBudget.query.filter_by(property_id=prop.id, period=period).first()
    if budget is None:
        budget = OperatingBudget(property_id=prop.id, owner_id=current_user.id, period=period)
        db.session.add(budget)
    budget.amount = form.amount.data or 0
    record_activity("set_budget", entity_type="property", entity_id=prop.id,
                    description=f"Set {period} budget to PHP {float(budget.amount):,.2f} for {prop.name}.", commit=False)
    db.session.commit()
    flash(f"{period} budget saved for {prop.name}.", "success")
    return redirect(url_for("owner.expenses", property_id=prop.id))


# --- Feature 3: announcement & notice center -------------------------------
def _announcement_room_choices(props) -> list[tuple[int, str]]:
    choices: list[tuple[int, str]] = [(0, "Any room")]
    for prop in props:
        for room in prop.rooms:
            choices.append((room.id, f"{prop.name} · Room {room.room_number}"))
    return choices


def _resolve_announcement_recipients(prop, audience, room_id, selected_ids) -> list[User]:
    if audience == C.ANNOUNCEMENT_AUDIENCE_ROOM and room_id:
        occupants = RoomOccupant.query.filter(
            RoomOccupant.room_id == room_id,
            RoomOccupant.status.in_([C.OCCUPANT_ACTIVE, C.OCCUPANT_RESERVED]),
        ).all()
        return _unique_users(o.tenant for o in occupants)
    if audience == C.ANNOUNCEMENT_AUDIENCE_SELECTED:
        valid = set(_tenant_ids())
        chosen = [uid for uid in selected_ids if uid in valid]
        if not chosen:
            return []
        return _unique_users(User.query.filter(User.id.in_(chosen)).all())
    # Default: every active tenant of the selected property.
    return _unique_users(_property_tenants(prop))


@owner_bp.route("/announcements")
@owner_required
def announcements():
    property_id = _to_int(request.args.get("property_id")) or 0
    q = Announcement.query.filter(Announcement.owner_id == current_user.id)
    if property_id:
        _owned_property(property_id)
        q = q.filter(Announcement.property_id == property_id)
    items = q.order_by(Announcement.created_at.desc()).all()
    return render_template(
        "owner/announcements.html",
        announcements=items,
        properties=_properties(),
        property_id=property_id,
    )


@owner_bp.route("/announcements/new", methods=["GET", "POST"])
@owner_required
def announcement_new():
    props = _properties()
    form = AnnouncementForm()
    form.scope.choices = _prop_choices(props)
    form.room_id.choices = _announcement_room_choices(props)
    roster = _tenant_roster()

    if form.validate_on_submit():
        prop = _owned_property(form.scope.data)
        audience = form.audience.data
        room_id = form.room_id.data or None
        selected_ids = request.form.getlist("tenant_ids", type=int)

        if audience == C.ANNOUNCEMENT_AUDIENCE_ROOM:
            if not room_id or room_id not in {r.id for r in prop.rooms}:
                flash("Pick a room that belongs to the selected property.", "error")
                return render_template("owner/announcement_form.html", form=form, properties=props, roster=roster)

        recipients = _resolve_announcement_recipients(prop, audience, room_id, selected_ids)
        publish = bool(form.publish.data)

        announcement = Announcement(
            property_id=prop.id,
            owner_id=current_user.id,
            author_id=current_user.id,
            title=form.title.data.strip(),
            body=form.body.data.strip(),
            category=form.category.data,
            room_id=room_id,
            audience=audience,
            visibility=C.ANNOUNCEMENT_PUBLISHED if publish else C.ANNOUNCEMENT_DRAFT,
            published_at=datetime.utcnow() if publish else None,
        )
        db.session.add(announcement)
        db.session.flush()

        for tenant in recipients:
            db.session.add(AnnouncementRecipient(announcement_id=announcement.id, tenant_id=tenant.id))

        if publish and recipients:
            notify_many(
                [t.id for t in recipients],
                "New announcement",
                message=f"{prop.name}: {announcement.title}",
                category="announcement",
                link=url_for("seeker.announcements"),
                commit=False,
            )

        record_activity(
            "publish_announcement" if publish else "draft_announcement",
            entity_type="announcement", entity_id=announcement.id,
            description=f"{'Published' if publish else 'Drafted'} '{announcement.title}' for {prop.name}.",
            commit=False,
        )
        db.session.commit()
        flash(
            f"Announcement {'published' if publish else 'saved as draft'} "
            f"for {len(recipients)} tenant(s).",
            "success",
        )
        return redirect(url_for("owner.announcement_detail", announcement_id=announcement.id))

    return render_template("owner/announcement_form.html", form=form, properties=props, roster=roster)


@owner_bp.route("/announcements/<int:announcement_id>")
@owner_required
def announcement_detail(announcement_id):
    announcement = db.session.get(Announcement, announcement_id)
    if announcement is None or announcement.owner_id != current_user.id:
        abort(404)
    return render_template(
        "owner/announcement_detail.html",
        announcement=announcement,
        recipients=announcement.recipients,
    )


@owner_bp.route("/announcements/<int:announcement_id>/delete", methods=["POST"])
@owner_required
def announcement_delete(announcement_id):
    announcement = db.session.get(Announcement, announcement_id)
    if announcement is None or announcement.owner_id != current_user.id:
        abort(404)
    db.session.delete(announcement)
    record_activity("delete_announcement", entity_type="announcement", entity_id=announcement_id,
                    description="Deleted an announcement.", commit=False)
    db.session.commit()
    flash("Announcement deleted.", "info")
    return redirect(url_for("owner.announcements"))
