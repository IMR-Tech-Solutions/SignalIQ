"""One relationship owner and data-driven prospecting preferences."""

from uuid import UUID

from sales import allow, check, config, many, one, require, store

DEFAULT = [
    (
        "Real estate developers",
        "Owner, Promoter, MD",
        "Location and project feasibility",
        "Real estate developer",
    ),
    (
        "Manufacturing companies",
        "CEO, MD, Strategy Head",
        "Market and capacity expansion",
        "Manufacturing",
    ),
    (
        "Hospital chains",
        "CEO, COO, Expansion Head",
        "Location and demand feasibility",
        "Hospital chain",
    ),
    (
        "Retail chains",
        "Founder, Expansion Director",
        "Location and expansion strategy",
        "Retail chain",
    ),
    (
        "Private equity firms",
        "Investment Director, Partner",
        "Commercial due diligence",
        "Private equity",
    ),
    (
        "International consulting firms",
        "Managing Partner, Director",
        "Research outsourcing / consulting",
        "International consulting",
    ),
    (
        "Funded startups",
        "Founder, CEO, Strategy Head",
        "Market validation and growth",
        "Funded startup",
    ),
    ("Hospitality", "", "", "Hospitality"),
]
SEED = [
    {
        "id": str(i),
        "name": n,
        "roles": r,
        "offer": o,
        "match": k,
        "excluded": i == 7,
        "geo": "",
        "service": "",
    }
    for i, (n, r, o, k) in enumerate(DEFAULT)
]
FOCUS = {"Feasibility": 50, "Commercial due diligence": 30, "Primary research": 20}


def claim(db, cid, uid):
    db.execute(
        "INSERT INTO tenant.account(company_id,owner_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",
        (cid, uid),
    )
    return one(
        db, "SELECT owner_id FROM tenant.account WHERE company_id=%s FOR UPDATE", cid
    )["owner_id"]


def resolve(c, segments):
    text = " ".join(filter(None, [c["industry"], c["sub_industry"]])).lower()
    hits = []
    for s in segments:
        if s["geo"] and c["country"].lower() not in [
            x.strip().lower() for x in s["geo"].split(",")
        ]:
            continue
        if c["segment"] == s["id"] or (
            s["match"]
            and s["match"].lower() in text
            and (not c["segment"] or s["excluded"])
        ):
            hits.append(s)
    return max(hits, key=lambda r: r["excluded"], default={})


BASE = """SELECT c.id,c.legal_name AS name,c.industry,c.sub_industry,c.country,a.owner_id,a.segment FROM platform.company c LEFT JOIN tenant.account a ON a.company_id=c.id"""


def segment(db, cid):
    return resolve(
        require(one(db, BASE + " WHERE c.id=%s", cid)), config(db, "segments", SEED)
    )


def can_send(db, cid, uid):
    owner = one(
        db, "SELECT owner_id FROM tenant.account WHERE company_id=%s FOR SHARE", cid
    )
    return owner and owner["owner_id"] == uid and not segment(db, cid).get("excluded")


def accounts_for(db, segments):
    accounts = many(db, BASE + " ORDER BY c.legal_name")
    for c in accounts:
        hit = resolve(c, segments)
        c["target"] = hit.get("name")
        c["excluded"] = hit.get("excluded", False)
    return accounts


def summary(db, u):
    segments = config(db, "segments", SEED)
    return {
        "accounts": accounts_for(db, segments),
        "segments": segments,
        "focus": config(db, "focus", FOCUS),
        "lines": config(db, "lines", {}),
        "actual": many(
            db,
            """SELECT d.content->>'service_id' AS service,count(*) AS n FROM tenant.mail_sequence s JOIN tenant.email_draft d USING(workspace_id,signal_id,version) WHERE s.first_sent>=date_trunc('month',now()) GROUP BY 1""",
        ),
    }


def edit(db, u, d):
    allow(u["role"] == "Manager")
    db.execute("SELECT pg_advisory_xact_lock(14001)")
    if "owner" in d:
        cid = UUID(d["company"])
        uid = UUID(d["owner"])
        require(
            one(
                db,
                "SELECT id FROM tenant.member WHERE id=%s AND active AND role<>'Admin'",
                uid,
            )
        )
        seg = d["segment"] or None
        check(not seg or any(s["id"] == seg for s in config(db, "segments", SEED)))
        claim(db, cid, uid)
        db.execute(
            "UPDATE tenant.account SET owner_id=%s,segment=%s WHERE company_id=%s",
            (uid, seg, cid),
        )
        db.execute(
            "UPDATE tenant.partner SET owner_id=%s,version=version+1 WHERE company_id=%s",
            (uid, cid),
        )
        db.execute(
            """UPDATE tenant.workspace_signal SET owner_id=%s,version=version+1 WHERE original_signal IN(SELECT id FROM platform.master_signal WHERE company_id=%s) OR partner_id IN(SELECT id FROM tenant.partner WHERE company_id=%s) OR relationship_id IN(SELECT id FROM tenant.relationship WHERE company_id=%s)""",
            (uid, cid, cid, cid),
        )
        db.execute(
            "UPDATE tenant.deal SET owner_id=%s,version=version+1 WHERE company_id=%s AND stage='Nurture'",
            (uid, cid),
        )
    elif "focus" in d:
        focus = {k: int(d["focus"][k]) for k in FOCUS}
        check(
            min(focus.values()) >= 0 and sum(focus.values()) == 100,
            "Focus must total 100%.",
        )
        check(all(x in FOCUS or x == "" for x in d["lines"].values()))
        store(db, "lines", d["lines"])
        store(db, "focus", focus)
    else:
        segments = config(db, "segments", SEED)
        s = require(next((x for x in segments if x["id"] == d["segment"]), None))
        if d.get("service"):
            require(
                one(
                    db,
                    "SELECT id FROM tenant.profile_entry WHERE id=%s AND section='Services' AND active",
                    UUID(d["service"]),
                )
            )
        for k in ["roles", "match", "name", "offer", "geo", "service"]:
            s[k] = d[k].strip()
        s["excluded"] = bool(d.get("excluded"))
        check(s["name"] and (s["excluded"] or s["roles"]))
        store(db, "segments", segments)
    return {}
