import io, os, sqlite3, tempfile
import pytest
from PIL import Image
from pypdf import PdfReader
from app import create_app
from app.links import link_uri
from app.models import db, Resume, Certification, User
from config import TestConfig
from test_app import reg, FULL
from test_admin_dashboard import mk, login
@pytest.fixture
def client(tmp_path):
    class Cfg(TestConfig): UPLOAD_DIR = str(tmp_path)       # fresh upload folder for every test
    app = create_app(Cfg)
    with app.test_client() as c: yield c
    with app.app_context(): db.drop_all()
def img(fmt="PNG", size=(300, 400), exif_orientation=None):
    b = io.BytesIO(); im = Image.new("RGB", size, (200, 60, 60))
    if exif_orientation:
        ex = im.getexif(); ex[0x0112] = exif_orientation; im.save(b, fmt, exif=ex)
    else: im.save(b, fmt)
    return b.getvalue()
def post(client, url, photo=None, name="me.png", **over):
    data = {**FULL, **over}
    if photo is not None: data["photo"] = (io.BytesIO(photo), name)
    return client.post(url, data=data, content_type="multipart/form-data")
def new_resume(client, photo=None, **over):
    post(client, "/resumes/new", photo, **over)
    with client.application.app_context(): return Resume.query.order_by(Resume.id.desc()).first().id
def photo_name(client, rid):
    with client.application.app_context(): return db.session.get(Resume, rid).photo
def folder(client): return os.path.join(client.application.config["UPLOAD_DIR"], "resumes")
def pdf(client, rid):
    r = client.get(f"/resumes/{rid}/pdf"); assert r.status_code == 200; return r.data
def n_images(data): return sum(len(p.images) for p in PdfReader(io.BytesIO(data)).pages)
def uris(data):
    out = []
    for pg in PdfReader(io.BytesIO(data)).pages:
        out.append([str(a.get_object()["/A"]["/URI"]) for a in (pg.get("/Annots") or []) if a.get_object().get("/A") and "/URI" in a.get_object()["/A"]])
    return out
def text(data): return " ".join(p.extract_text() for p in PdfReader(io.BytesIO(data)).pages)
# ---------------- photo upload, replace, remove
def test_upload_replace_remove(client):
    reg(client); rid = new_resume(client, img())
    first = photo_name(client, rid)
    assert first.endswith(".png") and len(first) == 36 and os.path.exists(os.path.join(folder(client), first))
    assert f"/resumes/{rid}/photo" in client.get(f"/resumes/{rid}/edit").get_data(as_text=True)
    r = client.get(f"/resumes/{rid}/photo"); assert r.status_code == 200 and r.mimetype == "image/png" and r.data == img()
    post(client, f"/resumes/{rid}/edit", img("JPEG"), name="new.jpg")
    second = photo_name(client, rid)
    assert second.endswith(".jpg") and second != first and not os.path.exists(os.path.join(folder(client), first))
    post(client, f"/resumes/{rid}/edit", None, remove_photo="1")
    assert photo_name(client, rid) == "" and os.listdir(folder(client)) == []
    assert client.get(f"/resumes/{rid}/photo").status_code == 404
    post(client, f"/resumes/{rid}/edit", None, title="Renamed")           # saving without a file keeps things as they are
    assert photo_name(client, rid) == ""
def test_webp_and_keep_photo_on_plain_save(client):
    reg(client); rid = new_resume(client); post(client, f"/resumes/{rid}/edit", img("WEBP"), name="a.webp")
    assert photo_name(client, rid).endswith(".webp")
    post(client, f"/resumes/{rid}/edit", None, title="Again"); assert photo_name(client, rid).endswith(".webp")
