"""Wait for one local Hey JARVIS wake phrase, then open WebUI Voice Mode."""

import argparse
import re
import subprocess
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import onnxruntime
from openwakeword import Model


SAMPLE_RATE = 16000
FRAME_SAMPLES = 1280
MODELS = ("hey_jarvis_v0.1.onnx", "melspectrogram.onnx", "embedding_model.onnx")


def build_detector(models):
    onnxruntime.disable_telemetry_events()
    wake_model, mel_model, embedding_model = (models / name for name in MODELS)
    return Model(
        wakeword_models=[str(wake_model)], inference_framework="onnx",
        melspec_model_path=str(mel_model), embedding_model_path=str(embedding_model),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--source", help="PulseAudio/PipeWire physical recording source name")
    parser.add_argument("--threshold", type=float, default=0.6)
    parser.add_argument("--browser-token", type=Path, help="Local token for the opt-in Zen userscript")
    args = parser.parse_args()
    if not 0 < args.threshold < 1:
        parser.error("threshold must be between zero and one")
    source = args.source or subprocess.check_output(["pactl", "get-default-source"], text=True).strip()
    if not source or source.endswith(".monitor"):
        parser.error("select your physical microphone source")
    token = args.browser_token.read_text(encoding="ascii").strip() if args.browser_token else ""
    if args.browser_token and not re.fullmatch(r"[a-f0-9]{64}", token):
        parser.error("expected the 64-character local browser token")

    detector = build_detector(args.models)
    command = ["parec", "--raw", "--format=s16le", f"--rate={SAMPLE_RATE}", "--channels=1", "--device", source]
    matched = False
    try:
        with subprocess.Popen(command, stdout=subprocess.PIPE) as microphone:
            try:
                print('Listening locally. Say "Hey JARVIS" or press Ctrl+C to stop.', flush=True)
                while frame := microphone.stdout.read(FRAME_SAMPLES * 2):
                    if len(frame) != FRAME_SAMPLES * 2:
                        break
                    scores = detector.predict(np.frombuffer(frame, dtype="<i2"))
                    if scores[Path(MODELS[0]).stem] >= args.threshold:
                        matched = True
                        break
            finally:
                microphone.terminate()
                try:
                    microphone.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    microphone.kill()
                    microphone.wait()
    except KeyboardInterrupt:
        return
    if not matched:
        parser.exit(1, "The microphone capture ended before wake detection.\n")

    params = {"models": "jarvis", "temporary-chat": "false"}
    if not token:
        params["call"] = "true"
    fragment = f"#jarvis-wake={token}" if token else ""
    subprocess.run(["xdg-open", f"https://ai.home/?{urlencode(params)}{fragment}"], check=True)


if __name__ == "__main__":
    main()
