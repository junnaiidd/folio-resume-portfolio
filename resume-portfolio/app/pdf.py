"""Resume PDF export. Pure Python (ReportLab): no system libraries, works on Windows, Docker and Render."""
import io, os
from types import SimpleNamespace as NS
from xml.sax.saxutils import escape
from flask import current_app
from PIL import Image as PILImage, ImageDraw, ImageOps
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from .links import link_uri, split_urls
from reportlab.platypus import (BaseDocTemplate, Frame, FrameBreak, HRFlowable, Image, KeepTogether, NextPageTemplate,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)
W, H = A4
LABEL_W = 30 * mm
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
THEMES = {
    "classic": NS(font="Serif", bold="Serif-Bold", size=10, ink="#1b1f27", muted="#555555", rule="#222222", h2="#1b1f27", h2size=10.5, caps=True, rw=0.6, gap=9, sep=", ", labelcol=False, mx=14 * mm, my=14 * mm),
    "modern": NS(font="Sans", bold="Sans-Bold", size=9.5, ink="#1b1f27", muted="#4b5563", rule="#1e2a4f", h2="#1e2a4f", h2size=10.5, caps=False, rw=1.2, gap=9, sep=", ", labelcol=False, mx=14 * mm, my=14 * mm),
    "compact": NS(font="Sans", bold="Sans-Bold", size=8.3, ink="#1b1f27", muted="#555555", rule="#bbbbbb", h2="#3730a3", h2size=7.5, caps=True, rw=0.5, gap=4, sep=" · ", labelcol=True, mx=12 * mm, my=11 * mm),
}
_ready = False
def _fonts():
    global _ready
    if _ready: return
    for name, file in (("Sans", "DejaVuSans"), ("Sans-Bold", "DejaVuSans-Bold"), ("Serif", "DejaVuSerif"), ("Serif-Bold", "DejaVuSerif-Bold")):
        pdfmetrics.registerFont(TTFont(name, os.path.join(FONT_DIR, file + ".ttf")))
    for fam in ("Sans", "Serif"):
        pdfmetrics.registerFontFamily(fam, normal=fam, bold=fam + "-Bold", italic=fam, boldItalic=fam + "-Bold")
    _ready = True
def esc(s): return escape(s or "").replace("\n", "<br/>")
def anchor(uri, markup, color): return '<a href="%s" color="%s">%s</a>' % (escape(uri, {'"': "&quot;"}), color, markup)
def rich(text, color):
    """Escaped text in which http(s) URLs are clickable."""
    return "".join(anchor(uri, esc(chunk), color) if uri else esc(chunk) for chunk, uri in split_urls(text))
def item(value, slot, color):
    uri = link_uri(value, slot)
    return anchor(uri, esc(value), color) if uri else esc(value)
def cert_line(c, color):
    uri = link_uri(c.url, "url") if c.url else None
    name = "<b>%s</b>" % esc(c.name)
    return (anchor(uri, name, color) if uri else name) + (", " + rich(c.issuer, color) if c.issuer else "")
def photo(r, size, circle):
    """Square-cropped photo flowable, or None (no photo, missing file or unreadable image)."""
    try:
        if not r.photo: return None
        path = os.path.join(current_app.config["UPLOAD_DIR"], "resumes", os.path.basename(r.photo))
        if not os.path.isfile(path): return None
        im = ImageOps.exif_transpose(PILImage.open(path)).convert("RGBA" if circle else "RGB")
        side = min(im.size); left, top = (im.width - side) // 2, (im.height - side) // 2
        im = im.crop((left, top, left + side, top + side)).resize((360, 360), PILImage.LANCZOS)
        buf = io.BytesIO()
        if circle:
            mask = PILImage.new("L", (360, 360), 0); ImageDraw.Draw(mask).ellipse((0, 0, 359, 359), fill=255); im.putalpha(mask); im.save(buf, "PNG")
        else:
            im.save(buf, "JPEG", quality=90)
        buf.seek(0)
        return Image(buf, width=size, height=size)
    except Exception:
        return None
