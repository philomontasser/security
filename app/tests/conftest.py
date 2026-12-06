from __future__ import annotations

import os
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, text

from recall import create_app
from recall.db import get_session
from recall.models import (
    Course,
    CourseStaff,
    Department,
    Enrollment,
    Role,
    User,
    UserRole,
)
from recall.security import encrypt_secret, hash_password

ADMIN_DATABASE_URL = os.environ.get(
    "ADMIN_DATABASE_URL",
    "postgresql+psycopg://postgres:postgres@127.0.0.1:55432/lms",
)
APP_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://lms_app:lms_app_dev@127.0.0.1:55432/lms",
)
DEFAULT_PASSWORD = "CorrectHorse!123"


@pytest.fixture(scope="session")
def admin_engine():
    engine = create_engine(ADMIN_DATABASE_URL, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def clean_db(admin_engine):
    with admin_engine.begin() as connection:
        connection.execute(text("SET LOCAL lms.audit_maintenance = 'on'"))
        connection.execute(
            text(
                "TRUNCATE lms.users, lms.departments, lms.courses, lms.decks, "
                "lms.flashcards, lms.assignments, lms.materials CASCADE"
            )
        )
    yield


@pytest.fixture
def app(tmp_path: Path, clean_db):
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    application = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "RATELIMIT_ENABLED": False,
            "REQUIRE_MFA": False,
            "SECRET_KEY": "test-secret-key",
            "MFA_KEY": Fernet.generate_key().decode(),
            "SESSION_COOKIE_SECURE": False,
            "DATABASE_URL": APP_DATABASE_URL,
            "UPLOAD_DIR": str(uploads),
            "TIMEZONE": "UTC",
        }
    )
    yield application
    application.extensions["engine"].dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def make_user(
    app,
    email: str,
    roles: str | list[str],
    *,
    password: str = DEFAULT_PASSWORD,
    display_name: str | None = None,
    mfa: bool = False,
    mfa_secret: str | None = None,
) -> str:
    if isinstance(roles, str):
        roles = [roles]
    with app.app_context():
        session = get_session()
        user = User(
            email=email.lower(),
            display_name=display_name or email.split("@")[0].replace(".", " ").title(),
            password_hash=hash_password(password),
            status="active",
        )
        session.add(user)
        session.flush()
        for name in roles:
            role = session.query(Role).filter(Role.role_name == name).one()
            session.add(
                UserRole(user_id=user.user_id, role_id=role.role_id, assigned_by=user.user_id)
            )
        if mfa:
            user.mfa_enabled = True
            user.mfa_secret_enc = encrypt_secret(
                mfa_secret or "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
            )
        session.commit()
        return str(user.user_id)


def make_course(
    app,
    *,
    lecturer_id: str,
    assistant_id: str | None = None,
    student_ids: list[str] | None = None,
    code: str = "KH6000CMD",
) -> str:
    with app.app_context():
        session = get_session()
        department = Department(name=f"Dept {code}")
        session.add(department)
        session.flush()
        course = Course(department_id=department.department_id, code=code, title="Security")
        session.add(course)
        session.flush()
        session.add(
            CourseStaff(
                course_id=course.course_id,
                user_id=lecturer_id,
                staff_role="lecturer",
            )
        )
        if assistant_id:
            session.add(
                CourseStaff(
                    course_id=course.course_id,
                    user_id=assistant_id,
                    staff_role="teaching_assistant",
                )
            )
        for student_id in student_ids or []:
            session.add(Enrollment(course_id=course.course_id, student_id=student_id))
        session.commit()
        return str(course.course_id)


def login(client, email: str, password: str = DEFAULT_PASSWORD, *, follow=True):
    return client.post(
        "/login",
        data={"email": email, "password": password},
        follow_redirects=follow,
    )
