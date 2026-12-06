"""Authentication blueprint: register, log in, log out."""
from __future__ import annotations

from urllib.parse import urlparse

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from .. import constants as C
from ..extensions import db
from ..forms import LoginForm, RegistrationForm
from ..models import Favorite, Property, User
from ..services.audit import record_activity

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _merge_guest_favorites(user) -> int:
    """Move places a visitor shortlisted before signing up into their account.

    Guest shortlists are kept at the property level; on login each is attached
    to the property's default room so it lands in the seeker's room-level
    favorites and becomes available for the side-by-side comparison.
    """
    saved = [int(pid) for pid in (session.get("guest_favorites") or [])]
    session.pop("guest_favorites", None)
    if not saved or not user.is_seeker:
        return 0
    existing = {f.room_id for f in user.favorites.all() if f.room_id}
    added = 0
    for pid in saved:
        prop = db.session.get(Property, pid)
        if prop is None:
            continue
        room = prop.reservable_room or (prop.rooms[0] if prop.rooms else None)
        if room is None or room.id in existing:
            continue
        db.session.add(Favorite(user_id=user.id, property_id=prop.id, room_id=room.id))
        existing.add(room.id)
        added += 1
    return added


def _safe_next(target: str | None) -> str | None:
    """Only allow same-host relative redirect targets."""
    if not target:
        return None
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return None
    return target if target.startswith("/") else None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    # The landing "Get started" button links here with ?form=1 so a visitor is
    # always shown the login form, even if a session is already active.
    if current_user.is_authenticated and request.args.get("form") != "1":
        return redirect(url_for(current_user.dashboard_endpoint))

    form = LoginForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        user = User.query.filter(db.func.lower(User.email) == email).first()

        if user is None or not user.check_password(form.password.data):
            flash("Invalid email address or password.", "error")
        elif user.status == C.USER_STATUS_PENDING:
            flash("Your account is still pending verification. Please contact the administrator.", "warning")
        elif user.status != C.USER_STATUS_ACTIVE:
            flash("This account is not active. Please contact the administrator.", "error")
        else:
            login_user(user, remember=form.remember.data)
            user.touch_login()
            _merge_guest_favorites(user)
            record_activity("login", description="Signed in to the platform.", commit=False)
            db.session.commit()
            return redirect(_safe_next(request.args.get("next")) or url_for(user.dashboard_endpoint))

    return render_template("auth/login.html", form=form)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for(current_user.dashboard_endpoint))

    form = RegistrationForm()
    if form.validate_on_submit():
        email = form.email.data.strip().lower()
        if User.query.filter(db.func.lower(User.email) == email).first():
            form.email.errors.append("An account with this email already exists.")
        else:
            role = form.role.data if form.role.data in C.SELF_REGISTERABLE_ROLES else C.ROLE_SEEKER
            user = User(
                role=role,
                email=email,
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                city=C.MUNICIPALITY,
                province=C.PROVINCE,
                status=C.USER_STATUS_ACTIVE,
                is_verified=True,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.flush()

            record_activity("register", entity_type="user", entity_id=user.id,
                            description=f"Registered as {C.ROLE_LABELS.get(role, role)}.",
                            user=user, commit=False)
            db.session.commit()
            flash("Account created successfully. You can now log in.", "success")
            return redirect(url_for("auth.login"))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    record_activity("logout", description="Signed out of the platform.", commit=False)
    db.session.commit()
    logout_user()
    return redirect(url_for("main.index"))
