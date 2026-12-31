"""Read-only operational checks. Never print credentials, recipients or message bodies."""

import os
import sys

from db import connection, imr
from health import policy as safety
from jobs import cache
from mail_transport import oauth_config
from outreach import policy
from sales import one


def run():
    failures = []

    def verify(name, flag):
        print("PASS" if flag else "HOLD", name)
        if not flag:
            failures.append(name)

    with connection() as db:
        imr(db)
        verify(
            "Workspace isolation",
            (
                one(
                    db,
                    "SELECT bool_and(relrowsecurity AND relforcerowsecurity) AS ok FROM pg_class WHERE relnamespace='tenant'::regnamespace AND relname IN ('work_item','integration','route','attendance') AND relkind='r' HAVING count(*)=4",
                )
                or {}
            ).get("ok"),
        )
        verify(
            "Encrypted provider storage key",
            len(os.getenv("PROVIDER_ENCRYPTION_KEY", "")) >= 32,
        )
        verify("Secure cookies", os.getenv("SECURE_COOKIE", "").lower() == "true")
        verify("HTTPS origin", os.getenv("MAIL_ORIGIN", "").startswith("https://"))
        verify("Redis", cache.ping())
        verify("Scheduled worker heartbeat", cache.get("maintenance:last"))
        for role in ["Admin", "Manager"]:
            verify(
                "Active " + role,
                one(
                    db,
                    "SELECT id FROM tenant.member WHERE role=%s AND active AND NOT must_change",
                    role,
                ),
            )
        verify(
            "Commercial owner",
            one(
                db,
                "SELECT id FROM tenant.member WHERE commercial_owner AND active AND role='Manager'",
            ),
        )
        for provider in ["Gmail", "Microsoft"]:
            print(
                provider,
                "client configured" if oauth_config(provider) else "client missing",
            )
        p = policy(db)
        print("Live mail enabled", p["enabled"])
        print(
            "Mail limits",
            {k: p[k] for k in ("daily", "gap", "start", "end")},
            safety(db),
        )
        print(
            "Authenticated mailboxes",
            one(
                db,
                "SELECT count(*) AS n FROM tenant.mailbox WHERE cipher IS NOT NULL AND NOT paused AND problem IS NULL",
            )["n"],
        )
        print(
            "Active sources",
            one(db, "SELECT count(*) AS n FROM platform.source WHERE status='Active'")[
                "n"
            ],
        )
        print(
            "Pending calls",
            one(
                db,
                "SELECT count(*) AS n FROM tenant.work_item WHERE kind='Call' AND state='Awaiting result'",
            )["n"],
        )
    print(
        "This check does not contact live providers or validate DNS, backups or restores."
    )
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(run())
