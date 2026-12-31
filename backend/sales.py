"""Workspace sales inbox, qualification and commercial records."""

import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

import projects
from db import audit
from fastapi import Depends, HTTPException
from master import conflict, one, require
from psycopg.types.json import Jsonb


def many(db, sql, *args):
    return db.execute(sql, args).fetchall()


def check(ok, msg="Check the required fields."):
    if not ok:
        conflict(msg)


def allow(ok):
    if not ok:
        raise HTTPException(403)


def config(db, key, default=None):
    row = one(db, "SELECT value FROM tenant.sales_config WHERE key=%s", key)
    return row["value"] if row else default


def store(db, key, value):
    db.execute(
        "INSERT INTO tenant.sales_config(key,value) VALUES(%s,%s) ON CONFLICT(workspace_id,key) DO UPDATE SET value=excluded.value,version=tenant.sales_config.version+1",
        (key, Jsonb(value)),
    )


def log(db, p, actor, kind, d):
    db.execute(
        "INSERT INTO tenant.sales_event(deal_id,actor,kind,detail) VALUES(%s,%s,%s,%s)",
        (p["id"], str(actor), kind, Jsonb(d)),
    )


def save(db, p):
    db.execute(
        """UPDATE tenant.deal SET owner_id=%s,stage=%s,service_id=%s,data=%s,version=version+1,updated_at=now(),contact=%s,role=%s,email=%s WHERE id=%s""",
        (
            p["owner_id"],
            p["stage"],
            p["service_id"],
            Jsonb(p["data"]),
            p["contact"],
            p["role"],
            p["email"],
            p["id"],
        ),
    )


def commercial(db):
    return one(db, "SELECT id FROM tenant.member WHERE commercial_owner AND active")


def record(db, u, uid):
    p = require(
        one(
            db,
            "SELECT d.*,c.legal_name AS company,c.country FROM tenant.deal d JOIN platform.company c ON d.company_id=c.id WHERE d.id=%s FOR UPDATE OF d",
            uid,
        )
    )
    allow(u["role"] != "Executive" or u["id"] == p["owner_id"])
    return p


def create(
    db,
    cid,
    owner,
    channel,
    origin,
    email=None,
    contact=None,
    role=None,
    service=None,
    data=None,
):
    return one(
        db,
        """INSERT INTO tenant.deal(company_id,owner_id,channel,origin,email,contact,role,service_id,data)
 VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(workspace_id,channel,origin) DO UPDATE SET updated_at=now() RETURNING *""",
        cid,
        owner,
        channel,
        origin,
        email,
        contact,
        role,
        service,
        Jsonb(data or {}),
    )


def reply(db, seq, event):
    w = require(
        one(
            db,
            """SELECT w.relationship_id,w.partner_id,w.owner_id,d.inputs,d.content FROM tenant.workspace_signal w
 JOIN tenant.email_draft d USING(workspace_id,signal_id) WHERE w.signal_id=%s AND d.version=%s""",
            seq["signal_id"],
            seq["version"],
        )
    )
    c = w["inputs"]["evidence"]["contact"]
    p = create(
        db,
        seq["company_id"],
        w["owner_id"],
        "Partner reply"
        if w["partner_id"]
        else "Reactivation reply"
        if w["relationship_id"]
        else "Signal reply",
        str(seq["id"]),
        seq["recipient"],
        c["full_name"],
        c.get("title"),
        w["content"]["service_id"],
    )
    p["data"]["outcome"] = "Awaiting review"
    if p["stage"] == "Nurture":
        p["data"].update(action="Review client reply", due=str(date.today()))
    save(db, p)
    log(db, p, seq["sender"], "Reply", {"text": event["text"]})
    db.execute(
        "UPDATE tenant.workspace_signal SET status='Replied',version=version+1 WHERE signal_id=%s",
        (seq["signal_id"],),
    )

    return p


