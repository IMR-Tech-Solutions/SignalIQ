"""Platform Admin Knowledge Centre and workspace manager notifications."""

from datetime import date
from typing import Literal
from uuid import UUID

import screening
from db import audit
from fastapi import Depends, HTTPException
from fetcher import Failed, Manual, item, normalize
from ingestion import first, store
from master import Data
from pydantic import Field


class Intake(Data):
    urls: list[str] = Field(min_length=1, max_length=500)
    once: bool = False


class Config(Data):
    name: str = Field(max_length=160)
    hours: Literal[1, 6, 24, 168] = 24
    priority: int = Field(3, ge=1, le=5)
    group_name: str | None = None
    tags: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    geographies: list[str] = Field(default_factory=list)
    signal_types: list[str] = Field(default_factory=list)
    partner: bool = False


class Bulk(Data):
    ids: list[UUID] = Field(min_length=1, max_length=500)
    action: Literal["Pause", "Resume", "Fetch now", "Retag", "Frequency"]
    tags: list[str] = Field(default_factory=list)
    hours: Literal[1, 6, 24, 168] | None = None


class Paste(Data):
    title: str
    body: str = Field(min_length=1, max_length=500000)
    published: date | None = None
    language: str | None = None


class Policy(Data):
    days: int = Field(ge=1, le=3650)


def enqueue(db, url, purpose, actor, sid=None):
    return first(
        db,
        """INSERT INTO platform.read_job(url,source_id,purpose,actor)
           VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
        url,
        sid,
        purpose,
        str(actor),
    )


def group(db, cfg):
    if cfg.group_name:
        db.execute(
            "INSERT INTO platform.source_group VALUES(%s) ON CONFLICT DO NOTHING",
            (cfg.group_name,),
        )


def confirm(db, uid, cfg):
    job = first(
        db,
        """SELECT * FROM platform.read_job WHERE id=%s AND purpose='Preview'
          AND state IN ('Ready','Manual only') AND finished_at>now()-interval '24 hours' FOR UPDATE""",
        uid,
    )
    if not job:
        raise HTTPException(409, "Preview unavailable. Test this URL again.")
    group(db, cfg)
    payload = job["preview"]
    manual = job["state"] == "Manual only"
    row = first(
        db,
        """INSERT INTO platform.source(url,name,kind,group_name,tags,industries,geographies,signal_types,
        partner,priority,hours,status,last_success,next_fetch,etag,modified,item_count,last_error)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,CASE WHEN %s THEN NULL ELSE now() END,
        now()+%s*interval '1 hour',%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
        job["url"],
        cfg.name,
        job["kind"],
        cfg.group_name,
        cfg.tags,
        cfg.industries,
        cfg.geographies,
        cfg.signal_types,
        cfg.partner,
        cfg.priority,
        cfg.hours,
        "Manual only" if manual else "Active",
        manual,
        cfg.hours,
        payload.get("etag"),
        payload.get("modified"),
        len(payload["items"]),
        job["problem"],
    )
    if not row:
        raise HTTPException(409, "This URL is already registered.")
    sid = row["id"]
    added = store(db, sid, payload["items"])
    db.execute(
        "UPDATE platform.read_job SET source_id=%s,preview=NULL,state='Saved' WHERE id=%s",
        (sid, uid),
    )
    db.execute(
        "UPDATE platform.fetch_log SET source_id=%s,added=%s WHERE job_id=%s",
        (sid, added, uid),
    )
    return {"id": sid, "message": f"Source saved · {added} new items"}


def bulk(db, d, actor):
    count = 0
    if d.action == "Frequency" and not d.hours:
        raise HTTPException(422, "Choose a frequency.")
    rows = db.execute(
        "SELECT id,status,url FROM platform.source WHERE id=ANY(%s) ORDER BY id FOR UPDATE",
        (d.ids,),
    ).fetchall()
    for s in rows:
        sid = s["id"]
        if s["status"] == "Manual only" and d.action not in ("Retag", "Frequency"):
            continue
        if d.action == "Fetch now":
            if not enqueue(db, s["url"], d.action, actor, sid):
                continue
        elif d.action == "Pause":
            db.execute("UPDATE platform.source SET status='Paused' WHERE id=%s", (sid,))
        elif d.action == "Resume":
            db.execute(
                "UPDATE platform.source SET status='Active',failures=0,next_fetch=now() WHERE id=%s",
                (sid,),
            )
        elif d.action == "Retag":
            db.execute("UPDATE platform.source SET tags=%s WHERE id=%s", (d.tags, sid))
        else:
            db.execute(
                "UPDATE platform.source SET hours=%s,next_fetch=now()+%s*interval '1 hour' WHERE id=%s",
                (d.hours, d.hours, sid),
            )
        count += 1
    return {"message": f"{d.action} · {count} of {len(d.ids)} sources updated"}


def classification_preview(db, uid, items):
    return {
        "items": [{**r, "body": r["body"][:480]} for r in items[:5]],
        "signals": db.execute(
            """SELECT i.position,i.state,i.results,i.note FROM platform.screen_item i
       JOIN platform.screening r ON i.run_id=r.id WHERE r.job_id=%s ORDER BY i.position""",
            (uid,),
        ).fetchall(),
    }


