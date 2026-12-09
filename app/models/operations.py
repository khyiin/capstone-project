"""Announcements, maintenance, staff tasks, reviews, notifications, activity log."""
from __future__ import annotations

from datetime import date, datetime

from .. import constants as C
from ..extensions import db
from .base import TimestampMixin, utcnow


class Announcement(TimestampMixin, db.Model):
    """A message published by an owner/staff to tenants of a property."""

    __tablename__ = "announcements"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    title = db.Column(db.String(190), nullable=False)
    body = db.Column(db.Text, nullable=False)
    category = db.Column(db.Enum(*C.ANNOUNCEMENT_CATEGORIES, name="announcement_category"), nullable=False, default="general")
    visibility = db.Column(db.Enum(*C.ANNOUNCEMENT_VISIBILITIES, name="announcement_visibility"), nullable=False, default=C.ANNOUNCEMENT_PUBLISHED, index=True)
    # Target audience: all active tenants of the property, the tenants of one
    # room, or an explicitly chosen set of tenants.
    audience = db.Column(db.String(20), nullable=False, default=C.ANNOUNCEMENT_AUDIENCE_ALL)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"), index=True)
    approved_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    published_at = db.Column(db.DateTime)

    listing = db.relationship("Property", backref=db.backref("announcements", lazy="dynamic"))
    room = db.relationship("Room")
    owner = db.relationship("User", foreign_keys=[owner_id])
    author = db.relationship("User", foreign_keys=[author_id])
    recipients = db.relationship(
        "AnnouncementRecipient", back_populates="announcement",
        cascade="all, delete-orphan", order_by="AnnouncementRecipient.created_at",
    )

    @property
    def category_label(self) -> str:
        return C.ANNOUNCEMENT_CATEGORY_LABELS.get(self.category, self.category)

    @property
    def visibility_label(self) -> str:
        return C.ANNOUNCEMENT_VISIBILITY_LABELS.get(self.visibility, self.visibility)

    @property
    def audience_label(self) -> str:
        return C.ANNOUNCEMENT_AUDIENCE_LABELS.get(self.audience, self.audience)

    @property
    def recipient_count(self) -> int:
        return len(self.recipients)

    @property
    def read_count(self) -> int:
        return sum(1 for r in self.recipients if r.read_at is not None)


class AnnouncementRecipient(db.Model):
    """Links an announcement to one tenant and tracks whether they read it.

    This is what makes announcements targeted: a tenant only sees the
    announcements a row here points at, and the owner can see exactly who has
    opened each notice.
    """

    __tablename__ = "announcement_recipients"
    __table_args__ = (db.UniqueConstraint("announcement_id", "tenant_id", name="uq_announcement_tenant"),)

    id = db.Column(db.Integer, primary_key=True)
    announcement_id = db.Column(db.Integer, db.ForeignKey("announcements.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    read_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    announcement = db.relationship("Announcement", back_populates="recipients")
    tenant = db.relationship("User", backref=db.backref("announcement_links", lazy="dynamic", cascade="all, delete-orphan"))

    @property
    def is_read(self) -> bool:
        return self.read_at is not None


class MaintenanceRequest(TimestampMixin, db.Model):
    """A concern reported by a tenant about their rental space."""

    __tablename__ = "maintenance_requests"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"), index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    title = db.Column(db.String(190), nullable=False)
    category = db.Column(db.Enum(*C.MAINTENANCE_CATEGORIES, name="maintenance_category"), nullable=False, default="other")
    description = db.Column(db.Text, nullable=False)
    attachment = db.Column(db.String(255))
    priority = db.Column(db.Enum(*C.PRIORITIES, name="maintenance_priority"), nullable=False, default=C.PRIORITY_MEDIUM, index=True)
    status = db.Column(db.Enum(*C.MAINTENANCE_STATUSES, name="maintenance_status"), nullable=False, default=C.MT_SUBMITTED, index=True)
    resolved_at = db.Column(db.DateTime)

    listing = db.relationship("Property", backref=db.backref("maintenance_requests", lazy="dynamic"))
    room = db.relationship("Room")
    tenant = db.relationship("User", foreign_keys=[tenant_id], backref=db.backref("maintenance_requests", lazy="dynamic"))
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id])
    updates = db.relationship(
        "MaintenanceUpdate", back_populates="request", cascade="all, delete-orphan", order_by="MaintenanceUpdate.created_at"
    )

    @property
    def status_label(self) -> str:
        return C.MAINTENANCE_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.MAINTENANCE_STATUS_TONES.get(self.status, "muted")

    @property
    def priority_label(self) -> str:
        return C.PRIORITY_LABELS.get(self.priority, self.priority)

    @property
    def priority_tone(self) -> str:
        return C.PRIORITY_TONES.get(self.priority, "muted")

    @property
    def category_label(self) -> str:
        return C.MAINTENANCE_CATEGORY_LABELS.get(self.category, self.category)


