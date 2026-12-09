"""Custom ``flask`` CLI commands.

    flask init-db      Create all tables.
    flask seed         Load reference data + demonstration data.
    flask reset-db     Drop, recreate, and seed the database.
    flask empty-db     Keep the tables but delete every record (one admin stays).
    flask mysql-schema Print MySQL DDL for the current models.
"""
from __future__ import annotations

import click
from datetime import datetime

from flask import Flask
from flask.cli import with_appcontext

from .extensions import db
from . import constants as C

# Tables that hold reference/master data and are never wiped by ``empty-db``.
REFERENCE_TABLES = {"amenities", "destinations"}


def register_cli(app: Flask) -> None:
    app.cli.add_command(init_db)
    app.cli.add_command(seed)
    app.cli.add_command(seed_test_accounts_cmd)
    app.cli.add_command(seed_barangay_coverage_cmd)
    app.cli.add_command(reset_db)
    app.cli.add_command(empty_db)
    app.cli.add_command(upgrade_room_listing_schema)
    app.cli.add_command(upgrade_favorites_schema)
    app.cli.add_command(upgrade_staff_schema)
    app.cli.add_command(upgrade_viewing_tenancy_schema)
    app.cli.add_command(upgrade_tenancy_extension_schema)
    app.cli.add_command(upgrade_landlord_features_schema)
    app.cli.add_command(send_viewing_reminders_cmd)
    app.cli.add_command(send_payment_reminders_cmd)
    app.cli.add_command(mysql_schema)


@click.command("init-db")
@with_appcontext
def init_db() -> None:
    """Create all database tables."""
    from . import models  # noqa: F401

    db.create_all()
    click.echo(f"Created {len(db.metadata.sorted_tables)} tables.")


@click.command("seed")
@with_appcontext
def seed() -> None:
    """Load reference data and demonstration data."""
    from .seed import seed_reference_data, seed_demo_data

    db.create_all()
    seed_reference_data()
    seed_demo_data()
    click.echo("Seed data loaded. Demo login password: Password123")


@click.command("seed-test-accounts")
@with_appcontext
def seed_test_accounts_cmd() -> None:
    """Create the six end-to-end test accounts and their sample data.

    Safe to run repeatedly: existing accounts, listings, reservations and
    payments are never modified or deleted, and nothing is duplicated.
    """
    from .seed import seed_test_accounts

    db.create_all()
    created = seed_test_accounts()
    click.echo(
        "Test accounts ready "
        f"(created: {created['users']} user(s), {created['properties']} propert(ies), "
        f"{created['rooms']} room(s), {created['reservations']} reservation(s))."
    )
    click.echo("Password for every test account: Password123")
    click.echo("Owners : owner1@minglarent.com, owner2@minglarent.com, owner3@minglarent.com")
    click.echo("Seekers: seeker1@minglarent.com, seeker2@minglarent.com, seeker3@minglarent.com")


@click.command("seed-barangay-coverage")
@with_appcontext
def seed_barangay_coverage_cmd() -> None:
    """Spread the three demonstration owners' listings across every barangay.

    Safe to run repeatedly: listings are looked up by (owner, name) and rooms
    by (property, room number), so nothing is duplicated and existing records
    are never modified.
    """
    from .seed import seed_barangay_coverage

    db.create_all()
    created = seed_barangay_coverage()
    click.echo(
        "Barangay coverage ready "
        f"(created: {created['properties']} propert(ies), {created['rooms']} room(s))."
    )


@click.command("reset-db")
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
@with_appcontext
def reset_db(yes: bool) -> None:
    """Drop all tables, recreate them, then reseed."""
    if not yes:
        click.confirm("This will DELETE all data. Continue?", abort=True)
    db.drop_all()
    db.create_all()
    from .seed import seed_reference_data, seed_demo_data

    seed_reference_data()
    seed_demo_data()
    click.echo("Database reset and reseeded.")


