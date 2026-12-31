"""Workspace-only signals, chain matching and transparent daily ranking."""

from collections import Counter, defaultdict
from urllib.parse import urlsplit

import dossiers
import engine
import projects
import sales
import scorecard
import targets
from sales import allow, check, config, many, needed, one, require, store
from work import edit, get, integer, items, manager, save, today

WEIGHTS = {
    "fit": 30,
    "freshness": 20,
    "chain": 15,
    "sources": 10,
    "ready": 10,
    "relationship": 10,
    "value": 5,
}


def chain(events, names, days, ordered):
    for i, start in enumerate(events):
        left = list(names)
        chosen = []
        for event in events[i:]:
            if (event["event_date"] - start["event_date"]).days > days:
                break
            if event["kind"] in left and (not ordered or event["kind"] == left[0]):
                chosen.append(str(event["id"]))
                left.remove(event["kind"])
                if not left:
                    return chosen
    return []


def signal(db, owner, cid, title, code, **data):
    if owner:
        return save(
            db, "Internal", owner, title, data, cid=cid, code=code, due=today(db)
        )


def refresh(db):
    now = today(db)
    owner = one(
        db,
        "SELECT id FROM tenant.member WHERE role='Manager' AND active ORDER BY commercial_owner DESC,id LIMIT 1",
    )
    if not owner:
        return
    cfg = config(db, "refresh_months", {})
    for c in many(
        db,
        """SELECT c.id,c.legal_name,a.owner_id,c.domain,tenant.already_client(c.id) AS client FROM platform.company c LEFT JOIN tenant.account a ON a.company_id=c.id WHERE tenant.already_client(c.id) OR EXISTS(SELECT FROM tenant.partner WHERE company_id=c.id)""",
    ):
        uid = c["owner_id"] or targets.claim(db, c["id"], owner["id"])
        save(
            db,
            "Watch",
            uid,
            c["legal_name"],
            {"list": "Clients" if c["client"] else "Partners"},
            cid=c["id"],
            code=str(c["id"]),
        )
    for r in many(
        db,
        """SELECT p.id,p.year,p.service_id,p.title,a.owner_id,a.company_id FROM tenant.project p JOIN tenant.project_client pc ON p.client_id=pc.id JOIN platform.company c ON c.id=pc.company_id OR (pc.company_id IS NULL AND c.name_key=pc.name_key AND lower(c.country)=lower(pc.country)) JOIN tenant.account a ON a.company_id=c.id WHERE p.year IS NOT NULL""",
    ):
        months = cfg.get(str(r["service_id"]), 12)
        if (now.year - r["year"] - 1) * 12 + now.month >= months:
            signal(
                db,
                r["owner_id"],
                r["company_id"],
                "Study refresh due · " + r["title"],
                "refresh/" + str(r["id"]),
                project=r["id"],
                service=r["service_id"],
                months=months,
                year=r["year"],
            )
    for r in many(
        db,
        "SELECT * FROM tenant.deal WHERE stage='Nurture' AND data->>'outcome'='Not now' AND data->>'due'<=%s",
        str(now),
    ):
        signal(
            db,
            r["owner_id"],
            r["company_id"],
            "Dormant conversation · " + (r["contact"] or r["channel"]),
            "dormant/" + str(r["id"]) + r["data"]["due"],
            deal=r["id"],
        )
    for r in many(
        db,
        """SELECT t.id,t.company_id,a.owner_id,t.full_name,e.email FROM platform.contact t JOIN platform.contact_email e ON e.contact_id=t.id JOIN tenant.account a ON a.company_id=t.company_id WHERE e.status='Bounced' AND tenant.already_client(t.company_id)""",
    ):
        signal(
            db,
            r["owner_id"],
            r["company_id"],
            "Check possible move · " + r["full_name"],
            "bounce/" + r["email"],
            contact=r["id"],
            evidence="Work email bounced. New employer unknown.",
        )
    for r in many(
        db,
        "SELECT p.company_id,p.owner_id,e.id,e.note FROM tenant.partner_event e JOIN tenant.partner p ON p.id=e.partner_id WHERE e.kind='Introduction'",
    ):
        signal(
            db,
            r["owner_id"],
            r["company_id"],
            "Partner referral · " + r["note"][:120],
            "intro/" + str(r["id"]),
            introduction=r["id"],
        )
    events = defaultdict(list)
    for r in many(
        db,
        """SELECT m.*,a.owner_id,w.owner_id AS watching,w.at AS watched,tenant.already_client(c.id) AS client,c.country,c.industry,c.size_band,(SELECT min(added_at) FROM platform.signal_source WHERE signal_id=m.id) AS added FROM platform.master_signal m JOIN platform.company c ON m.company_id=c.id LEFT JOIN tenant.account a ON a.company_id=c.id LEFT JOIN tenant.work_item w ON w.company_id=c.id AND w.kind='Watch' AND w.state='Open' WHERE m.state<>'Archived' ORDER BY event_date,m.id""",
    ):
        cid = r["company_id"]
        events[cid].append(r)
        uid = r["owner_id"] or r["watching"]
        if r["watching"] and r["added"] and r["added"] >= r["watched"]:
            signal(
                db,
                r["watching"],
                cid,
                "Watchlist · " + r["headline"],
                "watch/" + str(r["id"]),
                signal=r["id"],
            )
        if r["client"] and uid:
            match = one(
                db,
                "SELECT result FROM tenant.service_match WHERE signal_id=%s ORDER BY created_at DESC LIMIT 1",
                r["id"],
            )
            signal(
                db,
                uid,
                cid,
                "Client expansion review · " + r["headline"],
                "expansion/" + str(r["id"]),
                signal=r["id"],
                services=(match or {}).get("result", []),
            )
        if r["industry"] and r["size_band"]:
            win = one(
                db,
                """SELECT d.id,d.service_id FROM tenant.deal d JOIN platform.company c ON d.company_id=c.id JOIN platform.master_signal m ON m.company_id=c.id WHERE d.stage IN ('Signed','Delivery handover','Delivered') AND c.id<>%s AND c.industry=%s AND c.country=%s AND c.size_band=%s AND m.kind=%s AND d.service_id IS NOT NULL LIMIT 1""",
                cid,
                r["industry"],
                r["country"],
                r["size_band"],
                r["kind"],
            )
            if win:
                signal(
                    db,
                    uid or owner["id"],
                    cid,
                    "Lookalike of a win · " + r["headline"],
                    "similar/" + str(r["id"]),
                    signal=r["id"],
                    win=win["id"],
                    service=win["service_id"],
                )
    for rule in many(
        db, "SELECT * FROM tenant.work_item WHERE kind='Chain' AND state='Open'"
    ):
        d = rule["data"]
        for cid, ev in events.items():
            ids = chain(ev, d["types"], d["days"], d["ordered"])
            if ids:
                signal(
                    db,
                    ev[-1]["owner_id"] or ev[-1]["watching"] or rule["owner_id"],
                    cid,
                    "Chain completed · " + rule["title"],
                    str(rule["id"]) + "/" + ids[-1],
                    events=ids,
                    rule=rule["id"],
                )