def para(txt, th, size=None, bold=False, color=None, align=0, after=0):
    size = size or th.size
    return Paragraph(txt, ParagraphStyle("p", fontName=th.bold if bold else th.font, fontSize=size, leading=size * 1.4,
                                         textColor=colors.HexColor(color or th.ink), alignment=align, spaceAfter=after))
def bare(extra=()):
    return TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP"), *extra])
def entry(th, w, title, when="", sub="", body="", when_link=False):
    out = []
    if when:
        row = Table([[para(esc(title), th, bold=True), para(item(when, "url", th.muted) if when_link else esc(when), th, size=th.size - 1, color=th.muted, align=TA_RIGHT)]], colWidths=[w * 0.6, w * 0.4])
        row.setStyle(bare()); out.append(row)
    else:
        out.append(para(esc(title), th, bold=True))
    if sub: out.append(para(esc(sub), th, color=th.muted))
    if body: out.append(para(rich(body, th.ink), th))
    return out + [Spacer(1, 4)]
def section(th, w, title, entries):
    if not entries: return []
    if th.labelcol:
        lw = LABEL_W
        rows = [[para(esc(title.upper()), th, size=th.h2size, bold=True, color=th.h2) if i == 0 else "", e] for i, e in enumerate(entries)]
        tb = Table(rows, colWidths=[lw, w - lw])
        tb.setStyle(bare([("LINEABOVE", (0, 0), (-1, 0), th.rw, colors.HexColor(th.rule)), ("TOPPADDING", (0, 0), (-1, 0), 4)]))
        return [Spacer(1, th.gap), tb]
    head = [Spacer(1, th.gap), para(esc(title.upper() if th.caps else title), th, size=th.h2size, bold=True, color=th.h2),
            HRFlowable(width="100%", thickness=th.rw, color=colors.HexColor(th.rule), spaceBefore=1, spaceAfter=5)]
    return [KeepTogether(head + entries[0])] + [KeepTogether(e) for e in entries[1:]]
def contact(r, color):
    out = [item(r.email, "email", color)] if r.email else []
    if r.phone: out.append(item(r.phone, "phone", color))
    if r.location: out.append(esc(r.location))
    return out + [item(l.strip(), "link", color) for l in (r.links or "").splitlines() if l.strip()]
def blocks(r, th, w):
    one = lambda txt: [[para(txt, th)]]
    return {
        "Summary": one(rich(r.summary, th.ink)) if r.summary else [],
        "Experience": [entry(th, w, e.role, e.years, e.company, e.description) for e in r.experience],
        "Education": [entry(th, w, e.degree, e.years, e.school) for e in r.education],
        "Projects": [entry(th, w, p.name, p.url, "", p.description, when_link=True) for p in r.projects],
        "Skills": one(esc(th.sep.join(s.name for s in r.skills))) if r.skills else [],
        "Certifications": [[para(cert_line(c, th.ink), th)] for c in r.certifications],
        "Achievements": [[para("•  " + rich(a.text, th.ink), th)] for a in r.achievements],
    }
def flow(r, th, w, order):
    b = blocks(r, th, w - LABEL_W if th.labelcol else w); out = []
    for title in order: out += section(th, w, title, b[title])
    return out
