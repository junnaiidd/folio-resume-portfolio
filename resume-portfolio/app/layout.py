"""One shared, template-aware document model. Both the HTML preview and the ReportLab PDF render this
structure, so section order, headings, entries, dates and links cannot drift apart."""
import re
from urllib.parse import urlparse
from .links import link_uri
TEMPLATES = ("classic", "modern", "compact")
# Section order and headings follow the university handbook (Template 1 = classic, 2 = modern, 3 = compact).
PROFILES = {
    "classic": [("objective", "Career Objective"), ("education", "Education"), ("skills", "Technical Skills"),
                ("projects", "Academic and Technical Projects"), ("experience", "Internship / Industrial Training"),
                ("extras", "Certifications, Coding Profiles and Achievements")],
    "modern": [("objective", "Professional Summary"), ("skills", "Technical Stack"), ("education", "Education"),
               ("experience", "Internship Experience"), ("projects", "Key Engineering Projects"),
               ("extras", "Coding Profiles, Certifications and Leadership")],
    "compact": [("objective", "Career Objective"), ("education", "Academic Credentials"),
                ("skills", "Technical Competencies and Core Domain Subjects"), ("projects", "Analytical and Domain Projects"),
                ("experience", "Internships and Training"), ("extras", "Certifications and Co-curricular Activities")],
}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
PRESENT = re.compile(r"\b(present|current|currently|ongoing|till date|to date|now)\b", re.I)
POINT = re.compile(r"(?:\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s*)?\b((?:19|20)\d{2})\b", re.I)
SHORT_END = re.compile(r"\b((?:19|20)\d{2})\s*(?:-|\u2013|\u2014|to)\s*(\d{2})(?!\d)")
NEWEST = 9999 * 13
def date_key(text):
    """(end, start) as comparable numbers; larger is newer. 'Present'/'ongoing' is newest, missing dates sort last."""
    t = text or ""
    pts = [int(m.group(2)) * 13 + MONTHS.get((m.group(1) or "")[:3].lower(), 0) for m in POINT.finditer(t)]
    short = SHORT_END.search(t)
    if short: pts.append((int(short.group(1)) // 100 * 100 + int(short.group(2))) * 13)
    if PRESENT.search(t): return (NEWEST, pts[0] if pts else 0)
    if not pts: return (-1, -1)
    return (pts[-1], pts[0])
def display_url(text):
    """Visible form of a URL: no scheme, no trailing slash. The link target keeps the full URL."""
    s = (text or "").strip()
    return re.sub(r"^https?://", "", s, flags=re.I).rstrip("/") if re.match(r"^https?://", s, re.I) else s
KNOWN_SITES = {"github.com": "GitHub", "linkedin.com": "LinkedIn", "leetcode.com": "LeetCode", "hackerrank.com": "HackerRank", "geeksforgeeks.org": "GeeksforGeeks",
               "codechef.com": "CodeChef", "codeforces.com": "Codeforces", "kaggle.com": "Kaggle", "hackerearth.com": "HackerEarth"}
def link_label(line, uri):
    """Readable header text for a profile link ('GitHub: handle'); unknown sites keep a scheme-free short URL. The target stays the full URL."""
    p = urlparse(uri); host = (p.hostname or "").lower(); host = host[4:] if host.startswith("www.") else host
    segs = [x for x in p.path.split("/") if x]
    for dom, label in KNOWN_SITES.items():
        if host == dom or host.endswith("." + dom):
            if dom == "github.com": handle = segs[0] if segs else ""
            elif dom == "linkedin.com" and "in" in segs[:-1]: handle = segs[segs.index("in") + 1]
            else: handle = segs[-1] if segs else ""
            handle = handle.lstrip("@")
            return f"{label}: {handle}" if handle else label
    return display_url(line)
STREET = re.compile(r"\b(?:road|rd|street|st|nagar|layout|block|cross|main|floor|apt|apartment|flat|house|door|plot|sector|phase|colony|near|opp|opposite|lane|avenue|ave|extension|ext|stage|po|post)\b|#|\d", re.I)
PLACE = re.compile(r"^[A-Za-z][A-Za-z .'\-]{0,38}$")
def safe_location(text):
    """'City' or 'City, State' only (handbook: no full residential address). Anything that looks like more is not shown;
    the address is never parsed or guessed at, and the stored value is left untouched."""
    s = " ".join((text or "").split())
    if not s: return None
    parts = [x.strip() for x in s.split(",")]
    if len(parts) > 2 or any(not PLACE.match(x) for x in parts) or STREET.search(s): return None
    return ", ".join(parts)
def fmt_dates(text):
    """ASCII hyphen with single spaces between full years / month-years / Present: '2022-2026' -> '2022 - 2026'."""
    s = re.sub(r"[\u2013\u2014]", "-", " ".join((text or "").split()))
    return re.sub(r"(?<=\d{4})\s*-\s*(?=\d{4}\b|[A-Za-z])", " - ", s)
def fmt_score(text):
    """A bare 8.6 becomes 'CGPA: 8.6 / 10' and a bare 88 becomes '88%'. Labelled values are kept exactly as typed; nothing is invented."""
    s = (text or "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", s)
    if m: return f"CGPA: {m.group(1)} / {m.group(2)}"
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,2})?", s):
        v = float(s)
        if 4 < v <= 10: return f"CGPA: {s} / 10"
        if 10 < v <= 100: return f"{s}%"
        if 0 < v <= 4: return f"CGPA: {s}"
    return s
