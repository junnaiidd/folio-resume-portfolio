import io, re
import pytest
from pypdf import PdfReader
from reportlab.pdfbase import pdfmetrics
from app.layout import PROFILES, fmt_dates, fmt_score, link_label, safe_location
from app.pdf import THEMES
from test_app import reg, FULL
from test_resume_photo_links import client, new_resume, pdf, text, uris, n_images, post
from test_handbook_resume import flat, report, shown
TEMPLATES = ("classic", "modern", "compact")
ADDRESS = "No. 24, 3rd Cross, Vijayanagar, Bengaluru, Karnataka 560040"
RAHUL = dict(full_name="Rahul Verma", headline="B.E. Computer Science and Engineering (2026)", email="rahul.verma.student@example.com", phone="+91 90000 00000", location="Bengaluru, Karnataka",
             links="https://www.linkedin.com/in/rahul-verma-student-2026\ngithub.com/rahulverma-dev\nhttps://leetcode.com/u/rahulverma\nhttps://www.hackerrank.com/profile/rahulverma",
             summary="Computer science student seeking a software engineering role where I can apply programming and database skills.", skills="Programming Languages: Java, Python, SQL\nWeb: HTML5, CSS3, React.js",
             edu_school=["RV College of Engineering, Bengaluru", "Sample PU College", "Sample High School"], edu_degree=["B.E. Computer Science and Engineering", "Class XII (PCM)", "Class X"],
             edu_years=["2022\u20132026", "2020 \u2013 2022", "2020"], edu_score=["8.6", "88", "CGPA: 9.1 / 10"], exp_company=["Sample Technologies"], exp_role=["Software Development Intern"], exp_years=["Jun 2025\u2014Aug 2025"],
             exp_desc=["Developed REST API endpoints in Python\nWrote unit tests"], proj_name=["Online Resume Builder"], proj_desc=["Developed a Flask web application with MySQL\nImplemented PDF export with ReportLab"],
             proj_tech=["Python, Flask, MySQL"], proj_repo=["github.com/rahulverma-dev/resume"], proj_url=[""], cert_name=["Python Programming"], cert_issuer=["Sample Academy"], cert_url=[""], ach_text=["Participated in the college hackathon"])
def header_text(body, t):
    first = shown(t, PROFILES[t][0][1]); return body[:body.index(first)]
def runs(data):
    out = []
    for pg in PdfReader(io.BytesIO(data)).pages:
        def v(t, cm, tm, fd, fs):
            if t.strip(): out.append((cm[4] + tm[4], cm[5] + tm[5], fs, str((fd or {}).get("/BaseFont", "")), t))
        pg.extract_text(visitor_text=v)
    return out
def cross_line_overlaps(data):
    """Text on different baselines whose boxes intersect. Runs on the same baseline are one line and are skipped."""
    b, hits = runs(data), []
    def width(t, name, fs):
        fn = ("Serif" if "Serif" in name else "Sans") + ("-Bold" if "Bold" in name else "")
        try: return pdfmetrics.stringWidth(t, fn, fs)
        except Exception: return len(t) * fs * .55
    for i, (x1, y1, s1, n1, t1) in enumerate(b):
        w1 = width(t1, n1, s1)
        for x2, y2, s2, n2, t2 in b[i + 1:]:
            if abs(y1 - y2) < 0.5: continue
            if min(x1 + w1, x2 + width(t2, n2, s2)) - max(x1, x2) > 1.5 and min(y1 + s1 * .8, y2 + s2 * .8) - max(y1, y2) > 1.0: hits.append((t1[:25], t2[:25]))
    return hits
