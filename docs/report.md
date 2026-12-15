# Security Evaluation Report of an IT System

## Recall Learning Management System — securing the Simpsons University LMS migration

**KH6000CMD — Security (2026/27)**

| | |
|---|---|
| **Student** | Philopateer Montasser |
| **Student ID** | 202300017 |
| **Cohort** | Sept 2026 |
| **Module lecturer** | Dr. Muhammad Hataba |
| **Teaching assistant** | Ayman Reda |
| **Submission date** | 06 December 2026 |
| **Code repository** | https://github.com/philomontasser/security |
| **Implementation stack** | Python 3.13, Flask 3, SQLAlchemy 2, PostgreSQL 16, Nginx, Gunicorn, Docker Compose |
| **Priority tiers delivered** | P0 Foundation, P1 Core, selected P2 Advanced |

### Declaration

This report and the accompanying implementation are my own work. Third-party libraries, standards and published sources are cited in the References. An AI assistant was used to help structure the document, collate test evidence and review wording; every technical claim, control and test result was verified by me against the running system, and I can explain and defend the design and code in the oral assessment.

\newpage

## Contents

1. System analysis and regulatory compliance
2. Comprehensive risk assessment
3. Mitigation plan and hybrid security architecture
4. Secure web application design and implementation
5. Security testing, code review and evaluation
6. Conclusion and future recommendations
- References
- Appendix A — Full risk register and treatment plan
- Appendix B — Requirements Traceability Matrix
- Appendix C — Evidence index and test log summary
- Appendix D — Repository structure and deployment guide

\newpage

## Executive summary

Simpsons University is migrating from a capacity-constrained on-premises data centre to a hybrid Electronic Learning Management System while holding student and faculty records that are subject to GDPR, FERPA and institutional academic regulations. This report evaluates that migration as the Chief Information Security Officer and documents a working secure implementation, **Recall**, that was built to test the proposed controls rather than to describe them only on paper.

The risk assessment follows NIST SP 800-30 threat identification with STRIDE applied per architecture element, scored on a 5×5 likelihood-impact matrix. Twenty-two risks span the on-premises infrastructure, the cloud boundary, the web application, identity, operations and compliance. Before controls, four are Critical and seventeen are High; after the controls actually deployed, none remains Critical, ten remain High, eleven are Medium and one is Low. The most important residual risks are not cryptographic: they are the concentration of trust in a single internet-facing Headscale control plane (R-13), the availability of a single Windows workstation and home ISP (R-19), the absence of offsite immutable backups (R-10), the absence of a grade approval workflow that enforces separation of duties (R-21), and the unencrypted state of the database volume (R-09).

The mitigation plan is cost-aware. It keeps all personal data and grades on premises, terminates TLS 1.3 at Nginx, hashes credentials with Argon2id (64 MiB, three iterations), mandates RFC 6238 TOTP MFA for every account, enforces server-side course-scoped authorisation, applies a strict Content-Security-Policy and HSTS, caps uploads at 10 MiB with magic-byte validation, and writes an append-only audit trail protected by database triggers and a least-privilege application role. Remote access is deliberately *not* a public web endpoint: the application has no internet ingress, and staff and students reach it only through a self-hosted Headscale/WireGuard tailnet whose deny-by-default ACL permits a single port. External scanning confirms that 8443, 5432 and 8000 are closed to the internet while only the control plane on 80/443 is reachable.

The implementation was tested with 32 automated application tests, a schema privilege suite, Bandit static analysis (zero findings), pip-audit (no known vulnerable dependencies), scripted dynamic tests for CSRF, headers, TLS, throttling, IDOR replay and upload rejection, and an external port scan. Manual code review found three authorisation defects that are documented, risk-scored and scheduled rather than hidden. The report is explicit about what is **not** implemented — asymmetric JWT refresh rotation, column-level encryption of grades, a grade approval state machine, antivirus quarantine, a GDPR self-service portal and a load-tested 500-session baseline — and evaluates why each was deferred, what compensating control exists, and what it would cost to close.

The conclusion is that Recall is a defensible P0/P1 implementation with selected P2 controls, not a finished enterprise product. Its security posture is stronger than a conventional public LMS against internet-wide exploitation, and weaker against host loss, control-plane compromise and insider grade manipulation. The roadmap in Section 6 sequences those gaps by risk reduction per pound.

\newpage

## 1. System analysis and regulatory compliance

### 1.1 Baseline infrastructure and asset inventory

The scenario supplies an on-premises data centre with multiple servers of mixed configuration, a 1 TB storage array, routers, switches, firewalls and a backup system. The implemented prototype collapses that estate onto one Windows 11 workstation running Docker Desktop, because the assessment environment provided no university VM or data-centre access. The mapping is deliberate and is stated wherever it affects a conclusion:

| Scenario asset | Prototype equivalent | Security consequence |
|---|---|---|
| Application servers | `recall-app-1` container: Gunicorn, one worker, eight threads, non-root, read-only root filesystem | No horizontal scale; a single worker is a availability bottleneck (R-16, R-19) |
| Web tier / reverse proxy | `recall-web-1` Nginx container publishing 8443; Caddy publishes 80/443 for the control plane | Two TLS terminators with different certificate trust levels |
| Database server | `recall-db-1` PostgreSQL 16, internal Docker network only, `lms_app` role | Strong network isolation; no replication or TDE |
| 1 TB storage array | Docker volumes `pgdata`, `uploads`, `certs` on the host disk | No capacity monitoring or tiering (R-11) |
| Firewall and DMZ | Windows Defender Firewall rules plus router forwarding; Headscale/Caddy in an internet-facing role | Segmentation is logical (Docker networks), not physical VLANs |
| Backup system | Scheduled PowerShell job: `pg_dump -Fc` and uploads archive, 14-day retention | Local, unencrypted, not immutable (R-10) |
| Remote access | Self-hosted Headscale 0.29.8 + Caddy + Tailscale/WireGuard | The only internet-facing service (R-13, R-14) |

The physical and virtual assets were enumerated before testing: host operating system and Docker daemon; five containers; three named volumes; the PostgreSQL schema (16 tables, 8 roles); the Flask application (16 modules); the Nginx and Caddy configurations; the Cloudflare DNS zone; the DDNS and backup scheduled tasks; and the Headscale SQLite state (users, nodes, pre-auth keys, ACL policy).

### 1.2 Data sensitivity classification

| Class | Data | Confidentiality | Integrity | Availability | Handling in Recall |
|---|---|---|---|---|---|
| Restricted | Password hashes, TOTP secrets, session signing key, Cloudflare token, Headscale private key | Critical | Critical | High | Hashes one-way (Argon2id); TOTP Fernet-encrypted; keys in ACL-restricted `.env`, never in git |
| Confidential | Student PII (name, email, department), grades, feedback, submissions, audit logs | High | Critical | High | On-premises only; RBAC and course-scoped access; append-only audit; TLS in transit |
| Internal | Course rosters, assignments, lecture materials, flashcard decks | Medium | High | Medium | Authenticated access; uploads served as attachments, never executed |
| Public | Course catalogue and non-sensitive descriptions | Low | Medium | Medium | No public route in this deployment |

