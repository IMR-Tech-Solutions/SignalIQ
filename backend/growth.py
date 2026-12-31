from math import isfinite
from uuid import UUID

import claims
import dossiers
import health
import relationships
import scorecard
from db import audit
from fastapi import Depends, HTTPException
from sales import (
    allow,
    check,
    config,
    day,
    log,
    many,
    one,
    record,
    require,
    save,
    store,
)
from work import today


def actor(db, u, cid):
    c = dossiers.directory(db, cid)
    allow(u["role"] != "Executive" or c["owner_id"] in (None, u["id"]))
    return c


def form(data, defaults):
    out = {}
    for key, default in defaults.items():
        value = data[key]
        if isinstance(default, bool):
            out[key] = value is True
        elif isinstance(default, str):
            out[key] = str(value).strip()[:100]
        else:
            n = float(value)
            check(isfinite(n) and 0 <= n <= 1e10)
            out[key] = n
    return out


def change(db, u, d, cache):
    op = d["op"]
    manager = u["role"] == "Manager"
    audit(db, u["id"], "Growth · " + op[:30])
    if op == "read" and manager:
        return relationships.read(d)
    if op == "import":
        return relationships.ingest(db, u, d)
    if op == "prepare":
        return relationships.prepare(db, u, d)
    if op == "correct":
        health.correct(db, u, d)
        return
    if op == "activity":
        check(
            d["kind"]
            in ["Call minutes", "Hours", "Videos", "Association contacts", "Expense"]
            and d["channel"] in scorecard.CHANNELS
            and day(d["day"]) <= today(db)
            and 0 < float(d["n"]) <= 1e9
            and d["note"].strip()
        )
        db.execute(
            "INSERT INTO tenant.activity(owner_id,kind,n,channel,day,note) VALUES(%s,%s,%s,%s,%s,%s)",
            (u["id"], d["kind"], d["n"], d["channel"], d["day"], d["note"]),
        )
        return
    if op in ["build", "fact", "resolve", "research", "brief"]:
        cid = UUID(d["company"])
        c = actor(db, u, cid)
        db.execute("SELECT id FROM platform.company WHERE id=%s FOR UPDATE", (cid,))
        if op == "build":
            dossiers.build(db, c)
        if op == "fact":
            dossiers.add(db, u, cid, d)
        if op == "research":
            return dossiers.research(db, u, c, d, cache)
        if op == "resolve":
            allow(manager or u["platform_admin"])
            r = require(
                next(
                    (v for v in dossiers.facts(db, cid) if str(v["id"]) == d["id"]),
                    None,
                )
            )
            if r["public"]:
                allow(u["platform_admin"])
                db.execute(
                    "UPDATE platform.public_finding SET status=CASE WHEN id=%s THEN 'Confirmed' ELSE 'Superseded' END WHERE company_id=%s AND field=%s",
                    (r["id"], cid, r["field"]),
                )
            else:
                check(
                    not any(
                        v["public"]
                        and v["field"] == r["field"]
                        and v["status"] != "Superseded"
                        and v["val"] != r["val"]
                        for v in dossiers.facts(db, cid)
                    ),
                    "A platform administrator must resolve the public source first.",
                )
            db.execute(
                "UPDATE tenant.finding SET status=CASE WHEN id=%s THEN 'Confirmed' ELSE 'Superseded' END WHERE company_id=%s AND field=%s",
                (r["id"], cid, r["field"]),
            )
        if op == "brief":
            checks = claims.statements(
                {"Call brief": d["text"]}, claims.evidence(db, cid)
            )
            check(checks)
            claims.record(db, u["id"], "Call brief", cid, checks)
            return {
                "message": "Clear"
                if all(r["ok"] for r in checks)
                else "Unsupported claim",
                "checks": checks,
            }
        return
    allow(manager or (u["role"] == "Admin" and op == "safety"))
    if op == "cost":
        p = record(db, u, UUID(d["id"]))
        check(0 <= float(d["cost"]) <= 1e10)
        p["data"]["cost"] = str(d["cost"])
        save(db, p)
        log(db, p, u["id"], "Cost", {"cost": d["cost"]})
    elif op == "safety":
        h = form(d, health.DEFAULT)
        check(
            all(v > 0 and (k == "threshold" or v.is_integer()) for k, v in h.items())
            and h["threshold"] <= 100
            and h["window"] <= 365
        )
        store(db, op, h)
    elif op == "settings":
        cfg = form(d, dossiers.DEFAULT)
        check(
            cfg["provider"] in ("OpenAI", "Claude")
            and min(cfg[k] for k in ("client", "active", "other")) >= 1
        )
        if cfg["ai"]:
            check(
                cfg["model"]
                and min(
                    cfg[k]
                    for k in ("input_rate", "output_rate", "spend", "monthlySpend")
                )
                > 0,
                "Set model, token rates and spending caps first.",
            )
        store(db, "research", cfg)
    elif op == "field":
        key = d["field"].strip()
        check(
            len(key.split(" / ")) == 2
            and all(x.strip() for x in key.split(" / "))
            and len(key) < 150
            and 0 < int(d["days"]) <= 3650
            and 0 < int(d["weight"]) <= 100
        )
        store(
            db,
            "fields",
            {
                **config(db, "fields", {}),
                key: {"days": int(d["days"]), "weight": int(d["weight"])},
            },
        )
    elif op == "goals":
        store(db, op, form(d, scorecard.PLAN))
        store(db, "weekly", form(d, scorecard.GOALS))
        owners = {k: d["owner" + k] for k in scorecard.GOALS}
        for uid in owners.values():
            if uid:
                require(
                    one(
                        db,
                        "SELECT id FROM tenant.member WHERE id=%s AND active AND role<>'Admin'",
                        uid,
                    )
                )
        store(db, "owners", owners)
    elif op == "baseline":
        check(
            d["channel"] in scorecard.CHANNELS
            and 0 <= int(d["positive"]) <= int(d["sent"])
            and int(d["sent"]) > 0
        )
        store(
            db,
            op,
            {
                **config(db, op, {"Signal": [200, 2]}),
                d["channel"]: [int(d["sent"]), int(d["positive"])],
            },
        )
    elif op == "question":
        import drafts

        check(drafts.question(d["question"]))
        store(db, "warm_question", d["question"])
    else:
        raise HTTPException(422)


