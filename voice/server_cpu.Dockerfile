FROM python:3.12-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libsndfile1 sox \
    && rm -rf /var/lib/apt/lists/*
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        torch==2.9.1+cpu torchaudio==2.9.1+cpu \
    && python -m pip install --no-cache-dir qwen-tts==0.1.1

WORKDIR /jarvis
COPY --chown=65534:65534 native_tts.py synthesis.py electronic_edge.py ./
ENV JARVIS_TTS_DEVICE=cpu HF_HUB_OFFLINE=1 CUDA_VISIBLE_DEVICES="" \
    OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 HOME=/tmp NUMBA_CACHE_DIR=/tmp/numba \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
ENTRYPOINT ["python", "native_tts.py", "desktop", "/run/voice/worker.json"]