def test_invalid_uploads_rejected(client):
    reg(client); rid = new_resume(client)
    junk_png = b"\x89PNG\r\n\x1a\n" + b"0" * 300
    for blob, nm in ((b"MZ" + b"0" * 50, "evil.exe"), (b"<script>alert(1)</script>", "x.png"), (junk_png, "corrupt.png"), (img(), "pic.gif"), (img("GIF"), "a.gif"), (img("PNG"), "noext")):
        r = post(client, f"/resumes/{rid}/edit", blob, name=nm, title="SHOULD-NOT-SAVE")
        assert r.status_code == 400, nm
    assert photo_name(client, rid) == "" and not os.path.exists(folder(client)) or os.listdir(folder(client)) == []
    r = post(client, f"/resumes/{rid}/edit", img() + b"0" * (2 * 1024 * 1024), name="big.png", title="Typed text stays")
    assert r.status_code == 400 and b"larger than 2 MB" in r.data and b"Typed text stays" in r.data
    assert post(client, f"/resumes/{rid}/edit", b"0" * (4 * 1024 * 1024), name="huge.png").status_code == 413
    with client.application.app_context(): assert db.session.get(Resume, rid).title != "SHOULD-NOT-SAVE"
    assert post(client, "/resumes/new", b"MZ", name="evil.exe", title="Nope").status_code == 400
    with client.application.app_context(): assert Resume.query.count() == 1
def test_exif_rotated_and_odd_sizes_ok(client):
    reg(client)
    for size in ((50, 400), (900, 60), (1, 1)):
        rid = new_resume(client, img(size=size)); assert pdf(client, rid).startswith(b"%PDF")
    rid = new_resume(client, img("JPEG", exif_orientation=6), name="r.jpg"); assert n_images(pdf(client, rid)) == 0       # handbook: no photographs on placement resumes
# ---------------- ownership and privacy
def test_ownership_and_privacy(client):
    reg(client); rid = new_resume(client, img()); fn = photo_name(client, rid); client.post("/logout")
    assert client.get(f"/resumes/{rid}/photo").status_code == 302                      # anonymous
    reg(client, "b@x.com")
    assert client.get(f"/resumes/{rid}/photo").status_code == 404                      # other user
    assert post(client, f"/resumes/{rid}/edit", img("JPEG"), name="x.jpg").status_code == 404
    assert post(client, f"/resumes/{rid}/edit", None, remove_photo="1").status_code == 404
    assert client.post(f"/resumes/{rid}/delete").status_code == 404
    pv = client.post("/resumes/preview", data={**FULL, "template": "classic", "rid": rid}).get_data(as_text=True)
    assert 'class="rphoto"' not in pv and f"/resumes/{rid}/photo" not in pv                    # preview never leaks another user's photo
    assert client.get(f"/portfolio/media/{fn}").status_code == 404                     # not reachable through the public media route
    assert client.get(f"/resumes/{rid}/photo/../../x").status_code == 404
    client.post("/logout"); client.post("/login", data={"email": "a@x.com", "password": "password1"})
    assert photo_name(client, rid) == fn and os.path.exists(os.path.join(folder(client), fn))
def test_photo_files_cleaned_up_on_delete(client):
    reg(client); rid = new_resume(client, img()); fn = photo_name(client, rid)
    client.post(f"/resumes/{rid}/delete"); assert not os.path.exists(os.path.join(folder(client), fn))
    rid = new_resume(client, img()); fn = photo_name(client, rid); client.post("/logout")
    mk(client, "root@x.com", "Root", admin=True); login(client, "root@x.com")
    with client.application.app_context(): uid = User.query.filter_by(email="a@x.com").one().id
    assert client.post(f"/admin/users/{uid}/delete").status_code == 302 and not os.path.exists(os.path.join(folder(client), fn))
# ---------------- preview and PDF rendering
@pytest.mark.parametrize("t", ["classic", "modern", "compact"])
def test_no_photo_in_placement_preview_or_pdf(client, t):
    """The university handbook forbids photographs on placement resumes, even when one is stored with the resume."""
    reg(client); rid = new_resume(client, img(), template=t); assert photo_name(client, rid)           # the stored photo still exists
    html = client.post("/resumes/preview", data={**FULL, "template": t, "rid": rid}).get_data(as_text=True)
    assert "<img" not in html and "rphoto" not in html and f"/resumes/{rid}/photo" not in html
    with_p, without = pdf(client, rid), pdf(client, new_resume(client, template=t))
    assert n_images(with_p) == 0 and n_images(without) == 0 and len(PdfReader(io.BytesIO(with_p)).pages) == 1
    assert client.get(f"/resumes/{rid}/photo").status_code == 200           # the photo feature itself is preserved
