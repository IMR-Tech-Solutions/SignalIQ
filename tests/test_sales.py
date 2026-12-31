from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from zipfile import ZipFile

import documents
import llm
import pytest
import studio
import targets
import test_drafts
import test_mail
from db import connection, imr
from fastapi import HTTPException
from test_discovery import post
from test_engine import create
from test_foundation import client, isolated, login, secret  # noqa: F401

pytestmark = pytest.mark.usefixtures("isolated")


def setup_sales(db):
    a, m, e, svc = test_drafts.team.__wrapped__(db)
    mid = m.get("/api/me").json()["user"]["id"]
    assert (
        a.patch(
            "/api/team/" + mid, json={"role": "Manager", "commercial_owner": True}
        ).status_code
        == 200
    )
    m = login("profile-manager@example.com", secret + "new")
    cid = create(a, "Test Consulting")["company_id"]
    return a, m, e, svc, cid


def test_handoff_to_cash(isolated, monkeypatch):  # noqa:F811
    a, m, e, svc, cid = setup_sales(isolated)
    s = "/api/sales"
    t = "/api/studio"
    assert len(m.get(s).json()["segments"]) == 8
    assert e.get(s).json()["audit"] == []
    assert m.get(s + "/matches").status_code == 200
    uid = post(
        e,
        s,
        {
            "op": "new",
            "channel": "Manual",
            "company": cid,
            "contact": "Ana",
            "email": "ana@example.org",
        },
    )["id"]
    today = str(date.today())
    gate = {
        "op": "qualify",
        "id": uid,
        "version": 1,
        "role": "CEO",
        "service": svc,
        "contact": "Ana",
        "email": "ana@example.org",
        "decision": "Market entry",
        "capacity": "Unknown",
        "timing": "June",
        "action": "Discuss scope",
        "due": today,
        "objective": "Market study",
        "value": "50000",
        "close": today,
        "channel": "Manual",
    }
    assert e.post(s, json=gate).status_code == 409
    post(e, s, {**gate, "confirmed": True})
    assert e.get(s + "/" + uid).status_code == 403
    assert m.get(t + "/" + uid).json()["pricing"]["suggested"] is None
    post(
        m,
        t,
        {
            "op": "methods",
            "service": svc,
            "phases": "Design",
            "sampling": "Interview",
            "timeline": "One week",
            "deliverables": "Report",
            "quality": "Review",
            "credentials": "Local team",
            "assumptions": "Recruitment",
        },
    )
    post(
        m,
        t,
        {
            "op": "brief",
            "id": uid,
            "brief": {
                "client": "Test Consulting",
                "contact": "Ana",
                "decision": "Entry",
                "request": "Assess demand [email]",
                "objectives": "Demand report",
            },
            "confirm": True,
            "dealVersion": 2,
        },
    )

    def draft(url, headers, request):
        assert url == "https://api.anthropic.com/v1/messages"
        assert request["model"] == "fixture"
        assert "internal-only" not in str(request)
        return {
            "content": [{"type": "text", "text": '{"text":"A study of demand."}'}],
            "usage": {"input_tokens": 33, "output_tokens": 5},
        }

    post(
        m, t, {"op": "model", "model": "fixture", "input_rate": "2", "output_rate": "4"}
    )
    monkeypatch.setenv("ANTHROPIC_API_KEY", "simulation")
    monkeypatch.setattr(llm, "send", draft)
    result = post(
        m, t, {"op": "generate", "kind": "Proposal", "section": "Scope", "id": uid}
    )
    assert result["output"]["text"] == "A study of demand."
    doc = {"id": uid, "kind": "Proposal", "version": 0}
    post(
        m,
        t,
        {
            **doc,
            "op": "version",
            "title": "Market entry",
            "letter": "Dear Ana",
            "sections": dict.fromkeys(documents.PROPOSAL, "Study demand"),
            "figures": "Sites | 3",
            "timeline": "Fieldwork|1|3",
            "fee": "50000",
            "scope": "Research",
            "summary": "Initial draft",
            "cost": {"margin": "internal-only"},
        },
    )
    draft_doc = m.get(t + "/" + uid).json()["docs"][0]
    assert draft_doc["content"]["gst"] == "18" and not draft_doc["signature_allowed"]
    doc["version"] = 1
    assert m.post(t, json={**doc, "op": "share", "days": 7}).status_code == 409
    assert (
        m.post(
            t, json={**doc, "op": "approve", "confirmed": True, "signature": True}
        ).status_code
        == 409
    )
    post(m, t, {**doc, "op": "approve", "confirmed": True})
    token = post(m, t, {**doc, "op": "share", "days": 7, "passcode": "review123"})[
        "token"
    ]
    public = client()
    args = {"token": token, "passcode": "review123", "op": "Open"}
    assert (
        public.post("/api/share", json={**args, "passcode": "bad"}).status_code == 403
    )
    projection = post(public, "/api/share", args)
    assert projection["signature"] is None
    assert "internal-only" not in str(projection)
    assert "GST  18%   INR 9000.00" in str(projection)
    pdf = public.post("/api/share", json={**args, "op": "Download"})
    assert pdf.content.startswith(b"%PDF")
    rid = m.get(t + "/" + uid).json()["docs"][0]["id"]
    word = m.get("/api/export/" + rid + "/word")
    assert b"internal-only" not in ZipFile(BytesIO(word.content)).read(
        "word/document.xml"
    )
    sent, _ = test_mail.fakes(monkeypatch)
    monkeypatch.setenv("MAIL_ORIGIN", "https://imr.example.org")
    test_mail.connect(m)
    post(a, "/api/mail/policy", {"enabled": True})
    message = {
        **doc,
        "op": "send",
        "token": token,
        "step": 0,
        "zone": "UTC",
        "body": "Please review " + m.get(t + "/" + uid).json()["docs"][0]["ref"],
        "confirm": True,
    }
    assert m.post(t, json=message).status_code == 409
    mid = m.get("/api/me").json()["user"]["id"]
    post(m, s, {"op": "targets", "company": cid, "owner": mid, "segment": "7"})
    assert m.post(t, json=message).status_code == 409
    post(m, s, {"op": "targets", "company": cid, "owner": mid, "segment": "0"})
    with connection() as db:
        imr(db)
        assert targets.segment(db, cid)["name"] == "Real estate developers"
    post(m, t, message)
    assert m.post(t, json=message).status_code == 409
    at = datetime.now(UTC).replace(hour=10) + timedelta(days=1)
    monkeypatch.setattr(test_mail.outreach, "now", lambda: at)
    test_mail.worker(m)
    assert len(sent) == 1
    assert token in sent[0].get_body().get_content()
    assert next(sent[0].iter_attachments()).get_payload(decode=True).startswith(b"%PDF")
    accept = {
        **args,
        "op": "accept",
        "company": "Test Consulting",
        "designation": "CEO",
        "name": "Ana",
        "date": today,
        "accepted": True,
    }
    post(public, "/api/share", accept)
    assert public.post("/api/share", json=accept).status_code == 409
    data = m.get(s).json()
    assert len(data["ledger"]) == 1 and data["rows"][0]["data"]["advance"] == "25000.00"
    post(
        m,
        s,
        {
            "id": uid,
            "version": data["rows"][0]["version"],
            "op": "ledger",
            "csv": f"kind,ref,day,amount,milestone\nInvoice,I1,{today},25000,Advance\nPayment,P1,{today},10000,Advance",
        },
    )
    assert len(m.get(s).json()["ledger"]) == 3


def test_gst_defaults_and_edits():
    doc = {"kind": "Proposal"}
    assert studio.gst_rate(doc, "IN", None) == "18"
    assert studio.gst_rate(doc, "India", {"content": {"gst": "12"}}) == "12"
    assert studio.gst_rate({**doc, "gst": "5.5"}, "India", None) == "5.5"
    assert studio.gst_rate({**doc, "gst": 0}, "India", None) == "0"
    assert studio.gst_rate(doc, "United States", None) == ""
    assert studio.gst_rate({"kind": "Plan"}, "India", None) == ""
    for v in ["", "-1", "101"]:
        with pytest.raises(HTTPException):
            studio.gst_rate({**doc, "gst": v}, "India", None)
