import json
import os
import time
from datetime import date
from uuid import uuid4

import llm
import psycopg
import pytest
from db import connection, imr, scope
from test_discovery import decision, post
from test_engine import create
from test_foundation import isolated, login  # noqa: F401
from test_profile import base, person, trigger

pytestmark = pytest.mark.usefixtures("isolated")


def sample(subject):
    return {
        "subject": subject,
        "question": "Which buyer needs will guide the next decision?",
        "ask": "Would you have time for a 20-minute call next week?",
        "followups": [
            f"How are you evaluating {topic}?"
            for topic in [
                "demand",
                "partners",
                "timing",
                "buyers",
                "pricing",
                "geography",
                "adoption",
                "distribution",
            ]
        ],
    }


def generate(client, path):
    # Drafting allows one model request a second in each workspace. Wait that
    # second out, as test_discovery does for lookups, so that the suite passes
    # on a machine fast enough to reach the next request inside the window.
    time.sleep(1.05)
    return post(client, path + "/generate", {"version": 0})


def fake(url, headers, request):
    args = json.loads(request["messages"][-1]["content"])
    assert "email" not in args["contact"] and "Secret" not in json.dumps(args)
    text = json.dumps(sample(args["signal"]["headline"]))
    if "x-api-key" in headers:
        return {
            "content": [{"type": "text", "text": text}],
            "model": "claude-fixture",
            "usage": {"input_tokens": 100, "output_tokens": 100},
        }
    assert headers["Authorization"] == "Bearer fake-draft-key"
    return {
        "choices": [{"message": {"content": text}}],
        "model": "openai-fixture",
        "usage": {"prompt_tokens": 100, "completion_tokens": 100},
    }


@pytest.fixture(scope="module")
def team(isolated):  # noqa: F811
    a = login()
    m = person(a, "Manager")
    e = person(a, "Executive")
    svc = post(a, "/api/profile/entry", {**base, "triggers": [trigger]})["id"]
    post(
        a,
        "/api/projects/import",
        {
            "text": "Solar panels | Secret | USA\nIndia power | Demo | Japan ||| Name the client\nSolar analysis | Sealed | India ||| Do not reference",
            "default": "Anonymise",
            "commit": True,
        },
    )
    return a, m, e, svc


def setup(team, monkeypatch, name, each=False):
    a, m, e, svc = team
    monkeypatch.setenv("PROVIDER_ENCRYPTION_KEY", "s" * 64)
    monkeypatch.setattr(llm, "send", fake)
    cfg = "/api/drafts/settings"
    v = a.get(cfg).json()["version"]
    config = post(
        a,
        cfg,
        {
            "enabled": True,
            "provider": "Claude" if each else "OpenAI",
            "model": "test",
            "key": "fake-draft-key",
            "version": v,
            "per_step": each,
            "input_rate": 1,
            "output_rate": 2,
        },
    )
    assert config["configured"] and "fake-draft-key" not in str(config)
    d = create(a, name)
    sid = post(e, "/api/engine/manual", d)["id"]
    path = "/api/drafts/" + sid
    route = "/api/engine/" + sid
    fit = post(e, route + "/assess", {})
    assert e.get(path).json()["blockers"]
    post(
        e,
        route + "/override",
        {
            "version": fit["work"]["version"],
            "recommendation": "Pursue",
            "reason": "Other",
            "service_id": svc,
        },
    )
    who = {
        "email": name.lower() + "@example.com",
        "source": "Conference",
        "full_name": "Test Contact",
        "company_id": d["company_id"],
        "verified": str(date.today()),
        "found": str(date.today()),
        "verifier": "Manual",
        "status": "Valid",
    }
    post(a, "/api/master/contacts", who)
    url = "/api/discovery/" + sid
    decision(e, url, e.get(url).json()["rows"][0], "select")
    assert not e.get(path).json()["blockers"]
    return path, who


