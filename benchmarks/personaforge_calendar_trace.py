"""Audit the saved calendar regeneration test without generating another reply.

Prints metadata only: versions, flags, counts, positions and numeric sampling values.
"""

import json
import os
import re
import sqlite3


DB = os.environ.get("JARVIS_WEBUI_DB", "/app/backend/data/webui.db")
PILOT = "jarvis-personaforge-pilot"
STANDARD = "jarvis"
FILTER = "jarvis_personaforge_pilot"
QUESTION = "My calendar just booked a meeting to discuss why I have too many meetings."
EXAMPLE = re.compile(r"the stapler has survived three reorgani[sz]ations", re.I)
MARKER = "# JARVIS Pilot approach regeneration 1"
PILOT_SYSTEM_START = "You are JARVIS. Refer to yourself in the first person when the user asks about JARVIS."
SAMPLING = ("seed", "temperature", "top_p", "top_k", "min_p", "repeat_penalty", "repeat_last_n",
            "presence_penalty", "frequency_penalty", "mirostat", "num_ctx", "think")


def object_from(raw):
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def contains_example(value):
    if value is None:
        return False
    return bool(EXAMPLE.search(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)))


def sampling(params):
    params = object_from(params)
    return {key: (params[key] if isinstance(params[key], (int, float, bool)) else "set")
            for key in SAMPLING if params.get(key) is not None}


def one(db, sql, *args):
    try:
        row = db.execute(sql, args).fetchone()
    except sqlite3.OperationalError:
        return {}
    return dict(row) if row else {}


def main():
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        preset = one(db, "SELECT base_model_id, params, meta FROM model WHERE id = ?", PILOT)
        standard = one(db, "SELECT params FROM model WHERE id = ?", STANDARD)
        base = one(db, "SELECT params FROM model WHERE id = ?", preset.get("base_model_id"))
        plugin = one(db, 'SELECT content, is_active, is_global FROM "function" WHERE id = ?', FILTER)
        source = plugin.get("content") or ""
        version = re.search(r"^version:[ \t]*(\S+)", source, re.M)
        patched = MARKER in source or (version is not None and version[1] in {"0.1.4", "0.1.5"})
        meta = object_from(preset.get("meta"))
        attached = meta.get("filterIds") or []
        pilot_system = object_from(preset.get("params")).get("system") or ""
        print("Pilot", json.dumps({
            "version": version[1] if version else None, "approach_regeneration": patched,
            "pilot_015": "# JARVIS Pilot 0.1.5" in source or (version is not None and version[1] == "0.1.5"),
            "filter_active": bool(plugin.get("is_active")) and FILTER in attached,
            "filter_global": bool(plugin.get("is_global")),
            "compact_delivery_in_source": "COMPACT_DELIVERY" in source,
            "preset_prompt_is_pilot": pilot_system.startswith(PILOT_SYSTEM_START),
        }))

        turn = one(db, """SELECT u.id, u.chat_id, u.data, u.created_at, c.chat, c.user_id, c.folder_id
            FROM chat_message u JOIN chat c ON c.id = u.chat_id
            WHERE u.role = 'user' AND json_extract(u.content, '$') = ?
              AND EXISTS (SELECT 1 FROM chat_message a WHERE a.chat_id = u.chat_id
                          AND a.parent_id = substr(u.id, length(u.chat_id) + 2) AND a.model_id = ?)
            ORDER BY u.created_at DESC, c.updated_at DESC LIMIT 1""", QUESTION, PILOT)
        if not turn:
            print("No saved Pilot turn matched the exact calendar test prompt.")
            return
        parent = turn["id"].removeprefix(turn["chat_id"] + "-")
        rows = db.execute("""SELECT id, content, done, model_id, error, data
            FROM chat_message WHERE chat_id = ? AND parent_id = ? AND role = 'assistant'
            ORDER BY created_at, id""", (turn["chat_id"], parent)).fetchall()
        ordered = {row["id"].removeprefix(turn["chat_id"] + "-"): row for row in rows}
        positions = dict.fromkeys(object_from(turn["data"]).get("childrenIds") or [])
        positions.update(dict.fromkeys(ordered))
        replies = []
        for branch, key in enumerate(positions):
            row = ordered.get(key)
            if row is None or not row["done"] or row["model_id"] != PILOT or json.loads(row["error"] or "null"):
                continue
            text = json.loads(row["content"] or "null")
            if isinstance(text, str):
                replies.append((branch, object_from(row["data"]).get("modelIdx") or 0, text.strip()))
        first_seen, duplicates = {}, []
        for branch, _, text in replies:
            if text in first_seen:
                duplicates.append([branch + 1, first_seen[text]])
            else:
                first_seen[text] = branch + 1
        earlier = db.execute("""SELECT content FROM chat_message
            WHERE chat_id = ? AND created_at < ?""", (turn["chat_id"], turn["created_at"])).fetchall()
        print("Calendar", json.dumps({
            "saved_replies": len(replies), "distinct_replies": len(first_seen),
            "stapler_reply_positions": [branch + 1 for branch, _, text in replies if contains_example(text)],
            "duplicate_positions": duplicates,
            "model_columns": [column for _, column, _ in replies],
            "earlier_messages_in_chat": len(earlier),
        }))

        chat = object_from(turn["chat"])
        account = object_from(one(db, 'SELECT settings FROM "user" WHERE id = ?', turn["user_id"]).get("settings"))
        ui = object_from(account.get("ui"))
        account_system = ui.get("system") if isinstance(ui.get("system"), str) else ""
        standard_system = object_from(standard.get("params")).get("system") or ""
        print("Sampling", json.dumps({
            "pilot_preset": sampling(preset.get("params")),
            "account": sampling(ui.get("params")),
            "saved_chat": sampling(chat.get("params")),
            "account_system_prompt_set": bool(account_system.strip()),
            "account_prompt_equals_standard_preset": bool(account_system) and account_system.strip() == standard_system.strip(),
        }))

        folder = one(db, "SELECT data FROM folder WHERE id = ?", turn["folder_id"])
        try:
            memories = [row[0] for row in db.execute("SELECT content FROM memory WHERE user_id = ?", (turn["user_id"],))]
        except sqlite3.OperationalError:
            memories = []
        sources = {
            "Pilot preset": pilot_system,
            "base model preset": object_from(base.get("params")).get("system"),
            "standard JARVIS preset": standard_system,
            "saved chat prompt": [chat.get("params"), chat.get("system"), chat.get("system_prompt")],
            "account system prompt": account_system,
            "other account settings": {key: value for key, value in ui.items() if key != "system"},
            "folder prompt": object_from(folder.get("data")).get("system_prompt"),
            "earlier messages in this chat": [row[0] for row in earlier],
            "Open WebUI memories": memories,
        }
        for key in attached:
            entry = one(db, 'SELECT content FROM "function" WHERE id = ? AND is_active = 1', key)
            if contains_example(entry.get("content")):
                sources["Pilot filter" if key == FILTER else "another attached active filter"] = entry["content"]
        for row in db.execute('SELECT id, content FROM "function" WHERE is_active = 1 AND is_global = 1'):
            if contains_example(row["content"]):
                sources["global active function"] = row["content"]
        print("Saved sources containing the stapler example", json.dumps([
            label for label, value in sources.items() if contains_example(value)
        ]))


if __name__ == "__main__":
    main()
