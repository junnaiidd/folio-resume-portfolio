import io, json, os, re, sqlite3, tempfile
from types import SimpleNamespace as NS
import pytest
from pypdf import PdfReader
from app import create_app
from app.layout import PROFILES, build, date_key, recommend
from app.models import db, Education, Experience, Resume, Skill
from config import TestConfig
from test_app import reg, FULL
from test_resume_photo_links import client, new_resume, pdf, text, uris, n_images
TEMPLATES = ("classic", "modern", "compact")
def shown(t, title): return title.upper() if t in ("classic", "compact") else title          # headings are upper-cased in two layouts
def flat(data): return " ".join(text(data).split())
def pos(haystack, needle): return haystack.find(needle)
def report(client, **over):
    r = client.post("/resumes/preview", data={**FULL, **over}); assert r.status_code == 200
    return json.loads(r.headers["X-Resume-Report"]), r.get_data(as_text=True)
def chunks(data):
    out = []
    for pg in PdfReader(io.BytesIO(data)).pages:
        pg.extract_text(visitor_text=lambda t, cm, tm, fd, fs: out.append((cm[4] + tm[4], cm[5] + tm[5], t)) if t.strip() else None)
    return out
CLEAN = dict(phone="+91 98765 43210", email="ann@x.com", target_role="Software Engineer", headline="B.E. Computer Science (2026)",
             summary="Computer science student seeking a software engineering role where I can apply programming and database skills.",
             skills="Programming Languages: Python, SQL\nTools: Git", proj_name=["Resume Builder"], proj_desc=["Developed a resume builder using Flask and MySQL\nImplemented PDF export with ReportLab"], proj_tech=["Flask, MySQL"],
             proj_repo=["github.com/ann/folio"], proj_url=[""], exp_desc=["Built an internal report tool in Python"], links="github.com/ann\nlinkedin.com/in/ann")
# ---------------- template selection, persistence, preview and PDF
@pytest.mark.parametrize("t", TEMPLATES)
def test_selected_template_is_used_everywhere(client, t):
    reg(client); rid = new_resume(client, template=t)
    assert re.search(rf'value="{t}"\s+checked', client.get(f"/resumes/{rid}/edit").get_data(as_text=True))      # saved and reloaded
    assert f'class="{t}"' in client.post("/resumes/preview", data={**FULL, "template": t}).get_data(as_text=True)
    data = pdf(client, rid); body = flat(data)
    assert PdfReader(io.BytesIO(data)).metadata.subject == f"{t} template"
    own = {"classic": "ACADEMIC AND TECHNICAL PROJECTS", "modern": "Key Engineering Projects", "compact": "ANALYTICAL AND DOMAIN PROJECTS"}
    assert own[t] in body and not any(v in body for k, v in own.items() if k != t)
def test_invalid_or_missing_template_is_safe(client):
    reg(client); rid = new_resume(client, template="modern")
    from test_resume_photo_links import post
    post(client, f"/resumes/{rid}/edit", None, template="bogus"); post(client, f"/resumes/{rid}/edit", None)
    with client.application.app_context(): assert db.session.get(Resume, rid).template == "modern"          # never silently reset
    with client.application.app_context(): r = db.session.get(Resume, rid); r.template = "legacy-value"; db.session.commit()
    assert "ACADEMIC AND TECHNICAL PROJECTS" in flat(pdf(client, rid))                                       # genuinely invalid -> classic
    assert 'class="classic"' in client.post("/resumes/preview", data={**FULL, "template": "bogus"}).get_data(as_text=True)
@pytest.mark.parametrize("t", TEMPLATES)
def test_handbook_section_order_and_preview_matches_pdf(client, t):
    reg(client); rid = new_resume(client, template=t); body = flat(pdf(client, rid))
    titles = [shown(t, title) for _, title in PROFILES[t]]
    places = [pos(body, x) for x in titles]
    assert all(p >= 0 for p in places) and places == sorted(places), (t, places)
    html = client.post("/resumes/preview", data={**FULL, "template": t}).get_data(as_text=True)
    assert [h.lower() for h in re.findall(r"<h2>(.*?)</h2>", html)] == [title.lower() for _, title in PROFILES[t]]   # same sections, same order
    for v in ("Ann Lee", "BS CSE", "MIT", "Acme", "Folio", "Python", "AWS CP", "Won hackathon"): assert v in html and v in body
