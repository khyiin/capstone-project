"""Property-viewing helpers shared by the owner, staff and seeker portals."""
from __future__ import annotations

from datetime import date, timedelta

from flask import current_app, has_request_context, url_for

from .. import constants as C
from ..extensions import db
from ..models import ViewingAppointment
from .audit import notify


def _link(endpoint: str, **values) -> str:
    """Build a URL even when called outside a request (e.g. from the CLI)."""
    if has_request_context():
        return url_for(endpoint, **values)
    with current_app.test_request_context():
        return url_for(endpoint, **values)


def send_due_viewing_reminders(*, within_days: int = 1) -> int:
    """Notify the tenant, owner and staff about viewings happening soon.

    Only approved appointments whose date falls within ``within_days`` of today
    and which have not been reminded yet are handled, so the same appointment is
    never reminded twice (guarded by ``ViewingAppointment.reminder_sent``).
    Returns how many appointments were reminded; commits only when something
    changed so a plain page render stays read-only.
    """
    today = date.today()
    horizon = today + timedelta(days=max(0, within_days))
    due = (
        ViewingAppointment.query
        .filter(
            ViewingAppointment.status == C.VIEWING_APPROVED,
            ViewingAppointment.reminder_sent.is_(False),
            ViewingAppointment.scheduled_date.isnot(None),
            ViewingAppointment.scheduled_date >= today,
            ViewingAppointment.scheduled_date <= horizon,
        )
        .all()
    )
    if not due:
        return 0

    for viewing in due:
        prop_name = viewing.listing.name if viewing.listing else "your accommodation"
        when = viewing.schedule_label
        if viewing.tenant_id:
            notify(
                viewing.tenant_id,
                "Viewing reminder",
                message=f"Your property viewing of {prop_name} is scheduled for {when}.",
                category="viewing",
                link=_link("seeker.viewing_detail", viewing_id=viewing.id),
                commit=False,
            )
        if viewing.owner_id:
            notify(
                viewing.owner_id,
                "Upcoming viewing",
                message=f"A viewing of {prop_name} is scheduled for {when}.",
                category="viewing",
                link=_link("owner.viewing_detail", viewing_id=viewing.id),
                commit=False,
            )
        if viewing.assigned_staff_id:
            notify(
                viewing.assigned_staff_id,
                "Upcoming viewing",
                message=f"A viewing of {prop_name} is scheduled for {when}.",
                category="viewing",
                link=_link("staff.viewing_detail", viewing_id=viewing.id),
                commit=False,
            )
        viewing.reminder_sent = True

    db.session.commit()
    return len(due)
