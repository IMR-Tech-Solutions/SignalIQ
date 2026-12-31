"""Knowledge sessions and inbound attribution."""

from uuid import uuid4

import priorities
import relationships
import sales
import targets
from sales import check, day, many, needed, one, require, store
from work import get, https, integer, items, manager, member, rows, save, service, today

TYPES = [
    "CREDAI | Chapter Secretary / Events Head | Builders and developers",
    "MCCIA / CII / FICCI | Sector or Regional Head | Manufacturers and corporate leaders",
    "Chambers of commerce | Trade & Investment Head | Market entry and expansion",
    "Startup incubators | Program Head | Startup validation projects",
    "Angel investor networks | Network Lead / Investment Partner | Investors and founders",
    "Sector associations / business networks | Secretary / Chapter President | Sector work and referrals",
]
TOPICS = [
    "Project location selection",
    "Acquisition risk",
    "Expansion",
    "Product validation",
]
SOURCES = [
    "Instagram",
    "Knowledge session",
    "Referral",
    "Partner",
    "Website",
    "Phone",
    "Other",
]


def activity(db, owner, channel, kind, note, dt):
    db.execute(
        "INSERT INTO tenant.activity(owner_id,channel,kind,n,note,day) VALUES(%s,%s,%s,1,%s,%s)",
        (owner, channel, kind, note, dt),
    )


def action(db, u, d):
    op = d["op"]
    uid = u["id"]
    now = today(db)
    if op == "enquiry":
        needed(d, "contact source asked date company")
        check(day(d["date"]) <= now and d["source"] in SOURCES)
        cid = require(
            one(db, "SELECT id FROM platform.company WHERE id=%s", d["company"])
        )["id"]
        owner = targets.claim(db, cid, uid)
        if d.get("content"):
            get(db, u, d["content"], "Content")
        key = str(uid) + "/" + str(d.get("key") or uuid4())
        deal = sales.create(
            db,
            cid,
            owner,
            "Enquiry",
            key,
            d.get("email"),
            d["contact"],
            data={
                k: str(d.get(k) or "") for k in ["asked", "date", "source", "content"]
            },
        )
        return {"message": "Saved in Sales for qualification", "deal": deal["id"]}
    if op in ["content", "contentCSV"]:
        for r in [d] if op == "content" else rows(d["csv"]):
            needed(r, "topic date link audience")
            dt = day(r["date"])
            check(dt <= now)
            link = https(r["link"])
            if save(
                db,
                "Content",
                uid,
                r["topic"],
                {
                    "link": link,
                    "audience": r["audience"],
                    "reach": integer(r["reach"], 0, 10**10),
                },
                code=link,
                due=dt,
            ):
                activity(db, uid, "Awareness", "Videos", r["topic"], dt)
        return
    if op == "attendees":
        session = get(db, u, d["id"], "Session")
        check(session["due"] <= now)
        db.execute("SELECT pg_advisory_xact_lock(16001)")
        for r in rows(d["csv"]):
            data = {
                k: r.get(k, "")
                for k in [
                    "company",
                    "country",
                    "contact",
                    "title",
                    "email",
                    "phone",
                    "domain",
                ]
            }
            data.update(
                service=session["data"]["service"],
                history="Knowledge session · " + session["title"],
                date=str(session["due"]),
            )
            cid, tid, rid, owner = relationships.link(
                db,
                u,
                data,
                "Knowledge session",
                "Would a short conversation about how this applies to your business be useful?",
            )
            db.execute(
                "INSERT INTO tenant.attendance(session_id,contact_id,company_id,relationship_id) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (session["id"], tid, cid, rid),
            )
            priorities.signal(
                db,
                owner,
                cid,
                data["history"],
                str(session["id"]) + "/" + str(tid),
                relationship=rid,
                contact=r["contact"],
            )
        return {
            "message": "Attendance recorded. Prepare verified follow-ups in Growth → Reactivation."
        }
    manager(u)
    if op == "association":
        needed(d, "name type city contact email country action status")
        owner = member(db, d["owner"])
        save(
            db,
            "Association",
            owner,
            d["name"],
            {
                k: d[k]
                for k in ["type", "city", "contact", "email", "country", "action"]
            },
            code=d["name"].lower() + "/" + d["city"].lower(),
            state=d["status"],
            due=day(d["due"]),
            replace=True,
        )
    elif op == "topic":
        save(
            db,
            "Topic",
            uid,
            d["name"],
            {"service": service(db, d["service"])["id"]},
            code=d["name"],
            replace=True,
        )
    elif op == "sessionGoal":
        store(db, "sessions", integer(d["target"], 1, 100))
    elif op in ["session", "approach"]:
        a = get(db, u, d["association"], "Association")
        t = get(db, u, d["topic"], "Topic")
        if op == "approach":
            cid, tid, rid, owner = relationships.link(
                db,
                {"id": a["owner_id"]},
                dict(
                    **a["data"],
                    company=a["title"],
                    history="Proposed knowledge session on " + t["title"],
                    service=t["data"]["service"],
                    date=str(now),
                ),
                "Association directory",
                "Would you have a slot for a knowledge session on "
                + t["title"]
                + " for your members?",
            )
            priorities.signal(
                db,
                owner,
                cid,
                "Request a session slot · " + t["title"],
                str(a["id"]) + str(t["id"]),
                relationship=rid,
            )
            return {
                "message": "Prepare the approach in Growth → Reactivation as the account owner."
            }
        needed(d, "place speaker coordinator date")
        save(
            db,
            "Session",
            a["owner_id"],
            t["title"],
            {
                "association": a["title"],
                "place": d["place"],
                "speaker": d["speaker"],
                "coordinator": d["coordinator"],
                "registrations": integer(d["registrations"], 0, 100000),
                "service": t["data"]["service"],
            },
            due=day(d["date"]),
        )
    else:
        check(False)


