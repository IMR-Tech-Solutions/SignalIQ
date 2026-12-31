import json
from datetime import UTC, date, datetime, timedelta

import llm
import partners
import pytest
import test_drafts
import test_mail
from db import audit, connection, imr
from test_discovery import decision, post
from test_foundation import isolated  # noqa:F401

pytestmark = pytest.mark.usefixtures("isolated")
root = "/api/partners"


def test_partner_path(isolated, monkeypatch):  # noqa:F811
    a, m, e, service = test_drafts.team.__wrapped__(isolated)
    data = m.get(root).json()
    assert len(data["plan"]["categories"]) == 20
    plan = data["plan"]
    assert not any(
        plan["campaigns"][1][k]
        for k in ("identify", "approach", "meet", "upper", "active")
    )
    plan["categories"][0]["service"] = service
    assert e.post(root + "/plan", json={**plan, "version": 0}).status_code == 403
    post(m, root + "/plan", {**plan, "version": 0})
    row = {
        "name": "Delta",
        "domain": "www.delta.example.com",
        "city": "Pune",
        "country": "India",
        "category": "1",
        "campaign": "India",
        "source": "Meeting",
    }
    assert (
        len(
            post(
                e,
                root + "/import/preview",
                {"text": "name,domain,city\nDelta,delta.example.com,Pune"},
            )["rows"]
        )
        == 1
    )
    post(e, root + "/import/add", {"rows": [row, row]})
    assert not post(e, root + "/import/preview", {"rows": [row]})["rows"]
    (p,) = e.get(root).json()["rows"]
    path = root + "/" + p["id"]
    d = {
        "version": 1,
        "owner": p["owner_id"],
        "action": "Review",
        "due": str(date.today()),
        "model": "Referrals",
        "relation": "Partner",
        "description": "Architectural planning",
        "checks": ["Confirm complementary services", "Confirm client overlap"],
    }
    assert e.post(path + "/save", json=d).status_code == 409
    assert (
        e.post(
            path + "/save",
            json={**d, "introduces": True, "action": "Send client details"},
        ).status_code
        == 409
    )
    post(e, path + "/save", {**d, "relation": "Direct client prospect"})
    assert e.post(path + "/pitch", json={}).status_code == 409
    post(e, path + "/save", {**d, "version": 2, "introduces": True})
    sid = post(e, path + "/pitch", {})["review"]
    url = "/api/discovery/" + sid
    assert e.get(url).json()["roles"] == ["Founder", "MD"]
    post(
        a,
        "/api/master/contacts",
        {
            "email": "builder@example.com",
            "source": "Meeting",
            "full_name": "Test Founder",
            "company_id": p["company_id"],
            "verified": str(date.today()),
            "found": str(date.today()),
            "verifier": "Manual",
            "status": "Valid",
        },
    )
    decision(e, url, e.get(url).json()["rows"][0], "select")
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    post(
        a,
        "/api/drafts/settings",
        {"enabled": True, "provider": "OpenAI", "model": "fixture", "version": 0},
    )

    def fake(url, headers, request):
        args = json.loads(request["messages"][-1]["content"])
        assert args["project"]["permission"] == "Anonymise"
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            test_drafts.sample(args["signal"]["headline"])
                        )
                    }
                }
            ]
        }

    monkeypatch.setattr(llm, "send", fake)
    dp = "/api/drafts/" + sid
    x = e.get(dp).json()
    assert not x["blockers"], x
    assert not any(r["label"] == "Demo" for r in e.get(dp + "/projects").json()["rows"])
    x = post(e, dp + "/generate", {"version": 0})
    leaked = {**x["content"], "question": "Could we discuss Secret?"}
    assert (
        e.post(
            dp + "/approve", json={"content": leaked, "version": 1, "day": -1}
        ).status_code
        == 409
    )
    assert (
        post(e, dp + "/approve", {"content": x["content"], "version": 1, "day": -1})[
            "state"
        ]
        == "Approved"
    )
    post(e, path + "/event", {"kind": "Meeting", "note": "Planning review"})
    assert not e.get(root).json()["rows"][0]["active_since"]
    assert not e.get(root).json()["rows"][0]["touch_due"]
    sent, _ = test_mail.fakes(monkeypatch)
    test_mail.connect(e)
    post(a, "/api/mail/policy", {"enabled": True})
    post(e, "/api/mail/queue", test_mail.request(e))
    at = datetime.now(UTC).replace(hour=10) + timedelta(days=1)
    monkeypatch.setattr(test_mail.outreach, "now", lambda: at)
    test_mail.worker(e)
    assert len(sent) == 1
    with connection() as db:
        imr(db)
        audit(db, "test", "Check pitch cadence")
        partners.reconcile(db)
        partners.reconcile(db)
    partner = e.get(root).json()["rows"][0]
    assert partner["touch_due"] == str(at.date() + timedelta(days=45))
    assert sum(ev["kind"] == "Pitch" for ev in partner["events"]) == 1
    seq = test_mail.info(e)["sequences"][0]
    post(e, "/api/mail/stop/" + seq["id"], {})
    post(
        e,
        path + "/event",
        {"kind": "Introduction", "note": "Site planning", "value": 100},
    )
    assert e.get(root).json()["rows"][0]["active_since"]
    with connection() as db:
        imr(db)
        audit(db, "test", "Simulate due touch")
        db.execute("UPDATE tenant.partner SET touch_due=current_date")
        partners.reconcile(db)
        assert db.execute(
            "SELECT touch_due>current_date AS ok FROM tenant.partner"
        ).fetchone()["ok"]
        assert (
            db.execute(
                "SELECT FROM tenant.partner_event WHERE kind='Skipped'"
            ).fetchone()
            is not None
        )
        db.execute(
            "UPDATE tenant.partner SET touch_due=current_date,last_contact=current_date-30"
        )
    assert e.get(root).json()["rows"][0]["reason"]["kind"] == "Service"
    touch = post(e, path + "/touch", {})["review"]
    discovery = "/api/discovery/" + touch
    decision(e, discovery, e.get(discovery).json()["rows"][0], "select")
    draft = "/api/drafts/" + touch
    x = post(e, draft + "/generate", {"version": 0})
    assert not x["content"]["steps"]
    post(e, draft + "/approve", {"content": x["content"], "version": 1, "day": -1})
    post(e, "/api/mail/queue", test_mail.request(e))
    at += timedelta(days=1)
    test_mail.worker(e)
    assert len(sent) == 2
    seq = test_mail.info(e)["sequences"][0]
    assert seq["state"] == "Completed" and len(seq["steps"]) == 1
