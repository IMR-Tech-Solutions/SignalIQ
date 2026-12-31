"""Reviewable imports and workspace relationship history."""

import base64
import csv
import io
import re
from datetime import date, timedelta

import master
import project_import
import targets
from fastapi import HTTPException
from psycopg import IntegrityError
from psycopg.types.json import Jsonb
from sales import allow, amount, check, config, day, many, one, require
from work import today

SEGMENTS = [
    "Previous client",
    "Inactive international client",
    "Old enquiry",
    "Lost proposal",
    "Business contact",
    "Referral source",
]
FIELDS = "company contact email phone country domain title segment history date service strength value reason timing owner".split()
QUESTION = "Are you planning an investment, expansion, acquisition or customer research project where IMR can help?"


def read(d):
    try:
        binary = (
            base64.b64decode(d["file"].split(",")[-1], validate=True)
            if d.get("file")
            else None
        )
        check(not binary or len(binary) < 10000000)
        if binary and binary.startswith(b"PK"):
            sheets = list(project_import.xlsx(binary, names=True))
            rows = [x for _, x in project_import.xlsx(binary, int(d.get("sheet", 0)))]
        else:
            sheets = ["CSV"]
            rows = list(
                csv.reader(
                    io.StringIO(binary.decode("utf-8-sig") if binary else d["text"])
                )
            )
        check(
            1 < len(rows) <= 2001 and len(rows[0]) <= 128,
            "Choose 1–2,000 data rows and a header.",
        )
        return {"sheets": sheets, "headers": rows[0], "rows": rows[1:]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            422, "Use a readable CSV or XLSX worksheet with values only."
        ) from e


