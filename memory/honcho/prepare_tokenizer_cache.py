"""Fetch public, hash-verified tiktoken tables before starting the offline fixture."""

import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen


ENCODINGS = {
    "o200k_base": "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d",
    "cl100k_base": "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7",
}


def prepare(cache):
    cache.mkdir(parents=True, exist_ok=True)
    cache.chmod(0o755)
    for name, digest in ENCODINGS.items():
        origin = f"https://openaipublic.blob.core.windows.net/encodings/{name}.tiktoken"
        cache_key = hashlib.sha1(origin.encode(), usedforsecurity=False).hexdigest()
        target = cache / cache_key
        if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            target.chmod(0o644)
            continue

        mirror = f"https://raw.githubusercontent.com/knuddelsgmbh/jtokkit/main/lib/src/main/resources/com/knuddels/jtokkit/{name}.tiktoken"
        with urlopen(mirror, timeout=30) as response:
            content = response.read(5_000_000)
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(f"{name} does not match the upstream tiktoken checksum")
        staged = target.with_suffix(".checked")
        staged.write_bytes(content)
        staged.chmod(0o644)
        staged.replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    prepare(parser.parse_args().cache)