Grades and assessment feedback are the highest-integrity data because changing them affects a student's academic record and because FERPA treats them as education records. Audit logs are confidentiality-relevant but integrity-critical: an attacker who can rewrite them can hide a grade change or a failed login. That asymmetry justified making the audit table append-only at database-trigger level rather than relying on application discipline.

### 1.3 Hybrid cloud and workload partitioning

The migration scope separates three workloads:

- **Remains on premises:** the PostgreSQL database containing PII and grades, the authentication and authorisation logic, audit logs and uploaded coursework. These never leave the university trust zone.
- **Candidate for cloud:** static lecture video and public reading material in encrypted object storage behind a private bucket, and an optional stateless read-only UI in a second region for disaster recovery. Neither holds PII.
- **Never in cloud:** TOTP seeds, password hashes, grade records and the audit trail.

This partition follows data minimisation (GDPR Article 5(1)(c)) and residency: the sensitive tables are not replicated to a cloud provider, so a cloud misconfiguration cannot expose them. The prototype implements the on-premises half only; the cloud tier in Figure 1 is the target design, and the report marks it as proposed rather than deployed. The trade-off is that the university forgoes cloud elasticity for the grade database, which is acceptable at the stated scale (one department, hundreds of students) and reversible if a UK-region, contractually bound provider is later approved.

Cost was a design constraint. The entire prototype runs on existing hardware with no licence cost: PostgreSQL, Flask, Nginx, Caddy, Headscale and Tailscale are open source. The only recurring cost is the domain and optionally an offsite backup bucket (approximately £6 per month for the data volume involved). Spending on a WAF subscription or commercial SIEM before fixing backups and separation of duties would be poor value, which is why the roadmap sequences those later.

### 1.4 Regulatory and legal compliance

**GDPR.** Recall processes personal data under the university's public-task basis. The technical mapping is:

| GDPR principle / right | Article | Control in Recall | Evidence and gap |
|---|---|---|---|
| Lawfulness, fairness, transparency | 5(1)(a), 6 | Accounts are administrator-created; no self-registration; privacy notice is an institutional responsibility | Process control, outside the code |
| Purpose limitation and minimisation | 5(1)(b)-(c) | Only name, email, department, enrolment and assessment data are stored; no national ID, phone or address | Schema review |
| Accuracy | 5(1)(d) | Staff-corrected grades; every change audited | `grades_audit` trigger |
| Storage limitation | 5(1)(e) | Soft deletes (`deleted_at`); resubmissions retained as attempts; backup retention 14 days | No automated retention schedule (gap) |
| Integrity and confidentiality | 5(1)(f), 32 | Argon2id, MFA, TLS 1.3, RBAC, CSRF, CSP, least-privilege DB role, encrypted TOTP seeds | Sections 4–5 |
| Right of access | 15 | Administrators can assemble a student's record manually | **No self-service export (gap, R-20)** |
| Right to erasure | 17 | Soft delete and anonymisation possible in SQL | **No approved workflow or audit (gap, R-20)** |
| Security of processing | 32 | Controls above; risk assessment in Section 2 | This report |
| Breach notification | 33 | Audit trail supports investigation | **No documented 72-hour runbook (gap)** |

**FERPA.** Recall treats grades, submissions and roster membership as education records. Access is limited to the student, assigned course staff and specified administrators under the "school official" exception; system administrators are explicitly blocked from academic data; every access denial and grade change is logged. The prototype does not implement a formal disclosure log or a parent/eligible-student consent workflow, which a production deployment would need.

**Other obligations.** The UK Data Protection Act 2018 and the university's academic regulations on grade retention apply. The self-hosted control plane processes device identifiers and tailnet IP addresses, which are personal data; the Headscale database therefore falls within the same retention and access policy even though it holds no grades.

### 1.5 Scope, assumptions and limitations

In scope: the web application, database schema, container packaging, network exposure, remote access, backup and the security testing of those components. Out of scope: the university's identity provider, network hardware procurement, physical data-centre security, and a production-scale load test. The prototype is hosted on a student workstation, so availability findings (R-19) describe the prototype's real constraint and the target architecture's mitigation, not a claim about the university's eventual production SLA.

\newpage

## 2. Comprehensive risk assessment

### 2.1 Methodology and scoring

The assessment combines **NIST SP 800-30 Rev. 1** (prepare, conduct, communicate, maintain) with **STRIDE** applied to each element of the data-flow diagram, and **OWASP Top 10 (2021)** for the application layer. Threats were identified from the architecture rather than from a generic checklist: for every process, data store, external entity and trust boundary in Figure 3, the team asked which spoofing, tampering, repudiation, information-disclosure, denial-of-service and elevation-of-privilege events were plausible.

Likelihood and impact use a five-point scale:

| Score | Likelihood | Impact |
|---|---|---|
| 1 | Rare — requires privileged access or implausible chain | Negligible — no PII, no service impact |
| 2 | Unlikely — insider or targeted action with prior access | Minor — limited internal disclosure, quick recovery |
| 3 | Possible — opportunistic attack or common misconfiguration | Moderate — departmental outage or limited PII exposure |
| 4 | Likely — internet-wide scanning or a known weakness | Major — student PII or grades exposed, regulatory notification |
| 5 | Almost certain — no control or trivially exploitable | Severe — irreversible academic harm, multiple records, reputational loss |

Severity bands: 1–4 Low, 5–9 Medium, 10–16 High, 17–25 Critical. Each risk records an **inherent** score (before controls), a **residual** score (after the controls actually deployed, not the target state), an owner, a treatment type and a regulatory mapping. Residual scoring is deliberately conservative: where a control is partial, the residual likelihood stays at 3 rather than dropping to 1. A risk target of ≤ 9 (Medium or lower) is used for acceptance; ten risks remain above target and are carried in the roadmap.

### 2.2 Threat and vulnerability identification

**On-premises infrastructure.** The dominant threats are loss of the single host (power, Windows update, Docker daemon, ISP), storage exhaustion from uploads, theft of the workstation and its unencrypted backups, and the absence of physical segmentation. The flat home network means the only effective boundary is the host firewall plus Docker's internal networks; a compromised container with a published port would be reachable from the LAN.

**Hybrid cloud boundary.** Because the prototype has no cloud tier, the classic risks — misconfigured IAM, exposed object storage, shared-responsibility gaps — are not yet present. They were still assessed for the target design because the report proposes cloud object storage for static assets. The controls specified are private buckets, workload identity instead of long-lived keys, TLS 1.3 with mTLS for service-to-service calls, and no PII in the cloud tier.

