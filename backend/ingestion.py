"""Durable import queue, acquisition ledger and item retention for Knowledge Centre."""

import logging
from uuid import uuid4

from db import audit, connection, scope
from fetcher import Failed, Manual, Reader
from psycopg.types.json import Jsonb
from screening import schedule

log = logging.getLogger(__name__)


def first(db, query, *args):
    return db.execute(query, args).fetchone()


def store(db, sid, rows):
    # Consistent lock order when two feeds contain overlapping articles.
    added = 0
    new = []
    for row in sorted(rows, key=lambda x: x["content_hash"]):
        rec = first(
            db,
            """INSERT INTO platform.raw_item(content_hash,title,body,language,published)
         VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id""",
            row["content_hash"],
            row["title"],
            row["body"],
            row["language"],
            row["published"],
        )
        if rec:
            added += 1
        else:
            rec = first(
                db,
                "SELECT id FROM platform.raw_item WHERE content_hash=%s",
                row["content_hash"],
            )
        origin = db.execute(
            """INSERT INTO platform.item_origin(item_id,source_id,url)
        VALUES(%s,%s,%s) ON CONFLICT DO NOTHING""",
            (rec["id"], sid, row["url"]),
        )
        if origin.rowcount:
            new.append(dict(row, id=rec["id"]))
    schedule(db, new, sid)
    return added


def plan(db):
    audit(db, "scheduler", "Queue due Knowledge Centre sources")
    # The partial unique index prevents overlap between a scheduled run and Fetch now.
    db.execute("""INSERT INTO platform.read_job(url,source_id,purpose,actor)
      SELECT url,id,'Scheduled','scheduler' FROM platform.source s
      WHERE status IN ('Active','Failing') AND next_fetch<=now()
      AND NOT EXISTS (SELECT FROM platform.read_job j WHERE j.url=s.url AND j.state IN ('Queued','Reading'))
      ORDER BY priority DESC,next_fetch LIMIT 200 ON CONFLICT DO NOTHING""")
    db.execute("""UPDATE platform.read_job SET state='Queued',lease=NULL,started_at=NULL
      WHERE state='Reading' AND started_at<now()-interval '6 minutes'""")
    return db.execute("""WITH batch AS (SELECT j.id FROM platform.read_job j LEFT JOIN platform.source s ON s.id=j.source_id
        WHERE state='Queued' AND (dispatched_at IS NULL OR dispatched_at<now()-interval '90 seconds')
        ORDER BY COALESCE(s.priority,6) DESC,j.created_at LIMIT 32 FOR UPDATE OF j SKIP LOCKED)
        UPDATE platform.read_job r SET dispatched_at=now() FROM batch WHERE r.id=batch.id RETURNING r.id""").fetchall()


def expire(db):
    audit(db, "scheduler", "Expire test previews and raw items")
    db.execute("""UPDATE platform.read_job SET preview=NULL,offers=NULL,
        state=CASE WHEN purpose='Preview' AND state IN ('Ready','Manual only') THEN 'Expired' ELSE state END
        WHERE finished_at<now()-interval '24 hours' AND (preview IS NOT NULL OR offers IS NOT NULL)""")
    db.execute("""DELETE FROM platform.raw_item WHERE fetched_at < now() -
      (SELECT retention_days FROM platform.fetch_policy)*interval '1 day'""")


def notify(db, sid, name):
    for w in db.execute("SELECT id FROM platform.workspace").fetchall():
        scope(db, w["id"])
        db.execute(
            """INSERT INTO tenant.source_notice(member_id,source_id,message)
          SELECT id,%s,%s FROM tenant.member WHERE active AND role IN ('Manager','Admin')""",
            (sid, name + " paused after five consecutive failed fetches."),
        )


