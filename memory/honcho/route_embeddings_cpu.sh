#!/usr/bin/env bash
# Run inside the existing Honcho guest after approval for the API and worker restart.
set -euo pipefail
umask 077
cd /opt/jarvis-honcho
exec 9>.honcho-upgrade.lock
flock -n 9

compose=(docker compose --env-file honcho.env -f compose.yaml)
endpoint=jarvis-honcho-cpu-embeddings
volume=${endpoint}-models
label=io.jarvis.role=honcho-cpu-embeddings
image=docker.io/ollama/ollama:0.40.19@sha256:937b59fe25ffdcc9da5bb392243d72f18b2b8e5ddfdd7a29f015ef8e79fb5ba3
model=qwen3-embedding:0.6b
digest=ac6da0dfba84a81fdbfbaf330198c33cd77c4cdfc53e8bc50eb581914a15621d
model_store=/root/.ollama/models

restart_honcho() {
    "${compose[@]}" config --quiet &&
        "${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 api deriver
}

apply_routing() {
    python3 - "$1" "$2" <<'PYTHON'
import os
import re
import stat
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

old, new = (Path(path).read_text() for path in sys.argv[1:])
target = Path("compose.yaml")
content = target.read_text()
key = re.compile(r"^  (?:EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL|NO_PROXY|no_proxy):[^\n]+$", re.M)
expected, replacement = key.findall(old), key.findall(new)
if len(expected) != 3 or len(replacement) != 3:
    raise SystemExit("The saved embedding route is incomplete.")
if key.findall(content) == replacement:
    raise SystemExit(0)
if key.findall(content) != expected:
    raise SystemExit("The embedding route or proxy settings differ from the saved version.")
values = dict(zip(expected, replacement))
with NamedTemporaryFile(mode="w", dir=target.parent, prefix=".embedding-route-", delete=False) as staged:
    staged.write(key.sub(lambda found: values[found[0]], content))
    os.fchmod(staged.fileno(), stat.S_IMODE(target.stat().st_mode))
Path(staged.name).replace(target)
PYTHON
}

stop_cpu() {
    if [[ $(docker inspect --format '{{index .Config.Labels "io.jarvis.role"}}' "$endpoint" 2>/dev/null || true) == honcho-cpu-embeddings ]]; then
        docker rm -f "$endpoint" >/dev/null
    fi
}

restore_route() {
    apply_routing "$backup/compose.cpu.yaml" "$backup/compose.yaml" && restart_honcho && stop_cpu
}

if [[ ${1:-} == --rollback ]]; then
    backup=$(realpath -e -- "${2:?Supply the printed backup directory.}")
    case "$backup" in
        "$PWD"/backups/embedding-route.*) restore_route ;;
        *) printf '%s\n' 'Choose an embedding route backup from this installer.' >&2; exit 1 ;;
    esac
    printf '%s\n' 'Restored desktop embeddings and stopped the CPU endpoint.'
    exit 0
fi

