"""Accommodation suitability scoring.

A transparent, weighted, factor-based algorithm - never random. Each factor
returns a 0..1 sub-score with an explanation; the final percentage is the
weighted average over the factors that could be evaluated.

Scoring combines two sources of signal:

* the seeker's **saved default preference** (facilities, rules, budget ...), and
* the **filters chosen for the current search** (budget, type, barangay,
  nearby place, capacity ...).

Saved preferences act as default recommendations, not strict requirements:
they contribute to the score but never hide a listing on their own. A seeker
who only searches by location or budget still gets a meaningful score because
those factors become the only applicable ones.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import constants as C
from .geo import haversine_km, estimate_minutes

# Factor states
MATCH = "match"
PARTIAL = "partial"
MISMATCH = "mismatch"
NA = "na"

STATE_LABELS = {MATCH: "Matches", PARTIAL: "Partially matches", MISMATCH: "Does not match", NA: "Not applicable"}
STATE_TONES = {MATCH: "success", PARTIAL: "warning", MISMATCH: "danger", NA: "muted"}


@dataclass
class Factor:
    key: str
    label: str
    weight: float
    score: float
    applicable: bool
    detail: str

    @property
    def state(self) -> str:
        if not self.applicable:
            return NA
        if self.score >= 0.85:
            return MATCH
        if self.score >= 0.40:
            return PARTIAL
        return MISMATCH

    @property
    def state_label(self) -> str:
        return STATE_LABELS[self.state]

    @property
    def tone(self) -> str:
        return STATE_TONES[self.state]

    @property
    def percent(self) -> int:
        return int(round(self.score * 100)) if self.applicable else 0


@dataclass
class SuitabilityResult:
    property: object
    percentage: int
    factors: list[Factor]
    summary: str
    highlights: list[str]
    gaps: list[str]

    @property
    def band(self) -> str:
        if self.percentage >= 85:
            return "Excellent match"
        if self.percentage >= 70:
            return "Good match"
        if self.percentage >= 50:
            return "Fair match"
        return "Low match"

    def to_dict(self) -> dict:
        return {
            "property_id": getattr(self.property, "id", None),
            "percentage": self.percentage,
            "band": self.band,
            "summary": self.summary,
            "factors": [
                {
                    "key": f.key,
                    "label": f.label,
                    "state": f.state,
                    "state_label": f.state_label,
                    "weight": f.weight,
                    "score": round(f.score, 3),
                    "detail": f.detail,
                }
                for f in self.factors
            ],
        }


# Weights must sum to 100.
WEIGHTS = {
    "budget": 25.0,
    "location": 20.0,
    "amenities": 20.0,
    "type": 12.0,
    "capacity": 10.0,
    "policies": 8.0,
    "stay": 5.0,
}

DISTANCE_BANDS = ((1.5, 1.0), (3.0, 0.85), (5.0, 0.7), (8.0, 0.45), (12.0, 0.2))
DISTANCE_FLOOR = 0.05


@dataclass
class Criteria:
    """The combined matching criteria: saved preference merged with the
    filters selected for the current search."""

    budget_min: float = 0
    budget_max: float = 0
    accommodation_type: str | None = None
    barangay_names: list[str] = field(default_factory=list)
    destinations: list = field(default_factory=list)
    amenity_ids: set[int] = field(default_factory=set)
    amenity_names: dict[int, str] = field(default_factory=dict)
    policy_names: set[str] = field(default_factory=set)
    occupants: int = 1
    room_capacity: int | None = None
    stay_reason: str | None = None
    gender_preference: str | None = None
    stay_duration_months: int | None = None

    @property
    def has_signal(self) -> bool:
        """True when there is at least one thing to score against."""
        return bool(
            self.budget_max or self.budget_min or self.accommodation_type
            or self.barangay_names or self.destinations or self.amenity_ids
            or self.policy_names or self.room_capacity
            or (self.occupants and self.occupants > 1)
            or self.stay_duration_months or self.stay_reason or self.gender_preference
        )


def build_criteria(pref=None, filters: dict | None = None) -> Criteria:
    """Merge the seeker's saved preference (defaults) with the current search
    filters. Search filters refine/override the saved defaults."""
    criteria = Criteria()
    if pref is not None:
        criteria.budget_min = float(pref.budget_min or 0)
        criteria.budget_max = float(pref.budget_max or 0)
        criteria.accommodation_type = pref.accommodation_type or None
        criteria.barangay_names = list(pref.barangay_names)
        criteria.destinations = [
            link.destination for link in pref.preferred_destinations if link.destination
        ]
        criteria.amenity_ids = set(pref.amenity_ids)
        criteria.amenity_names = {
            link.amenity_id: link.amenity.name
            for link in pref.preferred_amenities
            if link.amenity
        }
        criteria.policy_names = set(pref.policy_names)
        criteria.occupants = int(pref.occupants or 1)
        criteria.room_capacity = pref.room_capacity
        criteria.stay_reason = pref.stay_reason
        criteria.gender_preference = pref.gender_preference
        criteria.stay_duration_months = pref.stay_duration_months

    if filters:
        min_price = filters.get("min_price")
        max_price = filters.get("max_price")
        if min_price not in (None, ""):
            criteria.budget_min = float(min_price)
        if max_price not in (None, ""):
            criteria.budget_max = float(max_price)

        if filters.get("accommodation_type"):
            criteria.accommodation_type = filters["accommodation_type"]

        barangay = filters.get("barangay")
        if barangay:
            criteria.barangay_names = list(
                dict.fromkeys([barangay] + criteria.barangay_names)
            )

        destination = filters.get("destination")
        if destination is not None:
            criteria.destinations = [destination] + [
                d for d in criteria.destinations if d.id != destination.id
            ]

        capacity = filters.get("room_capacity")
        if capacity not in (None, "", 0):
            criteria.room_capacity = int(capacity)
            criteria.occupants = max(criteria.occupants, int(capacity))

    return criteria


def _distance_score(km: float) -> float:
    for limit, score in DISTANCE_BANDS:
        if km <= limit:
            return score
    return DISTANCE_FLOOR


def _entry_price(prop) -> float:
    prices = [
        float(r.monthly_price)
        for r in prop.rooms
        if r.status == C.ROOM_STATUS_AVAILABLE and float(r.monthly_price or 0) > 0
    ]
    if prices:
        return min(prices)
    return float(prop.monthly_price or 0)


def _budget_factor(prop, criteria: Criteria) -> Factor:
    budget_max = float(criteria.budget_max or 0)
    budget_min = float(criteria.budget_min or 0)
    price = _entry_price(prop)
    if budget_max <= 0 or price <= 0:
        return Factor("budget", "Budget", WEIGHTS["budget"], 0, False, "Set a budget to see budget matching.")

    ratio = price / budget_max
    if ratio <= 1.0:
        score = 1.0
    elif ratio <= 1.10:
        score = 0.75
    elif ratio <= 1.25:
        score = 0.45
    elif ratio <= 1.50:
        score = 0.15
    else:
        score = 0.0

    note = ""
    if budget_min and price < budget_min:
        note = " (below your minimum, which is usually fine)"
    detail = f"Starts at PHP {price:,.0f}/month against a budget ceiling of PHP {budget_max:,.0f}{note}."
    return Factor("budget", "Budget", WEIGHTS["budget"], score, True, detail)


def _location_factor(prop, criteria: Criteria) -> Factor:
    parts: list[float] = []
    notes: list[str] = []

    if criteria.barangay_names:
        wanted = set(criteria.barangay_names)
        if prop.barangay in wanted:
            parts.append(1.0)
            notes.append(f"located in your preferred barangay {prop.barangay}")
        else:
            parts.append(0.15)
            notes.append(f"in {prop.barangay}, outside your preferred barangay(s)")

    origin = prop.coords()
    if criteria.destinations and origin:
        for dest in criteria.destinations:
            km = haversine_km(origin, dest.coords())
            parts.append(_distance_score(km))
            notes.append(f"{km:.1f} km from {dest.name} (~{estimate_minutes(km)} min)")

    if not parts:
        return Factor("location", "Location", WEIGHTS["location"], 0, False, "Choose a barangay or nearby place to score location.")

    return Factor("location", "Location", WEIGHTS["location"], sum(parts) / len(parts), True, "; ".join(notes) + ".")


def _amenities_factor(prop, criteria: Criteria) -> Factor:
    wanted = criteria.amenity_ids
    if not wanted:
        return Factor("amenities", "Amenities", WEIGHTS["amenities"], 0, False, "Select preferred amenities to score this factor.")

    have = {link.amenity_id for link in prop.amenity_links}
    matched = wanted & have
    missing = wanted - have
    score = len(matched) / len(wanted) if wanted else 0

    names = criteria.amenity_names
    missing_names = [names.get(aid, str(aid)) for aid in missing]

    detail = f"{len(matched)} of {len(wanted)} preferred amenities available."
    if missing_names:
        detail += f" Missing: {', '.join(missing_names[:4])}."
    return Factor("amenities", "Amenities", WEIGHTS["amenities"], score, True, detail)


def _type_factor(prop, criteria: Criteria) -> Factor:
    if not criteria.accommodation_type:
        return Factor("type", "Accommodation type", WEIGHTS["type"], 0, False, "No accommodation type preference set.")
    if criteria.accommodation_type == prop.accommodation_type:
        return Factor("type", "Accommodation type", WEIGHTS["type"], 1.0, True, f"It is a {prop.type_label.lower()}, matching your preference.")
    preferred = C.ACCOMMODATION_TYPE_LABELS.get(criteria.accommodation_type, criteria.accommodation_type)
    return Factor(
        "type", "Accommodation type", WEIGHTS["type"], 0.0, True,
        f"It is a {prop.type_label.lower()} rather than your preferred {preferred.lower()}.",
    )


def _capacity_factor(prop, criteria: Criteria) -> Factor:
    occupants = int(criteria.occupants or 1)
    if occupants <= 1 and not criteria.room_capacity:
        return Factor("capacity", "Room capacity", WEIGHTS["capacity"], 0, False, "Set the number of occupants to score room capacity.")

    available = [r for r in prop.rooms if r.status == C.ROOM_STATUS_AVAILABLE and r.open_slots > 0]
    if not available:
        return Factor("capacity", "Room capacity", WEIGHTS["capacity"], 0.0, True, "No available rooms or bed spaces at the moment.")

    fitting = [r for r in available if r.capacity >= occupants]
    if fitting:
        smallest = min(r.capacity for r in fitting)
        return Factor(
            "capacity", "Room capacity", WEIGHTS["capacity"], 1.0, True,
            f"Has available space for {occupants} occupant(s); smallest fitting room holds {smallest}.",
        )
    largest = max(r.capacity for r in available)
    score = 0.35 if largest >= max(1, occupants - 1) else 0.1
    return Factor(
        "capacity", "Room capacity", WEIGHTS["capacity"], score, True,
        f"Available rooms hold up to {largest} occupant(s), fewer than your {occupants}.",
    )


def _policies_factor(prop, criteria: Criteria) -> Factor:
    """Combines the seeker's renter profile with any preferred rules."""
    labels = {flag: label for flag, label in C.POLICY_FLAGS}
    checks: list[tuple[bool, str]] = []

    reason = (criteria.stay_reason or "").lower()
    if reason == "student":
        checks.append((prop.allow_students, "students are accepted"))
    elif reason == "family":
        checks.append((prop.allow_families, "families are accepted"))
    elif reason == "couple":
        checks.append((prop.allow_couples, "couples are accepted"))

    gender = (criteria.gender_preference or "").lower()
    if gender == "male":
        checks.append((prop.allow_male, "male occupants are accepted"))
    elif gender == "female":
        checks.append((prop.allow_female, "female occupants are accepted"))

    wanted = criteria.policy_names & set(labels)
    for flag in wanted:
        checks.append((bool(getattr(prop, flag, False)), labels.get(flag, flag)))

    if not checks:
        return Factor("policies", "Rules & restrictions", WEIGHTS["policies"], 0, False,
                      "Select preferred rules and restrictions to score this factor.")

    passed = sum(1 for ok, _ in checks if ok)
    failed = [label for ok, label in checks if not ok]
    score = passed / len(checks)
    if failed:
        detail = "Not met: " + ", ".join(failed[:4]) + "."
    else:
        detail = "All of your selected rules and restrictions are met."
    return Factor("policies", "Rules & restrictions", WEIGHTS["policies"], score, True, detail)


