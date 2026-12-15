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

{{RISK_SUMMARY}}

![Figure 5 Inherent risk heat map](figures/fig5_heatmap.png){width=92%}

### 2.4 Analysis of the principal risks

**R-03 — IDOR and privilege escalation (20, Critical).** The application exposes object identifiers for courses, materials, submissions and grades. A missing ownership check would let a student download another student's coursework or read their grade. Likelihood is 4 because the pattern is common and easy to probe; impact is 5 because it breaches confidentiality and integrity of assessment records. The control is a single deny-by-default helper (`require_course_access`) called by every route, plus replay tests that authenticate as two students and one lecturer and assert 403 on foreign objects. Residual 8 (Medium) reflects the possibility of a future route forgetting the helper, which is why the test suite renders every page for every role.

**R-02 — Credential compromise (25, Critical).** Internet-wide password spraying is near-certain against any login form; impact is severe because an account grants access to grades and coursework. Argon2id raises the cost of offline cracking, mandatory TOTP defeats password-only compromise, and per-IP and per-email throttling limits online guessing. Residual 8 (Medium): a phished TOTP code or a reused password plus a real-time relay remains possible, which is why WebAuthn is on the roadmap.

**R-12 — Public exposure of the application (15, High).** A conventional deployment would publish 443 to the internet, exposing Flask, its dependencies and the login endpoint to continuous scanning. The chosen treatment is avoidance: the app is not forwarded at the router and listens only on the LAN and tailnet. External verification from three independent probes shows 8443 closed. Residual 5 (Medium) because the control plane is still public and a misconfigured firewall rule could re-expose the app.

**R-13 — Control-plane compromise (15, High).** Moving the perimeter to Headscale concentrates risk. Headscale is the only internet-facing service; a vulnerability or credential compromise there could register an attacker's device inside the tailnet. TLS, a minimal container, single-use pre-auth keys and a deny-by-default ACL reduce likelihood, but there is no OIDC, registration rate limiting or anomaly alerting. Residual stays 15 (High) and is explicitly accepted for the prototype with a phase-1 remediation.

**R-19 — Loss of the hosting workstation (16, High).** Docker Desktop and the Tailscale tray application start only when the user logs in; a power cut, Windows update or closed tray icon takes the LMS and new device enrolment offline. Likelihood is 4 because these events are routine; impact is 4 because teaching is disrupted but data is recoverable from backup. Residual remains 16 because the prototype has no UPS, redundant host or health alert. This is the clearest example of a risk that cannot be fixed by code and must be stated honestly.

**R-21 — Insider grade alteration (15, High).** Course staff can edit a grade in place; the change is audited, but there is no draft → submitted → approved → published state machine and no optimistic locking. A malicious or careless lecturer can change a published mark without a second approver. Residual 12 (High). The mitigation is procedural (registrar review of the audit trail) until the workflow is implemented, and the report recommends that the registrar treat the audit export as the authoritative change log in the meantime.

\newpage
