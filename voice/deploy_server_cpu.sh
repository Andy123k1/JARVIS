#!/usr/bin/env bash
# Run on CachyOS with the CPU worker sources in the same directory.
set -euo pipefail
umask 077
source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
studio="${XDG_DATA_HOME:-$HOME/.local/share}/jarvis-voice"

read -rp 'Proxmox host IP or hostname from your browser address: ' proxmox_host </dev/tty
[[ $proxmox_host =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]] || { echo 'Enter only the host address.' >&2; exit 1; }

remote=$(cat <<'REMOTE'
pct exec 107 -- bash -c '
set -euo pipefail
umask 077
voice_dir=/opt/jarvis-voice-server
[[ $(nproc) -ge 6 ]] || { echo "Guest 107 needs six live CPUs." >&2; exit 1; }
free_kib=$(df -Pk /opt | awk "NR == 2 {print \$4}")
[[ $free_kib =~ ^[0-9]+$ ]] && (( free_kib >= 10 * 1024 * 1024 )) || {
    echo "Guest 107 needs 10 GiB free to stage the existing weights and build the CPU image." >&2
    exit 1
}
[[ ! -e $voice_dir ]] || {
    echo "The CPU voice directory already exists. Retry from the Proxmox shell." >&2
    exit 1
}
staged=$(mktemp -d /opt/.jarvis-voice-import.XXXXXXXX)
trap '\''[[ -d "$staged" ]] && rm -rf -- "$staged"'\'' EXIT
tar --no-same-owner --no-same-permissions -xf - -C "$staged"
test -s "$staged/assets/model/config.json"
test -s "$staged/assets/reference/reference-clean.wav"
mv -T "$staged" "$voice_dir"
trap - EXIT
echo "Approved voice files copied to guest 107. Building the CPU worker."
bash "$voice_dir/app/server_cpu.sh" stage
bash "$voice_dir/app/server_cpu.sh" activate
'
REMOTE
)

python3 -B - "$studio/native/desktop.json" "$source_dir" <<'PY' | ssh -o ConnectTimeout=8 "root@$proxmox_host" "$remote"
import json, sys, tarfile
from pathlib import Path

config_path = Path(sys.argv[1])
config = json.loads(config_path.read_text())
source = Path(sys.argv[2])
model = Path(config["model_path"])
reference = Path(config["reference"])
for path in (model / "config.json", model / "speech_tokenizer/config.json", reference / "reference-clean.wav", reference / "reference.txt"):
    if not path.is_file():
        raise SystemExit(f"Approved voice asset missing: {path.name}")

print("Copying the cached model and approved voice reference to Proxmox.", file=sys.stderr, flush=True)
with tarfile.open(fileobj=sys.stdout.buffer, mode="w|", dereference=True) as archive:
    for name in ("server_cpu.sh", "server_cpu.Dockerfile", "synthesis.py"):
        archive.add(source / name, arcname=f"app/{name}")
    for name in ("native_tts.py", "electronic_edge.py"):
        archive.add(config_path.parent / name, arcname=f"app/{name}")
    archive.add(model, arcname="assets/model")
    for name in ("reference-clean.wav", "reference.txt"):
        archive.add(reference / name, arcname=f"assets/reference/{name}")
PY
