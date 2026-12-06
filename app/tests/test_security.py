from __future__ import annotations

import pyotp
from sqlalchemy import text

from recall import create_app
from recall.db import get_session
from recall.models import AuditLog
from recall.security import hash_password, verify_password

from .conftest import DEFAULT_PASSWORD, login, make_user


def test_passwords_use_argon2id():
    digest = hash_password(DEFAULT_PASSWORD)
    assert digest.startswith("$argon2id$")
    assert DEFAULT_PASSWORD not in digest
    assert verify_password(digest, DEFAULT_PASSWORD)
    assert not verify_password(digest, "wrong password")


def test_unauthenticated_redirects_to_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_failed_login_is_audited(client, app):
    make_user(app, "student@example.test", "student")

    response = client.post(
        "/login",
        data={"email": "student@example.test", "password": "definitely-wrong"},
    )
    assert response.status_code == 401

    with app.app_context():
        entry = (
            get_session()
            .query(AuditLog)
            .filter(AuditLog.event_type == "auth.login")
            .one()
        )
        assert entry.outcome == "failure"
        assert entry.details["reason"] == "bad_credentials"
        assert entry.actor_user_id is None


def test_successful_login_starts_a_session(client, app):
    make_user(app, "student@example.test", "student")
    response = login(client, "student@example.test")
    assert response.status_code == 200
    assert b"Dashboard" in response.data

    dashboard = client.get("/")
    assert dashboard.status_code == 200

    with app.app_context():
        entry = (
            get_session()
            .query(AuditLog)
            .filter(AuditLog.event_type == "auth.login")
            .one()
        )
        assert entry.outcome == "success"
        assert entry.actor_user_id is not None


def test_mfa_challenge_is_required_when_enrolled(client, app):
    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    make_user(app, "mfa@example.test", "student", mfa=True, mfa_secret=secret)

    response = client.post(
        "/login", data={"email": "mfa@example.test", "password": DEFAULT_PASSWORD}
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/mfa")

    assert client.get("/mfa").status_code == 200
    wrong = client.post("/mfa", data={"code": "000000"})
    assert wrong.status_code == 401

    good = client.post("/mfa", data={"code": pyotp.TOTP(secret).now()})
    assert good.status_code == 302
    assert client.get("/").status_code == 200


def test_enrolment_is_forced_before_anything_else(client, app):
    app.config["REQUIRE_MFA"] = True
    make_user(app, "new@example.test", "student")

    response = client.post(
        "/login",
        data={"email": "new@example.test", "password": DEFAULT_PASSWORD},
        follow_redirects=True,
    )
    assert response.request.path == "/account/mfa"
    assert b"Set up two-step verification" in response.data

    blocked = client.get("/courses")
    assert blocked.status_code == 302
    assert blocked.headers["Location"].endswith("/account/mfa")


def test_mfa_enrolment_confirms_a_real_code(client, app):
    app.config["REQUIRE_MFA"] = True
    make_user(app, "enrol@example.test", "student")
    login(client, "enrol@example.test")

    page = client.get("/account/mfa")
    assert page.status_code == 200

    with app.app_context():
        from recall.models import User

        user = get_session().query(User).filter(User.email == "enrol@example.test").one()
        from recall.security import decrypt_secret

        secret = decrypt_secret(user.mfa_secret_enc)
        assert secret

    response = client.post(
        "/account/mfa/enable", data={"code": pyotp.TOTP(secret).now()}, follow_redirects=True
    )
    assert response.status_code == 200
    assert b"now required" in response.data

    with app.app_context():
        from recall.models import User

        user = get_session().query(User).filter(User.email == "enrol@example.test").one()
        assert user.mfa_enabled is True


def test_csrf_protection_rejects_a_tokenless_post(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
            "SECRET_KEY": "csrf-test",
            "SESSION_COOKIE_SECURE": False,
            "UPLOAD_DIR": str(tmp_path),
        }
    )
    try:
        response = app.test_client().post(
            "/login", data={"email": "a@b.test", "password": "whatever"}
        )
        assert response.status_code == 400
    finally:
        app.extensions["engine"].dispose()


def test_csrf_accepts_a_valid_token(tmp_path, app):
    import re

    make_user(app, "csrf@example.test", "student")
    csrf_app = create_app(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": True,
            "RATELIMIT_ENABLED": False,
            "REQUIRE_MFA": False,
            "SECRET_KEY": "csrf-test",
            "DATABASE_URL": app.config["DATABASE_URL"],
            "UPLOAD_DIR": str(tmp_path),
        }
    )
    try:
        client = csrf_app.test_client()
        page = client.get("/login")
        token = re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode()
        response = client.post(
            "/login",
            data={
                "csrf_token": token,
                "email": "csrf@example.test",
                "password": DEFAULT_PASSWORD,
            },
        )
        assert response.status_code == 302
    finally:
        csrf_app.extensions["engine"].dispose()


def test_security_headers_are_present(client):
    response = client.get("/login")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["Cache-Control"] == "no-store"


def test_student_cannot_read_the_audit_trail(client, app):
    make_user(app, "student@example.test", "student")
    login(client, "student@example.test")

    response = client.get("/audit")
    assert response.status_code == 403

    with app.app_context():
        entry = (
            get_session()
            .query(AuditLog)
            .filter(AuditLog.event_type == "access.denied")
            .one()
        )
        assert entry.outcome == "denied"
        assert entry.details["path"] == "/audit"


def test_auditor_can_read_the_audit_trail(client, app):
    make_user(app, "auditor@example.test", "security_auditor")
    login(client, "auditor@example.test")
    response = client.get("/audit")
    assert response.status_code == 200
    assert b"Audit trail" in response.data
