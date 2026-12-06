-- verify.sql
-- Executes the schema's guarantees rather than describing them.
-- Everything happens inside one transaction that is rolled back at the end.
--
--   psql "$DATABASE_URL" -f tests/verify.sql
--
-- Any failed assertion aborts with a non-zero exit status under
-- ON_ERROR_STOP=1.

\set ON_ERROR_STOP on

SET search_path = lms, public;

BEGIN;

CREATE SCHEMA IF NOT EXISTS lms_test;

CREATE OR REPLACE FUNCTION lms_test.expect_failure(
    p_sql   TEXT,
    p_state TEXT,
    p_label TEXT
) RETURNS void
LANGUAGE plpgsql AS $fn$
DECLARE
    v_state TEXT;
    v_msg   TEXT;
BEGIN
    BEGIN
        EXECUTE p_sql;
    EXCEPTION WHEN OTHERS THEN
        v_state := SQLSTATE;
        v_msg   := SQLERRM;
    END;

    IF v_state IS NULL THEN
        RAISE EXCEPTION 'FAIL [%]: statement succeeded, expected SQLSTATE %',
            p_label, p_state;
    ELSIF v_state <> p_state THEN
        RAISE EXCEPTION 'FAIL [%]: got SQLSTATE % (%), expected %',
            p_label, v_state, v_msg, p_state;
    END IF;
END
$fn$;

-- ---------------------------------------------------------------------------
-- Fixtures (deterministic ids so failure cases can reference them)
-- ---------------------------------------------------------------------------
INSERT INTO users (user_id, email, password_hash, display_name) VALUES
 ('11111111-1111-1111-1111-111111111111', 'lecturer@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0001', 'Dr Ada Lecturer'),
 ('22222222-2222-2222-2222-222222222222', 'ta@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0002', 'Tariq Assistant'),
 ('33333333-3333-3333-3333-333333333333', 'student@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0003', 'Sam Student'),
 ('44444444-4444-4444-4444-444444444444', 'student2@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0004', 'Sara Student'),
 ('55555555-5555-5555-5555-555555555555', 'admin@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0005', 'Ivan Admin'),
 ('66666666-6666-6666-6666-666666666666', 'temp@lms.test',
  '$argon2id$v=19$m=65536,t=3,p=1$fixturesalt$fixturehashvalue0006', 'Temp User');

INSERT INTO user_roles (user_id, role_id)
SELECT v.user_id, r.role_id
  FROM (VALUES
        ('11111111-1111-1111-1111-111111111111'::uuid, 'lecturer'),
        ('22222222-2222-2222-2222-222222222222'::uuid, 'teaching_assistant'),
        ('33333333-3333-3333-3333-333333333333'::uuid, 'student'),
        ('44444444-4444-4444-4444-444444444444'::uuid, 'student'),
        ('55555555-5555-5555-5555-555555555555'::uuid, 'it_administrator'),
        ('66666666-6666-6666-6666-666666666666'::uuid, 'student')
       ) AS v(user_id, role_name)
  JOIN roles r ON r.role_name = v.role_name;

INSERT INTO departments (department_id, name)
VALUES ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa', 'Computer Science');

INSERT INTO courses (course_id, department_id, code, title)
VALUES ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
        'KH6000CMD', 'Security');

INSERT INTO course_staff (course_id, user_id, staff_role) VALUES
 ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', '11111111-1111-1111-1111-111111111111', 'lecturer'),
 ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', '22222222-2222-2222-2222-222222222222', 'teaching_assistant');

INSERT INTO enrollments (course_id, student_id) VALUES
 ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', '33333333-3333-3333-3333-333333333333'),
 ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb', '44444444-4444-4444-4444-444444444444');

INSERT INTO decks (deck_id, course_id, creator_id, name, description)
VALUES ('cccccccc-cccc-cccc-cccc-cccccccccccc',
        'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
        '11111111-1111-1111-1111-111111111111',
        'Security fundamentals', 'SM-2 review deck');

