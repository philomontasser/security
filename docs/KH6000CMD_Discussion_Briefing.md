# Recall LMS — Discussion Survival Guide

## Everything you need to explain, defend and demo the KH6000CMD project

**Philopateer Montasser · 202300017 · KH6000CMD Security (2026/27)**

**Repository:** https://github.com/philomontasser/security

> **How to use this document.** Read Sections 1–6 once, slowly. Then read Section 11 (the questions and answers) twice. On the day, only read Section 12 (the cheat sheet). If you remember nothing else, remember the one-sentence answer in Section 1.5.

\newpage

## Contents

1. The 60-second version
2. What the assignment actually asked for
3. The scenario versus what you built
4. What Recall does: the product tour
5. How it runs: Windows, WSL2, Docker and the network path
6. The security controls, explained properly
7. The risk assessment: how to talk about it without waffling
8. The ten residual risks you must know
9. Testing and evidence: what each result actually proves
10. The four code defects, the compliance gaps and the honest limitations
11. Discussion questions and model answers
12. The last-minute cheat sheet
13. Glossary
14. Demo script and source map

\newpage

## 1. The 60-second version

### 1.1 What the project is

Simpsons University is moving from an ageing on-premises data centre to a hybrid Electronic Learning Management System. You played the role of the Chief Information Security Officer: assess the risk, design the mitigations, build a working secure LMS to prove the controls, test it, and evaluate what is still wrong.

The working system is called **Recall**. It is a real Flask/PostgreSQL learning platform with courses, materials, assignments, submissions, grading, flashcard revision, rosters, an admin console and an audit log. It is not a mock-up or a set of slides: it runs in Docker, has a database schema, 32 automated tests and a deployment on a Windows workstation with a self-hosted Headscale/WireGuard tailnet.

### 1.2 The one problem the project solves

A traditional university LMS is a public web application. That means anyone on the internet can reach the login page, the file upload, the gradebook routes and every library vulnerability. The project's central architectural decision is to **remove the application from the public internet entirely**. Only the Headscale control plane is public. Staff and students join a private tailnet and reach the LMS on port 8443 over WireGuard.

That decision is the thing to lead with, because it is memorable and defensible: you did not just add a WAF to a public app; you changed the attack surface.

### 1.3 The one number to lead with

**22 risks assessed. Before controls: 4 Critical and 17 High. After the controls actually deployed: 0 Critical and 10 High.** The remaining High risks are mostly infrastructure and process gaps — the single host, backups, the control plane, unencrypted data at rest, malware in uploads and insider grade changes — not cryptographic failures.

### 1.4 The honest positioning

This is **P0 + P1 complete, with selected P2 controls**. It is not full P2 coverage and it is not an "Excellent" band implementation. The Requirements Traceability Matrix has 42 rows: 19 implemented, 9 partial and 14 not implemented. P0 is 7/7 implemented. P1 is 8 implemented, 4 partial and 2 not. P2 is 4 implemented, 5 partial and 7 not. Saying that plainly is stronger than overclaiming, because the examiner can check.

### 1.5 The one-sentence answer

> **"Recall is safer than a conventional public LMS against internet-wide attackers, but it is not yet safe enough for real student grades against loss of the single host or a malicious insider — and the report says exactly that."**

Memorise that sentence. It answers "what is your conclusion?" and it gives the examiner a specific, honest thing to challenge you on.

\newpage

## 2. What the assignment actually asked for

The brief asks for a security evaluation of an IT system, not just a penetration test. The marking rubric rewards the full loop:

| What the brief asks | Where you did it | What "good" looks like |
|---|---|---|
| System analysis and asset classification | Report Section 1 | You can say what data is sensitive and why |
| Comprehensive risk assessment | Report Section 2, risk register | NIST/STRIDE method, inherent vs residual, owners |
| Mitigation plan and architecture | Report Section 3 | Cost-aware, prioritised, mapped to risks |
| Secure web application design and implementation | Report Section 4, the code | Controls are real and testable, not a wish list |
| Security testing and evaluation | Report Section 5 | SAST, DAST, functional tests, code review, limitations |
| Conclusion and recommendations | Report Section 6 | Honest residual risk and a sequenced roadmap |

The deliverables were:

1. The report (PDF and DOCX).
2. The risk register workbook (XLSX) with risk matrix, residual matrix and treatment plan.
3. The presentation (PPTX) with speaker notes.
4. The code ZIP.
5. The GitHub repository URL on the cover.

### 2.1 Why the project includes a working application

You could have written a policy document and scored reasonably. You built the application because a control that has never been executed is a hypothesis. Building it produced evidence a document cannot: 32 passing tests, a real audit trigger, a real TLS endpoint, a real external port scan and four real code defects found by review. That is the strongest argument for the implementation.

### 2.2 The priority tiers

The SRS uses priority tiers. In plain English:

- **P0 — Foundation.** Without it the system is unsafe to run at all: accounts, roles, login, parameterised queries, course/enrolment, grade entry, TLS.
- **P1 — Core.** The controls a competent deployment must have: server-side authorisation, file validation, output encoding, security headers, session hardening, audit, backups, ingress filtering.
- **P2 — Advanced.** Maturity controls: JWT refresh rotation, `__Host-` cookies, antivirus quarantine, column-level PII encryption, grade approval workflow, GDPR portal, CISO dashboard.
- **P3 — Future.** WebAuthn, signed transcripts, DPoP, per-user cryptographic erasure, SIEM.

Your position: P0 complete, P1 almost complete, some P2, no P3. Do not call it "all P2".

\newpage

## 3. The scenario versus what you built

This distinction is the most common way students lose credibility. The report deliberately contains **two architectures**, and you must never confuse them.

### 3.1 The target architecture (Figure 1)

The target is what Simpsons University *should* build:

- A DMZ for public services, an application VLAN with no internet route, a database VLAN with no egress, and out-of-band management.
- An NGFW with default-deny, stateful inspection and IDS/IPS.
- A WAF in front of Nginx for virtual patching and HTTP rate limiting.
- An encrypted IPsec or mTLS link to a cloud tier that holds only non-sensitive assets.
- Centralised SIEM, WORM backup vault, UPS and redundancy.

**None of that network hardware exists in the prototype.** Figure 1 is a design proposal.

![Figure 1 — Target architecture: DMZ, application and data VLANs, cloud tier and management](figures/fig1_target_network.png){width=100%}

### 3.2 The implemented architecture (Figure 2)

What actually runs:

