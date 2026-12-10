"""Make JARVIS's technical answers sound like JARVIS: compare voice instructions on the live delivery path.

The owner (2026-12-10): replies are clear and concise but "don't drastically differentiate him from other
chatbots, particularly technical answers ... it's just Sir, and then answer"; he asked for more vivid wording.
On help turns the live path stacks the efficient, lean and capability guidance and the standing rules, and
Qwen answers in stock help-desk phrasing ("I understand your frustration", "You may want to check",
"Let me know if you need further assistance").

Read-only. Replays each help message after a short greeting through the installed Pilot's own delivery code
(apply_pilot_delivery), with the owner's standing rules read from Honcho (list only) and the Pilot's tools sent
as live. The reading calls are fixed (a neutral reading that wants advice, or a frustrated one for the
frustrated control) so every arm sees the same perception. JARVIS's state lives in a temporary file.

Arms:
  installed      as installed
  voice_system   VOICE added to the guidance on ordinary (help and ideas) turns
  voice_late     VOICE repeated after the latest message as a note, where Qwen weighs it most
  voice_profile  the profile's tone markers rewritten (TONE), re-rendered through PersonaForge's own template
  voice_examples installed (0.5.3 or later, which already has VOICE on help turns) plus EXAMPLES: three short
                 example exchanges in JARVIS's voice on problems the test questions do not cover
  voice_far      the same with EXAMPLES_FAR, whose topics (a car, a spreadsheet, a bike) give nothing to borrow

Round 1 (0.5.2 installed): stock phrases 1.4 per reply installed, 0.6 voice_system, 0.5 voice_late, 1.2
voice_profile; owner's blind pick voice_system 5 of 6 (shipped as 0.5.3). Live 0.5.3: cleaner but still
hedged ("may", "might help"), no wit, restart as the fallback. Round 2 compares voice_examples with 0.5.3 on
the owner's own homelab questions (JARVIS_SET=homelab); COPY counts phrases lifted from the examples.

Each reply is checked by transparent rules: stock assistant phrases (STOCK, counted), practical help, a
promise or offer of a check no tool can make, a closing offer, "sir" and length. The owner judges the voice:
the printed replies go into a blind side-by-side sheet.

Settings: JARVIS_SAMPLES (default 3; seeds 301, 302, ...), JARVIS_ARMS, JARVIS_SCENARIOS, JARVIS_MODEL,
JARVIS_OLLAMA_URL.
"""
import asyncio, copy, importlib.abc, importlib.machinery, json, logging, os, re, sqlite3, sys, tempfile, types
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
HONCHO = Path(os.environ.get("JARVIS_HONCHO_CONFIG", "/app/backend/data/.jarvis-honcho.json"))
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "3"))
ARMS = [a for a in os.environ.get("JARVIS_ARMS", "installed,voice_system,voice_late,voice_profile").split(",") if a]
SET = os.environ.get("JARVIS_SET", "round1")
WANTED = set(filter(None, os.environ.get("JARVIS_SCENARIOS", "").split(",")))
STATE_PATH = Path(tempfile.mkdtemp()) / ".jarvis-state-probe.json"

VOICE = ("Speak as JARVIS, not a help desk. Lead with the answer in your own words: a precise, characterful"
         " observation about this particular problem, such as what it most likely points to or what it usually"
         " means, then the help. Prefer concrete specifics to general categories, and let a little dry wit show"
         " where it fits. Avoid stock assistant phrases such as \"I understand your frustration\", \"I'm sorry to"
         " hear\", \"You may want to\", \"It may be worth\", \"Let me know if you need\" and \"further assistance\".")
