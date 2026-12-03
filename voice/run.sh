#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"

operation=${1:-audition}
if (($#)); then shift; fi

if [[ $operation == browser-script ]]; then
    if [[ ! -s wake-token ]]; then
        openssl rand -hex 32 > wake-token
    fi
    token=$(<wake-token)
    [[ $token =~ ^[a-f0-9]{64}$ ]] || { printf 'Invalid local wake token.\n' >&2; exit 1; }
    sed "s/__JARVIS_WAKE_TOKEN__/$token/" zen-wake.user.js
    exit
fi

if ! command -v uv >/dev/null; then
    printf 'Install uv on CachyOS with sudo pacman -S --needed uv, then rerun this command.\n' >&2
    exit 1
fi

case "$operation" in
    audition)
        if [[ ! -x .audition-env/bin/python ]]; then uv venv --python 3.12 .audition-env; fi
        uv pip install --python .audition-env/bin/python --torch-backend auto 'qwen-tts==0.1.1' torch torchaudio
        destination=$PWD/auditions/$(date +%Y%m%d-%H%M%S)
        .audition-env/bin/python audition.py --output "$destination" "$@"
        xdg-open "$destination"
        ;;
    wake|wake-auto)
        for program in pactl parec xdg-open; do
            command -v "$program" >/dev/null || { printf 'Missing %s on your desktop.\n' "$program" >&2; exit 1; }
        done
        if [[ $operation == wake-auto ]]; then
            [[ -s wake-token ]] || { printf 'Run browser-script and install the script in Zen first.\n' >&2; exit 1; }
            set -- --browser-token wake-token "$@"
        fi
        if [[ ! -x .wake-env/bin/python ]]; then uv venv --python 3.11 .wake-env; fi
        uv pip install --python .wake-env/bin/python 'openwakeword==0.6.0'
        mkdir -p wake-models
        while read -r digest model; do
            target=wake-models/$model
            if ! printf '%s  %s\n' "$digest" "$target" | sha256sum --check --status; then
                staged=$(mktemp wake-models/.download.XXXXXX)
                trap 'rm -f -- "$staged"' EXIT
                curl --fail --silent --show-error --location --max-time 75 \
                    "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/$model" -o "$staged"
                printf '%s  %s\n' "$digest" "$staged" | sha256sum --check --status
                mv -T -- "$staged" "$target"
                trap - EXIT
            fi
        done <<'MODELS'
94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb hey_jarvis_v0.1.onnx
ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f melspectrogram.onnx
70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f embedding_model.onnx
MODELS
        exec flock -n .mic.lock .wake-env/bin/python wake.py --models wake-models "$@"
        ;;
    *) printf 'Use audition, wake, browser-script, or wake-auto.\n' >&2; exit 2 ;;
esac
