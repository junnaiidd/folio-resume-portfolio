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
def apply_sections(o, f):
    o.education = [Education(school=t(a), degree=t(b), years=t(c, 40)) for a, b, c in rows(f, "edu_school", "edu_degree", "edu_years")]
    o.experience = [Experience(company=t(a), role=t(b), years=t(c, 40), description=t(d, 2000)) for a, b, c, d in rows(f, "exp_company", "exp_role", "exp_years", "exp_desc")]
    o.projects = [Project(name=t(a), description=t(b, 2000), tech=t(c, 300), repo_url=safe_url(d), url=safe_url(e)) for a, b, c, d, e in rows(f, "proj_name", "proj_desc", "proj_tech", "proj_repo", "proj_url")]
    o.certifications = [Certification(name=t(a), issuer=t(b), url=safe_url(c)) for a, b, c in rows(f, "cert_name", "cert_issuer", "cert_url")]
    names = [s for chunk in [f.get("skills", "")] + f.getlist("skill_name") for s in chunk.split(",")]
    o.skills = [Skill(name=t(s, 80)) for s in names if s.strip()]