def partner_summary(db, u):
    import partners

    results = []
    for c in partners.plan(db)[0]["campaigns"]:
        counts = one(
            db,
            """SELECT count(DISTINCT p.id) FILTER(WHERE e.kind='Pitch' AND e.occurred_at>=date_trunc('week',now())) AS pitched,count(e.id) FILTER(WHERE e.kind='Meeting' AND e.occurred_at>=date_trunc('week',now())) AS meetings,count(DISTINCT p.id) FILTER(WHERE p.active_since>current_date-90) AS active FROM tenant.partner p LEFT JOIN tenant.partner_event e ON p.id=e.partner_id WHERE p.campaign=%s AND (%s OR p.owner_id=%s)""",
            c["id"],
            u["role"] != "Executive",
            u["id"],
        )
        results.append(
            {
                "campaign": c["name"],
                **{
                    k: str(counts[k]) + " / " + str(c[t] or "unset")
                    for k, t in [
                        ("pitched", "approach"),
                        ("meetings", "meet"),
                        ("active", "active"),
                    ]
                },
            }
        )
    return results


def snapshot(db, u):
    manager = u["role"] != "Executive"
    rows = many(
        db,
        """SELECT d.*,c.legal_name AS company,c.country,m.name AS owner FROM tenant.deal d JOIN platform.company c ON c.id=d.company_id JOIN tenant.member m ON m.id=d.owner_id WHERE %s OR d.owner_id=%s ORDER BY d.updated_at DESC""",
        manager,
        u["id"],
    )
    return {
        "rows": rows,
        "partners": partner_summary(db, u),
        "outcomes": many(
            db,
            """SELECT d.channel,d.stage,s.title AS service,d.data->>'loss' AS loss,d.data->>'value' AS value,v.ref,v.kind,v.version,v.shared_at::date AS sent, v.shared_at::date-d.created_at::date AS turnaround, count(e.id) FILTER(WHERE e.kind='Open') AS opens,count(distinct e.detail->>'viewer') FILTER(WHERE e.kind='Open') AS devices,count(e.id) FILTER(WHERE e.kind='Section' AND e.detail->>'section'='Commercials and Payment Terms') AS commercials, count(e.id) FILTER(WHERE e.kind='Question') AS questions, current_date-v.shared_at::date AS age FROM tenant.proposal v JOIN tenant.deal d ON d.id=v.deal_id JOIN tenant.profile_entry s ON s.id=d.service_id LEFT JOIN tenant.sales_event e ON e.deal_id=d.id AND e.detail->>'doc'=v.id::text WHERE v.shared_at IS NOT NULL AND NOT v.revoked GROUP BY d.workspace_id,d.id,v.workspace_id,v.id,s.title ORDER BY v.shared_at DESC""",
        )
        if u["role"] == "Manager"
        else [],
        "services": many(
            db,
            "SELECT id,title FROM tenant.profile_entry WHERE active AND section='Services' ORDER BY title",
        ),
        "members": many(
            db,
            "SELECT id,name,commercial_owner FROM tenant.member WHERE active AND role<>'Admin' ORDER BY name",
        ),
        "companies": many(
            db, "SELECT id,legal_name AS name FROM platform.company ORDER BY legal_name"
        ),
        "pipeline": many(
            db,
            "SELECT status,count(*) AS n FROM tenant.workspace_signal WHERE partner_id IS NULL GROUP BY status",
        ),
        "replies": one(
            db,
            "SELECT count(*) AS n FROM tenant.mail_reply WHERE kind='Reply' AND received_at>=date_trunc('week',now())",
        )["n"],
        "sends": many(
            db,
            "SELECT m.name,count(*) AS n FROM (SELECT actor,sent_at FROM tenant.mail_message UNION ALL SELECT actor,sent_at FROM tenant.dispatch) s JOIN tenant.member m ON m.id=s.actor WHERE sent_at>=current_date GROUP BY m.id,m.name",
        ),
        "sources": many(
            db,
            """SELECT s.name,s.status,count(distinct i.item_id) AS items,count(distinct a.signal_id) AS signals,count(distinct w.signal_id) AS opened,count(distinct w.signal_id) FILTER(WHERE w.status='Replied') AS replies FROM platform.source s LEFT JOIN platform.item_origin i ON i.source_id=s.id LEFT JOIN platform.signal_source a ON a.url=i.url LEFT JOIN tenant.workspace_signal w ON w.signal_id=a.signal_id GROUP BY s.id ORDER BY signals DESC,s.name""",
        ),
        "audit": many(
            db,
            "SELECT a.occurred_at,a.reason,a.action,a.entity,coalesce(m.name,a.actor) AS actor FROM tenant.audit a LEFT JOIN tenant.member m ON m.id::text=a.actor ORDER BY a.id DESC LIMIT 300",
        )
        if manager
        else [],
        "spend": [
            one(
                db,
                f"SELECT '{t}' AS name,count(*) AS calls,sum(cost) AS cost,count(*) FILTER(WHERE cost IS NULL) AS unpriced FROM {t} WHERE created_at>=date_trunc('month',now())",
            )
            for t in [
                "tenant.match_call",
                "tenant.compatibility_call",
                "tenant.project_call",
                "tenant.draft_call",
                "tenant.partner_call",
                "tenant.studio_call",
            ]
            + (["platform.model_call"] if u["platform_admin"] else [])
        ]
        if manager
        else [],
        "credits": many(
            db,
            "SELECT provider,sum(credits) AS credits,unit FROM tenant.provider_call WHERE started_at>=date_trunc('month',now()) GROUP BY provider,unit",
        )
        if manager
        else [],
    }


