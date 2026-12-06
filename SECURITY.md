# Recall — security evidence and OWASP Top 10 mapping

This document ties the controls in the proposal (sections 3–9) to the schema,
the Flask application and the tests that exercise them. It is evidence for the
first milestone, not a claim of formal certification.

## Reproduce the evidence

```bash
# 1. Schema acceptance suite (runs as the database owner)
psql "$ADMIN_DATABASE_URL" -v ON_ERROR_STOP=1 -f db/tests/verify.sql
# expected: NOTICE "all lms schema assertions passed"

# 2. Application tests (run as lms_app on a throwaway database)
cd app
pytest -q
# expected: 32 passed

# 3. Live smoke test
flask --app recall check-config
flask --app recall run --host 127.0.0.1 --port 5010
```

The tests truncate application tables before each case. Point them at the
development database only; `TEST_DATABASE_URL` and `ADMIN_DATABASE_URL` are
placeholders, never production credentials.

## Control map

| Requirement | Implementation | Evidence |
|---|---|---|
| Argon2id, no plaintext passwords | `argon2.PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)` in `recall/security.py`; `users.password_hash` is `VARCHAR` | `test_passwords_use_argon2id`; `db/tests/verify.sql` hash check |
| Administrator-created accounts | `POST /admin/users/new`, no registration route; `flask create-admin` for the first account | `test_admin_pages_render`; `test_security_auditor_is_read_only` |
| TOTP MFA for every account | `pyotp` challenge at `/mfa`; forced enrolment at `/account/mfa` when `REQUIRE_MFA=1`; secret encrypted with Fernet | `test_mfa_challenge_is_required_when_enrolled`, `test_enrolment_is_forced_before_anything_else`, `test_mfa_enrolment_confirms_a_real_code` |
| Secure sessions and rotation | `HttpOnly`, `SameSite=Lax`, `Secure` under HTTPS, 8-hour lifetime, `session.clear()` before `login_user`, Flask-Login `session_protection="strong"` | `test_successful_login_starts_a_session`; config inspection |
| Server-side RBAC, course-scoped, including downloads | `access_kind()` and `require_course_access()` in `security.py`; every material/submission/download route calls them | `test_course_access_is_scoped_to_membership`, `test_student_work_is_private_and_students_cannot_grade`, `test_teaching_assistant_is_confined_to_assigned_courses`, `test_lecturer_cannot_open_another_lecturers_course`, `test_upload_allow_list_signature_and_soft_delete` |
| CSRF on state changes | `CSRFProtect`; every POST form carries `csrf_token()` | `test_csrf_protection_rejects_a_tokenless_post`, `test_csrf_accepts_a_valid_token`, template scan |
| Login throttling and auth logging | `Flask-Limiter`: 30/min per IP and 6/min per email on `/login`, 12/min on `/mfa`; failures and successes written to `audit_logs` | `test_failed_login_is_audited`, `test_successful_login_starts_a_session` |
| Upload allow-list, 10 MiB, signature, random key, outside web root | `recall/storage.py`: extension allow-list, `%PDF-`/`PK`/UTF-8 sniffing, `secrets.token_hex(16)` keys, `UPLOAD_DIR` outside `static/`, authorised download route | `test_upload_allow_list_signature_and_soft_delete`; `413` handler |
| Audit events, append-only | `audit()` writes structured rows; DB triggers stamp the actor and reject UPDATE/DELETE/TRUNCATE; grade changes emitted by `grades_audit` | `test_audit_trail_cannot_be_rewritten_by_the_app_role`, `test_teaching_assistant_grades_and_regrade_updates_in_place`; `verify.sql` (42501 assertions) |
| Least-privilege database account | `db/ops/00_app_role.sql`: `lms_app` has no DELETE on academic tables, no UPDATE/DELETE on `audit_logs` or `review_history`, no writes to `roles`, no function execution except `record_review` | `db/ops/00_app_role.sql`; `verify.sql` privilege assertions |
| Soft deletes and retained attempts | `deleted_at` on mutable tables; `submissions_prepare` supersedes old attempts but keeps every row; `RESTRICT` foreign keys; resubmission closes at the deadline | `test_resubmission_keeps_every_attempt_and_supersedes_the_old_one`, `test_resubmission_after_the_deadline_is_refused`, `test_upload_allow_list_signature_and_soft_delete`; `verify.sql` |
| SM-2 atomically | `lms.record_review(user, card, rating)` updates `card_progress` and inserts `review_history` in one transaction; history is append-only | `test_flashcard_review_updates_schedule_and_history`; `verify.sql` |
| No public application ingress | `deploy/headscale/` runs a Headscale control plane behind Caddy; only 80/443 are forwarded, 8443 is allowed only from `LocalSubnet` and `100.64.0.0/10`, and the ACL permits members `tcp/8443` only | `docs/evidence/runtime.txt`; external port scan (8443, 5432, 8000 closed) |

