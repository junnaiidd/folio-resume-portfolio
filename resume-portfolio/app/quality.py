"""Evidence-based quality gate (100 points). Every point comes from a check on the actual resume; nothing is guessed.
Categories that cannot be evaluated (e.g. job relevance without a target role) are reported as such and excluded from the score."""
import io, re
from .layout import mentions, bullets, recommend
from .links import link_uri
VOCAB = ("python java javascript typescript c c++ c# go rust php ruby kotlin swift r sql mysql postgresql mongodb sqlite oracle firebase redis html css react angular vue node.js express django flask fastapi spring spring-boot "
         "rest api git github docker kubernetes aws azure gcp linux jenkins ci/cd pandas numpy matplotlib scikit-learn tensorflow pytorch power-bi tableau excel jupyter selenium junit pytest postman jira agile scrum "
         "dsa oop dbms ml nlp statistics data-structures algorithms testing").split()
VERBS = set("""developed implemented designed built optimised optimized analysed analyzed automated integrated evaluated created engineered deployed led collaborated tested migrated configured documented cleaned
visualised visualized trained managed coordinated organised organized presented reduced improved achieved resolved wrote modelled modeled architected established applied performed conducted compared extracted
processed constructed formulated validated monitored maintained secured simulated assisted supported delivered launched researched prototyped refactored debugged scripted queried summarised summarized identified""".split())
PLACEHOLDER = re.compile(r"\[[^\]]*\]|\bX{2,}\b|\bX\.XX\b|lorem ipsum|\byour (?:name|email|project|college)\b|\bTODO\b|\bTBD\b|\bplaceholder\b", re.I)
ADDRESS = re.compile(r"\b\d{6}\b|\b(?:pin ?code|residential address|permanent address|present address|correspondence address)\b|\b(?:house|flat|door|plot)\s*(?:no|number|#)\b|\b\d+\s*(?:st|nd|rd|th)\s+(?:cross|main|block|floor)\b", re.I)
PERSONAL = re.compile(r"\b(date of birth|d\.?o\.?b\.?|marital status|aadhaa?r|pan (?:card|number)|passport (?:no|number)|father'?s name|mother'?s name)\b", re.I)
def words(s): return len((s or "").split())
def analyse(r, doc, fit, pdf_bytes):
    """Return {score, ready, critical[], hints[], categories[], recommended, keywords}."""
    texts = [doc["name"], doc["headline"]] + [c["text"] for c in doc["contact"]]
    S = {s["key"]: s for s in doc["sections"]}
    for s in doc["sections"]:
        texts += [s.get("text", "")]
        for e in s.get("entries", []): texts += [e["title"], e.get("org", ""), e.get("tech", ""), e.get("score", "")] + e.get("bullets", [])
        for l in s.get("lines", []): texts += [l["label"]] + l["names"]
        for c in s.get("certs", []): texts += [c["name"], c["issuer"]]
        texts += s.get("achievements", [])
    blob = "\n".join(x for x in texts if x)
    critical, hints, cats = [], [], []
    def cat(name, maxp, checks):
        got = sum(p for ok, p, _ in checks if ok); cats.append({"name": name, "got": got, "max": maxp, "notes": [m for ok, _, m in checks if not ok]})
    # --- 1. handbook compliance (20)
    obj = S.get("objective", {}).get("text", "")
    placeholders = PLACEHOLDER.findall(blob); personal = PERSONAL.findall(blob + " " + (r.summary or ""))
    cat("University handbook compliance", 20, [
        (fit["pages"] == 1, 4, "Resume does not fit on one page."), (bool(obj) and words(obj) <= 70, 4, "Add a career objective / summary of at most about 70 words."),
        ("education" in S, 4, "Add your education."), ("skills" in S and any(l["label"] for l in S["skills"]["lines"]), 4, "Group skills under labels, e.g. 'Programming Languages: Java, Python'."),
        (not personal, 4, "Remove personal details the handbook excludes (DOB, marital status, ID numbers).")])
    if personal: critical.append("Contains personal details the handbook excludes.")
    if (r.location or "").strip() and not any(c["text"] == " ".join(r.location.split()) for c in doc["contact"]):
        critical.append("Location looks like a full address. Only City, State is allowed on a placement resume, so it was left off. Enter e.g. 'Bengaluru, Karnataka'.")
    if ADDRESS.search(blob + " " + (r.summary or "")): critical.append("Contains what looks like a postal address or PIN code, which the handbook excludes.")
    # --- 2. job relevance (20) - only when a target role or job description exists
    jd = ((r.target_role or "") + " " + (r.job_description or "")).casefold(); kw = {"matched": [], "missing": []}
    if jd.strip():
        have = [n for l in S.get("skills", {}).get("lines", []) for n in l["names"]]
        terms = [t.replace("-", " ") if t in ("power-bi", "spring-boot", "data-structures") else t for t in VOCAB]
        asked = [t for t in terms if mentions(t, jd)]
        kw["matched"] = [n for n in have if mentions(n, jd)]
        kw["missing"] = [t for t in asked if not any(h.casefold() == t.casefold() for h in have)]
        cover = len(asked) - len(kw["missing"])
        cat("Target-job relevance", 20, [(bool(r.target_role.strip()), 5, "Add a target role."), (bool(kw["matched"]), 5, "None of your listed skills appear in the target role / job description."),
            (not asked or cover / len(asked) >= 0.5, 6, "Fewer than half of the technologies named in the job description are in your skills (add only those you genuinely know)."),
            (any(mentions(w, obj.casefold() + " " + doc["headline"].casefold()) for w in re.findall(r"[a-z][a-z+#.-]{3,}", (r.target_role or "").casefold())) if r.target_role.strip() else False, 4, "Mention your target role in the objective or title.")])
        if kw["missing"]: hints.append("Job description mentions " + ", ".join(kw["missing"][:6]) + ". Add them only if you genuinely know them well enough to explain in an interview.")
    else:
        hints.append("Add a target role or paste a job description to check how well your resume fits it (not evaluated yet).")
    # --- 3. accuracy and evidence (20)
    bad_links = [ln.strip() for ln in (r.links or "").replace("\r", "").split("\n") if ln.strip() and not link_uri(ln.strip(), "link")]
    if r.email and not link_uri(r.email, "email"): bad_links.append(r.email)
    if r.phone and not link_uri(r.phone, "phone"): bad_links.append(r.phone)
    dated = [e for k in ("education", "experience") for e in S.get(k, {}).get("entries", [])]
    cat("Accuracy and evidence", 20, [(not placeholders, 8, "Replace placeholder text such as [brackets] or XXX."), (not bad_links, 4, "Invalid or unsafe link/contact: " + ", ".join(bad_links[:3])),
        (bool(r.email and r.phone) and bool(link_uri(r.email, "email")), 4, "Add a valid professional email and phone number."), (bool(doc["name"].strip()), 2, "Add your full name."),
        (all(e.get("when") for e in dated), 2, "Some education/experience entries have no dates.")])
    if placeholders: critical.append("Unresolved placeholder text: " + ", ".join(sorted(set(placeholders))[:3]))
    if bad_links: critical.append("Broken or unsafe link: " + ", ".join(bad_links[:3]))
    # --- 4. project and achievement presentation (15)
    projects = S.get("projects", {}).get("entries", []); pb = [b for e in projects for b in e["bullets"]]
    first = lambda b: re.sub(r"[^a-z]", "", b.split()[0].casefold()) if b.split() else ""
    verb_ratio = sum(first(b) in VERBS for b in pb) / len(pb) if pb else 0
    cat("Project and achievement presentation", 15, [(bool(projects), 3, "Add at least one project."), (bool(projects) and all(e["tech"] for e in projects), 3, "Add the technologies used for each project."),
        (verb_ratio >= 0.7, 4, "Start project points with action verbs (Developed, Implemented, Designed...)."), (bool(projects) and all(any(re.search(r"\d", b) for b in e["bullets"]) for e in projects), 3, "Some projects have no measurable detail. Add genuine figures only if you have them; otherwise a clear qualitative result is fine."),
        (all(words(b) <= 35 for b in pb), 2, "Shorten bullets longer than about 35 words.")])
    for e in projects:
        if e["bullets"] and first(e["bullets"][0]) not in VERBS: hints.append(f"'{e['title'][:40]}': start with an action verb, then technology, your contribution and the result.")
        if any(re.search(r"\d", b) for b in e["bullets"]): hints.append(f"'{e['title'][:40]}': confirm every figure is genuinely yours; you may be asked about it in interview.")
    # --- 5. ATS structure and readability (15)
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(pdf_bytes)); ptext = " ".join((p.extract_text() or "") for p in rd.pages)
    annots = sum(len(p.get("/Annots") or []) for p in rd.pages); want = sum(1 for c in doc["contact"] if c["uri"])
    selectable = bool(doc["name"].strip()) and " ".join(doc["name"].split()) in " ".join(ptext.split())
    cat("ATS structure and readability", 15, [(True, 3, ""), (bool(doc["sections"]), 3, "Add content sections."), (selectable, 4, "PDF text could not be extracted reliably."),
        (annots >= want, 2, "Some links are not clickable in the PDF."), (fit["font"] >= fit["min_font"] - 0.01, 3, "Text is below the readable minimum size.")])
    if not selectable and doc["name"].strip(): critical.append("PDF text is not extractable.")
    # --- 6. visual hierarchy and presentation (10)
    cat("Visual hierarchy and presentation", 10, [(0.55 <= fit["fill"] <= 1.0, 4, "The page is quite empty; there is room for more genuine detail." if fit["fill"] < 0.55 else "The page is overfull."),
        (fit["fs"] >= 0.94, 3, "Text had to be shrunk noticeably to fit."), (fit["pages"] == 1, 3, "Content overflows one page.")])
    if fit["pages"] > 1: critical.append(f"Does not fit on one page ({fit['pages']} pages at the smallest readable size). Shorten: " + ", ".join(fit["longest"]) + f" (about {fit['overflow_lines']} lines over).")
    if not doc["name"].strip(): critical.append("No name.")
    evaluated = [c for c in cats if not (c["name"] == "Target-job relevance" and not jd.strip())]
    total_max = sum(c["max"] for c in evaluated) or 1
    score = round(100 * sum(c["got"] for c in evaluated) / total_max)
    if not jd.strip(): cats.insert(1, {"name": "Target-job relevance", "got": 0, "max": 20, "notes": ["Not evaluated: no target role or job description."], "skipped": True})
    cats = [c for c in cats if c.get("skipped") or c in evaluated]
    return {"score": score, "evaluated_out_of": total_max, "ready": not critical, "critical": critical, "hints": hints[:10], "categories": cats,
            "recommended": recommend(r), "keywords": kw, "pages": fit["pages"]}
