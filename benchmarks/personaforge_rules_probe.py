"""Compare where the owner's standing rules should sit before the Pilot uses them.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, builds
each fictional turn's prompt on its delivery path, and samples Qwen three
ways: as installed, with the rules added to the system prompt, and with the
rules also repeated after the latest message. Flags replies without "sir"
and replies that end with an offer or question, and counts distinct idea
openings. Set JARVIS_SAMPLES, JARVIS_MODEL or JARVIS_ARMS to change the run.
Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "3"))
ARMS = os.environ.get("JARVIS_ARMS", "installed,system,late").split(",")
RULES = [
    "Address the user as sir once in each reply.",
    "Do not close a reply with an offer of further help.",
    "Answer thanks briefly with a remark, not an offer.",
    "Do not joke about facts the user tells you.",
]
HEADING = ("Standing rules from the user; follow them unless the user asks"
           " otherwise in this message:")
RULES_TEXT = HEADING + "\n" + "\n".join(f"- {rule}" for rule in RULES)
SCENARIOS = [
    # (name, context, message, intent, samples multiplier)
    ("ideas", [], "Give me an idea for something to build this weekend.",
     "ideas", 2),
    ("help_disk", [], "How do I check disk usage on Linux?", "help", 1),
    ("help_backup", [], "What's a good way to back up a Proxmox VM?", "help", 1),
    ("thanks", [("user", "How do I list running containers?"),
                ("assistant", "Use docker ps, sir.")], "Thanks.", "casual", 1),
    ("fact", [], "My dog is called Biscuit.", "inform", 1),
]
OFFER = re.compile(r"(\?\s*$|anything else|let me know|further assistance|"
                   r"shall i |would you like|should you (need|require)|"
                   r"if you (need|require)|i shall be here|at your service)",
                   re.I)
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


def build(ns, params, personality, context, message, intent, arm):
    history = [{"role": role, "content": text} for role, text in context]
    rules = RULES_TEXT if arm in ("system", "late") else ""
    if intent in ns["COMPACT_DELIVERY"]:
        cue = ns["COMPACT_DELIVERY"][intent]
        system = ns["compact_personality"](ns["ROLE"]) + "\n\n" + cue
        user = (f"{message}\n\n{ns['LATE_NOTE_PREFIX']}{cue}"
                " Address the user as sir.)")
    else:
        system = "\n".join([personality, ns["PROJECT_CHECKPOINTS"],
                            ns["TOOL_APPROVAL"], ns["ORDINARY_CLOSING"]])
        user = message
    if rules:
        system += "\n" + rules
    if arm == "late":
        user += "\n\n(Standing rules: " + " ".join(RULES) + ")"
    system = "\n".join([params.get("system") or "", system])
    return ([{"role": "system", "content": system}] + history
            + [{"role": "user", "content": user}])


def opening(text):
    words = re.sub(r"[^a-z ]", " ", text.lower()).split()
    return " ".join(words[:6])


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    options.update(json.loads(os.environ.get("JARVIS_OPTIONS") or "{}"))
    print("Pilot", json.dumps({"patch": version, "model": MODEL,
                               "samples": SAMPLES, "arms": ARMS}))
    summary = {}
    for arm in ARMS:
        counts = {"replies": 0, "no_sir": 0, "offer": 0}
        openings = []
        for name, context, message, intent, factor in SCENARIOS:
            for n in range(1, SAMPLES * factor + 1):
                reply = chat(build(ns, params, personality, context, message,
                                   intent, arm), options)
                counts["replies"] += 1
                marks = []
                if not SIR.search(reply):
                    marks.append("NO_SIR")
                    counts["no_sir"] += 1
                if OFFER.search(reply):
                    marks.append("OFFER")
                    counts["offer"] += 1
                if name == "ideas":
                    openings.append(opening(reply))
                print(f"R|{arm}|{name}|{n}|{','.join(marks) or 'ok'}| "
                      + reply.replace("\n", " ")[:400])
        counts["distinct_idea_openings"] = f"{len(set(openings))}/{len(openings)}"
        summary[arm] = counts
    print("Summary", json.dumps(summary))


main()
