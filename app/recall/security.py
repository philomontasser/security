"""Password, MFA, authorisation and audit helpers.

The database remains the final authority: triggers reject actions that bypass
the rules here. This module makes the application behave consistently with it.
"""
from __future__ import annotations

import base64
import hashlib
import re
from datetime import datetime, timezone
from functools import wraps
from uuid import UUID

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from flask import (
    abort,
    current_app,
    flash,
    g,
    has_request_context,
    redirect,
    request,
    url_for,
)
from flask_login import current_user, login_required

from .db import get_session
from .models import AuditLog, CourseStaff, Enrollment, Role, UserRole

PASSWORD_MIN = 12
PASSWORD_MAX = 256

STUDENT = "student"
LECTURER = "lecturer"
TEACHING_ASSISTANT = "teaching_assistant"
ACADEMIC_MANAGER = "academic_manager"
STUDENT_ADMINISTRATION = "student_administration"
IT_ADMINISTRATOR = "it_administrator"
SECURITY_AUDITOR = "security_auditor"
SYSTEM_ADMINISTRATOR = "system_administrator"

ALL_ROLES = (
    STUDENT,
    LECTURER,
    TEACHING_ASSISTANT,
    ACADEMIC_MANAGER,
    STUDENT_ADMINISTRATION,
    IT_ADMINISTRATOR,
    SECURITY_AUDITOR,
    SYSTEM_ADMINISTRATOR,
)

STAFF_ROLES = frozenset({LECTURER, TEACHING_ASSISTANT})
ACCOUNT_ADMIN_ROLES = frozenset({SYSTEM_ADMINISTRATOR, IT_ADMINISTRATOR})
COURSE_ADMIN_ROLES = frozenset(
    {SYSTEM_ADMINISTRATOR, ACADEMIC_MANAGER, STUDENT_ADMINISTRATION}
)
OVERSIGHT_ROLES = frozenset({ACADEMIC_MANAGER, STUDENT_ADMINISTRATION})
AUDIT_ROLES = frozenset({SECURITY_AUDITOR, SYSTEM_ADMINISTRATOR})

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False


def password_problem(password: str, email: str = "", display_name: str = "") -> str | None:
    if len(password) < PASSWORD_MIN:
        return f"Use at least {PASSWORD_MIN} characters."
    if len(password) > PASSWORD_MAX:
        return f"Use at most {PASSWORD_MAX} characters."
    lowered = password.lower()
    if email and lowered == email.lower():
        return "The password cannot be your email address."
    if display_name and lowered == display_name.lower():
        return "The password cannot be your name."
    return None