def priority(parts, weights):
    available = [k for k in weights if parts.get(k) is not None]
    return round(
        sum(weights[k] * parts[k] for k in available)
        / max(1, sum(weights[k] for k in available)),
        1,
    )


def queue(db, u):
    weights = config(db, "weights", WEIGHTS)
    limit = config(db, "today_limit", 20)
    now = today(db)
    quota = config(db, "goals", scorecard.PLAN)
    used = Counter()
    for r in many(
        db,
        """SELECT c.country FROM tenant.mail_message m JOIN tenant.mail_sequence s ON m.sequence_id=s.id JOIN platform.company c ON s.company_id=c.id JOIN tenant.workspace_signal w ON w.signal_id=m.signal_id WHERE m.actor=%s AND m.day_offset=0 AND w.original_signal IS NOT NULL AND m.sent_at>=date_trunc('day',now(),(SELECT timezone FROM tenant.setting))""",
        u["id"],
    ):
        used["india" if r["country"].lower() == "india" else "international"] += 1
    rows = []
    chains = {}
    boost = set()
    for r in items(db, u, "Internal"):
        if r["state"] != "Open":
            continue
        if r["data"].get("events"):
            chains[r["company_id"]] = r["data"]["events"]
        if r["data"].get("win"):
            boost.add(r["company_id"])
    active = {v["name"]: v["freshness"] for v in engine.active(db)}
    for s in many(db, engine.BASE + " ORDER BY m.event_date DESC"):
        cid = s["company_id"]
        if s["kind"] not in active:
            continue
        a = one(
            db,
            """SELECT a.owner_id,w.status,w.recommendation,w.service_id,(SELECT assessment FROM tenant.compatibility WHERE signal_id=%s ORDER BY created_at DESC LIMIT 1) AS fit,EXISTS(SELECT FROM tenant.partner WHERE company_id=c.id UNION ALL SELECT FROM tenant.relationship WHERE company_id=c.id) AS warm,EXISTS(SELECT FROM platform.contact t JOIN platform.contact_email e ON e.contact_id=t.id WHERE t.company_id=c.id AND e.status='Valid' AND e.verified>=current_date-(SELECT verify_days FROM platform.match_policy) AND NOT tenant.contact_suppressed(e.email)) AS ready FROM platform.company c LEFT JOIN tenant.account a ON c.id=a.company_id LEFT JOIN tenant.workspace_signal w ON w.signal_id=%s WHERE c.id=%s""",
            s["id"],
            s["id"],
            cid,
        )
        if a["owner_id"] and a["owner_id"] != u["id"]:
            continue
        if (
            a["status"] == "Replied"
            or a["recommendation"] == "Reject"
            or targets.segment(db, cid).get("excluded")
        ):
            continue
        fit = a["fit"] or {}
        score = fit.get("score")
        if score is not None and str(fit.get("dossier_revision")) != (
            dossiers.full(db, cid) or {}
        ).get("revision"):
            score = None
        fee = one(
            db,
            "SELECT data->>'Fee band' AS band FROM tenant.profile_entry WHERE active AND section='Rate card' AND data->>'Service ID'=%s",
            str(a["service_id"]),
        )
        age = max(0, (now - s["event_date"]).days)
        window = active[s["kind"]]
        if age > window and not a["status"]:
            continue
        if not a["ready"]:
            import channels

            a["ready"] = any(
                channels.eligible(db, t["id"]) is None
                for t in many(
                    db,
                    "SELECT id FROM platform.contact WHERE company_id=%s AND phone IS NOT NULL",
                    cid,
                )
            )
        parts = {
            "fit": score,
            "freshness": round(max(0, 100 - 100 * age / max(1, window))),
            "chain": min(100, len(chains.get(cid, [])) * 25),
            "sources": min(100, len({urlsplit(k).hostname for k in s["links"]}) * 25),
            "ready": 100 if a["ready"] else 0,
            "relationship": 100 if a["warm"] or s["already_client"] else 0,
            "value": 100 if fee and fee["band"] else None,
        }
        if cid in boost:
            parts["lookalike"] = 10
        rows.append(
            {
                "id": s["id"],
                "company_id": cid,
                "company": s["company"],
                "title": s["headline"],
                "kind": s["kind"],
                "country": s["country"],
                "warm": s["already_client"] or a["warm"],
                "score": min(100, priority(parts, weights) + parts.get("lookalike", 0)),
                "parts": parts,
                "links": s["links"],
                "band": (fee or {}).get("band"),
            }
        )
    ranked = sorted(rows, key=lambda x: -x["score"])
    top = []
    for row in ranked:
        k = "india" if row["country"].lower() == "india" else "international"
        if not row["warm"] and used[k] >= quota[k]:
            continue
        if not row["warm"]:
            used[k] += 1
        top.append(row)
        if len(top) >= limit:
            break
    return {"top": top, "ranked": ranked, "limit": limit, "weights": weights}


