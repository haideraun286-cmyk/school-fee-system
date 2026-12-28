#!/usr/bin/env bash
# Daily database backup, run on the server by cron. Keeps the last 14 dumps.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p backups
set -a; . ./.env; set +a
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB" | gzip > "backups/schoolfee-$(date +%F).sql.gz"
ls -1t backups/schoolfee-*.sql.gz | tail -n +15 | xargs -r rm --
