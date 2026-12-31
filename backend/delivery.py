"""One mailbox at a time. Durable claims precede SMTP, including across worker restarts."""

import re
from datetime import timedelta
from email.utils import make_msgid
from zoneinfo import ZoneInfo

import drafts
import health
import mail_transport as transport
import outreach as mail
from db import audit, connection, scope
from fastapi import HTTPException
from master import one
from psycopg.types.json import Jsonb


def window(at, zone, p):
    local = at.astimezone(ZoneInfo(zone))
    return p["start"] <= local.hour < p["end"]


def allowed(db, u, s, p, at):
    if not window(at, s["zone"], p):
        return "Outside recipient working hours"
    limits = one(
        db,
        """SELECT count(*) FILTER(WHERE reserved_at>=date_trunc('day',%s::timestamptz,(SELECT timezone FROM tenant.setting))) AS used,
       max(coalesce(sent_at,reserved_at)) AS latest FROM (SELECT sent_at,reserved_at,actor FROM tenant.mail_message UNION ALL SELECT sent_at,reserved_at,actor FROM tenant.dispatch UNION ALL SELECT updated_at,at,owner_id FROM tenant.work_item WHERE kind='Digest') q WHERE actor=%s""",
        at,
        u["id"],
    )
    if limits["used"] >= p["daily"]:
        return "Daily limit reached"
    if limits["latest"] and at < limits["latest"] + timedelta(minutes=p["gap"]):
        return "Minimum send gap"
    return health.throttle(db, u, s, p, at, limits["used"])


def delivery_copy(db, u, s, step):
    try:
        x, e, _ = drafts.current(db, u, s["signal_id"])
    except HTTPException:
        return None
    initial = mail.sender(db, s["signal_id"])
    if (
        not x["content"]
        or x["stale"]
        or not initial
        or initial["actor"] != u["id"]
        or initial["version"] != s["version"]
        or e["contact"]["email"] != s["recipient"]
    ):
        return None
    day = step["day_offset"]
    approved = -1 if -1 in x["approved"] else day
    if approved not in x["approved"]:
        return None
    a = one(
        db,
        """SELECT a.version,d.content,d.inputs,d.checks FROM tenant.approval a JOIN tenant.email_draft d
      USING(workspace_id,signal_id,version) WHERE a.actor=%s AND a.signal_id=%s AND a.day_offset=%s
      AND a.version>=%s ORDER BY a.version DESC LIMIT 1""",
        u["id"],
        s["signal_id"],
        approved,
        s["version"],
    )
    if not a or not a["checks"] or not all(v["ok"] for v in a["checks"]):
        return None
    if day == 0:
        body = a["inputs"]["body"]
        subject = a["content"]["subject"]
    else:
        choice = next(v for v in a["content"]["steps"] if v["day"] == day)
        import channels
        import learning

        body = choice["body"]
        assigned = learning.variant(db, s["id"], day)
        if assigned:
            body = assigned["data"]["body"]
        route = channels.route(db, s["id"], day)
        if route and route["asset_id"]:
            asset = learning.best(db, channels.context(db, s["id"]))
            if (
                not asset
                or asset["id"] != str(route["asset_id"])
                or asset["revision"] != route["asset_revision"]
            ):
                return None
            body += "\n\n" + asset["offer"]
        if e["signal"]["kind"] == "Reactivation":
            body = (
                f"Following up on “{e['signal']['headline']}” ({e['signal']['event_date']}). "
                + body
            )
        subject = "Re: " + s["subject"]
    body = "\n\n".join(filter(None, (body, s["signature"], s["footer"])))
    if (
        health.spam(subject + " " + body)
        or len(body.split()) >= (80 if day else 150)
        or re.search(r"\{\{|\}\}|\[\[|[\r\n]", subject)
        or re.search(r"\{\{|\}\}|\[\[", body)
        or len(re.findall(r"https?://", body)) > 2
    ):
        return None
    return a["version"], subject, body


def record_reply(db, event):
    seq = one(
        db, "SELECT * FROM tenant.mail_sequence WHERE id=%s FOR UPDATE", event["id"]
    )
    if not seq:
        return
    r = one(
        db,
        """INSERT INTO tenant.mail_reply(sequence_id,uid,kind,from_address,excerpt) VALUES(%s,%s,%s,%s,%s)
             ON CONFLICT DO NOTHING RETURNING uid""",
        seq["id"],
        event["uid"],
        event["kind"],
        event["address"],
        event["text"],
    )
    if not r:
        return
    kind = event["kind"]
    if kind in ("Reply", "Opted out"):
        health.decide(
            db,
            seq,
            event,
            "Unsubscribe" if kind == "Opted out" else health.classify(event["text"]),
            health.extract(event["text"]),
            "Inbox",
        )
        return
    if kind == "Bounced":
        mail.suppress(db, seq["recipient"], kind, kind)
    mail.stop(db, seq["id"], "Inbox · " + kind, kind)