class MaintenanceUpdate(db.Model):
    __tablename__ = "maintenance_updates"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("maintenance_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    message = db.Column(db.Text, nullable=False)
    attachment = db.Column(db.String(255))
    status_set = db.Column(db.String(30))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    request = db.relationship("MaintenanceRequest", back_populates="updates")
    author = db.relationship("User")


class Task(TimestampMixin, db.Model):
    """An operational task assigned by an owner to a staff member."""

    __tablename__ = "tasks"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="SET NULL"), index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    title = db.Column(db.String(190), nullable=False)
    description = db.Column(db.Text)
    due_date = db.Column(db.Date)
    priority = db.Column(db.Enum(*C.PRIORITIES, name="task_priority"), nullable=False, default=C.PRIORITY_MEDIUM)
    status = db.Column(db.Enum(*C.TASK_STATUSES, name="task_status"), nullable=False, default=C.TASK_OPEN, index=True)
    completed_at = db.Column(db.DateTime)

    listing = db.relationship("Property", backref=db.backref("tasks", lazy="dynamic"))
    owner = db.relationship("User", foreign_keys=[owner_id])
    assigned_to = db.relationship("User", foreign_keys=[assigned_to_id], backref=db.backref("tasks", lazy="dynamic"))

    @property
    def status_label(self) -> str:
        return C.TASK_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.TASK_STATUS_TONES.get(self.status, "muted")

    @property
    def priority_label(self) -> str:
        return C.PRIORITY_LABELS.get(self.priority, self.priority)

    @property
    def priority_tone(self) -> str:
        return C.PRIORITY_TONES.get(self.priority, "muted")


class Review(TimestampMixin, db.Model):
    """A verified tenant's rating of a property."""

    __tablename__ = "reviews"
    __table_args__ = (db.UniqueConstraint("tenant_id", "property_id", name="uq_tenant_property_review"),)

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"))
    agreement_id = db.Column(db.Integer, db.ForeignKey("rental_agreements.id", ondelete="SET NULL"))

    rating = db.Column(db.Integer, nullable=False, default=5)
    cleanliness_rating = db.Column(db.Integer)
    safety_rating = db.Column(db.Integer)
    value_rating = db.Column(db.Integer)
    comment = db.Column(db.Text)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    status = db.Column(db.Enum(*C.REVIEW_STATUSES, name="review_status"), nullable=False, default=C.REVIEW_PUBLISHED, index=True)

    listing = db.relationship("Property", backref=db.backref("reviews", lazy="dynamic"))
    tenant = db.relationship("User", backref=db.backref("reviews", lazy="dynamic"))
    room = db.relationship("Room")

    @property
    def status_label(self) -> str:
        return C.REVIEW_STATUS_LABELS.get(self.status, self.status)


class Notification(db.Model):
    """In-app notification for a user."""

    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(190), nullable=False)
    message = db.Column(db.Text)
    category = db.Column(db.String(40), default="general")
    link = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    user = db.relationship("User", backref=db.backref("notifications", lazy="dynamic"))


class Message(TimestampMixin, db.Model):
    """A direct message exchanged between two actors.

    Powers the staff <-> owner reporting/instruction channel and the
    staff <-> seeker reservation conversation. ``reservation_id`` and
    ``property_id`` carry the context so a message can be shown on the record it
    belongs to and scoped to the right property.
    """

    __tablename__ = "messages"

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), index=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id", ondelete="CASCADE"), index=True)

    subject = db.Column(db.String(190))
    body = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(40), nullable=False, default=C.MESSAGE_GENERAL, index=True)
    is_read = db.Column(db.Boolean, nullable=False, default=False, index=True)
    read_at = db.Column(db.DateTime)

    sender = db.relationship("User", foreign_keys=[sender_id], backref=db.backref("sent_messages", lazy="dynamic"))
    recipient = db.relationship("User", foreign_keys=[recipient_id], backref=db.backref("received_messages", lazy="dynamic"))
    listing = db.relationship("Property")
    reservation = db.relationship("Reservation")

    @property
    def category_label(self) -> str:
        return C.MESSAGE_CATEGORY_LABELS.get(self.category, self.category)

    @property
    def category_tone(self) -> str:
        return C.MESSAGE_CATEGORY_TONES.get(self.category, "muted")


class ReservationReview(TimestampMixin, db.Model):
    """A staff member's review of a reservation, forwarded to the owner.

    Staff process and recommend; only the owner decides. This records who
    reviewed the request, when and what they recommended so the owner can see
    which staff member handled the record.
    """

    __tablename__ = "reservation_reviews"

    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    recommended_action = db.Column(db.String(20), nullable=False, default=C.REVIEW_RECOMMEND_APPROVE)
    note = db.Column(db.Text)

    reservation = db.relationship(
        "Reservation",
        backref=db.backref("reviews", cascade="all, delete-orphan", order_by="ReservationReview.created_at"),
    )
    staff = db.relationship("User", foreign_keys=[staff_id])

    @property
    def action_label(self) -> str:
        return C.REVIEW_RECOMMENDATION_LABELS.get(self.recommended_action, self.recommended_action)