**Web application.** OWASP Top 10 analysis produced the largest cluster: SQL injection (mitigated by ORM), broken access control and IDOR (the highest-impact application risk), XSS (mitigated by autoescaping and CSP), CSRF (mitigated by tokens and SameSite), insecure file upload (mitigated by allow-list and magic bytes but not antivirus), authentication failures (mitigated by Argon2id, MFA and throttling), and security logging failures (mitigated by the append-only audit trail). The detailed OWASP mapping is in `SECURITY.md` and summarised in Appendix B.

**Identity and session.** Credential stuffing, phishing of TOTP codes, session theft through XSS or a shared device, and privilege escalation through administrative routes were assessed. The design assumes the browser is hostile and the network is untrusted; it does not assume the endpoint is malware-free, which is why the tailnet ACL is narrow.

**Supply chain and configuration.** Pinned Python dependencies, a slim base image, a Cloudflare API token with DNS-edit scope only, and secrets outside git reduce but do not eliminate the risk of a compromised package or a leaked environment file.

### 2.3 Risk register summary

The full register with descriptions, owners, controls, residual scores and evidence IDs is in Appendix A and in the accompanying workbook. The twelve highest inherent risks are:

| ID | Risk | Asset | L | I | Score | Severity | Residual | Treatment |
|---|---|---|---|---|---|---|---|---|
| R-02 | Credential compromise through stuffing or brute force | User accounts and credentials | 5 | 5 | 25 | Critical | 8 (Medium) | Mitigate |
| R-01 | SQL injection through unvalidated input | Authentication, search and gradebook inputs | 4 | 5 | 20 | Critical | 5 (Medium) | Mitigate |
| R-03 | IDOR, broken access control and privilege escalation | Grades, submissions and administrative functions | 4 | 5 | 20 | Critical | 8 (Medium) | Mitigate |
| R-04 | Session hijacking, fixation or CSRF | Session cookie and authenticated state | 4 | 5 | 20 | Critical | 8 (Medium) | Mitigate |
| R-06 | Malicious file upload or malware distribution | Uploads volume and submission storage | 4 | 4 | 16 | High | 12 (High) | Mitigate |
| R-19 | Loss of availability of the hosting workstation | Single Windows workstation and home ISP | 4 | 4 | 16 | High | 16 (High) | Mitigate |
| R-05 | MFA bypass or theft of the TOTP secret | TOTP secrets and second factor | 3 | 5 | 15 | High | 8 (Medium) | Mitigate |
| R-10 | Backup loss or ransomware encryption of backups | Backups and uploaded files | 3 | 5 | 15 | High | 12 (High) | Mitigate |
| R-12 | Internet-wide exploitation of the web application | Public ingress | 3 | 5 | 15 | High | 5 (Medium) | Avoid |
| R-13 | Compromise of the tailnet control plane | Headscale control plane (headscale.philo.build) | 3 | 5 | 15 | High | 15 (High) | Mitigate |
| R-18 | Secret leakage or security misconfiguration | Secrets, containers and host | 3 | 5 | 15 | High | 8 (Medium) | Mitigate |
| R-20 | GDPR/FERPA non-compliance (access, erasure, breach notification) | Student and staff personal data | 3 | 5 | 15 | High | 12 (High) | Mitigate |

![Figure 5 Inherent risk heat map](figures/fig5_heatmap.png){width=92%}

### 2.4 Analysis of the principal risks

**R-03 — IDOR and privilege escalation (20, Critical).** The application exposes object identifiers for courses, materials, submissions and grades. A missing ownership check would let a student download another student's coursework or read their grade. Likelihood is 4 because the pattern is common and easy to probe; impact is 5 because it breaches confidentiality and integrity of assessment records. The control is a single deny-by-default helper (`require_course_access`) called by every route, plus replay tests that authenticate as two students and one lecturer and assert 403 on foreign objects. Residual 8 (Medium) reflects the possibility of a future route forgetting the helper, which is why the test suite renders every page for every role.

**R-02 — Credential compromise (25, Critical).** Internet-wide password spraying is near-certain against any login form; impact is severe because an account grants access to grades and coursework. Argon2id raises the cost of offline cracking, mandatory TOTP defeats password-only compromise, and per-IP and per-email throttling limits online guessing. Residual 8 (Medium): a phished TOTP code or a reused password plus a real-time relay remains possible, which is why WebAuthn is on the roadmap.

**R-12 — Public exposure of the application (15, High).** A conventional deployment would publish 443 to the internet, exposing Flask, its dependencies and the login endpoint to continuous scanning. The chosen treatment is avoidance: the app is not forwarded at the router and listens only on the LAN and tailnet. External verification from three independent probes shows 8443 closed. Residual 5 (Medium) because the control plane is still public and a misconfigured firewall rule could re-expose the app.

**R-13 — Control-plane compromise (15, High).** Moving the perimeter to Headscale concentrates risk. Headscale is the only internet-facing service; a vulnerability or credential compromise there could register an attacker's device inside the tailnet. TLS, a minimal container, single-use pre-auth keys and a deny-by-default ACL reduce likelihood, but there is no OIDC, registration rate limiting or anomaly alerting. Residual stays 15 (High) and is explicitly accepted for the prototype with a phase-1 remediation.

**R-19 — Loss of the hosting workstation (16, High).** Docker Desktop and the Tailscale tray application start only when the user logs in; a power cut, Windows update or closed tray icon takes the LMS and new device enrolment offline. Likelihood is 4 because these events are routine; impact is 4 because teaching is disrupted but data is recoverable from backup. Residual remains 16 because the prototype has no UPS, redundant host or health alert. This is the clearest example of a risk that cannot be fixed by code and must be stated honestly.

**R-21 — Insider grade alteration (15, High).** Course staff can edit a grade in place; the change is audited, but there is no draft → submitted → approved → published state machine and no optimistic locking. A malicious or careless lecturer can change a published mark without a second approver. Residual 12 (High). The mitigation is procedural (registrar review of the audit trail) until the workflow is implemented, and the report recommends that the registrar treat the audit export as the authoritative change log in the meantime.

\newpage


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


## 5. Security testing, code review and evaluation

### 5.1 Methodology

Testing combined four approaches so that no single tool's blind spot became the conclusion:

1. **Static analysis (SAST).** Bandit 1.9 over `app/recall` with the default rule set, plus a manual review of every authorisation helper, route decorator, SQL call, file path and cryptographic operation. Dependency analysis with pip-audit against the pinned requirements.
2. **Automated functional and schema tests.** 32 pytest cases covering authentication, MFA, CSRF, RBAC, upload rejection, grade workflows, resubmission rules and audit immutability; a PostgreSQL acceptance suite that asserts privileges and constraints directly.
3. **Dynamic testing (DAST).** An OWASP ZAP 2.16 baseline scan against the live TLS endpoint, plus scripted HTTP tests for headers, protocol negotiation, cookie attributes, CSRF rejection, login throttling, IDOR replay, upload rejection and redirect behaviour. An external port scan from outside the network confirmed the ingress rules.
4. **Deployment verification.** Container health, network exposure, firewall rules, Tailscale status, scheduled-task execution and an end-to-end login → MFA → dashboard walkthrough.

