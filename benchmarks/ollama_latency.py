#!/usr/bin/env python3
"""Measure local Ollama streaming latency with paired conversation prompts."""

import argparse
import json
import shutil
import subprocess
import tempfile
from statistics import median
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener


SYSTEM = "You are JARVIS, a composed British assistant with dry wit. Reply in one sentence."
PROMPTS = (
    "I've reorganised my cables twice. Give me an excuse to go make tea.",
    "I just spent five minutes looking for a window that was already open. Give me a dry reply.",
    "I've got ten minutes away from the screen. Pick one small thing for me to do.",
)
CLIENT = build_opener(ProxyHandler({}))


def request(base_url, route, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    return CLIENT.open(Request(base_url + route, body, {"Content-Type": "application/json"}), timeout=90)


def read_json(base_url, route, payload=None):
    with request(base_url, route, payload) as response:
        return json.load(response)


def residency(base_url, model, label):
    models = read_json(base_url, "/api/ps")["models"]
    active = next((entry for entry in models if entry.get("name") == model or entry.get("model") == model), {})
    fields = ("context_length", "size", "size_vram", "runner")
    print(label, {key: active.get(key) for key in fields} if active else "model unloaded", flush=True)
    return active.get("context_length")


def measure(base_url, model, prompt, thinking, context, *, expected_answer=None):
    options = {"temperature": 0, "num_predict": 512}
    if context:
        options["num_ctx"] = context
    payload = {
        "model": model, "think": thinking, "stream": True, "options": options,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
    }
    first_token = first_answer = None
    emitted_thinking = False
    answer = []
    start = perf_counter()
    with request(base_url, "/api/chat", payload) as response:
        for line in response:
            if not line.strip():
                continue
            event = json.loads(line)
            elapsed = round(perf_counter() - start, 3)
            if "error" in event:
                raise RuntimeError(f"Ollama returned an error: {event['error']}")
            message = event.get("message") or {}
            thought = message.get("thinking") or ""
            content = message.get("content") or ""
            if expected_answer is not None:
                answer.append(content)
            emitted_thinking |= bool(thought)
            if first_token is None and (thought or content):
                first_token = elapsed
            if first_answer is None and content.strip():
                first_answer = elapsed
            if event.get("done"):
                break
        else:
            raise RuntimeError("Ollama closed the stream before the final timing event.")

    stats = {key: event.get(key, 0) for key in ("load_duration", "prompt_eval_duration", "eval_duration")}
    tokens = event.get("eval_count", 0)
    result = {
        "first_token_s": first_token, "first_answer_s": first_answer, "wall_s": elapsed,
        "server_s": round(event.get("total_duration", 0) / 1e9, 3),
        "load_ms": round(stats["load_duration"] / 1e6, 1),
        "prefill_ms": round(stats["prompt_eval_duration"] / 1e6, 1),
        "cached_prompt_tokens": event.get("prompt_eval_cached_count"),
        "prompt_tokens": event.get("prompt_eval_count"), "generated_tokens": tokens,
        "tokens_per_s": round(tokens * 1e9 / stats["eval_duration"], 1) if stats["eval_duration"] else None,
        "emitted_thinking": emitted_thinking, "done_reason": event.get("done_reason"),
    }
    if expected_answer is not None:
        result["exact_answer"] = " ".join("".join(answer).split()) == expected_answer
    return result


def long_context_prompt():
    records = [f"Archive record {index:04d}: routine locker inspection completed, no follow-up required."
               for index in range(420)]
    records[17] = "Archive record 0017: the Cedar parcel code is ALPHA-7246."
    records[347] = "Archive record 0347: the Harbor crate label is OMEGA-9031."
    records.append("What are the Cedar parcel code and Harbor crate label? Return only the two values, separated by one space.")
    return "\n".join(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Ollama API base URL")
    parser.add_argument("--model", default="qwen3:14b")
    parser.add_argument("--context", type=int, help="Override the context size for these requests")
    parser.add_argument("--check-context", action="store_true", help="Check two facts in a long synthetic prompt")
    args = parser.parse_args()
    if args.context is not None and args.context <= 0:
        parser.error("--context must be positive")
    base_url = args.url.rstrip("/")
    version = read_json(base_url, "/api/version")["version"]
    details = read_json(base_url, "/api/show", {"model": args.model})["details"]
    print("Ollama", version, args.model, details.get("parameter_size"), details.get("quantization_level"), flush=True)
    resident_context = residency(base_url, args.model, "Before benchmark")
    context = args.context or resident_context

    timings = {False: [], True: []}
    with tempfile.TemporaryFile(mode="w+t") as samples:
        monitor = None
        if shutil.which("nvidia-smi"):
            subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"], check=False)
            monitor = subprocess.Popen(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits", "--loop-ms=500"],
                stdout=samples, stderr=subprocess.DEVNULL,
            )
        try:
            print("Initial request", measure(base_url, args.model, "Say ready in one word.", False, context), flush=True)
            loaded_context = residency(base_url, args.model, "After initial request")
            context = args.context or loaded_context or context
            for pair, prompt in enumerate(PROMPTS, 1):
                for thinking in ((False, True) if pair % 2 else (True, False)):
                    result = measure(base_url, args.model, prompt, thinking, context)
                    timings[thinking].append(result["first_answer_s"])
                    print(f"Pair {pair} think={thinking}", result, flush=True)
            if args.check_context:
                result = measure(base_url, args.model, long_context_prompt(), False, context,
                                 expected_answer="ALPHA-7246 OMEGA-9031")
                print("Long-context check", result, flush=True)
        finally:
            if monitor is not None:
                monitor.terminate()
                monitor.wait()
        samples.seek(0)
        readings = []
        for line in samples:
            fields = [part.strip() for part in line.split(",")]
            if len(fields) == 2 and all(part.isdecimal() for part in fields):
                readings.append(tuple(map(int, fields)))
        if readings:
            print(f"GPU samples {len(readings)}, peak utilization {max(row[0] for row in readings)}%, peak VRAM {max(row[1] for row in readings)} MiB")
        else:
            print("GPU samples unavailable")

    residency(base_url, args.model, "After benchmark")
    for thinking, answers in timings.items():
        visible = [time for time in answers if time is not None]
        midpoint = round(median(visible), 3) if visible else None
        print(f"Median first answer think={thinking} {midpoint} s across {len(visible)}/{len(answers)} replies")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(f"Benchmark stopped: {error}") from error
