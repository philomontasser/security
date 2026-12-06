## 3. Mitigation plan and hybrid security architecture

### 3.1 Risk treatment plan

Treatments were selected by risk reduction per unit of cost, not by novelty. The full plan, including owners and residual scores, is in the workbook; the sequencing is:

| Phase | Risks addressed | Actions | Cost | Rationale |
|---|---|---|---|---|
| Complete (this iteration) | R-01, R-02, R-03, R-07, R-08, R-12, R-18 | ORM, Argon2id, MFA, RBAC helper, CSRF, CSP, append-only audit, no public app ingress, container hardening | £0 | Directly removes the highest-likelihood internet threats |
| Phase 1 (0–4 weeks) | R-04, R-05, R-06, R-09, R-10, R-13, R-15, R-16, R-19, R-21, R-22 | `__Host-`/Strict cookies and idle timeout; ClamAV; full-disk and backup encryption; offsite immutable copy; Headscale OIDC + registration limits; trusted certificate; UPS; grade approval workflow | ~£100 one-off, ~£10/month | Closes the High residual risks that remain after code controls |
| Phase 2 (1–3 months) | R-11, R-14, R-17, R-20 | Quotas and monitoring; per-student tailnet identities and node expiry; CI dependency gate; GDPR export/erasure workflow; retention schedule | Staff time | Important but lower immediate likelihood, or procedural |
| Accept (documented) | R-13 residual, R-19 residual | Control-plane concentration and single-host availability accepted for the prototype; not accepted for a production university service | — | Remediation requires infrastructure the assessment did not provide |

### 3.2 Critical evaluation of cryptographic and authentication methods

**Password storage.** Four candidates were compared. PBKDF2-HMAC-SHA256 is FIPS-approved and simple but not memory-hard, so GPU and ASIC attackers gain a large advantage. bcrypt is memory-hard enough to resist GPUs but has a 72-byte input limit and a fixed 4 KiB memory footprint, which weakens it against modern hardware. scrypt is memory-hard with tunable parameters but has a history of implementation and parameter pitfalls. Argon2id (RFC 9106) combines data-independent and data-dependent memory access, giving resistance to both side-channel and GPU attacks, and is the OWASP-recommended default.

Recall uses `argon2.PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)` — 64 MiB and three iterations, matching the SRS minimum. Each hash carries a unique CSPRNG salt and its own parameters, so the cost can be raised later and old hashes re-hashed on next login. The trade-off is memory: each concurrent login consumes 64 MiB for the duration of the hash, which is why a single Gunicorn worker with eight threads is a deliberate limit. Argon2id was chosen over bcrypt because the assessment exposes password hashes in the threat model (database theft, R-09), where memory hardness matters most.

**Multi-factor authentication.** SMS OTP is excluded: SIM swapping and interception are well documented, and it depends on phone numbers the university would have to hold, increasing PII. Push notifications improve usability but inherit the MFA-fatigue attack unless number matching is enforced. FIDO2/WebAuthn is phishing-resistant and is the correct long-term choice for administrators and approvers, but it requires hardware tokens or platform authenticators and a registration/recovery workflow that was out of scope for this iteration. TOTP (RFC 6238) was selected because it is standards-based, offline, free, works on any phone, and materially raises the cost of credential stuffing. Its weakness — a real-time phishing proxy can relay a code — is recorded in R-02 and is the reason WebAuthn is phase-2.

TOTP secrets are encrypted at rest with Fernet, which is AES-128-CBC with an HMAC-SHA256 authentication tag and a timestamp. That is authenticated encryption and is adequate for a short secret, but the report is precise about it: it is **not** AES-256-GCM. The key lives in `MFA_KEY` outside the database, so a database-only compromise does not yield usable seeds. There are no hashed recovery codes; recovery is an administrator-initiated MFA reset, which is auditable but creates a help-desk social-engineering path (recorded in R-05).

**Session management versus JWT.** This is the most important deviation from the SRS, and it is deliberate. The SRS asks for short-lived RS256/EdDSA access tokens with refresh rotation and `__Host-` cookies. Recall is a server-rendered Flask application with a single origin and no separate API consumer; it uses Flask's signed, opaque session cookie backed by server-side Flask-Login state.

The comparison:

