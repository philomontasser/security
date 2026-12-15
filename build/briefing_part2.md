## 6. The security controls, explained properly

This section is the technical heart of the discussion. For each control, know three things: **what it stops**, **how it works**, and **what it does not do**.

### 6.1 The threat model in one page

**Assets.** Student and staff PII, grades, submissions and feedback, password hashes, TOTP secrets, session keys, audit logs, the database volume and backups. Grades are the highest-integrity data because changing them affects an academic record. Audit logs are integrity-critical because an attacker who can rewrite them can hide a grade change.

**Actors.** Students, lecturers, teaching assistants, academic managers, student administration, IT administrators, security auditors, system administrators, opportunistic internet attackers, a malicious insider and a compromised enrolled endpoint.

**Trust boundaries.** Internet → DMZ; DMZ → application; application → database; application → uploads volume. Every arrow crossing a boundary should be authenticated, authorised and audited.

**Assumptions.** The browser is hostile, the network is untrusted, and the endpoint may be malware-infected. The design does not assume the user's laptop is clean, which is why the tailnet ACL is narrow and the application still requires its own login and MFA.

![Figure 3 — Data-flow diagram: processes, data stores and the three trust boundaries](figures/fig3_dfd.png){width=100%}

### 6.2 Password storage: Argon2id

**What it stops.** Offline cracking if the database is stolen, and fast brute-force attacks against a leaked hash.

**How it works.** `argon2.PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)`: three iterations, 64 MiB of memory per hash, two lanes. Every hash carries a unique random salt and its own parameters, so the cost can be raised later and old hashes re-hashed on next login. Passwords are length-checked (12–256) and never logged or returned.

**Why not bcrypt or PBKDF2?** PBKDF2 is not memory-hard, so GPUs and ASICs get a large advantage. bcrypt is memory-hard enough for older hardware but has a 72-byte input limit and a fixed 4 KiB memory footprint. scrypt is memory-hard but has parameter pitfalls. Argon2id combines data-independent and data-dependent memory access, resisting side-channel and GPU attacks, and is the OWASP default.

**What it does not do.** It does not stop a phished password. That is why MFA is mandatory. It also does not stop a user choosing `Password123!`; there is no breached-password k-anonymity check because the app makes no outbound calls.

### 6.3 MFA: TOTP

**What it stops.** Password-only compromise: credential stuffing, reused passwords, a leaked password from another site.

**How it works.** RFC 6238 TOTP via `pyotp`, a six-digit code rotating every 30 seconds. Every account must enrol; there is no "skip for now". The TOTP secret is encrypted at rest with Fernet (AES-128-CBC plus HMAC-SHA256) using a key held outside the database, so a database-only compromise does not yield usable seeds. MFA failures are audited, and the MFA route is rate-limited to 12 per minute.

**Why TOTP and not SMS or WebAuthn?** SMS is excluded because of SIM swapping and because it forces the university to hold phone numbers, which is more PII. WebAuthn/FIDO2 is phishing-resistant and is the correct long-term choice for administrators and approvers, but it needs hardware tokens or platform authenticators and a registration/recovery workflow that was out of scope. TOTP is standards-based, offline, free and works on any phone.

**What it does not do.** A real-time phishing proxy can relay a TOTP code. That is recorded in R-02/R-05 and is why WebAuthn is on the roadmap. There are no hashed recovery codes; recovery is an administrator-initiated MFA reset, which is auditable but creates a help-desk social-engineering path.

### 6.4 Sessions and cookies: why no JWT

**What is implemented.** Flask's signed, opaque session cookie, backed by server-side Flask-Login state. Attributes: `HttpOnly`, `Secure` under HTTPS, `SameSite=Lax`, `Path=/`, eight-hour absolute lifetime. The session is cleared and rebuilt before `login_user` on password login, MFA success and password change, preventing fixation. Flask-Login `session_protection="strong"` invalidates a session whose client fingerprint changes.

**Why this is defensible.** The SRS asks for short-lived RS256/EdDSA access tokens with refresh rotation and `__Host-` cookies. Recall is a server-rendered monolith with one origin and no separate API consumer. An opaque session gives immediate server-side revocation and exposes no claims to JavaScript. A JWT would add a signing-key lifecycle, a refresh-token store, clock-skew handling and a second authentication path, increasing attack surface without improving the browser flow.

