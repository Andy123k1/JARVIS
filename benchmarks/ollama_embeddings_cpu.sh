#!/usr/bin/env bash
# Run inside the Proxmox guest with Docker and Python 3 available.
set -euo pipefail

desktop=${1:?Provide the desktop Ollama base URL.}
threads=${2:-auto}
comparison=${3:-synthetic}
benchmark_dir=$(cd -- "$(dirname -- "$0")" && pwd)
image=docker.io/ollama/ollama:0.40.19@sha256:937b59fe25ffdcc9da5bb392243d72f18b2b8e5ddfdd7a29f015ef8e79fb5ba3
model=qwen3-embedding:0.6b
command -v python3 >/dev/null
case "$comparison" in
    synthetic) benchmark=ollama_embeddings.py ;;
    stored) benchmark=honcho_stored_retrieval.py ;;
    *) printf '%s\n' 'Choose synthetic or stored as the comparison.' >&2; exit 1 ;;
esac
runner_env=()
if [[ $threads != auto ]]; then
    if [[ ! $threads =~ ^[1-9][0-9]*$ ]]; then
        printf '%s\n' 'Provide a positive runner thread count or auto.' >&2
        exit 1
    fi
    runner_env+=(--env "LLAMA_ARG_THREADS=$threads")
fi

container=""
cleanup() {
    if [[ -n $container ]]; then
        docker rm -fv "$container" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf '%s\n' 'Starting the temporary Ollama CPU container. Docker will pull the pinned image if needed.'
container=$(docker run -d --rm --cpus=2 --memory=3g --memory-swap=3g \
    --publish 127.0.0.1::11434 \
    --env OLLAMA_HOST=0.0.0.0:11434 \
    --env CUDA_VISIBLE_DEVICES=-1 --env NVIDIA_VISIBLE_DEVICES=void \
    --env OLLAMA_CONTEXT_LENGTH=4096 --env OLLAMA_KV_CACHE_TYPE=f16 \
    --env OLLAMA_NUM_PARALLEL=1 --env OLLAMA_MAX_LOADED_MODELS=1 "${runner_env[@]}" "$image")
bind=$(docker port "$container" 11434/tcp)
if [[ ! $bind =~ ^127\.0\.0\.1:[0-9]+$ ]]; then
    printf '%s\n' 'The container did not publish the benchmark port on guest loopback.' >&2
    exit 1
fi

client=(docker exec --env OLLAMA_HOST=http://127.0.0.1:11434 "$container" ollama)
ready=0
for ((attempt = 0; attempt < 45; attempt++)); do
    if "${client[@]}" list >/dev/null 2>&1; then
        ready=1
        break
    fi
    sleep 1
done
if (( ! ready )); then
    docker logs --tail 20 "$container" >&2 || true
    printf '%s\n' 'The temporary CPU Ollama server did not become ready.' >&2
    exit 1
fi

"${client[@]}" pull "$model"
python3 -B "$benchmark_dir/$benchmark" "$desktop" "http://$bind"
printf 'CPU runner diagnostics (requested threads: %s)\n' "$threads"
docker logs "$container" 2>&1 | grep -Eo 'n_threads(_batch)?[[:space:]]*=[[:space:]]*[0-9]+|libggml-cpu[^[:space:]]*\.so' | sort -u || true
docker stats --no-stream --format 'CPU test container: {{.MemUsage}} memory' "$container"
