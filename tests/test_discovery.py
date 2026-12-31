import os
import time
from datetime import date, timedelta
from uuid import uuid4

import hunter
import psycopg
import pytest
from db import connection, imr, scope
from test_foundation import isolated, login  # noqa: F401
from test_profile import person

pytestmark = pytest.mark.usefixtures("isolated")


def signal(c, name):
    co = c.post(
        "/api/master/companies",
        json={
            "legal_name": name,
            "domain": name + ".example.com",
            "country": "India",
            "source": "Public",
        },
    ).json()["id"]
    s = c.post(
        "/api/engine/manual",
        json={
            "company_id": co,
            "kind": "Partnership",
            "headline": "Channel " + name,
            "summary": "Local launch",
            "event_date": str(date.today()),
            "confidence": "High",
            "source": "https://example.com/" + name,
        },
    ).json()["id"]
    assert c.post("/api/engine/" + s + "/open", json={}).status_code == 200
    return "/api/discovery/" + s, co


def post(c, path, data):
    r = c.post(path, json=data)
    assert r.status_code == 200, r.text
    return r.json()


def decision(c, url, row, action):
    return post(
        c,
        url + "/decision",
        {"action": action, "email": row["email"], "observation": row["observation"]},
    )


def setup(c, monkeypatch, cap=10):
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", "a" * 64)
    cfg = c.get("/api/providers").json()
    current = next(r for r in cfg["providers"] if r["name"] == "Hunter.io")
    d = {"provider": "Hunter.io", "status": "Valid"}
    setting = {
        "name": d["provider"],
        "reuse": "Unchecked",
        "can_find": True,
        "can_verify": True,
        "version": current["version"],
        "credit_cap": cap,
        "priority": 1,
        "enabled": True,
        "key": "test-secret-dummy",
    }
    post(c, "/api/providers", setting)
    assert "test-secret-dummy" not in c.get("/api/providers").text
    with connection() as db:
        imr(db)
        assert (
            b"test-secret-dummy"
            not in db.execute("SELECT cipher FROM tenant.contact_provider").fetchone()[
                "cipher"
            ]
        )
    with psycopg.connect(os.environ["MIGRATION_URL"]) as db:
        assert not db.execute(
            "SELECT 1 FROM tenant.audit WHERE new_state::text LIKE '%test-secret-dummy%' OR new_state ? 'cipher'"
        ).fetchone()
    return setting


def test_contact_controls(monkeypatch):
    c = login()
    url, co = signal(c, "controlled")
    e = person(c, "Executive")
    assert e.get("/api/providers").status_code == 403
    assert e.get(url).status_code == 403
    assert e.post(url + "/find", json={}).status_code == 403
    cfg = setup(c, monkeypatch)
    assert (
        c.post(
            "/api/providers", json={**cfg, "name": "Apollo", "version": 0}
        ).status_code
        == 409
    )
    with connection() as db:
        scope(db, uuid4())
        assert not db.execute("SELECT * FROM tenant.contact_provider").fetchall()


def test_manual_reuse_and_risk(monkeypatch):
    c = login()
    setup(c, monkeypatch)
    url, co = signal(c, "manual")
    calls = []

    def transport(key, path, params):
        calls.append(path)
        return (
            200,
            {"X-Credits-Used": "0.5", "X-Credits-Unit": "credit"},
            {
                "status": "accept_all",
                "email": params["email"],
                "verification": {"date": str(date.today())},
            },
        )

    monkeypatch.setattr(hunter, "send", transport)
    who = {
        "full_name": "Example Person",
        "title": "Head of Strategy",
        "email": "p@manual.example.com",
        "source": "Meeting",
    }
    row = post(c, url + "/manual", who)["rows"][0]
    assert row["next"] == "Verify"
    assert "Stored contact" in post(c, url + "/find", {})["message"] and not calls
    row = decision(c, url, row, "verify")["rows"][0]
    assert row["next"] == "Review risk" and row["status"] == "Risky"
    assert decision(c, url, row, "verify")["rows"][0]["next"] == "Review risk"
    assert calls == ["email-verifier"]
    assert decision(c, url, row, "accept")["rows"][0]["next"] == "Risk accepted"
    assert decision(c, url, row, "skip")["rows"][0]["next"] == "Skipped"
    assert decision(c, url, row, "restore")["rows"][0]["next"] == "Review risk"
    assert (
        c.post(
            "/api/master/contacts",
            json={
                **who,
                "status": "Opted out",
                "found": str(date.today()),
                "verified": str(date.today()),
                "verifier": "Manual",
                "company_id": co,
            },
        ).status_code
        == 200
    )
    assert (
        decision(c, url, c.get(url).json()["rows"][0], "verify")["rows"][0]["next"]
        == "Blocked"
    )
    assert len(calls) == 1


