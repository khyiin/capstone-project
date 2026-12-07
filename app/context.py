"""Template context processors and view helpers available in Jinja."""
from __future__ import annotations

from datetime import date, datetime

from flask import current_app, session
from flask_login import current_user

from . import constants as C


def inject_globals() -> dict:
    """Values every template can rely on."""
    unread = 0
    favorite_ids: set[int] = set()
    favorite_room_ids: set[int] = set()
    if current_user.is_authenticated:
        from .models import Favorite, Notification

        unread = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        if current_user.is_seeker:
            for fav in current_user.favorites.all():
                favorite_ids.add(fav.property_id)
                if fav.room_id:
                    favorite_room_ids.add(fav.room_id)
    else:
        # Visitors may shortlist places before signing up; those are kept in the
        # session and merged into their account the moment they log in.
        favorite_ids = {int(pid) for pid in (session.get("guest_favorites") or [])}

    return {
        "APP_NAME": "MinglaRent",
        "APP_TAGLINE": "Affordable residential rentals in Minglanilla, Cebu",
        "C": C,
        "current_year": date.today().year,
        "today": date.today(),
        "unread_notifications": unread,
        "favorite_ids": favorite_ids,
        "favorite_room_ids": favorite_room_ids,
        "maps_api_key": current_app.config.get("GOOGLE_MAPS_API_KEY", ""),
        "maps_enabled": bool(current_app.config.get("GOOGLE_MAPS_API_KEY")),
        "paymongo_enabled": bool(current_app.config.get("PAYMONGO_SECRET_KEY")),
        "currency_symbol": "PHP",
    }


def peso(value) -> str:
    """Format a number as a Philippine peso amount."""
    try:
        return f"PHP {float(value):,.2f}"
    except (TypeError, ValueError):
        return "PHP 0.00"


def peso_short(value) -> str:
    try:
        return f"PHP {float(value):,.0f}"
    except (TypeError, ValueError):
        return "PHP 0"


def human_date(value, fmt: str = "%b %d, %Y") -> str:
    if not value:
        return "-"
    if isinstance(value, datetime):
        return value.strftime(fmt)
    if isinstance(value, date):
        return value.strftime(fmt)
    return str(value)


def relative_time(value) -> str:
    if not value:
        return "-"
    now = datetime.utcnow()
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    delta = now - value
    seconds = delta.total_seconds()
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        return f"{int(seconds // 60)}m ago"
    if seconds < 86400:
        return f"{int(seconds // 3600)}h ago"
    if seconds < 604800:
        return f"{int(seconds // 86400)}d ago"
    return value.strftime("%b %d, %Y")


def register_helpers(app) -> None:
    app.jinja_env.filters["peso"] = peso
    app.jinja_env.filters["peso_short"] = peso_short
    app.jinja_env.filters["human_date"] = human_date
    app.jinja_env.filters["relative_time"] = relative_time
