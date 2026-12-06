"""Dashboard and a small health endpoint for the reverse proxy."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, render_template
from flask_login import current_user, login_required
from sqlalchemy import text

from .db import get_session
from .models import Assignment, Course, Submission
from .security import access_kind, my_course_ids, roles_of

bp = Blueprint("main", __name__)


@bp.get("/")
@login_required
def dashboard():
    session = get_session()
    ids = my_course_ids()
    courses = (
        session.query(Course)
        .filter(Course.course_id.in_(ids), Course.deleted_at.is_(None))
        .order_by(Course.code)
        .all()
        if ids
        else []
    )
    memberships = {course.course_id: access_kind(current_user, course.course_id) for course in courses}

    is_student = "student" in roles_of(current_user)
    due_cards = session.execute(
        text("SELECT count(*) FROM lms.v_due_cards WHERE user_id = :uid"),
        {"uid": current_user.user_id},
    ).scalar_one()

    upcoming = []
    if is_student and ids:
        now = datetime.now(timezone.utc)
        upcoming = (
            session.query(Assignment, Submission)
            .outerjoin(
                Submission,
                (Submission.assignment_id == Assignment.assignment_id)
                & (Submission.student_id == current_user.user_id)
                & (Submission.status != "superseded"),
            )
            .filter(
                Assignment.course_id.in_(ids),
                Assignment.deleted_at.is_(None),
                Assignment.due_at.isnot(None),
                Assignment.due_at >= now,
                Assignment.due_at <= now + timedelta(days=21),
            )
            .order_by(Assignment.due_at)
            .limit(10)
            .all()
        )

    return render_template(
        "dashboard.html",
        courses=courses,
        memberships=memberships,
        due_cards=due_cards,
        upcoming=upcoming,
    )


@bp.get("/healthz")
def healthz():
    try:
        get_session().execute(text("SELECT 1"))
    except Exception:  # pragma: no cover - operational path
        return jsonify(status="error"), 503
    return jsonify(status="ok")
