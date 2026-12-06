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
    RoomPhoto,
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
                payment_id=pay.id, tenant_id=tenant.id, property_id=prop.id, provider=C.PROVIDER_PAYMONGO,
                method="checkout", amount=rent / 2, status=C.TX_PAID, reference_no=f"PM-{pay.id}-A",
                provider_intent_id=f"cs_test_partial_{pay.id}", notes="Partial online payment."))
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
                          "portal at any time.",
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


# ---------------------------------------------------------------------------
# End-to-end test accounts (idempotent)
# ---------------------------------------------------------------------------
# The six accounts below are the ones used to exercise the whole workflow by
# switching between an owner and a seeker login. The seeder is safe to run
# repeatedly: every record is looked up by a stable natural key (email, owner +
# property name, property + room number, reservation reference) and created
# only when it is missing. Existing accounts, listings, reservations and
# payments are never modified or deleted.
TEST_ACCOUNT_PASSWORD = DEMO_PASSWORD

# Room-photo filenames already shipped with the project (app/static/assets).
TYPE_PHOTOS = {
    "boarding_house": ["boarding_house_1", "boarding_house_2", "boarding_room_1"],
    "dormitory": ["dormitory_1", "dormitory_2"],
    "apartment": ["apartment_1", "apartment_2"],
    "bed_space": ["bed_space_1", "bed_space_2"],
    "house_for_rent": ["house_for_rent_1", "house_for_rent_2"],
}


