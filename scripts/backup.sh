#!/usr/bin/env bash
# Dump the database to backups/ and delete this script's own dumps older than KEEP_DAYS (14).
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
mkdir -p backups
file="backups/signaliq-$(date +%Y%m%d-%H%M%S).dump"
trap 'rm -f "$file.part"' EXIT
docker compose exec -T db pg_dump -U postgres -d signaliq -Fc > "$file.part"
mv "$file.part" "$file"
find backups -maxdepth 1 -name 'signaliq-*.dump' -mtime "+${KEEP_DAYS:-14}" -delete
echo "Backup saved: $file"
