"""Course materials: upload, authorised download, soft delete."""
from __future__ import annotations

from datetime import datetime, timezone

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    request,
    send_file,
    url_for,
)
from flask_login import current_user, login_required

from .db import get_session
from .models import Material
from .security import access_kind, audit, deny, require_course_access
from .storage import UploadRejected, delete_stored, human_size, path_for, save_upload
from .utils import as_uuid

bp = Blueprint("materials", __name__)
bp.add_app_template_filter(human_size, "filesize")


@bp.post("/courses/<course_id>/materials")
@login_required
def upload(course_id):
    require_course_access(course_id, staff=True)
    try:
        meta = save_upload(request.files.get("file"), "materials")
    except UploadRejected as exc:
        flash(str(exc), "error")
        return redirect(url_for("courses.detail", course_id=course_id))

    material = Material(
        course_id=g.course.course_id,
        uploader_id=current_user.user_id,
        **meta,
    )
    session = get_session()
    session.add(material)
    try:
        session.flush()
        audit(
            "material.uploaded",
            "success",
            target_type="materials",
            target_id=material.material_id,
            details={"course_id": g.course.course_id, "name": meta["original_name"]},
        )
        session.commit()
    except Exception:
        session.rollback()
        delete_stored(meta["storage_key"])
        current_app.logger.exception("material upload failed")
        flash("The material could not be saved.", "error")
        return redirect(url_for("courses.detail", course_id=course_id))

    flash(f"Uploaded {meta['original_name']}.", "success")
    return redirect(url_for("courses.detail", course_id=course_id))


@bp.get("/materials/<material_id>/download")
@login_required
def download(material_id):
    uid = as_uuid(material_id)
    material = get_session().get(Material, uid) if uid else None
    if material is None or material.deleted_at is not None:
        abort(404)
    if access_kind(current_user, material.course_id) is None:
        deny("You do not have access to that file.")

    try:
        target = path_for(material.storage_key)
    except UploadRejected:
        abort(404)
    if not target.is_file():
        abort(404)

    audit(
        "material.downloaded",
        "success",
        target_type="materials",
        target_id=material.material_id,
        details={"course_id": material.course_id},
        commit=True,
    )
    return send_file(
        target,
        mimetype=material.mime_type,
        as_attachment=True,
        download_name=material.original_name,
        conditional=True,
    )


@bp.post("/materials/<material_id>/delete")
@login_required
def delete(material_id):
    uid = as_uuid(material_id)
    material = get_session().get(Material, uid) if uid else None
    if material is None or material.deleted_at is not None:
        abort(404)
    require_course_access(material.course_id, staff=True)

    material.deleted_at = datetime.now(timezone.utc)
    audit(
        "material.deleted",
        "success",
        target_type="materials",
        target_id=material.material_id,
        details={"course_id": material.course_id, "name": material.original_name},
    )
    get_session().commit()
    flash("Material removed. The record and file are retained for audit.", "success")
    return redirect(url_for("courses.detail", course_id=material.course_id))