# ---------------- education and experience
def test_education_not_duplicated_and_newest_first(client):
    reg(client)
    rid = new_resume(client, edu_school=["School A", "College B", "College B", "Univ C", "Short Inst"], edu_degree=["Class X", "Diploma", "Diploma", "B.E. CSE", "Short course"],
                     edu_years=["2016 - 2018", "2018 - 2021", "2018 - 2021", "2022 - Present", ""], edu_score=["", "", "", "CGPA: 8.4 / 10", ""])
    with client.application.app_context(): assert Education.query.filter_by(resume_id=rid).count() == 4          # duplicate stored once
    body = flat(pdf(client, rid)); order = [pos(body, x) for x in ("B.E. CSE", "Diploma", "Class X", "Short course")]
    assert order == sorted(order) and body.count("Diploma") == 1 and body.count("College B") == 1 and "CGPA: 8.4 / 10" in body
    assert "CGPA" not in flat(pdf(client, new_resume(client, edu_score=[""])))                                   # shown only when supplied
    html = client.post("/resumes/preview", data={**FULL, "edu_school": ["A", "B"], "edu_degree": ["Old", "New"], "edu_years": ["2015", "2024"]}).get_data(as_text=True)
    assert html.index("New") < html.index("Old")
def test_experience_ordering_ongoing_and_missing_dates(client):
    reg(client)
    rid = new_resume(client, exp_company=["OldCo", "NowCo", "NoDateCo", "MidCo"], exp_role=["R"] * 4, exp_years=["2021", "Jun 2025 - Present", "", "2023"], exp_desc=[""] * 4)
    body = flat(pdf(client, rid)); order = [pos(body, x) for x in ("NowCo", "MidCo", "OldCo", "NoDateCo")]
    assert order == sorted(order) and all(o >= 0 for o in order)
    with client.application.app_context(): assert [e.company for e in Experience.query.filter_by(resume_id=rid).order_by(Experience.id)] == ["OldCo", "NowCo", "NoDateCo", "MidCo"]   # stored order untouched
@pytest.mark.parametrize("newer, older", [("Present", "2030"), ("ongoing", "Expected 2027"), ("2022 - Present", "2020 - 2024"), ("Jan 2024", "Dec 2023"), ("Jun 2023 - Aug 2023", "Jan 2023 - Mar 2023"),
                                          ("2020-24", "2020-22"), ("2001", ""), ("2001", "not a date"), ("2022 - 2026", "2022 - 2024"), ("Expected 2026", "2024")])
def test_date_key_orders_correctly(newer, older): assert date_key(newer) > date_key(older)
def test_missing_dates_never_beat_known_dates(): assert date_key("") == date_key("nonsense") == (-1, -1) < date_key("1999")
# ---------------- skills
def test_skills_deduplicated_grouped_and_never_invented(client):
    from test_resume_photo_links import post
    reg(client); rid = new_resume(client, skills="Python, python, Java, SQL, SQL, HTML,  CSS,")
    with client.application.app_context(): assert [s.name for s in Skill.query.filter_by(resume_id=rid).order_by(Skill.id)] == ["Python", "Java", "SQL", "HTML", "CSS"]
    assert "Python, Java, SQL, HTML, CSS" in flat(pdf(client, rid))
    post(client, f"/resumes/{rid}/edit", None, skills="Programming Languages: Java, Python\nWeb: HTML5, java, React.js")                # editing applies the same rules
    page = client.get(f"/resumes/{rid}/edit").get_data(as_text=True)
    assert "Programming Languages: Java, Python\nWeb: HTML5, React.js" in page
    body = flat(pdf(client, rid)); assert "Programming Languages: Java, Python" in body and "Web: HTML5, React.js" in body
    post(client, f"/resumes/{rid}/edit", None, skills="Java, Python, Go", target_role="Python developer")                                 # relevance only reorders
    assert "Python, Java, Go" in flat(pdf(client, rid))
    assert "Docker" not in flat(pdf(client, rid))
