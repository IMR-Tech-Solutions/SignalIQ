import base64
import io
import json
from datetime import date, timedelta
from uuid import uuid4
from zipfile import ZipFile

import pytest
from db import connection, imr, scope
from fastapi import HTTPException
from project_import import records
from projects import Import, enrich
from test_foundation import isolated, login  # noqa: F401
from test_profile import base, person

pytestmark = pytest.mark.usefixtures("isolated")
url = "/api/projects"


def request(c, path, d):
    r = c.post(url + "/" + path, json=d)
    assert r.status_code == 200, r.text
    return r.json()


def listing(c, **q):
    r = c.get(url, params=q)
    assert r.status_code == 200, r.text
    return r.json()


def workbook(formula=""):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr(
            "xl/workbook.xml",
            '<workbook xmlns:r="urn:test"><sheets><sheet name="Study" r:id="rId1"/></sheets></workbook>',
        )
        z.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>',
        )
        z.writestr(
            "xl/sharedStrings.xml",
            "<sst><si><t>Glass</t></si><si><t>Example</t></si></sst>",
        )
        z.writestr(
            "xl/worksheets/sheet1.xml",
            f'<worksheet><sheetData><row r="3"><c r="A3" t="s"><v>0</v></c><c r="B3" t="s"><v>1</v></c><c r="C3" t="inlineStr"><is><t>Japan</t></is></c><c r="F3" t="inlineStr">{formula}<is><t>Anonymise</t></is></c></row></sheetData></worksheet>',
        )
    return base64.b64encode(buf.getvalue()).decode()


def test_excel():
    row = records(
        Import(filename="demo.xlsx", content=workbook(), default="Do not reference")
    )[0]
    assert (
        row["country"] == "Japan"
        and row["title"] == "Glass"
        and row["row"] == 3
        and row["permission"] == "Anonymise"
    )
    with pytest.raises(HTTPException):
        records(
            Import(
                filename="demo.xlsx",
                content=workbook("<f>1+1</f>"),
                default="Anonymise",
            )
        )


def test_import_and_confidentiality():
    c = login()
    manager = person(c, "Manager")
    executive = person(c, "Executive")
    src = 'Client country,Client name,Project title,Naming permission,Year\r\nIndia,Sample Pvt Ltd,"Sample, packaging",Anonymise,2024\r\nIndia,Sample,"Sample, packaging",Name the client,2024\r\nUK,Example,Private rollout,,2024\r\nUSA,,Missing,,2024\r\nIndia,Sample,Second,,wrong'
    upload = {
        "filename": "test.csv",
        "content": base64.b64encode(src.encode()).decode(),
        "default": "Do not reference",
    }
    typo = request(
        manager,
        "import",
        {
            "text": "Title,Client,Country,Naming permision\nStudy,Example,India,Do not reference",
            "default": "Name the client",
        },
    )
    assert typo["ready"] == 0 and "column" in typo["rows"][0]["error"]
    preview = request(manager, "import", upload)
    assert preview["ready"] == 2 and preview["skipped"] == 3
    assert not listing(manager)["rows"]
    upload["commit"] = True
    assert executive.post(url + "/import", json=upload).status_code == 403
    assert request(manager, "import", upload)["ready"] == 2
    assert not request(manager, "import", upload)["ready"]
    assert listing(manager, tab="clients")["total"] == 2
    assert executive.get(url + "?tab=clients").status_code == 403
    assert listing(executive)["total"] == 1
    assert listing(executive, q="Sample")["total"] == 0
    assert listing(manager, q="Sample")["total"] == 1
    refs = request(executive, "match", {"text": "Sample packaging"})
    assert len(refs) == 1 and refs[0]["label"] == "A company in India"
    assert "Sample" not in str(refs) and "Private rollout" not in str(refs)
    assert (
        c.post(
            "/api/master/companies",
            json={
                "legal_name": "Other Record",
                "country": "India",
                "source": "Test",
                "aliases": "Sample",
            },
        ).status_code
        == 200
    )
    co = c.get("/api/master/companies").json()["rows"][0]
    assert co["already_client"]
    for age in (30, 31):
        signal = {
            "company_id": co["id"],
            "kind": "Expansion" if age == 30 else "Contract",
            "headline": "Packaging opens" if age == 30 else "New logistics contract",
            "event_date": str(date.today() - timedelta(days=age)),
            "source": f"https://example.com/study/{age}",
            "summary": "Paper and packaging" if age == 30 else "Freight agreement",
            "confidence": "High",
            "freshness": 90,
        }
        assert c.post("/api/master/signals", json=signal).status_code == 200
    assert len(c.get("/api/master/signals").json()["rows"]) == 2
    recent = listing(c, tab="recent")
    assert recent["days"] == 30 and recent["total"] == 1
    assert recent["rows"][0]["headline"] == "Packaging opens"
    assert recent["rows"][0]["already_client"]
    with connection() as db:
        imr(db)
        assert db.execute(
            "SELECT tenant.already_client(%s) AS flag", (co["id"],)
        ).fetchone()["flag"]
        scope(db, uuid4())
        assert not db.execute(
            "SELECT tenant.already_client(%s) AS flag", (co["id"],)
        ).fetchone()["flag"]
        for table in ("project", "project_client", "project_policy", "project_call"):
            assert not db.execute("SELECT * FROM tenant." + table).fetchall()


def test_enrichment_and_edit(monkeypatch):
    c = login()
    service = c.post("/api/profile/entry", json=base).json()["id"]
    monkeypatch.setenv("OPENAI_API_KEY", "sample-key")
    request(
        c,
        "settings",
        {"model": "fixture", "days": 45, "provider": "OpenAI", "enabled": True},
    )
    r = request(
        c,
        "import",
        {
            "text": "\n".join(f"Sensors {i} | Demo buyer | USA" for i in range(7)),
            "default": "Name the client",
            "commit": True,
        },
    )
    assert r["ready"] == 7

    class Gate:
        def set(self, *args, **kwargs):
            return True

    def transport(url, headers, body):
        assert "Demo buyer" not in str(body)
        data = {
            "type_id": "project",
            "industry": "Electronics",
            "keywords": "Sensors",
            "geography": "Europe",
            "service_id": service,
        }
        return {"choices": [{"message": {"content": json.dumps({"matches": [data]})}}]}

    with connection() as db:
        assert enrich(db, Gate(), transport)
    data = listing(c)
    assert data["usage"]["calls"] == 1
    row = next(x for x in data["rows"] if x["state"] == "Enriched")
    assert "industry" in row["inferred"] and row["service_id"] == service
    assert c.get("/api/profile").json()["entries"][0]["linked_projects"] == 1
    update = {
        "permission": "Name the client",
        "industry": "Verified research",
        "version": row["version"],
        "confirm": ["geography"],
    }
    path = url + "/" + row["id"]
    assert c.patch(path, json=update).status_code == 200
    assert c.patch(path, json=update).status_code == 409
    revised = next(x for x in listing(c)["rows"] if x["id"] == row["id"])
    assert revised["industry"] == "Verified research" and set(revised["inferred"]) == {
        "keywords",
        "service_id",
    }
    matches = request(c, "match", {"text": "Sensors"})
    assert len(matches) == 5 and matches[0]["score"] >= matches[-1]["score"]

    def bad(*args):
        return {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"matches": [{"type_id": "project", "outcome": "fake"}]}
                        )
                    }
                }
            ]
        }

    with connection() as db:
        assert enrich(db, Gate(), bad)
        assert (
            db.execute("SELECT issue FROM tenant.project WHERE attempts=1").fetchone()[
                "issue"
            ]
            == "Unsupported model output"
        )
