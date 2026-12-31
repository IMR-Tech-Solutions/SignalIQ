"""Integration checks. Use an isolated local Compose cluster."""

import os
import secrets
from uuid import uuid4

import psycopg
import pytest
from bootstrap import bootstrap
from db import audit, connection, imr, migrate, scope
from fastapi.testclient import TestClient
from jobs import maintenance
from main import app
from psycopg import sql
from security import NewUser

secret = secrets.token_urlsafe()
address = "admin@example.com"


@pytest.fixture(scope="module", autouse=True)
def isolated():
    with pytest.MonkeyPatch.context() as env:
        name = "check_" + uuid4().hex
        with psycopg.connect(os.environ["MIGRATION_URL"], autocommit=True) as root:
            root.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            try:
                for key in ("MIGRATION_URL", "DATABASE_URL"):
                    env.setenv(key, os.environ[key].rsplit("/", 1)[0] + "/" + name)
                # Disposable databases still share one PostgreSQL login role.
                # Its ALTER ROLE must be serialized on the common maintenance DB.
                root.execute("SELECT pg_advisory_lock(214766)")
                try:
                    migrate()
                    migrate()
                finally:
                    root.execute("SELECT pg_advisory_unlock(214766)")
                bootstrap(
                    NewUser(
                        name="Test Admin", role="Admin", email=address, password=secret
                    )
                )
                yield
            finally:
                root.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def client():
    return TestClient(app, base_url="https://testserver", headers={"X-SignalIQ": "1"})


def login(email=address, password=secret):
    c = client()
    response = c.post("/api/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    assert "HttpOnly" in response.headers["set-cookie"]
    return c


def test_auth():
    assert TestClient(app).post("/api/login", json={}).status_code == 403
    c = client()
    assert c.get("/api/me").status_code == 401
    assert (
        c.post("/api/login", json={"email": address, "password": "wrong"}).status_code
        == 401
    )
    c = login()
    assert c.get("/api/platform").status_code == 200
    assert c.get("/api/me").json()["user"]["platform_admin"]
    assert c.patch("/api/settings", json={"timezone": "Asia/Tokyo"}).status_code == 200
    assert c.get("/api/me").json()["timezone"] == "Asia/Tokyo"
    old = c.cookies["siq_session"]
    assert c.post("/api/logout").status_code == 200
    c.cookies.set("siq_session", old)
    assert c.get("/api/me").status_code == 401


def test_access():
    a = login()
    for role in ["Manager", "Executive"]:
        email = role.lower() + "@example.com"
        data = {"email": email, "name": role, "role": role, "password": secret}
        assert a.post("/api/team", json=data).status_code == 201
        assert a.post("/api/team", json=data).status_code == 409
        c = login(email)
        assert c.get("/api/team").status_code == 403
        assert (
            c.post(
                "/api/password", json={"current": secret, "password": secret + "new"}
            ).status_code
            == 200
        )
        assert c.get("/api/team").status_code == (200 if role == "Manager" else 403)
        assert c.get("/api/platform").status_code == 403
        assert c.get("/api/settings").status_code == 403
        assert c.post("/api/team", json=data).status_code == 403
        uid = c.get("/api/me").json()["user"]["id"]
        path = "/api/team/" + uid
        assert a.patch(
            path, json={"role": role, "commercial_owner": True}
        ).status_code == (200 if role == "Manager" else 422)
        assert a.patch(path, json={"role": role, "active": False}).status_code == 200
        assert c.get("/api/me").status_code == 401
    assert (
        a.patch(
            "/api/team/" + a.get("/api/me").json()["user"]["id"],
            json={"role": "Manager"},
        ).status_code
        == 409
    )


def test_isolation():
    with psycopg.connect(os.environ["MIGRATION_URL"]) as root:
        other = root.execute(
            "INSERT INTO platform.workspace(slug,name) VALUES('test','test') RETURNING id"
        ).fetchone()[0]
    with connection() as db:
        assert db.execute("SELECT * FROM tenant.member").fetchall() == []
        first = imr(db)
        assert db.execute("SELECT * FROM tenant.member").fetchall()
        scope(db, other)
        assert db.execute("SELECT * FROM tenant.member").fetchall() == []
        assert db.execute("UPDATE tenant.setting SET timezone='UTC'").rowcount == 0
        audit(db, "test", "isolation")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            db.execute(
                "INSERT INTO tenant.role(workspace_id,name) VALUES (%s,'Manager')",
                (first["id"],),
            )


def test_audit_and_expiry():
    c = login()
    with psycopg.connect(os.environ["MIGRATION_URL"]) as root:
        audit(root, "test", "expire")
        imr_id = root.execute(
            "SELECT id FROM platform.workspace WHERE slug='imr'"
        ).fetchone()[0]
        scope(root, imr_id)
        root.execute("UPDATE tenant.session SET expires=now()")
        history = root.execute("SELECT * FROM tenant.audit").fetchall()
        assert (
            history
            and "token_hash" not in str(history)
            and "password_hash" not in str(history)
        )
    assert c.get("/api/me").status_code == 401
    maintenance()
    with connection() as db:
        imr(db)
        assert db.execute("SELECT * FROM tenant.session").fetchall() == []


def test_owner_transfer():
    a = login()
    for name in ["First", "Second"]:
        created = a.post(
            "/api/team",
            json={
                "name": name,
                "role": "Manager",
                "commercial_owner": True,
                "password": secret,
                "email": name + "@example.com",
            },
        )
        assert created.status_code == 201
        team = a.get("/api/team").json()
        assert [m["name"] for m in team if m["commercial_owner"]] == [name]
    failed = a.patch(
        "/api/team/" + str(uuid4()), json={"role": "Manager", "commercial_owner": True}
    )
    assert failed.status_code == 404
    team = a.get("/api/team").json()
    assert [m["name"] for m in team if m["commercial_owner"]] == ["Second"]


def test_rate_limit():
    c = client()
    attempt = {"email": uuid4().hex + "@example.com", "password": "wrong"}
    for _ in range(10):
        assert c.post("/api/login", json=attempt).status_code == 401
    assert c.post("/api/login", json=attempt).status_code == 429
