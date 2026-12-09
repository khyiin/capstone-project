"""Seeker / Tenant blueprint.

Covers the tenant journey: browsing affordable listings grouped by barangay,
saving favorites, comparing them side by side, sending reservations, and the
connected rental living space (overview, schedule, PayMongo payments,
notifications and profile).

Browsing and property pages are public so visitors can look around; anything
that touches a personal record requires an active seeker session, enforced on
the server via ``seeker_required``.
"""
from __future__ import annotations

import calendar as pycal
import random
from collections import OrderedDict
from datetime import date, datetime

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user
from sqlalchemy import or_

from .. import constants as C
from ..extensions import db
from ..forms import (
    CancellationForm,
    PasswordChangeForm,
    PreferenceForm,
    ProfileForm,
    ReservationForm,
    TenancyExtensionForm,
    ViewingRequestForm,
    ViewingResponseForm,
)
from ..models import (
    Amenity,
    Announcement,
    AnnouncementRecipient,
    Destination,
    Favorite,
    Message,
    Notification,
    Payment,
    PaymentTransaction,
    Property,
    PropertyStaff,
    RentalAgreement,
    Reservation,
    Review,
    Room,
    TenancyExtension,
    TenantPreference,
    TenantPreferredAmenity,
    TenantPreferredPolicy,
    ViewingAppointment,
)
from ..security import seeker_required
from ..services.audit import notify, record_activity
from ..services.geo import haversine_km, travel_label
from ..services.matching import build_criteria, evaluate as evaluate_suitability
from ..services.paymongo import PayMongoClient, PayMongoError
from ..services.viewings import send_due_viewing_reminders

seeker_bp = Blueprint("seeker", __name__, url_prefix="/seeker")

POLICY_KEYS = {flag for flag, _label in C.POLICY_FLAGS}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _to_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _layout() -> str:
    """Dashboard shell for signed-in seekers, otherwise the public shell."""
    if current_user.is_authenticated and current_user.is_seeker:
        return "layouts/seeker.html"
    return "layouts/public.html"


def _preference(user) -> TenantPreference | None:
    """The seeker's saved default preference, if any."""
    if user is not None and getattr(user, "is_authenticated", False):
        return TenantPreference.query.filter_by(user_id=user.id).first()
    return None


def _gender_restriction_message(prop, gender: str | None) -> str | None:
    """Return a human-readable block reason if the seeker's gender does not
    match the property's occupant-gender policy, otherwise ``None``.

    The restriction is read from the property-level policy flags that apply to
    every room in the listing. Seekers without a registered gender cannot be
    verified against a gender-restricted room and are asked to set it first.
    """
    g = (gender or "").strip().lower()
    if getattr(prop, "female_occupants_only", False):
        if g == "male":
            return "This room is for female occupants only. You cannot reserve it with a male account."
        if not g:
            return "This room is for female occupants only. Set your gender in your profile to continue."
    if getattr(prop, "male_occupants_only", False):
        if g == "female":
            return "This room is for male occupants only. You cannot reserve it with a female account."
        if not g:
            return "This room is for male occupants only. Set your gender in your profile to continue."
    return None


def _active_agreement(user) -> RentalAgreement | None:
    return RentalAgreement.query.filter_by(tenant_id=user.id, status=C.AGREEMENT_ACTIVE).first()


def _tenant_payments(user) -> list[Payment]:
    return Payment.query.filter_by(tenant_id=user.id).order_by(Payment.due_date.desc()).all()


def _new_reference() -> str:
    """Generate a unique, human-readable reservation reference code."""
    for _ in range(20):
        code = f"RES-{datetime.utcnow():%y%m%d}-{random.randint(1000, 9999)}"
        if not Reservation.query.filter_by(reference_code=code).first():
            return code
    return f"RES-{datetime.utcnow():%y%m%d%H%M%S}"


def _safe_redirect(target: str | None, fallback: str) -> str:
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return fallback


def _distance_rows(prop, limit: int = 10) -> list[dict]:
    """Key destinations near a property, each with distance and travel time.

    Every active destination is listed (nearest first) so the room information
    page always shows the same set of key destinations with their estimated
    distance and travel time, whether or not the seeker has saved any preferred
    destinations of their own.
    """
    origin = prop.coords()
    if not origin:
        return []
    rows = []
    for dest in Destination.query.filter_by(is_active=True).all():
        if not dest.coords():
            continue
        km = haversine_km(origin, dest.coords())
        rows.append({"destination": dest, "km": km, "travel": travel_label(km)})
    rows.sort(key=lambda r: r["km"])
    return rows[:limit]


