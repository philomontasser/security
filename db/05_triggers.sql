-- 05_triggers.sql
-- Integrity rules that cannot be expressed as plain constraints.

SET search_path = lms, public;

-- ---------------------------------------------------------------------------
-- updated_at maintenance
-- ---------------------------------------------------------------------------
CREATE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END
$fn$;

CREATE TRIGGER users_set_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER departments_set_updated_at
    BEFORE UPDATE ON departments
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER courses_set_updated_at
    BEFORE UPDATE ON courses
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER decks_set_updated_at
    BEFORE UPDATE ON decks
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER flashcards_set_updated_at
    BEFORE UPDATE ON flashcards
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

CREATE TRIGGER assignments_set_updated_at
    BEFORE UPDATE ON assignments
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- ---------------------------------------------------------------------------
-- course content must be authored by staff assigned to that course
-- ---------------------------------------------------------------------------
CREATE FUNCTION require_course_staff() RETURNS trigger
LANGUAGE plpgsql AS $fn$
DECLARE
    v_course UUID;
    v_user   UUID;
BEGIN
    IF TG_TABLE_NAME = 'materials' THEN
        v_course := NEW.course_id;
        v_user   := NEW.uploader_id;
    ELSIF TG_TABLE_NAME = 'assignments' THEN
        v_course := NEW.course_id;
        v_user   := NEW.creator_id;
    ELSIF TG_TABLE_NAME = 'decks' THEN
        v_course := NEW.course_id;
        v_user   := NEW.creator_id;
    ELSE
        RAISE EXCEPTION 'require_course_staff not configured for table %', TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM course_staff
         WHERE course_id = v_course AND user_id = v_user
    ) THEN
        RAISE EXCEPTION 'user % is not staff on course % (%)', v_user, v_course, TG_TABLE_NAME
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END
$fn$;

CREATE TRIGGER materials_require_course_staff
    BEFORE INSERT OR UPDATE OF course_id, uploader_id ON materials
    FOR EACH ROW EXECUTE FUNCTION require_course_staff();

CREATE TRIGGER assignments_require_course_staff
    BEFORE INSERT OR UPDATE OF course_id, creator_id ON assignments
    FOR EACH ROW EXECUTE FUNCTION require_course_staff();

CREATE TRIGGER decks_require_course_staff
    BEFORE INSERT OR UPDATE OF course_id, creator_id ON decks
    FOR EACH ROW EXECUTE FUNCTION require_course_staff();

-- ---------------------------------------------------------------------------
-- a course_staff row must match a role the person actually holds
-- ---------------------------------------------------------------------------
CREATE FUNCTION course_staff_role_matches() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1
          FROM user_roles ur
          JOIN roles r ON r.role_id = ur.role_id
         WHERE ur.user_id = NEW.user_id
           AND r.role_name = NEW.staff_role
    ) THEN
        RAISE EXCEPTION 'user % cannot be course staff as "%": role not held',
            NEW.user_id, NEW.staff_role
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END
$fn$;

CREATE TRIGGER course_staff_role_matches
    BEFORE INSERT OR UPDATE OF user_id, staff_role ON course_staff
    FOR EACH ROW EXECUTE FUNCTION course_staff_role_matches();

-- ---------------------------------------------------------------------------
-- submissions: ownership, enrolment, resubmission policy, late detection
-- ---------------------------------------------------------------------------
CREATE FUNCTION submissions_prepare() RETURNS trigger
LANGUAGE plpgsql AS $fn$
DECLARE
    v_course UUID;
    v_due    TIMESTAMPTZ;
    v_allow  BOOLEAN;
BEGIN
    SELECT a.course_id, a.due_at, a.allow_resubmission
      INTO v_course, v_due, v_allow
      FROM assignments a
     WHERE a.assignment_id = NEW.assignment_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'assignment % does not exist', NEW.assignment_id
            USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM enrollments
         WHERE course_id = v_course
           AND student_id = NEW.student_id
           AND status IN ('active', 'completed')
    ) THEN
        RAISE EXCEPTION 'student % is not enrolled in course %', NEW.student_id, v_course
            USING ERRCODE = 'check_violation';
    END IF;

    IF NOT v_allow AND EXISTS (
        SELECT 1 FROM submissions
         WHERE assignment_id = NEW.assignment_id
           AND student_id = NEW.student_id
           AND status <> 'superseded'
    ) THEN
        RAISE EXCEPTION 'resubmission is not allowed for assignment %', NEW.assignment_id
            USING ERRCODE = 'check_violation';
    END IF;

    -- Retire the previous live attempt; full history is preserved.
    UPDATE submissions
       SET status = 'superseded'
     WHERE assignment_id = NEW.assignment_id
       AND student_id = NEW.student_id
       AND status <> 'superseded';

    -- Status is always derived, never trusted from the client.
    IF v_due IS NOT NULL AND NEW.submitted_at > v_due THEN
        NEW.status := 'late';
    ELSE
        NEW.status := 'submitted';
    END IF;

    RETURN NEW;
