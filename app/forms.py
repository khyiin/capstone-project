"""WTForms definitions.

Multi-select collections (amenities, destinations, barangays, policy flags)
are read directly from ``request.form`` in the views so the markup stays
explicit and accessible; the forms below cover scalar fields.
"""
from __future__ import annotations

import re
from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    DecimalField,
    HiddenField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    ValidationError,
)

from . import constants as C


# ---------------------------------------------------------------------------
# Reusable field validators (server-side; the browser is never trusted alone)
# ---------------------------------------------------------------------------
_PHONE_ALLOWED = re.compile(r"^[+()\d\s.\-]+$")


def validate_contact_number(form, field):
    """A usable contact number: 7-15 digits, only phone punctuation."""
    raw = (field.data or "").strip()
    if not raw:
        return
    if not _PHONE_ALLOWED.match(raw):
        raise ValidationError("Enter a valid contact number (digits, spaces and + - ( ) only).")
    digits = re.sub(r"\D", "", raw)
    if not (7 <= len(digits) <= 15):
        raise ValidationError("Contact number must contain 7 to 15 digits.")


def validate_person_name(form, field):
    """Names must be letters (any language), spaces, hyphens or apostrophes."""
    raw = (field.data or "").strip()
    if not raw:
        return
    if not re.match(r"^[^\W\d_][^\W\d_ .'\-]*$", raw):
        raise ValidationError("Enter a valid name using letters, spaces, hyphens or apostrophes only.")


def validate_not_past_date(form, field):
    """Reject a date that is already in the past."""
    if field.data is None:
        return
    if field.data < date.today():
        raise ValidationError("The date cannot be in the past.")


def validate_not_future_date(form, field):
    """Reject a date that is in the future (e.g. a date of birth)."""
    if field.data is None:
        return
    if field.data > date.today():
        raise ValidationError("The date cannot be in the future.")



def _choices(values, labels=None):
    if labels:
        return [(v, labels.get(v, v)) for v in values]
    return [(v, v.replace("_", " ").title()) for v in values]


def parse_stay_duration(text: str | None) -> int | None:
    """Parse a typed length of stay into whole months.

    Understands plain numbers (treated as months) and free text such as
    ``"6 months"``, ``"1 year"``, ``"18 months"`` or ``"1 year 6 months"``.
    Returns ``None`` when nothing usable (or an out-of-range value) is found.
    """
    if not text:
        return None
    raw = " ".join(str(text).strip().lower().split())
    if not raw:
        return None
    total = 0.0
    found = False
    for number, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]*)", raw):
        if unit.startswith("y"):
            multiplier = 12.0
        elif unit.startswith("mo") or unit.startswith("mth") or unit in ("m", ""):
            multiplier = 1.0
        else:
            continue
        total += float(number) * multiplier
        found = True
    if not found:
        return None
    months = int(round(total))
    return months if 1 <= months <= 120 else None


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
class LoginForm(FlaskForm):
    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=190)])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6, max=200)])
    remember = BooleanField("Keep me signed in")


class RegistrationForm(FlaskForm):
    role = SelectField("I am registering as", choices=[
        (C.ROLE_SEEKER, "A seeker / tenant looking for a place"),
        (C.ROLE_OWNER, "A property owner listing affordable rentals"),
    ], validators=[DataRequired()])

    first_name = StringField("First name", validators=[DataRequired(), Length(max=80), validate_person_name])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=80), validate_person_name])
    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=190)])

    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=200)])
    confirm_password = PasswordField("Confirm password",
                                     validators=[DataRequired(), EqualTo("password", message="Passwords must match.")])
    accept_terms = BooleanField("I agree to the terms of use and privacy notice")

    def validate_accept_terms(self, field):
        if not field.data:
            raise ValidationError("You must accept the terms to continue.")


# ---------------------------------------------------------------------------
# Seeker: search & preferences
# ---------------------------------------------------------------------------
class SearchForm(FlaskForm):
    class Meta:
        csrf = False  # GET search form

    q = StringField("Keyword", validators=[Optional(), Length(max=120)])
    barangay = SelectField("Barangay", choices=[("", "All barangays")] + [(b, b) for b in C.BARANGAYS],
                           validators=[Optional()])
    accommodation_type = SelectField("Type", choices=[("", "All types")] + list(C.ACCOMMODATION_TYPE_LABELS.items()),
                                     validators=[Optional()])
    min_price = DecimalField("Minimum budget", validators=[Optional(), NumberRange(min=0)], places=2)
    max_price = DecimalField("Maximum budget", validators=[Optional(), NumberRange(min=0)], places=2)
    room_capacity = IntegerField("Room capacity", validators=[Optional(), NumberRange(min=1, max=20)])
    destination_id = SelectField("Near destination", coerce=int, choices=[(0, "Anywhere in Minglanilla")],
                                 validators=[Optional()])
    max_distance_km = DecimalField("Within distance (km)", validators=[Optional(), NumberRange(min=0.5, max=25)], places=1)