INSERT INTO flashcards (flashcard_id, deck_id, prompt, answer)
VALUES ('dddddddd-dddd-dddd-dddd-dddddddddddd',
        'cccccccc-cccc-cccc-cccc-cccccccccccc',
        'What does CIA stand for?',
        'Confidentiality, Integrity, Availability');

INSERT INTO card_progress (user_id, flashcard_id, due_at)
VALUES ('33333333-3333-3333-3333-333333333333',
        'dddddddd-dddd-dddd-dddd-dddddddddddd',
        now() - interval '1 hour');

INSERT INTO assignments (assignment_id, course_id, creator_id, title, due_at, allow_resubmission) VALUES
 ('eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee', 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
  '11111111-1111-1111-1111-111111111111', 'Essay 1', now() + interval '7 days', true),
 ('77777777-7777-7777-7777-777777777777', 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
  '11111111-1111-1111-1111-111111111111', 'Quiz 1',  now() + interval '7 days', false),
 ('ffffffff-ffff-ffff-ffff-ffffffffffff', 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
  '11111111-1111-1111-1111-111111111111', 'Lab 1',   now() - interval '2 days', true);

INSERT INTO submissions (submission_id, assignment_id, student_id,
                         storage_key, original_name, mime_type, size_bytes)
VALUES ('99999999-9999-9999-9999-999999999999',
        'eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee',
        '33333333-3333-3333-3333-333333333333',
        'sub/essay-1/v1/9f2c', 'essay1.pdf', 'application/pdf', 204800);

INSERT INTO grades (submission_id, grader_id, score, feedback)
VALUES ('99999999-9999-9999-9999-999999999999',
        '11111111-1111-1111-1111-111111111111', 85.00, 'Good structure.');

-- ---------------------------------------------------------------------------
-- Seed sanity
-- ---------------------------------------------------------------------------
DO $t$
BEGIN
    IF (SELECT count(*) FROM roles) <> 8 THEN
        RAISE EXCEPTION 'FAIL [roles]: expected 8 roles, found %',
            (SELECT count(*) FROM roles);
    END IF;
END
$t$;

-- ---------------------------------------------------------------------------
-- Identity constraints
-- ---------------------------------------------------------------------------
SELECT lms_test.expect_failure(
    $q$INSERT INTO users (email, password_hash, display_name)
       VALUES ('Case@Test.test', repeat('x', 30), 'Uppercase')$q$,
    '23514', 'email must be stored lower-case');

SELECT lms_test.expect_failure(
    $q$INSERT INTO users (email, password_hash, display_name)
       VALUES ('lecturer@lms.test', repeat('x', 30), 'Duplicate')$q$,
    '23505', 'duplicate email rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO users (email, password_hash, display_name, mfa_enabled)
       VALUES ('mfa@lms.test', repeat('x', 30), 'MFA', true)$q$,
    '23514', 'MFA enabled without a secret rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO course_staff (course_id, user_id, staff_role)
       VALUES ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
               '33333333-3333-3333-3333-333333333333', 'student')$q$,
    '23514', 'invalid course staff role rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO course_staff (course_id, user_id, staff_role)
       VALUES ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
               '33333333-3333-3333-3333-333333333333', 'lecturer')$q$,
    '23514', 'course staff role must be held by the user');

-- ---------------------------------------------------------------------------
-- Submissions and resubmission history
-- ---------------------------------------------------------------------------
SELECT lms_test.expect_failure(
    $q$INSERT INTO submissions (assignment_id, student_id, storage_key,
                                original_name, mime_type, size_bytes)
       VALUES ('77777777-7777-7777-7777-777777777777',
               '33333333-3333-3333-3333-333333333333', 'sub/quiz/v1/a',
               'quiz.pdf', 'application/pdf', 10485761)$q$,
    '23514', 'submission above 10 MiB rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO submissions (assignment_id, student_id, storage_key,
                                original_name, mime_type, size_bytes)
       VALUES ('77777777-7777-7777-7777-777777777777',
               '33333333-3333-3333-3333-333333333333',
               'https://bucket.example.com/quiz.pdf',
               'quiz.pdf', 'application/pdf', 1024)$q$,
    '23514', 'public storage URL rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO submissions (assignment_id, student_id, storage_key,
                                original_name, mime_type, size_bytes)
       VALUES ('77777777-7777-7777-7777-777777777777',
               '55555555-5555-5555-5555-555555555555', 'sub/quiz/v1/admin',
               'quiz.pdf', 'application/pdf', 1024)$q$,
    '23514', 'submission by a non-enrolled user rejected');

