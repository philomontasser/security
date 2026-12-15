"""Build the 12-slide defence deck."""
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
FIGS = ROOT / "docs" / "figures"
OUT = ROOT / "docs" / "KH6000CMD_Presentation_Recall.pptx"

NAVY = RGBColor(0x14, 0x23, 0x3A)
ACCENT = RGBColor(0x25, 0x63, 0xEB)
LIGHT = RGBColor(0xF1, 0xF5, 0xF9)
GREY = RGBColor(0x6B, 0x72, 0x80)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xB9, 0x1C, 0x1C)
GREEN = RGBColor(0x16, 0x65, 0x34)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
W, H = prs.slide_width, prs.slide_height


def rect(slide, x, y, w, h, color):
    shape = slide.shapes.add_shape(1, x, y, w, h)
    shape.fill.solid(); shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    return shape


def text(slide, x, y, w, h, value, size=18, bold=False, color=NAVY, align=PP_ALIGN.LEFT,
         font="Segoe UI", anchor=MSO_ANCHOR.TOP, spacing=1.0):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    lines = value.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = line
        p.font.size = Pt(size); p.font.bold = bold; p.font.color.rgb = color
        p.font.name = font; p.alignment = align; p.line_spacing = spacing
    return box


def bullets(slide, x, y, w, h, items, size=16, color=NAVY, bullet_color=ACCENT):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = 0; tf.margin_right = 0; tf.margin_top = 0; tf.margin_bottom = 0
    first = True
    for item in items:
        if isinstance(item, tuple):
            head, body = item
        else:
            head, body = item, ""
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.space_after = Pt(7)
        run = p.add_run(); run.text = "▪  "
        run.font.size = Pt(size); run.font.color.rgb = bullet_color; run.font.name = "Segoe UI"
        run = p.add_run(); run.text = head
        run.font.size = Pt(size); run.font.bold = True; run.font.color.rgb = color; run.font.name = "Segoe UI"
        if body:
            run = p.add_run(); run.text = "  " + body
            run.font.size = Pt(size - 1.5); run.font.color.rgb = GREY; run.font.name = "Segoe UI"
    return box


page = [0]


def slide(title, kicker=""):
    s = prs.slides.add_slide(BLANK)
    page[0] += 1
    rect(s, 0, 0, W, Inches(0.16), ACCENT)
    rect(s, 0, Inches(0.16), W, Inches(0.02), LIGHT)
    text(s, Inches(0.6), Inches(0.36), Inches(12), Inches(0.3), kicker.upper(), 11, True, ACCENT)
    text(s, Inches(0.6), Inches(0.62), Inches(12.1), Inches(0.7), title, 28, True, NAVY)
    rect(s, Inches(0.6), Inches(1.3), Inches(1.1), Inches(0.05), ACCENT)
    text(s, Inches(0.6), Inches(7.08), Inches(8), Inches(0.25),
         "Recall LMS  |  KH6000CMD Security  |  Philopateer Montasser, 202300017", 9, False, GREY)
    text(s, Inches(12.1), Inches(7.08), Inches(0.7), Inches(0.25), str(page[0]), 9, True, GREY, PP_ALIGN.RIGHT)
    return s


def notes(s, value):
    s.notes_slide.notes_text_frame.text = value


def stat(s, x, y, w, h, big, label, color=ACCENT):
    rect(s, x, y, w, h, LIGHT)
    rect(s, x, y, Inches(0.06), h, color)
    text(s, x + Inches(0.25), y + Inches(0.18), w - Inches(0.35), Inches(0.6), big, 30, True, color)
    text(s, x + Inches(0.25), y + Inches(0.78), w - Inches(0.35), Inches(0.5), label, 12, False, GREY)


# ------------------------------------------------------------------ 1 title
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, W, H, NAVY)
rect(s, 0, Inches(4.62), W, Inches(0.05), ACCENT)
text(s, Inches(0.9), Inches(1.35), Inches(11), Inches(0.4), "KH6000CMD  ·  SECURITY  ·  2026/27", 13, True, RGBColor(0x93, 0xC5, 0xFD))
text(s, Inches(0.9), Inches(1.9), Inches(11.6), Inches(1.3), "Recall LMS", 54, True, WHITE)
text(s, Inches(0.9), Inches(2.85), Inches(11.4), Inches(1.2),
     "A security evaluation and working implementation for the\nSimpsons University LMS migration", 24, False, RGBColor(0xE2, 0xE8, 0xF0), spacing=1.1)
