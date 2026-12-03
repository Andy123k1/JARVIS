"""Synthesize a new line in the voice of a supplied reference clip."""

import argparse
from pathlib import Path
from time import monotonic

import numpy as np
import soundfile as sf
import torch
from qwen_tts import Qwen3TTSModel
from scipy.ndimage import gaussian_filter
from scipy.signal import butter, istft, sosfiltfilt, stft

from electronic_edge import render


MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
LINE = "Good evening, sir. I've checked the systems. Everything is in order, apart from the tea, which appears to have gone cold."


def _read_interval(recording: sf.SoundFile, start: float, end: float) -> np.ndarray:
    first, last = round(start * recording.samplerate), round(end * recording.samplerate)
    if not 0 <= first < last <= len(recording):
        raise ValueError("Choose an interval within the recording.")
    recording.seek(first)
    return recording.read(last - first, dtype="float32", always_2d=True).mean(axis=1)


def remove_background(audio: np.ndarray, background: np.ndarray, rate: int) -> np.ndarray:
    """Attenuate the background spectrum measured in a gap between lines."""
    window = round(rate * 0.024)
    if min(len(audio), len(background)) < 3 * window:
        raise ValueError("Provide at least 72 ms of dialogue and background audio.")
    transform = {"fs": rate, "nperseg": window, "noverlap": 3 * window // 4}
    high_pass = butter(2, 72, "highpass", fs=rate, output="sos")
    _, _, bins = stft(sosfiltfilt(high_pass, audio), **transform)
    _, _, noise = stft(sosfiltfilt(high_pass, background), boundary=None, padded=False, **transform)
    noise_power = np.percentile(abs(noise) ** 2, 70, axis=1, keepdims=True)
    fraction = 2.8 * noise_power / np.maximum(abs(bins) ** 2, 1e-12)
    gain = gaussian_filter(np.sqrt(np.clip(1 - fraction, 0.14**2, 1)), sigma=(1, 1))
    _, cleaned = istft(bins * gain, **transform)
    return cleaned[:len(audio)].astype(np.float32)


def select_reference(path: Path, start: float, end: float, noise_interval=None) -> tuple[np.ndarray, int]:
    with sf.SoundFile(path) as recording:
        rate = recording.samplerate
        audio = _read_interval(recording, start, end)
        if noise_interval is not None:
            audio = remove_background(audio, _read_interval(recording, *noise_interval), rate)
    peak = np.max(np.abs(audio))
    if peak == 0 or not np.isfinite(peak):
        raise ValueError("The selected reference interval has no usable audio.")
    return audio * (0.7 / peak), rate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--transcript", required=True, help="Exact words of the selected reference")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--noise-profile", nargs=2, type=float, metavar=("START", "END"))
    parser.add_argument("--electronic-strength", type=float, default=0)
    args = parser.parse_args()
    if not 0 <= args.electronic_strength <= 3:
        parser.error("Electronic strength must be between 0 and 3.")

    audio, rate = select_reference(args.reference, args.start, args.end, args.noise_profile)
    transcript = args.transcript.strip()
    if not transcript:
        parser.error("Supply the words spoken in the selected reference interval.")
    if not torch.cuda.is_available():
        parser.exit(1, "CUDA is unavailable. Use the existing Qwen3-TTS audition environment on CachyOS.\n")
    free, _ = torch.cuda.mem_get_info()
    print(f"{free / 2**30:.1f} GiB VRAM free. Loading Qwen3-TTS Base.", flush=True)
    model = Qwen3TTSModel.from_pretrained(
        MODEL, device_map="cuda:0", dtype=torch.bfloat16, attn_implementation="sdpa",
    )
    start = monotonic()
    torch.manual_seed(2410)
    with torch.inference_mode():
        prompt = model.create_voice_clone_prompt(ref_audio=(audio, rate), ref_text=transcript)
        waves, output_rate = model.generate_voice_clone(text=LINE, language="English", voice_clone_prompt=prompt)

    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    sf.write(args.output / "reference.wav", audio, rate, subtype="PCM_16")
    (args.output / "reference.txt").write_text(transcript + "\n", encoding="utf-8")
    result = args.output / "jarvis-film-match.wav"
    samples = waves[0]
    if args.electronic_strength:
        pcm = np.rint(np.clip(samples, -1, 1) * 32767).astype(np.int16)
        samples = render(pcm, output_rate, strength=args.electronic_strength)
    sf.write(result, samples, output_rate, subtype="PCM_16")
    print(f"{result} ({monotonic() - start:.1f} s to generate)", flush=True)


if __name__ == "__main__":
    main()