def test_pdf_survives_missing_or_corrupt_photo_file(client):
    reg(client); rid = new_resume(client, img(), template="modern"); path = os.path.join(folder(client), photo_name(client, rid))
    open(path, "wb").write(b"not an image"); assert n_images(pdf(client, rid)) == 0
    os.remove(path); assert pdf(client, rid).startswith(b"%PDF")
# ---------------- clickable links
LINKS = {"email": "ann@x.com", "phone": "+91 98765 43210", "links": "github.com/ann\nhttps://linkedin.com/in/ann\nann.dev\nwww.portfolio.example/p?a=1&b=2",
         "proj_url": ["folio.io"], "cert_url": ["https://credly.com/b/1"], "exp_desc": ["See https://example.org/a?x=1&y=2, thanks."]}
EXPECTED = {"mailto:ann@x.com", "tel:+919876543210", "https://github.com/ann", "https://linkedin.com/in/ann", "https://ann.dev", "https://www.portfolio.example/p?a=1&b=2",
            "https://folio.io", "https://credly.com/b/1", "https://example.org/a?x=1&y=2"}
@pytest.mark.parametrize("t", ["classic", "modern", "compact"])
def test_pdf_links_clickable_all_templates(client, t):
    reg(client); rid = new_resume(client, template=t, **LINKS); found = [u for page in uris(pdf(client, rid)) for u in page]
    assert EXPECTED <= set(found), EXPECTED - set(found)
    assert not any(u.startswith("tel:") and "2020" in u for u in found)                # years are never phone links
    t_ = text(pdf(client, rid))
    for visible in ("ann@x.com", "+91 98765 43210", "github.com/ann", "linkedin.com/in/ann", "ann.dev", "folio.io"): assert visible in t_
    assert "https://linkedin.com/in/ann" not in t_ and "https://github.com/ann" not in t_      # visible text drops the scheme; the link target keeps it
def test_pdf_unsafe_links_never_clickable(client):
    reg(client)
    rid = new_resume(client, template="modern", email="not-an-email", phone="call me maybe", links="javascript:alert(1)\nfile:///etc/passwd\ndata:text/html,hi\nftp://x.com/f\nvbscript:x\nJaVaScRiPt:alert(2)",
                     proj_url=["javascript:alert(1)"], cert_url=["data:text/html,x"], exp_desc=["javascript:alert(1) file:///x ftp://y.com http://ok.com"])
    for t in ("classic", "compact"): post(client, f"/resumes/{rid}/edit", None, template=t)
    for t in ("modern", "classic", "compact"):
        post(client, f"/resumes/{rid}/edit", None, template=t, email="not-an-email", phone="call me maybe", links="javascript:alert(1)\nfile:///etc/passwd\ndata:text/html,hi\nftp://x.com/f\nvbscript:x\nJaVaScRiPt:alert(2)",
             proj_url=["javascript:alert(1)"], cert_url=["data:text/html,x"], exp_desc=["javascript:alert(1) file:///x ftp://y.com http://ok.com"])
        data = pdf(client, rid); found = [u for page in uris(data) for u in page]
        assert found == ["http://ok.com"], (t, found)
        assert "javascript:alert(1)" in text(data) and "file:///etc/passwd" in text(data)   # still shown as plain text
    with client.application.app_context(): c = Certification.query.one(); assert c.url == ""
    assert "javascript" not in client.post("/resumes/preview", data={**FULL, "links": "javascript:alert(1)", "proj_url": ["javascript:alert(1)"]}).get_data(as_text=True).replace("javascript:alert(1)", "").lower()