| Property | Opaque session (implemented) | Short-lived JWT + refresh (SRS target) |
|---|---|---|
| Token contents | Random identifier; no claims exposed | Signed claims readable by the client |
| Revocation | Delete server-side session; immediate | Requires a deny-list or short TTL; refresh family revocation |
| XSS impact | `HttpOnly` prevents JavaScript reading it | Access token in memory is stealable by XSS; refresh in `HttpOnly` cookie is not |
| CSRF | Cookie sent automatically, so CSRF tokens are mandatory (implemented) | Bearer header avoids CSRF but introduces storage and XSS trade-offs |
| Replay | Session fixation prevented by rotation; stolen cookie replayable until expiry | Sender-constrained tokens (DPoP) can prevent replay; not implemented here |
| Complexity | Low; one trust boundary | High; key distribution, rotation, clock skew, family reuse detection |
| Fit to architecture | Exact | Designed for stateless APIs and multiple consumers |

For a monolithic server-rendered app, the opaque session is the lower-risk design and is consistent with OWASP's session-management guidance. Implementing JWT only to satisfy a checkbox would add a second authentication path, a signing-key lifecycle and a refresh-token store, increasing attack surface without improving the browser flow. The honest position is therefore: **M06-03/M06-04 are not implemented, and the report justifies the deviation rather than claiming a control that does not exist.** If a mobile client or separate API is added, the design would be a 15-minute RS256 access token validated for `iss`, `aud`, `exp`, `nbf` and `jti`, a rotating refresh token in a `__Host-refresh` `HttpOnly`/`Secure`/`SameSite=Strict` cookie, hashed token families in PostgreSQL, and reuse detection that revokes the family. That design is specified in the roadmap but not deployed.

The implemented cookie attributes are `HttpOnly`, `Secure` (when HTTPS is enabled), `SameSite=Lax`, `Path=/` and an eight-hour lifetime, with Flask-Login `session_protection="strong"` and session clearing after login, MFA and password change. The gaps against M06-02 are the missing `__Host-` prefix and `SameSite=Strict`; both are one-line configuration changes but were not applied because the change alters the CSRF model and needs a full regression run. They are listed in the RTM as Partial, not Implemented.

**Encryption in transit.** Nginx offers TLS 1.3 and TLS 1.2 with AEAD suites; TLS 1.1 and 1.0 are refused, verified in test T-07. HSTS is set for one year with `includeSubDomains`. Inside the tailnet, WireGuard provides ChaCha20-Poly1305 with forward secrecy and no cipher negotiation, which removes a class of downgrade attacks. The application-to-database hop is inside an internal Docker network and is not separately encrypted; that is acceptable while both containers share a host, but a multi-host deployment would require TLS or mTLS on PostgreSQL.

The 8443 endpoint uses a self-signed certificate with only a Common Name and no Subject Alternative Name. That is a genuine weakness (R-15): it trains users to click through warnings and prevents reliable hostname verification. The remedy is a Cloudflare DNS-01 certificate for `recall.tail.philo.build` with a proper SAN, which is a configuration change to Nginx and is phase-1.

**Encryption at rest and key management.** Only TOTP seeds are encrypted at the application layer. Grades, names and emails are protected by database access control and host security, not by column encryption. AES-256-GCM with per-row nonces is the recommended target for grades and identity attributes, using an envelope scheme: a key-encryption key in the OS keystore or a KMS, and per-user or per-column data keys. Transparent data encryption (TDE) would protect the volume but not a `pg_dump` or a query result, so it is complementary rather than sufficient. The prototype's `.env` key management is a single point of failure (R-18); a production deployment should move to a secrets manager with rotation and audit. Cryptographic erasure (M07-05) depends on per-student DEKs and was not attempted.

**Authorisation model.** RBAC with eight roles was chosen over ABAC because the university's duties map cleanly to job functions and because ABAC policy engines add operational complexity. The model is coarse: academic managers and student administration hold oversight across all departments because there is no user-to-department binding (M01-04, R-03 residual). ABAC would express "manager of department X" cleanly, but it requires attribute sources the university has not supplied. The implemented compromise is server-side, deny-by-default course access with explicit oversight roles, and an access-control matrix tested for every role.

### 3.3 Network segmentation and perimeter defence

Figure 1 is the target design for the Simpsons University data-centre expansion; Figure 2 is what is actually deployed. They are separated deliberately so the report does not imply that VLANs, an NGFW or a cloud tier exist today.

