import pytest
from app import create_app
from app.models import db, Resume, Education
from config import TestConfig
@pytest.fixture
def client():
    app = create_app(TestConfig)
    with app.test_client() as c:
        yield c
    with app.app_context(): db.drop_all()
def reg(c, email="a@x.com"):
    return c.post("/register", data={"name": "Ann", "email": email, "password": "password1"}, follow_redirects=True)
def test_home(client): assert client.get("/").status_code == 200
def test_register_login_logout(client):
    assert b"Welcome, Ann" in reg(client).data
    client.post("/logout"); assert client.get("/dashboard").status_code == 302
    r = client.post("/login", data={"email": "a@x.com", "password": "password1"}, follow_redirects=True)
    assert b"Welcome, Ann" in r.data
    assert client.post("/login", data={"email": "a@x.com", "password": "nope"}).status_code == 401
def test_duplicate_email(client):
    reg(client); client.post("/logout")
    assert reg(client).status_code == 400
def test_protected(client):
    for u in ("/dashboard", "/resumes/new", "/resumes/1/edit"): assert client.get(u).status_code == 302
def test_resume_crud_and_ownership(client):
    reg(client)
    client.post("/resumes/new", data={"title": "R1", "template": "modern", "full_name": "Ann", "skills": "Python, SQL", "edu_school": ["MIT"], "edu_degree": ["BS"], "edu_years": ["2020"]})
    assert b"R1" in client.get("/dashboard").data
    client.post("/resumes/1/edit", data={"title": "R2", "template": "compact"})
    assert b"R2" in client.get("/dashboard").data
    client.post("/logout"); reg(client, "b@x.com")
    assert client.get("/resumes/1/edit").status_code == 404
    assert client.post("/resumes/1/delete").status_code == 404
    client.post("/logout"); client.post("/login", data={"email": "a@x.com", "password": "password1"})
    client.post("/resumes/1/delete")
    with client.application.app_context(): assert Resume.query.count() == 0 and Education.query.count() == 0

import re
from app.models import Certification, Achievement
def pages(pdf):
    import io; from pypdf import PdfReader
    return len(PdfReader(io.BytesIO(pdf)).pages)
FULL = {"title": "Full", "full_name": "Ann Lee", "headline": "Engineer", "email": "ann@x.com", "phone": "123", "location": "Pune",
        "links": "github.com/ann", "summary": "Builds things.", "skills": "Python, SQL",
        "edu_school": ["MIT"], "edu_degree": ["BS CSE"], "edu_years": ["2020-24"],
        "exp_company": ["Acme"], "exp_role": ["Dev"], "exp_years": ["2024"], "exp_desc": ["Did stuff"],
        "proj_name": ["Folio"], "proj_desc": ["Resume app"], "proj_url": ["x.io"],
        "cert_name": ["AWS CP"], "cert_issuer": ["Amazon"], "ach_text": ["Won hackathon"]}
def make(c, **over):
    c.post("/resumes/new", data={**FULL, **over}); return 1
def test_templates_render_differently(client):
    reg(client); htmls = {}
    for t in ("classic", "modern", "compact"):
        r = client.post("/resumes/preview", data={**FULL, "template": t}); htmls[t] = r.get_data(as_text=True)
        for v in ("Ann Lee", "Engineer", "ann@x.com", "Builds things.", "MIT", "Acme", "Did stuff", "Folio", "AWS CP", "Won hackathon", "Python"):
            assert v in htmls[t], (t, v)
        assert f'class="{t}"' in htmls[t]
    assert len(set(htmls.values())) == 3 and "--base:10pt" in htmls["classic"] and "--base:9.6pt" in htmls["modern"] and "--base:8.8pt" in htmls["compact"]
    assert all('class="side"' not in h for h in htmls.values())          # handbook: single column, no sidebars
