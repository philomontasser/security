# Recall

University-LAN learning platform from the *Security First Milestone Proposal*
(KH6000CMD – Security). Flashcard review with SM-2, lecture materials,
assignments, manual grading, and audit logging.

The stack is deliberately the one in the proposal: Nginx → Gunicorn → Flask →
SQLAlchemy → PostgreSQL, on an Ubuntu Server LTS VM. It is not exposed to the
public internet.

## Layout

| Path | Contents |
|---|---|
| `db/` | PostgreSQL schema, triggers, seed data, least-privilege app role and the schema test suite |
| `app/` | Flask application, templates, CLI and pytest suite |
| `SECURITY.md` | Control map, OWASP Top 10 mapping, access-control matrix and test evidence |

Start with `db/README.md`, then `app/README.md`, then `SECURITY.md`.

## Quick start (local)

```bash
# 1. Schema (needs a PostgreSQL superuser)
psql "$ADMIN_DATABASE_URL" -v ON_ERROR_STOP=1 -f db/install.sql
psql "$ADMIN_DATABASE_URL" -v app_password='...' -f db/ops/00_app_role.sql

# 2. Schema acceptance suite
psql "$ADMIN_DATABASE_URL" -v ON_ERROR_STOP=1 -f db/tests/verify.sql

# 3. Application
cd app
python -m venv .venv && .venv\Scripts\activate      # Windows
pip install -r requirements.txt
copy .env.example .env                              # then edit
flask --app recall init-db
flask --app recall create-admin --email admin@recall.local
flask --app recall run

# 4. Application tests
pytest -q
```

`db/install.sql` is the only source of truth for the schema; the application
never creates or migrates tables. The tests truncate the development database,
so never point them at production.

## Deployment

Two supported deployment paths, both on an Ubuntu Server LTS VM:

- **Containers (recommended, easiest):** `deploy/` contains a three-service
  Docker Compose stack (`db`, `app`, `web`). See `deploy/README.md`.
- **Native:** `app/README.md` contains the service-user, systemd/Gunicorn,
  Nginx, UFW and backup steps.

Both use the same schema in `db/` and the same Flask application. Docker is
only packaging: the stack remains Nginx → Gunicorn → Flask → PostgreSQL, and
only port 8443 is published to the LAN.

## Remote access (Headscale + WireGuard)

The application is **not** published to the internet. `deploy/headscale/`
contains a self-hosted [Headscale](https://headscale.net/) control plane behind
Caddy. Caddy publishes 80/443; the router forwards only those ports. Devices
enrol with a single-use pre-auth key (or an administrator-approved login), join
the tailnet and reach `https://recall.tail.philo.build:8443` over WireGuard.
The ACL in `deploy/headscale/policy.hujson` is deny-by-default and permits only
`tcp/8443`.

The Windows workstation that hosts the prototype also runs the Tailscale
client. It must stay awake with Docker Desktop and the Tailscale tray
application running: the tray app, not the headless CLI, keeps the node online
on client 1.106. See `deploy/headscale/README.md` for the runbook, the DDNS
task and the firewall rules.

## Evidence

`docs/evidence/` contains the raw outputs used in the report: pytest
(32 passed), Bandit (0 findings), pip-audit (no known vulnerabilities), live
HTTP/TLS checks and the external port scan. `docs/report.md` is the report
source; `docs/KH6000CMD_Security_Report_Recall_202300017.pdf` is the rendered
submission.