**What is missing against the SRS.** No `__Host-` prefix, no `SameSite=Strict`, no 15-minute idle timeout, no JWT refresh family. These are marked **Partial/Not implemented** in the RTM, not claimed.

**What a JWT design would look like if an API were added.** A 15-minute RS256 access token validated for `iss`, `aud`, `exp`, `nbf` and `jti`; a rotating refresh token in a `__Host-refresh` `HttpOnly`/`Secure`/`SameSite=Strict` cookie; hashed token families in PostgreSQL; reuse detection that revokes the family. That is a roadmap design, not deployed code.

### 6.5 CSRF

**What it stops.** A malicious site making a state-changing request as the logged-in victim, because the browser sends cookies automatically.

**How it works.** `Flask-WTF CSRFProtect` is initialised globally; every POST form carries `csrf_token()`. `SameSite=Lax` blocks cross-site POSTs as a second layer. A tokenless `POST /login` returns **400**, which is the test evidence.

**Why it matters here.** Because the session is cookie-based, CSRF protection is mandatory. A JWT-in-a-header design would avoid CSRF but introduce storage and XSS trade-offs.

### 6.6 Authorisation and anti-IDOR

**What it stops.** A student changing `/submissions/<uuid>/download` to another student's UUID, or a junior staff member posting to an admin route.

**How it works.** A single deny-by-default helper, `access_kind(user, course_id)`, resolves whether the user is course staff, enrolled, or an oversight role. `require_course_access(course_id, staff=False)` aborts if the answer is `None`, or if `staff=True` and the user is not staff. Every course-scoped route calls it: courses, materials, submissions, downloads, gradebook, decks, reviews. Downloads re-check authorisation on every request rather than relying on an unguessable URL.

**Evidence.** The test suite authenticates as two students, a lecturer, a teaching assistant, an academic manager, an auditor and a system administrator and asserts the expected status for foreign objects. The IDOR replay test expects **403 on every foreign object**.

**What it does not do.** There is no user-to-department binding, so academic managers see all courses (M01-04, R-03 residual). Student administration is broader than necessary (D-3). A future route could forget the helper, which is why the test suite renders every page for every role.

### 6.7 SQL injection

**What it stops.** Crafted input altering a query, bypassing login or dumping records.

**How it works.** SQLAlchemy ORM and bound parameters throughout; no string-concatenated SQL; database errors are not returned to users; the application role is least-privileged. Bandit finds no issues and the manual review found no raw concatenation.

**What it does not do.** An ORM does not protect against business-logic errors or unsafe `text()` construction. The review checked every `text()` call. This is why SAST alone is not enough.

### 6.8 XSS and browser headers

**What it stops.** Stored or reflected script executing in another user's browser and stealing the session or acting as the victim.

**How it works.** Jinja2 autoescaping is on; no template uses `|safe` for user content. The CSP is:

```text
default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline';
script-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'
```

This blocks inline script, framing and object embedding. HSTS is one year with `includeSubDomains`; `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` and `Cache-Control: no-store` are also set.

**The honest caveat.** `style-src 'unsafe-inline'` is a real weakness: inline styles are allowed. ZAP flags it. Script is still restricted to `'self'`, so it is not an XSS bypass, but nonce-based styles are a phase-1 hardening item. The ZAP warnings also include a missing `Permissions-Policy` and `Cross-Origin-Embedder-Policy`; those are low-risk and recorded.

### 6.9 File uploads

**What it stops.** Executable uploads, path traversal, polyglot files and files served as active content.

**How it works.** Extension allow-list first, then size (10 MiB), then a signature sniff (`%PDF-`, `PK` for Office/ZIP, UTF-8 for text). The file is written to a `.part` file, flushed and `fsync`ed, then renamed. The storage key is a random 16-byte hex string in a validated subdirectory; `path_for` resolves the path and rejects traversal. Files live outside the web root and are served only through an authorised route with `Content-Disposition: attachment` and `nosniff`. A failed database commit removes the stored file.

**What it does not do.** There is **no antivirus scan**. A valid PDF containing a malicious exploit is stored and offered for download. That is R-06's residual risk and the reason ClamAV quarantine is the main file-handling roadmap item.

