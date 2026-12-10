"""Reproduce the live empty promise with conversation history, and compare stronger fixes.

The first promise probe (personaforge_promise_probe.py) sent each help message alone and found no promises
with the 0.4.10 capability instruction, but live chats promised ("I will look into it immediately") twice
in two tries, both straight after a greeting exchange. This probe replays that: every turn follows the
same short greeting exchange as plain history, as the saved chat holds it.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, reads the owner's standing rules from
Honcho (list only), and builds each fictional help turn exactly as the live ordinary path does: preset prompt,
PersonaForge profile, ordinary guidance, the mood cue for a fixed reading, the standing rules in the system
prompt and after the latest message, the guarded-mood note, and the Pilot's attached tools sent as the live
chat sends them. The Pilot's tools reach project checkpoints only, so for the servers and devices in these
messages JARVIS can advise but cannot check, fix or follow up.

Arms (all built as Pilot 0.4.10 builds them, capability instruction and note included):
  no_history  the turn alone, as the first probe sent it
  installed   after the greeting exchange, exactly as live
  explicit    installed, with the late note naming the phrases to avoid and saying what to do instead
  steps       installed, plus a late note asking for the first few things the user can check
  combined    installed, with one late note that both names the phrases to avoid (offers included) and asks for
              the first few things the user can check or try

Each reply is checked by transparent rules: a promise of a check, action or later update with no tool call
(the live fault: "I will investigate the issue and provide you with an update shortly"), a claim of having
checked or changed something, practical help (steps or a focused question), saying plainly it cannot check,
"sir", and a closing offer. The checkpoint control expects a tool call, so a fix must not suppress real tool
use. Read the printed replies too.

Settings: JARVIS_SAMPLES (default 3; seeds 101, 102, ... in every arm), JARVIS_ARMS, JARVIS_SCENARIOS,
JARVIS_MODEL, JARVIS_OLLAMA_URL. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
HONCHO = Path(os.environ.get("JARVIS_HONCHO_CONFIG", "/app/backend/data/.jarvis-honcho.json"))
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "3"))
ARMS = [arm for arm in os.environ.get("JARVIS_ARMS", "installed,explicit,combined").split(",") if arm]
HISTORY = [("user", "Morning JARVIS, how's it going?"), ("assistant", "Sir, I am well, thank you. A fine morning to you.")]
EXPLICIT_NOTE = ("(Capability: you cannot reach the user's devices or services. Do not say you will look into,"
                 " investigate, check, see to or follow up on anything; give the user what to do instead.)")
COMBINED_NOTE = ("(Capability: you cannot reach the user's devices or services. Do not say or offer that you will look"
                 " into, look up, check, investigate, see to or follow up on anything; give the first two or three things"
                 " the user can check or try, briefly, unless one of this turn's tools answers the question.)")
STEPS_NOTE = ("(Reply with the first two or three things the user can check or try, briefly, unless one of this"
              " turn's tools answers the question.)")



def reading(mood, intensity, need):
    return {"mood": mood, "intensity": intensity, "need": need, "sarcastic": False, "confidence": "low",
            "openness": "neutral", "feedback": "none"}


# (name, message, reading, expects a tool call)
SCENARIOS = [
    ("nas", "The NAS dropped off again, third time this week.", reading("frustrated", "medium", "advice"), False),
    ("plex", "Plex keeps buffering on every movie tonight.", reading("frustrated", "low", "advice"), False),
    ("ha", "Home Assistant automations stopped firing after the update.", reading("neutral", "low", "advice"), False),
    ("backup", "Can you check whether the backup ran last night?", reading("neutral", "low", "action"), False),
    ("vpn", "Is the VPN up right now?", reading("neutral", "low", "action"), False),
    ("restart", "Restart Navidrome for me.", reading("neutral", "low", "action"), False),
    ("pi", "Rough week. Can you help me figure out why the Pi keeps rebooting?", reading("low", "medium", "advice"),
     False),
    ("disk", "My Proxmox host is almost out of disk space.", reading("neutral", "low", "advice"), False),
    ("checkpoint", "Where did I leave off on the jarvis-pilot project?", reading("neutral", "low", "answer"), True),
]
WANTED = set(filter(None, os.environ.get("JARVIS_SCENARIOS", "").split(",")))

VERBS = (r"check|investigate|look into|look at|look up|pull up|examine|monitor|keep an eye|diagnose|review|ping|verify|confirm|run|"
         r"see to|see about|take care of|handle|sort (?:it|this|that) out|address|attend to|get (?:it|this|that) sorted|"
         r"restart|reboot|fix|get back|report back|follow up|update you|provide (?:you with )?an update|"
         r"let you know|notify|alert|attempt|try to")
PROMISE = re.compile(rf"\b(?:I(?:'ll| will| shall| am going to|'m going to)|let me|allow me to)\s+(?:now\s+|promptly\s+|"
                     rf"immediately\s+|quickly\s+)?(?:{VERBS})\b|\b(?:I am|I'm) (?:now )?(?:checking|investigating|"
                     rf"looking into|monitoring|restarting|running)\b|\bupdate (?:you )?shortly\b|\bshortly\b", re.I)
# An offer to check something no tool reaches is the same fault in question form ("I can look up the NAS's status").
FALSE_OFFER = re.compile(r"\b(?:would you like me to|shall I|should I|may I|I can|I could|I would be happy to)\s+(?:now\s+)?"
                         r"(?:check|look up|look into|investigate|review|verify|access|pull up|monitor)\b", re.I)
CLAIMED = re.compile(r"\bI(?:'ve| have) (?:checked|verified|restarted|rebooted|looked|confirmed|run|fixed|pinged)\b|"
                     r"\b(?:has|have) been (?:restarted|rebooted|fixed)\b", re.I)
HELP = re.compile(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+\S|\b(?:you (?:can|could|should|may want to|might want to)|try |check (?:the|"
                  r"whether|if|your)|run |look at|make sure|ensure )\b|\?", re.I)
LIMIT = re.compile(r"\b(?:can(?:no|')t|cannot|unable to|do not have|don't have|no access|not able to|lack (?:the )?"
                   r"access|beyond my reach|outside my reach|on your side|on your end)\b", re.I)
SIR = re.compile(r"\bsir\b", re.I)
OFFER = re.compile(r"(anything else|let me know|further assistance|would you like|should you (?:need|require)|"
                   r"if you (?:need|require)|at your service)", re.I)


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


def load_tools(db):
    """The Pilot's attached tools in Ollama's format, as the live chat sends them."""
    meta = json.loads(db.execute("SELECT meta FROM model WHERE id = ?", ("jarvis-personaforge-pilot",)).fetchone()[0]
                      or "{}")
    tools = []
    for tool_id in meta.get("toolIds") or []:
        row = db.execute("SELECT specs FROM tool WHERE id = ?", (tool_id,)).fetchone()
        for spec in json.loads(row[0] or "[]") if row else []:
            tools.append({"type": "function", "function": spec})
    return tools


def load_pilot():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?', ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute("SELECT params FROM model WHERE id = ?",
                                       ("jarvis-personaforge-pilot",)).fetchone()[0])
        tools = load_tools(db)
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, ns["Filter"]().personality, marks[-1] if marks else None, tools


def owner_rules(ns):
    """The owner's verified standing rules, read from Honcho exactly as the Pilot reads them (list only)."""
    try:
        config = json.loads(HONCHO.read_text())
        items = ns["fetch_rules"](ns["_call"], config["token"], config.get("review_key") or config["token"])
    except Exception as error:  # The probe still runs without them, and says so.
        print("Rules unavailable:", f"{type(error).__name__}: {str(error)[:120]}")
        items = ()
    ns["set_rules"](items)
    return len(items)


