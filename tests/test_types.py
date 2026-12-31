import json
from datetime import date, timedelta

import pytest
from db import connection
from ingestion import run
from screening import process, verify
from test_foundation import isolated, login, secret  # noqa: F401
from test_reader import fixture, root

pytestmark = pytest.mark.usefixtures("isolated")
today = date.today().isoformat()
headline = "Orchid Labs launches sensor and signs partnership"
article = f"<article><h1>{headline}</h1><p>On {today}, Orchid Labs launches sensor and signs partnership in India.</p></article>".encode()


class Gate:
    @staticmethod
    def set(*args, **kw):
        return True


def get(c, path):
    res = c.get("/api/" + path)
    assert res.status_code == 200, res.text
    return res.json()


def post(c, path, **body):
    res = c.post("/api/" + path, json=body)
    assert res.status_code == 200, res.text
    return res.json()


def drain(send):
    for _ in range(30):
        with connection() as db:
            if not process(db, Gate, send):
                return
    pytest.fail("Queue stalled")


def test_versions(monkeypatch):
    c = login()
    lib = get(c, "types/library")
    assert len(lib["types"]) == 5 and all(
        d["definition"]["freshness"] == 90 for d in lib["types"]
    )
    assert not lib["classifier"]["enabled"]
    before = next(t for t in lib["types"] if t["name"] == "Partnership")
    read = post(c, "knowledge/intake", urls=[root + "/daily"])["results"][0]["id"]
    assert run(read, None, lambda _: fixture({"/daily": article})) == "Ready"
    sent = []

    def transport(url, headers, req):
        content = json.loads(req["messages"][-1]["content"])
        sent.append((url, headers, content))
        result = json.dumps(
            {
                "matches": [
                    {
                        "type_id": k,
                        "event_date": today,
                        "date_quote": today,
                        "company": "Orchid Labs",
                        "country": "India",
                        "headline": headline,
                        "summary": headline,
                        "confidence": "High",
                        "custom": {"Product": "sensor"}
                        if v["name"] == "New product launch"
                        else {},
                    }
                    for k, v in content["types"].items()
                    if v["name"] in ("New product launch", "Partnership")
                ]
            }
        )
        if "anthropic.com" in url:
            return {
                "content": [{"type": "text", "text": result}],
                "usage": {"input_tokens": 100, "output_tokens": 10},
            }
        return {
            "choices": [{"message": {"content": result}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 10},
        }

    drain(transport)
    assert not sent and get(c, "types/runs")[0]["waiting"] == 1
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    def enable(provider):
        res = c.patch(
            "/api/types/settings",
            json={
                "model": "fixture",
                "enabled": True,
                "provider": provider,
                "input_rate": 1,
                "output_rate": 2,
            },
        )
        assert res.status_code == 200, res.text

    enable("OpenAI")
    drain(transport)
    assert len(sent) == 1 and len(sent[0][-1]["types"]) == 5
    assert len(get(c, "knowledge/preview/" + read)["signals"][0]["results"]) == 2
    assert not get(c, "master/signals")["rows"]
    post(c, "knowledge/confirm/" + read, name="News")
    drain(transport)
    signals = get(c, "master/signals")["rows"]
    assert len(signals) == 2 and len(sent) == 1
    assert len(get(c, "master/companies")["rows"]) == 1
    assert next(s for s in signals if s["kind"] == "New product launch")["custom"] == {
        "Product": "sensor"
    }
    sid = next(s for s in signals if s["kind"] == "Partnership")["id"]
    post(c, "types/feedback/" + sid, verdict="Wrong type", reason="Only a product")
    assert (
        get(c, "types/history/" + before["type_id"])["feedback"][0]["reason"]
        == "Only a product"
    )
    draft = post(
        c,
        "types/draft",
        base=1,
        type_id=before["type_id"],
        definition={**before["definition"], "freshness": 45},
    )
    assert draft["version"] == 2

    def act(action, **body):
        return post(c, "types/action/" + draft["id"], action=action, **body)

    enable("Claude")
    trial = act("Test")
    drain(transport)
    assert get(c, "types/run/" + trial["run"])[0]["results"][0]["type_version"] == 2
    assert len(sent) == 2 and sent[-1][1]["x-api-key"] == "test-key"
    assert (
        sent[-1][-1]["types"][draft["id"]]["feedback"][0]["reason"] == "Only a product"
    )
    act("Publish")
    act("Backfill", days=90)
    drain(transport)
    assert len(sent) == 2
    assert len(get(c, "master/signals")["rows"]) == 2
    cfg = get(c, "types/settings")
    assert cfg["calls"] == 2 and float(cfg["spend"]) > 0 and "test-key" not in str(cfg)
    act("Disable")
    assert "Partnership" not in get(c, "knowledge/summary")["types"]
    act("Enable")
    act("Retire")
    assert "Partnership" not in get(c, "knowledge/summary")["types"]
    with connection() as db:
        assert (
            db.execute(
                "SELECT count(*) AS n FROM platform.model_call WHERE request::text LIKE '%Orchid%' AND response IS NOT NULL"
            ).fetchone()["n"]
            == 2
        )


def test_validation():
    match = {
        "date_quote": today,
        "headline": headline,
        "summary": headline,
        "company": "Orchid Labs",
        "event_date": today,
        "confidence": "High",
    }
    d = {"name": "Test", "fields": [], "freshness": 90}
    other = str(date.today() - timedelta(days=91))
    raw = {"title": headline, "body": today + " " + other}
    assert verify(raw, match, d)["event_date"] == today
    for diff in [
        {"company": "Test"},
        {"date_quote": other, "event_date": other},
        {"company": ""},
        {"custom": {"unknown": "x"}},
        {"date_quote": "not stated"},
    ]:
        with pytest.raises(ValueError):
            verify(raw, {**match, **diff}, d)
    with pytest.raises(ValueError):
        verify(
            raw,
            match,
            {**d, "fields": [{"name": "Total", "type": "Number", "required": True}]},
        )


def test_roles():
    c = login()
    for role in ("Manager", "Executive"):
        email = "types" + role.lower() + "@example.com"
        assert (
            c.post(
                "/api/team",
                json={"name": role, "role": role, "email": email, "password": secret},
            ).status_code
            == 201
        )
        m = login(email)
        assert (
            m.post(
                "/api/password", json={"current": secret, "password": secret + "x"}
            ).status_code
            == 200
        )
        assert m.get("/api/types/library").status_code == (
            200 if role == "Manager" else 403
        )
        assert m.get("/api/types/settings").status_code == 403


def test_prefilter_and_retry(monkeypatch):
    from db import audit

    c = login()
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    assert (
        c.patch(
            "/api/types/settings",
            json={"enabled": True, "model": "fixture", "provider": "OpenAI"},
        ).status_code
        == 200
    )
    sent = []

    def unavailable(*args):
        sent.append(True)
        return {"choices": []}

    def submit(path, body):
        uid = post(c, "knowledge/intake", urls=[root + path], once=True)["results"][0][
            "id"
        ]
        assert run(uid, None, lambda _: fixture({path: body})) == "Complete"
        drain(unavailable)
        return get(c, "types/runs")[0]["id"]

    test = submit("/quiet", b"<article><h1>Today</h1><p>Weather outlook.</p></article>")
    assert not sent and get(c, "types/run/" + test)[0]["note"] == "No matching keywords"
    test = submit(
        "/failed",
        b"<article><h1>Product launch</h1><p>Orchid Labs launches tools.</p></article>",
    )
    for _ in range(2):
        with connection() as db:
            audit(db, "test", "Advance retry clock")
            db.execute(
                "UPDATE platform.screen_item SET next_at=now() WHERE run_id=%s", (test,)
            )
        drain(unavailable)
    assert len(sent) == 3 and get(c, "types/run/" + test)[0]["state"] == "Failed"
    post(c, "types/retry/" + test)
    drain(lambda *args: {"choices": [{"message": {"content": '{"matches":[]}'}}]})
    assert get(c, "types/run/" + test)[0]["state"] == "Done"
