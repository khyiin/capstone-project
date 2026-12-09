"""Billing obligations (payments) and individual transactions."""
from __future__ import annotations

from datetime import date

from .. import constants as C
from ..extensions import db
from .base import TimestampMixin


class Payment(TimestampMixin, db.Model):
    """A monthly rental charge owed by a tenant under an agreement."""

    __tablename__ = "payments"
    __table_args__ = (db.UniqueConstraint("agreement_id", "billing_period", name="uq_agreement_period"),)

    id = db.Column(db.Integer, primary_key=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey("rental_agreements.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)

    billing_period = db.Column(db.String(7), nullable=False, index=True)  # 'YYYY-MM'
    period_label = db.Column(db.String(30))
    due_date = db.Column(db.Date, nullable=False)
    amount_due = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    amount_paid = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.Enum(*C.PAYMENT_STATUSES, name="payment_status"), nullable=False, default=C.PAYMENT_PENDING, index=True)
    notes = db.Column(db.Text)
    # Reminder guards so the scheduled job never sends the same notice twice:
    # ``reminder_sent`` = the pre-due reminder; ``overdue_alert_sent`` = the
    # overdue alert to the tenant and landlord. Payment status itself only ever
    # changes via verified transactions (see ``recalculate``), never by a job.
    reminder_sent = db.Column(db.Boolean, nullable=False, default=False)
    overdue_alert_sent = db.Column(db.Boolean, nullable=False, default=False)

    agreement = db.relationship("RentalAgreement", backref=db.backref("payments", lazy="dynamic"))
    tenant = db.relationship("User", backref=db.backref("payments", lazy="dynamic"))
    listing = db.relationship("Property", backref=db.backref("payments", lazy="dynamic"))
    transactions = db.relationship(
        "PaymentTransaction", back_populates="payment", cascade="all, delete-orphan", order_by="PaymentTransaction.created_at"
    )

    @property
    def balance(self) -> float:
        return max(0.0, float(self.amount_due) - float(self.amount_paid))

    @property
    def is_settled(self) -> bool:
        return self.balance <= 0.001

    @property
    def is_overdue(self) -> bool:
        return not self.is_settled and self.due_date < date.today()

    @property
    def effective_status(self) -> str:
        """Derive a display status that reflects overdue reality."""
        if self.is_settled:
            return C.PAYMENT_PAID
        if self.is_overdue:
            return C.PAYMENT_OVERDUE
        if float(self.amount_paid) > 0:
            return C.PAYMENT_PARTIAL
        return C.PAYMENT_PENDING

    @property
    def status_label(self) -> str:
        return C.PAYMENT_STATUS_LABELS.get(self.effective_status, self.effective_status)

    @property
    def status_tone(self) -> str:
        return C.PAYMENT_STATUS_TONES.get(self.effective_status, "muted")

    def recalculate(self) -> None:
        """Recompute amount_paid from verified transactions and refresh status."""
        total = sum(float(t.amount) for t in self.transactions if t.status == C.TX_PAID)
        self.amount_paid = total
        if self.is_settled:
            self.status = C.PAYMENT_PAID
        elif self.is_overdue:
            self.status = C.PAYMENT_OVERDUE
        elif total > 0:
            self.status = C.PAYMENT_PARTIAL
        else:
            self.status = C.PAYMENT_PENDING


class PaymentTransaction(TimestampMixin, db.Model):
    """A single payment attempt or recorded payment."""

    __tablename__ = "payment_transactions"

    id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey("payments.id", ondelete="CASCADE"), index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), index=True)

    provider = db.Column(db.Enum(*C.TRANSACTION_PROVIDERS, name="tx_provider"), nullable=False, default=C.PROVIDER_PAYMONGO, index=True)
    method = db.Column(db.String(60))  # e.g. card, gcash, grab_pay, cash
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.Enum(*C.TRANSACTION_STATUSES, name="tx_status"), nullable=False, default=C.TX_PENDING, index=True)

    reference_no = db.Column(db.String(40), unique=True, nullable=False, index=True)
    provider_intent_id = db.Column(db.String(120), index=True)
    provider_source_id = db.Column(db.String(120))
    checkout_url = db.Column(db.String(500))
    paid_at = db.Column(db.DateTime)

    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    proof_file = db.Column(db.String(255))
    notes = db.Column(db.Text)
    raw_payload = db.Column(db.Text)

    payment = db.relationship("Payment", back_populates="transactions")
    tenant = db.relationship("User", foreign_keys=[tenant_id])
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])

    @property
    def status_label(self) -> str:
        return C.TRANSACTION_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.TRANSACTION_STATUS_TONES.get(self.status, "muted")

    @property
    def provider_label(self) -> str:
        return C.TRANSACTION_PROVIDER_LABELS.get(self.provider, self.provider)


class Expense(TimestampMixin, db.Model):
    """A recorded operating expense for one of an owner's properties.

    Expenses are the cost side of a property's performance: recorded income
    comes from real payments, recorded costs come from here. Nothing is
    estimated or hardcoded.
    """

    __tablename__ = "expenses"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    category = db.Column(db.Enum(*C.EXPENSE_CATEGORIES, name="expense_category"), nullable=False, default=C.EXPENSE_OTHER, index=True)
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    expense_date = db.Column(db.Date, nullable=False, index=True)
    description = db.Column(db.String(190), nullable=False)
    notes = db.Column(db.Text)

    listing = db.relationship("Property", backref=db.backref("expenses", lazy="dynamic"))
    owner = db.relationship("User", foreign_keys=[owner_id], backref=db.backref("recorded_expenses", lazy="dynamic"))
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])

    @property
    def category_label(self) -> str:
        return C.EXPENSE_CATEGORY_LABELS.get(self.category, self.category)

    @property
    def category_icon(self) -> str:
        return C.EXPENSE_CATEGORY_ICONS.get(self.category, "receipt")

    @property
    def period(self) -> str:
        """The ``YYYY-MM`` bucket this expense falls in."""
        return self.expense_date.strftime("%Y-%m") if self.expense_date else ""


class OperatingBudget(TimestampMixin, db.Model):
    """A monthly operating budget set by an owner for one property."""

    __tablename__ = "operating_budgets"
    __table_args__ = (db.UniqueConstraint("property_id", "period", name="uq_budget_property_period"),)

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    period = db.Column(db.String(7), nullable=False, index=True)  # 'YYYY-MM'
    amount = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    listing = db.relationship("Property", backref=db.backref("budgets", lazy="dynamic"))
    owner = db.relationship("User", backref=db.backref("operating_budgets", lazy="dynamic"))