@pytest.mark.parametrize("value, slot, expected", [
    ("ann@x.com", "email", "mailto:ann@x.com"), ("mailto:ann@x.com", None, "mailto:ann@x.com"), ("+1 (555) 010-9999", "phone", "tel:+15550109999"), ("98765 43210", "phone", "tel:9876543210"),
    ("2020 - 2024", "url", None), ("2020-24", "link", None), ("12345", "location", None), ("github.com/a", "link", "https://github.com/a"), ("HTTP://Example.com/x", "url", "HTTP://Example.com/x"),
    ("javascript:alert(1)", None, None), ("file:///etc/passwd", None, None), ("ftp://a.com/x", None, None), ("data:text/html,<b>", "url", None), ("https://", "url", None),
    ("a@b", "email", None), ("hello world", None, None), ("http://a.com/x y", "url", None), ("ann@x.com", "phone", None), ("+91 98765 43210", "email", None), ("example.com:8080/p", "link", "https://example.com:8080/p")])
def test_link_uri_rules(value, slot, expected): assert link_uri(value, slot) == expected
def test_pdf_many_links_long_urls_multipage(client):
    reg(client); n = 40; longurl = "https://example.com/" + "a" * 300
    rid = new_resume(client, template="modern", links=longurl + "\ngithub.com/ann", exp_company=[f"Co{i}" for i in range(n)], exp_role=["Dev"] * n, exp_years=["2020"] * n,
                     exp_desc=[f"Line\nDetails https://example.org/{i}\nmore text here" for i in range(n)])
    data = pdf(client, rid); pages = uris(data)
    assert len(pages) >= 3 and longurl in pages[0] and "https://github.com/ann" in pages[0]
    assert sorted(u for p in pages for u in p if "example.org/" in u) == sorted(f"https://example.org/{i}" for i in range(n)) and any("example.org" in u for u in pages[1])
    for t in ("classic", "compact"):
        post(client, f"/resumes/{rid}/edit", None, template=t, links=longurl, exp_company=[f"Co{i}" for i in range(n)], exp_role=["Dev"] * n, exp_years=["2020"] * n, exp_desc=[f"x https://example.org/{i}" for i in range(n)])
        assert longurl in uris(pdf(client, rid))[0]
def test_html_preview_links(client):
    reg(client)
    h = client.post("/resumes/preview", data={**FULL, **LINKS, "links": LINKS["links"] + "\njavascript:alert(1)", "template": "classic", "summary": "<script>alert(1)</script> https://s.example/x"}).get_data(as_text=True)
    for u in ("mailto:ann@x.com", "tel:+919876543210", "https://github.com/ann", "https://folio.io", "https://credly.com/b/1", "https://example.org/a?x=1&amp;y=2", "https://s.example/x"): assert f'href="{u}"' in h, u
    assert 'rel="noopener noreferrer"' in h and 'href="javascript' not in h and "<script>alert(1)" not in h and "&lt;script&gt;" in h
# ---------------- schema upgrade for existing installations
def test_schema_upgrade_keeps_existing_data():
    path = os.path.join(tempfile.mkdtemp(), "old.db"); con = sqlite3.connect(path)
    con.executescript("""CREATE TABLE resumes (id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, title VARCHAR(120) NOT NULL, template VARCHAR(30), full_name VARCHAR(120), headline VARCHAR(160),
        email VARCHAR(190), phone VARCHAR(40), location VARCHAR(120), links TEXT, summary TEXT, updated_at DATETIME);
      CREATE TABLE certifications (id INTEGER PRIMARY KEY, resume_id INTEGER, portfolio_id INTEGER, name VARCHAR(200), issuer VARCHAR(200));
      INSERT INTO resumes (id, user_id, title, template, full_name) VALUES (7, 1, 'Old resume', 'modern', 'Old Name');
      INSERT INTO certifications (resume_id, name, issuer) VALUES (7, 'Old cert', 'Org');""")
    con.commit(); con.close()
    class Cfg(TestConfig): SQLALCHEMY_DATABASE_URI = "sqlite:///" + path
    for _ in range(2):                                                                 # second start must be a harmless no-op
        app = create_app(Cfg)
        with app.app_context():
            r = Resume.query.one(); assert (r.id, r.title, r.photo) == (7, "Old resume", "")
            c = Certification.query.one(); assert (c.name, c.url) == ("Old cert", "")
            db.session.remove(); db.engine.dispose()