![Figure 1 Target segmented architecture with DMZ and encrypted cloud link](figures/fig1_target_network.png){width=100%}

The target places public services in a DMZ, the application in a VLAN with no internet route, the database in a data VLAN with no egress, and management tools out of band. The perimeter firewall is default-deny with stateful inspection and IDS/IPS; a WAF in front of Nginx provides virtual patching and rate limiting for HTTP. Cloud integration uses an IPsec site-to-site tunnel or mTLS, never a public database endpoint. Administrative access is through a jump host on the management VLAN, not from user subnets.

![Figure 2 Implemented deployment topology](figures/fig2_deployment.png){width=100%}

The implemented topology has one public surface: Caddy terminates TLS for `headscale.philo.build` on 80/443 and reverse-proxies to Headscale on an internal Docker network. The application's Nginx publishes 8443 on the host, but the router does not forward it; the Windows firewall allows 8443 only from `LocalSubnet` and `100.64.0.0/10`. The database has no published port and sits on an `internal: true` Docker network shared only with the app. Remote devices join the tailnet through Headscale and reach the app over WireGuard. The ACL is deny-by-default:

```hujson
{
  "acls": [
    { "action": "accept", "src": ["autogroup:member"], "dst": ["*:8443"] }
  ]
}
```

This means an enrolled device can reach the LMS port and nothing else — not SSH, not PostgreSQL, not the Docker API. It does not stop an enrolled device from attacking the application itself, which is why application authentication and MFA remain mandatory (R-14).

Three weaknesses are visible in Figure 2 and are recorded rather than glossed over. First, the control plane and the application share a host, so a kernel or Docker escape compromises both. Second, the host is a workstation with a dynamic residential IP; Cloudflare DDNS updates the A record every five minutes, and a stale record during an IP change causes a short outage. Third, hairpin NAT does not work on the router, so the host resolves `headscale.philo.build` to `127.0.0.1` through the hosts file; remote clients are unaffected, but the workaround is fragile and must be documented in the runbook.

### 3.4 Business continuity and disaster recovery

The target is RPO ≤ 24 hours and RTO ≤ 4 hours. The implemented backup job runs daily at 02:00 as the `philo` user: `pg_dump -Fc` for the database and a tar archive of the uploads volume, written to `C:\Users\philo\recall-backups`, pruned after 14 days. A restore test was executed and produced a readable dump of 80 KB with the expected user count; the uploads archive was also verified. That satisfies the RPO for a daily job but not the 3-2-1 requirement: there are three copies only if the production volume, the dump and the tar are counted, on two media, with **no offsite copy**, no encryption and no WORM immutability.

![Figure 4 Current and target backup design](figures/fig4_bcdr.png){width=100%}

The target design adds an encrypted offsite copy in an object store with object lock (or tape), a quarterly timed restore, and monitoring that alerts when the job does not produce a fresh dump. Until that exists, ransomware that encrypts the host also encrypts the backups, which is why R-10 remains High. The report recommends that the university treat the current local backup as a recovery aid, not a ransomware defence, and prioritise the offsite copy before the presentation.

### 3.5 Cost justification

Security spending was evaluated against the scenario's budget constraint. The controls that remove the most risk are free: removing public ingress, parameterised queries, Argon2id, MFA, CSRF, CSP and an append-only audit trail cost nothing but engineering time. The paid items are small and targeted: a UPS (about £90) addresses the most likely availability event; an offsite bucket (about £6 per month) converts R-10 from High to Medium; a trusted certificate (free via Let's Encrypt DNS-01) removes the click-through habit. A commercial WAF or SIEM subscription (thousands per year) would address risks that are already Low or Medium and was therefore deferred. This ordering is the cost-benefit argument the rubric asks for, and it is why the roadmap does not simply list every product on the market.

\newpage

## 4. Secure web application design and implementation

### 4.1 Overview and technology stack

Recall is a university learning platform with spaced-repetition flashcards (SM-2), lecture materials, assignments with submission attempts, manual grading, rosters and an audit console. It is deliberately small enough to reason about: 16 Python modules, 16 database tables and 32 automated tests.