- One Windows 11 workstation.
- Docker Desktop with Linux containers inside a WSL2 VM.
- Five containers: `recall-db-1` (PostgreSQL 16), `recall-app-1` (Gunicorn/Flask), `recall-web-1` (Nginx on 8443), `recall-headscale-headscale-1` and `recall-headscale-caddy-1`.
- Caddy publishes 80/443 for the Headscale control plane.
- Nginx publishes 8443, reachable only from the LAN and the tailnet.
- The database has no published port and sits on an internal Docker network.
- Backups are a daily `pg_dump` plus an uploads archive, stored on the same host.

The prototype is a **logical** segmentation (Docker networks, firewall rules, tailnet ACL), not a physical one. The report says this explicitly.

![Figure 2 — What is actually deployed: one Windows host, WSL2, five containers and a public Headscale control plane](figures/fig2_deployment.png){width=100%}

### 3.3 Why the gap exists

The assessment environment did not provide a university VM, data-centre access or network hardware. The honest engineering response is to build the smallest faithful prototype, state the mapping, and assess the risks that the gap creates. That is why R-19 (single host) and R-13 (public control plane) are High and accepted for the prototype rather than hand-waved away.

### 3.4 The sentence to use

> "Figure 1 is the target design for the university; Figure 2 is what I could actually deploy on one workstation. The report separates them so I am not claiming VLANs, an NGFW or a cloud tier that do not exist."

\newpage

## 4. What Recall does: the product tour

### 4.1 The user-facing features

| Area | What it does |
|---|---|
| Authentication | Email/password login, forced TOTP enrolment, MFA verification, logout, password change |
| Dashboard | Role-specific landing page and navigation |
| Courses | Course list, course home, roster, gradebook |
| Materials | Staff upload lecture materials; students download them through an authorised route |
| Assignments | Staff create assignments; students submit attempts with timestamps |
| Grading | Staff grade submissions; students see only their own grades |
| Flashcards | Decks and cards with SM-2 spaced repetition and review history |
| Administration | Users, roles, departments, courses, staff assignment, enrolment, account status, password/MFA reset |
| Audit | Read-only audit console for the security auditor role |
| Health | `/healthz` checks the database connection |

### 4.2 The eight roles

| Role | What they can do | Important limit |
|---|---|---|
| Student | See own courses, materials, decks; submit work; see own grades | Cannot list another student's submissions or grades |
| Lecturer | Author decks, materials, assignments; grade assigned courses | Only courses where they are staff |
| Teaching assistant | Same in-course staff functions | Only assigned courses |
| Academic manager | Oversight of courses and enrolments | No department scoping; cannot administer accounts |
| Student administration | Enrolment and student record administration | Over-broad today: can reach course administration |
| IT administrator | Account lifecycle, password and MFA resets | Must not alter academic records; can currently reset a system administrator (D-2) |
| Security auditor | Read audit events | Read-only |
| System administrator | Full account and course administration | Blocked from academic data by RBAC; grade changes are audited |

The separation-of-duties story: academic authority (lecturer, academic manager, registrar) is separate from account administration (IT administrator, system administrator), and the security auditor is read-only. The defects D-2 and D-3 are where that story is imperfect, and the report discloses them.

### 4.3 The code modules

| Module | Responsibility |
|---|---|
| `auth.py` | Login, MFA, logout, account page, password change |
| `admin.py` | Users, roles, departments, courses, staff and enrolment administration |
| `courses.py` | Course list, course home, roster, gradebook |
| `assignments.py` | Assignment creation, submission, grading, download |
| `materials.py` | Material upload, download and delete |
| `flashcards.py` | Decks, cards, SM-2 review |
| `audit.py` | Audit console |
| `security.py` | Password hashing, TOTP, RBAC, decorators, audit helper, headers |
| `storage.py` | Upload validation, safe paths, atomic writes |
| `models.py` | SQLAlchemy models |
| `config.py` | Environment-driven settings |
| `db.py` | Engine and session |
| `main.py` | App factory, dashboard, health |
| `cli.py` | Admin creation, seed/check commands |
| `utils.py` | Small helpers |
| `__init__.py` | App factory and extension wiring |

### 4.4 The database

Sixteen tables: `users`, `roles`, `user_roles`, `departments`, `courses`, `course_staff`, `enrollments`, `decks`, `flashcards`, `card_progress`, `review_history`, `materials`, `assignments`, `submissions`, `grades`, `audit_logs`.

Three things matter for the discussion:

1. **Constraints and triggers live in the database**, not only in Python. Scores are constrained to 0–100, ratings to 0–5, and audit rows cannot be updated or deleted by the application role.
2. **Grade changes are emitted by a trigger**, so a route cannot skip the audit by forgetting to call an application function.
3. **The application role `lms_app` is least-privileged**: no `DELETE` on academic tables, no `UPDATE`/`DELETE` on audit or review history, no writes to the role catalogue.

\newpage

## 5. How it runs: Windows, WSL2, Docker and the network path

### 5.1 The host and the VM

The containers are **Linux containers**, not native Windows containers. Docker Desktop runs them inside a lightweight WSL2 utility VM called `docker-desktop`.

```
Windows 11 host
└── Docker Desktop
    └── WSL2 VM "docker-desktop" (Linux kernel 6.6.x)
        ├── Docker daemon
        ├── recall-db-1        PostgreSQL 16, internal network
        ├── recall-app-1       Gunicorn + Flask, non-root, read-only
        ├── recall-web-1       Nginx, 8443 -> 443
        ├── recall-headscale-headscale-1
        └── recall-headscale-caddy-1   80/443 public
```

Consequences you should be able to state:

- Docker Desktop must be running; closing it stops the LMS. That is part of R-19.
- Named volumes (`pgdata`, `uploads`, `certs`) live on the WSL2 virtual disk, not as ordinary Windows folders. Backups must use `pg_dump`/`docker cp`, not File Explorer copying.
- Published ports are forwarded from Windows into the VM.
- This is a development/prototype deployment, not a production pattern. A production service would run on a Linux host or an orchestrated cluster with redundancy.

### 5.2 The request path for a normal user

```
Browser
  → WireGuard tunnel (tailnet) or LAN
  → Windows host port 8443
  → Nginx container (TLS termination)
  → Gunicorn → Flask
  → SQLAlchemy → PostgreSQL (internal Docker network)
```

The browser never reaches PostgreSQL. The app container has no published port; only Nginx does.

### 5.3 The remote-access path