### 6.10 Audit trail and least privilege

**What it stops.** An insider or compromised application account editing or deleting audit rows to hide a grade change, failed login or role grant.

**How it works.** `audit()` writes structured rows for authentication, MFA, logout, password change, access denial, account and role changes, course and enrolment changes, material and submission events, grade events and deck changes. A database trigger stamps the actor and rejects `UPDATE`, `DELETE` and `TRUNCATE` on `audit_logs`. The `lms_app` role has no `UPDATE` or `DELETE` on audit or review history, no `DELETE` on academic tables, and no write to the role catalogue. Grade changes are emitted by a database trigger, not by application code.

**Why database-level matters.** An application call can be forgotten or bypassed by a new route. A trigger and a grant cannot, unless the attacker has database superuser rights. That is the honest limit: a compromised PostgreSQL superuser can disable triggers. The design assumes the application role is the attacker's likely foothold, not the DBA.

### 6.11 Container hardening

**What it stops.** A compromised application process escalating to the host or moving laterally.

**How it works.** The app runs as the unprivileged `recall` user with a read-only root filesystem, a writable uploads volume, a `/tmp` tmpfs, `no-new-privileges`, and all Linux capabilities dropped. The database is on an `internal: true` Docker network shared only with the app. Only the web container publishes a port. The database has no published port.

**What it does not do.** All containers share one Docker host and one kernel. A kernel or Docker escape compromises the host. That is part of R-13/R-19 and the reason the target architecture separates the control plane and application.

### 6.12 TLS and cryptography in transit

**What is implemented.** Nginx offers TLS 1.3 and TLS 1.2 with AEAD suites; TLS 1.1 and 1.0 are refused (verified: TLS 1.3 → 200, TLS 1.1 → 000). HSTS is set. Inside the tailnet, WireGuard provides ChaCha20-Poly1305 with forward secrecy and no cipher negotiation, removing downgrade attacks.

**What is weak.** The 8443 endpoint uses a **self-signed certificate with only a Common Name and no Subject Alternative Name**. That trains users to click through warnings and prevents reliable hostname verification. It is R-15; the fix is a Cloudflare DNS-01 certificate for `recall.tail.philo.build` with a proper SAN.

**What is not encrypted.** The application-to-database hop is inside an internal Docker network and is not separately encrypted. Acceptable while both containers share a host; a multi-host deployment would need TLS or mTLS on PostgreSQL. Grades and identity fields are not encrypted at rest (R-09).

### 6.13 Network segmentation and the tailnet

**What it stops.** Internet-wide scanning and exploitation of the Flask app, and lateral access from an enrolled device to other services.

**How it works.** Only Caddy/Headscale publishes 80/443. The app's Nginx publishes 8443 only on the host; the router does not forward it. The Windows firewall allows 8443 only from `LocalSubnet` and `100.64.0.0/10`. The Headscale ACL is deny-by-default and permits members `tcp/8443` only. External scan confirms 8443, 5432 and 8000 are closed.

**What it does not do.** It moves risk to the control plane and the endpoint. Headscale becomes the crown jewel (R-13), and every enrolled endpoint becomes an insider (R-14). The report says this explicitly rather than claiming "the VPN makes it secure".

### 6.14 Backups and disaster recovery

**What is implemented.** A daily 02:00 job runs `pg_dump -Fc` and a tar archive of the uploads volume to `C:\Users\philo\recall-backups`, pruned after 14 days. A restore test produced a readable dump of about 80 KB with the expected user count; the uploads archive was also verified. The target is RPO ≤ 24 hours and RTO ≤ 4 hours.

**What is missing.** The 3-2-1 rule is not met: the copies are on the same host, unencrypted and not WORM/immutable. Ransomware that encrypts the host also encrypts the backups. That is R-10. The target adds an encrypted offsite copy with object lock, a quarterly timed restore and a freshness alert.

![Figure 4 — Current and target backup design; the offsite immutable copy is not yet implemented](figures/fig4_bcdr.png){width=100%}

### 6.15 Secrets and configuration

**What is implemented.** `.env` is excluded from git and ACL-restricted; the Cloudflare API token has DNS-edit scope only and lives outside the repository; the app container runs read-only and non-root; `check-config` warns on development defaults.