def account(db, u, cid):
    from growth import actor

    c = actor(db, u, cid)
    facts = dossiers.safe(db, cid)
    events = dossiers.timeline(db, c)
    return {
        "company": c["legal_name"],
        "directory": c["id"],
        "facts": facts,
        "timeline": events,
        "projects": projects.closest(
            db,
            " ".join(
                [c["industry"] or "", c["country"], *[v["title"] for v in events[:5]]]
            ),
        )[:3],
        "contacts": many(
            db,
            "SELECT t.id,t.full_name,t.title,t.source,e.status,e.verified FROM platform.contact t LEFT JOIN platform.contact_email e ON e.contact_id=t.id WHERE t.company_id=%s",
            cid,
        ),
        "services": many(
            db,
            "SELECT m.id,m.headline,s.result FROM tenant.service_match s JOIN platform.master_signal m ON s.signal_id=m.id WHERE m.company_id=%s ORDER BY s.created_at DESC",
            cid,
        ),
        "touches": many(
            db,
            """SELECT m.message_id AS reference,m.sent_at AS at,m.subject AS title,'Email' AS channel FROM tenant.mail_message m JOIN tenant.mail_sequence s ON s.id=m.sequence_id WHERE s.company_id=%s AND m.sent_at IS NOT NULL UNION ALL SELECT w.id::text,w.updated_at,w.title,w.kind FROM tenant.work_item w WHERE company_id=%s AND kind IN ('Call','Task') UNION ALL SELECT e.id::text,e.occurred_at,e.kind,'Partner' FROM tenant.partner_event e JOIN tenant.partner p ON e.partner_id=p.id WHERE p.company_id=%s ORDER BY at DESC""",
            cid,
            cid,
            cid,
        ),
        "actions": many(
            db,
            "SELECT id,kind,title,state,data FROM tenant.work_item WHERE company_id=%s AND kind IN ('Call','Task','Internal')",
            cid,
        ),
        "deals": many(
            db,
            "SELECT id,channel,stage,data->>'action' AS action,data->>'due' AS due FROM tenant.deal WHERE company_id=%s",
            cid,
        ),
    }


