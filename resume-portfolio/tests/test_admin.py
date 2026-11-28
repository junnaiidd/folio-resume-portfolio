from test_app import client, reg
from app.models import User
ENV = {"ADMIN_EMAIL": "Root@Example.com", "ADMIN_PASSWORD": "a-long-secret-1", "ADMIN_NAME": "Root"}
def run(client, env):
    return client.application.test_cli_runner().invoke(args=["create-admin"], env=env)
def users(client):
    with client.application.app_context(): return {u.email: u for u in User.query.all()}
def test_no_admin_seeded_by_default(client):
    assert users(client) == {}
def test_create_admin_from_env(client):
    r = run(client, ENV); assert r.exit_code == 0 and "Created admin" in r.output and "a-long-secret-1" not in r.output
    u = users(client)["root@example.com"]
    assert u.is_admin and u.password_hash != ENV["ADMIN_PASSWORD"] and u.check_password(ENV["ADMIN_PASSWORD"])
    client.post("/login", data={"email": "root@example.com", "password": ENV["ADMIN_PASSWORD"]}); assert client.get("/dashboard").status_code == 200
def test_requires_valid_env(client):
    assert run(client, {"ADMIN_EMAIL": "", "ADMIN_PASSWORD": "a-long-secret-1"}).exit_code != 0
    assert run(client, {"ADMIN_EMAIL": "a@b.co", "ADMIN_PASSWORD": "short"}).exit_code != 0
    assert run(client, {"ADMIN_EMAIL": "a@b.co", "ADMIN_PASSWORD": ""}).exit_code != 0
    assert users(client) == {}
def test_idempotent_and_promotes_without_password_change(client):
    run(client, ENV); r = run(client, {**ENV, "ADMIN_PASSWORD": "different-pass-99"})
    assert "already an admin" in r.output and users(client)["root@example.com"].check_password(ENV["ADMIN_PASSWORD"])
    reg(client, "u@x.com"); client.post("/logout")
    assert not users(client)["u@x.com"].is_admin
    assert "Promoted" in run(client, {"ADMIN_EMAIL": "u@x.com"}).output
    u = users(client)["u@x.com"]; assert u.is_admin and u.check_password("password1")
def test_registration_cannot_set_admin(client):
    for extra in ({"is_admin": "1"}, {"is_admin": "true", "role": "admin", "admin": "1"}):
        client.post("/register", data={"name": "Eve", "email": f"e{len(extra)}@x.com", "password": "password1", **extra}); client.post("/logout")
    assert all(not u.is_admin for u in users(client).values()) and len(users(client)) == 2
