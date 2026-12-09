"""Draft review examples from the owner's Open WebUI ratings of the JARVIS Pilot.

Read-only: opens Open WebUI's database in read-only mode and writes nothing there.
Run inside the Open WebUI container with the script on stdin.

JARVIS_MODE=inspect (the default) prints only counts and field names, no chat text.
JARVIS_MODE=export prints a JSON list of review drafts to stdout; redirect it to a
private file outside the repository. Each draft is a candidate for
training/review_examples.py and stays pending until the owner approves it:

- a thumbs-down reply with a thumbs-up sibling for the same user message (a
  regenerated alternative) becomes a preferred/rejected pair;
- a thumbs-up reply becomes a chosen example;
- a thumbs-down reply without a rated alternative becomes a draft whose "chosen"
  is empty: write the reply you wanted, or drop the draft, before intake.

Only the visible user and assistant messages along the rated branch are kept,
at most JARVIS_TURNS (default 12) before the rated reply. Ratings, reasons,
comments and tags go into the context. JARVIS_MODEL (default
jarvis-personaforge-pilot) selects the rated model and JARVIS_SINCE_DAYS limits
the age of ratings.
"""
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
MODEL = os.environ.get("JARVIS_MODEL", "jarvis-personaforge-pilot")
MODE = os.environ.get("JARVIS_MODE", "inspect")
TURNS = int(os.environ.get("JARVIS_TURNS", "12"))
SINCE_DAYS = os.environ.get("JARVIS_SINCE_DAYS")


def loads(value):
    if isinstance(value, (dict, list)) or value is None:
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def columns(db, table):
    return [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')]


def seconds(value):
    """Open WebUI stores epoch seconds (or nanoseconds on some rows)."""
    if not isinstance(value, (int, float)):
        return None
    return value / 1e9 if value > 1e12 else value


def rated_messages(db):
    """Yield (chat_id, user_id, messages, message_id, annotation, updated) for rated Pilot replies."""
    cutoff = None
    if SINCE_DAYS:
        cutoff = datetime.now(timezone.utc).timestamp() - float(SINCE_DAYS) * 86400
    for chat_id, user_id, raw, updated in db.execute('SELECT id, user_id, chat, updated_at FROM chat'):
        chat = loads(raw) or {}
        messages = ((chat.get("history") or {}).get("messages")) or {}
        if not isinstance(messages, dict):
            continue
        for message_id, message in messages.items():
            if not isinstance(message, dict) or message.get("role") != "assistant":
                continue
            annotation = message.get("annotation") or {}
            rating = annotation.get("rating") if isinstance(annotation, dict) else None
            if rating not in (1, -1) or message.get("model") != MODEL:
                continue
            when = seconds(message.get("timestamp")) or seconds(updated)
            if cutoff and when and when < cutoff:
                continue
            yield chat_id, user_id, messages, message_id, annotation, when


def branch(messages, parent_id):
    """Visible user/assistant turns from the root down to parent_id (the user message being answered)."""
    turns, seen = [], set()
    while parent_id and parent_id in messages and parent_id not in seen:
        seen.add(parent_id)
        message = messages[parent_id]
        content = message.get("content")
        if message.get("role") in ("user", "assistant") and isinstance(content, str) and content.strip():
            turns.append({"role": message["role"], "content": content.strip()})
        parent_id = message.get("parentId")
    turns.reverse()
    return turns[-TURNS:]


def context_of(annotation, when):
    found = {"model": MODEL, "rating": annotation.get("rating")}
    for key in ("reason", "comment", "tags", "details"):
        if annotation.get(key):
            found[key] = annotation[key]
    if when:
        found["rated_at"] = datetime.fromtimestamp(when, timezone.utc).strftime("%Y-%m-%d")
    return found


def drafts(db):
    rated = list(rated_messages(db))
    paired = set()
    by_parent = {}
    for item in rated:
        chat_id, _, messages, message_id, annotation, _ = item
        by_parent.setdefault((chat_id, messages[message_id].get("parentId")), []).append(item)
    results = []
    for (chat_id, parent_id), group in by_parent.items():
        ups = [item for item in group if item[4]["rating"] == 1]
        downs = [item for item in group if item[4]["rating"] == -1]
        for down in downs:
            if not ups:
                continue
            up = ups[0]
            messages = down[2]
            paired.update({down[3], up[3]})
            results.append({
                "family": "rating-pair",
                "source": {"kind": "rating", "reference": f"chat {chat_id[:8]} replies {up[3][:8]}/{down[3][:8]}"},
                "context": {"chosen": context_of(up[4], up[5]), "rejected": context_of(down[4], down[5])},
                "messages": branch(messages, parent_id),
                "chosen": messages[up[3]]["content"].strip(),
                "rejected": messages[down[3]]["content"].strip(),
            })
        for chat_id_, _, messages, message_id, annotation, when in group:
            if message_id in paired:
                continue
            reply = messages[message_id]["content"].strip()
            record = {
                "source": {"kind": "rating", "reference": f"chat {chat_id_[:8]} reply {message_id[:8]}"},
                "context": context_of(annotation, when),
                "messages": branch(messages, parent_id),
            }
            if annotation["rating"] == 1:
                record.update(family="rating-up", chosen=reply)
            else:
                record.update(family="rating-down", chosen="", rejected=reply)
            results.append(record)
    return [record for record in results if record["messages"] and record["messages"][-1]["role"] == "user"]


def inspect(db):
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    print("tables with feedback or chat:", sorted(name for name in tables if "feedback" in name or name == "chat"))
    if "feedback" in tables:
        print("feedback columns:", columns(db, "feedback"))
        counts = {}
        for raw_data, in db.execute("SELECT data FROM feedback"):
            data = loads(raw_data) or {}
            key = (data.get("model_id"), data.get("rating"))
            counts[key] = counts.get(key, 0) + 1
        print("feedback rows by (model, rating):", {f"{model}/{rating}": n for (model, rating), n in counts.items()})
        keys = set()
        for raw_data, in db.execute("SELECT data FROM feedback LIMIT 50"):
            keys |= set((loads(raw_data) or {}).keys())
        print("feedback data keys:", sorted(keys))
    print("chat columns:", columns(db, "chat"))
    rated = list(rated_messages(db))
    print(f"rated {MODEL} replies in chat history:",
          {"up": sum(item[4]["rating"] == 1 for item in rated), "down": sum(item[4]["rating"] == -1 for item in rated),
           "chats": len({item[0] for item in rated})})
    keys = set()
    for item in rated:
        keys |= set(item[4].keys())
    print("annotation keys:", sorted(keys))
    found = drafts(db)
    print("drafts:", {family: sum(record["family"] == family for record in found)
                      for family in ("rating-pair", "rating-up", "rating-down")})


def main():
    with sqlite3.connect(DB, uri=True) as db:
        if MODE == "export":
            json.dump(drafts(db), sys.stdout, ensure_ascii=False, indent=2)
            sys.stdout.write("\n")
        else:
            inspect(db)


main()