def detail(db, u, p):
    out = {
        "deal": p,
        "events": many(
            db,
            "SELECT * FROM tenant.sales_event WHERE deal_id=%s ORDER BY at DESC",
            p["id"],
        ),
    }
    if p["channel"].endswith(" reply"):
        out["thread"] = many(
            db,
            """SELECT sent_at AS at,subject,body FROM tenant.mail_message WHERE sequence_id=%s AND state='Sent' UNION ALL SELECT received_at,kind,excerpt FROM tenant.mail_reply WHERE sequence_id=%s ORDER BY at""",
            p["origin"],
            p["origin"],
        )
        out["evidence"] = one(
            db,
            """SELECT d.inputs#>'{evidence,signal}' AS signal,d.inputs->'service' AS service,d.inputs->'project' AS project,k.assessment FROM tenant.mail_sequence s JOIN tenant.email_draft d USING(workspace_id,signal_id,version) LEFT JOIN LATERAL(SELECT assessment FROM tenant.compatibility WHERE signal_id=s.signal_id ORDER BY created_at DESC LIMIT 1) k ON true WHERE s.id=%s""",
            p["origin"],
        )
    return out


def matches(db):
    days = one(db, "SELECT days FROM tenant.project_policy")
    result = []
    for r in many(
        db,
        "SELECT id,headline,summary,kind,event_date FROM platform.master_signal WHERE state<>'Archived' AND event_date>=current_date-%s ORDER BY event_date DESC",
        (days or {}).get("days") or 30,
    ):
        r["services"] = many(
            db,
            """SELECT DISTINCT title FROM tenant.profile_entry e CROSS JOIN jsonb_array_elements(triggers) t WHERE active AND section='Services' AND t->>'kind'='Signal' AND lower(t->>'name')=lower(%s)""",
            r["kind"],
        )
        r["projects"] = [
            s
            for s in projects.closest(db, r["headline"] + " " + r["summary"])[:3]
            if s["score"] > 0
        ]
        if r["services"] or r["projects"]:
            result.append(r)
    return result


def amount(x, zero=False):
    try:
        n = Decimal(str(x))
        check(
            n.is_finite()
            and 0 <= n < 10**14
            and n == n.quantize(Decimal(".01"))
            and (zero or n > 0),
            "Enter a valid amount.",
        )
        return n
    except InvalidOperation:
        conflict("Enter a valid amount.")


def day(v):
    try:
        return date.fromisoformat(str(v))
    except ValueError:
        conflict("Enter a valid date.")


def needed(d, fields):
    missing = [k for k in fields.split() if not str(d.get(k) or "").strip()]
    check(not missing, "Complete " + ", ".join(missing) + ".")


def schedule(v):
    try:
        a = [amount(x) for x in v.split(",")]
        check(sum(a) == 100, "Payment percentages must total 100.")
        return v
    except AttributeError:
        conflict("Enter percentages separated by commas.")


def entry(db, p, d):
    from work import today

    needed(d, "kind ref day amount milestone")
    check(day(d["day"]) <= today(db), "Use the actual transaction date.")
    check(
        one(
            db,
            "INSERT INTO tenant.ledger(deal_id,kind,ref,day,amount,milestone) VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
            p["id"],
            d["kind"],
            d["ref"],
            d["day"],
            amount(d["amount"]),
            d["milestone"],
        ),
        "This entry already exists.",
    )


