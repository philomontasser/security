# Submission manifest — KH6000CMD

Submit these five files on Moodle. The GitHub URL is printed on the report
cover and in the README.

| File | Purpose |
|---|---|
| `docs/KH6000CMD_Security_Report_Recall_202300017.pdf` | Final report (40 pages, includes risk register, RTM and evidence appendices) |
| `docs/KH6000CMD_Security_Report_Recall_202300017.docx` | Editable report copy |
| `docs/KH6000CMD_Risk_Register_Recall.xlsx` | Risk register, risk matrix, residual matrix and treatment plan |
| `docs/KH6000CMD_Presentation_Recall.pptx` | 12-slide defence deck with speaker notes |
| `Recall_KH6000CMD_Code.zip` | Source, schema, deployment and raw evidence |

## Discussion preparation (not for Moodle)

`docs/KH6000CMD_Discussion_Briefing.pdf` is a 48-page study guide: plain-English
architecture, every control, the ten residual risks, model answers to 44 likely
questions, a demo script and a last-minute cheat sheet. The editable DOCX and
Markdown source are alongside it.

## Before uploading

1. Open the PDF and check the cover, the five figures and Appendix B (RTM).
2. Open the PPTX and read the speaker notes on slides 4, 6 and 9 — those are the
   likely challenge points.
3. Confirm the report cover shows `https://github.com/philomontasser/security`.
4. Do not upload `deploy/.env`, the Cloudflare token or any pre-auth key.
5. Rotate the Cloudflare token and the Headscale pre-auth key after submission;
   both were exposed in the working chat, not in the deliverables.

## Known limitation to state if asked

The OWASP ZAP baseline was completed unauthenticated: 0 failures, 7 warnings
and 61 passes. The warnings (Permissions-Policy missing, CSP `unsafe-inline`
for styles, cache-control notices and informational detections) are analysed in
the report and are not exploitable on their own. An authenticated ZAP scan and a
load test remain phase-1 actions. Bandit, pip-audit, the 32-test suite, the
scripted DAST checks and the external port scan were all completed.
