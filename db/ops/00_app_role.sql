-- 00_app_role.sql
-- Creates the least-privileged login the application uses.
-- Run once per cluster, as a superuser, OUTSIDE install.sql:
--
--   psql "$DATABASE_URL" -v app_password='choose-a-strong-password' \
--        -f ops/00_app_role.sql
--
-- The application never connects as a superuser. Migrations/admin work may.

\set ON_ERROR_STOP on

DO $do$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lms_app') THEN
        CREATE ROLE lms_app LOGIN;
    END IF;
END
$do$;

ALTER ROLE lms_app PASSWORD :'app_password';

DO $do$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO lms_app', current_database());
END
$do$;

GRANT USAGE ON SCHEMA lms TO lms_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA lms TO lms_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA lms TO lms_app;

-- History is append-only even for the application account.
REVOKE UPDATE, DELETE, TRUNCATE ON lms.audit_logs      FROM lms_app;
REVOKE UPDATE, DELETE, TRUNCATE ON lms.review_history  FROM lms_app;

-- Role names are reference data: the application only reads them.
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON lms.roles FROM lms_app;

-- Soft deletes only: the app may never hard-delete records.
REVOKE DELETE ON
    lms.users,
    lms.user_roles,
    lms.departments,
    lms.courses,
    lms.course_staff,
    lms.enrollments,
    lms.decks,
    lms.flashcards,
    lms.materials,
    lms.assignments,
    lms.submissions,
    lms.grades
FROM lms_app;

-- Functions are executable by PUBLIC by default; close that. Trigger
-- functions do not need EXECUTE at fire time.
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA lms FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lms.record_review(UUID, UUID, INTEGER) TO lms_app;

-- New connections default to the application schema.
ALTER ROLE lms_app SET search_path = lms, public;

COMMENT ON ROLE lms_app IS
    'Least-privileged application login for the Recall LMS. No superuser, no DDL, no hard deletes.';
