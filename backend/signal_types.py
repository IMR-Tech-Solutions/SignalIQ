from decimal import Decimal
from typing import Literal
from uuid import UUID

import llm
import screening
from db import audit
from fastapi import Depends, HTTPException
from master import Data, conflict, one, require
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator


class Custom(Data):
    name: str = Field(max_length=80)
    type: Literal["Text", "Number", "Date", "Boolean"]
    required: bool = False


class Definition(Data):
    name: str = Field(max_length=140)
    definition: str
    include: str
    exclude: str
    keywords: list[str] = Field(min_length=1, max_length=100)
    positive: list[str] = Field(min_length=1)
    negative: list[str] = Field(min_length=1)
    fields: list[Custom] = Field(max_length=40)
    freshness: int = Field(ge=1, le=36500)
    roles: list[str] = Field(min_length=1)
    why: str

    @model_validator(mode="after")
    def distinct(self):
        if len({f.name.casefold() for f in self.fields}) != len(self.fields):
            raise ValueError("Repeated field")
        return self


class Draft(Data):
    definition: Definition
    type_id: UUID | None = None
    base: int = 0


class Operation(Data):
    action: Literal["Publish", "Retire", "Enable", "Disable", "Test", "Backfill"]
    days: int | None = Field(None, ge=1, le=3650)


class Feedback(Data):
    verdict: Literal["Not a real signal", "Wrong type"]
    reason: str


class Settings(Data):
    provider: Literal["Claude", "OpenAI"]
    enabled: bool
    model: str | None = Field(None, max_length=180)
    input_rate: Decimal | None = Field(None, ge=0, le=100000)
    output_rate: Decimal | None = Field(None, ge=0, le=100000)


