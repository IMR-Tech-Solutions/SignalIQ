from datetime import datetime, timedelta, timezone

import claims
import health
from db import connection, imr
from test_discovery import post
from test_foundation import isolated  # noqa: F401
from test_sales import setup_sales


def test_safety():
    h = health.DEFAULT
    assert (
        not health.danger(19, 2, h)
        and health.danger(20, 1, h)
        and not health.danger(100, 3, h)
    )
    at = datetime.now(timezone.utc)
    assert [
        health.limit({"connected_at": at - timedelta(days=i)}, h, at, 50)
        for i in [0, 6, 7, 90]
    ] == [5, 5, 10, 50]
    assert health.spam("Act now!") and health.spam("Hello {{first}}")
    assert health.classify("I am out of office until 2028-04-02") == "Out of office"
    assert health.extract("back on 2028-04-02")["date"] == "2028-04-02"
    assert not claims.statements({"cover": "We have served 25 clients."}, [])[0]["ok"]
    assert claims.statements(
        {"cover": "We have served 25 clients."},
        [("profile", "We have served 25 clients")],
    )[0]["ok"]


def test_growth(isolated, monkeypatch):  # noqa: F811
    a, m, e, svc, cid = setup_sales(isolated)
    path = "/api/growth"

    def act(op, **kw):
        return post(m, path, dict(op=op, **kw))

    def get(tab):
        r = m.get(path + "/" + tab)
        assert r.status_code == 200, r.text
        return r.json()

    for tab in ["relationships", "dossiers", "health", "claims", "scorecard"]:
        get(tab)
    row = {
        "company": "Dune Lakes",
        "country": "India",
        "contact": "Arun Shah",
        "email": "arun@example.com",
        "history": "Research into rural demand",
        "date": "2021-02-10",
        "segment": "Previous client",
        "service": svc,
    }
    assert e.post(path, json={"op": "import", "rows": [row]}).status_code == 403
    act("import", rows=[row, {"company": "Missing"}])
    act("import", rows=[row])
    x = get("relationships")
    assert len(x["rows"]) == len(x["issues"]) == 1, x
    r = x["rows"][0]
    sid = act("prepare", id=r["id"])["review"]
    assert m.get("/api/drafts/" + sid).json()["signal"]["kind"] == "Reactivation"
    act("build", company=cid)
    fact = {
        "field": "Business / Products",
        "source": "Case study",
        "confidence": "High",
        "company": cid,
    }
    for v in ["Widgets", "Sensors"]:
        act("fact", **fact, val=v, excerpt="Produces " + v)
    q = "dossiers?company=" + cid + "&q=products"
    x = get(q)
    assert x["rows"][0]["conflict"] and not x["eligible"]
    act("resolve", company=cid, id=x["rows"][0]["id"])
    x = get(q)
    assert x["eligible"] and x["answers"]
    for fmt in ["pdf", "docx"]:
        assert len(m.get(path + "/export/" + cid + "/" + fmt).content) > 500
    assert (
        act("brief", company=cid, text="We are the largest company.")["message"]
        == "Unsupported claim"
    )
    assert get("claims")["rows"]
    act(
        "activity",
        kind="Expense",
        n=25,
        channel="Partner",
        day=get("scorecard")["today"],
        note="Travel",
    )
    assert get("scorecard")["money"]["priced"] == 25
    from email.message import EmailMessage

    import discovery
    import outreach
    import test_drafts
    import test_mail
    from db import audit
    from test_discovery import decision

    with connection() as db:
        imr(db)
        audit(db, "test", "Email verification")
        discovery.save_verification(
            db, row["email"], "Valid", datetime.now().date(), "Mailbox"
        )
    url = "/api/discovery/" + sid
    decision(m, url, m.get(url).json()["rows"][0], "select")
    path2 = "/api/drafts/" + sid
    draft = test_drafts.generate(m, path2)
    assert len(draft["content"]["steps"]) == 2
    approved = post(
        m, path2 + "/approve", {"version": 1, "content": draft["content"], "day": -1}
    )
    assert approved["approved"], approved["checks"]
    sent, events = test_mail.fakes(monkeypatch)
    test_mail.connect(m)
    post(a, "/api/mail/policy", {"enabled": True})
    post(m, "/api/mail/queue", test_mail.request(m))
    at = datetime.now(timezone.utc).replace(hour=10) + timedelta(days=1)
    monkeypatch.setattr(outreach, "now", lambda: at)
    test_mail.worker(m)
    assert len(sent) == 1 and row["history"] in sent[0].get_content()
    assert len(test_mail.info(m)["sequences"][0]["steps"]) == 3

    def respond(text):
        msg = EmailMessage()
        msg["From"] = row["email"]
        msg["References"] = sent[0]["Message-ID"]
        msg.set_content(text)
        events.append(msg.as_bytes())
        test_mail.worker(m)

    at += timedelta(days=3)
    respond("Out of office until " + str(at.date() + timedelta(days=1)))
    assert len(sent) == 1 and get("health")["replies"][0]["kind"] == "Out of office"
    at += timedelta(days=2)
    test_mail.worker(m)
    assert len(sent) == 2 and row["history"] in sent[1].get_content()
    respond("Please send a proposal")
    rr = next(r for r in get("health")["replies"] if r["kind"] == "Plan or proposal")
    act(
        "correct",
        id=rr["sequence_id"],
        uid=rr["uid"],
        kind="Interested",
        requirement="Demand study",
        service=svc,
    )
    assert get("scorecard")["deals"][0]["stage"] == "Nurture"
    with connection() as db:
        imr(db)
        from uuid import UUID

        u = {"id": UUID(m.get("/api/me").json()["user"]["id"])}
        s = {"company_id": r["company_id"], "recipient": "other@example.com"}
        assert not health.throttle(db, u, s, {"daily": 50}, at, 2)
        assert health.throttle(db, u, s, {"daily": 50}, at, 5)
    assert (
        a.post(
            path,
            json={
                "op": "fact",
                "company": cid,
                "field": "Plans and priorities / Expansion",
                "published": str(datetime.now().date()),
                "source": "https://example.org/press",
                "val": "New facility",
                "excerpt": "New facility",
                "public": True,
                "confidence": "High",
            },
        ).status_code
        == 200
    )
    assert get(q)["alerts"]
    act("safety", **{**health.DEFAULT, "domain": 1, "company": 1})
    with connection() as db:
        imr(db)
        assert (
            health.throttle(db, u, s, {"daily": 50}, at, 1)
            == "Recipient domain daily limit"
        )
        assert (
            health.throttle(
                db, u, {**s, "recipient": "other@example.org"}, {"daily": 50}, at, 1
            )
            == "Weekly company contact limit"
        )
    act("safety", **health.DEFAULT)
    assert get("health")["settings"] == health.DEFAULT
