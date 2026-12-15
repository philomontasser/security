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
