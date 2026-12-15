"""Assemble and render the discussion briefing as DOCX and PDF."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BUILD = ROOT / "build"

OUT_MD = DOCS / "KH6000CMD_Discussion_Briefing.md"
OUT_DOCX = DOCS / "KH6000CMD_Discussion_Briefing.docx"
OUT_PDF = DOCS / "KH6000CMD_Discussion_Briefing.pdf"
OUT_HTML = DOCS / "briefing.html"

parts = [
    BUILD / f"briefing_part{i}.md" for i in (1, 2, 3, 4)
]
text = "\n\n".join(p.read_text(encoding="utf-8") for p in parts)
OUT_MD.write_text(text, encoding="utf-8")

# DOCX
cmd = [
    "pandoc", str(OUT_MD), "-f", "markdown+pipe_tables", "-t", "docx",
    "--reference-doc", str(DOCS / "KH6000CMD_Security_Report_Template.docx"),
    "--resource-path", str(DOCS), "-o", str(OUT_DOCX),
]
print("running:", " ".join(cmd))
subprocess.run(cmd, check=True)

# HTML then PDF
cmd = [
    "pandoc", str(OUT_MD), "-f", "markdown+pipe_tables", "-t", "html5", "-s",
    "--metadata", "title=Recall LMS Discussion Survival Guide",
    "--css", str(DOCS / "briefing.css"),
    "--resource-path", str(DOCS), "-o", str(OUT_HTML),
]
print("running:", " ".join(cmd))
subprocess.run(cmd, check=True)

edge = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
profile = Path(r"C:\Users\philo\AppData\Local\Temp\opencode\edge-profile-briefing")
profile.mkdir(parents=True, exist_ok=True)
uri = OUT_HTML.resolve().as_uri()
cmd = [
    str(edge), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
    f"--user-data-dir={profile}", f"--print-to-pdf={OUT_PDF}", uri,
]
print("running edge print-to-pdf")
subprocess.run(cmd, check=True, timeout=240)

print("docx:", OUT_DOCX.stat().st_size, "pdf:", OUT_PDF.stat().st_size)
