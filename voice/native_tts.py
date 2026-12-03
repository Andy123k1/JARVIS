"""Serve the approved desktop voice and route Open WebUI's normal TTS requests."""

import argparse
import hmac
import json
import ssl
import traceback
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


CUSTOM_VOICE = "jarvis-film"
KOKORO = "jarvis-kokoro"
SPEECH = "/v1/audio/speech"
MAX_AUDIO = 32 * 1024 * 1024


def upstream(connection, method, path, payload=None, key=None):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    body = json.dumps(payload).encode() if payload is not None else None
    try:
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        if response.status != 200:
            raise HTTPException(f"HTTP {response.status}")
        data = response.read(MAX_AUDIO + 1)
        if not data or len(data) > MAX_AUDIO:
            raise HTTPException("Unexpected response size")
        return data, response.getheader("Content-Type", "application/octet-stream")
    finally:
        connection.close()


def audio_response(result):
    data, content_type = result
    if content_type.split(";", 1)[0] not in {"audio/wav", "audio/x-wav", "audio/mpeg", "audio/ogg", "audio/flac", "audio/aac"}:
        raise HTTPException("Unexpected audio format")
    return data, content_type


class Router:
    def __init__(self, config):
        self.desktop = config["desktop"]
        self.key = config["desktop_key"]
        self.fallback = config.get("fallback_voice", "bm_george")
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_verify_locations(cadata=config["certificate"])

    def call_desktop(self, method, path, payload=None):
        connection = HTTPSConnection(self.desktop, 8767, timeout=3, context=self.context)
        try:
            connection.connect()
            connection.sock.settimeout(30)
            return upstream(connection, method, path, payload, self.key)
        finally:
            connection.close()

    def health(self):
        try:
            self.call_desktop("GET", "/health")
            return {"status": "ok", "desktop": "reachable"}
        except (OSError, HTTPException) as error:
            return {"status": "ok", "desktop": "unreachable", "reason": type(error).__name__}

    def voices(self):
        known = {self.fallback: self.fallback}
        try:
            data, _ = upstream(HTTPConnection(KOKORO, 8880, timeout=3), "GET", "/v1/audio/voices")
            values = json.loads(data).get("voices", [])
            for voice in values:
                if isinstance(voice, str):
                    known[voice] = voice
                elif isinstance(voice, dict) and isinstance(voice.get("id"), str):
                    known[voice["id"]] = voice.get("name") or voice["id"]
        except (OSError, HTTPException, AttributeError, TypeError, ValueError):
            pass
        known[CUSTOM_VOICE] = "JARVIS Film"
        return {"voices": [{"id": name, "name": label} for name, label in known.items()]}

    def speak(self, payload):
        voice = payload.get("voice") or self.fallback
        if voice == CUSTOM_VOICE:
            try:
                result = self.call_desktop("POST", SPEECH, {"input": payload["input"]})
                audio = audio_response(result)
                print("Served JARVIS Film voice.", flush=True)
                return audio
            except (OSError, HTTPException) as error:
                print(f"Desktop voice unavailable ({type(error).__name__}). Using Kokoro.", flush=True)
                voice = self.fallback
        kokoro_payload = {**payload, "voice": voice, "model": "kokoro"}
        return audio_response(upstream(HTTPConnection(KOKORO, 8880, timeout=30), "POST", SPEECH, kokoro_payload))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def authorized(self):
        supplied = self.headers.get("Authorization", "").encode()
        return hmac.compare_digest(supplied, self.server.authorization)

    def reply(self, status, content, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        try:
            self.wfile.write(content)
        except OSError:
            pass

    def error(self, status, message):
        self.reply(status, json.dumps({"detail": message}).encode(), "application/json")

    def do_GET(self):
        if self.server.voice is not None:
            if not self.authorized():
                return self.error(401, "Invalid speech key")
            data = {"status": "ok"} if self.path == "/health" else None
        elif self.path == "/health":
            data = self.server.router.health()
        elif self.path == "/v1/audio/voices":
            data = self.server.router.voices()
        elif self.path in ("/v1/audio/models", "/v1/models"):
            data = {"models": [{"id": "kokoro", "name": "Kokoro / JARVIS Film"}]}
        else:
            data = None
        if data is None:
            return self.error(404, "Unknown speech route")
        self.reply(200, json.dumps(data).encode(), "application/json")

    def do_POST(self):
        if self.path != SPEECH:
            return self.error(404, "Unknown speech route")
        if not self.authorized():
            return self.error(401, "Invalid speech key")
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 1024 * 1024:
                return self.error(413, "Unsupported speech request size")
            self.connection.settimeout(5)
            payload = json.loads(self.rfile.read(size))
            text = payload["input"]
            if not isinstance(text, str) or not text.strip():
                return self.error(400, "Speech input must be nonempty text")
        except (KeyError, OSError, TypeError, ValueError):
            return self.error(400, "Invalid speech request")

        try:
            if self.server.voice is not None:
                if len(text) > 1200:
                    return self.error(413, "Custom synthesis expects a short sentence or paragraph")
                data, content_type = self.server.voice.synthesize(text), "audio/wav"
            else:
                data, content_type = self.server.router.speak(payload)
        except Exception as error:
            print(f"Speech service unavailable ({type(error).__name__}).", flush=True)
            if self.server.voice is not None:
                traceback.print_exc()
            return self.error(503, "Speech is temporarily unavailable")
        self.reply(200, data, content_type)


class Server(ThreadingHTTPServer):
    def __init__(self, address, config, *, voice=None, router=None):
        self.authorization = f"Bearer {config['key']}".encode()
        self.voice = voice
        self.router = router
        self.allowed_peer = config.get("allowed_peer")
        self.tls = None
        if voice is not None:
            self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            self.tls.load_cert_chain(config["cert_path"], config["key_path"])
        super().__init__(address, Handler)

    def verify_request(self, request, client_address):
        return self.allowed_peer is None or client_address[0] == self.allowed_peer

    def process_request_thread(self, request, client_address):
        if self.tls is not None:
            try:
                request.settimeout(5)
                request = self.tls.wrap_socket(request, server_side=True)
            except OSError:
                self.shutdown_request(request)
                return
        super().process_request_thread(request, client_address)

    def service_actions(self):
        if self.voice is not None:
            self.voice.release_if_idle()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("desktop", "router"))
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if args.mode == "desktop":
        from synthesis import Voice

        reference = Path(config["reference"])
        server = Server((config["bind"], 8767), config, voice=Voice(reference, config["model_path"]))
        print(f"Native JARVIS voice ready. Reference: {reference.name}.", flush=True)
    else:
        server = Server(("0.0.0.0", 8800), config, router=Router(config))
        print("Open WebUI speech router ready.", flush=True)
    with server:
        server.serve_forever()


if __name__ == "__main__":
    main()