# ---------------- 1. address privacy
@pytest.mark.parametrize("t", TEMPLATES)
def test_full_address_never_appears_in_preview_or_pdf(client, t):
    reg(client); rid = new_resume(client, template=t, **{**RAHUL, "location": ADDRESS})
    r, html = report(client, **{**FULL, **{k: v for k, v in RAHUL.items()}, "location": ADDRESS, "template": t}); body = flat(pdf(client, rid))
    for frag in ("No. 24", "24,", "3rd Cross", "Vijayanagar", "560040", "Karnataka 5"):
        assert frag not in html and frag not in body, (t, frag)
    assert not r["ready"] and any("full address" in c for c in r["critical"])
    with client.application.app_context():
        from app.models import Resume, db; assert db.session.get(Resume, rid).location == ADDRESS             # stored data is not altered
    rid2 = new_resume(client, template=t, **RAHUL); r2, html2 = report(client, **{**RAHUL, "template": t})
    assert "Bengaluru, Karnataka" in html2 and "Bengaluru, Karnataka" in flat(pdf(client, rid2)) and not any("address" in c for c in r2["critical"])
def test_address_like_text_elsewhere_is_a_critical_failure(client):
    reg(client)
    for over in ({"summary": "Flat No 4, MG Road, Pune 411001. Seeking a software role."}, {"headline": "Permanent address: 12 Park Lane"}, {"summary": "PIN code 560040 Bengaluru"}):
        r, _ = report(client, **{**RAHUL, **over}); assert not r["ready"] and any("postal address" in c or "full address" in c for c in r["critical"]), over
    assert not any("address" in c for c in report(client, **RAHUL)[0]["critical"])
@pytest.mark.parametrize("value, expected", [("Bengaluru, Karnataka", "Bengaluru, Karnataka"), ("Pune", "Pune"), ("New Delhi,  Delhi", "New Delhi, Delhi"), (ADDRESS, None), ("560040", None), ("12/3 MG Road, Pune", None),
                                             ("House No 4, Pune", None), ("Bengaluru, Karnataka, India", None), ("Rajaji Nagar, Bengaluru", None), ("", None), ("   ", None)])
def test_safe_location_only_allows_city_and_state(value, expected): assert safe_location(value) == expected
def test_portfolio_keeps_its_own_full_location(client):
    reg(client); client.post("/portfolio/edit", data={"slug": "rahul", "template": "modern", "name": "Rahul", "location": "Vijayanagar, Bengaluru 560040"}); client.post("/portfolio/publish", data={"state": 1})
    assert "Vijayanagar, Bengaluru 560040" in client.get("/portfolio/rahul").get_data(as_text=True)
# ---------------- 2. dates
@pytest.mark.parametrize("raw, want", [("2022\u20132026", "2022 - 2026"), ("2022-2026", "2022 - 2026"), ("Jun 2025\u2014Aug 2025", "Jun 2025 - Aug 2025"), ("Jun 2025 \u2013 Aug 2025", "Jun 2025 - Aug 2025"),
                                       ("2022 \u2013 Present", "2022 - Present"), ("2022-Present", "2022 - Present"), ("2020-24", "2020-24"), ("  2020   -  2022 ", "2020 - 2022"), ("2020", "2020"), ("", "")])
def test_fmt_dates(raw, want): assert fmt_dates(raw) == want
@pytest.mark.parametrize("t", TEMPLATES)
def test_dates_use_ascii_separators_and_stay_with_their_entries(client, t):
    reg(client); body = flat(pdf(client, new_resume(client, template=t, **RAHUL)))
    assert "\u2013" not in body and "\u2014" not in body and "2022 - 2026" in body and "2020 - 2022" in body and "Jun 2025 - Aug 2025" in body
    sections = dict(PROFILES[t]); edu0, exp0 = body.index(shown(t, sections["education"])), body.index(shown(t, sections["experience"]))
    for title, when, start in ((re.escape("B.E. Computer Science and Engineering"), "2022 - 2026", edu0), (re.escape("Class XII (PCM)"), "2020 - 2022", edu0), (r"Class X(?!I)", "2020", edu0), (re.escape("Software Development Intern"), "Jun 2025 - Aug 2025", exp0)):
        i = re.compile(title).search(body, start).start(); j = body.index(when, i)
        assert 0 < j - i < 170, (t, title, when)                                           # the date belongs to this entry, not a neighbour
    at = [re.compile(x).search(body, edu0).start() for x in (re.escape("B.E. Computer Science and Engineering"), r"Class XII", r"Class X(?!I)")]; assert at == sorted(at)    # newest first