def _stay_factor(prop, criteria: Criteria) -> Factor:
    if not criteria.stay_duration_months:
        return Factor("stay", "Length of stay", WEIGHTS["stay"], 0, False, "Set your preferred length of stay.")
    want = int(criteria.stay_duration_months)
    minimum = int(getattr(prop, "min_stay_months", None) or 1)
    if want >= minimum:
        return Factor("stay", "Length of stay", WEIGHTS["stay"], 1.0, True, f"Your {want}-month stay meets the {minimum}-month minimum.")
    score = max(0.0, want / minimum)
    return Factor("stay", "Length of stay", WEIGHTS["stay"], score, True, f"Minimum stay is {minimum} months; you prefer {want}.")


def _build_summary(prop, factors: list[Factor], percentage: int) -> tuple[str, list[str], list[str]]:
    highlights: list[str] = []
    gaps: list[str] = []
    for f in factors:
        if f.state == MATCH:
            highlights.append(f.label.lower())
        elif f.state in (PARTIAL, MISMATCH):
            gaps.append(f.label.lower())

    positive = [f for f in factors if f.state == MATCH]
    negative = [f for f in factors if f.state in (PARTIAL, MISMATCH)]

    if percentage >= 85:
        head = f"{prop.name} is an excellent match for your needs."
    elif percentage >= 70:
        head = f"{prop.name} is a good match for your needs."
    elif percentage >= 50:
        head = f"{prop.name} is a fair match for your needs."
    else:
        head = f"{prop.name} is a weak match against your current criteria."

    if positive:
        head += " It fits your " + ", ".join(f.label.lower() for f in positive) + "."
    if negative:
        head += " It falls short on " + ", ".join(f.label.lower() for f in negative) + "."

    return head, highlights, gaps


