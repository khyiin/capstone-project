"""Database models.

Importing this package registers every table on the SQLAlchemy metadata.
"""
from .base import TimestampMixin, utcnow
from .user import Report, StaffPermission, PropertyStaff, User
from .property import (
    Amenity,
    Destination,
    Property,
    PropertyAmenity,
    PropertyPhoto,
    Room,
    RoomPhoto,
    RoomType,
)
from .tenancy import (
    Favorite,
    RentalAgreement,
    Reservation,
    RoomOccupant,
    TenantPreference,
    TenantPreferredAmenity,
    TenantPreferredBarangay,
    TenantPreferredDestination,
    TenantPreferredPolicy,
)
from .finance import Payment, PaymentTransaction
from .operations import (
    ActivityLog,
    Announcement,
    MaintenanceRequest,
    MaintenanceUpdate,
    Message,
    Notification,
    ReservationReview,
    Review,
    Task,
)

__all__ = [
    "TimestampMixin",
    "utcnow",
    "User",
    "StaffPermission",
    "PropertyStaff",
    "Report",
    "Property",
    "PropertyPhoto",
    "Amenity",
    "PropertyAmenity",
    "RoomType",
    "Room",
    "RoomPhoto",
    "Destination",
    "TenantPreference",
    "TenantPreferredAmenity",
    "TenantPreferredDestination",
    "TenantPreferredBarangay",
    "TenantPreferredPolicy",
    "Reservation",
    "RentalAgreement",
    "RoomOccupant",
    "Favorite",
    "Payment",
    "PaymentTransaction",
    "Announcement",
    "MaintenanceRequest",
    "MaintenanceUpdate",
    "Task",
    "Review",
    "Notification",
    "Message",
    "ReservationReview",
    "ActivityLog",
]