```
Internet
  → Caddy on 80/443 (Let's Encrypt TLS for headscale.philo.build)
  → Headscale on 8080 (internal Docker network)
  → device enrolment (pre-auth key or approved login)
  → device gets a 100.64.0.0/10 tailnet address
  → WireGuard tunnel
  → recall.tail.philo.build:8443
```

Headscale is the coordination server. It does not carry the traffic; WireGuard does. The ACL is deny-by-default and allows members to reach **`tcp/8443` only** — not SSH, not PostgreSQL, not the Docker API.

### 5.4 The firewall and exposure

- Router forwards **only 80 and 443** to the host.
- Windows firewall allows 8443 only from `LocalSubnet` and `100.64.0.0/10`.
- 8443 is **not** forwarded on the router.
- An external scan confirmed: 80 open, 443 open, 8443 closed, 5432 closed, 8000 closed.

### 5.5 The runtime quirks to admit

These are operational fragilities, not security controls, and the report documents them:

- The Windows Tailscale client needs the tray application running. Headless `tailscale up` left the node in `NoState`.
- Hairpin NAT does not work on the router, so the host resolves `headscale.philo.build` to `127.0.0.1` through the hosts file.
- Gunicorn 27 needs `--no-control-socket` because the root filesystem is read-only.
- Auto-start depends on the user logging in; there is no UPS, no redundant host and no health alerting.

\newpage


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


## 9. Testing and evidence: what each result actually proves

### 9.1 The testing philosophy

Four approaches, because no single tool sees everything:

1. **SAST** — read the code without running it.
2. **Automated functional and schema tests** — prove the behaviour and the database privileges.
3. **DAST** — attack the running endpoint.
4. **Deployment verification** — prove the network exposure and the runtime.

The report is careful about what each result means. "Bandit found nothing" is not "the app is secure"; it means the specific pattern set found nothing. That distinction is what earns credibility.

### 9.2 SAST: Bandit

**Result:** 0 High, 0 Medium, 0 Low across the application modules.

**What Bandit does.** It flags common Python security anti-patterns: `eval`, `exec`, `subprocess` with `shell=True`, hard-coded passwords, weak crypto, insecure temporary files, `pickle`, XML parsing, Flask debug mode and similar.

**What it does not do.** It cannot see broken access control, business-logic flaws, a missing ownership check, a weak risk decision, or a misconfigured container. Those were found by manual review. That is exactly why D-1 to D-4 exist despite a clean Bandit run.

**One-liner:** "Bandit says I did not use the obvious dangerous primitives; the manual review is what found the authorisation defects."

### 9.3 SCA: pip-audit

**Result:** no known vulnerabilities in the pinned dependency set at assessment time.

**What it does.** Compares installed/pinned packages against vulnerability databases (PyPI/OSV/GitHub advisories).

**What it does not do.** It is a snapshot. A CVE published the next day is not in the result. There is no CI gate or scheduled rescan, which is R-17's residual gap.

**One-liner:** "No known CVEs on the day, but it is a point-in-time result, not a guarantee."

### 9.4 Functional tests: 32 pytest cases

**Result:** `32 passed in 17.75s` against a throwaway `lms_test` database, not the production database.

The tests cover:

- Login, logout, MFA enrolment and verification.
- CSRF rejection and session behaviour.
- RBAC for every role and every page.
- Cross-student and cross-course IDOR replay (403 on foreign objects).
- Upload rejection (executable, fake PDF, oversize).
- Grade workflows and resubmission rules.
- Flashcard SM-2 review and append-only history.
- Audit immutability and schema privileges.

Running against a throwaway database matters: the evidence does not depend on or damage the demo data.

### 9.5 Schema tests: `db/tests/verify.sql`

**Result:** all assertions passed.

This is the test most students skip. It asserts directly in PostgreSQL that:

- `lms_app` cannot `UPDATE` or `DELETE` `audit_logs`.
- `lms_app` cannot `DELETE` academic tables.
- `lms_app` cannot write to the role catalogue.
- Constraints on scores, ratings and uniqueness hold.
- The audit triggers reject `UPDATE`, `DELETE` and `TRUNCATE`.

That is stronger evidence than an application test, because it proves the database would still refuse the action if the application were compromised.

### 9.6 DAST: the scripted checks

| Test | What it proves | Result |
|---|---|---|
| T-06 headers | CSP, HSTS, XFO, nosniff, Referrer-Policy, no-store are present | Passed |
| T-07 TLS | TLS 1.3 accepted, TLS 1.1 refused | Passed |
| T-08 CSRF | tokenless `POST /login` rejected | 400 |
| T-09 cookie | HttpOnly, Secure, SameSite=Lax | Passed, with `__Host-`/Strict gap |
| T-10 throttling | login flood triggers the limiter and audit rows | Passed |
| T-11 IDOR | cross-student/cross-course object replay | 403 every time |
| T-12 upload | executable and fake-PDF rejected before storage | Passed |
| T-13 ingress | external port scan | only 80/443 open |
| T-14 ZAP | unauthenticated baseline | 0 fail, 7 warn, 61 pass |

### 9.7 OWASP ZAP: the result and the seven warnings

The scan ran against `https://host.docker.internal:8443` with certificate validation disabled only inside the scan container, because the endpoint uses a self-signed certificate (R-15). It spidered eight URLs and produced **0 failures, 7 warnings and 61 passes**.

| ZAP rule | Count | What it means |
|---|---|---|
| Non-Storable Content (10049) | 7 | Expected: `Cache-Control: no-store` is deliberate on authenticated pages |
| Re-examine Cache-control Directives (10015) | 2 | Same root cause; the directive is intentional, not missing |
| CSP: `style-src 'unsafe-inline'` (10055) | 5 | Real weakness: inline style is allowed; script is still `'self'` |
| Permissions-Policy header not set (10063) | 5 | Low: no sensitive browser features are used, but add the header |
| Cross-Origin-Embedder-Policy missing (90004) | 8 | Low: no cross-origin isolation required; adding COEP can break images |
| Authentication Request Identified (10111) | 1 | Informational: ZAP found the login form |
| Session Management Response Identified (10112) | 5 | Informational: ZAP found the session cookie |

**The honest limitation:** the scan was **unauthenticated**. It exercises the login surface and static assets, not the post-login pages. Authenticated coverage comes from the 32 tests and the IDOR replay, not from ZAP. Do not claim a full authenticated penetration test.

**One-liner:** "ZAP found no exploitable failures; the warnings are hardening items, and the scan was unauthenticated."

### 9.8 The external port scan

From outside the network:

- 80 open (Caddy/Headscale)
- 443 open (Caddy/Headscale)
- 8443 closed
- 5432 closed
- 8000 closed

