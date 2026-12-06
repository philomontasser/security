-- install.sql
-- Installs the whole lms schema into the current database.
--
--   psql "$DATABASE_URL" -f install.sql
--
-- Runs inside one transaction: either the full schema lands or nothing does.

\set ON_ERROR_STOP on

BEGIN;

\ir 00_bootstrap.sql
\ir 01_identity.sql
\ir 02_flashcards.sql
\ir 03_content_grading.sql
\ir 04_audit.sql
\ir 05_triggers.sql
\ir 06_views.sql
\ir seed/900_roles.sql

COMMIT;