class PreferenceForm(FlaskForm):
    """The seeker's saved facility and policy preferences."""


class ReservationForm(FlaskForm):
    occupants = IntegerField("Number of occupants", validators=[DataRequired(), NumberRange(min=1, max=20)], default=1)
    move_in_date = DateField("Target move-in date", validators=[DataRequired(), validate_not_past_date])
    stay_duration_months = StringField("Length of stay", validators=[DataRequired(), Length(max=40)])
    contact_phone = StringField("Contact number", validators=[DataRequired(), Length(min=7, max=30), validate_contact_number])
    message = TextAreaField("Message to the owner (optional)", validators=[Optional(), Length(max=800)])

    def validate_stay_duration_months(self, field) -> None:
        months = parse_stay_duration(field.data)
        if months is None:
            raise ValidationError(
                "Enter a valid length of stay, e.g. 6 months, 1 year, or 18 months."
            )
        self.stay_months = months

    @property
    def parsed_stay_months(self) -> int | None:
        """Whole months parsed from the free-text length-of-stay field."""
        return getattr(self, "stay_months", None)


class CancellationForm(FlaskForm):
    reason = TextAreaField("Reason for cancelling", validators=[Optional(), Length(max=400)])


def time_label(value: str) -> str:
    """Render a "HH:MM" 24-hour slot as a friendly 12-hour label."""
    try:
        hour, minute = (int(part) for part in str(value).split(":", 1))
    except (ValueError, AttributeError):
        return str(value)
    suffix = "AM" if hour < 12 else "PM"
    display = hour % 12 or 12
    return f"{display}:{minute:02d} {suffix}"


VIEWING_TIME_CHOICES = [(slot, time_label(slot)) for slot in C.VIEWING_TIME_SLOTS]


class ViewingRequestForm(FlaskForm):
    """A tenant's request to visit an accommodation before reserving."""

    preferred_date = DateField("Preferred date", validators=[DataRequired(), validate_not_past_date])
    preferred_time = SelectField("Preferred time", choices=VIEWING_TIME_CHOICES, validators=[DataRequired()])
    message = TextAreaField("Message to the property (optional)", validators=[Optional(), Length(max=800)])


class ViewingDecisionForm(FlaskForm):
    """Owner/staff decision on a viewing request."""

    action = SelectField("Decision", choices=[
        ("approve", "Approve the requested schedule"),
        ("alternative", "Suggest another date and time"),
        ("complete", "Mark appointment as completed"),
        ("cancel", "Cancel the appointment"),
    ], validators=[DataRequired()])
    assigned_staff_id = SelectField("Assigned viewing personnel", coerce=int, choices=[(0, "Unassigned")],
                                    validators=[Optional()])
    alternative_date = DateField("Alternative date", validators=[Optional(), validate_not_past_date])
    alternative_time = SelectField("Alternative time", choices=[("", "Select time")] + VIEWING_TIME_CHOICES,
                                   validators=[Optional()])
    note = TextAreaField("Note to the tenant (optional)", validators=[Optional(), Length(max=600)])


class ViewingResponseForm(FlaskForm):
    """A tenant's accept/decline of a suggested alternative schedule."""

    action = SelectField("Response", choices=[("accept", "Accept the new schedule"), ("decline", "Decline")],
                         validators=[DataRequired()])
    note = TextAreaField("Message (optional)", validators=[Optional(), Length(max=400)])


class TenancyExtensionForm(FlaskForm):
    """An active tenant's request to extend their stay beyond the agreed end date."""

    requested_end_date = DateField("New end date", validators=[DataRequired(), validate_not_past_date])
    note = TextAreaField("Reason (optional)", validators=[Optional(), Length(max=600)])


class ExtensionDecisionForm(FlaskForm):
    """The owner's decision on a tenant's extension request."""

    action = SelectField("Decision", choices=[("approve", "Approve the extension"), ("reject", "Reject")],
                         validators=[DataRequired()])
    note = TextAreaField("Note to the tenant (optional)", validators=[Optional(), Length(max=600)])