This is the evidence for R-12 and the central architectural claim. If the examiner asks "how do you know the app is not public?", this is the answer.

### 9.9 What was not tested

Say this before you are asked:

- No authenticated ZAP scan.
- No Burp Suite manual penetration test.
- No fuzzing of the upload parser or the HTML forms.
- No 500-session load test or latency baseline (M09-03).
- No timed restore under pressure; the restore was verified, not timed.
- No Linux VM path; the deployment was tested on one Windows 11 build with Docker Desktop.
- The rate limiter was tested with a small burst, not a distributed botnet.

That list is not a weakness in the discussion; it is evidence that you know the difference between "tested" and "secure".

\newpage

## 10. The four code defects, the compliance gaps and the honest limitations

### 10.1 D-1 — Role and staff removal fails at runtime (Medium)

**What happens.** The `lms_app` role has `DELETE` revoked on `lms.user_roles` and `lms.course_staff` as part of least privilege, but the administrative routes issue `DELETE` against those tables. Removing a role or a staff assignment raises a database permission error instead of succeeding.

**Why it matters.** It is not exploitable, but it breaks offboarding, which is a security-relevant process. A leaver may keep access because the removal fails.

**Fix.** A narrow grant on those two join tables (not on academic tables) or a soft-revocation column, followed by regression tests.

**Why it was not fixed before submission.** It needs a schema migration and a re-run of the privilege suite; the submission window did not allow a safe retest. It is documented rather than hidden.

### 10.2 D-2 — IT administrator can reset a system administrator (High)

**What happens.** The account-reset route checks that the caller holds an account-administration role but does not compare role hierarchy. An `it_administrator` can reset the password and MFA of a `system_administrator`, then authenticate as that account.

**Why it matters.** Full administrative control, including the ability to change other accounts. The action is audited, but detection is not prevention. This is the highest-priority code fix.

**Fix.** An explicit hierarchy rule: only a system administrator may modify another system administrator, and no one may modify their own privileged role. Add a test for the denied path.

**One-liner:** "The role check exists; the hierarchy check does not."

### 10.3 D-3 — Student administration is over-privileged (Medium)

**What happens.** `student_administration` is in `COURSE_ADMIN_ROLES` and `OVERSIGHT_ROLES`, so it can create courses, assign staff and read gradebooks across every department, rather than only managing enrolments and student records.

**Why it matters.** Broken access control and excessive privilege. It is a design limitation of the first-milestone role model, not a single slipped line.

**Fix.** A narrower permission set plus department scoping, with tests for the denied actions.

### 10.4 D-4 — No grade approval workflow or optimistic locking (High)

**What happens.** `grades` has no status column and no version column. Staff can update a grade in place, and two concurrent edits last-write-wins. The audit trigger records every change, which gives detection but not prevention.

**Why it matters.** Separation of duties. A malicious or careless lecturer can change a published mark without a second approver. This is R-21.

**Fix.** A draft → submitted → approved → published state machine, a second approver, a version column/ETag for optimistic concurrency, and registrar review of the audit export in the meantime.

### 10.5 The compliance position

**GDPR.** The technical enablers are data minimisation, residency (all PII on premises), RBAC, audit, TLS, Argon2id, MFA and soft delete. The gaps are the data-subject portal (access/erasure), a retention schedule, and a documented 72-hour breach runbook. Do not claim "GDPR compliant"; claim "technical controls mapped to GDPR principles, with named gaps".

| GDPR principle/right | Control | Gap |
|---|---|---|
| Lawfulness, fairness, transparency (5, 6) | Admin-created accounts, no self-registration | Privacy notice is institutional |
| Purpose limitation/minimisation (5) | Only necessary fields stored | Process review |
| Accuracy (5) | Staff-corrected grades, audited | No approval workflow |
| Storage limitation (5) | Soft delete, 14-day backups | No automated retention schedule |
| Integrity/confidentiality (5, 32) | Argon2id, MFA, TLS, RBAC, CSRF, CSP, least privilege | At-rest encryption gap |
| Access (15) | Manual assembly by administrators | No self-service export |
| Erasure (17) | Soft delete/anonymisation possible | No approved workflow/audit |
| Breach notification (33) | Audit trail supports investigation | No 72-hour runbook |

**FERPA.** Grades, submissions and roster membership are education records. Access is limited to the student, assigned course staff and specified administrators under the "school official" exception; system administrators are blocked from academic data; every access denial and grade change is logged. The prototype does not implement a formal disclosure log or parent/eligible-student consent workflow.

**UK DPA 2018.** Applies alongside GDPR; the same controls and gaps.

### 10.6 The Requirements Traceability Matrix in numbers

| Priority | Implemented | Partial | Not implemented | Total |
|---|---|---|---|---|
| P0 | 7 | 0 | 0 | 7 |
| P1 | 8 | 4 | 2 | 14 |
| P2 | 4 | 5 | 7 | 16 |
| P3 | 0 | 0 | 5 | 5 |
| **Total** | **19** | **9** | **14** | **42** |

The P1 not-implemented rows are transcript export and the 500-session load baseline. The P2 not-implemented rows include JWT, refresh rotation, malware quarantine, grade approval, optimistic locking, GDPR portal and CISO dashboard. P3 is WebAuthn, signed transcripts, DPoP, cryptographic erasure and SIEM.

### 10.7 The "not implemented" list to memorise

- JWT access/refresh tokens and rotation.
- `__Host-` cookie prefix and `SameSite=Strict`.
- 15-minute idle timeout.
- Column-level encryption of grades and PII.
- Antivirus/malware quarantine.
- Grade approval state machine and optimistic locking.
- GDPR self-service export/erasure portal.
- CISO dashboard and SIEM/anomaly alerting.
- 500-session load test.
- Department-level user scoping.

### 10.8 What is genuinely strong

- Centralised, deny-by-default authorisation on every course route.
- Append-only audit enforced by database triggers and grants.
- Argon2id with sound parameters and mandatory TOTP.
- No public application ingress; external scan verified.
- Container hardening and internal database network.
- Restore tested and documented.
- The honesty of the evaluation: defects and gaps are disclosed, not buried.

\newpage


## 11. Discussion questions and model answers

These are the questions you are most likely to get. The answers are written to be spoken, not read. Where a question is a trap, the trap is explained.

### A. Project and scope

**1. In one sentence, what is this project?**

"Simpsons University is migrating to a hybrid LMS; I acted as CISO, assessed the risk, built a working secure prototype called Recall to test the controls, and evaluated what is still unsafe."