def action(db, u, d):
    op = d["op"]
    uid = u["id"]
    if op == "watch":
        from growth import actor

        c = actor(db, u, d["company"])
        owner = targets.claim(db, c["id"], uid)
        check(d["list"] in ["Targets", "Clients", "Partners"])
        save(
            db,
            "Watch",
            owner,
            c["legal_name"],
            {"list": d["list"], "domain": c["domain"]},
            code=str(c["id"]),
            cid=c["id"],
            replace=True,
        )
    elif op == "dismiss":
        r = get(db, u, d["id"], "Internal")
        needed(d, "reason")
        edit(db, r, "Reviewed", reason=d["reason"])
    elif op == "refresh":
        refresh(db)
    elif op == "move":
        manager(u)
        needed(d, "evidence")
        old = require(one(db, "SELECT * FROM platform.contact WHERE id=%s", d["old"]))
        new = require(one(db, "SELECT * FROM platform.contact WHERE id=%s", d["new"]))
        check(
            old["company_id"] != new["company_id"]
            and old["name_key"] == new["name_key"]
        )
        signal(
            db,
            targets.claim(db, new["company_id"], uid),
            new["company_id"],
            "Known contact moved · " + new["full_name"],
            "move/" + str(old["id"]) + str(new["id"]),
            previous=old["company_id"],
            evidence=d["evidence"],
            contact=new["id"],
        )
    elif op == "toggle":
        r = get(db, u, d["id"], "Watch")
        edit(db, r, "Paused" if r["state"] == "Open" else "Open")
    elif op == "source":
        allow(u["platform_admin"])
        r = get(db, u, d["id"], "Watch")
        c = require(
            one(db, "SELECT domain FROM platform.company WHERE id=%s", r["company_id"])
        )
        check(
            c["domain"]
            and d["path"] in ["newsroom", "press", "careers"]
            and d.get("terms") is True
        )
        url = "https://" + c["domain"] + "/" + d["path"]
        db.execute(
            """INSERT INTO platform.source(url,name,kind,priority,hours,status,next_fetch) VALUES(%s,%s,'HTML',3,24,'Active',now()) ON CONFLICT DO NOTHING""",
            (url, r["title"] + " · " + d["path"]),
        )
        db.execute(
            "INSERT INTO tenant.watch_source(company_id,source_id) SELECT %s,id FROM platform.source WHERE url=%s ON CONFLICT DO NOTHING",
            (r["company_id"], url),
        )
    elif op == "referral":
        r = get(db, u, d["id"], "Internal")
        check(r["data"].get("introduction"))
        needed(d, "company contact email")
        owner = targets.claim(db, d["company"], uid)
        p = sales.create(
            db,
            d["company"],
            owner,
            "Partner",
            str(r["id"]),
            d["email"],
            d["contact"],
            data={"partner": str(r["company_id"]), "source": r["data"]["introduction"]},
        )
        edit(db, r, "Reviewed", deal=p["id"])
    else:
        manager(u)
        if op == "chain":
            types = [v.strip() for v in d["types"].split(",")]
            check(
                2 <= len(types) <= 12
                and set(types) <= {x["name"] for x in engine.active(db)},
                "Use at least two active signal types.",
            )
            save(
                db,
                "Chain",
                uid,
                d["name"],
                {
                    "types": types,
                    "days": integer(d["days"]),
                    "ordered": bool(d.get("ordered")),
                },
                code=d["name"],
                replace=True,
            )
        elif op == "weights":
            weights = {k: integer(d[k], 0, 100) for k in WEIGHTS}
            check(sum(weights.values()) > 0)
            store(db, "weights", weights)
            store(db, "today_limit", integer(d["limit"], 1, 100))
        elif op == "interval":
            import work

            work.service(db, d["service"])
            store(
                db,
                "refresh_months",
                {
                    **config(db, "refresh_months", {}),
                    d["service"]: integer(d["months"], 1, 120),
                },
            )
        else:
            check(False)