# ---------------- layout: dates, long values, URLs, one page
def test_dates_stay_right_aligned_and_long_titles_do_not_break_layout(client):
    reg(client); long_title = "Bachelor of Engineering in Computer Science and Engineering with Specialisation in " + "Artificial Intelligence " * 4
    rid = new_resume(client, edu_school=["A Very Long Institution Name of Technology and Applied Sciences, Autonomous"], edu_degree=[long_title], edu_years=["September 2022 - Expected June 2026"])
    data = pdf(client, rid); assert len(PdfReader(io.BytesIO(data)).pages) == 1
    assert "Expected June 2026" in flat(data) and "Artificial Intelligence" in flat(data) and "Autonomous" in flat(data)       # nothing clipped
    date_x = [x for x, y, t in chunks(data) if "June 2026" in t]; assert date_x and min(date_x) > 280
def test_long_urls_are_shortened_for_display_but_linked_in_full(client):
    reg(client); long_link = "https://www.linkedin.com/in/" + "a" * 110; long_proj = "https://example.com/" + "b" * 140
    rid = new_resume(client, links=long_link + "\ngithub.com/ann", proj_url=[long_proj], proj_repo=["javascript:alert(1)"])
    data = pdf(client, rid); body = flat(data); found = [u for p in uris(data) for u in p]
    assert long_link in found and long_proj in found and "https://github.com/ann" in found and not any(u.startswith("javascript") for u in found)
    assert "https://www.linkedin" not in body and "linkedin.com/in/aaa" in body and len(PdfReader(io.BytesIO(data)).pages) == 1
    assert all(-1 <= x <= 595 for x, _, _ in chunks(data))
    for pg in PdfReader(io.BytesIO(data)).pages:
        for a in pg.get("/Annots") or []: rect = [float(v) for v in a.get_object()["/Rect"]]; assert rect[0] >= 0 and rect[2] <= 595.5
def test_one_page_adapts_then_reports_overflow_without_dropping_content(client):
    reg(client); n = 5
    r, _ = report(client, template="classic", proj_name=[f"Project {i}" for i in range(n)], proj_desc=["Developed a service\nImplemented tests\nDesigned an API\nDocumented usage"] * n,
                  proj_tech=["Flask"] * n, proj_repo=[""] * n, proj_url=[""] * n)
    assert r["pages"] == 1
    rid = new_resume(client, template="classic", proj_name=[f"Project {i}" for i in range(n)], proj_desc=["Developed a service\nImplemented tests\nDesigned an API\nDocumented usage"] * n, proj_tech=["Flask"] * n, proj_repo=[""] * n, proj_url=[""] * n)
    resp = client.get(f"/resumes/{rid}/pdf"); assert resp.headers["X-Resume-Pages"] == "1"
    m = 40; rep, _ = report(client, template="modern", exp_company=[f"Co{i}" for i in range(m)], exp_role=["Dev"] * m, exp_years=["2020"] * m, exp_desc=["Built tools\nFixed bugs\nWrote tests"] * m)
    assert rep["pages"] > 1 and not rep["ready"] and any("Does not fit on one page" in c and "lines over" in c for c in rep["critical"])
    rid = new_resume(client, template="modern", exp_company=[f"Co{i}" for i in range(m)], exp_role=["Dev"] * m, exp_years=["2020"] * m, exp_desc=["Built tools\nFixed bugs\nWrote tests"] * m)
    body = flat(pdf(client, rid)); assert all(f"Co{i} " in body + " " for i in range(m))                                       # nothing silently deleted
def test_font_never_below_readable_minimum(client):
    reg(client); m = 14
    for t, floor in (("classic", 8.8), ("modern", 8.5), ("compact", 8.0)):
        r, _ = report(client, template=t, exp_company=[f"Co{i}" for i in range(m)], exp_role=["Dev"] * m, exp_years=["2020"] * m, exp_desc=["Built tools\nFixed bugs"] * m)
        from app.pdf import render
        with client.application.app_context():
            res = Resume(template=t, title="x", full_name="N"); doc = build(res)
        assert render(doc)[1]["font"] >= floor - 0.01