def test_finder_and_domain(monkeypatch):
    c = login()
    setup(c, monkeypatch, 12)
    url, co = signal(c, "finder")
    calls = []

    def transport(key, path, params):
        assert key == "test-secret-dummy"
        calls.append((path, params))
        check = {"date": str(date.today() - timedelta(days=8)), "status": "valid"}
        data = (
            {"email": "person@finder.example.com", "verification": check, "score": 94}
            if path == "email-finder"
            else {
                "emails": [
                    {
                        "first_name": "Test",
                        "last_name": "Leader",
                        "value": "leader@market.example.com",
                        "position": "Head of strategy",
                        "confidence": 85,
                        "verification": check,
                    }
                ]
            }
        )
        return 200, {"X-Credits-Used": "1", "X-Credits-Unit": "credit"}, data

    monkeypatch.setattr(hunter, "send", transport)
    time.sleep(1.05)
    row = post(c, url + "/find", {"name": "Test Person", "role": "Head of strategy"})[
        "rows"
    ][0]
    assert calls[0][0] == "email-finder" and row["next"] == "Reusable"
    assert row["verified"] < row["found"] and row["provider_confidence"] == 94
    assert decision(c, url, row, "select")["rows"][0]["next"] == "Selected"
    assert (
        post(c, url + "/find", {})["rows"][0]["next"] == "Selected" and len(calls) == 1
    )
    url, co = signal(c, "market")
    time.sleep(1.05)
    row = post(c, url + "/find", {})["rows"][0]
    assert (
        calls[-1][0] == "domain-search"
        and "Head of strategy" in calls[-1][1]["job_titles"]
    )
    assert row["provider"] == "Hunter.io" and row["target"]
    assert post(c, url + "/find", {})["rows"][0]["next"] == "Reusable"
    assert len(calls) == 2
    assert c.get("/api/providers").json()["calls"][0]["credits"] == 1


def test_stale_and_pending(monkeypatch):
    c = login()
    setup(c, monkeypatch, 14)
    url, co = signal(c, "older")
    old = str(date.today() - timedelta(days=91))
    assert (
        c.post(
            "/api/master/contacts",
            json={
                "full_name": "Earlier Contact",
                "title": "Head of strategy",
                "company_id": co,
                "source": "Directory",
                "email": "work@older.example.com",
                "status": "Valid",
                "verified": old,
                "found": old,
                "verifier": "Manual",
            },
        ).status_code
        == 200
    )
    row = post(c, url + "/find", {})["rows"][0]
    assert row["next"] == "Re-verify"
    time.sleep(1.05)

    def pending(key, path, params):
        return 202, {"X-Credits-Used": "0"}, None

    monkeypatch.setattr(hunter, "send", pending)
    assert "pending" in decision(c, url, row, "verify")["message"]
    time.sleep(1.05)
    monkeypatch.setattr(
        hunter,
        "send",
        lambda key, path, params: (
            200,
            {},
            {
                "email": params["email"],
                "status": "invalid",
                "verification": {"date": str(date.today())},
            },
        ),
    )
    assert decision(c, url, row, "verify")["rows"][0]["next"] == "Invalid"
    setup(c, monkeypatch, 1)
    assert c.post(url + "/find", json={}).status_code == 409
    assert c.get("/api/providers").json()["calls"][0]["credits"] is None


def test_adapter_contract(monkeypatch):
    class Result:
        status = 200
        headers = {"X-Credits-Used": "0", "X-Credits-Unit": "search"}

        def read(self, limit):
            return b'{"data":{"emails":[]}}'

        def close(self):
            pass

    class Client:
        def __init__(self, host, **opts):
            assert host == "api.hunter.io" and opts["retries"] is False

        def request(self, method, path, **kwargs):
            assert method == "GET" and path.startswith("/v2/domain-search?")
            assert "api_key" not in path and "dummy-key" not in path
            assert "job_titles=Head+of+product" in path
            assert kwargs["headers"]["X-API-KEY"] == "dummy-key"
            assert not kwargs["redirect"]
            return Result()

        def close(self):
            pass

    monkeypatch.setattr(hunter.urllib3, "HTTPSConnectionPool", Client)
    adapter = hunter.Hunter(lambda op, params: hunter.send("dummy-key", op, params))
    status, headers, data = adapter.find_people(
        "example.com", ["Head of product"], 0, 5
    )
    assert status == 200 and headers["X-Credits-Used"] == "0" and data["emails"] == []
    assert hunter.verification({"status": "unknown"}, True) is None
    assert hunter.verification({"status": "valid"}, True) is None
    assert hunter.verification({"status": "disposable"}, True)[0] == "Invalid"
