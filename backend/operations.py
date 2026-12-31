"""Workspace operations and daily briefing."""

import bridge
import channels
import community
import engine
import learning
import outreach
import priorities
import targets
from db import audit
from fastapi import Depends, HTTPException
from psycopg import DataError, IntegrityError
from sales import allow, check, config, many, one
from urllib3.exceptions import HTTPError
from work import edit, items, save, today


def digest(db, u):
    uid = u["id"]
    team = u["role"] == "Manager"
    data = {
        "approvals": one(
            db,
            "SELECT count(*) AS n FROM tenant.email_draft d WHERE NOT EXISTS (SELECT FROM tenant.email_draft n WHERE n.signal_id=d.signal_id AND n.version>d.version) AND state='In review' AND (%s OR actor=%s)",
            team,
            uid,
        )["n"],
        "due": many(
            db,
            "SELECT recipient,due_at,r.channel FROM tenant.mail_step t JOIN tenant.mail_sequence s ON t.sequence_id=s.id LEFT JOIN tenant.route r ON r.sequence_id=t.sequence_id AND r.day_offset=t.day_offset WHERE s.sender=%s AND s.state IN ('Active','Queued','Waiting') AND t.state='Pending' AND due_at<now()+interval '24 hours'",
            uid,
        ),
        "replies": many(
            db,
            "SELECT from_address,kind,received_at FROM tenant.mail_reply r JOIN tenant.mail_sequence s ON s.id=r.sequence_id WHERE s.sender=%s AND received_at>now()-interval '1 day'",
            uid,
        ),
        "overdue": many(
            db,
            "SELECT id,contact,data->>'action' AS action,data->>'due' AS due FROM tenant.deal WHERE owner_id=%s AND data->>'due'<%s",
            uid,
            str(today(db)),
        ),
        "alerts": many(
            db,
            "SELECT title,state,updated_at FROM tenant.work_item WHERE kind IN ('Internal','Task','Call') AND (state='Open' OR updated_at>now()-interval '1 day') AND owner_id=%s UNION ALL SELECT address,'Paused',checked_at FROM tenant.mailbox WHERE member_id=%s AND paused",
            uid,
            uid,
        ),
    }
    if team:
        data.update(
            funnel=many(
                db, "SELECT stage,count(*) AS n FROM tenant.deal GROUP BY stage"
            ),
            failing=many(db, "SELECT name FROM platform.source WHERE status='Failing'"),
            suggestions=len(learning.report(db, u)["suggestions"]),
        )
    return data


def tick(db, u):
    uid = u["id"]
    if u["role"] == "Admin":
        bridge.publish(db, u)
        return
    cfg = bridge.read(db, uid, "Digest")
    if (
        not cfg.get("email")
        or one(
            db,
            "SELECT extract(hour FROM now() AT TIME ZONE timezone) AS hour FROM tenant.setting",
        )["hour"]
        != cfg["hour"]
    ):
        return
    p = outreach.policy(db)
    box = outreach.mailbox(db, uid, True)
    if (
        not p["enabled"]
        or not box
        or box["paused"]
        or box["problem"]
        or one(db, "SELECT tenant.contact_suppressed(%s) AS blocked", u["email"])[
            "blocked"
        ]
    ):
        return
    from datetime import timedelta

    import delivery
    import health

    now = outreach.now()
    zone = one(db, "SELECT timezone FROM tenant.setting")["timezone"]
    if (
        box["address"] != u["email"]
        or not all(box["records"].get(k) for k in ("SPF", "DKIM", "DMARC"))
        or now - box["checked_at"] > timedelta(days=1)
        or health.pause(db, box, now)
        or delivery.allowed(
            db, u, {"zone": zone, "recipient": u["email"], "company_id": None}, p, now
        )
    ):
        return
    code = str(uid) + "/" + str(today(db))
    r = save(db, "Digest", uid, "Daily digest", {"recipient": u["email"]}, code=code)
    if not r:
        return
    info = digest(db, u)
    text = "\n".join(
        k.title() + " · " + str(len(v) if isinstance(v, list) else v)
        for k, v in info.items()
    )
    text += (
        "\n\n"
        + "\n".join(v["title"] for v in priorities.queue(db, u)["top"][:5])
        + "\n\nSee Operations → Today for details. Disable email in Connections.\n"
        + p["footer"]
    )
    transport = bridge.mail
    msg = transport.mail(
        box["address"],
        box["reply_to"],
        u["email"],
        "<" + str(r["id"]) + "@" + box["address"].split("@")[1] + ">",
        "SignalIQ daily digest",
        text,
        [],
    )
    creds = outreach.credentials(db, uid)
    try:
        token = transport.access(box["provider"], creds)
        db.execute(
            "UPDATE tenant.mailbox SET cipher=%s WHERE member_id=%s",
            (outreach.cipher(db, creds), uid),
        )
        status = transport.submit(box["address"], creds, token, msg)
    except Exception:
        status = "Check mailbox"
    edit(db, r, status)


