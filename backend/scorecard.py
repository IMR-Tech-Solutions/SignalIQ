"""Count observed activity in workspace time, independently of current pipeline state."""

from collections import Counter, defaultdict
from datetime import timedelta
from decimal import Decimal

from sales import config, many, one

GOALS = {
    "Signal prospects": 250,
    "New partners": 25,
    "Reactivation touches": 25,
    "Association contacts": 5,
    "Partner meetings": 2,
    "Qualified": 4,
    "Proposals": 2,
    "Videos": 3,
}
PLAN = {
    "bookings": 1000000,
    "budget": 25000,
    "india": 25,
    "international": 25,
    "partners": 5,
    "minute": 0,
    "credit": 0,
    "fx": 0,
}
CHANNELS = ["Signal", "Partner", "Reactivation", "Association", "Awareness", "Manual"]


def channel(k):
    return next((v for v in CHANNELS if k.lower().startswith(v.lower())), k)


def view(db, u, days):
    db.execute(
        "SELECT set_config('TimeZone',(SELECT timezone FROM tenant.setting),true)"
    )
    today = one(db, "SELECT current_date AS d")["d"]
    week = today - timedelta(days=today.weekday())
    month = today.replace(day=1)
    start = today - timedelta(days=days - 1)
    manager = u["role"] != "Executive"
    plan = config(db, "goals", PLAN)
    goals = config(db, "weekly", GOALS)
    owners = config(db, "owners", {})
    baseline = config(db, "baseline", {"Signal": [200, 2]})
    counts = Counter()
    daily = Counter()
    money = Counter()
    channels = defaultdict(Counter)
    for k in CHANNELS:
        channels[k]

    def count(actor, key, when, n=1):
        if when and when >= week - timedelta(days=7):
            for tag in ("", str(actor)):
                counts[tag, key, when >= week] += n

    def visible(owner):
        return manager or owner == u["id"]

    for r in many(
        db,
        """SELECT m.actor,m.sent_at::date AS day,m.day_offset,s.id,c.country,CASE WHEN w.partner_id IS NOT NULL THEN 'Partner' WHEN draft.inputs#>>'{evidence,why,association}'='true' THEN 'Association' WHEN w.relationship_id IS NOT NULL THEN 'Reactivation' ELSE 'Signal' END AS channel FROM tenant.mail_message m JOIN tenant.mail_sequence s ON s.id=m.sequence_id JOIN tenant.workspace_signal w ON w.signal_id=m.signal_id JOIN tenant.email_draft draft ON draft.signal_id=m.signal_id AND draft.version=m.version JOIN platform.company c ON c.id=s.company_id WHERE m.sent_at>=%s""",
        start,
    ):
        if not visible(r["actor"]):
            continue
        k = r["channel"]
        x = channels[k]
        x["touches"] += 1
        if not r["day_offset"]:
            x["prospects"] += 1
            if k == "Association":
                count(r["actor"], "Association contacts", r["day"])
            if k == "Signal":
                count(r["actor"], "Signal prospects", r["day"])
                if r["day"] == today:
                    daily[
                        "india" if r["country"].lower() == "india" else "international"
                    ] += 1
        if k == "Reactivation":
            count(r["actor"], "Reactivation touches", r["day"])
    for r in many(
        db, "SELECT owner_id,created_at::date AS day,active_since FROM tenant.partner"
    ):
        if not visible(r["owner_id"]):
            continue
        count(r["owner_id"], "New partners", r["day"])
        if r["active_since"] and r["active_since"] >= today - timedelta(days=89):
            daily["partners"] += 1
    for r in many(
        db,
        "SELECT actor,occurred_at::date AS day FROM tenant.partner_event WHERE kind='Meeting' AND occurred_at>=%s",
        start,
    ):
        if visible(r["actor"]):
            count(r["actor"], "Partner meetings", r["day"])
    pipeline = []
    deals = []
    for r in many(
        db,
        """SELECT d.id,d.owner_id,d.stage,d.channel,d.data->>'cost' AS cost,d.data->>'value' AS value,d.data->>'close' AS close,d.data->>'action' AS action,d.data->>'due' AS due,c.legal_name AS company,m.name AS owner,d.created_at::date AS day,
 (SELECT min(at)::date FROM tenant.sales_event WHERE deal_id=d.id AND kind='qualify') AS qualified,
 (SELECT min(shared_at)::date FROM tenant.proposal WHERE deal_id=d.id AND kind='Proposal') AS proposed,
 (SELECT kind FROM tenant.reply_review WHERE sequence_id::text=d.origin ORDER BY at DESC LIMIT 1) AS outcome
 FROM tenant.deal d JOIN platform.company c ON c.id=d.company_id JOIN tenant.member m ON m.id=d.owner_id ORDER BY stage,company""",
    ):
        if not visible(r["owner_id"]):
            continue
        deals.append(r)
        if r["stage"] not in (
            "Closed lost",
            "Nurture",
            "Delivered",
            "Signed",
            "Delivery handover",
        ):
            pipeline.append(r)
        x = channels[channel(r["channel"])]
        if r["day"] >= start:
            if r["channel"].endswith(" reply"):
                x["replies"] += 1
                if r["outcome"] in ("Interested", "Plan or proposal", "Information"):
                    x["positive"] += 1
            else:
                x["prospects"] += 1
        for key, label in [("qualified", "Qualified"), ("proposed", "Proposals")]:
            count(r["owner_id"], label, r[key])
            if r[key] and r[key] >= start:
                x[key] += 1
                if key == "qualified":
                    x["pipeline"] += Decimal(r["value"] or 0)
    for r in many(
        db,
        "SELECT l.*,d.channel,d.owner_id,d.data->>'cost' AS cost FROM tenant.ledger l JOIN tenant.deal d ON d.id=l.deal_id WHERE day>=%s",
        min(month, start),
    ):
        if not visible(r["owner_id"]):
            continue
        if r["day"] >= month:
            money[r["kind"]] += r["amount"]
        if r["kind"] == "Booking" and r["day"] >= start:
            x = channels[channel(r["channel"])]
            x["wins"] += 1
            x["value"] += r["amount"]
            if r["cost"] is not None:
                x["margin"] += r["amount"] - Decimal(r["cost"])
                x["costed"] += 1
    entries = many(
        db,
        "SELECT * FROM tenant.activity WHERE day>=%s ORDER BY day DESC",
        min(start, month),
    )
    for r in entries:
        if not visible(r["owner_id"]):
            continue
        k = r["kind"]
        n = r["n"]
        x = channels[r["channel"]]
        if k in goals:
            count(r["owner_id"], k, r["day"], n)
        if k == "Call minutes" and not plan["minute"] and r["day"] >= month:
            money["unpricedMinutes"] += n
        cost = (
            n
            if k == "Expense"
            else n * Decimal(str(plan["minute"]))
            if k == "Call minutes"
            else 0
        )
        if r["day"] >= month:
            money[k] += cost
        if r["day"] >= start:
            x["spend"] += cost
            if k == "Hours":
                x["hours"] += n
            if k == "Association contacts":
                x["prospects"] += n
    weekly = []
    for k, t in goals.items():
        owner = owners.get(k, "")
        if not manager and owner and owner != str(u["id"]):
            continue
        actual = counts[owner, k, True]
        weekly.append(
            {
                "metric": k,
                "owner": owner,
                "target": t,
                "actual": actual,
                "gap": max(0, t - actual),
                "trend": actual - counts[owner, k, False],
            }
        )
    if manager:
        for table in [
            "tenant." + s + "_call"
            for s in (
                "dossier",
                "draft",
                "studio",
                "match",
                "project",
                "compatibility",
                "partner",
            )
        ] + (["platform.model_call"] if u["platform_admin"] else []):
            r = one(
                db,
                f"SELECT sum(cost) AS cost,count(*) FILTER(WHERE cost IS NULL) AS unknown FROM {table} WHERE created_at>=%s",
                month,
            )
            money["modelUnits"] += r["cost"] or 0
            money["unpricedCalls"] += r["unknown"]
        money["credits"] = (
            one(
                db,
                "SELECT sum(credits) AS n FROM tenant.provider_call WHERE started_at>=%s",
                month,
            )["n"]
            or 0
        )
        money["priced"] = (
            money["Expense"]
            + money["Call minutes"]
            + money["credits"] * Decimal(str(plan["credit"]))
            + money["modelUnits"] * Decimal(str(plan["fx"]))
        )
    breakdown = [
        {
            "owner": uid,
            "metric": k,
            "actual": counts[uid, k, True],
            "trend": counts[uid, k, True] - counts[uid, k, False],
        }
        for uid in sorted({tag for tag, _, _ in counts if tag})
        for k in goals
        if counts[uid, k, True] or counts[uid, k, False]
    ]
    return {
        "byOwner": breakdown,
        "plan": plan,
        "goals": goals,
        "owners": owners,
        "baseline": baseline,
        "channels": channels,
        "weekly": weekly,
        "daily": daily,
        "money": money,
        "pipeline": pipeline,
        "deals": deals,
        "entries": [r for r in entries if visible(r["owner_id"])],
        "today": today,
        "week": week,
    }
