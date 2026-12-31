#!/usr/bin/env bash
# Deploy or update SignalIQ on a Linux server.
# First run:  ./scripts/deploy.sh signaliq.example.com
# Updates:    git pull --ff-only && ./scripts/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  domain="${1:-}"
  if ! [[ "$domain" =~ ^[A-Za-z0-9.-]+$ ]]; then
    echo "First run needs the hostname: ./scripts/deploy.sh signaliq.example.com" >&2
    exit 1
  fi
  python3 setup.py
  printf 'SIGNALIQ_DOMAIN=%s\nCOMPOSE_FILE=compose.yaml:compose.production.yaml\n' "$domain" >> .env
  echo "Created .env. Keep a private copy: stored provider keys cannot be read without it."
elif [ -n "$(docker compose ps -q db)" ]; then
  ./scripts/backup.sh
fi

docker compose config --quiet
docker compose build
docker compose up -d --remove-orphans --wait --wait-timeout 300
docker compose ps
echo "Running at https://$(grep '^SIGNALIQ_DOMAIN=' .env | cut -d= -f2)"
