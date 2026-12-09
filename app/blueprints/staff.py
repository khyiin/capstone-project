"""Property Staff blueprint.

Staff assist an owner with day-to-day operations, but only within the listings
they have been assigned and only up to the permissions their owner granted.
Every query is scoped to those assignments; a staff member never sees another
owner's records and hidden navigation is never treated as protection.

Authority boundaries enforced here:

* Staff *process and recommend* reservations, then forward them to the owner.
  Only the owner may approve or reject and create the tenancy.
* Staff may update room availability and record check-ins/check-outs, but may
  not mark a partially occupied room as fully occupied while slots remain.
* Payments are read-only: a payment only becomes successful through a verified
  PayMongo transaction, never a manual staff action.
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user

from .. import constants as C
from ..extensions import db
from ..forms import (
    ExpenseForm,
    PasswordChangeForm,
    ProfileForm,
    ViewingDecisionForm,
)
from ..models import (
    ActivityLog,
    Expense,
    Message,
    Notification,
    OperatingBudget,
    Payment,
    Property,
    PropertyStaff,
    RentalAgreement,
    Reservation,
    ReservationReview,
    Room,
    RoomOccupant,
    Task,
    User,
    ViewingAppointment,
)
from ..security import staff_required
from ..services import analytics
from ..services.audit import notify, notify_many, record_activity
from ..services.pagination import paginate
from ..services.viewings import send_due_viewing_reminders

staff_bp = Blueprint("staff", __name__, url_prefix="/staff")

PAGE_SIZE = 12


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _perm():
    return current_user.permission


def _can(capability: str) -> bool:
    perm = _perm()
    return bool(perm and perm.allows(capability))


def _property_ids() -> list[int]:
    rows = (
        db.session.query(PropertyStaff.property_id)
        .filter_by(staff_id=current_user.id)
        .all()
    )
    return [r[0] for r in rows]


def _properties() -> list[Property]:
    ids = _property_ids()
    if not ids:
        return []
    return Property.query.filter(Property.id.in_(ids)).order_by(Property.name).all()


def _tenant_ids() -> list[int]:
    rows = (
        db.session.query(RentalAgreement.tenant_id)
        .filter(RentalAgreement.property_id.in_(_property_ids() or [0]))
        .distinct()
        .all()
    )
    return [r[0] for r in rows]


def _reservation_or_404(reservation_id: int) -> Reservation:
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.property_id not in _property_ids():
        abort(404)
    return reservation


def _payment_or_404(payment_id: int) -> Payment:
    payment = db.session.get(Payment, payment_id)
    if payment is None or payment.property_id not in _property_ids():
        abort(404)
    return payment


def _room_or_404(room_id: int) -> Room:
    room = db.session.get(Room, room_id)
    if room is None or room.property_id not in _property_ids():
        abort(404)
    return room


def _occupant_or_404(occupant_id: int) -> RoomOccupant:
    occupant = db.session.get(RoomOccupant, occupant_id)
    if occupant is None or occupant.room is None or occupant.room.property_id not in _property_ids():
        abort(404)
    return occupant


def _owner() -> User | None:
    return current_user.owner


def _back_to(default_endpoint: str, **values):
    """Redirect to a safe, same-site ``next`` target or a default endpoint."""
    target = request.form.get("next") or request.args.get("next") or ""
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(url_for(default_endpoint, **values))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@staff_bp.route("/")
@staff_required
def dashboard():
    prop_ids = _property_ids()
    reservations = (
        Reservation.query.filter(Reservation.property_id.in_(prop_ids or [0]))
        .order_by(Reservation.created_at.desc())
        .all()
    )
    payments = Payment.query.filter(Payment.property_id.in_(prop_ids or [0])).all()
    rooms = Room.query.filter(Room.property_id.in_(prop_ids or [0])).all()
    agreements = RentalAgreement.query.filter(RentalAgreement.property_id.in_(prop_ids or [0])).all()
    viewings = (
        ViewingAppointment.query.filter(ViewingAppointment.property_id.in_(prop_ids or [0]))
        .order_by(ViewingAppointment.preferred_date.asc(), ViewingAppointment.preferred_time.asc())
        .all()
    )
    tasks = (
        Task.query.filter(Task.assigned_to_id == current_user.id, Task.status.in_([C.TASK_OPEN, C.TASK_IN_PROGRESS]))
        .order_by(Task.due_date.is_(None), Task.due_date)
        .all()
    )
    forwarded = (
        db.session.query(ReservationReview.reservation_id)
        .join(Reservation, Reservation.id == ReservationReview.reservation_id)
        .filter(Reservation.property_id.in_(prop_ids or [0]), Reservation.status == C.RESERVATION_PENDING)
        .distinct()
        .count()
    )
    unread_messages = Message.query.filter_by(recipient_id=current_user.id, is_read=False).count()

    today = date.today()
    upcoming_agreements = [a for a in agreements if a.status == C.AGREEMENT_UPCOMING]
    active_agreements = [a for a in agreements if a.status == C.AGREEMENT_ACTIVE]
    upcoming_viewings = [v for v in viewings if v.is_approved and v.effective_date and v.effective_date >= today]
    stats = {
        "assigned_properties": len(prop_ids),
        "pending_reservations": sum(1 for r in reservations if r.status == C.RESERVATION_PENDING),
        "forwarded_reservations": forwarded,
        "approved_reservations": sum(1 for r in reservations if r.status == C.RESERVATION_APPROVED),
        "awaiting_movein": len(upcoming_agreements),
        "awaiting_checkout": sum(
            1 for a in active_agreements
            if a.reservation and a.reservation.move_in_date and a.reservation.stay_duration_months and a.end_date
            and (a.end_date - today).days <= 14
        ),
        "upcoming_checkins": sum(
            1 for r in reservations
            if r.status == C.RESERVATION_APPROVED and r.move_in_date and r.move_in_date >= today
        ),
        "open_slots": sum(r.open_slots for r in rooms),
        "total_slots": sum(int(r.capacity or 0) for r in rooms),
        "actual_occupants": sum(r.occupied_slots for r in rooms),
        "reserved_slots": sum(r.reserved_slots for r in rooms),
        "active_tenants": len({a.tenant_id for a in active_agreements}),
        "pending_viewings": sum(1 for v in viewings if v.status == C.VIEWING_PENDING),
        "upcoming_viewings": len(upcoming_viewings),
        "outstanding": sum(p.balance for p in payments if not p.is_settled),
        "unread_messages": unread_messages,
        "open_tasks": len(tasks),
    }
    return render_template(
        "staff/dashboard.html",
        stats=stats,
        reservations=reservations[:5],
        payments=payments[:5],
        rooms=rooms[:6],
        tasks=tasks[:5],
        viewings=viewings[:5],
        perm=_perm(),
    )


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
@staff_bp.route("/reservations")
@staff_required
def reservations():
    if not _can("can_view_reservations"):
        abort(403)
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = Reservation.query.filter(Reservation.property_id.in_(prop_ids or [0]))
    if status in C.RESERVATION_STATUSES:
        query = query.filter(Reservation.status == status)
    if property_id and property_id in prop_ids:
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
        "staff/reservations.html",
        reservations=page.items,
        page=page,
        status=status,
        property_id=property_id,
        properties=_properties(),
        counts=counts,
    )


def _thread_for_reservation(reservation: Reservation) -> list[Message]:
    return (
        Message.query.filter_by(reservation_id=reservation.id)
        .order_by(Message.created_at.asc())
        .all()
    )


def _mark_thread_read(messages) -> None:
    changed = False
    for message in messages:
        if message.recipient_id == current_user.id and not message.is_read:
            message.is_read = True
            message.read_at = datetime.utcnow()
            changed = True
    if changed:
        db.session.commit()


@staff_bp.route("/reservations/<int:reservation_id>")
@staff_required
def reservation_detail(reservation_id):
    if not _can("can_view_reservations"):
        abort(403)
    reservation = _reservation_or_404(reservation_id)
    room = reservation.room
    thread = _thread_for_reservation(reservation)
    _mark_thread_read(thread)
    return render_template(
        "staff/reservation_detail.html",
        reservation=reservation,
        room_available=bool(
            room and room.is_reservable and max(1, int(reservation.occupants or 1)) <= room.open_slots
        ),
        can_review=_can("can_approve_reservations"),
        reviews=reservation.reviews,
        thread=thread,
        recommendations=C.REVIEW_RECOMMENDATIONS,
        recommendation_labels=C.REVIEW_RECOMMENDATION_LABELS,
        owner=_owner(),
    )


@staff_bp.route("/reservations/<int:reservation_id>/forward", methods=["POST"])
@staff_required
def reservation_forward(reservation_id):
    """Forward a reviewed request to the owner for the final decision.

    Staff never approve or reject: they record a recommendation and the owner
    keeps the authority to decide.
    """
    if not _can("can_approve_reservations"):
        abort(403)
    reservation = _reservation_or_404(reservation_id)
    if reservation.status != C.RESERVATION_PENDING:
        flash("This reservation has already been decided.", "warning")
        return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))

    recommendation = (request.form.get("recommendation") or "").strip()
    note = (request.form.get("note") or "").strip() or None
    if recommendation not in C.REVIEW_RECOMMENDATIONS:
        flash("Choose what you recommend for this request.", "error")
        return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))
    if recommendation == C.REVIEW_RECOMMEND_INFO and not note:
        flash("Explain which information the seeker still needs to provide.", "error")
        return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))

    owner_id = reservation.listing.owner_id
    db.session.add(ReservationReview(
        reservation_id=reservation.id, staff_id=current_user.id,
        recommended_action=recommendation, note=note,
    ))
    # The forwarded note also lands in the owner's message inbox.
    db.session.add(Message(
        sender_id=current_user.id, recipient_id=owner_id,
        reservation_id=reservation.id, property_id=reservation.property_id,
        subject=f"Reservation {reservation.reference_code}",
        category=C.MESSAGE_REPORT,
        body=note or C.REVIEW_RECOMMENDATION_LABELS[recommendation],
    ))
    notify(owner_id, "Reservation ready for your decision",
           message=(f"{current_user.full_name} reviewed {reservation.reference_code} and recommends: "
                    f"{C.REVIEW_RECOMMENDATION_LABELS[recommendation]}."),
           category="reservation",
           link=url_for("owner.reservation_detail", reservation_id=reservation.id), commit=False)
    record_activity("forward_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=(f"Forwarded {reservation.reference_code} to the owner "
                                 f"({C.REVIEW_RECOMMENDATION_LABELS[recommendation]})."), commit=False)
    db.session.commit()
    flash("Request forwarded to the owner for final approval. You will be notified of the decision.", "success")
    return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))


@staff_bp.route("/reservations/<int:reservation_id>/message", methods=["POST"])
@staff_required
def reservation_message(reservation_id):
    """Message the seeker about their reservation (request info / status)."""
    if not _can("can_view_reservations"):
        abort(403)
    reservation = _reservation_or_404(reservation_id)
    body = (request.form.get("body") or "").strip()
    if len(body) < 2:
        flash("Write a message before sending.", "error")
        return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))

    db.session.add(Message(
        sender_id=current_user.id, recipient_id=reservation.tenant_id,
        reservation_id=reservation.id, property_id=reservation.property_id,
        subject=f"Reservation {reservation.reference_code}",
        category=C.MESSAGE_INQUIRY, body=body,
    ))
    notify(reservation.tenant_id, f"New message about {reservation.reference_code}",
           message=body[:140], category="message",
           link=url_for("seeker.reservation_detail", reservation_id=reservation.id), commit=False)
    record_activity("message_seeker", entity_type="reservation", entity_id=reservation.id,
                    description=f"Messaged the seeker about {reservation.reference_code}.", commit=False)
    db.session.commit()
    flash("Your message was sent to the seeker.", "success")
    return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))


# ---------------------------------------------------------------------------
# Rooms & availability
# ---------------------------------------------------------------------------
@staff_bp.route("/rooms")
@staff_required
def rooms():
    if not _can("can_manage_rooms"):
        abort(403)
    prop_ids = _property_ids()
    property_id = _to_int(request.args.get("property_id")) or 0
    query = Room.query.filter(Room.property_id.in_(prop_ids or [0]))
    if property_id and property_id in prop_ids:
        query = query.filter(Room.property_id == property_id)
    items = query.order_by(Room.property_id, Room.room_number).all()
    sections = []
    for prop in _properties():
        prop_rooms = [r for r in items if r.property_id == prop.id]
        if prop_rooms:
            sections.append({"property": prop, "rooms": prop_rooms})
    return render_template(
        "staff/rooms.html",
        sections=sections,
        properties=_properties(),
        property_id=property_id,
        room_statuses=C.ROOM_STATUSES,
        room_status_labels=C.ROOM_STATUS_LABELS,
    )


@staff_bp.route("/rooms/<int:room_id>/update", methods=["POST"])
@staff_required
def room_update(room_id):
    if not _can("can_manage_rooms"):
        abort(403)
    room = _room_or_404(room_id)
    status = (request.form.get("status") or "").strip()
    capacity = _to_int(request.form.get("capacity"))

    if status not in C.ROOM_STATUSES:
        flash("Choose a valid room status.", "error")
        return _back_to("staff.rooms")

    # A partially occupied room must never be marked fully occupied while it
    # still has open slots; availability is derived from real occupancy.
    if status == C.ROOM_STATUS_OCCUPIED and room.is_reservable:
        flash(
            f"Room {room.room_number} still has {room.open_slots} open slot(s), so it cannot be "
            "marked fully occupied. Use 'Under maintenance' or 'Unavailable' to block it instead.",
            "error",
        )
        return _back_to("staff.rooms")

    if capacity is not None:
        committed = room.occupied_slots + room.reserved_slots
        if capacity < committed:
            flash(
                f"Capacity cannot be below the {committed} committed slot(s) "
                f"(occupants + reserved) already held in Room {room.room_number}.",
                "error",
            )
            return _back_to("staff.rooms")
        room.capacity = capacity

    room.status = status
    db.session.flush()
    room.sync_status()
    record_activity("update_room", entity_type="room", entity_id=room.id,
                    description=(f"Updated Room {room.room_number}: status {room.status_label}, "
                                 f"capacity {room.capacity}."), commit=False)
    db.session.commit()
    flash(f"Room {room.room_number} updated. Availability now {room.availability_label}.", "success")
    return _back_to("staff.rooms")


@staff_bp.route("/occupants/<int:occupant_id>/action", methods=["POST"])
@staff_required
def occupant_action(occupant_id):
    """Confirm an actual move-in or move-out for an occupant.

    A reserved slot only becomes a real occupant once staff confirm the tenant
    physically arrived (``check_in``); only an active occupant may then check
    out. This keeps reservation approval separate from actual occupancy.
    """
    if not (_can("can_manage_rooms") or _can("can_manage_tenants")):
        abort(403)
    occupant = _occupant_or_404(occupant_id)
    action = (request.form.get("action") or "").strip()
    room = occupant.room
    owner_id = room.listing.owner_id
    tenant_id = occupant.tenant_id
    today = date.today()

    if action == "check_in":
        if occupant.status != C.OCCUPANT_RESERVED:
            flash("This tenant is not awaiting move-in.", "warning")
            return _back_to("staff.moveins")
        # Move-in confirmation: the reserved slot becomes a real occupant.
        occupant.status = C.OCCUPANT_ACTIVE
        occupant.move_in_date = today
        agreement = occupant.agreement
        if agreement is not None and agreement.status == C.AGREEMENT_UPCOMING:
            agreement.status = C.AGREEMENT_ACTIVE
            agreement.actual_move_in_date = today
        db.session.flush()
        room.sync_status()
        notify(owner_id, "Move-in confirmed",
               message=f"{occupant.tenant.short_name} moved into Room {room.room_number}.",
               category="tenant", link=url_for("owner.tenant_detail", tenant_id=tenant_id), commit=False)
        notify(tenant_id, "Move-in confirmed",
               message=f"Your move-in to {room.listing.name} (Room {room.room_number}) has been confirmed.",
               category="tenant", link=url_for("seeker.rental_home"), commit=False)
        record_activity("confirm_move_in", entity_type="room_occupant", entity_id=occupant.id,
                        description=f"Confirmed move-in for {occupant.tenant.short_name} in Room {room.room_number}.", commit=False)
        db.session.commit()
        flash(f"Move-in confirmed for {occupant.tenant.short_name}. Room {room.room_number} now has "
              f"{room.open_slots} open slot(s).", "success")
        return _back_to("staff.moveins")

    if action == "check_out":
        if occupant.status != C.OCCUPANT_ACTIVE:
            flash("This tenant is not currently an active occupant.", "warning")
            return _back_to("staff.rooms")
        _perform_check_out(occupant, today)
        room.sync_status()
        notify(owner_id, "Move-out confirmed",
               message=f"{occupant.tenant.short_name} checked out of Room {room.room_number}.",
               category="tenant", link=url_for("owner.tenant_detail", tenant_id=tenant_id), commit=False)
        notify(tenant_id, "Move-out confirmed",
               message=f"Your stay at {room.listing.name} (Room {room.room_number}) has been completed.",
               category="tenant", link=url_for("seeker.rental_home"), commit=False)
        record_activity("confirm_move_out", entity_type="room_occupant", entity_id=occupant.id,
                        description=f"Confirmed move-out for {occupant.tenant.short_name} from Room {room.room_number}.", commit=False)
        db.session.commit()
        flash(f"Move-out confirmed. Room {room.room_number} now has {room.open_slots} open slot(s).", "success")
        return _back_to("staff.rooms")

    flash("Unknown action.", "error")
    return _back_to("staff.rooms")


def _perform_check_out(occupant: RoomOccupant, when: date) -> None:
    """End an occupant's stay and close their agreement (frees the slot).

    Expected dates stay on the agreement; the real move-out is recorded
    separately in ``actual_move_out_date``.
    """
    occupant.status = C.OCCUPANT_MOVED_OUT
    occupant.move_out_date = when
    agreement = occupant.agreement
    if agreement:
        agreement.status = C.AGREEMENT_COMPLETED
        agreement.actual_move_out_date = when
        for other in agreement.occupants:
            if other.status == C.OCCUPANT_ACTIVE and other.id != occupant.id:
                other.status = C.OCCUPANT_MOVED_OUT
                other.move_out_date = when


# ---------------------------------------------------------------------------
# Move-in / move-out confirmation
# ---------------------------------------------------------------------------
@staff_bp.route("/move-ins")
@staff_required
def moveins():
    """Approved reservations awaiting move-in plus tenants nearing checkout."""
    if not (_can("can_manage_rooms") or _can("can_manage_tenants")):
        abort(403)
    prop_ids = _property_ids()
    occupants = (
        RoomOccupant.query.join(Room)
        .filter(Room.property_id.in_(prop_ids or [0]))
        .order_by(RoomOccupant.created_at.desc())
        .all()
    )
    awaiting = [o for o in occupants if o.status == C.OCCUPANT_RESERVED]
    active = [o for o in occupants if o.status == C.OCCUPANT_ACTIVE]
    today = date.today()
    awaiting_checkout = [
        o for o in active
        if o.agreement and o.agreement.end_date and (o.agreement.end_date - today).days <= 14
        and o.agreement.status == C.AGREEMENT_ACTIVE
    ]
    return render_template(
        "staff/moveins.html",
        awaiting=awaiting,
        active=active,
        awaiting_checkout=awaiting_checkout,
        today=today,
    )


# ---------------------------------------------------------------------------
# Property viewing appointments
# ---------------------------------------------------------------------------
def _owner_staff_members() -> list[User]:
    owner = current_user.owner
    if owner is None:
        return []
    return (
        User.query.filter_by(owner_id=owner.id, role=C.ROLE_STAFF)
        .order_by(User.first_name)
        .all()
    )


def _viewing_or_404(viewing_id: int) -> ViewingAppointment:
    viewing = db.session.get(ViewingAppointment, viewing_id)
    if viewing is None or viewing.property_id not in _property_ids():
        abort(404)
    return viewing


def _notify_viewing_tenant(viewing: ViewingAppointment, title: str, message: str) -> None:
    notify(viewing.tenant_id, title, message=message, category="viewing",
           link=url_for("seeker.viewing_detail", viewing_id=viewing.id), commit=False)


def _notify_viewing_owner(viewing: ViewingAppointment, title: str, message: str) -> None:
    notify(viewing.owner_id, title, message=message, category="viewing",
           link=url_for("owner.viewing_detail", viewing_id=viewing.id), commit=False)


@staff_bp.route("/viewings")
@staff_required
def viewings():
    if not _can("can_view_reservations"):
        abort(403)
    send_due_viewing_reminders()
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = ViewingAppointment.query.filter(ViewingAppointment.property_id.in_(prop_ids or [0]))
    if status in C.VIEWING_STATUSES:
        query = query.filter(ViewingAppointment.status == status)
    if property_id and property_id in prop_ids:
        query = query.filter(ViewingAppointment.property_id == property_id)
    items = query.order_by(ViewingAppointment.preferred_date.asc(), ViewingAppointment.preferred_time.asc()).all()

    counts = {
        s: ViewingAppointment.query.filter(
            ViewingAppointment.property_id.in_(prop_ids or [0]), ViewingAppointment.status == s
        ).count()
        for s in C.VIEWING_STATUSES
    }
    return render_template(
        "staff/viewings.html",
        viewings=items,
        status=status,
        property_id=property_id,
        properties=_properties(),
        counts=counts,
        viewing_status_labels=C.VIEWING_STATUS_LABELS,
    )


@staff_bp.route("/viewings/<int:viewing_id>")
@staff_required
def viewing_detail(viewing_id):
    if not _can("can_view_reservations"):
        abort(403)
    viewing = _viewing_or_404(viewing_id)
    form = ViewingDecisionForm()
    form.assigned_staff_id.choices = [(0, "Unassigned")] + [(s.id, s.short_name) for s in _owner_staff_members()]
    form.assigned_staff_id.data = viewing.assigned_staff_id or 0
    return render_template("staff/viewing_detail.html", viewing=viewing, form=form)


@staff_bp.route("/viewings/<int:viewing_id>/decide", methods=["POST"])
@staff_required
def viewing_decide(viewing_id):
    if not _can("can_view_reservations"):
        abort(403)
    viewing = _viewing_or_404(viewing_id)
    form = ViewingDecisionForm()
    form.assigned_staff_id.choices = [(0, "Unassigned")] + [(s.id, s.short_name) for s in _owner_staff_members()]
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

    action = form.action.data
    note = (form.note.data or "").strip() or None
    personnel_id = form.assigned_staff_id.data or None
    if personnel_id is not None and personnel_id not in [s.id for s in _owner_staff_members()]:
        personnel_id = None
    if personnel_id is not None:
        viewing.assigned_staff_id = personnel_id

    if viewing.status in (C.VIEWING_COMPLETED, C.VIEWING_CANCELLED):
        flash("This viewing appointment is already closed.", "warning")
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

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
            return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))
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
        _notify_viewing_owner(viewing, "Viewing approved",
                              f"{viewing.tenant.short_name}'s viewing of {viewing.listing.name} is confirmed for {viewing.schedule_label}.")
        record_activity("approve_viewing", entity_type="viewing", entity_id=viewing.id,
                        description=f"Approved viewing {viewing.reference_code}.", commit=False)
        db.session.commit()
        flash("Viewing approved and the tenant notified.", "success")
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

    if action == "alternative":
        alt_date = form.alternative_date.data
        alt_time = (form.alternative_time.data or "").strip()
        if not alt_date or not alt_time:
            flash("Provide an alternative date and time.", "error")
            return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))
        clash = ViewingAppointment.conflicts(
            property_id=viewing.property_id,
            on_date=alt_date,
            at_time=alt_time,
            exclude_id=viewing.id,
            personnel_id=viewing.assigned_staff_id,
        )
        if clash is not None:
            flash("That alternative slot also clashes with an existing appointment. Pick another.", "error")
            return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))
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
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

    if action == "complete":
        if viewing.status != C.VIEWING_APPROVED:
            flash("Only approved appointments can be marked completed.", "warning")
            return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))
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
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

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
        return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))

    flash("Choose a valid viewing decision.", "error")
    return redirect(url_for("staff.viewing_detail", viewing_id=viewing.id))


@staff_bp.route("/viewings/calendar")
@staff_required
def viewing_calendar():
    if not _can("can_view_reservations"):
        abort(403)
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
        "staff/viewing_calendar.html",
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
@staff_bp.route("/tenants")
@staff_required
def tenants():
    if not _can("can_manage_tenants"):
        abort(403)
    prop_ids = _property_ids()
    q = (request.args.get("q") or "").strip()
    property_id = _to_int(request.args.get("property_id")) or 0

    query = RentalAgreement.query.filter(RentalAgreement.property_id.in_(prop_ids or [0]))
    if property_id and property_id in prop_ids:
        query = query.filter(RentalAgreement.property_id == property_id)
    agreements = query.order_by(RentalAgreement.created_at.desc()).all()
    if q:
        needle = q.lower()
        agreements = [a for a in agreements if needle in (a.tenant.full_name or "").lower()]

    seen: dict[int, dict] = {}
    for agreement in agreements:
        entry = seen.setdefault(agreement.tenant_id, {"tenant": agreement.tenant, "agreements": []})
        entry["agreements"].append(agreement)
    return render_template(
        "staff/tenants.html",
        tenants=list(seen.values()),
        properties=_properties(),
        property_id=property_id,
        q=q,
    )


@staff_bp.route("/tenants/<int:tenant_id>")
@staff_required
def tenant_detail(tenant_id):
    if not _can("can_manage_tenants"):
        abort(403)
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
    occupants = (
        RoomOccupant.query.join(Room)
        .filter(Room.property_id.in_(_property_ids() or [0]), RoomOccupant.tenant_id == tenant_id)
        .order_by(RoomOccupant.status, RoomOccupant.created_at.desc())
        .all()
    )
    return render_template(
        "staff/tenant_detail.html",
        tenant=tenant,
        agreements=agreements,
        payments=payments,
        occupants=occupants,
        outstanding=sum(p.balance for p in payments if not p.is_settled),
        can_manage_rooms=_can("can_manage_rooms"),
    )


@staff_bp.route("/tenants/<int:tenant_id>/update", methods=["POST"])
@staff_required
def tenant_update(tenant_id):
    """Update the tenant details staff are permitted to maintain."""
    if not _can("can_manage_tenants"):
        abort(403)
    if tenant_id not in _tenant_ids():
        abort(404)
    tenant = db.session.get(User, tenant_id)

    phone = (request.form.get("phone") or "").strip()
    barangay = (request.form.get("barangay") or "").strip()
    address_line = (request.form.get("address_line") or "").strip()

    if phone and not (7 <= len(re.sub(r"\D", "", phone)) <= 15):
        flash("Enter a valid contact number (7 to 15 digits).", "error")
        return redirect(url_for("staff.tenant_detail", tenant_id=tenant_id))
    if barangay and barangay not in C.BARANGAYS:
        flash("Choose a valid barangay.", "error")
        return redirect(url_for("staff.tenant_detail", tenant_id=tenant_id))

    tenant.phone = phone or tenant.phone
    tenant.barangay = barangay or tenant.barangay
    tenant.address_line = address_line or tenant.address_line
    record_activity("update_tenant", entity_type="user", entity_id=tenant.id,
                    description=f"Updated tenant details for {tenant.short_name}.", commit=False)
    db.session.commit()
    flash("Tenant details updated.", "success")
    return redirect(url_for("staff.tenant_detail", tenant_id=tenant_id))


# ---------------------------------------------------------------------------
# Payments (read-only monitoring + report to owner)
# ---------------------------------------------------------------------------
@staff_bp.route("/payments")
@staff_required
def payments():
    if not _can("can_record_payments"):
        abort(403)
    prop_ids = _property_ids()
    status = (request.args.get("status") or "").strip()
    items = (
        Payment.query.filter(Payment.property_id.in_(prop_ids or [0]))
        .order_by(Payment.due_date.desc())
        .all()
    )
    if status in C.PAYMENT_STATUSES:
        items = [p for p in items if p.effective_status == status]
    page = paginate(items, _to_int(request.args.get("page")) or 1, PAGE_SIZE)
    outstanding = [p for p in Payment.query.filter(Payment.property_id.in_(prop_ids or [0])).all() if not p.is_settled]
    return render_template(
        "staff/payments.html",
        payments=page.items,
        page=page,
        status=status,
        outstanding_total=sum(p.balance for p in outstanding),
        outstanding_count=len(outstanding),
    )


@staff_bp.route("/payments/<int:payment_id>")
@staff_required
def payment_detail(payment_id):
    if not _can("can_record_payments"):
        abort(403)
    payment = _payment_or_404(payment_id)
    return render_template("staff/payment_detail.html", payment=payment, owner=_owner())


@staff_bp.route("/payments/<int:payment_id>/report", methods=["POST"])
@staff_required
def payment_report(payment_id):
    """Report an unpaid balance or payment concern to the owner."""
    if not _can("can_record_payments"):
        abort(403)
    payment = _payment_or_404(payment_id)
    owner_id = payment.listing.owner_id
    note = (request.form.get("note") or "").strip()
    if len(note) < 5:
        flash("Describe the payment concern before reporting it.", "error")
        return redirect(url_for("staff.payment_detail", payment_id=payment.id))

    body = (f"{payment.tenant.short_name} - {payment.period_label or payment.billing_period}: "
            f"balance {payment.balance:,.2f} ({payment.status_label}). {note}")
    db.session.add(Message(
        sender_id=current_user.id, recipient_id=owner_id, property_id=payment.property_id,
        subject=f"Payment concern - {payment.tenant.short_name}",
        category=C.MESSAGE_PAYMENT, body=body,
    ))
    notify(owner_id, "Payment concern reported",
           message=body[:140], category="payment",
           link=url_for("owner.payment_detail", payment_id=payment.id), commit=False)
    record_activity("report_payment", entity_type="payment", entity_id=payment.id,
                    description=f"Reported a payment concern for {payment.tenant.short_name}.", commit=False)
    db.session.commit()
    flash("Payment concern reported to the owner.", "success")
    return redirect(url_for("staff.payment_detail", payment_id=payment.id))


# ---------------------------------------------------------------------------
# Expenses (recorded by permitted staff against assigned properties)
# ---------------------------------------------------------------------------
def _expense_form(form: ExpenseForm) -> ExpenseForm:
    form.property_id.choices = [(p.id, p.name) for p in _properties()]
    return form


@staff_bp.route("/expenses")
@staff_required
def expenses():
    if not _can("can_manage_expenses"):
        abort(403)
    prop_ids = _property_ids()
    month = (request.args.get("month") or date.today().strftime("%Y-%m")).strip()
    try:
        start, end = analytics.month_bounds(month)
    except ValueError:
        month = date.today().strftime("%Y-%m")
        start, end = analytics.month_bounds(month)

    items = (
        Expense.query.filter(
            Expense.property_id.in_(prop_ids or [0]),
            Expense.expense_date >= start,
            Expense.expense_date <= end,
        )
        .order_by(Expense.expense_date.desc(), Expense.id.desc())
        .all()
    )
    budget_rows = analytics.budget_status(prop_ids, month)
    return render_template(
        "staff/expenses.html",
        expenses=items,
        total=sum(float(e.amount or 0) for e in items),
        budget_rows=budget_rows,
        month=month,
        form=_expense_form(ExpenseForm()),
        category_labels=C.EXPENSE_CATEGORY_LABELS,
    )


@staff_bp.route("/expenses/new", methods=["POST"])
@staff_required
def expense_create():
    if not _can("can_manage_expenses"):
        abort(403)
    form = _expense_form(ExpenseForm())
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("staff.expenses"))

    prop = db.session.get(Property, form.property_id.data)
    if prop is None or prop.id not in _property_ids():
        abort(404)

    expense = Expense(
        property_id=prop.id,
        owner_id=prop.owner_id,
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
    if prop.owner_id:
        notify(
            prop.owner_id,
            "Expense recorded by staff",
            message=(
                f"{current_user.short_name} recorded a {expense.category_label} expense of "
                f"PHP {float(expense.amount):,.2f} for {prop.name}."
            ),
            category="finance",
            link=url_for("owner.expenses", property_id=prop.id),
            commit=False,
        )
    db.session.commit()
    flash("Expense recorded.", "success")
    return redirect(url_for("staff.expenses"))


# ---------------------------------------------------------------------------
# Messages (staff <-> owner, staff <-> seeker)
# ---------------------------------------------------------------------------
def _contactable_seekers() -> list[User]:
    """Seekers with a reservation on one of this staff member's properties."""
    prop_ids = _property_ids()
    if not prop_ids:
        return []
    rows = (
        db.session.query(User)
        .join(Reservation, Reservation.tenant_id == User.id)
        .filter(Reservation.property_id.in_(prop_ids))
        .distinct()
        .order_by(User.first_name)
        .all()
    )
    return rows


