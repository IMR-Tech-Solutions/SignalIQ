"""Master records. All ingestion routes share these transactional writes."""

import hashlib
import re
import unicodedata
from collections import Counter
from datetime import date
from typing import Literal
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

import psycopg
from db import audit
from fastapi import Depends, HTTPException
from psycopg.types.json import Jsonb
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    HttpUrl,
    TypeAdapter,
    model_validator,
)


class Data(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_min_length=1, str_max_length=2000
    )


class Company(Data):
    region: str | None = None
    legal_name: str
    country: str
    common_name: str | None = None
    aliases: str | None = None
    domain: str | None = None
    city: str | None = None
    industry: str | None = None
    sub_industry: str | None = None
    size_band: str | None = None
    linkedin: HttpUrl | None = None
    parent_id: UUID | None = None
    source: str


class Person(Data):
    company_id: UUID
    full_name: str
    first_name: str | None = None
    last_name: str | None = None
    title: str | None = None
    role: str | None = None
    seniority: str | None = None
    department: str | None = None
    phone: str | None = Field(None, pattern=r"^\+[1-9][0-9]{6,14}$")
    country: str | None = None
    linkedin: HttpUrl | None = None
    source: str
    email: EmailStr | None = None
    provider: str = "Manual"
    found: date | None = None
    provider_confidence: int | None = Field(None, ge=0, le=100)
    status: Literal[
        "Unverified", "Valid", "Invalid", "Risky", "Bounced", "Opted out"
    ] = "Unverified"
    verified: date | None = None
    verifier: str | None = None
    last_contacted: date | None = None

    @model_validator(mode="after")
    def provenance(self):
        if self.email and not self.found:
            raise ValueError("Email requires a discovery date")
        if any(
            d and d > date.today()
            for d in (self.found, self.verified, self.last_contacted)
        ):
            raise ValueError("Future contact dates are invalid")
        if self.status != "Unverified" and not (
            self.email and self.verified and self.verifier
        ):
            raise ValueError("Provide verification evidence")
        if self.status == "Unverified" and (self.verified or self.verifier):
            raise ValueError("Choose a verification status")
        if self.verified and self.verified < self.found:
            raise ValueError("Check dates")
        return self


class Event(Data):
    company_id: UUID
    headline: str
    summary: str
    kind: str
    type_version: int | None = Field(None, ge=1)
    event_date: date
    source: HttpUrl
    confidence: Literal["Low", "Medium", "High"]
    freshness: int = Field(ge=1, le=36500)
    custom: dict = Field(default_factory=dict)
    content_hash: str | None = Field(None, pattern=r"^[a-fA-F0-9]{64}$")


class Rules(Data):
    days: int = Field(ge=0, le=365)
    review_at: int = Field(ge=1, le=100)
    merge_at: int = Field(ge=1, le=101)
    verify_days: int = Field(ge=1, le=3650)


class Reuse(Data):
    name: str
    reuse: Literal["Yes", "No", "Unchecked"]


class Segment(Data):
    name: str
    filters: dict[str, str]


class State(Data):
    state: Literal["Active", "Archived", "New"]


class Decision(Data):
    same: bool


def one(db, query, *args):
    return db.execute(query, args).fetchone()


def require(row):
    if not row:
        raise HTTPException(404, "Record not found.")
    return row


def conflict(message):
    raise HTTPException(409, message)


def norm(text):
    return " ".join(
        re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    )


def name_key(text):
    key = norm(text)
    if not key:
        raise HTTPException(422, "A name must contain letters or digits.")
    return key


def corporate_key(name):
    key = name_key(name)
    return re.sub(
        r"(?: (?:private|pvt|limited|ltd|llc|inc|plc|corp|corporation))+$", "", key
    )


def domain_of(raw):
    if not raw:
        return None
    try:
        url = TypeAdapter(HttpUrl).validate_python(
            raw if "://" in raw else "https://" + raw
        )
    except ValueError:
        raise HTTPException(422, "Enter a valid company domain.") from None
    return url.host.removeprefix("www.").rstrip(".")


def upsert_record(db, table, fields, existing, refresh=False):
    # Column names come only from validated model fields, never from request keys.
    if existing:
        assignments = ",".join(
            f"{k}=COALESCE(%s,{k})"
            if refresh and k not in ("company_id", "name_key", "full_name")
            else f"{k}=COALESCE({k},%s)"
            for k in fields
        )
        return one(
            db,
            f"UPDATE platform.{table} SET {assignments} WHERE id=%s RETURNING id",
            *fields.values(),
            existing["id"],
        )["id"]
    names = ",".join(fields)
    placeholders = ",".join(["%s"] * len(fields))
    return one(
        db,
        f"INSERT INTO platform.{table}({names}) VALUES({placeholders}) RETURNING id",
        *fields.values(),
    )["id"]