**What is missing.** There is no secrets manager, no automated rotation and no audit of secret access. `.env` is a single point of failure (R-18). The Cloudflare token and Headscale pre-auth keys were exposed in the working chat and must be rotated; they are not in the repository or the submission ZIP.

### 6.16 The control map in one table

| Threat | Primary control | Secondary control | Residual |
|---|---|---|---|
| Credential stuffing | Argon2id + mandatory TOTP | Rate limits, audit, generic errors | R-02 (8) |
| IDOR / privilege escalation | `require_course_access` on every route | Role checks, replay tests | R-03 (8) |
| Session theft / CSRF | HttpOnly/Secure/Lax, rotation, CSRF tokens | Strong session protection, 8h cap | R-04 (8) |
| SQL injection | ORM / bound parameters | Least-privilege DB role | R-01 (5) |
| XSS | Jinja autoescape, CSP, no `|safe` | HSTS, nosniff, frame-ancestors | R-07 (4) |
| Malicious upload | Allow-list, magic bytes, random key | Attachment + nosniff, outside web root | R-06 (12) |
| Audit tampering | Append-only triggers, revoked grants | Structured actor/action/IP rows | R-08 (5) |
| Internet scanning | No public app ingress, tailnet ACL | External scan, firewall | R-12 (5) |
| Control-plane compromise | TLS, minimal container, pre-auth keys, ACL | No OIDC/rate limit/monitoring | R-13 (15) |
| Host loss | Docker/Tailscale auto-start, runbook | Daily backup | R-19 (16) |

\newpage

## 7. The risk assessment: how to talk about it without waffling

### 7.1 The method

Three frameworks, each doing a different job:

- **NIST SP 800-30 Rev. 1** gives the process: prepare, conduct, communicate, maintain.
- **STRIDE** gives the threat categories per architecture element: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege.
- **OWASP Top 10 (2021)** gives the application-layer checklist: broken access control, cryptographic failures, injection, insecure design, security misconfiguration, vulnerable components, authentication failures, data integrity failures, logging failures and SSRF.

You did not use a generic checklist. You walked Figure 3 (the data-flow diagram) and asked, for every process, data store, external entity and trust boundary, which STRIDE events were plausible. That is the answer to "how did you identify threats?"

### 7.2 The scoring

| Score | Likelihood | Impact |
|---|---|---|
| 1 | Rare — privileged access or implausible chain | Negligible — no PII, no service impact |
| 2 | Unlikely — insider or targeted action with prior access | Minor — limited internal disclosure, quick recovery |
| 3 | Possible — opportunistic attack or common misconfiguration | Moderate — departmental outage or limited PII exposure |
| 4 | Likely — internet-wide scanning or a known weakness | Major — student PII or grades exposed, regulatory notification |
| 5 | Almost certain — no control or trivially exploitable | Severe — irreversible academic harm, multiple records, reputational loss |

**Bands:** 1–4 Low, 5–9 Medium, 10–16 High, 17–25 Critical.

**Inherent** = before controls. **Residual** = after the controls actually deployed, not the target state. **Target** = ≤ 9 (Medium or lower) for acceptance. Ten risks remain above target and are carried in the roadmap.

Residual scoring is deliberately conservative: if a control is partial, the residual likelihood stays at 3 rather than dropping to 1. That is why R-13 stays at 15 even though TLS and the ACL exist.

### 7.3 The counts (use these, not the old draft numbers)

| Severity | Inherent | Residual | Change |
|---|---|---|---|
| Critical (17–25) | 4 | 0 | −4 |
| High (10–16) | 17 | 10 | −7 |
| Medium (5–9) | 1 | 11 | +10 |
| Low (1–4) | 0 | 1 | +1 |

The four inherent Critical risks are **R-02** (credential compromise, 25), **R-01** (SQL injection, 20), **R-03** (IDOR/privilege escalation, 20) and **R-04** (session hijacking/CSRF, 20). R-06 (malicious upload) is 16, so it is **High**, not Critical.

> **Important correction.** The submitted report's executive summary and Section 5.4 previously said "5 Critical / 9 High" and "5 residual High". That was a drafting inconsistency. The risk register and Appendix A are authoritative: **4 Critical / 17 High / 1 Medium inherent** and **0 Critical / 10 High / 11 Medium / 1 Low residual**. If the examiner quotes the old numbers, say: "The register is the source of truth; the narrative summary was corrected to 4/17/1 and 0/10/11/1."