def _browse(args, user) -> dict:
    """Build the grouped listing view shared by the overview and search pages.

    Two signals drive the suitability score: the seeker's **saved default
    preference** and the **filters selected for the current search**. They are
    merged by :func:`build_criteria`; the saved preference never hides a
    listing on its own, so a seeker who only filters by location or budget
    still gets meaningful results.
    """
    destinations = Destination.query.filter_by(is_active=True).order_by(Destination.name).all()

    q = (args.get("q") or "").strip()
    barangay = (args.get("barangay") or "").strip()
    atype = (args.get("accommodation_type") or "").strip()
    min_price = _to_float(args.get("min_price"))
    max_price = _to_float(args.get("max_price"))
    capacity = _to_int(args.get("room_capacity"))
    destination_id = _to_int(args.get("destination_id")) or 0
    max_km = _to_float(args.get("max_distance_km"))
    ignore_pref = args.get("ignore_pref") == "1"

    query = Property.query.filter_by(is_active=True)
    if barangay in C.BARANGAYS:
        query = query.filter(Property.barangay == barangay)
    if atype in C.ACCOMMODATION_TYPES:
        query = query.filter(Property.accommodation_type == atype)

    # A "search" is an explicit action: the seeker clicking the Search / Apply
    # filters button. Clicking accommodation-category pills or browsing by
    # barangay is NOT a search, so suitability scores stay hidden. The hidden
    # ``search=1`` field is only present on the explicit search form.
    has_searched = args.get("search") == "1"

    destination = db.session.get(Destination, destination_id) if destination_id else None

    # Saved preferences are default recommendations, not requirements: combine
    # them with the current search filters to build a single matching profile.
    pref = _preference(user) if (has_searched and not ignore_pref) else None
    criteria = None
    if has_searched:
        criteria = build_criteria(pref, {
            "min_price": args.get("min_price"),
            "max_price": args.get("max_price"),
            "accommodation_type": atype,
            "barangay": barangay,
            "destination": destination,
            "room_capacity": capacity,
        })
        # Only score when there is something to match (saved preferences or
        # entered search criteria). An empty search must never show scores.
        if criteria is not None and not criteria.has_signal:
            criteria = None

    entries: list[dict] = []
    for prop in query.all():
        if destination is not None and prop.coords():
            dist = haversine_km(prop.coords(), destination.coords())
            if max_km is not None and dist > max_km:
                continue
        property_search = " ".join((
            prop.name or "",
            prop.description or "",
            prop.barangay or "",
            prop.address_line or "",
        )).lower()
        for room in prop.rooms:
            if not room.is_reservable:
                continue
            if capacity and room.capacity < capacity:
                continue
            price = float(room.monthly_price or 0)
            if max_price is not None and price > max_price:
                continue
            if min_price is not None and price < min_price:
                continue
            room_search = f"room {room.room_number} {room.floor or ''}".lower()
            if q and q.lower() not in property_search and q.lower() not in room_search:
                continue
            entries.append({
                "property": prop,
                "room": room,
                "score": evaluate_suitability(prop, criteria) if criteria is not None else None,
            })

    entries.sort(key=lambda item: (
        (item["property"].name or "").lower(),
        (item["room"].room_number or "").lower(),
    ))

    # Top recommendations: the strongest matches, ranked highest score first.
    top_recommendations = sorted(
        (entry for entry in entries if entry["score"]),
        key=lambda entry: entry["score"].percentage,
        reverse=True,
    )[:4]
    recommended_room_ids = {entry["room"].id for entry in top_recommendations}

    groups: "OrderedDict[str, list[dict]]" = OrderedDict()
    for entry in entries:
        # A room featured in Top Recommendations must not appear again in the
        # grouped results below, so each room is shown exactly once.
        if entry["room"].id in recommended_room_ids:
            continue
        groups.setdefault(entry["property"].barangay, []).append(entry)
    groups = OrderedDict(sorted(groups.items(), key=lambda item: (item[0] or "").lower()))

    filters = {
        "q": q,
        "barangay": barangay,
        "accommodation_type": atype,
        "min_price": args.get("min_price") or "",
        "max_price": args.get("max_price") or "",
        "room_capacity": args.get("room_capacity") or "",
        "destination_id": destination_id,
        "max_distance_km": args.get("max_distance_km") or "",
    }

    # Top recommendations: the strongest matches, ranked highest score first.
    top_recommendations = sorted(
        (entry for entry in entries if entry["score"]),
        key=lambda entry: entry["score"].percentage,
        reverse=True,
    )[:4]

    return {
        "groups": groups,
        "filters": filters,
        "destinations": destinations,
        "destination": destination,
        "total": len(entries),
        "pref": pref,
        "ignore_pref": ignore_pref,
        "has_searched": has_searched,
        "top_recommendations": top_recommendations,
        "scores": {entry["room"].id: entry["score"] for entry in entries if entry["score"]},
    }


def _submitted_search_scores(user) -> dict:
    """Suitability scores for the rooms belonging to the seeker's most recent
    submitted search, keyed by room id.

    The suitability score is an aid for a *submitted search*, so it may only be
    shown for a room the seeker actually reached through those search results.
    The score is rebuilt from the search context stored when the search was run;
    without that context (general browsing, category pills, barangay browsing
    or favorites) the mapping is empty, so no score can be resolved.
    """
    context = session.get("search_context")
    if not context:
        return {}
    args = dict(context.get("filters") or {})
    args["search"] = "1"
    if context.get("ignore_pref"):
        args["ignore_pref"] = "1"
    ctx = _browse(args, user)
    if not ctx.get("has_searched"):
        return {}
    return ctx.get("scores", {})


# ---------------------------------------------------------------------------
# Overview / browsing
# ---------------------------------------------------------------------------
@seeker_bp.route("/")
@seeker_required
def dashboard():
    """The seeker home is the Discover page; there is no separate overview."""
    return redirect(url_for("seeker.search"))


@seeker_bp.route("/search")
def search():
    user = current_user if (current_user.is_authenticated and current_user.is_seeker) else None
    ctx = _browse(request.args, user)
    # Remember the submitted search so a room opened from these results can be
    # matched back to the search that produced it. Plain browsing never writes
    # this key, so the suitability score stays hidden everywhere else.
    if ctx["has_searched"]:
        session["search_context"] = {
            "filters": ctx["filters"],
            "ignore_pref": ctx["ignore_pref"],
        }
    return render_template("seeker/browse.html", layout=_layout(), **ctx)


# ---------------------------------------------------------------------------
# Favorites & comparison
# ---------------------------------------------------------------------------
@seeker_bp.route("/favorites")
def favorites():
    """Saved rooms. Seekers see their own account favorites; visitors see the
    places they shortlisted before signing up."""
    if current_user.is_authenticated and current_user.is_seeker:
        # Only the exact rooms the signed-in seeker saved are shown. Favorites
        # are scoped by ``user_id`` so one seeker can never see another's list.
        grouped: "OrderedDict[int, dict]" = OrderedDict()
        for fav in current_user.favorites.all():
            prop = fav.listing
            if prop is None or not prop.is_active:
                continue
            # Rows saved before room-level favorites existed (room_id NULL) fall
            # back to the property's default room so nothing is silently lost.
            room = fav.room or prop.reservable_room
            if room is None:
                continue
            section = grouped.setdefault(prop.id, {"property": prop, "rooms": []})
            if all(r.id != room.id for r in section["rooms"]):
                section["rooms"].append(room)

        sections = list(grouped.values())
        sections.sort(key=lambda s: ((s["property"].barangay or "").lower(), (s["property"].name or "").lower()))
        for section in sections:
            section["rooms"].sort(key=lambda r: (r.room_number or "").lower())

        return render_template(
            "seeker/favorites.html",
            properties=[s["property"] for s in sections],
            sections=sections,
            total_rooms=sum(len(s["rooms"]) for s in sections),
        )

    saved = [int(pid) for pid in (session.get("guest_favorites") or [])]
    props = [p for pid in saved if (p := db.session.get(Property, pid)) and p.is_active]
    props.sort(key=lambda p: ((p.barangay or "").lower(), (p.name or "").lower()))
    return render_template("main/guest_favorites.html", properties=props)


