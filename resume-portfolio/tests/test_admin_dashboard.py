import re
import pytest
from app import create_app
from app.admin import is_last_active_admin
from app.models import db, User, Resume, Portfolio
from config import TestConfig
from test_app import client, reg
def mk(client, email, name="Person", admin=False, active=True):
    with client.application.app_context():
        u = User(name=name, email=email, is_admin=admin, is_active=active); u.set_password("password1")
        db.session.add(u); db.session.commit(); return u.id
def login(c, email): return c.post("/login", data={"email": email, "password": "password1"})
def admin_client(client, email="admin@x.com"):
    mk(client, email, "Admin", admin=True); login(client, email); return client
def get(client, email):
    with client.application.app_context(): return User.query.filter_by(email=email).first()
def stat(html, key): return int(re.search(rf'data-stat="{key}">(\d+)<', html).group(1))
def test_anonymous_redirected_to_login(client):
    for u in ("/admin/", "/admin/users", "/admin/users/1"):
        r = client.get(u); assert r.status_code == 302 and "/login" in r.headers["Location"]
def test_regular_user_gets_403_everywhere_and_nothing_changes(client):
    mk(client, "victim@x.com"); reg(client)
    for u in ("/admin/", "/admin/users", "/admin/users?q=a", "/admin/users/1", "/admin/users/1/delete"): assert client.get(u).status_code == 403, u
    assert client.post("/admin/users/1/active", data={"state": "0"}).status_code == 403
    assert client.post("/admin/users/1/delete").status_code == 403
    assert get(client, "victim@x.com") is not None and get(client, "victim@x.com").is_active
    assert b"Admin</a>" not in client.get("/dashboard").data
def test_public_registration_never_makes_admin(client):
    client.post("/register", data={"name": "E", "email": "e@x.com", "password": "password1", "is_admin": "1"})
    assert not get(client, "e@x.com").is_admin and client.get("/admin/").status_code == 403
def test_admin_dashboard_stats_and_recent(client):
    admin_client(client)
    a, b = mk(client, "a@x.com", "Alice"), mk(client, "b@x.com", "Bob")
    with client.application.app_context():
        db.session.add_all([Resume(user_id=a, title="R1"), Resume(user_id=a, title="R2"), Resume(user_id=b, title="R3"),
                            Portfolio(user_id=a, slug="alice", published=True), Portfolio(user_id=b, slug="bobby", published=False)]); db.session.commit()
    r = client.get("/admin/"); h = r.get_data(as_text=True)
    assert r.status_code == 200 and (stat(h, "users"), stat(h, "resumes"), stat(h, "portfolios"), stat(h, "published")) == (3, 3, 2, 1)
    assert "Alice" in h and "Bob" in h and "Admin</a>" in h
    for secret in ("password_hash", "scrypt"): assert secret not in h
def test_recent_registrations_limited_to_five(client):
    admin_client(client)
    for i in range(7): mk(client, f"u{i}@x.com", f"User{i}")
    h = client.get("/admin/").get_data(as_text=True)
    assert "User6" in h and "User2" in h and "User1" not in h and "User0" not in h
def test_user_list_search_and_detail(client):
    admin_client(client); mk(client, "alice@corp.com", "Alice Smith"); mk(client, "bob@home.org", "Bob 100%")
    h = lambda q: client.get("/admin/users", query_string={"q": q}).get_data(as_text=True)
    assert "Alice Smith" in h("alice") and "Bob" not in h("alice")
    assert "Alice Smith" in h("SMITH") and "Alice Smith" in h("corp.com") and "bob@home.org" not in h("corp")
    assert "Bob 100%" in h("100%") and "Alice" not in h("100%") and "Alice" not in h("%")
    assert "No users match" in h("zzz")
    assert "Alice Smith" in h("") and "Bob 100%" in h("")
    uid = get(client, "alice@corp.com").id
    d = client.get(f"/admin/users/{uid}"); t = d.get_data(as_text=True)
    assert d.status_code == 200 and "alice@corp.com" in t and "Registered" in t and "scrypt" not in t
    assert "scrypt" not in t and client.get("/admin/users/9999").status_code == 404