-- One attempt on the no-resubmission assignment, then a second must fail.
INSERT INTO submissions (assignment_id, student_id, storage_key,
                         original_name, mime_type, size_bytes)
VALUES ('77777777-7777-7777-7777-777777777777',
        '33333333-3333-3333-3333-333333333333', 'sub/quiz/v1/ok',
        'quiz.pdf', 'application/pdf', 1024);

SELECT lms_test.expect_failure(
    $q$INSERT INTO submissions (assignment_id, student_id, storage_key,
                                original_name, mime_type, size_bytes)
       VALUES ('77777777-7777-7777-7777-777777777777',
               '33333333-3333-3333-3333-333333333333', 'sub/quiz/v2/ok',
               'quiz.pdf', 'application/pdf', 1024)$q$,
    '23514', 'resubmission blocked when allow_resubmission is false');

-- Late detection on a past-due assignment.
INSERT INTO submissions (assignment_id, student_id, storage_key,
                         original_name, mime_type, size_bytes)
VALUES ('ffffffff-ffff-ffff-ffff-ffffffffffff',
        '33333333-3333-3333-3333-333333333333', 'sub/lab-1/v1/late',
        'lab.pdf', 'application/pdf', 4096);

DO $t$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM submissions
         WHERE assignment_id = 'ffffffff-ffff-ffff-ffff-ffffffffffff'
           AND student_id = '33333333-3333-3333-3333-333333333333'
           AND status = 'late'
    ) THEN
        RAISE EXCEPTION 'FAIL [late]: past-due submission was not marked late';
    END IF;
END
$t$;

-- A second attempt on the resubmitting assignment supersedes the first.
INSERT INTO submissions (submission_id, assignment_id, student_id, storage_key,
                         original_name, mime_type, size_bytes)
VALUES ('88888888-8888-8888-8888-888888888888',
        'eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee',
        '33333333-3333-3333-3333-333333333333', 'sub/essay-1/v2/9f2c',
        'essay1-v2.pdf', 'application/pdf', 204800);

DO $t$
BEGIN
    IF (SELECT status FROM submissions
         WHERE submission_id = '99999999-9999-9999-9999-999999999999') <> 'superseded' THEN
        RAISE EXCEPTION 'FAIL [supersede]: previous attempt was not retired';
    END IF;

    IF (SELECT count(*) FROM submissions
         WHERE assignment_id = 'eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee'
           AND student_id = '33333333-3333-3333-3333-333333333333'
           AND status <> 'superseded') <> 1 THEN
        RAISE EXCEPTION 'FAIL [supersede]: more than one live attempt exists';
    END IF;
END
$t$;

-- A third attempt retires the second one too, leaving the second ungraded.
INSERT INTO submissions (submission_id, assignment_id, student_id,
                         storage_key, original_name, mime_type, size_bytes)
VALUES ('19191919-1919-1919-1919-191919191919',
        'eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee',
        '33333333-3333-3333-3333-333333333333', 'sub/essay-1/v3/9f2c',
        'essay1-v3.pdf', 'application/pdf', 204800);

DO $t$
BEGIN
    IF (SELECT status FROM submissions
         WHERE submission_id = '88888888-8888-8888-8888-888888888888') <> 'superseded' THEN
        RAISE EXCEPTION 'FAIL [supersede]: third attempt did not retire the second';
    END IF;
END
$t$;

-- ---------------------------------------------------------------------------
-- Grading rules
-- ---------------------------------------------------------------------------
SELECT lms_test.expect_failure(
    $q$UPDATE submissions
          SET assignment_id = '77777777-7777-7777-7777-777777777777'
        WHERE submission_id = '19191919-1919-1919-1919-191919191919'$q$,
    '23514', 'submission ownership is immutable');

