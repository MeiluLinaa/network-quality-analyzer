#!/usr/bin/env bash
# Isolated Compose project. Never reuse the developer's volume.
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_PROJECT_NAME="signaltest$(date +%s)$$"
export DB_PASSWORD="${DB_PASSWORD:-$(openssl rand -hex 24)}"
trap 'docker compose down -v --remove-orphans' EXIT
docker compose up -d --build --wait --wait-timeout 120
ready() {
  curl --retry 30 --retry-all-errors --max-time 4 --retry-delay 1 -fsS http://127.0.0.1:8000/openapi.json >/dev/null
}
ready
python3 - <<'PY'
from urllib.request import urlopen
import json
base="http://127.0.0.1:8000"
assert json.load(urlopen(base+"/seed", data=b"",timeout=30))["inserted"]==720
assert json.load(urlopen(base+"/seed", data=b"",timeout=30))["duplicates"]==720
with urlopen(base+"/stream?after=719", timeout=10) as r:
    assert r.readline().strip()==b"id: 720"
    assert json.loads(r.readline().decode().removeprefix("data: "))["id"]==720
PY
test "$(docker compose exec -T db psql -U postgres -Atc 'SELECT count(*) FROM events')" = 720
docker compose up -d --force-recreate --no-deps api
ready
curl -fsS 'http://127.0.0.1:8000/events?after=719' | python3 -c 'import json,sys; assert [x["id"] for x in json.load(sys.stdin)]==[720]'
echo 'Verified 720 rows in PostgreSQL, idempotency, SSE and API recreation.'