text(s, Inches(0.9), Inches(4.95), Inches(6), Inches(1.2),
     "Philopateer Montasser\nStudent ID 202300017  ·  Sept 2026", 15, False, WHITE)
text(s, Inches(8.0), Inches(4.95), Inches(4.5), Inches(1.2),
     "github.com/philomontasser/security\n06 December 2026", 13, False, RGBColor(0xCB, 0xD5, 0xE1))
notes(s, "Open with the question the marker is asking: is this system safer than the one it replaces, and can you prove it? Two minutes on context, then evidence.")

# ------------------------------------------------------------------ 2 approach
s = slide("The problem, the scope, the method", "01 · Context")
bullets(s, Inches(0.7), Inches(1.65), Inches(6.4), Inches(4.9), [
    ("Simpsons University is migrating", "1 TB on-prem data centre plus non-sensitive cloud workloads, under GDPR and FERPA."),
    ("Role: CISO", "Assess risk, design mitigations, build and test a secure LMS, evaluate what remains."),
    ("Deliverable is the whole loop", "Not a policy document: a deployed application, a risk register, code review and dynamic evidence."),
    ("Constraint that shaped everything", "No university VM, one workstation, a dynamic residential IP and a deadline."),
], 16)
stat(s, Inches(7.5), Inches(1.75), Inches(2.5), Inches(1.45), "22", "risks assessed")
stat(s, Inches(10.25), Inches(1.75), Inches(2.5), Inches(1.45), "16", "tables, 8 roles")
stat(s, Inches(7.5), Inches(3.4), Inches(2.5), Inches(1.45), "32", "automated tests")
stat(s, Inches(10.25), Inches(3.4), Inches(2.5), Inches(1.45), "0", "public app ingress")
text(s, Inches(7.5), Inches(5.2), Inches(5.3), Inches(1.2),
     "Assess  →  treat  →  implement  →  test  →  measure residual risk", 15, True, ACCENT)
notes(s, "Stress the constraint honestly: the prototype is not the university's data centre, and the report separates target architecture from what actually runs.")

# ------------------------------------------------------------------ 3 deployment
s = slide("What is actually running", "02 · Architecture")
s.shapes.add_picture(str(FIGS / "fig2_deployment.png"), Inches(1.0), Inches(1.55), width=Inches(11.3))
text(s, Inches(1.0), Inches(6.55), Inches(11.3), Inches(0.4),
     "Only the Headscale control plane is internet-facing. 8443 is not forwarded; the database has no published port.",
     13, True, RED, PP_ALIGN.CENTER)
notes(s, "Point at the boundary: internet -> Caddy/Headscale -> tailnet -> 8443. Say plainly that the app and DB share a host, which is why R-13 and R-19 stay High.")

# ------------------------------------------------------------------ 4 risk
s = slide("Risk: 22 assessed, no Critical residual", "03 · Risk assessment")
s.shapes.add_picture(str(FIGS / "fig5_heatmap.png"), Inches(0.55), Inches(1.55), height=Inches(5.25))
bullets(s, Inches(6.9), Inches(1.7), Inches(5.9), Inches(4.9), [
    ("NIST SP 800-30 + STRIDE", "per architecture element, 5×5 likelihood × impact."),
    ("Inherent: 4 Critical, 17 High", "credential compromise 25, IDOR 20, public exposure 15."),
    ("Residual: 0 Critical, 10 High", "infrastructure, backups, endpoints, DoS, compliance and insider grades."),
    ("Honest acceptance", "insider grade change (R-21) stays High until the approval workflow exists."),
], 15)
notes(s, "The marker will ask why residual High risks remain. Answer: they are infrastructure and process gaps, not code gaps, and each has an owner, a cost and a phase.")

