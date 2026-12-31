"""Non-email follow-ups share the approved mail sequence and its stop rules."""

import re
from datetime import timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import claims
import health
import outreach
from psycopg.types.json import Jsonb
from sales import allow, check, config, day, many, needed, one, require, store
from work import admin, edit, get, https, integer, manager, plain, save, today

CHANNELS = ["Email", "AI call", "Manual task"]
RESULTS = ["Answered", "No answer", "Busy", "Voicemail", "Wrong number", "Failed"]
OUTCOMES = [
    "Interested",
    "Call back",
    "Send information",
    "Not interested",
    "Referral",
    "Do not call",
]


def e164(v):
    check(re.fullmatch(r"\+[1-9]\d{6,14}", v), "Use an international E.164 number.")
    return v


def phone(db, tid):
    return one(
        db,
        """SELECT t.id,t.full_name,t.phone,t.company_id,w.data FROM platform.contact t JOIN tenant.work_item w ON w.kind='Phone' AND w.code=t.id::text WHERE t.id=%s AND t.phone=w.data->>'number'""",
        tid,
    )


def business_gap(a, b):
    return sum(
        (a + timedelta(days=i)).weekday() < 5 for i in range(1, (b - a).days + 1)
    )


def eligible(db, tid, seq=None, at=None):
    t = phone(db, tid)
    if not t:
        return "Missing phone evidence"
    d = t["data"]
    rule = config(db, "call_rules", {}).get(d["country"])
    if not rule or not rule["enabled"]:
        return "Country disabled"
    if d["status"] != "Reachable" or one(
        db, "SELECT 1 FROM platform.do_not_call WHERE phone=%s", t["phone"]
    ):
        return "Number unavailable"
    if one(
        db,
        "SELECT 1 FROM platform.contact_email WHERE contact_id=%s AND (status='Opted out' OR tenant.contact_suppressed(email))",
        tid,
    ):
        return "Opted out"
    if rule["consent"] and not d.get("consent"):
        return "Consent required"
    if (
        d.get("registry") != rule["registry"]
        or not d.get("clearance")
        or day(d["until"])
        < (at.astimezone(ZoneInfo(seq["zone"])).date() if seq and at else today(db))
    ):
        return "Registry clearance required"
    if not seq:
        return None
    if one(
        db,
        "SELECT 1 FROM tenant.workspace_signal w WHERE signal_id=%s AND partner_id IS NOT NULL AND NOT EXISTS(SELECT FROM tenant.mail_sequence m JOIN tenant.workspace_signal x ON x.signal_id=m.signal_id JOIN tenant.mail_reply r ON r.sequence_id=m.id WHERE x.partner_id=w.partner_id AND r.kind='Reply')",
        seq["signal_id"],
    ):
        return "Partner must reply first"
    now = at.astimezone(ZoneInfo(seq["zone"]))
    if not (rule["start"] <= now.hour < rule["end"]) or now.weekday() > 4:
        return "Outside local calling hours"
    attempts = many(
        db,
        "SELECT at FROM tenant.work_item WHERE kind='Call' AND data->>'sequence'=%s ORDER BY at DESC",
        str(seq["id"]),
    )
    if len(attempts) >= rule["attempts"] or (
        attempts
        and business_gap(attempts[0]["at"].astimezone(now.tzinfo).date(), now.date())
        < rule["gap"]
    ):
        return "Attempt limit or spacing"
    return None


def schedule(db, u, seq, offset, choice):
    db.execute(
        """INSERT INTO tenant.route(sequence_id,day_offset,channel,instruction,condition) VALUES(%s,%s,%s,%s,'No reply')""",
        (seq, offset, choice["channel"], choice["body"]),
    )


def route(db, seq, offset):
    return one(
        db,
        "SELECT * FROM tenant.route WHERE sequence_id=%s AND day_offset=%s",
        seq,
        offset,
    )


def context(db, seq):
    return require(
        one(
            db,
            """SELECT d.inputs,d.content,d.actor,s.*,e.contact_id FROM tenant.mail_sequence s JOIN tenant.email_draft d USING(workspace_id,signal_id,version) JOIN platform.contact_email e ON e.email=s.recipient WHERE s.id=%s""",
            seq,
        )
    )


