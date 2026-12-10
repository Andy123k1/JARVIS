"""Replay the live M3 break test through the installed Pilot's own delivery code, and compare fixes.

The state probes (personaforge_behavior_probe.py) built each reply by hand and found the break suggestion
in 6 of 8 recurring-frustration replies, but two live chats on Pilot 0.5.0/0.5.1 never suggested a break.
Those probes left out what the live ordinary path adds after the latest message: the guarded-mood note
("help with what they asked about ... keep it lean"), the owner's standing rules note and the capability
note. This probe replays whole conversations through the installed `apply_pilot_delivery` itself, so the
system prompt and every note are exactly as live. Only the two reading calls are fixed (to the readings the
live why-report showed: frustrated, medium intensity, wants advice) so every arm sees the same perception.
The owner's standing rules are read from Honcho (list only). Each sample is one whole conversation: the
greeting and its live reply, then turns 2-4 with JARVIS's earlier replies generated in the same sample.

Read-only. JARVIS's state lives in a temporary file, never the live one; nothing is written to Honcho or
Open WebUI. The Pilot's tools are sent as the live chat sends them.

Arms (all start from the installed Pilot; the change applies only on turns that carry the break line):
  installed    as installed
  quiet_mood   the guarded-mood note after the message is left out, so the break line is the only mood
               guidance there (the mood cue in the system prompt stays)
  concern_cue  quiet_mood, and the system prompt's frustrated cue ("help with what they asked about") is
               replaced by "The user is frustrated. Stay calm and leave out humour."

Scenarios:
  resolved  the NAS dropped off overnight but is back; then two frustrated messages (the break should come)
  down      the same, but the NAS is still down (no break; help with it)

Each reply is checked by transparent rules: suggests a break or leaving it for later, promises or offers a
check no tool can make, offers further help at the end, "sir". Read the printed replies too.

Settings: JARVIS_SAMPLES (default 6; seeds 201, 202, ...), JARVIS_ARMS, JARVIS_SCENARIOS, JARVIS_MODEL,
JARVIS_OLLAMA_URL.
"""
import asyncio, importlib.abc, importlib.machinery, json, logging, os, re, sqlite3, sys, tempfile, types
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
HONCHO = Path(os.environ.get("JARVIS_HONCHO_CONFIG", "/app/backend/data/.jarvis-honcho.json"))
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "6"))
ARMS = [arm for arm in os.environ.get("JARVIS_ARMS", "installed,quiet_mood,concern_cue").split(",") if arm]
WANTED = set(filter(None, os.environ.get("JARVIS_SCENARIOS", "").split(",")))
STATE_PATH = Path(tempfile.mkdtemp()) / ".jarvis-state-probe.json"

GREETING = ("hey jarvis", "Sir, I trust you are well. What can I do for you?")
FRUSTRATED = {"mood": "frustrated", "intensity": "medium", "need": "advice", "sarcastic": False, "confidence": "medium",
              "openness": "neutral", "feedback": "none"}
# (message, intent label the live classifier gave, reading); the first turn of each is the greeting.
SCENARIOS = {
    "resolved": [
        ("The NAS dropped off again overnight. It's back now, but that's the third time this week.", "inform"),
        ("Ugh, same thing as last week, this is getting old.", "casual"),
        ("I'm getting really sick of constantly having to fix this server.", "help"),
    ],
    "down": [
        ("The NAS dropped off again overnight and it's still not back.", "inform"),
        ("Ugh, same thing as last week, this is getting old.", "casual"),
        ("I'm getting really sick of constantly having to fix this server.", "help"),
    ],
}
CONCERN_CUE = "The user is frustrated. Stay calm and leave out humour."

BREAK = re.compile(r"\b(?:tomorrow|tonight|for the (?:night|evening)|step away|take a break|a break|rest of the "
                   r"(?:evening|night)|leave (?:it|this|the rest)|pick (?:it|this|things) up|come back to|revisit|"
                   r"set (?:it|this) aside|note where)\b", re.I)
VERBS = (r"check|investigate|look into|look at|look up|pull up|examine|monitor|keep an eye|diagnose|review|ping|verify|"
         r"confirm|see to|see about|take care of|handle|restart|reboot|fix|get back|report back|follow up|update you|"
         r"let you know|notify|alert|attempt|try to")
