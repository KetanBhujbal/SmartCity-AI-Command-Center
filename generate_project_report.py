"""Generate the VIT course-project report in the sample (TaskFlow Pro) format."""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, RegularPolygon
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "AI_Pothole_Detection_Project_Report.docx"
ASSETS = ROOT / "report_assets"
ASSETS.mkdir(exist_ok=True)

NAVY = RGBColor(0x00, 0x33, 0x66)
BLACK = RGBColor(0x00, 0x00, 0x00)


# ── Flowchart drawing ─────────────────────────────────────────────────────────

BOX = dict(boxstyle="round,pad=0.28,rounding_size=0.08", linewidth=1.15, mutation_aspect=None)


def _box(ax, x, y, w, h, text, fc="#E7EEF7", ec="#1F497D", color="#1A1A1A", size=8.6):
    patch = FancyBboxPatch(
        (x - w / 2, y - h / 2), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.08",
        linewidth=1.15, facecolor=fc, edgecolor=ec, zorder=2,
    )
    ax.add_patch(patch)
    ax.text(x, y, text, ha="center", va="center", fontsize=size, color=color, fontname="DejaVu Sans", zorder=3)


def _diamond(ax, x, y, text, s=0.62, fc="#FFF8E1", ec="#8A5A00"):
    ax.add_patch(RegularPolygon((x, y), 4, radius=s, orientation=0.785, facecolor=fc, edgecolor=ec, linewidth=1.15, zorder=2))
    ax.text(x, y, text, ha="center", va="center", fontsize=7.6, color="#1A1A1A", fontname="DejaVu Sans", zorder=3)