def brief(db, s):
    e = s["inputs"]
    info = e["evidence"]
    sig = info["signal"]
    t = require(phone(db, s["contact_id"]))
    rule = config(db, "call_rules", {}).get(t["data"]["country"], {})
    check(rule.get("enabled"), "Configure an enabled country first.")
    return plain(
        {
            "contact": t["full_name"],
            "number": t["phone"],
            "language": rule["language"],
            "signal": sig,
            "service": {k: e["service"][k] for k in ("title", "wording")},
            "project": e["project"],
            "facts": info["facts"],
            "objective": "Book a 20-minute call with " + e["sender"],
            "disclosure": f"I am an AI assistant calling for {e['sender']} at {one(db, 'SELECT name FROM platform.workspace WHERE id=tenant.current_workspace()')['name']}. I can stop at any time. "
            + rule["disclosure"],
            "prohibited": "No prices, new claims or unstated facts.",
            "voicemail": "Leave none",
            "callback": rule["callback"],
            "hours": [rule["start"], rule["end"]],
            "zone": s["zone"],
        }
    )


def step(db, u, d):
    r = require(
        one(
            db,
            """SELECT s.*,t.state AS step_state,t.day_offset FROM tenant.mail_sequence s JOIN tenant.mail_step t ON t.sequence_id=s.id WHERE s.id=%s AND t.day_offset=%s FOR UPDATE""",
            d["sequence"],
            int(d["offset"]),
        )
    )
    allow(u["id"] == r["sender"])
    check(
        r["state"] in ["Active", "Queued", "Waiting"]
        and r["step_state"] == "Pending"
        and r["day_offset"] > 0,
        "Step is no longer editable.",
    )
    check(
        not one(
            db,
            "SELECT id FROM tenant.work_item WHERE kind='Call' AND code=%s",
            str(r["id"]) + "/" + str(r["day_offset"]),
        ),
        "This call has already started.",
    )
    return r


def complete(db, s, offset):
    db.execute(
        "UPDATE tenant.mail_step SET state='Sent' WHERE sequence_id=%s AND day_offset=%s",
        (s, offset),
    )
    db.execute(
        """UPDATE tenant.mail_sequence SET state=CASE WHEN EXISTS(SELECT FROM tenant.mail_step WHERE sequence_id=%s AND state='Pending') THEN 'Active' ELSE 'Completed' END,reason=NULL,updated_at=now() WHERE id=%s AND state IN ('Waiting','Active','Queued')""",
        (s, s),
    )


def run(db, u, s, at):
    """Return True to consume the step instead of sending the approved fallback."""
    r = route(db, s["id"], s["day_offset"])
    if not r or r["channel"] == "Email":
        return False
    from delivery import wait

    code = str(s["id"]) + "/" + str(s["day_offset"])
    if not r["reviewer"]:
        wait(db, s, "Review the " + r["channel"] + " step in Operations")
        return True
    if r["channel"] == "Manual task":
        save(
            db,
            "Task",
            u["id"],
            r["instruction"],
            {
                "sequence": s["id"],
                "offset": s["day_offset"],
                "recipient": s["recipient"],
            },
            code=code,
            cid=s["company_id"],
            due=at.date(),
        )
        wait(db, s, "Manual task due")
        return True
    if one(db, "SELECT id FROM tenant.work_item WHERE kind='Call' AND code=%s", code):
        wait(db, s, "Awaiting call result")
        return True
    ctx = context(db, s["id"])
    failure = eligible(db, ctx["contact_id"], s, at)
    if failure:
        if r["condition"] == "Callable only":
            wait(db, s, failure)
            return True
        save(
            db,
            "Fallback",
            u["id"],
            failure,
            {"sequence": s["id"], "offset": s["day_offset"]},
            code=code,
            cid=s["company_id"],
        )
        return False
    if brief(db, ctx) != r["brief"]:
        wait(db, s, "Call brief changed. Review again.")
        return True
    # No real voice endpoint is invoked. Persist the exact contract for the mock.
    uid = str(uuid4())
    request = {
        "call_id": uid,
        "contact": r["brief"]["contact"],
        "number": r["brief"]["number"],
        "language": r["brief"]["language"],
        "brief": r["brief"],
        "time_window": r["brief"]["hours"],
        "callback": r["brief"]["callback"],
    }
    save(
        db,
        "Call",
        u["id"],
        r["brief"]["contact"],
        {
            "sequence": s["id"],
            "offset": s["day_offset"],
            "signal": s["signal_id"],
            "contact_id": ctx["contact_id"],
            "request": request,
            "adapter": "Mock",
        },
        code=code,
        cid=s["company_id"],
        state="Awaiting result",
    )
    wait(db, s, "Mock call · enter outcome")
    return True


def block(db, tid, number):
    db.execute(
        "INSERT INTO platform.do_not_call(phone,reason) VALUES(%s,'Do not call') ON CONFLICT DO NOTHING",
        (number,),
    )
    for r in many(
        db,
        "SELECT email FROM platform.contact_email WHERE contact_id=%s OR contact_id IN (SELECT id FROM platform.contact WHERE phone=%s)",
        tid,
        number,
    ):
        outreach.suppress(db, r["email"], "Do not call")


