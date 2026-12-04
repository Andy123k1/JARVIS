#!/usr/bin/env bash
# Run as the desktop user after approval for both Ollama user-service restarts.
set -euo pipefail
umask 077

url=${1:?Provide the desktop Ollama API URL.}
url=${url%/}
benchmarks=$(cd -- "$(dirname -- "$0")" && pwd)
unit=ollama.service
drop_dir=${XDG_RUNTIME_DIR:?Run from the CachyOS desktop user session.}/systemd/user/$unit.d
drop_in=$drop_dir/99-jarvis-kv-cache-trial.conf
staged=

exec 9>"$XDG_RUNTIME_DIR/jarvis-kv-cache-trial.lock"
flock -n 9
systemctl --user is-active --quiet "$unit"
if [[ -e $drop_in || -L $drop_in ]]; then
    printf 'A trial override already exists at %s\n' "$drop_in" >&2
    exit 1
fi

cache_setting() {
    local pid
    pid=$(systemctl --user show "$unit" --property=MainPID --value)
    python3 - "$pid" <<'PY'
import sys
from pathlib import Path

env = (Path("/proc") / sys.argv[1] / "environ").read_bytes().split(b"\0")
key = b"OLLAMA_KV_CACHE_TYPE="
print(next((item.removeprefix(key).decode() for item in env if item.startswith(key)), ""))
PY
}

wait_ready() {
    for ((attempt = 0; attempt < 20; attempt++)); do
        if curl --noproxy '*' -fsS --max-time 2 "$url/api/version" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    printf '%s\n' 'The Ollama API did not become ready.' >&2
    return 1
}

cache_lines() {
    journalctl --since "$1" --no-pager -o cat _COMM=ollama _COMM=llama-server |
        grep -Eio 'n_ctx[[:space:]]*=[[:space:]]*[0-9]+|Flash Attention (enabled|not supported, set to disabled)|[[:alnum:]_]+ KV buffer size[[:space:]]*=[[:space:]]*[0-9.]+ MiB|[KV] \((f16|q8_0|q4_0)\):[[:space:]]*[0-9.]+ MiB' |
        tail -n 24 || true
}

original=$(cache_setting)
if [[ -n $original && $original != f16 ]]; then
    printf '%s\n' 'The active Ollama service is using a cache type other than FP16.' >&2
    exit 1
fi

restore() {
    local status=$?
    trap - EXIT
    if [[ -n $staged && $drop_in -ef $staged ]]; then
        if rm -- "$drop_in" && systemctl --user daemon-reload &&
            systemctl --user restart "$unit" && wait_ready && [[ $(cache_setting) == "$original" ]]; then
            printf '%s\n' 'Original Ollama settings restored. The API is ready.'
        else
            printf 'Ollama restore needs attention. Temporary override path: %s\n' "$drop_in" >&2
            status=1
        fi
    fi
    if [[ -n $staged ]]; then
        rm -f -- "$staged"
    fi
    exit "$status"
}
trap restore EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

printf '\n%s\n' 'FP16 baseline'
python3 "$benchmarks/ollama_latency.py" "$url" --context 12228 --check-context
cache_lines '1 hour ago'

mkdir -p -- "$drop_dir"
staged=$(mktemp "$drop_dir/.jarvis-kv-cache.XXXXXX")
printf '[Service]\nEnvironment=OLLAMA_KV_CACHE_TYPE=q8_0\n' > "$staged"
ln -- "$staged" "$drop_in"
printf 'Temporary Ollama override: %s\n' "$drop_in"
start=$(date --iso-8601=seconds)
systemctl --user daemon-reload
systemctl --user restart "$unit"
wait_ready
if [[ $(cache_setting) != q8_0 ]]; then
    printf '%s\n' 'The restarted Ollama process did not receive Q8 settings.' >&2
    exit 1
fi

printf '\n%s\n' 'Q8 candidate'
python3 "$benchmarks/ollama_latency.py" "$url" --context 12228 --check-context
allocations=$(cache_lines "$start")
printf '%s\n' "$allocations"
if [[ $allocations != *'K (q8_0)'* || $allocations != *'V (q8_0)'* ]]; then
    printf '%s\n' 'The journal did not confirm Q8 allocation for both K and V.' >&2
    exit 1
fi