END
$fn$;

CREATE TRIGGER submissions_prepare
    BEFORE INSERT ON submissions
    FOR EACH ROW EXECUTE FUNCTION submissions_prepare();

-- ---------------------------------------------------------------------------
-- only staff of the course may grade, and never a superseded attempt
-- ---------------------------------------------------------------------------
CREATE FUNCTION grades_authorised() RETURNS trigger
LANGUAGE plpgsql AS $fn$
DECLARE
    v_course UUID;
    v_status VARCHAR(20);
BEGIN
    SELECT a.course_id, s.status
      INTO v_course, v_status
      FROM submissions s
      JOIN assignments a ON a.assignment_id = s.assignment_id
     WHERE s.submission_id = NEW.submission_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'submission % does not exist', NEW.submission_id
            USING ERRCODE = 'check_violation';
    END IF;

    IF v_status = 'superseded' THEN
        RAISE EXCEPTION 'submission % has been superseded and cannot be graded',
            NEW.submission_id
            USING ERRCODE = 'check_violation';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM course_staff
         WHERE course_id = v_course AND user_id = NEW.grader_id
    ) THEN
        RAISE EXCEPTION 'user % is not staff on course % and may not grade',
            NEW.grader_id, v_course
            USING ERRCODE = 'check_violation';
    END IF;

    RETURN NEW;
END
$fn$;

CREATE TRIGGER grades_authorised
    BEFORE INSERT OR UPDATE ON grades
    FOR EACH ROW EXECUTE FUNCTION grades_authorised();

-- ---------------------------------------------------------------------------
-- grade changes are audited by the database, not by the caller
-- ---------------------------------------------------------------------------
CREATE FUNCTION grades_audit() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    INSERT INTO audit_logs (actor_user_id, event_type, target_type, target_id,
                            outcome, details)
    VALUES (
        NEW.grader_id,
        CASE WHEN TG_OP = 'INSERT' THEN 'grade.created' ELSE 'grade.updated' END,
        'grades',
        NEW.grade_id::text,
        'success',
        jsonb_build_object(
            'submission_id',   NEW.submission_id,
            'score',           NEW.score,
            'previous_score',  CASE WHEN TG_OP = 'UPDATE' THEN OLD.score END,
            'previous_feedback', CASE WHEN TG_OP = 'UPDATE' THEN OLD.feedback END
        )
    );
    RETURN NULL;
END
$fn$;

CREATE TRIGGER grades_audit
    AFTER INSERT OR UPDATE ON grades
    FOR EACH ROW EXECUTE FUNCTION grades_audit();

-- ---------------------------------------------------------------------------
-- audit attribution + immutability
-- ---------------------------------------------------------------------------
CREATE FUNCTION audit_logs_actor_from_session() RETURNS trigger
LANGUAGE plpgsql AS $fn$
DECLARE
    v_actor TEXT := current_setting('lms.actor_user_id', true);
BEGIN
    IF v_actor IS NOT NULL AND btrim(v_actor) <> '' THEN
        BEGIN
            NEW.actor_user_id := v_actor::uuid;
        EXCEPTION WHEN invalid_text_representation THEN
            RAISE EXCEPTION 'lms.actor_user_id is not a valid UUID: %', v_actor
                USING ERRCODE = 'invalid_parameter_value';
        END;
    END IF;

    RETURN NEW;
END
$fn$;

CREATE TRIGGER audit_logs_actor_from_session
    BEFORE INSERT ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION audit_logs_actor_from_session();

CREATE FUNCTION append_only_guard() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    -- Deliberate, audited maintenance runs may opt in for the transaction.
    IF current_setting('lms.audit_maintenance', true) = 'on' THEN
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RETURN NEW;
    END IF;

    RAISE EXCEPTION '% is append-only: % rejected', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'insufficient_privilege';