def test_new_forms_do_not_prefill_the_word_none(client):
    reg(client)
    for url in ("/resumes/new", "/portfolio/edit"):
        h = client.get(url).get_data(as_text=True)
        assert ">None<" not in h and ">None\n" not in h and 'value="None"' not in h, url
        import re
        assert not re.search(r"<textarea[^>]*>\s*None\s*</textarea>", h), url
    rid = new_resume(client, summary="", links="")
    with client.application.app_context(): r = db.session.get(Resume, rid); assert (r.summary, r.links) == ("", "")
    assert "None" not in client.post("/resumes/preview", data={"title": "t", "template": "classic"}).get_data(as_text=True).split("</style>")[1]
# ---------------- Windows-style file locking (a file that is still open cannot be deleted)
def _is_open(path):
    fd_dir = "/proc/self/fd"
    if not os.path.isdir(fd_dir): return False                  # on Windows the OS enforces this itself
    real = os.path.realpath(path)
    for fd in os.listdir(fd_dir):
        try:
            if os.path.realpath(os.readlink(os.path.join(fd_dir, fd))) == real: return True
        except OSError: pass
    return False
@pytest.fixture
def windows_like_locking(monkeypatch):
    real_remove = os.remove
    def remove(path, *a, **k):
        if _is_open(path): raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        return real_remove(path, *a, **k)
    monkeypatch.setattr(os, "remove", remove)
def test_replacement_cleanup_works_even_when_a_photo_response_is_still_referenced(client, windows_like_locking):
    reg(client); rid = new_resume(client, img()); first = photo_name(client, rid)
    served = client.get(f"/resumes/{rid}/photo"); assert served.data == img()      # `served` stays alive, as in test_upload_replace_remove
    post(client, f"/resumes/{rid}/edit", img("JPEG"), name="new.jpg"); second = photo_name(client, rid)
    assert second != first and not os.path.exists(os.path.join(folder(client), first)) and os.path.exists(os.path.join(folder(client), second))
    again = client.get(f"/resumes/{rid}/photo"); assert again.status_code == 200 and again.mimetype == "image/jpeg" and again.data == img("JPEG")
    post(client, f"/resumes/{rid}/edit", img(), name="third.png"); third = photo_name(client, rid)                   # repeated replacement
    assert not os.path.exists(os.path.join(folder(client), second)) and os.listdir(folder(client)) == [third]
    post(client, f"/resumes/{rid}/edit", None, remove_photo="1"); assert os.listdir(folder(client)) == [] and photo_name(client, rid) == ""
def test_old_photo_survives_until_the_new_one_is_saved(client, monkeypatch):
    reg(client); rid = new_resume(client, img()); old = photo_name(client, rid)
    assert post(client, f"/resumes/{rid}/edit", b"not an image", name="bad.png").status_code == 400                  # rejected before anything is deleted
    assert photo_name(client, rid) == old and os.path.exists(os.path.join(folder(client), old))
    def boom(): raise RuntimeError("database down")
    monkeypatch.setattr(db.session, "commit", boom)
    with pytest.raises(RuntimeError): post(client, f"/resumes/{rid}/edit", img("JPEG"), name="new.jpg")
    monkeypatch.undo()
    assert os.listdir(folder(client)) == [old] and photo_name(client, rid) == old                                    # old kept, orphan new file removed
def test_cleanup_never_touches_other_users_or_missing_files(client):
    reg(client); mine = new_resume(client, img()); client.post("/logout"); reg(client, "b@x.com"); theirs = new_resume(client, img())
    other_file = photo_name(client, mine); os.remove(os.path.join(folder(client), photo_name(client, theirs)))      # simulate a missing file
    assert post(client, f"/resumes/{theirs}/edit", img("JPEG"), name="n.jpg").status_code == 302                    # missing old file is not an error
    assert post(client, f"/resumes/{theirs}/edit", None, remove_photo="1").status_code == 302
    assert os.path.exists(os.path.join(folder(client), other_file))                                                  # the other user's file is untouched
    assert client.post(f"/resumes/{theirs}/delete").status_code == 302 and os.path.exists(os.path.join(folder(client), other_file))
    client.post("/logout"); client.post("/login", data={"email": "a@x.com", "password": "password1"})
    assert client.post(f"/resumes/{mine}/delete").status_code == 302 and not os.path.exists(os.path.join(folder(client), other_file))
