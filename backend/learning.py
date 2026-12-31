"""Evidence-preserving assets, outcome reporting and controlled experiments."""

import hashlib
import re
from collections import defaultdict

import claims
import master
import scorecard
from sales import check, config, day, many, needed, one, require, store
from sales import record as sales_record
from work import edit, https, integer, items, manager, rows, save, today

TYPES = ["Sample report", "Published insight", "Case note", "Brochure"]
DIMENSIONS = [
    "kind",
    "service",
    "industry",
    "role",
    "channel",
    "source",
    "project",
    "asset",
    "hour",
    "step",
    "variant",
]
SUGGESTIONS = {
    "source": "Pause source",
    "kind": "Add negative example",
    "service": "Review service trigger",
    "role": "Change target role",
    "project": "Promote reference",
    "step": "Drop step",
}


def match(text, asset):
    terms = set(master.norm(text).split()) - {
        "a",
        "the",
        "an",
        "to",
        "and",
        "at",
        "of",
        "for",
        "in",
    }
    tags = set(
        master.norm(
            " ".join(
                [
                    asset["title"],
                    *[
                        asset["data"].get(k, "")
                        for k in ("industries", "topics", "geographies")
                    ],
                ]
            )
        ).split()
    ) - {"a", "the", "an", "to", "and", "at", "of", "for", "in"}
    return round(100 * len(terms & tags) / max(1, len(tags)), 1)


def best(db, s):
    e = s["inputs"]
    text = " ".join(
        (
            e["evidence"]["signal"]["headline"],
            e["service"]["title"],
            e["service"]["wording"],
        )
    )
    ranked = []
    for a in many(
        db,
        "SELECT * FROM tenant.work_item WHERE kind='Asset' AND state='Shareable' ORDER BY updated_at DESC",
    ):
        score = match(text, a)
        if score >= config(db, "asset_threshold", 60):
            ranked.append(
                {
                    "id": str(a["id"]),
                    "score": score,
                    "revision": str(a["updated_at"]),
                    "offer": "May I share this resource? "
                    + a["title"]
                    + " · "
                    + a["data"]["link"],
                }
            )
    return max(ranked, key=lambda a: a["score"], default=None)


def attach(db, u, d):
    import channels

    s = channels.step(db, u, d)
    ctx = channels.context(db, s["id"])
    a = best(db, ctx)
    check(
        a
        and a["id"] == d["asset"]
        and a["revision"] == d["revision"]
        and d["confirm"] is True,
        "Recheck the suggested asset.",
    )
    check(channels.route(db, s["id"], s["day_offset"])["channel"] == "Email")
    db.execute(
        "UPDATE tenant.route SET asset_id=%s,asset_revision=%s WHERE sequence_id=%s AND day_offset=%s",
        (a["id"], a["revision"], s["id"], s["day_offset"]),
    )
    claims.record(
        db, u["id"], "Resource offer", s["id"], [claims.line(a["offer"], a["id"])]
    )


def add_asset(db, u, r):
    manager(u)
    needed(r, "title type link date")
    check(r["type"] in TYPES and day(r["date"]) <= today(db))
    https(r["link"])
    check(not re.search(r"[\r\n{}]", r["title"]) and len(r["title"]) <= 160)
    return save(
        db,
        "Asset",
        u["id"],
        r["title"],
        {
            k: r.get(k, "")
            for k in ("type", "link", "industries", "topics", "geographies", "date")
        },
        code=r["link"],
        state="Shareable"
        if str(r.get("shareable")).lower() in ["true", "yes", "1"]
        else "Private",
        replace=True,
    )