@seeker_bp.route("/property/<int:property_id>/favorite", methods=["POST"])
def toggle_favorite(property_id):
    """Save or remove a room. Visitors may shortlist without an account; the
    saved places are merged into their favorites when they sign up or log in.

    Seekers save individual rooms, so the comparison picker only ever offers the
    rooms that seeker actually hearted. The room must belong to the property in
    the URL, so a tampered ``room_id`` cannot attach a foreign room.
    """
    prop = db.session.get(Property, property_id)
    if prop is None or not prop.is_active:
        abort(404)

    room = None
    room_id = _to_int(request.form.get("room_id"))
    if room_id:
        candidate = db.session.get(Room, room_id)
        if candidate is not None and candidate.property_id == prop.id:
            room = candidate

    if not current_user.is_authenticated:
        saved = {int(pid) for pid in (session.get("guest_favorites") or [])}
        if prop.id in saved:
            saved.discard(prop.id)
            flash(f"Removed {prop.name} from your saved places.", "info")
        else:
            saved.add(prop.id)
            flash(
                f"Saved {prop.name}. Log in or create a free account to send a reservation request "
                "\u2014 your saved places will be waiting in your favorites.",
                "success",
            )
        session["guest_favorites"] = sorted(saved)
    elif current_user.is_seeker:
        label = f"{prop.name} \u00b7 Room {room.room_number}" if room is not None else prop.name
        if room is not None:
            existing = Favorite.query.filter_by(user_id=current_user.id, room_id=room.id).first()
        else:
            existing = Favorite.query.filter_by(user_id=current_user.id, property_id=prop.id, room_id=None).first()
        if existing:
            db.session.delete(existing)
            flash(f"Removed {label} from your favorites.", "info")
        else:
            db.session.add(Favorite(user_id=current_user.id, property_id=prop.id, room_id=room.id if room else None))
            flash(f"Saved {label} to your favorites.", "success")
        db.session.commit()
    else:
        flash("Only seeker accounts can save places to favorites.", "warning")

    fallback = url_for("main.explore")
    return redirect(_safe_redirect(request.form.get("next") or request.referrer, fallback))


@seeker_bp.route("/compare")
@seeker_required
def compare_page():
    raw = request.args.get("ids", "")
    ids: list[int] = []
    for token in raw.split(","):
        value = _to_int(token.strip())
        if value and value not in ids:
            ids.append(value)
    ids = ids[:3]

    # Only the seeker's own favorites may be compared.
    favorite_ids = {f.property_id for f in current_user.favorites.all()}
    properties = [db.session.get(Property, pid) for pid in ids if pid in favorite_ids]
    properties = [p for p in properties if p is not None and p.is_active]

    pref = _preference(current_user)

    items = []
    for prop in properties:
        cheapest_room = None
        cheapest_price = None
        for r in prop.rooms:
            price = float(r.monthly_price or 0)
            if price > 0 and (cheapest_price is None or price < cheapest_price):
                cheapest_price = price
                cheapest_room = r
        cheapest = cheapest_price or float(prop.monthly_price or 0)

        amenity_names = sorted(a.name for a in prop.amenities)
        amenity_icons = {a.name: (a.icon or "check") for a in prop.amenities}

        items.append({
            "property": prop,
            "amenities": amenity_names,
            "amenity_icons": amenity_icons,
            "cheapest": cheapest,
            "cheapest_room": cheapest_room,
            "available_rooms": prop.available_rooms,
            "policy_allowed": prop.policy_allowed,
            "policy_restricted": prop.policy_restricted,
        })

    all_amenities = sorted({name for item in items for name in item["amenities"]})

    return render_template(
        "seeker/compare.html",
        layout="layouts/seeker.html",
        items=items,
        all_amenities=all_amenities,
        pref=pref,
    )


@seeker_bp.route("/compare-rooms")
@seeker_required
def compare_rooms():
    """Side-by-side comparison of individual rooms drawn from the seeker's
    saved favorites. Every figure shown is read straight from the database."""
    # The compare form posts one ``room_ids`` param per checked box (and the
    # "Remove" links pass a comma-separated value), so read every value.
    raw_values = request.args.getlist("room_ids") or [request.args.get("room_ids", "")]
    ids: list[int] = []
    for raw in raw_values:
        for token in str(raw).split(","):
            value = _to_int(token.strip())
            if value and value not in ids:
                ids.append(value)
    ids = ids[:4]

    # Only the exact rooms this seeker saved may be compared — never trust room
    # ids coming from the client, and never widen to every room of a saved
    # property (that would surface rooms the seeker never favorited).
    allowed_room_ids: set[int] = set()
    for fav in current_user.favorites.all():
        if fav.room_id:
            allowed_room_ids.add(fav.room_id)
        elif fav.listing is not None and fav.listing.reservable_room is not None:
            allowed_room_ids.add(fav.listing.reservable_room.id)

    pref = _preference(current_user)
    criteria = build_criteria(pref) if pref is not None else None

    items = []
    for room_id in ids:
        room = db.session.get(Room, room_id)
        if room is None or room.id not in allowed_room_ids:
            continue
        prop = room.listing
        if prop is None or not prop.is_active:
            continue
        photo = room.photos[0].url if room.photos else prop.primary_photo
        items.append({
            "property": prop,
            "room": room,
            "photo": photo,
            "price": float(room.monthly_price or 0),
            "capacity": room.capacity,
            "open_slots": room.open_slots,
            "floor": room.floor,
            "availability": room.availability_label,
            "amenities": sorted(a.name for a in prop.amenities),
            "amenity_icons": {a.name: (a.icon or "check") for a in prop.amenities},
            "policy_allowed": prop.policy_allowed,
            "policy_restricted": prop.policy_restricted,
            "description": (room.description or prop.description or "").strip(),
            "score": evaluate_suitability(prop, criteria) if criteria is not None else None,
        })

    all_amenities = sorted({name for item in items for name in item["amenities"]})
    all_policy_labels = sorted({
        label
        for item in items
        for label in (item["policy_allowed"] + item["policy_restricted"])
    })

    return render_template(
        "seeker/compare_rooms.html",
        layout="layouts/seeker.html",
        items=items,
        all_amenities=all_amenities,
        all_policy_labels=all_policy_labels,
        pref=pref,
    )


