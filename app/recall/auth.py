"""Authentication: password login, TOTP challenge, enrolment, password change."""
from __future__ import annotations

from urllib.parse import urlsplit

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func

from . import limiter
from .db import get_session
from .models import User
from .security import (
    audit,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    new_mfa_secret,
    password_problem,
    provisioning_uri,
    roles_of,
    set_actor,
    set_authenticated_session,
    verify_password,
    verify_totp,
)
from .utils import as_uuid

bp = Blueprint("auth", __name__)


def _safe_next() -> str:
    target = request.args.get("next") or request.form.get("next") or ""
    if not target:
        return url_for("main.dashboard")
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not target.startswith("/"):
        return url_for("main.dashboard")
    return target


def _email_key() -> str:
    return (request.form.get("email") or "").strip().lower() or "anonymous"


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("30 per minute")
@limiter.limit("6 per minute", key_func=_email_key)
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if session.get("pending_mfa"):
        return redirect(url_for("auth.mfa"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = (
            get_session()
            .query(User)
            .filter(func.lower(User.email) == email, User.deleted_at.is_(None))
            .one_or_none()
        )

        if user is None or not verify_password(user.password_hash, password):
            audit(
                "auth.login",
                "failure",
                details={"email": email[:254], "reason": "bad_credentials"},
                commit=True,
            )
            flash("Email or password is incorrect.", "error")
            return render_template("login.html", email=email), 401

        if not user.is_active:
            audit(
                "auth.login",
                "failure",
                target_type="users",
                target_id=user.user_id,
                details={"reason": "inactive"},
                commit=True,
            )
            flash("That account is not active. Contact an administrator.", "error")
            return render_template("login.html", email=email), 403

        if user.mfa_enabled:
            if not decrypt_secret(user.mfa_secret_enc):
                audit(
                    "auth.login",
                    "failure",
                    target_type="users",
                    target_id=user.user_id,
                    details={"reason": "mfa_secret_unreadable"},
                    commit=True,
                )
                flash("Multi-factor authentication is misconfigured. Contact an administrator.", "error")
                return render_template("login.html", email=email), 403

            session.clear()
            session["pending_mfa"] = str(user.user_id)
            session["pending_next"] = _safe_next()
            return redirect(url_for("auth.mfa"))

        session.clear()
        login_user(user, remember=False)
        session.permanent = True
        set_authenticated_session(user)
        return redirect(_safe_next())

    return render_template("login.html", email="")


@bp.route("/mfa", methods=["GET", "POST"])
@limiter.limit("12 per minute")
def mfa():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    pending = as_uuid(session.get("pending_mfa"))
    if pending is None:
        return redirect(url_for("auth.login"))

    user = get_session().get(User, pending)
    if user is None or not user.is_active:
        session.clear()
        flash("Sign in again.", "warning")
        return redirect(url_for("auth.login"))

    if request.method == "POST":
        code = request.form.get("code") or ""
        secret = decrypt_secret(user.mfa_secret_enc)
        if not verify_totp(secret, code):
            audit(
                "auth.mfa",
                "failure",
                target_type="users",
                target_id=user.user_id,
                actor_id=user.user_id,
                details={"reason": "bad_code"},
                commit=True,
            )
            flash("That code is not valid. Try the next one.", "error")
            return render_template("mfa.html"), 401

        target = session.get("pending_next") or url_for("main.dashboard")
        session.clear()
        login_user(user, remember=False)
        session.permanent = True
        set_authenticated_session(user)
        return redirect(target if target.startswith("/") else url_for("main.dashboard"))

    return render_template("mfa.html")


@bp.post("/logout")
@login_required
def logout():
    user = current_user
    audit("auth.logout", "success", target_type="users", target_id=user.user_id)
    get_session().commit()
    logout_user()
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/account", methods=["GET"])
@login_required
def account():
    return render_template("account.html", roles=sorted(roles_of(current_user)))


@bp.post("/account/password")
@login_required
def change_password():
    current = request.form.get("current_password") or ""
    new = request.form.get("new_password") or ""
    confirm = request.form.get("confirm_password") or ""

    if not verify_password(current_user.password_hash, current):
        audit("password.change", "failure", details={"reason": "bad_current_password"})
        get_session().commit()
        flash("Your current password is incorrect.", "error")
        return redirect(url_for("auth.account"))

    if new != confirm:
        flash("The new passwords do not match.", "error")
        return redirect(url_for("auth.account"))

    problem = password_problem(new, current_user.email, current_user.display_name)
    if problem:
        flash(problem, "error")
        return redirect(url_for("auth.account"))

    current_user.password_hash = hash_password(new)
    audit("password.change", "success", target_type="users", target_id=current_user.user_id)
    get_session().commit()

    session.clear()
    login_user(current_user, remember=False)
    session.permanent = True
    set_actor(current_user.user_id)
    flash("Password changed. You are still signed in.", "success")
    return redirect(url_for("auth.account"))


@bp.get("/account/mfa")
@login_required
def mfa_setup():
    if current_user.mfa_enabled:
        return render_template("mfa_setup.html", enabled=True)

    secret = decrypt_secret(current_user.mfa_secret_enc)
    if not secret:
        secret = new_mfa_secret()
        current_user.mfa_secret_enc = encrypt_secret(secret)
        get_session().commit()

    return render_template(
        "mfa_setup.html",
        enabled=False,
        secret=secret,
        uri=provisioning_uri(secret, current_user.email),
    )


@bp.post("/account/mfa/enable")
@login_required
def mfa_enable():
    if current_user.mfa_enabled:
        return redirect(url_for("auth.account"))

    secret = decrypt_secret(current_user.mfa_secret_enc)
    code = request.form.get("code") or ""
    if not secret or not verify_totp(secret, code):
        audit("mfa.enable", "failure", details={"reason": "bad_code"})
        get_session().commit()
        flash("Enter the current six-digit code from your authenticator app.", "error")
        return redirect(url_for("auth.mfa_setup"))

    current_user.mfa_enabled = True
    audit("mfa.enable", "success", target_type="users", target_id=current_user.user_id)
    get_session().commit()
    flash("Multi-factor authentication is now required for your account.", "success")
    return redirect(url_for("main.dashboard"))