def test_preview_dynamic_rows_and_empty(client):
    reg(client)
    h = client.post("/resumes/preview", data={**FULL, "template": "classic", "exp_company": ["A", "B"], "exp_role": ["R1", "R2"], "exp_years": ["", ""], "exp_desc": ["", ""]}).get_data(as_text=True)
    assert "R1" in h and "R2" in h
    h = client.post("/resumes/preview", data={"title": "x", "template": "modern"}).get_data(as_text=True)
    assert "Experience" not in h and "Skills" not in h and "Certifications" not in h
    assert client.post("/resumes/preview", data={"template": "bogus"}).status_code == 200
def test_preview_requires_login(client): assert client.post("/resumes/preview").status_code == 302
def test_save_and_retrieve_all_sections(client):
    reg(client); make(client, template="compact")
    page = client.get("/resumes/1/edit").get_data(as_text=True)
    for v in ("AWS CP", "Amazon", "Won hackathon", "Acme", "Folio", "MIT", "Python, SQL"): assert v in page
    client.post("/resumes/1/edit", data={**FULL, "cert_name": [], "cert_issuer": [], "ach_text": []})
    with client.application.app_context(): assert Certification.query.count() == 0 and Achievement.query.count() == 0
def test_pdf_each_template(client):
    reg(client)
    for i, t in enumerate(("classic", "modern", "compact"), 1):
        make(client, template=t)
        r = client.get(f"/resumes/{i}/pdf")
        assert r.status_code == 200 and r.mimetype == "application/pdf" and r.data.startswith(b"%PDF")
        assert 'filename="Ann-Lee-Resume.pdf"' in r.headers["Content-Disposition"] and pages(r.data) == 1
def test_pdf_multipage(client):
    reg(client); n = 40
    make(client, template="modern", exp_company=[f"Co{i}" for i in range(n)], exp_role=["Dev"] * n, exp_years=["2020"] * n, exp_desc=["Line\n" * 4] * n)
    assert pages(client.get("/resumes/1/pdf").data) >= 3
def test_pdf_ownership(client):
    reg(client); make(client); client.post("/logout"); reg(client, "b@x.com")
    assert client.get("/resumes/1/pdf").status_code == 404
    client.post("/logout"); assert client.get("/resumes/1/pdf").status_code == 302

def pdf_text(data):
    import io; from pypdf import PdfReader
    return " ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
def test_pdf_contains_all_entered_data_per_template(client):
    reg(client)
    for i, t in enumerate(("classic", "modern", "compact"), 1):
        make(client, template=t)
        text = pdf_text(client.get(f"/resumes/{i}/pdf").data)
        for v in ("Ann Lee", "Engineer", "ann@x.com", "123", "Pune", "github.com/ann", "Builds things.", "MIT", "BS CSE", "2020-24", "Acme", "Dev", "Did stuff", "Folio", "Resume app", "AWS CP", "Amazon", "Won hackathon", "Python", "SQL"):
            assert v in text, (t, v)
def test_pdf_empty_optional_fields_and_special_characters(client):
    reg(client)
    for i, t in enumerate(("classic", "modern", "compact"), 1):
        client.post("/resumes/new", data={"title": "Bare", "template": t})
        assert client.get(f"/resumes/{i}/pdf").data.startswith(b"%PDF")
    client.post("/resumes/new", data={"title": "Odd", "template": "classic", "full_name": "José <b>Ñandú</b> & Co", "summary": "Tom & Jerry <i>x</i>\n" + "x" * 300,
                                      "exp_company": ["R&D <Lab>"], "exp_role": ["Ingénieur"], "exp_years": ["2020"], "exp_desc": [""]})
    text = pdf_text(client.get("/resumes/4/pdf").data)
    assert "José <b>Ñandú</b> & Co" in text and "Tom & Jerry <i>x</i>" in text and "R&D <Lab>" in text and "Ingénieur" in text
def test_pdf_generation_does_not_need_native_libraries(client):
    import sys
    reg(client); make(client)
    assert client.get("/resumes/1/pdf").status_code == 200 and "weasyprint" not in sys.modules
