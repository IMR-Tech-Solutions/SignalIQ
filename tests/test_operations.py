from datetime import date

from test_discovery import post
from test_foundation import isolated  # noqa: F401
from test_sales import setup_sales


def test_operations(isolated, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", "s" * 64)
    a, m, e, svc, cid = setup_sales(isolated)
    for (
        tab
    ) in "sequences watch assets sessions enquiries connections learning today".split():
        r = m.get("/api/ops/" + tab)
        assert r.status_code == 200, r.text
    assert m.get("/api/ops/account/" + cid).status_code == 200

    def send(op, **kw):
        return post(m, "/api/ops", dict(op=op, **kw))

    send("watch", company=cid, list="Targets")
    send("refresh")
    dt = str(date.today())
    send(
        "content",
        topic="Demand",
        date=dt,
        link="https://example.org/a",
        audience="Owners",
        reach=200,
    )
    c = m.get("/api/ops/enquiries").json()["content"][0]
    send(
        "enquiry",
        source="Instagram",
        content=c["id"],
        date=dt,
        company=cid,
        contact="Maya",
        asked="Where to invest?",
    )
    assert m.get("/api/ops/enquiries").json()["content"][0]["qualified"] == 0
    send(
        "asset", type="Brochure", link="https://example.org/b", title="Demand", date=dt
    )
    assert not e.get("/api/ops/assets").json()["assets"]
    assert e.post("/api/ops", json={"op": "minimum", "minimum": 2}).status_code == 403
    mid = m.get("/api/me").json()["user"]["id"]
    send(
        "association",
        owner=mid,
        name="Test Club",
        type="Club",
        city="Pune",
        country="India",
        contact="Max",
        email="max@example.org",
        action="Session",
        status="New",
        due=dt,
    )

    def sessions():
        return m.get("/api/ops/sessions").json()

    send("topic", name="Demand", service=sessions()["services"][0]["id"])
    args = {
        "association": sessions()["associations"][0]["id"],
        "topic": sessions()["topics"][0]["id"],
    }
    send("approach", **args)
    send(
        "session",
        **args,
        date=dt,
        place="Pune",
        speaker="Max",
        coordinator="Sue",
        registrations=20,
    )
    for _ in range(2):
        send(
            "attendees",
            id=sessions()["sessions"][0]["id"],
            csv="company,country,contact,email\nExample Widgets,India,Lee,lee@example.org",
        )
    assert len(sessions()["sessions"][0]["attendees"]) == 1
    key = post(a, "/api/ops", {"op": "token", "signals": True})["token"]
    h = {"Authorization": "Bearer " + key}
    assert a.get("/api/v1/signals", headers=h).status_code == 200
    assert a.get("/api/v1/contacts", headers=h).status_code == 403
    import hashlib
    import hmac
    from datetime import timedelta
    from types import SimpleNamespace
    from urllib.parse import parse_qs, urlsplit

    import bridge
    import jobs

    monkeypatch.setenv("MAIL_ORIGIN", "https://testserver")
    monkeypatch.setattr(
        bridge.mail,
        "tokens",
        lambda *a, **k: {"access_token": "sample", "refresh_token": "refresh-only"},
    )
    dt2 = str(date.today() + timedelta(days=2))
    calls = []

    def request(self, method, url, **kwargs):
        calls.append((method, url, kwargs))
        return SimpleNamespace(
            status=200,
            json=lambda: {"calendars": {"primary": {"busy": []}}, "value": []},
        )

    monkeypatch.setattr(bridge.urllib3.PoolManager, "request", request)
    for provider, prefix in [("Gmail", "GOOGLE"), ("Microsoft", "MICROSOFT")]:
        monkeypatch.setenv(prefix + "_MAIL_CLIENT_ID", "test")
        monkeypatch.setenv(prefix + "_MAIL_CLIENT_SECRET", "test-secret")
        url = send("calendar", provider=provider)["url"]
        assert "test-secret" not in url
        query = parse_qs(urlsplit(url).query)
        callback = "/api/ops/calendar/callback?code=sample&state=" + query["state"][0]
        assert m.get(callback, follow_redirects=False).status_code == 307
        assert m.get(callback, follow_redirects=False).status_code == 403
        assert len(send("slots", provider=provider, date=dt2)["slots"]) == 24
        assert "refresh-only" not in m.get("/api/ops/connections").text
    token = post(a, "/api/ops", {"op": "token", "enquiries": True})["token"]
    assert a.get("/api/v1/signals", headers=h).status_code == 403
    body = {
        "key": "once",
        "owner": mid,
        "company": cid,
        "contact": "Rey",
        "source": "Website",
        "asked": "Estimate?",
        "date": dt,
    }
    for i in range(2):
        resp = a.post(
            "/api/v1/enquiries", headers={"Authorization": "Bearer " + token}, json=body
        )
        assert resp.status_code == 200 and (("duplicate" in resp.json()) == bool(i))
    monkeypatch.setenv("WEBHOOK_HOSTS", "events.example.org")
    secret = "test-hook-key-" * 4
    post(
        a,
        "/api/ops",
        {
            "op": "hook",
            "topic": "handoffs",
            "url": "https://events.example.org/push",
            "secret": secret,
        },
    )
    jobs.operations_tick()
    assert calls[-1][1] == "https://events.example.org/push"
    payload = calls[-1][2]
    assert (
        payload["headers"]["X-SignalIQ-Signature"]
        == hmac.new(secret.encode(), payload["body"], hashlib.sha256).hexdigest()
    )
    assert secret not in a.get("/api/ops/connections").text