def sign(db, p, fee, ref, when, note):
    check(
        p["stage"]
        not in ("Nurture", "Signed", "Delivery handover", "Delivered", "Closed lost")
    )
    entry(
        db,
        p,
        {
            "kind": "Booking",
            "ref": ref,
            "day": str(when),
            "amount": fee,
            "milestone": "Signature",
        },
    )
    p["stage"] = "Signed"
    p["data"].update(
        signed=str(when),
        value=str(fee),
        handover=note,
        action="Raise advance invoice",
        due=str(when),
        advance=str(
            round(amount(fee) * Decimal(p["data"]["schedule"].split(",")[0]) / 100, 2)
        ),
    )


def act(db, u, p, op, d):
    import outreach

    a = p["data"]
    uid = u["id"]
    if op == "review":
        check(p["stage"] == "Nurture", "Review only leads in nurture.")
        needed(d, "outcome action due")
        day(d["due"])
        if d["outcome"] == "Unsubscribe" and p["email"]:
            outreach.suppress(db, p["email"], "Sales review")
        if p["stage"] == "Nurture" and d.get("owner"):
            allow(u["role"] != "Executive" or str(uid) == d["owner"])
            p["owner_id"] = require(
                one(
                    db,
                    "SELECT id FROM tenant.member WHERE id=%s AND active AND role<>'Admin'",
                    UUID(d["owner"]),
                )
            )["id"]
        if d.get("owner") and u["role"] == "Manager":
            import targets

            acct = one(
                db,
                "SELECT segment FROM tenant.account WHERE company_id=%s",
                p["company_id"],
            )
            targets.edit(
                db,
                u,
                {
                    "company": str(p["company_id"]),
                    "owner": d["owner"],
                    "segment": (acct or {}).get("segment"),
                },
            )
        a.update({k: d[k] for k in ["outcome", "action", "due"]})
    elif op == "qualify":
        check(p["stage"] == "Nurture")
        import targets

        check(
            not targets.segment(db, p["company_id"]).get("excluded"),
            "This company is in an excluded segment.",
        )
        needed(
            d,
            "contact email role decision service capacity timing action due objective value close channel",
        )
        check(
            d.get("confirmed")
            and (d["capacity"].lower() == "unknown" or d.get("evidence", "").strip()),
            "Confirm the gate and supply capacity evidence or mark it unknown.",
        )
        check(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", d["email"]))
        day(d["due"])
        day(d["close"])
        amount(d["value"])
        p["service_id"] = require(
            one(
                db,
                "SELECT id FROM tenant.profile_entry WHERE id=%s AND active AND section='Services'",
                UUID(d["service"]),
            )
        )["id"]
        owner = commercial(db)
        check(owner, "Designate a commercial owner in Team first.")
        p.update(
            owner_id=owner["id"],
            contact=d["contact"],
            role=d["role"],
            email=d["email"],
            stage="Qualified",
        )
        a.update(
            {
                k: d.get(k)
                for k in "decision capacity evidence timing action due objective value close".split()
            }
        )
        a["schedule"] = schedule(
            d.get("schedule") or config(db, "schedule", "50,15,15,20")
        )
    else:
        allow(u["commercial_owner"])
        check(p["stage"] not in ("Nurture", "Closed lost"))
        if op == "progress":
            needed(d, "stage action due")
            day(d["due"])
            check(
                d["stage"]
                in {
                    "Qualified": ["Discovery and scope"],
                    "Discovery and scope": ["Methodology"],
                    "Proposal sent": ["Negotiation"],
                    "Signed": ["Delivery handover"],
                    "Delivery handover": ["Delivered"],
                }.get(p["stage"], [])
                + [p["stage"]],
                "Check the next stage.",
            )
            p["stage"] = d["stage"]
            a.update(action=d["action"], due=d["due"])
            if p["stage"] == "Delivered":
                a["action"] = "Add completed study to Project Database"
        elif op == "lost":
            check(
                not a.get("signed")
                and d.get("reason")
                in [
                    "Price",
                    "Timing",
                    "Chose another firm",
                    "Project cancelled",
                    "No response",
                ]
            )
            db.execute(
                "UPDATE tenant.proposal SET revoked=true WHERE deal_id=%s", (p["id"],)
            )
            p["stage"] = "Closed lost"
            a["loss"] = d
        elif op == "ledger":
            check(a.get("signed"), "Record acceptance first.")
            for item in (
                list(csv.DictReader(io.StringIO(d["csv"]))) if d.get("csv") else [d]
            ):
                check(item["kind"] in ["Invoice", "Payment"])
                total = one(
                    db,
                    "SELECT coalesce(sum(amount),0) AS total FROM tenant.ledger WHERE deal_id=%s AND kind=%s",
                    p["id"],
                    item["kind"],
                )["total"]
                check(
                    total + amount(item["amount"]) <= amount(a["value"]),
                    "Entries exceed the signed fee. Enter pre-tax amounts.",
                )
                entry(db, p, item)
                if item["kind"] == "Invoice":
                    a.pop("advance", None)
        elif op == "signed":
            needed(d, "scope deliverables dates ref day amount evidence")
            check(d["evidence"].strip(), "Record signed evidence.")
            sign(
                db,
                p,
                d["amount"],
                d["ref"],
                d["day"],
                {
                    "scope": d["scope"],
                    "deliverables": d["deliverables"],
                    "dates": d["dates"],
                    "contact": p["email"],
                },
            )
        else:
            conflict("Unknown action.")
    save(db, p)
    log(db, p, uid, op, d)


def install(app, database, ready, cache):
    import outreach
    import studio
    import targets

    @app.get("/api/sales")
    def index(db=Depends(database), u=Depends(ready)):
        data = snapshot(db, u)
        data.update(
            targets.summary(db, u),
            daily=outreach.policy(db)["daily"],
            schedule=config(db, "schedule", "50,15,15,20"),
            ledger=many(db, "SELECT * FROM tenant.ledger ORDER BY day DESC")
            if u["role"] == "Manager"
            else [],
        )
        return data

    @app.get("/api/sales/matches")
    def recent(db=Depends(database), u=Depends(ready)):
        return matches(db)

    @app.get("/api/sales/{uid}")
    def view(uid: UUID, db=Depends(database), u=Depends(ready)):
        p = record(db, u, uid)
        return detail(db, u, p)

    @app.post("/api/sales")
    def change(d: dict, db=Depends(database), u=Depends(ready)):
        try:
            op = d.pop("op")
            audit(db, u["id"], "Sales · " + op[:40])
            if op == "new":
                needed(d, "company channel contact email")
                cid = UUID(d["company"])
                require(one(db, "SELECT id FROM platform.company WHERE id=%s", cid))
                check(
                    d["channel"]
                    in (
                        "Inbound",
                        "Referral",
                        "Manual",
                        "Partner",
                        "Session",
                        "Reactivation",
                        "Signal",
                    )
                )
                owner = targets.claim(
                    db,
                    cid,
                    require(commercial(db))["id"] if u["role"] == "Admin" else u["id"],
                )
                p = create(
                    db,
                    cid,
                    owner,
                    d["channel"],
                    None,
                    d["email"],
                    d["contact"],
                    d.get("role"),
                    data={"source": d.get("source")},
                )
                log(db, p, u["id"], "New lead", d)
                return {
                    "id": p["id"]
                    if owner == u["id"] or u["role"] != "Executive"
                    else None
                }
            if op == "targets":
                return targets.edit(db, u, d)
            if op == "schedule":
                allow(u["commercial_owner"])
                store(db, "schedule", schedule(d["schedule"]))
                return {}
            p = record(db, u, UUID(d.pop("id")))
            check(p["version"] == d.pop("version"), "Reopen the updated handoff.")
            act(db, u, p, op, d)
            return {
                "id": p["id"]
                if u["role"] != "Executive" or u["id"] == p["owner_id"]
                else None
            }
        except (ValueError, TypeError, KeyError, AttributeError):
            conflict("Check the fields and identifiers.")

    studio.install(app, database, ready, cache)


def transfer(db):
    owner = commercial(db)
    if owner:
        db.execute(
            "UPDATE tenant.deal SET owner_id=%s,version=version+1 WHERE stage NOT IN ('Nurture','Closed lost','Delivered') AND owner_id<>%s",
            (owner["id"], owner["id"]),
        )
