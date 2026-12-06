"""Assignments, submissions and grading."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.exc import DBAPIError

from .db import get_session
from .models import Assignment, Grade, Submission, User
from .security import access_kind, audit, deny, require_course_access
from .storage import UploadRejected, delete_stored, path_for, save_upload
from .utils import as_uuid, checkbox, field, score_field

bp = Blueprint("assignments", __name__)


def _parse_due(raw: str | None) -> datetime | None:
    if not raw:
        return None
    value = datetime.fromisoformat(raw)
    if value.tzinfo is None:
        value = value.replace(tzinfo=ZoneInfo(current_app.config["TIMEZONE"]))
    return value.astimezone(timezone.utc)


def _assignment_or_404(assignment_id) -> Assignment:
    uid = as_uuid(assignment_id)
    assignment = get_session().get(Assignment, uid) if uid else None
    if assignment is None or assignment.deleted_at is not None:
        abort(404)
    return assignment


def _submission_or_404(submission_id) -> Submission:
    uid = as_uuid(submission_id)
    submission = get_session().get(Submission, uid) if uid else None
    if submission is None:
        abort(404)
    return submission


@bp.route("/courses/<course_id>/assignments/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    require_course_access(course_id, staff=True)
    course = g.course

    if request.method == "POST":
        title = field("title", max_length=160)
        instructions = field("instructions", max_length=20000, required=False)
        allow_resubmission = checkbox("allow_resubmission")
        try:
            due_at = _parse_due((request.form.get("due_at") or "").strip() or None)
        except ValueError:
            flash("The due date is not a valid date and time.", "error")
            return render_template("assignment_new.html", course=course), 400

        if not title:
            flash("A title is required.", "error")
            return render_template("assignment_new.html", course=course), 400

        assignment = Assignment(
            course_id=course.course_id,
            creator_id=current_user.user_id,
            title=title,
            instructions=instructions,
            due_at=due_at,
            allow_resubmission=allow_resubmission,
        )
        session = get_session()
        session.add(assignment)
        session.flush()
        audit(
            "assignment.created",
            "success",
            target_type="assignments",
            target_id=assignment.assignment_id,
            details={"course_id": course.course_id, "title": title},
        )
        session.commit()
        flash("Assignment created.", "success")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    return render_template("assignment_new.html", course=course)


@bp.get("/assignments/<assignment_id>")
@login_required
def detail(assignment_id):
    assignment = _assignment_or_404(assignment_id)
    kind = access_kind(current_user, assignment.course_id)
    if kind is None:
        deny("You do not have access to that assignment.")

    session = get_session()
    query = (
        session.query(Submission, User)
        .join(User, User.user_id == Submission.student_id)
        .filter(Submission.assignment_id == assignment.assignment_id)
    )
    if kind == "student":
        query = query.filter(Submission.student_id == current_user.user_id)
    submissions = query.order_by(User.display_name, Submission.submitted_at.desc()).all()

    grades = {}
    ids = [submission.submission_id for submission, _ in submissions]
    if ids:
        for grade in session.query(Grade).filter(Grade.submission_id.in_(ids)):
            grades[grade.submission_id] = grade

    live_submission = next(
        (submission for submission, _ in submissions if submission.status != "superseded"),
        None,
    )
    return render_template(
        "assignment.html",
        assignment=assignment,
        kind=kind,
        submissions=submissions,
        grades=grades,
        live_submission=live_submission,
        live_grade=grades.get(live_submission.submission_id) if live_submission else None,
    )


@bp.post("/assignments/<assignment_id>/submit")
@login_required
def submit(assignment_id):
    assignment = _assignment_or_404(assignment_id)
    kind = access_kind(current_user, assignment.course_id)
    if kind != "student":
        deny("Only students enrolled on the course may submit.")

    session = get_session()
    live = (
        session.query(Submission.submission_id)
        .filter(
            Submission.assignment_id == assignment.assignment_id,
            Submission.student_id == current_user.user_id,
            Submission.status != "superseded",
        )
        .first()
    )
    if (
        live is not None
        and assignment.due_at is not None
        and assignment.due_at <= datetime.now(timezone.utc)
    ):
        flash("Resubmissions are closed after the deadline.", "error")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    try:
        meta = save_upload(request.files.get("file"), "submissions")
    except UploadRejected as exc:
        flash(str(exc), "error")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    submission = Submission(
        assignment_id=assignment.assignment_id,
        student_id=current_user.user_id,
        **meta,
    )
    session.add(submission)
    try:
        session.flush()
        session.refresh(submission)
    except DBAPIError as exc:
        session.rollback()
        delete_stored(meta["storage_key"])
        current_app.logger.info("submission rejected: %s", exc)
        flash(
            "That submission was not accepted. The assignment may not allow "
            "resubmission, or you may no longer be enrolled.",
            "error",
        )
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    audit(
        "submission.created",
        "success",
        target_type="submissions",
        target_id=submission.submission_id,
        details={
            "assignment_id": assignment.assignment_id,
            "status": submission.status,
            "name": meta["original_name"],
        },
    )
    session.commit()
    flash(
        "Submitted." if submission.status == "submitted" else "Submitted (marked late).",
        "success",
    )
    return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))


@bp.post("/submissions/<submission_id>/grade")
@login_required
def grade(submission_id):
    submission = _submission_or_404(submission_id)
    assignment = get_session().get(Assignment, submission.assignment_id)
    if assignment is None:
        abort(404)
    require_course_access(assignment.course_id, staff=True)

    if submission.status == "superseded":
        flash("That attempt has been superseded and cannot be graded.", "error")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    score = score_field("score")
    if score is None:
        flash("Enter a score between 0 and 100.", "error")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    feedback = field("feedback", max_length=5000, required=False)
    session = get_session()
    existing = (
        session.query(Grade).filter(Grade.submission_id == submission.submission_id).one_or_none()
    )
    if existing is None:
        existing = Grade(
            submission_id=submission.submission_id,
            grader_id=current_user.user_id,
            score=Decimal(str(score)),
            feedback=feedback,
        )
        session.add(existing)
    else:
        existing.score = Decimal(str(score))
        existing.feedback = feedback
        existing.grader_id = current_user.user_id
        existing.graded_at = datetime.now(timezone.utc)

    try:
        session.commit()
    except DBAPIError as exc:
        session.rollback()
        current_app.logger.info("grade rejected: %s", exc)
        flash("The grade could not be saved.", "error")
        return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))

    flash("Grade saved.", "success")
    return redirect(url_for("assignments.detail", assignment_id=assignment.assignment_id))


@bp.get("/submissions/<submission_id>/download")
@login_required
def download(submission_id):
    submission = _submission_or_404(submission_id)
    assignment = get_session().get(Assignment, submission.assignment_id)
    if assignment is None:
        abort(404)

    kind = access_kind(current_user, assignment.course_id)
    owner = submission.student_id == current_user.user_id
    if kind is None or (kind == "student" and not owner):
        deny("You do not have access to that submission.")
    if kind == "student" and submission.status == "superseded":
        # Own history remains visible to the student.
        pass

    try:
        target = path_for(submission.storage_key)
    except UploadRejected:
        abort(404)
    if not target.is_file():
        abort(404)

    audit(
        "submission.downloaded",
        "success",
        target_type="submissions",
        target_id=submission.submission_id,
        details={"assignment_id": assignment.assignment_id},
        commit=True,
    )
    return send_file(
        target,
        mimetype=submission.mime_type,
        as_attachment=True,
        download_name=submission.original_name,
        conditional=True,
    )


@bp.post("/assignments/<assignment_id>/delete")
@login_required
def delete(assignment_id):
    assignment = _assignment_or_404(assignment_id)
    require_course_access(assignment.course_id, staff=True)
    assignment.deleted_at = datetime.now(timezone.utc)
    audit(
        "assignment.deleted",
        "success",
        target_type="assignments",
        target_id=assignment.assignment_id,
        details={"course_id": assignment.course_id, "title": assignment.title},
    )
    get_session().commit()
    flash("Assignment removed. Existing submissions are retained.", "success")
    return redirect(url_for("courses.detail", course_id=assignment.course_id))
