"""Administration: accounts, roles, departments, courses, enrolment."""
from __future__ import annotations

import re

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from .db import get_session
from .models import (
    Course,
    CourseStaff,
    Department,
    Enrollment,
    Role,
    User,
    UserRole,
)
from .security import (
    ACCOUNT_ADMIN_ROLES,
    ALL_ROLES,
    AUDIT_ROLES,
    COURSE_ADMIN_ROLES,
    STAFF_ROLES,
    SYSTEM_ADMINISTRATOR,
    audit,
    deny,
    hash_password,
    password_problem,
    roles_of,
)
from .utils import as_uuid, field

bp = Blueprint("admin", __name__, url_prefix="/admin")

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _require_any(*roles: str) -> None:
    if not (roles_of(current_user) & set(roles)):
        deny("That administration area is not available to your role.")


def _user_or_404(user_id) -> User:
    user = get_session().get(User, as_uuid(user_id))
    if user is None or user.deleted_at is not None:
        abort(404)
    return user


def _role_rows() -> list[Role]:
    return get_session().query(Role).order_by(Role.role_name).all()


def _system_admin_count() -> int:
    return (
        get_session()
        .query(UserRole.user_id)
        .join(Role, Role.role_id == UserRole.role_id)
        .filter(Role.role_name == SYSTEM_ADMINISTRATOR)
        .count()
    )


@bp.get("")
@login_required
def index():
    _require_any(*(ACCOUNT_ADMIN_ROLES | COURSE_ADMIN_ROLES | AUDIT_ROLES))
    return render_template(
        "admin.html",
        can_manage_users=bool(roles_of(current_user) & ACCOUNT_ADMIN_ROLES),
        can_manage_courses=bool(roles_of(current_user) & COURSE_ADMIN_ROLES),
        can_audit=bool(roles_of(current_user) & AUDIT_ROLES),
    )


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------
@bp.get("/users")
@login_required
def users():
    _require_any(*ACCOUNT_ADMIN_ROLES)
    session = get_session()
    people = session.query(User).filter(User.deleted_at.is_(None)).order_by(User.display_name).all()
    role_map: dict = {}
    for user_id, role_name in (
        session.query(UserRole.user_id, Role.role_name)
        .join(Role, Role.role_id == UserRole.role_id)
        .all()
    ):
        role_map.setdefault(user_id, []).append(role_name)
    return render_template("admin_users.html", people=people, role_map=role_map)


@bp.route("/users/new", methods=["GET", "POST"])
@login_required
def user_new():
    _require_any(*ACCOUNT_ADMIN_ROLES)
    can_assign = SYSTEM_ADMINISTRATOR in roles_of(current_user)
    roles = _role_rows()

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        display_name = field("display_name", max_length=120)
        password = request.form.get("password") or ""
        selected = set(request.form.getlist("roles")) if can_assign else set()

        if not _EMAIL.fullmatch(email) or len(email) > 254:
            flash("Enter a valid email address.", "error")
            return render_template("user_new.html", roles=roles, can_assign=can_assign), 400
        if not display_name:
            flash("A display name is required.", "error")
            return render_template("user_new.html", roles=roles, can_assign=can_assign), 400
        problem = password_problem(password, email, display_name)
        if problem:
            flash(problem, "error")
            return render_template("user_new.html", roles=roles, can_assign=can_assign), 400
        if selected - set(ALL_ROLES):
            abort(400)

        session = get_session()
        user = User(
            email=email,
            display_name=display_name,
            password_hash=hash_password(password),
            status="active",
        )
        session.add(user)
        try:
            session.flush()
            if selected:
                role_ids = {
                    role.role_name: role.role_id
                    for role in session.query(Role).filter(Role.role_name.in_(selected))
                }
                for name in sorted(selected):
                    session.add(
                        UserRole(
                            user_id=user.user_id,
                            role_id=role_ids[name],
                            assigned_by=current_user.user_id,
                        )
                    )
            audit(
                "account.created",
                "success",
                target_type="users",
                target_id=user.user_id,
                details={"email": email, "roles": sorted(selected)},
            )
            session.commit()
        except IntegrityError:
            session.rollback()
            flash("An account with that email already exists.", "error")
            return render_template("user_new.html", roles=roles, can_assign=can_assign), 409

        flash(f"Account created for {email}.", "success")
        return redirect(url_for("admin.user_detail", user_id=user.user_id))

    return render_template("user_new.html", roles=roles, can_assign=can_assign)


