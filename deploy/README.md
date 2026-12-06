# Recall — container deployment

This directory packages the same Flask/Gunicorn/Nginx/PostgreSQL stack as
`app/README.md` into three containers. Docker is only the packaging: the
application code, the schema in `../db/`, and every security control are
unchanged.

```
LAN → UFW → web (Nginx, 443) → app (Gunicorn, internal) → db (PostgreSQL, internal)
```

Only `web` publishes a port. The database sits on an internal-only network;
the application is reachable only from the `web` container.

## Prerequisites

- Ubuntu Server LTS VM with Docker Engine and the Compose plugin.
- The project copied to `/opt/recall` (for example with `git clone` or `scp`).
- A university LAN subnet that is allowed to reach port 443.

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"   # log out and back in
```

If your Ubuntu release does not provide `docker-compose-v2`, install Docker
Engine and the Compose plugin from Docker's own repository. `docker compose
version` must report v2.

## 1. Configure secrets

```bash
cd /opt/recall/deploy
cp .env.example .env
chmod 600 .env

# Generate strong values and write them in place.
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" .env
sed -i "s|^LMS_APP_PASSWORD=.*|LMS_APP_PASSWORD=$(openssl rand -hex 24)|" .env
sed -i "s|^SECRET_KEY=.*|SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')|" .env
```

The two passwords are hex so they are safe inside the database URL. Leave
`MFA_KEY` blank to derive it from `SECRET_KEY`, or generate a separate Fernet
key after the first build:

```bash
docker compose build
docker compose run --rm --no-deps app \
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Paste the result into `.env` as `MFA_KEY=...` and restart:

```bash
docker compose up -d
```

Set `MFA_KEY` before creating any accounts: changing it later makes existing
TOTP secrets unreadable.

Set `RECALL_HOSTNAME` to the name users will see in the certificate (default
`recall.university.local`). Set `WEB_PORT=443` unless something else already
uses 443 on the VM.

## 2. Start

```bash
docker compose up -d --build
docker compose ps
```

On the first boot only, the `db` container runs `db-init.sh`, which installs the
schema from `../db/install.sql` and creates the least-privileged `lms_app`
login. The `pgdata` volume keeps the database afterwards; the script does not
run again.

The `web` container generates a self-signed certificate into the `certs` volume
if one is not already present. Browsers will warn until users verify the
fingerprint:

```bash
docker compose exec web openssl x509 \
  -in /etc/nginx/certs/recall.crt -noout -fingerprint -sha256
```

## 3. Create the first administrator

```bash
docker compose exec app flask --app recall create-admin --email admin@recall.local
```

The command prompts for a password. Sign in at `https://<vm-host>/` and enrol an
authenticator app when prompted. Every account must confirm MFA before using the
rest of the application.

Optional demo data:

```bash
docker compose exec app flask --app recall seed-demo
```

## 4. Verify

```bash
curl -k https://localhost/healthz          # {"status":"ok"}
docker compose ps                          # only web publishes a port
docker compose logs --tail=50 app
```

Confirm the host exposes only 443 (and 22 for management):

```bash
sudo ss -ltnp | grep -E ':(443|8000|5432)\b'
```

`8000` and `5432` must not appear.

Schema acceptance suite on a scratch database:

```bash
docker compose exec -T db createdb -U postgres recall_verify
docker compose exec -T db psql -U postgres -d recall_verify -f /db/install.sql
docker compose exec -T db psql -U postgres -d recall_verify -f /db/tests/verify.sql
docker compose exec -T db dropdb -U postgres recall_verify
```

## 5. Firewall

```bash
sudo ufw default deny incoming
sudo ufw allow from <LAN_CIDR> to any port 443 proto tcp
sudo ufw allow from <MGMT_CIDR> to any port 22 proto tcp
sudo ufw enable
```

Do not allow 5432 or 8000. PostgreSQL and Gunicorn are container-internal.

## 6. Backups and restore test

Backups are `pg_dump` plus a tar of the uploads volume. Restrict the backup
directory to administrators (`chmod 700`).

```bash
sudo mkdir -p /var/backups/recall
stamp=$(date +%F)

docker compose exec -T db pg_dump -U postgres -Fc lms \
  > "/var/backups/recall/db-$stamp.dump"

docker run --rm \
  -v recall_uploads:/data:ro \
  -v /var/backups/recall:/backup \
  alpine tar -C /data -czf "/backup/uploads-$stamp.tgz" .
```

Restore test (never on the live database):

```bash
docker compose exec -T db createdb -U postgres recall_restore
docker compose exec -T db pg_restore -U postgres -d recall_restore \
  < "/var/backups/recall/db-$stamp.dump"
docker compose exec -T db psql -U postgres -d recall_restore \
  -c "SELECT count(*) FROM lms.users;"

# extract the uploads archive to a scratch directory and open one file
mkdir -p /tmp/recall-restore
tar -C /tmp/recall-restore -xzf "/var/backups/recall/uploads-$stamp.tgz"
ls /tmp/recall-restore

docker compose exec -T db dropdb -U postgres recall_restore
```

Record the date, file names, row count and the file you opened. A backup that
has not been restored is not evidence.

For a daily run, install the helper and add a root cron entry:

```bash
sudo install -m 700 backup.sh /usr/local/sbin/recall-backup.sh
sudo crontab -e
```

```cron
0 2 * * * COMPOSE_DIR=/opt/recall/deploy /usr/local/sbin/recall-backup.sh >> /var/log/recall-backup.log 2>&1
```

The script does not delete old backups. Set retention to match university
policy and keep the backup directory readable only by administrators.

## 7. Upgrades

```bash
cd /opt/recall
# copy the new source over the old one
cd deploy
docker compose build --pull
docker compose up -d
```

The schema has no migration tool by design. If `db/*.sql` changes, plan the
data migration explicitly; `docker compose down -v` destroys the database and
uploads and is only for a deliberate reset.

## Useful commands

```bash
docker compose ps
docker compose logs -f app
docker compose logs -f web
docker compose exec app flask --app recall check-config
docker compose exec app flask --app recall init-db
docker compose restart app
```

## Operational notes

- The app container runs as a non-root user with a read-only root filesystem,
  a writable uploads volume and `/tmp` tmpfs, `no-new-privileges`, and all
  capabilities dropped.
- Gunicorn runs one process with threads so the in-memory login limiter is
  coherent. Do not add workers without a shared limiter store.
- The self-signed certificate is the proposal's initial approach. Replace it
  with a university-trusted certificate by placing `recall.crt`/`recall.key`
  in the `certs` volume and restarting `web`.
- Docker daemon access is root-equivalent. Restrict membership of the `docker`
  group to administrators.
- The database passwords are applied only when the `pgdata` volume is first
  created. Changing `POSTGRES_PASSWORD` or `LMS_APP_PASSWORD` later requires
  updating the corresponding role inside PostgreSQL; it does not happen
  automatically.
