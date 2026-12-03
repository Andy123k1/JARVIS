#!/usr/bin/env bash
# Run on CachyOS, with handsfree.py, wake.py, and hyprland_standby.py beside this installer.
set -euo pipefail
umask 077
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
voice_dir="$HOME/.local/share/jarvis-handsfree"
unit_dir="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

for program in uv curl sha256sum pactl parec pacat python3 systemctl; do
    command -v "$program" >/dev/null || { printf 'Missing %s on CachyOS.\n' "$program" >&2; exit 1; }
done
install -d -m 0700 "$voice_dir" "$voice_dir/models"
mkdir -p "$unit_dir"
install -m 0600 "$source_dir/handsfree.py" "$source_dir/wake.py" "$voice_dir/"
if [[ ! -x $voice_dir/.venv/bin/python ]]; then
    uv venv --python 3.11 "$voice_dir/.venv"
fi
uv pip install --python "$voice_dir/.venv/bin/python" 'openwakeword==0.6.0' \
    'webrtcvad-wheels==2.0.14' 'soundfile==0.13.1' 'aiohttp>=3.12,<4'

while read -r digest name; do
    target="$voice_dir/models/$name"
    if ! printf '%s  %s\n' "$digest" "$target" | sha256sum --check --status; then
        staged=$(mktemp "$voice_dir/models/.download.XXXXXXXX")
        trap 'rm -f -- "$staged"' EXIT
        curl -fsSL --max-time 75 \
            "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/$name" -o "$staged"
        printf '%s  %s\n' "$digest" "$staged" | sha256sum --check --status
        mv -T -- "$staged" "$target"
        trap - EXIT
    fi
done <<'MODELS'
94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb hey_jarvis_v0.1.onnx
ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f melspectrogram.onnx
70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f embedding_model.onnx
MODELS

if [[ ! -s $voice_dir/config.json || -n ${JARVIS_WEBUI_CA:-} || -n ${JARVIS_VOICE_HEADPHONES:-} ]]; then
    python3 - "$voice_dir/config.json" <<'PY'
import json, os, sys
from pathlib import Path

target = Path(sys.argv[1])
config = json.loads(target.read_text()) if target.exists() else {}
if path := os.environ.get("JARVIS_WEBUI_CA"):
    config["ca_file"] = str(Path(path).expanduser().resolve(strict=True))
if "JARVIS_VOICE_HEADPHONES" in os.environ:
    config["headphones"] = os.environ["JARVIS_VOICE_HEADPHONES"] == "1"
target.write_text(json.dumps(config) + "\n")
PY
fi

new_key=0
if [[ ! -s $voice_dir/api-key ]]; then
    read -rsp 'Open WebUI API key (input hidden): ' key </dev/tty
    printf '\n'
    [[ $key =~ ^sk-[A-Za-z0-9_-]+$ ]] || { echo 'Expected an Open WebUI API key beginning with sk-.' >&2; exit 1; }
    printf '%s\n' "$key" > "$voice_dir/api-key"
    unset key
    new_key=1
fi
if ! "$voice_dir/.venv/bin/python" -B "$voice_dir/handsfree.py" --check; then
    if ((new_key)); then rm -f -- "$voice_dir/api-key"; fi
    exit 1
fi

cat > "$unit_dir/jarvis-handsfree.service" <<'UNIT'
[Unit]
Description=JARVIS hands-free voice
After=pipewire-pulse.service wireplumber.service
Wants=pipewire-pulse.service wireplumber.service
StartLimitIntervalSec=0

[Service]
Type=exec
ExecStart="%h/.local/share/jarvis-handsfree/.venv/bin/python" -B "%h/.local/share/jarvis-handsfree/handsfree.py"
Restart=on-failure
RestartSec=5
UMask=0077

[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable jarvis-handsfree.service
systemctl --user restart jarvis-handsfree.service
"$voice_dir/.venv/bin/python" -B "$source_dir/hyprland_standby.py"
printf '%s\n' 'The JARVIS voice service is enabled. Say "Hey JARVIS" after it enters standby.'
printf '%s\n' 'View status with journalctl --user -u jarvis-handsfree.service -n 20 --no-pager'
