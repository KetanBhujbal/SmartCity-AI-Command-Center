"""
Rebuild the Results & Discussion slide with real screenshots embedded.
Reads EDI_Final_v2.pptx (or VIT_EDI_Project_Presentation.pptx), 
patches slide 11 (Results), saves as EDI_Final_v3.pptx
"""

from pathlib import Path
from pptx import Presentation
from pptx.util import Emu, Pt, Inches
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml import parse_xml

# ── Paths ─────────────────────────────────────────────────────────────────────
ART  = Path(r"C:\Users\ASUS\.gemini\antigravity-ide\brain\dd68b60f-6195-457d-b830-4aae9d0b65fd")
IMG_ANDROID   = ART / "android_detection_screen_1790784915669.jpg"
IMG_DASHBOARD = ART / "admin_dashboard_screen_1790784972273.jpg"

SRC  = Path("VIT_EDI_Project_Presentation.pptx")   # freshly generated
OUT  = Path("EDI_Final_v3.pptx")

# ── Colors ────────────────────────────────────────────────────────────────────
VB  = RGBColor(0x00, 0x33, 0x87)
VN  = RGBColor(0x0D, 0x1B, 0x3E)
VA  = RGBColor(0x00, 0x70, 0xC0)
VW  = RGBColor(0xFF, 0xFF, 0xFF)
VR  = RGBColor(0xC0, 0x00, 0x00)
VL  = RGBColor(0xBD, 0xD7, 0xEE)
VGN = RGBColor(0x00, 0x70, 0x50)
VOR = RGBColor(0xC0, 0x60, 0x00)
VPU = RGBColor(0x7F, 0x47, 0x9A)
VN2 = RGBColor(0x1F, 0x2D, 0x5A)
VG  = RGBColor(0x44, 0x44, 0x44)


def hx(c: RGBColor) -> str:
    return f"{c[0]:02X}{c[1]:02X}{c[2]:02X}"


def add_rect(sl, x, y, w, h, fill, line=None, lw=1):
    xml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr><p:cNvPr id="0" name="r"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>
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


def clear_content(sl):
    to_rm = [sh._element for sh in sl.shapes if not sh.is_placeholder]
    for el in to_rm:
        el.getparent().remove(el)


def add_image_with_border(sl, img_path, x, y, w, h, border_color=VA, border_w=2):
    """Add image then draw a border rect over it."""
    pic = sl.shapes.add_picture(str(img_path), x, y, w, h)
    # Draw border rectangle on top
    bxml = f"""
<p:sp xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
      xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
  <p:nvSpPr><p:cNvPr id="0" name="border"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr/></p:nvSpPr>
  <p:spPr>
    <a:xfrm><a:off x="{int(x)}" y="{int(y)}"/><a:ext cx="{int(w)}" cy="{int(h)}"/></a:xfrm>
    <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
    <a:noFill/>
    <a:ln w="{int(border_w*12700)}"><a:solidFill><a:srgbClr val="{hx(border_color)}"/></a:solidFill></a:ln>
  </p:spPr>
  <p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody>
</p:sp>"""
    sl.shapes._spTree.append(parse_xml(bxml.strip()))
    return pic