def evaluate(prop, pref=None, filters: dict | None = None) -> SuitabilityResult:
    """Score a property against the combined criteria.

    ``pref`` may be a ``TenantPreference`` (saved defaults) or a ready-made
    ``Criteria`` object; ``filters`` are the current search filters.
    """
    criteria = pref if isinstance(pref, Criteria) else build_criteria(pref, filters)

    factors = [
        _budget_factor(prop, criteria),
        _location_factor(prop, criteria),
        _type_factor(prop, criteria),
        _amenities_factor(prop, criteria),
        _capacity_factor(prop, criteria),
        _policies_factor(prop, criteria),
        _stay_factor(prop, criteria),
    ]

    applicable = [f for f in factors if f.applicable]
    if not applicable:
        percentage = 0
    else:
        total_weight = sum(f.weight for f in applicable)
        weighted = sum(f.weight * f.score for f in applicable)
        percentage = int(round(weighted / total_weight * 100))

    summary, highlights, gaps = _build_summary(prop, applicable, percentage)
    return SuitabilityResult(prop, percentage, factors, summary, highlights, gaps)


def rank(properties, pref=None, filters: dict | None = None) -> list[SuitabilityResult]:
    """Evaluate and sort a list of properties, best match first."""
    results = [evaluate(p, pref, filters) for p in properties]
    results.sort(key=lambda r: r.percentage, reverse=True)
    return results
