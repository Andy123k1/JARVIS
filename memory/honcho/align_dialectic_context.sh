#!/usr/bin/env bash
# Run inside guest 107 with approval to restart the Honcho API.
# Points Honcho's Dialectic at the qwen3:14b-12228 alias that the worker already uses,
# so a Dialectic call no longer makes Ollama reload Qwen with a different context.
# --check reports the current settings without changing anything.
# --rollback BACKUP restores the previous API configuration.
set -euo pipefail
umask 077
cd /opt/jarvis-honcho
exec 9>.honcho-upgrade.lock
flock -n 9

compose=(docker compose --env-file honcho.env -f compose.yaml)
alias_model=qwen3:14b-12228
levels=(minimal low medium high max)

report() {
    "${compose[@]}" exec -T api python - <<'PY'
from src.config import settings
levels = settings.DIALECTIC.LEVELS
print("Dialectic models:",
      {name: level.MODEL_CONFIG.model for name, level in levels.items()})
PY
    "${compose[@]}" exec -T deriver python - <<'PY'
from src.config import settings
print("Worker models:", settings.DERIVER.MODEL_CONFIG.model,
      settings.SUMMARY.MODEL_CONFIG.model)
PY
}

restart_api() {
    "${compose[@]}" config --quiet &&
        "${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 api
}

if [[ ${1:-} == --check ]]; then
    report
    exit 0
fi
if [[ ${1:-} == --rollback ]]; then
    backup=$(realpath -e -- "${2:?Provide the printed backup directory.}")
    case "$backup" in
        "$PWD"/backups/dialectic-context.*) ;;
        *) printf '%s\n' 'Choose a backup from this script.' >&2; exit 1 ;;
    esac
    if ! cmp -s compose.yaml "$backup/compose.next.yaml"; then
        printf '%s\n' "Compose changed since this script ran. Review $backup first." >&2
        exit 1
    fi
    cp -p -- "$backup/compose.yaml" "$backup/compose.restore.yaml"
    mv -- "$backup/compose.restore.yaml" compose.yaml
    restart_api
    report
    printf '%s\n' 'Restored the previous Honcho API configuration.'
    exit 0
fi
[[ $# == 0 ]]

mkdir -p backups
backup=$(mktemp -d "$PWD/backups/dialectic-context.XXXXXX")
cp -p -- compose.yaml "$backup/compose.yaml"
python3 - "$backup" "$alias_model" "${levels[@]}" <<'PY'
import sys
from pathlib import Path

backup, model, levels = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
source = (backup / "compose.yaml").read_text()
original = "        exec /app/.venv/bin/fastapi run"
anchor = "    environment: *honcho-env\n    volumes: *tokenizer-cache\n    restart"
start = source.find(original)
if start < 0 or source.count(anchor) < 1 or source.find(anchor, start) < 0:
    raise SystemExit("Could not locate the API service configuration.")
at = source.find(anchor, start)
lines = "".join(
    f"      DIALECTIC_LEVELS__{level}__MODEL_CONFIG__MODEL: {model}\n" for level in levels)
updated = anchor.replace("    environment: *honcho-env\n",
                         "    environment:\n      <<: *honcho-env\n" + lines, 1)
(backup / "compose.next.yaml").write_text(source[:at] + updated + source[at + len(anchor):])
PY
printf 'Rollback backup: %s\n' "$backup"
rollback() {
    if cmp -s compose.yaml "$backup/compose.next.yaml"; then
        cp -p -- "$backup/compose.yaml" compose.yaml
        restart_api || printf 'Restore needs attention. Backup: %s\n' "$backup" >&2
    fi
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp -- "$backup/compose.next.yaml" "$backup/compose.apply.yaml"
chmod --reference=compose.yaml "$backup/compose.apply.yaml"
mv -- "$backup/compose.apply.yaml" compose.yaml
restart_api
"${compose[@]}" exec -T api python - "$alias_model" <<'PY'
import sys
from src.config import settings
models = {level.MODEL_CONFIG.model for level in settings.DIALECTIC.LEVELS.values()}
if models != {sys.argv[1]}:
    raise SystemExit(f"The API has unexpected Dialectic models: {sorted(models)}")
print(f"Every Dialectic level uses {sys.argv[1]}.")
PY
trap - EXIT
report
printf '%s\n' 'Dialectic context change applied.'