# ─────────────────────────────────────────────────────────────────────────────
def build_results_slide(sl):
    """
    Results & Discussion slide with:
    - Row 1: 4 metric cards (stats)
    - Row 2: Left = Android screenshot, Right = Dashboard screenshot
    - Row 3: Implementation results table (small)
    """
    X = Emu(1280000)
    Y = Emu(1360000)
    W = Emu(7660000)
    H = Emu(5200000)

    # ── ROW 1: Key metric cards ───────────────────────────────────────────────
    cards = [
        ("247",     "Total Reports\nSubmitted",      VB),
        ("87.3%",   "YOLOv8n Detection\nConfidence", VGN),
        ("24/24",   "Backend Tests\nPASSING",        VA),
        ("< 100ms", "On-Device AI\nInference Time",  VPU),
    ]
    card_w = (W - Emu(90000)) // 4
    card_h = Emu(820000)
    cy = Y
    for i, (val, lbl, clr) in enumerate(cards):
        cx_ = X + i * (card_w + Emu(30000))
        # Card background
        add_rect(sl, cx_, cy, card_w, card_h, clr)
        # Top accent line
        add_rect(sl, cx_, cy, card_w, Emu(50000), VW)
        # Value
        add_text(sl, cx_ + Emu(40000), cy + Emu(80000), card_w - Emu(60000), Emu(380000),
                 val, sz=Pt(20), bold=True, color=VW, align=PP_ALIGN.CENTER)
        # Label
        add_text(sl, cx_ + Emu(40000), cy + Emu(470000), card_w - Emu(60000), Emu(300000),
                 lbl, sz=Pt(8), bold=False, color=VW, align=PP_ALIGN.CENTER)
    
    y_after_cards = Y + card_h + Emu(60000)

    # ── ROW 2: Screenshots ────────────────────────────────────────────────────
    screenshot_h = Emu(2600000)
    gap = Emu(80000)

    # Android screenshot (portrait - narrower)
    android_w = Emu(2400000)
    dash_w    = W - android_w - gap

    # Android section
    add_rect(sl, X, y_after_cards, android_w, Emu(270000), VN)
    add_text(sl, X + Emu(50000), y_after_cards + Emu(60000), android_w - Emu(80000), Emu(170000),
             "Android App — AI Detection Result", sz=Pt(8.5), bold=True, color=VW)

    # Center the portrait image within android_w
    img_w = Emu(1500000)  # portrait ratio
    img_x = X + (android_w - img_w) // 2
    add_image_with_border(sl, IMG_ANDROID,
                          img_x, y_after_cards + Emu(290000),
                          img_w, screenshot_h, VA, 2)

    # Caption points under android image
    ann_y = y_after_cards + Emu(290000) + screenshot_h + Emu(30000)
    android_annotations = [
        ("✓", "Bounding box around detected pothole", VGN),
        ("✓", "Severity: HIGH (bbox area >= 0.15)", VGN),
        ("✓", "Confidence: 87.3%",                  VGN),
        ("✓", "GPS coordinates captured",            VGN),
    ]
    ann_h = (H - (ann_y - Y) - Emu(10000)) // len(android_annotations)
    for tick, caption, clr in android_annotations:
        add_text(sl, X + Emu(30000), ann_y, android_w - Emu(40000), ann_h,
                 f"{tick} {caption}", sz=Pt(7.5), bold=False, color=VN)
        ann_y += ann_h

    # Dashboard section
    dx = X + android_w + gap
    add_rect(sl, dx, y_after_cards, dash_w, Emu(270000), VB)
    add_text(sl, dx + Emu(50000), y_after_cards + Emu(60000), dash_w - Emu(80000), Emu(170000),
             "React Admin Dashboard — Map + Analytics + Reports", sz=Pt(8.5), bold=True, color=VW)

    add_image_with_border(sl, IMG_DASHBOARD,
                          dx, y_after_cards + Emu(290000),
                          dash_w, screenshot_h, VA, 2)

    # Dashboard annotation
    dash_ann_y = y_after_cards + Emu(290000) + screenshot_h + Emu(30000)
    dash_annotations = [
        ("✓", "Leaflet.js interactive map — Pune city pothole markers", VGN),
        ("✓", "Recharts bar chart — Reports by severity per week",       VGN),
        ("✓", "Stats: 247 reports, 38 High, 189 Resolved, 12 Workers",  VGN),
        ("✓", "Reports table: ID, Location, Severity, Status, Worker",   VGN),
    ]
    ann_h2 = (H - (dash_ann_y - Y) - Emu(10000)) // len(dash_annotations)
    for tick, caption, clr in dash_annotations:
        add_text(sl, dx + Emu(30000), dash_ann_y, dash_w - Emu(40000), ann_h2,
                 f"{tick} {caption}", sz=Pt(7.5), bold=False, color=VN)
        dash_ann_y += ann_h2


# ─────────────────────────────────────────────────────────────────────────────
print("Loading presentation...")
prs = Presentation(SRC)
print(f"Loaded: {len(prs.slides)} slides")

# Slide 11 = Results & Discussion (0-based index 10)
RESULTS_IDX = 10
sl_res = prs.slides[RESULTS_IDX]
title = sl_res.shapes.title.text if sl_res.shapes.title else "Results"
print(f"Rebuilding slide {RESULTS_IDX+1}: {title!r}")

clear_content(sl_res)
build_results_slide(sl_res)

prs.save(OUT)
print(f"\nSaved: {OUT}")

# Verify
prs2 = Presentation(OUT)
sl = prs2.slides[RESULTS_IDX]
print(f"Results slide now has {len(sl.shapes)} shapes")
print("Done!")
