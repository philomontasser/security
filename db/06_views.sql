-- 06_views.sql
-- Read models the application can rely on without re-deriving soft-delete,
-- live-submission and due-card rules every time.

SET search_path = lms, public;

-- Live accounts only.
CREATE VIEW v_active_users AS
SELECT user_id, email, display_name, status, mfa_enabled, created_at
  FROM users
 WHERE deleted_at IS NULL;

-- Everyone attached to a course, whether by enrolment or staffing.
CREATE VIEW v_course_roster AS
SELECT c.course_id,
       c.code       AS course_code,
       c.title      AS course_title,
       u.user_id,
       u.display_name,
       u.email,
       'student'::text AS member_role,
       e.status::text  AS membership_status,
       e.enrolled_at   AS joined_at
  FROM enrollments e
  JOIN courses c ON c.course_id = e.course_id
  JOIN users   u ON u.user_id   = e.student_id
 WHERE c.deleted_at IS NULL
   AND u.deleted_at IS NULL
UNION ALL
SELECT c.course_id,
       c.code,
       c.title,
       u.user_id,
       u.display_name,
       u.email,
       cs.staff_role::text,
       'active'::text,
       cs.assigned_at
  FROM course_staff cs
  JOIN courses c ON c.course_id = cs.course_id
  JOIN users   u ON u.user_id   = cs.user_id
 WHERE c.deleted_at IS NULL
   AND u.deleted_at IS NULL;

-- One row per student and assignment: the live attempt plus its grade, if any.
CREATE VIEW v_gradebook AS
SELECT a.assignment_id,
       a.course_id,
       a.title          AS assignment_title,
       a.due_at,
       s.submission_id,
       s.student_id,
       u.display_name   AS student_name,
       s.submitted_at,
       s.status         AS submission_status,
       g.grade_id,
       g.score,
       g.feedback,
       g.graded_at,
       g.grader_id
  FROM assignments a
  JOIN submissions s
    ON s.assignment_id = a.assignment_id
   AND s.status <> 'superseded'
  JOIN users u ON u.user_id = s.student_id
  LEFT JOIN grades g ON g.submission_id = s.submission_id
 WHERE a.deleted_at IS NULL
   AND u.deleted_at IS NULL;

-- The SM-2 review queue: cards that are due now for each user.
CREATE VIEW v_due_cards AS
SELECT cp.user_id,
       cp.flashcard_id,
       f.deck_id,
       d.course_id,
       d.name          AS deck_name,
       f.prompt,
       cp.due_at,
       cp.interval_days,
       cp.ease_factor
  FROM card_progress cp
  JOIN flashcards f ON f.flashcard_id = cp.flashcard_id
  JOIN decks      d ON d.deck_id      = f.deck_id
 WHERE cp.due_at <= now()
   AND f.deleted_at IS NULL
   AND d.deleted_at IS NULL;

COMMENT ON VIEW v_course_roster IS 'Students and staff attached to a course, with their role.';
COMMENT ON VIEW v_gradebook IS 'Live submission per student/assignment, joined to its grade.';
COMMENT ON VIEW v_due_cards IS 'Cards currently due, for the review queue.';
