"""Opt-in integrations. CRM configuration has no live connector."""

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import UTC, datetime, timedelta
from typing import Protocol
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

import channels
import community
import mail_transport as mail
import outreach
import urllib3
from db import audit
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sales import allow, check, day, many, needed, one, require
from work import admin, https, integer, plain, save


class CRM(Protocol):
    def create(self, kind: str, data: dict) -> str: ...
    def update(self, kind: str, key: str, data: dict) -> None: ...
    def fetch(self, kind: str, key: str) -> dict: ...
    def webhook(self, payload: dict) -> None: ...


SCOPES = {
    "Gmail": "https://www.googleapis.com/auth/calendar.freebusy",
    "Microsoft": "offline_access https://graph.microsoft.com/Calendars.ReadBasic",
}
FEEDS = {
    "signals": "SELECT DISTINCT m.id,m.headline,m.event_date,m.company_id FROM platform.master_signal m JOIN tenant.workspace_signal w ON w.signal_id=m.id",
    "contacts": "SELECT t.id,t.full_name,t.title,t.company_id FROM platform.contact t JOIN tenant.account a ON a.company_id=t.company_id",
    "handoffs": "SELECT id,company_id,owner_id,stage,channel,updated_at FROM tenant.deal",
    "calls": "SELECT id,data->'request' AS request,state FROM tenant.work_item WHERE kind='Call' AND state='Awaiting result'",
}


def put(db, uid, p, data):
    db.execute(
        "INSERT INTO tenant.integration(member_id,provider,cipher) VALUES(%s,%s,%s) ON CONFLICT(workspace_id,member_id,provider) DO UPDATE SET cipher=excluded.cipher,updated_at=now()",
        (uid, p, outreach.cipher(db, data)),
    )


def read(db, uid, p):
    row = one(
        db,
        "SELECT pgp_sym_decrypt(cipher,%s) AS data FROM tenant.integration WHERE member_id=%s AND provider=%s",
        outreach.vault(),
        uid,
        p,
    )
    return json.loads(row["data"]) if row else {}


def view(db, u):
    uid = u["id"]
    data = {
        "calendars": [
            {
                "provider": p,
                "configured": bool(mail.oauth_config(p)),
                "connected": bool(read(db, uid, p)),
            }
            for p in SCOPES
        ],
        "digest": read(db, uid, "Digest"),
    }
    if u["role"] == "Admin":
        for p in ["CRM", "Webhook", "API"]:
            data[p] = {
                k: v for k, v in read(db, uid, p).items() if k not in ["secret", "hash"]
            }
        data["sync"] = many(
            db,
            "SELECT title,state,updated_at FROM tenant.work_item WHERE kind='Sync' ORDER BY updated_at DESC LIMIT 50",
        )
    return data


def redirect(p):
    cfg = mail.oauth_config(p)
    check(cfg, "Set the mail OAuth client and origin first.")
    return cfg["redirect_uri"].replace("/mail/", "/ops/calendar/")


def slots(db, uid, p, d):
    auth = read(db, uid, p)
    check(auth, "Connect the calendar first.")
    zone = ZoneInfo(one(db, "SELECT timezone FROM tenant.setting")["timezone"])
    start = datetime.combine(day(d["date"]), datetime.min.time(), zone).replace(hour=9)
    end = start + timedelta(hours=8)
    data = mail.tokens(
        p,
        grant_type="refresh_token",
        refresh_token=auth["refresh"],
        redirect_uri=redirect(p),
    )
    put(db, uid, p, {"refresh": data.get("refresh_token", auth["refresh"])})
    headers = {
        "Authorization": "Bearer " + data["access_token"],
        "Content-Type": "application/json",
    }
    http = urllib3.PoolManager(timeout=12, retries=False)
    if p == "Gmail":
        res = http.request(
            "POST",
            "https://www.googleapis.com/calendar/v3/freeBusy",
            headers=headers,
            body=json.dumps(
                {
                    "timeMin": start.isoformat(),
                    "timeMax": end.isoformat(),
                    "items": [{"id": "primary"}],
                }
            ),
            redirect=False,
        )
        check(res.status == 200, "Availability unavailable.")
        cal = res.json()["calendars"]["primary"]
        check(not cal.get("errors"))
        busy = [
            (datetime.fromisoformat(x["start"]), datetime.fromisoformat(x["end"]))
            for x in cal["busy"]
        ]
    else:
        res = http.request(
            "GET",
            "https://graph.microsoft.com/v1.0/me/calendarView?"
            + urlencode(
                {
                    "startDateTime": start.isoformat(),
                    "endDateTime": end.isoformat(),
                    "$select": "start,end,showAs",
                    "$top": 500,
                }
            ),
            headers=headers,
            redirect=False,
        )
        check(res.status == 200, "Availability unavailable.")
        page = res.json()
        check("@odata.nextLink" not in page)
        busy = [
            tuple(
                datetime.fromisoformat(x[k]["dateTime"]).replace(tzinfo=UTC)
                for k in ["start", "end"]
            )
            for x in page["value"]
            if x["showAs"] != "free"
        ]
    gap = timedelta(minutes=20)
    return {
        "slots": [
            s.isoformat()
            for s in (start + i * gap for i in range(24))
            if s > datetime.now(UTC) and not any(a < s + gap and b > s for a, b in busy)
        ]
    }


