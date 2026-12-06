"""Read-only audit trail."""
from __future__ import annotations

from flask import Blueprint, render_template, request
from flask_login import login_required

from .db import get_session
from .models import AuditLog, User
from .security import AUDIT_ROLES, roles_required
from .utils import as_uuid

bp = Blueprint("audit", __name__)


@bp.get("/audit")
@roles_required(*AUDIT_ROLES)
def index():
    session = get_session()
    event = (request.args.get("event") or "").strip()
    outcome = (request.args.get("outcome") or "").strip()
    actor = (request.args.get("actor") or "").strip()

    query = session.query(AuditLog, User).outerjoin(
        User, User.user_id == AuditLog.actor_user_id
    )
    if event:
        query = query.filter(AuditLog.event_type.ilike(f"%{event}%"))
    if outcome in {"success", "failure", "denied"}:
        query = query.filter(AuditLog.outcome == outcome)
    if actor:
        actor_id = as_uuid(actor)
        if actor_id is not None:
            query = query.filter(AuditLog.actor_user_id == actor_id)
        else:
            actor = ""

    rows = query.order_by(AuditLog.created_at.desc()).limit(200).all()
    return render_template(
        "audit.html",
        rows=rows,
        event=event,
        outcome=outcome,
        actor=actor,
    )