def view(db, u):
    team = u["role"] != "Executive"
    deals = many(
        db,
        "SELECT d.id,c.legal_name AS company,d.contact,d.email,d.data,d.stage,m.name AS owner FROM tenant.deal d JOIN platform.company c ON c.id=d.company_id JOIN tenant.member m ON d.owner_id=m.id WHERE channel='Enquiry' AND (%s OR owner_id=%s) ORDER BY d.created_at DESC",
        team,
        u["id"],
    )
    content = items(db, u, "Content")
    for c in content:
        linked = [r for r in deals if r["data"].get("content") == str(c["id"])]
        c.update(
            enquiries=len(linked),
            qualified=sum(
                r["stage"] not in ("Nurture", "Disqualified") for r in linked
            ),
        )
    evidence = many(
        db,
        """SELECT m.headline AS evidence,'Signal' AS source FROM tenant.workspace_signal w JOIN platform.master_signal m ON w.signal_id=m.id WHERE m.event_date>=current_date-6 UNION ALL SELECT r.excerpt,'Reply' FROM tenant.mail_reply r JOIN tenant.mail_sequence s ON s.id=r.sequence_id WHERE received_at>=current_date-6 AND (%s OR s.sender=%s) AND strpos(r.excerpt,'?')>0 UNION ALL SELECT data->>'asked','Enquiry' FROM tenant.deal WHERE channel='Enquiry' AND created_at>=current_date-6 AND (%s OR owner_id=%s) LIMIT 40""",
        team,
        u["id"],
        team,
        u["id"],
    )
    return {
        "enquiries": deals,
        "content": content,
        "sources": SOURCES,
        "ideas": [
            dict(
                **r,
                topic="What business leaders can learn from " + r["evidence"][:110]
                if r["source"] == "Signal"
                else "Answer this question · " + r["evidence"][:110],
            )
            for r in evidence
            if r["evidence"]
        ],
    }