## Container packaging

`deploy/` runs the same stack as three services: `db` (PostgreSQL), `app`
(Gunicorn + Flask) and `web` (Nginx). Only `web` publishes a port; `db` is on
an internal-only network and `app` is reachable only from `web`. Neither the
database nor Gunicorn is reachable from the LAN.

- The app image runs as the non-root `recall` user with a read-only root
  filesystem, a writable uploads volume, a `/tmp` tmpfs, `no-new-privileges`
  and all capabilities dropped.
- The database stores data in the `pgdata` volume; the schema and the
  `lms_app` role are installed once, on first boot, from the same `db/*.sql`
  files.
- Nginx generates the self-signed certificate on first boot, terminates TLS,
  and enforces `client_max_body_size 10m`.
- Secrets come from `deploy/.env` on the host (`chmod 600`), never from the
  images. Docker daemon access is root-equivalent and must be limited to
  administrators.

Verified locally against Docker: `docker compose up -d --build` brings all
three services to healthy, `https://localhost:8443/healthz` returns 200, the
full login → forced MFA → admin/audit walkthrough succeeds, `lms_app` is denied
`UPDATE lms.audit_logs` (`permission denied`), the schema acceptance suite
passes on a scratch database, and a `pg_dump`/`pg_restore` round trip returns
the expected user count.

## OWASP Top 10 (2021) mapping

The proposal asks for the Top 10 "as a practical checklist for authentication,
authorization, injection, configuration, and file-handling risks".

### A01 — Broken access control

- Deny by default: `require_course_access()` returns `None` unless the user is
  staff, enrolled, or holds an oversight role; `deny()` writes
  `access.denied` before returning 403.
- Student B cannot list, download or grade student A's submission
  (`test_student_work_is_private_and_students_cannot_grade`).
- A teaching assistant sees only assigned courses
  (`test_teaching_assistant_is_confined_to_assigned_courses`); a lecturer
  cannot open another lecturer's course
  (`test_lecturer_cannot_open_another_lecturers_course`).
- A system administrator manages accounts but has no academic access
  (`test_course_access_is_scoped_to_membership`).
- A security auditor reads audit events but cannot change accounts, courses or
  enrolments (`test_security_auditor_is_read_only`).
- Downloads re-check authorisation on every request; soft-deleted materials
  return 404 (`test_upload_allow_list_signature_and_soft_delete`).

### A02 — Cryptographic failures

- Argon2id with explicit cost parameters; hashes start `$argon2id$`.
- TOTP secrets encrypted with Fernet; the key comes from `MFA_KEY`, never from
  the database.
- TLS terminates at Nginx with the self-signed certificate specified in the
  proposal; `Secure` cookies and HSTS are enabled when `SESSION_COOKIE_SECURE=1`.
- Secrets live in `.env` (`chmod 600`), excluded by `.gitignore`; nothing
  sensitive is written to audit `details`.

### A03 — Injection

- All database access uses SQLAlchemy ORM or bound parameters
  (`text("SELECT set_config('lms.actor_user_id', :actor, true)")`).
- Jinja2 autoescaping is on; templates do not use `|safe` for user content.
- Stored file names are display-only; storage keys are validated against
  `^[a-z]+/[0-9a-f]{32}\.[a-z0-9]{1,8}$` before use.
- Input validation covers scores (0–100), ratings (0–5), UUIDs, email and
  password length in `security.py` and the routes.

### A04 — Insecure design

- Separate academic and administrative duties; the eight approved roles are
  seeded in the database and constrained by `user_roles`.
- Grade history is preserved; resubmission supersedes rather than deletes; every
  attempt keeps its `submitted_at`.
- Review history is immutable, so scheduling decisions are traceable.
- Uploads are never executed or served from a public directory.

### A05 — Security misconfiguration

