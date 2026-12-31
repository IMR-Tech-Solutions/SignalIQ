from datetime import date, timedelta
from uuid import uuid4

import pytest
from db import connection, imr, scope
from test_foundation import isolated, login, secret  # noqa: F401

pytestmark = pytest.mark.usefixtures("isolated")
base = "/api/master/"
today = date.today()


def ago(n):
    return str(today - timedelta(days=n))


def add(c, tab, **kw):
    r = c.post(base + tab, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def listing(c, tab, **params):
    r = c.get(base + tab, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def company(c, name):
    return add(
        c,
        "companies",
        legal_name=name,
        country="India",
        source="Manual",
        industry="Test",
    )["id"]


def test_directory():
    c = login()
    cid = company(c, "Testing Pvt. Ltd.")
    assert (
        add(
            c,
            "companies",
            legal_name="Testing",
            domain="https://www.testing.example.com/path",
            aliases="Alternate",
            country="INDIA",
            source="Manual",
        )["id"]
        == cid
    )
    assert (
        add(
            c,
            "companies",
            legal_name="Brand",
            domain="testing.example.com",
            country="India",
            source="Manual",
        )["id"]
        == cid
    )
    assert company(c, "Alternate") == cid
    assert listing(c, "companies", q="Brand")["rows"][0]["id"] == cid


def test_contacts():
    c = login()
    cid = company(c, "Demo Contact")
    person = {
        "full_name": "Sample User",
        "company_id": cid,
        "source": "Manual",
        "provider": "Manual",
        "found": ago(130),
        "email": "SAMPLE@example.com",
        "role": "Director",
        "verified": ago(110),
        "verifier": "Manual",
        "status": "Valid",
    }
    uid = add(c, "contacts", **person)["id"]

    def record():
        return listing(c, "contacts", role="Director", company_id=cid)["rows"][0]

    assert record()["next_step"] == "Re-verify"
    assert (
        add(
            c,
            "contacts",
            **dict(
                person,
                email="sample@example.com",
                verified=ago(2),
                last_contacted=ago(3),
            ),
        )["id"]
        == uid
    )
    add(c, "contacts", **dict(person, status="Invalid"))
    assert record()["next_step"] == "Reusable"
    assert listing(c, "contacts", start=ago(5), provider="Manual")["total"] == 1
    for status in ("Bounced", "Valid", "Opted out", "Valid"):
        add(c, "contacts", **dict(person, status=status, verified=ago(1)))
    assert record()["status"] == "Opted out"
    assert len(listing(c, "contacts/" + uid)) == 7
    add(c, "segments", name="Directors", filters={"role": "Director"})
    assert listing(c, "meta")["segments"][0]["name"] == "Directors"
    with connection() as db:
        imr(db)
        assert db.execute("SELECT * FROM platform.contact_email").fetchall()
        scope(db, uuid4())
        assert not db.execute("SELECT * FROM platform.contact_email").fetchall()
        assert not db.execute("SELECT * FROM platform.email_verification").fetchall()
        assert not db.execute("SELECT * FROM tenant.segment").fetchall()
    assert (
        c.patch(base + "providers", json={"name": "Manual", "reuse": "Yes"}).status_code
        == 200
    )
    with connection() as db:
        scope(db, uuid4())
        assert db.execute("SELECT * FROM platform.contact_email").fetchall()


def signal(c, name):
    return {
        "company_id": company(c, name),
        "kind": "Expansion",
        "headline": "New plant opens",
        "summary": "Solar panel production begins in Pune",
        "source": "https://example.com/" + name,
        "event_date": ago(2),
        "confidence": "Low",
        "freshness": 30,
    }


def test_repo():
    c = login()
    d = signal(c, "First")
    uid = add(c, "signals", **d)["id"]

    def match(**kw):
        assert add(c, "signals", **dict(d, **kw))["id"] == uid

    match(headline="Reworded", event_date=ago(75))
    match(source="https://example.com/second", event_date=ago(75))
    match(
        headline="Completely different",
        summary="A new story",
        event_date=ago(82),
        source="https://example.com/third",
    )
    match(headline="Plant opens new", source="https://example.com/fourth")
    row = listing(
        c,
        "signals",
        country="India",
        sources="second",
        confidence="High",
        company_id=d["company_id"],
    )["rows"][0]
    assert row["lifecycle"] == "Stale" and row["event_date"] == ago(82)
    assert len(row["sources"].split()) == 4
    assert (
        c.patch(base + "signals/" + uid, json={"state": "Archived"}).status_code == 200
    )
    assert listing(c, "signals", lifecycle="Archived")["total"] == 1
    assert c.post(base + "signals", json=dict(d, source="invalid")).status_code == 422


@pytest.mark.parametrize("same", [True, False])
def test_review(same):
    c = login()
    d = signal(c, "Trial" + str(same))
    uid = add(c, "signals", **d)["id"]
    d.update(
        summary="Solar panel production begins in Mumbai",
        event_date=ago(65),
        source=d["source"] + "/news",
    )
    r = add(c, "signals", **d)
    assert r["action"] == "Pending review"
    assert add(c, "signals", **d) == r
    assert listing(c, "reviews")["rows"][0]["candidate_id"] == uid
    assert listing(c, "signals", company_id=d["company_id"])["total"] == 1
    answer = add(c, "reviews/" + r["id"], same=same)
    assert (answer["id"] == uid) == same
    assert add(c, "signals", **d)["id"] == answer["id"]
    assert c.post(base + "reviews/" + r["id"], json={"same": same}).status_code == 409


def test_permissions():
    c = login()
    email = "viewer@example.com"
    assert (
        c.post(
            "/api/team",
            json={
                "name": "Test viewer",
                "email": email,
                "password": secret,
                "role": "Executive",
            },
        ).status_code
        == 201
    )
    e = login(email)
    assert e.get(base + "companies").status_code == 403
    assert (
        e.post(
            "/api/password", json={"current": secret, "password": secret + "changed"}
        ).status_code
        == 200
    )
    assert e.get(base + "companies").status_code == 200
    assert e.get(base + "reviews").status_code == 403
    assert (
        e.post(
            base + "companies",
            json={"legal_name": "Trial", "country": "India", "source": "test"},
        ).status_code
        == 403
    )
    assert listing(e, "meta")["segments"] == []


def test_rules_and_history():
    c = login()
    original = listing(c, "meta")["policy"]
    assert original == {"days": 7, "verify_days": 90, "review_at": 70, "merge_at": 95}
    assert (
        c.patch(base + "policy", json={**original, "review_at": 99}).status_code == 409
    )
    try:
        assert (
            c.patch(
                base + "policy", json={**original, "merge_at": 101, "days": 0}
            ).status_code
            == 200
        )
        d = signal(c, "Custom")
        add(c, "signals", **d)
        second = {
            **d,
            "source": d["source"] + "/2",
            "headline": "Plant opens new",
            "event_date": ago(1),
        }
        assert add(c, "signals", **second)["action"] == "Pending review"
        # A separate company can be named in the same source.
        assert (
            add(c, "signals", **{**d, "company_id": company(c, "Other")})["action"]
            == "Created"
        )
        person = {
            "full_name": "Sample Two",
            "company_id": d["company_id"],
            "source": "Manual",
            "found": ago(12),
            "email": "second@example.com",
            "title": "Analyst",
            "verified": ago(11),
            "verifier": "Manual",
            "status": "Valid",
        }
        add(c, "contacts", **person)
        add(c, "contacts", **{**person, "title": "Director", "verified": ago(3)})
        add(c, "contacts", **person)
        rows = listing(c, "contacts", company_id=d["company_id"], q="Director")["rows"]
        assert len(rows) == 1 and rows[0]["title"] == "Director"
    finally:
        c.patch(base + "policy", json=original)
