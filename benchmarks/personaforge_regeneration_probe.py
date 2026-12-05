"""Rebuild the saved calendar regeneration prompt and sample Qwen directly.

Reads Open WebUI's database read-only and takes the Pilot's delivery and regeneration
definitions from the installed filter source. Writes nothing to Open WebUI or Honcho.
Prints flags, counts, timings and the generated test replies; never prints system prompts.
"""

import ast
import json
import os
import re
import sqlite3
from time import monotonic
from urllib.request import ProxyHandler, Request, build_opener


DB = os.environ.get("JARVIS_WEBUI_DB", "/app/backend/data/webui.db")
SAMPLES = int(os.environ.get("JARVIS_PROBE_SAMPLES", "5"))
ARMS = os.environ.get("JARVIS_PROBE_ARMS", "DFGH")
META = re.compile(r"\b(different (take|angle|approach)|another (take|perspective|reply|angle)|alternative|a perspective|"
                  r"here[’']?s (a|an|another|your|my)\b)", re.I)
OFFER = re.compile(r"\?|\b(shall i|should i|would you like|let me know|i can|i could|want me to)\b", re.I)
REVISED_CASUAL = (
    "For a playful remark, give one dry observation about a specific detail of the remark. "
    "For an ordinary social remark, respond naturally. Use one or two short sentences. "
    "End on the observation itself: no offers of help, questions or suggestions unless the user asked for them."
)
PILOT = "jarvis-personaforge-pilot"
FILTER = "jarvis_personaforge_pilot"
QUESTION = "My calendar just booked a meeting to discuss why I have too many meetings."
EXAMPLE = re.compile(r"the stapler has survived three reorgani[sz]ations", re.I)
NAMES = {"PILOT_SYSTEM", "INTENT_PROMPT", "INTENTS", "INTENT_SCHEMA", "COMPACT_DELIVERY",
         "REGENERATION_APPROACHES", "ROLE", "regeneration_guidance", "compact_personality"}


