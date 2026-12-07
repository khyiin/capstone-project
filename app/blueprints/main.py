"""Public pages: landing, about, explore (browse) and how-it-works."""
from __future__ import annotations

from flask import Blueprint, redirect, render_template, request, url_for
from .. import constants as C
from ..extensions import db
from ..models import Destination, Property, Room, User
from ..services.geo import haversine_km

main_bp = Blueprint("main", __name__)

HERO_IMAGE = "/static/assets/boarding_room_1.jpg"
NEAR_RADIUS_KM = 2.5


def _platform_stats() -> dict:
    rooms = Room.query.all()
    return {
        "properties": Property.query.filter_by(is_active=True).count(),
        "rooms": len(rooms),
        "available_rooms": sum(1 for room in rooms if room.is_reservable),
        "barangays": len(C.BARANGAYS),
        "destinations": Destination.query.filter_by(is_active=True).count(),
        "owners": User.query.filter_by(role=C.ROLE_OWNER).count(),
    }


def _group_by_barangay(entries) -> dict:
    groups: dict[str, list] = {}
    for entry in entries:
        groups.setdefault(entry["property"].barangay, []).append(entry)
    return {name: groups[name] for name in sorted(groups)}


@main_bp.route("/")
def index():
    atype = (request.args.get("type") or "").strip()
    barangay = (request.args.get("barangay") or "").strip()
    price_max = request.args.get("price", type=float) or 0

    query = Property.query.filter_by(is_active=True)
    if atype in C.ACCOMMODATION_TYPES:
        query = query.filter_by(accommodation_type=atype)
    if barangay in C.BARANGAYS:
        query = query.filter_by(barangay=barangay)
    # Newly added rooms are always surfaced first: the rail is ordered by the
    # room's own creation time (falling back to the property's), so a room added
    # to an older listing still appears on the landing page without any manual
    # front-end change.
    featured = []
    for prop in query.all():
        for room in prop.rooms:
            if room.is_reservable and (not price_max or float(room.monthly_price or 0) <= price_max):
                featured.append({
                    "property": prop,
                    "room": room,
                    "added": room.created_at or prop.created_at,
                })
    featured.sort(key=lambda entry: entry["added"] or entry["property"].created_at, reverse=True)
    featured = featured[:12]

    destinations = (
        Destination.query.filter_by(is_active=True)
        .order_by(Destination.category, Destination.name)
        .all()
    )
    return render_template(
        "main/index.html",
        stats=_platform_stats(),
        hero_image=HERO_IMAGE,
        featured=featured,
        destinations=destinations,
        atype=atype,
        barangay=barangay,
        price=price_max,
        has_filter=bool(atype or barangay or price_max),
    )


@main_bp.route("/about")
def about():
    # About is a section of the single scrollable landing page.
    return redirect(url_for("main.index") + "#about")


@main_bp.route("/explore")
def explore():
    atype = (request.args.get("type") or "").strip()
    barangay = (request.args.get("barangay") or "").strip()
    q = (request.args.get("q") or "").strip()
    destination_id = request.args.get("destination_id", type=int) or 0
    price_max = request.args.get("price", type=float) or 0

    query = Property.query.filter_by(is_active=True)
    if atype in C.ACCOMMODATION_TYPES:
        query = query.filter_by(accommodation_type=atype)
    if barangay in C.BARANGAYS:
        query = query.filter_by(barangay=barangay)
    props = query.order_by(Property.barangay.asc(), Property.name.asc()).all()

    destination = db.session.get(Destination, destination_id) if destination_id else None
    entries = []
    for prop in props:
        coords = prop.coords()
        if destination is not None and coords and haversine_km(coords, destination.coords()) > NEAR_RADIUS_KM:
            continue
        property_search = " ".join((prop.name or "", prop.barangay or "", prop.address_line or "", prop.description or "")).lower()
        for room in prop.rooms:
            if not room.is_reservable:
                continue
            if price_max and float(room.monthly_price or 0) > price_max:
                continue
            room_search = f"room {room.room_number} {room.floor or ''}".lower()
            if q and q.lower() not in property_search and q.lower() not in room_search:
                continue
            entries.append({"property": prop, "room": room})

    entries.sort(key=lambda entry: (
        entry["property"].name.lower(),
        entry["room"].room_number.lower(),
    ))

    return render_template(
        "main/explore.html",
        groups=_group_by_barangay(entries),
        atype=atype,
        barangay=barangay,
        q=q,
        price=price_max,
        destination=destination,
        destinations=(
            Destination.query.filter_by(is_active=True)
            .order_by(Destination.category, Destination.name)
            .all()
        ),
        total=len(entries),
    )


@main_bp.route("/how-it-works")
def how_it_works():
    # How it works is a section of the single scrollable landing page.
    return redirect(url_for("main.index") + "#how-it-works")
