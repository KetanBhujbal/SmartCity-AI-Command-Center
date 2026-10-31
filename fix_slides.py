"""
Fix slides 8 (System Architecture) and 9 (Methodology) in EDI_Final_v2.pptx
Replaces those slides with proper, clean, well-spaced diagrams.
"""

from pathlib import Path
from pptx import Presentation
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
import copy

SRC = Path("VIT_EDI_Project_Presentation.pptx")
OUT = Path("EDI_Final_v2.pptx")

# Colors
VB  = RGBColor(0x00, 0x33, 0x87)
VN  = RGBColor(0x0D, 0x1B, 0x3E)
VA  = RGBColor(0x00, 0x70, 0xC0)
VW  = RGBColor(0xFF, 0xFF, 0xFF)
VR  = RGBColor(0xC0, 0x00, 0x00)
VG  = RGBColor(0x44, 0x44, 0x44)
VL  = RGBColor(0xBD, 0xD7, 0xEE)
VGN = RGBColor(0x00, 0x70, 0x50)
VOR = RGBColor(0xC0, 0x60, 0x00)
VPU = RGBColor(0x7F, 0x47, 0x9A)
VDG = RGBColor(0x20, 0x4F, 0x20)
VLB = RGBColor(0xE8, 0xF4, 0xFF)   # very light blue
VLG = RGBColor(0xE8, 0xF8, 0xF0)   # very light green


def hx(c: RGBColor) -> str:
    return f"{c[0]:02X}{c[1]:02X}{c[2]:02X}"


def add_rect(sl, x, y, w, h, fill, line=None, lw=1):
    xml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr>
    <p:cNvPr id="0" name="r"/>
    <p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>
    <p:nvPr/>
  </p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="{int(x)}" y="{int(y)}"/><a:ext cx="{int(w)}" cy="{int(h)}"/></a:xfrm>
    <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
    <a:solidFill><a:srgbClr val="{hx(fill)}"/></a:solidFill>
    {'<a:ln w="' + str(int(lw*12700)) + '"><a:solidFill><a:srgbClr val="' + hx(line) + '"/></a:solidFill></a:ln>' if line else '<a:ln><a:noFill/></a:ln>'}
  </p:spPr>
  <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
</p:sp>"""
    sl.shapes._spTree.append(parse_xml(xml.strip()))


def add_text(sl, x, y, w, h, text, sz=Pt(9), bold=False, color=VG,
             align=PP_ALIGN.LEFT, italic=False, wrap=True):
    tb = sl.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.auto_size = None
    p = tf.paragraphs[0]
    p.alignment = align
    r = p.add_run()
    r.text = str(text)
    r.font.size = sz
    r.font.bold = bold
    r.font.italic = italic
    r.font.color.rgb = color
    r.font.name = "Verdana"
    return tb


def add_arrow_down(sl, cx, y, h=Emu(120000)):
    """Draw a down arrow between layers."""
    aw = Emu(180000)
    xml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr>
    <p:cNvPr id="0" name="arr"/>
    <p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>
    <p:nvPr/>
  </p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="{int(cx - aw//2)}" y="{int(y)}"/><a:ext cx="{int(aw)}" cy="{int(h)}"/></a:xfrm>
    <a:prstGeom prst="downArrow"><a:avLst>
      <a:gd name="adj1" fmla="val 60000"/>
      <a:gd name="adj2" fmla="val 50000"/>
    </a:avLst></a:prstGeom>
    <a:solidFill><a:srgbClr val="{hx(VA)}"/></a:solidFill>
    <a:ln><a:noFill/></a:ln>
  </p:spPr>
  <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
</p:sp>"""
    sl.shapes._spTree.append(parse_xml(xml.strip()))


def add_diamond(sl, cx, cy, w, h, fill, line=None):
    """Draw a diamond shape for decision nodes."""
    xml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr>
    <p:cNvPr id="0" name="dia"/>
    <p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>
    <p:nvPr/>
  </p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="{int(cx-w//2)}" y="{int(cy-h//2)}"/><a:ext cx="{int(w)}" cy="{int(h)}"/></a:xfrm>
    <a:prstGeom prst="diamond"><a:avLst/></a:prstGeom>
    <a:solidFill><a:srgbClr val="{hx(fill)}"/></a:solidFill>
    {'<a:ln w="15875"><a:solidFill><a:srgbClr val="' + hx(line) + '"/></a:solidFill></a:ln>' if line else '<a:ln><a:noFill/></a:ln>'}
  </p:spPr>
  <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