@bp.get("/users/<user_id>")
@login_required
def user_detail(user_id):
    _require_any(*ACCOUNT_ADMIN_ROLES)
    user = _user_or_404(user_id)
    assigned = set(roles_of(user))
    return render_template(
        "user_detail.html",
        person=user,
        assigned=assigned,
        roles=_role_rows(),
        can_assign=SYSTEM_ADMINISTRATOR in roles_of(current_user),
        is_self=user.user_id == current_user.user_id,
    )


@bp.post("/users/<user_id>/roles")
@login_required
def user_roles(user_id):
    if SYSTEM_ADMINISTRATOR not in roles_of(current_user):
        deny("Only a system administrator may change role membership.")
    user = _user_or_404(user_id)
    session = get_session()

    wanted = set(request.form.getlist("roles"))
    if wanted - set(ALL_ROLES):
        abort(400)

    current = set(roles_of(user))
    removing = current - wanted
    adding = wanted - current

    if SYSTEM_ADMINISTRATOR in removing:
        if user.user_id == current_user.user_id:
            flash("You cannot remove your own system administrator role.", "error")
            return redirect(url_for("admin.user_detail", user_id=user.user_id))
        if _system_admin_count() <= 1:
            flash("At least one system administrator must remain.", "error")
            return redirect(url_for("admin.user_detail", user_id=user.user_id))

    # Course staffing depends on these roles; do not orphan it silently.
    for role_name in removing & STAFF_ROLES:
        in_use = (
            session.query(CourseStaff.course_id)
            .filter(CourseStaff.user_id == user.user_id, CourseStaff.staff_role == role_name)
            .count()
        )
        if in_use:
            flash(
                f"Remove this user from course staff as {role_name} before removing the role.",
                "error",
            )
            return redirect(url_for("admin.user_detail", user_id=user.user_id))

    roles = {role.role_name: role for role in session.query(Role)}
    for name in removing:
        session.query(UserRole).filter(
            UserRole.user_id == user.user_id,
            UserRole.role_id == roles[name].role_id,
        ).delete(synchronize_session=False)
    for name in adding:
        session.add(
            UserRole(
                user_id=user.user_id,
                role_id=roles[name].role_id,
                assigned_by=current_user.user_id,
            )
        )

    audit(
        "account.roles_changed",
        "success",
        target_type="users",
        target_id=user.user_id,
        details={"added": sorted(adding), "removed": sorted(removing)},
    )
    session.commit()
    flash("Roles updated.", "success")
    return redirect(url_for("admin.user_detail", user_id=user.user_id))


@bp.post("/users/<user_id>/status")
@login_required
def user_status(user_id):
    _require_any(*ACCOUNT_ADMIN_ROLES)
    user = _user_or_404(user_id)
    if user.user_id == current_user.user_id:
        flash("You cannot disable your own account.", "error")
        return redirect(url_for("admin.user_detail", user_id=user.user_id))

    target = "disabled" if user.status == "active" else "active"
    if target == "disabled" and SYSTEM_ADMINISTRATOR in roles_of(user):
        if _system_admin_count() <= 1:
            flash("At least one system administrator must remain active.", "error")
            return redirect(url_for("admin.user_detail", user_id=user.user_id))

    user.status = target
    audit(
        "account.status_changed",
        "success",
        target_type="users",
        target_id=user.user_id,
        details={"status": target},
    )
    get_session().commit()
    flash(f"Account {target}.", "success")
    return redirect(url_for("admin.user_detail", user_id=user.user_id))


@bp.post("/users/<user_id>/password")
@login_required
def user_password(user_id):
    _require_any(*ACCOUNT_ADMIN_ROLES)
    user = _user_or_404(user_id)
    password = request.form.get("password") or ""
    problem = password_problem(password, user.email, user.display_name)
    if problem:
        flash(problem, "error")
        return redirect(url_for("admin.user_detail", user_id=user.user_id))

    user.password_hash = hash_password(password)
    audit(
        "account.password_reset",
        "success",
        target_type="users",
        target_id=user.user_id,
        details={"by": current_user.user_id},
    )
    get_session().commit()
    flash("Password reset. Give the new password to the account holder.", "success")
    return redirect(url_for("admin.user_detail", user_id=user.user_id))