@click.command("empty-db")
@click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
@with_appcontext
def empty_db(yes: bool) -> None:
    """Delete every record but keep the tables, the reference data and one admin.

    Use this to hand a clean database to someone who will enter their own data
    and check the flows end-to-end.
    """
    if not yes:
        click.confirm(
            "This will delete all accounts, listings, rooms, reservations and payments "
            "(one admin is kept). Continue?",
            abort=True,
        )

    from . import constants as C
    from . import models  # noqa: F401
    from .models import User
    from .seed import DEMO_PASSWORD

    # Delete children before parents so foreign keys stay valid.
    for table in reversed(db.metadata.sorted_tables):
        if table.name in REFERENCE_TABLES:
            continue
        db.session.execute(table.delete())
    db.session.commit()

    # Always leave exactly one administrator able to sign in.
    admin = User(
        role=C.ROLE_ADMIN,
        email="admin@minglarent.com",
        first_name="System",
        last_name="Administrator",
        status=C.USER_STATUS_ACTIVE,
        is_verified=True,
        city=C.MUNICIPALITY,
        province=C.PROVINCE,
    )
    admin.set_password(DEMO_PASSWORD)
    db.session.add(admin)
    db.session.commit()

    click.echo("All records cleared. Reference data kept; one admin remains: "
               "admin@minglarent.com / Password123")


@click.command("upgrade-room-listing-schema")
@with_appcontext
def upgrade_room_listing_schema() -> None:
    """Add room-listing and policy columns without changing any records."""
    from sqlalchemy import inspect, text

    from . import models  # noqa: F401

    db.create_all()
    additions = {
        "group_name": "VARCHAR(120)",
        "floor": "VARCHAR(30)",
        "capacity": "INTEGER NOT NULL DEFAULT 1",
        "female_occupants_only": "BOOLEAN NOT NULL DEFAULT FALSE",
        "male_occupants_only": "BOOLEAN NOT NULL DEFAULT FALSE",
        "no_pets_allowed": "BOOLEAN NOT NULL DEFAULT FALSE",
        "no_visitors": "BOOLEAN NOT NULL DEFAULT FALSE",
        "overnight_guests_allowed": "BOOLEAN NOT NULL DEFAULT FALSE",
        "shared_facilities_allowed": "BOOLEAN NOT NULL DEFAULT FALSE",
        "no_shared_facilities": "BOOLEAN NOT NULL DEFAULT FALSE",
        "no_curfew": "BOOLEAN NOT NULL DEFAULT FALSE",
        "smoking_area_available": "BOOLEAN NOT NULL DEFAULT FALSE",
        "no_smoking_area": "BOOLEAN NOT NULL DEFAULT FALSE",
    }
    existing = {column["name"] for column in inspect(db.engine).get_columns("properties")}
    dialect = db.engine.dialect.identifier_preparer
    added = 0
    with db.engine.begin() as connection:
        for name, definition in additions.items():
            if name in existing:
                continue
            connection.execute(text(
                f"ALTER TABLE {dialect.quote('properties')} "
                f"ADD COLUMN {dialect.quote(name)} {definition}"
            ))
            added += 1

    click.echo(f"Added {added} schema column(s). Existing records were not changed.")