| Layer | Choice | Security-relevant reason |
|---|---|---|
| Language / framework | Python 3.13, Flask 3 | Mature, small surface; explicit routing and Jinja autoescaping |
| Data access | SQLAlchemy 2 ORM and bound `text()` parameters | Removes string-concatenated SQL (R-01) |
| Database | PostgreSQL 16 | Constraints, triggers, row-level functions, mature privilege model |
| Identity | Flask-Login, Argon2id, pyotp | Server-side sessions, memory-hard hashes, standard TOTP |
| Forms | Flask-WTF CSRFProtect | Per-session CSRF tokens on every state change |
| Abuse control | Flask-Limiter | Per-IP and per-email login throttling |
| Reverse proxy | Nginx (app), Caddy (control plane) | TLS termination, body cap, HSTS/CSP at the edge |
| Packaging | Docker Compose, read-only non-root app container | Least privilege and reproducible deployment |
| Remote access | Headscale + Tailscale/WireGuard | No public application ingress |

### 4.2 Actors, roles and separation of duties

Eight roles are seeded in the database and constrained by `user_roles`. The design separates academic authority from account administration:

| Role | Function | Explicit limits |
|---|---|---|
| Student | View own courses, materials, decks; submit work; see own grades | Cannot list other students' submissions or grades |
| Lecturer | Author decks, materials and assignments; grade assigned courses | Confined to courses where they are staff |
| Teaching assistant | Same in-course staff functions as a lecturer | Confined to assigned courses; cannot open another lecturer's course |
| Academic manager | Oversight of courses and enrolments | **No department scoping**; cannot administer accounts |
| Student administration | Enrolment and student record administration | **Over-broad today**: can reach course administration beyond enrolment |
| IT administrator | Account lifecycle, password and MFA resets | Must not alter academic records; can currently reset a system administrator (defect D-2) |
| Security auditor | Read audit events | Read-only; cannot change accounts, courses or grades |
| System administrator | Full account and course administration | Blocked from academic data by RBAC; grade changes are audited |

The access-control matrix in `SECURITY.md` is exercised by tests that render every page as each role. The known separation-of-duties defects are discussed in Section 5.3 and are not concealed: the database revokes `DELETE` on `user_roles` and `course_staff`, so role and staff removal fails at runtime (D-1); an IT administrator can reset a system administrator's password (D-2); and student administration is broader than necessary (D-3).

### 4.3 Architecture and trust boundaries

![Figure 3 Data-flow diagram and trust boundaries](figures/fig3_dfd.png){width=100%}

A request crosses three boundaries: internet to DMZ (TLS terminated at Nginx or Caddy), DMZ to application (proxy to Gunicorn over an internal Docker network), and application to data (SQLAlchemy to PostgreSQL). Uploaded bytes cross a fourth path into the uploads volume, but they are written under a random key outside the web root and served only through an authorised route with `Content-Disposition: attachment` and `X-Content-Type-Options: nosniff`. The browser never executes uploaded content from the application origin.

The app container runs as the unprivileged `recall` user with a read-only root filesystem, a writable uploads volume, a `/tmp` tmpfs, `no-new-privileges` and all Linux capabilities dropped. The database container is on an `internal: true` network with the app and has no route to the frontend network. This is the container equivalent of the target VLAN segmentation.

### 4.4 Implemented security controls with code evidence

**Password hashing.** Argon2id with explicit cost parameters; the hash string records the parameters so they can be upgraded:

```python
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)

def hash_password(password: str) -> str:
    return _hasher.hash(password)

def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, ValueError):
        return False
```

Passwords are never logged, never returned in a response, and are length-checked (minimum 12, maximum 256). Accounts are created only by administrators; there is no self-registration route, which removes a common abuse path.

**Authentication and MFA.** Login verifies the password, then either redirects to `/mfa` for an enrolled user or to forced enrolment at `/account/mfa`. The pending state is held in the session, not in a partially authenticated login. Failed attempts are audited with the email and reason but never the password or code. The login route is throttled twice:

```python
@limiter.limit("30 per minute")
@limiter.limit("6 per minute", key_func=_email_key)
def login():
    ...
```

**Session and cookie configuration.** `HttpOnly` blocks JavaScript access, `Secure` is enabled under HTTPS, `SameSite=Lax` blocks cross-site POSTs while preserving normal navigation, and the lifetime is capped at eight hours. Sessions are cleared before `login_user` on password login, MFA success and password change, preventing fixation. Flask-Login's strong protection invalidates a session whose client fingerprint changes.

