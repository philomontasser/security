# LMS database schema (PostgreSQL)

Schema for the learning management system described in sections 6.1–6.4 of the
project specification. Designed to be embedded in a larger system: everything
lives in the `lms` schema, all invariants are enforced by the database, and no
application framework is assumed.

## Visual schema

Open `db/schema-viewer/index.html` in any browser — no server, no install, works
offline (Mermaid is bundled next to it). It shows:

- the full relationship map (all 16 tables, arrow heads point at the parent),
- every table as a card with column types, PK/FK/UQ badges and the rules the
  database enforces,
- a filterable list of foreign keys with their `ON DELETE` behaviour.

## Requirements

- PostgreSQL 13 or newer (`gen_random_uuid()` is built in from 13; tested on 16).
- A database and a role permitted to create schemas and tables.

## Install

```bash
psql "$DATABASE_URL" -f db/install.sql
```

`install.sql` runs inside a single transaction: the schema either installs
completely or not at all. It also seeds the eight roles (idempotent). It expects
an empty schema; to reinstall during development run `reset.sql` first.

A throwaway local instance:

```bash
docker run -d --name lms-pg \
  -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=lms \
  -p 55432:5432 \
  -v "$PWD/db:/db" postgres:16

docker exec -w /db lms-pg psql -U postgres -d lms -f install.sql
docker exec -w /db lms-pg psql -U postgres -d lms -f tests/verify.sql
```

Verify every guarantee:

```bash
psql "$DATABASE_URL" -f db/tests/verify.sql
```

Run it against a freshly installed, empty database. The test file opens a
transaction, builds fixtures with deterministic ids, asserts that each invalid
write is rejected with the expected SQLSTATE, and rolls everything back, but the
fixtures still collide with existing rows (for example the seeded course code).
It exits non-zero on the first failure.

Reset a development database:

```bash
psql "$DATABASE_URL" -f db/reset.sql     # drops schema lms CASCADE — dev only
```

## Layout

| File | Contents |
|---|---|
| `db/00_bootstrap.sql` | `CREATE SCHEMA lms` |
| `db/01_identity.sql` | users, roles, user_roles, departments, courses, course_staff, enrollments |
| `db/02_flashcards.sql` | decks, flashcards, card_progress, review_history |
| `db/03_content_grading.sql` | materials, assignments, submissions, grades |
| `db/04_audit.sql` | audit_logs |
| `db/05_triggers.sql` | integrity + security triggers |
| `db/06_views.sql` | read models |
| `db/seed/900_roles.sql` | the eight roles |
| `db/ops/00_app_role.sql` | least-privileged `lms_app` login and grants (run once, as a superuser) |
| `db/install.sql` | runs all of the above in one transaction |
| `db/reset.sql` | dev-only teardown |
| `db/tests/verify.sql` | executable acceptance checks |

## Schema name

Tables are written unqualified and rely on `search_path` (`lms, public`). To
move the module, change `SET search_path = lms, public;` in the headers and the
`CREATE SCHEMA` in `00_bootstrap.sql`. No table needs editing.

## Roles

`roles` holds the eight approved names. Membership is recorded in `user_roles`
(many-to-many, so one person can hold several roles):

| role_name | Responsibilities (from the specification) |
|---|---|
| `student` | enrolled courses, own progress/grades, permitted materials, submit work |
| `lecturer` | decks, cards, materials, assignments, manual grading for assigned courses |
| `teaching_assistant` | delegated course support and grading |
| `academic_manager` | oversight and reporting within assigned faculty scope |
| `student_administration` | permitted student and enrolment records |
| `it_administrator` | application settings; **no** academic access by default |
| `security_auditor` | reads audit events; cannot alter logs or grades |
| `system_administrator` | system maintenance; academic access limited to need |

Roles are membership only. Access to courses, materials and grades comes from
`enrollments` (students) and `course_staff` (lecturers, teaching assistants).
An IT or system administrator role grants no content access on its own, which
is what the specification requires.

## Design decisions worth knowing

- **Soft deletes + RESTRICT.** Entity tables carry `deleted_at`. FKs are
  `ON DELETE RESTRICT`, so nothing is destroyed while referenced. Unique rules
  are partial (`WHERE deleted_at IS NULL`), so a purged account releases its
  email and a retired course releases its code.
- **Submissions are a history.** Every attempt is a row with its own
  `submitted_at`. One row per student/assignment stays live; a partial unique
  index enforces exactly one. The insert trigger retires the previous live row
  to `superseded` and derives `submitted`/`late` from the due date. The client
  never supplies `status`.