@staff_bp.route("/messages")
@staff_required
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
        "staff/messages.html",
        received=received,
        sent=sent,
        owner=_owner(),
        seekers=_contactable_seekers(),
        categories=C.MESSAGE_CATEGORIES,
        category_labels=C.MESSAGE_CATEGORY_LABELS,
    )


def _allowed_recipient(recipient_id: int) -> User | None:
    """Return the recipient only if this staff member may message them."""
    recipient = db.session.get(User, recipient_id)
    if recipient is None:
        return None
    owner = _owner()
    if owner is not None and recipient.id == owner.id:
        return recipient
    # A seeker is contactable only if they have a reservation on an assigned property.
    if recipient.is_seeker and recipient.id in {u.id for u in _contactable_seekers()}:
        return recipient
    return None


@staff_bp.route("/messages/send", methods=["POST"])
@staff_required
def message_send():
    recipient_id = _to_int(request.form.get("recipient_id"))
    body = (request.form.get("body") or "").strip()
    category = (request.form.get("category") or C.MESSAGE_GENERAL).strip()
    subject = (request.form.get("subject") or "").strip() or None
    reservation_id = _to_int(request.form.get("reservation_id"))

    recipient = _allowed_recipient(recipient_id) if recipient_id else None
    if recipient is None:
        flash("Choose a valid recipient (your owner or a seeker with a reservation on your listings).", "error")
        return redirect(url_for("staff.messages"))
    if len(body) < 2:
        flash("Write a message before sending.", "error")
        return redirect(url_for("staff.messages"))
    if category not in C.MESSAGE_CATEGORIES:
        category = C.MESSAGE_GENERAL

    reservation = db.session.get(Reservation, reservation_id) if reservation_id else None
    if reservation is not None and (
        reservation.property_id not in _property_ids()
        or reservation.tenant_id != recipient.id
    ):
        reservation = None

    if reservation is not None:
        property_id = reservation.property_id
        reference = reservation.reference_code
    else:
        property_id = request.form.get("property_id", type=int)
        if property_id not in _property_ids():
            property_id = None
        reference = None

    db.session.add(Message(
        sender_id=current_user.id, recipient_id=recipient.id,
        property_id=property_id,
        reservation_id=reservation.id if reservation else None,
        subject=subject or (f"Reservation {reference}" if reference else "Message"),
        category=category, body=body,
    ))
    if reservation is not None and recipient.is_seeker:
        link = url_for("seeker.reservation_detail", reservation_id=reservation.id)
    else:
        link = url_for("owner.messages")
    notify(recipient.id, f"Message from {current_user.short_name}",
           message=body[:140], category="message", link=link, commit=False)
    record_activity("send_message", entity_type="user", entity_id=recipient.id,
                    description=f"Messaged {recipient.short_name}.", commit=False)
    db.session.commit()
    flash("Message sent.", "success")
    return _back_to("staff.messages")


