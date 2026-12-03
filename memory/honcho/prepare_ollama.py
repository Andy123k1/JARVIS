"""Use the existing local Ollama server and prepare its Honcho embedding model."""

import json
import sys
from urllib.request import ProxyHandler, Request, build_opener


host, chat_model = sys.argv[1:]
base = f"http://{host}:11434"
opener = build_opener(ProxyHandler({}))
embedding_model = "qwen3-embedding:0.6b"
with opener.open(f"{base}/api/tags", timeout=10) as response:
    models = {item["name"] for item in json.load(response)["models"]}
if chat_model not in models:
    raise SystemExit(f"The configured Ollama endpoint does not have {chat_model} installed.")
if embedding_model not in models:
    print(f"Downloading {embedding_model} on the existing Ollama server.", flush=True)
    request = Request(f"{base}/api/pull", json.dumps({"model": embedding_model}).encode(),
                      {"Content-Type": "application/json"})
    status = None
    with opener.open(request, timeout=180) as response:
        for line in response:
            item = json.loads(line)
            if "error" in item:
                raise SystemExit(f"Ollama model download failed: {item['error']}")
            status = item.get("status")
    if status != "success":
        raise SystemExit("Ollama did not confirm the embedding download.")

request = Request(f"{base}/v1/embeddings", json.dumps({"model": embedding_model, "input": "Honcho startup"}).encode(),
                  {"Content-Type": "application/json"})
with opener.open(request, timeout=45) as response:
    vector = json.load(response)["data"][0]["embedding"]
if len(vector) != 1024:
    raise SystemExit(f"Expected 1024 embedding dimensions, got {len(vector)}.")
print(f"Ollama has {chat_model} and its embedding endpoint returned 1024 dimensions.")
