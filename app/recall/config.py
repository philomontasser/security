import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-insecure-key")

    DATABASE_URL = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg://lms_app:lms_app_dev@127.0.0.1:55432/lms",
    )

    UPLOAD_DIR = Path(os.environ.get("UPLOAD_DIR", BASE_DIR / "var" / "uploads"))

    # 10 MiB, matching the schema and the proposal.
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_REFRESH_EACH_REQUEST = True

    WTF_CSRF_TIME_LIMIT = 8 * 60 * 60

    MFA_ISSUER = "Recall"
    MFA_KEY = os.environ.get("MFA_KEY", "")

    # Every account must enrol MFA. Tests may disable the redirect.
    REQUIRE_MFA = os.environ.get("REQUIRE_MFA", "1") == "1"

    # Display and naive datetime-local inputs are interpreted in this zone.
    TIMEZONE = os.environ.get("TIMEZONE", "UTC")

    # Set to 1 only when Nginx (a trusted single proxy) is in front.
    TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"

    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")

    # Upload allow-list. Extensions are checked, and signatures where a
    # reliable one exists.
    ALLOWED_UPLOADS = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "zip": "application/zip",
        "txt": "text/plain",
        "md": "text/markdown",
        "py": "text/x-python",
        "js": "text/javascript",
        "java": "text/x-java-source",
        "c": "text/x-c",
        "h": "text/x-c",
    }