def link(db, u, d, source="Business contact", question=None):
    r = {k: str(d.get(k) or "").strip() for k in FIELDS}
    check(all(len(v) <= 2000 for v in r.values()))
    check(
        r["company"] and (r["email"] or r["phone"]),
        "Add company and work email or phone.",
    )
    mail = r["email"].lower()
    by_mail = one(
        db,
        "SELECT t.*,c.name_key AS company_key,c.country FROM platform.contact_email e JOIN platform.contact t ON t.id=e.contact_id JOIN platform.company c ON c.id=t.company_id WHERE email=%s",
        mail,
    )
    key = master.corporate_key(r["company"])
    company = many(
        db,
        "SELECT * FROM platform.company WHERE name_key=%s AND (%s='' OR lower(country)=lower(%s))",
        key,
        r["country"],
        r["country"],
    )
    if by_mail:
        if key != by_mail["company_key"] or (
            r["contact"] and master.norm(r["contact"]) != by_mail["name_key"]
        ):
            check(
                d.get("use_existing") is True,
                "Email belongs to a different record. Confirm existing contact or correct the row.",
            )
        cid = by_mail["company_id"]
        tid = by_mail["id"]
    else:
        check(len(company) <= 1, "Multiple companies match. Supply the country.")
        check(r["contact"], "Add a business contact name.")
        check(company or r["country"], "A new directory company needs a country.")
        cid = (
            company[0]["id"]
            if company
            else master.company(
                db,
                master.Company(
                    legal_name=r["company"],
                    country=r["country"],
                    domain=r["domain"] or None,
                    source=source if question else "Business directory",
                ),
            )["id"]
        )
        existing = one(
            db,
            "SELECT * FROM platform.contact WHERE company_id=%s AND name_key=%s",
            cid,
            master.name_key(r["contact"]),
        )
        if existing and (mail or (r["phone"] and existing["phone"] != r["phone"])):
            check(
                d.get("use_existing") is True,
                "Name matches with different contact details. Confirm before linking.",
            )
        tid = master.contact(
            db,
            master.Person(
                company_id=cid,
                full_name=r["contact"],
                title=r["title"] or None,
                phone=r["phone"] or None,
                email=mail or None,
                found=date.today() if mail else None,
                source=source,
            ),
        )["id"]
    if r["phone"]:
        check(
            re.fullmatch(r"\+[1-9][0-9]{6,14}", r["phone"]),
            "Use international phone format, including +.",
        )
        db.execute(
            "UPDATE platform.contact SET phone=coalesce(phone,%s) WHERE id=%s",
            (r["phone"], tid),
        )
    owner = u["id"]
    if r["owner"]:
        owner = require(
            one(
                db,
                "SELECT id FROM tenant.member WHERE active AND role<>'Admin' AND lower(email)=lower(%s)",
                r["owner"],
            )
        )["id"]
    assigned = targets.claim(db, cid, owner)
    check(
        not r["owner"] or assigned == owner,
        "Existing owner differs. Reassign the account in Targets first.",
    )
    old = one(db, "SELECT * FROM tenant.relationship WHERE contact_id=%s", tid) or {}
    svc = old.get("service_id")
    if r["service"]:
        svc = require(
            one(
                db,
                "SELECT id FROM tenant.profile_entry WHERE section='Services' AND active AND (lower(title)=lower(%s) OR id::text=%s)",
                r["service"],
                r["service"],
            )
        )["id"]
    segment = r["segment"].capitalize() or old.get("segment", "Business contact")
    strength = r["strength"].capitalize() or old.get("strength", "Medium")
    check(
        segment in SEGMENTS and strength in ["Strong", "Medium", "Weak"],
        "Check segment and strength.",
    )
    details = old.get("details", {})
    if question:
        details["session_question"] = question
        details["origin"] = source
    elif r["history"]:
        details.pop("session_question", None)
    for k in ["value", "reason", "timing"]:
        if r[k]:
            details[k] = r[k]
    if r["value"]:
        amount(r["value"], True)
    if r["timing"]:
        day(r["timing"])
    dt = old.get("discussed")
    if r["date"]:
        dt = (
            date(1899, 12, 30) + timedelta(days=int(r["date"]))
            if r["date"].isdigit()
            else day(r["date"])
        )
        check(dt <= today(db), "History cannot be in the future.")
    db.execute(
        """INSERT INTO tenant.relationship(company_id,contact_id,service_id,segment,strength,history,discussed,details)
 VALUES(%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(workspace_id,contact_id) DO UPDATE SET service_id=excluded.service_id,segment=excluded.segment,strength=excluded.strength,history=coalesce(excluded.history,relationship.history),discussed=excluded.discussed,details=excluded.details,updated_at=now()""",
        (cid, tid, svc, segment, strength, r["history"] or None, dt, Jsonb(details)),
    )

    return (
        cid,
        tid,
        one(db, "SELECT id FROM tenant.relationship WHERE contact_id=%s", tid)["id"],
        assigned,
    )


def ingest(db, u, d):
    allow(u["role"] == "Manager")
    check(0 < len(d["rows"]) <= 2000)
    db.execute("SELECT pg_advisory_xact_lock(16001)")
    bad = 0
    for r in d["rows"]:
        try:
            with db.transaction():
                link(db, u, r)
        except (HTTPException, ValueError, OverflowError, IntegrityError) as e:
            error = getattr(
                e, "detail", "Check contact details, country, service and dates."
            )
            if r.get("issue"):
                raise HTTPException(409, error) from e
            db.execute(
                "INSERT INTO tenant.import_issue(fields,problem) VALUES(%s,%s) ON CONFLICT(workspace_id,fields) DO UPDATE SET resolved=false,problem=excluded.problem",
                (Jsonb(r), error),
            )
            bad += 1
        else:
            db.execute(
                "UPDATE tenant.import_issue SET resolved=true WHERE fields=%s OR id=%s",
                (Jsonb(r), r.get("issue")),
            )
    return {"message": f"{len(d['rows']) - bad} linked · {bad} to fix"}


