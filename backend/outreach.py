"""Stage 10 mailbox configuration, approvals and workspace sequence controls."""

import json
import re
import secrets
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import available_timezones

import discovery
import drafts
import mail_transport as transport
from contact_providers import vault
from db import audit
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from master import Data, conflict, one, require
from psycopg.types.json import Jsonb
from pydantic import EmailStr, Field, SecretStr, model_validator
from security import token_hash

ACTIVE = ("Queued", "Active", "Waiting", "Review")
FOOTER = "To opt out of future emails, reply with “unsubscribe”."


def now():
    return datetime.now(timezone.utc)


class Policy(Data):
    daily: int = Field(50, ge=1, le=500)
    gap: int = Field(3, ge=1, le=1440)
    start: int = Field(9, ge=0, le=23)
    end: int = Field(17, ge=1, le=24)
    footer: str = Field(FOOTER, max_length=250)
    days: list[int] = Field(default=drafts.DAYS, min_length=8, max_length=8)
    enabled: bool = False
    version: int = 0

    @model_validator(mode="after")
    def validate_limits(self):
        if (
            self.start >= self.end
            or not 0 < min(self.days) <= max(self.days) <= 365
            or sorted(set(self.days)) != self.days
        ):
            raise ValueError
        if (
            not re.search(r"unsubscribe|opt[ -]?out", self.footer, re.I)
            or "\n" in self.footer
        ):
            raise ValueError
        return self


class Connect(Data):
    provider: Literal["Gmail", "Microsoft", "SMTP"]
    selector: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,63}$")
    signature: str | None = Field(None, max_length=500)
    reply_to: EmailStr | None = None
    smtp: str | None = None
    imap: str | None = None
    port: Literal[465, 587] = 587
    password: SecretStr | None = None


class Queue(Data):
    signal_id: UUID
    version: int
    mailbox_version: int
    policy_version: int
    zone: str


class Block(Data):
    target: str = Field(max_length=254)
    reason: str = Field(max_length=300)


def policy(db):
    p = one(db, "SELECT options,version FROM tenant.mail_policy")
    return {**p["options"], "version": p["version"]} if p else Policy().model_dump()


def mailbox(db, uid, lock=False):
    return one(
        db,
        """SELECT member_id,address,provider,version,signature,selector,reply_to,records,checked_at,paused,
      connected_at,synced_at,problem,cursor_uid,validity FROM tenant.mailbox WHERE member_id=%s AND cipher IS NOT NULL"""
        + (" FOR UPDATE" if lock else ""),
        uid,
    )


def credentials(db, uid):
    row = require(
        one(
            db,
            "SELECT pgp_sym_decrypt(cipher,%s) AS data FROM tenant.mailbox WHERE member_id=%s",
            vault(),
            uid,
        )
    )
    return json.loads(row["data"])


def cipher(db, cfg):
    return one(
        db,
        "SELECT pgp_sym_encrypt(%s,%s,'cipher-algo=aes256') AS value",
        json.dumps(cfg),
        vault(),
    )["value"]


def connect(db, u, d, cfg, token):
    address = u["email"].lower()
    if (d.reply_to or address).lower() != address:
        conflict("Reply-to must be the connected inbox so replies stop follow-ups.")
    vault()
    validity, cursor = transport.verify(address, cfg, token)
    records = transport.records(address, d.selector)
    audit(db, u["id"], "Connect personal mailbox")
    db.execute(
        """INSERT INTO tenant.mailbox AS m(member_id,address,provider,cipher,selector,signature,reply_to,records,validity,cursor_uid)
    VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    ON CONFLICT(workspace_id,member_id) DO UPDATE SET address=excluded.address,provider=excluded.provider,cipher=excluded.cipher,
    selector=excluded.selector,signature=excluded.signature,reply_to=excluded.reply_to,checked_at=clock_timestamp(),
    records=excluded.records,problem=NULL,connected_at=clock_timestamp(),version=m.version+1,paused=false,
    cursor_uid=CASE WHEN m.validity=excluded.validity AND m.address=excluded.address THEN m.cursor_uid ELSE excluded.cursor_uid END,
    validity=excluded.validity""",
        (
            u["id"],
            address,
            d.provider,
            cipher(db, cfg),
            d.selector,
            d.signature or "",
            address,
            Jsonb(records),
            validity,
            cursor,
        ),
    )
    import health

    health.history(db, u["id"], "Mailbox connected")
    return {"message": "Mailbox connected. Check the domain records before scheduling."}


