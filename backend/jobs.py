import os

import psycopg
from celery import Celery
from db import audit, connection, scope
from redis import Redis, RedisError

broker = os.environ["REDIS_URL"]
cache = Redis.from_url(broker, socket_timeout=3, socket_connect_timeout=3)
app = Celery("signaliq", broker=broker)
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "operations": {"task": "jobs.operations", "schedule": 60.0},
        "dossiers": {"task": "jobs.dossiers", "schedule": 3600.0},
        "partner-cadence": {"task": "jobs.partners", "schedule": 300.0},
        "mail-dispatch": {"task": "jobs.mail_dispatch", "schedule": 60.0},
        "project-enrichment": {"task": "jobs.project_enrichment", "schedule": 3.0},
        "profile-import": {"task": "jobs.profile_import", "schedule": 10.0},
        "classify": {"task": "jobs.classify", "schedule": 8.0},
        "source-dispatch": {"task": "jobs.dispatch", "schedule": 10.0},
        "raw-retention": {"task": "jobs.expire", "schedule": 3600.0},
        "maintenance": {"task": "jobs.maintenance", "schedule": 60.0},
    },
)


@app.task(
    name="jobs.maintenance",
    autoretry_for=(psycopg.OperationalError, RedisError),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=5,
)
def maintenance():
    with connection() as db:
        audit(db, "scheduler", "Session expired")
        for row in db.execute("SELECT id FROM platform.workspace").fetchall():
            scope(db, row["id"])
            db.execute("DELETE FROM tenant.session WHERE expires<=now()")
    cache.set("maintenance:last", cache.time()[0], ex=180)


@app.task(
    name="jobs.dispatch",
    autoretry_for=(psycopg.OperationalError, RedisError),
    retry_backoff=True,
    max_retries=4,
)
def dispatch():
    from ingestion import plan

    with connection() as db:
        tasks = plan(db)
    for row in tasks:
        acquire.apply_async(args=(str(row["id"]),), expires=60)


@app.task(name="jobs.acquire", acks_late=True, soft_time_limit=165, time_limit=180)
def acquire(uid):
    from ingestion import run

    return run(uid, cache)


@app.task(name="jobs.expire")
def prune():
    from ingestion import expire

    with connection() as db:
        expire(db)


@app.task(
    name="jobs.classify",
    autoretry_for=(psycopg.OperationalError, RedisError),
    retry_backoff=True,
    max_retries=4,
)
def classify():
    from screening import consume

    consume(cache)


@app.task(name="jobs.profile_import", soft_time_limit=165, time_limit=180)
def profile_import():
    from profile_import import work

    work(cache)


@app.task(name="jobs.project_enrichment", soft_time_limit=65, time_limit=75)
def project_enrichment():
    from projects import work

    work(cache)


@app.task(name="jobs.mail_dispatch", expires=55)
def mail_dispatch():
    with connection() as db:
        for row in db.execute("SELECT id FROM platform.workspace").fetchall():
            scope(db, row["id"])
            for box in db.execute(
                "SELECT member_id FROM tenant.mailbox WHERE cipher IS NOT NULL"
            ):
                mail_tick.apply_async(
                    args=(str(row["id"]), str(box["member_id"])), expires=55
                )


@app.task(name="jobs.mail_tick", soft_time_limit=100, time_limit=115)
def mail_tick(workspace, member):
    from uuid import UUID

    from delivery import run

    if cache.set("mail:poll:" + member, 1, nx=True, ex=50):
        run(UUID(workspace), UUID(member))


@app.task(name="jobs.partners")
def partner_cadence():
    from partners import daily

    daily()


@app.task(name="jobs.dossiers")
def refresh_companies():
    import dossiers

    with connection() as db:
        spaces = db.execute("SELECT id FROM platform.workspace").fetchall()
    for space in spaces:
        with connection() as db:
            scope(db, space["id"])
            audit(db, "scheduler", "Dossier refresh")
            dossiers.refresh(db)


@app.task(name="jobs.operations", expires=55)
def operations_tick():
    import operations
    import priorities

    with connection() as db:
        spaces = db.execute("SELECT id FROM platform.workspace").fetchall()
    for space in spaces:
        with connection() as db:
            scope(db, space["id"])
            audit(db, "scheduler", "Internal signals")
            priorities.refresh(db)
            users = db.execute(
                "SELECT DISTINCT m.id,m.role,m.email FROM tenant.member m JOIN tenant.integration i ON i.member_id=m.id WHERE m.active AND NOT m.must_change AND i.provider IN ('Digest','Webhook')"
            ).fetchall()
        for u in users:
            with connection() as db:
                scope(db, space["id"])
                audit(db, "scheduler", "Daily digest and webhooks")
                if db.execute(
                    "SELECT pg_try_advisory_xact_lock(hashtext(%s)) AS ok",
                    (str(u["id"]),),
                ).fetchone()["ok"]:
                    operations.tick(db, u)
