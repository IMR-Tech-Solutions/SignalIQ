"""Mailbox safety checks and auditable reply decisions."""

import re
from datetime import date, datetime

import master
import sales
from psycopg.types.json import Jsonb
from sales import allow, check, config, many, one, require

DEFAULT = {
    "initial": 5,
    "weekly": 5,
    "threshold": 3,
    "minimum": 20,
    "window": 7,
    "domain": 3,
    "company": 2,
}
KINDS = [
    "Interested",
    "Plan or proposal",
    "Information",
    "Not now",
    "Referral",
    "Out of office",
    "Wrong person",
    "Not interested",
    "Unsubscribe",
    "Needs review",
]


def policy(db):
    return config(db, "safety", DEFAULT)


def limit(b, p, at, ceiling):
    return min(
        ceiling, p["initial"] + max(0, (at - b["connected_at"]).days // 7) * p["weekly"]
    )


def danger(n, b, p):
    return n >= p["minimum"] and b * 100 > p["threshold"] * n


def spam(text):
    return (
        len(text.split()) >= 150
        or len(re.findall("https?://|www[.]", text, re.I)) > 2
        or bool(
            re.search(
                r"\{\{|\}\}|\[\[|\$\{|\{\w+\}|<%|\b(free money|act now|risk.free|guaranteed results|click here|limited time offer|no obligation|buy now|instant cash)\b",
                text,
                re.I,
            )
        )
    )


def history(db, uid, reason):
    db.execute(
        "INSERT INTO tenant.mail_health(member_id,domain,records,reason) SELECT member_id,split_part(address,'@',2),records,%s FROM tenant.mailbox WHERE member_id=%s",
        (reason, uid),
    )


def stats(db, uid, at, p):
    return one(
        db,
        """WITH deliveries AS (
 SELECT m.reserved_at,m.state='Bounced' OR EXISTS(SELECT FROM tenant.mail_reply r WHERE r.sequence_id=m.sequence_id AND r.kind='Bounced' AND m.day_offset=(SELECT max(t.day_offset) FROM tenant.mail_message t WHERE t.sequence_id=m.sequence_id)) AS bounced
 FROM tenant.mail_message m WHERE m.actor=%s AND m.state IN ('Sent','Bounced')
 UNION ALL SELECT reserved_at,state='Bounced' FROM tenant.dispatch WHERE actor=%s AND state IN ('Sent','Bounced'))
 SELECT count(*) AS sent,count(*) FILTER(WHERE bounced) AS bounced FROM deliveries WHERE reserved_at> %s::timestamptz-%s*interval '1 day'""",
        uid,
        uid,
        at,
        p["window"],
    )


def pause(db, b, at):
    p = policy(db)
    uid = b["member_id"]
    v = stats(db, uid, at, p)
    if not danger(v["sent"], v["bounced"], p):
        return False
    msg = f"Bounce pause · {v['bounced']} of {v['sent']} in {p['window']} days"
    if not b["paused"]:
        db.execute(
            "UPDATE tenant.mailbox SET paused=true,problem=%s WHERE member_id=%s",
            (msg, uid),
        )
        history(db, uid, msg)
    return True


def throttle(db, u, s, p, at, used):
    h = policy(db)
    b = require(
        one(db, "SELECT connected_at FROM tenant.mailbox WHERE member_id=%s", u["id"])
    )
    if used >= limit(b, h, at, p["daily"]):
        return "Mailbox warm-up limit"
    v = one(
        db,
        """WITH all_mail AS (SELECT recipient,company_id,m.reserved_at FROM tenant.mail_message m JOIN tenant.mail_sequence s ON s.id=m.sequence_id
 UNION ALL SELECT x.recipient,d.company_id,x.reserved_at FROM tenant.dispatch x JOIN tenant.proposal v ON v.id=x.doc_id JOIN tenant.deal d ON d.id=v.deal_id WHERE x.reserved_at IS NOT NULL UNION ALL SELECT data->>'recipient',NULL,at FROM tenant.work_item WHERE kind='Digest')
 SELECT count(*) FILTER (WHERE split_part(lower(recipient),'@',2)=split_part(lower(%s),'@',2) AND reserved_at>=date_trunc('day',%s::timestamptz,(SELECT timezone FROM tenant.setting))) AS domain,
 count(DISTINCT recipient) FILTER(WHERE company_id=%s AND recipient<>%s) AS others FROM all_mail WHERE reserved_at>%s::timestamptz-interval '7 days'""",
        s["recipient"],
        at,
        s["company_id"],
        s["recipient"],
        at,
    )
    if v["domain"] >= h["domain"]:
        return "Recipient domain daily limit"
    if v["others"] >= h["company"]:
        return "Weekly company contact limit"


def classify(text):
    for pat, kind in [
        (r"unsubscribe|remove me|do not contact|opt.out", 8),
        (r"out of (?:the )?office|automatic reply|away until|on leave", 5),
        (r"not interested|no interest|no thanks", 7),
        (r"not now|later|next quarter|reach out in|contact me in", 3),
        (r"reach out to|refer you|please contact|speak (?:to|with)|contact my", 4),
        (r"wrong person|not the right", 6),
        (r"proposal|send a plan|quotation", 1),
        (r"information|details|brochure|more info", 2),
        (r"interested|schedule|meeting|let.s talk|available for", 0),
    ]:
        if re.search(pat, text, re.I):
            return KINDS[kind]
    return KINDS[-1]


def extract(text):
    d = {}
    match = re.search(
        r"(?:contact|speak to|reach out to)\s+([A-Z][a-z]+(?: [A-Z][a-z]+)?)", text
    )
    mail = re.search(r"[\w.+-]+@[\w.-]+\.\w+", text)
    if match:
        d["name"] = match[1]
    if mail:
        d["email"] = mail[0]
    for pattern, fmt in [
        (r"\d{4}-\d\d-\d\d", "%Y-%m-%d"),
        (r"\d{1,2} [A-Za-z]+ \d{4}", "%d %B %Y"),
        (r"[A-Za-z]+ \d{1,2}, \d{4}", "%B %d, %Y"),
    ]:
        found = re.search(pattern, text)
        if found:
            try:
                d["date"] = str(datetime.strptime(found[0], fmt).date())
            except ValueError:
                continue
            break
    return d


def decide(db, s, event, k, d, actor):
    import outreach

    check(k in KINDS)
    if k == "Unsubscribe":
        outreach.suppress(db, s["recipient"], "Unsubscribe")
    if k == "Out of office":
        if s["state"] in ("Active", "Waiting", "Queued"):
            back = d.get("date")
            if back:
                db.execute(
                    """UPDATE tenant.mail_step SET due_at=due_at+greatest(interval '0 days',((%s::date+1)::timestamp AT TIME ZONE %s)-(SELECT min(due_at) FROM tenant.mail_step WHERE sequence_id=%s AND state='Pending')) WHERE sequence_id=%s AND state='Pending'""",
                    (back, s["zone"], s["id"], s["id"]),
                )
            else:
                db.execute(
                    "UPDATE tenant.mail_step SET due_at=NULL WHERE sequence_id=%s AND state='Pending'",
                    (s["id"],),
                )
            db.execute(
                "UPDATE tenant.mail_sequence SET state='Waiting',reason=%s WHERE id=%s",
                ("Return " + (back or "date required"), s["id"]),
            )
    else:
        if k != "Unsubscribe":
            p = sales.reply(db, s, event)
            if p["stage"] == "Nurture":
                p["data"].update(
                    outcome=k,
                    action={
                        "Interested": "Offer meeting slots",
                        "Plan or proposal": "Open requirement brief",
                        "Referral": "Review introduction",
                        "Not now": "Dormant conversation",
                    }.get(k, "Review reply"),
                    due=d.get("date") or str(date.today()),
                )
                if d.get("requirement"):
                    p["data"]["objective"] = d["requirement"]
                if d.get("meeting"):
                    p["data"]["meeting"] = d["meeting"]
                if d.get("service"):
                    p["service_id"] = require(
                        one(
                            db,
                            "SELECT id FROM tenant.profile_entry WHERE section='Services' AND active AND id=%s",
                            d["service"],
                        )
                    )["id"]
                sales.save(db, p)
            if k == "Referral" and d.get("name") and d.get("email"):
                try:
                    with db.transaction():
                        person = master.contact(
                            db,
                            master.Person(
                                company_id=s["company_id"],
                                full_name=d["name"],
                                email=d["email"],
                                found=date.today(),
                                source="Business referral",
                            ),
                        )
                        d["contact"] = str(person["id"])
                        linked = one(
                            db,
                            """INSERT INTO tenant.relationship(company_id,contact_id,service_id,segment,strength,history,discussed,details)
      VALUES(%s,%s,%s,'Referral source','Medium',%s,current_date,%s) ON CONFLICT DO NOTHING RETURNING id""",
                            s["company_id"],
                            person["id"],
                            p["service_id"],
                            "Introduction from " + p["contact"],
                            Jsonb({"referrer": p["contact"]}),
                        )
                        if linked:
                            d["relationship"] = str(linked["id"])
                        d["intro"] = (
                            f"Hello {d['name']}, {p['contact']} suggested I contact you. Would you have time for a 20-minute call next week?"
                        )
                except (ValueError, sales.HTTPException):
                    d["issue"] = "Verify the referral details."
        outreach.stop(
            db,
            s["id"],
            "Inbox · " + k,
            "Opted out" if k == "Unsubscribe" else "Replied",
        )
    db.execute(
        "INSERT INTO tenant.reply_review(sequence_id,uid,kind,data,actor) VALUES(%s,%s,%s,%s,%s)",
        (s["id"], event["uid"], k, Jsonb(d), str(actor)),
    )


def correct(db, u, d):
    s = require(
        one(db, "SELECT * FROM tenant.mail_sequence WHERE id=%s FOR UPDATE", d["id"])
    )
    allow(u["role"] == "Manager" or u["id"] == s["sender"])
    event = require(
        one(
            db,
            "SELECT uid,excerpt AS text FROM tenant.mail_reply WHERE sequence_id=%s AND uid=%s",
            s["id"],
            d["uid"],
        )
    )
    details = {
        k: d[k]
        for k in ("date", "name", "email", "requirement", "meeting", "service")
        if d.get(k)
    }
    if details.get("date"):
        sales.day(details["date"])
    if d["kind"] == "Out of office" and details.get("date") and s["state"] == "Waiting":
        db.execute(
            "UPDATE tenant.mail_step SET due_at=coalesce(due_at,first_sent+scheduled_day*interval '1 day') FROM tenant.mail_sequence WHERE sequence_id=id AND id=%s AND tenant.mail_step.state='Pending'",
            (s["id"],),
        )
    decide(db, s, event, d["kind"], details, u["id"])


def view(db, u):
    import outreach

    h = policy(db)
    at = outreach.now()
    args = (u["id"], u["role"] != "Executive")
    boxes = many(
        db,
        "SELECT member_id,address,records,connected_at,paused,problem FROM tenant.mailbox WHERE cipher IS NOT NULL AND (member_id=%s OR %s)",
        *args,
    )
    for b in boxes:
        b.update(
            stats(db, b["member_id"], at, h),
            limit=limit(b, h, at, outreach.policy(db)["daily"]),
        )
    return {
        "settings": h,
        "boxes": boxes,
        "kinds": KINDS,
        "history": many(
            db,
            "SELECT * FROM tenant.mail_health WHERE member_id=%s OR %s ORDER BY at DESC LIMIT 100",
            *args,
        ),
        "replies": many(
            db,
            """SELECT DISTINCT ON (r.sequence_id,r.uid) r.*,s.recipient,m.excerpt FROM tenant.reply_review r JOIN tenant.mail_sequence s ON s.id=r.sequence_id JOIN tenant.mail_reply m ON m.sequence_id=r.sequence_id AND m.uid=r.uid WHERE s.sender=%s OR %s ORDER BY r.sequence_id,r.uid,r.at DESC""",
            *args,
        ),
    }
