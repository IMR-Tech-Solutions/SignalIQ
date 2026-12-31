import pytest
from db import audit, connection
from fetcher import Response
from ingestion import plan, run
from test_foundation import isolated, login, secret  # noqa: F401
from test_reader import ARTICLE, RSS, fixture, root

pytestmark = pytest.mark.usefixtures("isolated")
base = "/api/knowledge/"


def post(c, path, **data):
    res = c.post(base + path, json=data)
    assert res.status_code == 200, res.text
    return res.json()


def get(c, path):
    res = c.get(base + path)
    assert res.status_code == 200, res.text
    return res.json()


def execute(uid, pages):
    return run(uid, None, lambda cache: fixture(pages))


def test_source_lifecycle():
    c = login()
    urls = [root + "/feed", root + "/feed#test", "http://127.0.0.1"]
    results = post(c, "intake", urls=urls)["results"]
    uid = results[0]["id"]
    assert "error" in results[1] and "error" in results[2]
    assert (
        execute(uid, {"/feed": Response(root + "/feed", 200, RSS, {"etag": "v1"})})
        == "Ready"
    )
    assert get(c, "preview/" + uid)["items"][0]["title"] == "Press release"
    assert get(c, "summary")["total"] == 0
    sid = post(
        c,
        "confirm/" + uid,
        name="Demo",
        tags=["public"],
        group_name="Research",
        partner=True,
    )["id"]
    assert get(c, "list/sources?q=public")["total"] == 1
    assert "error" in post(c, "intake", urls=[urls[0]])["results"][0]
    assert get(c, "summary")["today"] == 1
    assert (
        c.patch(
            base + "source/" + sid, json={"name": "Daily research", "hours": 6}
        ).status_code
        == 200
    )

    def schedule():
        with connection() as db:
            audit(db, "test", "advance clock")
            db.execute(
                "UPDATE platform.source SET next_fetch=now() WHERE id=%s", (sid,)
            )
            jobs = plan(db)
            assert not plan(db)
            return jobs[0]["id"]

    def unchanged(url, headers):
        assert headers["If-None-Match"] == "v1"
        return Response(url, 304, b"")

    execute(schedule(), {"/feed": unchanged})
    assert get(c, "list/log")["rows"][0]["http_status"] == 304
    execute(schedule(), {"/feed": RSS})
    assert get(c, "list/log")["rows"][0]["added"] == 0
    execute(schedule(), {"/feed": RSS.replace(b"Public details", b"New text")})
    assert get(c, "list/raw")["total"] == 2
    for _ in range(5):
        assert execute(schedule(), {"/feed": Response(root, 500, b"")}) == "Failed"
    assert get(c, "list/sources")["rows"][0]["status"] == "Paused"
    assert get(c, "notices")[0]["message"].startswith("Daily research")
    post(c, "bulk", ids=[sid], action="Resume")
    assert get(c, "list/sources")["rows"][0]["failures"] == 0
    post(c, "bulk", ids=[sid], action="Pause")
    post(c, "bulk", ids=[sid], action="Retag", tags=["fresh"])
    assert get(c, "list/sources?q=fresh")["total"] == 1


def test_manual_and_once():
    c = login()
    uid = post(c, "intake", urls=[root + "/private"])["results"][0]["id"]
    assert execute(uid, {}) == "Manual only"
    sid = post(c, "confirm/" + uid, name="Manual")["id"]
    assert get(c, "list/manual")["rows"][0]["due"]
    post(
        c, "manual/" + sid, title="Paste", body="Published item", published="2025-03-02"
    )
    assert not get(c, "list/manual")["rows"][0]["due"]
    uid = post(c, "intake", urls=[root + "/once"], once=True)["results"][0]["id"]
    assert execute(uid, {"/once": ARTICLE}) == "Complete"
    assert not get(c, "list/sources?q=once")["total"]
    row = get(c, "list/raw?q=Opening")["rows"][0]
    assert get(c, "raw/" + row["id"])["body"].endswith("Public report")
    assert c.patch(base + "retention", json={"days": 28}).status_code == 200
    assert get(c, "summary")["retention"] == 28
    assert get(c, "list/queue")["total"] >= 2


def test_permissions():
    c = login()
    email = "knowledge@example.com"
    assert (
        c.post(
            "/api/team",
            json={
                "name": "Test Manager",
                "role": "Manager",
                "email": email,
                "password": secret,
            },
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
    assert m.get(base + "notices").status_code == 200
    assert m.get(base + "summary").status_code == 403
    assert m.post(base + "intake", json={"urls": [root]}).status_code == 403


def test_retention_and_worker_replay():
    import os
    from unittest.mock import patch

    import psycopg
    from ingestion import expire
    from jobs import acquire, dispatch

    c = login()
    results = post(c, "intake", urls=[root + "/stale", root + "/expires"])["results"]
    preview_id, raw_id = [row["id"] for row in results]
    with patch.object(acquire, "apply_async") as publish:
        dispatch()
        enqueued = {call.kwargs["args"][0] for call in publish.call_args_list}
        assert preview_id in enqueued and raw_id in enqueued
    for path, uid in [("/stale", preview_id), ("/expires", raw_id)]:
        assert (
            execute(uid, {path: ARTICLE.replace(b"Opening", b"Unique item")}) == "Ready"
        )
        assert execute(uid, {}) is None
    src = post(c, "confirm/" + raw_id, name="Expiring feed")["id"]
    assert get(c, "list/raw?q=Unique")["total"] == 1
    post(c, "bulk", ids=[src], action="Frequency", hours=168)
    assert get(c, "list/sources?q=Expiring")["rows"][0]["hours"] == 168
    with psycopg.connect(os.environ["MIGRATION_URL"]) as admin:
        audit(admin, "test", "simulate time passing")
        admin.execute(
            "UPDATE platform.read_job SET finished_at=now()-interval '26 hours' WHERE id=%s",
            (preview_id,),
        )
        admin.execute(
            "UPDATE platform.raw_item SET fetched_at=now()-interval '181 days' WHERE title='Unique item'"
        )
    with connection() as db:
        expire(db)
    assert get(c, "list/raw?q=Unique")["total"] == 0
    assert get(c, "list/queue?q=stale")["rows"][0]["status"] == "Expired"
    assert c.get(base + "preview/" + preview_id).status_code == 404
    assert get(c, "list/log?q=expires")["total"] == 1
    assert "id" in post(c, "intake", urls=[root + "/stale"])["results"][0]