# ---------------- 3. academic scores
@pytest.mark.parametrize("raw, want", [("8.6", "CGPA: 8.6 / 10"), ("88", "88%"), ("88.4", "88.4%"), ("8.6/10", "CGPA: 8.6 / 10"), ("CGPA: 8.4 / 10", "CGPA: 8.4 / 10"), ("92%", "92%"), ("3.8", "CGPA: 3.8"), ("First Class", "First Class"), ("", "")])
def test_fmt_score(raw, want): assert fmt_score(raw) == want
@pytest.mark.parametrize("t", TEMPLATES)
def test_scores_are_labelled_and_never_invented(client, t):
    reg(client); body = flat(pdf(client, new_resume(client, template=t, **RAHUL)))
    assert "RV College of Engineering, Bengaluru | CGPA: 8.6 / 10" in body and "Sample PU College | 88%" in body and "CGPA: 9.1 / 10" in body and "| 8.6 " not in body
    none = flat(pdf(client, new_resume(client, template=t, **{**RAHUL, "edu_score": ["", "", ""]}))); assert "CGPA" not in none and "%" not in none
    _, html = report(client, **{**RAHUL, "template": t, "edu_school": ["", "X University"], "edu_degree": ["", ""], "edu_years": ["2024", "2022"], "edu_score": ["9", ""]})
    seg = html[html.index('<section class="sec sec-education"'):]; seg = seg[:seg.index("</section>")]; assert seg.count('class="entry"') == 1 and "X University" in seg and "9" not in seg.replace("2024", "").replace("2022", "")
# ---------------- 4. header links
@pytest.mark.parametrize("t", TEMPLATES)
def test_header_links_are_readable_labels_with_full_clickable_urls(client, t):
    reg(client); data = pdf(client, new_resume(client, template=t, **RAHUL)); body = flat(data); head = header_text(body, t)
    for label in ("LinkedIn: rahul-verma-student-2026", "GitHub: rahulverma-dev", "LeetCode: rahulverma", "HackerRank: rahulverma", "rahul.verma.student@example.com", "+91 90000 00000"): assert label in head, (t, label)
    assert "https://" not in head and "www." not in head and "/profile/" not in head
    found = [u for p in uris(data) for u in p]
    for u in ("https://www.linkedin.com/in/rahul-verma-student-2026", "https://github.com/rahulverma-dev", "https://leetcode.com/u/rahulverma", "https://www.hackerrank.com/profile/rahulverma", "mailto:rahul.verma.student@example.com", "tel:+919000000000"): assert u in found, (t, u)
    bare = header_text(flat(pdf(client, new_resume(client, template=t, **{**RAHUL, "links": ""}))), t)
    assert not any(w in bare for w in ("GitHub", "LinkedIn", "LeetCode", "HackerRank", "None"))                                 # nothing invented, no placeholders
    other = header_text(flat(pdf(client, new_resume(client, template=t, **{**RAHUL, "links": "https://mysite.dev/work/\njavascript:alert(1)"}))), t)
    assert "mysite.dev/work" in other and "javascript:alert(1)" in other and "https://mysite" not in other
@pytest.mark.parametrize("line, label", [("https://www.linkedin.com/in/ann-lee/", "LinkedIn: ann-lee"), ("github.com/ann/repo", "GitHub: ann"), ("https://leetcode.com/u/ann", "LeetCode: ann"),
                                         ("hackerrank.com/profile/ann", "HackerRank: ann"), ("https://auth.geeksforgeeks.org/user/ann", "GeeksforGeeks: ann"), ("https://github.com/", "GitHub"), ("https://mysite.dev/", "mysite.dev")])
def test_link_label(line, label):
    from app.links import link_uri
    assert link_label(line, link_uri(line, "link")) == label