**2. Why did you build an application instead of just writing a report?**

"Because a control that has never run is a hypothesis. Building it produced evidence a document cannot: 32 passing tests, a real audit trigger, a real TLS endpoint, an external port scan and four code defects found by review. It also made the report honest, because I could see what actually broke."

**3. What is the difference between the target architecture and what you deployed?**

"Figure 1 is the target: DMZ, VLANs, NGFW, WAF, cloud tier, SIEM, WORM backups. Figure 2 is what I could actually run: one Windows workstation, Docker Desktop, five containers and a self-hosted Headscale control plane. The report separates them so I am not claiming infrastructure that does not exist."

**4. What was the hardest constraint?**

"One workstation and a residential connection. That is why the prototype collapses the data centre onto Docker networks and why the two highest residual risks are the single host and the public control plane. I could not fix those with code; I had to score them honestly and put them in the roadmap."

**5. What did you actually deliver?**

"A 40-page report, a 22-risk register with a treatment plan, a 12-slide defence deck, a working Flask/PostgreSQL LMS, a Docker deployment, a Headscale/WireGuard remote-access layer, 32 tests, SAST/SCA/DAST evidence and a public GitHub repository."

### B. Architecture and network

**6. Walk me through a request from a student's browser to the database.**

"The browser reaches the host on 8443 over the LAN or the WireGuard tailnet. Nginx terminates TLS and proxies to Gunicorn, which runs Flask as an unprivileged user with a read-only filesystem. Flask authenticates the session, checks CSRF, calls the course authorisation helper, and only then uses SQLAlchemy over an internal Docker network to reach PostgreSQL. The database has no published port, so the browser can never reach it directly."

**7. Why did you remove the application from the public internet?**

"Because a public LMS is scanned continuously and every route, library and login form is reachable. Removing public ingress eliminates internet-wide exploitation of the app, which is R-12. It is a risk transfer, not a magic fix: the control plane becomes the public target, which is R-13, and every enrolled endpoint becomes an insider, which is R-14. Both are in the register."

**8. Why Headscale instead of a commercial VPN?**

"Cost, self-hosting and learning. Headscale is an open-source implementation of the Tailscale control protocol, so it gives WireGuard-based remote access without a per-user subscription. The trade-off is operational burden: I have to run, patch, monitor and back up the control plane. A commercial service would reduce that burden but add a third-party dependency and a recurring cost."

**9. What happens if Headscale is compromised?**

"An attacker who controls the control plane could register a device inside the tailnet and reach the application on 8443. They would still need a valid account and TOTP to log in, so it is not game over, but it is a serious foothold. That is why R-13 stays High: there is no OIDC, no registration rate limiting and no control-plane monitoring yet. The fix is OIDC, rate limits, new-node alerts and separating the control plane from the app host."

**10. Why does the app use a self-signed certificate?**

"Because the app name is internal/tailnet-only and I did not complete a DNS-01 certificate for it. It is a real weakness, R-15: a CN-only self-signed certificate trains users to click through warnings and prevents reliable hostname verification. The fix is a proper SAN certificate from Let's Encrypt via Cloudflare DNS-01, which is a configuration change to Nginx."

**11. What happens if the Windows host reboots?**

"Docker Desktop and the Tailscale tray application have to start again, and auto-start depends on the user logging in. Until they do, the LMS and new device enrolment are offline. That is R-19, the highest residual risk at 16. The fixes are a UPS, a second host or a small Linux server, health alerting and a documented restart runbook."

**12. Is Docker Desktop on Windows production-ready for this?**

"No. It is a development/prototype environment: Linux containers inside a WSL2 VM, one host, one kernel, no redundancy. A production deployment would run on a Linux host or an orchestrated cluster with managed PostgreSQL, multiple app replicas, a shared limiter store, proper secrets management, monitoring and tested backups. The application code would port; the operations model would not."

### C. Identity, authentication and sessions

**13. Walk me through login and MFA.**

"The user posts email and password with a CSRF token. The password is verified against an Argon2id hash. If the account has MFA, the session moves to a pending state and the user is sent to `/mfa`; the code is verified against the Fernet-decrypted TOTP secret. On success the session is cleared and rebuilt, then the user is logged in. Failed attempts are audited with the email and reason, never the password or code."

**14. Why Argon2id and not bcrypt?**

"Argon2id is memory-hard, so it resists GPU and ASIC cracking much better. I use t=3, 64 MiB, p=2, with a unique salt and parameters per hash. bcrypt is acceptable but has a 72-byte input limit and a fixed 4 KiB memory footprint; PBKDF2 is not memory-hard; scrypt has parameter pitfalls. Argon2id is the OWASP default and the SRS asks for memory-hard hashing."

**15. Why TOTP and not SMS or WebAuthn?**

"SMS is vulnerable to SIM swapping and forces the university to hold phone numbers, which is more PII. WebAuthn is the correct long-term choice because it is phishing-resistant, but it needs hardware tokens or platform authenticators and a registration/recovery workflow that was out of scope. TOTP is standards-based, offline, free and works on any phone. Its weakness is a real-time phishing relay, which is why WebAuthn is on the roadmap."

**16. Why no JWT? The SRS asks for it.**

"Because this is a server-rendered monolith with one origin and no separate API consumer. An opaque session gives immediate server-side revocation and exposes no claims to JavaScript. A JWT would add a signing-key lifecycle, a refresh-token store, clock-skew handling and a second authentication path without improving the browser flow. I marked M06-03/M06-04 as not implemented and justified the deviation rather than claiming a control that does not exist."

**If pressed:** describe the JWT design you would use if an API were added: 15-minute RS256 access token with `iss`/`aud`/`exp`/`nbf`/`jti`, rotating refresh token in a `__Host-refresh` HttpOnly/Secure/Strict cookie, hashed token families, reuse detection.

**17. How do you prevent session fixation?**

"The session is cleared and rebuilt before `login_user` on password login, MFA success and password change. Flask-Login's strong session protection also invalidates a session whose client fingerprint changes. The cookie is HttpOnly, Secure under HTTPS and SameSite=Lax, with an eight-hour absolute lifetime."

**18. How do you prevent CSRF?**

"Flask-WTF CSRFProtect is initialised globally, every POST form carries a token, and SameSite=Lax blocks cross-site POSTs as a second layer. A tokenless POST to `/login` returns 400; that is the test evidence."

**19. What is still missing from the session design?**

