import base64
import io
import json
from datetime import date
from uuid import uuid4
from zipfile import ZipFile

import pytest
from company_profile import Match, rank
from db import connection, imr, scope
from profile_import import extract, process_source
from test_foundation import isolated, login, secret  # noqa: F401

pytestmark = pytest.mark.usefixtures("isolated")
path = "/api/profile"
base = {
    "title": "Sample service",
    "data": {"Full description": "Test demand for sensors"},
    "section": "Services",
    "evidence": "Internal approval",
    "evidence_date": str(date.today()),
    "reason": "Initial entry",
}
trigger = {
    "kind": "Signal",
    "name": "Partnership",
    "reason": "Check channel demand",
    "pitch": "Test market demand.\nAssess channel partners.",
}


def submit(c, route, body):
    res = c.post(path + "/" + route, json=body)
    assert res.status_code == 200, res.text
    return res.json()


def person(c, role):
    address = "profile-" + role.lower() + "@example.com"
    assert (
        c.post(
            "/api/team",
            json={"email": address, "name": role, "role": role, "password": secret},
        ).status_code
        == 201
    )
    m = login(address)
    assert (
        m.post(
            "/api/password", json={"current": secret, "password": secret + "new"}
        ).status_code
        == 200
    )
    return m


def doc(name):
    buf = io.BytesIO()
    prefix = "ppt/slides/slide1.xml" if name.endswith("pptx") else "word/document.xml"
    with ZipFile(buf, "w") as z:
        z.writestr(
            prefix,
            '<root xmlns:a="urn:test"><a:p><a:t>Languages: English</a:t></a:p></root>',
        )
    return buf.getvalue()


def test_import():
    c = login()
    manager = person(c, "Manager")
    executive = person(c, "Executive")
    assert c.get(path).json()["entries"] == []
    assert c.get(path).json()["policy"]["threshold"] == 80
    assert extract("a.pptx", doc("a.pptx"), None, None) == "Languages: English"
    # ZIP members carry timestamps. Compare the download with the original upload.
    original = doc("a.docx")
    uploaded = submit(
        c,
        "import",
        {"title": "File.docx", "content": base64.b64encode(original).decode()},
    )
    with connection() as db:
        assert process_source(db, None)
    assert c.get(path + "/source/" + uploaded["id"]).content == original
    assert executive.get(path + "/source/" + uploaded["id"]).status_code == 403
    q = manager.get(path).json()["queue"][0]
    assert q["field"] == "Languages"
    entry = {
        **base,
        "section": "Capabilities",
        "data": {"Languages": "English"},
        "candidate": q["id"],
        "source_id": uploaded["id"],
    }
    assert c.post(path + "/entry", json=entry).status_code == 403
    assert executive.post(path + "/entry", json=entry).status_code == 403
    assert not c.get(path).json()["entries"]
    uid = submit(manager, "entry", entry)["id"]
    assert not c.get(path).json()["queue"]
    assert not executive.get(path).json()["entries"]
    assert manager.post(path + "/entry", json=entry).status_code == 404
    changed = {
        **entry,
        "candidate": None,
        "id": uid,
        "version": 1,
        "data": {"Languages": "English and French"},
    }
    submit(manager, "entry", changed)
    assert manager.post(path + "/entry", json=changed).status_code == 409
    history = c.get(path + "/history/" + uid).json()
    assert (
        len(history) == 2 and history[0]["previous"]["data"]["Languages"] == "English"
    )
    assert history[0]["actor"] == "Manager"
    assert (
        manager.post(
            path + "/schema", json={"section": "Other", "field": "Custom"}
        ).status_code
        == 403
    )
    submit(c, "schema", {"section": "Other", "field": "Custom"})
    assert "Custom" in c.get(path).json()["sections"]["Other"]
    with connection() as db:
        scope(db, uuid4())
        for table in (
            "profile_entry",
            "profile_source",
            "profile_history",
            "profile_schema",
        ):
            assert not db.execute("SELECT * FROM tenant." + table).fetchall()


def test_catalogue(monkeypatch):
    c = login()
    uid = submit(c, "entry", {**base, "triggers": [trigger]})["id"]
    child = submit(
        c, "entry", {**base, "title": "Sub-service", "parent_id": uid, "related": [uid]}
    )["id"]
    assert (
        c.post(
            path + "/entry", json={**base, "id": uid, "version": 1, "parent_id": child}
        ).status_code
        == 409
    )
    event = {
        "kind": "Signal",
        "name": "Partnership",
        "body": "Regional sales and market demand",
    }
    held = submit(c, "match", event)
    assert held["status"].startswith("Held") and uid in held["candidates"]
    monkeypatch.setenv("OPENAI_API_KEY", "test-fixture")
    submit(
        c,
        "policy",
        {"provider": "OpenAI", "model": "fixture", "enabled": True, "threshold": 80},
    )

    class Gate:
        def set(self, *args, **kw):
            return True

    def simulate(service, score):
        def send(url, headers, payload):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "matches": [
                                        {
                                            "type_id": service,
                                            "score": score,
                                            "trigger": 0,
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            }

        with connection() as db:
            imr(db)
            u = db.execute(
                "SELECT * FROM tenant.member WHERE platform_admin LIMIT 1"
            ).fetchone()
            return rank(db, Match(**event), u, Gate(), send)

    assert simulate(str(uuid4()), 94)["status"].startswith("Held")
    assert simulate(uid, 79)["status"] == "No service fits"
    result = simulate(uid, 80)
    assert result["result"][0]["pitch"] == trigger["pitch"]
    assert result["result"][0]["id"] == uid
    submit(
        c,
        "override/" + str(result["id"]),
        {"service": child, "reason": "More specific scope"},
    )
    assert c.get(path).json()["matches"][0]["override_id"] == child
    assert c.get(path).json()["usage"]["calls"] == 3


def test_web_proposals_and_repeat_seed():
    from bs4 import BeautifulSoup
    from profile_import import propose, web_text
    from seed_profile import queue

    sample = BeautifulSoup(
        "<main><article><h3>Example</h3><p>Source words.</p></article></main>",
        "html.parser",
    )
    assert list(propose(web_text(sample, "https://example.com/services/"))) == [
        ("Services", "One-line description", "Example — Source words.")
    ]
    with connection() as db:
        assert queue(db) == 3
        assert queue(db) == 0