def install(app, database, ready):
    def manager(db=Depends(database), user=Depends(ready)):
        if user["role"] not in ("Manager", "Admin"):
            raise HTTPException(403)
        audit(db, user["id"], "Manage signal types")
        return db

    def admin(db=Depends(manager), user=Depends(ready)):
        if not user["platform_admin"]:
            raise HTTPException(403)
        return db

    @app.get("/api/types/settings")
    def settings(db=Depends(admin)):
        row = one(
            db,
            "SELECT provider,model,enabled,input_rate,output_rate,approved_at FROM platform.classifier",
        )
        row["available"] = {p: llm.configured(p) for p in ("Claude", "OpenAI")}
        row.update(
            one(
                db,
                """SELECT count(*) AS calls,count(*) FILTER(WHERE cost IS NULL) AS unpriced,coalesce(sum(cost),0) AS spend
            FROM platform.model_call WHERE created_at>=date_trunc('month',now())""",
            )
        )
        return row

    @app.patch("/api/types/settings")
    def configure(d: Settings, db=Depends(admin), user=Depends(ready)):
        if d.enabled and (not d.model or not llm.configured(d.provider)):
            conflict(
                "Set the provider credentials in the deployment environment and enter a model first."
            )
        audit(
            db,
            user["id"],
            "Authorize model calls" if d.enabled else "Disable model calls",
        )
        db.execute(
            """UPDATE platform.classifier SET provider=%s,model=%s,enabled=%s,input_rate=%s,output_rate=%s,
           approved_by=%s,approved_at=CASE WHEN %s THEN now() END""",
            (
                d.provider,
                d.model,
                d.enabled,
                d.input_rate,
                d.output_rate,
                user["id"] if d.enabled else None,
                d.enabled,
            ),
        )
        if d.enabled:
            db.execute(
                "UPDATE platform.screen_item SET state='Queued',next_at=now(),note=NULL WHERE state='Waiting'"
            )
        return {"message": "Classifier settings saved"}

    @app.get("/api/types/library")
    def library(db=Depends(manager)):
        return {
            "types": db.execute("""SELECT v.*,t.name,t.live,t.retired,coalesce(s.enabled,true) AS enabled,
            (SELECT count(*) FROM platform.type_feedback f WHERE lower(f.kind)=lower(t.name)) AS feedback
            FROM platform.signal_type t JOIN LATERAL(SELECT * FROM platform.type_version v WHERE v.type_id=t.id ORDER BY version DESC LIMIT 1) v ON true
            LEFT JOIN tenant.type_switch s ON s.type_id=t.id ORDER BY t.retired,t.name""").fetchall(),
            "classifier": one(
                db, "SELECT enabled,provider,model FROM platform.classifier"
            ),
            "items": one(db, "SELECT count(*) AS n FROM platform.raw_item")["n"],
        }

    @app.get("/api/types/history/{uid}")
    def history(uid: UUID, db=Depends(manager)):
        r = require(one(db, "SELECT * FROM platform.signal_type WHERE id=%s", uid))
        return {
            "versions": db.execute(
                "SELECT * FROM platform.type_version WHERE type_id=%s ORDER BY version DESC",
                (uid,),
            ).fetchall(),
            "feedback": db.execute(
                """SELECT f.*,s.headline FROM platform.type_feedback f JOIN platform.master_signal s ON s.id=f.signal_id
          WHERE lower(f.kind)=lower(%s) ORDER BY f.created_at DESC""",
                (r["name"],),
            ).fetchall(),
        }

    @app.post("/api/types/draft")
    def draft(d: Draft, db=Depends(manager)):
        db.execute("SELECT pg_advisory_xact_lock(342172)")
        name = d.definition.name
        if one(
            db,
            "SELECT id FROM platform.signal_type WHERE lower(name)=lower(%s) AND id IS DISTINCT FROM %s",
            name,
            d.type_id,
        ):
            conflict("That type name is in use.")
        if d.type_id:
            r = require(
                one(
                    db,
                    "SELECT * FROM platform.signal_type WHERE id=%s FOR UPDATE",
                    d.type_id,
                )
            )
            if r["live"] and r["name"] != name:
                conflict(
                    "Published names are stable. Create a new type to change the name."
                )
            latest = one(
                db,
                "SELECT max(version) AS v FROM platform.type_version WHERE type_id=%s",
                d.type_id,
            )["v"]
            if d.base != latest:
                conflict("A newer version exists. Reload before editing.")
            db.execute(
                "UPDATE platform.signal_type SET name=%s WHERE id=%s", (name, d.type_id)
            )
            uid = d.type_id
        else:
            uid = one(
                db,
                "INSERT INTO platform.signal_type(name) VALUES(%s) RETURNING id",
                name,
            )["id"]
            latest = 0
        return one(
            db,
            "INSERT INTO platform.type_version(type_id,version,definition) VALUES(%s,%s,%s) RETURNING *",
            uid,
            latest + 1,
            Jsonb(d.definition.model_dump()),
        )

    @app.post("/api/types/action/{vid}")
    def action(vid: UUID, d: Operation, db=Depends(manager), user=Depends(ready)):
        db.execute("SELECT pg_advisory_xact_lock(342172)")
        v = require(
            one(
                db,
                """SELECT v.*,t.live,t.retired,t.name FROM platform.type_version v JOIN platform.signal_type t ON t.id=v.type_id WHERE v.id=%s FOR UPDATE OF t""",
                vid,
            )
        )
        uid = v["type_id"]
        latest = one(
            db,
            "SELECT max(version) AS v FROM platform.type_version WHERE type_id=%s",
            uid,
        )["v"]
        audit(db, user["id"], d.action + " " + v["name"])
        if d.action == "Test" or d.action == "Backfill":
            if d.action == "Backfill" and (
                not d.days or not any(r["id"] == vid for r in screening.active(db))
            ):
                conflict("Select an active version and a lookback period.")
            return {
                "run": screening.batch(
                    db, v, user["id"], d.days if d.action == "Backfill" else None
                )
            }
        if latest != v["version"]:
            conflict("Reload the latest version.")
        if d.action == "Publish":
            if v["published_at"] and not v["retired"]:
                conflict("Already active.")
            db.execute(
                "UPDATE platform.type_version SET published_at=coalesce(published_at,now()) WHERE id=%s",
                (vid,),
            )
            db.execute(
                "UPDATE platform.signal_type SET live=%s,retired=false WHERE id=%s",
                (v["version"], uid),
            )
            existing = one(
                db,
                "SELECT kind FROM platform.signal_window WHERE lower(kind)=lower(%s)",
                v["name"],
            )
            db.execute(
                """INSERT INTO platform.signal_window(kind,freshness) VALUES(%s,%s)
                ON CONFLICT(kind) DO UPDATE SET freshness=excluded.freshness""",
                (
                    existing["kind"] if existing else v["name"],
                    v["definition"]["freshness"],
                ),
            )
        elif d.action == "Retire":
            db.execute(
                "UPDATE platform.signal_type SET retired=true WHERE id=%s", (uid,)
            )
        else:
            db.execute(
                """INSERT INTO tenant.type_switch(type_id,enabled) VALUES(%s,%s) ON CONFLICT(workspace_id,type_id)
               DO UPDATE SET enabled=excluded.enabled""",
                (uid, d.action == "Enable"),
            )
        return {
            "message": {
                "Retire": "Type retired",
                "Publish": "Version published",
                "Disable": "Disabled for this workspace",
                "Enable": "Enabled for this workspace",
            }[d.action]
        }

    @app.post("/api/types/feedback/{uid}")
    def feedback(uid: UUID, d: Feedback, user=Depends(ready), db=Depends(database)):
        s = require(one(db, "SELECT kind FROM platform.master_signal WHERE id=%s", uid))
        audit(db, user["id"], "Signal feedback")
        db.execute(
            "INSERT INTO platform.type_feedback(signal_id,kind,verdict,reason) VALUES(%s,%s,%s,%s)",
            (uid, s["kind"], d.verdict, d.reason),
        )
        return {"message": "Feedback saved as a negative example"}

    @app.get("/api/types/runs")
    def runs(db=Depends(manager)):
        return db.execute("""SELECT r.*,v.definition->>'name' AS name,v.version,x.* FROM
          (SELECT * FROM platform.screening ORDER BY created_at DESC LIMIT 75) r
          JOIN platform.type_version v ON v.id=r.versions[1] CROSS JOIN LATERAL (
            SELECT count(*) AS total,count(*) FILTER(WHERE state='Done') AS done,
            count(*) FILTER(WHERE state='Waiting') AS waiting,count(*) FILTER(WHERE state='Failed') AS failed,
            count(*) FILTER(WHERE state='Queued') AS queued,coalesce(sum(jsonb_array_length(results)),0) AS matches
            FROM platform.screen_item WHERE run_id=r.id) x ORDER BY r.created_at DESC""").fetchall()

    @app.get("/api/types/run/{uid}")
    def details(uid: UUID, offset: int = 0, db=Depends(manager)):
        return db.execute(
            """SELECT i.*,count(*) OVER() AS total FROM platform.screen_item i WHERE run_id=%s
          ORDER BY jsonb_array_length(results) DESC,i.state,i.id LIMIT 200 OFFSET %s""",
            (uid, max(0, offset)),
        ).fetchall()

    @app.post("/api/types/retry/{uid}")
    def retry(uid: UUID, db=Depends(manager)):
        db.execute(
            """UPDATE platform.screen_item SET state='Queued',attempts=0,note=NULL,next_at=now(),finished_at=NULL
           WHERE state IN ('Failed','Waiting') AND run_id=%s""",
            (uid,),
        )
        return {"message": "Retry queued"}
