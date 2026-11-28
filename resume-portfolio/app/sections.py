import re
from .models import Education, Experience, Skill, Project, Certification
def safe_url(u):
    u = (u or "").strip()[:300]
    if not u: return ""
    if re.match(r"^[a-z][a-z0-9+.-]*:", u, re.I) and not re.match(r"^https?://", u, re.I): return ""
    return u if re.match(r"^https?://", u, re.I) else "https://" + u
def t(x, n=200): return (x or "").strip()[:n]
def rows(f, *names):
    cols = [f.getlist(n) for n in names]
    n = max(map(len, cols))
    cols = [c + [""] * (n - len(c)) for c in cols]
    return [r for r in zip(*cols) if any(x.strip() for x in r)]
def parse_skills(f):
    """[(name, group)] from the 'skills' text ("Label: a, b" lines or a plain comma list) and any skill_name rows.
    Trims, drops empties, de-duplicates case-insensitively keeping the first spelling and order."""
    seen, out = set(), []
    def add(name, group):
        n = t(name, 80)
        if n and n.casefold() not in seen: seen.add(n.casefold()); out.append((n, t(group, 80)))
    for line in f.get("skills", "").splitlines():
        m = re.match(r"^\s*([^:,\n]{1,60}?)\s*:\s*(.*)$", line)
        group, body = (m.group(1), m.group(2)) if m else ("", line)
        for name in body.split(","): add(name, group)
    for chunk in f.getlist("skill_name"):
        for name in chunk.split(","): add(name, "")
    return out
def unique(items, key):
    seen, out = set(), []
    for it in items:
        k = key(it)
        if k not in seen: seen.add(k); out.append(it)
    return out
def apply_sections(o, f):
    o.education = unique([Education(school=t(a), degree=t(b), years=t(c, 40), score=t(d, 40)) for a, b, c, d in rows(f, "edu_school", "edu_degree", "edu_years", "edu_score")], lambda e: (e.school.casefold(), e.degree.casefold(), e.years.casefold()))
    o.experience = [Experience(company=t(a), role=t(b), years=t(c, 40), description=t(d, 2000)) for a, b, c, d in rows(f, "exp_company", "exp_role", "exp_years", "exp_desc")]
    o.projects = [Project(name=t(a), description=t(b, 2000), tech=t(c, 300), repo_url=safe_url(d), url=safe_url(e)) for a, b, c, d, e in rows(f, "proj_name", "proj_desc", "proj_tech", "proj_repo", "proj_url")]
    o.certifications = [Certification(name=t(a), issuer=t(b), url=safe_url(c)) for a, b, c in rows(f, "cert_name", "cert_issuer", "cert_url")]
    o.skills = [Skill(name=n, grp=g) for n, g in parse_skills(f)]
def skills_text(skills):
    """Editor text for stored skills: one 'Label: a, b' line per group, plain comma list for ungrouped skills."""
    groups = {}
    for s in skills: groups.setdefault(s.grp or "", []).append(s.name)
    return "\n".join((f"{g}: " if g else "") + ", ".join(names) for g, names in groups.items())
