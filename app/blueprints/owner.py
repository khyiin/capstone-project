"""Property Owner blueprint.

The owner dashboard covers the whole portfolio and its operations: listings and
rooms, reservation decisions (which create the tenancy), tenants, billing and
offline payment recording, staff accounts with granular permissions and account
settings.

Every query is scoped to the signed-in owner's own properties/records; nothing
is trusted from the client.
"""
from __future__ import annotations

import os
import random
from datetime import date, datetime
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
    BillingForm,
    PasswordChangeForm,
    PaymentRecordForm,
    ProfileForm,
    PropertyForm,
    RoomForm,
    StaffAccountForm,
)
from ..models import (
    Amenity,
    Notification,
    Payment,
    PaymentTransaction,
    Property,
    PropertyAmenity,
    PropertyPhoto,
    PropertyStaff,
    RentalAgreement,
    Reservation,
    Room,
    RoomOccupant,
    RoomPhoto,
    StaffPermission,
    User,
)
from ..security import owner_required
from ..services.audit import notify, record_activity
from ..services.automation import broadcast_listing, broadcast_room_available
from ..services.pagination import paginate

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
    """Everyone who currently occupies a room in ``prop``."""
    return [o.tenant for o in RoomOccupant.query.join(Room).filter(Room.property_id == prop.id, RoomOccupant.status == "active").all()]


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
        RentalAgreement.query.filter(
            RentalAgreement.property_id.in_(prop_ids or [0]),
            RentalAgreement.status == C.AGREEMENT_ACTIVE,
        ).all()
    )

    outstanding = sum(p.balance for p in payments if not p.is_settled)
    month = _month_start()
    collected_month = sum(
        float(p.amount_paid) for p in payments
        if p.due_date and p.due_date >= month
    )

    stats = {
        "listings": len(props),
        "rooms": len(rooms),
        "available_rooms": sum(1 for r in rooms if r.status == C.ROOM_STATUS_AVAILABLE and r.open_slots > 0),
        "occupied_rooms": sum(1 for r in rooms if r.status == C.ROOM_STATUS_OCCUPIED),
        "pending_reservations": sum(1 for r in reservations if r.status == C.RESERVATION_PENDING),
        "active_tenants": len(agreements),
        "outstanding": outstanding,
        "collected_month": collected_month,
    }

    return render_template(
        "owner/dashboard.html",
        stats=stats,
        reservations=reservations[:5],
        payments=payments[:5],
        rooms=rooms[:6],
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


def _create_first_room(prop: Property, form: PropertyForm) -> Room:
    """Create the initial reservable room inside a new property container."""
    room = Room(
        listing=prop,
        room_number=form.room_number.data.strip(),
        floor=(form.floor.data or "").strip() or None,
        capacity=form.capacity.data,
        monthly_price=form.monthly_price.data,
        status=C.ROOM_STATUS_AVAILABLE,
    )
    prop.floor = room.floor
    prop.capacity = room.capacity
    prop.monthly_price = room.monthly_price
    db.session.add(room)
    return room


def _copy_property_photos_to_room(prop: Property, room: Room) -> None:
    """Give the first room of a new property its own copy of the listing photos.

    The onboarding form uploads one photo set for a brand-new property, which is
    also its first room. Room-level views (seeker cards, room comparison) read
    ``room.photos``, so seed that room's own gallery from the property photos.
    """
    if room.photos:
        return
    photos = (
        PropertyPhoto.query.filter_by(property_id=prop.id)
        .order_by(PropertyPhoto.sort_order)
        .all()
    )
    for offset, photo in enumerate(photos):
        db.session.add(RoomPhoto(
            room_id=room.id,
            url=photo.url,
            is_primary=(offset == 0),
            sort_order=offset,
        ))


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


def _save_photos(prop: Property) -> None:
    """Rebuild the listing gallery from uploaded files (max 8)."""
    remove_ids = set(request.form.getlist("remove_photo", type=int))
    for photo in list(prop.photos):
        if photo.id in remove_ids:
            db.session.delete(photo)
    db.session.flush()

    start = PropertyPhoto.query.filter_by(property_id=prop.id).count()
    remaining = max(0, 8 - start)
    new_urls = []
    for storage in request.files.getlist("photos")[:remaining]:
        if not storage or not storage.filename:
            continue
        url = _store_upload(storage)
        if url:
            new_urls.append(url)

    for offset, url in enumerate(new_urls):
        db.session.add(
            PropertyPhoto(
                property_id=prop.id,
                url=url,
                is_primary=(start == 0 and offset == 0),
                sort_order=start + offset,
            )
        )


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
        if not (form.room_number.data or "").strip():
            form.room_number.errors.append("Enter a room number.")
        if form.capacity.data is None:
            form.capacity.errors.append("Enter the room capacity.")
        if form.monthly_price.data is None:
            form.monthly_price.errors.append("Enter the room's monthly price.")
        if not form.room_number.errors and not form.capacity.errors and not form.monthly_price.errors:
            _save_property_form(form, prop)
            db.session.add(prop)
            db.session.flush()
            room = _create_first_room(prop, form)
            _save_photos(prop)
            _copy_property_photos_to_room(prop, room)
            _save_amenities(prop)
            record_activity("create_property", entity_type="property", entity_id=prop.id,
                            description=f"Created property {prop.name} with room {room.room_number}.", commit=False)
            db.session.commit()
            if prop.is_active:
                broadcast_listing(prop)
                broadcast_room_available(prop, room)
            flash(f"Property created with Room {room.room_number}.", "success")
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
        _save_photos(prop)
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
    return render_template(
        "owner/reservation_detail.html",
        reservation=reservation,
        room_available=bool(reservation.room and reservation.room.open_slots > 0),
    )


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
        if room is None or room.property_id != reservation.property_id or room.open_slots <= 0:
            flash("Please assign a room that currently has an open slot.", "error")
            return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))

        rent = float(room.monthly_price)
        policies = ", ".join(reservation.listing.policy_summary)
        agreement = RentalAgreement(
            reservation_id=reservation.id,
            tenant_id=reservation.tenant_id,
            property_id=reservation.property_id,
            room_id=room.id,
            monthly_rent=rent,
            security_deposit=0,
            advance_payment=0,
            start_date=reservation.move_in_date or date.today(),
            status=C.AGREEMENT_ACTIVE,
            signed_at=datetime.utcnow(),
            terms=(f"Monthly rent PHP {rent:,.2f} due on the 5th." + (f" {policies}." if policies else "")),
        )
        db.session.add(agreement)
        db.session.flush()

        db.session.add(RoomOccupant(
            room=room, tenant_id=reservation.tenant_id, agreement_id=agreement.id,
            move_in_date=reservation.move_in_date or date.today(), monthly_rent=rent, status="active",
        ))
        db.session.flush()

        room.status = C.ROOM_STATUS_OCCUPIED if room.is_full else room.status
        reservation.status = C.RESERVATION_APPROVED
        reservation.assigned_room_id = room.id
        reservation.reviewed_by_id = current_user.id
        reservation.reviewed_at = datetime.utcnow()
        reservation.decision_note = note

        notify(reservation.tenant_id, "Reservation approved",
               message=f"Your reservation {reservation.reference_code} is approved. Your rental home is now open.",
               category="reservation", link=url_for("seeker.rental_home"), commit=False)
        record_activity("approve_reservation", entity_type="reservation", entity_id=reservation.id,
                        description=f"Approved reservation {reservation.reference_code}; tenancy created.", commit=False)
        db.session.commit()
        flash("Reservation approved. A tenancy was created and the tenant notified.", "success")
        return redirect(url_for("owner.tenant_detail", tenant_id=reservation.tenant_id))

    flash("Choose whether to approve or reject the reservation.", "error")
    return redirect(url_for("owner.reservation_detail", reservation_id=reservation.id))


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
    return render_template(
        "owner/tenant_detail.html",
        tenant=tenant,
        agreements=agreements,
        payments=payments,
        outstanding=sum(p.balance for p in payments if not p.is_settled),
        billing_form=BillingForm(),
    )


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
    return render_template(
        "owner/payment_detail.html",
        payment=payment,
        form=PaymentRecordForm(),
    )


