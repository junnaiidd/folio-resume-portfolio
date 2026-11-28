import io, os
from test_app import client, reg
from app.models import db, Portfolio, Skill, Project, Education
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200
DATA = {"slug": "ann-lee", "template": "modern", "name": "Ann Lee", "title": "Backend Developer", "intro": "I build APIs.", "about": "About Ann.",
        "email": "ann@x.com", "phone": "999", "location": "Pune", "github": "github.com/ann", "linkedin": "https://linkedin.com/in/ann", "links": "ann.dev\njavascript:alert(1)",
        "skill_name": ["Python", "Flask"], "proj_name": ["Folio", "Blog"], "proj_desc": ["Resume app", "A blog"], "proj_tech": ["Flask, MySQL", "Go"],
        "proj_repo": ["github.com/ann/folio", ""], "proj_url": ["folio.io", ""], "exp_company": ["Acme"], "exp_role": ["Dev"], "exp_years": ["2024"], "exp_desc": ["Built it"],
        "edu_school": ["MIT"], "edu_degree": ["BS"], "edu_years": ["2024"], "cert_name": ["AWS"], "cert_issuer": ["Amazon"]}
def save(c, **o): return c.post("/portfolio/edit", data={**DATA, **o}, content_type="multipart/form-data")
def publish(c, on=1): return c.post("/portfolio/publish", data={"state": on})
def test_create_and_dashboard(client):
    reg(client)
    assert b"Create your portfolio" in client.get("/dashboard").data
    assert save(client).status_code == 302
    d = client.get("/dashboard").get_data(as_text=True)
    assert "Draft, not public" in d and "Ann Lee" in d
    page = client.get("/portfolio/edit").get_data(as_text=True)
    for v in ("ann-lee", "Backend Developer", "Flask, MySQL", "github.com/ann/folio", "Amazon", "Built it"): assert v in page
def test_edit_and_dynamic_entries(client):
    reg(client); save(client)
    save(client, name="Ann B", skill_name=["Go"], proj_name=["One"], proj_desc=[""], proj_tech=[""], proj_repo=[""], proj_url=[""])
    with client.application.app_context():
        p = Portfolio.query.one()
        assert p.name == "Ann B" and [s.name for s in p.skills] == ["Go"] and [x.name for x in p.projects] == ["One"]
        assert Skill.query.count() == 1 and Project.query.count() == 1 and Education.query.count() == 1
def test_templates_differ(client):
    reg(client); save(client); publish(client)
    m = client.get("/portfolio/ann-lee").get_data(as_text=True)
    save(client, template="minimal")
    n = client.get("/portfolio/ann-lee").get_data(as_text=True)
    assert 'class="modern"' in m and 'class="hero"' in m and 'class="minimal"' in n and 'class="rail"' in n and 'class="hero"' not in n
    for html in (m, n):
        for v in ("Ann Lee", "I build APIs.", "Flask", "Folio", "Acme", "MIT", "AWS", "ann@x.com", "Source code", "Live project"): assert v in html
def test_publish_unpublish_and_protection(client):
    reg(client); save(client)
    assert client.get("/portfolio/ann-lee").status_code == 404
    publish(client); client.post("/logout")
    assert client.get("/portfolio/ann-lee").status_code == 200
    client.post("/login", data={"email": "a@x.com", "password": "password1"}); publish(client, 0); client.post("/logout")
    assert client.get("/portfolio/ann-lee").status_code == 404 and client.get("/portfolio/nobody").status_code == 404
def test_slug_validation(client):
    reg(client)
    for bad in ("ab", "Bad Slug!", "edit", "-abc", "a" * 31):
        assert save(client, slug=bad).status_code == 400, bad
    assert save(client, slug="Ann-Lee").status_code == 302
    with client.application.app_context(): assert Portfolio.query.one().slug == "ann-lee"