def test_sequence(team, monkeypatch):
    a, m, e, _ = team
    p, _ = setup(team, monkeypatch, "Saffron")
    assert m.get("/api/drafts/settings").status_code == 403
    assert "Sealed" not in e.get(p + "/projects").text
    assert "Secret" not in e.get(p + "/projects").text
    x = generate(e, p)
    assert x["model"] == "openai-fixture" and all(i["ok"] for i in x["checks"]), x
    c = x["content"]
    c["question"] = "We doubled revenue by 120%."
    x = post(e, p + "/approve", {"version": 1, "content": c, "day": -1})
    assert (
        x["state"] == "Draft"
        and not x["approved"]
        and any(not i["ok"] for i in x["checks"])
    )
    assert e.post(p + "/save", json={"version": 1, "content": c}).status_code == 409
    c["question"] = "Which partners would you prioritise?"
    c["project_id"] = next(v["id"] for v in x["projects"] if v["label"] == "Demo")
    d = {"version": 2, "content": c, "day": -1}
    assert a.post(p + "/approve", json=d).status_code == 403
    assert m.post(p + "/approve", json=d).status_code == 409
    d["reviewed_project"] = {
        "title": "India power",
        "label": "Demo",
        "permission": "Name the client",
    }
    x = post(m, p + "/approve", d)
    assert x["state"] == "Approved" and x["approved"] == [-1]
    assert x["sender"] == "Manager" and x["history"][0]["actor"] == "Manager"
    assert e.post(p + "/save", json={**d, "version": 3}).status_code == 409
    with connection() as db:
        imr(db)
        snap = db.execute(
            "SELECT inputs FROM tenant.email_draft WHERE version=3 AND signal_id=%s",
            (p.split("/")[-1],),
        ).fetchone()["inputs"]
        assert "for Demo." in snap["body"] and "Secret" not in snap["body"]
        assert (
            db.execute(
                "SELECT cost FROM tenant.draft_call WHERE id IS NOT NULL"
            ).fetchone()["cost"]
            > 0
        )
        with psycopg.connect(os.environ["MIGRATION_URL"]) as root:
            assert not root.execute(
                "SELECT FROM tenant.audit WHERE new_state::text LIKE '%fake-draft-key%' OR new_state ? 'cipher'"
            ).fetchone()
        scope(db, uuid4())
        for table in ("approval", "draft_call", "draft_policy", "email_draft"):
            assert not db.execute("SELECT FROM tenant." + table).fetchone()


def test_individual(team, monkeypatch):
    a, m, e, _ = team
    p, _ = setup(team, monkeypatch, "Copper", True)
    x = generate(e, p)
    assert x["model"] == "claude-fixture"
    d = {"version": 1, "content": x["content"], "day": -1}
    assert e.post(p + "/approve", json=d).status_code == 409
    d["day"] = 0
    x = post(e, p + "/approve", d)
    assert x["state"] == "In review" and x["approved"] == [0]
    d.update(version=2, day=3)
    assert (
        e.post(
            p + "/approve", json={**d, "content": {**x["content"], "subject": "Copper"}}
        ).status_code
        == 409
    )
    d["content"]["steps"][0]["channel"] = "AI call"
    assert e.post(p + "/approve", json=d).status_code == 409
    d["content"]["steps"][0]["channel"] = "Email"
    for step in d["content"]["steps"]:
        x = post(e, p + "/approve", {**d, "day": step["day"], "version": x["version"]})
    assert x["state"] == "Approved" and len(x["approved"]) == 9


def test_discard_and_stale(team, monkeypatch):
    a, m, e, _ = team
    p, who = setup(team, monkeypatch, "Silver")
    x = generate(e, p)
    assert m.post(p + "/discard", json={"version": 1}).status_code == 409
    post(a, "/api/master/contacts", {**who, "status": "Opted out"})
    assert not e.get(p).json()["content"]
    assert (
        e.post(
            p + "/approve", json={"version": 1, "content": x["content"], "day": -1}
        ).status_code
        == 409
    )
    x = post(m, p + "/discard", {"version": 1, "reason": "Recipient opted out"})
    assert (
        x["state"] == "Discarded" and x["history"][0]["reason"] == "Recipient opted out"
    )
    d = create(a, "Foreign")
    sid = post(m, "/api/engine/manual", d)["id"]
    post(m, "/api/engine/" + sid + "/open", {})
    assert (
        e.get("/api/drafts/" + sid).status_code == 403
        and sid not in e.get("/api/drafts").text
    )


def test_failure_keeps_usage(team, monkeypatch):
    a, m, e, _ = team
    p, _ = setup(team, monkeypatch, "Magenta")
    monkeypatch.setattr(llm, "send", lambda *_: {"error": "failed"})
    assert "error" in generate(e, p)
    assert not e.get(p).json()["content"]
    with connection() as db:
        imr(db)
        assert db.execute(
            "SELECT problem FROM tenant.draft_call WHERE item_id=%s",
            (p.split("/")[-1],),
        ).fetchone()["problem"]