# ---------------- ATS text extraction
@pytest.mark.parametrize("t", TEMPLATES)
def test_text_extraction_is_ordered_and_complete(client, t):
    reg(client); rid = new_resume(client, template=t, **CLEAN); body = flat(pdf(client, rid))
    assert body.startswith("Ann Lee") and body.index("ann@x.com") < body.index(shown(t, PROFILES[t][1][1]))        # name, then contact, then sections
    for v in ("+91 98765 43210", "Developed a resume builder using Flask and MySQL", "2020-24", "Tech Stack: Flask, MySQL", "GitHub: github.com/ann/folio"): assert v in body, v
    assert "\u2022" in body and n_images(pdf(client, rid)) == 0
# ---------------- quality gate
def test_quality_gate_clean_resume_is_ready_with_evidence_based_score(client):
    reg(client); r, _ = report(client, template="classic", **CLEAN)
    assert r["ready"] and r["critical"] == [] and r["pages"] == 1
    ev = [c for c in r["categories"] if not c.get("skipped")]; assert r["score"] == round(100 * sum(c["got"] for c in ev) / sum(c["max"] for c in ev)) and r["score"] < 100
    assert r["recommended"]["template"] in TEMPLATES
def test_quality_gate_critical_failures_block_ready(client):
    reg(client)
    cases = {"placeholder": dict(summary="[Your objective here]"), "personal": dict(summary="Date of birth: 01/01/2000. Seeking a software role."),
             "link": dict(links="javascript:alert(1)"), "phone": dict(phone="12")}
    for name, over in cases.items():
        r, _ = report(client, **{**CLEAN, **over}); assert not r["ready"] and r["critical"], name
    assert any("placeholder" in c.lower() for c in report(client, **{**CLEAN, **cases["placeholder"]})[0]["critical"])
def test_job_relevance_not_evaluated_without_target_and_never_adds_skills(client):
    reg(client); r, _ = report(client, **{**CLEAN, "target_role": ""})
    assert any(c.get("skipped") for c in r["categories"]) and r["evaluated_out_of"] == 80 and any("target role" in h.lower() for h in r["hints"])
    r, _ = report(client, **{**CLEAN, "job_description": "We use Python, Docker and Kubernetes daily."})
    assert {"docker", "kubernetes"} <= set(r["keywords"]["missing"]) and "python" in [k.lower() for k in r["keywords"]["matched"]]
    assert any("genuinely know" in h for h in r["hints"])
    rid = new_resume(client, **{**CLEAN, "job_description": "Python Docker Kubernetes"}); assert "Docker" not in flat(pdf(client, rid))
def test_project_presentation_hints(client):
    reg(client); r, _ = report(client, **{**CLEAN, "proj_desc": ["Responsible for a website with 500 users"]})
    assert any("action verb" in h for h in r["hints"]) and any("genuinely yours" in h for h in r["hints"])
@pytest.mark.parametrize("role, headline, skills, expected", [("Data Analyst", "", "SQL, Excel", "compact"), ("Backend Developer", "", "Python", "modern"), ("Graduate Engineer Trainee", "", "", "classic"), ("", "", "", "classic"), ("QA Automation Engineer", "", "Selenium, Jira", "compact")])
def test_template_recommendation(role, headline, skills, expected):
    r = NS(target_role=role, headline=headline, skills=[NS(name=s.strip()) for s in skills.split(",") if s.strip()], projects=[], experience=[])
    assert recommend(r)["template"] == expected
# ---------------- editor, security, data
def test_spellcheck_only_where_it_helps(client):
    reg(client); page = client.get("/resumes/new").get_data(as_text=True)
    for name, want in (("summary", "true"), ("skills", "true"), ("job_description", "false"), ("links", "false"), ("email", "false"), ("phone", "false")):
        assert re.search(rf'<(?:textarea|input) name="{name}"[^>]*spellcheck="{want}"', page), name
    for name, want in (("proj_desc", "true"), ("exp_desc", "true"), ("ach_text", "true"), ("proj_url", "false"), ("proj_repo", "false"), ("edu_years", "false"), ("edu_score", "false"), ("cert_url", "false")):
        assert re.search(rf'<(?:textarea|input) name="{name}"[^>]*spellcheck="{want}"', page), name
