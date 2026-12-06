"""Generate the five report figures as PNGs."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from data import RISKS

OUT = Path(__file__).resolve().parent.parent / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1f2937"
MUTED = "#6b7280"
BLUE = "#dbeafe"; BLUE_E = "#2563eb"
GREEN = "#dcfce7"; GREEN_E = "#16a34a"
AMBER = "#fef3c7"; AMBER_E = "#d97706"
RED = "#fee2e2"; RED_E = "#dc2626"
SLATE = "#f1f5f9"; SLATE_E = "#64748b"
PURPLE = "#ede9fe"; PURPLE_E = "#7c3aed"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})


def canvas(w=12.5, h=7.4):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 100); ax.set_ylim(0, 100); ax.axis("off")
    return fig, ax


def zone(ax, x, y, w, h, title, fc=SLATE, ec=SLATE_E):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=fc, ec=ec, lw=1.2, ls=(0, (4, 3)), alpha=0.55, zorder=0))
    ax.text(x + 1.2, y + h - 2.4, title, fontsize=9, color=ec, weight="bold", zorder=1)


def box(ax, x, y, w, h, title, sub="", fc=BLUE, ec=BLUE_E, fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.9",
                                fc=fc, ec=ec, lw=1.4, zorder=2))
    ax.text(x + w / 2, y + h / 2 + (1.1 if sub else 0), title, ha="center", va="center",
            fontsize=fs, weight="bold", color=INK, zorder=3)
    if sub:
        ax.text(x + w / 2, y + h / 2 - 2.0, sub, ha="center", va="center",
                fontsize=7.4, color=MUTED, zorder=3)


def arrow(ax, p1, p2, label="", color=SLATE_E, style="-|>", rad=0.0, lw=1.4, ls="-"):
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=12,
                                 color=color, lw=lw, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}", zorder=4))
    if label:
        ax.text((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 1.2, label, ha="center",
                fontsize=7, color=MUTED, zorder=5,
                bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.9))


# ---------------------------------------------------------------- figure 1
def target_network():
    fig, ax = canvas()
    ax.text(50, 97, "Figure 1  Proposed target architecture: segmentation, DMZ and encrypted cloud link",
            ha="center", fontsize=11, weight="bold", color=INK)

    zone(ax, 2, 76, 96, 16, "PUBLIC INTERNET  (untrusted)", fc="#f8fafc", ec=SLATE_E)
    box(ax, 6, 79, 20, 9, "Students / staff", "browser or mobile app", PURPLE, PURPLE_E)
    box(ax, 31, 79, 18, 9, "Remote device", "WireGuard / Tailscale", PURPLE, PURPLE_E)
    box(ax, 72, 79, 22, 9, "Opportunistic attacker", "scanning, phishing, DDoS", RED, RED_E)

    box(ax, 25, 65, 50, 8, "NGFW / perimeter firewall", "default deny; stateful; IDS/IPS; 80/443 only", AMBER, AMBER_E, fs=8.5)
    arrow(ax, (45, 79), (45, 73)); arrow(ax, (83, 79), (60, 73), rad=-0.15, color=RED_E)

    zone(ax, 4, 43, 56, 18, "DMZ  (public services only)", fc="#eff6ff", ec=BLUE_E)
    box(ax, 7, 47, 20, 10, "WAF / Nginx", "TLS 1.3 termination\n10 MiB cap", BLUE, BLUE_E)
    box(ax, 36, 47, 21, 10, "Caddy + Headscale", "control plane :443\nACL deny-by-default", BLUE, BLUE_E)
    arrow(ax, (30, 65), (30, 57)); arrow(ax, (55, 65), (46, 57))

    zone(ax, 4, 24, 56, 15, "APPLICATION VLAN  (no internet route)", fc="#f0fdf4", ec=GREEN_E)
    box(ax, 8, 27, 22, 9, "Gunicorn + Flask", "non-root, read-only FS\nRBAC, CSRF, audit", GREEN, GREEN_E)
    box(ax, 37, 27, 19, 9, "Worker / queue", "scan, thumbnails", GREEN, GREEN_E)
    arrow(ax, (17, 47), (17, 36)); arrow(ax, (36, 52), (46, 36), rad=0.1, label="tailnet :8443")

    zone(ax, 4, 2, 56, 18, "DATA VLAN  (encrypted at rest, no egress)", fc="#fffbeb", ec=AMBER_E)
    box(ax, 8, 5, 22, 8, "PostgreSQL primary", "PII + grades, TDE", AMBER, AMBER_E)
    box(ax, 38, 5, 18, 8, "Replica / PITR", "RPO 15 min", AMBER, AMBER_E)
    arrow(ax, (19, 27), (19, 13)); arrow(ax, (46, 27), (46, 13), ls="--", color=MUTED, label="audit")

    zone(ax, 64, 24, 34, 37, "CLOUD  (non-sensitive tier)", fc="#f5f3ff", ec=PURPLE_E)
    box(ax, 67, 46, 28, 10, "Object storage", "lecture video, public PDFs\nencrypted, private bucket", PURPLE, PURPLE_E)
    box(ax, 67, 28, 28, 10, "Stateless web UI", "optional CDN / DR region", PURPLE, PURPLE_E)
    arrow(ax, (60, 50), (67, 51), label="IPsec / mTLS", color=PURPLE_E)
    arrow(ax, (60, 31), (67, 33), label="anonymised assets", color=PURPLE_E, ls="--")

    zone(ax, 64, 3, 34, 14, "MANAGEMENT  (out-of-band)", fc="#f8fafc", ec=SLATE_E)
    box(ax, 67, 5, 13, 7, "SIEM", "log alerts", SLATE, SLATE_E)
    box(ax, 82, 5, 13, 7, "Backup vault", "WORM, offsite", SLATE, SLATE_E)
    ax.text(65, 17, "daily encrypted backup + logs  →", fontsize=7.2, color=SLATE_E)
    fig.savefig(OUT / "fig1_target_network.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figure 2
def deployment():
    fig, ax = canvas()
    ax.text(50, 97, "Figure 2  Implemented deployment: single Windows host, public control plane, private app",
            ha="center", fontsize=11, weight="bold", color=INK)

    zone(ax, 1, 70, 98, 22, "PUBLIC INTERNET", fc="#f8fafc", ec=SLATE_E)
    box(ax, 4, 74, 22, 10, "Tailnet devices", "students / staff\n100.64.0.0/10", PURPLE, PURPLE_E)
    box(ax, 33, 74, 20, 10, "Cloudflare DNS", "headscale A record\nTTL 60 + DDNS", BLUE, BLUE_E)
    box(ax, 63, 74, 30, 10, "Home router", "forwards 80/443 only\n8443 not forwarded", AMBER, AMBER_E)

    zone(ax, 3, 8, 80, 60, "WINDOWS 11 HOST  (Docker Desktop / WSL2)", fc="#f1f5f9", ec=SLATE_E)
    box(ax, 6, 55, 34, 9, "Caddy  :80/:443", "Let's Encrypt TLS-ALPN-01", BLUE, BLUE_E)
    box(ax, 45, 55, 34, 9, "Nginx  :8443", "self-signed TLS, HSTS, CSP", BLUE, BLUE_E)
    arrow(ax, (78, 74), (70, 64)); arrow(ax, (23, 74), (23, 64), ls="--", color=PURPLE_E, label="WireGuard")

    box(ax, 6, 40, 34, 9, "Headscale  :8080", "users, nodes, pre-auth keys, ACL", GREEN, GREEN_E)
    box(ax, 45, 40, 40, 9, "Gunicorn + Flask", "1 worker, 8 threads, non-root, read-only", GREEN, GREEN_E)
    arrow(ax, (52, 55), (23, 49)); arrow(ax, (85, 55), (65, 49))

    box(ax, 45, 25, 40, 9, "PostgreSQL 16", "lms_app role, internal network only", AMBER, AMBER_E)
    box(ax, 6, 25, 34, 9, "Volumes", "pgdata, uploads, certs", SLATE, SLATE_E)
    arrow(ax, (65, 40), (65, 34)); arrow(ax, (23, 40), (23, 34), ls="--")

    box(ax, 6, 11, 79, 9, "Scheduled tasks: ddns every 5 min  |  backup daily 02:00 (pg_dump + uploads tar, 14 days)",
        "", PURPLE, PURPLE_E, fs=8)

    zone(ax, 85, 8, 13, 60, "OPS", fc="#f8fafc", ec=SLATE_E)
    ax.text(91.5, 55, "Firewall\n80/443 any\n8443 LAN +\n100.64/10", ha="center", va="center", fontsize=7.3, color=INK)
    ax.text(91.5, 38, "Backups\nlocal disk\n(not WORM)", ha="center", va="center", fontsize=7.3, color=INK)
    ax.text(91.5, 21, "TLS cert\nCN-only\nself-signed", ha="center", va="center", fontsize=7.3, color=RED_E)

    ax.text(50, 3, "Only Caddy/Headscale is internet-facing. The application, database and Gunicorn have no public route.",
            ha="center", fontsize=8.4, color=MUTED, style="italic")
    fig.savefig(OUT / "fig2_deployment.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figure 3
def dfd():
    fig, ax = canvas(12.5, 6.4)
    ax.text(50, 96, "Figure 3  Data-flow diagram with trust boundaries", ha="center", fontsize=11, weight="bold", color=INK)

    box(ax, 2, 66, 17, 10, "Student / staff", "external entity", PURPLE, PURPLE_E)
    box(ax, 2, 38, 17, 10, "Administrator", "external entity", PURPLE, PURPLE_E)
    box(ax, 2, 12, 17, 10, "Attacker", "untrusted", RED, RED_E)

    ax.plot([24, 24], [4, 92], color=RED_E, lw=1.3, ls=(0, (5, 4)))
    ax.text(24.8, 89, "Trust boundary 1: internet → DMZ", fontsize=7.4, color=RED_E, rotation=90, va="top")
    ax.plot([48, 48], [4, 92], color=AMBER_E, lw=1.3, ls=(0, (5, 4)))
    ax.text(48.8, 89, "Trust boundary 2: DMZ → application", fontsize=7.4, color=AMBER_E, rotation=90, va="top")
    ax.plot([72, 72], [4, 92], color=GREEN_E, lw=1.3, ls=(0, (5, 4)))
    ax.text(72.8, 89, "Trust boundary 3: application → data", fontsize=7.4, color=GREEN_E, rotation=90, va="top")

    box(ax, 27, 55, 18, 10, "Nginx / WAF", "TLS 1.3, CSRF, size cap", BLUE, BLUE_E)
    box(ax, 27, 25, 18, 10, "Headscale", "device enrolment + ACL", BLUE, BLUE_E)
    box(ax, 51, 55, 18, 12, "Flask routes", "authn, RBAC, validation,\naudit", GREEN, GREEN_E)
    box(ax, 51, 25, 18, 10, "Storage service", "allow-list, magic bytes,\nrandom key", GREEN, GREEN_E)
    box(ax, 76, 55, 18, 10, "PostgreSQL", "PII, grades, audit_logs", AMBER, AMBER_E)
    box(ax, 76, 25, 18, 10, "Uploads volume", "non-executable", AMBER, AMBER_E)

    arrow(ax, (19, 71), (27, 63), label="HTTPS")
    arrow(ax, (19, 43), (27, 33), label="pre-auth key")
    arrow(ax, (19, 17), (27, 58), color=RED_E, ls="--", label="blocked")
    arrow(ax, (45, 60), (51, 60), label="proxy")
    arrow(ax, (60, 55), (60, 35), label="file bytes")
    arrow(ax, (69, 60), (76, 60), label="ORM")
    arrow(ax, (69, 30), (76, 30), label="write")
    ax.text(50, 6, "Every arrow crossing a boundary is authenticated, authorised and audited; database access uses bound parameters only.",
            ha="center", fontsize=8.2, color=MUTED, style="italic")
    fig.savefig(OUT / "fig3_dfd.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figure 4
def bcdr():
    fig, ax = canvas(12.5, 5.6)
    ax.text(50, 96, "Figure 4  Backup and disaster recovery: current and target 3-2-1 design", ha="center",
            fontsize=11, weight="bold", color=INK)

    box(ax, 3, 55, 20, 16, "Production", "PostgreSQL + uploads\nRPO 24 h / RTO 4 h", GREEN, GREEN_E)
    box(ax, 31, 55, 20, 16, "Nightly job 02:00", "pg_dump -Fc\nuploads tar.gz", BLUE, BLUE_E)
    box(ax, 59, 55, 20, 16, "Local backup", "same host, 14 days\n(unencrypted today)", AMBER, AMBER_E)
    box(ax, 85, 55, 12, 16, "Target:\noffsite", "encrypted\nWORM", PURPLE, PURPLE_E, fs=8)

    arrow(ax, (23, 63), (31, 63), label="read")
    arrow(ax, (51, 63), (59, 63), label="write")
    arrow(ax, (79, 63), (85, 63), label="replicate", ls="--", color=PURPLE_E)

    box(ax, 22, 22, 22, 13, "Restore test", "quarterly, timed\nRTO evidence", SLATE, SLATE_E)
    box(ax, 52, 22, 22, 13, "Retention", "14 daily copies\npruned automatically", SLATE, SLATE_E)
    box(ax, 82, 22, 15, 13, "Immutable", "object lock\nor tape", PURPLE, PURPLE_E, fs=8)
    arrow(ax, (69, 55), (33, 35), ls="--", color=SLATE_E)

    ax.text(50, 10, "3 copies  ·  2 media  ·  1 offsite  —  the last two properties are not yet met; see risk R-10 and roadmap phase 1.",
            ha="center", fontsize=8.4, color=RED_E)
    fig.savefig(OUT / "fig4_bcdr.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- figure 5
def heatmap():
    fig, ax = plt.subplots(figsize=(8.6, 5.8))
    colors = {}
    for l in range(1, 6):
        for i in range(1, 6):
            s = l * i
            colors[(l, i)] = ("#fee2e2" if s >= 17 else "#ffedd5" if s >= 10 else "#fef9c3" if s >= 5 else "#dcfce7")
    cell = {}
    for r in RISKS:
        cell.setdefault((r["l"], r["i"]), []).append(r["id"].replace("R-", ""))

    for l in range(1, 6):
        for i in range(1, 6):
            ax.add_patch(Rectangle((i - 0.5, l - 0.5), 1, 1, fc=colors[(l, i)], ec="white", lw=3))
            ids = cell.get((l, i), [])
            ax.text(i, l + 0.14, f"{l*i}", ha="center", va="center", fontsize=8, color="#9ca3af")
            if ids:
                text = ", ".join(ids)
                ax.text(i, l - 0.14, text, ha="center", va="center", fontsize=8.6, weight="bold", color=INK)

    ax.set_xlim(0.5, 5.5); ax.set_ylim(0.5, 5.5)
    ax.set_xticks(range(1, 6)); ax.set_yticks(range(1, 6))
    ax.set_xticklabels(["1 Rare", "2 Unlikely", "3 Possible", "4 Likely", "5 Almost certain"], fontsize=8)
    ax.set_yticklabels(["1 Negligible", "2 Minor", "3 Moderate", "4 Major", "5 Severe"], fontsize=8)
    ax.set_xlabel("Impact", fontsize=9, weight="bold"); ax.set_ylabel("Likelihood", fontsize=9, weight="bold")
    ax.set_title("Figure 5  Inherent risk heat map (R-xx identifiers, score in grey)", fontsize=11, weight="bold", pad=12)
    ax.grid(False)
    handles = [Rectangle((0, 0), 1, 1, fc=c) for c in ["#dcfce7", "#fef9c3", "#ffedd5", "#fee2e2"]]
    ax.legend(handles, ["Low (1-4)", "Medium (5-9)", "High (10-16)", "Critical (17-25)"],
              loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=4, frameon=False, fontsize=8)
    fig.savefig(OUT / "fig5_heatmap.png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    target_network(); deployment(); dfd(); bcdr(); heatmap()
    print("figures written to", OUT)
