#!/usr/bin/env bash
# Run inside guest 107 with approval to update the local model catalog and restart the deriver.
set -euo pipefail
umask 077
cd /opt/jarvis-honcho
exec 9>.honcho-upgrade.lock
flock -n 9

compose=(docker compose --env-file honcho.env -f compose.yaml)
base_model=qwen3:14b
trial_model=qwen3:14b-12228
restart_worker() {
    "${compose[@]}" config --quiet &&
        "${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 deriver
}

restore_worker() {
    if ! cmp -s compose.yaml "$backup/compose.trial.yaml"; then
        printf '%s\n' "Compose has changed since the trial. Review the backup at $backup before restoring." >&2
        return 1
    fi
    cp -p -- "$backup/compose.yaml" "$backup/compose.restore.yaml" &&
        mv -- "$backup/compose.restore.yaml" compose.yaml && restart_worker
}

if [[ ${1:-} == --rollback ]]; then
    backup=$(realpath -e -- "${2:?Provide the printed backup directory.}")
    case "$backup" in
        "$PWD"/backups/deriver-context.*) restore_worker ;;
        *) printf '%s\n' 'Choose a backup from the worker context trial.' >&2; exit 1 ;;
    esac
    printf '%s\n' 'Restored the previous Honcho worker configuration.'
    exit 0
fi
[[ $# == 0 ]]

mkdir -p backups
backup=$(mktemp -d "$PWD/backups/deriver-context.XXXXXX")
cp -p -- compose.yaml "$backup/compose.yaml"
python3 - "$backup" "$trial_model" <<'PY'
import sys
from pathlib import Path

backup, model = Path(sys.argv[1]), sys.argv[2]
source = (backup / "compose.yaml").read_text()
original = '    entrypoint: ["python", "-m", "src.deriver"]\n    environment: *honcho-env\n'
if source.count(original) != 1:
    raise SystemExit("Could not locate the original deriver configuration.")
updated = original.replace("environment: *honcho-env\n",
    f"environment:\n      <<: *honcho-env\n      DERIVER_MODEL_CONFIG__MODEL: {model}\n")
(backup / "compose.trial.yaml").write_text(source.replace(original, updated))
PY

"${compose[@]}" exec -T deriver python - "$base_model" "$trial_model" <<'PY'
import json
import os
import sys
from urllib.request import ProxyHandler, Request, build_opener

base, trial = sys.argv[1:]
if os.environ.get("DERIVER_MODEL_CONFIG__MODEL") != base:
    raise SystemExit("The worker already uses a different model.")
provider = os.environ.get("LLM_OPENAI_BASE_URL", "")
if provider != "http://192.168.68.84:11434/v1":
    raise SystemExit("The desktop Ollama address differs from the verified configuration.")
client = build_opener(ProxyHandler({}))

def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(provider.removesuffix("/v1") + path, data, {"Content-Type": "application/json"})
    with client.open(req, timeout=30) as response:
        return json.load(response)

models = {row["name"] for row in request("/api/tags")["models"]}
if base not in models:
    raise SystemExit("The original Qwen model is missing from the local catalog.")
original = request("/api/show", {"model": base})
if original["details"]["format"] != "gguf" or original["details"]["quantization_level"] != "Q4_K_M":
    raise SystemExit("The original Qwen model differs from the verified GGUF baseline.")
if trial not in models:
    created = request("/api/create", {"model": trial, "from": base,
        "parameters": {"num_ctx": 12228}, "stream": False})
    if created.get("status") != "success":
        raise SystemExit("Ollama did not confirm creation of the context alias.")

def recipe(details):
    return [line for line in details["modelfile"].splitlines()
            if line.startswith(("FROM ", "ADAPTER "))]

def parameters(details):
    rows = [line.split(maxsplit=1) for line in details["parameters"].splitlines() if line.strip()]
    return sorted(rows, key=lambda row: row[0])

alias = request("/api/show", {"model": trial})
actual = parameters(alias)
old_params = [row for row in parameters(original) if row[0] != "num_ctx"]
new_params = [row for row in actual if row[0] != "num_ctx"]
context = [row[1:] for row in actual if row[0] == "num_ctx"]
prompt_fields = ("template", "system", "messages", "renderer", "parser")
if (not recipe(original) or recipe(alias) != recipe(original) or context != [["12228"]]
        or new_params != old_params or any(alias.get(field) != original.get(field) for field in prompt_fields)):
    raise SystemExit("The alias differs from the original weights, prompt configuration or generation parameters.")
print("Ollama verified the existing Qwen weights and the 12,228-token context alias.")
PY

if ! cmp -s compose.yaml "$backup/compose.yaml"; then
    printf '%s\n' 'Compose changed while validating the model alias. Retry after reviewing it.' >&2
    exit 1
fi
cp -- "$backup/compose.trial.yaml" "$backup/compose.next.yaml"
chmod --reference=compose.yaml "$backup/compose.next.yaml"
printf 'Rollback backup: %s\n' "$backup"
trap 'if cmp -s compose.yaml "$backup/compose.trial.yaml"; then
          restore_worker || printf "Restore needs attention. Backup: %s\n" "$backup" >&2
      fi' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mv -- "$backup/compose.next.yaml" compose.yaml
restart_worker
"${compose[@]}" exec -T deriver python -c \
    'from src.config import settings; import sys; sys.exit(settings.DERIVER.MODEL_CONFIG.model != sys.argv[1])' "$trial_model"
trap - EXIT
printf 'Honcho worker trial is active with %s.\n' "$trial_model"
