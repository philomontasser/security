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
