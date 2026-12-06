#!/bin/sh
set -e

: "${LMS_APP_PASSWORD:?LMS_APP_PASSWORD must be set}"

echo "installing the Recall schema"
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f /db/install.sql

echo "creating the least-privileged lms_app role"
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
    -v app_password="$LMS_APP_PASSWORD" \
    -f /db/ops/00_app_role.sql
