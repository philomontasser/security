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

## Before uploading

1. Open the PDF and check the cover, the five figures and Appendix B (RTM).
2. Open the PPTX and read the speaker notes on slides 4, 6 and 9 — those are the
   likely challenge points.
3. Confirm the report cover shows `https://github.com/philomontasser/security`.
4. Do not upload `deploy/.env`, the Cloudflare token or any pre-auth key.
5. Rotate the Cloudflare token and the Headscale pre-auth key after submission;
   both were exposed in the working chat, not in the deliverables.

## Known limitation to state if asked

The OWASP ZAP baseline is recorded as **not completed** (the container image was
unavailable), and the report says so explicitly. The scripted DAST checks,
Bandit, pip-audit, the 32-test suite and the external port scan were completed.
