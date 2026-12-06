"""Assemble the report, render DOCX and PDF, and emit the RTM CSV."""
import csv
import subprocess
import sys
from pathlib import Path

from data import RISKS, RTM, TESTS

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BUILD = ROOT / "build"

OUT_DOCX = DOCS / "KH6000CMD_Security_Report_Recall_202300017.docx"
OUT_PDF = DOCS / "KH6000CMD_Security_Report_Recall_202300017.pdf"
OUT_MD = DOCS / "report.md"

REPORT = "\n\n".join((BUILD / f"report_part{i}.md").read_text(encoding="utf-8") for i in (1, 2, 3))


def sev(score):
    return "Critical" if score >= 17 else "High" if score >= 10 else "Medium" if score >= 5 else "Low"


def clean(value, limit=None):
    text = str(value).replace("|", "\\|").replace("\n", " ")
    if limit and len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(clean(c) for c in row) + " |")
    return "\n".join(out)


risk_sorted = sorted(RISKS, key=lambda r: (-(r["l"] * r["i"]), r["id"]))
risk_summary = table(
    ["ID", "Risk", "Asset", "L", "I", "Score", "Severity", "Residual", "Treatment"],
    [[r["id"], r["title"], r["asset"], r["l"], r["i"], r["l"] * r["i"], sev(r["l"] * r["i"]),
      f'{r["residual_l"] * r["residual_i"]} ({sev(r["residual_l"] * r["residual_i"])})', r["treatment"]]
     for r in risk_sorted[:12]],
)

risk_full = table(
    ["ID", "Asset / threat", "L", "I", "Score", "Key control (deployed)", "Residual", "Owner"],
    [[r["id"], f'**{r["title"]}** — {r["description"]}', r["l"], r["i"], r["l"] * r["i"],
      r["control"], f'{r["residual_l"] * r["residual_i"]} ({sev(r["residual_l"] * r["residual_i"])})', r["owner"]]
     for r in RISKS],
)

test_table = table(
    ["ID", "Type", "Target", "Check", "Result", "Remediation / status", "Status"],
    [[t[0], t[1], t[2], t[3], t[4], t[5], t[6]] for t in TESTS],
)

rtm_table = table(
    ["Feature", "Priority", "Capability", "Status", "Implemented control / justification", "Risks", "Evidence"],
    [[f[0], f[1], f[2], f"**{f[3]}**", f[4], f[5], f[6]] for f in RTM],
)

report = (REPORT.replace("{{RISK_SUMMARY}}", risk_summary)
                .replace("{{RISK_FULL}}", risk_full)
                .replace("{{TEST_TABLE}}", test_table)
                .replace("{{RTM}}", rtm_table))
OUT_MD.write_text(report, encoding="utf-8")

with (DOCS / "RTM.csv").open("w", newline="", encoding="utf-8") as handle:
    writer = csv.writer(handle)
    writer.writerow(["Feature ID", "Priority", "Capability", "Status", "Control", "Risks", "Evidence"])
    writer.writerows(RTM)

# ------------------------------------------------------------------ DOCX
cmd = [
    "pandoc", str(OUT_MD), "-f", "markdown+pipe_tables", "-t", "docx",
    "--reference-doc", str(DOCS / "KH6000CMD_Security_Report_Template.docx"),
    "--resource-path", str(DOCS), "-o", str(OUT_DOCX),
]
print("running:", " ".join(cmd))
subprocess.run(cmd, check=True)

# ------------------------------------------------------------------ HTML -> PDF
html = DOCS / "report.html"
cmd = [
    "pandoc", str(OUT_MD), "-f", "markdown+pipe_tables", "-t", "html5", "-s",
    "--metadata", "title=KH6000CMD Security Evaluation Report — Recall LMS",
    "--css", str(DOCS / "report.css"),
    "--resource-path", str(DOCS), "-o", str(html),
]
print("running:", " ".join(cmd))
subprocess.run(cmd, check=True)

edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
profile = Path(r"C:\Users\philo\AppData\Local\Temp\opencode\edge-profile")
profile.mkdir(parents=True, exist_ok=True)
uri = html.resolve().as_uri()
cmd = [
    str(edge), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
    f"--user-data-dir={profile}", f"--print-to-pdf={OUT_PDF}", uri,
]
print("running edge print-to-pdf")
subprocess.run(cmd, check=True, timeout=180)

print("docx:", OUT_DOCX.stat().st_size, "pdf:", OUT_PDF.stat().st_size)
