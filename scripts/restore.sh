#!/usr/bin/env bash
# Load a dump into a new server. Refuses to touch a database that already has accounts.
# Usage: ./scripts/restore.sh backups/file.dump   (after the first deploy, before bootstrap.py)
set -euo pipefail
cd "$(dirname "$0")/.."
dump="${1:?Usage: ./scripts/restore.sh <file.dump>}"
[ -r "$dump" ] || { echo "Cannot read $dump" >&2; exit 1; }
sql() { docker compose exec -T db psql -X -q -v ON_ERROR_STOP=1 -U postgres "$@"; }

if [ "$(sql -d signaliq -Atc 'SELECT count(*) FROM tenant.member')" != 0 ]; then
  echo "This database already has accounts. Nothing was changed." >&2
  exit 1
fi
docker compose stop app worker scheduler
# Restore beside the empty database, then swap, so a failed restore changes nothing.
sql -d postgres -c 'DROP DATABASE IF EXISTS signaliq_restore' -c 'CREATE DATABASE signaliq_restore TEMPLATE template0'
if ! docker compose exec -T db pg_restore -U postgres -d signaliq_restore --no-owner --exit-on-error < "$dump"; then
  sql -d postgres -c 'DROP DATABASE signaliq_restore'
  docker compose start app worker scheduler
  echo "Restore failed. The original database is unchanged." >&2
  exit 1
fi
sql -d postgres -c 'DROP DATABASE signaliq' -c 'ALTER DATABASE signaliq_restore RENAME TO signaliq'
docker compose up -d --wait --wait-timeout 300
echo "Restored $dump. Sign in with the accounts it contains."
