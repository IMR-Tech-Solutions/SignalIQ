"""Exercise the external integrations with local fixtures only."""

import base64
import io
import json
from zipfile import ZipFile

import dossiers
import llm
import relationships
from db import connection, imr
from test_discovery import post
from test_foundation import isolated  # noqa: F401
from test_sales import setup_sales


def test_select_sheet():
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            '<workbook xmlns:r="urn:test"><sheets><sheet name="First" r:id="s1"/><sheet name="Second" r:id="s2"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships><Relationship Id="s1" Target="worksheets/one.xml"/><Relationship Id="s2" Target="worksheets/two.xml"/></Relationships>',
        )
        for name in ["one", "two"]:
            z.writestr(
                "xl/worksheets/" + name + ".xml",
                f'<worksheet><sheetData><row><c t="inlineStr"><is><t>company</t></is></c></row><row><c t="inlineStr"><is><t>{name}</t></is></c></row></sheetData></worksheet>',
            )
    data = relationships.read(
        {"sheet": 1, "file": base64.b64encode(buf.getvalue()).decode()}
    )
    assert data == {
        "sheets": ["First", "Second"],
        "headers": ["company"],
        "rows": [["two"]],
    }


def test_opt_in_limits_and_quotes(isolated, monkeypatch):  # noqa: F811
    _, m, _, _, cid = setup_sales(isolated)
    path = "/api/growth"
    request = {
        "op": "research",
        "company": cid,
        "url": "https://example.org/report",
        "terms": True,
        "ai": True,
        "field": "Business / Products",
    }
    assert m.post(path, json=request).status_code == 403
    cfg = {
        **dossiers.DEFAULT,
        "ai": True,
        "model": "fixture",
        "external": True,
        "input_rate": 2,
        "output_rate": 3,
        "spend": 1,
        "monthlySpend": 1,
        "fetches": 2,
    }
    post(m, path, dict(op="settings", **cfg))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fixture")
    monkeypatch.setattr(dossiers.profile_import, "extract", lambda *_: "Makes pumps.")

    def model(*args):
        facts = [
            {
                "field": request["field"],
                "val": v,
                "excerpt": "Makes " + v + ".",
                "confidence": "High",
            }
            for v in ["pumps", "cars"]
        ]
        return {
            "content": [{"type": "text", "text": json.dumps({"facts": facts})}],
            "usage": {"input_tokens": 100, "output_tokens": 50},
        }

    monkeypatch.setattr(llm, "send", model)
    assert post(m, path, request)["message"] == "Review findings"
    result = m.get(path + "/dossiers?company=" + cid).json()
    assert [r["val"] for r in result["rows"] if r["status"] == "AI-extracted"] == [
        "pumps"
    ]
    post(m, path, dict(op="settings", **{**cfg, "spend": 0.001}))
    assert (
        post(
            m,
            path,
            {
                "op": "research",
                "saved": result["sources"][0]["id"],
                "ai": True,
                "company": cid,
            },
        )["message"]
        == "Queued"
    )
    post(m, path, dict(op="settings", **cfg))
    monkeypatch.setattr(llm, "send", lambda *_: {})
    assert "Provider failed" in post(m, path, request)["message"]
    assert post(m, path, request)["message"] == "Queued"
    with connection() as db:
        imr(db)
        assert (
            db.execute("SELECT count(*) n FROM tenant.dossier_call").fetchone()["n"]
            == 2
        )
