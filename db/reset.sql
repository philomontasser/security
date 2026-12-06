-- reset.sql
-- Development only. Destroys every lms object in the current database.

DROP SCHEMA IF EXISTS lms CASCADE;
DROP SCHEMA IF EXISTS lms_test CASCADE;