# ---------------- 5. reading order and no collisions, including when the page is shrunk to fit
def heavy(n=5): return dict(RAHUL, proj_name=[f"Project {i}" for i in range(n)], proj_desc=["Developed a service using Flask\nImplemented unit tests\nDesigned a REST API\nDocumented the usage"] * n,
                            proj_tech=["Flask, MySQL"] * n, proj_repo=[f"github.com/rahulverma-dev/p{i}" for i in range(n)], proj_url=[""] * n)
@pytest.mark.parametrize("t", TEMPLATES)
def test_reading_order_and_no_overlap_even_when_shrunk(client, t):
    reg(client); r, _ = report(client, **{**heavy(), "template": t}); assert r["pages"] == 1
    for data in (pdf(client, new_resume(client, template=t, **RAHUL)), pdf(client, new_resume(client, template=t, **heavy()))):
        body = flat(data); assert len(PdfReader(io.BytesIO(data)).pages) == 1 and cross_line_overlaps(data) == [], (t, cross_line_overlaps(data)[:3])
        titles = [shown(t, x) for _, x in PROFILES[t]]; at = [body.find(x) for x in titles]
        assert all(a >= 0 for a in at) and at == sorted(at)
        assert body.index("rahul.verma.student@example.com") < at[0] and body.index("LinkedIn: rahul") < at[0]                    # contact comes before every section
    body = flat(pdf(client, new_resume(client, template=t, **heavy())))
    for i in range(5): assert f"Project {i}" in body and body.index(f"Project {i}") < body.index("Developed a service", body.index(f"Project {i}")) < (body.index(f"Project {i + 1}") if i < 4 else len(body))
def test_long_header_wraps_and_pushes_content_down(client):
    reg(client)
    for t in TEMPLATES:
        data = pdf(client, new_resume(client, template=t, **{**RAHUL, "links": "\n".join(f"https://example{i}.com/profile/user{i}" for i in range(9))}))
        assert cross_line_overlaps(data) == [] and len(PdfReader(io.BytesIO(data)).pages) == 1
# ---------------- 6. hierarchy and visual identity
@pytest.mark.parametrize("t", TEMPLATES)
def test_skill_labels_are_bold_and_distinct_from_their_values(client, t):
    reg(client); rs = runs(pdf(client, new_resume(client, template=t, **RAHUL)))
    label = [r for r in rs if "Programming Languages:" in r[4]]; value = [r for r in rs if "Java, Python, SQL" in r[4]]
    assert label and value and "Bold" in label[0][3] and "Bold" not in value[0][3]
def colours(data):
    got = set()
    for pg in PdfReader(io.BytesIO(data)).pages:
        for m in re.finditer(r"([\d.]+) ([\d.]+) ([\d.]+) rg", pg.get_contents().get_data().decode("latin-1")): got.add(tuple(round(float(x), 2) for x in m.groups()))
    return got
def hexrgb(h): return tuple(round(int(h[i:i + 2], 16) / 255, 2) for i in (1, 3, 5))
def test_templates_have_distinct_identities_in_the_actual_pdfs(client):
    assert THEMES["classic"].accent == "#1b365d" and THEMES["modern"].accent in ("#0d6e6e", "#0f52ba") and THEMES["compact"].ink == "#23272e" and THEMES["compact"].accent == "#4a6fa5"
    assert len({THEMES[t].accent for t in TEMPLATES}) == 3
    reg(client); made = {t: pdf(client, new_resume(client, template=t, **RAHUL)) for t in TEMPLATES}
    for t, data in made.items():
        assert hexrgb(THEMES[t].accent) in colours(data), t                                                                                # the accent really is used
        fonts = {str(f.get_object().get("/BaseFont")) for pg in PdfReader(io.BytesIO(data)).pages for f in pg["/Resources"]["/Font"].values()}
        assert any(("Serif" in x) == (t == "classic") for x in fonts) and (not any("Serif" in x for x in fonts) if t != "classic" else True), (t, fonts)
        assert n_images(data) == 0 and len(PdfReader(io.BytesIO(data)).pages) == 1
    assert hexrgb("#0d6e6e") not in colours(made["classic"]) and hexrgb("#1b365d") not in colours(made["modern"])
