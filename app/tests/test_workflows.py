from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
from uuid import UUID

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from recall.db import get_session
from recall.models import (
    Assignment,
    AuditLog,
    CardProgress,
    Deck,
    Flashcard,
    Grade,
    Material,
    ReviewHistory,
    Submission,
)

from .conftest import DEFAULT_PASSWORD, login, make_course, make_user


@pytest.fixture
def world(app):
    lecturer = make_user(app, "lecturer@example.test", "lecturer", display_name="Dr Lecturer")
    assistant = make_user(app, "assistant@example.test", "teaching_assistant")
    student_a = make_user(app, "a@example.test", "student", display_name="Amina")
    student_b = make_user(app, "b@example.test", "student", display_name="Ben")
    outsider = make_user(app, "c@example.test", "student", display_name="Cleo")
    course = make_course(
        app,
        lecturer_id=lecturer,
        assistant_id=assistant,
        student_ids=[student_a, student_b],
    )
    return {
        "lecturer": lecturer,
        "assistant": assistant,
        "student_a": student_a,
        "student_b": student_b,
        "outsider": outsider,
        "course": course,
    }


def switch(client, email: str) -> None:
    client.post("/logout")
    response = login(client, email)
    assert response.status_code == 200


def make_assignment(
    app,
    course_id: str,
    lecturer_id: str,
    *,
    allow_resubmission: bool = True,
    due_at: datetime | None = None,
) -> str:
    with app.app_context():
        session = get_session()
        assignment = Assignment(
            course_id=course_id,
            creator_id=lecturer_id,
            title="Threat model",
            instructions="One page.",
            due_at=due_at,
            allow_resubmission=allow_resubmission,
        )
        session.add(assignment)
        session.commit()
        return str(assignment.assignment_id)


def upload_pdf(client, url: str, filename: str = "work.pdf", payload: bytes = b"%PDF-1.4 test"):
    return client.post(
        url,
        data={"file": (BytesIO(payload), filename)},
        content_type="multipart/form-data",
        follow_redirects=True,
    )


def test_course_access_is_scoped_to_membership(client, app, world):
    switch(client, "lecturer@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 200

    switch(client, "a@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 200

    switch(client, "c@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 403

    # System administrators manage accounts; they do not inherit academic access.
    make_user(app, "sysadmin@example.test", "system_administrator")
    switch(client, "sysadmin@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 403


def test_student_work_is_private_and_students_cannot_grade(client, app, world):
    assignment_id = make_assignment(app, world["course"], world["lecturer"])

    switch(client, "a@example.test")
    response = upload_pdf(client, f"/assignments/{assignment_id}/submit")
    assert response.status_code == 200
    assert b"Submitted" in response.data

    with app.app_context():
        submission = get_session().query(Submission).one()
        submission_id = str(submission.submission_id)
        assert submission.status == "submitted"
        assert submission.submitted_at is not None

    switch(client, "b@example.test")
    page = client.get(f"/assignments/{assignment_id}")
    assert page.status_code == 200
    assert b"work.pdf" not in page.data
    assert client.get(f"/submissions/{submission_id}/download").status_code == 403
    assert (
        client.post(f"/submissions/{submission_id}/grade", data={"score": "90"}).status_code
        == 403
    )

    with app.app_context():
        assert get_session().query(Grade).count() == 0


def test_teaching_assistant_grades_and_regrade_updates_in_place(client, app, world):
    assignment_id = make_assignment(app, world["course"], world["lecturer"])

    switch(client, "a@example.test")
    upload_pdf(client, f"/assignments/{assignment_id}/submit")
    with app.app_context():
        submission_id = str(get_session().query(Submission).one().submission_id)

    switch(client, "assistant@example.test")
    first = client.post(f"/submissions/{submission_id}/grade", data={"score": "87.5"})
    assert first.status_code == 302

    with app.app_context():
        grade = get_session().query(Grade).one()
        grade_id = grade.grade_id
        assert str(grade.score) == "87.50"
        assert grade.grader_id == UUID(world["assistant"])

    second = client.post(
        f"/submissions/{submission_id}/grade",
        data={"score": "92.25", "feedback": "Stronger second pass."},
    )
    assert second.status_code == 302

    with app.app_context():
        session = get_session()
        assert session.query(Grade).count() == 1
        grade = session.query(Grade).one()
        assert grade.grade_id == grade_id
        assert str(grade.score) == "92.25"
        assert grade.feedback == "Stronger second pass."

        events = (
            session.query(AuditLog)
            .filter(AuditLog.event_type.in_(("grade.created", "grade.updated")))
            .order_by(AuditLog.created_at)
            .all()
        )
        assert [event.event_type for event in events] == ["grade.created", "grade.updated"]
        assert events[-1].details["previous_score"] == 87.5


def test_scores_outside_0_to_100_are_rejected(client, app, world):
    assignment_id = make_assignment(app, world["course"], world["lecturer"])
    switch(client, "a@example.test")
    upload_pdf(client, f"/assignments/{assignment_id}/submit")
    with app.app_context():
        submission_id = str(get_session().query(Submission).one().submission_id)

    switch(client, "lecturer@example.test")
    response = client.post(
        f"/submissions/{submission_id}/grade", data={"score": "120"}, follow_redirects=True
    )
    assert response.status_code == 200
    assert b"between 0 and 100" in response.data

    with app.app_context():
        assert get_session().query(Grade).count() == 0


def test_resubmission_keeps_every_attempt_and_supersedes_the_old_one(client, app, world):
    assignment_id = make_assignment(app, world["course"], world["lecturer"], allow_resubmission=True)

    switch(client, "a@example.test")
    upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="first.pdf")
    upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="second.pdf")

    with app.app_context():
        session = get_session()
        attempts = session.query(Submission).order_by(Submission.submitted_at).all()
        assert len(attempts) == 2
        assert attempts[0].status == "superseded"
        assert attempts[1].status == "submitted"
        assert attempts[0].submitted_at is not None
        assert attempts[1].submitted_at is not None

        live = attempts[1]
        # Grading a superseded attempt is refused.
        superseded_id = str(attempts[0].submission_id)
        live_id = str(live.submission_id)

    switch(client, "lecturer@example.test")
    refused = client.post(
        f"/submissions/{superseded_id}/grade", data={"score": "50"}, follow_redirects=True
    )
    assert b"superseded" in refused.data
    accepted = client.post(f"/submissions/{live_id}/grade", data={"score": "50.5"})
    assert accepted.status_code == 302


def test_resubmission_can_be_disallowed(client, app, world):
    assignment_id = make_assignment(
        app, world["course"], world["lecturer"], allow_resubmission=False
    )
    switch(client, "a@example.test")
    upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="first.pdf")
    response = upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="second.pdf")
    assert b"not accepted" in response.data

    with app.app_context():
        assert get_session().query(Submission).count() == 1