- `check-config` warns about development defaults before deployment.
- Error handlers return generic pages; `TESTING`/debug is off in production.
- Security headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`,
  `Referrer-Policy`, CSP with `frame-ancestors 'none'`, `Cache-Control: no-store`
  (`test_security_headers_are_present`).
- PostgreSQL listens on localhost only; UFW allows 443 from the LAN and 22 from
  the management network only; the app runs as the non-root `recall` user via
  systemd.
- One Gunicorn process with threads keeps the in-memory limiter coherent; the
  README documents the shared-store requirement before scaling out.

### A06 — Vulnerable and outdated components

- `requirements.txt` pins the runtime stack; the deployment steps call for
  supported Ubuntu LTS packages and routine `pip`/OS updates.
- No optional framework is introduced beyond the proposal's stack.

### A07 — Identification and authentication failures

- Argon2id, admin-created accounts, no sign-up.
- TOTP for every account, forced enrolment before any other page, encrypted
  secret, MFA failures audited.
- Login throttling per IP and per email; failures logged without passwords or
  codes.
- Session state is cleared and rebuilt after password login, MFA and password
  change; Flask-Login strong protection rejects a changed client fingerprint.

### A08 — Software and data integrity failures

- Database triggers enforce soft-delete rules, one live submission per
  assignment/student, grade ranges and append-only audit/review history.
- `record_review` makes the SM-2 update and its history event atomic.
- Uploads are written to a `.part` file, flushed, `fsync`ed and renamed; failed
  database commits remove the stored file.
- Backups are `pg_dump -Fc` plus a tar of `UPLOAD_DIR`, with a documented
  restore test.

### A09 — Security logging and monitoring failures

- `audit_logs` records `auth.login`, `auth.mfa`, `auth.logout`,
  `mfa.enable`, `password.change`, `access.denied`, `account.*`,
  `course.*`, `department.created`, `material.*`, `assignment.*`,
  `submission.*` and `deck.*`/`flashcard.*`.
- Grade changes are written by the database trigger (`grade.created`,
  `grade.updated`), not by the application, so they cannot be skipped.
- Audit rows are append-only at trigger level; `lms_app` cannot update or
  delete them. Only the deliberate `SET LOCAL lms.audit_maintenance = 'on'`
  maintenance path can truncate, and it is not reachable from the app.
- `source_ip` and `details` give context; passwords, MFA codes and session
  tokens are never logged.

### A10 — Server-side request forgery

- The application makes no outbound HTTP requests. TOTP verification is local
  (`pyotp`), uploads are local files, and there is no URL-fetch feature.
- `_safe_next()` only accepts same-origin paths, preventing open redirects.

## Access-control test matrix

| Actor | Own course | Other course | Admin area | Audit trail |
|---|---|---|---|---|
| Student A (enrolled) | 200 | 403 | 403 | 403 |
| Student B (enrolled elsewhere) | 403 | 200 | 403 | 403 |
| Teaching assistant (assigned) | 200 | 403 | 403 | 403 |
| Lecturer (assigned) | 200 | 403 | 403 | 403 |
| Academic manager | 200 (oversight) | 200 (oversight) | courses only | 403 |
| Student administration | 200 (oversight) | 200 (oversight) | courses/enrolments only | 403 |
| Security auditor | 403 | 403 | read-only index | 200 |
| System administrator | 403 | 403 | full account/course admin | 200 |

`test_pages.py` also renders every page as an administrator, a lecturer, a
student, an academic manager and an auditor, catching template and route
regressions that status-only assertions would miss.

## Upload, MFA and audit evidence

- **Uploads:** `.exe` is rejected by the allow-list; a file named `fake.pdf`
  without the `%PDF-` signature is rejected; a valid PDF is stored under a
  random key, downloaded through an authorised route, refused to an outsider,
  then soft-deleted while the bytes are retained.
- **Submissions:** every attempt keeps its timestamp; a new attempt supersedes
  the previous live one; after the deadline, resubmission is refused while the
  first late attempt is still recorded as `late`.
- **MFA:** an enrolled user is sent to `/mfa`, a wrong six-digit code returns
  401, the current code completes login; a new user is forced to
  `/account/mfa` before any other page; enrolment confirms a real TOTP code.
- **Audit:** failed and successful logins, denied access, role/account changes,
  uploads, downloads, submissions and grade changes produce rows; `lms_app`
  cannot UPDATE or DELETE `audit_logs`.

## Residual risks and limits

- The self-signed certificate will show browser warnings until users verify the
  fingerprint or the university supplies a trusted certificate.
- Login throttling is in-process. One Gunicorn process is used; a shared store
  is required before horizontal scaling.
- Password resets are performed by an account administrator, who hands over a
  temporary password out of band. There is no self-service email reset (the
  system has no mail service by design).
- Backups and restore tests are operational steps on the VM; they are documented
  but cannot be executed from this repository.
- Department-level scoping for academic managers and student administration is
  not modelled in the first-milestone schema (there is no user-to-department
  assignment). Their oversight therefore spans all courses; adding a
  user-department table is the natural next refinement.
- Lecturers and teaching assistants share the same in-course staff
  capabilities. The delegation boundary is the course assignment; per-function
  delegation (for example, grading only) would need an additional permission
  table.
- This milestone has automated application and schema tests, but no independent
  penetration test.
