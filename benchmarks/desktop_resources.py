#!/usr/bin/env python3
"""Observe desktop GPU memory and Ollama residency while using JARVIS normally."""

import argparse
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep, time
from urllib.request import ProxyHandler, build_opener
from xml.etree import ElementTree


SETTINGS = (
    "OLLAMA_FLASH_ATTENTION", "OLLAMA_KV_CACHE_TYPE", "OLLAMA_CONTEXT_LENGTH",
    "OLLAMA_NUM_PARALLEL", "OLLAMA_MAX_LOADED_MODELS", "OLLAMA_KEEP_ALIVE",
)
FLAGS = ("-c", "--ctx-size", "-np", "--parallel", "--flash-attn", "--cache-type-k", "--cache-type-v")
MODEL_FIELDS = ("name", "digest", "context_length", "size", "size_vram")
BUFFER = re.compile(r"\b(CUDA\d+)\s+(model|KV|compute) buffer size\s*=\s*([\d.]+)\s*MiB")
CONTEXT = re.compile(r"\b(n_ctx|n_ctx_per_seq|n_seq_max)\s*=\s*(\d+)")
HTTP = build_opener(ProxyHandler({}))


def emit(label, value):
    print(label, json.dumps(value, separators=(",", ":")), flush=True)


def command(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=4, stderr=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""


def get(base, route):
    try:
        with HTTP.open(base + route, timeout=2) as response:
            return json.load(response)
    except (OSError, ValueError):
        return {}


def model_rows(data):
    if "models" not in data:
        return None
    return [{**{key: model[key] for key in MODEL_FIELDS if key in model},
             "quant": (model.get("details") or {}).get("quantization_level")}
            for model in data["models"]]


def integer(node, path):
    match = re.match(r"\s*(\d+)\b", node.findtext(path, ""))
    return int(match.group(1)) if match else None


def gpu_process_name(pid, reported):
    if pid is not None:
        try:
            return Path(os.readlink(f"/proc/{pid}/exe")).name
        except OSError:
            pass
    # NVIDIA can include launch arguments in its process name field.
    executable = reported.split(maxsplit=1)
    return Path(executable[0]).name if executable else None


def inventory_gpu():
    report = command("nvidia-smi", "-q", "-x")
    if not report:
        return None, []
    try:
        root = ElementTree.fromstring(report)
    except ElementTree.ParseError:
        return None, []
    driver = root.findtext("driver_version")
    devices = []
    for gpu in root.findall("gpu"):
        processes = []
        for proc in gpu.findall("processes/process_info"):
            pid = integer(proc, "pid")
            name = gpu_process_name(pid, proc.findtext("process_name", ""))
            processes.append({"pid": pid, "name": name,
                              "type": proc.findtext("type"), "mib": integer(proc, "used_memory")})
        devices.append({"name": gpu.findtext("product_name"), "pci": gpu.findtext("pci/pci_bus_id"),
                        "total_mib": integer(gpu, "fb_memory_usage/total"),
                        "used_mib": integer(gpu, "fb_memory_usage/used"),
                        "free_mib": integer(gpu, "fb_memory_usage/free"),
                        "reserved_mib": integer(gpu, "fb_memory_usage/reserved"),
                        "gpu_pct": integer(gpu, "utilization/gpu_util"),
                        "temp_c": integer(gpu, "temperature/gpu_temp"), "processes": processes})
    return driver, devices


def ollama_processes():
    rows = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            name = (proc / "comm").read_text().strip()
            if name not in {"ollama", "llama-server"}:
                continue
            argv = (proc / "cmdline").read_bytes().decode(errors="replace").split("\0")
        except OSError:
            continue
        # Allowlist runner flags and server settings. Omit full command lines and environments.
        flags = {flag: value for flag, value in zip(argv, argv[1:])
                 if flag in FLAGS and re.fullmatch(r"\d+|f16|f32|q8_0|q4_0|auto|on|off", value)}
        try:
            env = (proc / "environ").read_bytes().decode(errors="replace").split("\0")
            settings = {key: value for key, _, value in (item.partition("=") for item in env)
                        if key in SETTINGS and re.fullmatch(r"auto|on|off|true|false|f16|q[48]_0|-?[\d.hms]+", value)}
        except OSError:
            settings = None
        rows.append({"pid": int(proc.name), "name": name, "flags": flags, "settings": settings})
    return sorted(rows, key=lambda row: row["pid"])


def recent_allocations(since):
    raw = command("journalctl", "--no-pager", "--output=json", "-n", "2000", "--since", f"@{int(since)}",
                  "_COMM=ollama", "+", "_COMM=llama-server")
    rows = []
    for line in raw.splitlines():
        try:
            record = json.loads(line)
            timestamp = int(record["__REALTIME_TIMESTAMP"]) // 1_000_000
        except (KeyError, ValueError):
            continue
        message = record.get("MESSAGE", "")
        if not isinstance(message, str):
            continue
        buffers = BUFFER.findall(message)
        contexts = CONTEXT.findall(message)
        if buffers or contexts:
            rows.append({"epoch_s": timestamp,
                         "pid": record.get("_PID"), "buffers_mib": buffers, "context": dict(contexts)})
    return rows[-40:]


def system_load():
    available = re.search(r"^MemAvailable:\s+(\d+) kB", Path("/proc/meminfo").read_text(), re.M)
    return {"load_1m": os.getloadavg()[0], "available_ram_mib": int(available.group(1)) // 1024 if available else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Ollama API address configured in Open WebUI")
    parser.add_argument("--seconds", type=int, default=75)
    args = parser.parse_args()
    if args.seconds < 1:
        parser.error("--seconds must be positive")
    base = args.url.rstrip("/")
    version = get(base, "/api/version").get("version")
    emit("baseline", {"utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "ollama_version": version, "seconds": args.seconds})
    emit("installed_models", model_rows(get(base, "/api/tags")))

    previous = None
    peaks = {}
    start = monotonic()
    while monotonic() - start < args.seconds or previous is None:
        tick = monotonic()
        driver, gpus = inventory_gpu()
        models = model_rows(get(base, "/api/ps"))
        runners = ollama_processes()
        sample = {"t_s": round(tick - start, 2), "driver": driver, **system_load(),
                  "gpus": gpus, "resident": models, "ollama": runners}
        state = (models, runners, bool(gpus))
        if state != previous:
            emit("residency_change", sample)
        previous = state
        for gpu in gpus:
            device = gpu["pci"] or gpu["name"]
            reading = gpu["used_mib"]
            if reading is not None and (device not in peaks or reading > peaks[device][0]):
                peaks[device] = (reading, {**sample, "gpus": [gpu]})
        sleep(max(0, min(tick + 1, start + args.seconds) - monotonic()))

    for _, sample in peaks.values():
        emit("gpu_peak", sample)
    emit("runner_allocations", recent_allocations(time() - args.seconds - 900))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
