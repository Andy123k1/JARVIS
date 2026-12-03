#!/usr/bin/env bash
# Run on Proxmox. Pass the workspace's native_tts.py as the first argument.
set -euo pipefail
umask 077
voice_source=${1:?Pass the speech service source file}
folder=/opt/jarvis-voice-router

printf 'Paste the CachyOS pairing code and press Enter. Input is hidden.\n' >&2
IFS= read -rs pairing </dev/tty
printf '\n' >&2
pct exec 107 -- install -d -m 0700 "$folder"

printf '%s\n' "$pairing" | pct exec 107 -- python3 -c '
import base64
import ipaddress
import json
import re
import secrets
import ssl
import sys
from pathlib import Path

path = Path(sys.argv[1])
try:
    pairing = json.loads(base64.urlsafe_b64decode(sys.stdin.readline().strip()))
    if set(pairing) != {"desktop", "certificate", "desktop_key"}:
        raise ValueError()
    address = ipaddress.IPv4Address(pairing["desktop"])
    if not address.is_private or address.is_loopback or not re.fullmatch(r"[a-f0-9]{64}", pairing["desktop_key"]):
        raise ValueError()
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_verify_locations(cadata=pairing["certificate"])
except (ValueError, KeyError, TypeError, ssl.SSLError):
    raise SystemExit("Invalid desktop pairing code.") from None
config = json.loads(path.read_text()) if path.exists() else {"key": secrets.token_hex(32), "fallback_voice": "bm_george"}
config.update(pairing)
staged = path.with_suffix(".new")
staged.write_text(json.dumps(config), encoding="utf-8")
staged.chmod(0o444)
staged.replace(path)
' "$folder/config.json"
unset pairing
pct push 107 "$voice_source" "$folder/native_tts.py" --perms 0444

pct exec 107 -- bash -s <<'GUEST'
set -euo pipefail
folder=/opt/jarvis-voice-router
name=jarvis-voice-router
for container in open-webui jarvis-kokoro; do
    if [[ $(docker inspect -f '{{if index .NetworkSettings.Networks "ai-search"}}yes{{end}}' "$container") != yes ]]; then
        printf '%s must be attached to the existing ai-search network.\n' "$container" >&2
        exit 1
    fi
done
image=$(docker inspect -f '{{.Image}}' open-webui)
if docker container inspect "$name" >/dev/null 2>&1; then
    if [[ $(docker inspect -f '{{index .Config.Labels "com.jarvis.service"}}' "$name") != voice-router ]]; then
        printf 'A container with the voice-router name already exists.\n' >&2
        exit 1
    fi
    docker rm -f "$name" >/dev/null
fi
docker run -d --pull never --restart unless-stopped --name "$name" --label com.jarvis.service=voice-router \
    --network ai-search --read-only --cap-drop ALL --security-opt no-new-privileges \
    --user 65534:65534 -e PYTHONDONTWRITEBYTECODE=1 \
    --mount "type=bind,source=$folder/native_tts.py,target=/jarvis/native_tts.py,readonly" \
    --mount "type=bind,source=$folder/config.json,target=/jarvis/config.json,readonly" \
    --entrypoint python3 "$image" /jarvis/native_tts.py router /jarvis/config.json >/dev/null

docker exec -i open-webui python3 - <<'PY'
from http.client import HTTPConnection, HTTPException
import json
import time

for _ in range(12):
    connection = HTTPConnection("jarvis-voice-router", 8800, timeout=6)
    try:
        connection.request("GET", "/health")
        response = connection.getresponse()
        if response.status == 200:
            result = json.load(response)
            if result.get("desktop") != "reachable":
                reason = result.get("reason", "no connection details available")
                raise SystemExit(f"Router is running. Desktop check on port 8767 failed ({reason}). Check the desktop service before changing WebUI settings.")
            print("Open WebUI can reach the router, and the router authenticated to the desktop voice.")
            break
    except (OSError, HTTPException, ValueError):
        time.sleep(0.5)
    finally:
        connection.close()
else:
    raise SystemExit("Open WebUI could not reach the new speech router.")
PY
printf 'TTS API Base URL: http://jarvis-voice-router:8800/v1\n'
printf 'TTS API Key: '
python3 -c 'import json; print(json.load(open("/opt/jarvis-voice-router/config.json"))["key"])'
GUEST