# ---------------------------------------------------------------------------
# Property detail
# ---------------------------------------------------------------------------
@seeker_bp.route("/property/<int:property_id>", defaults={"room_id": None})
@seeker_bp.route("/property/<int:property_id>/room/<int:room_id>")
def property_detail(property_id, room_id):
    prop = db.session.get(Property, property_id)
    if prop is None or not prop.is_active:
        abort(404)

    if room_id is not None:
        room = db.session.get(Room, room_id)
        if room is None or room.property_id != prop.id:
            abort(404)
    else:
        room = prop.reservable_room or next(iter(prop.rooms), None)

    pref = _preference(current_user) if (current_user.is_authenticated and current_user.is_seeker) else None
    available_rooms = [r for r in prop.rooms if r.is_reservable]

    # The suitability score is tied to a submitted search: it is shown only when
    # the seeker arrived here from those search results, and only for a room that
    # actually belongs to them. Arriving via general browsing, category pills,
    # barangay browsing or favorites leaves ``from_search`` unset, so the score
    # cannot appear through any other path.
    from_search = request.args.get("from_search") == "1"
    search_scores = _submitted_search_scores(current_user) if from_search else {}
    score = search_scores.get(room.id) if room is not None else None

    form = ReservationForm()
    # Default to a single slot. A seeker explicitly chooses how many of the
    # room's remaining slots they need, so approving a request only consumes the
    # occupants actually asked for instead of the whole room. A saved default
    # preference is honoured only when it still fits the room's open slots.
    default_occupants = 1
    if pref and pref.occupants:
        wanted = max(1, int(pref.occupants))
        if room is None or wanted <= room.open_slots:
            default_occupants = wanted
    form.occupants.data = default_occupants

    other_rooms = sorted(
        [sibling for sibling in prop.rooms if (room is None or sibling.id != room.id) and sibling.is_reservable],
        key=lambda sibling: sibling.room_number.lower(),
    )
    other_room_scores = {
        item.id: search_scores[item.id] for item in other_rooms if item.id in search_scores
    }

    # Reviews come only from real submissions by tenants who rented here; the
    # template shows a "No reviews yet" state until one exists.
    reviews = (
        Review.query.filter_by(property_id=prop.id, status=C.REVIEW_PUBLISHED)
        .order_by(Review.created_at.desc())
        .all()
    )
    review_average = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else None

    similar = (
        Property.query.filter(Property.id != prop.id, Property.is_active.is_(True))
        .filter(or_(Property.accommodation_type == prop.accommodation_type, Property.barangay == prop.barangay))
        .limit(3)
        .all()
    )

    already_reserved = False
    gender_restricted = False
    if current_user.is_authenticated and current_user.is_seeker and room is not None:
        already_reserved = (
            Reservation.query.filter_by(tenant_id=current_user.id, property_id=prop.id, room_id=room.id)
            .filter(Reservation.status.in_((C.RESERVATION_PENDING, C.RESERVATION_APPROVED)))
            .first()
            is not None
        )
        gender_restricted = _gender_restriction_message(prop, current_user.gender) is not None

    return render_template(
        "seeker/property_detail.html",
        layout=_layout(),
        prop=prop,
        available_rooms=available_rooms,
        room=room,
        other_rooms=other_rooms,
        other_room_scores=other_room_scores,
        form=form,
        viewing_form=ViewingRequestForm(),
        similar=similar,
        distances=_distance_rows(prop),
        already_reserved=already_reserved,
        gender_restricted=gender_restricted,
        score=score,
        from_search=from_search,
        reviews=reviews,
        review_average=review_average,
        owner=prop.owner,
        maps_enabled=bool(current_app.config.get("GOOGLE_MAPS_API_KEY")),
    )


# ---------------------------------------------------------------------------
# Default preference
# ---------------------------------------------------------------------------
@seeker_bp.route("/preferences", methods=["GET", "POST"])
@seeker_required
def preferences():
    pref = TenantPreference.query.filter_by(user_id=current_user.id).first()
    form = PreferenceForm(obj=pref)

    if form.validate_on_submit():
        action = (request.form.get("action") or "save").strip()
        if pref is None:
            pref = TenantPreference(user_id=current_user.id)
            db.session.add(pref)
            db.session.flush()

        if action == "clear":
            for link in (
                list(pref.preferred_amenities)
                + list(pref.preferred_policies)
                + list(pref.preferred_barangays)
                + list(pref.preferred_destinations)
            ):
                db.session.delete(link)
            pref.budget_min = 0
            pref.budget_max = 0
            pref.accommodation_type = None
            pref.room_capacity = None
            pref.occupants = 1
            pref.move_in_date = None
            pref.stay_duration_months = None
            pref.stay_reason = None
            pref.gender_preference = None
            pref.notes = None
            db.session.flush()
            record_activity("clear_preferences", entity_type="tenant_preference", entity_id=pref.id,
                            description="Cleared all default preferences.", commit=False)
            db.session.commit()
            flash("All default preferences cleared. They are no longer used in matching.", "success")
            return redirect(url_for("seeker.preferences"))

        pref.budget_min = 0
        pref.budget_max = 0
        pref.accommodation_type = None
        pref.occupants = 1

        for link in list(pref.preferred_amenities):
            db.session.delete(link)
        for link in list(pref.preferred_policies):
            db.session.delete(link)
        db.session.flush()

        for amenity_id in request.form.getlist("amenities", type=int):
            db.session.add(TenantPreferredAmenity(preference_id=pref.id, amenity_id=amenity_id))
        selected_policies = set(request.form.getlist("policies")) & POLICY_KEYS
        for first, second in C.POLICY_EXCLUSIVE_PAIRS:
            if first in selected_policies and second in selected_policies:
                selected_policies.discard(second)
        for flag in selected_policies:
            db.session.add(TenantPreferredPolicy(preference_id=pref.id, policy=flag))

        record_activity("update_preferences", entity_type="tenant_preference", entity_id=pref.id,
                        description="Updated default preference.", commit=False)
        db.session.commit()
        flash("Default preference saved. Every search now includes these facilities and policies.", "success")
        return redirect(url_for("seeker.preferences"))

    amenities = Amenity.query.order_by(Amenity.category, Amenity.name).all()
    grouped_amenities: dict[str, list] = {}
    for amenity in amenities:
        grouped_amenities.setdefault(amenity.category or "Other", []).append(amenity)

    return render_template(
        "seeker/preferences.html",
        form=form,
        pref=pref,
        grouped_amenities=grouped_amenities,
        policy_flags=C.POLICY_FLAGS,
        selected_amenities=pref.amenity_ids if pref else set(),
        selected_policies=pref.policy_names if pref else set(),
    )


# ---------------------------------------------------------------------------
# Reservations
# ---------------------------------------------------------------------------
@seeker_bp.route("/reservations")
@seeker_required
def reservations():
    send_due_viewing_reminders()
    status = (request.args.get("status") or "").strip()
    query = current_user.reservations
    if status in C.RESERVATION_STATUSES:
        query = query.filter_by(status=status)
    items = query.order_by(Reservation.created_at.desc()).all()
    counts = {s: current_user.reservations.filter_by(status=s).count() for s in C.RESERVATION_STATUSES}
    # The tenant's current tenancy (if any) and their latest viewing requests,
    # so the dashboard can show reservation, tenancy and viewing status together.
    agreement = (
        RentalAgreement.query.filter_by(tenant_id=current_user.id)
        .order_by(RentalAgreement.created_at.desc())
        .first()
    )
    viewings = (
        ViewingAppointment.query.filter_by(tenant_id=current_user.id)
        .order_by(ViewingAppointment.created_at.desc())
        .limit(5)
        .all()
    )
    return render_template(
        "seeker/reservations.html",
        reservations=items,
        status=status,
        counts=counts,
        agreement=agreement,
        viewings=viewings,
    )