def sync(db, b, cfg, token):
    threads = {
        r["message_id"]: r
        for r in db.execute(
            """SELECT m.message_id,s.id,s.recipient FROM tenant.mail_message m
          JOIN tenant.mail_sequence s ON s.id=m.sequence_id WHERE m.actor=%s""",
            (b["member_id"],),
        )
    }
    events, cursor, caught_up = transport.scan(
        b["address"], cfg, token, b["validity"], b["cursor_uid"], threads
    )
    for event in events:
        record_reply(db, event)
    db.execute(
        "UPDATE tenant.mailbox SET cursor_uid=%s,synced_at=clock_timestamp(),problem=CASE WHEN paused AND problem LIKE 'Bounce pause%%' THEN problem ELSE %s END WHERE member_id=%s",
        (cursor, None if caught_up else "Catching up with inbox", b["member_id"]),
    )
    return caught_up


def wait(db, s, reason):
    if s["reason"] != reason or s["state"] != "Waiting":
        db.execute(
            "UPDATE tenant.mail_sequence SET state='Waiting',reason=%s,updated_at=clock_timestamp() WHERE id=%s",
            (reason, s["id"]),
        )


def guard(db, u, b, s, p):
    import targets

    if not targets.can_send(db, s["company_id"], u["id"]):
        return "Company reassigned or excluded"
    if (
        not u["active"]
        or u["must_change"]
        or u["role"] not in ("Manager", "Executive")
        or b["address"] != u["email"]
    ):
        return "Account unavailable"
    if (
        not p["enabled"]
        or b["paused"]
        or not all(b["records"].get(k) for k in ("SPF", "DKIM", "DMARC"))
    ):
        return "Delivery disabled or mailbox checks incomplete"
    if (
        s["footer"] != p["footer"]
        or s["reply_to"] != b["reply_to"]
        or s["signature"] != b["signature"]
    ):
        return "Mail settings changed since review"
    if one(db, "SELECT tenant.contact_suppressed(%s) AS blocked", s["recipient"])[
        "blocked"
    ]:
        mail.stop(db, s["id"], "Address or domain suppressed", "Suppressed")
        return "Suppressed"
    return None


