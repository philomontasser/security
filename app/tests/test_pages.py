from __future__ import annotations

from uuid import UUID

import pytest

from recall.db import get_session
from recall.models import Assignment, Course, Deck, Flashcard

from .conftest import login, make_course, make_user


@pytest.fixture
def site(app):
    admin = make_user(app, "admin@example.test", "system_administrator")
    lecturer = make_user(app, "lecturer@example.test", "lecturer")
    assistant = make_user(app, "assistant@example.test", "teaching_assistant")
    student = make_user(app, "student@example.test", "student")
    auditor = make_user(app, "auditor@example.test", "security_auditor")
    manager = make_user(app, "manager@example.test", "academic_manager")
    course = make_course(
        app,
        lecturer_id=lecturer,
        assistant_id=assistant,
        student_ids=[student],
    )

    with app.app_context():
        session = get_session()
        deck = Deck(course_id=UUID(course), creator_id=UUID(lecturer), name="Deck")
        session.add(deck)
        session.flush()
        card = Flashcard(deck_id=deck.deck_id, prompt="Prompt", answer="Answer")
        session.add(card)
        assignment = Assignment(
            course_id=UUID(course), creator_id=UUID(lecturer), title="Coursework"
        )
        session.add(assignment)
        session.commit()
        return {
            "admin": admin,
            "lecturer": lecturer,
            "student": student,
            "auditor": auditor,
            "manager": manager,
            "course": course,
            "deck": str(deck.deck_id),
            "assignment": str(assignment.assignment_id),
        }


def check(client, paths):
    for path in paths:
        response = client.get(path)
        assert response.status_code == 200, f"{path} returned {response.status_code}"


def switch(client, email: str) -> None:
    client.post("/logout")
    login(client, email)


def test_admin_pages_render(client, site):
    switch(client, "admin@example.test")
    check(
        client,
        [
            "/admin",
            "/admin/users",
            "/admin/users/new",
            f"/admin/users/{site['admin']}",
            "/admin/departments",
            "/admin/courses",
            f"/admin/courses/{site['course']}",
            "/audit",
            "/account",
        ],
    )


def test_staff_pages_render(client, site):
    switch(client, "lecturer@example.test")
    check(
        client,
        [
            "/courses",
            f"/courses/{site['course']}",
            f"/courses/{site['course']}/roster",
            f"/courses/{site['course']}/gradebook",
            f"/courses/{site['course']}/assignments/new",
            f"/assignments/{site['assignment']}",
            f"/decks/{site['deck']}",
            f"/decks/{site['deck']}/review",
        ],
    )


def test_student_pages_render_and_are_restricted(client, site):
    switch(client, "student@example.test")
    check(
        client,
        [
            "/courses",
            f"/courses/{site['course']}",
            f"/assignments/{site['assignment']}",
            f"/decks/{site['deck']}",
            f"/decks/{site['deck']}/review",
            "/account",
        ],
    )
    assert client.get("/admin").status_code == 403
    assert client.get("/audit").status_code == 403


def test_oversight_and_auditor_limits(client, site):
    switch(client, "manager@example.test")
    assert client.get(f"/courses/{site['course']}").status_code == 200
    assert client.get(f"/courses/{site['course']}/gradebook").status_code == 200
    assert client.get("/admin/courses").status_code == 200
    assert client.get("/admin/users").status_code == 403

    switch(client, "auditor@example.test")
    assert client.get("/audit").status_code == 200
    assert client.get("/admin").status_code == 200
    assert client.get(f"/courses/{site['course']}").status_code == 403


def test_unknown_or_malformed_records_render_the_error_page(client, site):
    switch(client, "lecturer@example.test")
    for path in (
        "/courses/not-a-uuid",
        "/decks/not-a-uuid",
        "/assignments/not-a-uuid",
        "/materials/not-a-uuid/download",
    ):
        response = client.get(path)
        assert response.status_code == 404
        assert b"Not found" in response.data