validate_endpoint() {
    "${compose[@]}" exec -T "$1" python - "$2" "$endpoint" "$model" "$digest" <<'PYTHON'
import json
import math
import os
import re
import sys
from urllib.request import ProxyHandler, Request, build_opener

phase, host, model, digest = sys.argv[1:]
base = f"http://{host}:11434"
client = build_opener(ProxyHandler({}))

def request(path, data=None, *, origin=base):
    payload = json.dumps(data).encode() if data is not None else None
    with client.open(Request(origin + path, payload, {"Content-Type": "application/json"}), timeout=30) as response:
        return json.load(response)


def check_digest(origin, label):
    models = [item for item in request("/api/tags", origin=origin)["models"] if item.get("name") == model]
    if not models:
        raise SystemExit(f"{label} has no installed {model} tag.")
    digests = {str(item.get("digest", "")).removeprefix("sha256:") for item in models}
    if any(not re.fullmatch(r"[0-9a-f]{64}", value) for value in digests):
        raise SystemExit(f"{label} returned an invalid model digest.")
    if digests != {digest}:
        raise SystemExit(f"{label} digest(s): {', '.join(sorted(digests))}\nValidated digest: {digest}")
    print(f"{label} model digest: {digest}")


if phase == "live" and os.environ.get("EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL") != base + "/v1":
    raise SystemExit("The live Honcho container did not receive the CPU embedding URL.")
if request("/api/version").get("version") != "0.40.19":
    raise SystemExit("Unexpected CPU Ollama version.")
if phase == "staged":
    current = os.environ.get("EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL", "").rstrip("/")
    if not current.endswith("/v1"):
        raise SystemExit("Could not identify the current desktop embedding API.")
    check_digest(current.removesuffix("/v1"), "Current desktop")
check_digest(base, "CPU endpoint")
vector = request("/v1/embeddings", {"model": model, "input": ["JARVIS embedding readiness"],
                                     "encoding_format": "float"})["data"][0]["embedding"]
if len(vector) != 1024 or not all(math.isfinite(value) for value in vector):
    raise SystemExit("Expected a finite 1,024-dimensional embedding.")
if not any(item.get("name") == model and item.get("size_vram") == 0 for item in request("/api/ps")["models"]):
    raise SystemExit("The staged model did not report CPU-only residency.")
print("CPU endpoint verified: matching digest, 1,024 dimensions and zero VRAM.")
PYTHON
}