def object_from(raw):
    try:
        value = json.loads(raw) if isinstance(raw, (str, bytes)) else raw
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def installed_definitions(source):
    """Execute only the installed top-level definitions the reply prompt needs (last one wins)."""
    chosen = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in NAMES:
            chosen[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in NAMES:
                    chosen[target.id] = node
    missing = NAMES - chosen.keys()
    if missing:
        raise SystemExit(f"Installed Pilot source lacks: {sorted(missing)}")
    namespace = {"json": json}
    exec(compile(ast.Module(body=list(chosen.values()), type_ignores=[]), FILTER, "exec"), namespace)
    return namespace


def add_system(content, messages, append=False):
    # Same placement as open_webui.utils.misc.add_or_update_system_message.
    if messages and messages[0].get("role") == "system":
        old = messages[0]["content"]
        messages[0]["content"] = f"{old}\n{content}" if append else f"{content}\n{old}"
    else:
        messages.insert(0, {"role": "system", "content": content})
    return messages


def proposed_guidance(openings, approach):
    """Candidate 0.1.5 regeneration guidance: no earlier wording beyond its first words, no narration."""
    lines = ["The user asked for a new reply to the same message. Earlier replies exist, so write a fresh one "
             "with a different idea, structure and wording."]
    if openings:
        lines.append("Earlier replies began with " + ", ".join(json.dumps(item, ensure_ascii=False) for item in openings)
                     + ". Begin with different words.")
    lines.append(approach)
    lines.append("Respond to the user directly. Never mention earlier replies, alternatives, takes or perspectives, "
                 "and do not announce what you are giving them.")
    lines.append("For factual recall, exact quotes, urgent guidance and verified tool results, keep the same facts, "
                 "requested wording and immediate actions.")
    return "\n".join(lines)


def ollama_url(db):
    if os.environ.get("JARVIS_OLLAMA_URL"):
        return os.environ["JARVIS_OLLAMA_URL"].rstrip("/")

    def search(value):
        if isinstance(value, dict):
            ollama = value.get("ollama")
            if isinstance(ollama, dict) and isinstance(ollama.get("base_urls"), list) and ollama["base_urls"]:
                return ollama["base_urls"][0]
            for item in value.values():
                found = search(item)
                if found:
                    return found
        return None

    def first_url(value):
        try:
            value = json.loads(value) if isinstance(value, str) else value
        except ValueError:
            pass
        if isinstance(value, str) and value.startswith("http"):
            return value.split(";")[0]
        if isinstance(value, list) and value and isinstance(value[0], str):
            return value[0]
        if isinstance(value, dict):
            return search(value) or first_url(value.get("value"))
        return None

    try:
        columns = [row[1] for row in db.execute("PRAGMA table_info(config)")]
        rows = [dict(zip(columns, row)) for row in db.execute("SELECT * FROM config")]
    except sqlite3.OperationalError:
        rows = []
    for row in rows:  # Key/value layout: one row per setting such as ollama.base_urls.
        if any(value in ("ollama.base_urls", "OLLAMA_BASE_URLS") for value in row.values()):
            for value in row.values():
                if value not in ("ollama.base_urls", "OLLAMA_BASE_URLS") and (found := first_url(value)):
                    return found.rstrip("/")
    for row in rows:  # Single JSON document layout.
        for value in row.values():
            if isinstance(value, str) and (found := search(object_from(value))):
                return found.rstrip("/")
    for key in ("OLLAMA_BASE_URLS", "OLLAMA_BASE_URL"):
        if os.environ.get(key):
            return os.environ[key].split(";")[0].rstrip("/")
    raise SystemExit("Set JARVIS_OLLAMA_URL to the Ollama address Open WebUI uses.")


def chat(url, payload):
    opener = build_opener(ProxyHandler({}))
    request = Request(f"{url}/api/chat", json.dumps(payload).encode(), {"Content-Type": "application/json"})
    started = monotonic()
    with opener.open(request, timeout=120) as response:
        body = json.loads(response.read())
    return body["message"]["content"].strip(), monotonic() - started


def main():
    with sqlite3.connect(f"file:{DB}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        source = db.execute('SELECT content FROM "function" WHERE id = ?', (FILTER,)).fetchone()[0]
        preset = db.execute("SELECT base_model_id, params FROM model WHERE id = ?", (PILOT,)).fetchone()
        turn = db.execute("""SELECT u.id, u.chat_id, u.data, c.user_id FROM chat_message u JOIN chat c ON c.id = u.chat_id
            WHERE u.role = 'user' AND json_extract(u.content, '$') = ?
              AND EXISTS (SELECT 1 FROM chat_message a WHERE a.chat_id = u.chat_id
                          AND a.parent_id = substr(u.id, length(u.chat_id) + 2) AND a.model_id = ?)
            ORDER BY u.created_at DESC LIMIT 1""", (QUESTION, PILOT)).fetchone()
        if turn is None:
            raise SystemExit("No saved Pilot calendar turn.")
        parent = turn["id"].removeprefix(turn["chat_id"] + "-")
        rows = {row["id"].removeprefix(turn["chat_id"] + "-"): row for row in db.execute(
            """SELECT id, content, done, model_id FROM chat_message
               WHERE chat_id = ? AND parent_id = ? AND role = 'assistant' ORDER BY created_at, id""",
            (turn["chat_id"], parent))}
        order = list(dict.fromkeys((object_from(turn["data"]).get("childrenIds") or []) + list(rows)))
        saved = []
        for key in order:
            row = rows.get(key)
            if row is not None and row["done"] and row["model_id"] == PILOT:
                text = json.loads(row["content"] or "null")
                if isinstance(text, str):
                    saved.append(text.strip())
        settings = object_from(db.execute('SELECT settings FROM "user" WHERE id = ?', (turn["user_id"],)).fetchone()[0])
        account_system = object_from(settings.get("ui")).get("system") or ""
        url = ollama_url(db)

    live = installed_definitions(source)
    params = object_from(preset["params"])
    model = preset["base_model_id"]
    if len(saved) < 2:
        raise SystemExit("The probe needs at least two saved replies.")

    intent_text, intent_seconds = chat(url, {
        "model": model, "think": False, "stream": False, "format": live["INTENT_SCHEMA"],
        "messages": [{"role": "system", "content": live["INTENT_PROMPT"]}, {"role": "user", "content": QUESTION}],
        "options": {"num_ctx": params.get("num_ctx", 12228), "temperature": 0, "num_predict": 32, "seed": 17},
    })
    intent = object_from(intent_text).get("intent")
    print("Intent", json.dumps({"label": intent, "seconds": round(intent_seconds, 2), "ollama": url, "model": model}))
    if intent != "casual":
        print("Note: the live classifier did not choose casual, so the live reply used the full style prompt. "
              "This probe models the compact casual path only.")

    # The third saved reply saw replies two and one, newest first, as the adapter orders them.
    branch = 2
    previous = tuple(dict.fromkeys(reply[:420] for reply in reversed(saved[:branch])))
    openings = tuple(" ".join(reply.split()[:5]) + " …" for reply in previous)
    compact = f"{live['compact_personality'](live['ROLE'])}\n\n{live['COMPACT_DELIVERY']['casual']}"

    def system_for(with_account, excerpts):
        messages = [{"role": "system", "content": account_system}] if with_account and account_system else []
        add_system(compact, messages, append=True)
        add_system(live["regeneration_guidance"](excerpts, branch=branch), messages, append=True)
        add_system(params.get("system") or "", messages)
        return messages[0]["content"]

    approach = live["REGENERATION_APPROACHES"][(branch - 1) % len(live["REGENERATION_APPROACHES"])]
    short_openings = tuple(" ".join(reply.split()[:3]) for reply in previous)

    revised = f"{live['compact_personality'](live['ROLE'])}\n\n{REVISED_CASUAL}"

    def system_with(with_account, guidance, cue=None):
        messages = [{"role": "system", "content": account_system}] if with_account and account_system else []
        add_system(cue or compact, messages, append=True)
        if guidance:
            add_system(guidance, messages, append=True)
        add_system(params.get("system") or "", messages)
        return messages[0]["content"]

    candidates = {
        "A live prompt": lambda: system_for(True, previous),
        "B Pilot-owned system prompt": lambda: system_for(False, previous),
        "C Pilot-owned, openings only": lambda: system_for(False, openings),
        "D proposed guidance, 3-word openings": lambda: system_with(False, proposed_guidance(short_openings, approach)),
        "E proposed guidance, no earlier wording": lambda: system_with(False, proposed_guidance((), approach)),
        "F first reply, no regeneration": lambda: system_with(False, ""),
        "G first reply, revised casual cue": lambda: system_with(False, "", revised),
        "H proposed guidance, revised casual cue": lambda: system_with(False, proposed_guidance(short_openings, approach), revised),
    }
    arms = {label: build() for label, build in candidates.items() if label[0] in ARMS}
    options = {key: params[key] for key in ("temperature", "num_ctx", "top_p", "top_k", "min_p", "repeat_penalty", "seed")
               if params.get(key) is not None}
    summary = []
    for label, system in arms.items():
        print("Prompt", json.dumps({
            "arm": label[0], "system_chars": len(system), "has_account_prompt": bool(account_system) and account_system in system,
            "has_stapler_example": bool(EXAMPLE.search(system)), "previous_replies": system.count("<previous_reply>"),
            "options": options,
        }))
        replies, times = [], []
        for number in range(1, SAMPLES + 1):
            reply, seconds = chat(url, {"model": model, "think": False, "stream": False, "options": options,
                                        "messages": [{"role": "system", "content": system},
                                                     {"role": "user", "content": QUESTION}]})
            replies.append(reply)
            times.append(seconds)
            same = [index + 1 for index, text in enumerate(saved) if text == reply]
            print(f"{label[0]}{number} | {seconds:.2f}s | {reply}" + (f" | same as saved reply {same}" if same else ""))
        summary.append({"arm": label[0], "samples": len(replies), "distinct": len(set(replies)),
                        "copies_of_saved": sum(reply in saved for reply in replies),
                        "stapler": sum(bool(EXAMPLE.search(reply)) for reply in replies),
                        "meta_phrasing": sum(bool(META.search(reply)) for reply in replies),
                        "offers_or_questions": sum(bool(OFFER.search(reply)) for reply in replies),
                        "mean_words": round(sum(len(reply.split()) for reply in replies) / len(replies), 1),
                        "distinct_first_3_words": len({" ".join(reply.lower().split()[:3]) for reply in replies}),
                        "max_seconds": round(max(times), 2)})
    print("Summary", json.dumps(summary))


if __name__ == "__main__":
    main()