"The `__Host-` prefix, `SameSite=Strict` and a 15-minute idle timeout. They are one-line configuration changes but they alter the CSRF model and need a full regression run. They are marked Partial in the RTM, not claimed as done."

### D. Authorisation and application security

**20. How do you stop a student reading another student's grade or submission?**

"Every course-scoped route calls a single deny-by-default helper, `require_course_access`. It resolves whether the user is staff, enrolled or oversight, and aborts if the answer is none. Downloads re-check authorisation on every request rather than relying on an unguessable UUID. The test suite authenticates as two students, a lecturer, a TA, a manager, an auditor and a system administrator and asserts 403 on every foreign object."

**21. How do you stop SQL injection?**

"SQLAlchemy ORM and bound parameters throughout; no string-concatenated SQL; database errors are not returned to users; the application role is least-privileged. Bandit found nothing and the manual review checked every `text()` call. The honest limit is that an ORM does not fix business-logic errors, which is why the review matters."

**22. How do you stop XSS?**

"Jinja2 autoescaping is on, no template uses `|safe` for user content, and the CSP blocks inline script, framing and object embedding. HSTS and nosniff are also set. ZAP found no XSS failure. The caveat is `style-src 'unsafe-inline'`, which allows inline styles; it is a hardening item, not a script-execution bypass."

**23. A student uploads a malicious PDF. What happens?**

"The extension allow-list, size cap and magic-byte check accept it if it is a real PDF, and it is stored outside the web root under a random key. It is served only through an authorised route as an attachment with nosniff, so the server never executes it. But there is no antivirus scan, so a lecturer could still download and open it. That is R-06, residual 12 High; ClamAV quarantine is the fix."

**24. Can an administrator change grades?**

"A system administrator is blocked from academic data by RBAC. Course staff can change grades for their courses, and every change is emitted by a database trigger into the append-only audit log. But there is no draft → submitted → approved → published workflow and no optimistic locking, so an authorised lecturer can change a published mark without a second approver. That is R-21 and defect D-4."

**25. How do you know the audit log was not edited?**

"The `lms_app` role has no `UPDATE`, `DELETE` or `TRUNCATE` on `audit_logs`, and triggers reject those operations. Grade changes are written by a trigger, not by application code, so a route cannot skip the audit. The honest limit: a PostgreSQL superuser could disable triggers. The design assumes the application role is the likely foothold, not the DBA."

### E. Risk assessment

**26. How did you identify and score the risks?**

"NIST SP 800-30 for the process, STRIDE per architecture element, OWASP Top 10 for the application layer. I walked the data-flow diagram and asked which spoofing, tampering, repudiation, disclosure, denial-of-service and elevation events were plausible. I scored likelihood and impact 1–5 on a 5×5 matrix, recorded inherent and residual scores, an owner, a treatment and a regulatory mapping."

**27. How many Critical risks are there? (Trap)**

"Four inherent Critical: R-02 at 25, and R-01, R-03 and R-04 at 20. R-06 is 16, so High. Residual: zero Critical, ten High. The register and Appendix A are authoritative. An earlier narrative summary said 5/9, which was a counting error; it has been corrected to 4/17/1 and 0/10/11/1."

**Why this is a trap:** the submitted report may still say 5/9. Do not panic and do not invent a fifth Critical. Say the register is the source of truth and the summary was corrected.

**28. Why are ten risks still High after all those controls?**

"Because the remaining risks are mostly infrastructure and process, not code. The single host, the public control plane, unencrypted data at rest, backups on the same host, enrolled endpoints, denial of service, compliance workflows, insider grade changes and physical theft. Each has an owner, a cost and a phase; none is a cryptographic failure."

**29. What is your highest residual risk?**

"R-19, loss of the hosting workstation, at 16: likelihood 4 × impact 4. Power cuts, Windows updates, Docker Desktop not starting, the Tailscale tray app closing and ISP outages are routine. There is no UPS, no redundant host and no health alerting. It is the clearest example of a risk that cannot be fixed by code."

**30. Why should we trust your scores?**

"You should not trust them as objective truth; they are judgements. What you can check is the method, the consistency and the evidence. I used a defined scale, scored conservatively, kept partial controls at likelihood 3 rather than 1, recorded owners and mapped each risk to a requirement and a test. The register is auditable, not just assertive."

**31. What is the difference between inherent, residual and target?**

"Inherent is before controls; residual is after the controls actually deployed; target is the acceptance threshold, ≤ 9. The gap between residual and target is the roadmap. For example, R-10 is inherent 15, residual 12, target ≤ 9; the offsite immutable backup is what closes it."

### F. Testing and evaluation

**32. How did you test it?**

"Four ways: SAST with Bandit, dependency analysis with pip-audit, 32 pytest cases plus a PostgreSQL privilege suite, and DAST with scripted HTTP checks plus an OWASP ZAP baseline. I also verified the deployment: container health, firewall rules, tailnet status, scheduled tasks and an external port scan. Then a manual code review found four defects."

**33. What did ZAP find?**

"Zero failures, seven warnings, 61 passes against the login surface and static assets. The warnings are CSP `style-src 'unsafe-inline'`, missing Permissions-Policy, missing COEP, cache-control notices and two informational detections. The scan was unauthenticated, so it is not a full penetration test."

**34. What do Bandit and pip-audit not catch?**

"Bandit cannot see broken access control, business logic, a missing ownership check or a misconfigured container. pip-audit is a snapshot; a CVE published the next day is not in the result. That is why the manual review found D-1 to D-4 and why the RTM marks the dependency gate as partial."

**35. What defects did you find?**

"D-1: role and staff removal fails because `DELETE` is revoked on the join tables. D-2: an IT administrator can reset a system administrator, which is privilege escalation. D-3: student administration is over-privileged. D-4: no grade approval workflow or optimistic locking. They are reported with severity, impact and remediation, not hidden."

**36. What did you not test?**

"Authenticated ZAP, a Burp manual test, fuzzing, a 500-session load test, a timed restore under pressure, and the Linux VM deployment path. The rate limiter was tested with a small burst, not a botnet. I state those limitations in Section 5.5 rather than implying the suite is exhaustive."

### G. Compliance, operations and reflection

**37. Is Recall GDPR compliant?**

"No, and I would not claim it is. The technical enablers are there: minimisation, residency, RBAC, audit, TLS, Argon2id, MFA and soft delete. The gaps are the data-subject access/erasure portal, a retention schedule and a documented 72-hour breach runbook. Compliance is an institutional process, not a code property."

**38. How does FERPA apply?**

