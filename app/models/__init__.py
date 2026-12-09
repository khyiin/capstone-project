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
    TenancyExtension,
    TenantPreference,
    TenantPreferredAmenity,
    TenantPreferredBarangay,
    TenantPreferredDestination,
    TenantPreferredPolicy,
)
from .finance import Expense, OperatingBudget, Payment, PaymentTransaction
from .operations import (
    ActivityLog,
    Announcement,
    AnnouncementRecipient,
    MaintenanceRequest,
    MaintenanceUpdate,
    Message,
    Notification,
    ReservationReview,
    Review,
    Task,
    ViewingAppointment,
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
    "TenancyExtension",
    "Favorite",
    "Payment",
    "PaymentTransaction",
    "Expense",
    "OperatingBudget",
    "Announcement",
    "AnnouncementRecipient",
    "MaintenanceRequest",
    "MaintenanceUpdate",
    "Task",
    "Review",
    "Notification",
    "Message",
    "ReservationReview",
    "ViewingAppointment",
    "ActivityLog",
]