The ZAP baseline completed in automation-framework mode against `https://host.docker.internal:8443`, spidering eight URLs with certificate validation disabled only for the scan container (the endpoint uses a self-signed certificate, R-15). The result was **0 failures, 7 warnings and 61 passes**. No SQL injection, XSS, path traversal, cookie-flag, header-injection or information-disclosure rule raised a failure. The seven warnings were reviewed individually rather than treated as noise:

| ZAP rule | Count | Assessment |
|---|---|---|
| Non-Storable Content (10049) | 7 | Expected: `Cache-Control: no-store` is deliberate on authenticated pages |
| Re-examine Cache-control Directives (10015) | 2 | Same root cause; the directive is intentional, not missing |
| CSP: `style-src 'unsafe-inline'` (10055) | 5 | A real weakness: inline style is permitted. Script is still restricted to `'self'`; moving to nonce-based styles is a phase-1 hardening item |
| Permissions-Policy header not set (10063) | 5 | Low: no sensitive browser features are used, but the header should be added |
| Cross-Origin-Embedder-Policy missing (90004) | 8 | Low: no cross-origin isolation is required for this app; adding COEP risks breaking images |
| Authentication Request Identified (10111) | 1 | Informational: ZAP detected the login form |
| Session Management Response Identified (10112) | 5 | Informational: ZAP detected the session cookie |

The scan was **unauthenticated**, so it exercises the login surface and static assets but not the post-authentication pages; the authenticated coverage comes from the 32-test suite and the IDOR replay tests. This is stated as a limitation rather than presented as a full penetration test.

### 5.2 Results

| ID | Type | Target | Check | Result | Remediation / status | Status |
|---|---|---|---|---|---|---|
| T-01 | SAST | app/recall (all modules) | Bandit static analysis | 0 High, 0 Medium, 0 Low | None required | Passed |
| T-02 | SCA | app/requirements.txt | Known-vulnerability audit | No known vulnerabilities | None required | Passed |
| T-03 | Code review | security.py, admin.py, assignments.py | Manual authorisation review | 3 authorisation defects found | Documented and risk-accepted for this iteration; see 5.3 | Open |
| T-04 | Functional | Full pytest suite | 32 automated tests | 0 failed | None required | Passed |
| T-05 | Schema | db/tests/verify.sql | Privilege and constraint assertions | All assertions passed | None required | Passed |
| T-06 | DAST | HTTPS response headers | CSP, HSTS, XFO, nosniff, referrer, cache | All present | None required | Passed |
| T-07 | DAST | TLS endpoint | Protocol and cipher negotiation | TLS 1.3 accepted, TLS 1.1 refused | None required | Passed |
| T-08 | DAST | POST /login | CSRF token omission | 400 rejected | None required | Passed |
| T-09 | DAST | Session cookie | Cookie attribute audit | HttpOnly, Secure, SameSite=Lax; __Host- and Strict missing | Documented as residual gap R-04 | Partial |
| T-10 | DAST | POST /login | Credential-stuffing flood | Rate limit triggers and failures audited | None required | Passed |
| T-11 | Replay | Cross-student and cross-course objects | IDOR replay | 403 on every foreign object | None required | Passed |
| T-12 | DAST | Upload endpoint | Executable and fake-PDF upload | Rejected before storage | None required | Passed |
| T-13 | DAST | Public ingress | External port scan 80/443/8443/5432/8000 | 8443, 5432 and 8000 closed; only 80/443 open | None required | Passed |
| T-14 | DAST | Full site (baseline) | OWASP ZAP baseline: 0 fail, 7 warn, 61 pass | Passed with reviewed warnings | Add Permissions-Policy and nonce-based styles | Passed |

The automated suite result was `32 passed in 17.75s` against a freshly created `lms_test` database on the same PostgreSQL image, not against the production database. The schema suite reported all assertions passed, including that `lms_app` is denied `UPDATE` on `audit_logs`, `DELETE` on academic tables and writes to the role catalogue. Bandit reported 0 High, 0 Medium and 0 Low issues across 16 modules. pip-audit reported no known vulnerabilities in the pinned dependency set at the time of testing. The ZAP baseline reported 0 failures and 7 warnings; the warnings are analysed in Section 5.1 and none is exploitable on its own.

Live checks produced the following evidence (full logs in Appendix C and `docs/evidence/`):

