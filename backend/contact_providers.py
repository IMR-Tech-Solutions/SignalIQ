"""Workspace adapter configuration and durable metering for contact lookups."""

import os
from decimal import Decimal, InvalidOperation
from typing import Literal

import hunter
import psycopg
from db import audit, connection, scope
from master import Data, conflict, one
from pydantic import Field, SecretStr

NAMES = ("Hunter.io", "Apollo", "Prospeo")
ADAPTERS = {"Hunter.io": hunter.Hunter}


class Config(Data):
    name: Literal["Hunter.io", "Apollo", "Prospeo"]
    priority: int = Field(ge=1, le=999)
    can_find: bool
    can_verify: bool
    enabled: bool
    reuse: Literal["Yes", "No", "Unchecked"]
    credit_cap: Decimal = Field(ge=0, le=10000000, decimal_places=2)
    key: SecretStr | None = None
    clear: bool = False
    version: int = 0


def vault():
    secret = os.getenv("PROVIDER_ENCRYPTION_KEY", "")
    if len(secret) < 32:
        conflict("Set the provider encryption key on the server first.")
    return secret


def providers(db):
    rows = db.execute(
        """SELECT p.name,p.reuse,c.priority,c.enabled,c.can_find,c.can_verify,c.credit_cap,
      c.cipher IS NOT NULL AS configured,coalesce(c.version,0) AS version,
      coalesce(usage.used,0) AS used,coalesce(usage.pending,0) AS pending
      FROM platform.provider p LEFT JOIN tenant.contact_provider c ON c.name=p.name
      LEFT JOIN LATERAL (SELECT sum(credits) used,sum(reserved) FILTER(WHERE credits IS NULL) pending
          FROM tenant.provider_call WHERE provider=p.name AND started_at>=date_trunc('month',now())) usage ON true
      WHERE p.name=ANY(%s)""",
        (list(NAMES),),
    ).fetchall()
    for r in rows:
        r["connected"] = r["name"] in ADAPTERS
        if not r["version"]:
            r.update(
                priority=NAMES.index(r["name"]) + 1,
                can_find=True,
                can_verify=True,
                enabled=False,
                credit_cap=0,
            )
    return sorted(rows, key=lambda r: (r["priority"], r["name"]))


def configure(db, d, u):
    audit(db, u["id"], "Configure contact provider")
    db.execute("SELECT pg_advisory_xact_lock(80081)")
    previous = one(
        db,
        "SELECT version,cipher FROM tenant.contact_provider WHERE name=%s FOR UPDATE",
        d.name,
    )
    if (previous or {}).get("version", 0) != d.version:
        conflict("Settings changed. Reload before saving.")
    cipher = None if d.clear else (previous or {}).get("cipher")
    if d.key:
        key = d.key.get_secret_value().strip()
        if (
            d.clear
            or not key
            or not key.isascii()
            or not key.isprintable()
            or len(key) > 512
        ):
            conflict("Check the API key.")
        cipher = one(
            db,
            "SELECT pgp_sym_encrypt(%s,%s,'cipher-algo=aes256') AS encrypted",
            key,
            vault(),
        )["encrypted"]
    if d.enabled and (
        d.name not in ADAPTERS
        or not cipher
        or not (d.can_find or d.can_verify)
        or not d.credit_cap
    ):
        conflict(
            "Select a connected adapter, key, capability and positive monthly cap."
        )
    db.execute(
        """INSERT INTO tenant.contact_provider(name,enabled,can_find,can_verify,priority,credit_cap,cipher)
        VALUES(%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(workspace_id,name) DO UPDATE SET
        enabled=excluded.enabled,can_find=excluded.can_find,can_verify=excluded.can_verify,priority=excluded.priority,
        credit_cap=excluded.credit_cap,cipher=excluded.cipher,version=tenant.contact_provider.version+1""",
        (d.name, d.enabled, d.can_find, d.can_verify, d.priority, d.credit_cap, cipher),
    )
    db.execute(
        "UPDATE platform.provider SET reuse=%s WHERE name=%s AND reuse<>%s",
        (d.reuse, d.name, d.reuse),
    )
    return {"message": d.name + " saved"}