@staff_bp.route("/messages/<int:message_id>/read", methods=["POST"])
@staff_required
def message_read(message_id):
    item = db.session.get(Message, message_id)
    if item is None or item.recipient_id != current_user.id:
        abort(404)
    item.is_read = True
    item.read_at = datetime.utcnow()
    db.session.commit()
    if item.reservation_id:
        return redirect(url_for("staff.reservation_detail", reservation_id=item.reservation_id))
    return redirect(url_for("staff.messages"))


# ---------------------------------------------------------------------------
# Activity (owner-visible record of what this staff member did)
# ---------------------------------------------------------------------------
@staff_bp.route("/activity")
@staff_required
def activity():
    entries = (
        ActivityLog.query.filter_by(user_id=current_user.id)
        .order_by(ActivityLog.created_at.desc())
        .limit(100)
        .all()
    )
    return render_template("staff/activity.html", entries=entries)


# ---------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------
@staff_bp.route("/notifications")
@staff_required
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
        layout="layouts/staff.html",
        notifications=items,
        back_endpoint="staff.dashboard",
        read_endpoint="staff.notification_read",
    )


@staff_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@staff_required
def notification_read(notification_id):
    item = db.session.get(Notification, notification_id)
    if item is None or item.user_id != current_user.id:
        abort(404)
    item.is_read = True
    db.session.commit()
    return redirect(item.link or url_for("staff.notifications"))


@staff_bp.route("/profile", methods=["GET", "POST"])
@staff_required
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
        return redirect(url_for("staff.profile"))

    return render_template(
        "staff/profile.html",
        form=form,
        password_form=PasswordChangeForm(),
        password_action=url_for("staff.change_password"),
        perm=_perm(),
        owner=current_user.owner,
        properties=_properties(),
    )


@staff_bp.route("/profile/password", methods=["POST"])
@staff_required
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
    return redirect(url_for("staff.profile"))