END
$fn$;

CREATE TRIGGER audit_logs_no_update_delete
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION append_only_guard();

CREATE TRIGGER audit_logs_no_truncate
    BEFORE TRUNCATE ON audit_logs
    FOR EACH STATEMENT EXECUTE FUNCTION append_only_guard();

-- Review events are evidence too: the proposal calls each one immutable.
CREATE TRIGGER review_history_no_update_delete
    BEFORE UPDATE OR DELETE ON review_history
    FOR EACH ROW EXECUTE FUNCTION append_only_guard();

CREATE TRIGGER review_history_no_truncate
    BEFORE TRUNCATE ON review_history
    FOR EACH STATEMENT EXECUTE FUNCTION append_only_guard();

-- ---------------------------------------------------------------------------
-- SM-2 review: schedule update and history insert happen in one call
-- ---------------------------------------------------------------------------
CREATE FUNCTION record_review(
    p_user_id      UUID,
    p_flashcard_id UUID,
    p_rating       INTEGER
) RETURNS void
LANGUAGE plpgsql AS $fn$
DECLARE
    v_rep      INTEGER;
    v_interval INTEGER;
    v_ease     NUMERIC(4,2);
BEGIN
    IF p_rating IS NULL OR p_rating < 0 OR p_rating > 5 THEN
        RAISE EXCEPTION 'rating must be between 0 and 5'
            USING ERRCODE = 'check_violation';
    END IF;

    SELECT repetition_count, interval_days, ease_factor
      INTO v_rep, v_interval, v_ease
      FROM card_progress
     WHERE user_id = p_user_id
       AND flashcard_id = p_flashcard_id
     FOR UPDATE;

    IF NOT FOUND THEN
        v_rep := 0;
        v_interval := 0;
        v_ease := 2.50;
    END IF;

    IF p_rating >= 3 THEN
        IF v_rep = 0 THEN
            v_interval := 1;
        ELSIF v_rep = 1 THEN
            v_interval := 6;
        ELSE
            v_interval := GREATEST(1, round(v_interval * v_ease)::int);
        END IF;
        v_rep := v_rep + 1;
    ELSE
        v_rep := 0;
        v_interval := 1;
    END IF;

    -- Classic SM-2 ease adjustment, floored at 1.30.
    v_ease := round(
        GREATEST(1.30,
                 v_ease + (0.1 - (5 - p_rating) * (0.08 + (5 - p_rating) * 0.02))),
        2);

    INSERT INTO card_progress AS cp (
        user_id, flashcard_id, repetition_count, interval_days,
        ease_factor, due_at, last_reviewed_at
    )
    VALUES (
        p_user_id, p_flashcard_id, v_rep, v_interval,
        v_ease, now() + make_interval(days => v_interval), now()
    )
    ON CONFLICT (user_id, flashcard_id) DO UPDATE
        SET repetition_count = EXCLUDED.repetition_count,
            interval_days    = EXCLUDED.interval_days,
            ease_factor      = EXCLUDED.ease_factor,
            due_at           = EXCLUDED.due_at,
            last_reviewed_at = EXCLUDED.last_reviewed_at;

    INSERT INTO review_history (
        user_id, flashcard_id, rating, reviewed_at, scheduled_interval_days
    )
    VALUES (p_user_id, p_flashcard_id, p_rating, now(), v_interval);
END
$fn$;

-- ---------------------------------------------------------------------------
-- rows that record "who submitted what" cannot be repointed afterwards
-- ---------------------------------------------------------------------------
CREATE FUNCTION reject_identity_change() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    RAISE EXCEPTION '%.% is immutable once the row exists', TG_TABLE_NAME, TG_ARGV[0]
        USING ERRCODE = 'check_violation';
    RETURN NULL;
END
$fn$;

CREATE TRIGGER submissions_owner_immutable
    BEFORE UPDATE OF assignment_id, student_id ON submissions
    FOR EACH ROW EXECUTE FUNCTION reject_identity_change('assignment_id/student_id');

CREATE TRIGGER grades_submission_immutable
    BEFORE UPDATE OF submission_id ON grades
    FOR EACH ROW EXECUTE FUNCTION reject_identity_change('submission_id');
