"""Geospatial helpers.

Uses the Google Maps Geocoding and Distance Matrix APIs when an API key is
configured; otherwise falls back to precise great-circle (haversine) distance so
proximity features keep working without external credentials.
"""
from __future__ import annotations

import math

import requests
from flask import current_app

EARTH_RADIUS_KM = 6371.0088

# Average urban travel speeds (km/h) used to estimate travel time offline.
SPEED_PROFILE = {
    "driving": 24.0,
    "jeepney": 18.0,
    "walking": 4.5,
    "bicycling": 12.0,
}


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance in kilometres between two (lat, lng) points."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def estimate_minutes(distance_km: float, mode: str = "jeepney") -> int:
    """Rough travel-time estimate for a distance and travel mode."""
    speed = SPEED_PROFILE.get(mode, SPEED_PROFILE["jeepney"])
    if distance_km <= 0:
        return 0
    # Add a small constant for boarding / parking overhead.
    minutes = (distance_km / speed) * 60 + 3
    return max(1, int(round(minutes)))


def travel_label(distance_km: float, mode: str = "jeepney") -> str:
    minutes = estimate_minutes(distance_km, mode)
    if minutes < 60:
        return f"~{minutes} min"
    hours = minutes // 60
    return f"~{hours} h {minutes % 60} min"


class MapsClient:
    """Thin wrapper around the Google Maps REST APIs with graceful fallback."""

    def __init__(self) -> None:
        self.api_key = current_app.config.get("GOOGLE_MAPS_API_KEY", "")

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    # --- Geocoding ----------------------------------------------------------
    def geocode(self, address: str, barangay: str | None = None, city: str = "Minglanilla") -> tuple[float, float] | None:
        if not self.enabled:
            return None
        query = ", ".join(p for p in [address, barangay, city, "Cebu", "Philippines"] if p)
        try:
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": query, "key": self.api_key, "region": "ph"},
                timeout=8,
            )
            data = resp.json()
            if data.get("status") == "OK" and data.get("results"):
                loc = data["results"][0]["geometry"]["location"]
                return (float(loc["lat"]), float(loc["lng"]))
        except (requests.RequestException, ValueError, KeyError):
            current_app.logger.warning("Geocoding failed for %s", query)
        return None

    # --- Distance matrix ----------------------------------------------------
    def driving_distance_km(self, origin: tuple[float, float], destination: tuple[float, float]) -> float | None:
        """Real road distance via Distance Matrix API (None when unavailable)."""
        if not self.enabled:
            return None
        try:
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/distancematrix/json",
                params={
                    "origins": f"{origin[0]},{origin[1]}",
                    "destinations": f"{destination[0]},{destination[1]}",
                    "mode": "driving",
                    "key": self.api_key,
                },
                timeout=8,
            )
            data = resp.json()
            element = data["rows"][0]["elements"][0]
            if element.get("status") == "OK":
                return element["distance"]["value"] / 1000.0
        except (requests.RequestException, ValueError, KeyError, IndexError):
            current_app.logger.warning("Distance Matrix call failed")
        return None


def distance_between(a: tuple[float, float] | None, b: tuple[float, float] | None) -> float | None:
    """Best-effort distance: Google road distance when possible, else haversine."""
    if not a or not b:
        return None
    client = MapsClient()
    road = client.driving_distance_km(a, b)
    if road is not None:
        return road
    return haversine_km(a, b)
