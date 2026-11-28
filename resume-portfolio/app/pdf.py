"""Resume PDF export (ReportLab, pure Python). Renders the shared document model from app/layout.py.
Single column, text-based, no images. Fits one page by tightening spacing first, then font size down to a readable minimum."""
import io, math, os
from types import SimpleNamespace as NS
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, HRFlowable, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle
W, H = A4
FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
THEMES = {   # distinct identities, all single column and text-only
    "classic": NS(font="Serif", bold="Serif-Bold", size=10, minsize=8.8, ink="#111111", muted="#444444", accent="#1b365d", rule="#1b365d", name="#1b365d", title="#111111", label="#1b365d", mx=16 * mm, my=14 * mm),
    "modern": NS(font="Sans", bold="Sans-Bold", size=9.6, minsize=8.5, ink="#1b1f27", muted="#4b5563", accent="#0d6e6e", rule="#d3d9e0", name="#0d6e6e", title="#0d6e6e", label="#0d6e6e", mx=16 * mm, my=14 * mm),
    "compact": NS(font="Sans", bold="Sans-Bold", size=8.8, minsize=8.0, ink="#23272e", muted="#4b5563", accent="#4a6fa5", rule="#b9c7dc", name="#23272e", title="#23272e", label="#4a6fa5", mx=13 * mm, my=11 * mm),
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
    from .links import split_urls
    return "".join(anchor(uri, esc(chunk), color) if uri else esc(chunk) for chunk, uri in split_urls(text))
def link(item, color): return anchor(item["uri"], esc(item["text"]), color) if item.get("uri") else esc(item["text"])
class Ctx:
    def __init__(self, th, fs, sp, width): self.th, self.fs, self.sp, self.w = th, fs, sp, width
    def t(self, txt): return '<font color="%s"><b>%s</b></font>' % (self.th.title, txt)
    def lab(self, txt): return '<font color="%s"><b>%s</b></font>' % (self.th.label, esc(txt))
    def p(self, txt, size=None, bold=False, color=None, align=0, after=0, left=0, bullet=None):
        sz = (size or self.th.size) * self.fs
        st = ParagraphStyle("p", fontName=self.th.bold if bold else self.th.font, fontSize=sz, leading=sz * 1.3, textColor=colors.HexColor(color or self.th.ink),
                            alignment=align, spaceAfter=after * self.sp, leftIndent=left, bulletIndent=left - 9 if left else 0, bulletFontName=self.th.font, bulletFontSize=sz)
        return Paragraph(txt, st, bulletText=bullet)
def bare(extra=()):
    return TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("VALIGN", (0, 0), (-1, -1), "TOP"), *extra])
def with_date(c, left, when):
    """Title block on the left, date right-aligned in a column sized to the date text, so they can neither overlap nor wrap oddly."""
    if not when: return left
    sz = c.th.size * c.fs
    dw = min(pdfmetrics.stringWidth(when, c.th.font, sz) + 10, c.w * 0.42)
    t = Table([[left, c.p(esc(when), color=c.th.muted, align=TA_RIGHT)]], colWidths=[c.w - dw, dw]); t.setStyle(bare()); return [t]
def bullet_list(c, items):
    return [c.p(rich(b, c.th.ink), left=11, bullet="\u2022") for b in items]
def entry_edu(c, e):
    title = e["title"] or e["org"]; org = e["org"] if e["title"] else ""
    sub = " | ".join(x for x in (esc(org), esc(e["score"])) if x)
    if c.kind == "compact":          # one efficient row: qualification | institution | score ........ date
        return with_date(c, [c.p(c.t(esc(title)) + (" | " + sub if sub else ""))], e["when"]) + [Spacer(1, 2 * c.sp)]
    left = [c.p(c.t(esc(title)))] + ([c.p(sub, color=c.th.muted)] if sub else [])
    return with_date(c, left, e["when"]) + [Spacer(1, 3 * c.sp)]
def entry_exp(c, e):
    line = c.t(esc(e["title"])) + (" | " + esc(e["org"]) if e["org"] else "")
    return with_date(c, [c.p(line)], e["when"]) + bullet_list(c, e["bullets"]) + [Spacer(1, (2 if c.kind == "compact" else 3) * c.sp)]
def entry_proj(c, e):
    out = [c.p(c.t(esc(e["title"])) + (" | Tech Stack: " + esc(e["tech"]) if e["tech"] else ""))]
    if e["links"]: out.append(c.p(" | ".join("%s: %s" % (l["label"], link(l, c.th.muted)) for l in e["links"]), size=c.th.size - 0.6, color=c.th.muted))
    return out + bullet_list(c, e["bullets"]) + [Spacer(1, (2 if c.kind == "compact" else 3) * c.sp)]
def section_body(c, s):
    k = s["key"]
    if k == "objective": return [[c.p(rich(s["text"], c.th.ink))]]
    if k == "education": return [entry_edu(c, e) for e in s["entries"]]
    if k == "experience": return [entry_exp(c, e) for e in s["entries"]]
    if k == "projects": return [entry_proj(c, e) for e in s["entries"]]
    if k == "skills": return [[c.p((c.lab(l["label"] + ":") + " " if l["label"] else "") + esc(", ".join(l["names"])))] for l in s["lines"]]
    out = []
    if s["certs"]:
        parts = []
        for x in s["certs"]:
            nm = anchor(x["uri"], esc(x["name"]), c.th.ink) if x["uri"] else esc(x["name"])
            parts.append(nm + (" (%s)" % rich(x["issuer"], c.th.ink) if x["issuer"] else ""))
        out.append([c.p(c.lab("Certifications:") + " " + "; ".join(parts))])
    if s["achievements"]: out.append([c.p(c.lab("Achievements and Leadership:"))] + bullet_list(c, s["achievements"]))
    return out