def ledger(db, u):
    args = (u["role"] != "Executive", u["id"])
    events = many(
        db,
        """SELECT m.message_id AS id,'Send' AS event,m.sent_at AS at,m.actor AS owner,m.subject,m.day_offset AS step,s.id AS sequence,s.company_id,m.signal_id,c.industry,coalesce(a.kind,d.inputs#>>'{evidence,signal,kind}') AS kind,a.type_version,
 d.inputs#>>'{evidence,signal,links,0}' AS source,d.inputs#>>'{service,title}' AS service,d.inputs#>>'{service,id}' AS service_id,d.inputs#>>'{project,title}' AS project,d.inputs#>>'{project,id}' AS project_id,d.inputs#>'{evidence,facts}' AS facts,d.inputs#>>'{evidence,contact,title}' AS role,t.seniority,asset.title AS asset,r.asset_id,'Email' AS channel,extract(hour from m.sent_at AT TIME ZONE (SELECT timezone FROM tenant.setting)) AS hour,
 (SELECT jsonb_agg(w.title) FROM tenant.work_item w WHERE w.kind='Internal' AND w.data->'events' ? m.signal_id::text) AS chains,
 (SELECT min(received_at) FROM tenant.mail_reply WHERE sequence_id=s.id AND kind='Reply' AND received_at>=m.sent_at AND NOT EXISTS(SELECT FROM tenant.mail_message n WHERE n.sequence_id=s.id AND n.sent_at>m.sent_at AND n.sent_at<=received_at)) AS replied,
 (SELECT min(e.at) FROM tenant.sales_event e JOIN tenant.deal z ON z.id=e.deal_id WHERE z.origin=s.id::text AND e.kind='Meeting' AND e.at>=m.sent_at AND NOT EXISTS(SELECT FROM tenant.mail_message later WHERE later.sequence_id=s.id AND later.sent_at>m.sent_at AND later.sent_at<=e.at)) AS meeting,
 (SELECT data->>'variant' FROM tenant.work_item w WHERE w.kind='Assignment' AND w.code=s.id::text||'/'||m.day_offset::text) AS variant,
 (SELECT data->>'experiment' FROM tenant.work_item w WHERE w.kind='Assignment' AND w.code=s.id::text||'/'||m.day_offset::text) AS experiment
 FROM tenant.mail_message m JOIN tenant.mail_sequence s ON s.id=m.sequence_id JOIN tenant.email_draft d ON d.signal_id=m.signal_id AND d.version=m.version
 JOIN platform.company c ON c.id=s.company_id LEFT JOIN platform.master_signal a ON a.id=m.signal_id LEFT JOIN platform.contact_email e ON e.email=s.recipient LEFT JOIN platform.contact t ON t.id=e.contact_id
 LEFT JOIN tenant.route r ON r.sequence_id=s.id AND r.day_offset=m.day_offset LEFT JOIN tenant.work_item asset ON asset.id=r.asset_id
 WHERE m.state='Sent' AND (%s OR m.actor=%s) ORDER BY m.sent_at DESC""",
        *args,
    )
    byseq = {}
    for r in events:
        byseq.setdefault(str(r["sequence"]), r)
    for r in many(
        db,
        "SELECT sequence_id,uid,received_at,kind FROM tenant.mail_reply r JOIN tenant.mail_sequence s ON r.sequence_id=s.id WHERE r.kind<>'Call' AND (%s OR sender=%s)",
        *args,
    ):
        src = byseq.get(str(r["sequence_id"]), {})
        events.append(
            {**src, "event": r["kind"], "at": r["received_at"], "id": r["uid"]}
        )
    for r in items(db, u, "Call"):
        v = r["data"]
        events.append(
            {
                **byseq.get(v["sequence"], {}),
                "event": "Call",
                "channel": "AI call",
                "at": r["at"],
                "id": r["id"],
                "outcome": v.get("outcome") or r["state"],
                "step": v["offset"],
                "duration": v.get("duration", 0),
            }
        )
    for r in many(
        db,
        """SELECT e.id,e.at,e.kind AS event,d.id AS deal,d.company_id,d.channel,d.owner_id AS owner,d.origin,d.data->>'value' AS value,d.data->>'loss' AS loss,d.stage,d.service_id FROM tenant.sales_event e JOIN tenant.deal d ON d.id=e.deal_id WHERE e.kind<>'Reply' AND (%s OR d.owner_id=%s)""",
        *args,
    ):
        events.append({**byseq.get(r["origin"], {}), **r})
    for r in many(
        db,
        "SELECT e.id,e.kind AS event,e.occurred_at AS at,e.actor AS owner,p.company_id,'Partner' AS channel FROM tenant.partner_event e JOIN tenant.partner p ON e.partner_id=p.id WHERE (%s OR e.actor=%s)",
        *args,
    ):
        events.append(r)
    for r in items(db, u, "Correction"):
        events.append(dict(event="Call correction", at=r["at"], **r["data"]))
    return sorted(events, key=lambda x: x["at"], reverse=True)


def groups(sent, key, minimum):
    bins = defaultdict(list)
    for r in sent:
        bins[str(r.get(key)) if r.get(key) is not None else "Unknown"].append(r)
    out = []
    for name, records in bins.items():
        n = len(records)
        replies = sum(bool(r.get("replied")) for r in records)
        meetings = sum(bool(r.get("meeting")) for r in records)
        out.append(
            {
                "name": name,
                "n": n,
                "replies": replies,
                "meetings": meetings,
                "rate": round(100 * replies / n, 2) if n >= minimum else None,
                "meetingRate": round(100 * meetings / n, 2) if n >= minimum else None,
            }
        )
    return sorted(out, key=lambda x: (x["rate"] or 0, x["n"]), reverse=True)


