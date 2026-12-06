"""Recall LMS application factory."""
from __future__ import annotations

from uuid import UUID

from flask import Flask, render_template
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, current_user
from flask_wtf.csrf import CSRFProtect

from .config import Config
from . import db as db_module


login_manager = LoginManager()
csrf = CSRFProtect()
limiter = Limiter(key_func=get_remote_address)


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    if app.config.get("TRUST_PROXY"):
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    csrf.init_app(app)
    limiter.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."
    login_manager.login_message_category = "warning"
    login_manager.session_protection = "strong"

    db_module.init_app(app)

    from .security import init_app as init_security

    init_security(app)

    from . import admin, assignments, audit, auth, courses, flashcards, main, materials

    app.register_blueprint(main.bp)
    app.register_blueprint(auth.bp)
    app.register_blueprint(admin.bp)
    app.register_blueprint(courses.bp)
    app.register_blueprint(materials.bp)
    app.register_blueprint(assignments.bp)
    app.register_blueprint(flashcards.bp)
    app.register_blueprint(audit.bp)

    from .cli import register_cli

    register_cli(app)

    @app.template_filter("dt")
    def _format_dt(value, fmt="%d %b %Y, %H:%M"):
        if value is None:
            return "—"
        try:
            from zoneinfo import ZoneInfo

            local = value.astimezone(ZoneInfo(app.config["TIMEZONE"]))
        except Exception:
            local = value
        return local.strftime(fmt)

    @app.template_filter("date")
    def _format_date(value):
        return _format_dt(value, "%d %b %Y")

    @login_manager.user_loader
    def load_user(user_id: str):
        from .db import get_session
        from .models import User

        try:
            uid = UUID(user_id)
        except (ValueError, TypeError):
            return None
        user = get_session().get(User, uid)
        if user is None or not user.is_active:
            return None
        return user

    @app.errorhandler(400)
    def bad_request(error):
        return render_template("error.html", code=400, message="Bad request."), 400

    @app.errorhandler(403)
    def forbidden(error):
        return (
            render_template(
                "error.html",
                code=403,
                message=getattr(error, "description", "You are not allowed to do that."),
            ),
            403,
        )

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="Not found."), 404

    @app.errorhandler(413)
    def too_large(error):
        return (
            render_template("error.html", code=413, message="That file is larger than 10 MiB."),
            413,
        )

    @app.errorhandler(500)
    def server_error(error):
        app.logger.exception("unhandled error")
        return render_template("error.html", code=500, message="Something went wrong."), 500

    return app
