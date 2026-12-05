"""Access-control helpers.

Permissions are enforced on the server for every protected operation; hiding
navigation links is never treated as protection.
"""
from __future__ import annotations

from functools import wraps

from flask import abort, current_app, redirect, request, url_for
from flask_login import current_user

from . import constants as C


def role_required(*roles: str):
    """Allow only authenticated users whose role is in ``roles``."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login", next=request.full_path))
            if current_user.role not in roles:
                abort(403)
            if current_user.status != C.USER_STATUS_ACTIVE:
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


seeker_required = role_required(C.ROLE_SEEKER)
owner_required = role_required(C.ROLE_OWNER)
staff_required = role_required(C.ROLE_STAFF)
admin_required = role_required(C.ROLE_ADMIN)
owner_or_staff = role_required(C.ROLE_OWNER, C.ROLE_STAFF)


def permission_required(capability: str):
    """Require a specific staff permission (owners implicitly pass)."""

    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for("auth.login", next=request.full_path))
            if current_user.is_owner:
                return view(*args, **kwargs)
            if not current_user.is_staff:
                abort(403)
            perm = current_user.permission
            if not perm or not perm.allows(capability):
                abort(403)
            return view(*args, **kwargs)

        return wrapper

    return decorator


def staff_can(capability: str) -> bool:
    """True if the current staff user has ``capability`` (owners: always True)."""
    if not current_user.is_authenticated:
        return False
    if current_user.is_owner:
        return True
    if not current_user.is_staff:
        return False
    perm = current_user.permission
    return bool(perm and perm.allows(capability))


def require_ownership(obj, owner_field: str = "owner_id") -> None:
    """Abort with 403 unless the current user owns ``obj`` (admins exempt)."""
    if obj is None:
        abort(404)
    if current_user.is_admin:
        return
    if getattr(obj, owner_field, None) != current_user.id:
        abort(403)