def permitted(url):
    x = urlsplit(https(url))
    check(
        x.hostname in os.getenv("WEBHOOK_HOSTS", "").split(",")
        and x.port in [None, 443]
        and not x.query
        and not x.fragment,
        "Use a deployment-approved HTTPS host without query parameters.",
    )


def action(db, u, d, cache):
    op = d["op"]
    uid = u["id"]
    if op == "digest":
        put(
            db,
            uid,
            "Digest",
            {"hour": integer(d["hour"], 0, 23), "email": d.get("email") is True},
        )
        return
    if op in ["calendar", "slots", "disconnect"]:
        p = d["provider"]
        check(p in SCOPES)
        if op == "disconnect":
            put(db, uid, p, {})
            return
        if op == "slots":
            return slots(db, uid, p, d)
        uri = redirect(p)
        state = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        cache.setex("calendar/" + state, 600, str(uid) + "/" + p + "/" + verifier)
        params = {
            "client_id": mail.oauth_config(p)["client_id"],
            "redirect_uri": uri,
            "response_type": "code",
            "scope": SCOPES[p],
            "state": state,
            "code_challenge_method": "S256",
            "code_challenge": base64.urlsafe_b64encode(
                hashlib.sha256(verifier.encode()).digest()
            )
            .decode()
            .rstrip("="),
            "prompt": "consent",
        }
        if p == "Gmail":
            params["access_type"] = "offline"
        return {"url": mail.OAUTH[p][1] + "?" + urlencode(params)}
    admin(u)
    if op == "revoke":
        check(d["provider"] in ["API", "Webhook", "CRM"])
        put(db, uid, d["provider"], {})
        return
    if op == "crm":
        needed(d, "provider secret mapping directions schedule")
        cfg = {k: d[k] for k in ["provider", "secret", "schedule"]}
        for k in ["directions", "mapping"]:
            cfg[k] = json.loads(d[k])
            check(isinstance(cfg[k], dict) and cfg[k])
        check(set(cfg["directions"].values()) <= {"Inbound", "Outbound", "Both", "Off"})
        put(db, uid, "CRM", cfg)
    elif op == "testCRM":
        check(read(db, uid, "CRM"), "Save CRM settings first.")
        save(db, "Sync", uid, "CRM configuration checked", {}, state="No adapter")
        return {
            "message": "Configuration readable. Live test unavailable until a CRM adapter is installed."
        }
    elif op == "token":
        key = str(uid) + "." + secrets.token_urlsafe(32)
        scopes = [k for k in [*FEEDS, "enquiries", "results"] if d.get(k) is True]
        check(scopes)
        put(
            db,
            uid,
            "API",
            {"hash": hashlib.sha256(key.encode()).hexdigest(), "scopes": scopes},
        )
        return {"token": key}
    elif op == "hook":
        permitted(d["url"])
        check(d["topic"] in FEEDS and len(d["secret"]) >= 32)
        put(
            db,
            uid,
            "Webhook",
            {
                "url": d["url"],
                "secret": d["secret"],
                "topic": d["topic"],
                "revision": secrets.token_hex(8),
            },
        )
    else:
        check(False)


