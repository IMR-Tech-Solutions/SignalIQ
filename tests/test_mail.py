import os
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from urllib.parse import parse_qs, urlsplit
from uuid import UUID, uuid4

import delivery
import mail_transport as transport
import outreach
import psycopg
import pytest
import test_drafts as drafting
from db import connection, imr, scope
from test_discovery import post
from test_foundation import isolated  # noqa:F401

pytestmark = pytest.mark.usefixtures("isolated")


@pytest.fixture(scope="module")
def people(isolated):  # noqa:F811
    return drafting.team.__wrapped__(isolated)


def fakes(monkeypatch):
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", "s" * 64)
    sent = []
    events = []

    def submit(address, cfg, token, msg):
        assert cfg["password"] == "dummy-mail-password"
        sent.append(msg)
        return "Sent"

    def scan(address, cfg, token, valid, cursor, threads):
        result = []
        if events:
            hit = transport.classify(events.pop(0), threads)
            if hit:
                result.append({**hit, "uid": str(cursor + 1)})
        return result, cursor + 1, True

    monkeypatch.setattr(transport, "verify", lambda *_: (18, 20))
    monkeypatch.setattr(
        transport, "records", lambda *_: dict.fromkeys(("SPF", "DKIM", "DMARC"), True)
    )
    monkeypatch.setattr(transport, "scan", scan)
    monkeypatch.setattr(transport, "submit", submit)
    return sent, events


def connect(e):
    return post(
        e,
        "/api/mail/connect",
        {
            "provider": "SMTP",
            "smtp": "mail.example.com",
            "imap": "mail.example.com",
            "selector": "demo",
            "password": "dummy-mail-password",
            "signature": "Research team",
        },
    )


def approve(people, monkeypatch, name, each=False):
    a, m, e, svc = people
    path, who = drafting.setup(people, monkeypatch, name, each)
    x = post(e, path + "/generate", {"version": 0})
    x = post(
        e,
        path + "/approve",
        {"version": 1, "content": x["content"], "day": 0 if each else -1},
    )
    assert x["approved"]
    return path, who


def info(c):
    res = c.get("/api/mail")
    assert res.status_code == 200, res.text
    return res.json()


def request(e):
    data = info(e)
    approved = data["ready"][0]
    return {
        "signal_id": approved["id"],
        "version": approved["version"],
        "mailbox_version": data["mailbox"]["version"],
        "policy_version": data["policy"]["version"],
        "zone": "UTC",
    }


def worker(e):
    with connection() as db:
        workspace = imr(db)["id"]
    delivery.run(workspace, UUID(e.get("/api/me").json()["user"]["id"]))


def test_window_and_thread():
    p = outreach.Policy().model_dump()
    assert (p["daily"], p["gap"], p["start"], p["end"]) == (50, 3, 9, 17)
    for hour, want in [(13, False), (14, True), (21, True), (22, False)]:
        assert (
            delivery.window(
                datetime(2026, 1, 5, hour, tzinfo=UTC), "America/New_York", p
            )
            == want
        )
    msg = EmailMessage()
    msg["From"] = "Person <buyer@example.org>"
    msg["In-Reply-To"] = "<one@sender.example>"
    msg.set_content("Thanks for this.\n\nOn Friday, Alex wrote:\n> Reply unsubscribe")
    threads = {"<one@sender.example>": {"recipient": "buyer@example.org", "id": 1}}
    assert transport.classify(msg.as_bytes(), threads)["kind"] == "Reply"
    assert transport.classify(msg.as_bytes(), {}) is None
    raw = b"From: mailer-daemon@example.org\r\nContent-Type: multipart/report; report-type=delivery-status; boundary=b\r\n\r\n--b\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; example.org\r\n\r\nFinal-Recipient: rfc822; buyer@example.org\r\nAction: failed\r\nStatus: 5.1.1\r\n\r\n--b\r\nContent-Type: message/rfc822\r\n\r\nMessage-ID: <one@sender.example>\r\n\r\n--b--\r\n"
    assert transport.classify(raw, threads)["kind"] == "Bounced"
    with pytest.raises(transport.MailError):
        transport.public_socket("127.0.0.1", 993, 1)