recall() {
    docker exec -i open-webui python3 - <<'PYTHON'
import json
from pathlib import Path
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener

key = json.loads(Path("/app/backend/data/.jarvis-honcho.json").read_text())["token"]
base = "http://jarvis-honcho-api:8000/v3/workspaces/jarvis-experimental"
client = build_opener(ProxyHandler({}))
query = "Linux desktop workflow and interface preferences"

def read(path, data):
    start = perf_counter()
    request = Request(base + path, json.dumps(data).encode(),
                      {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with client.open(request, timeout=3) as response:
        result = json.load(response)
    if not isinstance(result, list):
        raise SystemExit("Unexpected Honcho retrieval response.")
    return len(result), (perf_counter() - start) * 1000

count, ms = read("/search", {"query": query, "limit": 8})
if not count:
    raise SystemExit("Honcho did not return message matches for the stored-index probe.")
print(f"Live message search: {count} hits in {ms:.1f} ms.")
for peer in ("jarvis-user", "jarvis-assistant"):
    count, ms = read("/conclusions/query", {"query": query, "top_k": 3, "distance": 0.45,
                     "filters": {"observer_id": peer, "observed_id": peer}})
    print(f"Live {peer} conclusions: {count} hits in {ms:.1f} ms.")
PYTHON
}

if [[ ${1:-} == --check ]]; then
    validate_endpoint api live
    validate_endpoint deriver live
    recall
    exit 0
fi
if [[ $# -ne 0 ]]; then
    printf '%s\n' 'Run without arguments, with --check, or with --rollback and a backup directory.' >&2
    exit 1
fi

if docker container inspect "$endpoint" >/dev/null 2>&1; then
    printf '%s\n' 'The CPU endpoint name is already in use. Run --check to verify an existing cutover.' >&2
    exit 1
fi
database=$("${compose[@]}" ps -q database)
network=$(docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}' "$database")
if [[ $(docker network inspect --format '{{.Internal}} {{index .Labels "com.docker.compose.network"}}' "$network") != 'true data' ]]; then
    printf '%s\n' 'Could not verify the existing private Honcho data network.' >&2
    exit 1
fi
recall

mkdir -p backups
backup=$(mktemp -d "$PWD/backups/embedding-route.XXXXXX")
cp -- compose.yaml "$backup/compose.yaml"
"${compose[@]}" exec -T database pg_dump -U honcho -d honcho -Fc > "$backup/honcho.dump"
printf 'Backups are in %s\n' "$backup"

python3 - "$backup" "$endpoint" <<'PYTHON'
import sys
from pathlib import Path

backup, endpoint = Path(sys.argv[1]), sys.argv[2]
content = (backup / "compose.yaml").read_text()
old = "  EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL: http://${JARVIS_HONCHO_OLLAMA_HOST:-192.168.68.84}:11434/v1"
if content.count(old) != 1:
    raise SystemExit("The existing embedding URL differs from the installed desktop template.")
content = content.replace(old, f"  EMBEDDING_MODEL_CONFIG__OVERRIDES__BASE_URL: http://{endpoint}:11434/v1")
for name in ("NO_PROXY", "no_proxy"):
    lines = [line for line in content.splitlines() if line.startswith(f"  {name}: ")]
    if len(lines) != 1 or lines[0].endswith(('"', "'")):
        raise SystemExit(f"Could not safely extend the existing {name} list.")
    content = content.replace(lines[0] + "\n", lines[0] + f",{endpoint}\n", 1)
(backup / "compose.cpu.yaml").write_text(content)
PYTHON

puller=""
switching=0
staged=0
cleanup() {
    if [[ -n $puller ]]; then
        docker rm -f "$puller" >/dev/null 2>&1 || true
    fi
    if (( switching )); then
        printf '%s\n' 'Cutover did not complete. Restoring desktop embeddings.' >&2
        restore_route || printf 'Automatic rollback needs attention. Backups are in %s\n' "$backup" >&2
    elif (( staged )); then
        stop_cpu || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if docker volume inspect "$volume" >/dev/null 2>&1; then
    [[ $(docker volume inspect --format '{{index .Labels "io.jarvis.role"}}' "$volume") == honcho-cpu-embeddings ]]
else
    docker volume create --label "$label" "$volume" >/dev/null
fi
common=(--cpus=2 --memory=3g --memory-swap=3g --label "$label"
        --env CUDA_VISIBLE_DEVICES=-1 --env NVIDIA_VISIBLE_DEVICES=void
        --env LLAMA_ARG_THREADS=2 --env OLLAMA_NUM_PARALLEL=1 --env OLLAMA_MAX_LOADED_MODELS=1
        --env OLLAMA_CONTEXT_LENGTH=4096 --env OLLAMA_KV_CACHE_TYPE=f16
        --env "OLLAMA_MODELS=$model_store"
        --mount "type=volume,source=$volume,target=/root/.ollama")
puller=$(docker run -d --rm "${common[@]}" --env OLLAMA_HOST=127.0.0.1:11434 "$image")
client=(docker exec --env OLLAMA_HOST=http://127.0.0.1:11434 "$puller" ollama)
ready=0
for ((attempt = 0; attempt < 45; attempt++)); do
    if "${client[@]}" list >/dev/null 2>&1; then ready=1; break; fi
    sleep 1
done
if (( ! ready )); then
    printf '%s\n' 'The temporary model downloader did not become ready.' >&2
    exit 1
fi
"${client[@]}" pull "$model"
docker rm -f "$puller" >/dev/null
puller=""
docker run -d --name "$endpoint" --restart unless-stopped --network "$network" \
    "${common[@]}" --env OLLAMA_HOST=0.0.0.0:11434 --env OLLAMA_KEEP_ALIVE=-1 "$image" >/dev/null
staged=1

ready=0
for ((attempt = 0; attempt < 15; attempt++)); do
    if "${compose[@]}" exec -T api python -c \
        "from urllib.request import build_opener, ProxyHandler; build_opener(ProxyHandler({})).open('http://$endpoint:11434/api/version', timeout=2).close()" >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 1
done
if (( ! ready )); then
    printf '%s\n' 'The CPU endpoint did not become reachable on Honcho’s private network.' >&2
    exit 1
fi
validate_endpoint api staged
validate_endpoint deriver staged

switching=1
apply_routing "$backup/compose.yaml" "$backup/compose.cpu.yaml"
restart_honcho
validate_endpoint api live
validate_endpoint deriver live
recall
switching=0
staged=0
printf 'Honcho is using CPU embeddings. Rollback backup: %s\n' "$backup"
