"""Domain constants: roles, enumerations and Minglanilla reference data.

Each enum-like group provides a tuple of stored values plus a ``*_LABELS``
mapping used by templates for human-readable display.
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Users & roles
# ---------------------------------------------------------------------------
ROLE_SEEKER = "seeker"
ROLE_OWNER = "owner"
ROLE_STAFF = "staff"
ROLE_ADMIN = "admin"

ROLES = (ROLE_SEEKER, ROLE_OWNER, ROLE_STAFF, ROLE_ADMIN)
ROLE_LABELS = {
    ROLE_SEEKER: "Seeker / Tenant",
    ROLE_OWNER: "Property Owner",
    ROLE_STAFF: "Property Staff",
    ROLE_ADMIN: "System Administrator",
}
SELF_REGISTERABLE_ROLES = (ROLE_SEEKER, ROLE_OWNER)

USER_STATUS_ACTIVE = "active"
USER_STATUS_INACTIVE = "inactive"
USER_STATUS_SUSPENDED = "suspended"
USER_STATUS_PENDING = "pending"

USER_STATUSES = (USER_STATUS_ACTIVE, USER_STATUS_INACTIVE, USER_STATUS_SUSPENDED, USER_STATUS_PENDING)
USER_STATUS_LABELS = {
    USER_STATUS_ACTIVE: "Active",
    USER_STATUS_INACTIVE: "Inactive",
    USER_STATUS_SUSPENDED: "Suspended",
    USER_STATUS_PENDING: "Pending verification",
}
USER_STATUS_TONES = {
    USER_STATUS_ACTIVE: "success",
    USER_STATUS_INACTIVE: "muted",
    USER_STATUS_SUSPENDED: "danger",
    USER_STATUS_PENDING: "warning",
}

# ---------------------------------------------------------------------------
# Accommodations
# ---------------------------------------------------------------------------
ACCOMMODATION_TYPES = (
    "boarding_house",
    "dormitory",
    "apartment",
    "bed_space",
    "house_for_rent",
)
ACCOMMODATION_TYPE_LABELS = {
    "boarding_house": "Boarding House",
    "dormitory": "Dormitory",
    "apartment": "Apartment",
    "bed_space": "Bed Space",
    "house_for_rent": "House for Rent",
}

ROOM_STATUS_AVAILABLE = "available"
ROOM_STATUS_OCCUPIED = "occupied"
ROOM_STATUS_MAINTENANCE = "maintenance"
ROOM_STATUS_UNAVAILABLE = "unavailable"

ROOM_STATUSES = (ROOM_STATUS_AVAILABLE, ROOM_STATUS_OCCUPIED, ROOM_STATUS_MAINTENANCE, ROOM_STATUS_UNAVAILABLE)
ROOM_STATUS_LABELS = {
    ROOM_STATUS_AVAILABLE: "Available",
    ROOM_STATUS_OCCUPIED: "Occupied",
    ROOM_STATUS_MAINTENANCE: "Under maintenance",
    ROOM_STATUS_UNAVAILABLE: "Unavailable",
}
ROOM_STATUS_TONES = {
    ROOM_STATUS_AVAILABLE: "success",
    ROOM_STATUS_OCCUPIED: "info",
    ROOM_STATUS_MAINTENANCE: "warning",
    ROOM_STATUS_UNAVAILABLE: "muted",
}

# Policies are expressed as paired choices on the listing form.
POLICY_FLAG_GROUPS = (
    ("Allowed", (
        ("female_occupants_only", "Female occupants only"),
        ("male_occupants_only", "Male occupants only"),
        ("pets_allowed", "Pets allowed"),
        ("no_pets_allowed", "No pet allowed"),
        ("visitors_allowed", "Visitors allowed"),
        ("no_visitors", "No visitors allowed"),
        ("overnight_guests_allowed", "Overnight guests"),
        ("no_overnight_guests", "No overnight guests"),
        ("shared_facilities_allowed", "Use of shared facilities"),
        ("no_shared_facilities", "No sharing of facilities"),
        ("curfew_enforced", "With curfew"),
        ("no_curfew", "Without curfew"),
        ("smoking_area_available", "With smoking area"),
        ("no_smoking_area", "Without smoking area"),
    )),
)
POLICY_FLAGS = tuple(flag for _group, flags in POLICY_FLAG_GROUPS for flag in flags)

POLICY_EXCLUSIVE_PAIRS = (
    ("female_occupants_only", "male_occupants_only"),
    ("pets_allowed", "no_pets_allowed"),
    ("visitors_allowed", "no_visitors"),
    ("overnight_guests_allowed", "no_overnight_guests"),
    ("shared_facilities_allowed", "no_shared_facilities"),
    ("curfew_enforced", "no_curfew"),
    ("smoking_area_available", "no_smoking_area"),
)

# Amenity master list seeded on first run (name, category, lucide icon).
DEFAULT_AMENITIES = (
    ("Wi-Fi", "Utilities", "wifi"),
    ("Water supply", "Utilities", "droplets"),
    ("Electricity", "Utilities", "zap"),
    ("Air-conditioning", "Comfort", "snowflake"),
    ("Electric fan", "Comfort", "fan"),
    ("Private bathroom", "Comfort", "shower-head"),
    ("Shared bathroom", "Comfort", "users"),
    ("Kitchen access", "Utilities", "cooking-pot"),
    ("Laundry area", "Utilities", "washing-machine"),
    ("Study area", "Comfort", "book-open"),
    ("Bed frame", "Furnishing", "bed-double"),
    ("Wardrobe / cabinet", "Furnishing", "archive"),
    ("Table and chair", "Furnishing", "armchair"),
    ("Parking space", "Comfort", "car"),
    ("CCTV security", "Security", "cctv"),
    ("Gated entrance", "Security", "door-closed"),
    ("Back-up water tank", "Utilities", "container"),
    ("Back-up generator", "Utilities", "battery-charging"),
)

# ---------------------------------------------------------------------------
# Reservations & agreements
# ---------------------------------------------------------------------------
RESERVATION_PENDING = "pending"
RESERVATION_APPROVED = "approved"
RESERVATION_REJECTED = "rejected"
RESERVATION_CANCELLED = "cancelled"
RESERVATION_EXPIRED = "expired"

RESERVATION_STATUSES = (
    RESERVATION_PENDING,
    RESERVATION_APPROVED,
    RESERVATION_REJECTED,
    RESERVATION_CANCELLED,
    RESERVATION_EXPIRED,
)
RESERVATION_STATUS_LABELS = {
    RESERVATION_PENDING: "Pending",
    RESERVATION_APPROVED: "Approved",
    RESERVATION_REJECTED: "Rejected",
    RESERVATION_CANCELLED: "Cancelled",
    RESERVATION_EXPIRED: "Expired",
}
RESERVATION_STATUS_TONES = {
    RESERVATION_PENDING: "warning",
    RESERVATION_APPROVED: "success",
    RESERVATION_REJECTED: "danger",
    RESERVATION_CANCELLED: "muted",
    RESERVATION_EXPIRED: "danger",
}

# --- Tenancy lifecycle (kept separate from the reservation status) ----------
# Upcoming  -> reservation approved, capacity reserved, tenant not yet arrived.
# Active    -> tenant has physically moved in (counts as an actual occupant).
# Completed -> stay ended and checkout confirmed.
# Ended     -> legacy value for tenancies closed before the move-out workflow.
# Terminated -> stay ended earlier than expected.
AGREEMENT_UPCOMING = "upcoming"
AGREEMENT_ACTIVE = "active"
AGREEMENT_COMPLETED = "completed"
AGREEMENT_ENDED = "ended"
AGREEMENT_TERMINATED = "terminated"
AGREEMENT_STATUSES = (
    AGREEMENT_UPCOMING,
    AGREEMENT_ACTIVE,
    AGREEMENT_COMPLETED,
    AGREEMENT_ENDED,
    AGREEMENT_TERMINATED,
)
AGREEMENT_STATUS_LABELS = {
    AGREEMENT_UPCOMING: "Upcoming",
    AGREEMENT_ACTIVE: "Active",
    AGREEMENT_COMPLETED: "Completed",
    AGREEMENT_ENDED: "Ended",
    AGREEMENT_TERMINATED: "Terminated",
}
AGREEMENT_STATUS_TONES = {
    AGREEMENT_UPCOMING: "warning",
    AGREEMENT_ACTIVE: "success",
    AGREEMENT_COMPLETED: "muted",
    AGREEMENT_ENDED: "muted",
    AGREEMENT_TERMINATED: "danger",
}

# --- Room occupant lifecycle -----------------------------------------------
# Reserved  -> holds a reserved slot until physical move-in is confirmed.
# Active    -> physically moved in; counts toward actual occupants.
# Moved out -> stay ended; the slot is released.
OCCUPANT_RESERVED = "reserved"
OCCUPANT_ACTIVE = "active"
OCCUPANT_MOVED_OUT = "moved_out"

# ---------------------------------------------------------------------------
# Property viewing appointments
# ---------------------------------------------------------------------------
VIEWING_PENDING = "pending"
VIEWING_APPROVED = "approved"
VIEWING_COMPLETED = "completed"
VIEWING_CANCELLED = "cancelled"

VIEWING_STATUSES = (VIEWING_PENDING, VIEWING_APPROVED, VIEWING_COMPLETED, VIEWING_CANCELLED)
VIEWING_STATUS_LABELS = {
    VIEWING_PENDING: "Pending",
    VIEWING_APPROVED: "Approved",
    VIEWING_COMPLETED: "Completed",
    VIEWING_CANCELLED: "Cancelled",
}
VIEWING_STATUS_TONES = {
    VIEWING_PENDING: "warning",
    VIEWING_APPROVED: "success",
    VIEWING_COMPLETED: "info",
    VIEWING_CANCELLED: "muted",
}

# Bookable viewing time slots (24-hour "HH:MM"), hourly from 8AM to 5PM.
VIEWING_TIME_SLOTS = tuple(f"{hour:02d}:00" for hour in range(8, 18))

# --- Tenancy extension requests (subject to owner approval) ----------------
EXTENSION_PENDING = "pending"
EXTENSION_APPROVED = "approved"
EXTENSION_REJECTED = "rejected"
EXTENSION_STATUSES = (EXTENSION_PENDING, EXTENSION_APPROVED, EXTENSION_REJECTED)
EXTENSION_STATUS_LABELS = {
    EXTENSION_PENDING: "Pending",
    EXTENSION_APPROVED: "Approved",
    EXTENSION_REJECTED: "Rejected",
}
EXTENSION_STATUS_TONES = {
    EXTENSION_PENDING: "warning",
    EXTENSION_APPROVED: "success",
    EXTENSION_REJECTED: "danger",
}

# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------
PAYMENT_PENDING = "pending"
PAYMENT_PARTIAL = "partial"
PAYMENT_PAID = "paid"
PAYMENT_OVERDUE = "overdue"
PAYMENT_FAILED = "failed"

PAYMENT_STATUSES = (PAYMENT_PENDING, PAYMENT_PARTIAL, PAYMENT_PAID, PAYMENT_OVERDUE, PAYMENT_FAILED)
PAYMENT_STATUS_LABELS = {
    PAYMENT_PENDING: "Pending",
    PAYMENT_PARTIAL: "Partially paid",
    PAYMENT_PAID: "Paid",
    PAYMENT_OVERDUE: "Overdue",
    PAYMENT_FAILED: "Failed",
}
PAYMENT_STATUS_TONES = {
    PAYMENT_PENDING: "warning",
    PAYMENT_PARTIAL: "info",
    PAYMENT_PAID: "success",
    PAYMENT_OVERDUE: "danger",
    PAYMENT_FAILED: "danger",
}

# How many days before the due date a rent reminder is sent.
PAYMENT_REMINDER_DAYS = 3

TX_PENDING = "pending"
TX_PAID = "paid"
TX_FAILED = "failed"
TX_REFUNDED = "refunded"
TRANSACTION_STATUSES = (TX_PENDING, TX_PAID, TX_FAILED, TX_REFUNDED)
TRANSACTION_STATUS_LABELS = {
    TX_PENDING: "Pending",
    TX_PAID: "Paid",
    TX_FAILED: "Failed",
    TX_REFUNDED: "Refunded",
}
TRANSACTION_STATUS_TONES = {
    TX_PENDING: "warning",
    TX_PAID: "success",
    TX_FAILED: "danger",
    TX_REFUNDED: "muted",
}

PROVIDER_PAYMONGO = "paymongo"
PROVIDER_CASH = "cash"
PROVIDER_BANK = "bank"
PROVIDER_OTHER = "other"
TRANSACTION_PROVIDERS = (PROVIDER_PAYMONGO, PROVIDER_CASH, PROVIDER_BANK, PROVIDER_OTHER)
TRANSACTION_PROVIDER_LABELS = {
    PROVIDER_PAYMONGO: "PayMongo (online)",
    PROVIDER_CASH: "Cash",
    PROVIDER_BANK: "Bank transfer",
    PROVIDER_OTHER: "Other",
}

# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------
MT_SUBMITTED = "submitted"
MT_ACKNOWLEDGED = "acknowledged"
MT_IN_PROGRESS = "in_progress"
MT_RESOLVED = "resolved"
MT_CLOSED = "closed"
MAINTENANCE_STATUSES = (MT_SUBMITTED, MT_ACKNOWLEDGED, MT_IN_PROGRESS, MT_RESOLVED, MT_CLOSED)
MAINTENANCE_STATUS_LABELS = {
    MT_SUBMITTED: "Submitted",
    MT_ACKNOWLEDGED: "Acknowledged",
    MT_IN_PROGRESS: "In progress",
    MT_RESOLVED: "Resolved",
    MT_CLOSED: "Closed",
}
MAINTENANCE_STATUS_TONES = {
    MT_SUBMITTED: "warning",
    MT_ACKNOWLEDGED: "info",
    MT_IN_PROGRESS: "info",
    MT_RESOLVED: "success",
    MT_CLOSED: "muted",
}

PRIORITY_LOW = "low"
PRIORITY_MEDIUM = "medium"
PRIORITY_HIGH = "high"
PRIORITY_URGENT = "urgent"
PRIORITIES = (PRIORITY_LOW, PRIORITY_MEDIUM, PRIORITY_HIGH, PRIORITY_URGENT)
PRIORITY_LABELS = {
    PRIORITY_LOW: "Low",
    PRIORITY_MEDIUM: "Medium",
    PRIORITY_HIGH: "High",
    PRIORITY_URGENT: "Urgent",
}
PRIORITY_TONES = {
    PRIORITY_LOW: "muted",
    PRIORITY_MEDIUM: "info",
    PRIORITY_HIGH: "warning",
    PRIORITY_URGENT: "danger",
}

MAINTENANCE_CATEGORIES = ("plumbing", "electrical", "structural", "cleaning", "appliance", "pest", "other")
MAINTENANCE_CATEGORY_LABELS = {
    "plumbing": "Plumbing",
    "electrical": "Electrical",
    "structural": "Structural / damaged facility",
    "cleaning": "Cleaning",
    "appliance": "Appliance",
    "pest": "Pest control",
    "other": "Other concern",
}

# ---------------------------------------------------------------------------
# Announcements
# ---------------------------------------------------------------------------
ANNOUNCEMENT_CATEGORIES = ("general", "water", "electricity", "cleaning", "payment", "rules", "maintenance")
ANNOUNCEMENT_CATEGORY_LABELS = {
    "general": "General",
    "water": "Water interruption",
    "electricity": "Electricity / maintenance",
    "cleaning": "Cleaning schedule",
    "payment": "Payment reminder",
    "rules": "Building rules",
    "maintenance": "Maintenance update",
}

ANNOUNCEMENT_DRAFT = "draft"
ANNOUNCEMENT_PUBLISHED = "published"
ANNOUNCEMENT_ARCHIVED = "archived"
ANNOUNCEMENT_VISIBILITIES = (ANNOUNCEMENT_DRAFT, ANNOUNCEMENT_PUBLISHED, ANNOUNCEMENT_ARCHIVED)
ANNOUNCEMENT_VISIBILITY_LABELS = {
    ANNOUNCEMENT_DRAFT: "Draft / pending approval",
    ANNOUNCEMENT_PUBLISHED: "Published",
    ANNOUNCEMENT_ARCHIVED: "Archived",
}

# Who receives an announcement. ``all`` = every active tenant of a property,
# ``room`` = tenants whose active occupancy sits in one room, ``selected`` = an
# explicitly chosen set of tenants.
ANNOUNCEMENT_AUDIENCE_ALL = "all"
ANNOUNCEMENT_AUDIENCE_ROOM = "room"
ANNOUNCEMENT_AUDIENCE_SELECTED = "selected"
ANNOUNCEMENT_AUDIENCES = (
    ANNOUNCEMENT_AUDIENCE_ALL,
    ANNOUNCEMENT_AUDIENCE_ROOM,
    ANNOUNCEMENT_AUDIENCE_SELECTED,
)
ANNOUNCEMENT_AUDIENCE_LABELS = {
    ANNOUNCEMENT_AUDIENCE_ALL: "All active tenants in a property",
    ANNOUNCEMENT_AUDIENCE_ROOM: "Tenants of a specific room",
    ANNOUNCEMENT_AUDIENCE_SELECTED: "Selected tenants",
}

# ---------------------------------------------------------------------------
# Operating expenses & monthly budgets
# ---------------------------------------------------------------------------
EXPENSE_ELECTRICITY = "electricity"
EXPENSE_WATER = "water"
EXPENSE_INTERNET = "internet"
EXPENSE_CLEANING = "cleaning"
EXPENSE_REPAIRS = "repairs"
EXPENSE_OTHER = "other"
EXPENSE_CATEGORIES = (
    EXPENSE_ELECTRICITY,
    EXPENSE_WATER,
    EXPENSE_INTERNET,
    EXPENSE_CLEANING,
    EXPENSE_REPAIRS,
    EXPENSE_OTHER,
)
EXPENSE_CATEGORY_LABELS = {
    EXPENSE_ELECTRICITY: "Electricity",
    EXPENSE_WATER: "Water",
    EXPENSE_INTERNET: "Internet",
    EXPENSE_CLEANING: "Cleaning",
    EXPENSE_REPAIRS: "Repairs & maintenance",
    EXPENSE_OTHER: "Other expense",
}
EXPENSE_CATEGORY_ICONS = {
    EXPENSE_ELECTRICITY: "zap",
    EXPENSE_WATER: "droplets",
    EXPENSE_INTERNET: "wifi",
    EXPENSE_CLEANING: "sparkles",
    EXPENSE_REPAIRS: "wrench",
    EXPENSE_OTHER: "receipt",
}

# ---------------------------------------------------------------------------
# Messages (staff <-> owner, staff <-> seeker)
# ---------------------------------------------------------------------------
MESSAGE_GENERAL = "general"
MESSAGE_REPORT = "report"
MESSAGE_CONCERN = "concern"
MESSAGE_INSTRUCTION = "instruction"
MESSAGE_INQUIRY = "inquiry"
MESSAGE_STATUS = "status"
MESSAGE_PAYMENT = "payment"

MESSAGE_CATEGORIES = (
    MESSAGE_GENERAL,
    MESSAGE_REPORT,
    MESSAGE_CONCERN,
    MESSAGE_INSTRUCTION,
    MESSAGE_INQUIRY,
    MESSAGE_STATUS,
    MESSAGE_PAYMENT,
)
MESSAGE_CATEGORY_LABELS = {
    MESSAGE_GENERAL: "General",
    MESSAGE_REPORT: "Update / report",
    MESSAGE_CONCERN: "Concern",
    MESSAGE_INSTRUCTION: "Instruction",
    MESSAGE_INQUIRY: "Inquiry",
    MESSAGE_STATUS: "Reservation status",
    MESSAGE_PAYMENT: "Payment matter",
}
MESSAGE_CATEGORY_TONES = {
    MESSAGE_GENERAL: "muted",
    MESSAGE_REPORT: "info",
    MESSAGE_CONCERN: "warning",
    MESSAGE_INSTRUCTION: "success",
    MESSAGE_INQUIRY: "info",
    MESSAGE_STATUS: "info",
    MESSAGE_PAYMENT: "warning",
}

# A staff review of a reservation only *recommends*; the owner decides.
REVIEW_RECOMMEND_APPROVE = "approve"
REVIEW_RECOMMEND_REJECT = "reject"
REVIEW_RECOMMEND_INFO = "info"
REVIEW_RECOMMENDATIONS = (REVIEW_RECOMMEND_APPROVE, REVIEW_RECOMMEND_REJECT, REVIEW_RECOMMEND_INFO)
REVIEW_RECOMMENDATION_LABELS = {
    REVIEW_RECOMMEND_APPROVE: "Recommend approval",
    REVIEW_RECOMMEND_REJECT: "Recommend decline",
    REVIEW_RECOMMEND_INFO: "Needs more information",
}

# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
TASK_OPEN = "open"
TASK_IN_PROGRESS = "in_progress"
TASK_DONE = "done"
TASK_CANCELLED = "cancelled"
TASK_STATUSES = (TASK_OPEN, TASK_IN_PROGRESS, TASK_DONE, TASK_CANCELLED)
TASK_STATUS_LABELS = {
    TASK_OPEN: "Open",
    TASK_IN_PROGRESS: "In progress",
    TASK_DONE: "Completed",
    TASK_CANCELLED: "Cancelled",
}
TASK_STATUS_TONES = {
    TASK_OPEN: "warning",
    TASK_IN_PROGRESS: "info",
    TASK_DONE: "success",
    TASK_CANCELLED: "muted",
}

# ---------------------------------------------------------------------------
# Reviews & reports
# ---------------------------------------------------------------------------
REVIEW_PUBLISHED = "published"
REVIEW_HIDDEN = "hidden"
REVIEW_STATUSES = (REVIEW_PUBLISHED, REVIEW_HIDDEN)
REVIEW_STATUS_LABELS = {REVIEW_PUBLISHED: "Published", REVIEW_HIDDEN: "Hidden"}

REPORT_OPEN = "open"
REPORT_REVIEWING = "reviewing"
REPORT_RESOLVED = "resolved"
REPORT_DISMISSED = "dismissed"
REPORT_STATUSES = (REPORT_OPEN, REPORT_REVIEWING, REPORT_RESOLVED, REPORT_DISMISSED)
REPORT_STATUS_LABELS = {
    REPORT_OPEN: "Open",
    REPORT_REVIEWING: "Under review",
    REPORT_RESOLVED: "Resolved",
    REPORT_DISMISSED: "Dismissed",
}
REPORT_STATUS_TONES = {
    REPORT_OPEN: "warning",
    REPORT_REVIEWING: "info",
    REPORT_RESOLVED: "success",
    REPORT_DISMISSED: "muted",
}

# ---------------------------------------------------------------------------
# Destinations
# ---------------------------------------------------------------------------
DESTINATION_CATEGORIES = ("school", "mall", "hospital", "government", "workplace", "transport", "landmark", "other")
DESTINATION_CATEGORY_LABELS = {
    "school": "School / educational institution",
    "mall": "Shopping center / mall",
    "hospital": "Hospital / health facility",
    "government": "Government office",
    "workplace": "Workplace / business center",
    "transport": "Transport terminal",
    "landmark": "Landmark / recreational",
    "other": "Other establishment",
}
DESTINATION_CATEGORY_ICONS = {
    "school": "graduation-cap",
    "mall": "shopping-bag",
    "hospital": "stethoscope",
    "government": "landmark",
    "workplace": "briefcase",
    "transport": "bus",
    "landmark": "trees",
    "other": "map-pin",
}

# ---------------------------------------------------------------------------
# Minglanilla reference data
# ---------------------------------------------------------------------------
MUNICIPALITY = "Minglanilla"
PROVINCE = "Cebu"
MUNICIPALITY_CENTER = (10.2458, 123.7960)
POSTAL_CODE = "6046"

# The 19 official barangays (PSA / PhilAtlas).
BARANGAYS = (
    "Cadulawan",
    "Calajo-an",
    "Camp 7",
    "Camp 8",
    "Cuanos",
    "Guindaruhan",
    "Linao",
    "Manduang",
    "Pakigne",
    "Poblacion Ward I",
    "Poblacion Ward II",
    "Poblacion Ward III",
    "Poblacion Ward IV",
    "Tubod",
    "Tulay",
    "Tunghaan",
    "Tungkil",
    "Tungkop",
    "Vito",
)

# Approximate barangay centroids used for demo proximity calculations.
# Coordinates are approximate demonstration values within Minglanilla only.
BARANGAY_COORDS = {
    "Cadulawan": (10.2601, 123.7396),
    "Calajo-an": (10.2360, 123.7883),
    "Camp 7": (10.2723, 123.7551),
    "Camp 8": (10.2762, 123.7604),
    "Cuanos": (10.2681, 123.7482),
    "Guindaruhan": (10.2532, 123.7421),
    "Linao": (10.2624, 123.8021),
    "Manduang": (10.2451, 123.7352),
    "Pakigne": (10.2531, 123.7976),
    "Poblacion Ward I": (10.2471, 123.7951),
    "Poblacion Ward II": (10.2465, 123.7958),
    "Poblacion Ward III": (10.2441, 123.7940),
    "Poblacion Ward IV": (10.2424, 123.7924),
    "Tubod": (10.2402, 123.7921),
    "Tulay": (10.2285, 123.7831),
    "Tunghaan": (10.2693, 123.8062),
    "Tungkil": (10.2321, 123.7856),
    "Tungkop": (10.2233, 123.7801),
    "Vito": (10.2583, 123.8004),
}

# Length-of-stay options used in preferences and reservations (months).
STAY_DURATION_OPTIONS = (1, 3, 6, 12, 24, 36)
