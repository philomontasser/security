# Headscale control plane (remote access)

The application has no public ingress. This stack publishes only 80/443 and
runs the coordination server that lets enrolled devices reach
`https://recall.tail.philo.build:8443` over WireGuard.

## Services

| Service | Image | Exposure |
|---|---|---|
| `caddy` | `caddy:2-alpine` | host 80/443; terminates TLS with a Let's Encrypt certificate for `headscale.philo.build` |
| `headscale` | `headscale/headscale:v0.29.8` | internal only, port 8080 |

## First run

```bash
cd deploy/headscale
docker compose up -d
docker compose exec headscale headscale configtest
```

DNS: create a DNS-only `A` record `headscale.philo.build` pointing at the public
IP. Ports 80 and 443 must reach this host. Caddy obtains the certificate with
TLS-ALPN-01; no HTTP challenge is required.

## Users, keys and devices

```bash
# create the first user
docker compose exec headscale headscale users create philo

# list users (the numeric id is required for keys and registration)
docker compose exec headscale headscale users list

# single-use enrolment key, valid 30 days
docker compose exec headscale headscale preauthkeys create --user 1 --expiration 720h

# approve a browser login instead of using a key
docker compose exec headscale headscale auth list
docker compose exec headscale headscale auth register --auth-id <id> --user philo

# list, rename and remove nodes
docker compose exec headscale headscale nodes list
docker compose exec headscale headscale nodes rename <name> --identifier <id>
docker compose exec headscale headscale nodes delete --identifier <id> --force
```

On the client, install Tailscale and choose the custom coordination server
`https://headscale.philo.build`, or run:

```bash
tailscale up --login-server https://headscale.philo.build --authkey <key> --hostname <name>
```

On Windows the tray application (`tailscale-ipn.exe`) must remain running;
headless `tailscale up` alone leaves the node in `NoState` on client 1.106.

## Policy

`policy.hujson` is deny-by-default and allows members to reach `tcp/8443` only.
It does not grant SSH, PostgreSQL, Docker or ICMP. Enrolled endpoints are still
untrusted: the application requires its own login and MFA.

## Host firewall and DDNS

- Inbound 80/443 from any address.
- Inbound 8443 from `LocalSubnet` and `100.64.0.0/10` only. Do **not** forward
  8443 on the router.
- `C:\Users\philo\recall-ddns\update-dns.ps1` updates the Cloudflare A record
  every five minutes through the `Recall-DDNS` scheduled task.
- The host resolves `headscale.philo.build` to `127.0.0.1` through the hosts
  file because the router does not support hairpin NAT.

## Backup

Back up the Headscale state (`db.sqlite` and `noise_private.key`) with the
application backup. Losing them means every device must be re-enrolled.
