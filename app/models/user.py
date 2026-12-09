"""User accounts, staff permissions, staff-property assignments and reports."""
from __future__ import annotations

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .. import constants as C
from ..extensions import db
from .base import TimestampMixin, utcnow


class User(UserMixin, TimestampMixin, db.Model):
    """A platform account. Role determines which dashboard is shown."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    role = db.Column(db.Enum(*C.ROLES, name="user_role"), nullable=False, index=True)
    email = db.Column(db.String(190), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    first_name = db.Column(db.String(80), nullable=False)
    middle_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(30))
    gender = db.Column(db.String(20))
    birthdate = db.Column(db.Date)

    address_line = db.Column(db.String(190))
    barangay = db.Column(db.String(80))
    city = db.Column(db.String(80), default=C.MUNICIPALITY)
    province = db.Column(db.String(80), default=C.PROVINCE)

    profile_photo = db.Column(db.String(255))

    # Staff accounts are owned/created by an owner account.
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)

    status = db.Column(db.Enum(*C.USER_STATUSES, name="user_status"), nullable=False, default=C.USER_STATUS_ACTIVE)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    last_login_at = db.Column(db.DateTime)

    # --- Relationships ------------------------------------------------------
    owner = db.relationship("User", remote_side=[id], backref=db.backref("staff_members", lazy="dynamic"))
    permission = db.relationship(
        "StaffPermission", back_populates="staff", uselist=False, cascade="all, delete-orphan"
    )
    property_assignments = db.relationship(
        "PropertyStaff", back_populates="staff", cascade="all, delete-orphan", foreign_keys="PropertyStaff.staff_id"
    )

    # --- Password helpers ---------------------------------------------------
    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password, method="pbkdf2:sha256")

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    # --- Convenience --------------------------------------------------------
    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)

    @property
    def short_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def initials(self) -> str:
        return f"{(self.first_name or '?')[:1]}{(self.last_name or '?')[:1]}".upper()

    @property
    def is_active_account(self) -> bool:
        return self.status == C.USER_STATUS_ACTIVE

    # Role predicates
    @property
    def is_seeker(self) -> bool:
        return self.role == C.ROLE_SEEKER

    @property
    def is_owner(self) -> bool:
        return self.role == C.ROLE_OWNER

    @property
    def is_staff(self) -> bool:
        return self.role == C.ROLE_STAFF

    @property
    def is_admin(self) -> bool:
        return self.role == C.ROLE_ADMIN

    @property
    def role_label(self) -> str:
        return C.ROLE_LABELS.get(self.role, self.role)

    @property
    def status_label(self) -> str:
        return C.USER_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.USER_STATUS_TONES.get(self.status, "muted")

    @property
    def dashboard_endpoint(self) -> str:
        return {
            C.ROLE_SEEKER: "seeker.search",
            C.ROLE_OWNER: "owner.dashboard",
            C.ROLE_STAFF: "staff.dashboard",
            C.ROLE_ADMIN: "admin.dashboard",
        }.get(self.role, "main.index")

    def touch_login(self) -> None:
        self.last_login_at = utcnow()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.id} {self.role} {self.email}>"


class StaffPermission(TimestampMixin, db.Model):
    """Per-staff permission flags controlled by the owning property owner."""

    __tablename__ = "staff_permissions"

    id = db.Column(db.Integer, primary_key=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)

    can_view_reservations = db.Column(db.Boolean, nullable=False, default=True)
    can_approve_reservations = db.Column(db.Boolean, nullable=False, default=False)
    can_manage_rooms = db.Column(db.Boolean, nullable=False, default=False)
    can_manage_tenants = db.Column(db.Boolean, nullable=False, default=False)
    can_record_payments = db.Column(db.Boolean, nullable=False, default=False)
    can_manage_expenses = db.Column(db.Boolean, nullable=False, default=False)
    can_manage_maintenance = db.Column(db.Boolean, nullable=False, default=True)
    can_resolve_maintenance = db.Column(db.Boolean, nullable=False, default=False)
    can_publish_announcements = db.Column(db.Boolean, nullable=False, default=False)
    announcements_require_approval = db.Column(db.Boolean, nullable=False, default=True)
    can_manage_tasks = db.Column(db.Boolean, nullable=False, default=True)

    staff = db.relationship("User", back_populates="permission")

    def allows(self, capability: str) -> bool:
        return bool(getattr(self, capability, False))


class PropertyStaff(TimestampMixin, db.Model):
    """Assignment of a staff account to one of the owner's properties."""

    __tablename__ = "property_staff"
    __table_args__ = (db.UniqueConstraint("property_id", "staff_id", name="uq_property_staff"),)

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    staff_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))

    listing = db.relationship("Property", back_populates="staff_assignments")
    staff = db.relationship("User", back_populates="property_assignments", foreign_keys=[staff_id])


class Report(TimestampMixin, db.Model):
    """A report raised by a user about an account or listing (admin queue)."""

    __tablename__ = "reports"

    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    target_user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    target_property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="SET NULL"), index=True)
    reason = db.Column(db.String(190), nullable=False)
    details = db.Column(db.Text)
    status = db.Column(db.Enum(*C.REPORT_STATUSES, name="report_status"), nullable=False, default=C.REPORT_OPEN)
    handled_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    resolution_note = db.Column(db.Text)

    reporter = db.relationship("User", foreign_keys=[reporter_id])
    target_user = db.relationship("User", foreign_keys=[target_user_id])
    target_property = db.relationship("Property", foreign_keys=[target_property_id])
    handled_by = db.relationship("User", foreign_keys=[handled_by_id])