def view(db, u, tab):
    uid = u["id"]
    team = u["role"] != "Executive"

    def listing(k, shared=False):
        return items(db, u, k, shared)

    if tab == "connections":
        return bridge.view(db, u)
    if tab == "learning":
        return dict(
            **learning.report(db, u),
            deals=many(
                db,
                "SELECT id,contact,channel,stage FROM tenant.deal WHERE %s OR owner_id=%s",
                team,
                uid,
            ),
        )
    if tab == "assets":
        return {
            "assets": [
                a for a in listing("Asset", True) if team or a["state"] == "Shareable"
            ],
            "threshold": config(db, "asset_threshold", 60),
            "types": learning.TYPES,
        }
    base = {
        "companies": many(
            db,
            targets.BASE
            + " WHERE %s OR a.owner_id IS NULL OR a.owner_id=%s ORDER BY c.legal_name",
            team,
            uid,
        ),
        "services": many(
            db,
            "SELECT id,title FROM tenant.profile_entry WHERE section='Services' AND active",
        ),
    }
    if tab == "today":
        return dict(
            **base,
            **priorities.queue(db, u),
            digest=digest(db, u),
            internal=listing("Internal"),
            tasks=listing("Task"),
        )
    if tab == "enquiries":
        return dict(**base, **community.view(db, u))
    if tab == "sessions":
        sessions = listing("Session")
        for s in sessions:
            s["attendees"] = many(
                db,
                "SELECT t.full_name,a.relationship_id FROM tenant.attendance a JOIN platform.contact t ON t.id=a.contact_id WHERE session_id=%s",
                s["id"],
            )
        return dict(
            **base,
            sessions=sessions,
            target=config(db, "sessions", 2),
            associations=listing("Association"),
            topics=listing("Topic", True),
            types=community.TYPES,
            seeds=community.TOPICS,
            members=many(
                db, "SELECT id,name FROM tenant.member WHERE active AND role<>'Admin'"
            ),
        )
    base["contacts"] = (
        many(
            db,
            "SELECT t.id,t.full_name AS name,c.legal_name AS company FROM platform.contact t JOIN platform.company c ON c.id=t.company_id ORDER BY t.full_name",
        )
        if team
        else []
    )
    if tab == "watch":
        return dict(
            **base,
            watch=listing("Watch"),
            chains=listing("Chain", True),
            types=[r["name"] for r in engine.active(db)],
            intervals=config(db, "refresh_months", {}),
        )
    check(tab == "sequences")
    steps = many(
        db,
        """SELECT s.id AS sequence,s.recipient,s.state,t.day_offset AS "offset",t.scheduled_day,t.due_at,r.channel,r.instruction,r.reviewer FROM tenant.mail_sequence s JOIN tenant.mail_step t ON t.sequence_id=s.id JOIN tenant.route r ON r.sequence_id=s.id AND r.day_offset=t.day_offset WHERE s.sender=%s AND s.state IN ('Queued','Active','Waiting') AND t.state='Pending' ORDER BY s.id,t.day_offset""",
        uid,
    )
    for s in steps:
        s["asset"] = learning.best(db, channels.context(db, s["sequence"]))
    return dict(
        **base,
        steps=steps,
        countries=config(db, "call_rules", {}),
        phones=listing("Phone") if team else [],
        templates=listing("Template", True),
        experiments=listing("Experiment", True),
        calls=listing("Call"),
        tasks=listing("Task"),
        results=channels.RESULTS,
        outcomes=channels.OUTCOMES,
    )


def install(app, database, ready, cache):
    bridge.install(app, database, ready, cache)

    @app.get("/api/ops/{tab}")
    def data(tab: str, db=Depends(database), u=Depends(ready)):
        allow(u["role"] != "Admin" or tab in ["sequences", "watch", "connections"])
        return view(db, u, tab)

    @app.get("/api/ops/account/{cid}")
    def account(cid: str, db=Depends(database), u=Depends(ready)):
        allow(u["role"] != "Admin")
        return priorities.account(db, u, cid)

    @app.post("/api/ops")
    def mutate(d: dict, db=Depends(database), u=Depends(ready)):
        op = d.get("op")
        check(isinstance(op, str) and op.isalpha() and len(op) < 24)
        allow(
            u["role"] != "Admin"
            or op
            in "country phone source crm testCRM token revoke hook calendar slots disconnect digest".split()
        )
        audit(db, u["id"], "Operations · " + op)
        try:
            if (
                op
                in "country phone template apply reviewStep previewStep task result".split()
            ):
                res = channels.action(db, u, d)
            elif (
                op
                in "watch dismiss refresh move toggle source referral chain weights interval".split()
            ):
                res = priorities.action(db, u, d)
            elif (
                op
                in "asset assetCSV threshold minimum experiment attach meeting assign decide winner".split()
            ):
                res = learning.action(db, u, d)
            elif (
                op
                in "association topic sessionGoal session attendees approach content contentCSV enquiry".split()
            ):
                res = community.action(db, u, d)
            else:
                res = bridge.action(db, u, d, cache)
            return res or {"message": "Saved"}
        except (
            KeyError,
            TypeError,
            ValueError,
            DataError,
            IntegrityError,
            OverflowError,
            AttributeError,
        ) as e:
            raise HTTPException(422, "Check fields, dates and linked records.") from e
        except (HTTPError, bridge.mail.MailError):
            raise HTTPException(
                409, "Provider unavailable. Reconnect and retry."
            ) from None