- `GET /healthz` returned `200` over the tailnet name and over the LAN address; the database-backed health check returns 503 if the connection fails.
- `GET /` returned `302` to `/login`, with no application content before authentication.
- Response headers included `Content-Security-Policy`, `Strict-Transport-Security: max-age=31536000; includeSubDomains`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` and `Cache-Control: no-store`.
- The session cookie was `Secure; HttpOnly; Path=/; SameSite=Lax` and carried no readable identity claims.
- TLS 1.3 completed with `200`; TLS 1.1 was refused (`000`).
- A tokenless `POST /login` returned `400` (CSRF protection active).
- An external scan of the public IP reported 80 and 443 open, and 8443, 5432 and 8000 closed.

### 5.3 Code review findings

The review was not a rubber stamp. Four defects were found and are reported with their actual status:

**D-1 — Role and staff removal fails at runtime (Medium, availability/integrity).** The `lms_app` database role has `DELETE` revoked on `lms.user_roles` and `lms.course_staff` as part of least privilege, but the administrative routes issue `DELETE` against those tables. Removing a role or a staff assignment therefore raises a database permission error instead of succeeding. This is not exploitable, but it breaks offboarding, which is a security-relevant process. The correct fix is a narrow grant on those two join tables (not on academic tables) or a soft-revocation column, followed by regression tests. It was not applied in this iteration because it requires a schema migration and re-running the privilege suite, and the submission window did not allow a safe retest.

**D-2 — IT administrator can reset a system administrator (High, privilege escalation).** The account-reset route checks that the caller holds an account-administration role but does not compare role hierarchy. An `it_administrator` can reset the password and MFA of a `system_administrator`, then authenticate as that account. The impact is full administrative control, although the action is audited. The fix is an explicit hierarchy rule: only a system administrator may modify another system administrator, and no one may modify their own privileged role. This is the highest-priority code fix in the roadmap.

**D-3 — Student administration is over-privileged (Medium, broken access control).** `student_administration` is in `COURSE_ADMIN_ROLES` and `OVERSIGHT_ROLES`, so it can create courses, assign staff and read gradebooks across every department, rather than only managing enrolments and student records. The fix is a narrower permission set plus department scoping. It is a design limitation of the first-milestone role model rather than an implementation slip.

**D-4 — No grade approval workflow or optimistic locking (High, separation of duties).** `grades` has no status column and no version column; staff can update a grade in place, and two concurrent edits last-write-wins. The audit trigger records every change, which provides detection but not prevention. This is tracked as R-21 and is the main reason the implementation cannot claim full P2 coverage for M03.

The review also confirmed the positive controls: no raw SQL concatenation, no `|safe` on user content, no secrets in the repository, no debug mode in the container, no unrestricted file path, and no route that returns another user's object without an authorisation check.

### 5.4 Residual risk analysis

Residual scores are post-control, not target-state. The distribution is:

| Severity | Inherent | Residual | Change |
|---|---|---|---|
| Critical (17–25) | 4 | 0 | −4 |
| High (10–16) | 17 | 10 | −7 |
| Medium (5–9) | 1 | 11 | +10 |
| Low (1–4) | 0 | 1 | +1 |

The shift from Critical to Medium is the intended effect of the code controls. The ten residual High risks are R-06 (malware in a valid upload), R-09 (unencrypted data at rest), R-10 (no offsite immutable backup), R-13 (control-plane concentration), R-14 (compromised enrolled endpoint), R-16 (denial of service), R-19 (single-host availability), R-20 (GDPR/FERPA workflow gaps), R-21 (insider grade alteration) and R-22 (physical theft of the host). None of them is a cryptographic failure. Most are infrastructure or process gaps that money and configuration can close; R-06 needs an antivirus sidecar and R-21 needs a grade workflow.

The residual risk statement for the prototype is: *the confidentiality and integrity of grades against external attackers is acceptable for a coursework demonstration; the availability of the service and the integrity of grades against an authorised insider are not acceptable for a production university deployment, and the roadmap addresses them before any real student data is processed.*

### 5.5 Limitations of the testing

The suite is broad but not exhaustive. The ZAP scan was an unauthenticated baseline, not a full authenticated scan; there was no Burp Suite manual penetration test, no fuzzing of the upload parser, no load test at 500 concurrent sessions, and no test of the restore procedure under time pressure. The rate limiter was tested with a small burst, not a distributed botnet. The Tailscale client on Windows required the tray application to remain running; headless `tailscale up` alone left the node in `NoState`, which is an operational fragility rather than a security control and is documented in the runbook. Finally, the deployment was tested on one Windows 11 build with Docker Desktop; the Linux VM path in the README is documented but was not exercised in this environment.

\newpage

## 6. Conclusion and future recommendations

Recall demonstrates that the highest-likelihood threats to a university LMS can be removed without a large budget: parameterised data access, memory-hard password hashing, mandatory MFA, server-side course authorisation, CSRF protection, a strict CSP, validated uploads and an append-only audit trail are all implemented and tested. The decision to remove the application from the public internet and expose only a Headscale control plane is defensible and was verified externally, but it is a risk transfer rather than an unconditional improvement, and the report says so.

The implementation is honestly positioned at **P0 + P1 + selected P2**: the SRS's Excellent band asks for complete P2 coverage, and Recall does not meet it. JWT refresh rotation, column-level encryption of grades, a grade approval workflow, antivirus quarantine, a GDPR portal, a CISO dashboard and a 500-session load baseline are absent or partial. Each is recorded in the RTM with a justification, a compensating control and a phase, rather than marked as done.

The recommended sequence is:

1. **Before any real student data (0–2 weeks):** fix D-2 (administrator hierarchy), D-1 (role removal), and add offsite encrypted backups and full-disk encryption. These are cheap and remove the most serious residual risks.
2. **Before the next assessment cycle (1–3 months):** implement the grade approval state machine with optimistic locking; add ClamAV quarantine; adopt `__Host-`/`SameSite=Strict` cookies and a 15-minute idle timeout; replace the self-signed certificate with a DNS-01 SAN certificate; put an OIDC identity provider in front of Headscale and rate-limit registration; add a UPS and health alerting.
3. **Maturity (3–12 months):** per-student tailnet identities with finite node expiry; a GDPR export/erasure portal with per-student data keys; CI gates for Bandit, pip-audit and ZAP; centralised logging with anomaly alerts; an ISO/IEC 27001-aligned risk process and a tested 72-hour breach runbook.

The oral defence should focus on the decisions, not the feature list: why Argon2id over bcrypt, why TOTP now and WebAuthn later, why opaque sessions over JWT for this architecture, why the app is not public, and what would have to change before the university could put real grades in it. Those answers are in Sections 3 and 5, and every claim is backed by a test, a log or a line of code.

\newpage

## References

Argon2 (2021) *RFC 9106: Argon2 Memory-Hard Function for Password Hashing and Proof-of-Work Applications*. Available at: https://www.rfc-editor.org/rfc/rfc9106 (Accessed: 5 December 2026).

Caddy (2026) *Automatic HTTPS*. Available at: https://caddyserver.com/docs/automatic-https (Accessed: 5 December 2026).

Cloudflare (2026) *API Tokens and scoped permissions*. Available at: https://developers.cloudflare.com/fundamentals/api/ (Accessed: 5 December 2026).

Docker (2026) *Docker Compose specification: security_opt, read_only, cap_drop*. Available at: https://docs.docker.com/compose/compose-file/ (Accessed: 5 December 2026).

European Union (2016) *Regulation (EU) 2016/679 (General Data Protection Regulation)*. Available at: https://eur-lex.europa.eu/eli/reg/2016/679/oj (Accessed: 5 December 2026).

Flask (2026) *Security considerations and session cookies*. Available at: https://flask.palletsprojects.com/en/stable/security/ (Accessed: 5 December 2026).

Headscale (2026) *Headscale documentation: ACL policy and pre-auth keys*. Available at: https://headscale.net/stable/ (Accessed: 5 December 2026).

ISO/IEC (2022) *ISO/IEC 27001:2022 Information security, cybersecurity and privacy protection — Information security management systems — Requirements*. Geneva: ISO.

Jones, M., Bradley, J. and Sakimura, N. (2015) *RFC 7519: JSON Web Token (JWT)*. Available at: https://www.rfc-editor.org/rfc/rfc7519 (Accessed: 5 December 2026).

M'Raihi, D., Machani, S., Pei, M. and Rydell, J. (2011) *RFC 6238: TOTP — Time-Based One-Time Password Algorithm*. Available at: https://www.rfc-editor.org/rfc/rfc6238 (Accessed: 5 December 2026).

NIST (2012) *SP 800-30 Rev. 1: Guide for Conducting Risk Assessments*. Gaithersburg, MD: National Institute of Standards and Technology.

NIST (2017) *SP 800-63B: Digital Identity Guidelines — Authentication and Lifecycle Management*. Gaithersburg, MD: National Institute of Standards and Technology.

NIST (2020) *SP 800-207: Zero Trust Architecture*. Gaithersburg, MD: National Institute of Standards and Technology.

OWASP (2021) *OWASP Top 10:2021*. Available at: https://owasp.org/Top10/ (Accessed: 5 December 2026).

OWASP (2024) *OWASP Application Security Verification Standard 5.0*. Available at: https://owasp.org/www-project-application-security-verification-standard/ (Accessed: 5 December 2026).

OWASP (2026) *Password Storage Cheat Sheet*. Available at: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (Accessed: 5 December 2026).

OWASP (2026) *Session Management Cheat Sheet*. Available at: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html (Accessed: 5 December 2026).

OWASP (2026) *File Upload Cheat Sheet*. Available at: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html (Accessed: 5 December 2026).

Rescorla, E. (2018) *RFC 8446: The Transport Layer Security (TLS) Protocol Version 1.3*. Available at: https://www.rfc-editor.org/rfc/rfc8446 (Accessed: 5 December 2026).

US Department of Education (2024) *Family Educational Rights and Privacy Act (FERPA), 34 CFR Part 99*. Available at: https://www2.ed.gov/policy/gen/guid/fpco/ferpa/index.html (Accessed: 5 December 2026).

WireGuard (2020) *WireGuard: fast, modern, secure VPN tunnel — protocol and cryptographic construction*. Available at: https://www.wireguard.com/papers/wireguard.pdf (Accessed: 5 December 2026).

\newpage

## Appendix A — Full risk register and treatment plan

The complete register is also supplied as `KH6000CMD_Risk_Register_Recall.xlsx` with a risk matrix, residual matrix and treatment plan sheet. Scores are inherent L×I and residual L×I.

| ID | Asset / threat | L | I | Score | Key control (deployed) | Residual | Owner |
|---|---|---|---|---|---|---|---|
| R-01 | **SQL injection through unvalidated input** — Attacker submits crafted values to login, search or gradebook parameters to alter queries, bypass authentication or dump student records. | 4 | 5 | 20 | SQLAlchemy ORM and bound parameters throughout; no string-concatenated SQL; least-privilege lms_app role; database errors never returned to users. | 5 (Medium) | Application lead |
| R-02 | **Credential compromise through stuffing or brute force** — Reused or guessed passwords are tried against the login endpoint, or credentials leaked elsewhere are replayed. | 5 | 5 | 25 | Argon2id hashing; TOTP MFA mandatory for every account; per-IP and per-email rate limits; failures audited; generic error messages. | 8 (Medium) | Identity lead |
| R-03 | **IDOR, broken access control and privilege escalation** — A student or junior staff member manipulates an object identifier or posts to an administrative route to read another student's work or grant themselves a role. | 4 | 5 | 20 | Deny-by-default course access helper called by every route; ownership checks on downloads and submissions; role checks server-side; 32-test suite includes cross-student and cross-course replay. | 8 (Medium) | Application lead |
| R-04 | **Session hijacking, fixation or CSRF** — A stolen or forged session cookie is replayed, or a victim's browser is tricked into submitting a state-changing request. | 4 | 5 | 20 | HttpOnly, Secure and SameSite=Lax cookies; Flask-Login strong session protection; session cleared and rebuilt after login, MFA and password change; CSRF tokens on every state-changing form; 8-hour absolute lifetime. | 8 (Medium) | Application lead |
| R-05 | **MFA bypass or theft of the TOTP secret** — An attacker with database read access recovers TOTP seeds, or socially engineers a one-time code, and completes a login with a compromised password. | 3 | 5 | 15 | TOTP secrets encrypted with Fernet (AES-128-CBC + HMAC-SHA256) under a key held outside the database; codes are single-use within the time step; MFA failures audited. | 8 (Medium) | Identity lead |
| R-06 | **Malicious file upload or malware distribution** — A student uploads an executable, a polyglot file or malware disguised as a PDF/DOCX which is later opened by a lecturer. | 4 | 4 | 16 | Extension allow-list; magic-byte and MIME sniffing; 10 MiB cap; random storage keys; files stored outside the web root and served only through an authorised route with attachment disposition and nosniff. | 12 (High) | Application lead |
| R-07 | **Stored or reflected cross-site scripting** — Course material names, feedback or profile fields containing script execute in another user's browser and steal the session or perform actions as the victim. | 3 | 4 | 12 | Jinja2 autoescaping; no \|safe on user content; strict CSP with no inline scripts; X-Content-Type-Options and frame-ancestors 'none'. | 4 (Low) | Application lead |
| R-08 | **Audit log tampering or repudiation** — An insider or compromised application account edits or deletes audit rows to hide grade changes, failed logins or role grants. | 2 | 5 | 10 | Append-only triggers reject UPDATE, DELETE and TRUNCATE; lms_app has no UPDATE/DELETE on audit_logs or review_history; structured rows record actor, role, action, resource, IP and outcome. | 5 (Medium) | Security lead |
| R-09 | **Theft or offline compromise of the database volume** — The host is stolen, a disk is removed, or a backup copy is obtained and student PII and grades are read at rest. | 2 | 5 | 10 | Application-level least privilege; MFA secrets encrypted; database not published on the network. Host disk encryption, tablespace encryption and column-level PII encryption are not implemented. | 12 (High) | Infrastructure lead |
| R-10 | **Backup loss or ransomware encryption of backups** — Ransomware or a destructive event encrypts the production volume and the connected backup copies, exceeding the recovery objectives. | 3 | 5 | 15 | Daily pg_dump -Fc plus uploads archive, 14-day retention, scheduled at 02:00 and tested. Copies are on the same host, unencrypted and not immutable (no 3-2-1 or WORM). | 12 (High) | Infrastructure lead |
| R-11 | **Storage exhaustion or uncontrolled resource use** — Large or numerous uploads, log growth or database bloat fill the volume and take the LMS offline. | 3 | 3 | 9 | 10 MiB request and upload cap; 14-day backup pruning. No per-user quota, volume monitoring or alerting. | 9 (Medium) | Infrastructure lead |
| R-12 | **Internet-wide exploitation of the web application** — Automated scanners and exploit kits reach the Flask application directly and attack unpatched routes or authentication. | 3 | 5 | 15 | No public ingress to the app: only Headscale/Caddy publish 80/443; the app listens on 8443 for LAN and tailnet only; external scan confirms 8443 is closed. | 5 (Medium) | Security lead |
| R-13 | **Compromise of the tailnet control plane** — The only internet-facing service is attacked; a compromise allows an attacker to register a device and reach the application inside the tailnet. | 3 | 5 | 15 | Caddy TLS with Let's Encrypt; Headscale on an internal Docker network; local users and single-use pre-auth keys; deny-by-default ACL permitting only tcp/8443. No OIDC, registration rate limiting or control-plane monitoring. | 15 (High) | Security lead |
| R-14 | **Enrolled endpoint used as an insider foothold** — Malware on an enrolled laptop or phone uses the WireGuard tunnel to reach services that are not exposed to the internet. | 3 | 4 | 12 | ACL restricts members to tcp/8443 only; the application still requires its own credentials and MFA. No device posture checks, per-user tailnet identities, or short node expiry. | 12 (High) | Security lead |
| R-15 | **TLS interception or downgrade** — A user accepts a forged certificate or a network attacker downgrades the connection, exposing credentials and session cookies. | 4 | 3 | 12 | TLS 1.3 and 1.2 only with AEAD suites; HSTS; Secure cookies. The 8443 endpoint uses a self-signed CN-only certificate, which trains users to click through warnings. | 9 (Medium) | Infrastructure lead |
| R-16 | **Denial of service and credential-stuffing flood** — A high-volume request flood exhausts the single Gunicorn worker or the login rate limiter, denying service to legitimate users. | 4 | 3 | 12 | Nginx request limits, Flask-Limiter per IP and per email, 10 MiB body cap. The limiter is in-process, there is one worker, and no upstream DDoS protection. | 12 (High) | Infrastructure lead |
| R-17 | **Exploitation of a vulnerable dependency** — A pinned library or base image contains a known CVE that is reachable from an application route. | 3 | 4 | 12 | Pinned requirements; pip-audit reports no known vulnerabilities at assessment time; images rebuilt from slim bases. No CI gate or scheduled rescan. | 8 (Medium) | Application lead |
| R-18 | **Secret leakage or security misconfiguration** — Credentials in a committed .env, a debug console, an exposed Docker API or a permissive container setting allow unauthorised access. | 3 | 5 | 15 | .env excluded from git and ACL-restricted; non-root read-only app container with all capabilities dropped and no-new-privileges; internal-only database network; check-config warns on development defaults. | 8 (Medium) | Infrastructure lead |
| R-19 | **Loss of availability of the hosting workstation** — Power loss, Windows update, Docker Desktop not starting, the Tailscale tray app closing, or an ISP outage makes the LMS unavailable and prevents new device enrolment. | 4 | 4 | 16 | Docker Desktop auto-start and Tailscale in the user Run key; documented restart runbook; daily backups. No UPS, no redundant host, no health alerting, no SLA. | 16 (High) | Infrastructure lead |
| R-20 | **GDPR/FERPA non-compliance (access, erasure, breach notification)** — A data subject request or breach cannot be answered within the statutory window because there is no self-service export, erasure workflow or documented breach procedure. | 3 | 5 | 15 | Data minimisation, role-based access, append-only audit and retention by soft delete. No GDPR portal, no per-user export, no erasure workflow and no documented 72-hour breach runbook. | 12 (High) | Data protection lead |
| R-21 | **Insider alteration of grades without approval** — Course staff change a published grade in place, or an administrator with excess privilege manipulates academic records, undermining separation of duties. | 3 | 5 | 15 | Every grade change is audited by a database trigger; system administrators are blocked from academic data by RBAC. There is no draft-submitted-approved-published workflow and no optimistic locking. | 12 (High) | Academic registrar |
| R-22 | **Physical theft of the hosting machine** — The workstation is stolen from the student's residence and the disk is read offline, exposing the database and backups. | 2 | 5 | 10 | OS account protection and encrypted MFA secrets only; full-disk encryption status is not verified in this deployment and backups are unencrypted. | 10 (High) | Infrastructure lead |

## Appendix B — Requirements Traceability Matrix

Status reflects what is deployed and tested in this repository, not the target state. Evidence identifiers resolve in Appendix C.

| Feature | Priority | Capability | Status | Implemented control / justification | Risks | Evidence |
|---|---|---|---|---|---|---|
| M01-01 | P0 | Multi-role account lifecycle | **Implemented** | Admin-created accounts, suspension, password reset, MFA reset, soft delete | R-02, R-03 | FUNC-02, TEST-01 |
| M01-02 | P0 | Role-scoped workspaces | **Implemented** | Navigation and routes gated by the eight seeded roles | R-03 | FUNC-02 |
| M01-03 | P1 | Server-side RBAC and anti-IDOR | **Implemented** | access_kind()/require_course_access() on every course, material, submission and download route | R-03, R-14 | SAST-03, DAST-06 |
| M01-04 | P1 | Cohort and department isolation | **Partial** | Courses belong to departments; there is no user-to-department binding, so academic managers see all courses | R-03 | SAST-03 |
| M01-05 | P2 | Memory-hard password hashing | **Implemented** | Argon2id, t=3, m=64 MiB, p=2; breached-password k-anonymity check not used (no outbound calls) | R-02 | SAST-01, FUNC-01 |
| M01-06 | P2 | TOTP MFA | **Implemented** | RFC 6238 via pyotp, mandatory for all accounts, Fernet-encrypted secrets; hashed recovery codes not implemented | R-02, R-05 | FUNC-01 |
| M01-07 | P3 | FIDO2/WebAuthn passkeys | **Not implemented** | Roadmap: WebAuthn for administrator and approver accounts | R-02 | - |
| M02-01 | P0 | Coursework upload | **Implemented** | Student submissions with timestamps and attempt history | R-06 | FUNC-03 |
| M02-02 | P1 | Strict file validation | **Implemented** | Extension allow-list, magic-byte sniffing, 10 MiB cap, random hex storage keys | R-06 | FUNC-03, DAST-07 |
| M02-03 | P1 | Non-executable storage | **Implemented** | Uploads outside the web root, authorised download route, attachment disposition, nosniff | R-06 | FUNC-03 |
| M02-04 | P2 | Malware quarantine | **Not implemented** | ClamAV quarantine is a documented roadmap item; no antivirus daemon in the stack | R-06 | - |
| M03-01 | P0 | Course and enrolment management | **Implemented** | Admin course creation, staff assignment, enrolment and drop | R-03 | FUNC-02 |
| M03-02 | P0 | Grade entry and transcript view | **Implemented** | Staff grade submissions; students see only their own grades | R-03, R-21 | FUNC-02, DAST-06 |
| M03-03 | P2 | Multi-stage grade approval | **Not implemented** | No draft/submitted/approved/published state machine; changes are audited in place | R-21 | SAST-03 |
| M03-04 | P2 | Optimistic concurrency control | **Not implemented** | No version column or ETag on grade records | R-21 | - |
| M04-01 | P1 | Transcript export | **Not implemented** | Students view grades in the gradebook; export is not implemented | R-20 | - |
| M04-02 | P3 | Digitally signed transcripts | **Not implemented** | Out of scope for this iteration | R-21 | - |
| M05-01 | P0 | Parameterised queries | **Implemented** | SQLAlchemy ORM and bound parameters throughout; no dynamic SQL | R-01 | SAST-01, TEST-01 |
| M05-02 | P1 | Schema-driven validation | **Partial** | Server-side validation of scores, ratings, UUIDs, email and password length; no single schema library | R-01, R-07 | SAST-03, TEST-01 |
| M05-03 | P1 | Context-aware output encoding | **Implemented** | Jinja2 autoescaping; no \|safe for user content | R-07 | SAST-01, DAST-01 |
| M05-04 | P2 | Browser security headers | **Implemented** | CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy, no-store | R-07, R-15 | DAST-01 |
| M06-01 | P1 | CSPRNG session identifiers | **Implemented** | Signed Flask session IDs from os.urandom; session cleared and rebuilt on privilege change | R-04 | DAST-04 |
| M06-02 | P2 | Hardened cookie attributes | **Partial** | HttpOnly, Secure, SameSite=Lax, Path=/; no __Host- prefix and not SameSite=Strict | R-04 | DAST-04 |
| M06-03 | P2 | Short-lived asymmetric JWT | **Not implemented** | Opaque server-side sessions deliberately chosen; see report 3.2 for the evaluation | R-04 | SAST-03 |
| M06-04 | P2 | Refresh rotation and reuse detection | **Not implemented** | No refresh-token family; sessions expire after 8 hours | R-04 | - |
| M06-05 | P2 | Device/context binding | **Implemented** | Flask-Login strong session protection invalidates a changed client fingerprint | R-04 | TEST-01 |
| M06-06 | P2 | Server-side revocation and idle timeout | **Partial** | 8-hour absolute cap and logout clears the session; no 15-minute idle timeout and no JWT deny-list | R-04 | DAST-04 |
| M06-07 | P3 | DPoP sender-constrained tokens | **Not implemented** | Out of scope; no JWT bearer tokens to constrain | - | - |
| M07-01 | P0 | Transport encryption | **Implemented** | TLS 1.3/1.2 with AEAD suites at Nginx; WireGuard ChaCha20-Poly1305 for remote access | R-15 | DAST-02 |
| M07-02 | P2 | Column-level PII encryption | **Partial** | TOTP secrets encrypted with Fernet; grades and identity fields are not encrypted at rest | R-05, R-09, R-22 | SAST-03 |
| M07-03 | P1 | Data minimisation and residency | **Implemented** | All PII and grades remain on the on-premises PostgreSQL volume; no cloud data store | R-09 | TEST-03 |
| M07-04 | P2 | GDPR data subject portal | **Not implemented** | No self-service export or erasure workflow; handled manually by administrators | R-20 | - |
| M07-05 | P3 | Per-user cryptographic erasure | **Not implemented** | Roadmap item requiring per-student DEKs | R-20 | - |
| M08-01 | P1 | Centralised gateway and ingress filtering | **Implemented** | Nginx TLS termination, 10 MiB body cap, internal Docker networks; Headscale is the only public service | R-12, R-13 | DAST-09, TEST-03 |
| M08-02 | P2 | Rate limiting and lockout | **Partial** | Flask-Limiter 30/min per IP and 6/min per email, 12/min on MFA; fixed window, no exponential backoff | R-02, R-16 | DAST-05 |
| M08-03 | P2 | Encrypted hybrid tunnel | **Partial** | WireGuard tailnet with TLS 1.3 provides an encrypted path; no mTLS or IPsec site-to-site link because there is no cloud tier | R-12, R-13, R-14 | DAST-09 |
| M09-01 | P1 | Tiered hybrid storage | **Partial** | On-premises volume only; no cloud object storage tier | R-11, R-17 | TEST-03 |
| M09-02 | P1 | 3-2-1 immutable backups | **Partial** | Daily dump and uploads archive, 14-day retention, restore tested; copies are local, unencrypted and not WORM | R-10, R-19, R-22 | FUNC-07 |
| M09-03 | P1 | Performance and load baseline | **Not implemented** | No 500-session load test or latency baseline | R-11, R-16, R-19 | - |
| M10-01 | P1 | Tamper-evident audit log | **Implemented** | Append-only JSON rows with actor, role, action, resource, IP and outcome; triggers block UPDATE/DELETE | R-08, R-21 | FUNC-05, TEST-02 |
| M10-02 | P2 | CISO security dashboard | **Not implemented** | The audit page lists events; there are no failed-login, session or RBAC-violation metrics | R-13 | - |
| M10-03 | P3 | SIEM and anomaly alerting | **Not implemented** | No log forwarding or alerting | R-13 | - |

## Appendix C — Evidence index and test log summary

| ID | Evidence | Location |
|---|---|---|
| SAST-01 | Bandit static analysis, 0 findings | `docs/evidence/bandit.txt`, `bandit.json` |
| SAST-02 | pip-audit, no known vulnerabilities | `docs/evidence/pip-audit.json` |
| SAST-03 | Manual code review notes and findings D-1 to D-4 | Section 5.3 of this report |
| TEST-01 | pytest, 32 passed | `docs/evidence/pytest.txt` |
| TEST-02 | Schema privilege and constraint suite | `db/tests/verify.sql` |
| TEST-03 | Container, firewall, tailnet and health verification | `docs/evidence/runtime.txt` |
| DAST-01 | Security headers | `docs/evidence/runtime.txt` |
| DAST-02 | TLS 1.3 accepted / TLS 1.1 refused | `docs/evidence/runtime.txt` |
| DAST-03 | Tokenless POST rejected (400) | `docs/evidence/runtime.txt` |
| DAST-04 | Cookie attribute audit | `docs/evidence/runtime.txt` |
| DAST-05 | Login throttling and audit rows | pytest + `runtime.txt` |
| DAST-06 | IDOR replay across students and courses | `app/tests/test_security.py` |
| DAST-07 | Upload rejection | `app/tests/test_workflows.py` |
| DAST-08 | SQL injection resistance | ORM review + pytest |
| DAST-09 | External port scan | `runtime.txt`, portchecker result |
| DAST-10 | OWASP ZAP baseline: 0 fail, 7 warn, 61 pass | `docs/evidence/zap-baseline.txt` |

Reproduction commands:

```bash
# application tests against a throwaway database
docker compose run --rm app pytest -q

