-- 03_content_grading.sql
-- Module 6.3 — learning materials, assignments, submissions and grades.

SET search_path = lms, public;

-- ---------------------------------------------------------------------------
-- materials
-- ---------------------------------------------------------------------------
CREATE TABLE materials (
    material_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id     UUID NOT NULL REFERENCES courses (course_id) ON DELETE RESTRICT,
    uploader_id   UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    original_name VARCHAR(255) NOT NULL,
    storage_key   VARCHAR(255) NOT NULL UNIQUE,
    mime_type     VARCHAR(120) NOT NULL,
    size_bytes    BIGINT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at    TIMESTAMPTZ,

    CONSTRAINT materials_original_name_chk
        CHECK (length(btrim(original_name)) > 0),
    CONSTRAINT materials_storage_key_not_url_chk
        CHECK (storage_key !~* '^https?://'),
    CONSTRAINT materials_size_chk
        CHECK (size_bytes > 0 AND size_bytes <= 10485760)
);

CREATE INDEX materials_course_id_idx   ON materials (course_id);
CREATE INDEX materials_uploader_id_idx ON materials (uploader_id);

COMMENT ON TABLE materials IS 'Course material metadata. Bytes live in object storage, addressed by an opaque key.';
COMMENT ON COLUMN materials.storage_key IS 'Random server-side key. Not a public URL, never reused.';
COMMENT ON COLUMN materials.size_bytes IS 'Maximum 10 MiB (10485760 bytes).';

-- ---------------------------------------------------------------------------
-- assignments
-- ---------------------------------------------------------------------------
CREATE TABLE assignments (
    assignment_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    course_id           UUID NOT NULL REFERENCES courses (course_id) ON DELETE RESTRICT,
    creator_id          UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    title               VARCHAR(160) NOT NULL,
    instructions        TEXT,
    due_at              TIMESTAMPTZ,
    allow_resubmission  BOOLEAN NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at          TIMESTAMPTZ,

    CONSTRAINT assignments_title_chk CHECK (length(btrim(title)) > 0)
);

CREATE INDEX assignments_course_id_idx ON assignments (course_id);
CREATE INDEX assignments_due_at_idx    ON assignments (due_at) WHERE deleted_at IS NULL;

COMMENT ON TABLE assignments IS 'Course assignments. Scores are always percentages (0-100).';
COMMENT ON COLUMN assignments.due_at IS 'Nullable: an assignment may have no deadline.';

-- ---------------------------------------------------------------------------
-- submissions
-- ---------------------------------------------------------------------------
CREATE TABLE submissions (
    submission_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assignment_id UUID NOT NULL REFERENCES assignments (assignment_id) ON DELETE RESTRICT,
    student_id    UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    storage_key   VARCHAR(255) NOT NULL UNIQUE,
    original_name VARCHAR(255) NOT NULL,
    mime_type     VARCHAR(120) NOT NULL,
    size_bytes    BIGINT NOT NULL,
    submitted_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    status        VARCHAR(20) NOT NULL DEFAULT 'submitted',

    CONSTRAINT submissions_original_name_chk
        CHECK (length(btrim(original_name)) > 0),
    CONSTRAINT submissions_storage_key_not_url_chk
        CHECK (storage_key !~* '^https?://'),
    CONSTRAINT submissions_size_chk
        CHECK (size_bytes > 0 AND size_bytes <= 10485760),
    CONSTRAINT submissions_status_chk
        CHECK (status IN ('submitted', 'late', 'superseded'))
);

CREATE INDEX submissions_assignment_id_idx ON submissions (assignment_id);
CREATE INDEX submissions_student_id_idx    ON submissions (student_id);

-- Every attempt is kept; exactly one row per student/assignment is the live
-- submission. Status is derived by trigger, never supplied by the client.
CREATE UNIQUE INDEX submissions_one_live_uidx
    ON submissions (assignment_id, student_id)
    WHERE status <> 'superseded';

COMMENT ON TABLE submissions IS 'Every submission attempt, retained in full with its own timestamp.';
COMMENT ON COLUMN submissions.status IS 'Derived: submitted, late (past due date) or superseded by a newer attempt.';

-- ---------------------------------------------------------------------------
-- grades
-- ---------------------------------------------------------------------------
CREATE TABLE grades (
    grade_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES submissions (submission_id) ON DELETE RESTRICT,
    grader_id     UUID NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    score         NUMERIC(7,2) NOT NULL,
    feedback      TEXT,
    graded_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT grades_one_per_submission_key UNIQUE (submission_id),
    CONSTRAINT grades_score_range_chk CHECK (score >= 0 AND score <= 100)
);

CREATE INDEX grades_grader_id_idx ON grades (grader_id);

COMMENT ON TABLE grades IS 'One authoritative grade per submission, editable by course staff.';
COMMENT ON COLUMN grades.score IS 'Percentage, 0.00-100.00. Changes are recorded in audit_logs.';
