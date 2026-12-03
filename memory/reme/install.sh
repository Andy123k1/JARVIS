#!/usr/bin/env bash
# Run inside guest 107 after staging the pilot files together.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"
exec 9>.install.lock
flock -n 9

workflow=JarvisHonchoDiag
n8n=jarvis-automation-n8n-1
for container in open-webui "$n8n"; do
    if [[ $(docker inspect -f '{{if index .NetworkSettings.Networks "ai-search"}}yes{{end}}' "$container") != yes ]]; then
        printf '%s must be present on the existing ai-search network.\n' "$container" >&2
        exit 1
    fi
done

if [[ ! -e reme.env ]]; then
    printf 'JARVIS_REME_TOKEN=%s\n' "$(openssl rand -hex 32)" > reme.env
fi
config=$(<reme.env)
if [[ ! $config =~ ^JARVIS_REME_TOKEN=([a-f0-9]{64})$ ]]; then
    printf 'Expected a single valid JARVIS_REME_TOKEN in reme.env.\n' >&2
    exit 1
fi
token=${BASH_REMATCH[1]}

chmod 0755 procedures
chmod 0644 procedures/honcho-vector-dimensions.md
docker compose --env-file reme.env up -d --build --wait --wait-timeout 90

printf '%s' "$token" | docker exec -i open-webui python3 -c '
from pathlib import Path
from tempfile import NamedTemporaryFile
import os
import sys

token = sys.stdin.buffer.read()
path = Path("/app/backend/data/.jarvis-reme-token")
with NamedTemporaryFile(dir=path.parent) as staged:
    staged.write(token)
    staged.flush()
    try:
        os.link(staged.name, path)
    except FileExistsError:
        pass
if path.read_bytes() != token:
    raise SystemExit("The existing Open WebUI ReMe credential differs from reme.env.")
os.chmod(path, 0o600)
'

existing=$(docker exec "$n8n" n8n list:workflow --onlyId)
if ! grep -Fxq "$workflow" <<< "$existing"; then
    printf '[{"id":"JarvisReMeRead01","name":"JARVIS ReMe Diagnostic","type":"httpHeaderAuth","data":{"name":"Authorization","value":"Bearer %s"}}]\n' "$token" | \
        docker exec -i "$n8n" n8n import:credentials --input=/dev/stdin
    { printf '['; cat reme-honcho-diagnostic.json; printf ']\n'; } | \
        docker exec -i "$n8n" n8n import:workflow --input=/dev/stdin
fi

printf 'ReMe is healthy. Publish JARVIS - Honcho startup diagnostic in n8n.\n'
printf 'Load %s/reme_procedure.py into the JARVIS Verified Procedures filter.\n' "$PWD"
