-- 00_bootstrap.sql
-- Creates the schema container. Run via install.sql, or manually before any
-- other file. Tables are written unqualified and rely on search_path, so the
-- whole module can be moved to another schema by changing this one line.

CREATE SCHEMA IF NOT EXISTS lms;

SET search_path = lms, public;

COMMENT ON SCHEMA lms IS
  'Learning management system: identity, courses, flashcards, materials, grading, audit.';
