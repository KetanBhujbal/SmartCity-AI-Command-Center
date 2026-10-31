"""Build the EDI presentation from the VIT template. Facts come from this repo only."""
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

TEMPLATE = "presentation template_mid_Sem.pptx"
OUTPUT = "VIT_EDI_Project_Presentation.pptx"

NAVY = RGBColor(0x00, 0x00, 0x80)
BLUE = RGBColor(0x1F, 0x49, 0x7D)
ACCENT = RGBColor(0x4F, 0x81, 0xBD)
PALE = RGBColor(0xE7, 0xEE, 0xF7)
PALE2 = RGBColor(0xF4, 0xF7, 0xFB)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
INK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x3D, 0x4A, 0x5C)
RED = RGBColor(0xC0, 0x00, 0x00)
GOLD = RGBColor(0xFF, 0xF8, 0xE8)
AMBER = RGBColor(0x8A, 0x5A, 0x00)
LINE = RGBColor(0x8F, 0xA8, 0xC8)

# Content safe area (clears logo, navy sidebar, header rule, and footer)
L = 0.68
R = 9.58
T = 0.84
B = 6.82
CW = R - L


def _rgb(shape_fill):
    shape_fill.solid()


def shape(slide, kind, x, y, w, h, fill, line=None, lw=1.0):
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(lw)
    tf = s.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.margin_left = Inches(0.06)
    tf.margin_right = Inches(0.06)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.03)
    return s


def write(sp, lines, anchor=MSO_ANCHOR.MIDDLE):
    tf = sp.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.anchor = anchor
    for i, ln in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = ln.get("align", PP_ALIGN.CENTER)
        p.space_before = Pt(ln.get("sb", 0))
        p.space_after = Pt(ln.get("sa", 0))
        run = p.add_run()
        run.text = ln["t"]
        run.font.name = "Verdana"
        run.font.size = Pt(ln.get("sz", 12))
        run.font.bold = ln.get("b", False)
        run.font.italic = ln.get("i", False)
        run.font.color.rgb = ln.get("c", INK)
    return sp


def textbox(slide, x, y, w, h, lines, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.margin_left = Inches(0.02)
    tf.margin_right = Inches(0.02)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    write(tb, lines, anchor)
    return tb


def card(slide, x, y, w, h, fill=PALE, line=LINE):
    s = shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill, line, 1.0)
    try:
        s.adjustments[0] = 0.08
    except Exception:
        pass
    return s


def header_bar(slide, x, y, w, h, label):
    s = shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, BLUE)
    try:
        s.adjustments[0] = 0.08
    except Exception:
        pass
    write(s, [{"t": label, "sz": 12, "b": True, "c": WHITE}])
    return s


def arrow_h(slide, x, y, w=0.22, h=0.16):
    s = shape(slide, MSO_SHAPE.RIGHT_ARROW, x, y, w, h, ACCENT)
    try:
        s.adjustments[0] = 0.5
        s.adjustments[1] = 0.4
    except Exception:
        pass
    return s


def arrow_left(slide, x, y, w=0.22, h=0.16):
    s = shape(slide, MSO_SHAPE.LEFT_ARROW, x, y, w, h, ACCENT)
    try:
        s.adjustments[0] = 0.5
        s.adjustments[1] = 0.4
    except Exception:
        pass
    return s


def arrow_v(slide, x, y, w=0.18, h=0.22):
    s = shape(slide, MSO_SHAPE.DOWN_ARROW, x, y, w, h, ACCENT)
    try:
        s.adjustments[0] = 0.45
        s.adjustments[1] = 0.45
    except Exception:
        pass
    return s


def bullets(slide, x, y, w, h, items, sz=13, color=INK, bullet="•"):
    lines = []
    for i, item in enumerate(items):
        lines.append({
            "t": f"{bullet}   {item}",
            "sz": sz,
            "c": color,
            "align": PP_ALIGN.LEFT,
            "sb": 2 if i else 0,
            "sa": 3,
        })
    return textbox(slide, x, y, w, h, lines, MSO_ANCHOR.TOP)


def set_cell(cell, text, fill, color, size=10, bold=False, align=PP_ALIGN.LEFT, italic=False):
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.05)
    cell.margin_right = Inches(0.04)
    cell.margin_top = Inches(0.03)
    cell.margin_bottom = Inches(0.03)
    tf = cell.text_frame
    tf.word_wrap = True
    cell.text = text
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.runs[0]
    run.font.name = "Verdana"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    cell.fill.solid()
    cell.fill.fore_color.rgb = fill


def style_table(table):
    tbl = table._tbl
    tbl_pr = tbl.tblPr if tbl.tblPr is not None else tbl.find(qn("a:tblPr"))
    if tbl_pr is None:
        return
    # Drop the theme style so cell fills and fonts stay as set.
    style = tbl_pr.find(qn("a:tableStyleId"))
    if style is not None:
        tbl_pr.remove(style)


def content_slide(prs, title):
    slide = prs.slides.add_slide(prs.slide_layouts[11])
    doomed = []
    for sh in slide.placeholders:
        kind = sh.placeholder_format.type
        if kind in (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT):
            doomed.append(sh._element)
    for el in doomed:
        el.getparent().remove(el)
    ts = slide.shapes.title
    tf = ts.text_frame
    tf.clear()
    tf.word_wrap = False
    tf.auto_size = None
    tf.anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = title
    run.font.name = "Verdana"
    run.font.size = Pt(18)
    run.font.bold = True
    run.font.color.rgb = WHITE
    return slide