### 7.4 How to read the heat map

Figure 5 plots likelihood (vertical) against impact (horizontal). The grey number in each cell is the score; the black identifiers are the risks in that cell. The four red cells on the top right are the Critical zone. After controls, no risk sits in the Critical zone; the residual matrix shows the migration to Medium.

Do not say "the heat map proves the risk is low". It visualises the scores; the argument is in the control descriptions and the residual reasoning.

![Figure 5 — Inherent risk heat map; the four Critical risks are R-01, R-02, R-03 and R-04](figures/fig5_heatmap.png){width=88%}

### 7.5 The treatment vocabulary

- **Mitigate** — reduce likelihood or impact with a control. Most risks.
- **Avoid** — remove the activity. R-12: the app has no public ingress.
- **Transfer** — insurance or contract. Not used much here because the university retains the risk.
- **Accept** — documented decision to live with the residual. R-13 and R-19 residual are accepted for the prototype, explicitly not for production.

Every risk has an owner: application lead, identity lead, infrastructure lead, security lead, data protection lead or academic registrar. That is what makes the register a management document rather than a list.

\newpage

## 8. The ten residual risks you must know

These are the risks that stay **High** after the deployed controls. You should be able to explain each in one breath, then give the fix.

### 8.1 R-19 — Loss of the hosting workstation (16, High)

**What.** Power loss, Windows update, Docker Desktop not starting, the Tailscale tray app closing, or an ISP outage takes the LMS offline and prevents new device enrolment.

**Why it stays High.** Likelihood 4 × impact 4. These events are routine, and there is no UPS, no redundant host, no health alerting and no SLA. Auto-start depends on the user logging in.

**Fix.** UPS (about £90), a second host or a small Linux server, health checks with alerts, and a documented restart runbook. This is the highest residual score.

**One-liner:** "The code is not the availability problem; the single workstation is."

### 8.2 R-13 — Compromise of the tailnet control plane (15, High)

**What.** Headscale is the only internet-facing service. A vulnerability or credential compromise could let an attacker register a device inside the tailnet.

**Why it stays High.** TLS, a minimal container, single-use pre-auth keys and a deny-by-default ACL reduce likelihood, but there is no OIDC, no registration rate limiting and no control-plane monitoring.

**Fix.** Put an OIDC identity provider in front of Headscale, rate-limit registration, alert on new nodes and failed auth, and separate the control plane from the application host.

**One-liner:** "Moving the perimeter to Headscale concentrates risk there; I traded internet-wide app scanning for a single hardened control plane."

### 8.3 R-06 — Malicious file upload (12, High)

**What.** A student uploads an executable, a polyglot or malware disguised as a PDF/DOCX that a lecturer later opens.

**Why it stays High.** The allow-list, magic bytes, size cap and safe storage stop execution on the server, but there is no antivirus scan. A valid PDF with a malicious payload is stored and offered for download.

**Fix.** ClamAV sidecar with quarantine, or a cloud malware-scanning service, plus a policy that downloads are opened in a sandbox.

**One-liner:** "I stop the server executing it; I do not stop a lecturer opening it."

### 8.4 R-09 — Theft or offline compromise of the database volume (12, High)

**What.** The host is stolen, a disk is removed, or a backup copy is obtained and student PII and grades are read at rest.

**Why it stays High.** Only TOTP secrets are encrypted at the application layer. Grades, names and emails rely on database access control and host security. Full-disk encryption, tablespace encryption and column-level PII encryption are not implemented.

**Fix.** BitLocker/full-disk encryption immediately; then AES-256-GCM with per-row nonces and envelope key management for grades and identity attributes. TDE alone is not enough because it does not protect a `pg_dump`.

**One-liner:** "The database is protected in transit and by access control, not by encryption at rest."

### 8.5 R-10 — Backup loss or ransomware encryption (12, High)

**What.** Ransomware or a destructive event encrypts the production volume and the connected backup copies.

**Why it stays High.** The daily dump and uploads archive are on the same host, unencrypted and not immutable. The 3-2-1 rule is not met. A restore was tested, but the copies are not a ransomware defence.

