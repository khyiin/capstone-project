"""Occupancy, income, expense and property-performance analytics.

Every figure here is derived from real system records and moves automatically
when those records change:

* **occupancy** — active :class:`RoomOccupant` rows (tenants who physically
  moved in) measured against each room's real capacity. Approved-but-not-moved-in
  reservations are *not* counted as occupied.
* **income** — verified :class:`PaymentTransaction` rows (``status == TX_PAID``).
  Amounts that were only billed are never treated as collected income.
* **expenses** — recorded :class:`Expense` rows.

Nothing is hardcoded, so a move-in, move-out, verified payment or new expense
immediately flows through to these numbers.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlalchemy import func

from .. import constants as C
from ..extensions import db
from ..models import Expense, OperatingBudget, Payment, PaymentTransaction, Room

# A room sitting empty for at least this many days is flagged as "long vacant".
LONG_VACANCY_DAYS = 30
# A room that changed tenants this many times is flagged as "frequently vacant".
FREQUENT_TURNOVER = 3


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------
def month_bounds(period: str) -> tuple[date, date]:
    """Return the (first, last) day of a ``"YYYY-MM"`` period string."""
    year, month = (int(part) for part in period.split("-")[:2])
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    return date(year, month, 1), nxt - timedelta(days=1)


def current_period() -> str:
    return date.today().strftime("%Y-%m")


def resolve_range(start, end) -> tuple[date, date]:
    """Normalise an optional (start, end) filter into a concrete date range.

    Defaults to the current calendar month when either bound is missing, and
    always returns ``start <= end``.
    """
    today = date.today()
    default_start, default_end = month_bounds(current_period())
    start = _as_date(start) or default_start
    end = _as_date(end) or (default_end if start == default_start else today)
    if end < start:
        start, end = end, start
    return start, end


def _as_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError:
        return None


def _range_bounds(start: date, end: date) -> tuple[datetime, datetime]:
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


# ---------------------------------------------------------------------------
# Occupancy
# ---------------------------------------------------------------------------
def _operating_rooms(prop) -> list[Room]:
    """Rooms that can actually hold a tenant (not blocked by maintenance)."""
    blocked = (C.ROOM_STATUS_MAINTENANCE, C.ROOM_STATUS_UNAVAILABLE)
    return [r for r in prop.rooms if r.status not in blocked]


def occupancy_snapshot(properties) -> dict:
    """Live occupancy across the given properties.

    Returns total/occupied/vacant slots and rooms, plus the occupancy rate
    (occupied slots ÷ real capacity). A room counts as *occupied* the moment it
    has at least one tenant who has physically moved in.
    """
    capacity = occupied = 0
    occupied_rooms = vacant_rooms = 0
    for prop in properties:
        for room in _operating_rooms(prop):
            capacity += int(room.capacity or 0)
            taken = room.occupied_slots
            occupied += taken
            if taken > 0:
                occupied_rooms += 1
            else:
                vacant_rooms += 1
    rate = (occupied / capacity * 100) if capacity else 0.0
    return {
        "capacity": capacity,
        "occupied_slots": occupied,
        "vacant_slots": max(0, capacity - occupied),
        "occupied_rooms": occupied_rooms,
        "vacant_rooms": vacant_rooms,
        "total_rooms": occupied_rooms + vacant_rooms,
        "occupancy_rate": round(rate, 1),
    }


def room_vacancy_analysis(properties) -> list[dict]:
    """Per-room vacancy signals to spot rooms that stay or turn over empty.

    For every room we report its current vacancy, how many tenancies it has
    completed (turnover) and, when it is empty, how many days it has been that
    way. Rooms are returned worst-first so long-vacant / high-turnover rooms
    surface at the top.
    """
    today = date.today()
    rows: list[dict] = []
    for prop in properties:
        for room in prop.rooms:
            occupants = [o for o in room.occupants if o.move_in_date]
            move_outs = [o.move_out_date for o in occupants if o.move_out_date]
            turnover = len(move_outs)
            last_move_out = max(move_outs) if move_outs else None
            vacant_slots = max(0, int(room.capacity or 0) - room.occupied_slots)
            days_vacant = 0
            if room.occupied_slots == 0:
                if last_move_out:
                    days_vacant = (today - last_move_out).days
                elif room.created_at:
                    days_vacant = (today - room.created_at.date()).days
            long_vacant = room.occupied_slots == 0 and days_vacant >= LONG_VACANCY_DAYS
            frequent = turnover >= FREQUENT_TURNOVER
            rows.append({
                "room": room,
                "property": prop,
                "capacity": int(room.capacity or 0),
                "occupied_slots": room.occupied_slots,
                "vacant_slots": vacant_slots,
                "turnover": turnover,
                "last_move_out": last_move_out,
                "days_vacant": days_vacant,
                "long_vacant": long_vacant,
                "frequent": frequent,
                "flagged": long_vacant or frequent,
            })
    rows.sort(key=lambda r: (r["days_vacant"], r["turnover"]), reverse=True)
    return rows


def average_vacancy_days(prop) -> float:
    """Average number of days rooms in this property sat empty between tenants.

    Derived from real occupancy records: consecutive tenancies in the same room
    form a gap between one move-out and the next move-in. The current trailing
    vacancy of an empty room is also included. Labelled *estimated* wherever it
    is shown because it is inferred from move-in / move-out dates.
    """
    gaps: list[int] = []
    today = date.today()
    for room in prop.rooms:
        occupants = sorted(
            (o for o in room.occupants if o.move_in_date), key=lambda o: o.move_in_date
        )
        last_end: date | None = None
        for occ in occupants:
            start = occ.move_in_date
            end = occ.move_out_date or today
            if last_end and start > last_end:
                gaps.append((start - last_end).days)
            last_end = end if last_end is None else max(last_end, end)
        if room.occupied_slots == 0 and room.reserved_slots == 0:
            move_outs = [o.move_out_date for o in occupants if o.move_out_date]
            trailing_from = max(move_outs) if move_outs else (room.created_at.date() if room.created_at else None)
            if trailing_from:
                gaps.append(max(0, (today - trailing_from).days))
    return round(sum(gaps) / len(gaps), 1) if gaps else 0.0


# ---------------------------------------------------------------------------
# Money: income from verified transactions, expenses from recorded rows
# ---------------------------------------------------------------------------
def collected_income(property_ids, start: date, end: date) -> float:
    """Rental income actually received in the window (verified transactions)."""
    lo, hi = _range_bounds(start, end)
    q = (
        db.session.query(func.coalesce(func.sum(PaymentTransaction.amount), 0))
        .filter(
            PaymentTransaction.status == C.TX_PAID,
            PaymentTransaction.paid_at >= lo,
            PaymentTransaction.paid_at < hi,
        )
    )
    if property_ids is not None:
        q = q.filter(PaymentTransaction.property_id.in_(list(property_ids)))
    return round(float(q.scalar() or 0), 2)


def expense_total(property_ids, start: date, end: date) -> float:
    """Total operating expenses recorded in the window."""
    q = db.session.query(func.coalesce(func.sum(Expense.amount), 0)).filter(
        Expense.expense_date >= start, Expense.expense_date <= end
    )
    if property_ids is not None:
        q = q.filter(Expense.property_id.in_(list(property_ids)))
    return round(float(q.scalar() or 0), 2)


def monthly_collections(property_ids, period: str | None = None) -> dict:
    """Collection summary for one billing month.

    ``billed`` / ``collected`` / ``outstanding`` / ``overdue`` are computed from
    the real payment rows for that billing period; ``collected`` comes only from
    verified transactions (``amount_paid``).
    """
    period = period or current_period()
    q = Payment.query.filter(Payment.billing_period == period)
    if property_ids is not None:
        q = q.filter(Payment.property_id.in_(list(property_ids)))
    payments = q.all()
    billed = collected = outstanding = overdue = 0.0
    for p in payments:
        billed += float(p.amount_due or 0)
        collected += float(p.amount_paid or 0)
        outstanding += p.balance
    overdue = sum(p.balance for p in payments if p.is_overdue)
    return {
        "period": period,
        "billed": round(billed, 2),
        "collected": round(collected, 2),
        "outstanding": round(outstanding, 2),
        "overdue": round(overdue, 2),
        "count": len(payments),
        "collection_rate": round((collected / billed * 100) if billed else 0.0, 1),
    }


# ---------------------------------------------------------------------------
# Property performance & comparison
# ---------------------------------------------------------------------------
def property_performance(prop, start: date, end: date) -> dict:
    """Financial + operational performance for a single property."""
    occ = occupancy_snapshot([prop])
    income = collected_income([prop.id], start, end)
    expenses = expense_total([prop.id], start, end)
    net = round(income - expenses, 2)
    return {
        "property": prop,
        "occupancy": occ,
        "occupancy_rate": occ["occupancy_rate"],
        "income": income,
        "expenses": expenses,
        "net": net,
        "avg_vacancy_days": average_vacancy_days(prop),
    }


def comparison_summary(properties, start: date, end: date) -> dict:
    """Rank properties by estimated net income (recorded income − expenses)."""
    rows = [property_performance(p, start, end) for p in properties]
    ranked = sorted(rows, key=lambda r: r["net"], reverse=True)
    best = ranked[0] if ranked else None
    worst = ranked[-1] if ranked and len(ranked) > 1 else None
    return {
        "rows": rows,
        "ranked": ranked,
        "best": best,
        "worst": worst,
        "totals": {
            "income": round(sum(r["income"] for r in rows), 2),
            "expenses": round(sum(r["expenses"] for r in rows), 2),
            "net": round(sum(r["net"] for r in rows), 2),
        },
    }


def period_bounds_for_period(period: str) -> tuple[date, date]:
    """Convenience wrapper used by routes that filter by a single month."""
    return month_bounds(period)


def month_series(property_ids, months: int = 6, end_period: str | None = None) -> list[dict]:
    """Income vs expenses per month for the last ``months`` months."""
    end_period = end_period or current_period()
    y, m = (int(x) for x in end_period.split("-"))
    series: list[dict] = []
    for offset in range(months - 1, -1, -1):
        total = (y * 12 + (m - 1)) - offset
        py, pm = divmod(total, 12)
        period = f"{py:04d}-{pm + 1:02d}"
        start, end = month_bounds(period)
        series.append({
            "period": period,
            "label": start.strftime("%b %Y"),
            "income": collected_income(property_ids, start, end),
            "expenses": expense_total(property_ids, start, end),
        })
    return series


def collections_series(property_ids, months: int = 6, end_period: str | None = None) -> list[dict]:
    """Billed vs collected per billing period for the last ``months`` periods."""
    end_period = end_period or current_period()
    y, m = (int(x) for x in end_period.split("-"))
    series: list[dict] = []
    for offset in range(months - 1, -1, -1):
        total = (y * 12 + (m - 1)) - offset
        py, pm = divmod(total, 12)
        period = f"{py:04d}-{pm + 1:02d}"
        start, _ = month_bounds(period)
        snapshot = monthly_collections(property_ids, period)
        series.append({
            "period": period,
            "label": start.strftime("%b %y"),
            "billed": snapshot["billed"],
            "collected": snapshot["collected"],
            "outstanding": snapshot["outstanding"],
        })
    return series


def budget_status(property_ids, period: str | None = None) -> list[dict]:
    """Compare each property's recorded expenses against its monthly budget."""
    period = period or current_period()
    start, end = month_bounds(period)
    budgets = {
        b.property_id: float(b.amount or 0)
        for b in OperatingBudget.query.filter(OperatingBudget.period == period).all()
    }
    rows: list[dict] = []
    for prop in _properties_from_ids(property_ids):
        amount = budgets.get(prop.id, 0.0)
        spent = expense_total([prop.id], start, end)
        remaining = round(amount - spent, 2)
        rows.append({
            "property": prop,
            "budget": round(amount, 2),
            "spent": spent,
            "remaining": remaining,
            "over": amount > 0 and spent >= amount,
            "used_pct": round((spent / amount * 100) if amount else 0.0, 1),
        })
    return rows


def _properties_from_ids(property_ids):
    from ..models import Property  # local import to avoid a cycle at module load
    if property_ids is None:
        return Property.query.all()
    return Property.query.filter(Property.id.in_(list(property_ids))).all()
