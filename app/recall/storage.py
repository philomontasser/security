"""File storage: allow-list, signature check, random keys, private directory."""
from __future__ import annotations

import os
import re
import secrets
from pathlib import Path

from flask import current_app
from werkzeug.datastructures import FileStorage

_SAFE_KEY = re.compile(r"^[a-z]+/[0-9a-f]{32}\.[a-z0-9]{1,8}$")
_TEXT_EXTENSIONS = {"txt", "md", "py", "js", "java", "c", "h"}


class UploadRejected(ValueError):
    pass


def _extension(filename: str) -> str:
    name = Path(filename).name
    if "." not in name:
        raise UploadRejected("Files must have an extension.")
    ext = name.rsplit(".", 1)[1].lower()
    if not re.fullmatch(r"[a-z0-9]{1,8}", ext):
        raise UploadRejected("That file type is not allowed.")
    return ext


def _clean_name(filename: str) -> str:
    name = Path(filename or "").name.strip()
    if not name or name in {".", ".."}:
        raise UploadRejected("Choose a file.")
    if any(ord(ch) < 32 for ch in name):
        raise UploadRejected("The file name contains control characters.")
    if name.startswith("."):
        raise UploadRejected("Hidden files are not accepted.")
    if len(name) > 255:
        raise UploadRejected("The file name is too long.")
    return name


def _sniff(ext: str, data: bytes) -> None:
    if ext == "pdf":
        if not data.startswith(b"%PDF-"):
            raise UploadRejected("That file is not a valid PDF.")
        return
    if ext in {"docx", "pptx", "zip"}:
        if not data.startswith(b"PK\x03\x04"):
            raise UploadRejected("That file is not a valid Office or ZIP archive.")
        return
    if ext in _TEXT_EXTENSIONS:
        if b"\x00" in data[:4096]:
            raise UploadRejected("That file does not look like text.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise UploadRejected("Text files must be UTF-8.") from exc
        return


def save_upload(file: FileStorage | None, subdir: str) -> dict:
    if file is None or not getattr(file, "filename", None):
        raise UploadRejected("Choose a file.")

    allowed = current_app.config["ALLOWED_UPLOADS"]
    original_name = _clean_name(file.filename)
    ext = _extension(original_name)
    if ext not in allowed:
        raise UploadRejected(f".{ext} files are not allowed.")

    limit = int(current_app.config["MAX_CONTENT_LENGTH"])
    data = file.stream.read(limit + 1)
    if not data:
        raise UploadRejected("The file is empty.")
    if len(data) > limit:
        raise UploadRejected("Files must be 10 MiB or smaller.")

    _sniff(ext, data)

    key = f"{subdir}/{secrets.token_hex(16)}.{ext}"
    target = path_for(key)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".part")
    with open(temp, "wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, target)
    try:
        os.chmod(target, 0o640)
    except OSError:
        pass

    return {
        "storage_key": key,
        "original_name": original_name,
        "mime_type": allowed[ext],
        "size_bytes": len(data),
    }


def path_for(key: str) -> Path:
    if not _SAFE_KEY.fullmatch(key or ""):
        raise UploadRejected("Invalid storage key.")
    root = Path(current_app.config["UPLOAD_DIR"]).resolve()
    target = (root / key).resolve()
    if root not in target.parents:
        raise UploadRejected("Invalid storage key.")
    return target


def delete_stored(key: str) -> None:
    try:
        target = path_for(key)
    except UploadRejected:
        return
    try:
        target.unlink(missing_ok=True)
    except OSError:
        current_app.logger.warning("could not remove stored file %s", key)


def human_size(value: int | None) -> str:
    if not value:
        return "0 B"
    size = float(value)
    for unit in ("B", "KiB", "MiB"):
        if size < 1024 or unit == "MiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} MiB"