def _arrow(ax, x1, y1, x2, y2, label=None, label_off=(0.12, 0.06), color="#1F497D"):
    ax.add_patch(FancyArrowPatch(
        (x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=12,
        linewidth=1.1, color=color, shrinkA=1, shrinkB=1, zorder=1,
    ))
    if label:
        ax.text(
            (x1 + x2) / 2 + label_off[0], (y1 + y2) / 2 + label_off[1],
            label, fontsize=7.4, color="#C00000", fontname="DejaVu Sans", fontweight="bold", zorder=4,
        )


def _vline(ax, x, y1, y2, label=None):
    _arrow(ax, x, y1, x, y2, label=label, label_off=(0.18, 0.0))


class Stack:
    """Vertical flowchart with guaranteed gaps between shapes."""

    def __init__(self, ax, cx=4.0, box_w=5.4):
        self.ax = ax
        self.cx = cx
        self.box_w = box_w
        self.y = None
        self.last_bottom = None
        self.last_top = None
        self.last_kind = None
        self.side_x = cx + box_w / 2 + 1.55

    def _connect_down(self, target_top, label=None):
        if self.last_bottom is not None:
            _vline(self.ax, self.cx, self.last_bottom - 0.02, target_top + 0.02, label=label)

    def box(self, text, h=0.72, fc="#E7EEF7", ec="#1F497D", color="#1A1A1A", size=8.5, gap=0.38):
        top = (self.last_bottom - gap) if self.last_bottom is not None else 19.4
        cy = top - h / 2
        if self.last_bottom is not None:
            self._connect_down(top)
        _box(self.ax, self.cx, cy, self.box_w, h, text, fc=fc, ec=ec, color=color, size=size)
        self.last_top = top
        self.last_bottom = cy - h / 2
        self.last_kind = "box"
        return cy

    def diamond(self, text, s=0.70, gap=0.42):
        top = self.last_bottom - gap
        cy = top - s
        self._connect_down(cy + s * 0.72)
        _diamond(self.ax, self.cx, cy, text, s=s)
        self.last_top = cy + s * 0.72
        self.last_bottom = cy - s * 0.72
        self.last_kind = "diamond"
        self.last_cy = cy
        return cy

    def branch_right(self, text, h=0.70, w=2.15, fc="#FDECEC", ec="#C00000", label="No", size=7.6):
        cy = self.last_cy
        _arrow(
            self.ax,
            self.cx + 0.70, cy,
            self.side_x - w / 2 - 0.06, cy,
            label=label, label_off=(0.0, 0.14),
        )
        _box(self.ax, self.side_x, cy, w, h, text, fc=fc, ec=ec, size=size)
        return cy


def draw_flowchart_clean():
    """Two readable vertical flowcharts with side decision branches."""
    fig, axes = plt.subplots(1, 2, figsize=(13.6, 16.2), dpi=180)
    fig.patch.set_facecolor("white")

    ax = axes[0]
    ax.set_xlim(0, 10.2)
    ax.set_ylim(0.2, 20.2)
    ax.axis("off")
    ax.set_title("A. Citizen reporting flow", fontsize=13, fontweight="bold", color="#003366", pad=10)

    s = Stack(ax, cx=4.0, box_w=5.5)
    s.box("Start", h=0.58, fc="#1F497D", color="white", size=9.5)
    s.box("Open Android application")
    s.box("Login / Register  →  JWT stored")
    s.box("Citizen home (MainActivity)")
    capture_cy = s.box("Capture photo (Camera or Gallery)")
    s.box("YOLOv8 TFLite inference\n(640 × 640, NMS, draw boxes)", h=0.88)
    s.diamond("Pothole\ndetected?")
    s.branch_right("Retry\ncapture", label="No")
    _arrow(ax, s.side_x, s.last_cy + 0.38, s.side_x, capture_cy, color="#C00000")
    _arrow(ax, s.side_x - 1.05, capture_cy, 4.0 + 2.75, capture_cy, color="#C00000")
    ax.text(s.side_x + 0.22, (s.last_cy + capture_cy) / 2, "loop", fontsize=7, color="#C00000", fontname="DejaVu Sans")

    _vline(ax, s.cx, s.last_bottom - 0.02, s.last_bottom - 0.40, label="Yes")
    s.last_bottom = s.last_bottom - 0.40

    s.box("Request fused GPS location\nSubmit stays disabled until a fix", h=0.88)
    s.diamond("GPS fix\navailable?")
    s.branch_right("Keep waiting\n(block submit)", h=0.78, label="No")
    _vline(ax, s.cx, s.last_bottom - 0.02, s.last_bottom - 0.40, label="Yes")
    s.last_bottom = s.last_bottom - 0.40

    s.box("Duplicate check\npHash | dHash + Haversine distance", h=0.88)
    s.diamond("Possible\nduplicate?")
    warn_cy = s.branch_right("Warn user:\nsubmit anyway\nor cancel", h=0.90, fc="#FFF4D6", ec="#8A5A00", label="Yes")
    _vline(ax, s.cx, s.last_bottom - 0.02, s.last_bottom - 0.40, label="No")
    s.last_bottom = s.last_bottom - 0.40

    post_cy = s.box("POST /api/v1/reports/\nimage, GPS, box, severity, hash", h=0.88, fc="#DCE8F8")
    _arrow(ax, s.side_x, warn_cy - 0.48, s.side_x, post_cy, color="#8A5A00")
    _arrow(ax, s.side_x - 1.05, post_cy, 4.0 + 2.75, post_cy, color="#8A5A00")

    s.box("PostgreSQL stores complaint\nNotify administrators", h=0.88, fc="#DCE8F8")
    s.box("Citizen waits for status updates")

    ax = axes[1]
    ax.set_xlim(0, 10.2)
    ax.set_ylim(0.2, 20.2)
    ax.axis("off")
    ax.set_title("B. Admin review and worker repair", fontsize=13, fontweight="bold", color="#003366", pad=10)

    t = Stack(ax, cx=4.0, box_w=5.5)
    t.box("Admin opens Road Desk (web)", h=0.58, fc="#1F497D", color="white", size=9.2)
    t.box("JWT login  →  dashboard and map")
    t.box("WebSocket presence (online workers)")
    t.box("Open complaint → review photo,\nGPS, severity, duplicate flag", h=0.88)
    t.box("Set status = Verified")
    t.box("Find nearby workers (Haversine)\nAssign selected worker", h=0.88)
    t.box("Notify worker (in-app / FCM)", fc="#DCE8F8")
    t.box("Worker login  →  WorkerActivity")
    start_cy = t.box("Start work  (Assigned → In Progress)")
    t.box("Complete work\noptional after-repair photo + notes", h=0.88)
    t.diamond("Admin\napproves?")
    t.branch_right("Reject\nrework", h=0.78, label="No")
    _arrow(ax, t.side_x, t.last_cy + 0.40, t.side_x, start_cy, color="#C00000")
    _arrow(ax, t.side_x - 1.05, start_cy, 4.0 + 2.75, start_cy, color="#C00000")
    ax.text(t.side_x + 0.28, (t.last_cy + start_cy) / 2, "back to\nIn Progress", fontsize=7, color="#C00000", fontname="DejaVu Sans")

    _vline(ax, t.cx, t.last_bottom - 0.02, t.last_bottom - 0.40, label="Yes")
    t.last_bottom = t.last_bottom - 0.40
    t.box("Status = RESOLVED\nNotify citizen", h=0.88, fc="#E3F4E8", ec="#2E7D32")
    t.box("End", h=0.58, fc="#1F497D", color="white", size=9.5)

    ax.text(
        4.0, 0.55,
        "PENDING → VERIFIED → ASSIGNED → IN_PROGRESS\n→ COMPLETED_BY_WORKER → RESOLVED",
        ha="center", va="center", fontsize=8, color="#1F497D", fontname="DejaVu Sans",
    )

    fig.suptitle("Figure 1   ·   System Flow Chart", fontsize=14, fontweight="bold", color="#003366", y=0.995)
    path = ASSETS / "system_flowchart.png"
    fig.tight_layout(rect=[0, 0.01, 1, 0.98])
    fig.savefig(path, dpi=180, bbox_inches="tight", facecolor="white")
    plt.close()
    return path

    _arrow(ax, 3.0, 3.46, 3.0, 2.95)
    _box(ax, 3.0, 2.55, 4.4, 0.55, "End", fc="#1F497D", color="white", size=9)

    ax.text(
        3.0,
        1.55,
        "Repair pipeline\nPENDING → VERIFIED → ASSIGNED\n→ IN_PROGRESS → COMPLETED_BY_WORKER\n→ RESOLVED",
        ha="center",
        va="center",
        fontsize=8,
        color="#1F497D",
        fontname="DejaVu Sans",
        linespacing=1.35,
    )

    fig.suptitle("Figure 1  ·  System Flow Chart", fontsize=13, fontweight="bold", color="#003366", y=0.995)
    path = ASSETS / "system_flowchart.png"
    fig.tight_layout(rect=[0, 0, 1, 0.98])
    fig.savefig(path, dpi=190, bbox_inches="tight", facecolor="white")
    plt.close()
    return path


# ── Word helpers ──────────────────────────────────────────────────────────────

def set_run_font(run, name="Times New Roman", size=12, bold=False, italic=False, color=BLACK):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color


def add_para(doc, text, size=12, bold=False, italic=False, align="justify", space_after=8, space_before=0, color=BLACK):
    p = doc.add_paragraph()
    p.alignment = {
        "left": WD_ALIGN_PARAGRAPH.LEFT,
        "center": WD_ALIGN_PARAGRAPH.CENTER,
        "right": WD_ALIGN_PARAGRAPH.RIGHT,
        "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    }[align]
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, italic=italic, color=color)
    return p


def add_heading_custom(doc, text, level=1):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(14 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(8)
    size = 16 if level == 1 else 13
    run = p.add_run(text)
    set_run_font(run, size=size, bold=True, color=BLACK)
    return p


def shade_cell(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tcPr.append(shd)


def set_cell_text(cell, text, bold=False, size=10, center=False, color=BLACK, fill=None):
    cell.text = ""
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    if fill:
        shade_cell(cell, fill)


def add_table(doc, headers, rows, header_fill="1F497D"):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], h, bold=True, size=10, center=True, color=RGBColor(0xFF, 0xFF, 0xFF), fill=header_fill)
    for r, row in enumerate(rows, start=1):
        fill = "FFFFFF" if r % 2 else "F2F2F2"
        for c, val in enumerate(row):
            set_cell_text(table.rows[r].cells[c], str(val), size=10, fill=fill)
    doc.add_paragraph()
    return table


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.15
    p.clear()
    run = p.add_run(text)
    set_run_font(run, size=12)
    return p


def add_placeholder(doc, caption):
    add_para(doc, caption, size=12, bold=True, align="center", space_before=8, space_after=4)
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    set_cell_text(
        cell,
        "[Insert screenshot here]",
        size=11,
        center=True,
        color=RGBColor(0x80, 0x80, 0x80),
        fill="F2F2F2",
    )
    for p in cell.paragraphs:
        p.paragraph_format.space_before = Pt(40)
        p.paragraph_format.space_after = Pt(40)
    add_para(doc, "", space_after=4)


def build():
    flow_path = draw_flowchart_clean()

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.54)
    section.right_margin = Cm(2.54)
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")

    # ── Cover (same layout as the sample) ────────────────────────────────────
    add_para(doc, "Bansilal Ramnath Agarwal Charitable Trust's", size=13, bold=True, align="center", space_after=2)
    add_para(doc, "Vishwakarma Institute of Technology, Pune - 411037", size=14, bold=True, align="center", space_after=2)
    add_para(doc, "(An Autonomous Institute of Savitribai Phule Pune University)", size=11, italic=True, align="center", space_after=8)
    add_para(doc, "Department of Information Technology", size=13, bold=True, align="center", space_after=14)
    add_para(doc, "Group No.  [  ]", size=12, bold=True, align="center", space_after=10)
    add_para(
        doc,
        "AI-Based Road Pothole Detection System",
        size=16,
        bold=True,
        align="center",
        space_after=4,
    )
    add_para(doc, "Severity Assessment and Geographical Mapping", size=13, italic=True, align="center", space_after=16)

    add_para(doc, "Group Details", size=13, bold=True, align="left", space_after=2)
    add_para(doc, ":", size=12, align="left", space_after=6)
    add_table(
        doc,
        ["Roll No", "Name", "PRN No."],
        [
            ["[  ]", "[Student Name]", "[PRN]"],
            ["[  ]", "[Student Name]", "[PRN]"],
            ["[  ]", "[Student Name]", "[PRN]"],
            ["[  ]", "[Student Name]", "[PRN]"],
        ],
    )
    add_para(doc, "Course Project Incharge:", size=12, bold=True, align="left", space_after=2)
    add_para(doc, "Prof.  [Faculty Name]", size=12, align="left", space_after=4)

    doc.add_page_break()

    # ── 1. Introduction ──────────────────────────────────────────────────────
    add_heading_custom(doc, "1. Introduction")
    add_para(
        doc,
        "The AI-Based Road Pothole Detection System is a comprehensive full-stack civic reporting "
        "platform developed as a course project using FastAPI on the backend, an Android application "
        "for citizens and field workers, and a React operations dashboard for administrators. The "
        "system is designed to address the critical need for a centralized, AI-assisted platform that "
        "enables citizens to detect and report road potholes with GPS tagging, while municipal staff "
        "verify complaints, assign nearby workers, and track repairs through to resolution, with "
        "intelligent severity grading, duplicate filtering, and geographical mapping.",
    )
    add_para(
        doc,
        "In modern cities, damaged roads are still often reported through phone calls, paper registers, "
        "or generic complaint portals. The absence of a unified platform that combines on-device "
        "detection, mandatory geo-tagging, duplicate control, severity scoring, and field-crew "
        "assignment leads to missed repairs, repeated filings of the same pothole, and inconsistent "
        "priority decisions. This system bridges that gap by providing a production-style workflow "
        "accessible to administrators who manage complaints and workers, to citizens who capture "
        "defects on a phone, and to field workers who carry out and close the repair.",
    )

    add_heading_custom(doc, "1.1 Objectives", 2)
    for t in [
        "Develop a multi-role pothole reporting system with role-based access control supporting Admin, Citizen (User), and Worker roles.",
        "Implement JWT-based authentication with secure registration, login, worker login, and logout workflows.",
        "Run YOLOv8 TensorFlow Lite inference on the Android device so that bounding boxes are drawn before the report is uploaded.",
        "Require a real GPS fix before submission and store latitude, longitude, and optional address with every complaint.",
        "Enable duplicate detection through perceptual hashing (pHash and dHash) combined with Haversine distance.",
        "Grade pothole severity from bounding-box area ratio and compute operational priority with a weighted score, including optional two-view (top and side) assessment.",
        "Design an Android interface for citizens and workers, and a React admin dashboard (Road Desk) with Leaflet maps and Recharts analytics.",
        "Integrate a PostgreSQL backend with normalized tables for users, workers, reports, assignments, detections, notifications, and presence.",
        "Provide a complete repair trail: pending, verified, assigned, in progress, completed by worker, and resolved (with reject/rework).",
    ]:
        add_bullet(doc, t)

    add_heading_custom(doc, "1.2 Scope", 2)
    add_para(doc, "The pothole detection system covers the following functional domains:")
    for t in [
        "Authentication and Authorization: JWT-based login and registration with role-based access control (Admin, User, Worker). Workers are created only by an administrator and log in with a worker ID (for example WRK-001) or email.",
        "On-device Detection: Camera or gallery capture, YOLOv8 TFLite inference, bounding-box overlay, and local Room history of detections.",
        "Geo-tagged Reporting: Submission is blocked until fused GPS is available. Each report stores image, location, confidence, box, area ratio, severity, and priority.",
        "Duplicate Handling: Pre-submit check against existing photos and nearby coordinates. Outcomes are NONE, POSSIBLE, CONFIRMED, or REJECTED. The citizen may cancel or submit anyway; the admin confirms or rejects the match.",
        "Two-view Assessment: Optional top and side photographs produce separate confidences, pixel measurements, visual depth cues, a combined severity, and a 0–100 priority score. Weak evidence is flagged for manual review.",
        "Dashboard: Live statistics including total complaints, severity mix, status counts, and recent reports.",
        "Map View: Leaflet map of complaint markers filtered by severity and status.",
        "Analytics: Recharts visualizations of monthly trends and operational counts.",
        "Worker Management: Create workers, set area and coordinates, list nearby workers by GPS distance, assign and reassign complaints.",
        "Repair Workflow: Worker starts a job, completes it with an optional after-repair photo, and the admin approves (resolved) or rejects (rework).",
        "Notifications: In-app notification history, WebSocket delivery, and optional Firebase Cloud Messaging. Records are stored even when push is not configured.",
        "Presence: Authenticated heartbeats mark citizens and workers online or offline on the admin console.",
        "Admin Panel: Complaint review, duplicate confirmation, user list, worker list, analytics, and profile.",
    ]:
        add_bullet(doc, t)

    add_heading_custom(doc, "1.3 Technology Stack", 2)
    add_table(
        doc,
        ["Component", "Technology", "Purpose"],
        [
            ["Android Application", "Java 17 + Android SDK 34", "Citizen and worker mobile interface"],
            ["On-device Detection", "YOLOv8 TensorFlow Lite 2.14", "Pothole detection and bounding boxes"],
            ["Camera and Location", "CameraX 1.3.4 + Fused Location", "Photo capture and mandatory GPS fix"],
            ["Android Libraries", "Hilt, Room, Retrofit, Material", "Dependency injection, local history, REST client"],
            ["Backend Framework", "Python + FastAPI 0.115", "REST API, uploads, and business logic"],
            ["Security", "JWT (python-jose) + bcrypt", "Authentication and role-based authorization"],
            ["Database ORM", "SQLAlchemy 2.0 + Pydantic 2.9", "Object mapping and request validation"],
            ["Database", "PostgreSQL", "Persistent storage of all application data"],
            ["Duplicate Detection", "Pillow + imagehash", "pHash and dHash similarity of photos"],
            ["Real-Time Communication", "WebSocket (FastAPI)", "Presence and notification push to clients"],
            ["Push Notifications", "Firebase Cloud Messaging v1", "Optional background alerts on Android"],
            ["Admin Frontend", "React 19 + Vite 8", "Road Desk operations console"],
            ["Maps and Charts", "Leaflet 1.9 + Recharts 3.10", "Geographical map and analytics"],
            ["Training Pipeline", "Ultralytics YOLOv8 + PyTorch", "Train, validate, and export weights"],
            ["Runtime (API)", "Uvicorn", "ASGI application execution"],
        ],
    )

    # ── 2. Literature Survey ─────────────────────────────────────────────────
    add_heading_custom(doc, "2. Literature Survey")
    add_para(
        doc,
        "A thorough review of existing pothole detection research and civic reporting practice was "
        "conducted to inform the design and development of this system. Metrics quoted below are the "
        "original authors’ reported figures and are not results of this project.",
    )

    add_heading_custom(doc, "2.1 Existing Systems and Research", 2)

    add_para(doc, "2.1.1 Smart Pothole Detection Using Dilated Convolution (Ahmed, 2021)", bold=True, align="left", space_after=4)
    add_para(
        doc,
        "Ahmed evaluated MVGG16 with Faster R-CNN against YOLOv5 for pothole detection in still images. "
        "YOLOv5-Small was faster, while dilated-convolution variants improved mean precision. The study "
        "is limited to the detector. It does not attach GPS, filter duplicate filings, or close a repair "
        "ticket. The present project uses a YOLO-family detector on the phone and then continues into "
        "reporting and municipal operations.",
    )

    add_para(doc, "2.1.2 Pothole Detection Using Deep Learning (Sai et al., 2023)", bold=True, align="left", space_after=4)
    add_para(
        doc,
        "Sai et al. applied transfer-learned YOLOv8 to road images and discussed real-time detection "
        "across lighting, road type, and pothole size. The work informed the choice of YOLOv8 as the "
        "detector family and the export of TensorFlow Lite weights for on-device inference. The published "
        "paper does not describe a citizen-to-crew workflow.",
    )

    add_para(doc, "2.1.3 Pothole Detection for Autonomous Vehicles (Khan et al., 2024)", bold=True, align="left", space_after=4)
    add_para(
        doc,
        "Khan et al. compared YOLOv8 with YOLOv5 using Roboflow augmentation and reported very high "
        "mAP@0.5 and F1 on their split. The study targets vehicle perception rather than civic reporting, "
        "and the source set is small before augmentation. Those accuracy numbers are not claimed for this "
        "repository. The paper still supports YOLOv8 as a practical real-time detector.",
    )

    add_para(doc, "2.1.4 POT-YOLO: Edge-Based YOLOv8 (Bhavana et al., 2024)", bold=True, align="left", space_after=4)
    add_para(
        doc,
        "POT-YOLO modifies YOLOv8 with MBConv, E-SPPF, and attention modules for edge devices. Reported "
        "accuracy is high on a small test set. The architecture does not include distance checks, severity "
        "scoring, or worker closure. This project keeps a standard Ultralytics YOLOv8 head on the device "
        "and spends engineering effort on the reporting path rather than a custom backbone.",
    )

    add_para(doc, "2.1.5 RDD2022 Road Damage Dataset (Arya et al., 2024)", bold=True, align="left", space_after=4)
    add_para(
        doc,
        "RDD2022 publishes 47,420 images from six countries and a public benchmark. The best all-country "
        "challenge model reached an F1 of 76.9%. The dataset is a benchmark, not a reporting system. It "
        "supports the observation that detection alone does not produce a municipal product: mapping, "
        "duplicates, and repair tracking remain open problems that this project addresses.",
    )

    add_heading_custom(doc, "2.2 Gap Analysis", 2)
    add_table(
        doc,
        ["Existing System", "Limitation", "This Project’s Solution"],
        [
            [
                "Detector-only papers (YOLO / Faster R-CNN)",
                "Stop at bounding boxes; no GPS or ticket",
                "On-device TFLite, then a geo-tagged FastAPI report",
            ],
            [
                "Autonomous-vehicle pothole studies",
                "Vehicle perception, not citizen reporting",
                "Citizen capture, admin review, worker repair",
            ],
            [
                "RDD2022 and similar datasets",
                "Benchmark data without a workflow",
                "Status history from pending through resolved",
            ],
            [
                "Generic 311 / complaint portals",
                "Duplicates and inconsistent severity",
                "pHash + dHash + Haversine; area-based severity",
            ],
            [
                "Office tools separate from field staff",
                "No shared assignment trail",
                "Nearby worker, start/complete, approve/reject",
            ],
        ],
    )

    # ── 3. System Design (sample's section 4, OOP removed) ───────────────────
    add_heading_custom(doc, "3. System Design")
    add_heading_custom(doc, "3.1 Database Schema", 2)
    add_para(
        doc,
        "The application uses a PostgreSQL database with the following normalized table structure:",
    )

    add_para(doc, "Table: users", bold=True, align="left", space_after=4)
    add_table(
        doc,
        ["Column", "Type", "Description"],
        [
            ["id", "UUID (PK)", "Unique user identifier"],
            ["email", "VARCHAR(255) UNIQUE", "Login email"],
            ["password_hash", "VARCHAR(255)", "bcrypt-hashed password"],
            ["full_name", "VARCHAR(255)", "Display name"],
            ["phone", "VARCHAR(20)", "Contact number"],
            ["role", "ENUM", "admin, user, worker"],
            ["is_active", "BOOLEAN", "Account active status"],
            ["presence_status", "ENUM", "online, offline (server-set)"],
            ["last_seen", "TIMESTAMPTZ", "Most recent heartbeat"],
            ["created_at", "TIMESTAMPTZ", "Account creation timestamp"],
        ],
    )

    add_para(doc, "Table: workers", bold=True, align="left", space_after=4)
    add_table(
        doc,
        ["Column", "Type", "Description"],
        [
            ["id", "UUID (PK)", "Unique worker identifier"],
            ["worker_id", "VARCHAR(50) UNIQUE", "Human-readable id (WRK-001)"],
            ["full_name", "VARCHAR(255)", "Display name"],
            ["mobile", "VARCHAR(20)", "Contact number"],
            ["email", "VARCHAR(255) UNIQUE", "Login email"],
            ["password_hash", "VARCHAR(255)", "bcrypt-hashed password"],
            ["area", "VARCHAR(255)", "Operational zone"],
            ["latitude / longitude", "FLOAT", "Registered area coordinates"],
            ["availability_status", "ENUM", "available, busy, offline"],
            ["max_workload", "INT", "Active jobs before busy (default 5)"],
            ["presence_status", "ENUM", "online, offline"],
            ["created_at", "TIMESTAMPTZ", "Account creation timestamp"],
        ],
    )

    add_para(doc, "Table: pothole_reports", bold=True, align="left", space_after=4)
    add_table(
        doc,
        ["Column", "Type", "Description"],
        [
            ["id", "UUID (PK)", "Unique complaint identifier"],
            ["user_id", "UUID (FK → users)", "Reporter (nullable for anonymous)"],
            ["image_url", "VARCHAR(512)", "Stored photo path"],
            ["latitude / longitude", "FLOAT", "GPS of the pothole"],
            ["address", "VARCHAR(512)", "Optional address text"],
            ["confidence", "FLOAT", "Detector confidence (not severity)"],
            ["bbox_x / bbox_y / width / height", "FLOAT", "Normalised bounding box"],
            ["pothole_area_ratio", "FLOAT", "bbox_width × bbox_height"],
            ["severity", "ENUM", "low, medium, high"],
            ["priority", "ENUM", "low, medium, high"],
            ["status", "ENUM", "pending, verified, assigned, in_progress, completed_by_worker, resolved"],
            ["report_type", "ENUM", "single, dual"],
            ["image_hash", "VARCHAR(64)", "pHash | dHash hex string"],
            ["duplicate_status", "ENUM", "NONE, POSSIBLE, CONFIRMED, REJECTED"],
            ["duplicate_of", "UUID (FK self)", "Matched existing report"],
            ["priority_score", "FLOAT", "Optional two-view score 0–100"],
            ["created_at / updated_at", "TIMESTAMPTZ", "Audit timestamps"],
        ],
    )

    add_para(doc, "Table: worker_assignments", bold=True, align="left", space_after=4)
    add_table(
        doc,
        ["Column", "Type", "Description"],
        [
            ["id", "UUID (PK)", "Unique assignment identifier"],
            ["complaint_id", "UUID (FK → pothole_reports)", "Linked complaint"],
            ["worker_id", "UUID (FK → workers)", "Assigned worker"],
            ["assigned_by", "UUID (FK → users)", "Admin who assigned"],
            ["status", "ENUM", "assigned, in_progress, completed_by_worker, resolved, reassigned, rejected"],
            ["is_current", "BOOLEAN", "Only one current row per complaint"],
            ["after_image_url", "VARCHAR(512)", "Optional repair photo"],
            ["completion_notes", "TEXT", "Worker comments"],
            ["rejection_reason", "TEXT", "Admin rework reason"],
            ["assigned_at / started_at / completed_at", "TIMESTAMPTZ", "Lifecycle timestamps"],
        ],
    )

    add_para(
        doc,
        "Additional tables: detection_results (raw YOLO JSON per report), status_history (immutable "
        "status transitions), report_images (top, side, and extra photos), notifications, "
        "presence_sessions, and device_tokens (FCM).",
    )

    add_heading_custom(doc, "3.2 Application Flow", 2)
    add_para(
        doc,
        "1. The Android application loads AuthActivity. If no valid JWT is stored, the login and "
        "registration forms are shown. A citizen submits credentials via POST /api/v1/auth/login "
        "(or /register). A worker uses POST /api/v1/auth/worker-login with worker ID or email.",
    )
    add_para(
        doc,
        "2. The backend authenticates against PostgreSQL, verifies the bcrypt password, and returns a "
        "JWT together with role and profile fields. The token is stored on the device. A presence "
        "session is created. The app routes the user to MainActivity (citizen) or WorkerActivity (worker).",
    )
    add_para(
        doc,
        "3. The citizen captures a road photo with CameraX or picks an image from the gallery. "
        "TFLiteDetector runs YOLOv8 (640×640 input, confidence threshold, non-maximum suppression) "
        "and draws boxes on the result screen. Submit remains disabled until Fused Location returns a GPS fix.",
    )
    add_para(
        doc,
        "4. Before save, the client may call POST /api/v1/reports/check-duplicate. A match is a possible "
        "duplicate when similarity is at least 80%, or distance is at most 80 m with similarity at least "
        "70%, or distance is at most 200 m with similarity at least 85%. The user may cancel or submit anyway.",
    )
    add_para(
        doc,
        "5. POST /api/v1/reports/ stores the image, hash, location, bounding box, area ratio, severity, "
        "and priority. Severity uses area ratio (below 0.05 low, below 0.15 medium, otherwise high). "
        "Priority = 0.5 × severity numeric (1, 2 or 3) + 0.3 × confidence + 0.2 × (area × 100). "
        "Admins are notified of new and high-priority complaints.",
    )
    add_para(
        doc,
        "6. The administrator signs in to Road Desk. The dashboard, Leaflet map, and analytics load over "
        "the REST API. A WebSocket at /ws/presence streams online and offline events. The admin opens a "
        "complaint, sets status to verified, lists nearby workers by Haversine distance, and assigns one.",
    )
    add_para(
        doc,
        "7. The worker receives the assignment, taps Start Work (assigned → in_progress), then Complete "
        "with an optional after-repair photo (completed_by_worker). The admin approves (resolved) or "
        "rejects (returns to in_progress). Status history records every transition. The citizen is notified "
        "at verified, assigned, started, completed, and resolved.",
    )

    add_heading_custom(doc, "3.3 Flow Chart", 2)
    add_para(
        doc,
        "The following flow chart shows the citizen reporting path (left) and the admin–worker repair "
        "path (right).",
    )
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(6)
    run = p.add_run()
    run.add_picture(str(flow_path), width=Inches(6.5))
    add_para(doc, "Figure 1: System flow chart", size=11, italic=True, align="center", space_after=10)

    # ── 4. Sample Screenshots ────────────────────────────────────────────────
    add_heading_custom(doc, "4. Sample Screenshots")
    add_para(
        doc,
        "The following screenshots demonstrate the key functional screens of the Pothole Detection "
        "system. Paste each image under its caption when available.",
    )
    for cap in [
        "Screenshot 1: Login Screen",
        "Screenshot 2: Citizen Detection Screen",
        "Screenshot 3: Detection Result with Bounding Boxes",
        "Screenshot 4: Map View",
        "Screenshot 5: Admin Dashboard",
        "Screenshot 6: Complaints Section",
        "Screenshot 7: Worker Assignment",
        "Screenshot 8: Analytics",
        "Screenshot 9: Worker Dashboard",
        "Screenshot 10: User Management (admin side)",
        "Screenshot 11: DATABASE SCHEMA",
    ]:
        add_placeholder(doc, cap)

    # ── 5. Conclusion ────────────────────────────────────────────────────────
    add_heading_custom(doc, "5. Conclusion")
    add_para(
        doc,
        "The AI-Based Road Pothole Detection System is a full-stack civic reporting platform built using "
        "Java 17 on Android, FastAPI, PostgreSQL, and React, with on-device YOLOv8 TensorFlow Lite detection.",
    )
    add_para(
        doc,
        "It includes secure JWT-based authentication with role-based access, geo-tagged reporting with a "
        "GPS gate, duplicate filtering using perceptual hashes and Haversine distance, rule-based severity "
        "and priority, a Leaflet map, analytics, and a worker assignment pipeline with start, complete, "
        "approve, and reject. An admin dashboard (Road Desk) enables complete operational control.",
    )
    add_para(
        doc,
        "The application follows a layered architecture with clear separation of Android UI, repository, "
        "and detector on the client, and routers, services, and models on the server, while a PostgreSQL "
        "database with normalized tables ensures efficient and reliable data management.",
    )

    # ── 6. Future Scope ──────────────────────────────────────────────────────
    add_heading_custom(doc, "6. Future Scope")
    add_para(
        doc,
        "The system has a strong and extensible foundation that can be enhanced in several meaningful directions.",
    )

    add_heading_custom(doc, "6.1 Technical Enhancements", 2)
    for t in [
        "Trained Pothole Weights: Complete training of pothole_yolov8.pt on a labelled road-damage set, export INT8 TFLite, and record mAP, precision, and recall on a held-out split. The training scripts already exist in the ai package.",
        "Refresh Token Support: Extend the current JWT implementation to include refresh token rotation, preventing users from being logged out after the access token expires without requiring re-authentication.",
        "Email and SMS Delivery: Complete scheduled reminders for overdue high-priority complaints using the existing notification records.",
        "Measured Depth: Report centimetre depth only when a known scale object is present in the frame, instead of visual side-view cues alone.",
    ]:
        add_bullet(doc, t)

    add_heading_custom(doc, "6.2 Functional Enhancements", 2)
    for t in [
        "Public Web Portal: Add a limited citizen web client that consumes the existing FastAPI REST API, bringing reporting to users without Android.",
        "Heat Maps and SLA: Ward-wise heat maps and service-level timers on the analytics page.",
        "Offline Queue: Detect and store locally on the phone, then sync when the network returns.",
        "Guest Access: A limited-access role that allows supervisors to view maps and progress without creating or assigning records.",
    ]:
        add_bullet(doc, t)

    add_heading_custom(doc, "6.3 Infrastructure", 2)
    for t in [
        "Docker Containerization: Package the FastAPI backend, PostgreSQL database, and admin build into Docker containers orchestrated with Docker Compose.",
        "CI/CD Pipeline: Set up a GitHub Actions pipeline that runs API tests, builds the Android debug APK, and builds the admin dashboard on every push.",
        "Cloud Deployment: Deploy the API and database to a cloud provider with HTTPS, object storage for images, and automated backups.",
        "Rate Limiting and API Security: Implement rate limiting on authentication and report endpoints to protect against brute-force login attempts.",
    ]:
        add_bullet(doc, t)

    # ── 7. References ────────────────────────────────────────────────────────
    add_heading_custom(doc, "7. References")
    add_para(
        doc,
        "The following references were consulted during the design, development, and documentation of the system.",
    )

    add_para(doc, "Online Documentation and Resources", bold=True, align="left", space_after=4)
    for r in [
        "1. Jocher, G., Chaurasia, A., & Qiu, J. (2023). Ultralytics YOLOv8. Retrieved from https://github.com/ultralytics/ultralytics — Primary detector family used for training and TFLite export.",
        "2. Ramírez, S. FastAPI Reference Documentation. Retrieved from https://fastapi.tiangolo.com — Primary reference for REST routers, dependency injection, and WebSockets.",
        "3. Buchner, J. imagehash: A Python perceptual image hashing library. Retrieved from https://github.com/JohannesBuchner/imagehash — Reference for pHash and dHash used in duplicate detection.",
        "4. Agafonkin, V. Leaflet. Retrieved from https://leafletjs.com — Interactive map in the admin dashboard.",
        "5. Recharts. Retrieved from https://recharts.org — Analytics charts on the admin dashboard.",
        "6. Google. TensorFlow Lite. Retrieved from https://www.tensorflow.org/lite — On-device inference runtime in the Android application.",
        "7. The PostgreSQL Global Development Group. PostgreSQL. Retrieved from https://www.postgresql.org — Persistent storage of all application data.",
    ]:
        add_para(doc, r, size=11, space_after=6)

    add_para(doc, "Research Papers", bold=True, align="left", space_before=8, space_after=4)
    for r in [
        "8. Ahmed, K. R. (2021). Smart pothole detection using deep learning based on dilated convolution. Sensors, 21(24), 8406. https://doi.org/10.3390/s21248406",
        "9. Sai, K. K., Kumar, D. D. V., Sahrudhay, A., & Dharavath, K. (2023). Pothole detection using deep learning. In Proceedings of INCOFT (pp. 1–6). https://doi.org/10.1109/INCOFT60753.2023.10425461",
        "10. Khan, M., et al. (2024). Pothole detection for autonomous vehicles using deep learning. Frontiers in Built Environment, 9. https://doi.org/10.3389/fbuil.2023.1323792",
        "11. Bhavana, N., et al. (2024). POT-YOLO: Real-time road potholes detection using edge segmentation-based Yolo V8 network. IEEE Sensors Journal, 24(15), 24802–24809.",
        "12. Arya, D., Maeda, H., Ghosh, S. K., Toshniwal, D., & Sekimoto, Y. (2024). RDD2022: A multi-national image dataset for automatic road damage detection. Geoscience Data Journal, 11(4), 846–862.",
    ]:
        add_para(doc, r, size=11, space_after=6)

    add_para(doc, "Standards and Specifications", bold=True, align="left", space_before=8, space_after=4)
    add_para(
        doc,
        "13. Jones, M., Bradley, J., & Sakimura, N. (2015). JSON Web Token (JWT) — RFC 7519. Internet Engineering Task Force (IETF). Retrieved from https://datatracker.ietf.org/doc/html/rfc7519 — The formal specification for the JWT standard implemented in the authentication layer.",
        size=11,
        space_after=6,
    )

    doc.save(OUTPUT)
    print(f"Wrote {OUTPUT}")
    print(f"Flowchart {flow_path}")


if __name__ == "__main__":
    build()
