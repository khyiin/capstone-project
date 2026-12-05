"""Database seeding.

Two layers:
  * ``seed_reference_data`` - amenities and real Minglanilla destinations.
  * ``seed_demo_data``      - demonstration accounts, listings and activity.

All listings are clearly marked as sample data (``Property.is_sample``), and all
coordinates are approximate demonstration values inside Minglanilla only.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from . import constants as C
from .extensions import db
from .models import (
    Amenity,
    Announcement,
    Destination,
    MaintenanceRequest,
    MaintenanceUpdate,
    Payment,
    PaymentTransaction,
    Property,
    PropertyAmenity,
    PropertyPhoto,
    Report,
    Reservation,
    Review,
    Room,
    RoomOccupant,
    RoomType,
    RentalAgreement,
    StaffPermission,
    PropertyStaff,
    Task,
    TenantPreference,
    TenantPreferredAmenity,
    TenantPreferredBarangay,
    TenantPreferredDestination,
    User,
)

DEMO_PASSWORD = "Password123"


def img(filename: str) -> str:
    """Return the static URL for a local demo image in app/static/assets."""
    return f"/static/assets/{filename}.jpg"


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------
def seed_reference_data() -> None:
    if Amenity.query.count() == 0:
        for name, category, icon in C.DEFAULT_AMENITIES:
            db.session.add(Amenity(name=name, category=category, icon=icon))
        db.session.commit()

    if Destination.query.count() == 0:
        for d in DESTINATIONS:
            d = dict(d)
            d.setdefault("image_url", DESTINATION_IMAGES.get(d["category"]))
            db.session.add(Destination(**d))
        db.session.commit()


# All destinations are real establishments/landmarks in Minglanilla, Cebu.
# Coordinates are approximate reference points used for demo proximity maths.
DESTINATION_IMAGES = {
    "school": img("dest_school"),
    "mall": img("dest_mall"),
    "hospital": img("dest_hospital"),
    "government": img("dest_government"),
    "landmark": img("dest_landmark"),
    "workplace": img("dest_mall"),
    "transport": img("dest_landmark"),
    "other": img("dest_landmark"),
}

DESTINATIONS = [
    dict(name="Gaisano Grand Mall Minglanilla", category="mall",
         description="Shopping center and supermarket along the national highway.",
         address_line="Natalio Bacalso Ave", barangay="Poblacion Ward II",
         latitude=10.2466, longitude=123.7955),
    dict(name="Home Builders Centre Minglanilla", category="mall",
         description="Hardware and home-improvement store along the highway.",
         address_line="Natalio Bacalso Ave", barangay="Poblacion Ward II",
         latitude=10.2451, longitude=123.7943),
    dict(name="Minglanilla Public Market", category="mall",
         description="Municipal public market for daily goods.",
         address_line="Poblacion", barangay="Poblacion Ward I",
         latitude=10.2479, longitude=123.7962),
    dict(name="Anjo World Theme Park", category="landmark",
         description="Amusement park within the Belmont One development.",
         address_line="Belmont One, Calajo-an", barangay="Calajo-an",
         latitude=10.2352, longitude=123.7875),
    dict(name="Belmont One", category="mall",
         description="Mixed-use development with supermarket, hardware and dining.",
         address_line="Calajo-an", barangay="Calajo-an",
         latitude=10.2367, longitude=123.7886),
    dict(name="Minglanilla Municipal Hall", category="government",
         description="Municipal government offices.",
         address_line="Poblacion", barangay="Poblacion Ward III",
         latitude=10.2440, longitude=123.7934),
    dict(name="Minglanilla Rural Health Unit I", category="hospital",
         description="Government health unit along the national highway.",
         address_line="Natalio B. Bacalso South National Highway", barangay="Poblacion Ward IV",
         latitude=10.2424, longitude=123.7924),
    dict(name="Minglanilla Rural Health Unit II", category="hospital",
         description="Government health unit serving inland barangays.",
         address_line="Linao", barangay="Linao",
         latitude=10.2624, longitude=123.8021),
    dict(name="Minglanilla Science High School", category="school",
         description="Public science high school (DepEd).",
         address_line="Poblacion Ward I", barangay="Poblacion Ward I",
         latitude=10.2477, longitude=123.7968),
    dict(name="Immaculate Heart of Mary Academy", category="school",
         description="Private Catholic educational institution.",
         address_line="N. Bacalso National Highway", barangay="Poblacion Ward II",
         latitude=10.2469, longitude=123.7959),
    dict(name="Minglanilla Central School", category="school",
         description="Public elementary school.",
         address_line="Poblacion", barangay="Poblacion Ward I",
         latitude=10.2481, longitude=123.7975),
    dict(name="Tungkop National High School", category="school",
         description="Public secondary school (DepEd).",
         address_line="Tungkop", barangay="Tungkop",
         latitude=10.2233, longitude=123.7801),
    dict(name="Tungkil National High School", category="school",
         description="Public secondary school (DepEd).",
         address_line="Tungkil", barangay="Tungkil",
         latitude=10.2321, longitude=123.7856),
    dict(name="Tulay National High School", category="school",
         description="Public secondary school (DepEd).",
         address_line="Tulay", barangay="Tulay",
         latitude=10.2285, longitude=123.7831),
    dict(name="Vito National High School", category="school",
         description="Public secondary school (DepEd).",
         address_line="Teves, Vito", barangay="Vito",
         latitude=10.2583, longitude=123.8004),
    dict(name="Camp 7 National High School", category="school",
         description="Public secondary school (DepEd), upland barangay.",
         address_line="Camp 7", barangay="Camp 7",
         latitude=10.2723, longitude=123.7551),
    dict(name="Immaculate Heart of Mary Parish Church", category="landmark",
         description="Parish church and town landmark.",
         address_line="Poblacion", barangay="Poblacion Ward II",
         latitude=10.2457, longitude=123.7961),
    dict(name="Camp 7 Reforestation Site", category="landmark",
         description="Historic reforestation area (1916) in the uplands.",
         address_line="Camp 7", barangay="Camp 7",
         latitude=10.2735, longitude=123.7520),
]


# ---------------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------------
PHOTOS = {
    "boarding_house": ["boarding_house_1", "boarding_house_2"],
    "dormitory": ["dormitory_1", "dormitory_2"],
    "apartment": ["apartment_1", "apartment_2"],
    "bed_space": ["bed_space_1", "bed_space_2"],
    "house_for_rent": ["house_for_rent_1", "house_for_rent_2"],
}


def _p(filename):
    return img(filename)


def seed_demo_data() -> None:
    if User.query.filter_by(email="admin@minglarent.com").first():
        return  # already seeded

    now = datetime.utcnow()
    today = date.today()

    # --- Accounts -----------------------------------------------------------
    admin = User(role=C.ROLE_ADMIN, email="admin@minglarent.com", first_name="System",
                 last_name="Administrator", status=C.USER_STATUS_ACTIVE, is_verified=True,
                 phone="0917-000-0000", city=C.MUNICIPALITY, province=C.PROVINCE)
    admin.set_password(DEMO_PASSWORD)

    owner1 = User(role=C.ROLE_OWNER, email="owner1@minglarent.com", first_name="Maria", middle_name="Lopez",
                  last_name="Santos", status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0001",
                  address_line="Poblacion Ward II", barangay="Poblacion Ward II",
                  city=C.MUNICIPALITY, province=C.PROVINCE, owner_id=None)
    owner1.set_password(DEMO_PASSWORD)

    owner2 = User(role=C.ROLE_OWNER, email="owner2@minglarent.com", first_name="Jose", middle_name="Reyes",
                  last_name="Ramirez", status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0002",
                  address_line="Tungkop", barangay="Tungkop",
                  city=C.MUNICIPALITY, province=C.PROVINCE)
    owner2.set_password(DEMO_PASSWORD)

    db.session.add_all([admin, owner1, owner2])
    db.session.flush()

    staff1 = User(role=C.ROLE_STAFF, email="staff1@minglarent.com", first_name="Anna", last_name="Dela Cruz",
                  status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0011",
                  barangay="Poblacion Ward II", city=C.MUNICIPALITY, province=C.PROVINCE, owner_id=owner1.id)
    staff1.set_password(DEMO_PASSWORD)

    staff2 = User(role=C.ROLE_STAFF, email="staff2@minglarent.com", first_name="Ben", last_name="Ocampo",
                  status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0012",
                  barangay="Tungkop", city=C.MUNICIPALITY, province=C.PROVINCE, owner_id=owner2.id)
    staff2.set_password(DEMO_PASSWORD)

    seeker1 = User(role=C.ROLE_SEEKER, email="seeker1@minglarent.com", first_name="Carlo", last_name="Mendoza",
                   status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0021", gender="Male",
                   birthdate=date(2003, 5, 12), barangay="Calajo-an", city=C.MUNICIPALITY, province=C.PROVINCE)
    seeker1.set_password(DEMO_PASSWORD)

    seeker2 = User(role=C.ROLE_SEEKER, email="seeker2@minglarent.com", first_name="Liza", last_name="Fernandez",
                   status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0022", gender="Female",
                   birthdate=date(1998, 9, 3), barangay="Tunghaan", city=C.MUNICIPALITY, province=C.PROVINCE)
    seeker2.set_password(DEMO_PASSWORD)

    seeker3 = User(role=C.ROLE_SEEKER, email="seeker3@minglarent.com", first_name="Mark", last_name="Villanueva",
                   status=C.USER_STATUS_ACTIVE, is_verified=True, phone="0917-000-0023", gender="Male",
                   birthdate=date(2001, 1, 27), barangay="Linao", city=C.MUNICIPALITY, province=C.PROVINCE)
    seeker3.set_password(DEMO_PASSWORD)

    seeker4 = User(role=C.ROLE_SEEKER, email="seeker4@minglarent.com", first_name="Grace", last_name="Tan",
                   status=C.USER_STATUS_PENDING, is_verified=False, phone="0917-000-0024", gender="Female",
                   barangay="Vito", city=C.MUNICIPALITY, province=C.PROVINCE)
    seeker4.set_password(DEMO_PASSWORD)

    db.session.add_all([staff1, staff2, seeker1, seeker2, seeker3, seeker4])
    db.session.flush()

    # Staff permissions
    db.session.add_all([
        StaffPermission(staff_id=staff1.id, can_view_reservations=True, can_approve_reservations=False,
                        can_manage_rooms=False, can_manage_tenants=True, can_record_payments=True,
                        can_manage_maintenance=True, can_resolve_maintenance=False,
                        can_publish_announcements=True, announcements_require_approval=True, can_manage_tasks=True),
        StaffPermission(staff_id=staff2.id, can_view_reservations=True, can_approve_reservations=True,
                        can_manage_rooms=True, can_manage_tenants=True, can_record_payments=True,
                        can_manage_maintenance=True, can_resolve_maintenance=True,
                        can_publish_announcements=False, announcements_require_approval=True, can_manage_tasks=True),
    ])

    # --- Properties ---------------------------------------------------------
    amenity = {a.name: a for a in Amenity.query.all()}
    destination = {d.name: d for d in Destination.query.all()}

    def make_property(owner, name, ptype, barangay, price, desc, lat_off=0.0, lng_off=0.0, **policies):
        base = C.BARANGAY_COORDS.get(barangay, C.MUNICIPALITY_CENTER)
        prop = Property(
            owner_id=owner.id, name=name, accommodation_type=ptype, description=desc,
            address_line=f"Sample location, {barangay}", barangay=barangay,
            city=C.MUNICIPALITY, province=C.PROVINCE, postal_code=C.POSTAL_CODE,
            latitude=base[0] + lat_off, longitude=base[1] + lng_off,
            monthly_price=price, is_active=True, is_sample=True,
        )
        for key, val in policies.items():
            setattr(prop, key, val)
        db.session.add(prop)
        db.session.flush()
        for i, fname in enumerate(PHOTOS.get(ptype, PHOTOS["boarding_house"])):
            db.session.add(PropertyPhoto(property_id=prop.id, url=_p(fname), caption=f"{name} photo {i + 1}",
                                         is_primary=(i == 0), sort_order=i))
        return prop

    p1 = make_property(owner1, "Sunrise Boarding House", "boarding_house", "Poblacion Ward II", 1800,
                       "Affordable boarding house a short walk from the town center, the public market and "
                       "Gaisano Grand Mall. Ideal for students and working professionals.",
                       allow_students=True, allow_female=True, allow_male=True,
                       cooking_allowed=True, curfew_enforced=True, no_loud_noise=True)

    p2 = make_property(owner1, "Uptown Student Dormitory", "dormitory", "Linao", 1500,
                       "Student-friendly dormitory near Linao with bunk beds, study area and reliable water supply.",
                       allow_students=True, allow_families=False, allow_couples=False,
                       curfew_enforced=True, no_overnight_guests=True, no_loud_noise=True)

    p3 = make_property(owner1, "Greenfield Apartments", "apartment", "Calajo-an", 4500,
                       "Two-storey affordable apartments inside a quiet compound in Calajo-an, close to Belmont One "
                       "and Anjo World.",
                       allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True)

    p4 = make_property(owner1, "Roseville Bed Spaces", "bed_space", "Tunghaan", 900,
                       "Budget bed spaces in Tunghaan for students on a tight budget. Shared facilities, "
                       "near the national highway.",
                       allow_students=True, allow_families=False, allow_couples=False, no_loud_noise=True)

    p5 = make_property(owner2, "Highway Boarding House", "boarding_house", "Tungkop", 1600,
                       "Affordable boarding house along the highway in Tungkop with single-occupant rooms, "
                       "convenient for workers commuting to Cebu City and Talisay.",
                       allow_students=True, allow_male=True, allow_female=True,
                       curfew_enforced=True, no_loud_noise=True)

    p6 = make_property(owner2, "Villa Elena Apartments", "apartment", "Vito", 5000,
                       "Family-friendly apartments in Vito with parking space and back-up water tank.",
                       allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True)

    p7 = make_property(owner2, "Kamuning Dormitory", "dormitory", "Tubod", 1400,
                       "Mixed dormitory in Tubod with individual lockers and a shared study area.",
                       allow_students=True, no_loud_noise=True)

    p8 = make_property(owner2, "Seaside Family House", "house_for_rent", "Pakigne", 8000,
                       "Modest three-bedroom house for rent in Pakigne, suitable for a small family. "
                       "Long-term lease preferred.",
                       allow_families=True, allow_couples=True, allow_students=False,
                       cooking_allowed=True, visitors_allowed=True)

    # Amenities per property
    def add_amenities(prop, names):
        for n in names:
            a = amenity.get(n)
            if a:
                db.session.add(PropertyAmenity(property_id=prop.id, amenity_id=a.id))

    add_amenities(p1, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Kitchen access",
                       "Laundry area", "Bed frame", "Wardrobe / cabinet", "CCTV security"])
    add_amenities(p2, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area", "Bed frame",
                       "Wardrobe / cabinet", "CCTV security", "Back-up water tank"])
    add_amenities(p3, ["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                       "Air-conditioning", "Parking space", "Gated entrance", "Back-up water tank", "Back-up generator"])
    add_amenities(p4, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area", "Bed frame",
                       "Wardrobe / cabinet"])
    add_amenities(p5, ["Water supply", "Electricity", "Shared bathroom", "Electric fan", "Bed frame",
                       "CCTV security"])
    add_amenities(p6, ["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                       "Parking space", "Back-up water tank", "Gated entrance", "Air-conditioning"])
    add_amenities(p7, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area", "Bed frame",
                       "Wardrobe / cabinet", "Laundry area"])
    add_amenities(p8, ["Water supply", "Electricity", "Private bathroom", "Kitchen access", "Parking space",
                       "Gated entrance", "Back-up water tank"])
    db.session.flush()

    # --- Room types & rooms -------------------------------------------------
    def add_room_type(prop, name, capacity, price, desc=""):
        rt = RoomType(property_id=prop.id, name=name, capacity=capacity, monthly_price=price, description=desc)
        db.session.add(rt)
        db.session.flush()
        return rt

    def add_rooms(prop, rt, prefix, capacity, price, count, floors=("1st", "2nd"), statuses=None):
        out = []
        for i in range(1, count + 1):
            st = C.ROOM_STATUS_AVAILABLE
            if statuses and (i - 1) < len(statuses):
                st = statuses[i - 1]
            room = Room(property_id=prop.id, room_type_id=rt.id, room_number=f"{prefix}{i:02d}",
                        floor=floors[(i - 1) % len(floors)], capacity=capacity, monthly_price=price,
                        status=st, description=f"{capacity}-occupant room")
            db.session.add(room)
            out.append(room)
        db.session.flush()
        return out

    rt_single = add_room_type(p1, "Single room", 1, 2200, "For one occupant")
    rt_shared = add_room_type(p1, "Shared room", 2, 1800, "Per occupant, 2 per room")
    p1_rooms = (add_rooms(p1, rt_single, "1", 1, 2200, 4, statuses=[C.ROOM_STATUS_OCCUPIED, C.ROOM_STATUS_OCCUPIED])
                + add_rooms(p1, rt_shared, "2", 2, 1800, 4, statuses=[C.ROOM_STATUS_AVAILABLE, C.ROOM_STATUS_AVAILABLE]))

    rt_bunk = add_room_type(p2, "Bunk bed space", 4, 1500, "Study-oriented dorm")
    p2_rooms = add_rooms(p2, rt_bunk, "D", 4, 1500, 6, floors=("1st", "2nd", "3rd"))

    rt_studio = add_room_type(p3, "Studio unit", 2, 5200, "Studio with kitchenette")
    rt_1br = add_room_type(p3, "1-bedroom unit", 3, 6500, "One bedroom, one bath")
    p3_rooms = (add_rooms(p3, rt_studio, "A", 2, 5200, 4, floors=("Ground",))
                + add_rooms(p3, rt_1br, "B", 3, 6500, 4, floors=("2nd",),
                            statuses=[C.ROOM_STATUS_OCCUPIED]))

    rt_bed = add_room_type(p4, "Bed space", 1, 900, "Single bed space")
    p4_rooms = add_rooms(p4, rt_bed, "B", 1, 900, 8, floors=("1st", "2nd"))

    rt_br = add_room_type(p5, "Boarding room", 1, 1800, "Single occupant room")
    p5_rooms = add_rooms(p5, rt_br, "R", 1, 1800, 6, floors=("1st", "2nd"),
                         statuses=[C.ROOM_STATUS_OCCUPIED, C.ROOM_STATUS_MAINTENANCE])

    rt_ap2 = add_room_type(p6, "2-bedroom unit", 4, 7000, "Family unit")
    p6_rooms = add_rooms(p6, rt_ap2, "U", 4, 7000, 4, floors=("Ground", "2nd"))

    rt_dorm = add_room_type(p7, "Dorm room", 2, 1650, "Two occupants")
    p7_rooms = add_rooms(p7, rt_dorm, "K", 2, 1650, 6, floors=("1st", "2nd"))

    rt_house = add_room_type(p8, "Whole house", 5, 9500, "Three bedrooms")
    p8_rooms = add_rooms(p8, rt_house, "H", 5, 9500, 1, floors=("Ground",))

    # Staff assignments
    db.session.add_all([
        PropertyStaff(property_id=p1.id, staff_id=staff1.id, assigned_by_id=owner1.id),
        PropertyStaff(property_id=p2.id, staff_id=staff1.id, assigned_by_id=owner1.id),
        PropertyStaff(property_id=p3.id, staff_id=staff1.id, assigned_by_id=owner1.id),
        PropertyStaff(property_id=p4.id, staff_id=staff1.id, assigned_by_id=owner1.id),
        PropertyStaff(property_id=p5.id, staff_id=staff2.id, assigned_by_id=owner2.id),
        PropertyStaff(property_id=p6.id, staff_id=staff2.id, assigned_by_id=owner2.id),
    ])
    db.session.flush()

    # --- Preferences --------------------------------------------------------
    pref1 = TenantPreference(user_id=seeker1.id, budget_min=1200, budget_max=2500,
                             accommodation_type="boarding_house", room_capacity=1, occupants=1,
                             move_in_date=today + timedelta(days=14), stay_duration_months=6,
                             stay_reason="student", gender_preference="male",
                             notes="Prefer a quiet place near the town center with Wi-Fi.")
    pref2 = TenantPreference(user_id=seeker2.id, budget_min=4000, budget_max=6500,
                             accommodation_type="apartment", room_capacity=2, occupants=2,
                             move_in_date=today + timedelta(days=30), stay_duration_months=12,
                             stay_reason="worker", gender_preference="any",
                             notes="Need parking and a private bathroom.")
    pref3 = TenantPreference(user_id=seeker3.id, budget_min=1000, budget_max=1800,
                             accommodation_type="dormitory", room_capacity=4, occupants=1,
                             move_in_date=today + timedelta(days=7), stay_duration_months=3,
                             stay_reason="student", gender_preference="male")
    db.session.add_all([pref1, pref2, pref3])
    db.session.flush()

    def add_pref_refs(pref, amenities, destinations_, barangays):
        for n in amenities:
            a = amenity.get(n)
            if a:
                db.session.add(TenantPreferredAmenity(preference_id=pref.id, amenity_id=a.id))
        for n in destinations_:
            d = destination.get(n)
            if d:
                db.session.add(TenantPreferredDestination(preference_id=pref.id, destination_id=d.id))
        for b in barangays:
            db.session.add(TenantPreferredBarangay(preference_id=pref.id, barangay=b))

    add_pref_refs(pref1, ["Wi-Fi", "Water supply", "Study area"],
                  ["Gaisano Grand Mall Minglanilla", "Minglanilla Science High School"],
                  ["Poblacion Ward II", "Poblacion Ward I"])
    add_pref_refs(pref2, ["Private bathroom", "Parking space", "Air-conditioning", "Kitchen access"],
                  ["Gaisano Grand Mall Minglanilla", "Anjo World Theme Park"],
                  ["Calajo-an", "Vito"])
    add_pref_refs(pref3, ["Wi-Fi", "Study area", "Bed frame"], ["Minglanilla Science High School"], ["Linao", "Tubod"])

    # --- Reservations, agreements, occupancy --------------------------------
    def make_reservation(ref, tenant, prop, room, status, move_in, occupants, months, note=None, reviewed_by=None):
        r = Reservation(reference_code=ref, tenant_id=tenant.id, property_id=prop.id, room_id=room.id if room else None,
                        accommodation_type=prop.accommodation_type, occupants=occupants, move_in_date=move_in,
                        stay_duration_months=months, contact_phone=tenant.phone,
                        message=note or "Sample reservation.", status=status,
                        reviewed_by_id=reviewed_by.id if reviewed_by else None,
                        reviewed_at=now if reviewed_by else None,
                        assigned_room_id=room.id if status == C.RESERVATION_APPROVED and room else None)
        db.session.add(r)
        db.session.flush()
        return r

    res1 = make_reservation("RES-100001", seeker1, p1, p1_rooms[0], C.RESERVATION_APPROVED,
                            today - timedelta(days=60), 1, 6, "Approved sample reservation.", owner1)
    res2 = make_reservation("RES-100002", seeker2, p3, p3_rooms[4], C.RESERVATION_APPROVED,
                            today - timedelta(days=40), 2, 12, "Approved sample reservation.", owner1)
    res3 = make_reservation("RES-100003", seeker3, p2, p2_rooms[1], C.RESERVATION_PENDING,
                            today + timedelta(days=7), 1, 3, "Pending sample reservation for a dorm bed space.")
    res4 = make_reservation("RES-100004", seeker3, p5, p5_rooms[2], C.RESERVATION_REJECTED,
                            today + timedelta(days=10), 1, 6, "Rejected sample reservation.", owner2)

    def make_agreement(reservation, tenant, prop, room, rent, start, months, deposit=0, advance=0):
        end = None
        if months:
            end = date(start.year + (start.month - 1 + months) // 12, (start.month - 1 + months) % 12 + 1, 1)
        ag = RentalAgreement(reservation_id=reservation.id, tenant_id=tenant.id, property_id=prop.id, room_id=room.id,
                             monthly_rent=rent, security_deposit=deposit, advance_payment=advance,
                             start_date=start, end_date=end, status=C.AGREEMENT_ACTIVE,
                             signed_at=now, terms="Sample rental terms: one month advance and deposit. "
                                                  "Monthly rent due on the 5th. House rules apply.")
        db.session.add(ag)
        db.session.flush()
        db.session.add(RoomOccupant(room_id=room.id, tenant_id=tenant.id, agreement_id=ag.id,
                                    move_in_date=start, monthly_rent=rent, status="active"))
        db.session.flush()
        return ag

    ag1 = make_agreement(res1, seeker1, p1, p1_rooms[0], 2200, today - timedelta(days=58), 6, deposit=2200, advance=2200)
    ag2 = make_agreement(res2, seeker2, p3, p3_rooms[4], 6500, today - timedelta(days=38), 12, deposit=6500, advance=6500)

    # --- Payments & transactions -------------------------------------------
    def make_payment(agreement, tenant, prop, months_ago, status):
        period_date = date(today.year, today.month, 5)
        y, m = period_date.year, period_date.month - months_ago
        while m <= 0:
            m += 12
            y -= 1
        due = date(y, m, 5)
        period = f"{y:04d}-{m:02d}"
        rent = float(agreement.monthly_rent)
        pay = Payment(agreement_id=agreement.id, tenant_id=tenant.id, property_id=prop.id,
                      billing_period=period, period_label=due.strftime("%B %Y"), due_date=due,
                      amount_due=rent, amount_paid=0, status=C.PAYMENT_PENDING)
        db.session.add(pay)
        db.session.flush()

        if status == C.PAYMENT_PAID:
            db.session.add(PaymentTransaction(
                payment_id=pay.id, tenant_id=tenant.id, property_id=prop.id, provider=C.PROVIDER_PAYMONGO,
                method="gcash", amount=rent, status=C.TX_PAID, reference_no=f"PM-{pay.id}-{period}",
                provider_intent_id=f"pi_sample_{pay.id}", paid_at=due - timedelta(days=2)))
            pay.amount_paid = rent
            pay.status = C.PAYMENT_PAID
        elif status == C.PAYMENT_OVERDUE:
            db.session.add(PaymentTransaction(
                payment_id=pay.id, tenant_id=tenant.id, property_id=prop.id, provider=C.PROVIDER_CASH,
                method="cash", amount=rent / 2, status=C.TX_PAID, reference_no=f"CASH-{pay.id}-A",
                recorded_by_id=owner1.id, notes="Partial cash payment recorded at the office."))
            pay.amount_paid = rent / 2
            pay.status = C.PAYMENT_OVERDUE
        db.session.flush()
        return pay

    # Two past (paid) months plus the current month per agreement.
    for ag, tenant, prop in ((ag1, seeker1, p1), (ag2, seeker2, p3)):
        make_payment(ag, tenant, prop, 2, C.PAYMENT_PAID)
        make_payment(ag, tenant, prop, 1, C.PAYMENT_PAID)
    make_payment(ag1, seeker1, p1, 0, C.PAYMENT_PENDING)
    make_payment(ag2, seeker2, p3, 0, C.PAYMENT_OVERDUE)

    # --- Announcements ------------------------------------------------------
    db.session.add_all([
        Announcement(property_id=p1.id, owner_id=owner1.id, author_id=owner1.id, title="Water interruption on Saturday",
                     body="Water supply will be interrupted on Saturday from 8:00 AM to 12:00 NN due to tank cleaning. "
                          "Please store water in advance.",
                     category="water", visibility=C.ANNOUNCEMENT_PUBLISHED, published_at=now - timedelta(days=2)),
        Announcement(property_id=p1.id, owner_id=owner1.id, author_id=owner1.id, title="Monthly rent reminder",
                     body="A friendly reminder that monthly rent is due on the 5th. You may pay online through the "
                          "portal or at the office.",
                     category="payment", visibility=C.ANNOUNCEMENT_PUBLISHED, published_at=now - timedelta(days=5)),
        Announcement(property_id=p3.id, owner_id=owner1.id, author_id=staff1.id, title="Scheduled cleaning of common areas",
                     body="Common areas will be cleaned every Sunday morning. Please keep the hallway clear.",
                     category="cleaning", visibility=C.ANNOUNCEMENT_PUBLISHED, published_at=now - timedelta(days=1)),
        Announcement(property_id=p2.id, owner_id=owner1.id, author_id=staff1.id, title="Draft: Study area lights",
                     body="Draft announcement about replacing study area lights. Awaiting owner approval.",
                     category="maintenance", visibility=C.ANNOUNCEMENT_DRAFT),
        Announcement(property_id=p5.id, owner_id=owner2.id, author_id=owner2.id, title="Building rules reminder",
                     body="Curfew is at 11:00 PM. Please observe quiet hours after 10:00 PM.",
                     category="rules", visibility=C.ANNOUNCEMENT_PUBLISHED, published_at=now - timedelta(days=7)),
    ])

    # --- Maintenance --------------------------------------------------------
    m1 = MaintenanceRequest(property_id=p1.id, room_id=p1_rooms[0].id, tenant_id=seeker1.id,
                            assigned_to_id=staff1.id, title="Leaking faucet in the shared bathroom",
                            category="plumbing", description="The faucet in the shared bathroom has been dripping "
                            "continuously since Monday.", priority=C.PRIORITY_MEDIUM, status=C.MT_IN_PROGRESS)
    m2 = MaintenanceRequest(property_id=p3.id, room_id=p3_rooms[4].id, tenant_id=seeker2.id,
                            title="Air-conditioning not cooling", category="appliance",
                            description="The air-conditioning unit in unit B01 is running but not cooling.",
                            priority=C.PRIORITY_HIGH, status=C.MT_SUBMITTED)
    m3 = MaintenanceRequest(property_id=p1.id, room_id=p1_rooms[2].id, tenant_id=seeker1.id,
                            title="Corridor light flickering", category="electrical",
                            description="The corridor light outside room 103 flickers at night.",
                            priority=C.PRIORITY_LOW, status=C.MT_RESOLVED, resolved_at=now - timedelta(days=3))
    db.session.add_all([m1, m2, m3])
    db.session.flush()
    db.session.add_all([
        MaintenanceUpdate(request_id=m1.id, author_id=staff1.id, message="Acknowledged. Plumber scheduled for Thursday.",
                          status_set=C.MT_ACKNOWLEDGED),
        MaintenanceUpdate(request_id=m1.id, author_id=staff1.id, message="Plumber replaced the washer. Testing for leaks.",
                          status_set=C.MT_IN_PROGRESS),
        MaintenanceUpdate(request_id=m3.id, author_id=staff1.id, message="Replaced the bulb and checked the wiring.",
                          status_set=C.MT_RESOLVED),
    ])

    # --- Tasks --------------------------------------------------------------
    db.session.add_all([
        Task(property_id=p1.id, owner_id=owner1.id, assigned_to_id=staff1.id,
             title="Collect monthly rent receipts", description="Follow up tenants who have not paid for the current month.",
             due_date=today + timedelta(days=3), priority=C.PRIORITY_HIGH, status=C.TASK_IN_PROGRESS),
        Task(property_id=p2.id, owner_id=owner1.id, assigned_to_id=staff1.id,
             title="Prepare unused dorm beds", description="Clean and air out unoccupied bunk beds.",
             due_date=today + timedelta(days=5), priority=C.PRIORITY_MEDIUM, status=C.TASK_OPEN),
        Task(property_id=p3.id, owner_id=owner1.id, assigned_to_id=staff1.id,
             title="Photograph vacant studio units", description="Take updated photos of vacant studios for the listing.",
             due_date=today - timedelta(days=1), priority=C.PRIORITY_LOW, status=C.TASK_DONE, completed_at=now - timedelta(days=1)),
    ])

    # --- Reviews ------------------------------------------------------------
    db.session.add_all([
        Review(property_id=p1.id, tenant_id=seeker1.id, room_id=p1_rooms[0].id, agreement_id=ag1.id,
               rating=5, cleanliness_rating=4, safety_rating=5, value_rating=5,
               comment="Affordable and walking distance to the market. The owner responds quickly to concerns.",
               is_verified=True, status=C.REVIEW_PUBLISHED),
        Review(property_id=p3.id, tenant_id=seeker2.id, room_id=p3_rooms[4].id, agreement_id=ag2.id,
               rating=4, cleanliness_rating=4, safety_rating=4, value_rating=5,
               comment="Quiet compound and good value for an apartment near Anjo World. Parking is a plus.",
               is_verified=True, status=C.REVIEW_PUBLISHED),
    ])

    # --- Reports ------------------------------------------------------------
    db.session.add(Report(reporter_id=seeker3.id, target_property_id=p5.id,
                          reason="Listing looks outdated", details="Sample report: room availability may be outdated.",
                          status=C.REPORT_OPEN))

    db.session.commit()
