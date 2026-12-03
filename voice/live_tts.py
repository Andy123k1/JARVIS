"""Serve the selected JARVIS voice to the opted-in browser on this desktop."""

import argparse
import hmac
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from synthesis import Voice


SITE = "https://ai.home"
ADDRESS = ("127.0.0.1", 8766)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, content=b""):
        self.send_response(status)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Vary", "Origin")
        if self.headers.get("Origin") == SITE:
            self.send_header("Access-Control-Allow-Origin", SITE)
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        if content:
            self.send_header("Content-Type", "audio/wav")
        self.end_headers()
        if content:
            self.wfile.write(content)

    def do_OPTIONS(self):
        self.reply(204 if self.path == "/speech" and self.headers.get("Origin") == SITE else 403)

    def do_POST(self):
        if self.path != "/speech" or self.headers.get("Origin") != SITE:
            return self.reply(403)
        authorization = self.headers.get("Authorization", "").encode()
        if not hmac.compare_digest(authorization, self.server.authorization):
            return self.reply(401)

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                return self.reply(413)
            self.connection.settimeout(5)
            request = json.loads(self.rfile.read(length))
            text = request["input"]
            if not isinstance(text, str) or not 0 < len(text.strip()) <= 1200:
                return self.reply(400)
        except (KeyError, OSError, TypeError, ValueError):
            return self.reply(400)

        try:
            audio = self.server.voice.synthesize(text)
        except Exception as error:
            print(f"Custom voice unavailable ({type(error).__name__}). Kokoro can take over.", flush=True)
            return self.reply(503)
        try:
            self.reply(200, audio)
        except OSError:
            pass


class Server(ThreadingHTTPServer):
    def service_actions(self):
        self.voice.release_if_idle()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--studio", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--browser-script", action="store_true")
    args = parser.parse_args()
    token_file = args.studio / "voice-token"
    try:
        with os.fdopen(os.open(token_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="ascii") as file:
            file.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    token = token_file.read_text(encoding="ascii").strip()
    if len(token) != 64 or any(char not in "0123456789abcdef" for char in token):
        parser.error("The local voice token is invalid.")

    if args.browser_script:
        template = Path(__file__).with_name("zen-voice.user.js").read_text(encoding="utf-8")
        print(template.replace("__JARVIS_VOICE_TOKEN__", token))
        return

    reference = args.reference
    if reference is None:
        candidates = sorted((args.studio / "auditions").glob("clean-electronic-*"), reverse=True)
        reference = next((path for path in candidates
                          if (path / "reference-clean.wav").is_file() and (path / "reference.txt").is_file()), None)
    if reference is None or not all((reference / name).is_file() for name in ("reference-clean.wav", "reference.txt")):
        parser.error("The approved clean reference and transcript could not be found.")
    with Server(ADDRESS, Handler) as server:
        server.authorization = f"Bearer {token}".encode()
        server.voice = Voice(reference)
        print(f"JARVIS voice pilot listening on localhost. Using {reference.name}. Ctrl+C stops it.", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