# ------------------------------------------------------------------ 5 identity
s = slide("Identity: memory-hard hashes, mandatory MFA, server-side RBAC", "04 · Controls")
bullets(s, Inches(0.7), Inches(1.65), Inches(6.2), Inches(4.6), [
    ("Argon2id", "t=3, 64 MiB, p=2; per-hash salt and parameters; no plaintext anywhere."),
    ("TOTP mandatory for every account", "RFC 6238, Fernet-encrypted seeds, forced enrolment before any page."),
    ("No self-registration", "administrators create accounts; offboarding is explicit."),
    ("Throttling", "30/min per IP, 6/min per email, 12/min on MFA."),
], 15)
rect(s, Inches(7.1), Inches(1.65), Inches(5.6), Inches(3.7), RGBColor(0x0F, 0x17, 0x2A))
text(s, Inches(7.35), Inches(1.85), Inches(5.2), Inches(3.3),
     "def access_kind(user, course_id):\n"
     "    if not user.is_authenticated:\n"
     "        return None\n"
     "    if course_staff_role(user.user_id, course_id):\n"
     "        return \"staff\"\n"
     "    if is_enrolled(user.user_id, course_id):\n"
     "        return \"student\"\n"
     "    if roles_of(user) & OVERSIGHT_ROLES:\n"
     "        return \"oversight\"\n"
     "    return None   # deny by default",
     11, False, RGBColor(0xE2, 0xE8, 0xF0), font="Cascadia Mono")
text(s, Inches(7.1), Inches(5.55), Inches(5.6), Inches(0.8),
     "Every course, material, submission and download route calls this helper.", 13, False, GREY)
notes(s, "Be ready to compare Argon2id with bcrypt and to explain why MFA is mandatory for students too, not just staff.")

# ------------------------------------------------------------------ 6 session
s = slide("Session and browser defences", "05 · Controls")
rows = [
    ("HttpOnly", "JavaScript cannot read the session cookie", "Implemented"),
    ("Secure", "HTTPS-only transport", "Implemented"),
    ("SameSite=Lax", "cross-site POST blocked; CSRF token is still mandatory", "Partial"),
    ("__Host- prefix", "blocks subdomain cookie tossing", "Roadmap"),
    ("CSP + HSTS", "no inline script, no framing, one-year HSTS", "Implemented"),
    ("TLS 1.3", "TLS 1.1 refused; AEAD suites only", "Implemented"),
]
shape = s.shapes.add_table(len(rows) + 1, 3, Inches(0.7), Inches(1.65), Inches(7.2), Inches(4.6))
tbl = shape.table
tbl.columns[0].width = Inches(1.7); tbl.columns[1].width = Inches(4.0); tbl.columns[2].width = Inches(1.5)
for c, head in enumerate(["Attribute", "Effect", "Status"]):
    cell = tbl.cell(0, c); cell.text = head
    cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
    for p in cell.text_frame.paragraphs:
        p.font.size = Pt(12); p.font.bold = True; p.font.color.rgb = WHITE
for r, (a, b, c) in enumerate(rows, 1):
    for col, val in enumerate((a, b, c)):
        cell = tbl.cell(r, col); cell.text = val
        cell.fill.solid(); cell.fill.fore_color.rgb = WHITE if r % 2 else LIGHT
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(10.5); p.font.name = "Segoe UI"
            p.font.color.rgb = GREEN if (col == 2 and val == "Implemented") else RED if (col == 2 and val == "Roadmap") else NAVY
            p.font.bold = col == 0
bullets(s, Inches(8.35), Inches(1.75), Inches(4.4), Inches(4.6), [
    ("Rotated on privilege change", "login, MFA, password change."),
    ("CSRF enforced", "tokenless POST /login returns 400."),
    ("8-hour cap", "no 15-minute idle timeout yet."),
    ("No JWT", "deliberate: opaque sessions fit a server-rendered monolith."),
], 13)
notes(s, "This is the slide most likely to be challenged. Do not claim JWT. Explain the trade-off: revocation, XSS exposure, CSRF and complexity, and say what a JWT design would require if an API were added.")

# ------------------------------------------------------------------ 7 data
s = slide("Data protection, uploads and the audit trail", "06 · Controls")
bullets(s, Inches(0.7), Inches(1.65), Inches(6.1), Inches(4.8), [
    ("Uploads", "allow-list, magic bytes, 10 MiB, random keys, outside web root, attachment disposition."),
    ("Least privilege", "lms_app cannot DELETE academic rows, UPDATE audit logs or write roles."),
    ("Append-only audit", "trigger blocks UPDATE/DELETE/TRUNCATE; grade changes emitted by the database."),
    ("Backups", "daily dump + uploads archive, 14 days, restore verified."),
], 15)
stat(s, Inches(7.2), Inches(1.8), Inches(2.55), Inches(1.4), "10 MiB", "upload cap", ACCENT)
stat(s, Inches(10.05), Inches(1.8), Inches(2.55), Inches(1.4), "0", "audit UPDATE grants", GREEN)
stat(s, Inches(7.2), Inches(3.5), Inches(2.55), Inches(1.4), "14 d", "backup retention", ACCENT)
stat(s, Inches(10.05), Inches(3.5), Inches(2.55), Inches(1.4), "0", "offsite copies", RED)
text(s, Inches(7.2), Inches(5.2), Inches(5.4), Inches(1.0),
     "No antivirus quarantine and no column-level encryption for grades — both recorded, not hidden.", 13, False, RED)