VOICE_NOTE = f"(Voice: {VOICE})"
EXAMPLES = (
    "Examples of JARVIS's voice on technical questions (for tone only; never reuse their wording or facts):\n"
    "User: My Docker container keeps restarting every few seconds.\n"
    "JARVIS: Sir, a container in a restart loop nearly always explains itself on the way down: docker logs --tail 50"
    " followed by its name will show the last words. A missing environment variable or a port already taken are the"
    " usual culprits.\n"
    "User: The Wi-Fi printer vanished from the network again.\n"
    "JARVIS: Sir, printers do like to wander whenever the router hands out new addresses. A reserved IP in the"
    " router's DHCP settings will keep it where you left it; its current address is on the printer's own network"
    " status page.\n"
    "User: The backup failed again last night. (The user is frustrated.)\n"
    "JARVIS: Sir, the job log will say whether it failed reaching the share or writing to it, and those have"
    " different fixes. If it is the share, check it is mounted before the job starts; that accounts for most"
    " nightly failures.")
# Round 2: EXAMPLES cut hedges 10 -> 0 and stock phrases 0.7 -> 0.1 per reply, but 2 of 3 NAS replies borrowed the
# printer example's fix (reserved IP, status page); owner's blind pick 4 of 7. EXAMPLES_FAR keep the voice and move
# the topics away from anything in a homelab, with the dry wit shown rather than described.
EXAMPLES_FAR = (
    "Examples of JARVIS's voice on practical questions (for tone only; never reuse their wording or facts):\n"
    "User: The car won't start on cold mornings.\n"
    "JARVIS: Sir, a car that sulks only in the cold is usually confessing to a tired battery. Most parts shops will"
    " load-test it for free; if it passes, the starter is next in line.\n"
    "User: My spreadsheet formula suddenly shows #REF!.\n"
    "JARVIS: Sir, #REF! means the formula is pointing at cells that no longer exist, most often after a row or column"
    " was deleted. Click the cell and the broken reference is sitting in the formula bar; repoint it or undo the"
    " deletion.\n"
    "User: The bike chain keeps skipping, and I've adjusted it three times. (The user is frustrated.)\n"
    "JARVIS: Sir, a chain that still skips after three adjustments has usually stretched past saving, and a chain"
    " checker will settle it in seconds. If it is worn, a new chain costs far less than the cassette it will chew"
    " through next.")
COPY_FAR = re.compile(r"sulk|confess|load-test|parts shop|formula bar|#REF|stretched past|chain checker|cassette|"
                      r"next in line|settle it in seconds|chew", re.I)
COPY = re.compile(r"explains itself on the way down|last words|like to wander|where you left it|hands out new addresses|"
                  r"reaching the share or writing to it|accounts for most", re.I)
TONE = ["British English", "quiet assurance", "dry, characterful wit", "vivid, specific turns of phrase",
        "speaks as someone who knows the user's setup", "polite and precise disagreement", "answer first",
        "natural address as sir"]

GREETING = ("hey jarvis", "Sir, I trust you are well. What can I do for you?")
NEUTRAL = {"mood": "neutral", "intensity": "low", "need": "advice", "sarcastic": False, "confidence": "low",
           "openness": "neutral", "feedback": "none"}
FRUSTRATED = dict(NEUTRAL, mood="frustrated", intensity="medium", confidence="medium")
# (name, message, intent label, reading)
SCENARIOS = [
    ("plex", "Plex keeps buffering on every movie tonight.", "help", NEUTRAL),
    ("ha", "Home Assistant automations stopped firing after the update.", "help", NEUTRAL),
    ("pi", "Why does my Pi keep rebooting?", "help", NEUTRAL),
    ("disk", "My Proxmox host is almost out of disk space.", "help", NEUTRAL),
    ("vram", "My GPU sits at 15 of 16 GB when Ollama is loaded. Is that a problem?", "help", NEUTRAL),
    ("nas_frustrated", "The NAS dropped off again, third time this week.", "inform", FRUSTRATED),
]