def test_job_description_is_private_and_escaped(client):
    reg(client); rid = new_resume(client, job_description="<script>alert(1)</script> Python")
    assert "&lt;script&gt;" in client.get(f"/resumes/{rid}/edit").get_data(as_text=True) and "<script>alert(1)" not in client.get(f"/resumes/{rid}/edit").get_data(as_text=True)
    assert "alert(1)" not in client.post("/resumes/preview", data={**FULL, "job_description": "<script>alert(1)</script>"}).get_data(as_text=True)
    assert "alert(1)" not in flat(pdf(client, rid)); client.post("/logout"); reg(client, "b@x.com")
    assert client.get(f"/resumes/{rid}/edit").status_code == 404 and client.get(f"/resumes/{rid}/pdf").status_code == 404
def test_schema_upgrade_adds_handbook_columns_and_keeps_rows():
    path = os.path.join(tempfile.mkdtemp(), "old.db"); con = sqlite3.connect(path)
    con.executescript("""CREATE TABLE resumes (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title VARCHAR(120) NOT NULL, template VARCHAR(30), full_name VARCHAR(120), headline VARCHAR(160),
        email VARCHAR(190), phone VARCHAR(40), location VARCHAR(120), links TEXT, summary TEXT, updated_at DATETIME);
      CREATE TABLE education (id INTEGER PRIMARY KEY, resume_id INTEGER, portfolio_id INTEGER, school VARCHAR(200), degree VARCHAR(200), years VARCHAR(40));
      CREATE TABLE skills (id INTEGER PRIMARY KEY, resume_id INTEGER, portfolio_id INTEGER, name VARCHAR(80));
      INSERT INTO resumes (id, user_id, title, template) VALUES (3, 1, 'Old', 'compact');
      INSERT INTO education (resume_id, school, degree, years) VALUES (3, 'Old Uni', 'B.Sc', '2019');
      INSERT INTO skills (resume_id, name) VALUES (3, 'Python');""")
    con.commit(); con.close()
    class Cfg(TestConfig): SQLALCHEMY_DATABASE_URI = "sqlite:///" + path
    for _ in range(2):
        app = create_app(Cfg)
        with app.app_context():
            r = db.session.get(Resume, 3); assert (r.title, r.template, r.target_role, r.job_description, r.photo) == ("Old", "compact", "", None, "")
            e = Education.query.one(); s = Skill.query.one(); assert (e.degree, e.score, s.name, s.grp) == ("B.Sc", "", "Python", "")
            doc = build(r); assert doc["template"] == "compact" and doc["sections"][0]["key"] == "education"       # old rows still render
            db.session.remove(); db.engine.dispose()
# ---------------- regression: skills reopen/resave, spellcheck markup, job description privacy
import html as htmllib
from test_resume_photo_links import post
def textarea(page, name):
    m = re.search(rf'<textarea name="{name}"[^>]*>(.*?)</textarea>', page, re.S)
    assert m, f'<textarea name="{name}"> is missing: app/templates/resume_form.html is out of date, copy the latest version'
    return htmllib.unescape(m.group(1))