- **One grade per submission, regradable.** `grades.submission_id` is unique.
  Staff may change score and feedback in place; a database trigger writes
  `grade.created` / `grade.updated` to `audit_logs` with the previous value, so
  history survives without a second grade table.
- **Scores are percentages.** `CHECK (score BETWEEN 0 AND 100)`; no per
  assignment maximum.
- **Grading authority is checked.** The grader must be `course_staff` on the
  assignment's course, and superseded submissions cannot be graded.
- **Authorship is checked.** Materials, assignments and decks must be created
  by staff assigned to the course.
- **`staff_role` must be a held role.** `course_staff` accepts only `lecturer`
  or `teaching_assistant`, and the person must actually hold that role.
- **Audit is append-only.** Row triggers reject UPDATE, DELETE and TRUNCATE
  (`SQLSTATE 42501`), independently of `GRANT`s. Deliberate maintenance can opt
  in per transaction with `SET LOCAL lms.audit_maintenance = 'on'`.
- **Review history is append-only too.** The proposal treats every review as an
  immutable event, so `review_history` uses the same guard as `audit_logs`.
- **SM-2 is atomic.** `record_review(user, card, rating)` updates `card_progress`
  and inserts the `review_history` event in one call, so a half-written schedule
  cannot exist. Ratings are 0–5; the ease factor never drops below 1.30.
- **Audit attribution is session-based.** The application sets
  `SET LOCAL lms.actor_user_id = '<uuid>'` at the start of each transaction and
  the insert trigger stamps it, overriding any client-supplied value.
- **File size limit is 10 MiB** (`10485760` bytes) on materials and
  submissions; `storage_key` is opaque and cannot be an `http(s)` URL.
- **Case handling.** Emails are stored lower-case with a shape check; uniqueness
  is on `lower(email)`. Course codes are upper-case. Department names are unique
  case-insensitively.

## Integration notes

- Connect as a service account; domain roles are application-level, not
  database roles. Do not hand out direct database logins per person.
- Always run write transactions inside a transaction that begins with
  `SET LOCAL lms.actor_user_id = '<uuid>'` so audit rows are attributable.
- Suggested grants for the application role:

  ```sql
  GRANT USAGE ON SCHEMA lms TO lms_app;
  GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA lms TO lms_app;
  GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA lms TO lms_app;
  REVOKE UPDATE, DELETE, TRUNCATE ON lms.audit_logs, lms.review_history FROM lms_app;
  REVOKE DELETE ON lms.users, lms.user_roles, lms.departments, lms.courses,
                   lms.course_staff, lms.enrollments, lms.decks, lms.flashcards,
                   lms.materials, lms.assignments, lms.submissions, lms.grades
    FROM lms_app;
  REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON lms.roles FROM lms_app;
  REVOKE ALL ON ALL FUNCTIONS IN SCHEMA lms FROM PUBLIC;
  GRANT EXECUTE ON FUNCTION lms.record_review(UUID, UUID, INTEGER) TO lms_app;
  ```

  `db/ops/00_app_role.sql` applies exactly this, with a password supplied by
  `-v app_password='...'`.

  Prefer soft deletes (`UPDATE ... SET deleted_at = now()`) over `DELETE`.
- Use the views (`v_active_users`, `v_course_roster`, `v_gradebook`,
  `v_due_cards`) rather than re-deriving soft-delete and live-submission rules.
- Object storage is external. `storage_key` is the only link; files are never
  stored in Postgres.

## Entity relationships

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : granted
    departments ||--o{ courses : owns
    courses ||--o{ course_staff : staffed_by
    users ||--o{ course_staff : serves_as
    courses ||--o{ enrollments : includes
    users ||--o{ enrollments : enrolls

    courses ||--o{ decks : contains
    users ||--o{ decks : creates
    decks ||--o{ flashcards : contains
    users ||--o{ card_progress : tracks
    flashcards ||--o{ card_progress : scheduled
    users ||--o{ review_history : reviews
    flashcards ||--o{ review_history : reviewed

    courses ||--o{ materials : holds
    users ||--o{ materials : uploads
    courses ||--o{ assignments : holds
    users ||--o{ assignments : creates
    assignments ||--o{ submissions : receives
    users ||--o{ submissions : submits
    submissions ||--o| grades : scored_by
    users ||--o{ grades : grades

    users ||--o{ audit_logs : acts
```

`audit_logs.target_type` / `target_id` are intentionally polymorphic text: the
table must survive any entity being renamed or removed.
