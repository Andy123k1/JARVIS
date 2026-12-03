"""Run the approved Qwen voice and effect on the configured device."""

import io
import os
from pathlib import Path
from threading import Lock
from time import monotonic


IDLE_SECONDS = 90


class Voice:
    def __init__(self, reference: Path, model_path: str | None = None):
        self.reference = reference
        self.model_path = model_path
        self.device = os.environ.get("JARVIS_TTS_DEVICE", "cuda:0")
        if self.device not in {"cpu", "cuda:0"}:
            raise ValueError("JARVIS_TTS_DEVICE must be cpu or cuda:0")
        self.cpu_dtype = os.environ.get("JARVIS_TTS_CPU_DTYPE", "float32")
        if self.cpu_dtype not in {"float32", "bfloat16"}:
            raise ValueError("JARVIS_TTS_CPU_DTYPE must be float32 or bfloat16")
        self.model = None
        self.prompt = None
        self.last_used = 0.0
        self.retry_at = 0.0
        self.lock = Lock()

    def unload(self):
        self.prompt = None
        self.model = None
        if self.device == "cuda:0":
            import torch

            torch.cuda.empty_cache()

    def synthesize(self, text: str) -> bytes:
        import numpy as np
        import soundfile as sf
        import torch
        from huggingface_hub import snapshot_download
        from qwen_tts import Qwen3TTSModel

        from electronic_edge import render

        with self.lock, torch.inference_mode():
            started = monotonic()
            if started < self.retry_at:
                raise RuntimeError("Waiting before retrying voice synthesis")
            try:
                if self.model is None:
                    if self.device == "cuda:0":
                        if not torch.cuda.is_available():
                            raise RuntimeError("CUDA is unavailable")
                        free, _ = torch.cuda.mem_get_info()
                        print(f"Loading the custom voice with {free / 2**30:.1f} GiB VRAM free.", flush=True)
                    else:
                        print(f"Loading the custom voice on CPU ({self.cpu_dtype}).", flush=True)
                    model_path = self.model_path or snapshot_download(
                        "Qwen/Qwen3-TTS-12Hz-1.7B-Base", local_files_only=True,
                    )
                    dtype = getattr(torch, self.cpu_dtype) if self.device == "cpu" else torch.bfloat16
                    self.model = Qwen3TTSModel.from_pretrained(
                        model_path, device_map=self.device, dtype=dtype,
                        attn_implementation="sdpa",
                    )
                    self.prompt = self.model.create_voice_clone_prompt(
                        ref_audio=str(self.reference / "reference-clean.wav"),
                        ref_text=(self.reference / "reference.txt").read_text(encoding="utf-8").strip(),
                    )
                torch.manual_seed(2410)
                waves, rate = self.model.generate_voice_clone(
                    text=text, language="English", voice_clone_prompt=self.prompt,
                )
                pcm = np.rint(np.clip(waves[0], -1, 1) * 32767).astype(np.int16)
                output = io.BytesIO()
                sf.write(output, render(pcm, rate, strength=2.3), rate, format="WAV", subtype="PCM_16")
                print(f"Custom speech generated in {monotonic() - started:.2f} s.", flush=True)
                return output.getvalue()
            except Exception:
                self.unload()
                self.retry_at = monotonic() + 20
                raise
            finally:
                self.last_used = monotonic()

    def release_if_idle(self):
        if not self.lock.acquire(blocking=False):
            return
        try:
            if self.model is not None and monotonic() - self.last_used >= IDLE_SECONDS:
                self.unload()
                print(f"Released the custom voice model on {self.device} after idle time.", flush=True)
        finally:
            self.lock.release()