def test_upload_allow_list_signature_and_soft_delete(client, app, world):
    switch(client, "lecturer@example.test")
    url = f"/courses/{world['course']}/materials"

    blocked = upload_pdf(client, url, filename="malware.exe", payload=b"MZ\x90\x00")
    assert b"not allowed" in blocked.data

    fake = upload_pdf(client, url, filename="fake.pdf", payload=b"not a pdf")
    assert b"not a valid PDF" in fake.data

    with app.app_context():
        assert get_session().query(Material).count() == 0

    good = upload_pdf(client, url, filename="notes.pdf", payload=b"%PDF-1.7\nhello")
    assert b"Uploaded notes.pdf" in good.data

    with app.app_context():
        material = get_session().query(Material).one()
        material_id = str(material.material_id)
        storage_key = material.storage_key
        assert material.size_bytes > 0

    assert client.get(f"/materials/{material_id}/download").status_code == 200

    switch(client, "c@example.test")
    assert client.get(f"/materials/{material_id}/download").status_code == 403

    switch(client, "lecturer@example.test")
    removed = client.post(f"/materials/{material_id}/delete", follow_redirects=True)
    assert b"Material removed" in removed.data
    assert client.get(f"/materials/{material_id}/download").status_code == 404

    with app.app_context():
        material = get_session().get(Material, UUID(material_id))
        assert material.deleted_at is not None
        assert storage_key  # bytes are retained for the retention period


def test_flashcard_review_updates_schedule_and_history(client, app, world):
    with app.app_context():
        session = get_session()
        deck = Deck(
            course_id=UUID(world["course"]),
            creator_id=UUID(world["lecturer"]),
            name="Week 1",
        )
        session.add(deck)
        session.flush()
        card = Flashcard(deck_id=deck.deck_id, prompt="What is STRIDE?", answer="A threat model.")
        session.add(card)
        session.commit()
        deck_id = str(deck.deck_id)
        card_id = card.flashcard_id

    switch(client, "a@example.test")
    first = client.post(f"/decks/{deck_id}/review", data={"flashcard_id": str(card_id), "rating": "5"})
    assert first.status_code == 302
    second = client.post(f"/decks/{deck_id}/review", data={"flashcard_id": str(card_id), "rating": "4"})
    assert second.status_code == 302

    with app.app_context():
        session = get_session()
        progress = session.query(CardProgress).one()
        assert progress.repetition_count == 2
        assert progress.interval_days == 6
        assert progress.due_at > datetime.now(timezone.utc)
        assert session.query(ReviewHistory).count() == 2


