#!/usr/bin/env bash
# Runs ON THE SERVER (GitHub Actions calls it over SSH after the tests pass).
set -euo pipefail
cd "$(dirname "$0")/.."

git pull --ff-only
docker compose -f docker-compose.prod.yml up -d --build --remove-orphans

# Wait until the site answers (migrations run when the web container starts).
for i in $(seq 1 30); do
  if docker compose -f docker-compose.prod.yml exec -T web \
       python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/students/login/')" >/dev/null 2>&1; then
    echo "Deploy OK ($(git rev-parse --short HEAD))"
    docker image prune -f >/dev/null
    exit 0
  fi
  sleep 2
done
echo "Deploy FAILED: site did not come up. Last logs:" >&2
docker compose -f docker-compose.prod.yml logs --tail=40 web >&2
exit 1