BASE = """SELECT r.*,a.owner_id,m.name AS owner,t.full_name AS contact,t.title,t.phone,c.legal_name AS company,c.domain,c.country,s.title AS service,s.data,
 (SELECT e.email FROM platform.contact_email e WHERE e.contact_id=t.id ORDER BY e.verified DESC NULLS LAST LIMIT 1) AS email,
 (SELECT max(event_date) FROM platform.master_signal WHERE company_id=c.id AND state<>'Archived') AS recent,
 (SELECT jsonb_agg(p.title) FROM tenant.project p JOIN tenant.project_client pc ON pc.id=p.client_id WHERE pc.company_id=c.id OR pc.name_key=c.name_key) AS projects,
 (SELECT signal_id FROM tenant.workspace_signal WHERE relationship_id=r.id ORDER BY opened_at DESC LIMIT 1) AS review
 FROM tenant.relationship r JOIN tenant.account a ON a.company_id=r.company_id JOIN tenant.member m ON m.id=a.owner_id JOIN platform.contact t ON t.id=r.contact_id JOIN platform.company c ON c.id=r.company_id LEFT JOIN tenant.profile_entry s ON s.id=r.service_id AND s.active"""


def get(db, u, uid):
    r = require(one(db, BASE + " WHERE r.id=%s FOR UPDATE OF r", uid))
    allow(r["owner_id"] == u["id"] or u["role"] != "Executive")
    return r


def listing(db, u):
    now = today(db)
    rows = many(
        db, BASE + " WHERE a.owner_id=%s OR %s", u["id"], u["role"] != "Executive"
    )
    for r in rows:
        r.pop("data")
        r["priority"] = (
            ["Weak", "Medium", "Strong"].index(r["strength"])
            + bool(r["service"])
            + 2 * bool(r["recent"] and r["recent"] >= now - timedelta(days=90))
            + 2
            * bool(
                r["details"].get("timing")
                and day(r["details"]["timing"]) <= now + timedelta(days=30)
            )
            + bool(
                r["projects"]
                and r["discussed"]
                and r["discussed"] < now - timedelta(days=365)
            )
        )
    return {
        "rows": sorted(rows, key=lambda r: -r["priority"]),
        "fields": FIELDS,
        "segments": SEGMENTS,
        "issues": many(
            db,
            "SELECT * FROM tenant.import_issue WHERE NOT resolved ORDER BY created_at",
        )
        if u["role"] == "Manager"
        else [],
        "question": config(db, "warm_question", QUESTION),
        "past": many(
            db,
            "SELECT data->>'client' AS company,data->>'reference' AS reference,data->>'service' AS service,data->>'reason' AS reason FROM tenant.winning_history WHERE confirmed_by IS NOT NULL AND lower(data->>'outcome') LIKE 'lost%%'",
        )
        if u["role"] == "Manager"
        else [],
    }


def prepare(db, u, d):
    r = get(db, u, d["id"])
    check(
        r["history"] and r["discussed"],
        "Record a dated conversation or project first. Otherwise use regular outreach.",
    )
    check(r["service"], "Link a service before drafting.")
    check(r["owner_id"] == u["id"], "Only the company owner can start outreach.")
    if r["review"]:
        return {"review": r["review"]}
    return {
        "review": one(
            db,
            "INSERT INTO tenant.workspace_signal(signal_id,owner_id,relationship_id) VALUES(gen_random_uuid(),%s,%s) RETURNING signal_id",
            u["id"],
            r["id"],
        )["signal_id"]
    }


def context(db, u, w):
    import drafts

    r = get(db, u, w["relationship_id"])
    s = {
        "id": w["signal_id"],
        "company_id": r["company_id"],
        "company": r["company"],
        "already_client": True,
        "event_date": r["discussed"],
        "headline": r["history"],
        "summary": r["history"],
        "kind": "Reactivation",
        "links": [],
    }
    ref = {
        "id": str(r["id"]),
        "label": r["contact"],
        "permission": "Relationship history",
        "title": r["history"],
    }
    svc = {
        "id": r["service_id"],
        "title": r["service"],
        "wording": drafts.wording(r) if r["data"] else "",
        "pitch": r["history"],
    }
    return (
        s,
        {"projects": [ref], "decision": "Pursue", "fit": None},
        {
            "question": r["details"].get("session_question")
            or config(db, "warm_question", QUESTION),
            "relationship": str(r["id"]),
            **(
                {"association": True}
                if r["details"].get("origin") == "Association directory"
                else {}
            ),
            "referrer": r["details"].get("referrer"),
        },
        [svc] if svc["wording"] else [],
    )