SELECT lms_test.expect_failure(
    $q$INSERT INTO grades (submission_id, grader_id, score)
       VALUES ('88888888-8888-8888-8888-888888888888',
               '11111111-1111-1111-1111-111111111111', 50)$q$,
    '23514', 'superseded submission cannot be graded');

DO $t$
DECLARE
    v_submission UUID;
BEGIN
    SELECT submission_id INTO v_submission
      FROM submissions
     WHERE assignment_id = 'ffffffff-ffff-ffff-ffff-ffffffffffff'
       AND student_id = '33333333-3333-3333-3333-333333333333'
       AND status <> 'superseded';

    INSERT INTO grades (submission_id, grader_id, score, feedback)
    VALUES (v_submission, '22222222-2222-2222-2222-222222222222', 70, 'Pass');

    UPDATE grades SET score = 92, feedback = 'Strong pass'
     WHERE submission_id = v_submission;

    IF (SELECT score FROM grades WHERE submission_id = v_submission) <> 92 THEN
        RAISE EXCEPTION 'FAIL [regrade]: staff regrade did not apply';
    END IF;
END
$t$;

SELECT lms_test.expect_failure(
    $q$UPDATE grades SET score = 100.01
        WHERE submission_id = (
            SELECT submission_id FROM submissions
             WHERE assignment_id = 'ffffffff-ffff-ffff-ffff-ffffffffffff'
               AND student_id = '33333333-3333-3333-3333-333333333333'
               AND status <> 'superseded')$q$,
    '23514', 'grade above 100 rejected');

SELECT lms_test.expect_failure(
    $q$UPDATE grades SET score = -0.01
        WHERE submission_id = (
            SELECT submission_id FROM submissions
             WHERE assignment_id = 'ffffffff-ffff-ffff-ffff-ffffffffffff'
               AND student_id = '33333333-3333-3333-3333-333333333333'
               AND status <> 'superseded')$q$,
    '23514', 'negative grade rejected');

SELECT lms_test.expect_failure(
    $q$INSERT INTO grades (submission_id, grader_id, score)
       VALUES ('19191919-1919-1919-1919-191919191919',
               '33333333-3333-3333-3333-333333333333', 70)$q$,
    '23514', 'students cannot grade');

-- ---------------------------------------------------------------------------
-- Flashcards and views
-- ---------------------------------------------------------------------------
SELECT lms_test.expect_failure(
    $q$INSERT INTO review_history (user_id, flashcard_id, rating)
       VALUES ('33333333-3333-3333-3333-333333333333',
               'dddddddd-dddd-dddd-dddd-dddddddddddd', 6)$q$,
    '23514', 'SM-2 rating above 5 rejected');