def publish(db, u):
    cfg = read(db, u["id"], "Webhook")
    if not cfg:
        return
    permitted(cfg["url"])
    topic = cfg["topic"]
    for row in many(db, FEEDS[topic] + " ORDER BY 1"):
        body = json.dumps(
            {"topic": topic, "record": plain(row)}, sort_keys=True
        ).encode()
        key = cfg["revision"] + hashlib.sha256(body).hexdigest()
        if one(
            db,
            "SELECT id FROM tenant.work_item WHERE kind='Sync' AND code=%s AND state='Delivered'",
            key,
        ):
            continue
        signature = hmac.new(cfg["secret"].encode(), body, "sha256").hexdigest()
        try:
            r = urllib3.PoolManager().request(
                "POST",
                cfg["url"],
                headers={
                    "X-SignalIQ-Signature": signature,
                    "Idempotency-Key": key,
                    "Content-Type": "application/json",
                },
                body=body,
                retries=False,
                redirect=False,
                timeout=6,
            )
            state = "Delivered" if 200 <= r.status < 300 else "Failed"
        except urllib3.exceptions.HTTPError:
            state = "Failed"
        save(
            db,
            "Sync",
            u["id"],
            topic + " · " + str(row["id"]),
            {},
            state=state,
            code=key,
            replace=True,
        )
        break


def install(app, database, ready, cache):
    @app.get("/api/ops/calendar/callback")
    def callback(state: str, code: str, db=Depends(database), u=Depends(ready)):
        value = cache.getdel("calendar/" + state)
        allow(value)
        uid, p, verifier = value.decode().split("/")
        allow(str(u["id"]) == uid)
        audit(db, uid, "Calendar connected")
        try:
            token = mail.tokens(
                p,
                grant_type="authorization_code",
                code=code,
                code_verifier=verifier,
                redirect_uri=redirect(p),
            )
            put(db, uid, p, {"refresh": token["refresh_token"]})
        except Exception:
            raise HTTPException(409, "Calendar connection failed.") from None
        return RedirectResponse("/")

    def auth(request: Request, topic: str, db=Depends(database)):
        allow(request.headers.get("authorization", "").startswith("Bearer "))
        key = request.headers.get("authorization", "").removeprefix("Bearer ")
        uid = key.partition(".")[0]
        u = one(
            db,
            "SELECT id,role FROM tenant.member WHERE active AND NOT must_change AND role='Admin' AND id::text=%s",
            uid,
        )
        allow(u)
        c = read(db, u["id"], "API")
        allow(
            hmac.compare_digest(
                c.get("hash", ""), hashlib.sha256(key.encode()).hexdigest()
            )
            and topic in c.get("scopes", [])
        )
        return u

    @app.get("/api/v1/{topic}")
    def feed(topic: str, offset: int = 0, db=Depends(database), u=Depends(auth)):
        check(topic in FEEDS and offset >= 0)
        return many(db, FEEDS[topic] + " ORDER BY 1 LIMIT 100 OFFSET %s", offset)

    @app.post("/api/v1/{topic}")
    def receive(topic: str, d: dict, db=Depends(database), u=Depends(auth)):
        check(topic in ["results", "enquiries"])
        needed(d, "key")
        audit(db, u["id"], "API " + topic)
        if not save(
            db,
            "Receipt",
            u["id"],
            topic,
            {},
            code=str(u["id"]) + "/" + topic + "/" + str(d["key"]),
        ):
            return {"duplicate": True}
        if topic == "results":
            if d.get("call_id"):
                d["id"] = require(
                    one(
                        db,
                        "SELECT id FROM tenant.work_item WHERE kind='Call' AND data#>>'{request,call_id}'=%s",
                        d["call_id"],
                    )
                )["id"]
            needed(d, "id status")
            check("duration" in d)
            channels.result(db, u, d)
            return {"received": True}
        from work import member

        return community.action(
            db,
            {"id": member(db, d["owner"]), "role": "Executive"},
            {**d, "op": "enquiry"},
        )
