"""Render a lightly processed audition copy of a PCM-16 voice sample."""

import argparse
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt


def render(samples: np.ndarray, rate: int, *, strength: float = 1.0) -> np.ndarray:
    if samples.dtype != np.int16 or rate < 8000 or samples.size == 0:
        raise ValueError("Expected a nonempty PCM-16 WAV at 8 kHz or higher.")
    dry = samples.astype(np.float64).reshape(len(samples), -1) / 32768
    band = sosfilt(butter(2, (340, 3700), "bandpass", fs=rate, output="sos"), dry, axis=0)

    # Keep the original voice foregrounded. The quiet layers add a short metallic resonance.
    delay = round(0.008 * rate)
    resonance = np.zeros_like(band)
    resonance[delay:] = band[:-delay]
    carrier = np.sin(2 * np.pi * 107 * np.arange(len(dry)) / rate)[:, None]
    mixed = dry + strength * (0.09 * resonance + 0.06 * band * carrier)

    loudness = np.linalg.norm(mixed)
    if loudness:
        mixed *= min(np.linalg.norm(dry) / loudness, 0.999 / np.max(np.abs(mixed)))
    return np.rint(mixed * 32768).astype(np.int16).reshape(samples.shape)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--strength", type=float, default=1.0)
    args = parser.parse_args()
    if not 0 <= args.strength <= 3:
        parser.error("Strength must be between 0 and 3.")

    rate, samples = wavfile.read(args.input)
    audition = render(samples, rate, strength=args.strength)
    with args.output.open("xb") as file:
        wavfile.write(file, rate, audition)


if __name__ == "__main__":
    main()
