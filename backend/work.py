"""Common workspace records for the operations screens."""

import csv
import io
import json
from urllib.parse import urlsplit
from uuid import uuid4

from psycopg.types.json import Jsonb
from sales import allow, check, many, one, require


def plain(v):
    return json.loads(json.dumps(v, default=str))


def save(
    db,
    kind,
    owner,
    title,
    data,
    *,
    code=None,
    cid=None,
    due=None,
    state="Open",
    replace=False,
):
    check(title and len(title) <= 2000)
    update = (
        """UPDATE SET title=excluded.title,data=excluded.data,state=excluded.state,owner_id=excluded.owner_id,company_id=excluded.company_id,due=excluded.due,updated_at=clock_timestamp()"""
        if replace
        else "NOTHING"
    )
    return one(
        db,
        """INSERT INTO tenant.work_item(kind,code,owner_id,company_id,title,data,due,state) VALUES(%s,%s,%s,%s,%s,%s,%s,%s)
 ON CONFLICT(workspace_id,kind,code) DO """
        + update
        + " RETURNING *",
        kind,
        code or str(uuid4()),
        owner,
        cid,
        title,
        Jsonb(plain(data)),
        due or None,
        state,
    )


def get(db, u, key, kind):
    r = require(
        one(
            db,
            "SELECT * FROM tenant.work_item WHERE kind=%s AND id=%s FOR UPDATE",
            kind,
            key,
        )
    )
    allow(u["role"] != "Executive" or u["id"] == r["owner_id"])
    return r


def items(db, u, kind, shared=False):
    return many(
        db,
        "SELECT w.*,m.name AS owner,c.legal_name AS company FROM tenant.work_item w JOIN tenant.member m ON m.id=w.owner_id LEFT JOIN platform.company c ON c.id=w.company_id WHERE w.kind=%s AND (%s OR w.owner_id=%s) ORDER BY w.updated_at DESC",
        kind,
        shared or u["role"] != "Executive",
        u["id"],
    )


def edit(db, r, state, **data):
    db.execute(
        "UPDATE tenant.work_item SET state=%s,data=data||%s,updated_at=clock_timestamp() WHERE id=%s",
        (state, Jsonb(plain(data)), r["id"]),
    )


def manager(u):
    allow(u["role"] == "Manager")


def admin(u):
    allow(u["role"] == "Admin")


def member(db, uid):
    return require(
        one(
            db,
            "SELECT id FROM tenant.member WHERE id=%s AND active AND role<>'Admin'",
            uid,
        )
    )["id"]


def service(db, uid):
    return require(
        one(
            db,
            "SELECT id,title,data FROM tenant.profile_entry WHERE id=%s AND section='Services' AND active",
            uid,
        )
    )


def https(v):
    x = urlsplit(v)
    check(
        x.scheme == "https"
        and x.hostname
        and not x.username
        and not x.password
        and not any(c.isspace() for c in v),
        "Use a public HTTPS link.",
    )
    return v


def rows(text):
    check(len(text) < 3000000)
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff")))
    data = [
        {k.strip().lower(): str(v or "").strip() for k, v in r.items() if k}
        for r in reader
    ]
    check(0 < len(data) <= 1000, "Use a CSV header and up to 1,000 rows.")
    return data


def integer(n, low=1, high=3650):
    n = int(n)
    check(low <= n <= high)
    return n


def today(db):
    return one(
        db, "SELECT (now() AT TIME ZONE timezone)::date AS today FROM tenant.setting"
    )["today"]
