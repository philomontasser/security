"""Operational commands: schema check, first administrator, demo data."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import click
from flask import current_app
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from .db import get_session
from .models import (
    Assignment,
    Course,
    CourseStaff,
    Deck,
    Department,
    Enrollment,
    Flashcard,
    Role,
    User,
    UserRole,
)
from .security import (
    SYSTEM_ADMINISTRATOR,
    audit,
    hash_password,
    password_problem,
)

REQUIRED_TABLES = {
    "users",
    "roles",
    "user_roles",
    "departments",
    "courses",
    "course_staff",
    "enrollments",
    "decks",
    "flashcards",
    "card_progress",
    "review_history",
    "materials",
    "assignments",
    "submissions",
    "grades",
    "audit_logs",
}


def register_cli(app) -> None:
    @app.cli.command("init-db")
    def init_db():
        """Check that the database schema is installed and reachable."""
        session = get_session()
        try:
            rows = session.execute(
                text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'lms'"
                )
            ).scalars()
            found = set(rows)
        except Exception as exc:  # pragma: no cover - operational path
            raise click.ClickException(f"cannot read the database: {exc}") from exc

        missing = REQUIRED_TABLES - found
        if missing:
            raise click.ClickException(
                "the lms schema is incomplete; run db/install.sql first "
                f"(missing: {', '.join(sorted(missing))})"
            )

        roles = session.execute(text("SELECT count(*) FROM lms.roles")).scalar_one()
        click.echo(f"schema ok: {len(found)} tables, {roles} roles")
        if roles != 8:
            click.echo("warning: expected the eight approved roles", err=True)

    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt="Display name")
    @click.password_option("--password", prompt="Password")
    def create_admin(email: str, name: str, password: str):
        """Create the first system administrator (MFA is enrolled at first login)."""
        email = email.strip().lower()
        name = name.strip()
        problem = password_problem(password, email, name)
        if problem:
            raise click.ClickException(problem)
        if "@" not in email:
            raise click.ClickException("enter a valid email address")

        session = get_session()
        if session.query(User).filter(User.email == email).one_or_none():
            raise click.ClickException("an account with that email already exists")

        role = session.query(Role).filter(Role.role_name == SYSTEM_ADMINISTRATOR).one_or_none()
        if role is None:
            raise click.ClickException("roles are not seeded; run db/install.sql first")

        user = User(
            email=email,
            display_name=name,
            password_hash=hash_password(password),
            status="active",
        )
        session.add(user)
        try:
            session.flush()
            session.add(UserRole(user_id=user.user_id, role_id=role.role_id))
            audit(
                "account.created",
                "success",
                target_type="users",
                target_id=user.user_id,
                details={"email": email, "roles": [SYSTEM_ADMINISTRATOR], "source": "cli"},
            )
            session.commit()
        except IntegrityError as exc:
            session.rollback()
            raise click.ClickException(f"could not create the account: {exc}") from exc

        click.echo(f"created {email}")
        click.echo("sign in, then enrol an authenticator app when prompted")

    @app.cli.command("seed-demo")
    @click.option("--password", default="RecallDemo!2026", show_default=True)
    def seed_demo(password: str):
        """Create a small course with a lecturer, assistant, students and content."""
        session = get_session()
        admin = (
            session.query(User)
            .join(UserRole, UserRole.user_id == User.user_id)
            .join(Role, Role.role_id == UserRole.role_id)
            .filter(Role.role_name == SYSTEM_ADMINISTRATOR)
            .first()
        )
        if admin is None:
            raise click.ClickException("create a system administrator first")

        roles = {role.role_name: role for role in session.query(Role)}

        def person(email: str, name: str, role_name: str) -> User:
            user = session.query(User).filter(User.email == email).one_or_none()
            if user is None:
                user = User(
                    email=email,
                    display_name=name,
                    password_hash=hash_password(password),
                    status="active",
                )
                session.add(user)
                session.flush()
            if role_name not in {
                r[0]
                for r in session.query(Role.role_name)
                .join(UserRole, UserRole.role_id == Role.role_id)
                .filter(UserRole.user_id == user.user_id)
            }:
                session.add(
                    UserRole(
                        user_id=user.user_id,
                        role_id=roles[role_name].role_id,
                        assigned_by=admin.user_id,
                    )
                )
                session.flush()
            return user

        department = (
            session.query(Department).filter(Department.name == "Computer Science").one_or_none()
        )
        if department is None:
            department = Department(name="Computer Science")
            session.add(department)
            session.flush()

        course = session.query(Course).filter(Course.code == "KH6000CMD").one_or_none()
        if course is None:
            course = Course(
                department_id=department.department_id,
                code="KH6000CMD",
                title="Security",
            )
            session.add(course)
            session.flush()

        lecturer = person("lecturer@recall.local", "Dr Ada Lecturer", "lecturer")
        assistant = person("assistant@recall.local", "Sam Assistant", "teaching_assistant")
        student_a = person("student.a@recall.local", "Amina Student", "student")
        student_b = person("student.b@recall.local", "Ben Student", "student")

        for user, staff_role in ((lecturer, "lecturer"), (assistant, "teaching_assistant")):
            if not session.get(CourseStaff, (course.course_id, user.user_id)):
                session.add(
                    CourseStaff(
                        course_id=course.course_id, user_id=user.user_id, staff_role=staff_role
                    )
                )
        for student in (student_a, student_b):
            if not (
                session.query(Enrollment)
                .filter(
                    Enrollment.course_id == course.course_id,
                    Enrollment.student_id == student.user_id,
                )
                .one_or_none()
            ):
                session.add(
                    Enrollment(course_id=course.course_id, student_id=student.user_id)
                )
        session.flush()

        deck = session.query(Deck).filter(Deck.course_id == course.course_id).first()
        if deck is None:
            deck = Deck(
                course_id=course.course_id,
                creator_id=lecturer.user_id,
                name="Week 1 — Threat modelling",
                description="Starter deck for the demo course.",
            )
            session.add(deck)
            session.flush()
            session.add_all(
                [
                    Flashcard(
                        deck_id=deck.deck_id,
                        prompt="What does STRIDE stand for?",
                        answer="Spoofing, Tampering, Repudiation, Information disclosure, "
                        "Denial of service, Elevation of privilege.",
                    ),
                    Flashcard(
                        deck_id=deck.deck_id,
                        prompt="What is the principle of least privilege?",
                        answer="Every subject should have only the rights it needs, for only "
                        "as long as it needs them.",
                    ),
                ]
            )

        if not session.query(Assignment).filter(Assignment.course_id == course.course_id).first():
            session.add(
                Assignment(
                    course_id=course.course_id,
                    creator_id=lecturer.user_id,
                    title="Threat model a login form",
                    instructions="Submit a one-page STRIDE analysis of a university login page.",
                    due_at=datetime.now(timezone.utc) + timedelta(days=7),
                    allow_resubmission=True,
                )
            )

        audit(
            "demo.seeded",
            "success",
            target_type="courses",
            target_id=course.course_id,
            details={"by": admin.user_id},
        )
        session.commit()

        click.echo("demo data ready")
        click.echo(f"course:   {course.code} - {course.title}")
        click.echo("accounts (password shown once):")
        for email in (
            "lecturer@recall.local",
            "assistant@recall.local",
            "student.a@recall.local",
            "student.b@recall.local",
        ):
            click.echo(f"  {email} / {password}")

    @app.cli.command("check-config")
    def check_config():
        """Warn about development defaults that must not reach the VM."""
        problems = []
        secret = current_app.config["SECRET_KEY"]
        if secret.startswith("dev-only") or "replace-with" in secret or len(secret) < 32:
            problems.append("SECRET_KEY is missing, too short, or still an example value")
        if not current_app.config.get("MFA_KEY"):
            problems.append("MFA_KEY is absent (derived from SECRET_KEY)")
        if not current_app.config.get("SESSION_COOKIE_SECURE"):
            problems.append("SESSION_COOKIE_SECURE is 0 (fine for local HTTP only)")
        if "change-me" in current_app.config["DATABASE_URL"] or "replace-with" in current_app.config["DATABASE_URL"]:
            problems.append("DATABASE_URL still contains an example password")
        if current_app.config.get("TRUST_PROXY") is False:
            problems.append("TRUST_PROXY is 0 (set to 1 only behind Nginx)")

        session = get_session()
        try:
            superuser = session.execute(
                text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
            ).scalar_one_or_none()
        except Exception as exc:  # pragma: no cover - operational path
            raise click.ClickException(f"database unreachable: {exc}") from exc
        if superuser:
            problems.append("the application is connected as a superuser")

        if not problems:
            click.echo("configuration looks production-ready")
            return
        for problem in problems:
            click.echo(f"warning: {problem}", err=True)