def reserve(u, sid, name, op, params):
    # Commit the cap reservation before making the request. A disconnect or a
    # later failed contact write must never make a charged call disappear.
    with connection() as db:
        scope(db, u["workspace_id"])
        audit(db, u["id"], "Reserve provider credits")
        db.execute("SELECT pg_advisory_xact_lock(80081)")
        cfg = next((r for r in providers(db) if r["name"] == name), None)
        if (
            not cfg
            or not cfg["enabled"]
            or not cfg["can_verify" if op == "email-verifier" else "can_find"]
        ):
            conflict("Provider unavailable for this operation.")
        remaining = cfg["credit_cap"] - cfg["used"] - cfg["pending"]
        # A verification may use one verification unit on a split-quota plan.
        # Title-filtered results may cost one credit each.
        if remaining < 1:
            conflict("Monthly provider cap reached or less than one unit remains.")
        maximum = 1
        if op == "domain-search":
            maximum = params["limit"] = min(params["limit"], int(remaining))
        if one(
            db,
            "SELECT 1 FROM tenant.provider_call WHERE provider=%s AND started_at>clock_timestamp()-interval '1 second'",
            name,
        ):
            conflict("Please wait a second before retrying this provider.")
        try:
            key = one(
                db,
                "SELECT pgp_sym_decrypt(cipher,%s) AS key FROM tenant.contact_provider WHERE name=%s",
                vault(),
                name,
            )["key"]
        except psycopg.Error:
            conflict("The stored provider key could not be opened.")
        uid = one(
            db,
            """INSERT INTO tenant.provider_call(provider,signal_id,actor,operation,reserved)
                   VALUES(%s,%s,%s,%s,%s) RETURNING id""",
            name,
            sid,
            u["id"],
            op,
            maximum,
        )["id"]
        return uid, key


def request(u, sid, name, op, params):
    uid, key = reserve(u, sid, name, op, params)
    status = credits = unit = data = None
    outcome = "Connection failed"
    try:
        status, headers, data = hunter.send(key, op, params)
        try:
            amount = Decimal(str(headers.get("X-Credits-Used")))
            if amount.is_finite() and 0 <= amount <= 1000000:
                credits = amount
        except InvalidOperation:
            pass
        unit = headers.get("X-Credits-Unit")
        if unit not in ("credit", "verification", "search"):
            unit = None
        outcome = {
            202: "Verification pending",
            222: "Temporary verification failure",
            401: "Check API key",
            403: "Access denied",
            429: "Provider limit reached",
            451: "Processing restricted",
        }.get(status, "Provider error")
        if status == 200:
            if not isinstance(data, dict):
                outcome = "Unreadable response"
            elif op == "domain-search":
                outcome = "Results" if data.get("emails") else "No results"
            elif op == "email-finder":
                outcome = "Found" if data.get("email") else "No results"
            else:
                outcome = "Verification returned"
    except Exception:
        # Keep provider bodies, URLs, keys and transport exceptions out of audit logs.
        status = None
        data = None
    with connection() as db:
        scope(db, u["workspace_id"])
        audit(db, u["id"], "Record contact provider response")
        db.execute(
            """UPDATE tenant.provider_call SET http_status=%s,credits=%s,unit=%s,outcome=%s,
             finished_at=clock_timestamp() WHERE id=%s""",
            (status, credits, unit, outcome, uid),
        )
    return status, data, outcome


def chain(db, u, sid, capability):
    for cfg in providers(db):
        name = cfg["name"]
        if cfg["enabled"] and cfg["connected"] and cfg[capability]:

            def invoke(op, params, provider=name):
                return request(u, sid, provider, op, params)

            adapter: hunter.ContactProvider = ADAPTERS[name](invoke)
            yield name, adapter