def test_roster_and_gradebook_are_staff_functions(client, app, world):
    switch(client, "a@example.test")
    assert client.get(f"/courses/{world['course']}/roster").status_code == 403
    assert client.get(f"/courses/{world['course']}/gradebook").status_code == 403

    switch(client, "assistant@example.test")
    assert client.get(f"/courses/{world['course']}/roster").status_code == 200
    assert client.get(f"/courses/{world['course']}/gradebook").status_code == 200

    make_user(app, "manager@example.test", "academic_manager")
    switch(client, "manager@example.test")
    assert client.get(f"/courses/{world['course']}/roster").status_code == 200


def test_audit_trail_cannot_be_rewritten_by_the_app_role(app):
    with app.app_context():
        session = get_session()
        session.add(
            AuditLog(event_type="test.event", outcome="success", details={"k": "v"})
        )
        session.commit()

        with pytest.raises(DBAPIError):
            session.execute(text("UPDATE lms.audit_logs SET outcome = 'failure'"))
        session.rollback()

        with pytest.raises(DBAPIError):
            session.execute(text("DELETE FROM lms.audit_logs"))
        session.rollback()


def test_teaching_assistant_is_confined_to_assigned_courses(client, app, world):
    other_lecturer = make_user(app, "other.lecturer@example.test", "lecturer")
    other_course = make_course(
        app, lecturer_id=other_lecturer, code="OTHER01"
    )

    switch(client, "assistant@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 200
    assert client.get(f"/courses/{world['course']}/gradebook").status_code == 200
    assert client.get(f"/courses/{other_course}").status_code == 403
    assert client.get(f"/courses/{other_course}/gradebook").status_code == 403


def test_lecturer_cannot_open_another_lecturers_course(client, app, world):
    other_lecturer = make_user(app, "other.lecturer@example.test", "lecturer")
    other_course = make_course(
        app, lecturer_id=other_lecturer, code="OTHER02"
    )

    switch(client, "lecturer@example.test")
    assert client.get(f"/courses/{world['course']}").status_code == 200
    assert client.get(f"/courses/{other_course}").status_code == 403


def test_security_auditor_is_read_only(client, app, world):
    make_user(app, "auditor@example.test", "security_auditor")
    switch(client, "auditor@example.test")

    assert client.get("/audit").status_code == 200
    # No account, course or enrolment changes.
    assert (
        client.post(
            "/admin/users/new",
            data={
                "email": "planted@example.test",
                "display_name": "Planted",
                "password": "CorrectHorse!123",
                "role": "student",
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/admin/courses",
            data={"code": "HACK01", "title": "Planted", "department_id": "x"},
        ).status_code
        == 403
    )
    assert (
        client.post(f"/admin/courses/{world['course']}/enroll", data={}).status_code
        == 403
    )

    with app.app_context():
        session = get_session()
        from recall.models import Course, User

        assert session.query(User).filter(User.email == "planted@example.test").count() == 0
        assert session.query(Course).filter(Course.code == "HACK01").count() == 0


def test_resubmission_after_the_deadline_is_refused(client, app, world):
    assignment_id = make_assignment(
        app,
        world["course"],
        world["lecturer"],
        allow_resubmission=True,
        due_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    switch(client, "a@example.test")
    first = upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="first.pdf")
    assert b"marked late" in first.data

    second = upload_pdf(client, f"/assignments/{assignment_id}/submit", filename="second.pdf")
    assert b"closed after the deadline" in second.data

    with app.app_context():
        assert get_session().query(Submission).count() == 1


def test_deadline_in_the_past_marks_a_submission_late(client, app, world):
    assignment_id = make_assignment(
        app,
        world["course"],
        world["lecturer"],
        due_at=datetime.now(timezone.utc) - timedelta(days=1),
    )
    switch(client, "a@example.test")
    upload_pdf(client, f"/assignments/{assignment_id}/submit")

    with app.app_context():
        assert get_session().query(Submission).one().status == "late"
