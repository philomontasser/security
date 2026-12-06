"""Create the Moodle code ZIP from tracked files, excluding report deliverables."""
import fnmatch
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "Recall_KH6000CMD_Code.zip"
EXCLUDE = ["docs/KH6000CMD_*", "docs/report.html", "SUBMIT.md"]

files = subprocess.check_output(["git", "ls-files"], cwd=ROOT, text=True).splitlines()
count = 0
with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as archive:
    for name in files:
        if any(fnmatch.fnmatch(name, pattern) for pattern in EXCLUDE):
            continue
        path = ROOT / name
        if path.is_file():
            archive.write(path, "Recall_KH6000CMD_Code/" + name)
            count += 1
print(f"files: {count}  zip MB: {OUT.stat().st_size / 1024 / 1024:.2f}")