class ReviewForm(FlaskForm):
    rating = HiddenField("Overall rating", default="5")
    cleanliness_rating = HiddenField("Cleanliness", default="5")
    safety_rating = HiddenField("Safety and security", default="5")
    value_rating = HiddenField("Value for money", default="5")
    comment = TextAreaField("Your review", validators=[DataRequired(), Length(min=10, max=1200)])


class MaintenanceForm(FlaskForm):
    title = StringField("Concern title", validators=[DataRequired(), Length(max=160)])
    category = SelectField("Category", choices=list(C.MAINTENANCE_CATEGORY_LABELS.items()), validators=[DataRequired()])
    priority = SelectField("Priority", choices=list(C.PRIORITY_LABELS.items()), validators=[DataRequired()],
                           default=C.PRIORITY_MEDIUM)
    description = TextAreaField("Describe the concern", validators=[DataRequired(), Length(min=10, max=1500)])


class ProfileForm(FlaskForm):
    first_name = StringField("First name", validators=[DataRequired(), Length(max=80), validate_person_name])
    middle_name = StringField("Middle name (optional)", validators=[Optional(), Length(max=80), validate_person_name])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=80), validate_person_name])
    phone = StringField("Mobile number", validators=[DataRequired(), Length(min=7, max=30), validate_contact_number])
    gender = SelectField("Gender", choices=[("", "Prefer not to say"), ("Male", "Male"), ("Female", "Female")],
                         validators=[Optional()])
    birthdate = DateField("Date of birth", validators=[Optional(), validate_not_future_date])
    barangay = SelectField("Barangay", choices=[("", "Select barangay")] + [(b, b) for b in C.BARANGAYS],
                           validators=[Optional()])
    address_line = StringField("Street / address", validators=[Optional(), Length(max=190)])


class PasswordChangeForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired(), Length(min=6, max=200)])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=8, max=200)])
    confirm_password = PasswordField("Confirm new password",
                                     validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")])


# ---------------------------------------------------------------------------
# Owner
# ---------------------------------------------------------------------------
class PropertyForm(FlaskForm):
    """Shared property-level details only.

    Individual room fields (room number, floor, capacity, price, room photos)
    belong to ``RoomForm`` and are managed from the room management section.
    """

    name = StringField("Property name", validators=[DataRequired(), Length(max=160)])
    accommodation_type = SelectField("Accommodation type", choices=list(C.ACCOMMODATION_TYPE_LABELS.items()),
                                     validators=[DataRequired()])
    description = TextAreaField("Description", validators=[Optional(), Length(max=3000)])
    address_line = StringField("Street / address", validators=[Optional(), Length(max=190)])
    barangay = SelectField("Barangay", choices=[(b, b) for b in C.BARANGAYS], validators=[DataRequired()])
    # Coordinates are set by clicking the map picker, not typed by hand.
    latitude = HiddenField("Latitude")
    longitude = HiddenField("Longitude")
    is_active = BooleanField("Published (visible to seekers)", default=True)


class RoomTypeForm(FlaskForm):
    name = StringField("Room type name", validators=[DataRequired(), Length(max=80)])
    capacity = IntegerField("Capacity (occupants)", validators=[DataRequired(), NumberRange(min=1, max=20)], default=1)
    monthly_price = DecimalField("Monthly price", validators=[DataRequired(), NumberRange(min=0)], places=2)
    description = StringField("Short description", validators=[Optional(), Length(max=255)])


class RoomForm(FlaskForm):
    room_number = StringField("Room number / label", validators=[DataRequired(), Length(max=30)])
    floor = StringField("Floor", validators=[Optional(), Length(max=30)])
    capacity = IntegerField("Capacity (occupants)", validators=[DataRequired(), NumberRange(min=1, max=30)], default=1)
    monthly_price = DecimalField("Monthly price", validators=[DataRequired(), NumberRange(min=0)], places=2)
    status = SelectField("Status", choices=list(C.ROOM_STATUS_LABELS.items()), validators=[DataRequired()],
                         default=C.ROOM_STATUS_AVAILABLE)
    description = TextAreaField("Room description", validators=[Optional(), Length(max=2000)])


class AnnouncementForm(FlaskForm):
    scope = SelectField("Post to", choices=[], coerce=int, validators=[DataRequired()])
    audience = SelectField("Audience", choices=list(C.ANNOUNCEMENT_AUDIENCE_LABELS.items()),
                           validators=[DataRequired()], default=C.ANNOUNCEMENT_AUDIENCE_ALL)
    room_id = SelectField("Room", coerce=int, choices=[(0, "Any room")], validators=[Optional()])
    title = StringField("Title", validators=[DataRequired(), Length(max=180)])
    category = SelectField("Category", choices=list(C.ANNOUNCEMENT_CATEGORY_LABELS.items()),
                           validators=[DataRequired()], default="general")
    body = TextAreaField("Announcement", validators=[DataRequired(), Length(min=10, max=4000)])
    publish_at = DateField("Schedule for (optional)", validators=[Optional(), validate_not_past_date])
    publish = BooleanField("Publish immediately", default=True)


class TaskForm(FlaskForm):
    property_id = SelectField("Property", coerce=int, choices=[], validators=[DataRequired()])
    assigned_to_id = SelectField("Assign to staff", coerce=int, choices=[(0, "Unassigned")], validators=[Optional()])
    title = StringField("Task title", validators=[DataRequired(), Length(max=180)])
    description = TextAreaField("Details", validators=[Optional(), Length(max=1500)])
    due_date = DateField("Due date", validators=[Optional(), validate_not_past_date])
    priority = SelectField("Priority", choices=list(C.PRIORITY_LABELS.items()), validators=[DataRequired()],
                           default=C.PRIORITY_MEDIUM)


class StaffAccountForm(FlaskForm):
    """Owner creates/updates a staff account and their permissions."""

    first_name = StringField("First name", validators=[DataRequired(), Length(max=80), validate_person_name])
    middle_name = StringField("Middle name (optional)", validators=[Optional(), Length(max=80), validate_person_name])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=80), validate_person_name])
    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=190)])
    phone = StringField("Mobile number", validators=[Optional(), Length(min=7, max=30), validate_contact_number])
    password = PasswordField("Temporary password", validators=[Optional(), Length(min=8, max=200)])