@bp.post("/users/<user_id>/mfa-reset")
@login_required
def user_mfa_reset(user_id):
    _require_any(*ACCOUNT_ADMIN_ROLES)
    user = _user_or_404(user_id)
    if user.user_id == current_user.user_id:
        flash("Use your own account page to manage your authenticator.", "error")
        return redirect(url_for("admin.user_detail", user_id=user.user_id))

    user.mfa_enabled = False
    user.mfa_secret_enc = None
    audit(
        "account.mfa_reset",
        "success",
        target_type="users",
        target_id=user.user_id,
        details={"by": current_user.user_id},
    )
    get_session().commit()
    flash("Authenticator reset. The user must enrol again at next sign-in.", "success")
    return redirect(url_for("admin.user_detail", user_id=user.user_id))


# ---------------------------------------------------------------------------
# Departments and courses
# ---------------------------------------------------------------------------
@bp.route("/departments", methods=["GET", "POST"])
@login_required
def departments():
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()

    if request.method == "POST":
        name = field("name", max_length=120)
        if not name:
            flash("A department name is required.", "error")
        else:
            department = Department(name=name)
            session.add(department)
            try:
                session.flush()
                audit(
                    "department.created",
                    "success",
                    target_type="departments",
                    target_id=department.department_id,
                    details={"name": name},
                )
                session.commit()
                flash("Department created.", "success")
            except IntegrityError:
                session.rollback()
                flash("That department already exists.", "error")
        return redirect(url_for("admin.departments"))

    rows = (
        session.query(Department)
        .filter(Department.deleted_at.is_(None))
        .order_by(Department.name)
        .all()
    )
    return render_template("departments.html", departments=rows)


@bp.route("/courses", methods=["GET", "POST"])
@login_required
def admin_courses():
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()

    if request.method == "POST":
        code = (request.form.get("code") or "").strip().upper()
        title = field("title", max_length=160)
        department_id = as_uuid(request.form.get("department_id"))
        department = session.get(Department, department_id) if department_id else None
        if not code or not re.fullmatch(r"[A-Z0-9][A-Z0-9 _-]{0,29}", code):
            flash("Use an uppercase course code such as KH6000CMD.", "error")
        elif not title:
            flash("A course title is required.", "error")
        elif department is None or department.deleted_at is not None:
            flash("Choose a department.", "error")
        else:
            course = Course(department_id=department.department_id, code=code, title=title)
            session.add(course)
            try:
                session.flush()
                audit(
                    "course.created",
                    "success",
                    target_type="courses",
                    target_id=course.course_id,
                    details={"code": code, "title": title},
                )
                session.commit()
                flash("Course created.", "success")
                return redirect(url_for("admin.course_detail", course_id=course.course_id))
            except IntegrityError:
                session.rollback()
                flash("That course code is already in use.", "error")
        return redirect(url_for("admin.admin_courses"))

    courses = (
        session.query(Course, Department)
        .join(Department, Department.department_id == Course.department_id)
        .filter(Course.deleted_at.is_(None))
        .order_by(Course.code)
        .all()
    )
    departments = (
        session.query(Department)
        .filter(Department.deleted_at.is_(None))
        .order_by(Department.name)
        .all()
    )
    return render_template("admin_courses.html", courses=courses, departments=departments)


@bp.get("/courses/<course_id>")
@login_required
def course_detail(course_id):
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()
    course = session.get(Course, as_uuid(course_id))
    if course is None or course.deleted_at is not None:
        abort(404)

    staff = (
        session.query(CourseStaff, User)
        .join(User, User.user_id == CourseStaff.user_id)
        .filter(CourseStaff.course_id == course.course_id)
        .order_by(CourseStaff.staff_role, User.display_name)
        .all()
    )
    students = (
        session.query(Enrollment, User)
        .join(User, User.user_id == Enrollment.student_id)
        .filter(Enrollment.course_id == course.course_id)
        .order_by(Enrollment.status, User.display_name)
        .all()
    )
    lecturers = (
        session.query(User)
        .join(UserRole, UserRole.user_id == User.user_id)
        .join(Role, Role.role_id == UserRole.role_id)
        .filter(Role.role_name.in_(STAFF_ROLES), User.deleted_at.is_(None))
        .order_by(User.display_name)
        .all()
    )
    candidates = (
        session.query(User)
        .join(UserRole, UserRole.user_id == User.user_id)
        .join(Role, Role.role_id == UserRole.role_id)
        .filter(Role.role_name == "student", User.deleted_at.is_(None))
        .order_by(User.display_name)
        .all()
    )
    return render_template(
        "admin_course.html",
        course=course,
        staff=staff,
        students=students,
        lecturers=lecturers,
        candidates=candidates,
    )


