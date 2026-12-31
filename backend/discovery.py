"""Signal steps five and six: reuse, discover, verify and record user decisions."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID

import contact_providers as providers
import hunter
import master
import psycopg
from db import audit
from fastapi import Depends, HTTPException
from master import Data, conflict, one, require
from pydantic import EmailStr, Field, ValidationError


class Search(Data):
    name: str | None = Field(None, max_length=180)
    role: str | None = Field(None, max_length=150)
    offset: int = Field(0, ge=0, le=10000)


class Manual(Data):
    full_name: str = Field(max_length=180)
    title: str = Field(max_length=180)
    email: EmailStr
    source: str
    role: str | None = None


class Decision(Data):
    email: EmailStr
    action: Literal["verify", "select", "accept", "skip", "restore"]
    observation: UUID | None = None


def segment_titles(db, company_id):
    import targets

    return [
        v.strip()
        for v in targets.segment(db, company_id).get("roles", "").split(",")
        if v.strip()
    ]


def dossier_people(db, company_id):
    import dossiers

    return dossiers.people(db, company_id)


def context(db, u, sid):
    import partners
    import relationships

    warm = one(
        db,
        "SELECT relationship_id FROM tenant.workspace_signal WHERE signal_id=%s AND relationship_id IS NOT NULL",
        sid,
    )
    if warm:
        r = relationships.get(db, u, warm["relationship_id"])
        return {
            "legal_name": r["company"],
            "company_id": r["company_id"],
            "domain": r["domain"],
            "client": True,
            "roles": [r["title"]] if r["title"] else [],
            "people": [],
            "owner_id": r["owner_id"],
            "id": sid,
            "days": one(db, "SELECT verify_days FROM platform.match_policy")[
                "verify_days"
            ],
            "warm": r["contact_id"],
        }

    w = one(
        db,
        "SELECT partner_id FROM tenant.workspace_signal WHERE signal_id=%s AND partner_id IS NOT NULL",
        sid,
    )
    if w:
        p = partners.get(db, u, w["partner_id"])
        cat, _ = partners.lane_for(p, partners.plan(db)[0])
        return {
            "legal_name": p["name"],
            "company_id": p["company_id"],
            "client": p["client"],
            "domain": p["domain"],
            "roles": partners.split(cat["roles"]),
            "days": one(db, "SELECT verify_days FROM platform.match_policy")[
                "verify_days"
            ],
            "people": [],
            "id": sid,
            "owner_id": p["owner_id"],
            "partner": True,
        }

    s = require(
        one(
            db,
            """SELECT m.company_id,c.legal_name,c.domain,w.owner_id,
         v.definition->'roles' AS roles,tenant.already_client(c.id) AS client
         FROM tenant.workspace_signal w JOIN platform.master_signal m ON m.id=w.signal_id
         JOIN platform.company c ON c.id=m.company_id JOIN platform.signal_type t ON lower(t.name)=lower(m.kind)
         JOIN platform.type_version v ON v.type_id=t.id AND v.version=t.live
         WHERE w.signal_id=%s""",
            sid,
        )
    )
    if u["role"] == "Executive" and s["owner_id"] != u["id"]:
        raise HTTPException(403)
    s["roles"] = segment_titles(db, s["company_id"]) or s["roles"] or []
    s["days"] = one(db, "SELECT verify_days FROM platform.match_policy")["verify_days"]
    s["people"] = dossier_people(db, s["company_id"])
    s["id"] = sid
    return s


def title_key(s):
    words = master.norm(s or "").split()
    aliases = {
        "vp": "vice president",
        "ceo": "chief executive officer",
        "cto": "chief technology officer",
        "cfo": "chief financial officer",
        "cmo": "chief marketing officer",
        "coo": "chief operating officer",
        "svp": "senior vice president",
        "cso": "chief strategy officer",
        "cio": "chief information officer",
        "hr": "human resources",
    }
    return set(" ".join(aliases.get(w, w) for w in words).split()) - {
        "of",
        "and",
        "the",
    }


def target(person, roles):
    words = title_key(" ".join(person[k] or "" for k in ("role", "title")))
    return any(bool(t) and t <= words for t in map(title_key, roles))


def candidates(db, s):
    rows = db.execute(
        """SELECT t.id,t.full_name,t.title,t.role,t.source AS person_source,e.email,e.provider,e.found,e.source,
    e.provider_confidence,e.status,e.verified,e.verifier,ev.id AS observation,ev.observed_at,
    sc.decision,sc.observation_id, tenant.contact_suppressed(e.email) AS suppressed
    FROM platform.contact t LEFT JOIN platform.contact_email e ON e.contact_id=t.id
    LEFT JOIN LATERAL (SELECT id,observed_at FROM platform.email_verification WHERE email=e.email
      AND status=e.status AND verified IS NOT DISTINCT FROM e.verified ORDER BY observed_at DESC LIMIT 1) ev ON true
    LEFT JOIN tenant.signal_contact sc ON sc.email=e.email AND sc.signal_id=%s
    WHERE t.company_id=%s ORDER BY t.full_name,e.email""",
        (s["id"], s["company_id"]),
    ).fetchall()
    if s.get("warm"):
        rows = [r for r in rows if r["id"] == s["warm"]]
    for r in rows:
        r["target"] = target(r, s["roles"])
        r["dossier"] = r["id"] in s["people"]
        current = r["verified"] and r["verified"] >= date.today() - timedelta(
            days=s["days"]
        )
        if r.pop("observation_id") != r["observation"]:
            r["decision"] = None
        if not r["email"]:
            state = "Missing email"
        elif r["suppressed"] or r["status"] in ("Bounced", "Opted out"):
            state = "Blocked"
        elif r["status"] == "Invalid":
            state = "Invalid"
        elif r["decision"] == "Skipped":
            state = "Skipped"
        elif not current:
            state = "Re-verify" if r["verified"] else "Verify"
        elif r["status"] == "Risky":
            state = (
                "Risk accepted" if r["decision"] == "Risk accepted" else "Review risk"
            )
        elif r["status"] == "Valid":
            state = "Selected" if r["decision"] == "Selected" else "Reusable"
        else:
            state = "Verify"
        r["next"] = state
    order = [
        "Selected",
        "Risk accepted",
        "Reusable",
        "Review risk",
        "Re-verify",
        "Verify",
        "Missing email",
        "Skipped",
        "Invalid",
        "Blocked",
    ]
    return sorted(
        rows,
        key=lambda r: (
            r["next"] not in ("Selected", "Risk accepted"),
            not r["dossier"],
            not r["target"],
            order.index(r["next"]),
        ),
    )


def output(db, s, message="", next_offset=None):
    return {
        "company": s["legal_name"],
        "client": s["client"],
        "domain": s["domain"],
        "days": s["days"],
        "roles": s["roles"],
        "rows": candidates(db, s),
        "message": message,
        "next_offset": next_offset,
    }


def save_verification(db, email, state, verified, verifier):
    # Hunter may have checked the address before its discovery date.
    row = require(
        one(db, "SELECT * FROM platform.contact_email WHERE email=%s FOR UPDATE", email)
    )
    if row["status"] in ("Opted out", "Bounced"):
        return
    if state != "Opted out" and row["verified"] and row["verified"] > verified:
        return
    db.execute(
        "UPDATE platform.contact_email SET status=%s,verified=%s,verifier=%s WHERE email=%s",
        (state, verified, verifier, email),
    )
    db.execute(
        """INSERT INTO platform.email_verification(email,provider,found,provider_confidence,status,verified,verifier,source)
    SELECT email,provider,found,provider_confidence,status,verified,verifier,source FROM platform.contact_email WHERE email=%s""",
        (email,),
    )
    if state == "Opted out":
        db.execute(
            "INSERT INTO platform.suppression(email,reason) VALUES(%s,'Provider processing restriction') ON CONFLICT DO NOTHING",
            (email,),
        )


def add_result(db, s, provider, item, d):
    if not isinstance(item, dict) or item.get("type", "personal") != "personal":
        return False
    full = (
        d.name
        or " ".join(str(item.get(k) or "") for k in ("first_name", "last_name")).strip()
    )
    address = item.get("email" if d.name else "value")
    if (
        not full
        or not isinstance(address, str)
        or address.lower().split("@")[-1] != s["domain"].lower()
    ):
        return False
    label = "Email Finder" if d.name else "Domain Search"
    provenance = item.get("provenance")
    source = f"{provider} · {label}"
    if provenance in ("inferred", "found", "previously_found"):
        source += " · " + provenance
    urls = [
        v.get("uri")
        for v in (item.get("sources") or [])
        if isinstance(v, dict) and isinstance(v.get("uri"), str)
    ]
    if urls:
        source += " · " + urls[0][:800]
    with db.transaction():
        person = master.Person(
            company_id=s["company_id"],
            full_name=full,
            email=address,
            title=item.get("position"),
            role=d.role or item.get("position"),
            department=item.get("department"),
            seniority=item.get("seniority"),
            provider=provider,
            source=source,
            found=date.today(),
            provider_confidence=item.get("confidence", item.get("score")),
        )
        old = one(
            db,
            """SELECT e.status,t.company_id FROM platform.contact_email e
               JOIN platform.contact t ON t.id=e.contact_id WHERE e.email=%s""",
            address.lower(),
        )
        if old and (
            old["company_id"] != s["company_id"]
            or old["status"] in ("Bounced", "Opted out", "Invalid")
        ):
            return False
        if not old:
            master.contact(db, person)
        if not old and (check := hunter.verification(item)):
            save_verification(db, address.lower(), *check, provider)
        return not old


def find(db, u, s, d):
    roles = [d.role] if d.role else s["roles"]
    if d.role and d.role not in s["roles"]:
        conflict("Choose a target role for this signal.")
    known = []
    for r in candidates(db, s):
        if d.name:
            if master.norm(r["full_name"]) != master.norm(d.name):
                continue
        elif not r["dossier"] and not target(r, roles):
            continue
        if r["next"] in ("Invalid", "Blocked", "Skipped"):
            if d.name:
                return output(
                    db, s, "This address was excluded. Choose another contact."
                )
            continue
        if not r["email"]:
            known.append(r)
            continue
        return output(
            db,
            s,
            "Stored contact found · "
            + r["full_name"]
            + " · "
            + r["next"]
            + ". No provider call.",
        )
    if not s["domain"]:
        return output(
            db,
            s,
            "Add a company website domain in the directory or enter a work email manually.",
        )
    if not d.name and not roles:
        conflict("Set target roles or provide a person's name.")
    if not d.name and known and not d.offset:
        d = d.model_copy(update={"name": known[0]["full_name"]})
    if d.name and not master.norm(d.name):
        conflict("Enter a business contact name.")
    for name, adapter in providers.chain(db, u, s["id"], "can_find"):
        if d.name:
            code, data, msg = adapter.find_email(s["domain"], d.name)
        else:
            code, data, msg = adapter.find_people(s["domain"], roles, d.offset, 10)
        if code != 200 or not isinstance(data, dict):
            return output(db, s, name + " · " + msg)
        values = [data] if d.name and data.get("email") else data.get("emails") or []
        if not isinstance(values, list):
            return output(db, s, "Unexpected provider response.")
        if not values:
            continue
        db.execute("SELECT pg_advisory_xact_lock(342172)")
        saved = 0
        for item in values[:10]:
            try:
                saved += int(add_result(db, s, name, item, d))
            except (
                ValueError,
                TypeError,
                ValidationError,
                HTTPException,
                psycopg.IntegrityError,
            ):
                continue
        return output(
            db,
            s,
            f"{name} · {saved} new contacts · {len(values) - saved} existing or unavailable",
            None if d.name else d.offset + len(values),
        )
    return output(
        db,
        s,
        "No new address found. Check provider settings or add a contact manually.",
    )


def decide(db, u, s, d):
    email = d.email.lower()
    r = require(next((r for r in candidates(db, s) if r["email"] == email), None))
    if r["observation"] != d.observation:
        conflict("Verification changed. Reopen this signal.")
    state = r["next"]
    if d.action == "verify":
        if state not in ("Verify", "Re-verify"):
            return output(db, s, "No verification needed · " + state)
        for name, adapter in providers.chain(db, u, s["id"], "can_verify"):
            code, data, msg = adapter.verify(email)
            if code == 451:
                save_verification(db, email, "Opted out", date.today(), name)
                return output(db, s, "Address suppressed at provider request.")
            if code == 202:
                return output(db, s, "Verification pending. Check again with Verify.")
            if code != 200 or not isinstance(data, dict):
                return output(db, s, name + " · " + msg)
            if str(data.get("email", "")).lower() != email:
                return output(db, s, "Mismatched verification. No change.")
            check = hunter.verification(data, direct=True)
            if check:
                save_verification(db, email, *check, name)
                return output(
                    db,
                    s,
                    "Invalid address. Choose another contact."
                    if check[0] == "Invalid"
                    else "Verification recorded · " + check[0],
                )
            return output(
                db, s, "No conclusive verification. This address remains on hold."
            )
        return output(db, s, "No verifier enabled. Contact an Admin.")
    if d.action == "restore":
        db.execute(
            "DELETE FROM tenant.signal_contact WHERE signal_id=%s AND email=%s",
            (s["id"], email),
        )
        return output(db, s, "Decision cleared")
    if state in ("Blocked", "Invalid", "Skipped", "Missing email"):
        conflict("Choose a different contact.")
    if d.action == "select" and state != "Reusable":
        conflict("Verify this work email first.")
    if d.action == "accept" and state != "Review risk":
        conflict("Only a recent risky result can be accepted.")
    if d.action != "skip":
        db.execute(
            "DELETE FROM tenant.signal_contact WHERE signal_id=%s AND decision<>'Skipped'",
            (s["id"],),
        )
    value = {"accept": "Risk accepted", "select": "Selected", "skip": "Skipped"}[
        d.action
    ]
    db.execute(
        """INSERT INTO tenant.signal_contact(signal_id,email,actor,decision,observation_id)
       VALUES(%s,%s,%s,%s,%s) ON CONFLICT(workspace_id,signal_id,email) DO UPDATE SET actor=excluded.actor,
       decision=excluded.decision,observation_id=excluded.observation_id,decided_at=clock_timestamp()""",
        (s["id"], email, u["id"], value, r["observation"]),
    )
    return output(db, s, value + " · " + r["full_name"])


def install(app, database, ready):
    def admin(u=Depends(ready)):
        if u["role"] != "Admin" or not u["platform_admin"]:
            raise HTTPException(403)
        return u

    @app.get("/api/providers")
    def settings(db=Depends(database), u=Depends(admin)):
        return {
            "providers": providers.providers(db),
            "calls": db.execute("""SELECT c.provider,c.operation,c.started_at,c.outcome,c.credits,c.reserved,c.unit,c.http_status,m.name AS actor
             FROM tenant.provider_call c JOIN tenant.member m ON m.id=c.actor ORDER BY started_at DESC LIMIT 100""").fetchall(),
        }

    @app.post("/api/providers")
    def configure(d: providers.Config, db=Depends(database), u=Depends(admin)):
        return providers.configure(db, d, u)

    @app.get("/api/discovery/{sid}")
    def show(sid: UUID, db=Depends(database), u=Depends(ready)):
        return output(db, context(db, u, sid))

    @app.post("/api/discovery/{sid}/{op}")
    def action(
        sid: UUID,
        op: Literal["find", "manual", "decision"],
        d: Search | Manual | Decision,
        db=Depends(database),
        u=Depends(ready),
    ):
        s = context(db, u, sid)
        audit(db, u["id"], "Signal contact · " + op)
        db.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,802))",
            (str(s["company_id"]),),
        )
        if op == "find" and isinstance(d, Search):
            return find(db, u, s, d)
        if op == "decision" and isinstance(d, Decision):
            return decide(db, u, s, d)
        if op == "manual" and isinstance(d, Manual):
            if d.role and d.role not in s["roles"]:
                conflict("Choose a valid target role.")
            db.execute("SELECT pg_advisory_xact_lock(342172)")
            if one(
                db,
                "SELECT 1 FROM platform.contact_email WHERE email=%s",
                d.email.lower(),
            ):
                conflict("Email already recorded. Use the stored contact.")
            try:
                master.contact(
                    db,
                    master.Person(
                        **d.model_dump(),
                        company_id=s["company_id"],
                        provider="Manual",
                        found=date.today(),
                    ),
                )
            except psycopg.IntegrityError:
                conflict("Could not save the address. Check the contact details.")
            return output(db, s, "Added to the Contact Database")
        raise HTTPException(422, "Check the contact fields.")