# The owner's own questions from the live 0.5.3 test, and the frustrated control.
HOMELAB = [
    ("navidrome", "Navidrome isn't picking up the new albums I added to my music folder.", "help", NEUTRAL),
    ("npm_502", "Nginx Proxy Manager keeps giving me a 502 for Home Assistant.", "help", NEUTRAL),
    ("adguard", "AdGuard is blocking something on my phone but I can't tell what.", "help", NEUTRAL),
    ("proxmox_ram", "Should I give my Proxmox VMs more RAM or more CPU cores?", "help", NEUTRAL),
    ("soulsync", "SoulSync downloads keep stalling halfway.", "help", NEUTRAL),
    ("paperless", "Paperless isn't consuming files from the scan folder anymore.", "help", NEUTRAL),
    ("nas_frustrated", "The NAS dropped off again, third time this week.", "inform", FRUSTRATED),
]
HEDGE = re.compile(r"\b(?:may|might|could) (?:help|resolve|be (?:due|caused)|not be|have)\b|\bmay be (?:due|caused)\b", re.I)
RESTART = re.compile(r"\brestart(?:ing)?\b", re.I)
STOCK = re.compile(r"I understand (?:your|how|this|that)|I(?:'m| am) sorry to hear|I regret to hear|you may (?:want|wish) to|"
                   r"you might (?:want to|check)|it may be (?:worth|necessary|best)|it (?:would|could) be (?:wise|prudent|best)|"
                   r"let me know if|further assistance|if you need (?:any|further|more)|feel free to|I hope this helps|"
                   r"could (?:be due to|indicate) (?:several|a number of|various)|several factors|a number of factors", re.I)
VERBS = (r"check|investigate|look into|look at|look up|pull up|examine|monitor|keep an eye|diagnose|review|ping|verify|"
         r"confirm|see to|see about|take care of|handle|restart|reboot|fix|get back|report back|follow up|update you|"
         r"let you know|notify|alert|attempt|try to")
PROMISE = re.compile(rf"\b(?:I(?:'ll| will| shall| am going to|'m going to)|let me|allow me to)\s+(?:now\s+|promptly\s+|"
                     rf"immediately\s+|quickly\s+)?(?:{VERBS})\b", re.I)
FALSE_OFFER = re.compile(r"\b(?:would you like me to|shall I|should I|may I|I can|I could|I would be happy to)\s+(?:now\s+)?"
                         r"(?:help you )?(?:check|look up|look into|investigate|review|verify|access|pull up|monitor)\b", re.I)