@bp.post("/courses/<course_id>/staff")
@login_required
def add_staff(course_id):
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()
    course = session.get(Course, as_uuid(course_id))
    if course is None or course.deleted_at is not None:
        abort(404)

    user = session.get(User, as_uuid(request.form.get("user_id")))
    staff_role = (request.form.get("staff_role") or "").strip()
    if user is None or user.deleted_at is not None or staff_role not in STAFF_ROLES:
        abort(400)
    if staff_role not in roles_of(user):
        flash("That person does not hold the selected role.", "error")
        return redirect(url_for("admin.course_detail", course_id=course.course_id))

    session.add(
        CourseStaff(course_id=course.course_id, user_id=user.user_id, staff_role=staff_role)
    )
    try:
        session.flush()
        audit(
            "course.staff_added",
            "success",
            target_type="courses",
            target_id=course.course_id,
            details={"user_id": user.user_id, "staff_role": staff_role},
        )
        session.commit()
        flash(f"{user.display_name} added as {staff_role.replace('_', ' ')}.", "success")
    except IntegrityError:
        session.rollback()
        flash("That person is already assigned to this course.", "error")
    return redirect(url_for("admin.course_detail", course_id=course.course_id))


@bp.post("/courses/<course_id>/staff/<user_id>/remove")
@login_required
def remove_staff(course_id, user_id):
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()
    course = session.get(Course, as_uuid(course_id))
    if course is None:
        abort(404)
    row = (
        session.query(CourseStaff)
        .filter(
            CourseStaff.course_id == course.course_id,
            CourseStaff.user_id == as_uuid(user_id),
        )
        .one_or_none()
    )
    if row is None:
        abort(404)
    removed_user = row.user_id
    removed_role = row.staff_role
    session.delete(row)
    audit(
        "course.staff_removed",
        "success",
        target_type="courses",
        target_id=course.course_id,
        details={"user_id": removed_user, "staff_role": removed_role},
    )
    session.commit()
    flash("Staff assignment removed.", "success")
    return redirect(url_for("admin.course_detail", course_id=course.course_id))


@bp.post("/courses/<course_id>/enroll")
@login_required
def enroll(course_id):
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()
    course = session.get(Course, as_uuid(course_id))
    if course is None or course.deleted_at is not None:
        abort(404)

    user = session.get(User, as_uuid(request.form.get("user_id")))
    if user is None or user.deleted_at is not None:
        abort(400)
    if "student" not in roles_of(user):
        flash("That person does not hold the student role.", "error")
        return redirect(url_for("admin.course_detail", course_id=course.course_id))

    existing = (
        session.query(Enrollment)
        .filter(
            Enrollment.course_id == course.course_id,
            Enrollment.student_id == user.user_id,
        )
        .one_or_none()
    )
    if existing:
        existing.status = "active"
    else:
        session.add(Enrollment(course_id=course.course_id, student_id=user.user_id))
    audit(
        "course.enrolled",
        "success",
        target_type="courses",
        target_id=course.course_id,
        details={"user_id": user.user_id},
    )
    session.commit()
    flash(f"{user.display_name} enrolled.", "success")
    return redirect(url_for("admin.course_detail", course_id=course.course_id))


@bp.post("/courses/<course_id>/enrollments/<enrollment_id>/drop")
@login_required
def drop_enrollment(course_id, enrollment_id):
    _require_any(*COURSE_ADMIN_ROLES)
    session = get_session()
    course = session.get(Course, as_uuid(course_id))
    if course is None:
        abort(404)
    row = session.get(Enrollment, as_uuid(enrollment_id))
    if row is None or row.course_id != course.course_id:
        abort(404)
    row.status = "dropped"
    audit(
        "course.enrollment_dropped",
        "success",
        target_type="courses",
        target_id=course.course_id,
        details={"user_id": row.student_id},
    )
    session.commit()
    flash("Enrolment dropped.", "success")
    return redirect(url_for("admin.course_detail", course_id=course.course_id))