def bullets(text):
    out = [re.sub(r"^\s*[-\u2022*\u00b7\u2013]+\s*", "", ln).strip() for ln in (text or "").replace("\r", "").split("\n")]
    return [b for b in out if b]
def mentions(term, text):
    return bool(term and re.search(r"(?<![\w+#.])" + re.escape(term.casefold()) + r"(?![\w+#])", text))
def contact_items(r):
    out = []
    if r.email: out.append({"text": r.email, "uri": link_uri(r.email, "email"), "group": "basic"})
    if r.phone: out.append({"text": r.phone, "uri": link_uri(r.phone, "phone"), "group": "basic"})
    place = safe_location(r.location)
    if place: out.append({"text": place, "uri": None, "group": "basic"})
    n = 0
    for line in (r.links or "").replace("\r", "").split("\n"):
        line = line.strip()
        if not line: continue
        uri = link_uri(line, "link")
        out.append({"text": link_label(line, uri) if uri and uri.startswith("http") else display_url(line), "uri": uri, "group": f"links{n // 3}"})   # at most 3 profile links per header line
        n += 1
    return out
def build(r, template=None):
    """Document model for resume r. An unknown or missing template value falls back to classic; nothing else does."""
    t = template or r.template
    t = t if t in PROFILES else "classic"
    jd = ((r.target_role or "") + " " + (r.job_description or "")).casefold()
    edu = sorted(r.education, key=lambda e: date_key(e.years), reverse=True)        # stable: ties keep entered order
    exp = sorted(r.experience, key=lambda e: date_key(e.years), reverse=True)
    groups = {}
    for s in r.skills: groups.setdefault(s.grp or "", []).append(s.name)
    lines = [{"label": g, "names": sorted(names, key=lambda n: not mentions(n, jd))} for g, names in groups.items()]
    if jd.strip(): lines.sort(key=lambda l: -sum(mentions(n, jd) for n in l["names"]))   # reorders only; never adds a skill
    data = {
        "objective": {"text": " ".join((r.summary or "").split())} if (r.summary or "").strip() else None,
        "education": {"entries": [{"title": e.degree, "org": e.school, "when": fmt_dates(e.years), "score": fmt_score(e.score)} for e in edu if (e.degree or "").strip() or (e.school or "").strip()]} if any((e.degree or "").strip() or (e.school or "").strip() for e in edu) else None,
        "skills": {"lines": lines} if lines else None,
        "projects": {"entries": [{"title": p.name, "tech": p.tech or "", "bullets": bullets(p.description),
                                  "links": [l for l in ({"label": "GitHub", "text": display_url(p.repo_url), "uri": link_uri(p.repo_url, "url")},
                                                         {"label": "Live", "text": display_url(p.url), "uri": link_uri(p.url, "url")}) if l["uri"]]}
                                 for p in r.projects]} if r.projects else None,
        "experience": {"entries": [{"title": e.role, "org": e.company, "when": fmt_dates(e.years), "bullets": bullets(e.description)} for e in exp]} if exp else None,
        "extras": ({"certs": [{"name": c.name, "issuer": c.issuer or "", "uri": link_uri(c.url, "url") if c.url else None} for c in r.certifications],
                    "achievements": [a.text for a in r.achievements if (a.text or "").strip()]} if (r.certifications or r.achievements) else None),
    }
    sections = [{"key": k, "title": title, **data[k]} for k, title in PROFILES[t] if data.get(k)]
    return {"template": t, "title": r.title or "", "name": r.full_name or r.title or "", "headline": r.headline or "",
            "contact": contact_items(r), "sections": sections}
# ---- template recommendation (a suggestion only; the user always chooses)
ROLE_WORDS = {"compact": ("analyst", "analytics", "data", "qa", "quality", "test", "automation", "core", "domain", "mechanical", "electrical", "electronics", "civil"),
              "modern": ("full-stack", "full stack", "fullstack", "backend", "back-end", "frontend", "front-end", "product", "startup", "devops", "developer"),
              "classic": ("graduate engineer", "trainee", "software engineer", "it services", "systems")}
LABEL = {"classic": "Classic (general engineering / software roles)", "modern": "Modern (developer and product roles)", "compact": "Compact (data, analytics and core engineering roles)"}
def recommend(r):
    role = ((r.target_role or "") + " " + (r.headline or "")).casefold()
    score = {t: 3 * sum(mentions(w, role) for w in words) for t, words in ROLE_WORDS.items()}
    names = " ".join(s.name for s in r.skills).casefold()
    if sum(mentions(w, names) for w in ("sql", "power bi", "tableau", "excel", "pandas", "selenium", "jira")) >= 2: score["compact"] += 1
    if any(p.repo_url for p in r.projects) or r.experience: score["modern"] += 1
    best = max(score, key=lambda k: (score[k], k == "classic"))
    why = "based on your target role" if score[best] >= 3 else "as the safest general-purpose format"
    return {"template": best, "label": LABEL[best], "why": why}
