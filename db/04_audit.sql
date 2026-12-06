-- 04_audit.sql
-- Module 6.4 — append-only audit trail.

SET search_path = lms, public;

CREATE TABLE audit_logs (
    audit_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users (user_id) ON DELETE SET NULL,
    event_type    VARCHAR(80)  NOT NULL,
    target_type   VARCHAR(60),
    target_id     VARCHAR(120),
    outcome       VARCHAR(20)  NOT NULL,
    source_ip     INET,
    details       JSONB,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),

    CONSTRAINT audit_logs_event_type_chk
        CHECK (length(btrim(event_type)) > 0),
    CONSTRAINT audit_logs_outcome_chk
        CHECK (outcome IN ('success', 'failure', 'denied')),
    CONSTRAINT audit_logs_target_pair_chk
        CHECK ((target_type IS NULL) = (target_id IS NULL)),
    CONSTRAINT audit_logs_details_object_chk
        CHECK (details IS NULL OR jsonb_typeof(details) = 'object')
);

CREATE INDEX audit_logs_created_at_idx ON audit_logs (created_at DESC);
CREATE INDEX audit_logs_actor_idx      ON audit_logs (actor_user_id, created_at DESC);
CREATE INDEX audit_logs_event_type_idx ON audit_logs (event_type, created_at DESC);

COMMENT ON TABLE audit_logs IS
  'Append-only security/audit events. No UPDATE, DELETE or TRUNCATE is permitted.';
COMMENT ON COLUMN audit_logs.actor_user_id IS
  'User responsible where known; defaults to the session actor (lms.actor_user_id).';
COMMENT ON COLUMN audit_logs.details IS
  'Minimal structured context. Never store secrets, tokens, passwords or file contents here.';
COMMENT ON COLUMN audit_logs.source_ip IS
  'Originating address where it is safe to record; restrict access to this column.';

-- The application role must not be able to rewrite history. Adjust the role
-- name to whatever the service account is called.
--
--   REVOKE UPDATE, DELETE, TRUNCATE ON lms.audit_logs FROM lms_app;
--   REVOKE UPDATE, DELETE, TRUNCATE ON lms.audit_logs FROM PUBLIC;
--
-- A trigger also blocks it, so even an over-privileged connection cannot
-- silently alter the trail (see 05_triggers.sql).