</p:sp>"""
    sl.shapes._spTree.append(parse_xml(xml.strip()))


def clear_slide_content(sl):
    """Remove all non-placeholder shapes from slide."""
    to_rm = [sh._element for sh in sl.shapes if not sh.is_placeholder]
    for el in to_rm:
        el.getparent().remove(el)


# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM ARCHITECTURE SLIDE
# ─────────────────────────────────────────────────────────────────────────────
def build_system_architecture(sl):
    """
    Clean 7-layer architecture diagram:
    - Left column: layer label (colored)
    - Right: component boxes in that layer
    - Down arrows between layers
    - Data flow labels on arrows
    """
    # Content area
    X  = Emu(1280000)
    Y  = Emu(1360000)
    W  = Emu(7660000)
    H  = Emu(5200000)

    LABEL_W  = Emu(1400000)   # width of left label box
    COMP_X   = X + LABEL_W + Emu(40000)
    COMP_W   = W - LABEL_W - Emu(40000)
    ARR_H    = Emu(110000)    # arrow height between layers

    layers = [
        # (label, color, bg_color, components)
        ("LAYER 1\nUSER / DEVICE",
         VN, RGBColor(0xE8, 0xF0, 0xFE),
         ["Citizen\n(Android App)", "Field Worker\n(Android)", "Admin\n(Web Browser)"]),

        ("LAYER 2\nFRONTEND / APP",
         VB, RGBColor(0xD6, 0xE4, 0xF7),
         ["Android App\nJava + CameraX\n+ Hilt DI + Room",
          "React Admin Dashboard\nVite + Leaflet.js\n+ Recharts + Router v6",
          "Worker Interface\nAndroid / Mobile\nBrowser"]),

        ("LAYER 3\nAPI GATEWAY",
         VA, RGBColor(0xD0, 0xE8, 0xFF),
         ["FastAPI REST\n(:8000)\nUvicorn ASGI",
          "JWT Auth\nHS256 Tokens\nRole-Based",
          "CORS + Static\n/uploads\nMiddleware"]),

        ("LAYER 4\nBUSINESS LOGIC",
         RGBColor(0x00, 0x55, 0x88), RGBColor(0xCC, 0xE5, 0xFF),
         ["Report\nService",
          "Duplicate Service\npHash+dHash\n+Haversine",
          "Severity Service\nBbox Area Ratio\nPriority Score",
          "Assignment\nService\nGPS Proximity"]),

        ("LAYER 5\nAI / ML ENGINE",
         VPU, RGBColor(0xEE, 0xE0, 0xFF),
         ["YOLOv8n TFLite\nOn-Device\n(~3MB, <100ms)",
          "NMS\nIoU=0.45\nConf>=0.5",
          "pHash+dHash\n64-bit\nPerceptual Hash",
          "Haversine\nGPS Distance\nR=6,371,000m"]),

        ("LAYER 6\nDATA STORAGE",
         VDG, RGBColor(0xD0, 0xF0, 0xD8),
         ["PostgreSQL\nSQLAlchemy ORM\n8 Tables",
          "Room DB\nAndroid Local\nSQLite",
          "SharedPrefs\nJWT Token\nServer URL"]),

        ("LAYER 7\nOUTPUT / NOTIFY",
         VOR, RGBColor(0xFF, 0xEB, 0xD0),
         ["Admin Dashboard\nReports + Map\n+ Analytics",
          "Worker\nAssignments\n+ GPS Route",
          "Duplicate\nAlerts\n(AlertDialog)",
          "Status History\nAudit Trail\nPostgreSQL"]),
    ]

    n = len(layers)
    # Total height = n * layer_h + (n-1) * ARR_H
    layer_h = (H - (n - 1) * ARR_H) // n

    cy = Y
    for i, (lbl, clr, bg, comps) in enumerate(layers):
        # Left label
        add_rect(sl, X, cy, LABEL_W, layer_h, clr, VW, 0)
        add_text(sl, X + Emu(40000), cy + Emu(40000),
                 LABEL_W - Emu(60000), layer_h - Emu(60000),
                 lbl, sz=Pt(8), bold=True, color=VW, align=PP_ALIGN.CENTER)

        # Component boxes
        nc = len(comps)
        cw = (COMP_W - Emu(20000) * (nc - 1)) // nc
        for j, comp in enumerate(comps):
            cx2 = COMP_X + j * (cw + Emu(20000))
            add_rect(sl, cx2, cy + Emu(20000), cw, layer_h - Emu(40000),
                     bg, clr, 1)
            add_text(sl, cx2 + Emu(30000), cy + Emu(30000),
                     cw - Emu(50000), layer_h - Emu(60000),
                     comp, sz=Pt(7.5), color=VN, align=PP_ALIGN.CENTER)

        # Down arrow between layers
        if i < n - 1:
            arr_y = cy + layer_h
            # Arrow in label column center
            add_arrow_down(sl, X + LABEL_W // 2, arr_y, ARR_H)
            # Data flow label
            flow_labels = [
                "HTTP Request",
                "REST API Call",
                "JSON Payload",
                "Service Call",
                "ML Result",
                "SQL Query",
            ]
            add_text(sl, COMP_X + Emu(20000), arr_y + Emu(20000),
                     Emu(1500000), ARR_H - Emu(10000),
                     flow_labels[i] if i < len(flow_labels) else "",
                     sz=Pt(6.5), color=VA, italic=True)

        cy += layer_h + ARR_H


# ─────────────────────────────────────────────────────────────────────────────
# METHODOLOGY SLIDE  (clean vertical flowchart + side notes)
# ─────────────────────────────────────────────────────────────────────────────
def build_methodology(sl):
    """
    Vertical flowchart (left 55%) with decision diamonds.
    Right 40%: implementation notes panel.
    """
    X = Emu(1280000)
    Y = Emu(1360000)
    W = Emu(7660000)
    H = Emu(5200000)

    FLOW_W  = int(W * 0.55)
    NOTE_W  = W - FLOW_W - Emu(60000)
    NOTE_X  = X + FLOW_W + Emu(60000)

    # ── Notes panel ─────────────────────────────────────────────────────────
    add_rect(sl, NOTE_X, Y, NOTE_W, H, VLB, VA, 1)
    add_rect(sl, NOTE_X, Y, NOTE_W, Emu(320000), VN)
    add_text(sl, NOTE_X + Emu(50000), Y + Emu(70000),
             NOTE_W - Emu(80000), Emu(200000),
             "IMPLEMENTATION NOTES", sz=Pt(8), bold=True, color=VW)

    notes = [
        ("GPS ACQUISITION", VB,
         "FusedLocationProvider API\nCamera LOCKED until GPS fixed\nAccuracy: ~5-10 meters"),
        ("AI DETECTION", VPU,
         "Input: 640x640 resized bitmap\nNormalize: [0.0 - 1.0] float32\nModel: YOLOv8n (~3MB, <100ms)"),
        ("SEVERITY RULES", VOR,
         "bbox_area = w * h\n< 0.05  -> LOW (minor)\n< 0.15  -> MEDIUM\n>= 0.15 -> HIGH (urgent)"),
        ("PRIORITY FORMULA", VA,
         "priority =\n  severity * 0.5\n+ confidence * 0.3\n+ area * 100 * 0.2"),
        ("DUPLICATE RULES", VR,
         "sim >= 80%     -> EXACT DUP\ndist<=80m+sim>=70% -> NEAR\ndist<=200m+sim>=85%-> FAR"),
        ("STATUS WORKFLOW", VGN,
         "pending ->\nverified ->\nassigned ->\nin_progress ->\nresolved"),
    ]

    ny = Y + Emu(340000)
    nh = (H - Emu(360000)) // len(notes)
    for lbl, clr, txt in notes:
        add_rect(sl, NOTE_X + Emu(20000), ny, NOTE_W - Emu(40000), Emu(250000), clr)
        add_text(sl, NOTE_X + Emu(50000), ny + Emu(55000),
                 NOTE_W - Emu(80000), Emu(160000),
                 lbl, sz=Pt(7.5), bold=True, color=VW)
        add_text(sl, NOTE_X + Emu(50000), ny + Emu(280000),
                 NOTE_W - Emu(80000), nh - Emu(320000),
                 txt, sz=Pt(7.5), color=VN)
        ny += nh

    # ── Flowchart ────────────────────────────────────────────────────────────
    # Steps: (label, shape_type, color)
    # shape_type: "rect" | "decision"
    PROC_W  = int(FLOW_W * 0.80)
    PROC_X  = X + (FLOW_W - PROC_W) // 2
    PROC_H  = Emu(310000)
    DEC_W   = int(FLOW_W * 0.82)
    DEC_H   = Emu(340000)
    ARR_H2  = Emu(95000)
    LABEL_H = Emu(210000)

    steps = [
        ("START / OPEN APP",                         "start",    VN),
        ("GPS ACQUISITION\n(FusedLocationProvider)", "rect",     VB),
        ("CAPTURE IMAGE\n(CameraX or Gallery)",      "rect",     VA),
        ("YOLOv8n TFLite\nON-DEVICE INFERENCE",      "rect",     VPU),
        ("POTHOLE\nDETECTED ?",                      "decision", VOR),
        ("COMPUTE SEVERITY\n(bbox area ratio)",      "rect",     VA),
        ("COMPUTE PRIORITY\nSCORE (weighted)",       "rect",     VB),
        ("DUPLICATE CHECK\n(pHash + Haversine GPS)", "rect",     VB),
        ("DUPLICATE\nFOUND ?",                       "decision", VOR),
        ("SUBMIT REPORT\nPOST /api/reports/",        "rect",     VGN),
        ("STORE IN\nPOSTGRESQL DB",                  "rect",     VDG),
        ("ADMIN REVIEWS +\nASSIGNS WORKER",          "rect",     VN),
        ("RESOLVED",                                 "end",      VGN),
    ]

    # Calculate total height needed
    total_h = 0
    for _, stype, _ in steps:
        total_h += DEC_H if stype == "decision" else PROC_H
    total_h += ARR_H2 * (len(steps) - 1)

    # Scale if needed
    scale = min(1.0, H / total_h)
    ph = int(PROC_H * scale)
    dh = int(DEC_H * scale)
    ah = int(ARR_H2 * scale)

    cy = Y
    for i, (lbl, stype, clr) in enumerate(steps):
        if stype == "decision":
            sh = dh
            # Draw diamond
            dcx = PROC_X + DEC_W // 2
            dcy = cy + sh // 2
            add_diamond(sl, dcx, dcy, DEC_W, sh, clr, VW)
            # Text over diamond
            add_text(sl, PROC_X + Emu(60000), cy + Emu(60000),
                     DEC_W - Emu(100000), sh - Emu(100000),
                     lbl, sz=Pt(7.5), bold=True, color=VW, align=PP_ALIGN.CENTER)
            # Yes / No labels
            add_text(sl, PROC_X + DEC_W + Emu(30000), cy + sh // 2 - Emu(80000),
                     Emu(300000), Emu(160000),
                     "No  ->", sz=Pt(7), bold=True, color=VR)
            add_text(sl, PROC_X + DEC_W // 2 - Emu(150000), cy + sh - Emu(20000),
                     Emu(300000), ah,
                     "Yes", sz=Pt(7), bold=True, color=VGN, align=PP_ALIGN.CENTER)
        elif stype in ("start", "end"):
            sh = ph
            # Rounded rect (stadium)
            xml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr><p:cNvPr id="0" name="se"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="{PROC_X}" y="{int(cy)}"/><a:ext cx="{PROC_W}" cy="{sh}"/></a:xfrm>
    <a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>
    <a:solidFill><a:srgbClr val="{hx(clr)}"/></a:solidFill>
    <a:ln w="12700"><a:solidFill><a:srgbClr val="{hx(VW)}"/></a:solidFill></a:ln>
  </p:spPr>
  <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
</p:sp>"""
            sl.shapes._spTree.append(parse_xml(xml.strip()))
            add_text(sl, PROC_X + Emu(60000), cy + sh // 2 - Emu(90000),
                     PROC_W - Emu(100000), Emu(180000),
                     lbl, sz=Pt(8.5), bold=True, color=VW, align=PP_ALIGN.CENTER)
        else:
            sh = ph
            add_rect(sl, PROC_X, cy, PROC_W, sh, clr, VW, 1)
            add_text(sl, PROC_X + Emu(60000), cy + sh // 2 - Emu(100000),
                     PROC_W - Emu(100000), Emu(200000),
                     lbl, sz=Pt(8), bold=True, color=VW, align=PP_ALIGN.CENTER)

        # Down arrow
        if i < len(steps) - 1:
            arr_cx = PROC_X + PROC_W // 2
            add_arrow_down(sl, arr_cx, cy + sh, ah)

        cy += sh + ah


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
print("Loading presentation...")
prs = Presentation(SRC)
print(f"Loaded: {len(prs.slides)} slides")

# Slide indices (0-based): 0=Title, 1=Intro, ..., 7=Architecture, 8=Methodology
ARCH_IDX = 7   # slide 8
METH_IDX = 8   # slide 9

# ── Rebuild Slide 8: System Architecture ─────────────────────────────────────
sl_arch = prs.slides[ARCH_IDX]
print(f"Rebuilding slide {ARCH_IDX+1}: {sl_arch.shapes.title.text if sl_arch.shapes.title else 'Architecture'}")
clear_slide_content(sl_arch)
build_system_architecture(sl_arch)

# ── Rebuild Slide 9: Methodology ─────────────────────────────────────────────
sl_meth = prs.slides[METH_IDX]
print(f"Rebuilding slide {METH_IDX+1}: {sl_meth.shapes.title.text if sl_meth.shapes.title else 'Methodology'}")
clear_slide_content(sl_meth)
build_methodology(sl_meth)

prs.save(OUT)
print(f"\nSaved: {OUT}")
print("Done!")