@seeker_bp.route("/reservations/<int:reservation_id>")
@seeker_required
def reservation_detail(reservation_id):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.tenant_id != current_user.id:
        abort(404)
    thread = (
        Message.query.filter_by(reservation_id=reservation.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    changed = False
    for message in thread:
        if message.recipient_id == current_user.id and not message.is_read:
            message.is_read = True
            message.read_at = datetime.utcnow()
            changed = True
    if changed:
        db.session.commit()
    return render_template(
        "seeker/reservation_detail.html",
        reservation=reservation,
        thread=thread,
        cancel_form=CancellationForm(),
    )


@seeker_bp.route("/reservations/<int:reservation_id>/message", methods=["POST"])
@seeker_required
def reservation_message(reservation_id):
    """Reply to the property team on a reservation thread."""
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.tenant_id != current_user.id:
        abort(404)
    body = (request.form.get("body") or "").strip()
    if len(body) < 2:
        flash("Write a message before sending.", "error")
        return redirect(url_for("seeker.reservation_detail", reservation_id=reservation.id))

    # The seeker's reply goes to the property owner, who routes it to staff.
    recipient_id = reservation.listing.owner_id
    db.session.add(Message(
        sender_id=current_user.id, recipient_id=recipient_id,
        reservation_id=reservation.id, property_id=reservation.property_id,
        subject=f"Reservation {reservation.reference_code}",
        category=C.MESSAGE_INQUIRY, body=body,
    ))
    notify(recipient_id, f"Message from {current_user.short_name}",
           message=body[:140], category="message",
           link=url_for("owner.reservation_detail", reservation_id=reservation.id), commit=False)
    record_activity("message_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=f"Messaged the property team about {reservation.reference_code}.", commit=False)
    db.session.commit()
    flash("Your message was sent to the property team.", "success")
    return redirect(url_for("seeker.reservation_detail", reservation_id=reservation.id))


@seeker_bp.route("/property/<int:property_id>/reserve", defaults={"room_id": None}, methods=["POST"])
@seeker_bp.route("/property/<int:property_id>/room/<int:room_id>/reserve", methods=["POST"])
@seeker_required
def reservation_create(property_id, room_id):
    prop = db.session.get(Property, property_id)
    if prop is None or not prop.is_active:
        abort(404)

    room = db.session.get(Room, room_id) if room_id is not None else prop.reservable_room
    if room is not None and room.property_id != prop.id:
        abort(404)
    form = ReservationForm()

    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("seeker.property_detail", property_id=prop.id, room_id=room.id if room else None))

    if room is None or not room.is_reservable:
        flash("This room is no longer available. Please choose another room in the same property.", "error")
        return redirect(url_for("seeker.property_detail", property_id=prop.id, room_id=room.id if room else None))

    # Gender-based restrictions are enforced from the room's property policies.
    gender_block = _gender_restriction_message(prop, current_user.gender)
    if gender_block:
        flash(gender_block, "error")
        return redirect(url_for("seeker.property_detail", property_id=prop.id, room_id=room.id))

    if form.occupants.data > room.open_slots:
        flash(f"Room {room.room_number} has {room.open_slots} open slot(s) remaining.", "error")
        return redirect(url_for("seeker.property_detail", property_id=prop.id, room_id=room.id))

    reservation = Reservation(
        reference_code=_new_reference(),
        tenant_id=current_user.id,
        property_id=prop.id,
        room_id=room.id,
        accommodation_type=prop.accommodation_type,
        occupants=form.occupants.data,
        move_in_date=form.move_in_date.data,
        stay_duration_months=form.parsed_stay_months,
        contact_phone=form.contact_phone.data.strip(),
        message=(form.message.data or "").strip() or None,
        status=C.RESERVATION_PENDING,
    )
    db.session.add(reservation)
    db.session.flush()

    record_activity("create_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=f"Requested to reserve {prop.name} ({reservation.reference_code}).", commit=False)
    notify(prop.owner_id, "New reservation request",
           message=f"{current_user.full_name} requested {prop.name} ({reservation.reference_code}).",
           category="reservation", link=url_for("owner.reservations"), commit=False)
    db.session.commit()

    flash("Reservation request sent. The owner or staff will review it shortly.", "success")
    return redirect(url_for("seeker.reservation_detail", reservation_id=reservation.id))


@seeker_bp.route("/reservations/<int:reservation_id>/cancel", methods=["POST"])
@seeker_required
def reservation_cancel(reservation_id):
    reservation = db.session.get(Reservation, reservation_id)
    if reservation is None or reservation.tenant_id != current_user.id:
        abort(404)

    form = CancellationForm()
    if not form.validate_on_submit():
        flash("Could not process the cancellation.", "error")
        return redirect(url_for("seeker.reservation_detail", reservation_id=reservation.id))

    if reservation.status not in (C.RESERVATION_PENDING, C.RESERVATION_APPROVED):
        flash("This reservation can no longer be cancelled.", "warning")
        return redirect(url_for("seeker.reservation_detail", reservation_id=reservation.id))

    was_approved = reservation.status == C.RESERVATION_APPROVED
    reservation.status = C.RESERVATION_CANCELLED
    reservation.decision_note = (form.reason.data or "").strip() or "Cancelled by the tenant."
    # Cancelling an approved reservation must free its slots so the room's
    # remaining availability is restored for other seekers immediately.
    if was_approved:
        reservation.release_tenancy()
    record_activity("cancel_reservation", entity_type="reservation", entity_id=reservation.id,
                    description=f"Cancelled reservation {reservation.reference_code}.", commit=False)
    notify(reservation.listing.owner_id, "Reservation cancelled",
           message=f"{current_user.full_name} cancelled {reservation.reference_code}.",
           category="reservation", link=url_for("owner.reservations"), commit=False)
    db.session.commit()
    flash("Reservation cancelled.", "info")
    return redirect(url_for("seeker.reservations"))


# ---------------------------------------------------------------------------
# Property viewings
#
# A viewing appointment is completely separate from a reservation: it never
# creates a reservation, reserves a slot or changes room capacity. It simply
# books time to visit. Statuses: Pending -> Approved -> Completed, or Cancelled.
# ---------------------------------------------------------------------------
def _viewing_or_404(viewing_id: int) -> ViewingAppointment:
    viewing = db.session.get(ViewingAppointment, viewing_id)
    if viewing is None or viewing.tenant_id != current_user.id:
        abort(404)
    return viewing


def _new_viewing_reference() -> str:
    for _ in range(20):
        code = f"VW-{datetime.utcnow():%y%m%d}-{random.randint(1000, 9999)}"
        if not ViewingAppointment.query.filter_by(reference_code=code).first():
            return code
    return f"VW-{datetime.utcnow():%Y%m%d%H%M%S}"


def _notify_viewing_staff(prop: Property, title: str, message: str, *, link: str) -> None:
    """Notify every staff member assigned to the property (no duplicates)."""
    rows = db.session.query(PropertyStaff.staff_id).filter_by(property_id=prop.id).all()
    for (staff_id,) in rows:
        notify(staff_id, title, message=message, category="viewing", link=link, commit=False)


@seeker_bp.route("/property/<int:property_id>/viewing", defaults={"room_id": None}, methods=["POST"])
@seeker_bp.route("/property/<int:property_id>/room/<int:room_id>/viewing", methods=["POST"])
@seeker_required
def viewing_request(property_id, room_id):
    prop = db.session.get(Property, property_id)
    if prop is None or not prop.is_active:
        abort(404)
    room = db.session.get(Room, room_id) if room_id is not None else None
    if room is not None and room.property_id != prop.id:
        abort(404)
    back = url_for("seeker.property_detail", property_id=prop.id, room_id=room.id if room else None)

    form = ViewingRequestForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(back)

    existing = (
        ViewingAppointment.query.filter_by(tenant_id=current_user.id, property_id=prop.id)
        .filter(ViewingAppointment.status.in_((C.VIEWING_PENDING, C.VIEWING_APPROVED)))
        .first()
    )
    if existing is not None:
        flash("You already have an open viewing request for this property.", "warning")
        return redirect(url_for("seeker.viewing_detail", viewing_id=existing.id))

    viewing = ViewingAppointment(
        reference_code=_new_viewing_reference(),
        tenant_id=current_user.id,
        property_id=prop.id,
        room_id=room.id if room else None,
        owner_id=prop.owner_id,
        preferred_date=form.preferred_date.data,
        preferred_time=form.preferred_time.data,
        message=(form.message.data or "").strip() or None,
        status=C.VIEWING_PENDING,
    )
    db.session.add(viewing)
    db.session.flush()
    record_activity("request_viewing", entity_type="viewing", entity_id=viewing.id,
                    description=f"Requested a viewing of {prop.name} ({viewing.reference_code}).", commit=False)
    notify(prop.owner_id, "New property viewing request",
           message=f"{current_user.full_name} requested to view {prop.name} on {viewing.schedule_label}.",
           category="viewing", link=url_for("owner.viewing_detail", viewing_id=viewing.id), commit=False)
    _notify_viewing_staff(prop, "New property viewing request",
                          f"{current_user.full_name} requested to view {prop.name} on {viewing.schedule_label}.",
                          link=url_for("staff.viewing_detail", viewing_id=viewing.id))
    db.session.commit()
    flash("Viewing request sent. The property team will confirm your schedule.", "success")
    return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))


@seeker_bp.route("/viewings")
@seeker_required
def viewings():
    send_due_viewing_reminders()
    status = (request.args.get("status") or "").strip()
    query = ViewingAppointment.query.filter_by(tenant_id=current_user.id)
    if status in C.VIEWING_STATUSES:
        query = query.filter(ViewingAppointment.status == status)
    items = query.order_by(ViewingAppointment.preferred_date.desc(), ViewingAppointment.preferred_time.desc()).all()
    counts = {
        s: ViewingAppointment.query.filter_by(tenant_id=current_user.id, status=s).count()
        for s in C.VIEWING_STATUSES
    }
    return render_template(
        "seeker/viewings.html",
        layout=_layout(),
        viewings=items,
        status=status,
        counts=counts,
        viewing_status_labels=C.VIEWING_STATUS_LABELS,
    )


@seeker_bp.route("/viewings/<int:viewing_id>")
@seeker_required
def viewing_detail(viewing_id):
    viewing = _viewing_or_404(viewing_id)
    return render_template(
        "seeker/viewing_detail.html",
        layout=_layout(),
        viewing=viewing,
        response_form=ViewingResponseForm(),
        cancellation_form=CancellationForm(),
    )


@seeker_bp.route("/viewings/<int:viewing_id>/respond", methods=["POST"])
@seeker_required
def viewing_respond(viewing_id):
    """The tenant accepts or declines a suggested alternative schedule."""
    viewing = _viewing_or_404(viewing_id)
    form = ViewingResponseForm()
    if not form.validate_on_submit():
        flash("Could not process your response.", "error")
        return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))

    if not viewing.has_alternative:
        flash("There is no suggested schedule awaiting your response.", "warning")
        return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))

    action = form.action.data
    note = (form.note.data or "").strip() or None
    if action == "accept":
        viewing.scheduled_date = viewing.alternative_date
        viewing.scheduled_time = viewing.alternative_time
        viewing.status = C.VIEWING_APPROVED
        viewing.alternative_date = None
        viewing.alternative_time = None
        viewing.alternative_note = None
        title = "Viewing schedule accepted"
        message = (f"{current_user.short_name} accepted the new viewing schedule for {viewing.listing.name}: "
                   f"{viewing.schedule_label}.")
        flash("You accepted the new viewing schedule.", "success")
    elif action == "decline":
        viewing.alternative_date = None
        viewing.alternative_time = None
        viewing.alternative_note = None
        viewing.decision_note = note or "Tenant declined the suggested schedule."
        title = "Viewing schedule declined"
        message = f"{current_user.short_name} declined the suggested viewing schedule for {viewing.listing.name}."
        flash("You declined the suggested schedule. The property team will follow up.", "info")
    else:
        flash("Choose whether to accept or decline.", "error")
        return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))

    notify(viewing.owner_id, title, message=message, category="viewing",
           link=url_for("owner.viewing_detail", viewing_id=viewing.id), commit=False)
    _notify_viewing_staff(viewing.listing, title, message,
                          link=url_for("staff.viewing_detail", viewing_id=viewing.id))
    record_activity("respond_viewing", entity_type="viewing", entity_id=viewing.id,
                    description=f"Tenant {action}ed the alternative for viewing {viewing.reference_code}.", commit=False)
    db.session.commit()
    return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))