notes(s, "Explain why the audit trigger matters more than an application log call: a route cannot forget it, and the app role cannot rewrite it.")

# ------------------------------------------------------------------ 8 remote access
s = slide("Remote access without a public application", "07 · Network")
bullets(s, Inches(0.7), Inches(1.65), Inches(6.0), Inches(4.8), [
    ("Headscale + WireGuard", "self-hosted control plane; devices get 100.64.0.0/10 addresses."),
    ("Deny-by-default ACL", "members may reach tcp/8443 and nothing else."),
    ("Public footprint", "80/443 only; 8443, 5432, 8000 externally closed."),
    ("Trade-off", "control plane becomes the crown jewel; enrolled endpoints become insiders."),
], 15)
rect(s, Inches(7.1), Inches(1.7), Inches(5.6), Inches(3.9), RGBColor(0x0F, 0x17, 0x2A))
text(s, Inches(7.35), Inches(1.95), Inches(5.1), Inches(3.4),
     "{\n  \"acls\": [\n    { \"action\": \"accept\",\n      \"src\": [\"autogroup:member\"],\n      \"dst\": [\"*:8443\"] }\n  ]\n}", 12, False, RGBColor(0xE2, 0xE8, 0xF0), font="Cascadia Mono")
text(s, Inches(7.1), Inches(5.75), Inches(5.6), Inches(0.6),
     "Verified externally: 80 open · 443 open · 8443 closed", 13, True, GREEN)
notes(s, "Do not say 'the VPN makes it secure'. Say it moves risk from the app to the control plane and the endpoint, and that both are in the register.")

# ------------------------------------------------------------------ 9 testing
s = slide("Testing: evidence, not assertion", "08 · Evaluation")
rows = [
    ("pytest", "32 tests, auth, RBAC, CSRF, uploads, grades", "32 passed"),
    ("Schema suite", "privileges, constraints, append-only triggers", "passed"),
    ("Bandit", "static analysis, 16 modules", "0 findings"),
    ("pip-audit", "pinned dependencies", "0 known CVEs"),
    ("Dynamic checks", "headers, TLS, CSRF, throttling, IDOR replay", "passed"),
    ("OWASP ZAP", "unauthenticated baseline, 8 URLs", "0 fail / 7 warn"),
    ("External scan", "80/443/8443/5432/8000 from the internet", "only 80/443 open"),
]
shape = s.shapes.add_table(len(rows) + 1, 3, Inches(0.7), Inches(1.7), Inches(8.2), Inches(4.5))
tbl = shape.table
tbl.columns[0].width = Inches(1.8); tbl.columns[1].width = Inches(4.6); tbl.columns[2].width = Inches(1.8)
for c, head in enumerate(["Tool / method", "Coverage", "Result"]):
    cell = tbl.cell(0, c); cell.text = head
    cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
    for p in cell.text_frame.paragraphs:
        p.font.size = Pt(12); p.font.bold = True; p.font.color.rgb = WHITE
for r, (a, b, c) in enumerate(rows, 1):
    for col, val in enumerate((a, b, c)):
        cell = tbl.cell(r, col); cell.text = val
        cell.fill.solid(); cell.fill.fore_color.rgb = WHITE if r % 2 else LIGHT
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(10.5); p.font.name = "Segoe UI"; p.font.color.rgb = GREEN if col == 2 else NAVY
            p.font.bold = col == 0
text(s, Inches(9.3), Inches(1.8), Inches(3.4), Inches(4.2),
     "ZAP baseline: 0 failures, 7 warnings, 61 passes. Warnings were reviewed — Permissions-Policy and nonce-based styles are fixes, not exploits.",
     12, False, GREY)
notes(s, "This is the credibility slide. If asked what you did not test, list: authenticated ZAP, load test, restore under time pressure, Linux VM path.")

