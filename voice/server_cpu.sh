#!/usr/bin/env bash
# Run inside guest 107 after copying the approved voice assets.
set -euo pipefail
umask 077

source_dir=$(cd -- "$(dirname -- "$0")" && pwd)
voice_dir=/opt/jarvis-voice-server
router_config=/opt/jarvis-voice-router/config.json
worker=jarvis-voice-cpu
runtime=$voice_dir/runtime
image=jarvis-voice-cpu:0.1

probe() {
    docker exec -i jarvis-voice-router python3 -B -c '
import io, json, sys, time, wave
sys.path.insert(0, "/jarvis")
from native_tts import Router, SPEECH

router = Router(json.load(sys.stdin))
for _ in range(20):
    if router.health()["desktop"] == "reachable":
        break
    time.sleep(0.5)
else:
    raise SystemExit("The router could not authenticate to the CPU worker.")

for label, line in [("First", "Systems standing by, sir."), ("Second", "The launchpad is clear.")]:
    start = time.monotonic()
    data, kind = router.call_desktop("POST", SPEECH, {"input": line})
    if not kind.startswith("audio/wav"):
        raise SystemExit("Expected WAV from the CPU worker.")
    with wave.open(io.BytesIO(data)) as audio:
        length = audio.getnframes() / audio.getframerate()
    if length <= 0:
        raise SystemExit("The CPU worker returned empty audio.")
    print(f"{label} synthesis: {time.monotonic() - start:.2f} s for {length:.2f} s of speech.", flush=True)
' < "$runtime/upstream.json"
}

case ${1:-stage} in
    stage)
        [[ $(nproc) -ge 6 && -s $router_config ]] || {
            echo 'Guest 107 needs six live CPUs and the installed voice router.' >&2
            exit 1
        }
        for asset in model/config.json model/speech_tokenizer/config.json reference/reference-clean.wav reference/reference.txt; do
            [[ -s $voice_dir/assets/$asset ]] || { printf 'Missing approved asset %s\n' "$asset" >&2; exit 1; }
        done
        install -d -m 0700 "$runtime"
        if [[ ! -s $runtime/worker.json ]]; then
            openssl req -x509 -newkey rsa:2048 -nodes -sha256 -days 1825 \
                -subj "/CN=$worker" -addext "subjectAltName=DNS:$worker" \
                -addext 'basicConstraints=critical,CA:TRUE' \
                -keyout "$runtime/worker.key" -out "$runtime/worker.crt" >/dev/null 2>&1
            python3 - "$runtime" "$worker" <<'PY'
import json, secrets, sys
from pathlib import Path

root = Path(sys.argv[1])
key = secrets.token_hex(32)
worker = dict(
    key=key, bind="0.0.0.0", reference="/voice-assets/reference", model_path="/voice-assets/model",
    cert_path="/run/voice/worker.crt", key_path="/run/voice/worker.key",
)
upstream = dict(desktop=sys.argv[2], desktop_key=key, certificate=(root / "worker.crt").read_text())
(root / "upstream.json").write_text(json.dumps(upstream))
(root / "worker.json").write_text(json.dumps(worker))
PY
        fi
        chown -R 65534:65534 "$voice_dir/assets"
        chown 65534:65534 "$runtime/worker.json" "$runtime/worker.key" "$runtime/worker.crt"
        docker build --tag "$image" --file "$source_dir/server_cpu.Dockerfile" "$source_dir"
        dtype=float32
        if awk '/^flags.* avx512_bf16( |$)/ {found=1} END {exit !found}' /proc/cpuinfo; then
            dtype=bfloat16
        fi
        if ! docker container inspect "$worker" >/dev/null 2>&1; then
            docker run -d --name "$worker" --label com.jarvis.service=voice-cpu --network ai-search \
                --cpus 4 --memory 10g --memory-swap 10g --read-only --tmpfs /tmp:rw,nosuid,mode=1777,size=512m \
                --cap-drop ALL --security-opt no-new-privileges --restart unless-stopped \
                --env "JARVIS_TTS_CPU_DTYPE=$dtype" \
                --mount "type=bind,source=$voice_dir/assets,target=/voice-assets,readonly" \
                --mount "type=bind,source=$runtime/worker.json,target=/run/voice/worker.json,readonly" \
                --mount "type=bind,source=$runtime/worker.key,target=/run/voice/worker.key,readonly" \
                --mount "type=bind,source=$runtime/worker.crt,target=/run/voice/worker.crt,readonly" "$image" >/dev/null
        elif [[ $(docker inspect -f '{{index .Config.Labels "com.jarvis.service"}}' "$worker") == voice-cpu ]]; then
            docker start "$worker" >/dev/null
        else
            echo "A different container already uses the $worker name." >&2
            exit 1
        fi
        rm -f -- "$runtime/probe-passed"
        if ! probe; then
            docker logs --tail 25 "$worker" >&2
            docker stop "$worker" >/dev/null
            exit 1
        fi
        touch "$runtime/probe-passed"
        echo 'CPU voice passed. The live router is ready to switch.'
        ;;
    activate)
        [[ -f $runtime/probe-passed ]] || { echo 'Run the stage check first.' >&2; exit 1; }
        # Back up the desktop pairing and preserve Open WebUI's API key.
        backup=$router_config.before-server-cpu
        if [[ ! -e $backup ]]; then
            cp --preserve=mode "$router_config" "$backup"
        fi
        python3 - "$router_config" "$runtime/upstream.json" <<'PY'
import json, sys
from pathlib import Path

config_path, upstream = map(Path, sys.argv[1:])
config = json.loads(config_path.read_text())
config.update(json.loads(upstream.read_text()))
staged = config_path.with_suffix(".new")
staged.write_text(json.dumps(config))
staged.chmod(0o444)
staged.replace(config_path)
PY
        if docker restart jarvis-voice-router >/dev/null && docker exec -i open-webui python3 - <<'PY'
import json, time
from urllib.request import urlopen

for _ in range(12):
    try:
        with urlopen("http://jarvis-voice-router:8800/health", timeout=6) as reply:
            if json.load(reply)["desktop"] == "reachable":
                break
    except OSError:
        pass
    time.sleep(0.5)
else:
    raise SystemExit("Open WebUI could not reach the new voice route.")
PY
        then
            echo 'Open WebUI can reach the CPU voice through its existing router.'
        else
            cp --preserve=mode "$backup" "$router_config.rollback"
            mv -f -- "$router_config.rollback" "$router_config"
            docker restart jarvis-voice-router >/dev/null
            echo 'Restored the previous router configuration.' >&2
            exit 1
        fi
        ;;
    *) printf 'Usage: %s [stage|activate]\n' "$0" >&2; exit 2 ;;
esac