def heading(c, title):
    th = c.th; gap = {"classic": 9, "modern": 10, "compact": 5.5}[c.kind] * c.sp
    if c.kind == "classic":
        return [Spacer(1, gap), c.p(esc(title.upper()), size=10.5, bold=True, color=th.accent), HRFlowable(width="100%", thickness=0.9, color=colors.HexColor(th.rule), spaceBefore=1, spaceAfter=4 * c.sp)]
    if c.kind == "modern":      # two-tone rule: short teal accent, then a light line (a plain flowable, no positioning)
        bar = Table([["", ""]], colWidths=[28, c.w - 28], rowHeights=[1.5])
        bar.setStyle(bare([("BACKGROUND", (0, 0), (0, 0), colors.HexColor(th.accent)), ("BACKGROUND", (1, 0), (1, 0), colors.HexColor(th.rule))]))
        return [Spacer(1, gap), c.p(esc(title), size=11, bold=True, color=th.accent), Spacer(1, 1.5), bar, Spacer(1, 4 * c.sp)]
    return [Spacer(1, gap), c.p(esc(title.upper()), size=8.4, bold=True, color=th.accent), HRFlowable(width="100%", thickness=0.5, color=colors.HexColor(th.rule), spaceBefore=0.5, spaceAfter=2.5 * c.sp)]
def header(c, doc):
    th, name = c.th, esc(doc["name"])
    groups = list(dict.fromkeys(i.get("group") for i in doc["contact"]))
    rows = [" | ".join(link(i, th.ink) for i in doc["contact"] if i.get("group") == g) for g in groups]    # contact details, then profile links (3 per line), so no item splits across lines
    def contact(size, align=0, after=0): rows_ = [x for x in rows if x]; return [c.p(x, size=size, align=align, after=after if k == len(rows_) - 1 else 0) for k, x in enumerate(rows_)]
    if c.kind == "classic":
        out = [c.p(name, size=22, bold=True, color=th.name, align=TA_CENTER)]
        if doc["headline"]: out.append(c.p(esc(doc["headline"]), size=10.5, color=th.muted, align=TA_CENTER, after=1))
        return out + contact(9, TA_CENTER, 3) + [HRFlowable(width="100%", thickness=1.6, color=colors.HexColor(th.rule))]
    if c.kind == "modern":
        out = [c.p(name, size=23, bold=True, color=th.name)]
        if doc["headline"]: out.append(c.p(esc(doc["headline"]), size=10.5, color=th.muted, after=1))
        return out + contact(9, 0, 2)
    out = [c.p(name, size=16, bold=True, color=th.name)]
    if doc["headline"]: out.append(c.p(esc(doc["headline"]), size=9, color=th.label, after=0))
    return out + contact(8.3, 0, 1)
def story(doc, th, fs, sp, keep=True):
    c = Ctx(th, fs, sp, W - 2 * th.mx); c.kind = doc["template"]
    parts = [("", "", header(c, doc))]
    for s in doc["sections"]:
        blocks = section_body(c, s); head = heading(c, s["title"]); first, rest = blocks[0], blocks[1:]
        fl = [KeepTogether(head + first)] + [KeepTogether(b) for b in rest] if keep else head + first + [f for b in rest for f in b]
        parts.append((s["key"], s["title"], fl))
    return c, parts
# (font scale, spacing scale): tighten spacing first, shrink text last
STEPS = [(1, 1), (1, .8), (1, .65), (.97, .6), (.94, .55), (.91, .5), (0, .45)]
def _try(doc, th, fs, sp):
    c, parts = story(doc, th, fs, sp)
    buf = io.BytesIO()
    d = BaseDocTemplate(buf, pagesize=A4, title=(doc["name"] + " - Resume").strip(" -"), author=doc["name"], subject=doc["template"] + " template", creator="Folio",
                        leftMargin=th.mx, rightMargin=th.mx, topMargin=th.my, bottomMargin=th.my)
    d.addPageTemplates([PageTemplate("p", [Frame(th.mx, th.my, c.w, H - 2 * th.my, id="f", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)])])
    flat = [f for _, _, fl in parts for f in fl]
    d.build(list(flat))
    _, plain = story(doc, th, fs, sp, keep=False)          # fresh, unwrapped copy used only for measuring
    heights = [(t, sum(f.wrap(c.w, 10 ** 6)[1] for f in fl)) for k, t, fl in plain if k]
    total = sum(h for _, h in heights) + sum(f.wrap(c.w, 10 ** 6)[1] for f in plain[0][2])
    return buf.getvalue(), d.page, heights, total, H - 2 * th.my
def render(doc):
    """(pdf_bytes, fit) where fit describes what was needed to fit the page."""
    _fonts(); th = THEMES[doc["template"]]; floor = th.minsize / th.size; res = None; seen = set()
    for fs, sp in STEPS:
        fs = max(fs, floor) if fs else floor
        if (fs, sp) in seen: continue
        seen.add((fs, sp)); res = _try(doc, th, fs, sp) + (fs, sp)
        if res[1] == 1: break
    data, pages, heights, total, frame_h, fs, sp = res
    lead = th.size * fs * 1.3
    return data, {"pages": pages, "fs": round(fs, 3), "sp": sp, "font": round(th.size * fs, 2), "min_font": th.minsize, "fill": round(total / frame_h, 3),
                  "overflow_lines": max(0, math.ceil((total - frame_h) / lead)), "longest": [t for t, _ in sorted(heights, key=lambda x: -x[1])[:2]]}
