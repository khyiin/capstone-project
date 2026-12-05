"""System Administrator blueprint.

The administrator manages the accounts on the platform: creating, editing,
verifying and suspending the seekers, owners and staff who use MinglaRent.
Every action is written to the audit trail.
"""
from __future__ import annotations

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
from sqlalchemy import or_

from .. import constants as C
from ..extensions import db
from ..forms import (
    AccountForm,
    AccountStatusForm,
    PasswordChangeForm,
    ProfileForm,
)
from ..models import (
    ActivityLog,
    Notification,
    Property,
    User,
)
from ..security import admin_required
from ..services.audit import notify, record_activity
from ..services.pagination import paginate

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

PAGE_SIZE = 20


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
@admin_bp.route("/")
@admin_required
def dashboard():
    role_counts = {role: User.query.filter_by(role=role).count() for role in C.ROLES}
    stats = {
        "total_users": User.query.count(),
        "seekers": role_counts.get(C.ROLE_SEEKER, 0),
        "owners": role_counts.get(C.ROLE_OWNER, 0),
        "staff": role_counts.get(C.ROLE_STAFF, 0),
        "admins": role_counts.get(C.ROLE_ADMIN, 0),
        "pending_accounts": User.query.filter_by(status=C.USER_STATUS_PENDING).count(),
        "active_accounts": User.query.filter_by(status=C.USER_STATUS_ACTIVE).count(),
        "suspended_accounts": User.query.filter_by(status=C.USER_STATUS_SUSPENDED).count(),
    }
    recent_activity = ActivityLog.query.order_by(ActivityLog.created_at.desc()).limit(10).all()
    recent_accounts = User.query.order_by(User.created_at.desc()).limit(6).all()
    return render_template(
        "admin/dashboard.html",
        stats=stats,
        role_counts=role_counts,
        recent_activity=recent_activity,
        recent_accounts=recent_accounts,
    )


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------
@admin_bp.route("/accounts")
@admin_required
def accounts():
    q = (request.args.get("q") or "").strip()
    role = (request.args.get("role") or "").strip()
    status = (request.args.get("status") or "").strip()

    query = User.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(User.first_name.ilike(like), User.last_name.ilike(like), User.email.ilike(like)))
    if role in C.ROLES:
        query = query.filter(User.role == role)
    if status in C.USER_STATUSES:
        query = query.filter(User.status == status)
    items = query.order_by(User.created_at.desc()).all()
    page = paginate(items, _to_int(request.args.get("page")) or 1, PAGE_SIZE)

    counts = {role_value: User.query.filter_by(role=role_value).count() for role_value in C.ROLES}
    return render_template(
        "admin/accounts.html",
        accounts=page.items,
        page=page,
        q=q,
        role=role,
        status=status,
        counts=counts,
    )


@admin_bp.route("/accounts/<int:user_id>")
@admin_required
def account_detail(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    form = AccountForm(obj=user)
    status_form = AccountStatusForm(obj=user)

    properties = []
    if user.is_owner:
        properties = Property.query.filter_by(owner_id=user.id).order_by(Property.name).all()

    return render_template(
        "admin/account_detail.html",
        account=user,
        form=form,
        status_form=status_form,
        properties=properties,
    )


@admin_bp.route("/accounts/<int:user_id>/update", methods=["POST"])
@admin_required
def account_update(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    form = AccountForm()

    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("admin.account_detail", user_id=user.id))

    new_email = form.email.data.lower().strip()
    clash = User.query.filter(User.email == new_email, User.id != user.id).first()
    if clash:
        flash("That email address is already registered to another account.", "error")
        return redirect(url_for("admin.account_detail", user_id=user.id))

    # An administrator must not demote or deactivate their own account.
    if user.id == current_user.id and (form.role.data != C.ROLE_ADMIN or form.status.data != C.USER_STATUS_ACTIVE):
        flash("You cannot change your own role or deactivate your own account.", "error")
        return redirect(url_for("admin.account_detail", user_id=user.id))

    user.first_name = form.first_name.data.strip()
    user.middle_name = (form.middle_name.data or "").strip() or None
    user.last_name = form.last_name.data.strip()
    user.email = new_email
    user.phone = (form.phone.data or "").strip() or None
    user.role = form.role.data
    user.status = form.status.data
    user.barangay = form.barangay.data or None
    if form.password.data:
        user.set_password(form.password.data)

    record_activity("admin_update_account", entity_type="user", entity_id=user.id,
                    description=f"Updated account {user.full_name}.", commit=False)
    db.session.commit()
    flash("Account updated.", "success")
    return redirect(url_for("admin.account_detail", user_id=user.id))


@admin_bp.route("/accounts/<int:user_id>/status", methods=["POST"])
@admin_required
def account_status(user_id):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    if user.id == current_user.id:
        flash("You cannot change the status of your own account.", "error")
        return redirect(url_for("admin.account_detail", user_id=user.id))

    form = AccountStatusForm()
    if form.validate_on_submit():
        user.status = form.status.data
        reason = (form.reason.data or "").strip()
        notify(user.id, "Account status updated",
               message=f"An administrator set your account to {user.status_label}." + (f" Reason: {reason}" if reason else ""),
               category="account", commit=False)
        record_activity("admin_set_status", entity_type="user", entity_id=user.id,
                        description=f"Set {user.full_name} to {user.status_label}." + (f" {reason}" if reason else ""),
                        commit=False)
        db.session.commit()
        flash("Account status updated.", "success")
    else:
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
    return redirect(url_for("admin.account_detail", user_id=user.id))


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------
@admin_bp.route("/activity")
@admin_required
def activity_log():
    q = (request.args.get("q") or "").strip()
    query = ActivityLog.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(ActivityLog.action.ilike(like), ActivityLog.description.ilike(like)))
    items = query.order_by(ActivityLog.created_at.desc()).all()
    page = paginate(items, _to_int(request.args.get("page")) or 1, PAGE_SIZE)
    return render_template("admin/activity_log.html", logs=page.items, page=page, q=q)


# ---------------------------------------------------------------------------
# Account (own)
# ---------------------------------------------------------------------------
@admin_bp.route("/notifications")
@admin_required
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
        layout="layouts/admin.html",
        notifications=items,
        back_endpoint="admin.dashboard",
        read_endpoint="admin.notification_read",
    )


@admin_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@admin_required
def notification_read(notification_id):
    item = db.session.get(Notification, notification_id)
    if item is None or item.user_id != current_user.id:
        abort(404)
    item.is_read = True
    db.session.commit()
    return redirect(item.link or url_for("admin.notifications"))


@admin_bp.route("/profile", methods=["GET", "POST"])
@admin_required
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
        return redirect(url_for("admin.profile"))

    return render_template(
        "admin/profile.html",
        form=form,
        password_form=PasswordChangeForm(),
        password_action=url_for("admin.change_password"),
    )


@admin_bp.route("/profile/password", methods=["POST"])
@admin_required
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
    return redirect(url_for("admin.profile"))