@seeker_bp.route("/viewings/<int:viewing_id>/cancel", methods=["POST"])
@seeker_required
def viewing_cancel(viewing_id):
    viewing = _viewing_or_404(viewing_id)
    form = CancellationForm()
    if not form.validate_on_submit():
        flash("Could not process the cancellation.", "error")
        return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))

    if viewing.is_closed:
        flash("This viewing appointment can no longer be cancelled.", "warning")
        return redirect(url_for("seeker.viewing_detail", viewing_id=viewing.id))

    viewing.status = C.VIEWING_CANCELLED
    viewing.decision_note = (form.reason.data or "").strip() or "Cancelled by the tenant."
    notify(viewing.owner_id, "Viewing cancelled",
           message=f"{current_user.short_name} cancelled the viewing of {viewing.listing.name}.",
           category="viewing", link=url_for("owner.viewing_detail", viewing_id=viewing.id), commit=False)
    _notify_viewing_staff(viewing.listing, "Viewing cancelled",
                          f"{current_user.short_name} cancelled the viewing of {viewing.listing.name}.",
                          link=url_for("staff.viewing_detail", viewing_id=viewing.id))
    record_activity("cancel_viewing", entity_type="viewing", entity_id=viewing.id,
                    description=f"Cancelled viewing {viewing.reference_code}.", commit=False)
    db.session.commit()
    flash("Viewing appointment cancelled.", "info")
    return redirect(url_for("seeker.viewings"))


