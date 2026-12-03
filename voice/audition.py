"""Generate original JARVIS voice references on the desktop GPU."""

import argparse
from pathlib import Path
from time import monotonic

import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel


MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
LINE = "Good evening, sir. I've checked the systems. Everything is in order, apart from the tea, which appears to have gone cold."
VOICES = {
    "01-composed": (
        "An English man in his forties with precise modern Received Pronunciation, a smooth mid-low register, "
        "and a polished, composed delivery. Clear consonants, an unhurried conversational pace, and very little "
        "pitch movement. Discreet warmth and a trace of dry amusement on the final clause. Clean close-miked speech."
    ),
    "02-warmer": (
        "An English man in his forties speaking with measured Received Pronunciation. A warm, resonant mid-low "
        "voice with a little breath and natural intonation. Calm, attentive, articulate, and quietly amused. "
        "Speak directly to one listener. Keep the delivery conversational and avoid acting the punch line."
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=MODEL, help="Model ID or a downloaded model directory")
    args = parser.parse_args()

    if not torch.cuda.is_available():
        parser.exit(1, "CUDA is unavailable in the audition environment. Check the NVIDIA driver and PyTorch build.\n")
    free, _ = torch.cuda.mem_get_info()
    print(f"{torch.cuda.get_device_name(0)} has {free / 2**30:.1f} GiB VRAM free.", flush=True)
    print("Loading the VoiceDesign model. Its first run downloads the weights.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        args.model, device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa",
    )
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / "transcript.txt").write_text(LINE + "\n", encoding="utf-8")
    for name, style in VOICES.items():
        start = monotonic()
        torch.manual_seed(2410)
        with torch.inference_mode():
            waves, rate = model.generate_voice_design(text=LINE, language="English", instruct=style)
        output = args.output / f"{name}.wav"
        sf.write(output, waves[0], rate, subtype="PCM_16")
        print(f"{output} ({monotonic() - start:.1f} s to generate)", flush=True)


if __name__ == "__main__":
    main()
