import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import dict_row


def fallback(db):
    """Use exact SQL search if this server has no pgvector. The first choice is permanent."""
    if db.execute(
        "SELECT 1 FROM pg_type WHERE typname='vector' AND typnamespace='public'::regnamespace AND typtype='d'"
    ).fetchone():
        return True
    if db.execute(
        "SELECT 1 FROM pg_available_extensions WHERE name='vector'"
    ).fetchone():
        return False
    db.execute(Path(__file__).with_name("vector_fallback.sql").read_text())
    return True


def migrate():
    with psycopg.connect(os.environ["MIGRATION_URL"]) as db:
        db.execute("SELECT pg_advisory_xact_lock(214765)")
        if not db.execute(
            "SELECT 1 FROM pg_roles WHERE rolname='signaliq_app'"
        ).fetchone():
            db.execute("CREATE ROLE signaliq_app LOGIN NOSUPERUSER NOBYPASSRLS")
        db.execute(
            sql.SQL("ALTER ROLE signaliq_app PASSWORD {}").format(
                sql.Literal(os.environ["APP_PASSWORD"])
            )
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS public.migration(version text PRIMARY KEY, applied_at timestamptz DEFAULT now())"
        )
        exact = fallback(db)
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if not db.execute(
                "SELECT 1 FROM public.migration WHERE version=%s", (path.name,)
            ).fetchone():
                script = path.read_text()
                if exact:
                    script = script.replace(
                        "CREATE EXTENSION IF NOT EXISTS vector;", ""
                    ).replace("vector(1024)", "public.vector")
                db.execute(script)
                db.execute(
                    "INSERT INTO public.migration(version) VALUES (%s)", (path.name,)
                )


@contextmanager
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as db:
        yield db


def scope(db, workspace):
    db.execute("SELECT set_config('app.workspace',%s,true)", (str(workspace),))


def audit(db, actor, reason):
    db.execute(
        "SELECT set_config('app.actor',%s,true),set_config('app.reason',%s,true)",
        (str(actor), reason),
    )


def imr(db):
    workspace = db.execute(
        "SELECT * FROM platform.workspace WHERE slug='imr'"
    ).fetchone()
    scope(db, workspace["id"])
    return workspace


if __name__ == "__main__":
    migrate()