def reserve(db, u, b, p):
    at = mail.now()
    rows = db.execute(
        """SELECT s.*,t.day_offset,t.scheduled_day,t.due_at FROM tenant.mail_sequence s JOIN tenant.mail_step t
        ON t.sequence_id=s.id WHERE s.sender=%s AND s.state IN ('Queued','Active','Waiting') AND t.state='Pending'
        AND t.due_at<=%s AND NOT EXISTS (SELECT FROM tenant.mail_step prev WHERE prev.sequence_id=s.id
          AND prev.day_offset<t.day_offset AND prev.state<>'Sent')
        ORDER BY t.due_at FOR UPDATE OF s,t SKIP LOCKED""",
        (u["id"], at),
    ).fetchall()
    for s in rows:
        reason = guard(db, u, b, s, p) or allowed(db, u, s, p, at)
        if reason:
            if reason != "Suppressed":
                wait(db, s, reason)
            continue
        copy = delivery_copy(db, u, s, s)
        if not copy:
            wait(db, s, "Check approval, evidence, recipient or final length")
            continue
        import channels

        if channels.run(db, u, s, at):
            continue
        version, subject, body = copy
        mid = make_msgid(domain=b["address"].split("@")[1])
        db.execute(
            """INSERT INTO tenant.mail_message(sequence_id,day_offset,message_id,actor,signal_id,version,subject,body,reserved_at)
            VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                s["id"],
                s["day_offset"],
                mid,
                u["id"],
                s["signal_id"],
                version,
                subject,
                body,
                at,
            ),
        )
        db.execute(
            """UPDATE tenant.mail_step SET state='Submitting',attempts=attempts+1 WHERE sequence_id=%s AND day_offset=%s""",
            (s["id"], s["day_offset"]),
        )
        db.execute(
            "UPDATE tenant.mail_sequence SET state='Review',reason='Submission pending. Check Sent before any retry.' WHERE id=%s",
            (s["id"],),
        )
        return mid
    return None


def submit(db, u, b, mid, cfg, token):
    m = one(
        db,
        "SELECT * FROM tenant.mail_message WHERE message_id=%s AND state='Submitting' FOR UPDATE",
        mid,
    )
    if not m:
        return
    s = one(
        db,
        "SELECT * FROM tenant.mail_sequence WHERE id=%s FOR UPDATE",
        m["sequence_id"],
    )
    if s["state"] != "Review":
        return
    p = mail.policy(db)
    blocked = guard(db, u, b, s, p)
    if blocked == "Suppressed":
        return
    if (
        blocked
        or not window(mail.now(), s["zone"], p)
        or delivery_copy(db, u, s, m) != (m["version"], m["subject"], m["body"])
    ):
        mail.stop(db, s["id"], "Delivery conditions changed")
        return
    prior = [
        r["message_id"]
        for r in db.execute(
            """SELECT message_id FROM tenant.mail_message WHERE sequence_id=%s
        AND state='Sent' ORDER BY day_offset""",
            (s["id"],),
        )
    ]
    msg = transport.mail(
        b["address"], s["reply_to"], s["recipient"], mid, m["subject"], m["body"], prior
    )
    outcome = transport.submit(b["address"], cfg, token, msg)
    at = mail.now()
    sent = outcome == "Sent"
    db.execute(
        "UPDATE tenant.mail_message SET state=%s,sent_at=%s WHERE message_id=%s",
        (outcome, at if sent else None, mid),
    )
    db.execute(
        "UPDATE tenant.mail_step SET state=%s WHERE sequence_id=%s AND day_offset=%s",
        (outcome, s["id"], m["day_offset"]),
    )
    if sent:
        single = not one(
            db,
            "SELECT 1 FROM tenant.mail_step WHERE sequence_id=%s AND day_offset>%s",
            s["id"],
            m["day_offset"],
        )
        if m["day_offset"] == 0:
            db.execute(
                """UPDATE tenant.mail_step SET due_at=(((%s::timestamptz AT TIME ZONE %s)+scheduled_day*interval '1 day') AT TIME ZONE %s)
                WHERE sequence_id=%s AND day_offset>0""",
                (at, s["zone"], s["zone"], s["id"]),
            )
        db.execute(
            """UPDATE tenant.mail_sequence SET state=%s,reason=NULL,first_sent=coalesce(first_sent,%s),
             updated_at=%s WHERE id=%s""",
            (
                "Completed"
                if single or m["day_offset"] == drafts.DAYS[-1]
                else "Active",
                at,
                at,
                s["id"],
            ),
        )
        db.execute(
            """INSERT INTO tenant.contact_activity(contact_id,last_contacted) SELECT contact_id,current_date FROM platform.contact_email
           WHERE email=%s ON CONFLICT(workspace_id,contact_id) DO UPDATE SET last_contacted=current_date""",
            (s["recipient"],),
        )
    elif outcome == "Bounced":
        mail.suppress(db, s["recipient"], "Hard bounce", "Bounced")
        mail.stop(db, s["id"], "Permanent address rejection", "Bounced")
        health.pause(db, b, at)
    else:
        db.execute(
            "UPDATE tenant.mail_sequence SET reason=%s WHERE id=%s",
            (outcome + " delivery. Check Sent. Automatic retries blocked.", s["id"]),
        )


def run(workspace, uid):
    # Lock one mailbox through inbox sync. A persistent claim survives worker loss.
    with connection() as db:
        scope(db, workspace)
        audit(db, uid, "Check mailbox before scheduled delivery")
        b = mail.mailbox(db, uid, True)
        if not b:
            return
        u = one(db, "SELECT * FROM tenant.member WHERE id=%s", uid)
        if not u or not u["active"]:
            return
        try:
            cfg = mail.credentials(db, uid)
            token = transport.access(b["provider"], cfg)
            if token:
                db.execute(
                    "UPDATE tenant.mailbox SET cipher=%s WHERE member_id=%s",
                    (mail.cipher(db, cfg), uid),
                )
            if not sync(db, b, cfg, token):
                return
            if (mail.now() - b["checked_at"]) > timedelta(hours=24):
                b["records"] = transport.records(b["address"], b["selector"])
                db.execute(
                    "UPDATE tenant.mailbox SET records=%s,checked_at=clock_timestamp() WHERE member_id=%s",
                    (Jsonb(b["records"]), uid),
                )
                health.history(db, uid, "DNS check")
            if health.pause(db, b, mail.now()):
                return
        except Exception:
            db.execute(
                "UPDATE tenant.mailbox SET problem='Inbox unavailable. Check credentials and reconnect. Sending held.' WHERE member_id=%s",
                (uid,),
            )
            return
        p = mail.policy(db)
        if not p["enabled"] or b["paused"]:
            return
        db.execute("SELECT pg_advisory_xact_lock(10002)")
        mid = reserve(db, u, b, p)
        if not mid:
            import studio

            dispatch = studio.reserve(db, u, b, p)
    if not mid and dispatch:
        with connection() as db:
            scope(db, workspace)
            audit(db, uid, "Submit approved proposal")
            studio.submit(db, uid, dispatch, cfg, token)
    if mid:
        with connection() as db:
            scope(db, workspace)
            audit(db, uid, "Submit approved email")
            b2 = mail.mailbox(db, uid, True)
            if not b2 or b2["version"] != b["version"]:
                return
            u = one(db, "SELECT * FROM tenant.member WHERE id=%s FOR SHARE", uid)
            submit(db, u, b2, mid, cfg, token)