DO $t$
BEGIN
    IF (SELECT count(*) FROM v_due_cards
         WHERE user_id = '33333333-3333-3333-3333-333333333333') <> 1 THEN
        RAISE EXCEPTION 'FAIL [due_cards]: expected one card due';
    END IF;

    IF (SELECT count(*) FROM v_course_roster
         WHERE course_id = 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb') <> 4 THEN
        RAISE EXCEPTION 'FAIL [roster]: expected 2 staff + 2 students';
    END IF;

    IF (SELECT score FROM v_gradebook
         WHERE assignment_id = 'eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee') IS NOT NULL THEN
        RAISE EXCEPTION 'FAIL [gradebook]: live resubmission should be ungraded';
    END IF;
END
$t$;

-- ---------------------------------------------------------------------------
-- SM-2 recording (schedule + history in one call)
-- ---------------------------------------------------------------------------
DO $t$
BEGIN
    PERFORM record_review('33333333-3333-3333-3333-333333333333',
                          'dddddddd-dddd-dddd-dddd-dddddddddddd', 5);
    PERFORM record_review('33333333-3333-3333-3333-333333333333',
                          'dddddddd-dddd-dddd-dddd-dddddddddddd', 4);

    IF (SELECT count(*) FROM review_history
         WHERE user_id = '33333333-3333-3333-3333-333333333333'
           AND flashcard_id = 'dddddddd-dddd-dddd-dddd-dddddddddddd') <> 2 THEN
        RAISE EXCEPTION 'FAIL [sm2]: review_history rows were not written';
    END IF;

    IF (SELECT repetition_count FROM card_progress
         WHERE user_id = '33333333-3333-3333-3333-333333333333'
           AND flashcard_id = 'dddddddd-dddd-dddd-dddd-dddddddddddd') <> 2 THEN
        RAISE EXCEPTION 'FAIL [sm2]: repetition count did not advance';
    END IF;

    IF (SELECT interval_days FROM card_progress
         WHERE user_id = '33333333-3333-3333-3333-333333333333'
           AND flashcard_id = 'dddddddd-dddd-dddd-dddd-dddddddddddd') <> 6 THEN
        RAISE EXCEPTION 'FAIL [sm2]: second successful review should schedule 6 days';
    END IF;

    IF (SELECT due_at FROM card_progress
         WHERE user_id = '33333333-3333-3333-3333-333333333333'
           AND flashcard_id = 'dddddddd-dddd-dddd-dddd-dddddddddddd') <= now() THEN
        RAISE EXCEPTION 'FAIL [sm2]: due_at was not moved into the future';
    END IF;
END
$t$;

SELECT lms_test.expect_failure(
    $q$SELECT record_review('33333333-3333-3333-3333-333333333333',
                            'dddddddd-dddd-dddd-dddd-dddddddddddd', 6)$q$,
    '23514', 'SM-2 rating outside 0-5 rejected');

SELECT lms_test.expect_failure(
    $q$UPDATE review_history SET rating = 0$q$,
    '42501', 'review_history update blocked');

SELECT lms_test.expect_failure(
    $q$DELETE FROM review_history$q$,
    '42501', 'review_history delete blocked');

-- ---------------------------------------------------------------------------
-- Audit trail
-- ---------------------------------------------------------------------------
SET LOCAL lms.actor_user_id = '11111111-1111-1111-1111-111111111111';

INSERT INTO audit_logs (event_type, outcome, target_type, target_id)
VALUES ('test.fixture', 'success', 'course', 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb');

DO $t$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM audit_logs
         WHERE event_type = 'test.fixture'
           AND actor_user_id = '11111111-1111-1111-1111-111111111111'
    ) THEN
        RAISE EXCEPTION 'FAIL [audit actor]: session actor was not applied';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM audit_logs WHERE event_type = 'grade.updated'
    ) THEN
        RAISE EXCEPTION 'FAIL [audit grades]: regrade was not audited';
    END IF;
END
$t$;

SELECT lms_test.expect_failure(
    $q$UPDATE audit_logs SET outcome = 'failure'$q$,
    '42501', 'audit_logs update blocked');

SELECT lms_test.expect_failure(
    $q$DELETE FROM audit_logs$q$,
    '42501', 'audit_logs delete blocked');

SELECT lms_test.expect_failure(
    $q$TRUNCATE audit_logs$q$,
    '42501', 'audit_logs truncate blocked');

-- ---------------------------------------------------------------------------
-- Soft delete: a purged account releases its email
-- ---------------------------------------------------------------------------
UPDATE users SET deleted_at = now()
 WHERE user_id = '66666666-6666-6666-6666-666666666666';

INSERT INTO users (email, password_hash, display_name)
VALUES ('temp@lms.test', repeat('x', 30), 'Temp Re-registered');

DO $t$
BEGIN
    IF (SELECT count(*) FROM v_active_users
         WHERE user_id = '66666666-6666-6666-6666-666666666666') <> 0 THEN
        RAISE EXCEPTION 'FAIL [soft delete]: deleted account still visible';
    END IF;
END
$t$;

DO $t$
BEGIN
    RAISE NOTICE 'all lms schema assertions passed';
END
$t$;

ROLLBACK;
