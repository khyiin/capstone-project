"""Tenant preferences, reservations, agreements and room occupancy."""
from __future__ import annotations

from datetime import date

from .. import constants as C
from ..extensions import db
from .base import TimestampMixin


class TenantPreference(TimestampMixin, db.Model):
    """A seeker's stated housing preferences, driving the suitability score."""

    __tablename__ = "tenant_preferences"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)

    budget_min = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    budget_max = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    accommodation_type = db.Column(db.String(40))  # blank = any
    room_capacity = db.Column(db.Integer)  # desired occupant count / room capacity
    occupants = db.Column(db.Integer, nullable=False, default=1)
    move_in_date = db.Column(db.Date)
    stay_duration_months = db.Column(db.Integer)
    stay_reason = db.Column(db.String(40))  # e.g. student, worker, family
    gender_preference = db.Column(db.String(20))  # any / male / female
    notes = db.Column(db.Text)

    user = db.relationship("User", backref=db.backref("preference", uselist=False, cascade="all, delete-orphan"))
    preferred_amenities = db.relationship(
        "TenantPreferredAmenity", back_populates="preference", cascade="all, delete-orphan"
    )
    preferred_destinations = db.relationship(
        "TenantPreferredDestination", back_populates="preference", cascade="all, delete-orphan"
    )
    preferred_barangays = db.relationship(
        "TenantPreferredBarangay", back_populates="preference", cascade="all, delete-orphan"
    )
    preferred_policies = db.relationship(
        "TenantPreferredPolicy", back_populates="preference", cascade="all, delete-orphan"
    )

    @property
    def amenity_ids(self) -> set[int]:
        return {a.amenity_id for a in self.preferred_amenities}

    @property
    def destination_ids(self) -> set[int]:
        return {d.destination_id for d in self.preferred_destinations}

    @property
    def barangay_names(self) -> list[str]:
        return [b.barangay for b in self.preferred_barangays]

    @property
    def policy_names(self) -> set[str]:
        valid = {flag for flag, _label in C.POLICY_FLAGS}
        return {p.policy for p in self.preferred_policies if p.policy in valid}

    @property
    def is_complete(self) -> bool:
        return bool(self.amenity_ids or self.policy_names)


class TenantPreferredAmenity(db.Model):
    __tablename__ = "tenant_preferred_amenities"

    id = db.Column(db.Integer, primary_key=True)
    preference_id = db.Column(db.Integer, db.ForeignKey("tenant_preferences.id", ondelete="CASCADE"), nullable=False, index=True)
    amenity_id = db.Column(db.Integer, db.ForeignKey("amenities.id", ondelete="CASCADE"), nullable=False)

    preference = db.relationship("TenantPreference", back_populates="preferred_amenities")
    amenity = db.relationship("Amenity")


class TenantPreferredDestination(db.Model):
    __tablename__ = "tenant_preferred_destinations"

    id = db.Column(db.Integer, primary_key=True)
    preference_id = db.Column(db.Integer, db.ForeignKey("tenant_preferences.id", ondelete="CASCADE"), nullable=False, index=True)
    destination_id = db.Column(db.Integer, db.ForeignKey("destinations.id", ondelete="CASCADE"), nullable=False)

    preference = db.relationship("TenantPreference", back_populates="preferred_destinations")
    destination = db.relationship("Destination")


class TenantPreferredBarangay(db.Model):
    __tablename__ = "tenant_preferred_barangays"

    id = db.Column(db.Integer, primary_key=True)
    preference_id = db.Column(db.Integer, db.ForeignKey("tenant_preferences.id", ondelete="CASCADE"), nullable=False, index=True)
    barangay = db.Column(db.String(80), nullable=False)

    preference = db.relationship("TenantPreference", back_populates="preferred_barangays")


class TenantPreferredPolicy(db.Model):
    """A house policy a seeker wants every result to satisfy."""

    __tablename__ = "tenant_preferred_policies"

    id = db.Column(db.Integer, primary_key=True)
    preference_id = db.Column(db.Integer, db.ForeignKey("tenant_preferences.id", ondelete="CASCADE"), nullable=False, index=True)
    policy = db.Column(db.String(60), nullable=False)

    preference = db.relationship("TenantPreference", back_populates="preferred_policies")