def build_pdf(r):
    _fonts()
    kind = r.template if r.template in THEMES else "classic"; th = THEMES[kind]; name = r.full_name or r.title or "Resume"
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=A4, title=name, author=r.full_name or "", leftMargin=th.mx, rightMargin=th.mx, topMargin=th.my, bottomMargin=th.my)
    frame = lambda id, x, w: Frame(x, th.my, w, H - 2 * th.my, id=id, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    if kind == "classic":
        w = W - 2 * th.mx
        head = [para(esc(name), th, size=22, bold=True, align=TA_CENTER)]
        if r.headline: head.append(para(esc(r.headline), th, size=11, color=th.muted, align=TA_CENTER))
        head.append(para("  |  ".join(contact(r, th.ink)), th, size=9, align=TA_CENTER))
        img = photo(r, 28 * mm, False)
        if img:
            img.hAlign = "RIGHT"
            story = [Table([["", head, img]], colWidths=[28 * mm, w - 56 * mm, 28 * mm])]
            story[0].setStyle(bare([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (1, 0), (1, 0), 4 * mm), ("RIGHTPADDING", (1, 0), (1, 0), 4 * mm)]))
        else:
            story = head
        story += [Spacer(1, 4), HRFlowable(width="100%", thickness=1.4, color=colors.HexColor("#222222"))]
        story += flow(r, th, w, ["Summary", "Experience", "Education", "Projects", "Skills", "Certifications", "Achievements"])
        doc.addPageTemplates([PageTemplate("p", [frame("f", th.mx, w)])])
    elif kind == "compact":
        w = W - 2 * th.mx
        left = [para(esc(name), th, size=16, bold=True)] + ([para(esc(r.headline), th, size=9, color=th.muted)] if r.headline else [])
        right = [para(c, th, size=7.8, align=TA_RIGHT) for c in contact(r, th.ink)]
        img = photo(r, 18 * mm, False)
        if img:
            img.hAlign = "LEFT"; rest = w - 28 * mm
            header = Table([[img, left, right]], colWidths=[28 * mm, rest * 0.55, rest * 0.45])
        else:
            header = Table([[left, right]], colWidths=[w * 0.55, w * 0.45])
        header.setStyle(bare([("VALIGN", (0, 0), (-1, -1), "MIDDLE") if img else ("VALIGN", (0, 0), (-1, -1), "TOP"), ("RIGHTPADDING", (0, 0), (0, 0), 0) if img else ("RIGHTPADDING", (0, 0), (0, 0), 8), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef0ff")), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story = [header] + flow(r, th, w, ["Summary", "Skills", "Experience", "Projects", "Education", "Certifications", "Achievements"])
        doc.addPageTemplates([PageTemplate("p", [frame("f", th.mx, w)])])
    else:
        sw, mx = 44 * mm, 68 * mm; mw = W - mx - th.mx
        side_th = NS(**{**vars(th), "ink": "#eceeff", "size": 8.8})
        img = photo(r, 34 * mm, True)
        if img: img.hAlign = "LEFT"
        side = ([img, Spacer(1, 10)] if img else []) + [para(c, side_th, after=3) for c in contact(r, "#eceeff")]
        for title, items in (("Skills", [esc(s.name) for s in r.skills]), ("Certifications", [cert_line(c, "#eceeff") for c in r.certifications])):
            if items:
                side += [Spacer(1, 12), para(title, side_th, size=10, bold=True, color="#b9c2ff"), HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#3d4a7d"), spaceBefore=1, spaceAfter=4)]
                side += [para(i, side_th, after=2) for i in items]
        main = [para(esc(name), th, size=24, bold=True, color="#1e2a4f")]
        if r.headline: main.append(para(esc(r.headline), th, size=11.5, color=th.muted))
        main += flow(r, th, mw, ["Summary", "Experience", "Projects", "Education", "Achievements"])
        def bg(c, d):
            c.saveState(); c.setFillColor(colors.HexColor("#1e2a4f")); c.rect(0, 0, 62 * mm, H, fill=1, stroke=0); c.restoreState()
        doc.addPageTemplates([PageTemplate("first", [frame("s", th.mx, sw), frame("m", mx, mw)], onPage=bg), PageTemplate("later", [frame("m2", mx, mw)], onPage=bg)])
        story = side + [FrameBreak(), NextPageTemplate("later")] + main
    doc.build(story)
    return buf.getvalue()
