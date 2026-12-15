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
