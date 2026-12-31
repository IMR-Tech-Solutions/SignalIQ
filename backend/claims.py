"""A separate, fail-closed evidence pass. Proposed work is not a historical claim."""

import re

import dossiers
from fastapi.responses import JSONResponse
from psycopg.types.json import Jsonb
from sales import many


def norm(t):
    return " ".join(re.findall(r"\w+|[%₹$]", str(t).casefold()))


def record(db, owner, kind, ref, checks):
    db.execute(
        "INSERT INTO tenant.claim_review(owner_id,kind,ref,checks) VALUES(%s,%s,%s,%s)",
        (owner, kind, str(ref), Jsonb(checks)),
    )


def line(text, source):
    return {"ok": bool(source), "text": text, "source": source or "Unsupported"}


def question(t):
    return t.endswith("?") and not re.search(
        r"\b(since|given|already|recently|reported|leading|fastest|largest|based on|now that|as you|after your|we have|we are|we can|has|had|built|worked|helped|served|raised|launched|expanded|opened|won|grew)\b",
        t,
        re.I,
    )


def email(db, owner, e, project, service, c):
    s = e["signal"]
    rows = [
        line(s["headline"] + " · " + s["event_date"], s["kind"] + " · " + s["id"]),
        line(
            c["subject"],
            s["id"]
            if set(norm(c["subject"]).split()) <= set(norm(s["headline"]).split())
            else None,
        ),
        line(
            service["title"] + " · " + service["wording"],
            "Service " + str(service["id"]),
        ),
        line(
            project["title"] + " · " + project["label"],
            project["permission"] + " · " + str(project["id"]),
        ),
    ]
    for t in [c["question"], c["ask"], *(a["body"] for a in c["steps"])]:
        rows.append(line(t, "Question" if question(t) else None))
    record(db, owner, s["kind"], s["id"], rows)
    return [{"ok": r["ok"], "text": r["source"] + " · " + r["text"]} for r in rows]


def evidence(db, cid):
    rows = [
        (r["source"] + " · " + r["id"], r["text"].split(" · ", 1)[-1])
        for r in dossiers.safe(db, cid)
    ]
    for r in many(
        db,
        "SELECT id,section,title,data FROM tenant.profile_entry WHERE active AND section<>'Voice and tone'",
    ):
        rows.extend(
            (r["section"] + " · " + str(r["id"]), v)
            for v in [r["title"], *r["data"].values()]
            if isinstance(v, str)
        )
    rows.extend(
        (str(r["id"]), r["title"])
        for r in many(
            db,
            "SELECT id,title FROM tenant.project WHERE permission<>'Do not reference'",
        )
    )
    rows.extend(
        (str(r["id"]), r["headline"])
        for r in many(
            db,
            "SELECT id,headline FROM platform.master_signal WHERE company_id=%s AND state<>'Archived'",
            cid,
        )
    )
    return rows


def statements(parts, refs):
    rows = []
    for label, value in parts.items():
        for t in re.split(r"(?<=[.!?])\s+|[\n;]+", value):
            t = t.strip()
            if not t:
                continue
            source = next(
                (key for key, text in refs if norm(t) and norm(t) == norm(text)), None
            )
            if not source and (
                question(t)
                or re.fullmatch(
                    r"(?:dear|hello|hi) [\w .,-]+|(?:best |kind )?regards[,!]?|thank you[.!]?",
                    t,
                    re.I,
                )
            ):
                source = "Correspondence"
            if not source and not re.search(
                r"\b(is|are|was|were|have|has|had|did|can|do|does|experience|leader|leading|best|largest|top|first|guarantee\w*|more than|over|since|[a-z]+ed|leads|offers|serves|holds|operates|produces|owns)\b|\d|[%$₹]",
                t,
                re.I,
            ):
                if re.match(
                    r"^(?:confirm|study|review|research|assess|estimate|analyse|analyze|map|interview|identify|please|we (?:will|propose)|to |conduct|evaluate|deliver|compare|validate|measure)\b",
                    t,
                    re.I,
                ) or (label in ("title", "scope") and len(t.split()) <= 5):
                    source = "Proposed scope"
            rows.append(line(label + " · " + t, source))
    return rows


def review(db, p, r, message=None):
    c = r["content"]
    refs = evidence(db, p["company_id"])
    refs.extend(
        ("Confirmed brief " + str(p["id"]), t)
        for v in c["brief"].values()
        if isinstance(v, str)
        for t in re.split(r"(?<=[.!?])\s+|[\n;]+", v)
    )
    refs.extend(
        ("Service method " + c["service"], v)
        for v in c["method"].values()
        if isinstance(v, str)
    )
    if message is not None:
        parts = {"Email": message}
        refs.append(("Document " + r["ref"], "Please review " + r["ref"]))
    else:
        parts = {k: c[k] for k in ("title", "scope", "letter", "annex", "questions")}
        parts.update(c["sections"])
        for i, o in enumerate(c["options"]):
            parts["Option " + str(i + 1)] = o["scope"]
    rows = statements(parts, refs)
    if message is None:
        for k in ("timeline", "figures"):
            for t in c[k].splitlines():
                planned = re.fullmatch(r"[\w &-]+\s*\|\s*\d+(?:\s*\|\s*\d+)?", t) and (
                    k == "timeline"
                    or re.match(
                        r"^(sites|interviews|respondents|samples?|weeks?|surveys|visits)\b",
                        t,
                        re.I,
                    )
                )
                rows.append(
                    line(
                        t,
                        "Plan · " + r["ref"]
                        if planned
                        else next((key for key, v in refs if norm(t) == norm(v)), None),
                    )
                )
    record(
        db, p["owner_id"], "Proposal email" if message else r["kind"], r["ref"], rows
    )
    bad = [v["text"] for v in rows if not v["ok"]]
    if bad:
        return JSONResponse(
            {
                "detail": "Unsupported claim · "
                + bad[0]
                + ". Remove it or use the exact wording of a confirmed source. See Claim checks."
            },
            status_code=409,
        )
