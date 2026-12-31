from datetime import UTC, datetime, timedelta

import test_mail as mail
from test_discovery import post
from test_foundation import isolated  # noqa:F401


def test_multichannel(isolated, monkeypatch):  # noqa:F811
    team = mail.people.__wrapped__(isolated)
    a, m, e, _ = team
    sent, _ = mail.fakes(monkeypatch)
    mail.connect(e)
    mail.approve(team, monkeypatch, "Saturn")
    post(a, "/api/mail/policy", {"enabled": True})
    post(e, "/api/mail/queue", mail.request(e))

    def view(tab):
        return e.get("/api/ops/" + tab).json()

    def send(c, op, **kw):
        return post(c, "/api/ops", dict(op=op, **kw))

    view("today")
    send(m, "refresh")
    at = datetime.now(UTC).replace(hour=10) + timedelta(days=1)
    monkeypatch.setattr(mail.outreach, "now", lambda: at)
    mail.worker(e)
    assert len(sent) == 1
    assert view("learning")["events"]
    send(
        m,
        "asset",
        type="Brochure",
        title="Solar",
        date=str(datetime.now().date()),
        link="https://example.org/solar",
        shareable=True,
    )
    steps = view("sequences")["steps"]
    r = steps[0]
    seq = r["sequence"]
    assert r["asset"], r
    send(
        e,
        "attach",
        sequence=seq,
        offset=r["offset"],
        confirm=True,
        asset=r["asset"]["id"],
        revision=r["asset"]["revision"],
    )
    at += timedelta(days=r["scheduled_day"])
    mail.worker(e)
    assert len(sent) == 2 and "example.org/solar" in sent[-1].get_content()
    t = steps[1]
    send(
        e,
        "reviewStep",
        sequence=seq,
        offset=t["offset"],
        channel="Manual task",
        instruction="Review account",
        confirm=True,
    )
    at += timedelta(days=t["scheduled_day"] - r["scheduled_day"])
    mail.worker(e)
    task = view("sequences")["tasks"][0]
    assert len(sent) == 2
    send(e, "task", id=task["id"], note="Checked")
    assert view("sequences")["tasks"][0]["state"] == "Done"
    tid = next(
        x["id"]
        for x in a.get("/api/ops/sequences").json()["contacts"]
        if x["name"] == "Test Contact"
    )
    dt = str(datetime.now().date())
    send(
        a,
        "phone",
        contact=tid,
        country="US",
        number="+12025550120",
        provider="Manual",
        found=dt,
        type="Direct",
        status="Reachable",
        registry="Test",
        consent="Written",
        clearance=True,
        until=str(at.date() + timedelta(days=90)),
    )
    v = {"sequence": seq, "offset": steps[2]["offset"], "channel": "AI call"}
    assert e.post("/api/ops", json=dict(op="previewStep", **v)).status_code == 409
    send(
        a,
        "country",
        country="US",
        registry="Test",
        disclosure="Test",
        basis="Test only",
        approved="Test",
        approved_on=dt,
        callback="+12025550121",
        language="English",
        start=9,
        end=17,
        attempts=2,
        gap=3,
        enabled=True,
        consent=True,
    )
    brief = send(e, "previewStep", **v)["preview"]
    assert "AI assistant" in brief["disclosure"]
    send(e, "reviewStep", **v, brief=brief, confirm=True, instruction="Call")
    at += timedelta(days=6)
    while at.weekday() > 4:
        at += timedelta(days=1)
    mail.worker(e)
    mail.worker(e)
    calls = view("sequences")["calls"]
    assert len(calls) == 1 and len(sent) == 2, mail.info(e)["sequences"][0]["reason"]
    send(
        e,
        "result",
        id=calls[0]["id"],
        duration=22,
        status="Answered",
        outcome="Interested",
        transcript="Please schedule.",
    )
    assert view("learning")["deals"]
