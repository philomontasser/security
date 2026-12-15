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

{{TEST_TABLE}}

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

{{RISK_FULL}}

## Appendix B — Requirements Traceability Matrix

Status reflects what is deployed and tested in this repository, not the target state. Evidence identifiers resolve in Appendix C.

{{RTM}}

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
