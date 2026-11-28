"""Resume PDF export. Pure Python (ReportLab): no system libraries, works on Windows, Docker and Render."""
import io, os
from types import SimpleNamespace as NS
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, FrameBreak, HRFlowable, KeepTogether, NextPageTemplate,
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
def para(txt, th, size=None, bold=False, color=None, align=0, after=0):
    size = size or th.size
    return Paragraph(txt, ParagraphStyle("p", fontName=th.bold if bold else th.font, fontSize=size, leading=size * 1.4,
                                         textColor=colors.HexColor(color or th.ink), alignment=align, spaceAfter=after))
def bare(extra=()):
    return TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP"), *extra])
def entry(th, w, title, when="", sub="", body=""):
    out = []
    if when:
        row = Table([[para(esc(title), th, bold=True), para(esc(when), th, size=th.size - 1, color=th.muted, align=TA_RIGHT)]], colWidths=[w * 0.6, w * 0.4])
        row.setStyle(bare()); out.append(row)
    else:
        out.append(para(esc(title), th, bold=True))
    if sub: out.append(para(esc(sub), th, color=th.muted))
    if body: out.append(para(esc(body), th))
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
def contact(r):
    return [v for v in (r.email, r.phone, r.location) if v] + [l.strip() for l in (r.links or "").splitlines() if l.strip()]
def blocks(r, th, w):
    one = lambda txt: [[para(txt, th)]]
    return {
        "Summary": one(esc(r.summary)) if r.summary else [],
        "Experience": [entry(th, w, e.role, e.years, e.company, e.description) for e in r.experience],
        "Education": [entry(th, w, e.degree, e.years, e.school) for e in r.education],
        "Projects": [entry(th, w, p.name, p.url, "", p.description) for p in r.projects],
        "Skills": one(esc(th.sep.join(s.name for s in r.skills))) if r.skills else [],
        "Certifications": [[para("<b>%s</b>%s" % (esc(c.name), ", " + esc(c.issuer) if c.issuer else ""), th)] for c in r.certifications],
        "Achievements": [[para("•  " + esc(a.text), th)] for a in r.achievements],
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
        story = [para(esc(name), th, size=22, bold=True, align=TA_CENTER)]
        if r.headline: story.append(para(esc(r.headline), th, size=11, color=th.muted, align=TA_CENTER))
        story += [para(esc("  |  ".join(contact(r))), th, size=9, align=TA_CENTER), Spacer(1, 4), HRFlowable(width="100%", thickness=1.4, color=colors.HexColor("#222222"))]
        story += flow(r, th, w, ["Summary", "Experience", "Education", "Projects", "Skills", "Certifications", "Achievements"])
        doc.addPageTemplates([PageTemplate("p", [frame("f", th.mx, w)])])
    elif kind == "compact":
        w = W - 2 * th.mx
        left = [para(esc(name), th, size=16, bold=True)] + ([para(esc(r.headline), th, size=9, color=th.muted)] if r.headline else [])
        header = Table([[left, [para(esc(c), th, size=7.8, align=TA_RIGHT) for c in contact(r)]]], colWidths=[w * 0.55, w * 0.45])
        header.setStyle(bare([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eef0ff")), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        story = [header] + flow(r, th, w, ["Summary", "Skills", "Experience", "Projects", "Education", "Certifications", "Achievements"])
        doc.addPageTemplates([PageTemplate("p", [frame("f", th.mx, w)])])
    else:
        sw, mx = 44 * mm, 68 * mm; mw = W - mx - th.mx
        side_th = NS(**{**vars(th), "ink": "#eceeff", "size": 8.8})
        side = [para(esc(c), side_th, after=3) for c in contact(r)]
        for title, items in (("Skills", [s.name for s in r.skills]), ("Certifications", [c.name + (", " + c.issuer if c.issuer else "") for c in r.certifications])):
            if items:
                side += [Spacer(1, 12), para(title, side_th, size=10, bold=True, color="#b9c2ff"), HRFlowable(width="100%", thickness=0.8, color=colors.HexColor("#3d4a7d"), spaceBefore=1, spaceAfter=4)]
                side += [para(esc(i), side_th, after=2) for i in items]
        main = [para(esc(name), th, size=24, bold=True, color="#1e2a4f")]
        if r.headline: main.append(para(esc(r.headline), th, size=11.5, color=th.muted))
        main += flow(r, th, mw, ["Summary", "Experience", "Projects", "Education", "Achievements"])
        def bg(c, d):
            c.saveState(); c.setFillColor(colors.HexColor("#1e2a4f")); c.rect(0, 0, 62 * mm, H, fill=1, stroke=0); c.restoreState()
        doc.addPageTemplates([PageTemplate("first", [frame("s", th.mx, sw), frame("m", mx, mw)], onPage=bg), PageTemplate("later", [frame("m2", mx, mw)], onPage=bg)])
        story = side + [FrameBreak(), NextPageTemplate("later")] + main
    doc.build(story)
    return buf.getvalue()
