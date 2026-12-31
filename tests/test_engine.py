import json
from datetime import date
from uuid import uuid4

import engine
import pytest
from db import audit, connection, imr, scope
from test_foundation import isolated, login  # noqa: F401
from test_profile import base, person, trigger

pytestmark = pytest.mark.usefixtures("isolated")
url = "/api/engine"


def post(c, path, d=None):
    r = c.post(url + "/" + path, json=d or {})
    assert r.status_code == 200, r.text
    return r.json()


def create(c, name):
    company = c.post(
        "/api/master/companies",
        json={
            "legal_name": name,
            "country": "India",
            "region": "Maharashtra",
            "city": "Pune",
            "industry": "Energy",
            "size_band": "Large",
            "source": "Directory record",
        },
    ).json()["id"]
    return {
        "company_id": company,
        "kind": "Partnership",
        "headline": name + " partners on solar panels",
        "summary": "Pune manufacturing partnership",
        "event_date": str(date.today()),
        "confidence": "High",
        "source": "https://example.com/" + name,
    }


def test_filter_and_ownership():
    c = login()
    e = person(c, "Executive")
    d = create(c, "Solar")
    sid = post(e, "manual", d)["id"]
    assert post(e, "manual", d)["action"] == "Merged"
    assert (
        post(e, "manual", {**d, "source": "https://example.org/daily"})["action"]
        == "Merged"
    )
    assert e.post(url + "/manual", json={**d, "kind": "Retired"}).status_code == 409
    assert (
        e.post(url + "/manual", json={**d, "source": "javascript:alert(1)"}).status_code
        == 422
    )
    f = {
        "types": ["Partnership", "New product launch"],
        "country": "India",
        "region": "Maharashtra",
        "industries": ["Energy", "Retail"],
        "city": "Pune",
        "start": str(date.today()),
        "end": str(date.today()),
        "confidence": "High",
        "source": "example.org",
    }
    result = post(e, "list", f)
    assert result["total"] == 1 and len(result["rows"][0]["links"]) == 2
    assert not post(e, "list", {**f, "city": "Mumbai"})["total"]
    post(e, "view", {"name": "Western", "filters": f})
    assert e.get(url).json()["views"][0]["filters"]["city"] == "Pune"
    assert not c.get(url).json()["views"]
    post(e, "view", {"name": "Western"})
    assert not e.get(url).json()["views"]
    assert "settings" not in e.get(url).json()
    post(c, sid + "/open")
    assert e.post(url + "/" + sid + "/open", json={}).status_code == 403
    held = post(c, sid + "/assess")
    assert held["decision"] == "Hold" and held["fit"]["assessment"]["score"] is None
    with connection() as db:
        imr(db)
        audit(db, "test", "Source selection")
        for name, status, types in [
            ("common", "Active", []),
            ("partner", "Active", ["Partnership"]),
            ("unrelated", "Active", ["Other"]),
            ("off", "Paused", []),
        ]:
            db.execute(
                """INSERT INTO platform.source(url,name,kind,priority,hours,status,signal_types) VALUES(%s,%s,'RSS',1,24,%s,%s)""",
                ("https://example.com/" + name, name, status, types),
            )
    assert post(e, "fetch", f)["message"].startswith("2 ")
    assert post(e, "fetch", f)["message"].startswith("0 ")
    with connection() as db:
        scope(db, uuid4())
        for t in (
            "workspace_signal",
            "saved_view",
            "compatibility",
            "project_match",
            "compatibility_policy",
            "compatibility_call",
        ):
            assert not db.execute("SELECT * FROM tenant." + t).fetchall()