def test_deactivate_activate_and_login_block(client):
    admin_client(client); uid = mk(client, "u@x.com")
    other = client.application.test_client(); assert login(other, "u@x.com").status_code == 302 and other.get("/dashboard").status_code == 200
    client.post(f"/admin/users/{uid}/active", data={"state": "0"})
    assert not get(client, "u@x.com").is_active
    assert other.get("/dashboard").status_code == 302
    fresh = client.application.test_client(); r = login(fresh, "u@x.com")
    assert r.status_code == 403 and b"deactivated" in r.data and fresh.get("/dashboard").status_code == 302
    assert b"incorrect" in login(fresh, "nobody@x.com").data
    client.post(f"/admin/users/{uid}/active", data={"state": "1"})
    assert get(client, "u@x.com").is_active and login(fresh, "u@x.com").status_code == 302
def test_delete_requires_confirmation_and_cascades(client):
    admin_client(client); uid = mk(client, "u@x.com")
    with client.application.app_context():
        db.session.add_all([Resume(user_id=uid, title="R"), Portfolio(user_id=uid, slug="gone", published=True)]); db.session.commit()
    c = client.get(f"/admin/users/{uid}/delete"); assert c.status_code == 200 and b"permanently" in c.data and get(client, "u@x.com")
    r = client.post(f"/admin/users/{uid}/delete"); assert r.status_code == 302
    with client.application.app_context(): assert User.query.filter_by(email="u@x.com").count() == 0 and Resume.query.count() == 0 and Portfolio.query.count() == 0
    assert client.get("/portfolio/gone").status_code == 404
def test_cannot_deactivate_or_delete_self(client):
    admin_client(client); me = get(client, "admin@x.com").id
    client.post(f"/admin/users/{me}/active", data={"state": "0"})
    assert get(client, "admin@x.com").is_active
    assert client.post(f"/admin/users/{me}/delete").status_code == 302 and get(client, "admin@x.com")
    assert b"own account" in client.get(f"/admin/users/{me}/delete", follow_redirects=True).data
    assert client.get("/admin/").status_code == 200
def test_last_active_admin_protection(client):
    admin_client(client); me = get(client, "admin@x.com")
    with client.application.app_context():
        assert is_last_active_admin(db.session.get(User, me.id))
    other = mk(client, "second@x.com", "Second", admin=True)
    with client.application.app_context():
        assert not is_last_active_admin(db.session.get(User, me.id)) and not is_last_active_admin(db.session.get(User, other))
    client.post(f"/admin/users/{other}/active", data={"state": "0"})          # allowed: another active admin remains
    assert not get(client, "second@x.com").is_active
    with client.application.app_context(): assert is_last_active_admin(db.session.get(User, me.id))
    mk(client, "third@x.com", "Third", admin=True)
    assert client.post(f"/admin/users/{get(client, 'third@x.com').id}/delete").status_code == 302 and get(client, "third@x.com") is None
    assert client.post(f"/admin/users/{other}/delete").status_code == 302 and get(client, "second@x.com") is None   # inactive admin may go
    assert get(client, "admin@x.com").is_active
def test_csrf_enforced_on_admin_actions():
    class Csrf(TestConfig): WTF_CSRF_ENABLED = True
    app = create_app(Csrf)
    with app.app_context():
        a = User(name="A", email="a@x.com", is_admin=True); a.set_password("password1"); v = User(name="V", email="v@x.com"); v.set_password("password1")
        db.session.add_all([a, v]); db.session.commit(); aid, vid = a.id, v.id
    c = app.test_client()
    with c.session_transaction() as s: s["uid"] = aid
    assert c.post(f"/admin/users/{vid}/active", data={"state": "0"}).status_code == 400
    assert c.post(f"/admin/users/{vid}/delete").status_code == 400
    with app.app_context():
        assert db.session.get(User, vid).is_active
        db.drop_all()