# ---------------------------------------------------------------------------
# Rental living space
# ---------------------------------------------------------------------------
def _require_agreement() -> RentalAgreement | None:
    agreement = _active_agreement(current_user)
    if agreement is None:
        flash("You do not have an active rental yet. Your living space opens once a reservation is approved.", "info")
    return agreement


@seeker_bp.route("/rental")
@seeker_required
def rental_home():
    agreement = _require_agreement()
    if agreement is None:
        return redirect(url_for("seeker.reservations"))

    prop = agreement.listing
    room = agreement.room
    payments = _tenant_payments(current_user)
    outstanding = [p for p in payments if not p.is_settled]

    extensions = (
        TenancyExtension.query.filter_by(agreement_id=agreement.id)
        .order_by(TenancyExtension.created_at.desc())
        .all()
    )
    pending_extension = next((e for e in extensions if e.is_pending), None)

    return render_template(
        "seeker/rental_home.html",
        agreement=agreement,
        prop=prop,
        room=room,
        occupants=room.active_occupants if room else [],
        payments=payments,
        next_payment=outstanding[0] if outstanding else None,
        outstanding_total=sum(p.balance for p in outstanding),
        landlord=prop.owner,
        extensions=extensions,
        pending_extension=pending_extension,
        extension_form=TenancyExtensionForm(),
    )


@seeker_bp.route("/rental/extension", methods=["POST"])
@seeker_required
def extension_request():
    """An active tenant asks the owner to extend the tenancy end date.

    The request is its own record; the agreement's end date only moves once the
    owner approves, so an unapproved request never changes the tenancy.
    """
    agreement = _active_agreement(current_user)
    if agreement is None:
        flash("You need an active tenancy to request an extension.", "info")
        return redirect(url_for("seeker.reservations"))

    form = TenancyExtensionForm()
    if not form.validate_on_submit():
        for errors in form.errors.values():
            for message in errors:
                flash(message, "error")
        return redirect(url_for("seeker.rental_home"))

    requested = form.requested_end_date.data
    if agreement.end_date and requested <= agreement.end_date:
        flash("Choose an extension date later than your current end date.", "error")
        return redirect(url_for("seeker.rental_home"))

    existing = TenancyExtension.query.filter_by(
        agreement_id=agreement.id, status=C.EXTENSION_PENDING
    ).first()
    if existing is not None:
        flash("You already have an extension request awaiting a decision.", "warning")
        return redirect(url_for("seeker.rental_home"))

    extension = TenancyExtension(
        agreement_id=agreement.id,
        tenant_id=current_user.id,
        previous_end_date=agreement.end_date,
        requested_end_date=requested,
        note=(form.note.data or "").strip() or None,
        status=C.EXTENSION_PENDING,
    )
    db.session.add(extension)
    db.session.flush()
    record_activity("request_extension", entity_type="tenancy_extension", entity_id=extension.id,
                    description=f"Requested to extend the tenancy to {requested:%b %d, %Y}.", commit=False)
    notify(agreement.listing.owner_id, "Tenancy extension requested",
           message=(f"{current_user.full_name} asked to extend their stay at "
                    f"{agreement.listing.name} to {requested:%b %d, %Y}."),
           category="tenancy", link=url_for("owner.tenant_detail", tenant_id=current_user.id), commit=False)
    db.session.commit()
    flash("Extension request sent. The owner will review it shortly.", "success")
    return redirect(url_for("seeker.rental_home"))


@seeker_bp.route("/rental/extension/<int:extension_id>/withdraw", methods=["POST"])
@seeker_required
def extension_withdraw(extension_id):
    """Withdraw a still-pending extension request."""
    extension = db.session.get(TenancyExtension, extension_id)
    if extension is None or extension.tenant_id != current_user.id:
        abort(404)
    if not extension.is_pending:
        flash("This request has already been decided and can no longer be withdrawn.", "warning")
        return redirect(url_for("seeker.rental_home"))

    extension.status = C.EXTENSION_REJECTED
    extension.decided_at = datetime.utcnow()
    extension.decision_note = "Withdrawn by the tenant."
    record_activity("withdraw_extension", entity_type="tenancy_extension", entity_id=extension.id,
                    description="Withdrew a pending extension request.", commit=False)
    db.session.commit()
    flash("Extension request withdrawn.", "info")
    return redirect(url_for("seeker.rental_home"))


def _month_grid(year, month, events, today) -> list[list[dict]]:
    cal = pycal.Calendar(firstweekday=6)  # weeks start on Sunday
    weeks: list[list[dict]] = []
    for week in cal.monthdatescalendar(year, month):
        row = []
        for day in week:
            row.append({
                "date": day,
                "in_month": day.month == month,
                "is_today": day == today,
                "events": events.get(day, []),
            })
        weeks.append(row)
    return weeks


def _upcoming_events(events, today) -> list[dict]:
    rows = []
    for day in sorted(d for d in events if d >= today)[:8]:
        for event in events[day]:
            rows.append({"date": day, "label": event["label"], "tone": event["tone"]})
    return rows


