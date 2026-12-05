"""Property Staff blueprint.

Staff assist an owner with day-to-day operations, but only within the listings
they have been assigned and only up to the permissions their owner granted.
Every query is scoped to those assignments; a staff member never sees another
owner's records and hidden navigation is never treated as protection.
"""
from __future__ import annotations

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
    PasswordChangeForm,
    PaymentRecordForm,
    ProfileForm,
)
from ..models import (
    Notification,
    Payment,
    PaymentTransaction,
    Property,
    PropertyStaff,
    RentalAgreement,
    Reservation,
    Room,
    RoomOccupant,
    User,
)
from ..security import staff_required
from ..services.audit import notify, record_activity
from ..services.pagination import paginate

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

    stats = {
        "assigned_properties": len(prop_ids),
        "pending_reservations": sum(1 for r in reservations if r.status == C.RESERVATION_PENDING),
        "outstanding": sum(p.balance for p in payments if not p.is_settled),
    }
    return render_template(
        "staff/dashboard.html",
        stats=stats,
        reservations=reservations[:5],
        payments=payments[:5],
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


@staff_bp.route("/reservations/<int:reservation_id>")
@staff_required
def reservation_detail(reservation_id):
    if not _can("can_view_reservations"):
        abort(403)
    reservation = _reservation_or_404(reservation_id)
    return render_template(
        "staff/reservation_detail.html",
        reservation=reservation,
        room_available=bool(reservation.room and reservation.room.open_slots > 0),
        can_approve=_can("can_approve_reservations"),
    )


@staff_bp.route("/reservations/<int:reservation_id>/decide", methods=["POST"])
@staff_required
def reservation_decide(reservation_id):
    if not _can("can_approve_reservations"):
        abort(403)
    reservation = _reservation_or_404(reservation_id)
    action = (request.form.get("action") or "").strip()
    note = (request.form.get("note") or "").strip() or None

    if reservation.status != C.RESERVATION_PENDING:
        flash("This reservation has already been decided.", "warning")
        return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))

    if action == "reject":
        reservation.status = C.RESERVATION_REJECTED
        reservation.decision_note = note or "Declined by the property team."
        reservation.reviewed_by_id = current_user.id
        reservation.reviewed_at = datetime.utcnow()
        notify(reservation.tenant_id, "Reservation declined",
               message=f"Your reservation {reservation.reference_code} was declined.",
               category="reservation", link=url_for("seeker.reservations"), commit=False)
        record_activity("reject_reservation", entity_type="reservation", entity_id=reservation.id,
                        description=f"Declined reservation {reservation.reference_code}.", commit=False)
        db.session.commit()
        flash("Reservation declined. The tenant has been notified.", "info")
        return redirect(url_for("staff.reservations"))

    if action == "approve":
        room_id = reservation.room_id
        room = db.session.get(Room, room_id) if room_id else None
        if room is None or room.property_id != reservation.property_id or room.open_slots <= 0:
            flash("Please assign a room that currently has an open slot.", "error")
            return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))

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
        return redirect(url_for("staff.tenant_detail", tenant_id=reservation.tenant_id))

    flash("Choose whether to approve or reject the reservation.", "error")
    return redirect(url_for("staff.reservation_detail", reservation_id=reservation.id))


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
    return render_template(
        "staff/tenant_detail.html",
        tenant=tenant,
        agreements=agreements,
        payments=payments,
        outstanding=sum(p.balance for p in payments if not p.is_settled),
    )


# ---------------------------------------------------------------------------
# Payments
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


@staff_bp.route("/payments/<int:payment_id>", methods=["GET", "POST"])
@staff_required
def payment_detail(payment_id):
    if not _can("can_record_payments"):
        abort(403)
    payment = _payment_or_404(payment_id)
    form = PaymentRecordForm()

    if form.validate_on_submit():
        amount = float(form.amount.data)
        transaction = PaymentTransaction(
            payment_id=payment.id,
            tenant_id=payment.tenant_id,
            property_id=payment.property_id,
            provider=form.provider.data,
            method=form.provider.data,
            amount=amount,
            status=C.TX_PAID,
            reference_no=(form.reference_no.data or "").strip() or f"OR-{datetime.utcnow():%y%m%d%H%M%S}",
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
        return redirect(url_for("staff.payment_detail", payment_id=payment.id))

    return render_template("staff/payment_detail.html", payment=payment, form=form)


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