def run(uid, cache, reader_factory=Reader):
    token = uuid4()
    with connection() as db:
        audit(db, "worker", "Claim Knowledge Centre read")
        job = first(
            db,
            """UPDATE platform.read_job SET state='Reading',lease=%s,started_at=now()
        WHERE id=%s AND state='Queued' RETURNING *""",
            token,
            uid,
        )
        if not job:
            return
        source = first(
            db, "SELECT * FROM platform.source WHERE id=%s", job["source_id"]
        )
        if source and (
            source["status"] == "Manual only"
            or (job["purpose"] == "Scheduled" and source["status"] == "Paused")
        ):
            db.execute(
                "UPDATE platform.read_job SET state='Cancelled',finished_at=now() WHERE id=%s",
                (uid,),
            )
            return
    # No transaction is open during network I/O.
    reader = reader_factory(cache)
    rows = []
    validators = {}
    error = None
    state = "Ready" if job["purpose"] == "Preview" else "Complete"
    try:
        rows, validators = reader.read(
            job["url"], (source or {}).get("etag"), (source or {}).get("modified")
        )
        if len(str(rows)) > 10000000:
            raise Manual("Batch exceeds the preview size limit.")
    except Manual as exc:
        state, error = "Manual only", str(exc)
    except (Failed, ValueError) as exc:
        state, error = "Failed", str(exc)[:400]
    except Exception as exc:
        log.warning("Fetch job %s failed (%s)", uid, type(exc).__name__)
        state, error = "Failed", "Reader error: " + type(exc).__name__
    if error:
        rows = []
    with connection() as db:
        if not first(
            db,
            "SELECT id FROM platform.read_job WHERE id=%s AND lease=%s AND state='Reading' FOR UPDATE",
            uid,
            token,
        ):
            return
        audit(db, job["actor"], job["purpose"] + " source read")
        sid = job["source_id"]
        source = first(db, "SELECT * FROM platform.source WHERE id=%s FOR UPDATE", sid)
        added = store(db, sid, rows) if state == "Complete" else 0
        problem = error or ("; ".join(reader.warnings)[:400] or None)
        if source:
            paused = source["status"] == "Paused"
            if error:
                count = source["failures"] + 1
                status = (
                    "Manual only"
                    if state == "Manual only"
                    else "Paused"
                    if count >= 5 or paused
                    else "Failing"
                )
                db.execute(
                    """UPDATE platform.source SET status=%s,last_error=%s,failures=%s,
                    next_fetch=now()+hours*interval '1 hour' WHERE id=%s""",
                    (status, error, count, sid),
                )
                if count == 5 and status == "Paused":
                    notify(db, sid, source["name"])
            else:
                unchanged = reader.status == 304
                db.execute(
                    """UPDATE platform.source SET status=%s,last_success=now(),failures=0,
                next_fetch=now()+hours*interval '1 hour',kind=%s,item_count=item_count+%s,
                last_error=%s,etag=%s,modified=%s WHERE id=%s""",
                    (
                        "Paused" if paused else "Active",
                        source["kind"] if unchanged else reader.kind,
                        len(rows),
                        problem,
                        source["etag"] if unchanged else validators.get("etag"),
                        source["modified"] if unchanged else validators.get("modified"),
                        sid,
                    ),
                )
        preview = job["purpose"] == "Preview" and state in ("Ready", "Manual only")
        db.execute(
            """UPDATE platform.read_job SET state=%s,finished_at=now(),kind=%s,problem=%s,
          preview=%s,offers=%s,lease=NULL WHERE id=%s""",
            (
                state,
                reader.kind,
                problem,
                Jsonb({"items": rows, **validators}) if preview else None,
                Jsonb(reader.offers[:15]) if preview else None,
                uid,
            ),
        )
        if preview and rows:
            schedule(db, rows[:5], job=uid)
        db.execute(
            """INSERT INTO platform.fetch_log(job_id,source_id,url,purpose,method,http_status,found,added,error,requests)
         VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                uid,
                sid,
                job["url"],
                job["purpose"],
                reader.method,
                reader.status or (reader.trace[-1]["status"] if reader.trace else None),
                len(rows),
                added,
                problem,
                Jsonb(reader.trace),
            ),
        )
    return state