def fill_title_slide(slide):
    for sh in slide.shapes:
        if not sh.has_text_frame:
            continue
        raw = sh.text_frame.text.replace("\x0b", "\n")
        if "EDI Project" in raw or (sh.name.startswith("Title") and "Title" in raw and "Vishwakarma" not in raw and "Department" not in raw):
            tf = sh.text_frame
            tf.clear()
            tf.word_wrap = True
            tf.auto_size = None
            tf.anchor = MSO_ANCHOR.MIDDLE
            lines = [
                ("AI-Based Road Pothole Detection", 22, True),
                ("and Reporting System", 18, False),
            ]
            for i, (text, size, bold) in enumerate(lines):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.alignment = PP_ALIGN.CENTER
                p.space_before = Pt(0)
                p.space_after = Pt(0)
                run = p.add_run()
                run.text = text
                run.font.name = "Verdana"
                run.font.size = Pt(size)
                run.font.bold = bold
                run.font.color.rgb = WHITE
        elif "Guide" in raw or "Faculty" in raw:
            tf = sh.text_frame
            tf.clear()
            tf.word_wrap = False
            tf.auto_size = None
            tf.anchor = MSO_ANCHOR.MIDDLE
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.RIGHT
            run = p.add_run()
            run.text = "Guide : [Faculty Name]"
            run.font.name = "Verdana"
            run.font.size = Pt(16)
            run.font.bold = True
            run.font.color.rgb = RED
        elif "Student" in raw or "roll" in raw.lower() or "Name" in raw:
            tf = sh.text_frame
            tf.clear()
            tf.word_wrap = True
            tf.auto_size = None
            tf.anchor = MSO_ANCHOR.TOP
            rows = [
                ("Students", 14, True),
                ("1. [Name],  [Roll No]", 13, False),
                ("2. [Name],  [Roll No]", 13, False),
                ("3. [Name],  [Roll No]", 13, False),
                ("4. [Name],  [Roll No]", 13, False),
            ]
            for i, (text, size, bold) in enumerate(rows):
                p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                p.alignment = PP_ALIGN.RIGHT
                p.space_before = Pt(0)
                p.space_after = Pt(1)
                run = p.add_run()
                run.text = text
                run.font.name = "Verdana"
                run.font.size = Pt(size)
                run.font.bold = bold
                run.font.color.rgb = BLUE


def retitle_footer(prs):
    layout = prs.slide_layouts[11]
    for sh in layout.shapes:
        if sh.has_text_frame and "Applied Electronics" in sh.text_frame.text:
            tf = sh.text_frame
            # Keep the placeholder; only replace the visible footer words.
            for p in tf.paragraphs:
                for run in p.runs:
                    if "Applied Electronics" in run.text:
                        run.text = run.text.replace(
                            "Applied Electronics", "EDI Project Presentation"
                        )


def slide_intro(prs):
    sl = content_slide(prs, "Introduction")
    cards = [
        ("Android app", "Citizen and field worker\nJava, CameraX, TFLite"),
        ("FastAPI backend", "REST API and PostgreSQL\nAuth, reports, duplicates"),
        ("Admin dashboard", "React and Vite\nMap, analytics, workers"),
    ]
    gap = 0.14
    w = (CW - 2 * gap) / 3
    for i, (title, body) in enumerate(cards):
        x = L + i * (w + gap)
        header_bar(sl, x, T, w, 0.36, title)
        body_box = card(sl, x, T + 0.36, w, 1.15, PALE, LINE)
        write(body_box, [
            {"t": body.split("\n")[0], "sz": 13, "b": True, "c": BLUE, "sa": 2},
            {"t": body.split("\n")[1], "sz": 12, "c": MUTED},
        ])
    textbox(sl, L, T + 1.68, CW, 0.32, [
        {"t": "What the system does", "sz": 14, "b": True, "c": BLUE, "align": PP_ALIGN.LEFT}
    ])
    bullets(sl, L, T + 2.02, CW, 2.55, [
        "A citizen photographs a road defect. YOLOv8 runs on the phone and draws boxes.",
        "Submit is blocked until a GPS fix exists. The report is sent to FastAPI.",
        "The server stores the image, hash, location, severity, and priority.",
        "pHash, dHash, and Haversine distance flag a possible duplicate.",
        "An admin reviews the report, and a nearby worker carries out the repair.",
    ], sz=14)
    roles = [
        ("Citizen", "Android user app"),
        ("Worker", "Android worker app"),
        ("Admin", "Web dashboard"),
    ]
    rw = (CW - 0.28) / 3
    for i, (role, desc) in enumerate(roles):
        x = L + i * (rw + 0.14)
        box = card(sl, x, 6.05, rw, 0.68, WHITE, ACCENT)
        write(box, [
            {"t": role, "sz": 13, "b": True, "c": BLUE},
            {"t": desc, "sz": 11, "c": MUTED},
        ])