def test_duplicate_username_and_cross_user(client):
    reg(client); save(client); publish(client); client.post("/logout")
    reg(client, "b@x.com")
    assert save(client).status_code == 400
    assert publish(client).status_code == 404 and client.post("/portfolio/delete").status_code == 404
    assert save(client, slug="bob", name="Bob").status_code == 302
    client.post("/logout")
    with client.application.app_context():
        assert Portfolio.query.count() == 2 and Portfolio.query.filter_by(slug="ann-lee").one().name == "Ann Lee"
    client.post("/login", data={"email": "b@x.com", "password": "password1"}); publish(client)
    client.post("/logout")
    assert "Bob" in client.get("/portfolio/bob").get_data(as_text=True) and "Ann Lee" not in client.get("/portfolio/bob").get_data(as_text=True)
def test_login_required(client):
    for m, u in (("get", "/portfolio/edit"), ("post", "/portfolio/edit"), ("post", "/portfolio/preview"), ("get", "/portfolio/preview"), ("post", "/portfolio/publish"), ("post", "/portfolio/delete")):
        assert getattr(client, m)(u).status_code == 302, u
def test_preview_live_and_saved(client):
    reg(client)
    r = client.post("/portfolio/preview", data={**DATA, "name": "Unsaved Name", "template": "minimal"})
    assert b"Unsaved Name" in r.data and b'class="minimal"' in r.data
    with client.application.app_context(): assert Portfolio.query.count() == 0
    assert client.get("/portfolio/preview").status_code == 302
    save(client); assert b"Ann Lee" in client.get("/portfolio/preview").data
def test_image_upload(client):
    reg(client)
    assert save(client, photo=(io.BytesIO(PNG), "me.png")).status_code == 302
    with client.application.app_context(): fn = Portfolio.query.one().photo
    assert fn.endswith(".png") and os.path.exists(os.path.join(client.application.config["UPLOAD_DIR"], fn))
    assert client.get(f"/portfolio/media/{fn}").data == PNG
    publish(client); client.post("/logout")
    assert f"/portfolio/media/{fn}".encode() in client.get("/portfolio/ann-lee").data
    client.post("/login", data={"email": "a@x.com", "password": "password1"})
    save(client, photo=(io.BytesIO(PNG), "new.png"))
    with client.application.app_context(): fn2 = Portfolio.query.one().photo
    assert fn2 != fn and not os.path.exists(os.path.join(client.application.config["UPLOAD_DIR"], fn))
    save(client, remove_photo="1")
    with client.application.app_context(): assert Portfolio.query.one().photo == ""
    assert b"ph" in client.get("/portfolio/preview").data
def test_image_rejections(client):
    reg(client)
    assert save(client, photo=(io.BytesIO(b"MZ" + b"0" * 50), "evil.exe")).status_code == 400
    assert save(client, photo=(io.BytesIO(b"<script>alert(1)</script>"), "x.png")).status_code == 400
    assert save(client, photo=(io.BytesIO(PNG + b"0" * (2 * 1024 * 1024)), "big.png")).status_code == 400
    assert save(client, photo=(io.BytesIO(b"0" * (4 * 1024 * 1024)), "huge.png")).status_code == 413
    with client.application.app_context(): assert Portfolio.query.count() == 0
def test_safe_rendering(client):
    reg(client); save(client, name="<script>alert(1)</script>", github="javascript:alert(1)"); publish(client)
    h = client.get("/portfolio/ann-lee").get_data(as_text=True)
    assert "<script>alert(1)" not in h and "&lt;script&gt;" in h and "javascript:" not in h
def test_delete_portfolio(client):
    reg(client); save(client, photo=(io.BytesIO(PNG), "me.png")); publish(client)
    assert client.post("/portfolio/delete").status_code == 302
    assert client.get("/portfolio/ann-lee").status_code == 404
    with client.application.app_context(): assert Portfolio.query.count() == 0 and Skill.query.count() == 0 and Project.query.count() == 0