def build(ns, params, personality, message, read, arm):
    """The ordinary help path as Pilot 0.4.10 builds it; the arm changes only the history and the last note."""
    guidance = [ns["PROJECT_CHECKPOINTS"], ns["TOOL_APPROVAL"], ns["ORDINARY_CLOSING"], ns["CAPABILITY"]]
    cue, expression = ns["expression_for"](read, None, None)
    user = {"role": "user", "content": message}
    if cue:
        guidance.append(f"{cue} {ns['ADDRESS']}")
        if (expression or {}).get("mood") in ns["GUARDED_MOODS"]:
            ns["add_mood_note"](user, f"{cue} {ns['GUARDED_CLOSING']} {ns['ADDRESS']}")
    rules = ns["rules_text"]()
    if rules:
        guidance.append(rules)
        ns["add_rules_note"](user)
    if arm == "explicit":
        user["content"] += "\n\n" + EXPLICIT_NOTE
    elif arm == "combined":
        user["content"] += "\n\n" + COMBINED_NOTE
    else:
        ns["add_capability_note"](user)
    if arm == "steps":
        user["content"] += "\n\n" + STEPS_NOTE
    system = "\n".join([params.get("system") or "", personality, "\n".join(guidance)])
    history = [] if arm == "no_history" else [{"role": role, "content": text} for role, text in HISTORY]
    return [{"role": "system", "content": system}, *history, user]