def report(db, u):
    events = ledger(db, u)
    sent = [r for r in events if r["event"] == "Send"]
    minimum = config(db, "minimum", 20)
    counts = {k: groups(sent, k, minimum) for k in DIMENSIONS}
    suggestions = []
    for k, title in SUGGESTIONS.items():
        for x in counts[k]:
            if x["name"] == "Unknown" or x["rate"] is None:
                continue
            if (k == "project" and x["replies"]) or (
                k != "project" and not x["replies"]
            ):
                code = hashlib.sha256(str((title, x)).encode()).hexdigest()
                suggestions.append(dict(code=code, title=title, dimension=k, **x))
    decisions = items(db, u, "Decision", True)
    experiments = items(db, u, "Experiment", True)
    for x in experiments:
        x["counts"] = groups(
            [r for r in sent if r["experiment"] == str(x["id"])],
            "variant",
            x["data"]["minimum"],
        )
    costs = scorecard.view(db, u, 30)["money"]
    month = today(db).replace(day=1)
    monthly = [r for r in events if r["at"].date().replace(day=1) == month]
    cost = dict(costs)
    for key in ["Reply", "Meeting"]:
        n = sum(r["event"] == key for r in monthly)
        cost[key] = {
            "count": n,
            "perOutcome": round(float(costs["priced"]) / n, 2)
            if n and "priced" in costs
            else None,
        }
    return {
        "events": events[:500],
        "counts": counts,
        "minimum": minimum,
        "suggestions": [
            x for x in suggestions if x["code"] not in {r["code"] for r in decisions}
        ],
        "decisions": decisions,
        "experiments": experiments,
        "cost": cost,
    }


def variant(db, s, offset):
    return one(
        db,
        "SELECT data FROM tenant.work_item WHERE kind='Assignment' AND code=%s",
        str(s) + "/" + str(offset),
    )


def action(db, u, d):
    op = d["op"]
    if op == "attach":
        return attach(db, u, d)
    if op == "meeting":
        p = sales_record(db, u, d["deal"])
        needed(d, "note")
        import sales

        sales.log(db, p, u["id"], "Meeting", {"note": d["note"]})
        return
    if op == "assign":
        import channels
        import drafts

        seq = channels.step(db, u, d)
        ex = get_shared(db, d["experiment"])
        v = ex["data"]
        check(seq["day_offset"] == v["step"])
        check(ex["state"] in ["Open", "A", "B"] and d.get("confirm") is True)
        k = (
            ex["state"]
            if ex["state"] != "Open"
            else ("A" if int(seq["id"].hex[-1], 16) % 2 == 0 else "B")
        )
        check(drafts.question(v[k]) and claims.question(v[k]))
        check(
            save(
                db,
                "Assignment",
                u["id"],
                ex["title"],
                {"experiment": ex["id"], "variant": k, "body": v[k]},
                code=str(seq["id"]) + "/" + str(seq["day_offset"]),
                cid=seq["company_id"],
            ),
            "Already assigned.",
        )
        claims.record(
            db,
            u["id"],
            "Experiment",
            seq["id"],
            [claims.line(v[k], "Approved question")],
        )
        return
    manager(u)
    if op == "asset":
        add_asset(db, u, d)
    elif op == "assetCSV":
        for r in rows(d["csv"]):
            add_asset(db, u, r)
    elif op == "threshold":
        store(db, "asset_threshold", integer(d["threshold"], 1, 100))
    elif op == "minimum":
        store(db, "minimum", integer(d["minimum"], 2, 10000))
    elif op == "experiment":
        import drafts

        check(
            d["A"] != d["B"]
            and all(
                drafts.question(d[k]) and claims.question(d[k]) for k in ("A", "B")
            ),
            "Use two distinct, claim-free questions.",
        )
        save(
            db,
            "Experiment",
            u["id"],
            d["title"],
            {
                "step": integer(d["step"]),
                "minimum": integer(d["minimum"], 2, 10000),
                "A": d["A"],
                "B": d["B"],
            },
        )
    elif op == "decide":
        rec = require(
            next(
                (v for v in report(db, u)["suggestions"] if v["code"] == d["code"]),
                None,
            )
        )
        needed(d, "reason")
        check(d["decision"] in ("Accepted", "Rejected"))
        save(
            db,
            "Decision",
            u["id"],
            rec["title"],
            {"evidence": rec, "reason": d["reason"]},
            code=d["code"],
            state=d["decision"],
        )
    elif op == "winner":
        ex = require(
            next(
                (v for v in report(db, u)["experiments"] if str(v["id"]) == d["id"]),
                None,
            )
        )
        check(
            ex["state"] == "Open"
            and len(ex["counts"]) == 2
            and all(v["rate"] is not None for v in ex["counts"])
            and ex["counts"][0]["rate"] > ex["counts"][1]["rate"],
            "Wait for both samples and a clear winner.",
        )
        edit(db, ex, ex["counts"][0]["name"], approvedBy=u["id"])
    else:
        check(False)


def get_shared(db, key):
    return require(
        one(db, "SELECT * FROM tenant.work_item WHERE kind='Experiment' AND id=%s", key)
    )
