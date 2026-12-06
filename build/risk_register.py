"""Build the KH6000CMD risk register workbook from build/data.py."""
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from data import RISKS, STUDENT

OUT = Path(__file__).resolve().parent.parent / "docs" / "KH6000CMD_Risk_Register_Recall.xlsx"

INK = "1F2937"; WHITE = "FFFFFF"; HEAD = "1E3A5F"
BAND = {"Low": "C6EFCE", "Medium": "FFEB9C", "High": "FFCC99", "Critical": "FF9999"}

thin = Side(style="thin", color="D1D5DB")
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)


def severity(score):
    if score >= 17:
        return "Critical"
    if score >= 10:
        return "High"
    if score >= 5:
        return "Medium"
    return "Low"


wb = Workbook()

# ---------------------------------------------------------------- cover
ws = wb.active
ws.title = "Read me"
ws.sheet_view.showGridLines = False
ws.column_dimensions["A"].width = 3
ws.column_dimensions["B"].width = 26
ws.column_dimensions["C"].width = 92

ws["B2"] = "Recall LMS — Risk Register and Treatment Plan"
ws["B2"].font = Font(size=18, bold=True, color=HEAD)
ws.merge_cells("B2:C2")
ws["B3"] = "KH6000CMD — Security (2026/27) | Simpsons University LMS migration case study"
ws["B3"].font = Font(size=11, italic=True, color="4B5563")
ws.merge_cells("B3:C3")

rows = [
    ("Student", f"{STUDENT['name']} ({STUDENT['id']})"),
    ("Cohort", STUDENT["cohort"]),
    ("Submission", STUDENT["date"]),
    ("Repository", STUDENT["repo"]),
    ("Methodology", "NIST SP 800-30 Rev. 1 threat identification combined with STRIDE per element; 5x5 likelihood x impact matrix."),
    ("Scoring", "Likelihood 1-5 (Rare to Almost certain) x Impact 1-5 (Negligible to Severe). Scores 1-4 Low, 5-9 Medium, 10-16 High, 17-25 Critical."),
    ("Columns", "Inherent = before controls. Residual = after the controls currently deployed, not the target state. Risk Target is the acceptance threshold."),
    ("Status", "Implemented = control live and tested; Partial = control live but a known gap remains; Planned = roadmap item."),
    ("Scope", "On-premises data centre, hybrid cloud boundary, web application, identity, operations and regulatory obligations."),
]
r = 5
for k, v in rows:
    ws.cell(r, 2, k).font = Font(bold=True, color=INK)
    c = ws.cell(r, 3, v)
    c.alignment = Alignment(wrap_text=True, vertical="top")
    r += 1

ws["B16"] = "Summary"
ws["B16"].font = Font(size=12, bold=True, color=HEAD)
counts = {}
for risk in RISKS:
    s = severity(risk["l"] * risk["i"])
    counts[s] = counts.get(s, 0) + 1
r = 17
for s in ["Critical", "High", "Medium", "Low"]:
    ws.cell(r, 2, s).fill = PatternFill("solid", fgColor=BAND[s])
    ws.cell(r, 2).font = Font(bold=True)
    ws.cell(r, 3, f"{counts.get(s, 0)} inherent risks")
    r += 1

# ---------------------------------------------------------------- register
ws = wb.create_sheet("Risk Register")
ws.sheet_view.showGridLines = False
headers = [
    ("Reference ID", 11), ("Category", 15), ("Asset / component", 26), ("Risk title", 34),
    ("Risk description", 54), ("Regulatory impact", 26), ("L", 4), ("I", 4), ("Score", 6),
    ("Severity", 9), ("Risk owner", 17), ("Response type", 12),
    ("Control description", 58), ("Control status", 13), ("Residual L", 8), ("Residual I", 8),
    ("Residual score", 9), ("Residual severity", 10), ("Risk target", 9), ("SRS mapping", 14),
    ("Evidence IDs", 22),
]
for c, (h, w) in enumerate(headers, 1):
    cell = ws.cell(1, c, h)
    cell.font = Font(bold=True, color=WHITE)
    cell.fill = PatternFill("solid", fgColor=HEAD)
    cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    cell.border = BORDER
    ws.column_dimensions[get_column_letter(c)].width = w
ws.row_dimensions[1].height = 32
ws.freeze_panes = "D2"