def install(app, database, ready, cache):
    @app.get("/api/growth/export/{cid}/{fmt}")
    def download(cid: UUID, fmt: str, db=Depends(database), u=Depends(ready)):
        return dossiers.export(dossiers.view(db, actor(db, u, cid)), fmt)

    @app.get("/api/growth/{tab}")
    def index(
        tab: str,
        company: UUID | None = None,
        q: str = "",
        days: int = 30,
        db=Depends(database),
        u=Depends(ready),
    ):
        manager = u["role"] != "Executive"
        result = {
            "companies": many(
                db,
                "SELECT c.id,c.legal_name AS name FROM platform.company c LEFT JOIN tenant.account a ON c.id=a.company_id WHERE %s OR a.owner_id IS NULL OR a.owner_id=%s ORDER BY c.legal_name",
                manager,
                u["id"],
            ),
            "members": many(
                db, "SELECT id,name FROM tenant.member WHERE active AND role<>'Admin'"
            ),
            "services": many(
                db,
                "SELECT id,title AS name FROM tenant.profile_entry WHERE active AND section='Services'",
            ),
        }
        if tab == "relationships":
            result.update(relationships.listing(db, u))
        elif tab == "health":
            result.update(health.view(db, u))
        elif tab == "claims":
            result.update(
                rows=many(
                    db,
                    "SELECT * FROM tenant.claim_review WHERE owner_id=%s OR %s ORDER BY at DESC LIMIT 200",
                    u["id"],
                    manager,
                )
            )
        elif tab == "dossiers":
            result.update(
                settings=dossiers.settings(db),
                alerts=many(
                    db,
                    "SELECT f.id,f.company_id,c.legal_name,f.field,f.val,f.at FROM (SELECT id,company_id,field,val,at,material,status FROM tenant.finding UNION ALL SELECT id,company_id,field,val,at,material,status FROM platform.public_finding) f JOIN platform.company c ON c.id=f.company_id LEFT JOIN tenant.account a ON a.company_id=c.id WHERE material AND status='Confirmed' AND (%s OR a.owner_id=%s) ORDER BY at DESC LIMIT 50",
                    manager,
                    u["id"],
                ),
            )
            if company:
                result.update(dossiers.view(db, actor(db, u, company), q))
        elif tab == "scorecard":
            check(days in (30, 60, 90))
            result.update(scorecard.view(db, u, days))
        else:
            raise HTTPException(404)
        return result

    @app.post("/api/growth")
    def mutate(d: dict, db=Depends(database), u=Depends(ready)):
        try:
            return change(db, u, d, cache) or {"message": "Saved"}
        except (
            ValueError,
            TypeError,
            AttributeError,
            KeyError,
            IndexError,
            OverflowError,
        ) as e:
            raise HTTPException(422, "Check fields, amounts and dates.") from e