@seeker_bp.route("/calendar")
@seeker_required
def calendar():
    agreement = _require_agreement()
    if agreement is None:
        return redirect(url_for("seeker.reservations"))

    today = date.today()
    year = _to_int(request.args.get("year")) or today.year
    month = _to_int(request.args.get("month")) or today.month
    if month < 1:
        month, year = 12, year - 1
    elif month > 12:
        month, year = 1, year + 1

    events: dict[date, list[dict]] = {}
    for payment in _tenant_payments(current_user):
        tone = "paid" if payment.is_settled else ("overdue" if payment.is_overdue else "due")
        events.setdefault(payment.due_date, []).append({
            "label": f"Rent {payment.billing_period} - PHP {float(payment.amount_due):,.0f}",
            "tone": tone,
            "kind": "payment",
        })
    if agreement.start_date:
        events.setdefault(agreement.start_date, []).append({"label": "Move-in date", "tone": "movein", "kind": "movein"})
    if agreement.end_date:
        events.setdefault(agreement.end_date, []).append({"label": "Lease ends", "tone": "due", "kind": "lease"})

    weeks = _month_grid(year, month, events, today)

    prev_month = 12 if month == 1 else month - 1
    prev_year = year - 1 if month == 1 else year
    next_month = 1 if month == 12 else month + 1
    next_year = year + 1 if month == 12 else year

    return render_template(
        "seeker/calendar.html",
        agreement=agreement,
        prop=agreement.listing,
        weeks=weeks,
        weekdays=["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        month_label=f"{pycal.month_name[month]} {year}",
        prev=(prev_year, prev_month),
        next=(next_year, next_month),
        today=today,
        upcoming=_upcoming_events(events, today),
    )


@seeker_bp.route("/payments")
@seeker_required
def payments():
    agreement = _require_agreement()
    if agreement is None:
        return redirect(url_for("seeker.reservations"))

    rows = _tenant_payments(current_user)
    outstanding = [p for p in rows if not p.is_settled]
    return render_template(
        "seeker/payments.html",
        agreement=agreement,
        prop=agreement.listing,
        payments=rows,
        outstanding_total=sum(p.balance for p in outstanding),
        outstanding_count=len(outstanding),
        paymongo_enabled=PayMongoClient().enabled,
    )


@seeker_bp.route("/payments/<int:payment_id>/checkout", methods=["POST"])
@seeker_required
def payment_checkout(payment_id):
    payment = db.session.get(Payment, payment_id)
    if payment is None or payment.tenant_id != current_user.id:
        abort(404)
    if payment.is_settled:
        flash("This billing period is already fully paid.", "info")
        return redirect(url_for("seeker.payments"))

    client = PayMongoClient()
    if not client.enabled:
        flash("Online payment is temporarily unavailable on this deployment. Please try again later.", "warning")
        return redirect(url_for("seeker.payments"))

    # Reuse an in-flight checkout instead of creating duplicate payment attempts.
    existing = (
        PaymentTransaction.query
        .filter_by(payment_id=payment.id, status=C.TX_PENDING)
        .filter(PaymentTransaction.checkout_url.isnot(None))
        .order_by(PaymentTransaction.created_at.desc())
        .first()
    )
    if existing and existing.checkout_url:
        return redirect(existing.checkout_url)

    reference = f"PAY-{payment.id}-{datetime.utcnow():%y%m%d%H%M%S}"
    transaction = PaymentTransaction(
        payment_id=payment.id,
        tenant_id=current_user.id,
        property_id=payment.property_id,
        provider=C.PROVIDER_PAYMONGO,
        method="checkout",
        amount=payment.balance,
        status=C.TX_PENDING,
        reference_no=reference,
    )
    db.session.add(transaction)
    db.session.flush()

    try:
        session = client.create_checkout_session(
            amount_php=payment.balance,
            description=f"Rent for {payment.period_label or payment.billing_period} - {payment.listing.name}",
            reference_number=reference,
            metadata={"payment_id": payment.id, "tenant_id": current_user.id, "reference": reference},
        )
    except PayMongoError as exc:
        db.session.rollback()
        flash(f"Could not start the online payment: {exc}", "error")
        return redirect(url_for("seeker.payments"))

    transaction.provider_intent_id = session.id
    transaction.checkout_url = session.checkout_url
    db.session.commit()
    return redirect(session.checkout_url)


@seeker_bp.route("/payments/return")
def payment_return():
    flash("Payment submitted. Confirmation is processed securely through the payment provider's webhook.", "info")
    if current_user.is_authenticated and current_user.is_seeker:
        return redirect(url_for("seeker.payments"))
    return redirect(url_for("main.index"))


@seeker_bp.route("/payments/cancel")
def payment_cancel():
    flash("Online payment was cancelled. No charge was made.", "warning")
    if current_user.is_authenticated and current_user.is_seeker:
        return redirect(url_for("seeker.payments"))
    return redirect(url_for("main.index"))


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
@seeker_bp.route("/notifications")
@seeker_required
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
        layout="layouts/seeker.html",
        notifications=items,
        back_endpoint="seeker.dashboard",
        read_endpoint="seeker.notification_read",
    )


@seeker_bp.route("/notifications/<int:notification_id>/read", methods=["POST"])
@seeker_required
def notification_read(notification_id):
    item = db.session.get(Notification, notification_id)
    if item is None or item.user_id != current_user.id:
        abort(404)
    item.is_read = True
    db.session.commit()
    return redirect(item.link or url_for("seeker.notifications"))


# ---------------------------------------------------------------------------
# Announcements (targeted notices from the owner / staff)
# ---------------------------------------------------------------------------
def _announcement_links(only_unread: bool = False):
    """Recipient rows for the signed-in tenant, newest announcement first.

    A tenant only ever sees announcements an ``AnnouncementRecipient`` row points
    at, so notices intended for other tenants are never exposed.
    """
    query = (
        AnnouncementRecipient.query
        .join(Announcement, Announcement.id == AnnouncementRecipient.announcement_id)
        .filter(
            AnnouncementRecipient.tenant_id == current_user.id,
            Announcement.visibility == C.ANNOUNCEMENT_PUBLISHED,
        )
    )
    if only_unread:
        query = query.filter(AnnouncementRecipient.read_at.is_(None))
    return query.order_by(Announcement.created_at.desc()).all()


@seeker_bp.route("/announcements")
@seeker_required
def announcements():
    links = _announcement_links()
    return render_template(
        "seeker/announcements.html",
        links=links,
        unread_count=sum(1 for link in links if not link.is_read),
    )


@seeker_bp.route("/announcements/<int:announcement_id>")
@seeker_required
def announcement_detail(announcement_id):
    link = AnnouncementRecipient.query.filter_by(
        announcement_id=announcement_id, tenant_id=current_user.id
    ).first()
    announcement = db.session.get(Announcement, announcement_id)
    if link is None or announcement is None or announcement.visibility != C.ANNOUNCEMENT_PUBLISHED:
        abort(404)
    if link.read_at is None:
        link.read_at = datetime.utcnow()
        db.session.commit()
    return render_template("seeker/announcement_detail.html", announcement=announcement, link=link)


@seeker_bp.route("/announcements/read-all", methods=["POST"])
@seeker_required
def announcements_read_all():
    now = datetime.utcnow()
    for link in _announcement_links(only_unread=True):
        link.read_at = now
    db.session.commit()
    flash("All announcements marked as read.", "success")
    return redirect(url_for("seeker.announcements"))


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------
@seeker_bp.route("/profile", methods=["GET", "POST"])
@seeker_required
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
        return redirect(url_for("seeker.profile"))

    return render_template(
        "seeker/profile.html",
        form=form,
        password_form=PasswordChangeForm(),
        password_action=url_for("seeker.change_password"),
    )


@seeker_bp.route("/profile/password", methods=["POST"])
@seeker_required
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
    return redirect(url_for("seeker.profile"))