def install(app, database, ready):
    def admin(user=Depends(ready), db=Depends(database)):
        if not user["platform_admin"]:
            raise HTTPException(403, "Platform Admin required.")
        audit(db, user["id"], "Maintain Knowledge Centre")
        return db

    @app.get("/api/knowledge/notices")
    def alerts(user=Depends(ready), db=Depends(database)):
        if user["role"] not in ("Manager", "Admin"):
            raise HTTPException(403)
        return db.execute(
            """SELECT id,message,created_at FROM tenant.source_notice
         WHERE member_id=%s AND read_at IS NULL ORDER BY created_at DESC LIMIT 50""",
            (user["id"],),
        ).fetchall()

    @app.post("/api/knowledge/notices/{uid}")
    def dismiss(uid: UUID, user=Depends(ready), db=Depends(database)):
        audit(db, user["id"], "Acknowledge source failure")
        db.execute(
            "UPDATE tenant.source_notice SET read_at=now() WHERE id=%s AND member_id=%s",
            (uid, user["id"]),
        )
        return {"ok": True}

    @app.post("/api/knowledge/intake")
    def intake(d: Intake, db=Depends(admin), user=Depends(ready)):
        output = []
        for raw in d.urls:
            try:
                url = normalize(raw)
            except ValueError as e:
                output.append({"url": raw, "error": str(e)})
                continue
            record = first(
                db,
                """SELECT 1 FROM platform.source WHERE url=%s UNION ALL
               SELECT 1 FROM platform.read_job WHERE url=%s AND purpose='Preview' AND state IN ('Ready','Manual only')""",
                url,
                url,
            )
            if record:
                output.append(
                    {"url": url, "error": "Already saved or awaiting confirmation."}
                )
                continue
            job = enqueue(db, url, "Once" if d.once else "Preview", user["id"])
            output.append({"url": url, **(job or {"error": "Already queued."})})
        return {"results": output}

    @app.get("/api/knowledge/summary")
    def summary(db=Depends(admin)):
        r = first(
            db,
            """SELECT count(*) AS total,count(*) FILTER(WHERE status='Active') AS active,
         count(*) FILTER(WHERE status='Paused') AS paused,count(*) FILTER(WHERE status='Failing') AS failing,
         count(*) FILTER(WHERE status='Manual only') AS manual,
         count(*) FILTER(WHERE status='Manual only' AND (last_manual IS NULL OR last_manual<=now()-interval '7 days')) AS due
         FROM platform.source""",
        )
        r.update(
            first(
                db,
                """SELECT count(*) FILTER(WHERE state IN ('Queued','Reading')) AS pending,
         count(*) FILTER(WHERE purpose='Preview' AND state IN ('Ready','Manual only')) AS ready FROM platform.read_job""",
            )
        )
        r["today"] = first(
            db,
            """SELECT coalesce(sum(added),0) AS n FROM platform.fetch_log
            WHERE at>=date_trunc('day',now())""",
        )["n"]
        r["retention"] = first(db, "SELECT retention_days FROM platform.fetch_policy")[
            "retention_days"
        ]
        r["types"] = [v["name"] for v in screening.active(db)]
        r["signals_today"] = (
            db.execute("""SELECT m.kind,count(*) AS count FROM platform.master_signal m
          WHERE (SELECT min(added_at) FROM platform.signal_source WHERE signal_id=m.id)>=current_date GROUP BY m.kind ORDER BY m.kind""").fetchall()
        )
        r["merges_today"] = first(
            db,
            """SELECT count(*) AS n FROM platform.signal_source l WHERE added_at>=current_date AND
          EXISTS(SELECT FROM platform.signal_source x WHERE x.signal_id=l.signal_id AND x.added_at<l.added_at)""",
        )["n"]
        r["groups"] = [
            x["name"]
            for x in db.execute("SELECT name FROM platform.source_group ORDER BY name")
        ]
        return r

    @app.get("/api/knowledge/list/{tab}")
    def page(
        tab: Literal["sources", "queue", "raw", "log", "manual"],
        q: str = "",
        status: str = "",
        offset: int = 0,
        db=Depends(admin),
    ):
        queries = {
            "sources": (
                "SELECT * FROM platform.source",
                "name,url,group_name,array_to_string(tags,','),kind",
                "priority DESC,name,id",
            ),
            "manual": (
                """SELECT *,last_manual IS NULL OR last_manual<=now()-interval '7 days' AS due FROM platform.source WHERE status='Manual only'""",
                "name,url,group_name",
                "last_manual NULLS FIRST,id",
            ),
            "queue": (
                """SELECT j.id,j.url,j.state AS status,j.purpose,j.created_at,j.kind,j.problem,l.found,l.added
            FROM platform.read_job j LEFT JOIN platform.fetch_log l ON l.job_id=j.id WHERE j.purpose IN ('Preview','Once')""",
                "url,kind",
                "(status IN ('Ready','Manual only','Reading','Queued')) DESC,created_at DESC,id",
            ),
            "raw": (
                """SELECT r.id,r.title,r.published,r.fetched_at,r.language,left(r.body,200) AS excerpt,
            (SELECT string_agg(DISTINCT url,' ') FROM platform.item_origin WHERE item_id=r.id) AS url
            FROM platform.raw_item r""",
                "title,url,excerpt",
                "fetched_at DESC,id",
            ),
            "log": (
                """SELECT id,source_id,url,purpose,at,method,http_status,found,added,error,jsonb_array_length(requests) AS requests
             FROM platform.fetch_log""",
                "url,purpose,method,error",
                "at DESC,id",
            ),
        }
        query, fields, order = queries[tab]
        where = [f"strpos(lower(concat_ws(' ',{fields})),lower(%s))>0"]
        args = [q.strip()]
        if status and tab in ("sources", "queue"):
            where.append("status=%s")
            args.append(status)
        rows = db.execute(
            f"""SELECT t.*,count(*) OVER() AS total_count FROM ({query}) t
          WHERE {" AND ".join(where)} ORDER BY {order} LIMIT 30 OFFSET %s""",
            (*args, max(0, offset)),
        ).fetchall()
        return {"rows": rows, "total": rows[0]["total_count"] if rows else 0}

    @app.get("/api/knowledge/preview/{uid}")
    def preview(uid: UUID, db=Depends(admin)):
        row = first(db, "SELECT preview,offers FROM platform.read_job WHERE id=%s", uid)
        if not row or not row["preview"]:
            raise HTTPException(404, "Test this URL again.")
        return {
            "offers": row["offers"],
            **classification_preview(db, uid, row["preview"]["items"]),
        }

    @app.post("/api/knowledge/confirm/{uid}")
    def register(uid: UUID, d: Config, db=Depends(admin)):
        return confirm(db, uid, d)

    @app.post("/api/knowledge/discard/{uid}")
    def discard(uid: UUID, db=Depends(admin)):
        db.execute(
            """UPDATE platform.read_job SET state='Cancelled',preview=NULL,offers=NULL
          WHERE id=%s AND purpose='Preview' AND state IN ('Ready','Manual only','Queued')""",
            (uid,),
        )
        return {"message": "Preview discarded"}

    @app.patch("/api/knowledge/source/{uid}")
    def edit(uid: UUID, d: Config, db=Depends(admin)):
        group(db, d)
        changed = db.execute(
            """UPDATE platform.source SET name=%s,hours=%s,priority=%s,group_name=%s,
         tags=%s,industries=%s,geographies=%s,signal_types=%s,partner=%s,
         next_fetch=CASE WHEN hours=%s THEN next_fetch ELSE now()+%s*interval '1 hour' END WHERE id=%s""",
            (
                d.name,
                d.hours,
                d.priority,
                d.group_name,
                d.tags,
                d.industries,
                d.geographies,
                d.signal_types,
                d.partner,
                d.hours,
                d.hours,
                uid,
            ),
        )
        if not changed.rowcount:
            raise HTTPException(404)
        return {"message": "Source updated"}

    @app.post("/api/knowledge/bulk")
    def control(d: Bulk, db=Depends(admin), user=Depends(ready)):
        return bulk(db, d, user["id"])

    @app.post("/api/knowledge/manual/{uid}")
    def manual(uid: UUID, d: Paste, db=Depends(admin)):
        s = first(
            db,
            "SELECT * FROM platform.source WHERE id=%s AND status='Manual only' FOR UPDATE",
            uid,
        )
        if not s:
            raise HTTPException(404, "Manual source not found.")
        try:
            article = item(s["url"], d.title, d.body, d.published, d.language)
        except (Failed, Manual) as e:
            raise HTTPException(422, str(e)) from None
        added = store(db, uid, [article])
        db.execute(
            "UPDATE platform.source SET last_manual=now(),last_success=now(),item_count=item_count+1 WHERE id=%s",
            (uid,),
        )
        db.execute(
            """INSERT INTO platform.fetch_log(source_id,url,purpose,method,found,added) VALUES(%s,%s,'Manual','Paste',1,%s)""",
            (uid, s["url"], added),
        )
        return {
            "message": "Item saved" if added else "Already stored · checklist updated"
        }

    @app.get("/api/knowledge/raw/{uid}")
    def raw(uid: UUID, db=Depends(admin)):
        record = first(db, "SELECT * FROM platform.raw_item WHERE id=%s", uid)
        if not record:
            raise HTTPException(404, "Item expired.")
        record["origins"] = db.execute(
            """SELECT o.url,s.name,o.fetched_at FROM platform.item_origin o
            LEFT JOIN platform.source s ON s.id=o.source_id WHERE item_id=%s""",
            (uid,),
        ).fetchall()
        return record

    @app.get("/api/knowledge/log/{uid}")
    def log_detail(uid: UUID, db=Depends(admin)):
        return first(db, "SELECT requests FROM platform.fetch_log WHERE id=%s", uid)

    @app.patch("/api/knowledge/retention")
    def retention(d: Policy, db=Depends(admin)):
        db.execute("UPDATE platform.fetch_policy SET retention_days=%s", (d.days,))
        return {"message": "Retention updated"}
