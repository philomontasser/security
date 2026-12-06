# Recall — application

Flask application for the LMS described in `Recaller_Security_First_Milestone_Proposal.pdf`.
The database lives in `../db/`; this app only reads and writes it.

Deployment target: Ubuntu Server LTS VM, LAN only, Nginx → Gunicorn → Flask → PostgreSQL.
For the container path, see `../deploy/README.md`; this file documents the
native install.

## What is implemented

- Argon2id password hashing, administrator-created accounts (no public sign-up).
- TOTP multi-factor authentication, secret encrypted at rest.
- Secure session cookies, lifetime limit, session state cleared on login.
- Server-side RBAC with course scoping on every route, including downloads.
- CSRF protection, login throttling, security headers, no stack traces to users.
- Upload allow-list, 10 MiB cap, signature check, random storage keys, files
  stored outside the web root, authorised download route.
- Audit events in `lms.audit_logs` (logins, failures, denials, role changes,
  uploads, submissions); grade changes are audited by the database itself.
- SM-2 reviews recorded through `lms.record_review()`, so the schedule update
  and the history event commit together.

## Local development

```bash
cd app
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

copy .env.example .env          # then edit

flask --app recall init-db      # verifies the schema exists (does not create it)
flask --app recall create-admin --email admin@recall.local
flask --app recall seed-demo    # optional: lecturer, assistant, two students, content
flask --app recall check-config # warns about development defaults
flask --app recall run --debug
```

The schema itself comes from `../db/install.sql`; this app never creates tables.

### Environment

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Flask signing key. Required in production. |
| `DATABASE_URL` | `postgresql+psycopg://lms_app:...@127.0.0.1:5432/lms` |
| `SESSION_COOKIE_SECURE` | `1` under HTTPS (production), `0` for local HTTP. |
| `MFA_KEY` | Fernet key for TOTP secrets. Falls back to a key derived from `SECRET_KEY` for development; set a distinct one in production. Changing it after enrolment makes existing TOTP secrets unreadable. |
| `UPLOAD_DIR` | Directory for uploaded files, outside the web root. |
| `TIMEZONE` | Zone used to read `datetime-local` due dates and display timestamps. |
| `TRUST_PROXY` | `1` only when Nginx is the single trusted reverse proxy, so the client IP is recorded correctly. |
| `REQUIRE_MFA` | `1` in production. Every account must confirm an authenticator before using the app. |

## Production (Ubuntu Server LTS, LAN only)

1. Create a system user and install:
   ```bash
   sudo useradd --system --home /opt/recall --shell /usr/sbin/nologin recall
   sudo mkdir -p /opt/recall /var/lib/recall/uploads
   sudo chown -R recall:recall /opt/recall /var/lib/recall
   ```
2. Copy the app to `/opt/recall/app` and build a venv as `recall`. Keep `.env`
   readable only by that user (`chmod 600`), and generate its secrets on the VM:
   `python -c "import secrets; print(secrets.token_urlsafe(48))"` and
   `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
3. PostgreSQL: listen on `localhost` only (`listen_addresses = 'localhost'`), create
   the database and schema with `db/install.sql`, then create the app login:
   ```bash
   psql "$ADMIN_DATABASE_URL" -v app_password='...' -f db/ops/00_app_role.sql
   ```
   `ADMIN_DATABASE_URL` is the superuser connection used only for installation;
   the app's `.env` uses the `lms_app` credentials.
4. Run `flask --app recall check-config` as the service user before starting Gunicorn.
5. Gunicorn unit `/etc/systemd/system/recall.service`:
   ```ini
   [Unit]
   Description=Recall LMS
   After=network.target postgresql.service

   [Service]
   User=recall
   Group=recall
   WorkingDirectory=/opt/recall/app
   EnvironmentFile=/opt/recall/app/.env
   ExecStart=/opt/recall/app/.venv/bin/gunicorn -w 1 --threads 8 -b 127.0.0.1:8000 "recall:create_app()"
   NoNewPrivileges=true
   PrivateTmp=true
   Restart=on-failure

   [Install]
   WantedBy=multi-user.target
   ```
   One process with threads keeps the in-memory login limiter coherent across
   all requests. If you ever run multiple Gunicorn processes, point
   `RATELIMIT_STORAGE_URI` at a shared store first.
6. Nginx: TLS with the self-signed certificate the proposal specifies.
   Generate one with:
   ```bash
   sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
     -keyout /etc/ssl/private/recall.key -out /etc/ssl/certs/recall.crt \
     -subj "/CN=recall.university.local"
   ```
   Then proxy to `127.0.0.1:8000` with `client_max_body_size 10m` and the
   headers Flask needs:
   ```nginx
   location / {
       proxy_pass http://127.0.0.1:8000;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
       proxy_set_header X-Forwarded-Proto $scheme;
   }
   ```
   Set `TRUST_PROXY=1` and `SESSION_COOKIE_SECURE=1` in `.env`.
7. UFW: `default deny incoming`, allow `443/tcp` from the university LAN, allow
   `22/tcp` only from the administrator network. Nothing else.
8. Backups: daily `pg_dump` plus a copy of `UPLOAD_DIR`; restrict permissions;
   perform and document one restore test.

### Backups and restore test

Run as a user that can read the `lms` database and `UPLOAD_DIR`; write to a
directory only administrators can read (`chmod 700`).

```bash
stamp=$(date +%F)
pg_dump -Fc -d "$DATABASE_URL" -f "/var/backups/recall/db-$stamp.dump"
tar -C /var/lib/recall -czf "/var/backups/recall/uploads-$stamp.tgz" uploads
```

Restore test on a scratch database (never on the live one):

```bash
createdb recall_restore_test
pg_restore -d recall_restore_test /var/backups/recall/db-"$stamp".dump
psql -d recall_restore_test -c "SELECT count(*) FROM lms.users;"
# then extract the upload archive to a scratch directory and open one file
dropdb recall_restore_test
```

Record the date, backup file, row counts and the file opened. A backup that has
not been restored is not evidence.

Application and Gunicorn logs go to journald (`journalctl -u recall`); restrict
access with the systemd unit and do not copy logs into the web root.


## Tests

```bash
cd app
pytest -q
```

The tests use the Flask test client against the configured database. They
truncate the application tables before each test, so point `TEST_DATABASE_URL`
at the throwaway development database only — never at production.

Set `ADMIN_DATABASE_URL` if the superuser connection differs from
`postgresql+psycopg://postgres:postgres@127.0.0.1:55432/lms`.