@click.command("upgrade-favorites-schema")
@with_appcontext
def upgrade_favorites_schema() -> None:
    """Migrate ``favorites`` from property-level to room-level.

    Favorites used to be stored one row per (seeker, property). They are now
    stored one row per (seeker, room) so the comparison picker only ever shows
    the rooms a seeker actually saved. Existing favorites are preserved: each
    legacy row is linked to its property's default room. Nothing else is
    changed.
    """
    from sqlalchemy import inspect, text

    from . import models  # noqa: F401
    from .models import Favorite, Property

    def _as_datetime(value):
        """Raw ``text()`` reads return SQLite datetimes as strings."""
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                return None
        return value

    db.create_all()
    inspector = inspect(db.engine)
    if "favorites" not in inspector.get_table_names():
        click.echo("Favorites table does not exist yet; nothing to migrate.")
        return

    columns = {column["name"] for column in inspector.get_columns("favorites")}
    constraints = {uc["name"] for uc in inspector.get_unique_constraints("favorites")}
    if "room_id" in columns and "uq_favorite_user_property" not in constraints:
        click.echo("Favorites schema is already room-level; nothing to do.")
        return

    with db.engine.begin() as connection:
        legacy = connection.execute(
            text("SELECT id, user_id, property_id, created_at, updated_at FROM favorites")
        ).fetchall()
        # Dropping and recreating replaces the old UNIQUE(user_id, property_id)
        # constraint (which would block two rooms of the same property) with the
        # room-level one declared on the model.
        connection.execute(text("DROP TABLE favorites"))

    db.create_all()

    moved = 0
    seen: set[tuple[int, int | None]] = set()
    for row in legacy:
        prop = db.session.get(Property, row.property_id)
        room = (prop.reservable_room or (prop.rooms[0] if prop.rooms else None)) if prop else None
        room_id = room.id if room is not None else None
        key = (row.user_id, room_id)
        if key in seen:
            continue
        seen.add(key)
        db.session.add(Favorite(
            id=row.id,
            user_id=row.user_id,
            property_id=row.property_id,
            room_id=room_id,
            created_at=_as_datetime(row.created_at),
            updated_at=_as_datetime(row.updated_at),
        ))
        moved += 1
    db.session.commit()

    click.echo(
        f"Favorites schema upgraded to room level: {moved} of {len(legacy)} favorite(s) "
        "kept and linked to a room. No listings were modified."
    )


@click.command("upgrade-staff-schema")
@with_appcontext
def upgrade_staff_schema() -> None:
    """Create the staff-operation tables (messages, reservation reviews).

    Only new tables are created; no existing table or record is modified, so
    live data is preserved. Safe to run repeatedly.
    """
    from sqlalchemy import inspect

    from . import models  # noqa: F401

    before = set(inspect(db.engine).get_table_names())
    db.create_all()
    after = set(inspect(db.engine).get_table_names())
    created = sorted(after - before)
    if created:
        click.echo("Created table(s): " + ", ".join(created) + ".")
    else:
        click.echo("Staff-operation tables already exist; nothing to do.")


@click.command("upgrade-viewing-tenancy-schema")
@with_appcontext
def upgrade_viewing_tenancy_schema() -> None:
    """Add the viewing-appointment table and move-in/out columns.

    Creates the new ``viewing_appointments`` table and adds the actual
    move-in/move-out date columns to ``rental_agreements`` plus the reservation
    ``expiry_date`` column. Only missing tables/columns are added; existing
    tables and every existing record are left untouched, so live data is
    preserved. Safe to run repeatedly.
    """
    from sqlalchemy import inspect, text

    from . import models  # noqa: F401

    before = set(inspect(db.engine).get_table_names())
    db.create_all()
    after = set(inspect(db.engine).get_table_names())
    created = sorted(after - before)

    additions = {
        "rental_agreements": {
            "actual_move_in_date": "DATE",
            "actual_move_out_date": "DATE",
        },
        "reservations": {
            "expiry_date": "DATE",
        },
    }
    dialect = db.engine.dialect.identifier_preparer
    inspector = inspect(db.engine)
    table_names = set(inspector.get_table_names())
    added = 0
    with db.engine.begin() as connection:
        for table, columns in additions.items():
            if table not in table_names:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name in existing:
                    continue
                connection.execute(text(
                    f"ALTER TABLE {dialect.quote(table)} "
                    f"ADD COLUMN {dialect.quote(name)} {definition}"
                ))
                added += 1

    if created:
        click.echo("Created table(s): " + ", ".join(created) + ".")
    click.echo(f"Added {added} schema column(s). Existing records were not changed.")


@click.command("upgrade-tenancy-extension-schema")
@with_appcontext
def upgrade_tenancy_extension_schema() -> None:
    """Create the ``tenancy_extensions`` table used by extension requests.

    Only the missing table is created; every existing table and record is left
    untouched, so live data is preserved. Safe to run repeatedly.
    """
    from sqlalchemy import inspect

    from . import models  # noqa: F401

    before = set(inspect(db.engine).get_table_names())
    db.create_all()
    after = set(inspect(db.engine).get_table_names())
    created = sorted(after - before)
    if created:
        click.echo("Created table(s): " + ", ".join(created) + ".")
    else:
        click.echo("tenancy_extensions already exists; nothing to do.")


