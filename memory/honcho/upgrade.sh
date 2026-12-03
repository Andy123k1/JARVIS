#!/usr/bin/env bash
# Run inside guest 107 with this script and the release files in one directory.
set -euo pipefail
umask 077
release_dir=$(cd -- "$(dirname -- "$0")" && pwd)
cd /opt/jarvis-honcho
exec 9>.honcho-upgrade.lock
flock -n 9
compose=(docker compose --env-file honcho.env -f compose.yaml)

restore() {
    cp -- "$backup/compose.yaml" compose.yaml || return
    "${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 api deriver || return
    {
        cat "$backup/workspace-config.json"
        cat "$release_dir/provision.py"
    } | "${compose[@]}" exec -T api python -c '
import json
import sys

configuration = json.loads(sys.stdin.readline())
namespace = {"__name__": "restore_honcho_config"}
exec(sys.stdin.read(), namespace)
token = namespace["create_jwt"](namespace["JWTParams"](ad=True))
namespace["request"](token, "/workspaces/" + namespace["WORKSPACE_ID"],
                     {"configuration": configuration}, method="PUT")
'
    local result=$?
    if (( result != 0 )); then
        return "$result"
    fi
    cp -- "$backup"/{honcho_memory.py,provision.py} .
}

if [[ ${1:-} == --rollback ]]; then
    backup=$(realpath -e -- "${2:?Provide the printed backup directory}")
    case "$backup" in
        "$PWD"/backups/upgrade-0.2.0.*) restore ;;
        *) printf 'Choose a backup from this installer.\n' >&2; exit 1 ;;
    esac
    printf 'Restored Honcho configuration. The saved Open WebUI filter backup is %s/openwebui-honcho-filter.py\n' "$backup"
    exit 0
fi

mkdir -p backups
backup=$(mktemp -d "$PWD/backups/upgrade-0.2.0.XXXXXX")
printf 'Backups are in %s\n' "$backup"
cp -- compose.yaml honcho_memory.py provision.py "$backup/"
docker exec -i open-webui python3 - <<'PY' > "$backup/openwebui-honcho-filter.py"
import sqlite3

with sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True) as connection:
    rows = connection.execute(
        'SELECT content FROM "function" WHERE name = ? AND type = ?',
        ("JARVIS Honcho Memory", "filter"),
    ).fetchall()
if len(rows) != 1 or not rows[0][0]:
    raise SystemExit("Could not identify one live JARVIS Honcho Memory filter to back up.")
print(rows[0][0], end="")
PY
"${compose[@]}" exec -T database pg_dump -U honcho -d honcho -Fc > "$backup/honcho.dump"
"${compose[@]}" exec -T api python - --backup-config < "$release_dir/provision.py" > "$backup/workspace-config.json"

python3 - "$release_dir/compose.yaml" <<'PY'
from pathlib import Path
import sys

path = Path("compose.yaml")
current = path.read_text()
release = Path(sys.argv[1]).read_text()
new = "\n".join(line for line in release.splitlines() if line.startswith("  DREAM_"))
if not new or not new.startswith('  DREAM_ENABLED: "true"'):
    raise SystemExit("The release has no valid Dream settings.")
if new in current:
    raise SystemExit(0)
old = '  DREAM_ENABLED: "false"'
if current.count(old) != 1 or any(line.startswith("  DREAM_") and line != old for line in current.splitlines()):
    raise SystemExit("Existing Dream settings differ from the expected installation. The Compose file is intact.")
staged = path.with_suffix(".yaml.new")
staged.write_text(current.replace(old, new))
staged.replace(path)
PY

if ! "${compose[@]}" config --quiet ||
   ! "${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 api deriver ||
   ! "${compose[@]}" exec -T api python - --configure-only < "$release_dir/provision.py"; then
    printf 'Upgrade failed. Restoring the previous settings.\n' >&2
    restore || printf 'Automatic rollback needs attention. The backups are in %s\n' "$backup" >&2
    exit 1
fi

cp -- "$release_dir"/{honcho_memory.py,provision.py,manage.py} .
cat > honcho <<'SH'
#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
exec docker exec -i open-webui python3 - "$@" < manage.py
SH
chmod 700 honcho
printf 'Honcho upgrade staged. Save /opt/jarvis-honcho/honcho_memory.py in the existing Open WebUI filter.\n'
