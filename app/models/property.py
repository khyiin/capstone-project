"""Properties, photos, amenities, room types, rooms and destinations."""
from __future__ import annotations

from .. import constants as C
from ..extensions import db
from .base import TimestampMixin


class Amenity(TimestampMixin, db.Model):
    """Master list of amenities that can be attached to properties."""

    __tablename__ = "amenities"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)
    category = db.Column(db.String(60))
    icon = db.Column(db.String(60), default="check")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Amenity {self.name}>"


class PropertyAmenity(db.Model):
    __tablename__ = "property_amenities"

    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), primary_key=True)
    amenity_id = db.Column(db.Integer, db.ForeignKey("amenities.id", ondelete="CASCADE"), primary_key=True)

    listing = db.relationship("Property", back_populates="amenity_links")
    amenity = db.relationship("Amenity")


class Property(TimestampMixin, db.Model):
    """A rental accommodation listing owned by a property owner."""

    __tablename__ = "properties"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    name = db.Column(db.String(160), nullable=False)
    accommodation_type = db.Column(db.Enum(*C.ACCOMMODATION_TYPES, name="accommodation_type"), nullable=False, index=True)
    group_name = db.Column(db.String(120), index=True)
    floor = db.Column(db.String(30))
    capacity = db.Column(db.Integer, nullable=False, default=1)
    description = db.Column(db.Text)

    address_line = db.Column(db.String(190))
    barangay = db.Column(db.String(80), nullable=False, index=True)
    city = db.Column(db.String(80), nullable=False, default=C.MUNICIPALITY)
    province = db.Column(db.String(80), nullable=False, default=C.PROVINCE)
    postal_code = db.Column(db.String(10), default=C.POSTAL_CODE)

    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)

    monthly_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)

    # Rental rules & policy flags. "Allowed" flags default on for an open
    # house; restriction flags default off and are switched on by the owner.
    allow_students = db.Column(db.Boolean, nullable=False, default=True)
    allow_families = db.Column(db.Boolean, nullable=False, default=False)
    allow_couples = db.Column(db.Boolean, nullable=False, default=True)
    allow_male = db.Column(db.Boolean, nullable=False, default=True)
    allow_female = db.Column(db.Boolean, nullable=False, default=True)
    visitors_allowed = db.Column(db.Boolean, nullable=False, default=True)
    pets_allowed = db.Column(db.Boolean, nullable=False, default=False)
    smoking_allowed = db.Column(db.Boolean, nullable=False, default=False)
    cooking_allowed = db.Column(db.Boolean, nullable=False, default=True)
    aircon_allowed = db.Column(db.Boolean, nullable=False, default=True)

    curfew_enforced = db.Column(db.Boolean, nullable=False, default=False)
    no_overnight_guests = db.Column(db.Boolean, nullable=False, default=False)
    no_alcohol = db.Column(db.Boolean, nullable=False, default=False)
    no_loud_noise = db.Column(db.Boolean, nullable=False, default=True)
    female_occupants_only = db.Column(db.Boolean, nullable=False, default=False)
    male_occupants_only = db.Column(db.Boolean, nullable=False, default=False)
    no_pets_allowed = db.Column(db.Boolean, nullable=False, default=False)
    no_visitors = db.Column(db.Boolean, nullable=False, default=False)
    overnight_guests_allowed = db.Column(db.Boolean, nullable=False, default=False)
    shared_facilities_allowed = db.Column(db.Boolean, nullable=False, default=False)
    no_shared_facilities = db.Column(db.Boolean, nullable=False, default=False)
    no_curfew = db.Column(db.Boolean, nullable=False, default=False)
    smoking_area_available = db.Column(db.Boolean, nullable=False, default=False)
    no_smoking_area = db.Column(db.Boolean, nullable=False, default=False)

    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    is_sample = db.Column(db.Boolean, nullable=False, default=False)

    owner = db.relationship("User", backref=db.backref("properties", lazy="dynamic"))
    photos = db.relationship(
        "PropertyPhoto", back_populates="listing", cascade="all, delete-orphan", order_by="PropertyPhoto.sort_order"
    )
    amenity_links = db.relationship("PropertyAmenity", back_populates="listing", cascade="all, delete-orphan")
    room_types = db.relationship("RoomType", back_populates="listing", cascade="all, delete-orphan")
    rooms = db.relationship("Room", back_populates="listing", cascade="all, delete-orphan")
    staff_assignments = db.relationship("PropertyStaff", back_populates="listing", cascade="all, delete-orphan")

    # --- Convenience --------------------------------------------------------
    @property
    def amenities(self) -> list[Amenity]:
        return [link.amenity for link in self.amenity_links if link.amenity]

    @property
    def primary_photo(self) -> str | None:
        for photo in self.photos:
            if photo.is_primary:
                return photo.url
        return self.photos[0].url if self.photos else None

    @property
    def available_rooms(self) -> list["Room"]:
        return [r for r in self.rooms if r.is_reservable]

    @property
    def reservable_room(self) -> "Room | None":
        return next((r for r in self.rooms if r.is_reservable), None)

    @property
    def available_room_count(self) -> int:
        return len(self.available_rooms)

    @property
    def total_capacity(self) -> int:
        return sum(r.open_slots for r in self.rooms)

    @property
    def type_label(self) -> str:
        return C.ACCOMMODATION_TYPE_LABELS.get(self.accommodation_type, self.accommodation_type)

    @property
    def location_label(self) -> str:
        return f"{self.barangay}, {self.city}"

    @property
    def price_label(self) -> str:
        return f"PHP {float(self.monthly_price or 0):,.0f}"

    @property
    def policy_summary(self) -> list[str]:
        out = []
        for flag, label in C.POLICY_FLAGS:
            if getattr(self, flag, False):
                out.append(label)
        return out

    @property
    def policy_allowed(self) -> list[str]:
        restricted = {
            "no_pets_allowed",
            "no_visitors",
            "no_overnight_guests",
            "no_shared_facilities",
            "curfew_enforced",
            "no_smoking_area",
        }
        return [label for flag, label in C.POLICY_FLAGS
                if flag not in restricted and getattr(self, flag, False)]

    @property
    def policy_restricted(self) -> list[str]:
        restricted = {
            "no_pets_allowed",
            "no_visitors",
            "no_overnight_guests",
            "no_shared_facilities",
            "curfew_enforced",
            "no_smoking_area",
        }
        return [label for flag, label in C.POLICY_FLAGS
                if flag in restricted and getattr(self, flag, False)]

    @property
    def availability_label(self) -> str:
        if self.reservable_room:
            return "Available"
        if self.rooms and all(r.availability_label == "Occupied" for r in self.rooms):
            return "Occupied"
        return "Unavailable"

    def coords(self) -> tuple[float, float] | None:
        if self.latitude is None or self.longitude is None:
            return None
        return (float(self.latitude), float(self.longitude))

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Property {self.id} {self.name}>"


