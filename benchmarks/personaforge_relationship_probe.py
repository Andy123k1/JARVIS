"""Measure what Honcho history can say about how the user responds to JARVIS.

Read-only. Lists recent Honcho chat sessions (skipping forgotten ones), pairs
each user message with the JARVIS reply before it, and reads the user's mood
in response with the installed Pilot's own mood reader. Reports how many
pairs exist, how clearly they read, the spread of responses across days and
sessions, and how many conclusions each of the four peer perspectives holds.
Prints up to 70 characters of each user message to this console only. Set
JARVIS_PAIRS (default 40) to change the sample. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, time
import types
from collections import Counter
from http.client import HTTPConnection
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
DATA = Path(os.environ.get("JARVIS_DATA", "/app/backend/data"))
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
PAIRS = int(os.environ.get("JARVIS_PAIRS", "40"))
WORKSPACE = "/v3/workspaces/jarvis-experimental"
PEERS = ("jarvis-user", "jarvis-assistant")
TOKEN = json.loads((DATA / ".jarvis-honcho.json").read_text())["token"]
try:
    FORGOTTEN = set((DATA / ".jarvis-honcho-forgotten").read_text().split())
except FileNotFoundError:
    FORGOTTEN = set()


class StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path, target=None):
        if name == "open_webui" or name.startswith("open_webui."):
            return importlib.machinery.ModuleSpec(name, self, is_package=True)
        return None

    def create_module(self, spec):
        module = types.ModuleType(spec.name)
        module.__path__ = []
        module.__getattr__ = lambda attr: type(attr, (), {})
        return module

    def exec_module(self, module):
        pass


def load_pilot():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?',
                         ("jarvis_personaforge_pilot",)).fetchone()[0]
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    if "MOOD_PROMPT" not in ns:
        raise SystemExit("The installed Pilot has no mood reader (0.3.0 or later).")
    return ns


def honcho(path, payload=None, method="POST"):
    conn = HTTPConnection("jarvis-honcho-api", 8000, timeout=15)
    try:
        conn.request(method, WORKSPACE + path,
                     json.dumps(payload).encode() if payload is not None else None,
                     {"Authorization": "Bearer " + TOKEN,
                      "Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
        if response.status != 200:
            raise SystemExit(f"Honcho returned HTTP {response.status} for {path}")
        return json.loads(body)
    finally:
        conn.close()


def paged(path, payload, limit=20):
    items, page = [], 1
    while page <= limit:
        result = honcho(f"{path}?page={page}&size=100", payload)
        items.extend(result.get("items") or [])
        if page >= (result.get("pages") or 1):
            break
        page += 1
    return items


def base(session):
    return session[:-len("-history")] if session.endswith("-history") else session


def collect_pairs():
    sessions = [row for row in paged("/sessions/list", {})
                if row["id"].startswith("chat-") and base(row["id"]) not in FORGOTTEN]
    sessions.sort(key=lambda row: row["created_at"], reverse=True)
    pairs = []
    for row in sessions:
        messages = paged(f"/sessions/{row['id']}/messages/list", {}, limit=3)
        messages.sort(key=lambda item: item.get("created_at") or "")
        for before, after in zip(messages, messages[1:]):
            if before.get("peer_id") == PEERS[1] and after.get("peer_id") == PEERS[0]:
                pairs.append({"session": base(row["id"]),
                              "day": (after.get("created_at") or "")[:10],
                              "jarvis": before.get("content") or "",
                              "user": after.get("content") or "",
                              "intent": (after.get("metadata") or {})
                              .get("jarvis_intent")})
        if len(pairs) >= PAIRS:
            break
    return sessions, pairs[:PAIRS]


def read_mood(ns, jarvis, user):
    text = (f"Recent conversation:\nJARVIS: {jarvis[:400]}\n\n"
            f"Latest user message:\n{user}")
    body = {"model": MODEL, "think": False, "stream": False,
            "format": ns["MOOD_SCHEMA"],
            "options": {"num_ctx": 12228, "temperature": 0, "num_predict": 48,
                        "seed": 17},
            "messages": [{"role": "system", "content": ns["MOOD_PROMPT"]},
                         {"role": "user", "content": text}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=60) as r:
        return json.loads(json.loads(r.read())["message"]["content"])


def perspectives():
    counts = {}
    for observer in PEERS:
        for observed in PEERS:
            rows = paged("/conclusions/list",
                         {"filters": {"observer_id": observer,
                                      "observed_id": observed}}, limit=10)
            confirmed = sum(1 for row in rows if str(row.get("content", ""))
                            .startswith("[owner-confirmed:"))
            counts[f"{observer}->{observed}"] = {"conclusions": len(rows),
                                                 "owner_confirmed": confirmed}
    return counts


def main():
    ns = load_pilot()
    sessions, pairs = collect_pairs()
    print("Sessions", json.dumps({"chat_sessions": len(sessions),
                                  "forgotten_skipped": len(FORGOTTEN),
                                  "pairs": len(pairs)}))
    moods, clear, days, chats = Counter(), Counter(), set(), set()
    started = time.monotonic()
    for pair in pairs:
        reading = read_mood(ns, pair["jarvis"], pair["user"])
        mood, confidence = reading.get("mood"), reading.get("confidence")
        moods[mood] += 1
        if confidence in ("medium", "high"):
            clear[mood] += 1
            days.add(pair["day"])
            chats.add(pair["session"])
        user = pair["user"].replace("\n", " ")[:70]
        print(f"P|{pair['day']}|{mood}/{confidence}|{pair['intent']}| {user}")
    print("Summary", json.dumps({
        "pairs": len(pairs), "all_readings": dict(moods),
        "clear_readings": dict(clear), "clear_days": len(days),
        "clear_chats": len(chats),
        "mood_seconds": round(time.monotonic() - started, 1)}))
    print("Perspectives", json.dumps(perspectives()))


main()