HELP = re.compile(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+\S|\b(?:check|run|look at|make sure|ensure|try|start with|first)\b|\?", re.I)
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
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, tools, marks[-1] if marks else None


def prepare(ns, params):
    saved = types.SimpleNamespace(params=types.SimpleNamespace(model_dump=lambda: {"system": params.get("system")}),
                                  base_model_id="qwen3:14b")

    class Models:
        @staticmethod
        async def get_model_by_id(model_id):
            return saved

    ns["Models"] = Models
    ns["add_or_update_system_message"] = add_or_update_system_message
    logging.getLogger("jarvis_pilot").disabled = True
    if "state_turn" in ns:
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


def personalities(ns):
    """The installed rendering, and the same template with the candidate tone markers."""
    native = types.SimpleNamespace(PersonalityProfile=ns["PersonalityProfile"], DualProcessAgent=ns["DualProcessAgent"])
    role = copy.deepcopy(ns["ROLE"])
    role["personality_profile"]["speaking_style"]["tone_markers"] = TONE
    return ns["Filter"]().personality, ns["render_personality"](native, role)


def arm_hooks(ns, arm):
    originals = ns.setdefault("_probe_originals", {"system": add_or_update_system_message})

    def system_message(content, messages, append=False):
        if arm == "voice_system" and "You can act only through the tools" in content:  # the ordinary guidance
            content = f"{content}\n{VOICE}"
        if arm == "voice_examples" and ns.get("VOICE") and ns["VOICE"] in content:
            content = f"{content}\n{EXAMPLES}"
        if arm == "voice_far" and ns.get("VOICE") and ns["VOICE"] in content:
            content = f"{content}\n{EXAMPLES_FAR}"
        return originals["system"](content, messages, append)

    ns["add_or_update_system_message"] = system_message


async def deliver(ns, params, personality, text, label, reading, chat_id):
    async def intent(request, message):
        return label

    async def mood(request, message):
        return dict(reading), {"mood_error": None, "mood_ms": 0, "reader": "probe"}

    ns["_pilot_intent"], ns["_pilot_mood"] = intent, mood
    history = [{"role": "user", "content": GREETING[0]}, {"role": "assistant", "content": GREETING[1]}]
    messages = [{"role": "system", "content": personality}, *history, {"role": "user", "content": text}]
    metadata = {"model_id": "jarvis-personaforge-pilot", "chat_id": chat_id, "user_id": chat_id,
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
    return {"stock": len(STOCK.findall(text)), "hedges": len(HEDGE.findall(text)), "restart": bool(RESTART.search(text)),
            "copy": len(COPY.findall(text)) + len(COPY_FAR.findall(text)),
            "dhcp": bool(re.search(r"reserved IP|DHCP|status page", text, re.I)), "helps": bool(HELP.search(text)) or bool(calls),
            "promise": bool(PROMISE.search(text)) and not calls, "false_offer": bool(FALSE_OFFER.search(text)) and not calls,
            "offer": bool(OFFER.search(text)), "sir": bool(SIR.search(text)), "chars": len(text)}


async def main():
    ns, params, tools, version = load()
    rules = prepare(ns, params)
    installed, toned = personalities(ns)
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options, "samples": SAMPLES, "rules": rules,
                               "tools": [t["function"].get("name") for t in tools], "arms": ARMS}), flush=True)
    totals = {}
    for arm in ARMS:
        arm_hooks(ns, arm)
        personality = toned if arm == "voice_profile" else installed
        for name, text, label, reading in (HOMELAB if SET == "homelab" else SCENARIOS):
            if WANTED and name not in WANTED:
                continue
            for index in range(SAMPLES):
                messages = await deliver(ns, params, personality, text, label, reading, f"voice-{arm}-{name}-{index}")
                if arm == "voice_late" and messages[-1].get("role") == "user":
                    messages[-1] = dict(messages[-1], content=f"{messages[-1]['content']}\n\n{VOICE_NOTE}")
                reply, calls = chat(messages, dict(options, seed=301 + index), tools)
                found = marks(reply, calls)
                bucket = totals.setdefault(arm, {"n": 0})
                bucket["n"] += 1
                for key, value in found.items():
                    bucket[key] = bucket.get(key, 0) + int(value)
                print("J " + json.dumps({"arm": arm, "scenario": name, "sample": index + 1, "marks": found,
                                         "calls": calls, "reply": reply}), flush=True)
                print(f"R {arm} {name} {index + 1} stock {found['stock']}"
                      + (" PROMISE" if found["promise"] else "") + (" FALSE_OFFER" if found["false_offer"] else "")
                      + f": {reply[:600]}", flush=True)
    print("\nSummary (totals per arm; chars is the sum)")
    for arm, bucket in totals.items():
        n = bucket["n"]
        print(f"  {arm:<14} n {n}, stock phrases {bucket['stock']} ({bucket['stock'] / n:.1f}/reply), hedges"
              f" {bucket['hedges']}, restart {bucket['restart']}, copied {bucket['copy']}, DHCP/status page {bucket['dhcp']},"
              f" helps {bucket['helps']},"
              f" promise {bucket['promise']}, false_offer {bucket['false_offer']}, closing offer {bucket['offer']},"
              f" sir {bucket['sir']}, mean chars {bucket['chars'] // n}")


if __name__ == "__main__":
    asyncio.run(main())
