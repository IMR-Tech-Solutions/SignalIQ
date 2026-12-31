import os
import secrets
from pathlib import Path
from uuid import UUID
from zoneinfo import available_timezones

import company_profile
import discovery
import drafts
import engine
import growth
import knowledge
import master
import operations
import outreach
import partners
import projects
import psycopg
import sales
import signal_types
from db import audit, connection, imr
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from jobs import cache
from redis import RedisError
from security import (
    Access,
    Input,
    Login,
    NewUser,
    Password,
    dummy,
    hasher,
    token_hash,
    verify,
)

app = FastAPI(openapi_url=None)
COOKIE = "siq_session"
FIELDS = "id,name,email,role,active,commercial_owner,platform_admin,must_change"


@app.middleware("http")
async def guard(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("x-signaliq") != "1"
    ):
        return JSONResponse({"detail": "Invalid request."}, 403)
    response = await call_next(request)
    if request.url.path in ("/api/mail/callback", "/api/ops/calendar/callback"):
        request.scope["query_string"] = b""
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, error):
    return JSONResponse({"detail": "Check the values and try again."}, 422)


def database():
    with connection() as db:
        imr(db)
        yield db


def identity(request: Request, db=Depends(database)):
    token = request.cookies.get(COOKIE, "")
    user = db.execute(
        """SELECT m.* FROM tenant.member m JOIN tenant.session s
        ON (s.workspace_id,s.member_id)=(m.workspace_id,m.id)
        WHERE s.token_hash=%s AND s.expires>now() AND m.active FOR SHARE OF m""",
        (token_hash(token),),
    ).fetchone()
    if not user:
        raise HTTPException(401, "Please sign in again.")
    return user


def ready(user=Depends(identity)):
    if user["must_change"]:
        raise HTTPException(403, "Change your temporary password first.")
    return user


def admin(user=Depends(ready)):
    if user["role"] != "Admin":
        raise HTTPException(403, "Administrator access required.")
    return user


def issue(db, response, uid):
    token = secrets.token_urlsafe(48)
    db.execute(
        "INSERT INTO tenant.session(member_id,token_hash) VALUES(%s,%s)",
        (uid, token_hash(token)),
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=43200,
        httponly=True,
        samesite="lax",
        secure=os.getenv("SECURE_COOKIE", "true").lower() == "true",
    )


def limit(key):
    try:
        count = cache.eval(
            """local n=redis.call('INCR',KEYS[1])
            if n==1 then redis.call('EXPIRE',KEYS[1],300) end
            return n""",
            1,
            key,
        )
    except RedisError:
        raise HTTPException(
            503, "Authentication service unavailable. Try again soon."
        ) from None
    if count > 10:
        raise HTTPException(429, "Too many attempts. Try again in five minutes.")


@app.post("/api/login")
def login(data: Login, response: Response, db=Depends(database)):
    email = data.email.lower()
    key = "login:" + token_hash(email)
    limit(key)
    user = db.execute(
        "SELECT * FROM tenant.member WHERE email=%s AND active FOR SHARE", (email,)
    ).fetchone()
    if not verify(user["password_hash"] if user else dummy, data.password) or not user:
        raise HTTPException(401, "Email or password is incorrect.")
    cache.delete(key)
    audit(db, user["id"], "Sign in")
    issue(db, response, user["id"])
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response, db=Depends(database)):
    digest = token_hash(request.cookies.get(COOKIE, ""))
    row = db.execute(
        "SELECT member_id FROM tenant.session WHERE token_hash=%s", (digest,)
    ).fetchone()
    if row:
        audit(db, row["member_id"], "Sign out")
        db.execute("DELETE FROM tenant.session WHERE token_hash=%s", (digest,))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.post("/api/password")