```python
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
```

**CSRF.** `CSRFProtect` is initialised globally and every POST form carries `csrf_token()`. A tokenless POST to `/login` returns 400 (test T-08). This is essential because cookie-based sessions are sent automatically; without it, a malicious site could submit a grade change as the victim.

**Authorisation and anti-IDOR.** Every course-scoped route calls a single helper that resolves the course, rejects soft-deleted records, and determines whether the user is staff, enrolled or oversight. A route that asks for staff access is denied to students even if they are enrolled:

```python
def access_kind(user, course_id):
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    if course_staff_role(user.user_id, course_id):
        return "staff"
    if is_enrolled(user.user_id, course_id):
        return "student"
    if roles_of(user) & OVERSIGHT_ROLES:
        return "oversight"
    return None

def require_course_access(course_id, *, staff=False):
    ...
    kind = access_kind(current_user, uid)
    if kind is None or (staff and kind != "staff"):
        deny("You do not have access to that course.")
```

Downloads re-check authorisation on every request rather than relying on an unguessable URL, and soft-deleted materials return 404. Tests authenticate as two students, a lecturer, a teaching assistant, an academic manager, an auditor and a system administrator and assert the expected status for each object.

**Input validation and output encoding.** Scores are constrained to 0–100 by a database check and by route validation; ratings to 0–5; UUIDs are parsed and rejected if malformed; emails are normalised; uploads are validated by extension, size and magic bytes. Jinja2 autoescaping is on and no template uses `|safe` for user content. The CSP blocks inline script, framing and object embedding:

```python
response.headers.setdefault(
    "Content-Security-Policy",
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
)
```

**Upload handling.** An extension allow-list is checked first, then size, then a signature sniff (`%PDF-`, `PK` for Office/ZIP, UTF-8 for text). The file is written to a `.part` file, flushed and `fsync`ed, then renamed; the storage key is a random 16-byte hex string in a validated subdirectory, and `path_for` resolves the path and rejects traversal. A failed database commit removes the stored file. There is no antivirus scan (M02-04), so a valid PDF containing a malicious exploit is stored and offered for download; that is R-06's residual risk.

**Audit trail and least privilege.** `audit()` writes structured rows for authentication, MFA, logout, password change, access denial, account and role changes, course and enrolment changes, material and submission events, grade events and deck changes. A database trigger stamps the actor and rejects `UPDATE`, `DELETE` and `TRUNCATE` on `audit_logs`; the `lms_app` role has no `UPDATE` or `DELETE` grant on the audit or review-history tables, no `DELETE` on academic tables, and no write to the role catalogue. Grade changes are emitted by a database trigger, not by application code, so a route cannot skip the audit by forgetting to call it.

### 4.5 Deployment hardening and remote access

The Compose stack expresses the least-privilege design directly: the app is `read_only`, drops all capabilities, sets `no-new-privileges`, uses a tmpfs for `/tmp` and runs as a non-root user; the database is on an internal network with no published port; only the web container publishes a port. The Gunicorn command needed one change for this environment: Gunicorn 27 creates a control socket under `$HOME` by default, which fails on a read-only filesystem, so `--no-control-socket` is passed. That is the only application change required for deployment.

Remote access is the design decision that most affects the security posture. Instead of publishing 8443, the host runs Headscale as a self-hosted coordination server. Devices enrol with a single-use pre-auth key or an administrator-approved browser login, receive a `100.64.0.0/10` address, and reach `recall.tail.philo.build:8443` over WireGuard. Public DNS publishes only `headscale.philo.build`; the application name resolves through MagicDNS inside the tailnet. Caddy obtains a Let's Encrypt certificate for the control plane using TLS-ALPN-01, and the DDNS task keeps the A record current. The firewall permits 80/443 from any address, and 8443 only from the local subnet and the tailnet range. External scanning confirms that 8443, 5432 and 8000 are closed from the internet.

This is not a claim that "the VPN makes it secure". It moves risk: the application is no longer exposed to internet-wide exploitation, but Headscale becomes the crown jewel and every enrolled endpoint becomes an insider. Both consequences are in the register (R-13, R-14) and in the conclusion.

\newpage
