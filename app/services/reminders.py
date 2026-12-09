"""Automated payment reminders and overdue alerts.

This is the background half of the payment-monitoring feature. It is meant to be
run on a schedule (see the ``send_payment_reminders`` CLI command) so reminders
go out even when nobody opens the dashboard.

Two guards keep it safe:

* each :class:`Payment` remembers whether its pre-due reminder
  (``reminder_sent``) and its overdue alert (``overdue_alert_sent``) were already
  sent, so the same notice is never sent twice;
* the job never changes a payment's status — a payment only becomes *paid* after
  a verified transaction, never because time passed.
"""
from __future__ import annotations

from datetime import date, timedelta

from flask import current_app, has_request_context, url_for

from .. import constants as C
from ..extensions import db
from ..models import Payment
from .audit import notify
from .audit import record_activity


def _link(endpoint: str, **values) -> str:
    """Build a URL even when the job runs from the CLI (no request context)."""
    if has_request_context():
        return url_for(endpoint, **values)
    with current_app.test_request_context():
        return url_for(endpoint, **values)


def _period_label(payment: Payment) -> str:
    return payment.period_label or payment.billing_period or "rent"


def send_payment_reminders(*, within_days: int = C.PAYMENT_REMINDER_DAYS, property_ids=None) -> int:
    """Remind tenants about rent falling due within ``within_days`` days.

    Only unsettled payments that are due today or later and that have not already
    been reminded are handled. When ``property_ids`` is given the scan is limited
    to those properties (used by the owner's manual trigger); leaving it ``None``
    covers every property (the scheduled job). Returns the number reminded and
    commits only when something actually changed.
    """
    today = date.today()
    horizon = today + timedelta(days=max(0, within_days))
    query = Payment.query.filter(
        Payment.reminder_sent.is_(False),
        Payment.due_date >= today,
        Payment.due_date <= horizon,
    )
    if property_ids is not None:
        query = query.filter(Payment.property_id.in_(list(property_ids) or [0]))
    due = query.all()
    sent = 0
    for payment in due:
        if payment.is_settled:
            # Already paid — nothing to remind, but mark so it is not re-scanned.
            payment.reminder_sent = True
            continue
        prop = payment.listing.name if payment.listing else "your accommodation"
        notify(
            payment.tenant_id,
            "Rent payment due soon",
            message=(
                f"Your {_period_label(payment)} rent of PHP {float(payment.balance):,.2f} "
                f"for {prop} is due on {payment.due_date:%b %d, %Y}."
            ),
            category="payment",
            link=_link("seeker.payments"),
            commit=False,
        )
        payment.reminder_sent = True
        sent += 1
    if due:
        record_activity("payment_reminders_sent", description=f"Sent {sent} rent reminder(s).", user=None, commit=False)
        db.session.commit()
    return sent


def send_overdue_alerts(*, property_ids=None) -> int:
    """Alert tenants (and the owning landlord) about payments now overdue.

    Each payment is only alerted once (``overdue_alert_sent``). ``property_ids``
    optionally limits the scan. Returns how many payments were alerted and commits
    only when something changed.
    """
    today = date.today()
    query = Payment.query.filter(
        Payment.overdue_alert_sent.is_(False),
        Payment.due_date < today,
    )
    if property_ids is not None:
        query = query.filter(Payment.property_id.in_(list(property_ids) or [0]))
    overdue = query.all()
    sent = 0
    for payment in overdue:
        if payment.is_settled:
            payment.overdue_alert_sent = True
            continue
        prop = payment.listing.name if payment.listing else "your accommodation"
        balance = float(payment.balance)
        notify(
            payment.tenant_id,
            "Rent payment overdue",
            message=(
                f"Your {_period_label(payment)} rent of PHP {balance:,.2f} for {prop} "
                f"was due on {payment.due_date:%b %d, %Y} and is now overdue. "
                "Please settle it to avoid further action."
            ),
            category="payment",
            link=_link("seeker.payments"),
            commit=False,
        )
        owner_id = payment.listing.owner_id if payment.listing else None
        if owner_id:
            tenant_name = payment.tenant.full_name if payment.tenant else "A tenant"
            notify(
                owner_id,
                "Overdue rent payment",
                message=(
                    f"{tenant_name} has an overdue {_period_label(payment)} rent of "
                    f"PHP {balance:,.2f} for {prop}."
                ),
                category="payment",
                link=_link("owner.payments"),
                commit=False,
            )
        payment.overdue_alert_sent = True
        sent += 1
    if overdue:
        record_activity("overdue_alerts_sent", description=f"Sent {sent} overdue alert(s).", user=None, commit=False)
        db.session.commit()
    return sent


def run_payment_jobs(*, within_days: int = C.PAYMENT_REMINDER_DAYS, property_ids=None) -> dict:
    """Run both payment jobs; used by the scheduled CLI command and manual trigger."""
    return {
        "reminders": send_payment_reminders(within_days=within_days, property_ids=property_ids),
        "overdue": send_overdue_alerts(property_ids=property_ids),
    }