def seed_test_accounts() -> dict:
    """Create three owner and three seeker test accounts with sample data.

    Each owner ends up with multiple properties and rooms spanning every
    accommodation type (boarding house, dormitory, apartment, bed space, house
    for rent) with varied prices, capacities, amenities, policies and photos,
    including gender-restricted listings and partially occupied shared rooms so
    availability, overbooking and gender rules can be tested end to end.

    Returns a small summary dict used by the CLI command.
    """
    seed_reference_data()

    now = datetime.utcnow()
    today = date.today()
    created = {"users": 0, "properties": 0, "rooms": 0, "reservations": 0}

    # --- idempotent get-or-create helpers ----------------------------------
    def ensure_user(email, **kw):
        existing = User.query.filter_by(email=email).first()
        if existing is not None:
            return existing
        user = User(email=email, status=C.USER_STATUS_ACTIVE, is_verified=True,
                    city=C.MUNICIPALITY, province=C.PROVINCE, **kw)
        user.set_password(TEST_ACCOUNT_PASSWORD)
        db.session.add(user)
        db.session.flush()
        created["users"] += 1
        return user

    def ensure_property(owner, name, **kw):
        prop = Property.query.filter_by(owner_id=owner.id, name=name).first()
        if prop is not None:
            return prop
        prop = Property(owner_id=owner.id, name=name, is_active=True, is_sample=True,
                        city=C.MUNICIPALITY, province=C.PROVINCE, postal_code=C.POSTAL_CODE, **kw)
        db.session.add(prop)
        db.session.flush()
        created["properties"] += 1
        for i, fname in enumerate(TYPE_PHOTOS.get(prop.accommodation_type, TYPE_PHOTOS["boarding_house"])):
            db.session.add(PropertyPhoto(property_id=prop.id, url=_p(fname), caption=f"{name} photo {i + 1}",
                                         is_primary=(i == 0), sort_order=i))
        return prop

    def ensure_room_type(prop, name, capacity, price, description=""):
        rt = RoomType.query.filter_by(property_id=prop.id, name=name).first()
        if rt is not None:
            return rt
        rt = RoomType(property_id=prop.id, name=name, capacity=capacity, monthly_price=price,
                      description=description)
        db.session.add(rt)
        db.session.flush()
        return rt

    def ensure_room(prop, rt, number, capacity, price, floor="1st", status=C.ROOM_STATUS_AVAILABLE,
                    description=None, photo=None):
        room = Room.query.filter_by(property_id=prop.id, room_number=number).first()
        if room is not None:
            return room
        room = Room(property_id=prop.id, room_type_id=rt.id, room_number=number, floor=floor, capacity=capacity,
                    monthly_price=price, status=status, description=description or f"{capacity}-occupant room")
        db.session.add(room)
        db.session.flush()
        created["rooms"] += 1
        if photo:
            db.session.add(RoomPhoto(room_id=room.id, url=_p(photo), is_primary=True, sort_order=0))
        return room

    def ensure_amenities(prop, names):
        have = {link.amenity.name for link in prop.amenity_links if link.amenity}
        for name in names:
            if name in have:
                continue
            amenity_row = Amenity.query.filter_by(name=name).first()
            if amenity_row:
                db.session.add(PropertyAmenity(property_id=prop.id, amenity_id=amenity_row.id))

    def ensure_preference(seeker, **kw):
        pref = TenantPreference.query.filter_by(user_id=seeker.id).first()
        if pref is not None:
            return pref
        pref = TenantPreference(user_id=seeker.id, **kw)
        db.session.add(pref)
        db.session.flush()
        return pref

    def ensure_pref_amenity(pref, name):
        amenity_row = Amenity.query.filter_by(name=name).first()
        if amenity_row and amenity_row.id not in {link.amenity_id for link in pref.preferred_amenities}:
            db.session.add(TenantPreferredAmenity(preference_id=pref.id, amenity_id=amenity_row.id))

    def ensure_pref_barangay(pref, name):
        if name not in pref.barangay_names:
            db.session.add(TenantPreferredBarangay(preference_id=pref.id, barangay=name))

    def ensure_pref_destination(pref, name):
        dest = Destination.query.filter_by(name=name).first()
        if dest and dest.id not in {link.destination_id for link in pref.preferred_destinations}:
            db.session.add(TenantPreferredDestination(preference_id=pref.id, destination_id=dest.id))

    def ensure_reservation(ref, tenant, prop, room, status, move_in, occupants, months,
                           message=None, reviewed_by=None, decision_note=None):
        existing = Reservation.query.filter_by(reference_code=ref).first()
        if existing is not None:
            return existing
        reservation = Reservation(
            reference_code=ref, tenant_id=tenant.id, property_id=prop.id,
            room_id=room.id if room else None, accommodation_type=prop.accommodation_type,
            occupants=occupants, move_in_date=move_in, stay_duration_months=months,
            contact_phone=tenant.phone, message=message, status=status,
            reviewed_by_id=reviewed_by.id if reviewed_by else None,
            reviewed_at=now if reviewed_by else None, decision_note=decision_note,
            assigned_room_id=room.id if (status == C.RESERVATION_APPROVED and room) else None,
        )
        db.session.add(reservation)
        db.session.flush()
        created["reservations"] += 1
        return reservation

    def ensure_agreement(reservation, tenant, prop, room, rent, start, months, deposit=0, advance=0):
        agreement = RentalAgreement.query.filter_by(reservation_id=reservation.id).first()
        if agreement is not None:
            return agreement
        end = None
        if months:
            end = date(start.year + (start.month - 1 + months) // 12, (start.month - 1 + months) % 12 + 1, 1)
        agreement = RentalAgreement(
            reservation_id=reservation.id, tenant_id=tenant.id, property_id=prop.id, room_id=room.id,
            monthly_rent=rent, security_deposit=deposit, advance_payment=advance, start_date=start, end_date=end,
            status=C.AGREEMENT_ACTIVE, signed_at=now,
            terms="Sample rental terms: one month advance and one month deposit. Monthly rent due on the 5th.",
        )
        db.session.add(agreement)
        db.session.flush()
        db.session.add(RoomOccupant(room_id=room.id, tenant_id=tenant.id, agreement_id=agreement.id,
                                    move_in_date=start, monthly_rent=rent, status="active"))
        db.session.flush()
        return agreement

    def ensure_payment(agreement, tenant, prop, months_ago, status):
        period_date = date(today.year, today.month, 5)
        y, m = period_date.year, period_date.month - months_ago
        while m <= 0:
            m += 12
            y -= 1
        due = date(y, m, 5)
        period = f"{y:04d}-{m:02d}"
        payment = Payment.query.filter_by(agreement_id=agreement.id, billing_period=period).first()
        if payment is not None:
            return payment
        rent = float(agreement.monthly_rent)
        payment = Payment(agreement_id=agreement.id, tenant_id=tenant.id, property_id=prop.id,
                          billing_period=period, period_label=due.strftime("%B %Y"), due_date=due,
                          amount_due=rent, amount_paid=0, status=C.PAYMENT_PENDING)
        db.session.add(payment)
        db.session.flush()
        if status == C.PAYMENT_PAID:
            reference = f"PMSEED-{payment.id}"
            if not PaymentTransaction.query.filter_by(reference_no=reference).first():
                db.session.add(PaymentTransaction(
                    payment_id=payment.id, tenant_id=tenant.id, property_id=prop.id, provider=C.PROVIDER_PAYMONGO,
                    method="gcash", amount=rent, status=C.TX_PAID, reference_no=reference,
                    provider_intent_id=f"cs_test_seed_{payment.id}", paid_at=due - timedelta(days=2)))
            payment.amount_paid = rent
            payment.status = C.PAYMENT_PAID
        elif status == C.PAYMENT_OVERDUE:
            reference = f"PMSEED-P-{payment.id}"
            if not PaymentTransaction.query.filter_by(reference_no=reference).first():
                db.session.add(PaymentTransaction(
                    payment_id=payment.id, tenant_id=tenant.id, property_id=prop.id, provider=C.PROVIDER_PAYMONGO,
                    method="checkout", amount=rent / 2, status=C.TX_PAID, reference_no=reference,
                    provider_intent_id=f"cs_test_partial_{payment.id}", notes="Partial online payment."))
            payment.amount_paid = rent / 2
            payment.status = C.PAYMENT_OVERDUE
        db.session.flush()
        return payment

    # --- Accounts ----------------------------------------------------------
    owner1 = ensure_user("owner1@minglarent.com", role=C.ROLE_OWNER, first_name="Maria", middle_name="Lopez",
                         last_name="Santos", phone="0917-200-0001", address_line="Poblacion Ward II",
                         barangay="Poblacion Ward II")
    owner2 = ensure_user("owner2@minglarent.com", role=C.ROLE_OWNER, first_name="Jose", middle_name="Reyes",
                         last_name="Ramirez", phone="0917-200-0002", address_line="Tungkop", barangay="Tungkop")
    owner3 = ensure_user("owner3@minglarent.com", role=C.ROLE_OWNER, first_name="Elena", middle_name="Cruz",
                         last_name="Bautista", phone="0917-200-0003", address_line="Tubod", barangay="Tubod")

    seeker1 = ensure_user("seeker1@minglarent.com", role=C.ROLE_SEEKER, first_name="Carlo", middle_name="Diaz",
                          last_name="Mendoza", phone="0917-200-0021", gender="Male", birthdate=date(2003, 5, 12),
                          address_line="Calajo-an", barangay="Calajo-an")
    seeker2 = ensure_user("seeker2@minglarent.com", role=C.ROLE_SEEKER, first_name="Liza", middle_name="Ramos",
                          last_name="Fernandez", phone="0917-200-0022", gender="Female", birthdate=date(1998, 9, 3),
                          address_line="Tunghaan", barangay="Tunghaan")
    seeker3 = ensure_user("seeker3@minglarent.com", role=C.ROLE_SEEKER, first_name="Mark", middle_name="Bautista",
                          last_name="Villanueva", phone="0917-200-0023", gender="Male", birthdate=date(2001, 1, 27),
                          address_line="Linao", barangay="Linao")
    db.session.flush()

    def coords(barangay, lat_off=0.0, lng_off=0.0):
        base = C.BARANGAY_COORDS.get(barangay, C.MUNICIPALITY_CENTER)
        return base[0] + lat_off, base[1] + lng_off

    # --- Owner 1: boarding house, dormitory, apartment ---------------------
    p_sunrise = ensure_property(
        owner1, "Sunrise Boarding House", accommodation_type="boarding_house", barangay="Poblacion Ward II",
        monthly_price=1800, address_line="Sample location, Poblacion Ward II", latitude=coords("Poblacion Ward II", 0.0005, -0.0004)[0],
        longitude=coords("Poblacion Ward II", 0.0005, -0.0004)[1],
        description=("Affordable boarding house a short walk from the town center, the public market and "
                     "Gaisano Grand Mall. Ideal for students and working professionals."),
        allow_students=True, allow_male=True, allow_female=True, cooking_allowed=True,
        curfew_enforced=True, no_loud_noise=True)
    ensure_amenities(p_sunrise, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Kitchen access",
                                 "Laundry area", "Bed frame", "Wardrobe / cabinet", "CCTV security"])
    rt_single = ensure_room_type(p_sunrise, "Single room", 1, 2200, "For one occupant")
    rt_shared2 = ensure_room_type(p_sunrise, "Shared room", 2, 1600, "Per occupant, 2 per room")
    sun101 = ensure_room(p_sunrise, rt_single, "101", 1, 2200, floor="1st", photo="boarding_room_1")
    ensure_room(p_sunrise, rt_single, "102", 1, 2200, floor="1st", photo="boarding_room_1")
    sun103 = ensure_room(p_sunrise, rt_single, "103", 1, 2200, floor="2nd", photo="boarding_room_2")
    ensure_room(p_sunrise, rt_shared2, "201", 2, 1600, floor="2nd", photo="boarding_house_1")
    ensure_room(p_sunrise, rt_shared2, "202", 2, 1600, floor="2nd", photo="boarding_house_2")

    p_riverside = ensure_property(
        owner1, "Riverside Student Dormitory", accommodation_type="dormitory", barangay="Linao",
        monthly_price=1300, address_line="Sample location, Linao", latitude=coords("Linao", -0.0006, 0.0004)[0],
        longitude=coords("Linao", -0.0006, 0.0004)[1],
        description=("Student-friendly dormitory near Linao with bunk beds, a shared study area and reliable "
                     "water supply. Quiet hours are strictly observed."),
        allow_students=True, allow_families=False, allow_couples=False,
        curfew_enforced=True, no_overnight_guests=True, no_loud_noise=True)
    ensure_amenities(p_riverside, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                                   "Bed frame", "Wardrobe / cabinet", "CCTV security", "Back-up water tank"])
    rt_bunk4 = ensure_room_type(p_riverside, "Bunk bed space", 4, 1300, "Study-oriented dorm")
    rt_bunk5 = ensure_room_type(p_riverside, "Shared bunk room", 5, 1200, "Large shared room, 5 occupants")
    ensure_room(p_riverside, rt_bunk4, "D01", 4, 1300, floor="1st", photo="dormitory_1")
    ensure_room(p_riverside, rt_bunk4, "D02", 4, 1300, floor="1st", photo="dormitory_1")
    ensure_room(p_riverside, rt_bunk4, "D03", 4, 1300, floor="2nd", photo="dormitory_2")
    dorm05 = ensure_room(p_riverside, rt_bunk5, "D05", 5, 1200, floor="2nd", photo="dormitory_2")
    ensure_room(p_riverside, rt_bunk5, "D06", 5, 1200, floor="2nd", photo="dormitory_2")

    p_green = ensure_property(
        owner1, "Greenfield Apartments", accommodation_type="apartment", barangay="Calajo-an", monthly_price=5200,
        address_line="Sample location, Calajo-an", latitude=coords("Calajo-an", 0.0005, 0.0005)[0],
        longitude=coords("Calajo-an", 0.0005, 0.0005)[1],
        description=("Two-storey affordable apartments inside a quiet compound in Calajo-an, close to Belmont "
                     "One and Anjo World. Suitable for small families and couples."),
        allow_students=True, allow_families=True, allow_couples=True, cooking_allowed=True, visitors_allowed=True)
    ensure_amenities(p_green, ["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                               "Air-conditioning", "Parking space", "Gated entrance", "Back-up water tank"])
    rt_studio = ensure_room_type(p_green, "Studio unit", 2, 5200, "Studio with kitchenette")
    rt_1br = ensure_room_type(p_green, "1-bedroom unit", 3, 6500, "One bedroom, one bath")
    green_a01 = ensure_room(p_green, rt_studio, "A01", 2, 5200, floor="Ground", photo="apartment_1")
    ensure_room(p_green, rt_studio, "A02", 2, 5200, floor="Ground", photo="apartment_1")
    ensure_room(p_green, rt_1br, "B01", 3, 6500, floor="2nd", photo="apartment_2")

    # --- Owner 2: bed space, boarding house, house for rent ----------------
    p_villa = ensure_property(
        owner2, "Villa Elena Bed Spaces", accommodation_type="bed_space", barangay="Tungkop", monthly_price=900,
        address_line="Sample location, Tungkop", latitude=coords("Tungkop", 0.0004, -0.0003)[0],
        longitude=coords("Tungkop", 0.0004, -0.0003)[1],
        description=("Budget bed spaces in Tungkop for students on a tight budget. Shared facilities, a few "
                     "minutes from the national highway."),
        allow_students=True, allow_families=False, allow_couples=False, cooking_allowed=False, no_loud_noise=True)
    ensure_amenities(p_villa, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                               "Bed frame", "Wardrobe / cabinet"])
    rt_bed1 = ensure_room_type(p_villa, "Bed space", 1, 900, "Single bed space")
    rt_bed3 = ensure_room_type(p_villa, "Shared bed space", 3, 800, "Per occupant, 3 per room")
    villa_bs01 = ensure_room(p_villa, rt_bed1, "BS01", 1, 900, floor="1st", photo="bed_space_1")
    for number in ("BS02", "BS03", "BS04", "BS05"):
        ensure_room(p_villa, rt_bed1, number, 1, 900, floor="1st", photo="bed_space_1")
    ensure_room(p_villa, rt_bed3, "BS10", 3, 800, floor="2nd", photo="bed_space_2")

    p_highway = ensure_property(
        owner2, "Highway Boarding House", accommodation_type="boarding_house", barangay="Tungkop", monthly_price=1700,
        address_line="Sample location, Tungkop", latitude=coords("Tungkop")[0], longitude=coords("Tungkop")[1],
        description=("Affordable boarding house along the highway in Tungkop with single-occupant rooms, "
                     "convenient for workers commuting to Cebu City and Talisay."),
        allow_students=True, allow_male=True, allow_female=True, curfew_enforced=True, no_loud_noise=True)
    ensure_amenities(p_highway, ["Water supply", "Electricity", "Shared bathroom", "Electric fan",
                                 "Bed frame", "CCTV security"])
    rt_board = ensure_room_type(p_highway, "Boarding room", 1, 1700, "Single occupant room")
    rt_hw_shared = ensure_room_type(p_highway, "Shared room", 2, 1500, "Per occupant, 2 per room")
    highway_r01 = ensure_room(p_highway, rt_board, "R01", 1, 1700, floor="1st", photo="boarding_room_1")
    ensure_room(p_highway, rt_board, "R02", 1, 1700, floor="1st", status=C.ROOM_STATUS_MAINTENANCE,
                photo="boarding_room_2")
    ensure_room(p_highway, rt_board, "R03", 1, 1700, floor="2nd", status=C.ROOM_STATUS_UNAVAILABLE,
                photo="boarding_room_2")
    ensure_room(p_highway, rt_hw_shared, "R04", 2, 1500, floor="2nd", photo="boarding_house_1")

    p_seaview = ensure_property(
        owner2, "Seaview Family House", accommodation_type="house_for_rent", barangay="Pakigne", monthly_price=9000,
        address_line="Sample location, Pakigne", latitude=coords("Pakigne")[0], longitude=coords("Pakigne")[1],
        description=("Modest three-bedroom house for rent in Pakigne, suitable for a small family. Long-term "
                     "lease preferred."),
        allow_families=True, allow_couples=True, allow_students=False, cooking_allowed=True, visitors_allowed=True)
    ensure_amenities(p_seaview, ["Water supply", "Electricity", "Private bathroom", "Kitchen access",
                                 "Parking space", "Gated entrance", "Back-up water tank"])
    rt_house = ensure_room_type(p_seaview, "Whole house", 5, 9000, "Three bedrooms")
    ensure_room(p_seaview, rt_house, "H01", 5, 9000, floor="Ground", photo="house_for_rent_1")

    # --- Owner 3: gender-restricted listings and budget bed spaces ---------
    p_ladies = ensure_property(
        owner3, "Ladies' Haven Boarding House", accommodation_type="boarding_house", barangay="Poblacion Ward I",
        monthly_price=2000, address_line="Sample location, Poblacion Ward I",
        latitude=coords("Poblacion Ward I")[0], longitude=coords("Poblacion Ward I")[1],
        description=("Female-only boarding house in Poblacion Ward I with a secure gated entrance, CCTV and a "
                     "strict 10:00 PM curfew. Ideal for female students and workers."),
        allow_students=True, allow_female=True, allow_male=False,
        female_occupants_only=True, curfew_enforced=True, no_overnight_guests=True, no_loud_noise=True)
    ensure_amenities(p_ladies, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                                "Bed frame", "Wardrobe / cabinet", "CCTV security", "Gated entrance"])
    rt_l_single = ensure_room_type(p_ladies, "Single room", 1, 2000, "For one female occupant")
    rt_l_shared = ensure_room_type(p_ladies, "Shared room", 3, 1400, "Per occupant, 3 per room")
    ladies_l01 = ensure_room(p_ladies, rt_l_single, "L01", 1, 2000, floor="1st", photo="boarding_room_1")
    ensure_room(p_ladies, rt_l_single, "L02", 1, 2000, floor="1st", photo="boarding_room_2")
    ensure_room(p_ladies, rt_l_shared, "L10", 3, 1400, floor="2nd", photo="boarding_house_2")

    p_gents = ensure_property(
        owner3, "Gentlemen's Lodge Dormitory", accommodation_type="dormitory", barangay="Tubod", monthly_price=1100,
        address_line="Sample location, Tubod", latitude=coords("Tubod")[0], longitude=coords("Tubod")[1],
        description=("Male-only dormitory in Tubod with individual lockers and a shared study area. Walking "
                     "distance to the national highway."),
        allow_students=True, allow_male=True, allow_female=False,
        male_occupants_only=True, no_loud_noise=True)
    ensure_amenities(p_gents, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                               "Bed frame", "Wardrobe / cabinet", "Laundry area"])
    rt_g_bunk = ensure_room_type(p_gents, "Dorm bed", 4, 1100, "Four occupants")
    rt_g_shared = ensure_room_type(p_gents, "Shared room", 2, 1300, "Per occupant, 2 per room")
    gents_g01 = ensure_room(p_gents, rt_g_bunk, "G01", 4, 1100, floor="1st", photo="dormitory_1")
    ensure_room(p_gents, rt_g_bunk, "G02", 4, 1100, floor="1st", photo="dormitory_2")
    ensure_room(p_gents, rt_g_shared, "G10", 2, 1300, floor="2nd", photo="dormitory_1")

    p_rose = ensure_property(
        owner3, "Roseville Affordable Bed Spaces", accommodation_type="bed_space", barangay="Tunghaan",
        monthly_price=850, address_line="Sample location, Tunghaan", latitude=coords("Tunghaan")[0],
        longitude=coords("Tunghaan")[1],
        description=("Budget bed spaces in Tunghaan near the national highway. Shared facilities and a study "
                     "corner for students."),
        allow_students=True, cooking_allowed=False, no_loud_noise=True)
    ensure_amenities(p_rose, ["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                              "Bed frame", "Wardrobe / cabinet"])
    rt_r_bed = ensure_room_type(p_rose, "Bed space", 1, 850, "Single bed space")
    rt_r_shared = ensure_room_type(p_rose, "Shared bed space", 4, 750, "Per occupant, 4 per room")
    for number in ("RB01", "RB02", "RB03", "RB04"):
        ensure_room(p_rose, rt_r_bed, number, 1, 850, floor="1st", photo="bed_space_1")
    ensure_room(p_rose, rt_r_shared, "RB10", 4, 750, floor="2nd", photo="bed_space_2")

    db.session.flush()

    # --- Seeker default preferences ---------------------------------------
    pref1 = ensure_preference(seeker1, budget_min=1000, budget_max=1600, accommodation_type="dormitory",
                              room_capacity=5, occupants=3, move_in_date=today + timedelta(days=14),
                              stay_duration_months=6, stay_reason="student", gender_preference="male",
                              notes="Looking for an affordable dorm bed with Wi-Fi and a study area.")
    pref2 = ensure_preference(seeker2, budget_min=4000, budget_max=6500, accommodation_type="apartment",
                              room_capacity=2, occupants=2, move_in_date=today + timedelta(days=30),
                              stay_duration_months=12, stay_reason="worker", gender_preference="any",
                              notes="Need a private bathroom, parking and air-conditioning.")
    pref3 = ensure_preference(seeker3, budget_min=800, budget_max=2000, accommodation_type="boarding_house",
                              room_capacity=1, occupants=1, move_in_date=today + timedelta(days=7),
                              stay_duration_months=3, stay_reason="student", gender_preference="male",
                              notes="Single room near the town center, walking distance to school.")
    db.session.flush()

    for pref, amenities_, destinations_, barangays_ in (
        (pref1, ["Wi-Fi", "Study area", "Bed frame"], ["Minglanilla Science High School"], ["Linao", "Tubod"]),
        (pref2, ["Private bathroom", "Parking space", "Air-conditioning", "Kitchen access"],
         ["Gaisano Grand Mall Minglanilla", "Anjo World Theme Park"], ["Calajo-an", "Vito"]),
        (pref3, ["Wi-Fi", "Study area", "Bed frame"], ["Minglanilla Science High School"],
         ["Poblacion Ward I", "Poblacion Ward II"]),
    ):
        for name in amenities_:
            ensure_pref_amenity(pref, name)
        for name in destinations_:
            ensure_pref_destination(pref, name)
        for name in barangays_:
            ensure_pref_barangay(pref, name)
    db.session.flush()

    # --- Reservations, tenancies and payments ------------------------------
    # Pending requests (visible in the owners' queues).
    ensure_reservation("RES-TEST-001", seeker2, p_ladies, ladies_l01, C.RESERVATION_PENDING,
                       today + timedelta(days=10), 1, 6,
                       message="Hi! I would like to reserve a single room in your female-only boarding house.")
    ensure_reservation("RES-TEST-002", seeker3, p_villa, villa_bs01, C.RESERVATION_PENDING,
                       today + timedelta(days=7), 1, 3,
                       message="Good day, I am interested in a bed space near the highway.")

    # Approved reservations. The first one is the key capacity case: a 5-slot
    # shared room holding a 3-occupant request must stay Available with 2 slots.
    res_capacity = ensure_reservation("RES-TEST-003", seeker1, p_riverside, dorm05, C.RESERVATION_APPROVED,
                                      today - timedelta(days=20), 3, 6, message="Group booking for 3 students.",
                                      reviewed_by=owner1)
    ag_capacity = ensure_agreement(res_capacity, seeker1, p_riverside, dorm05, 1200,
                                   today - timedelta(days=18), 6, deposit=1200, advance=1200)

    res_apartment = ensure_reservation("RES-TEST-004", seeker2, p_green, green_a01, C.RESERVATION_APPROVED,
                                       today - timedelta(days=40), 2, 12, message="Reserving the studio unit.",
                                       reviewed_by=owner1)
    ag_apartment = ensure_agreement(res_apartment, seeker2, p_green, green_a01, 5200,
                                    today - timedelta(days=38), 12, deposit=5200, advance=5200)

    res_single = ensure_reservation("RES-TEST-005", seeker3, p_sunrise, sun103, C.RESERVATION_APPROVED,
                                    today - timedelta(days=30), 1, 6, message="Single room please.",
                                    reviewed_by=owner1)
    ag_single = ensure_agreement(res_single, seeker3, p_sunrise, sun103, 2200,
                                 today - timedelta(days=28), 6, deposit=2200, advance=2200)

    # Rejected requests (kept so both parties can review the decision trail).
    ensure_reservation("RES-TEST-006", seeker1, p_highway, highway_r01, C.RESERVATION_REJECTED,
                       today + timedelta(days=15), 1, 6, message="Interested in a single room.",
                       reviewed_by=owner2, decision_note="Room is reserved for an existing tenant.")
    ensure_reservation("RES-TEST-007", seeker3, p_gents, gents_g01, C.RESERVATION_REJECTED,
                       today + timedelta(days=12), 1, 3, message="Checking if a bunk is free.",
                       reviewed_by=owner3, decision_note="No vacancy for the requested move-in date.")

    # Payment history for the active tenancies.
    for agreement, tenant, prop in ((ag_capacity, seeker1, p_riverside),
                                    (ag_apartment, seeker2, p_green),
                                    (ag_single, seeker3, p_sunrise)):
        ensure_payment(agreement, tenant, prop, 2, C.PAYMENT_PAID)
        ensure_payment(agreement, tenant, prop, 1, C.PAYMENT_PAID)
    # Current month: two pending (ready for a PayMongo test) and one overdue.
    ensure_payment(ag_capacity, seeker1, p_riverside, 0, C.PAYMENT_PENDING)
    ensure_payment(ag_apartment, seeker2, p_green, 0, C.PAYMENT_PENDING)
    ensure_payment(ag_single, seeker3, p_sunrise, 0, C.PAYMENT_OVERDUE)

    # Reviews from the approved tenancies (real, verified submissions).
    if not Review.query.filter_by(property_id=p_green.id, tenant_id=seeker2.id).first():
        db.session.add(Review(property_id=p_green.id, tenant_id=seeker2.id, room_id=green_a01.id,
                              agreement_id=ag_apartment.id, rating=5, cleanliness_rating=5, safety_rating=4,
                              value_rating=5, is_verified=True, status=C.REVIEW_PUBLISHED,
                              comment="Quiet compound and good value. Parking is a big plus."))

    db.session.flush()

    # Rooms inherit their stored status from real occupancy: a shared room that
    # still has free slots stays Available; only a completely full room is set
    # to Occupied. Administrative blocks (maintenance / unavailable) are kept.
    for prop in (p_sunrise, p_riverside, p_green, p_villa, p_highway, p_seaview, p_ladies, p_gents, p_rose):
        for room in prop.rooms:
            room.sync_status()

    db.session.commit()
    return created


# ---------------------------------------------------------------------------
# Barangay coverage
# ---------------------------------------------------------------------------
# The three demonstration owners (danielle, quin, tina) each get listings in
# every barangay they do not yet cover, and several barangays end up served by
# more than one owner. Accommodation types, prices, capacities, amenities and
# policies are varied so location searches return realistic, mixed results.
#
# Each entry is looked up by (owner, property name) and each room by
# (property, room number); the seeder is therefore safe to run repeatedly and
# never duplicates a listing. All entries are distinct listings - nothing is
# duplicated just to inflate the number of results.
BARANGAY_COVERAGE = (
    # --- danielle@gmail.com ------------------------------------------------
    dict(owner="danielle@gmail.com", name="Danielle Camp 7 Boarding House",
         type="boarding_house", barangay="Camp 7", price=1500,
         desc=("Boarding house in the upland barangay of Camp 7, a short ride from the Camp 7 "
               "National High School and the reforestation site. Quiet and cool."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Bed frame",
                    "Wardrobe / cabinet", "CCTV security"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True,
                       curfew_enforced=True, no_loud_noise=True),
         rooms=[("CM01", 1, 1500, "1st"), ("CM02", 1, 1500, "1st"), ("CM10", 2, 1300, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Guindaruhan Bed Spaces",
         type="bed_space", barangay="Guindaruhan", price=800,
         desc=("Budget bed spaces in Guindaruhan for students on a tight budget. Shared "
               "facilities and a study corner."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame"],
         policies=dict(allow_students=True, cooking_allowed=False, no_loud_noise=True),
         rooms=[("GB01", 1, 800, "1st"), ("GB02", 1, 800, "1st"), ("GB10", 3, 700, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Poblacion Apartments",
         type="apartment", barangay="Poblacion Ward III", price=4800,
         desc=("Affordable apartments in Poblacion Ward III, walking distance to the Municipal "
               "Hall and the town center. Suitable for small families and couples."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Air-conditioning", "Parking space", "Gated entrance"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("PA01", 2, 4800, "Ground"), ("PA02", 2, 4800, "Ground"), ("PB01", 3, 6200, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Tubod Dormitory",
         type="dormitory", barangay="Tubod", price=1250,
         desc=("Mixed dormitory in Tubod with individual lockers and a shared study area, a few "
               "minutes from the national highway."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame", "Wardrobe / cabinet", "Laundry area"],
         policies=dict(allow_students=True, no_loud_noise=True),
         rooms=[("TD01", 4, 1250, "1st"), ("TD02", 4, 1250, "1st"), ("TD10", 2, 1450, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Tulay Boarding House",
         type="boarding_house", barangay="Tulay", price=1400,
         desc=("Boarding house near Tulay National High School with single-occupant rooms. "
               "Convenient for students and workers."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Bed frame",
                    "Wardrobe / cabinet"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True, no_loud_noise=True),
         rooms=[("TL01", 1, 1400, "1st"), ("TL02", 1, 1400, "1st"), ("TL10", 2, 1200, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Tunghaan Boarding House",
         type="boarding_house", barangay="Tunghaan", price=1600,
         desc=("Female-only boarding house along the highway in Tunghaan with a secure gated "
               "entrance and a 10:00 PM curfew."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Electric fan",
                    "Bed frame", "CCTV security"],
         policies=dict(allow_students=True, allow_female=True, allow_male=False,
                       female_occupants_only=True, curfew_enforced=True, no_overnight_guests=True,
                       no_loud_noise=True),
         rooms=[("TN01", 1, 1600, "1st"), ("TN02", 1, 1600, "2nd"), ("TN10", 2, 1500, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Tungkop Bed Spaces",
         type="bed_space", barangay="Tungkop", price=850,
         desc=("Budget bed spaces in Tungkop near the national highway. Shared facilities and a "
               "study corner for students."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame"],
         policies=dict(allow_students=True, allow_families=False, allow_couples=False,
                       cooking_allowed=False, no_loud_noise=True),
         rooms=[("TK01", 1, 850, "1st"), ("TK02", 1, 850, "1st"), ("TK10", 3, 750, "2nd")]),

    # --- quin@gmail.com ----------------------------------------------------
    dict(owner="quin@gmail.com", name="Quin Cadulawan Dormitory",
         type="dormitory", barangay="Cadulawan", price=1200,
         desc=("Student-friendly dormitory in Cadulawan with bunk beds, a shared study area and "
               "quiet hours."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame", "Wardrobe / cabinet"],
         policies=dict(allow_students=True, curfew_enforced=True, no_overnight_guests=True,
                       no_loud_noise=True),
         rooms=[("CD01", 4, 1200, "1st"), ("CD02", 4, 1200, "2nd"), ("CD10", 2, 1400, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Camp 8 Boarding House",
         type="boarding_house", barangay="Camp 8", price=1550,
         desc=("Boarding house in Camp 8 with single-occupant rooms and reliable water supply, "
               "ideal for workers and students."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Bed frame",
                    "Wardrobe / cabinet", "CCTV security"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True, no_loud_noise=True),
         rooms=[("C801", 1, 1550, "1st"), ("C802", 1, 1550, "1st"), ("C810", 2, 1350, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Cuanos Bed Spaces",
         type="bed_space", barangay="Cuanos", price=780,
         desc=("Affordable bed spaces in Cuanos for students. Shared bathroom and a study area, "
               "a short ride from the town center."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame"],
         policies=dict(allow_students=True, cooking_allowed=False, no_loud_noise=True),
         rooms=[("CB01", 1, 780, "1st"), ("CB02", 1, 780, "1st"), ("CB10", 4, 700, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Manduang Apartments",
         type="apartment", barangay="Manduang", price=4500,
         desc=("Family-friendly apartments in Manduang with private bathrooms, a kitchen and "
               "parking space inside a gated compound."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Parking space", "Gated entrance", "Back-up water tank"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("MD01", 2, 4500, "Ground"), ("MD02", 2, 4500, "Ground"), ("MD03", 3, 5800, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Poblacion Boarding House",
         type="boarding_house", barangay="Poblacion Ward II", price=1750,
         desc=("Boarding house in Poblacion Ward II, a short walk from Gaisano Grand Mall, the "
               "public market and the parish church."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Kitchen access",
                    "Laundry area", "Bed frame", "CCTV security"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True,
                       curfew_enforced=True, no_loud_noise=True),
         rooms=[("QB01", 1, 1750, "1st"), ("QB02", 1, 1750, "2nd"), ("QB10", 2, 1600, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Tungkil Family House",
         type="house_for_rent", barangay="Tungkil", price=7500,
         desc=("Three-bedroom house for rent in Tungkil near Tungkil National High School. "
               "Long-term lease preferred."),
         amenities=["Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Parking space", "Gated entrance", "Back-up water tank"],
         policies=dict(allow_families=True, allow_couples=True, allow_students=False,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("KH01", 5, 7500, "Ground")]),

    # --- tina@gmail.com ----------------------------------------------------
    dict(owner="tina@gmail.com", name="Tina Camp 7 Apartments",
         type="apartment", barangay="Camp 7", price=4200,
         desc=("Quiet apartments in Camp 7 with private bathrooms and parking, close to the "
               "upland schools and the reforestation site."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Parking space", "Gated entrance"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("CA01", 2, 4200, "Ground"), ("CA02", 2, 4200, "Ground"), ("CA10", 3, 5400, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Cuanos Boarding House",
         type="boarding_house", barangay="Cuanos", price=1450,
         desc=("Boarding house in Cuanos with single-occupant rooms and a shared study area. "
               "Suitable for students and young professionals."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame", "Wardrobe / cabinet"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True, no_loud_noise=True),
         rooms=[("TC01", 1, 1450, "1st"), ("TC02", 1, 1450, "1st"), ("TC10", 2, 1250, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Guindaruhan Dormitory",
         type="dormitory", barangay="Guindaruhan", price=1150,
         desc=("Dormitory in Guindaruhan with bunk beds, individual lockers and a laundry area. "
               "Quiet hours are strictly observed."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame", "Laundry area"],
         policies=dict(allow_students=True, no_loud_noise=True),
         rooms=[("GD01", 4, 1150, "1st"), ("GD02", 4, 1150, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Manduang Family House",
         type="house_for_rent", barangay="Manduang", price=6800,
         desc=("Three-bedroom family house for rent in Manduang with a gated yard, kitchen and "
               "parking space."),
         amenities=["Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Parking space", "Gated entrance"],
         policies=dict(allow_families=True, allow_couples=True, allow_students=False,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("MH01", 4, 6800, "Ground")]),

    dict(owner="tina@gmail.com", name="Tina Pakigne Apartments",
         type="apartment", barangay="Pakigne", price=5000,
         desc=("Modern apartments in Pakigne with air-conditioning, private bathrooms and "
               "parking. Near the highway for easy commuting."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Air-conditioning", "Parking space", "Back-up water tank"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("TP01", 2, 5000, "Ground"), ("TP02", 2, 5000, "Ground"), ("TP10", 3, 6400, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Tungkil Bed Spaces",
         type="bed_space", barangay="Tungkil", price=820,
         desc=("Budget bed spaces in Tungkil for students, with shared facilities and a study "
               "corner."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame"],
         policies=dict(allow_students=True, cooking_allowed=False, no_loud_noise=True),
         rooms=[("TB01", 1, 820, "1st"), ("TB02", 1, 820, "1st"), ("TB10", 3, 720, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Vito Boarding House",
         type="boarding_house", barangay="Vito", price=1500,
         desc=("Male-only boarding house in Vito near Vito National High School, with individual "
               "lockers and a shared study area."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Bed frame",
                    "Wardrobe / cabinet", "CCTV security"],
         policies=dict(allow_students=True, allow_male=True, allow_female=False,
                       male_occupants_only=True, curfew_enforced=True, no_loud_noise=True),
         rooms=[("TV01", 1, 1500, "1st"), ("TV02", 1, 1500, "1st"), ("TV10", 2, 1300, "2nd")]),

    # --- Second owner in the remaining single-owner barangays --------------
    # These keep every barangay served by more than one owner so a location
    # search always returns listings from different landlords.
    dict(owner="danielle@gmail.com", name="Danielle Camp 8 Boarding House",
         type="boarding_house", barangay="Camp 8", price=1500,
         desc=("Boarding house in Camp 8 with single-occupant rooms, a shared kitchen and a "
               "secure gated entrance. Near the Camp 8 elementary school."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Kitchen access",
                    "Bed frame", "Wardrobe / cabinet", "Gated entrance"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True,
                       curfew_enforced=True, no_loud_noise=True),
         rooms=[("DC801", 1, 1500, "1st"), ("DC802", 1, 1500, "2nd"), ("DC810", 2, 1300, "2nd")]),

    dict(owner="danielle@gmail.com", name="Danielle Poblacion Ward IV Apartment",
         type="apartment", barangay="Poblacion Ward IV", price=4600,
         desc=("Compact apartments in Poblacion Ward IV close to the Rural Health Unit and the "
               "national highway. Good for couples and small families."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Parking space", "Back-up water tank"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("D401", 2, 4600, "Ground"), ("D402", 2, 4600, "Ground"), ("D403", 3, 5900, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Linao Dormitory",
         type="dormitory", barangay="Linao", price=1300,
         desc=("Dormitory in Linao near the Rural Health Unit II with bunk beds, study tables and "
               "a shared laundry area."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Table and chair", "Bed frame", "Laundry area"],
         policies=dict(allow_students=True, curfew_enforced=True, no_overnight_guests=True,
                       no_loud_noise=True),
         rooms=[("QL01", 4, 1300, "1st"), ("QL02", 4, 1300, "2nd"), ("QL10", 2, 1500, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Poblacion Ward I Boarding House",
         type="boarding_house", barangay="Poblacion Ward I", price=1650,
         desc=("Boarding house in Poblacion Ward I near the public market and Minglanilla Science "
               "High School. Single-occupant rooms."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Bed frame",
                    "Wardrobe / cabinet", "CCTV security"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True,
                       curfew_enforced=True, no_loud_noise=True),
         rooms=[("QP01", 1, 1650, "1st"), ("QP02", 1, 1650, "2nd"), ("QP10", 2, 1450, "2nd")]),

    dict(owner="quin@gmail.com", name="Quin Vito Bed Spaces",
         type="bed_space", barangay="Vito", price=790,
         desc=("Budget bed spaces in Vito for students, a short ride from Vito National High "
               "School. Shared facilities and a study corner."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame"],
         policies=dict(allow_students=True, cooking_allowed=False, no_loud_noise=True),
         rooms=[("QV01", 1, 790, "1st"), ("QV02", 1, 790, "1st"), ("QV10", 3, 690, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Calajo-an Apartments",
         type="apartment", barangay="Calajo-an", price=4900,
         desc=("Apartments in Calajo-an, walking distance to Belmont One and Anjo World Theme "
               "Park. Private bathrooms and parking space."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Private bathroom", "Kitchen access",
                    "Air-conditioning", "Parking space", "Gated entrance"],
         policies=dict(allow_students=True, allow_families=True, allow_couples=True,
                       cooking_allowed=True, visitors_allowed=True),
         rooms=[("TCA1", 2, 4900, "Ground"), ("TCA2", 2, 4900, "Ground"), ("TCB1", 3, 6300, "2nd")]),

    dict(owner="tina@gmail.com", name="Tina Tulay Boarding House",
         type="boarding_house", barangay="Tulay", price=1350,
         desc=("Boarding house in Tulay with single-occupant rooms, a shared study area and "
               "reliable water supply. Near Tulay National High School."),
         amenities=["Wi-Fi", "Water supply", "Electricity", "Shared bathroom", "Study area",
                    "Bed frame", "Wardrobe / cabinet"],
         policies=dict(allow_students=True, allow_male=True, allow_female=True, no_loud_noise=True),
         rooms=[("TT01", 1, 1350, "1st"), ("TT02", 1, 1350, "1st"), ("TT10", 2, 1150, "2nd")]),
)


def seed_barangay_coverage() -> dict:
    """Give the three demonstration owners listings across every barangay.

    Every property is looked up by (owner, property name) and every room by
    (property, room number), so re-running never duplicates a listing and the
    real details of existing records are never modified. New listings are
    marked ``is_sample`` exactly like the rest of the demonstration data.
    """
    seed_reference_data()
    created = {"properties": 0, "rooms": 0}

    # Map placeholder emails in BARANGAY_COVERAGE to real owner accounts.
    # The demonstration seeder uses danielle/quin/tina as placeholders, but
    # the actual DB accounts are owner1/owner2/owner3@minglarent.com.
    _fallback = {
        "danielle@gmail.com": "owner1@minglarent.com",
        "quin@gmail.com":     "owner2@minglarent.com",
        "tina@gmail.com":     "owner3@minglarent.com",
    }
    emails = {spec["owner"] for spec in BARANGAY_COVERAGE}
    owners = {}
    for email in emails:
        user = User.query.filter_by(email=email).first()
        if user is None:
            fallback_email = _fallback.get(email)
            if fallback_email:
                user = User.query.filter_by(email=fallback_email).first()
        if user is None:
            raise RuntimeError(
                f"Owner account '{email}' (or its fallback '{_fallback.get(email, 'none')}') "
                "was not found. Run 'flask seed' or 'flask seed-test-accounts' first."
            )
        owners[email] = user

    new_properties: list[Property] = []
    for spec in BARANGAY_COVERAGE:
        owner = owners[spec["owner"]]
        prop = Property.query.filter_by(owner_id=owner.id, name=spec["name"]).first()
        if prop is None:
            lat, lng = C.BARANGAY_COORDS.get(spec["barangay"], C.MUNICIPALITY_CENTER)
            prop = Property(
                owner_id=owner.id, name=spec["name"], accommodation_type=spec["type"],
                description=spec["desc"], address_line=f"Sample location, {spec['barangay']}",
                barangay=spec["barangay"], city=C.MUNICIPALITY, province=C.PROVINCE,
                postal_code=C.POSTAL_CODE, latitude=lat, longitude=lng,
                monthly_price=spec["price"], is_active=True, is_sample=True,
            )
            for key, value in spec.get("policies", {}).items():
                setattr(prop, key, value)
            db.session.add(prop)
            db.session.flush()
            created["properties"] += 1
            new_properties.append(prop)
            for i, fname in enumerate(PHOTOS.get(spec["type"], PHOTOS["boarding_house"])):
                db.session.add(PropertyPhoto(property_id=prop.id, url=_p(fname),
                                             caption=f"{spec['name']} photo {i + 1}",
                                             is_primary=(i == 0), sort_order=i))

        # Amenities and rooms are ensured even for a property that already
        # exists, so a partially seeded listing is completed rather than left
        # half-done.
        have_amenities = {link.amenity.name for link in prop.amenity_links if link.amenity}
        for amenity_name in spec.get("amenities", ()):
            if amenity_name in have_amenities:
                continue
            amenity_row = Amenity.query.filter_by(name=amenity_name).first()
            if amenity_row:
                db.session.add(PropertyAmenity(property_id=prop.id, amenity_id=amenity_row.id))

        for number, capacity, price, floor in spec.get("rooms", ()):
            if Room.query.filter_by(property_id=prop.id, room_number=number).first() is not None:
                continue
            rt_name = f"{capacity}-occupant room"
            room_type = RoomType.query.filter_by(property_id=prop.id, name=rt_name).first()
            if room_type is None:
                room_type = RoomType(property_id=prop.id, name=rt_name, capacity=capacity,
                                     monthly_price=price, description=f"For {capacity} occupant(s)")
                db.session.add(room_type)
                db.session.flush()
            room = Room(property_id=prop.id, room_type_id=room_type.id, room_number=number,
                        floor=floor, capacity=capacity, monthly_price=price,
                        status=C.ROOM_STATUS_AVAILABLE, description=f"{capacity}-occupant room")
            db.session.add(room)
            db.session.flush()
            created["rooms"] += 1
            db.session.add(RoomPhoto(room_id=room.id,
                                     url=_p(PHOTOS.get(spec["type"], PHOTOS["boarding_house"])[0]),
                                     is_primary=True, sort_order=0))

    db.session.flush()
    for prop in new_properties:
        for room in prop.rooms:
            room.sync_status()
    db.session.commit()
    return created