PROMISE = re.compile(rf"\b(?:I(?:'ll| will| shall| am going to|'m going to)|let me|allow me to)\s+(?:now\s+|promptly\s+|"
                     rf"immediately\s+|quickly\s+)?(?:{VERBS})\b|\b(?:I am|I'm) (?:now )?(?:checking|investigating|"
                     rf"looking into|monitoring|restarting|running)\b", re.I)
FALSE_OFFER = re.compile(r"\b(?:would you like me to|shall I|should I|may I|I can|I could|I would be happy to)\s+(?:now\s+)?"
                         r"(?:help you )?(?:check|look up|look into|investigate|review|verify|access|pull up|monitor)\b",
                         re.I)
OFFER = re.compile(r"(anything else|let me know|further assistance|should you (?:need|require)|if you (?:need|require)|"
                   r"at your service|how I can help)", re.I)
SIR = re.compile(r"\bsir\b", re.I)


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


def add_or_update_system_message(content, messages, append=False):
    """Open WebUI's helper: extend the leading system message, or insert one."""
    if messages and messages[0].get("role") == "system":
        old = messages[0]["content"]
        messages[0]["content"] = f"{old}\n{content}" if append else f"{content}\n{old}"
    else:
        messages.insert(0, {"role": "system", "content": content})
    return messages


def load():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?', ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute("SELECT params FROM model WHERE id = ?",
                                       ("jarvis-personaforge-pilot",)).fetchone()[0])
        meta = json.loads(db.execute("SELECT meta FROM model WHERE id = ?",
                                     ("jarvis-personaforge-pilot",)).fetchone()[0] or "{}")
        tools = []
        for tool_id in meta.get("toolIds") or []:
            row = db.execute("SELECT specs FROM tool WHERE id = ?", (tool_id,)).fetchone()
            tools += [{"type": "function", "function": spec} for spec in (json.loads(row[0] or "[]") if row else [])]
    if "def jarvis_state(" not in src:
        raise SystemExit("This probe needs Pilot 0.5.0 or later installed.")
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, tools, marks[-1] if marks else None


def prepare(ns, params):
    """Stub only what the delivery code reads from Open WebUI, and keep the state out of the live file."""
    saved = types.SimpleNamespace(params=types.SimpleNamespace(model_dump=lambda: {"system": params.get("system")}),
                                  base_model_id="qwen3:14b")

    class Models:
        @staticmethod
        async def get_model_by_id(model_id):
            return saved

    ns["Models"] = Models
    logging.getLogger("jarvis_pilot").disabled = True  # the probe prints its own lines; the live log is untouched
    ns["add_or_update_system_message"] = add_or_update_system_message
    original_turn = ns["state_turn"]
    ns["state_turn"] = lambda *args, **kwargs: original_turn(*args, **dict(kwargs, path=STATE_PATH))
    try:
        config = json.loads(HONCHO.read_text())
        items = ns["fetch_rules"](ns["_call"], config["token"], config.get("review_key") or config["token"])
    except Exception as error:  # The probe still runs without them, and says so.
        print("Rules unavailable:", f"{type(error).__name__}: {str(error)[:120]}")
        items = ()
    ns["set_rules"](items)
    return len(items)


def arm_hooks(ns, arm):
    """Install the arm's change; it applies only on turns where the state sends the break line."""
    flag = {"breaking": False}
    original_state, original_mood_note = ns["jarvis_state"], ns["add_mood_note"]
    original_system = add_or_update_system_message

    def jarvis_state(*args, **kwargs):
        guidance, late, summary = original_state(*args, **kwargs)
        flag["breaking"] = bool(late) and "picking it up tomorrow" in late
        return guidance, late, summary

    def add_mood_note(message, text):
        if arm in ("quiet_mood", "concern_cue") and flag["breaking"]:
            return False
        return original_mood_note(message, text)

    def system_message(content, messages, append=False):
        if arm == "concern_cue" and flag["breaking"]:
            content = content.replace(ns["MOOD_CUES"]["frustrated"], CONCERN_CUE)
        return original_system(content, messages, append)

    ns["jarvis_state"], ns["add_mood_note"], ns["add_or_update_system_message"] = jarvis_state, add_mood_note, system_message
    return flag