class BillingForm(FlaskForm):
    period_label = StringField("Billing period label", validators=[DataRequired(), Length(max=40)])
    due_date = DateField("Due date", validators=[DataRequired()])
    amount_due = DecimalField("Amount due", validators=[DataRequired(), NumberRange(min=1)], places=2)


class ExpenseForm(FlaskForm):
    """Record an operating expense against one of the owner's properties."""

    property_id = SelectField("Property", coerce=int, choices=[], validators=[DataRequired()])
    category = SelectField("Category", choices=list(C.EXPENSE_CATEGORY_LABELS.items()),
                           validators=[DataRequired()], default=C.EXPENSE_OTHER)
    amount = DecimalField("Amount", validators=[DataRequired(), NumberRange(min=0.01)], places=2)
    expense_date = DateField("Expense date", validators=[DataRequired(), validate_not_future_date])
    description = StringField("Description", validators=[DataRequired(), Length(max=190)])
    notes = TextAreaField("Notes (optional)", validators=[Optional(), Length(max=1500)])


class BudgetForm(FlaskForm):
    """Set the monthly operating budget for a property."""

    property_id = SelectField("Property", coerce=int, choices=[], validators=[DataRequired()])
    period = StringField("Budget month (YYYY-MM)", validators=[DataRequired(), Length(min=7, max=7)])
    amount = DecimalField("Budget amount", validators=[DataRequired(), NumberRange(min=0)], places=2)


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------
class AccountForm(FlaskForm):
    first_name = StringField("First name", validators=[DataRequired(), Length(max=80), validate_person_name])
    middle_name = StringField("Middle name (optional)", validators=[Optional(), Length(max=80), validate_person_name])
    last_name = StringField("Last name", validators=[DataRequired(), Length(max=80), validate_person_name])
    email = StringField("Email address", validators=[DataRequired(), Email(), Length(max=190)])
    phone = StringField("Mobile number", validators=[Optional(), Length(min=7, max=30), validate_contact_number])
    role = SelectField("Role", choices=list(C.ROLE_LABELS.items()), validators=[DataRequired()])
    status = SelectField("Status", choices=list(C.USER_STATUS_LABELS.items()), validators=[DataRequired()],
                         default=C.USER_STATUS_ACTIVE)
    barangay = SelectField("Barangay", choices=[("", "Not set")] + [(b, b) for b in C.BARANGAYS],
                           validators=[Optional()])
    password = PasswordField("Set / reset password", validators=[Optional(), Length(min=8, max=200)])


class AccountStatusForm(FlaskForm):
    status = SelectField("New status", choices=list(C.USER_STATUS_LABELS.items()), validators=[DataRequired()])
    reason = TextAreaField("Reason / note", validators=[Optional(), Length(max=400)])


class ReportResolutionForm(FlaskForm):
    status = SelectField("Resolution", choices=list(C.REPORT_STATUS_LABELS.items()), validators=[DataRequired()])
    resolution_note = TextAreaField("Resolution note", validators=[Optional(), Length(max=800)])
