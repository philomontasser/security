"""Course overview, roster and gradebook."""
from __future__ import annotations

from flask import Blueprint, abort, g, render_template
from flask_login import current_user, login_required
from sqlalchemy import text

from .db import get_session
from .models import Assignment, Course, Deck, Grade, Material, Submission
from .security import access_kind, my_course_ids, require_course_access

bp = Blueprint("courses", __name__, url_prefix="/courses")


@bp.get("")
@login_required
def index():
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
    return render_template(
        "courses.html",
        courses=courses,
        memberships={c.course_id: access_kind(current_user, c.course_id) for c in courses},
    )


@bp.get("/<course_id>")
@login_required
def detail(course_id):
    kind = require_course_access(course_id)
    session = get_session()
    course = g.course
    materials = (
        session.query(Material)
        .filter(Material.course_id == course.course_id, Material.deleted_at.is_(None))
        .order_by(Material.created_at.desc())
        .all()
    )
    assignments = (
        session.query(Assignment)
        .filter(Assignment.course_id == course.course_id, Assignment.deleted_at.is_(None))
        .order_by(Assignment.due_at.is_(None), Assignment.due_at, Assignment.created_at.desc())
        .all()
    )
    decks = (
        session.query(Deck)
        .filter(Deck.course_id == course.course_id, Deck.deleted_at.is_(None))
        .order_by(Deck.name)
        .all()
    )

    my_submissions = {}
    my_grades = {}
    if kind == "student":
        rows = (
            session.query(Submission)
            .filter(
                Submission.student_id == current_user.user_id,
                Submission.assignment_id.in_([a.assignment_id for a in assignments] or [None]),
                Submission.status != "superseded",
            )
            .all()
        )
        my_submissions = {row.assignment_id: row for row in rows}
        if rows:
            grades = (
                session.query(Grade)
                .filter(Grade.submission_id.in_([row.submission_id for row in rows]))
                .all()
            )
            my_grades = {grade.submission_id: grade for grade in grades}

    return render_template(
        "course.html",
        course=course,
        kind=kind,
        materials=materials,
        assignments=assignments,
        decks=decks,
        my_submissions=my_submissions,
        my_grades=my_grades,
    )


@bp.get("/<course_id>/roster")
@login_required
def roster(course_id):
    kind = require_course_access(course_id)
    if kind == "student":
        abort(403)
    rows = get_session().execute(
        text(
            "SELECT user_id, display_name, email, member_role, membership_status, joined_at "
            "FROM lms.v_course_roster WHERE course_id = :cid "
            "ORDER BY member_role, display_name"
        ),
        {"cid": g.course.course_id},
    ).mappings()
    return render_template("roster.html", course=g.course, kind=kind, rows=list(rows))


@bp.get("/<course_id>/gradebook")
@login_required
def gradebook(course_id):
    kind = require_course_access(course_id)
    if kind == "student":
        abort(403)
    rows = get_session().execute(
        text(
            "SELECT * FROM lms.v_gradebook WHERE course_id = :cid "
            "ORDER BY assignment_title, student_name"
        ),
        {"cid": g.course.course_id},
    ).mappings()
    assignments = (
        get_session()
        .query(Assignment)
        .filter(
            Assignment.course_id == g.course.course_id,
            Assignment.deleted_at.is_(None),
        )
        .order_by(Assignment.title)
        .all()
    )
    return render_template(
        "gradebook.html",
        course=g.course,
        kind=kind,
        rows=list(rows),
        assignments=assignments,
    )