"Grades, submissions and roster membership are education records. Access is limited to the student, assigned course staff and specified administrators under the school-official exception. System administrators are blocked from academic data, and access denials and grade changes are logged. The prototype does not implement a formal disclosure log or a parent/eligible-student consent workflow; a production deployment would need those."

**39. How are secrets managed?**

"`.env` is excluded from git and ACL-restricted; the Cloudflare token has DNS-edit scope only and lives outside the repository; TOTP secrets are encrypted with a key outside the database. The gap is that there is no secrets manager, no automated rotation and no audit of secret access. `.env` is a single point of failure, R-18."

**40. What would you do in the first 72 hours of a breach?**

"Preserve the audit log and container logs, isolate the host from the network, rotate the Cloudflare token, Headscale pre-auth keys, session secret and database credentials, identify affected accounts and data from the audit trail, and notify the university's DPO so the 72-hour GDPR assessment can start. The gap is that this runbook is not written down yet, which is part of R-20."

**41. How would this scale to 5,000 students?**

"The application code would mostly port, but the operations model would not. I would need multiple Gunicorn workers and app replicas behind a load balancer, a shared rate-limit store such as Redis, a managed or replicated PostgreSQL with PITR, object storage for uploads, centralised logging and monitoring, and a proper identity provider. The single host and in-process limiter are the first bottlenecks."

**42. What would you do differently with more time?**

"Write the threat model before the first line of code; add CI gates for Bandit, pip-audit and ZAP; implement the grade approval workflow and department scoping earlier; use a secrets manager; and test the restore under time pressure. I would also fix D-2 before anything else, because privilege escalation is the most serious code defect."

**43. What are you most proud of?**

"The centralised authorisation helper and the append-only audit trigger. They are small, unglamorous controls that remove a whole class of bugs: a route cannot forget the ownership check if every route calls the helper, and a route cannot skip the audit if the database writes it. The external port scan is the other one: the app really is not public."

**44. Give me your conclusion in one sentence.**

"Recall is safer than a conventional public LMS against internet-wide attackers, but it is not yet safe enough for real student grades against loss of the single host or a malicious insider — and the report says exactly that."

\newpage

## 12. The last-minute cheat sheet

### 12.1 Ten sentences to memorise

1. "Recall is a Flask/PostgreSQL LMS built to test the security controls in the report, not just describe them."
2. "Only the Headscale control plane is public; the app is reachable on 8443 only over the LAN or tailnet."
3. "The core controls are Argon2id, mandatory TOTP, server-side RBAC, CSRF, CSP, validated uploads and an append-only audit log."
4. "There are 22 risks: 4 Critical and 17 High inherent, 0 Critical and 10 High residual."
5. "The highest residual risks are the single host (R-19), the control plane (R-13), backups (R-10), data at rest (R-09), malicious uploads (R-06) and insider grades (R-21)."
6. "Testing: 32 pytest, Bandit 0, pip-audit 0, ZAP 0 fail / 7 warn / 61 pass, external scan only 80/443 open."
7. "The four defects are D-1 role removal, D-2 admin hierarchy, D-3 over-privileged student admin and D-4 grade approval."
8. "Not implemented: JWT, field-level PII encryption, antivirus, grade workflow, GDPR portal, CISO dashboard and a 500-session load test."
9. "The position is P0 + P1 complete with selected P2; it is not full P2 and not an Excellent-band implementation."
10. "The honest one-liner: safer against internet attackers, not yet safe for real grades against host loss or an insider."

### 12.2 Numbers table

| Fact | Number |
|---|---|
| Risks | 22 |
| Inherent Critical / High / Medium / Low | 4 / 17 / 1 / 0 |
| Residual Critical / High / Medium / Low | 0 / 10 / 11 / 1 |
| RTM rows | 42 |
| RTM implemented / partial / not | 19 / 9 / 14 |
| P0 implemented | 7 / 7 |
| Automated tests | 32 passed in 17.75s |
| Bandit | 0 High / 0 Medium / 0 Low |
| pip-audit | 0 known vulnerabilities |
| ZAP | 0 fail / 7 warn / 61 pass |
| Roles | 8 |
| Database tables | 16 |
| Python modules | 16 |
| Upload cap | 10 MiB |
| Session lifetime | 8 hours |
| Backup retention | 14 days |
| Backup time | 02:00 daily |
| Public ports | 80, 443 |
| Private app port | 8443 |
| TLS | 1.3 and 1.2 only |
| Argon2id | t=3, 64 MiB, p=2 |
| RPO / RTO | ≤ 24 h / ≤ 4 h |

### 12.3 Do not say

- "I implemented JWT." You did not.
- "I have field-level encryption for grades." You do not; only TOTP secrets are encrypted.
- "I have antivirus scanning." You do not.
- "I have a grade approval workflow." You do not; you have audit detection.
- "I am fully GDPR compliant." You are not; you have technical enablers and named gaps.
- "ZAP was a full authenticated penetration test." It was an unauthenticated baseline.
- "The target architecture is deployed." It is a design; Figure 2 is what runs.
- "The containers run natively on Windows." They are Linux containers in a WSL2 VM.
- "There are five Critical risks." There are four; the register is authoritative.
- "The VPN makes it secure." It moves risk to the control plane and the endpoint.

### 12.4 Phrases that buy you time

- "Let me separate what is deployed from what is proposed."
- "The register is the source of truth for the score; the report narrative summarises it."
- "That is a known gap, and it is recorded as R-xx with an owner and a phase."
- "I can show you the evidence rather than assert it."
- "The honest answer is that I did not test that; here is what I did test."

### 12.5 If you blank

Use this structure for any question:

1. **What the control is.**
2. **What threat it stops.**
3. **What the limitation is.**
4. **What the evidence is.**

Example: "Argon2id is memory-hard password hashing. It stops offline cracking if the database is stolen. It does not stop phishing, which is why MFA is mandatory. The evidence is the hash parameters and the authentication tests."

\newpage

## 13. Glossary

