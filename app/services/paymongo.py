"""PayMongo integration (Philippines).

Implements the official Checkout Sessions flow and webhook signature
verification. No card data is ever stored or transmitted by this application —
customers are redirected to PayMongo's hosted checkout page.

Requires PAYMONGO_SECRET_KEY / PAYMONGO_PUBLIC_KEY / PAYMONGO_WEBHOOK_SECRET
in the environment. Without them the module reports ``enabled == False`` and
callers must surface a clear "not configured" state instead of faking success.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass

import requests
from flask import current_app, url_for


class PayMongoError(RuntimeError):
    """Raised when PayMongo returns an error or is not configured."""


@dataclass
class CheckoutSession:
    id: str
    checkout_url: str
    raw: dict


class PayMongoClient:
    def __init__(self) -> None:
        self.secret_key = current_app.config.get("PAYMONGO_SECRET_KEY", "")
        self.public_key = current_app.config.get("PAYMONGO_PUBLIC_KEY", "")
        self.webhook_secret = current_app.config.get("PAYMONGO_WEBHOOK_SECRET", "")
        self.base_url = current_app.config.get("PAYMONGO_API_BASE", "https://api.paymongo.com").rstrip("/")

    @property
    def enabled(self) -> bool:
        return bool(self.secret_key and self.public_key)

    def _auth_header(self) -> dict:
        token = base64.b64encode(f"{self.secret_key}:".encode()).decode()
        return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

    # --- Checkout -----------------------------------------------------------
    def create_checkout_session(
        self,
        *,
        amount_php: float,
        description: str,
        reference_number: str,
        success_url: str | None = None,
        cancel_url: str | None = None,
        metadata: dict | None = None,
        payment_method_types: list[str] | None = None,
    ) -> CheckoutSession:
        """Create a hosted checkout session and return its URL."""
        if not self.enabled:
            raise PayMongoError("PayMongo is not configured. Set PAYMONGO_SECRET_KEY and PAYMONGO_PUBLIC_KEY.")

        base = current_app.config["APP_BASE_URL"].rstrip("/")
        success_url = success_url or f"{base}{url_for('seeker.payment_return')}"
        cancel_url = cancel_url or f"{base}{url_for('seeker.payment_cancel')}"

        payload = {
            "data": {
                "attributes": {
                    "line_items": [
                        {
                            "currency": "PHP",
                            "amount": int(round(amount_php * 100)),  # centavos
                            "name": description[:120],
                            "quantity": 1,
                        }
                    ],
                    "payment_method_types": payment_method_types or ["card", "gcash", "grab_pay", "paymaya"],
                    "description": description[:255],
                    "reference_number": reference_number[:60],
                    "send_email_receipt": False,
                    "show_description": True,
                    "show_line_items": True,
                    "success_url": success_url,
                    "cancel_url": cancel_url,
                    "metadata": metadata or {},
                }
            }
        }

        try:
            resp = requests.post(
                f"{self.base_url}/v1/checkout_sessions",
                headers=self._auth_header(),
                data=json.dumps(payload),
                timeout=20,
            )
        except requests.RequestException as exc:  # network failure
            raise PayMongoError(f"Could not reach PayMongo: {exc}") from exc

        if resp.status_code >= 400:
            raise PayMongoError(f"PayMongo error {resp.status_code}: {resp.text[:300]}")

        data = resp.json().get("data", {})
        attrs = data.get("attributes", {})
        return CheckoutSession(id=data.get("id", ""), checkout_url=attrs.get("checkout_url", ""), raw=resp.json())

    # --- Webhooks -----------------------------------------------------------
    def verify_webhook(self, raw_body: bytes, signature_header: str | None) -> bool:
        """Verify the ``Paymongo-Signature`` header against the raw request body."""
        if not self.webhook_secret:
            return False
        if not signature_header:
            return False

        parts = {}
        for chunk in signature_header.split(","):
            if "=" in chunk:
                key, _, value = chunk.partition("=")
                parts[key.strip()] = value.strip()

        timestamp = parts.get("t")
        test_sig = parts.get("te")
        live_sig = parts.get("li")
        if not timestamp:
            return False

        signed = f"{timestamp}.{raw_body.decode('utf-8')}"
        expected = hmac.new(self.webhook_secret.encode(), signed.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, test_sig or "") or hmac.compare_digest(expected, live_sig or "")

    def parse_event(self, raw_body: bytes) -> dict:
        return json.loads(raw_body.decode("utf-8"))


def is_configured() -> bool:
    return PayMongoClient().enabled