def stop(db, sid, reason, state="Stopped"):
    db.execute(
        """UPDATE tenant.mail_sequence SET state=%s,reason=%s,updated_at=clock_timestamp() WHERE id=%s""",
        (state, reason, sid),
    )
    db.execute(
        "UPDATE tenant.mail_step SET state='Cancelled' WHERE sequence_id=%s AND state='Pending'",
        (sid,),
    )


def suppress(db, target, reason, status="Opted out"):
    db.execute(
        "INSERT INTO platform.mail_block(target,reason) VALUES(%s,%s) ON CONFLICT DO NOTHING",
        (target, reason),
    )
    if "@" in target and one(
        db, "SELECT email FROM platform.contact_email WHERE email=%s", target
    ):
        discovery.save_verification(db, target, status, now().date(), "Mailbox")
        db.execute(
            "INSERT INTO platform.suppression(email,reason) VALUES(%s,%s) ON CONFLICT DO NOTHING",
            (target, status),
        )
    for r in db.execute(
        """SELECT id FROM tenant.mail_sequence WHERE state=ANY(%s)
        AND tenant.contact_suppressed(recipient) FOR UPDATE""",
        (list(ACTIVE),),
    ):
        stop(db, r["id"], "Address or domain suppressed", "Suppressed")


def sender(db, sid):
    return one(
        db,
        """SELECT a.actor,a.version,d.inputs,d.content FROM tenant.approval a
      JOIN tenant.email_draft d USING(workspace_id,signal_id,version)
      WHERE a.signal_id=%s AND a.day_offset IN (-1,0) ORDER BY a.version DESC LIMIT 1""",
        sid,
    )


def ready(db, u):
    rows = db.execute(
        """WITH initial AS (SELECT DISTINCT ON(signal_id) signal_id,version,actor,approved_at FROM tenant.approval
        WHERE day_offset IN (-1,0) ORDER BY signal_id,version DESC)
      SELECT d.signal_id AS id,d.version,d.content->>'subject' AS subject,d.inputs->>'body' AS body,jsonb_array_length(d.content->'steps') AS count,jsonb_array_length(d.content->'steps')=0 AS single,
      d.inputs#>>'{evidence,contact,email}' AS recipient,d.inputs#>>'{evidence,signal,company}' AS company,
      d.inputs#>>'{evidence,signal,headline}' AS headline,a.approved_at
      FROM initial a JOIN tenant.email_draft d ON d.signal_id=a.signal_id AND d.version=a.version
      JOIN LATERAL(SELECT state FROM tenant.email_draft e WHERE e.signal_id=a.signal_id ORDER BY version DESC LIMIT 1) last ON true
      WHERE a.actor=%s AND last.state IN ('Approved','In review')
        AND NOT EXISTS(SELECT FROM tenant.mail_sequence s WHERE s.signal_id=a.signal_id AND s.version=a.version)
      ORDER BY a.approved_at DESC""",
        (u["id"],),
    ).fetchall()
    return rows


