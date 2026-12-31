"""Queue IMR's official public pages for human review, without creating approved entries."""

from db import audit, connection, imr

PAGES = (
    "https://www.introspectivemarketresearch.com/",
    "https://introspectivemarketresearch.com/our-company/",
    "https://introspectivemarketresearch.com/services/",
)


def queue(db):
    imr(db)
    audit(db, "profile-seed", "Queue official IMR profile sources for Manager review")
    db.execute("SELECT pg_advisory_xact_lock(783031)")
    count = 0
    for url in PAGES:
        count += db.execute(
            """INSERT INTO tenant.profile_source(title,url)
           SELECT %s,%s WHERE NOT EXISTS(SELECT FROM tenant.profile_source WHERE url=%s AND status<>'Failed')""",
            (url, url, url),
        ).rowcount
    return count


if __name__ == "__main__":
    with connection() as db:
        print(f"{queue(db)} pages queued. Check Company Profile → Imports.")