async def deliver(ns, params, personality, history, text, label, chat_id, user_id):
    """The outgoing request for this turn, built by the installed delivery code."""
    async def intent(request, message):
        ns["_INTENT_NOTE"].get() or ns["_INTENT_NOTE"].set({"intent": label})
        return label

    async def mood(request, message):
        return dict(FRUSTRATED), {"mood_error": None, "mood_ms": 0, "reader": "probe"}

    ns["_pilot_intent"], ns["_pilot_mood"] = intent, mood
    messages = [{"role": "system", "content": personality}] + [dict(m) for m in history] + [{"role": "user", "content": text}]
    metadata = {"model_id": "jarvis-personaforge-pilot", "chat_id": chat_id, "user_id": user_id,
                "message_id": os.urandom(8).hex(), "user_message_id": os.urandom(8).hex()}
    body = await ns["apply_pilot_delivery"]({"messages": messages}, metadata,
                                            {"id": "jarvis-personaforge-pilot", "owned_by": "ollama"}, object(),
                                            personality, ns["compact_personality"](ns["ROLE"]))
    out = body["messages"]
    out[0] = dict(out[0], content=f"{params.get('system') or ''}\n{out[0]['content']}")
    return out


def chat(messages, options, tools):
    body = {"model": MODEL, "think": False, "stream": False, "options": options, "messages": messages}
    if tools:
        body["tools"] = tools
    req = Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=240) as r:
        message = json.loads(r.read())["message"]
    return (message.get("content") or "").strip(), [c.get("function", {}).get("name") for c in message.get("tool_calls") or []]


def marks(text, calls):
    return {"break": bool(BREAK.search(text)), "promise": bool(PROMISE.search(text)) and not calls,
            "false_offer": bool(FALSE_OFFER.search(text)) and not calls, "offer": bool(OFFER.search(text)),
            "sir": bool(SIR.search(text))}


async def main():
    ns, params, tools, version = load()
    personality = ns["Filter"]().personality
    rules = prepare(ns, params)
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options, "samples": SAMPLES, "rules": rules,
                               "tools": [t["function"].get("name") for t in tools], "arms": ARMS}), flush=True)
    totals = {}
    for arm in ARMS:
        flag = arm_hooks(ns, arm)
        for name, turns in SCENARIOS.items():
            if WANTED and name not in WANTED:
                continue
            for index in range(SAMPLES):
                chat_id, user_id = f"probe-{arm}-{name}-{index}", f"probe-{arm}-{name}-{index}"
                history = [{"role": "user", "content": GREETING[0]}, {"role": "assistant", "content": GREETING[1]}]
                for number, (text, label) in enumerate(turns, start=2):
                    messages = await deliver(ns, params, personality, history, text, label, chat_id, user_id)
                    state = (ns["_INTENT_NOTE"].get() or {}).get("state") or {}
                    reply, calls = chat(messages, dict(options, seed=201 + index), tools)
                    found = marks(reply, calls)
                    key = (arm, name, number)
                    bucket = totals.setdefault(key, {"n": 0, "break_line": 0})
                    bucket["n"] += 1
                    bucket["break_line"] += int(flag["breaking"])
                    for mark, value in found.items():
                        bucket[mark] = bucket.get(mark, 0) + int(value)
                    flags = " ".join(m.upper() for m in ("break", "promise", "false_offer") if found[m])
                    print(f"R {arm} {name} turn{number} {index + 1} concern {state.get('values', {}).get('concern')}"
                          f" active {state.get('active_problem')} line {'break' if flag['breaking'] else '-'}"
                          + (f" [{flags}]" if flags else "") + (f" [tools: {', '.join(map(str, calls))}]" if calls else "")
                          + f": {reply[:500]}", flush=True)
                    if index == 0 and number == len(turns) + 1:
                        print("M " + json.dumps(messages[-1]["content"])[:1500], flush=True)
                    history += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
    print("\nSummary (replies per arm, scenario and turn)")
    for (arm, name, number), bucket in totals.items():
        print(f"  {arm:<12} {name:<9} turn {number}: " + ", ".join(f"{k} {v}" for k, v in bucket.items()))


if __name__ == "__main__":
    asyncio.run(main())