class ActivityLog(db.Model):
    """Audit trail of important actions performed in the system."""

    __tablename__ = "activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(80), nullable=False, index=True)
    entity_type = db.Column(db.String(60))
    entity_id = db.Column(db.Integer)
    description = db.Column(db.String(255))
    ip_address = db.Column(db.String(60))
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)

    user = db.relationship("User")


class ViewingAppointment(TimestampMixin, db.Model):
    """A renter's request to personally visit an accommodation.

    A viewing appointment is deliberately kept independent of reservations and
    occupancy: it never creates a reservation, reserves a room slot or changes
    room capacity. The lifecycle is Pending -> Approved -> Completed, with
    Cancelled as a terminal state. ``preferred_*`` holds the slot the tenant
    asked for; ``scheduled_*`` holds the confirmed slot; ``alternative_*`` holds
    a counter-proposal awaiting the tenant's accept/decline.
    """

    __tablename__ = "viewing_appointments"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(20), unique=True, nullable=False, index=True)

    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"), index=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    preferred_date = db.Column(db.Date, nullable=False)
    preferred_time = db.Column(db.String(5), nullable=False)
    message = db.Column(db.Text)

    status = db.Column(db.Enum(*C.VIEWING_STATUSES, name="viewing_status"), nullable=False, default=C.VIEWING_PENDING, index=True)
    # Confirmed schedule (set when approved or when an alternative is accepted).
    scheduled_date = db.Column(db.Date)
    scheduled_time = db.Column(db.String(5))
    # Landlord/staff counter-proposal awaiting the tenant's response.
    alternative_date = db.Column(db.Date)
    alternative_time = db.Column(db.String(5))
    alternative_note = db.Column(db.Text)

    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    decision_note = db.Column(db.Text)
    # Guards against sending the same "upcoming viewing" reminder twice.
    reminder_sent = db.Column(db.Boolean, nullable=False, default=False)

    tenant = db.relationship("User", foreign_keys=[tenant_id], backref=db.backref("viewing_requests", lazy="dynamic"))
    listing = db.relationship("Property", backref=db.backref("viewing_appointments", lazy="dynamic"))
    room = db.relationship("Room")
    owner = db.relationship("User", foreign_keys=[owner_id])
    assigned_staff = db.relationship("User", foreign_keys=[assigned_staff_id])
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])

    # --- Display helpers ----------------------------------------------------
    @property
    def status_label(self) -> str:
        return C.VIEWING_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.VIEWING_STATUS_TONES.get(self.status, "muted")

    @property
    def is_pending(self) -> bool:
        return self.status == C.VIEWING_PENDING

    @property
    def is_approved(self) -> bool:
        return self.status == C.VIEWING_APPROVED

    @property
    def is_closed(self) -> bool:
        return self.status in (C.VIEWING_COMPLETED, C.VIEWING_CANCELLED)

    @property
    def has_alternative(self) -> bool:
        """True when a counter-proposal is waiting for the tenant to respond."""
        return self.status == C.VIEWING_PENDING and self.alternative_date is not None

    @property
    def effective_date(self) -> date | None:
        """The date the appointment effectively sits on."""
        return self.scheduled_date or self.preferred_date

    @property
    def effective_time(self) -> str | None:
        return self.scheduled_time or self.preferred_time

    @property
    def is_upcoming(self) -> bool:
        day = self.effective_date
        return bool(day and day >= date.today() and self.status in (C.VIEWING_PENDING, C.VIEWING_APPROVED))

    @property
    def schedule_label(self) -> str:
        day = self.effective_date
        if not day:
            return "-"
        label = f"{day.strftime('%b %d, %Y')}"
        if self.effective_time:
            label += f" at {self.effective_time}"
        return label

    @property
    def alternative_label(self) -> str:
        if not self.alternative_date:
            return "-"
        label = self.alternative_date.strftime("%b %d, %Y")
        if self.alternative_time:
            label += f" at {self.alternative_time}"
        return label

    # --- Conflict detection -------------------------------------------------
    @classmethod
    def conflicts(cls, *, property_id, on_date, at_time, exclude_id=None, personnel_id=None):
        """Return an existing appointment that clashes with a proposed slot.

        A clash is the same property (or the same assigned viewing personnel) at
        the same date and time among still-open appointments. Used to stop
        double-booking a property or a staff member.
        """
        if not on_date or not at_time:
            return None
        slot = db.or_(
            db.and_(cls.scheduled_date == on_date, cls.scheduled_time == at_time),
            db.and_(cls.scheduled_date.is_(None), cls.preferred_date == on_date, cls.preferred_time == at_time),
        )
        conditions = [db.and_(cls.property_id == property_id, slot)]
        if personnel_id:
            conditions.append(db.and_(cls.assigned_staff_id == personnel_id, slot))
        query = cls.query.filter(cls.status.in_((C.VIEWING_PENDING, C.VIEWING_APPROVED))).filter(db.or_(*conditions))
        if exclude_id:
            query = query.filter(cls.id != exclude_id)
        return query.first()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ViewingAppointment {self.reference_code} {self.status}>"
