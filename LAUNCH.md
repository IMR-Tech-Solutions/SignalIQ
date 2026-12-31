# SignalIQ deployment checklist

## Release decision

Keep live mail, calling, webhook exports and paid research disabled until their owners approve the corresponding checks. A working Cloud preview only verifies the temporary pilot. Use the server build for shared data. Never put customer data or tokens in the offline demo.

## Quick start on EC2

Launch Ubuntu 24.04 (x86-64) with at least 4 GB RAM (t3.medium) and a 30 GB encrypted gp3 disk. Attach an Elastic IP and point the hostname's A record to it. In the security group allow TCP 80 and 443 from anywhere and TCP 22 from your own IP only. Set instance metadata to IMDSv2 required with a hop limit of 1, so that containers cannot read instance credentials. Never open 5432 or 6379.

```sh
sudo apt-get update && sudo apt-get install -y git docker.io docker-compose-v2 docker-buildx
sudo usermod -aG docker $USER && exit      # then connect again
git clone <repository> signaliq && cd signaliq
./scripts/deploy.sh signaliq.example.com
docker compose exec app python bootstrap.py
```

To bring data from another installation, copy its dump to the server and run `./scripts/restore.sh <file.dump>` instead of bootstrap.py. If provider or mailbox credentials are stored in it, first put the old PROVIDER_ENCRYPTION_KEY in the new .env and run deploy.sh again.

Update with `git pull --ff-only && ./scripts/deploy.sh`, which backs up the database first. Schedule `scripts/backup.sh` daily with cron and copy the dumps and .env off the server. Reset a forgotten password with `docker compose exec app python reset_password.py`.

## Deploy on a dedicated Linux host

1. Provide a stable hostname with DNS pointing to the server. Permit inbound TCP 80 and 443 for Caddy. Restrict shell access, keep database and queue ports private, and restrict worker egress to approved public services. Keep a copy of the prior version, a restorable Postgres backup, Redis persistence and the matching encryption key before migrations.
2. Install Docker with Compose v2. On a new host run `python3 setup.py` once. For an existing installation preserve the existing .env and volumes. Protect .env with mode 0600. Set SIGNALIQ_DOMAIN to the hostname alone. Add approved OAuth settings from README.md. The production override sets secure cookies and the HTTPS origin.
3. Run the commands below from the project root. Use the same Compose project name and directory for upgrades. Run bootstrap only on an empty installation.

```sh
export COMPOSE_FILE=compose.yaml:compose.production.yaml
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
docker compose exec app python bootstrap.py
docker compose exec app python preflight.py
```

4. After the first minute verify the scheduler heartbeat. Check the signed-out site over HTTPS and confirm /api/ops/today returns 401. Verify the certificate, domain, redirects, login and sign-out in a second browser. Store recovery credentials privately. Set up database backups and complete a restore rehearsal on an isolated host with outbound access disabled.
5. Create named team accounts. Designate the commercial owner, require password changes, set workspace time zone and verify role restrictions. Review the IMR profile, service wording, references, rate card, GST and unsigned proposal defaults. Validate contact export, deletion and retention procedures, including copies in audit history, before importing personal data.
6. Approve source terms and activate a small set. Check ingestion, deduplication, provenance, 90-day freshness and the 80-point service threshold. Check the dossier before using compatibility. Test each configured AI task with a small cost ceiling and a known record. Verify every suggested fact and the rejection path. Test Hunter separately if enabled.
7. Use controlled test accounts for live provider acceptance. Check SPF, DKIM, DMARC, inbox sync, Google and Microsoft consent and free/busy, revocation, opt-out and cross-workspace suppression. Confirm the 5/day warm-up, +5 weekly, ceiling 50, three-minute spacing, 09:00–17:00 recipient hours, three per domain and bounce pause above 3% after 20 sends in seven days. Confirm digest delivery, replay protection and webhook signatures with a staging receiver before any real customer traffic.
8. Verify an enquiry through qualification, proposal review and an unsigned PDF. Check the handoff, loss reasons and scorecard. Have owners review association contact details, session imports, content attribution and the learning minimum. Leave the separate USA, UK and GCC campaign targets unset until a Manager selects them.

## Rollback

Disable delivery and outbound connections, stop scheduler and workers, preserve logs privately and take a fresh snapshot. Roll back the application with its matching database backup if schema compatibility is uncertain. Reconcile any pending sends and external receipts before resuming workers. Never discard the encryption key or run Compose down with volume deletion.

## Known limits

The voice adapter is simulated. CRM stores settings without live sync. Watchlist source paths require terms review. Alerts in Today refresh every minute while visible. The language field informs the voice brief. Automatic bilingual email drafting, fully automated personal-data erasure across history and a production-scale webhook queue are outstanding. The local tests use simulated external providers. Production readiness requires separate live acceptance.

## Acceptance evidence for IMR

| Principle | Repeatable local check | Still needs a live decision |
| --- | --- | --- |
| Only sourced claims | In tests/test_growth.py and tests/test_drafts.py, unsupported claims fail, changes invalidate stale evidence, and private references stay restricted. | Inspect a real IMR reference, its disclosure permission and one generated proposal with the responsible reviewer. |
| Named approval for external actions | tests/test_mail.py checks approval modes, stops, suppression, send windows and uncertain delivery. tests/test_steps.py checks explicit asset approval, mandatory AI disclosure, country clearance, duplicate ticks and manual tasks. | Confirm actual country registry evidence and consent with the business owner. Authorise each recipient, provider and export destination. |
| Humans decide fit, scope and price | tests/test_sales.py exercises qualification through cash and editable GST. tests/test_operations.py keeps a new enquiry in Nurture, tests role limits and verifies private assets are hidden from Executives. | Appoint the commercial owner. Review the initial service catalogue, fee bands, thresholds and project permissions. |
| Learn from outcomes | In Operations, examine reply and meeting sample counts, record a decision and check the ledger. Compare signed bookings to the scorecard and actual receipts to the ledger. | Confirm reporting and exchange rates using real invoices and provider bills before relying on acquisition costs. |
| Connections remain controlled | tests/test_operations.py checks both calendar flows with simulated responses, rejects repeated OAuth state, rotates API tokens and validates a simulated signed webhook. | Check provider consent, delivery, revocation and actual public HTTPS callbacks in the target deployment. |

## Moving the release when repository access is restored

The source ZIP contains the runnable project. The separate Git bundle preserves the main branch and its full history. To publish from a trusted computer with repository write access, use a new directory and a normal fast-forward push. If the remote moved, examine and integrate those changes first.

```sh
git clone -b main SignalIQ-Stage-28.bundle signaliq-release
cd signaliq-release
git remote set-url origin https://github.com/akshayimrtech/signaliq-chatgpt.git
git fetch origin
git push origin main:main
```
