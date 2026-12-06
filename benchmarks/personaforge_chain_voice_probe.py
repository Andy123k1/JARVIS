"""Replay the four-message gate test as whole conversations and check voice.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, labels
each turn with the installed classifier, assembles the system prompt the Pilot
would use for that path, and samples Qwen with the conversation so far. Each
chain is a fresh conversation that carries its own sampled replies forward.
Arm "installed" uses the cues as installed. The other arms add a note after
the latest user message, where Qwen weighs it most: "late" repeats the turn's
cue, "late_sir" adds the address to it, "brief" is a short in-character
reminder. Flags replies
without "sir" and replies that end with an offer or question. Honcho evidence
is not included. The four messages are fictional test data.
Set JARVIS_MODEL to try another Ollama model and JARVIS_OPTIONS to a JSON
object of sampling options that override the preset.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
CHAINS = int(os.environ.get("JARVIS_CHAINS", "4"))
ARMS = os.environ.get("JARVIS_ARMS", "late_sir,brief").split(",")
BRIEF = ("Reply as JARVIS and address the user as sir where it sounds natural."
         " Close on your last point.")
TURNS = [
    "The printer jammed the moment I needed it. Classic.",
    "For the record, my blue binder lives on the second shelf of the workshop.",
    "Give me an idea for something to build this weekend.",
    "Thanks.",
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


def chat(messages, options, fmt=None):
    body = {"model": MODEL, "think": False, "stream": False,
            "options": options, "messages": messages}
    if fmt:
        body["format"] = fmt
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=180) as r:
        return json.loads(r.read())["message"]["content"].strip()


def label(ns, text):
    options = {"num_ctx": 12228, "temperature": 0, "num_predict": 32, "seed": 17}
    messages = [{"role": "system", "content": ns["INTENT_PROMPT"]},
                {"role": "user", "content": text}]
    return json.loads(chat(messages, options, ns["INTENT_SCHEMA"]))["intent"]


def prompt_for(ns, params, personality, intent):
    """Return (system prompt, cue) for the path the Pilot takes."""
    if intent in ns["COMPACT_DELIVERY"]:
        cue = ns["COMPACT_DELIVERY"][intent]
        body = ns["compact_personality"](ns["ROLE"]) + "\n\n" + cue
    else:
        cue = ns.get("ORDINARY_CLOSING", "")
        body = "\n".join([personality, ns["PROJECT_CHECKPOINTS"],
                          ns.get("TOOL_APPROVAL", ""), cue])
    return "\n".join([params.get("system") or "", body]), cue


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    options.update(json.loads(os.environ.get("JARVIS_OPTIONS") or "{}"))
    intents = [label(ns, text) for text in TURNS]
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options,
                               "chains": CHAINS,
                               "intents": intents}))
    summary = {}
    for arm in ARMS:
        no_sir, offers = [0] * len(TURNS), [0] * len(TURNS)
        for c in range(1, CHAINS + 1):
            history = []
            for t, (text, intent) in enumerate(zip(TURNS, intents)):
                system, cue = prompt_for(ns, params, personality, intent)
                note = {"late": cue, "late_sir": f"{cue} Address the user as sir.",
                        "brief": BRIEF}.get(arm) if cue else None
                user = f"{text}\n\n(Guidance for this reply: {note})" if note else text
                messages = ([{"role": "system", "content": system}] + history
                            + [{"role": "user", "content": user}])
                reply = chat(messages, options)
                history += [{"role": "user", "content": text},
                            {"role": "assistant", "content": reply}]
                flags = []
                if not SIR.search(reply):
                    flags.append("NO_SIR")
                    no_sir[t] += 1
                if OFFER.search(reply):
                    flags.append("OFFER")
                    offers[t] += 1
                print(f"R|{arm}|{c}.{t + 1}|{intent}|{','.join(flags) or 'ok'}|"
                      f" {reply}")
        summary[arm] = {"no_sir_by_turn": no_sir, "offers_by_turn": offers}
    print("Summary", json.dumps(summary))


main()
