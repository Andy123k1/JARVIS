"""Configure the private desktop speech worker and print its pairing code."""

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import secrets
import socket
import subprocess
import sys
import tarfile
from pathlib import Path


def write_router_command(folder: Path) -> Path:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for name in ("native_tts.py", "install_native_router.sh"):
            archive.add(folder / name, arcname=name)
    package = gzip.compress(buffer.getvalue(), mtime=0)
    digest = hashlib.sha256(package).hexdigest()
    encoded = base64.encodebytes(package).decode("ascii")
    path = folder / "proxmox-paste.sh"
    path.write_text(
        "bash <<'JARVIS_ROUTER'\nset -euo pipefail\numask 077\n"
        "stage=$(mktemp -d)\ntrap 'rm -rf -- \"$stage\"' EXIT\n"
        "base64 -d > \"$stage/router.tgz\" <<'PACKAGE'\n"
        f"{encoded}PACKAGE\n"
        f"printf '%s  %s\\n' '{digest}' \"$stage/router.tgz\" | sha256sum -c -\n"
        "tar -xzf \"$stage/router.tgz\" -C \"$stage\"\n"
        "bash \"$stage/install_native_router.sh\" \"$stage/native_tts.py\"\n"
        "JARVIS_ROUTER\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    return path


def main():
    from huggingface_hub import snapshot_download

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("--guest", default="192.168.68.54", help="Proxmox guest 107 address")
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect((args.guest, 9))
        desktop = probe.getsockname()[0]
    candidates = sorted((args.studio / "auditions").glob("clean-electronic-*"), reverse=True)
    reference = next((path for path in candidates
                      if all((path / name).is_file() for name in ("reference-clean.wav", "reference.txt"))), None)
    if reference is None:
        parser.error("The approved clean voice reference could not be found.")
    model_path = snapshot_download("Qwen/Qwen3-TTS-12Hz-1.7B-Base", local_files_only=True)

    state = folder / "desktop.json"
    certificate, private_key = folder / "desktop.crt", folder / "desktop.key"
    if state.exists():
        config = json.loads(state.read_text())
        if config["bind"] != desktop:
            parser.error("The desktop IP changed. Move this pilot's native directory aside and pair the new address.")
    else:
        subprocess.run([
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256", "-days", "1825",
            "-subj", "/CN=JARVIS Desktop Voice", "-addext", f"subjectAltName=IP:{desktop}",
            "-addext", "basicConstraints=critical,CA:TRUE", "-keyout", str(private_key), "-out", str(certificate),
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        config = {"key": secrets.token_hex(32), "bind": desktop}
    config.update(
        allowed_peer=args.guest, reference=str(reference), model_path=model_path,
        cert_path=str(certificate), key_path=str(private_key),
    )
    state.write_text(json.dumps(config), encoding="utf-8")
    state.chmod(0o600)

    unit_directory = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "systemd/user"
    unit_directory.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(folder / "native_tts.py"), "desktop", str(state)]
    invocation = " ".join(json.dumps(part.replace("%", "%%")) for part in command)
    unit = unit_directory / "jarvis-native-tts.service"
    unit.write_text(
        "[Unit]\nDescription=JARVIS desktop voice\n\n"
        "[Service]\nEnvironment=HF_HUB_OFFLINE=1\nEnvironment=PYTHONUNBUFFERED=1\n"
        f"ExecStart={invocation}\nRestart=on-failure\nRestartSec=5\n\n"
        "[Install]\nWantedBy=default.target\n",
        encoding="utf-8",
    )
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "jarvis-native-tts.service"], check=True)
    subprocess.run(["systemctl", "--user", "restart", "jarvis-native-tts.service"], check=True)

    pairing = {"desktop": desktop, "certificate": certificate.read_text(), "desktop_key": config["key"]}
    code = folder / "pairing-code"
    code.write_bytes(base64.urlsafe_b64encode(json.dumps(pairing, separators=(",", ":")).encode()) + b"\n")
    code.chmod(0o600)
    print(f"Desktop voice service started at {desktop}:8767. Pairing code is in {code}.", flush=True)
    print(f"Proxmox setup command is in {write_router_command(folder)}.", flush=True)


if __name__ == "__main__":
    main()
