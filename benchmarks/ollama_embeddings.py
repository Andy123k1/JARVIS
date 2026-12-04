#!/usr/bin/env python3
"""Compare Honcho's embedding model on two already-running Ollama endpoints."""

import argparse
from math import fsum, isfinite, sqrt
from statistics import median
from time import perf_counter

from ollama_latency import read_json


MODEL = "qwen3-embedding:0.6b"
DIMENSIONS = 1024
DOCUMENTS = (
    "To renew the library book, sign in to your library account and open Loans.",
    "The train leaves platform four at noon. Keep your ticket until the end of the journey.",
    "Use a wide pot with well-drained soil when moving rosemary to the balcony.",
    "Library membership can be renewed in person with proof of address.",
)
QUERIES = (
    "How can I extend the time I have a borrowed book?",
    "Where do I catch the midday train?",
    "What sort of container does rosemary grow well in?",
)


def model_info(url):
    version = read_json(url, "/api/version")["version"]
    models = read_json(url, "/api/tags")["models"]
    info = next((model for model in models if model["name"] == MODEL), None)
    if not info or not info.get("digest"):
        raise ValueError(f"{MODEL} must already be installed on both benchmark endpoints.")
    if info["details"]["quantization_level"] != "Q8_0":
        raise ValueError(f"Expected the deployed Q8_0 revision of {MODEL}.")
    return version, info["digest"]


def residency(url):
    models = read_json(url, "/api/ps")["models"]
    return next((model for model in models if model["name"] == MODEL), None)


def embed(url, strings):
    start = perf_counter()
    result = read_json(url, "/v1/embeddings", {
        "model": MODEL, "input": strings, "encoding_format": "float",
    })
    milliseconds = (perf_counter() - start) * 1000
    entries = sorted(result["data"], key=lambda entry: entry["index"])
    if [entry["index"] for entry in entries] != list(range(len(strings))):
        raise ValueError("The endpoint returned unexpected embedding indices.")
    vectors = [entry["embedding"] for entry in entries]
    if any(len(vector) != DIMENSIONS or not all(isfinite(value) for value in vector) for vector in vectors):
        raise ValueError(f"Expected {DIMENSIONS} finite embedding values for each input.")
    return vectors, milliseconds


def measure(url, repeats, label):
    prior = residency(url)
    vectors, first_ms = embed(url, DOCUMENTS + QUERIES)
    warm_ms = [embed(url, [query])[1] for _ in range(repeats) for query in QUERIES]
    current = residency(url)
    if not current or "size_vram" not in current:
        raise ValueError(f"{label} did not report the loaded embedding model's VRAM allocation.")
    print(f"{label}: first batch {first_ms:.1f} ms (previously resident={bool(prior)})", flush=True)
    print(f"{label}: warm single query median {median(warm_ms):.1f} ms, max {max(warm_ms):.1f} ms, "
          f"model allocation {current['size_vram']:,} bytes VRAM", flush=True)
    return vectors, current["size_vram"]


def cosine(a, b):
    norm = sqrt(fsum(x * x for x in a) * fsum(y * y for y in b))
    if not norm:
        raise ValueError("An endpoint returned a zero embedding vector.")
    return fsum(x * y for x, y in zip(a, b)) / norm


def ranking(query, documents):
    return sorted(range(len(documents)), key=lambda index: cosine(query, documents[index]), reverse=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desktop", help="Existing desktop Ollama base URL")
    parser.add_argument("cpu", help="Isolated CPU-only Ollama base URL")
    parser.add_argument("--repeats", type=int, default=3, help="Warm repeats of each query")
    args = parser.parse_args()
    desktop, cpu = args.desktop.rstrip("/"), args.cpu.rstrip("/")
    if desktop == cpu or args.repeats < 1:
        parser.error("provide distinct endpoints and a positive repeat count")
    desktop_version, desktop_digest = model_info(desktop)
    cpu_version, cpu_digest = model_info(cpu)
    if cpu_digest != desktop_digest:
        raise ValueError(f"Model digest mismatch (desktop={desktop_digest}, CPU={cpu_digest}).")
    print(f"{MODEL} Q8_0, digest {desktop_digest}, desktop Ollama {desktop_version}, CPU Ollama {cpu_version}", flush=True)
    current, desktop_vram = measure(desktop, args.repeats, "desktop")
    candidate, cpu_vram = measure(cpu, args.repeats, "CPU")
    if not desktop_vram or cpu_vram != 0:
        raise ValueError("Expected GPU residency on the desktop and zero VRAM on the CPU endpoint.")

    print(f"Same-text minimum cosine similarity: {min(cosine(a, b) for a, b in zip(current, candidate)):.8f}")
    print(f"Maximum absolute component difference: "
          f"{max(abs(x - y) for a, b in zip(current, candidate) for x, y in zip(a, b)):.8f}")
    count = len(DOCUMENTS)
    original_docs, original_queries = current[:count], current[count:]
    new_docs, new_queries = candidate[:count], candidate[count:]
    for index, (original, new) in enumerate(zip(original_queries, new_queries), 1):
        baseline = ranking(original, original_docs)
        existing = ranking(new, original_docs)
        future = ranking(new, new_docs)
        print(f"Query {index} ranks: desktop={baseline}, CPU over existing={existing}, CPU over new={future}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"Benchmark stopped: {error}") from error