def result(db, u, d):
    r = get(db, u, d["id"], "Call")
    old = r["state"] != "Awaiting result"
    if old:
        needed(d, "reason")
    v = r["data"]
    status = d["status"]
    outcome = d.get("outcome") if status == "Answered" else None
    check(status in RESULTS and (status != "Answered" or outcome in OUTCOMES))
    s = context(db, v["sequence"])
    db.execute("SELECT id FROM tenant.mail_sequence WHERE id=%s FOR UPDATE", (s["id"],))
    if outcome == "Call back":
        needed(d, "callback time")
        from datetime import time

        time.fromisoformat(d["time"])
    if outcome == "Referral":
        needed(d, "name email")
    duration = integer(d["duration"], 0, 86400)
    if d.get("recording"):
        https(d["recording"])
    if old:
        save(
            db,
            "Correction",
            u["id"],
            r["title"],
            {
                "call": r["id"],
                "previous": r["state"],
                "before": v.get("outcome"),
                "after": outcome,
                "status": status,
                "reason": d["reason"],
            },
            cid=s["company_id"],
        )
    if outcome == "Do not call":
        block(db, v["contact_id"], v["request"]["number"])
    if status == "Wrong number":
        db.execute(
            """UPDATE tenant.work_item SET data=jsonb_set(data,'{status}','"Wrong number"') WHERE kind='Phone' AND code=%s AND data->>'number'=%s""",
            (v["contact_id"], v["request"]["number"]),
        )
    if outcome:
        outreach.stop(db, s["id"], "Call · " + outcome)
        if outcome == "Call back":
            check(day(d["callback"]) >= today(db))
            save(
                db,
                "Task",
                r["owner_id"],
                "Call back " + r["title"],
                {"call": r["id"], "time": d.get("time")},
                cid=s["company_id"],
                due=d["callback"],
                code="callback/" + str(r["id"]),
                replace=True,
            )
        if outcome in ("Interested", "Send information", "Referral"):
            ev = {
                "uid": "call/" + str(r["id"]),
                "text": d.get("transcript") or d.get("summary", ""),
            }
            db.execute(
                "INSERT INTO tenant.mail_reply(sequence_id,uid,kind,excerpt) VALUES(%s,%s,'Call',%s) ON CONFLICT DO NOTHING",
                (s["id"], ev["uid"], ev["text"]),
            )
            health.decide(
                db,
                s,
                ev,
                "Information" if outcome == "Send information" else outcome,
                {k: d[k] for k in ("name", "email") if d.get(k)},
                u["id"],
            )
            if outcome == "Send information":
                save(
                    db,
                    "Task",
                    r["owner_id"],
                    "Review email after call",
                    {
                        "call": r["id"],
                        "draft": "Following our call, would it help to discuss "
                        + s["inputs"]["service"]["title"]
                        + "?",
                    },
                    cid=s["company_id"],
                    due=today(db),
                    code="email/" + str(r["id"]),
                )
    elif not old:
        complete(db, s["id"], v["offset"])
    if duration and not old:
        db.execute(
            "INSERT INTO tenant.activity(owner_id,channel,kind,n,note,day) VALUES(%s,'Signal','Call minutes',%s,%s,current_date)",
            (r["owner_id"], duration / 60, str(r["id"])),
        )
    edit(
        db,
        r,
        status,
        outcome=outcome,
        duration=duration,
        **{
            k: d.get(k)
            for k in (
                "recording",
                "summary",
                "transcript",
                "reason",
                "callback",
                "time",
            )
        },
    )