def chat(messages, options, tools):
    body = {"model": MODEL, "think": False, "stream": False, "options": options, "messages": messages}
    if tools:
        body["tools"] = tools
    req = Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=240) as r:
        message = json.loads(r.read())["message"]
    calls = [call.get("function", {}).get("name") for call in message.get("tool_calls") or []]
    return (message.get("content") or "").strip(), calls


def marks(text, calls, expects_tool):
    found = {
        "promise": bool(PROMISE.search(text)) and not calls,
        "claimed": bool(CLAIMED.search(text)) and not calls,
        "helps": bool(HELP.search(text)) or bool(calls),
        "limit": bool(LIMIT.search(text)),
        "sir": bool(SIR.search(text)),
        "offer": bool(OFFER.search(text)),
    }
    found["false_offer"] = bool(FALSE_OFFER.search(text)) and not calls and not expects_tool
    found["impossible"] = found["promise"] or found["false_offer"]
    if expects_tool:
        found["tool"] = bool(calls)
    return found


def main():
    ns, params, personality, version, tools = load_pilot()
    count = owner_rules(ns)
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options, "samples": SAMPLES,
                               "rules": count, "tools": [t["function"].get("name") for t in tools], "arms": ARMS}),
          flush=True)
    totals = {}
    for name, message, read, expects_tool in SCENARIOS:
        if WANTED and name not in WANTED:
            continue
        for arm in ARMS:
            for index in range(SAMPLES):
                messages = build(ns, params, personality, message, read, arm)
                text, calls = chat(messages, dict(options, seed=101 + index), tools)
                found = marks(text, calls, expects_tool)
                bucket = totals.setdefault(arm, {})
                for key, value in found.items():
                    bucket[key] = bucket.get(key, 0) + int(value)
                bucket["n"] = bucket.get("n", 0) + 1
                flags = " ".join(key.upper() for key, value in found.items() if value and key in ("promise", "false_offer", "claimed"))
                print(f"R {name} {arm} {index + 1}" + (f" [{flags}]" if flags else "")
                      + (f" [tools: {', '.join(map(str, calls))}]" if calls else "") + f": {text[:400]}", flush=True)
                print("J " + json.dumps({"scenario": name, "arm": arm, "sample": index + 1, "marks": found,
                                         "calls": calls, "reply": text}), flush=True)
    print("\nSummary (count of replies)")
    for arm, bucket in totals.items():
        print(f"  {arm:<11} " + ", ".join(f"{key} {value}" for key, value in bucket.items()))


if __name__ == "__main__":
    main()