def company(db, d):
    key = corporate_key(d.legal_name)
    domain = domain_of(d.domain)
    by_domain = one(db, "SELECT * FROM platform.company WHERE domain=%s", domain)
    by_name = one(
        db,
        """SELECT c.* FROM platform.company c WHERE lower(country)=lower(%s) AND
      (c.name_key=%s OR EXISTS(SELECT FROM platform.company_alias a WHERE a.company_id=c.id AND a.name_key=%s))
      ORDER BY (c.name_key=%s) DESC""",
        d.country,
        key,
        key,
        key,
    )
    if by_name and by_domain and by_name["id"] != by_domain["id"]:
        conflict("Domain and name point to different companies. Check both records.")
    existing = by_domain or by_name
    if existing and existing["domain"] and domain and domain != existing["domain"]:
        conflict("This name already has a different domain. Check the company.")
    if d.parent_id:
        lineage = db.execute(
            """WITH RECURSIVE parents AS (
            SELECT id,parent_id FROM platform.company WHERE id=%s
            UNION SELECT c.id,c.parent_id FROM platform.company c JOIN parents p ON p.parent_id=c.id)
            SELECT id FROM parents""",
            (d.parent_id,),
        ).fetchall()
        if not lineage or (existing and existing["id"] in [r["id"] for r in lineage]):
            conflict("Select a valid parent outside this company’s descendants.")
    fields = d.model_dump(mode="json", exclude={"aliases"})
    fields.update(name_key=key, domain=domain)
    uid = upsert_record(db, "company", fields, existing)
    for alias in [d.legal_name, d.common_name, *(d.aliases or "").split(",")]:
        if (
            alias
            and alias.strip()
            and alias.strip() != (existing or fields)["legal_name"]
        ):
            db.execute(
                "INSERT INTO platform.company_alias VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                (uid, alias.strip(), corporate_key(alias)),
            )
    return result(uid, existing)


def result(uid, existing):
    return {"id": uid, "action": "Merged" if existing else "Created"}


def contact(db, d):
    email = d.email.lower() if d.email else None
    key = name_key(d.full_name)
    previous = one(db, "SELECT * FROM platform.contact_email WHERE email=%s", email)
    by_name = one(
        db,
        "SELECT * FROM platform.contact WHERE company_id=%s AND name_key=%s",
        d.company_id,
        key,
    )
    by_email = (
        one(db, "SELECT * FROM platform.contact WHERE id=%s", previous["contact_id"])
        if previous
        else None
    )
    if by_email and (
        by_email["company_id"] != d.company_id
        or (by_name and by_email["id"] != by_name["id"])
    ):
        conflict(
            "This email already belongs to another contact. Check the company and name."
        )
    person = by_email or by_name
    fields = d.model_dump(
        mode="json",
        exclude={
            "email",
            "provider",
            "found",
            "provider_confidence",
            "status",
            "verified",
            "verifier",
            "last_contacted",
        },
    )
    fields["name_key"] = key
    refresh = False
    if person and d.status == "Valid":
        latest = one(
            db,
            "SELECT max(verified) AS dt FROM platform.contact_email WHERE contact_id=%s AND status='Valid'",
            person["id"],
        )["dt"]
        refresh = (not latest or d.verified >= latest) and (
            not previous or previous["status"] not in ("Bounced", "Opted out")
        )
    uid = upsert_record(db, "contact", fields, person, refresh)
    if d.last_contacted:
        db.execute(
            """INSERT INTO tenant.contact_activity(contact_id,last_contacted) VALUES(%s,%s)
          ON CONFLICT(workspace_id,contact_id) DO UPDATE SET last_contacted=greatest(contact_activity.last_contacted,excluded.last_contacted)""",
            (uid, d.last_contacted),
        )
    if email:
        db.execute(
            "INSERT INTO platform.provider(name) VALUES (%s) ON CONFLICT DO NOTHING",
            (d.provider,),
        )
        provider = one(
            db,
            "SELECT name FROM platform.provider WHERE lower(name)=lower(%s)",
            d.provider,
        )["name"]
        evidence = (
            email,
            provider,
            d.found,
            d.provider_confidence,
            d.status,
            d.verified,
            d.verifier,
            d.source,
        )
        db.execute(
            """INSERT INTO platform.contact_email AS e(email,provider,found,provider_confidence,status,verified,verifier,source,contact_id)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(email) DO UPDATE SET
        provider=excluded.provider,found=excluded.found,provider_confidence=excluded.provider_confidence,status=excluded.status,
        verified=excluded.verified,verifier=excluded.verifier,source=excluded.source
        WHERE e.status!='Opted out' AND (excluded.status='Opted out' OR
        (e.status!='Bounced' AND (excluded.status='Bounced' OR
        excluded.verified>=coalesce(e.verified,'-infinity'::date) OR
        (excluded.verified IS NULL AND e.verified IS NULL AND excluded.found>=e.found))))""",
            (*evidence, uid),
        )
        db.execute(
            """INSERT INTO platform.email_verification(email,provider,found,provider_confidence,status,verified,verifier,source)
        VALUES(%s,%s,%s,%s,%s,%s,%s,%s)""",
            evidence,
        )
        if d.status in ("Bounced", "Opted out"):
            db.execute(
                "INSERT INTO platform.suppression(email,reason) VALUES(%s,%s) ON CONFLICT DO NOTHING",
                (email, d.status),
            )
    return result(uid, person)