def _new_reference(prefix: str) -> str:
    for _ in range(20):
        code = f"{prefix}-{datetime.utcnow():%y%m%d%H%M%S}-{random.randint(100, 999)}"
        if not PaymentTransaction.query.filter_by(reference_no=code).first():
            return code
    return f"{prefix}-{datetime.utcnow():%Y%m%d%H%M%S%f}"


@owner_bp.route("/payments/<int:payment_id>/record", methods=["POST"])
@owner_required
def payment_record(payment_id):
    payment = _payment_or_404(payment_id)
    form = PaymentRecordForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("owner.payment_detail", payment_id=payment.id))

    amount = float(form.amount.data)
    transaction = PaymentTransaction(
        payment_id=payment.id,
        tenant_id=payment.tenant_id,
        property_id=payment.property_id,
        provider=form.provider.data,
        method=form.provider.data,
        amount=amount,
        status=C.TX_PAID,
        reference_no=(form.reference_no.data or "").strip() or _new_reference("OR"),
        paid_at=datetime.combine(form.paid_at.data, datetime.min.time()) if form.paid_at.data else datetime.utcnow(),
        recorded_by_id=current_user.id,
        notes=(form.notes.data or "").strip() or None,
    )
    db.session.add(transaction)
    db.session.flush()
    payment.recalculate()

    notify(payment.tenant_id, "Payment recorded",
           message=f"A payment of PHP {amount:,.2f} was recorded for {payment.period_label or payment.billing_period}.",
           category="payment", link=url_for("seeker.payments"), commit=False)
    record_activity("record_payment", entity_type="payment", entity_id=payment.id,
                    description=f"Recorded PHP {amount:,.2f} for {payment.period_label or payment.billing_period}.", commit=False)
    db.session.commit()
    flash("Payment recorded.", "success")
    return redirect(url_for("owner.payment_detail", payment_id=payment.id))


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
    ("can_record_payments", "Record offline payments"),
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
