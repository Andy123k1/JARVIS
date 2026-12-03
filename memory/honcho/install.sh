#!/usr/bin/env bash
# Run inside the guest that hosts Open WebUI and the ai-search Docker network.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"

if [[ $(docker inspect open-webui --format '{{with index .NetworkSettings.Networks "ai-search"}}yes{{end}}') != yes ]]; then
    printf '%s\n' 'Open WebUI must be connected to its existing ai-search network.' >&2
    exit 1
fi

owner="${JARVIS_WEBUI_OWNER_ID:-}"
if [[ -z "$owner" ]]; then
    owner=$(docker exec -i open-webui python3 - <<'PY'
import sqlite3

with sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True) as db:
    admins = db.execute('SELECT id FROM "user" WHERE role = ?', ("admin",)).fetchall()
if len(admins) != 1:
    raise SystemExit("Set JARVIS_WEBUI_OWNER_ID to the intended Open WebUI administrator's user ID.")
print(admins[0][0])
PY
)
fi

if [[ ! -f honcho.env ]]; then
    python3 - <<'PY'
import os
import secrets
from tempfile import NamedTemporaryFile

with NamedTemporaryFile(mode="w", dir=".", prefix=".honcho-env-", delete=False) as env:
    env.write(f"JARVIS_HONCHO_DB_PASSWORD={secrets.token_hex(24)}\n")
    env.write(f"JARVIS_HONCHO_JWT_SECRET={secrets.token_hex(32)}\n")
os.replace(env.name, "honcho.env")
PY
fi

python3 prepare_ollama.py "${JARVIS_HONCHO_OLLAMA_HOST:-192.168.68.84}" "${JARVIS_HONCHO_MODEL:-qwen3:14b}"
python3 prepare_tokenizer_cache.py tokenizers
compose=(docker compose --env-file honcho.env -f compose.yaml)
"${compose[@]}" up -d --wait --wait-timeout 120

"${compose[@]}" exec -T api python - < provision.py | docker exec -i open-webui python3 -c '
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import ProxyHandler, build_opener
from uuid import UUID

owner = str(UUID(sys.argv[1]))
credential = json.load(sys.stdin)
if not isinstance(credential.get("token"), str) or not credential["token"]:
    raise SystemExit("The Honcho scoped credential could not be provisioned.")
with build_opener(ProxyHandler({})).open("http://jarvis-honcho-api:8000/health", timeout=5) as response:
    if json.load(response)["status"] != "ok":
        raise SystemExit("Open WebUI could not reach the Honcho API.")
credential["owner_id"] = owner
config = Path("/app/backend/data/.jarvis-honcho.json")
if config.exists():
    previous = json.loads(config.read_text())
    if previous["owner_id"] != owner:
        raise SystemExit("The existing Honcho workspace belongs to a different Open WebUI account.")
    credential["review_key"] = previous.get("review_key") or previous["token"]
with NamedTemporaryFile(mode="w", dir=config.parent, prefix=".jarvis-honcho-", delete=False) as staged:
    json.dump(credential, staged)
os.replace(staged.name, config)
' "$owner"

printf '\n%s\n' 'Honcho is healthy and reachable from Open WebUI.' \
    'Attach the JARVIS Honcho Memory filter to the JARVIS model (ID: jarvis).'