# ------------------------------------------------------------------ 10 review
s = slide("Code review found real defects", "09 · Evaluation")
rows = [
    ("D-2", "IT admin can reset a system admin", "High", "Hierarchy guard"),
    ("D-1", "Role/staff removal fails: DELETE revoked", "Medium", "Narrow grant / soft revoke"),
    ("D-3", "Student administration over-privileged", "Medium", "Narrower permission set"),
    ("D-4", "No grade approval or optimistic locking", "High", "State machine + version"),
]
shape = s.shapes.add_table(len(rows) + 1, 4, Inches(0.7), Inches(1.75), Inches(11.9), Inches(3.4))
tbl = shape.table
widths = [Inches(0.9), Inches(6.0), Inches(1.3), Inches(3.7)]
for i, w in enumerate(widths):
    tbl.columns[i].width = w
for c, head in enumerate(["ID", "Finding", "Severity", "Remediation"]):
    cell = tbl.cell(0, c); cell.text = head
    cell.fill.solid(); cell.fill.fore_color.rgb = NAVY
    for p in cell.text_frame.paragraphs:
        p.font.size = Pt(12); p.font.bold = True; p.font.color.rgb = WHITE
for r, (a, b, c, d) in enumerate(rows, 1):
    for col, val in enumerate((a, b, c, d)):
        cell = tbl.cell(r, col); cell.text = val
        cell.fill.solid(); cell.fill.fore_color.rgb = WHITE if r % 2 else LIGHT
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(11); p.font.name = "Segoe UI"
            p.font.color.rgb = RED if (col == 2 and val == "High") else NAVY
            p.font.bold = col == 0
text(s, Inches(0.7), Inches(5.55), Inches(11.9), Inches(1.0),
     "Reported with status and risk score, not quietly fixed or omitted. D-2 is the first code fix before real student data.",
     13, False, GREY)
notes(s, "If challenged on D-2, walk through the route: role check exists, hierarchy check does not. The audit records it, but detection is not prevention.")

# ------------------------------------------------------------------ 11 roadmap
s = slide("Residual risk and the roadmap", "10 · Recommendations")
cols = [
    ("Now (0–2 weeks)", ["Fix D-2 admin hierarchy", "Fix D-1 role removal", "Offsite encrypted backup", "Full-disk encryption"], RED),
    ("Next (1–3 months)", ["Grade approval + locking", "ClamAV quarantine", "__Host- + idle timeout", "Trusted SAN certificate", "OIDC in front of Headscale"], ACCENT),
    ("Later (3–12 months)", ["Per-student tailnet identities", "GDPR export / erasure", "CI gates: Bandit, audit, ZAP", "SIEM + alerting", "ISO 27001 alignment"], GREY),
]
for i, (head, items, color) in enumerate(cols):
    x = Inches(0.7 + i * 4.15)
    rect(s, x, Inches(1.75), Inches(3.85), Inches(4.55), LIGHT)
    rect(s, x, Inches(1.75), Inches(3.85), Inches(0.09), color)
    text(s, x + Inches(0.25), Inches(1.98), Inches(3.3), Inches(0.4), head, 15, True, color)
    bullets(s, x + Inches(0.25), Inches(2.55), Inches(3.35), Inches(3.5), items, 13)
notes(s, "Sequence is by risk reduction per pound, not by technology fashion. Say the cost: UPS ~£90, offsite ~£6/month, everything else is engineering time.")

# ------------------------------------------------------------------ 12 conclusion
s = slide("What I would defend", "11 · Conclusion")
bullets(s, Inches(0.7), Inches(1.7), Inches(7.4), Inches(4.8), [
    ("P0 + P1 + selected P2", "not Excellent-band P2; the RTM states every gap."),
    ("External attack surface is small", "one hardened control plane; no public app."),
    ("Insider and availability risk remain", "grade approval, backups and single-host uptime."),
    ("Evidence over claims", "32 tests, 0 SAST findings, external port scan, review defects disclosed."),
], 16)
rect(s, Inches(8.5), Inches(1.7), Inches(4.2), Inches(4.0), NAVY)
text(s, Inches(8.8), Inches(2.0), Inches(3.6), Inches(3.4),
     "The one-sentence answer:\n\nRecall is safer than a public LMS against internet attackers, and not yet safe enough for real grades against host loss or a malicious insider — and the report says exactly that.",
     14, False, WHITE, spacing=1.15)
notes(s, "Close on the honest sentence. It is stronger than an overclaim and it gives the examiner something specific to question you on.")

prs.save(OUT)
print("wrote", OUT, OUT.stat().st_size)
