"""Workflow automation.

These helpers keep the four actors in sync automatically, with no button to
press: a listing that an owner publishes is broadcast to every active seeker,
and a new room quietly refreshes that listing's availability for seekers.
Reservation routing (seeker request -> owning owner/staff) and the tenant
status notifications live with the reservation routes they belong to.
"""
from __future__ import annotations

from flask import url_for

from .. import constants as C
from ..extensions import db
from ..models import User
from .audit import notify_many


def _active_seeker_ids() -> list[int]:
    rows = (
        db.session.query(User.id)
        .filter(User.role == C.ROLE_SEEKER, User.status == C.USER_STATUS_ACTIVE)
        .all()
    )
    return [r[0] for r in rows]


def broadcast_listing(prop) -> int:
    """Notify every active seeker that a listing is now available. Commits."""
    ids = _active_seeker_ids()
    if not ids:
        return 0
    return notify_many(
        ids,
        "New rental available",
        message=f"{prop.name} in {prop.barangay} was just listed on MinglaRent.",
        category="listing",
        link=url_for("seeker.property_detail", property_id=prop.id),
    )


def broadcast_room_available(prop, room) -> int:
    """Notify every active seeker when a new room opens up in a live listing."""
    if not prop.is_active:
        return 0
    ids = _active_seeker_ids()
    if not ids:
        return 0
    return notify_many(
        ids,
        "New room available",
        message=f"Room {room.room_number} is now available at {prop.name} in {prop.barangay}.",
        category="listing",
        link=url_for("seeker.property_detail", property_id=prop.id, room_id=room.id),
    )
