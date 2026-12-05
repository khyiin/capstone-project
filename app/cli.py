"""Custom ``flask`` CLI commands.

    flask init-db      Create all tables.
    flask seed         Load reference data + demonstration data.
    flask reset-db     Drop, recreate, and seed the database.
    flask empty-db     Keep the tables but delete every record (one admin stays).
    flask mysql-schema Print MySQL DDL for the current models.
"""
from __future__ import annotations

import click
from flask import Flask
from flask.cli import with_appcontext

from .extensions import db

# Tables that hold reference/master data and are never wiped by ``empty-db``.
REFERENCE_TABLES = {"amenities", "destinations"}


def register_cli(app: Flask) -> None:
    app.cli.add_command(init_db)
    app.cli.add_command(seed)
    app.cli.add_command(reset_db)
    app.cli.add_command(empty_db)
    app.cli.add_command(upgrade_room_listing_schema)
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
