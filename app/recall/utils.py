"""Small request/parsing helpers shared by the blueprints."""
from __future__ import annotations

from uuid import UUID

from flask import request


def as_uuid(value) -> UUID | None:
    if isinstance(value, UUID):
        return value
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError):
        return None


def field(name: str, *, max_length: int = 255, required: bool = True) -> str | None:
    value = (request.form.get(name) or "").strip()
    if not value:
        return None if not required else ""
    return value[:max_length]


def checkbox(name: str) -> bool:
    return (request.form.get(name) or "").lower() in {"1", "true", "on", "yes"}


def score_field(name: str = "score") -> float | None:
    raw = (request.form.get(name) or "").strip().replace("%", "")
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    if value < 0 or value > 100:
        return None
    return round(value, 2)
