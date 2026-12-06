"""Trace why a recall question did or did not reach Honcho evidence.

Read-only. Runs the two Honcho reads the Pilot's recall uses for one question
(message search and the user peer's conclusion query), first with the
filter's 1.5 s timeout and then with a long timeout, and reports timings,
matching sources, sessions and whether each is excluded as forgotten. Also
reports the deriver queue and the fields and metadata Honcho returns
with each message. Set JARVIS_QUERY to test another question. Prints
up to 120 characters of each match; use it with fictional test data.
"""
import json, os, re, time
from http.client import HTTPConnection
from pathlib import Path

QUERY = os.environ.get("JARVIS_QUERY",
                       "What exactly did I say about my soldering iron?")
DATA = Path("/app/backend/data")
WORKSPACE = "/v3/workspaces/jarvis-experimental"
WORD = re.compile(r"[^\W\d_]{5,}")
COMMON = {"about", "could", "dozen", "their", "there", "these", "think",
          "those", "would", "which", "please", "jarvis", "remember",
          "mentioned", "talked", "before", "current", "should", "suggest",
          "hello", "thanks"}
TOKEN = json.loads((DATA / ".jarvis-honcho.json").read_text())["token"]
try:
    FORGOTTEN = set((DATA / ".jarvis-honcho-forgotten").read_text().splitlines())
except FileNotFoundError:
    FORGOTTEN = set()


def call(method, path, payload, timeout):
    started = time.monotonic()
    conn = HTTPConnection("jarvis-honcho-api", 8000, timeout=timeout)
    try:
        conn.request(method, WORKSPACE + path,
                     json.dumps(payload).encode() if payload is not None else None,
                     {"Authorization": "Bearer " + TOKEN,
                      "Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
        result = json.loads(body) if response.status in (200, 201) else None
        outcome = "ok" if result is not None else f"HTTP {response.status}"
    except Exception as error:  # Report any failure the filter would swallow.
        result, outcome = None, type(error).__name__
    finally:
        conn.close()
    return result, outcome, round((time.monotonic() - started) * 1000)


def terms(text):
    return set(WORD.findall(text.casefold())) - COMMON


def show_search(rows, wanted):
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        text = row.get("content") or ""
        match = sorted(wanted & terms(text))
        print("  search|", json.dumps({
            "peer": row.get("peer_id"), "session": row.get("session_id"),
            "forgotten": row.get("session_id") in FORGOTTEN,
            "shared_terms": match, "time": row.get("created_at"),
            "fields": sorted(row), "metadata": row.get("metadata"),
            "text": text[:120]}, ensure_ascii=False))


def show_conclusions(rows):
    for row in rows or []:
        if isinstance(row, dict):
            print("  conclusion|", json.dumps({
                "observer": row.get("observer_id"), "session": row.get("session_id"),
                "forgotten": row.get("session_id") in FORGOTTEN,
                "text": (row.get("content") or "")[:120]}, ensure_ascii=False))


def main():
    wanted = terms(QUERY)
    print("Query", json.dumps({"query": QUERY, "terms": sorted(wanted)}))
    queue, outcome, ms = call("GET", "/queue/status", None, 5)
    print("Queue", json.dumps({"outcome": outcome, "ms": ms, "status": queue}))
    user = "jarvis-user"
    for timeout in (1.5, 10):
        rows, outcome, ms = call("POST", "/search",
                                 {"query": QUERY, "limit": 8}, timeout)
        print(f"Search timeout={timeout}s", json.dumps(
            {"outcome": outcome, "ms": ms, "rows": len(rows or [])}))
        show_search(rows, wanted)
        rows, outcome, ms = call("POST", "/conclusions/query", {
            "query": QUERY, "top_k": 3, "distance": 0.45,
            "filters": {"observer_id": user, "observed_id": user}}, timeout)
        print(f"Conclusions timeout={timeout}s", json.dumps(
            {"outcome": outcome, "ms": ms, "rows": len(rows or [])}))
        show_conclusions(rows)


main()