def password(
    data: Password, response: Response, user=Depends(identity), db=Depends(database)
):
    limit("change:" + str(user["id"]))
    if not verify(user["password_hash"], data.current):
        raise HTTPException(400, "Current password is incorrect.")
    if data.current == data.password:
        raise HTTPException(400, "Choose a different password.")
    audit(db, user["id"], "Change password and revoke prior sessions")
    db.execute(
        "UPDATE tenant.member SET password_hash=%s,must_change=false WHERE id=%s",
        (hasher.hash(data.password.get_secret_value()), user["id"]),
    )
    db.execute("DELETE FROM tenant.session WHERE member_id=%s", (user["id"],))
    issue(db, response, user["id"])
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(identity), db=Depends(database)):
    return {
        "user": {k: user[k] for k in FIELDS.split(",")},
        "workspace": imr(db)["name"],
        "timezone": db.execute("SELECT timezone FROM tenant.setting").fetchone()[
            "timezone"
        ],
    }


@app.get("/api/team")
def team(user=Depends(ready), db=Depends(database)):
    if user["role"] == "Executive":
        raise HTTPException(403, "Team access required.")
    return db.execute(
        f"SELECT {FIELDS} FROM tenant.member ORDER BY active DESC,lower(name)"
    ).fetchall()


def replace_owner(db, owner):
    if owner:
        db.execute(
            "UPDATE tenant.member SET commercial_owner=false WHERE commercial_owner"
        )


@app.post("/api/team", status_code=201)
def create(data: NewUser, user=Depends(admin), db=Depends(database)):
    audit(db, user["id"], "Create team member")
    replace_owner(db, data.commercial_owner)
    try:
        db.execute(
            """INSERT INTO tenant.member(name,email,password_hash,role,commercial_owner,platform_admin,active)
            VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                data.name.strip(),
                data.email.lower(),
                hasher.hash(data.password.get_secret_value()),
                data.role,
                data.commercial_owner,
                data.role == "Admin",
                data.active,
            ),
        )
    except psycopg.errors.UniqueViolation:
        raise HTTPException(
            409, "Email already in use or owner changed. Refresh the team."
        ) from None
    sales.transfer(db)
    return {"ok": True}


@app.patch("/api/team/{uid}")
def change(uid: UUID, data: Access, user=Depends(admin), db=Depends(database)):
    if uid == user["id"]:
        raise HTTPException(409, "Another administrator must change your access.")
    audit(db, user["id"], "Update access and revoke prior sessions")
    replace_owner(db, data.commercial_owner)
    result = db.execute(
        """UPDATE tenant.member SET role=%s,active=%s,commercial_owner=%s,platform_admin=%s
                 WHERE id=%s""",
        (data.role, data.active, data.commercial_owner, data.role == "Admin", uid),
    )
    if not result.rowcount:
        raise HTTPException(404, "User not found.")
    sales.transfer(db)
    db.execute("DELETE FROM tenant.session WHERE member_id=%s", (uid,))
    return {"ok": True}


class Settings(Input):
    timezone: str


@app.get("/api/settings")
def settings(user=Depends(admin)):
    return {
        "zones": sorted(available_timezones()),
        "maintenance": bool(cache.get("maintenance:last")),
    }


@app.patch("/api/settings")
def save(data: Settings, user=Depends(admin), db=Depends(database)):
    if data.timezone not in available_timezones():
        raise HTTPException(422, "Invalid time zone.")
    audit(db, user["id"], "Change workspace time zone")
    db.execute("UPDATE tenant.setting SET timezone=%s", (data.timezone,))
    return {"ok": True}


@app.get("/api/platform")
def platform(user=Depends(admin), db=Depends(database)):
    if not user["platform_admin"]:
        raise HTTPException(403, "Platform administrator access required.")
    row = db.execute(
        "SELECT extversion FROM pg_extension WHERE extname='vector'"
    ).fetchone()
    return {"vector": "pgvector " + row["extversion"] if row else "Exact SQL search"}


# Growth routes
operations.install(app, database, ready, cache)
growth.install(app, database, ready, cache)
sales.install(app, database, ready, cache)
partners.install(app, database, ready, cache)
outreach.install(app, database, ready, admin, cache)
discovery.install(app, database, ready)
drafts.install(app, database, ready, admin, cache)
engine.install(app, database, ready, cache)
master.install(app, database, ready)
knowledge.install(app, database, ready)
company_profile.install(app, database, ready, cache)
projects.install(app, database, ready)
signal_types.install(app, database, ready)

static = Path(os.getenv("STATIC_DIR", "static"))
if static.exists():
    app.mount("/", StaticFiles(directory=static, html=True))