# ---------------------------------------------------------------------------
# MFA
# ---------------------------------------------------------------------------
def _fernet() -> Fernet:
    configured = current_app.config.get("MFA_KEY") or ""
    if configured:
        key = configured.encode()
    else:
        digest = hashlib.sha256(current_app.config["SECRET_KEY"].encode()).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_secret(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return None


def new_mfa_secret() -> str:
    return pyotp.random_base32()


def provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(
        name=email, issuer_name=current_app.config.get("MFA_ISSUER", "Recall")
    )


def verify_totp(secret: str | None, code: str | None) -> bool:
    if not secret or not code:
        return False
    code = code.strip().replace(" ", "")
    if not re.fullmatch(r"\d{6}", code):
        return False
    return pyotp.TOTP(secret).verify(code, valid_window=1)


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------
def roles_of(user) -> set[str]:
    if user is None or not getattr(user, "is_authenticated", False):
        return set()
    cache = getattr(g, "roles_cache", None)
    if cache is None:
        cache = g.roles_cache = {}
    key = getattr(user, "user_id", None)
    if key in cache:
        return cache[key]
    rows = (
        get_session()
        .query(Role.role_name)
        .join(UserRole, UserRole.role_id == Role.role_id)
        .filter(UserRole.user_id == user.user_id)
        .all()
    )
    cache[key] = {row[0] for row in rows}
    return cache[key]


def has_role(*names: str) -> bool:
    return bool(roles_of(current_user) & set(names))


def roles_required(*names: str):
    def decorator(fn):
        @login_required
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not has_role(*names):
                deny("Your role does not allow that.")
            return fn(*args, **kwargs)

        return wrapper

    return decorator


# ---------------------------------------------------------------------------
# Course membership
# ---------------------------------------------------------------------------
def course_staff_role(user_id: UUID, course_id: UUID) -> str | None:
    row = (
        get_session()
        .query(CourseStaff.staff_role)
        .filter(
            CourseStaff.user_id == user_id,
            CourseStaff.course_id == course_id,
        )
        .one_or_none()
    )
    return row[0] if row else None


def is_enrolled(user_id: UUID, course_id: UUID) -> bool:
    return (
        get_session()
        .query(Enrollment.enrollment_id)
        .filter(
            Enrollment.student_id == user_id,
            Enrollment.course_id == course_id,
            Enrollment.status.in_(("active", "completed")),
        )
        .first()
        is not None
    )


def access_kind(user, course_id: UUID) -> str | None:
    """Return 'staff', 'student', 'oversight' or None."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    if course_staff_role(user.user_id, course_id):
        return "staff"
    if is_enrolled(user.user_id, course_id):
        return "student"
    if roles_of(user) & OVERSIGHT_ROLES:
        return "oversight"
    return None


def require_course_access(course_id: str | UUID, *, staff: bool = False) -> str:
    from .models import Course
    from .utils import as_uuid

    uid = as_uuid(course_id) if not isinstance(course_id, UUID) else course_id
    if uid is None:
        abort(404)
    course = get_session().get(Course, uid)
    if course is None or course.deleted_at is not None:
        abort(404)

    kind = access_kind(current_user, uid)
    if kind is None or (staff and kind != "staff"):
        deny("You do not have access to that course.")
    g.course = course
    g.course_access = kind
    return kind


def my_course_ids() -> list[UUID]:
    """Course ids the current user may list."""
    user = current_user
    ids: set[UUID] = set()
    session = get_session()
    for (course_id,) in session.query(CourseStaff.course_id).filter(
        CourseStaff.user_id == user.user_id
    ):
        ids.add(course_id)
    for (course_id,) in session.query(Enrollment.course_id).filter(
        Enrollment.student_id == user.user_id,
        Enrollment.status.in_(("active", "completed")),
    ):
        ids.add(course_id)
    if roles_of(user) & OVERSIGHT_ROLES:
        from .models import Course

        for (course_id,) in session.query(Course.course_id).filter(Course.deleted_at.is_(None)):
            ids.add(course_id)
    return list(ids)


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------
def _ip() -> str | None:
    if not has_request_context():
        return None
    return request.remote_addr or None


def audit(
    event_type: str,
    outcome: str,
    *,
    target_type: str | None = None,
    target_id: str | None = None,
    details: dict | None = None,
    actor_id: UUID | None = None,
    commit: bool = False,
) -> None:
    session = get_session()
    if actor_id is None and has_request_context():
        if getattr(current_user, "is_authenticated", False):
            actor_id = current_user.user_id
    if details is not None:
        details = _json_safe(details)
    if target_type is not None and target_id is not None:
        target_type = target_type[:60]
        target_id = str(target_id)[:120]
    else:
        target_type = target_id = None
    session.add(
        AuditLog(
            actor_user_id=actor_id,
            event_type=event_type[:80],
            target_type=target_type,
            target_id=target_id,
            outcome=outcome,
            source_ip=_ip(),
            details=details,
        )
    )
    if commit:
        session.commit()


def _json_safe(value):
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def deny(message: str = "You are not allowed to do that."):
    audit("access.denied", "denied", details={"path": request.path, "method": request.method})
    get_session().commit()
    abort(403, description=message)


# ---------------------------------------------------------------------------
# App wiring
# ---------------------------------------------------------------------------
def init_app(app) -> None:
    @app.before_request
    def _actor_and_mfa():
        if request.endpoint == "static":
            return None
        if current_user.is_authenticated:
            set_actor(current_user.user_id)

            allowed = {
                "auth.logout",
                "auth.mfa_setup",
                "auth.mfa_enable",
            }
            if (
                current_app.config.get("REQUIRE_MFA", True)
                and not current_user.mfa_enabled
                and request.endpoint not in allowed
                and request.endpoint != "static"
            ):
                return redirect(url_for("auth.mfa_setup"))
        return None

    @app.after_request
    def _headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
        )
        if current_app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.context_processor
    def _helpers():
        return {
            "has_role": has_role,
            "roles_of": roles_of,
            "STAFF_ROLES": STAFF_ROLES,
            "COURSE_ADMIN_ROLES": COURSE_ADMIN_ROLES,
        }


def set_actor(user_id: UUID) -> None:
    g.actor_user_id = str(user_id)
    session = get_session()
    from sqlalchemy import text

    session.execute(
        text("SELECT set_config('lms.actor_user_id', :actor, true)"),
        {"actor": str(user_id)},
    )


def set_authenticated_session(user) -> None:
    """Record a successful authentication without leaking the previous session."""
    session = get_session()
    set_actor(user.user_id)
    audit(
        "auth.login",
        "success",
        target_type="users",
        target_id=user.user_id,
        details={"mfa": bool(user.mfa_enabled)},
    )
    session.commit()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def flash_problem(message: str) -> None:
    flash(message, "error")
