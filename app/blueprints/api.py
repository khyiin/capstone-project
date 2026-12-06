"""Public JSON API endpoints.

Currently hosts the PayMongo webhook receiver. Payment confirmation is driven
entirely by signed events from PayMongo's servers; the app never marks a
billing obligation as paid on its own.
"""
from __future__ import annotations

from datetime import datetime

from flask import Blueprint, current_app, jsonify, request

from .. import constants as C
from ..extensions import csrf, db
from ..models import Payment, PaymentTransaction
from ..services.audit import notify, record_activity
from ..services.paymongo import PayMongoClient

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health")
def health():
    return {"status": "ok"}


def _event_type(attributes: dict) -> str:
    return str(attributes.get("type") or "").lower()


def _reference_from(attributes: dict) -> str | None:
    """Read our reference number from a PayMongo resource payload."""
    ref = attributes.get("reference_number")
    if not ref:
        metadata = attributes.get("metadata") or {}
        ref = metadata.get("reference")
    return (ref or "").strip() or None


def _checkout_session_id(resource: dict) -> str | None:
    rid = resource.get("id")
    return str(rid) if rid else None


def _paid_amount_php(attributes: dict) -> float | None:
    """Best-effort read of the amount paid (in PHP) from a PayMongo payload."""
    payments = attributes.get("payments") or []
    for payment in payments:
        pa = payment.get("attributes") or {}
        if pa.get("amount") is not None and pa.get("status") in (None, "paid"):
            return round(float(pa["amount"]) / 100.0, 2)
    amount = attributes.get("amount")
    if amount is not None:
        return round(float(amount) / 100.0, 2)
    return None


def _payment_source_id(attributes: dict) -> str | None:
    payments = attributes.get("payments") or []
    if payments and payments[0].get("id"):
        return str(payments[0]["id"])
    return None


@api_bp.route("/paymongo/webhook", methods=["POST"])
@csrf.exempt
def paymongo_webhook():
    """Receive and verify PayMongo webhook events.

    Only a signature-verified event from PayMongo may settle a billing record.
    Re-delivered events are ignored so a payment is never counted twice.
    """
    client = PayMongoClient()
    raw_body = request.get_data()

    if not client.webhook_secret:
        current_app.logger.warning(
            "PayMongo webhook received but PAYMONGO_WEBHOOK_SECRET is unset; ignoring event."
        )
        return jsonify(status="ignored", reason="webhook_not_configured"), 200

    signature = request.headers.get("Paymongo-Signature") or request.headers.get("PayMongo-Signature")
    if not client.verify_webhook(raw_body, signature):
        current_app.logger.warning("PayMongo webhook signature verification failed.")
        return jsonify(status="error", reason="invalid_signature"), 401

    try:
        event = client.parse_event(raw_body)
    except (ValueError, UnicodeDecodeError):
        return jsonify(status="error", reason="invalid_payload"), 400

    attributes = (event.get("data") or {}).get("attributes") or {}
    event_type = _event_type(attributes)
    resource = attributes.get("data") or {}
    resource_attrs = resource.get("attributes") or {}

    reference = _reference_from(resource_attrs)
    transaction = None
    if reference:
        transaction = PaymentTransaction.query.filter_by(reference_no=reference).first()
    if transaction is None:
        session_id = _checkout_session_id(resource)
        if session_id:
            transaction = PaymentTransaction.query.filter_by(provider_intent_id=session_id).first()

    if transaction is None:
        current_app.logger.info("PayMongo event %s for an unknown reference (%s).", event_type, reference)
        return jsonify(status="ignored", reason="unknown_transaction"), 200

    is_paid = event_type.endswith(".paid") or "payment.paid" in event_type
    is_failed = "failed" in event_type or "expired" in event_type

    if is_paid:
        if transaction.status == C.TX_PAID:
            return jsonify(status="ok", reason="already_processed"), 200

        paid_amount = _paid_amount_php(resource_attrs)
        if paid_amount is not None and paid_amount > 0:
            transaction.amount = paid_amount
        transaction.status = C.TX_PAID
        transaction.paid_at = datetime.utcnow()
        transaction.provider_source_id = _payment_source_id(resource_attrs) or transaction.provider_source_id
        transaction.raw_payload = raw_body.decode("utf-8", errors="replace")[:60000]
        db.session.flush()

        payment = db.session.get(Payment, transaction.payment_id) if transaction.payment_id else None
        if payment is not None:
            payment.recalculate()
            label = payment.period_label or payment.billing_period
            notify(payment.tenant_id, "Payment received",
                   message=f"Your payment of PHP {float(transaction.amount):,.2f} for {label} was confirmed.",
                   category="payment", link="/seeker/payments", commit=False)
            notify(payment.listing.owner_id, "Tenant payment received",
                   message=(f"{transaction.tenant.full_name if transaction.tenant else 'A tenant'} paid "
                            f"PHP {float(transaction.amount):,.2f} for {label}."),
                   category="payment", link="/owner/payments", commit=False)
            record_activity("payment_paid", entity_type="payment", entity_id=payment.id,
                            description=f"PayMongo confirmed PHP {float(transaction.amount):,.2f} for {label}.",
                            commit=False)
        db.session.commit()
        return jsonify(status="ok"), 200

    if is_failed:
        if transaction.status == C.TX_PAID:
            return jsonify(status="ok", reason="already_paid"), 200
        transaction.status = C.TX_FAILED
        transaction.raw_payload = raw_body.decode("utf-8", errors="replace")[:60000]
        notify(transaction.tenant_id, "Payment unsuccessful",
               message="Your online payment did not go through. No charge was made; you may try again.",
               category="payment", link="/seeker/payments", commit=False)
        db.session.commit()
        return jsonify(status="ok"), 200

    return jsonify(status="ignored", reason="unhandled_event"), 200
