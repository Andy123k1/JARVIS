"""Check where details in the latest Pilot calendar replies came from, without generating anything.

Reports, per saved reply, the tool calls recorded with it and whether a date or time appears in the
reply or in recorded tool output. Also counts other Open WebUI tables that mention the test meeting.
Prints names, flags and counts only; never prints tool results or other stored text.
"""

import json
import os
import re
import sqlite3


DB = os.environ.get("JARVIS_WEBUI_DB", "/app/backend/data/webui.db")
PILOT = "jarvis-personaforge-pilot"
FILTER = "jarvis_personaforge_pilot"
QUESTION = "My calendar just booked a meeting to discuss why I have too many meetings."
DATE = re.compile(r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b"
                  r"|\b\d{1,2}:\d{2}\s*(am|pm)?\b|\b\d{1,2}(st|nd|rd|th)\b", re.I)
MEETING = re.compile(r"too many meetings|october 10", re.I)


def parsed(value):
    if isinstance(value, (str, bytes)):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return value


def walk(value):
    value = parsed(value)
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item)


def tool_activity(row):
    names, outputs = [], []
    for item in (node for value in row.values() for node in walk(value)):
        kind = str(item.get("type") or "")
        if kind in {"function_call", "tool_call", "tool_calls"} or "tool_calls" in item:
            for call in item.get("tool_calls") or [item]:
                function = call.get("function") if isinstance(call.get("function"), dict) else call
                name = function.get("name")
                if isinstance(name, str):
                    names.append(name)
        if kind in {"function_call_output", "tool_result", "tool"} or item.get("role") == "tool":
            outputs.append(json.dumps(item, ensure_ascii=False))
    return names, outputs


def main():
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        source = (db.execute('SELECT content FROM "function" WHERE id = ?', (FILTER,)).fetchone() or [""])[0] or ""
        preset = db.execute("SELECT params, meta FROM model WHERE id = ?", (PILOT,)).fetchone()
        meta = parsed(preset["meta"]) if preset else {}
        params = parsed(preset["params"]) if preset else {}
        print("Pilot", json.dumps({
            "pilot_015": "# JARVIS Pilot 0.1.5" in source,
            "function_calling": params.get("function_calling") if isinstance(params, dict) else None,
            "tool_ids": (meta or {}).get("toolIds") or [], "builtin_tools": (meta or {}).get("builtinTools"),
            "capabilities": (meta or {}).get("capabilities"),
        }))

        turn = db.execute("""SELECT u.id, u.chat_id, u.data FROM chat_message u
            WHERE u.role = 'user' AND json_extract(u.content, '$') = ?
              AND EXISTS (SELECT 1 FROM chat_message a WHERE a.chat_id = u.chat_id
                          AND a.parent_id = substr(u.id, length(u.chat_id) + 2) AND a.model_id = ?)
            ORDER BY u.created_at DESC LIMIT 1""", (QUESTION, PILOT)).fetchone()
        if turn is None:
            print("No saved Pilot calendar turn.")
            return
        parent = turn["id"].removeprefix(turn["chat_id"] + "-")
        rows = [dict(row) for row in db.execute(
            "SELECT * FROM chat_message WHERE chat_id = ? AND parent_id = ? AND role = 'assistant' ORDER BY created_at, id",
            (turn["chat_id"], parent))]
        for position, row in enumerate(rows, 1):
            text = parsed(row.get("content"))
            text = text if isinstance(text, str) else ""
            names, outputs = tool_activity(row)
            print("Reply", json.dumps({
                "position": position, "model": row.get("model_id"), "tool_calls": names,
                "tool_outputs": len(outputs), "date_or_time_in_reply": bool(DATE.search(text)),
                "date_or_time_in_tool_output": any(DATE.search(output) for output in outputs),
                "meeting_in_tool_output": any(MEETING.search(output) for output in outputs),
            }))

        counts = {}
        tables = [name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        for table in tables:
            if table in {"chat", "chat_message"} or table.startswith("sqlite_"):
                continue
            columns = [column[1] for column in db.execute(f'PRAGMA table_info("{table}")')]
            matches = 0
            try:
                for row in db.execute(f'SELECT * FROM "{table}"'):
                    if any(isinstance(value, str) and MEETING.search(value) for value in row):
                        matches += 1
            except sqlite3.OperationalError:
                continue
            if matches:
                counts[table] = matches
        calendar_tables = [table for table in tables if "calendar" in table.lower() or "event" in table.lower()]
        print("Other tables mentioning the meeting", json.dumps({"matches": counts, "calendar_like_tables": calendar_tables}))


if __name__ == "__main__":
    main()