def test_delivery(people, monkeypatch):
    a, m, e, _ = people
    sent, events = fakes(monkeypatch)
    connect(e)
    path, who = approve(people, monkeypatch, "Jupiter")
    assert not info(m)["ready"]
    assert not info(e)["policy"]["enabled"]
    assert e.post("/api/mail/queue", json=request(e)).status_code == 409
    assert e.post("/api/mail/policy", json={"enabled": True}).status_code == 403
    post(a, "/api/mail/policy", {"enabled": True})
    req = request(e)
    post(e, "/api/mail/queue", req)
    assert e.post("/api/mail/queue", json=req).status_code == 409
    at = datetime.now(UTC).replace(hour=18) + timedelta(days=1)
    monkeypatch.setattr(outreach, "now", lambda: at)
    worker(e)
    assert not sent and "working hours" in info(e)["sequences"][0]["reason"]
    at += timedelta(hours=16)
    worker(e)
    assert len(sent) == 1 and "unsubscribe" in sent[0].get_content()
    assert (
        sent[0]["To"] == who["email"]
        and sent[0]["From"] == "profile-executive@example.com"
    )
    worker(e)
    assert len(sent) == 1
    s = info(e)["sequences"][0]
    assert s["state"] == "Active" and len(s["steps"]) == 9
    assert datetime.fromisoformat(s["steps"][1]["due"]) == at + timedelta(days=3)
    at += timedelta(days=3)
    worker(e)
    assert len(sent) == 2 and sent[1]["In-Reply-To"] == sent[0]["Message-ID"]
    msg = EmailMessage()
    msg["From"] = who["email"]
    msg["References"] = sent[0]["Message-ID"]
    msg.set_content("Please unsubscribe me")
    events.append(msg.as_bytes())
    at += timedelta(days=5)
    worker(e)
    assert len(sent) == 2
    end = info(m)["sequences"][0]
    assert end["state"] == "Opted out" and end["steps"][2]["state"] == "Cancelled"
    assert e.get(path).json()["stale"]
    assert info(a)["blocks"][0]["target"] == who["email"]
    with psycopg.connect(os.environ["MIGRATION_URL"]) as db:
        assert not db.execute(
            "SELECT FROM tenant.audit WHERE new_state::text LIKE '%dummy-mail-password%' OR new_state ? 'cipher'"
        ).fetchone()
    with connection() as db:
        scope(db, uuid4())
        assert db.execute(
            "SELECT tenant.contact_suppressed(%s) AS blocked", (who["email"],)
        ).fetchone()["blocked"]
        for table in (
            "mailbox",
            "mail_sequence",
            "mail_message",
            "mail_step",
            "mail_reply",
        ):
            assert not db.execute("SELECT FROM tenant." + table).fetchone()


def test_per_step_and_stop(people, monkeypatch):
    a, m, e, _ = people
    sent, _ = fakes(monkeypatch)
    p, _ = approve(people, monkeypatch, "Saturn", True)
    post(e, "/api/mail/queue", request(e))
    at = datetime.now(UTC).replace(hour=10) + timedelta(days=11)
    monkeypatch.setattr(outreach, "now", lambda: at)
    worker(e)
    assert len(sent) == 1
    at += timedelta(days=3)
    worker(e)
    assert len(sent) == 1
    x = e.get(p).json()
    d = {"day": 3, "content": x["content"], "version": x["version"]}
    assert m.post(p + "/approve", json=d).status_code == 409
    post(e, p + "/approve", d)
    worker(e)
    assert len(sent) == 2
    s = next(row for row in info(m)["sequences"] if row["state"] == "Active")
    post(m, "/api/mail/stop/" + s["id"], {})
    assert info(e)["sequences"][0]["state"] == "Stopped"