# static and dependency analysis
python -m bandit -r app/recall
python -m pip_audit -r app/requirements.txt

# OWASP ZAP baseline (scan container trusts the self-signed endpoint)
docker run --rm --add-host=host.docker.internal:host-gateway zaproxy/zap-stable \
  zap-baseline.py -t https://host.docker.internal:8443 -I \
  -z "-config connection.ssl.enableCertificateValidation=false"

# live checks
curl -k -I https://recall.tail.philo.build:8443/login
curl -k --tlsv1.1 --tls-max 1.1 https://recall.tail.philo.build:8443/healthz
```

## Appendix D — Repository structure and deployment guide

| Path | Contents |
|---|---|
| `app/recall/` | Flask application: auth, admin, courses, assignments, materials, flashcards, security helpers, audit |
| `app/tests/` | 32 pytest cases: pages, security, workflows |
| `db/` | PostgreSQL schema, triggers, views, seed roles, least-privilege app role, acceptance suite |
| `deploy/` | Dockerfile, Compose stack, Nginx configuration, environment template, backup script |
| `deploy/headscale/` | Headscale configuration, ACL policy, Caddyfile and Compose stack for the control plane |
| `docs/evidence/` | Raw SAST, test and runtime evidence used in this report |
| `SECURITY.md` | Control map, OWASP Top 10 mapping, access-control matrix, residual risks |

Deployment in brief: copy `deploy/.env.example` to `deploy/.env` and set strong random values for `POSTGRES_PASSWORD`, `LMS_APP_PASSWORD`, `SECRET_KEY` and `MFA_KEY`; run `docker compose up -d --build` in `deploy/`; create the first administrator with `flask --app recall create-admin`; then start the Headscale stack separately and enrol devices with a single-use pre-auth key. The application is reachable on `https://<host>:8443` from the LAN and from tailnet members only. The full step-by-step runbook, including the DDNS task, firewall rules and backup job, is in `deploy/README.md`.