def embedding(text):
    """Local feature-hashed lexical embedding. Version 1, fixed for all rows."""
    words = [
        w
        for w in norm(text).split()
        if w
        not in {"a", "an", "the", "in", "on", "of", "to", "for", "and", "at", "with"}
    ]
    features = Counter(words or [norm(text)])
    for word in words:
        for i in range(len(word) - 2):
            features["#" + word[i : i + 3]] += 0.25
    vector = [0.0] * 1024
    for feature, weight in features.items():
        code = int.from_bytes(
            hashlib.blake2b(feature.encode(), digest_size=4).digest(), "big"
        )
        vector[code % 1024] += min(1, weight)
    return str(vector)


def event_keys(d):
    url = urlsplit(str(d.source))
    canonical = urlunsplit(
        (url.scheme, url.netloc, url.path.rstrip("/"), url.query, "")
    )
    text = d.headline + " " + d.summary
    digest = (d.content_hash or hashlib.sha256(norm(text).encode()).hexdigest()).lower()
    return canonical, digest, embedding(text)


def save_event(db, d, existing=None):
    url, digest, vector = event_keys(d)
    if existing:
        uid = existing["id"]
        seen = one(
            db,
            "SELECT 1 FROM platform.signal_source WHERE signal_id=%s AND canonical=%s",
            uid,
            url,
        )
        levels = ["Low", "Medium", "High"]
        rank = max(
            levels.index(d.confidence),
            min(2, levels.index(existing["confidence"]) + int(not seen)),
        )
        db.execute(
            "UPDATE platform.master_signal SET confidence=%s,event_date=least(event_date,%s) WHERE id=%s",
            (levels[rank], d.event_date, uid),
        )
    else:
        uid = one(
            db,
            """INSERT INTO platform.master_signal(company_id,kind,type_version,headline,summary,event_date,confidence,custom,embedding)
           VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            d.company_id,
            d.kind,
            d.type_version,
            d.headline,
            d.summary,
            d.event_date,
            d.confidence,
            Jsonb(d.custom),
            vector,
        )["id"]
    db.execute(
        """INSERT INTO platform.signal_source(signal_id,url,canonical,digest,observation)
        VALUES(%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
        (uid, str(d.source), url, digest, Jsonb(d.model_dump(mode="json"))),
    )
    return result(uid, existing)


def event(db, d):
    kind = one(
        db, "SELECT * FROM platform.signal_window WHERE lower(kind)=lower(%s)", d.kind
    )
    if not kind:
        db.execute(
            "INSERT INTO platform.signal_window(kind,freshness) VALUES(%s,%s)",
            (d.kind, d.freshness),
        )
    else:
        d.kind = kind["kind"]
        d.freshness = kind["freshness"]
    policy = one(db, "SELECT * FROM platform.match_policy")
    url, digest, vector = event_keys(d)
    exact = one(
        db,
        """SELECT m.* FROM platform.signal_source l JOIN platform.master_signal m ON m.id=l.signal_id
      WHERE (canonical=%s OR digest=%s) AND m.company_id=%s AND (%s::int IS NULL OR m.kind=%s)
      ORDER BY (canonical=%s AND digest=%s) DESC,(canonical=%s) DESC,added_at LIMIT 1""",
        url,
        digest,
        d.company_id,
        d.type_version,
        d.kind,
        url,
        digest,
        url,
    )
    if exact:
        return save_event(db, d, exact)
    pending = one(
        db,
        """SELECT id FROM platform.duplicate_review WHERE decision IS NULL AND canonical=%s AND digest=%s
    AND incoming->>'company_id'=%s AND (%s::int IS NULL OR incoming->>'kind'=%s)""",
        url,
        digest,
        str(d.company_id),
        d.type_version,
        d.kind,
    )
    if pending:
        return {"id": pending["id"], "action": "Pending review"}
    keyed = one(
        db,
        """SELECT * FROM platform.master_signal WHERE company_id=%s AND kind=%s
      AND event_date BETWEEN %s::date-%s::int AND %s::date+%s::int ORDER BY abs(event_date-%s),id LIMIT 1""",
        d.company_id,
        d.kind,
        d.event_date,
        policy["days"],
        d.event_date,
        policy["days"],
        d.event_date,
    )
    if keyed:
        return save_event(db, d, keyed)
    match = one(
        db,
        """SELECT *,1-(embedding <=> %s::vector) AS similarity FROM platform.master_signal
      WHERE company_id=%s AND (%s::int IS NULL OR kind=%s) ORDER BY similarity DESC,id LIMIT 1""",
        vector,
        d.company_id,
        d.type_version,
        d.kind,
    )
    if not match or round(match["similarity"] * 100, 6) < policy["review_at"]:
        return save_event(db, d)
    if round(match["similarity"] * 100, 6) >= policy["merge_at"]:
        return save_event(db, d, match)
    review = one(
        db,
        """INSERT INTO platform.duplicate_review(candidate_id,incoming,canonical,digest,similarity,reason)
      VALUES(%s,%s,%s,%s,%s,'Similar wording') RETURNING id""",
        match["id"],
        Jsonb(d.model_dump(mode="json")),
        url,
        digest,
        match["similarity"],
    )
    return {"id": review["id"], "action": "Pending review"}


COMPANY_LIST = """
SELECT c.*,tenant.already_client(c.id) AS already_client,p.legal_name AS parent,
  (SELECT string_agg(a.alias,', ' ORDER BY a.alias) FROM platform.company_alias a WHERE a.company_id=c.id) AS aliases,
  (SELECT count(*) FROM platform.master_signal s WHERE s.company_id=c.id) AS signals,
  (SELECT count(*) FROM platform.contact t WHERE t.company_id=c.id) AS contacts
FROM platform.company c LEFT JOIN platform.company p ON c.parent_id=p.id"""

CONTACT_LIST = """
SELECT t.*,tenant.already_client(c.id) AS already_client,c.legal_name AS company,c.industry,c.country AS company_country,ca.last_contacted,
 e.email,e.provider,e.provider_confidence,e.status,e.found,e.verified,e.verifier,e.source AS email_source,
 CASE WHEN e.email IS NULL THEN 'No email'
 WHEN e.status IN ('Opted out','Bounced','Invalid') THEN 'Blocked'
 WHEN e.verified IS NULL THEN 'Verify'
 WHEN current_date-e.verified>policy.verify_days THEN 'Re-verify'
 WHEN e.status='Risky' THEN 'Review' ELSE 'Reusable' END AS next_step
FROM platform.contact t JOIN platform.company c ON t.company_id=c.id
LEFT JOIN platform.contact_email e ON e.contact_id=t.id
LEFT JOIN tenant.contact_activity ca ON ca.contact_id=t.id
CROSS JOIN platform.match_policy policy"""

SIGNAL_LIST = """
SELECT m.id,m.company_id,tenant.already_client(c.id) AS already_client,c.legal_name AS company,c.country,c.city,c.industry,m.kind,
 m.headline,m.summary,m.type_version,m.event_date,m.confidence,m.custom,w.freshness,
 CASE WHEN m.state='Archived' THEN 'Archived'
 WHEN current_date-m.event_date>w.freshness THEN 'Stale' ELSE m.state END AS lifecycle,
 (SELECT string_agg(DISTINCT url,' ' ORDER BY url) FROM platform.signal_source l WHERE l.signal_id=m.id) AS sources
FROM platform.master_signal m JOIN platform.company c ON c.id=m.company_id JOIN platform.signal_window w ON m.kind=w.kind"""

REVIEW_LIST = (
    """
SELECT r.id,r.created_at,r.candidate_id,r.reason,r.similarity,r.incoming,
 s.headline,s.summary,s.event_date,s.kind,s.sources,s.company_id,s.company
FROM platform.duplicate_review r JOIN ("""
    + SIGNAL_LIST
    + """) s ON s.id=r.candidate_id WHERE r.decision IS NULL"""
)

LISTS = {
    "companies": (COMPANY_LIST, "legal_name,id", "industry country city domain"),
    "contacts": (
        CONTACT_LIST,
        "full_name,id,verified DESC NULLS LAST,email",
        "company_id company industry country role seniority status provider next_step",
    ),
    "signals": (
        SIGNAL_LIST,
        "event_date DESC,id",
        "company_id kind industry country city sources confidence lifecycle",
    ),
    "reviews": (REVIEW_LIST, "created_at,id", "company_id"),
}


def listing(db, tab, params):
    if tab not in LISTS:
        raise HTTPException(404)
    query, order, allowed = LISTS[tab]
    clauses = []
    values = []
    try:
        offset = max(0, int(params.get("offset", 0)))
        limit = min(500, max(1, int(params.get("limit", 25))))
        for k, v in params.items():
            if not v or k in ("offset", "limit"):
                continue
            if k == "q":
                clauses.append(
                    """EXISTS (SELECT FROM jsonb_each_text(to_jsonb(r)) x WHERE x.key NOT IN ('id','company_id','parent_id','name_key') AND strpos(lower(x.value),lower(%s))>0)"""
                )
            elif k in ("start", "end") and tab in ("signals", "contacts"):
                col = "event_date" if tab == "signals" else "last_contacted"
                clauses.append(col + (">=" if k == "start" else "<=") + "%s")
                v = date.fromisoformat(v)
            elif k in allowed.split():
                if k in (
                    "status",
                    "provider",
                    "lifecycle",
                    "confidence",
                    "company_id",
                    "next_step",
                ):
                    clauses.append(f"lower({k}::text)=lower(%s)")
                else:
                    clauses.append(f"strpos(lower({k}),lower(%s))>0")
            else:
                raise ValueError()
            values.append(v)
    except ValueError:
        raise HTTPException(422, "Invalid search filter.") from None
    where = " AND ".join(clauses) or "TRUE"
    rows = db.execute(
        f"""SELECT r.*,count(*) OVER() AS total_count FROM ({query}) r
    WHERE {where} ORDER BY {order} LIMIT %s OFFSET %s""",
        (*values, limit, offset),
    ).fetchall()
    total = rows[0]["total_count"] if rows else 0
    for row in rows:
        row.pop("total_count")
        row.pop("name_key", None)
    return {"rows": rows, "total": total}


def install(app, database, ready):
    from fastapi import Request

    def manage(user=Depends(ready), db=Depends(database)):
        if not user["platform_admin"]:
            raise HTTPException(403, "Platform Admin required.")
        # Serialize competing deduplication decisions through commit, including review.
        db.execute("SELECT pg_advisory_xact_lock(342172)")
        audit(db, user["id"], "Maintain master database")
        return db

    @app.get("/api/master/meta")
    def meta(db=Depends(database), user=Depends(ready)):
        return {
            "companies": db.execute(
                "SELECT id,legal_name,country FROM platform.company ORDER BY legal_name"
            ).fetchall(),
            "kinds": db.execute(
                "SELECT kind,freshness FROM platform.signal_window ORDER BY kind"
            ).fetchall(),
            "providers": db.execute(
                "SELECT name,reuse FROM platform.provider ORDER BY name"
            ).fetchall(),
            "policy": one(
                db,
                "SELECT days,review_at,merge_at,verify_days FROM platform.match_policy",
            ),
            "segments": db.execute(
                "SELECT name,filters FROM tenant.segment WHERE member_id=%s ORDER BY name",
                (user["id"],),
            ).fetchall(),
            "pending": one(
                db,
                "SELECT count(*) AS n FROM platform.duplicate_review WHERE decision IS NULL",
            )["n"]
            if user["platform_admin"]
            else 0,
        }

    @app.get("/api/master/{tab}")
    def records(tab: str, request: Request, db=Depends(database), user=Depends(ready)):
        if tab == "reviews" and not user["platform_admin"]:
            raise HTTPException(403)
        return listing(db, tab, request.query_params)

    @app.get("/api/master/contacts/{uid}")
    def history(uid: UUID, db=Depends(database), user=Depends(ready)):
        return db.execute(
            """SELECT v.email,v.provider,v.found,v.provider_confidence,v.status,v.verified,v.verifier,v.source,v.observed_at
           FROM platform.email_verification v JOIN platform.contact_email e ON e.email=v.email
           WHERE e.contact_id=%s ORDER BY v.observed_at DESC""",
            (uid,),
        ).fetchall()

    @app.get("/api/master/signals/{uid}")
    def sources(uid: UUID, db=Depends(database), user=Depends(ready)):
        return db.execute(
            "SELECT url,digest,observation,added_at FROM platform.signal_source WHERE signal_id=%s ORDER BY added_at DESC",
            (uid,),
        ).fetchall()

    @app.post("/api/master/companies")
    def add_company(d: Company, db=Depends(manage)):
        return company(db, d)

    @app.post("/api/master/contacts")
    def add_contact(d: Person, db=Depends(manage)):
        return contact(db, d)

    @app.post("/api/master/signals")
    def add_event(d: Event, db=Depends(manage)):
        return event(db, d)

    @app.patch("/api/master/signals/{uid}")
    def lifecycle(uid: UUID, d: State, db=Depends(manage)):
        return require(
            one(
                db,
                "UPDATE platform.master_signal SET state=%s WHERE id=%s RETURNING id",
                d.state,
                uid,
            )
        )

    @app.post("/api/master/reviews/{uid}")
    def resolve(uid: UUID, d: Decision, db=Depends(manage), user=Depends(ready)):
        r = require(
            one(
                db,
                "SELECT * FROM platform.duplicate_review WHERE id=%s FOR UPDATE",
                uid,
            )
        )
        if r["decision"] is not None:
            conflict("Review already resolved.")
        audit(db, user["id"], "Same event" if d.same else "Distinct events")
        incoming = Event.model_validate(r["incoming"])
        candidate = one(
            db, "SELECT * FROM platform.master_signal WHERE id=%s", r["candidate_id"]
        )
        # Another reviewer may already have resolved corroborating evidence.
        prior = one(
            db,
            """SELECT s.* FROM platform.signal_source l JOIN platform.master_signal s ON s.id=l.signal_id
           WHERE s.company_id=%s AND (l.canonical=%s OR l.digest=%s) AND (%s::int IS NULL OR s.kind=%s) ORDER BY l.added_at LIMIT 1""",
            incoming.company_id,
            r["canonical"],
            r["digest"],
            incoming.type_version,
            incoming.kind,
        )
        if prior and ((prior["id"] == candidate["id"]) != d.same):
            conflict(
                "This source was already assigned to another event. Check its source history."
            )
        saved = save_event(db, incoming, candidate if d.same else prior)
        db.execute(
            "UPDATE platform.duplicate_review SET decision=%s,decided_by=%s,decided_at=now(),result_id=%s WHERE id=%s",
            (d.same, user["id"], saved["id"], uid),
        )
        return saved

    @app.post("/api/master/segments")
    def segment(d: Segment, user=Depends(ready), db=Depends(database)):
        audit(db, user["id"], "Save contact segment")
        db.execute(
            """INSERT INTO tenant.segment(member_id,name,filters) VALUES(%s,%s,%s)
          ON CONFLICT(workspace_id,member_id,name) DO UPDATE SET filters=excluded.filters""",
            (user["id"], d.name, Jsonb(d.filters)),
        )
        return {"action": "Saved"}

    @app.patch("/api/master/providers")
    def provider(d: Reuse, db=Depends(manage)):
        return require(
            one(
                db,
                "UPDATE platform.provider SET reuse=%s WHERE name=%s RETURNING name",
                d.reuse,
                d.name,
            )
        )

    @app.patch("/api/master/policy")
    def rules(d: Rules, db=Depends(manage)):
        if d.review_at > d.merge_at:
            conflict("Review threshold must be at or below the merge threshold.")
        db.execute(
            "UPDATE platform.match_policy SET days=%s,review_at=%s,merge_at=%s,verify_days=%s",
            (d.days, d.review_at, d.merge_at, d.verify_days),
        )
        return {"action": "Saved"}

    @app.exception_handler(psycopg.IntegrityError)
    async def integrity(request, exc):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            {
                "detail": "Record conflict. Check the linked company, domain and contact details."
            },
            409,
        )

    @app.exception_handler(psycopg.errors.InsufficientPrivilege)
    async def restricted(request, exc):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            {"detail": "This record is restricted by its workspace or provider."}, 403
        )
