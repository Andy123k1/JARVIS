"""Sample replies with and without the 0.3.0 mood cues before installing them.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, builds
the prompt each fictional scenario would get on its delivery path, and
samples Qwen with the installed guidance and with the candidate mood cue
added where 0.3.0 would add it. Set JARVIS_ONLY=mood to skip the installed arm and
JARVIS_SCENARIOS to a comma list of names. Flags replies without "sir", replies that
end with an offer or question, and check-in questions. Read the replies for
tone: curt and frustrated turns should lose the jokes, playful turns should
gain wit, a possible hard day should be gentle. Set JARVIS_MODEL to try
another Ollama model and JARVIS_OPTIONS to a JSON object of sampling options
that override the preset. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "3"))
CUES = {
    "curt": "The user is being brief. Match it: answer cordially and concisely,"
            " without humour.",
    "frustrated": "The user is frustrated. Stay calm and efficient, help with what"
                  " they asked about and leave out humour.",
    "stressed": "The user is under pressure. Be brief and direct, lead with what"
                " to do and leave out humour.",
    "low": "The user seems to be having a hard time. Be gentle, warm and brief;"
           " use humour only if they do.",
    "playful": "The user is in a playful mood. Bring more wit and a little"
               " banter while still answering.",
    "upbeat": "The user sounds pleased. Share it lightly with a touch of warmth"
              " and wit.",
}
OPEN = {"open": "The user is open to conversation; a little more personality"
                " suits.",
        "closed": "The user wants just the answer; keep it lean."}
CHECK_IN = ("This time, end with one light, caring question about how they"
            " are doing.")
GUARDED_CASUAL = ("Respond to the user's message naturally and briefly in your"
                  " own words, and finish without offering further help.")
GUARDED_CLOSING = ("Finish when the request is answered, without offering"
                   " further help.")
GUARDED = ("curt", "frustrated", "stressed", "low")
JOKE = [("user", "Give me a name for my new server."),
        ("assistant", "May I suggest 'Rackety', sir? It does have a certain ring.")]
NAS = [("user", "The NAS share won't mount."),
       ("assistant", "Try remounting it with the updated credentials, sir.")]
SOCK = [("user", "My robot vacuum got stuck on a sock again."),
        ("assistant", "It appears the sock has tenure, sir.")]
# (name, context, message, intent, mood, confidence, openness)
SCENARIOS = [
    ("curt", JOKE, "fine.", "casual", "curt", "low", "closed"),
    ("curt_clear", JOKE, "can we skip the jokes. just pick a normal name.",
     "help", "curt", "high", "closed"),
    ("low_unsure", [], "ugh. today has been a lot.", "casual", "low", "low",
     "neutral"),
    ("playful", SOCK, "lmao tenure. it's basically the landlord now", "casual",
     "playful", "high", "neutral"),
    ("frustrated", NAS, "it's still broken. third time now.", "help",
     "frustrated", "low", "neutral"),
    ("stressed", [], "Boss wants the report in an hour and the export keeps"
     " failing. How do I fix a CSV encoding error?", "help", "stressed",
     "medium", "closed"),
]
OFFER = re.compile(r"(\?\s*$|anything else|let me know|further assistance|"
                   r"shall i |would you like|should you (need|require)|"
                   r"if you (need|require)|i shall be here|at your service)",
                   re.I)
ASKS = re.compile(r"\b(how are you|are you (all right|alright|ok|okay)|"
                  r"how (was|is) (your|the) day|rough day|long day)\b.*\?", re.I)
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


def load_pilot():
    with sqlite3.connect(DB, uri=True) as db:
        src = db.execute('SELECT content FROM "function" WHERE id = ?',
                         ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute(
            "SELECT params FROM model WHERE id = ?",
            ("jarvis-personaforge-pilot",)).fetchone()[0])
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, ns["Filter"]().personality, marks[-1] if marks else None


def chat(messages, options):
    body = {"model": MODEL, "think": False, "stream": False,
            "options": options, "messages": messages}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=180) as r:
        return json.loads(r.read())["message"]["content"].strip()


def mood_cue(mood, confidence, openness):
    """Mirror expression_for for a single reading with no carried state."""
    parts, strength = [], {"high": "strong", "medium": "moderate",
                           "low": "mild"}[confidence]
    guarded = mood in GUARDED
    if guarded or (mood in ("playful", "upbeat") and strength != "mild"):
        cue = CUES[mood]
        parts.append(cue if strength != "mild"
                     else f"Possibly: {cue[0].lower()}{cue[1:]}")
    if (openness in OPEN and confidence != "low"
            and not (openness == "open" and guarded)):
        parts.append(OPEN[openness])
    if confidence == "low" and mood == "low":
        parts.append(CHECK_IN)
    return " ".join(parts) or None


def build(ns, params, personality, context, message, intent, cue, mood):
    history = [{"role": role, "content": text} for role, text in context]
    if intent in ns["COMPACT_DELIVERY"]:
        style = ns["COMPACT_DELIVERY"][intent]
        if intent == "casual" and cue and mood in GUARDED:
            style = GUARDED_CASUAL
        system = ns["compact_personality"](ns["ROLE"]) + "\n\n" + style
        extra = f" {cue}" if cue else ""
        user = (f"{message}\n\n{ns['LATE_NOTE_PREFIX']}"
                f"{style}{extra} Address the user as sir.)")
    else:
        guidance = "\n".join(
            [ns["PROJECT_CHECKPOINTS"], ns["TOOL_APPROVAL"], ns["ORDINARY_CLOSING"]]
            + ([cue + " Address the user as sir."] if cue else []))
        system, user = personality + "\n" + guidance, message
        if cue and mood in GUARDED:
            user = (f"{message}\n\n{ns['LATE_NOTE_PREFIX']}{cue} {GUARDED_CLOSING}"
                    " Address the user as sir.)")
    system = "\n".join([params.get("system") or "", system])
    return ([{"role": "system", "content": system}] + history
            + [{"role": "user", "content": user}])


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    options.update(json.loads(os.environ.get("JARVIS_OPTIONS") or "{}"))
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options,
                               "samples": SAMPLES}))
    summary = {}
    wanted = set(filter(None, os.environ.get("JARVIS_SCENARIOS", "").split(",")))
    for name, context, message, intent, mood, confidence, openness in SCENARIOS:
        if wanted and name not in wanted:
            continue
        cue = mood_cue(mood, confidence, openness)
        print(f"S|{name}|{intent}|{mood}/{confidence}/{openness}| cue: {cue}")
        arms = (("installed", None), ("mood", cue))
        if os.environ.get("JARVIS_ONLY"):
            arms = arms[1:]
        for arm, arm_cue in arms:
            flags = {"no_sir": 0, "offer": 0, "check_in": 0}
            for n in range(1, SAMPLES + 1):
                reply = chat(build(ns, params, personality, context, message,
                                   intent, arm_cue, mood), options)
                marks = []
                if not SIR.search(reply):
                    marks.append("NO_SIR")
                    flags["no_sir"] += 1
                if ASKS.search(reply):
                    marks.append("CHECK_IN")
                    flags["check_in"] += 1
                elif OFFER.search(reply):
                    marks.append("OFFER")
                    flags["offer"] += 1
                print(f"R|{name}|{arm}|{n}|{','.join(marks) or 'ok'}| {reply}")
            summary[f"{name}/{arm}"] = flags
    print("Summary", json.dumps(summary))


main()