def test_unknown_and_bounce(people, monkeypatch):
    a, m, e, _ = people
    fakes(monkeypatch)
    at = datetime.now(UTC).replace(hour=10) + timedelta(days=21)
    monkeypatch.setattr(outreach, "now", lambda: at)
    attempts = []

    def uncertain(*args):
        attempts.append(1)
        return "Unknown"

    monkeypatch.setattr(transport, "submit", uncertain)
    approve(people, monkeypatch, "Mars")
    post(e, "/api/mail/queue", request(e))
    worker(e)
    worker(e)
    assert len(attempts) == 1
    assert any(r["state"] == "Review" for r in info(e)["sequences"])
    approve(people, monkeypatch, "Venus")
    post(e, "/api/mail/queue", request(e))
    at += timedelta(seconds=179)
    worker(e)
    assert len(attempts) == 1
    monkeypatch.setattr(transport, "submit", lambda *_: "Bounced")
    at += timedelta(seconds=1)
    worker(e)
    assert any(r["state"] == "Bounced" for r in info(e)["sequences"])
    assert any(r["target"] == "venus@example.com" for r in info(a)["blocks"])


def test_quota(monkeypatch):
    # Isolate the global ceiling and spacing from the database-backed domain checks.
    monkeypatch.setattr(delivery.health, "throttle", lambda *_: None)
    at = datetime.now(UTC).replace(hour=12)
    limits = {"used": 50, "latest": at - timedelta(minutes=10)}
    monkeypatch.setattr(
        delivery, "one", lambda *args: {**limits, "total": 1, "known": False}
    )
    args = [
        None,
        {"id": uuid4()},
        {"zone": "UTC", "recipient": "example@example.org", "company_id": uuid4()},
        outreach.Policy().model_dump(),
        at,
    ]
    assert delivery.allowed(*args) == "Daily limit reached"
    limits["used"] = 49
    assert delivery.allowed(*args) is None
    limits["latest"] = at - timedelta(minutes=2)
    assert delivery.allowed(*args) == "Minimum send gap"


def test_suppression(people, monkeypatch):
    a, m, e, _ = people
    sent, _ = fakes(monkeypatch)
    approve(people, monkeypatch, "Neptune")
    post(e, "/api/mail/queue", request(e))
    block = {"target": "Example.com", "reason": "Test domain opt-out"}
    assert e.post("/api/mail/block", json=block).status_code == 403
    post(a, "/api/mail/block", block)
    assert any(s["state"] == "Suppressed" for s in info(e)["sequences"])
    assert not info(e)["blocks"]
    assert not sent


def test_oauth(people, monkeypatch):
    a, m, e, _ = people
    fakes(monkeypatch)
    monkeypatch.setenv("GOOGLE_MAIL_CLIENT_ID", "example-id")
    monkeypatch.setenv("GOOGLE_MAIL_CLIENT_SECRET", "private-value")
    monkeypatch.setenv("MAIL_ORIGIN", "https://testserver")
    monkeypatch.setattr(
        transport, "authorize", lambda *_: ({"refresh": "fake-refresh"}, "dummy")
    )
    data = post(m, "/api/mail/connect", {"provider": "Gmail", "selector": "demo"})
    assert "private-value" not in data["url"]
    args = parse_qs(urlsplit(data["url"]).query)
    assert args["code_challenge_method"] == ["S256"]
    callback = "/api/mail/callback?state=" + args["state"][0] + "&code=dummy"
    assert (
        m.get(callback, follow_redirects=False).headers["location"]
        == "/?mail=connected"
    )
    assert (
        m.get(callback, follow_redirects=False).headers["location"] == "/?mail=failed"
    )
    assert "fake-refresh" not in str(info(m))