def test_grouped_skills_survive_reopen_resave_and_match_preview_and_pdf(client):
    reg(client); rid = new_resume(client, skills="Programming Languages: Java, Python\r\nWeb: HTML5, java, React.js\r\nTools: git, Git, Docker")   # CRLF, as a browser sends it
    edit = f"/resumes/{rid}/edit"; want = "Programming Languages: Java, Python\nWeb: HTML5, React.js\nTools: git, Docker"
    assert textarea(client.get(edit).get_data(as_text=True), "skills") == want
    with client.application.app_context():
        assert [(s.grp, s.name) for s in Skill.query.filter_by(resume_id=rid).order_by(Skill.id)] == [("Programming Languages", "Java"), ("Programming Languages", "Python"), ("Web", "HTML5"), ("Web", "React.js"), ("Tools", "git"), ("Tools", "Docker")]
    post(client, edit, None, skills=textarea(client.get(edit).get_data(as_text=True), "skills"))                      # saving the reopened text changes nothing
    assert textarea(client.get(edit).get_data(as_text=True), "skills") == want
    body = flat(pdf(client, rid)); html = client.post("/resumes/preview", data={**FULL, "skills": want}).get_data(as_text=True)
    for line in want.split("\n"):
        assert line in body and line.replace(": ", ":</b> ") in html.replace("<b>", "").replace("</b>", "</b>")
    assert body.lower().count("java,") == 1 and "Skills" not in textarea(client.get(edit).get_data(as_text=True), "skills")
    assert textarea(client.get(f"/resumes/{new_resume(client, skills='A, b, a')}/edit").get_data(as_text=True), "skills") == "A, b"        # plain lists stay plain
def test_editor_markup_for_spellcheck_is_on_the_right_elements(client):
    reg(client); page = client.get(f"/resumes/{new_resume(client)}/edit").get_data(as_text=True)
    for name, want in (("summary", "true"), ("skills", "true"), ("job_description", "false"), ("links", "false")):
        assert re.search(rf'<textarea name="{name}"[^>]*spellcheck="{want}"', page), f'{name}: expected spellcheck="{want}" (resume_form.html may be out of date)'
    for name in ("email", "phone"): assert re.search(rf'<input name="{name}"[^>]*spellcheck="false"', page), name
def test_job_description_is_editable_escaped_persistent_and_never_published(client):
    token = "ZZJDTOKEN"; jd = f"<script>alert(1)</script> Python & SQL {token}"
    reg(client); rid = new_resume(client, job_description=jd, target_role="Backend Developer"); edit = f"/resumes/{rid}/edit"
    page = client.get(edit).get_data(as_text=True)
    assert textarea(page, "job_description") == jd and "&lt;script&gt;alert(1)&lt;/script&gt; Python &amp; SQL" in page and "<script>alert(1)" not in page
    post(client, edit, None, job_description="Docker only"); assert textarea(client.get(edit).get_data(as_text=True), "job_description") == "Docker only"
    post(client, edit, None, job_description=jd, title="Retitled"); assert textarea(client.get(edit).get_data(as_text=True), "job_description") == jd                # persists across saves
    client.post("/portfolio/edit", data={"slug": "ann-lee", "template": "modern", "name": "Ann", "title": "Dev"}); client.post("/portfolio/publish", data={"state": 1})
    prev = client.post("/resumes/preview", data={**FULL, "job_description": jd, "target_role": "Backend Developer"})
    for where, body in (("preview", prev.get_data(as_text=True)), ("pdf", flat(pdf(client, rid))), ("dashboard", client.get("/dashboard").get_data(as_text=True)), ("public portfolio", client.get("/portfolio/ann-lee").get_data(as_text=True))):
        assert token not in body and "alert(1)" not in body, where
    client.post("/logout"); assert client.get("/portfolio/ann-lee").status_code == 200 and token not in client.get("/portfolio/ann-lee").get_data(as_text=True)
    reg(client, "b@x.com"); assert client.get(edit).status_code == 404 and client.get(f"/resumes/{rid}/pdf").status_code == 404                                         # other users can't see it
def test_editor_templates_are_the_current_versions():
    """Fails with a clear message when app/templates/resume_form.html or _rows.html is an older copy."""
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "templates")
    need = {"resume_form.html": ['name="job_description"', 'name="skills"', "|skills_text", "tf('target_role'", "('score','score'", 'name="links"'], "_rows.html": ["spellcheck"]}
    missing = {}
    for name, markers in need.items():
        src = open(os.path.join(base, name), encoding="utf-8").read()
        gone = [m for m in markers if m not in src]
        if gone: missing[name] = gone
    assert not missing, f"Outdated template file(s), copy the latest versions: {missing}"