**Fix.** Encrypted offsite copy with object lock/WORM, a quarterly timed restore, and an alert when the job does not produce a fresh dump. About £6/month for the data volume.

**One-liner:** "I have backups, but not the kind that survives ransomware."

### 8.6 R-14 — Enrolled endpoint used as an insider foothold (12, High)

**What.** Malware on an enrolled laptop or phone uses the WireGuard tunnel to reach services that are not exposed to the internet.

**Why it stays High.** The ACL restricts members to `tcp/8443` only, and the app still requires login and MFA. But there are no device posture checks, no per-user tailnet identities and no short node expiry.

**Fix.** Per-student/per-staff tailnet identities, device posture checks, finite node expiry, and revocation on offboarding.

**One-liner:** "The VPN authenticates the device, not the person; the application still has to authenticate the person."

### 8.7 R-16 — Denial of service and credential-stuffing flood (12, High)

**What.** A high-volume flood exhausts the single Gunicorn worker or the login rate limiter, denying service to legitimate users.

**Why it stays High.** Nginx request limits, Flask-Limiter per IP and per email, and a 10 MiB body cap exist, but the limiter is in-process, there is one worker, and there is no upstream DDoS protection.

**Fix.** Multiple workers/hosts, a shared limiter store (Redis), edge DDoS protection, and monitoring.

**One-liner:** "The limiter is a speed bump, not a shield."

### 8.8 R-20 — GDPR/FERPA workflow gaps (12, High)

**What.** A data-subject access or erasure request, or a breach, cannot be answered within the statutory window because there is no self-service export, erasure workflow or documented breach procedure.

**Why it stays High.** Data minimisation, RBAC, append-only audit and soft delete exist, but there is no GDPR portal, no per-user export, no erasure workflow and no 72-hour breach runbook.

**Fix.** A data-subject portal with per-user export and erasure, a retention schedule, and a tested breach runbook. This is process and code.

**One-liner:** "The technical enablers are there; the data-subject workflow is not."

### 8.9 R-21 — Insider alteration of grades (12, High)

**What.** Course staff change a published grade in place, or an administrator with excess privilege manipulates academic records, undermining separation of duties.

**Why it stays High.** Every grade change is audited by a database trigger, and system administrators are blocked from academic data by RBAC, but there is no draft → submitted → approved → published state machine and no optimistic locking.

**Fix.** A grade state machine, a second approver, a version column/ETag for optimistic concurrency, and registrar review of the audit export in the meantime.

**One-liner:** "I can detect a grade change; I cannot prevent an authorised lecturer from making one."

### 8.10 R-22 — Physical theft of the hosting machine (10, High)

**What.** The workstation is stolen and the disk is read offline, exposing the database and backups.

**Why it stays High.** OS account protection and encrypted MFA secrets only; full-disk encryption status is not verified and backups are unencrypted. Likelihood is lower (2) but impact is severe (5).

**Fix.** BitLocker with a TPM/PIN, encrypted backups, and a locked room or cable lock. This overlaps R-09 and R-10.

**One-liner:** "Physical access is game over unless the disk is encrypted."

### 8.11 The other residual risks in one line each

- **R-02 (8, Medium):** credential compromise is reduced by Argon2id + TOTP, but phishing/relay remains.
- **R-03 (8, Medium):** IDOR is controlled centrally, but a future route could forget the helper; no department scoping.
- **R-04 (8, Medium):** sessions are hardened, but no `__Host-`, no Strict, no idle timeout.
- **R-05 (8, Medium):** TOTP secrets are encrypted, but recovery is a help-desk path.
- **R-08 (5, Medium):** audit is append-only, but a database superuser could disable triggers.
- **R-12 (5, Medium):** the app is not public, but a firewall mistake could re-expose it.
- **R-15 (9, Medium):** TLS is strong, but the 8443 certificate is self-signed and CN-only.
- **R-17 (8, Medium):** dependencies are pinned and audited, but there is no CI gate.
- **R-18 (8, Medium):** secrets are outside git, but no secrets manager or rotation.
- **R-11 (9, Medium):** upload cap and pruning exist, but no quota or monitoring.
- **R-07 (4, Low):** XSS is well controlled; `style-src 'unsafe-inline'` is the only ZAP warning of note.

\newpage