def slide_motivation(prs):
    sl = content_slide(prs, "Motivation and Problem Statement")
    col_w = (CW - 0.16) / 2
    header_bar(sl, L, T, col_w, 0.36, "Current difficulty")
    header_bar(sl, L + col_w + 0.16, T, col_w, 0.36, "What this project needs")
    left = card(sl, L, T + 0.36, col_w, 3.55, PALE, LINE)
    write(left, [
        {"t": "•   Reports are slow to track from photo to repair", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   A photo without a GPS fix cannot be located", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   The same pothole can be filed more than once", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   Size and urgency are easy to judge inconsistently", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   Citizen, office, and field staff use separate tools", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT},
    ], MSO_ANCHOR.MIDDLE)
    right = card(sl, L + col_w + 0.16, T + 0.36, col_w, 3.55, PALE, LINE)
    write(right, [
        {"t": "•   On-device detection, so inference is on the phone", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   A GPS fix before a report can be submitted", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   An image-and-distance check for repeat reports", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   Severity from box area, priority from a fixed score", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 8},
        {"t": "•   One path: report, verify, assign, repair, resolve", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT},
    ], MSO_ANCHOR.MIDDLE)
    bar = card(sl, L, 5.55, CW, 1.15, BLUE, BLUE)
    write(bar, [
        {"t": "Problem statement", "sz": 12, "b": True, "c": WHITE, "sa": 4},
        {"t": "Detect a pothole on the phone, attach GPS, filter duplicates,", "sz": 13, "c": WHITE},
        {"t": "grade severity, and track the repair through admin and worker.", "sz": 13, "c": WHITE},
    ])


def slide_literature(prs):
    sl = content_slide(prs, "Literature Survey")
    textbox(sl, L, T, CW, 0.32, [{
        "t": "Papers from 2021–2024. Metrics below are the authors’ reported figures, not results of this project.",
        "sz": 11, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])
    headers = ["Paper Title", "Author", "Year", "Methodology", "Findings", "Limitations"]
    rows = [
        ["Smart Pothole Detection Using Dilated Convolution",
         "Ahmed", "2021",
         "MVGG16 + Faster R-CNN, compared with YOLOv5",
         "YOLOv5-Small is faster. MVGG16 improves mean precision and inference time.",
         "Detector study only. No GPS, duplicates, or repair flow."],
        ["Pothole Detection Using Deep Learning",
         "Sai et al.", "2023",
         "Transfer-learned YOLOv8 on road images",
         "Real-time detection across lighting, road type, and pothole size.",
         "Abstract gives no numeric score. Detection only."],
        ["Pothole Detection for Autonomous Vehicles",
         "Khan et al.", "2024",
         "YOLOv8 vs YOLOv5, with Roboflow augmentation",
         "Reported mAP@0.5 = 0.995 and F1 = 1.00 on their split.",
         "665 images, then augmented. No field workflow."],
        ["POT-YOLO: Edge-Based YOLOv8",
         "Bhavana et al.", "2024",
         "YOLOv8 with MBConv, E-SPPF, and CAGF",
         "Accuracy 99.10%, precision 97.6%, recall 93.52%.",
         "75 test images. No distance or severity."],
        ["RDD2022 Road Damage Dataset",
         "Arya et al.", "2024",
         "47,420 images from six countries",
         "Best challenge model reached F1 of 76.9% on all countries.",
         "Dataset and benchmark, not a reporting system."],
    ]
    n = 1 + len(rows)
    tbl_shape = sl.shapes.add_table(n, 6, Inches(L), Inches(T + 0.34), Inches(CW), Inches(5.15))
    table = tbl_shape.table
    style_table(table)
    widths = [1.85, 1.35, 0.75, 1.70, 1.70, 1.55]
    for i, w in enumerate(widths):
        table.columns[i].width = Inches(w)
    for c, h in enumerate(headers):
        set_cell(table.cell(0, c), h, BLUE, WHITE, 10, True, PP_ALIGN.CENTER)
    for r, row in enumerate(rows, start=1):
        bg = WHITE if r % 2 else PALE2
        for c, val in enumerate(row):
            align = PP_ALIGN.CENTER if c in (1, 2) else PP_ALIGN.LEFT
            set_cell(table.cell(r, c), val, bg, INK, 9, False, align, False)
    note = card(sl, L, 6.40, CW, 0.36, PALE, LINE)
    write(note, [{
        "t": "[8] Sensors  ·  [9] INCOFT  ·  [10] Frontiers  ·  [11] IEEE Sensors J.  ·  [12] Geosci. Data J.",
        "sz": 11, "c": BLUE,
    }])


def slide_gap(prs):
    sl = content_slide(prs, "Research Gap Identified")
    textbox(sl, L, T, CW, 0.48, [{
        "t": "The 2021–2024 papers detect damage in images or publish datasets. They do not join on-device TFLite, a GPS gate, hash-and-distance duplicates, and worker closure.",
        "sz": 12, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])
    headers = ["Gap addressed by this project", "Response in the implementation", "Objective"]
    rows = [
        ["Detection and reporting are separate steps", "YOLOv8 TFLite runs on the phone before upload", "01"],
        ["A report can be saved with no GPS fix", "Submit stops until Fused Location returns a fix", "02"],
        ["Repeat photos of one pothole are hard to spot", "pHash + dHash compared with Haversine distance", "03"],
        ["Severity is not tied to the detected region", "Box-area bands, then a weighted priority score", "04"],
        ["No shared trail from report to field closure", "Admin review, nearby worker, status history", "05–06"],
    ]
    tbl_shape = sl.shapes.add_table(1 + len(rows), 3, Inches(L), Inches(T + 0.52), Inches(CW), Inches(4.35))
    table = tbl_shape.table
    style_table(table)
    for i, w in enumerate([3.15, 4.55, 1.20]):
        table.columns[i].width = Inches(w)
    for c, h in enumerate(headers):
        set_cell(table.cell(0, c), h, BLUE, WHITE, 12, True, PP_ALIGN.CENTER)
    for r, row in enumerate(rows, start=1):
        bg = WHITE if r % 2 else PALE
        for c, val in enumerate(row):
            align = PP_ALIGN.CENTER if c == 2 else PP_ALIGN.LEFT
            set_cell(table.cell(r, c), val, bg, INK, 12, c == 2, align)
    bar = card(sl, L, 6.05, CW, 0.68, PALE, LINE)
    write(bar, [{
        "t": "The next slides turn these five gaps into objectives and into the system that was built.",
        "sz": 13, "c": BLUE,
    }])


def slide_objectives(prs):
    sl = content_slide(prs, "Objectives")
    items = [
        ("01", "On-device detection", "Run YOLOv8 TFLite in the Android app and draw the boxes on the result screen."),
        ("02", "Geo-tagged reports", "Block submission until a GPS fix is available, then store latitude and longitude."),
        ("03", "Duplicate check", "Compare pHash and dHash, and apply the distance rules before the report is saved."),
        ("04", "Severity and priority", "Grade size from the box-area ratio, then compute priority with the weighted score."),
        ("05", "Admin review", "List reports, show a Leaflet map, chart counts, and confirm or reject a duplicate."),
        ("06", "Worker closure", "Assign a nearby worker and record the repair until an admin marks it resolved."),
    ]
    gap_x, gap_y = 0.14, 0.12
    w = (CW - gap_x) / 2
    h = 1.78
    for i, (num, title, desc) in enumerate(items):
        col, row = i % 2, i // 2
        x = L + col * (w + gap_x)
        y = T + row * (h + gap_y)
        box = card(sl, x, y, w, h, WHITE, LINE)
        badge = shape(sl, MSO_SHAPE.ROUNDED_RECTANGLE, x + 0.14, y + 0.18, 0.58, 0.36, BLUE)
        try:
            badge.adjustments[0] = 0.2
        except Exception:
            pass
        badge.text_frame.word_wrap = False
        badge.text_frame.margin_left = Inches(0.02)
        badge.text_frame.margin_right = Inches(0.02)
        write(badge, [{"t": num, "sz": 12, "b": True, "c": WHITE}])
        textbox(sl, x + 0.82, y + 0.14, w - 0.96, 0.42, [
            {"t": title, "sz": 15, "b": True, "c": BLUE, "align": PP_ALIGN.LEFT}
        ])
        textbox(sl, x + 0.14, y + 0.72, w - 0.28, 0.92, [
            {"t": desc, "sz": 13, "c": INK, "align": PP_ALIGN.LEFT}
        ])


def slide_novelty(prs):
    sl = content_slide(prs, "Novelty and Contribution")
    textbox(sl, L, T, CW, 0.32, [{
        "t": "Contribution of this implementation — only behaviour present in the source.",
        "sz": 12, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])
    col_w = (CW - 0.16) / 2
    header_bar(sl, L, T + 0.38, col_w, 0.34, "Integrated path")
    header_bar(sl, L + col_w + 0.16, T + 0.38, col_w, 0.34, "Mechanisms in the code")
    left = card(sl, L, T + 0.72, col_w, 3.55, PALE, LINE)
    write(left, [
        {"t": "•   One flow from phone capture to a resolved job", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 7},
        {"t": "•   Three roles: citizen, worker, and admin", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 7},
        {"t": "•   Workers are created by an admin, not by public sign-up", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 7},
        {"t": "•   Each status change is kept in status history", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 7},
        {"t": "•   The phone runs detection; the server stores the result", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT},
    ], MSO_ANCHOR.MIDDLE)
    right = card(sl, L + col_w + 0.16, T + 0.72, col_w, 3.55, PALE, LINE)
    write(right, [
        {"t": "•   Stored hash is pHash and dHash, size 8", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 6},
        {"t": "•   Match at ≥ 80% similarity, even if GPS is noisy", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 6},
        {"t": "•   Or ≤ 80 m and ≥ 70%, or ≤ 200 m and ≥ 85%", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 6},
        {"t": "•   User may cancel or submit after the warning", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT, "sa": 6},
        {"t": "•   Admin can confirm or reject that duplicate flag", "sz": 13, "c": INK, "align": PP_ALIGN.LEFT},
    ], MSO_ANCHOR.MIDDLE)
    note = card(sl, L, 5.72, CW, 1.05, GOLD, RGBColor(0xE0, 0xC0, 0x70))
    write(note, [
        {"t": "Model status in this repository", "sz": 12, "b": True, "c": AMBER, "sa": 2},
        {"t": "pothole_yolov8.tflite is present. Measured output is [1, 5, 8400]: 4 box values + 1 class.", "sz": 12, "c": INK, "align": PP_ALIGN.CENTER, "sa": 1},
        {"t": "No pothole .pt, dataset images, or mAP, so it is not a validated pothole model.", "sz": 12, "c": INK, "align": PP_ALIGN.CENTER},
    ])


def slide_architecture(prs):
    sl = content_slide(prs, "System Architecture")
    labels = [
        ("Citizen app", "CameraX · TFLite · GPS"),
        ("Worker app", "Jobs · repair updates"),
        ("Admin web", "React · Leaflet · Recharts"),
    ]
    gap = 0.12
    w = (CW - 2 * gap) / 3
    y0 = T
    for i, (title, sub) in enumerate(labels):
        x = L + i * (w + gap)
        box = card(sl, x, y0, w, 0.78, WHITE, ACCENT)
        write(box, [
            {"t": title, "sz": 14, "b": True, "c": BLUE},
            {"t": sub, "sz": 11, "c": MUTED},
        ])
    arrow_v(sl, L + CW / 2 - 0.09, y0 + 0.82, 0.18, 0.20)
    api = card(sl, L, y0 + 1.08, CW, 0.62, BLUE, BLUE)
    write(api, [
        {"t": "FastAPI   ·   /api/v1   ·   JWT (HS256)", "sz": 14, "b": True, "c": WHITE},
        {"t": "Auth    Reports    Workers    Assignments    Analytics    Notifications", "sz": 11, "c": WHITE},
    ])
    arrow_v(sl, L + CW / 2 - 0.09, y0 + 1.74, 0.18, 0.20)
    services = [
        ("Auth", "Login and roles"),
        ("Reports", "Create and status"),
        ("Duplicate", "pHash and GPS"),
        ("Severity", "Area and priority"),
        ("Assignment", "Nearby workers"),
        ("Notify", "Alerts to users"),
    ]
    sw = (CW - 5 * 0.08) / 6
    y1 = y0 + 2.00
    for i, (title, sub) in enumerate(services):
        x = L + i * (sw + 0.08)
        box = card(sl, x, y1, sw, 0.82, PALE, LINE)
        write(box, [
            {"t": title, "sz": 11, "b": True, "c": BLUE},
            {"t": sub, "sz": 10, "c": INK},
        ])
    arrow_v(sl, L + CW / 2 - 0.09, y1 + 0.86, 0.18, 0.20)
    y2 = y1 + 1.12
    dw = (CW - 0.12) / 2
    for i, (title, sub) in enumerate([
        ("PostgreSQL", "Users, reports, workers, history"),
        ("Upload folder", "Report images served by the API"),
    ]):
        x = L + i * (dw + 0.12)
        box = card(sl, x, y2, dw, 0.62, WHITE, ACCENT)
        write(box, [
            {"t": title, "sz": 13, "b": True, "c": BLUE},
            {"t": sub, "sz": 11, "c": MUTED},
        ])
    note = card(sl, L, y2 + 0.74, CW, 0.78, PALE2, LINE)
    write(note, [
        {"t": "YOLOv8 TFLite stays on the phone (640×640 input). The server does not run the detector.", "sz": 12, "b": True, "c": BLUE, "sa": 2},
        {"t": "It stores the image, hash, GPS, confidence, and bounding box that the app already computed.", "sz": 12, "c": INK},
    ])


def _flow_box(sl, x, y, w, h, title, sub):
    box = card(sl, x, y, w, h, WHITE, ACCENT)
    write(box, [
        {"t": title, "sz": 12, "b": True, "c": BLUE, "sa": 1},
        {"t": sub, "sz": 10, "c": MUTED},
    ])
    return box


def slide_method(prs):
    sl = content_slide(prs, "Methodology")
    bw, bh, gap = 1.98, 0.86, 0.28
    xs = [L + i * (bw + gap) for i in range(4)]

    textbox(sl, L, 0.86, CW, 0.26, [
        {"t": "1    Citizen report", "sz": 13, "b": True, "c": NAVY, "align": PP_ALIGN.LEFT}
    ])
    y = 1.16
    for x, (title, sub) in zip(xs, [
        ("GPS fix", "Required before submit"),
        ("Capture", "Camera or gallery"),
        ("YOLOv8", "TFLite, then NMS"),
        ("Severity", "From the box area"),
    ]):
        _flow_box(sl, x, y, bw, bh, title, sub)
    for i in range(3):
        arrow_h(sl, xs[i] + bw + 0.03, y + (bh - 0.16) / 2, gap - 0.06, 0.16)
    arrow_v(sl, xs[3] + bw / 2 - 0.10, y + bh + 0.04, 0.20, 0.22)

    textbox(sl, L, 2.32, CW, 0.26, [
        {"t": "2    Check, then save     —  read this row from right to left", "sz": 13, "b": True, "c": NAVY, "align": PP_ALIGN.LEFT}
    ])
    y2 = 2.62
    for x, (title, sub) in zip(xs, [
        ("Store", "PostgreSQL row"),
        ("Submit", "POST /reports"),
        ("Duplicate?", "Yes or no"),
        ("Hash + GPS", "pHash and dHash"),
    ]):
        if title == "Duplicate?":
            d = card(sl, x, y2, bw, bh, RGBColor(0xFF, 0xF4, 0xD6), ACCENT)
            d.line.width = Pt(1.5)
            write(d, [
                {"t": "Duplicate?", "sz": 13, "b": True, "c": BLUE, "sa": 1},
                {"t": "Yes  or  no", "sz": 11, "c": INK},
            ])
        else:
            _flow_box(sl, x, y2, bw, bh, title, sub)
    for i in range(3):
        arrow_left(sl, xs[i] + bw + 0.03, y2 + (bh - 0.16) / 2, gap - 0.06, 0.16)

    note = card(sl, L, 3.64, CW, 0.48, PALE, LINE)
    write(note, [{
        "t": "No match goes straight to submit. A match opens a warning. The user can cancel or submit anyway.",
        "sz": 12, "c": INK,
    }])

    textbox(sl, L, 4.24, CW, 0.26, [
        {"t": "3    Repair tracking", "sz": 13, "b": True, "c": NAVY, "align": PP_ALIGN.LEFT}
    ])
    repair = [
        ("Pending", "New report"),
        ("Verified", "Admin check"),
        ("Assigned", "Nearby worker"),
        ("In progress", "Work started"),
        ("Worker done", "Awaiting admin"),
        ("Resolved", "Admin approves"),
    ]
    rg = 0.18
    rw = (CW - 5 * rg) / 6
    y4 = 4.56
    rxs = [L + i * (rw + rg) for i in range(6)]
    for x, (title, sub) in zip(rxs, repair):
        box = card(sl, x, y4, rw, 0.78, WHITE, ACCENT)
        write(box, [
            {"t": title, "sz": 11, "b": True, "c": BLUE},
            {"t": sub, "sz": 10, "c": MUTED},
        ])
    for i in range(5):
        arrow_h(sl, rxs[i] + rw + 0.015, y4 + 0.31, rg - 0.03, 0.16)
    textbox(sl, L, 5.48, CW, 0.70, [
        {"t": "Down arrow joins Severity to Hash + GPS. Left arrows on row 2 follow the check.", "sz": 12, "c": MUTED, "align": PP_ALIGN.LEFT, "sa": 2},
        {"t": "If the admin rejects the worker’s completion, the job returns to In progress.", "sz": 12, "c": INK, "align": PP_ALIGN.LEFT},
    ])


def slide_algorithms(prs):
    sl = content_slide(prs, "Algorithms and Technologies")
    col_w = (CW - 0.14) / 2
    header_bar(sl, L, T, col_w, 0.32, "YOLOv8 TFLite  (on the phone)")
    header_bar(sl, L + col_w + 0.14, T, col_w, 0.32, "Duplicate, severity, priority")
    left_items = [
        ("Input", "Camera or gallery bitmap"),
        ("Resize", "640 × 640, float32 tensor"),
        ("Keep", "Confidence at or above 0.35"),
        ("NMS", "Drop overlaps with IoU above 0.45"),
        ("Draw", "Boxes on the result screen"),
        ("Weights", "Output [1, 5, 8400]: one class, not 80"),
    ]
    right_items = [
        ("Hash", "pHash and dHash, size 8, joined by |"),
        ("Score", "Higher of the two similarities (0–100)"),
        ("Rule A", "Similarity ≥ 80%  →  possible duplicate"),
        ("Rule B", "≤ 80 m and similarity ≥ 70%"),
        ("Rule C", "≤ 200 m and similarity ≥ 85%"),
        ("Grade", "Area < 0.05 low, < 0.15 medium, else high"),
    ]
    row_h = 0.42
    for i, ((lt, ls), (rt, rs)) in enumerate(zip(left_items, right_items)):
        y = T + 0.38 + i * (row_h + 0.04)
        lb = card(sl, L, y, col_w, row_h, WHITE if i % 2 == 0 else PALE, LINE)
        rb = card(sl, L + col_w + 0.14, y, col_w, row_h, WHITE if i % 2 == 0 else PALE, LINE)
        write(lb, [{"t": f"{lt}    {ls}", "sz": 11, "c": INK, "align": PP_ALIGN.LEFT}])
        write(rb, [{"t": f"{rt}    {rs}", "sz": 11, "c": INK, "align": PP_ALIGN.LEFT}])
        # Bold label by overlaying is messy; the prefix is enough at this size.

    formula = card(sl, L, T + 3.15, CW, 0.62, PALE2, LINE)
    write(formula, [
        {"t": "Priority = 0.5 × severity (1, 2, or 3) + 0.3 × confidence + 0.2 × (area × 100)", "sz": 12, "b": True, "c": BLUE, "sa": 1},
        {"t": "Under 1.5 is low. Under 2.5 is medium. At or above 2.5 is high.", "sz": 12, "c": INK},
    ])

    techs = [
        ("Mobile", "Java, CameraX, TFLite,\nRetrofit, Hilt, Room,\nFused Location, Maps"),
        ("Server", "Python, FastAPI, SQLAlchemy,\nPostgreSQL, Pydantic, JWT,\nPillow, imagehash"),
        ("Web and training", "React, Vite, Leaflet, Recharts,\nUltralytics YOLOv8,\ntrain.py and validate.py"),
    ]
    tw = (CW - 0.24) / 3
    for i, (title, body) in enumerate(techs):
        x = L + i * (tw + 0.12)
        header_bar(sl, x, 5.15, tw, 0.30, title)
        box = card(sl, x, 5.45, tw, 1.25, WHITE, LINE)
        lines = [{"t": line, "sz": 12, "c": INK, "align": PP_ALIGN.LEFT, "sa": 2} for line in body.split("\n")]
        write(box, lines, MSO_ANCHOR.MIDDLE)


def slide_results(prs):
    sl = content_slide(prs, "Results and Discussion")
    textbox(sl, L, T, CW, 0.32, [{
        "t": "What is implemented in the repository. No accuracy percentage is stated, because none is recorded.",
        "sz": 12, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])
    headers = ["Module", "Where it lives", "Recorded result"]
    rows = [
        ["TFLite file on the phone", "pothole_yolov8.tflite, output [1, 5, 8400]", "One-class head. No mAP recorded"],
        ["GPS gate on submit", "ResultFragment, LocationViewModel", "[No field trial]"],
        ["Duplicate rules", "duplicate_service.py", "[No measured precision]"],
        ["Severity and priority", "severity_service.py; API tests", "API tests are in the repo"],
        ["Admin map and charts", "Leaflet map, Recharts analytics", "Shown on the conclusion slide"],
        ["Worker assignment", "assignments and workers APIs", "Shown on the conclusion slide"],
        ["Duplicate admin action", "Confirm or reject on the report", "Shown on the conclusion slide"],
    ]
    tbl_shape = sl.shapes.add_table(1 + len(rows), 3, Inches(L), Inches(T + 0.34), Inches(CW), Inches(3.55))
    table = tbl_shape.table
    style_table(table)
    for i, w in enumerate([2.55, 3.55, 2.80]):
        table.columns[i].width = Inches(w)
    for c, h in enumerate(headers):
        set_cell(table.cell(0, c), h, BLUE, WHITE, 11, True, PP_ALIGN.CENTER)
    for r, row in enumerate(rows, start=1):
        bg = WHITE if r % 2 else PALE
        for c, val in enumerate(row):
            italic = val.startswith("[")
            color = AMBER if italic else INK
            set_cell(table.cell(r, c), val, bg, color, 11, False, PP_ALIGN.LEFT, italic)

    note = card(sl, L, 5.70, CW, 0.70, PALE, LINE)
    write(note, [{
        "t": "Live screens of the admin dashboard, analytics, citizen app, and worker app are on the conclusion slide.",
        "sz": 13, "c": BLUE,
    }])


SHOTS = Path(__file__).resolve().parent / "presentation_assets"


def _fit_picture(slide, path, x, y, max_w, max_h):
    from PIL import Image as PILImage
    with PILImage.open(path) as im:
        iw, ih = im.size
    aspect = iw / ih
    w, h = max_w, max_w / aspect
    if h > max_h:
        h = max_h
        w = h * aspect
    px = x + (max_w - w) / 2
    py = y + (max_h - h) / 2
    return slide.shapes.add_picture(str(path), Inches(px), Inches(py), Inches(w), Inches(h))


def slide_conclusion(prs):
    """Final content slide: running screenshots, then Thank You follows."""
    sl = content_slide(prs, "Conclusion")
    textbox(sl, L, 0.84, CW, 0.32, [{
        "t": "Citizen app, worker app, and the admin dashboard are running as one reporting path.",
        "sz": 13, "b": True, "c": NAVY, "align": PP_ALIGN.LEFT,
    }])
    shots = [
        (SHOTS / "admin_dashboard.png", "Admin dashboard"),
        (SHOTS / "admin_analytics.png", "Analytics"),
        (SHOTS / "citizen_app.png", "Citizen app"),
        (SHOTS / "worker_app.png", "Worker app"),
    ]
    gap = 0.14
    col_w = (CW - gap) / 2
    # Top row: wide admin screens. Bottom row: phone screens.
    frames = [
        (L, 1.20, col_w, 2.55, 2.15),
        (L + col_w + gap, 1.20, col_w, 2.55, 2.15),
        (L, 3.90, col_w, 2.45, 2.05),
        (L + col_w + gap, 3.90, col_w, 2.45, 2.05),
    ]
    for (path, label), (x, y, w, h, pic_h) in zip(shots, frames):
        card(sl, x, y, w, h, WHITE, LINE)
        textbox(sl, x + 0.08, y + 0.04, w - 0.16, 0.26, [{
            "t": label, "sz": 12, "b": True, "c": BLUE, "align": PP_ALIGN.LEFT,
        }])
        _fit_picture(sl, path, x + 0.08, y + 0.32, w - 0.16, pic_h)
    textbox(sl, L, 6.42, CW, 0.32, [{
        "t": "Next: add dataset images and pothole_yolov8.pt, then record mAP, precision, and recall.",
        "sz": 12, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])


def slide_references(prs):
    sl = content_slide(prs, "References")
    textbox(sl, L, T, CW, 0.32, [{
        "t": "IEEE style. [1]–[7] are tools in this project. [8]–[12] are papers from 2021–2024.",
        "sz": 12, "i": True, "c": MUTED, "align": PP_ALIGN.LEFT,
    }])
    refs = [
        "[1]   G. Jocher, A. Chaurasia, and J. Qiu, “Ultralytics YOLOv8,” 2023. [Online]. Available: https://github.com/ultralytics/ultralytics",
        "[2]   S. Ramírez, “FastAPI.” [Online]. Available: https://fastapi.tiangolo.com",
        "[3]   J. Buchner, “imagehash: A Python perceptual image hashing library.” [Online]. Available: https://github.com/JohannesBuchner/imagehash",
        "[4]   V. Agafonkin, “Leaflet,” an open-source JavaScript library for interactive maps. [Online]. Available: https://leafletjs.com",
        "[5]   “Recharts,” a charting library for React. [Online]. Available: https://recharts.org",
        "[6]   Google, “TensorFlow Lite.” [Online]. Available: https://www.tensorflow.org/lite",
        "[7]   The PostgreSQL Global Development Group, “PostgreSQL.” [Online]. Available: https://www.postgresql.org",
        "[8]   K. R. Ahmed, “Smart pothole detection using deep learning based on dilated convolution,” Sensors, vol. 21, no. 24, Art. 8406, Dec. 2021, doi: 10.3390/s21248406.",
        "[9]   K. K. Sai, D. D. V. Kumar, A. Sahrudhay, and K. Dharavath, “Pothole detection using deep learning,” in Proc. INCOFT, 2023, pp. 1–6, doi: 10.1109/INCOFT60753.2023.10425461.",
        "[10]  M. Khan et al., “Pothole detection for autonomous vehicles using deep learning,” Front. Built Environ., vol. 9, Jan. 2024, doi: 10.3389/fbuil.2023.1323792.",
        "[11]  N. Bhavana et al., “POT-YOLO: Real-time road potholes detection using edge segmentation-based Yolo V8 network,” IEEE Sensors J., vol. 24, no. 15, pp. 24802–24809, Aug. 2024.",
        "[12]  D. Arya, H. Maeda, S. K. Ghosh, D. Toshniwal, and Y. Sekimoto, “RDD2022: A multi-national image dataset for automatic road damage detection,” Geosci. Data J., vol. 11, no. 4, pp. 846–862, 2024.",
    ]
    top = T + 0.30
    each = 0.46
    for i, ref in enumerate(refs):
        y = top + i * each
        bg = WHITE if i % 2 == 0 else PALE2
        box = card(sl, L, y, CW, each - 0.04, bg, LINE)
        write(box, [{"t": ref, "sz": 10, "c": INK, "align": PP_ALIGN.LEFT}])


def add_content_footer(prs):
    """Layout footer and slide-number placeholders do not paint on new slides."""
    last = len(prs.slides)
    for i, slide in enumerate(prs.slides, start=1):
        if i == 1 or i == last:
            continue
        textbox(slide, 0.72, 7.08, 5.2, 0.28, [{
            "t": "EDI Project Presentation",
            "sz": 10, "c": MUTED, "align": PP_ALIGN.LEFT,
        }])
        textbox(slide, 8.35, 7.05, 1.15, 0.30, [{
            "t": str(i), "sz": 12, "b": True, "c": BLUE, "align": PP_ALIGN.RIGHT,
        }])


def reorder(prs):
    sld_id_lst = prs.slides._sldIdLst
    ids = list(sld_id_lst)
    # After adds: [title, agenda, blank, thank-you, *12 content]
    if len(ids) < 16:
        raise RuntimeError(f"Unexpected slide count before reorder: {len(ids)}")
    title, _agenda, _blank, thanks, *content = ids
    for el in ids:
        sld_id_lst.remove(el)
    sld_id_lst.append(title)
    for el in content:
        sld_id_lst.append(el)
    sld_id_lst.append(thanks)
    # Drop the agenda and blank slides (relationships included).
    def drop(sld_id):
        r_id = sld_id.get(qn("r:id"))
        prs.part.drop_rel(r_id)
        sld_id.getparent().remove(sld_id) if sld_id.getparent() is not None else None

    # They were removed from the list already; drop their parts via the rel ids we saved.
    for sld_id in (_agenda, _blank):
        r_id = sld_id.get(qn("r:id"))
        prs.part.drop_rel(r_id)


def main():
    prs = Presentation(TEMPLATE)
    retitle_footer(prs)
    fill_title_slide(prs.slides[0])
    slide_intro(prs)
    slide_motivation(prs)
    slide_literature(prs)
    slide_gap(prs)
    slide_objectives(prs)
    slide_novelty(prs)
    slide_architecture(prs)
    slide_method(prs)
    slide_algorithms(prs)
    slide_results(prs)
    slide_references(prs)
    slide_conclusion(prs)
    reorder(prs)
    add_content_footer(prs)
    prs.core_properties.title = "AI-Based Road Pothole Detection and Reporting System"
    prs.core_properties.subject = "VIT EDI Project Presentation"
    prs.core_properties.category = "EDI"
    prs.save(OUTPUT)
    print(f"Saved {OUTPUT} with {len(prs.slides)} slides")
    for i, sl in enumerate(prs.slides, start=1):
        title = ""
        for sh in sl.shapes:
            if sh.has_text_frame and sh.text_frame.text.strip():
                title = sh.text_frame.text.strip().split("\n")[0][:60]
                break
        print(f"  {i:02d}  {title}")


if __name__ == "__main__":
    main()
