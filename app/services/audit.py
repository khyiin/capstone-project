"""Audit logging and in-app notifications."""
from __future__ import annotations

from flask import has_request_context, request
from flask_login import current_user

from ..extensions import db
from ..models.operations import ActivityLog, Notification


def record_activity(action: str, *, entity_type: str | None = None, entity_id: int | None = None,
                    description: str | None = None, user=None, commit: bool = True) -> ActivityLog:
    """Append an entry to the activity log (best-effort, never raises)."""
    actor = user
    if actor is None and has_request_context() and current_user.is_authenticated:
        actor = current_user

    entry = ActivityLog(
        user_id=getattr(actor, "id", None),
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        ip_address=request.remote_addr if has_request_context() else None,
    )
    db.session.add(entry)
    if commit:
        db.session.commit()
    return entry


def notify(user_id: int, title: str, *, message: str | None = None, category: str = "general",
           link: str | None = None, commit: bool = True) -> Notification:
    """Create an in-app notification for a user."""
    note = Notification(user_id=user_id, title=title, message=message, category=category, link=link)
    db.session.add(note)
    if commit:
        db.session.commit()
    return note


def notify_many(user_ids, title: str, *, message: str | None = None, category: str = "general",
                link: str | None = None, commit: bool = True) -> int:
    created = 0
    for uid in set(u for u in user_ids if u):
        db.session.add(Notification(user_id=uid, title=title, message=message, category=category, link=link))
        created += 1
    if commit:
        db.session.commit()
    return created