| Term | Plain-English meaning |
|---|---|
| Argon2id | Memory-hard password hashing function; makes GPU cracking expensive |
| Audit log | Append-only record of security-relevant events |
| Authentication | Proving who you are |
| Authorisation | Deciding what you are allowed to do |
| BCDR | Business continuity and disaster recovery |
| CSP | Content-Security-Policy; browser rules that restrict script/style/frame sources |
| CSRF | Cross-Site Request Forgery; tricking a logged-in browser into a state-changing request |
| DAST | Dynamic application security testing; attacking the running app |
| DMZ | Network segment for public-facing services |
| Docker | Container packaging and runtime |
| DPO | Data Protection Officer |
| FERPA | US education-records privacy law |
| GDPR | EU/UK data protection regulation |
| Gunicorn | Python WSGI server that runs Flask in production |
| Headscale | Open-source self-hosted implementation of the Tailscale control protocol |
| HSTS | Header forcing HTTPS for future visits |
| IDOR | Insecure Direct Object Reference; changing an ID to access someone else's object |
| Inherent risk | Risk before controls |
| JWT | JSON Web Token; signed claims used for stateless auth |
| Least privilege | Giving an account only the permissions it needs |
| MFA | Multi-factor authentication |
| Nginx | Reverse proxy and TLS terminator |
| NIST SP 800-30 | Risk assessment guide |
| ORM | Object-relational mapper; SQLAlchemy generates parameterised SQL |
| OWASP Top 10 | Common web application risk categories |
| P0/P1/P2/P3 | Priority tiers from foundation to future |
| PostgreSQL | Relational database |
| RPO | Recovery point objective; how much data you can afford to lose |
| RTO | Recovery time objective; how long recovery may take |
| RBAC | Role-based access control |
| Residual risk | Risk after controls |
| SAST | Static application security testing; reading code without running it |
| SCA | Software composition analysis; dependency vulnerability scanning |
| SM-2 | Spaced-repetition scheduling algorithm used by the flashcards |
| STRIDE | Threat categories: spoofing, tampering, repudiation, disclosure, DoS, elevation |
| Tailnet | Private WireGuard network managed by Tailscale/Headscale |
| TDE | Transparent data encryption at the database/storage layer |
| TLS | Transport Layer Security |
| TOTP | Time-based one-time password (RFC 6238) |
| WAF | Web application firewall |
| WSL2 | Windows Subsystem for Linux, version 2; runs the Docker VM |
| WORM | Write once, read many; immutable backup storage |
| XSS | Cross-site scripting |

\newpage

## 14. Demo script and source map

### 14.1 A 10-minute live demo

**Minute 0–1: the frame.**

"This is Recall, the working prototype for the Simpsons University LMS security evaluation. The key design decision is that the application has no public ingress; only the Headscale control plane is public."

**Minute 1–2: the runtime.**

Run `docker ps` and show the five containers. Say: "These are Linux containers inside Docker Desktop's WSL2 VM, not native Windows. The database has no published port; only Nginx publishes 8443."

**Minute 2–4: the user flow.**

Open `https://recall.tail.philo.build:8443` (or the LAN address). Acknowledge the certificate warning: "That is R-15, the self-signed CN-only certificate; the fix is a DNS-01 SAN certificate." Log in as a student, show the dashboard, a course, a material download and the student's own grades. Say: "The student cannot see another student's submission or grade; the route calls the central authorisation helper."

**Minute 4–5: admin and audit.**

Log in as an administrator or auditor. Show the audit console and a grade-change event. Say: "The audit row is written by a database trigger and the application role cannot update or delete it."

**Minute 5–7: the external evidence.**

Show the external port scan result: 80/443 open, 8443/5432/8000 closed. Show the ZAP summary: 0 fail, 7 warn, 61 pass. Show `docs/evidence/pytest.txt`: 32 passed. Say: "I am showing evidence, not asking you to take my word."

**Minute 7–9: the risk register.**

Open the XLSX heat map or Figure 5. Say: "22 risks, 4 Critical and 17 High inherent, 0 Critical and 10 High residual. The remaining High risks are infrastructure and process: the single host, the control plane, backups, data at rest, uploads, endpoints, DoS, compliance and insider grades."

**Minute 9–10: the close.**

"Recall is safer than a public LMS against internet attackers, but not yet safe enough for real grades against host loss or an insider. The report says exactly that, and the roadmap sequences the fixes by risk reduction per pound."

### 14.2 If the live demo fails

Do not improvise for ten minutes. Switch to the evidence:

1. `docs/evidence/runtime.txt` — headers, TLS, cookie, port scan.
2. `docs/evidence/pytest.txt` — 32 passed.
3. `docs/evidence/bandit.txt` — 0 findings.
4. `docs/evidence/pip-audit.json` — no known vulnerabilities.
5. `docs/evidence/zap-baseline.txt` — 0 fail, 7 warn, 61 pass.
6. The risk register XLSX and Figure 5.
7. The code in `app/recall/security.py`, `storage.py` and `db/04_audit.sql`.

Say: "The live host is a single workstation, which is R-19; the evidence is reproducible from the repository."

### 14.3 Source map: where each claim lives

| Claim | Where to point |
|---|---|
| Target architecture | Report Figure 1, Section 3.3 |
| Actual deployment | Report Figure 2, `deploy/docker-compose.yml` |
| Data flow and trust boundaries | Report Figure 3 |
| Backup design | Report Figure 4, `deploy/backup.sh` |
| Risk heat map | Report Figure 5, risk register `Risk Matrix` sheet |
| Auth, MFA, sessions | `app/recall/auth.py`, `security.py`, `config.py` |
| Authorisation helper | `app/recall/security.py` (`access_kind`, `require_course_access`) |
| Upload validation | `app/recall/storage.py` |
| Audit triggers | `db/04_audit.sql`, `db/05_triggers.sql` |
| Least-privilege grants | `db/ops/00_app_role.sql`, `db/tests/verify.sql` |
| Container hardening | `deploy/docker-compose.yml`, `deploy/Dockerfile` |
| Tailnet and ACL | `deploy/headscale/`, `policy.hujson` |
| Test evidence | `docs/evidence/`, `app/tests/` |
| Risk register | `docs/KH6000CMD_Risk_Register_Recall.xlsx` |
| RTM | Report Appendix B, `docs/RTM.csv` |

### 14.4 The final checklist before the discussion

- Can you say the one-sentence conclusion without notes?
- Can you state the correct risk counts: 4/17/1 inherent and 0/10/11/1 residual?
- Can you name the four Critical inherent risks: R-02, R-01, R-03, R-04?
- Can you name the top residual risks: R-19, R-13, R-06, R-09, R-10, R-21?
- Can you explain why there is no JWT without sounding defensive?
- Can you explain the difference between Figure 1 and Figure 2?
- Can you name the four defects and the first fix (D-2)?
- Can you list what was not tested?
- Can you give the ZAP result: 0 fail, 7 warn, 61 pass, unauthenticated?
- Can you explain why the app is not public and what risk that creates?

If you can do those ten things, you will not be cooked.