def test_judgement(monkeypatch):
    c = login()
    sid = post(c, "manual", create(c, "Acme"))["id"]
    svc = c.post("/api/profile/entry", json={**base, "triggers": [trigger]}).json()[
        "id"
    ]
    monkeypatch.setenv("OPENAI_API_KEY", "fixture")
    cfg = {"model": "fixture", "provider": "OpenAI", "enabled": True}
    assert (
        c.post("/api/profile/policy", json={**cfg, "threshold": 80}).status_code == 200
    )
    post(c, "settings", cfg)
    p = c.post(
        "/api/projects/import",
        json={
            "text": "Solar panels | Demo | USA\nIndia packaging | Secret | Japan ||| Do not reference",
            "default": "Anonymise",
            "commit": True,
        },
    ).json()
    assert p["ready"] == 2
    report = {
        "type_id": "assessment",
        "score": 88,
        "decision": "Evaluate channel demand",
        "reasoning": ["Solar partnership", "Demand service"],
        "urgency": "Medium",
        "urgency_reason": "New partnership",
        "recommendation": "Pursue",
        "capacity_fact": "size_band",
        "citations": ["event", "service1", "size_band"],
    }

    calls = []

    def mock(endpoint, headers, body):
        data = json.loads(body["messages"][-1]["content"])
        calls.append("compatibility" if "assessment" in data["types"] else "service")
        match = (
            report
            if "assessment" in data["types"]
            else {"type_id": svc, "score": 91, "trigger": 0}
        )
        return {"choices": [{"message": {"content": json.dumps({"matches": [match]})}}]}

    monkeypatch.setattr(engine.llm, "send", mock)
    held = post(c, sid + "/assess")
    assert calls == ["service"]
    assert held["fit"]["result"][0]["id"] == svc and held["projects"]
    assert held["fit"]["assessment"]["awaiting_dossier"]
    assert held["fit"]["assessment"]["score"] is None
    assert held["decision"] == "Hold"
    assert c.get(url).json()["usage"]["calls"] == 0
    assert post(c, sid + "/open")["fit"]["assessment"]["score"] is None

    # Only the future full dossier resolver can unblock scoring.
    dossier = {
        "complete": True,
        "revision": "complete-1",
        "facts": {"size_band": {"text": "Large", "source": "Test dossier"}},
    }
    monkeypatch.setattr(engine, "full_dossier", lambda db, cid: dossier)
    result = post(c, sid + "/assess")
    assert calls == ["service", "service", "compatibility"]
    assert (
        result["decision"] == "Pursue" and result["fit"]["assessment"]["score"] == 88
    ), result
    assert (
        len(result["projects"]) == 1
        and result["projects"][0]["label"] == "A company in USA"
    )
    assert "Large" in result["fit"]["assessment"]["capacity"]
    assert post(c, sid + "/open")["fit"]["assessment"]["score"] == 88
    dossier["revision"] = "complete-2"
    assert post(c, sid + "/open")["fit"]["assessment"]["score"] is None
    dossier.clear()
    reopened = post(c, sid + "/open")
    assert reopened["decision"] == "Hold"
    assert reopened["fit"]["assessment"]["score"] is None
    assert "reasoning" not in reopened["fit"]["assessment"]
    assert reopened["projects"] and reopened["fit"]["result"]
    change = {
        "version": result["work"]["version"],
        "recommendation": "Discard",
        "service_id": svc,
    }
    assert c.post(url + "/" + sid + "/override", json=change).status_code == 422
    saved = post(c, sid + "/override", {**change, "reason": "Too late"})
    assert saved["work"]["pitch"] == trigger["pitch"] and saved["decision"] == "Discard"
    assert (
        c.post(
            url + "/" + sid + "/override", json={**change, "reason": "Too late"}
        ).status_code
        == 409
    )
    assert post(c, sid + "/open")["decision"] == "Discard"
    dossier.update(
        complete=True,
        revision="complete-3",
        facts={"size_band": {"text": "Large", "source": "Test dossier"}},
    )
    report["citations"].append("made_up_fact")
    assert post(c, sid + "/assess")["fit"]["assessment"]["score"] is None
    for project in c.get("/api/projects").json()["rows"]:
        if project["permission"] == "Anonymise":
            assert (
                c.patch(
                    "/api/projects/" + project["id"],
                    json={
                        "permission": "Do not reference",
                        "version": project["version"],
                    },
                ).status_code
                == 200
            )
    assert not post(c, sid + "/open")["projects"]
    c.post(
        "/api/projects/import",
        json={
            "text": "New market | Acme | India",
            "default": "Do not reference",
            "commit": True,
        },
    )
    latest = post(c, sid + "/open")
    assert latest["decision"] == "Hold"
    assert (
        c.post(
            url + "/" + sid + "/override",
            json={
                "version": latest["work"]["version"],
                "recommendation": "Pursue",
                "reason": "Other",
            },
        ).status_code
        == 409
    )


def test_partial_dossier_never_scores(monkeypatch):
    partial = {"complete": False, "revision": "draft", "facts": {"industry": "Energy"}}
    monkeypatch.setattr(engine, "full_dossier", lambda db, cid: partial)
    result = engine.judge(None, {"company_id": uuid4()}, {}, {}, None, None)
    assert result["awaiting_dossier"] and result["score"] is None
