"""Application factory for MinglaRent.

Run the app with ``python run.py`` (development) or via a WSGI server such as
waitress/gunicorn in production. See README.md for setup details.
"""
from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from config import BASE_DIR, get_config
from .extensions import csrf, db, login_manager


def create_app(config_name: str | None = None) -> Flask:
    config_name = config_name or os.getenv("FLASK_CONFIG", "development")

    app = Flask(
        __name__,
        instance_path=str(BASE_DIR / "instance"),
        instance_relative_config=False,
    )
    app.config.from_object(get_config(config_name))

    # Ensure runtime folders exist.
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    _init_extensions(app)
    _register_blueprints(app)
    _register_cli(app)
    _register_error_handlers(app)
    _register_context(app)
    _register_security_headers(app)

    return app


def _init_extensions(app: Flask) -> None:
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    # Import models so they are registered on the metadata before create_all.
    from . import models  # noqa: F401

    @login_manager.user_loader
    def _load_user(user_id: str):
        from .models.user import User

        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None


def _register_blueprints(app: Flask) -> None:
    from .blueprints.admin import admin_bp
    from .blueprints.api import api_bp
    from .blueprints.auth import auth_bp
    from .blueprints.main import main_bp
    from .blueprints.owner import owner_bp
    from .blueprints.seeker import seeker_bp
    from .blueprints.staff import staff_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(seeker_bp)
    app.register_blueprint(owner_bp)
    app.register_blueprint(staff_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(api_bp)


def _register_cli(app: Flask) -> None:
    from .cli import register_cli

    register_cli(app)


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def _forbidden(_e):
        if _wants_json():
            return jsonify(error="forbidden", message="You do not have access to this resource."), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def _not_found(_e):
        if _wants_json():
            return jsonify(error="not_found", message="The requested resource was not found."), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def _server_error(_e):
        db.session.rollback()
        if _wants_json():
            return jsonify(error="server_error", message="An unexpected error occurred."), 500
        return render_template("errors/500.html"), 500


def _wants_json() -> bool:
    return request.path.startswith("/api/") or request.accept_mimetypes.best == "application/json"


def _register_context(app: Flask) -> None:
    from .context import inject_globals, register_helpers

    app.context_processor(inject_globals)
    register_helpers(app)


def _register_security_headers(app: Flask) -> None:
    @app.after_request
    def _set_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config.get("FORCE_HTTPS"):
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response