def queue(db, u, d):
    if d.zone not in available_timezones():
        conflict("Choose a recipient time zone.")
    p = policy(db)
    box = mailbox(db, u["id"], True)
    if (
        not box
        or box["paused"]
        or not box["records"]
        or not all(box["records"].values())
    ):
        conflict("Connect a healthy, unpaused mailbox first.")
    if not p["enabled"]:
        conflict("An Admin must enable delivery first.")
    if box["version"] != d.mailbox_version or p["version"] != d.policy_version:
        conflict("Delivery settings changed. Reopen the preview.")
    x, e, last = drafts.current(db, u, d.signal_id)
    a = sender(db, d.signal_id)
    if not a or a["actor"] != u["id"]:
        raise HTTPException(403)
    if (
        a["version"] != d.version
        or x["stale"]
        or not x["content"]
        or not ({0, -1} & set(x["approved"]))
    ):
        conflict("A current approval with unchanged evidence is required.")
    recipient = e["contact"]["email"]
    if box["address"] != u["email"] or box["address"] == recipient:
        conflict("Check sender and recipient.")
    company = one(
        db,
        "SELECT coalesce(m.company_id,p.company_id,r.company_id) AS company_id FROM tenant.workspace_signal w LEFT JOIN platform.master_signal m ON m.id=w.original_signal LEFT JOIN tenant.partner p ON p.id=w.partner_id LEFT JOIN tenant.relationship r ON r.id=w.relationship_id WHERE w.signal_id=%s",
        d.signal_id,
    )["company_id"]
    import targets

    if not targets.can_send(db, company, u["id"]):
        conflict("Check the company owner and segment before outreach.")
    audit(db, u["id"], "Schedule approved email and follow-ups")
    seq = one(
        db,
        """INSERT INTO tenant.mail_sequence(signal_id,version,sender,recipient,company_id,zone,subject,signature,reply_to,footer)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
        d.signal_id,
        d.version,
        u["id"],
        recipient,
        company,
        d.zone,
        a["content"]["subject"],
        box["signature"],
        box["reply_to"],
        p["footer"],
    )
    if not seq:
        conflict(
            "This version is already scheduled or the recipient has an open sequence."
        )
    for day, offset in zip([0, *drafts.DAYS], [0, *p["days"]], strict=True):
        if day and not any(a["day"] == day for a in x["content"]["steps"]):
            break
        db.execute(
            """INSERT INTO tenant.mail_step(sequence_id,day_offset,scheduled_day,due_at)
          VALUES(%s,%s,%s,CASE WHEN %s THEN clock_timestamp() END)""",
            (seq["id"], day, offset, day == 0),
        )
        if day:
            import channels

            channels.schedule(
                db,
                u,
                seq["id"],
                day,
                next(t for t in x["content"]["steps"] if t["day"] == day),
            )
    return {"message": "Queued for the next eligible delivery window."}


def view(db, u):
    box = mailbox(db, u["id"])
    p = policy(db)
    seq = db.execute(
        """SELECT s.*,m.name AS owner,
      (SELECT jsonb_agg(jsonb_build_object('day',t.scheduled_day,'state',t.state,'due',t.due_at,'sent',g.sent_at,'mid',g.message_id)
       ORDER BY t.day_offset) FROM tenant.mail_step t LEFT JOIN tenant.mail_message g USING(workspace_id,sequence_id,day_offset) WHERE t.sequence_id=s.id) AS steps,
      (SELECT jsonb_agg(jsonb_build_object('at',r.received_at,'kind',r.kind,'excerpt',r.excerpt) ORDER BY r.received_at DESC)
        FROM tenant.mail_reply r WHERE r.sequence_id=s.id) AS replies
      FROM tenant.mail_sequence s JOIN tenant.member m ON m.id=s.sender WHERE s.sender=%s OR %s
      ORDER BY s.updated_at DESC""",
        (u["id"], u["role"] == "Manager"),
    ).fetchall()
    if box:
        box["used"] = one(
            db,
            """SELECT count(*) AS n FROM tenant.mail_message WHERE actor=%s AND reserved_at>=date_trunc('day',now(),(SELECT timezone FROM tenant.setting))""",
            u["id"],
        )["n"]
    blocks = []
    if u["platform_admin"]:
        blocks = db.execute("""SELECT target,reason,recorded_at FROM platform.mail_block UNION ALL
        SELECT e.email,e.status,e.verified::timestamptz FROM platform.contact_email e WHERE status IN ('Bounced','Opted out')
        AND NOT EXISTS(SELECT FROM platform.mail_block b WHERE b.target=e.email) ORDER BY recorded_at DESC""").fetchall()
    return {
        "mailbox": box,
        "policy": p,
        "sequences": seq,
        "blocks": blocks,
        "ready": ready(db, u),
        "providers": {k: bool(transport.oauth_config(k)) for k in transport.OAUTH},
        "zones": sorted(available_timezones()),
    }


def install(app, database, ready_user, admin, cache):
    @app.get("/api/mail")
    def overview(db=Depends(database), u=Depends(ready_user)):
        return view(db, u)

    @app.post("/api/mail/policy")
    def configure(d: Policy, db=Depends(database), u=Depends(admin)):
        audit(db, u["id"], "Update delivery defaults")
        db.execute("SELECT pg_advisory_xact_lock(10001)")
        if policy(db)["version"] != d.version:
            conflict("Settings changed. Refresh first.")
        db.execute(
            """INSERT INTO tenant.mail_policy(options) VALUES(%s) ON CONFLICT(workspace_id) DO UPDATE SET
            options=excluded.options,version=tenant.mail_policy.version+1""",
            (Jsonb(d.model_dump(exclude={"version"})),),
        )
        return {"message": "Delivery settings saved"}

    @app.post("/api/mail/connect")
    def start(
        d: Connect, request: Request, db=Depends(database), u=Depends(ready_user)
    ):
        if u["role"] == "Admin":
            raise HTTPException(403)
        vault()
        if not cache.set("mail:connect:" + str(u["id"]), 1, nx=True, ex=5):
            conflict("Wait a few seconds before reconnecting.")
        if d.provider == "SMTP":
            if not d.password or not all(
                re.fullmatch(
                    r"(?=.{4,253}$)(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}", h or ""
                )
                for h in (d.smtp, d.imap)
            ):
                conflict("Enter public server names and the app password.")
            try:
                return connect(
                    db,
                    u,
                    d,
                    {
                        "smtp": d.smtp,
                        "imap": d.imap,
                        "port": d.port,
                        "password": d.password.get_secret_value(),
                    },
                    None,
                )
            except HTTPException:
                raise
            except Exception:
                conflict(
                    "Secure mailbox verification failed. Check the account, TLS and app password."
                )
        if not transport.oauth_config(d.provider):
            conflict("Configure the OAuth application on the server first.")
        state = secrets.token_urlsafe(36)
        verifier = secrets.token_urlsafe(48)
        cache.set(
            "mail:oauth:" + state,
            json.dumps(
                {
                    "session": token_hash(request.cookies["siq_session"]),
                    "data": d.model_dump(mode="json", exclude={"password"}),
                    "verifier": verifier,
                }
            ),
            ex=600,
        )
        return {"url": transport.authorization(d.provider, u["email"], state, verifier)}

    @app.get("/api/mail/callback")
    def callback(
        request: Request,
        state: str = "",
        code: str = "",
        db=Depends(database),
        u=Depends(ready_user),
    ):
        result = "failed"
        if re.fullmatch(r"[a-zA-Z0-9_-]{48}", state) and code and u["role"] != "Admin":
            raw = cache.getdel("mail:oauth:" + state)
            if raw:
                data = json.loads(raw)
                if secrets.compare_digest(
                    data["session"], token_hash(request.cookies["siq_session"])
                ):
                    try:
                        with db.transaction():
                            d = Connect(**data["data"])
                            cfg, token = transport.authorize(
                                d.provider, code, data["verifier"]
                            )
                            connect(db, u, d, cfg, token)
                            result = "connected"
                    except Exception:
                        pass
        return RedirectResponse("/?mail=" + result, status_code=303)

    @app.post("/api/mail/account/{op}")
    def control(
        op: Literal["disconnect", "pause", "resume", "check"],
        db=Depends(database),
        u=Depends(ready_user),
    ):
        import health

        audit(db, u["id"], "Mailbox " + op)
        b = require(mailbox(db, u["id"], True))
        if op == "resume" and health.pause(db, b, now()):
            conflict("The rolling bounce rate is above the configured threshold.")
        if op == "check":
            if not cache.set("mail:dns:" + str(u["id"]), 1, nx=True, ex=10):
                conflict("Wait before checking again.")
            db.execute(
                "UPDATE tenant.mailbox SET records=%s,checked_at=clock_timestamp() WHERE member_id=%s",
                (Jsonb(transport.records(b["address"], b["selector"])), u["id"]),
            )
        else:
            db.execute(
                """UPDATE tenant.mailbox SET paused=%s,cipher=CASE WHEN %s THEN NULL ELSE cipher END,
            version=version+1 WHERE member_id=%s""",
                (op != "resume", op == "disconnect", u["id"]),
            )
            if op == "disconnect":
                for r in db.execute(
                    "SELECT id FROM tenant.mail_sequence WHERE sender=%s AND state=ANY(%s) FOR UPDATE",
                    (u["id"], list(ACTIVE)),
                ):
                    stop(db, r["id"], "Disconnected by sender")
        health.history(db, u["id"], "Mailbox " + op)
        return {"message": "Mailbox updated"}

    @app.post("/api/mail/queue")
    def schedule(d: Queue, db=Depends(database), u=Depends(ready_user)):
        if u["role"] not in ("Manager", "Executive"):
            raise HTTPException(403)
        return queue(db, u, d)

    @app.post("/api/mail/stop/{sid}")
    def halt(sid: UUID, db=Depends(database), u=Depends(ready_user)):
        audit(db, u["id"], "Stop outreach")
        row = require(
            one(
                db,
                "SELECT sender,state FROM tenant.mail_sequence WHERE id=%s FOR UPDATE",
                sid,
            )
        )
        if row["sender"] != u["id"] and u["role"] != "Manager":
            raise HTTPException(403)
        if row["state"] not in ACTIVE:
            conflict("Sequence has already ended.")
        stop(db, sid, "Stopped by " + u["name"])
        return {"message": "Sequence stopped"}

    @app.post("/api/mail/block")
    def block(d: Block, db=Depends(database), u=Depends(admin)):
        if not u["platform_admin"]:
            raise HTTPException(403)
        target = d.target.lower()
        if not re.fullmatch(r"(?:[^@\s]+@)?(?:[a-z0-9-]+\.)+[a-z]{2,63}", target):
            conflict("Enter a work email or domain.")
        audit(db, u["id"], "Platform suppression")
        suppress(db, target, d.reason)
        return {"message": "Suppressed across all workspaces"}