for r, risk in enumerate(RISKS, 2):
    score = risk["l"] * risk["i"]
    rscore = risk["residual_l"] * risk["residual_i"]
    values = [risk["id"], risk["category"], risk["asset"], risk["title"], risk["description"],
              risk["regulatory"], risk["l"], risk["i"], score, severity(score), risk["owner"],
              risk["treatment"], risk["control"], risk["status"], risk["residual_l"],
              risk["residual_i"], rscore, severity(rscore), "<= 9", risk["mapping"], risk["evidence"]]
    for c, v in enumerate(values, 1):
        cell = ws.cell(r, c, v)
        cell.alignment = Alignment(wrap_text=True, vertical="top",
                                   horizontal="center" if c in (7, 8, 9, 10, 15, 16, 17, 18, 19) else "left")
        cell.border = BORDER
    ws.cell(r, 10).fill = PatternFill("solid", fgColor=BAND[severity(score)])
    ws.cell(r, 10).font = Font(bold=True)
    ws.cell(r, 18).fill = PatternFill("solid", fgColor=BAND[severity(rscore)])
    if r % 2 == 0:
        for c in range(1, len(headers) + 1):
            if c not in (10, 18):
                ws.cell(r, c).fill = PatternFill("solid", fgColor="F8FAFC")
    ws.row_dimensions[r].height = 66

ws.auto_filter.ref = f"A1:U{len(RISKS)+1}"

dv = DataValidation(type="list", formula1='"Mitigate,Transfer,Avoid,Accept"', allow_blank=False)
ws.add_data_validation(dv)
dv.add(f"L2:L{len(RISKS)+1}")


# ---------------------------------------------------------------- matrix
def matrix_sheet(title, lkey, ikey, note):
    sh = wb.create_sheet(title)
    sh.sheet_view.showGridLines = False
    sh["B2"] = title
    sh["B2"].font = Font(size=14, bold=True, color=HEAD)
    sh.merge_cells("B2:H2")
    sh["B3"] = note
    sh["B3"].font = Font(italic=True, color="4B5563")

    sh.column_dimensions["B"].width = 18
    for col in range(3, 9):
        sh.column_dimensions[get_column_letter(col)].width = 13

    sh["C4"] = "Impact →"
    sh["C4"].font = Font(bold=True)
    for i in range(1, 6):
        sh.cell(4, 2 + i, i).font = Font(bold=True)
        sh.cell(4, 2 + i).alignment = Alignment(horizontal="center")

    for l in range(5, 0, -1):
        row = 5 + (5 - l)
        sh.cell(row, 2, f"Likelihood {l}").font = Font(bold=True)
        for i in range(1, 6):
            ids = [x["id"] for x in RISKS if x[lkey] == l and x[ikey] == i]
            cell = sh.cell(row, 2 + i, ", ".join(ids) if ids else "")
            cell.fill = PatternFill("solid", fgColor=BAND[severity(l * i)])
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BORDER
            sh.row_dimensions[row].height = 42
    return sh


matrix_sheet("Risk Matrix", "l", "i", "Inherent risk: distribution of R-01 to R-22 before controls.")
matrix_sheet("Residual Matrix", "residual_l", "residual_i", "Residual risk: position after the controls currently deployed. Target is Medium or lower.")

# ---------------------------------------------------------------- treatment plan
ws = wb.create_sheet("Treatment Plan")
ws.sheet_view.showGridLines = False
heads = [("Risk", 10), ("Treatment", 12), ("Control / action", 74), ("Owner", 18),
         ("Phase", 16), ("Cost", 26), ("Residual score", 13), ("Status", 14)]
for c, (h, w) in enumerate(heads, 1):
    cell = ws.cell(1, c, h)
    cell.font = Font(bold=True, color=WHITE)
    cell.fill = PatternFill("solid", fgColor=HEAD)
    cell.border = BORDER
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.column_dimensions[get_column_letter(c)].width = w
ws.freeze_panes = "A2"

phase = {
    "R-01": "Complete", "R-02": "Complete", "R-03": "Complete", "R-04": "Phase 1", "R-05": "Phase 1",
    "R-06": "Phase 1", "R-07": "Complete", "R-08": "Complete", "R-09": "Phase 1", "R-10": "Phase 1",
    "R-11": "Phase 2", "R-12": "Complete", "R-13": "Phase 1", "R-14": "Phase 2", "R-15": "Phase 1",
    "R-16": "Phase 1", "R-17": "Phase 2", "R-18": "Complete", "R-19": "Phase 1", "R-20": "Phase 2",
    "R-21": "Phase 1", "R-22": "Phase 1",
}
cost = {
    "R-09": "Host disk encryption: £0 (BitLocker)", "R-10": "Offsite WORM: ~£6/month",
    "R-13": "OIDC + monitoring: ~£0–15/month", "R-06": "ClamAV container: £0, ~300 MB RAM",
    "R-19": "UPS: ~£90 one-off", "R-20": "Process effort, no licence",
}
for r, risk in enumerate(RISKS, 2):
    vals = [risk["id"], risk["treatment"], risk["control"], risk["owner"], phase.get(risk["id"], "Phase 2"),
            cost.get(risk["id"], "No additional licence"), risk["residual_l"] * risk["residual_i"], risk["status"]]
    for c, v in enumerate(vals, 1):
        cell = ws.cell(r, c, v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.border = BORDER
    ws.row_dimensions[r].height = 54
ws.auto_filter.ref = f"A1:H{len(RISKS)+1}"

wb.save(OUT)
print("wrote", OUT)