@click.command("upgrade-landlord-features-schema")
@with_appcontext
def upgrade_landlord_features_schema() -> None:
    """Add the tables and columns behind the landlord analytics features.

    Creates the ``expenses``, ``operating_budgets`` and
    ``announcement_recipients`` tables, plus the reminder-guard flags on
    ``payments`` (``reminder_sent``, ``overdue_alert_sent``), the
    ``can_manage_expenses`` capability on ``staff_permissions`` and the
    audience columns on ``announcements``. Only missing tables/columns are
    added; every existing table and record is left untouched, so live data is
    preserved. Safe to run repeatedly.
    """
    from sqlalchemy import inspect, text

    from . import models  # noqa: F401

    before = set(inspect(db.engine).get_table_names())
    db.create_all()
    after = set(inspect(db.engine).get_table_names())
    created = sorted(after - before)

    additions = {
        "payments": {
            "reminder_sent": "BOOLEAN NOT NULL DEFAULT 0",
            "overdue_alert_sent": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "staff_permissions": {
            "can_manage_expenses": "BOOLEAN NOT NULL DEFAULT 0",
        },
        "announcements": {
            "audience": "VARCHAR(20) NOT NULL DEFAULT 'all'",
            "room_id": "INTEGER",
        },
    }
    dialect = db.engine.dialect.identifier_preparer
    inspector = inspect(db.engine)
    table_names = set(inspector.get_table_names())
    added = 0
    with db.engine.begin() as connection:
        for table, columns in additions.items():
            if table not in table_names:
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name in existing:
                    continue
                connection.execute(text(
                    f"ALTER TABLE {dialect.quote(table)} "
                    f"ADD COLUMN {dialect.quote(name)} {definition}"
                ))
                added += 1

    if created:
        click.echo("Created table(s): " + ", ".join(created) + ".")
    click.echo(f"Added {added} schema column(s). Existing records were not changed.")


@click.command("send-viewing-reminders")
@click.option("--days", default=1, show_default=True, help="Remind viewings happening within this many days.")
@with_appcontext
def send_viewing_reminders_cmd(days: int) -> None:
    """Notify tenants, owners and staff about upcoming viewings.

    Safe to run from cron: each appointment is reminded at most once
    (tracked by ``ViewingAppointment.reminder_sent``).
    """
    from .services.viewings import send_due_viewing_reminders

    sent = send_due_viewing_reminders(within_days=days)
    click.echo(f"Sent reminders for {sent} upcoming viewing appointment(s).")


@click.command("send-payment-reminders")
@click.option("--days", default=C.PAYMENT_REMINDER_DAYS, show_default=True,
              help="Remind tenants whose rent falls due within this many days.")
@with_appcontext
def send_payment_reminders_cmd(days: int) -> None:
    """Send rent-due reminders and overdue alerts for tenant payments.

    Safe to run from cron: each billing record is reminded at most once for a
    due date (tracked by ``Payment.reminder_sent``) and alerted at most once
    when overdue (``Payment.overdue_alert_sent``). This job never marks a
    payment as paid -- status only changes through verified transactions.
    """
    from .services.reminders import run_payment_jobs

    result = run_payment_jobs(within_days=days)
    click.echo(
        f"Sent {result['reminders']} upcoming-rent reminder(s) and "
        f"{result['overdue']} overdue alert(s)."
    )


@click.command("mysql-schema")
@with_appcontext
def mysql_schema() -> None:
    """Print MySQL DDL for the current models (for production setup)."""
    from sqlalchemy.dialects import mysql
    from sqlalchemy.schema import CreateIndex, CreateTable

    from . import models  # noqa: F401

    dialect = mysql.dialect()
    click.echo("-- MinglaRent MySQL schema (generated from models)\n")
    click.echo("CREATE DATABASE IF NOT EXISTS minglarent "
               "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\nUSE minglarent;\n")
    for table in db.metadata.sorted_tables:
        click.echo(str(CreateTable(table).compile(dialect=dialect)).strip() + ";\n")
        for index in table.indexes:
            click.echo(str(CreateIndex(index).compile(dialect=dialect)).strip() + ";")
        click.echo("")