class Reservation(TimestampMixin, db.Model):
    """A tenant's request to reserve an accommodation / room."""

    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"), index=True)

    accommodation_type = db.Column(db.String(40))
    occupants = db.Column(db.Integer, nullable=False, default=1)
    move_in_date = db.Column(db.Date, nullable=False)
    stay_duration_months = db.Column(db.Integer)
    contact_phone = db.Column(db.String(30))
    message = db.Column(db.Text)

    status = db.Column(db.Enum(*C.RESERVATION_STATUSES, name="reservation_status"), nullable=False, default=C.RESERVATION_PENDING, index=True)
    reviewed_by_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime)
    decision_note = db.Column(db.Text)
    assigned_room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="SET NULL"), index=True)

    tenant = db.relationship("User", foreign_keys=[tenant_id], backref=db.backref("reservations", lazy="dynamic"))
    listing = db.relationship("Property", backref=db.backref("reservations", lazy="dynamic"))
    room = db.relationship("Room", foreign_keys=[room_id])
    assigned_room = db.relationship("Room", foreign_keys=[assigned_room_id])
    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_id])

    @property
    def status_label(self) -> str:
        return C.RESERVATION_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.RESERVATION_STATUS_TONES.get(self.status, "muted")

    @property
    def is_open(self) -> bool:
        return self.status == C.RESERVATION_PENDING

    def release_tenancy(self) -> None:
        """End the tenancy this reservation created and free the room's slots.

        Called when an approved reservation is cancelled (or terminated) so the
        room's remaining availability is recalculated immediately and correctly.
        """
        touched: list["Room"] = []
        agreements = RentalAgreement.query.filter_by(reservation_id=self.id).all()
        for agreement in agreements:
            if agreement.status == C.AGREEMENT_ACTIVE:
                agreement.status = C.AGREEMENT_ENDED
            for occupant in agreement.occupants:
                if occupant.status == "active":
                    occupant.status = "moved_out"
                    occupant.move_out_date = date.today()
            if agreement.room is not None:
                touched.append(agreement.room)
        db.session.flush()
        for room in touched:
            room.sync_status()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Reservation {self.reference_code} {self.status}>"


class RentalAgreement(TimestampMixin, db.Model):
    """An active tenancy created when a reservation is approved and a room assigned."""

    __tablename__ = "rental_agreements"

    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id", ondelete="SET NULL"), index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)

    monthly_rent = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    security_deposit = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    advance_payment = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date)
    terms = db.Column(db.Text)
    status = db.Column(db.Enum(*C.AGREEMENT_STATUSES, name="agreement_status"), nullable=False, default=C.AGREEMENT_ACTIVE, index=True)
    signed_at = db.Column(db.DateTime)

    tenant = db.relationship("User", backref=db.backref("agreements", lazy="dynamic"))
    listing = db.relationship("Property", backref=db.backref("agreements", lazy="dynamic"))
    room = db.relationship("Room", backref=db.backref("agreements", lazy="dynamic"))
    reservation = db.relationship("Reservation")
    occupants = db.relationship("RoomOccupant", back_populates="agreement", cascade="all, delete-orphan")

    @property
    def status_label(self) -> str:
        return C.AGREEMENT_STATUS_LABELS.get(self.status, self.status)


class RoomOccupant(TimestampMixin, db.Model):
    """Records who currently occupies a room (one row per active tenant)."""

    __tablename__ = "room_occupants"

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    agreement_id = db.Column(db.Integer, db.ForeignKey("rental_agreements.id", ondelete="SET NULL"), index=True)

    move_in_date = db.Column(db.Date)
    move_out_date = db.Column(db.Date)
    monthly_rent = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default="active", index=True)  # active | moved_out

    room = db.relationship("Room", back_populates="occupants")
    tenant = db.relationship("User", backref=db.backref("occupancies", lazy="dynamic"))
    agreement = db.relationship("RentalAgreement", back_populates="occupants")

    @property
    def is_active(self) -> bool:
        return self.status == "active"


class Favorite(TimestampMixin, db.Model):
    """A specific room a seeker has saved (the heart button).

    Favorites are scoped to the signed-in seeker's own account and to a single
    room, so the side-by-side comparison only ever lists the rooms that seeker
    actually saved.
    """

    __tablename__ = "favorites"
    __table_args__ = (db.UniqueConstraint("user_id", "room_id", name="uq_favorite_user_room"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), index=True)

    user = db.relationship("User", backref=db.backref("favorites", lazy="dynamic", cascade="all, delete-orphan"))
    listing = db.relationship("Property", backref=db.backref("favorited_by", lazy="dynamic", cascade="all, delete-orphan"))
    room = db.relationship("Room", backref=db.backref("favorite_links", lazy="dynamic", cascade="all, delete-orphan"))
