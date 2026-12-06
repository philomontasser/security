-- 900_roles.sql
-- The eight approved roles. Idempotent: safe to re-run.

SET search_path = lms, public;

INSERT INTO roles (role_name) VALUES
    ('student'),
    ('lecturer'),
    ('teaching_assistant'),
    ('academic_manager'),
    ('student_administration'),
    ('it_administrator'),
    ('security_auditor'),
    ('system_administrator')
ON CONFLICT (role_name) DO NOTHING;

-- Keep the identity sequence ahead of any explicitly seeded ids.
SELECT setval(
           pg_get_serial_sequence('lms.roles', 'role_id'),
           (SELECT max(role_id) FROM roles)
       );

-- Optional convenience: a stable order for UIs and tests.
COMMENT ON TABLE roles IS
  'The eight approved role names. Membership only; no data-access rights implied.';