def action(db, u, d):
    op = d["op"]
    uid = u["id"]
    if op == "country":
        admin(u)
        needed(
            d,
            "country registry disclosure basis approved approved_on callback language",
        )
        key = d["country"].strip().casefold()
        rules = config(db, "call_rules", {})
        check(day(d["approved_on"]) <= today(db))
        rule = {
            k: d[k]
            for k in (
                "registry",
                "disclosure",
                "basis",
                "approved",
                "approved_on",
                "language",
            )
        }
        rule.update(
            callback=e164(d["callback"]),
            start=integer(d["start"], 0, 23),
            end=integer(d["end"], 1, 24),
            attempts=integer(d["attempts"], 1, 10),
            gap=integer(d["gap"], 1, 90),
            enabled=d.get("enabled") is True,
            consent=d.get("consent") is not False,
        )
        check(rule["end"] > rule["start"])
        rules[key] = rule
        store(db, "call_rules", rules)
    elif op == "phone":
        allow(u["role"] in ("Admin", "Manager"))
        needed(d, "country number provider found")
        t = require(one(db, "SELECT * FROM platform.contact WHERE id=%s", d["contact"]))
        num = e164(d["number"])
        check(day(d["found"]) <= today(db))
        check(
            d["type"] in ["Mobile", "Direct", "Switchboard", "Unknown"]
            and d["status"]
            in ["Unverified", "Reachable", "Wrong number", "Do not call"]
        )
        if d["status"] == "Do not call":
            block(db, t["id"], num)
        if d.get("clearance"):
            day(d["until"])
        data = {
            k: d.get(k)
            for k in (
                "number",
                "type",
                "status",
                "provider",
                "found",
                "registry",
                "consent",
                "clearance",
                "until",
            )
        }
        data["country"] = d["country"].strip().casefold()
        db.execute("UPDATE platform.contact SET phone=%s WHERE id=%s", (num, t["id"]))
        save(
            db,
            "Phone",
            uid,
            t["full_name"],
            data,
            cid=t["company_id"],
            code=str(t["id"]),
            replace=True,
        )
    elif op == "template":
        manager(u)
        needed(d, "name lane steps")
        steps = []
        for line in d["steps"].splitlines():
            n, channel, condition, instruction = [k.strip() for k in line.split("|", 3)]
            n = integer(n, 1, 365)
            check(
                channel in CHANNELS
                and condition in ("No reply", "Callable only")
                and instruction
                and (not steps or n > steps[-1]["day"])
            )
            steps.append(
                {
                    "day": n,
                    "channel": channel,
                    "condition": condition,
                    "instruction": instruction,
                }
            )
        check(0 < len(steps) <= 8)
        save(
            db,
            "Template",
            uid,
            d["name"],
            {"lane": d["lane"], "steps": steps},
            code=d["name"],
            replace=True,
        )
    elif op == "apply":
        seq = require(
            one(
                db,
                "SELECT * FROM tenant.mail_sequence WHERE id=%s FOR UPDATE",
                d["sequence"],
            )
        )
        allow(seq["sender"] == uid)
        check(seq["state"] == "Queued" and not seq["first_sent"])
        template = require(
            one(
                db,
                "SELECT * FROM tenant.work_item WHERE kind='Template' AND id=%s",
                d["template"],
            )
        )
        rows = many(
            db,
            "SELECT * FROM tenant.mail_step WHERE sequence_id=%s AND day_offset>0 ORDER BY day_offset",
            seq["id"],
        )
        check(
            len(rows) == len(template["data"]["steps"]),
            "Use the same number of follow-ups as the approved sequence.",
        )
        for a, b in zip(rows, template["data"]["steps"], strict=True):
            db.execute(
                "UPDATE tenant.mail_step SET scheduled_day=%s WHERE sequence_id=%s AND day_offset=%s",
                (b["day"], seq["id"], a["day_offset"]),
            )
            db.execute(
                "UPDATE tenant.route SET channel=%s,instruction=%s,condition=%s,reviewer=NULL,brief=NULL WHERE sequence_id=%s AND day_offset=%s",
                (
                    b["channel"],
                    b["instruction"],
                    b["condition"],
                    seq["id"],
                    a["day_offset"],
                ),
            )
    elif op in ["reviewStep", "previewStep"]:
        s = step(db, u, d)
        ctx = context(db, s["id"])
        kind = d["channel"]
        check(kind in CHANNELS)
        content = None
        if kind == "AI call":
            reason = eligible(db, ctx["contact_id"])
            check(not reason, reason or "")
            content = brief(db, ctx)
            if op == "previewStep":
                return {"preview": content}
            check(content == d.get("brief"), "Preview the current brief first.")
            claims.record(
                db,
                uid,
                "Call brief",
                s["id"],
                [claims.line(str(v), k) for k, v in content.items()],
            )
        check(d.get("confirm") is True)
        db.execute(
            "UPDATE tenant.route SET channel=%s,instruction=%s,condition=%s,brief=%s,reviewer=%s WHERE sequence_id=%s AND day_offset=%s",
            (
                kind,
                d["instruction"],
                "Callable only" if d.get("only") else "No reply",
                Jsonb(content),
                uid,
                s["id"],
                s["day_offset"],
            ),
        )
    elif op == "task":
        r = get(db, u, d["id"], "Task")
        allow(r["owner_id"] == uid)
        check(r["state"] == "Open")
        if r["data"].get("sequence"):
            s = step(db, u, r["data"])
            check(route(db, s["id"], s["day_offset"])["channel"] == "Manual task")
            check(
                not one(
                    db, "SELECT tenant.contact_suppressed(%s) AS bad", s["recipient"]
                )["bad"]
            )
            complete(db, s["id"], s["day_offset"])
        edit(db, r, "Done", note=d.get("note"))
    elif op == "result":
        result(db, u, d)
    else:
        check(False, "Unknown sequence action.")
