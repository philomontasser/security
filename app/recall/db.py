from __future__ import annotations

from flask import current_app, g, has_app_context
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker


def init_app(app):
    engine = create_engine(
        app.config["DATABASE_URL"],
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )
    app.extensions["engine"] = engine
    app.extensions["session_factory"] = sessionmaker(bind=engine, expire_on_commit=False)

    @app.teardown_appcontext
    def _close_session(exc=None):
        session = g.pop("db_session", None)
        if session is not None:
            if exc is not None:
                session.rollback()
            session.close()


def get_session() -> Session:
    if "db_session" not in g:
        g.db_session = current_app.extensions["session_factory"]()
    return g.db_session


@event.listens_for(Session, "after_begin")
def _stamp_actor(session, transaction, connection):
    """Apply the request actor to every transaction the database sees.

    ``SET LOCAL`` is transaction-scoped, so pooled connections cannot leak one
    user's identity into another request.
    """
    if not has_app_context():
        return
    actor = g.get("actor_user_id")
    if actor:
        connection.execute(
            text("SELECT set_config('lms.actor_user_id', :actor, true)"),
            {"actor": str(actor)},
        )