class PropertyPhoto(TimestampMixin, db.Model):
    __tablename__ = "property_photos"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    url = db.Column(db.String(500), nullable=False)
    caption = db.Column(db.String(190))
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    listing = db.relationship("Property", back_populates="photos")


class RoomType(TimestampMixin, db.Model):
    """A reusable room category for a property (e.g. 'Single', 'Shared 4-bed')."""

    __tablename__ = "room_types"

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=1)
    monthly_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    description = db.Column(db.String(255))

    listing = db.relationship("Property", back_populates="room_types")
    rooms = db.relationship("Room", back_populates="room_type")


class Room(TimestampMixin, db.Model):
    """A physical room / bed space within a property."""

    __tablename__ = "rooms"
    __table_args__ = (db.UniqueConstraint("property_id", "room_number", name="uq_property_room_number"),)

    id = db.Column(db.Integer, primary_key=True)
    property_id = db.Column(db.Integer, db.ForeignKey("properties.id", ondelete="CASCADE"), nullable=False, index=True)
    room_type_id = db.Column(db.Integer, db.ForeignKey("room_types.id", ondelete="SET NULL"), index=True)

    room_number = db.Column(db.String(30), nullable=False)
    floor = db.Column(db.String(30))
    capacity = db.Column(db.Integer, nullable=False, default=1)
    monthly_price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    status = db.Column(db.Enum(*C.ROOM_STATUSES, name="room_status"), nullable=False, default=C.ROOM_STATUS_AVAILABLE, index=True)
    description = db.Column(db.Text)

    listing = db.relationship("Property", back_populates="rooms")
    room_type = db.relationship("RoomType", back_populates="rooms")
    occupants = db.relationship("RoomOccupant", back_populates="room", cascade="all, delete-orphan")
    photos = db.relationship("RoomPhoto", back_populates="room", cascade="all, delete-orphan", order_by="RoomPhoto.sort_order")

    @property
    def active_occupants(self) -> list["RoomOccupant"]:
        """Occupants who have physically moved in (actual occupants)."""
        return [o for o in self.occupants if o.status == C.OCCUPANT_ACTIVE]

    @property
    def reserved_occupants(self) -> list["RoomOccupant"]:
        """Approved tenants holding a reserved slot but not yet moved in."""
        return [o for o in self.occupants if o.status == C.OCCUPANT_RESERVED]

    @property
    def occupied_slots(self) -> int:
        """Slots taken by tenants who have actually moved in."""
        return sum(
            max(1, int(occupant.agreement.reservation.occupants or 1))
            if occupant.agreement and occupant.agreement.reservation
            else 1
            for occupant in self.active_occupants
        )

    @property
    def reserved_slots(self) -> int:
        """Slots held by approved reservations awaiting move-in."""
        return sum(
            max(1, int(occupant.agreement.reservation.occupants or 1))
            if occupant.agreement and occupant.agreement.reservation
            else 1
            for occupant in self.reserved_occupants
        )

    @property
    def open_slots(self) -> int:
        """Available slots: capacity minus actual occupants minus reserved slots.

        Only an administrative block (maintenance / unavailable) zeroes the
        count. The stored "occupied" status is *not* used here on purpose, so a
        room that still has free slots is never hidden just because its status
        field is stale.
        """
        if self.status in (C.ROOM_STATUS_MAINTENANCE, C.ROOM_STATUS_UNAVAILABLE):
            return 0
        return max(0, int(self.capacity or 0) - self.occupied_slots - self.reserved_slots)

    @property
    def available_slots(self) -> int:
        """Alias for :attr:`open_slots` (capacity left to offer a new tenant)."""
        return self.open_slots

    @property
    def is_full(self) -> bool:
        return self.open_slots <= 0

    @property
    def is_reservable(self) -> bool:
        """Whether this room can still receive a reservation request.

        Availability is derived from capacity minus actual occupants minus
        reserved slots. A room is only unavailable when it is administratively
        blocked (maintenance or explicitly marked unavailable) or every slot has
        been committed. The stored ``status`` field for available/occupied is
        intentionally NOT used here — it may be stale. Only the real counts
        decide whether a seeker can make a new reservation, so a partially
        occupied or partially reserved shared room stays bookable as long as
        open_slots > 0.
        """
        if self.status in (C.ROOM_STATUS_MAINTENANCE, C.ROOM_STATUS_UNAVAILABLE):
            return False
        return self.open_slots > 0

    @property
    def availability_label(self) -> str:
        if self.status == C.ROOM_STATUS_MAINTENANCE:
            return "Under maintenance"
        if self.status == C.ROOM_STATUS_UNAVAILABLE:
            return "Unavailable"
        return "Available" if self.is_reservable else "Occupied"

    def sync_status(self) -> None:
        """Align the stored status with real occupancy.

        Keeps administrative blocks (maintenance / unavailable) untouched;
        otherwise flips the room to "occupied" only when every slot is filled,
        and back to "available" as soon as a slot frees up.
        """
        if self.status in (C.ROOM_STATUS_MAINTENANCE, C.ROOM_STATUS_UNAVAILABLE):
            return
        self.status = C.ROOM_STATUS_OCCUPIED if self.is_full else C.ROOM_STATUS_AVAILABLE

    @property
    def availability_tone(self) -> str:
        return {
            "Available": "success",
            "Occupied": "info",
            "Under maintenance": "warning",
            "Unavailable": "muted",
        }[self.availability_label]

    @property
    def status_label(self) -> str:
        return C.ROOM_STATUS_LABELS.get(self.status, self.status)

    @property
    def status_tone(self) -> str:
        return C.ROOM_STATUS_TONES.get(self.status, "muted")

    @property
    def display_name(self) -> str:
        return f"Room {self.room_number}"

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Room {self.id} {self.room_number}>"


class RoomPhoto(TimestampMixin, db.Model):
    """A photo attached to a specific room (not the whole property)."""

    __tablename__ = "room_photos"

    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    url = db.Column(db.String(500), nullable=False)
    is_primary = db.Column(db.Boolean, nullable=False, default=False)
    sort_order = db.Column(db.Integer, nullable=False, default=0)

    room = db.relationship("Room", back_populates="photos")


class Destination(TimestampMixin, db.Model):
    """A real point of interest within Minglanilla used for proximity search."""

    __tablename__ = "destinations"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, index=True)
    category = db.Column(db.Enum(*C.DESTINATION_CATEGORIES, name="destination_category"), nullable=False, index=True)
    description = db.Column(db.String(255))
    address_line = db.Column(db.String(190))
    barangay = db.Column(db.String(80), nullable=False, index=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    image_url = db.Column(db.String(500))

    @property
    def category_label(self) -> str:
        return C.DESTINATION_CATEGORY_LABELS.get(self.category, self.category)

    @property
    def icon(self) -> str:
        return C.DESTINATION_CATEGORY_ICONS.get(self.category, "map-pin")

    def coords(self) -> tuple[float, float]:
        return (float(self.latitude), float(self.longitude))

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Destination {self.name}>"
