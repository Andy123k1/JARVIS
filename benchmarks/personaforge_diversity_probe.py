"""Compare sampling and cross-chat phrasing memory on the Pilot's real prompt paths.

Read-only. Loads the installed Pilot source with Open WebUI imports stubbed, so it
renders the real profile and compact cues without touching Open WebUI's database
layer. Classifies each prompt with the installed intent call, assembles the same
system prompt the Pilot would, and samples Qwen directly. Each sample is a fresh
chat. Prompts and the memory fixture are fictional test data.
Prints a compact summary; set VERBOSE=1 to print every reply.
"""
import ast, importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from difflib import SequenceMatcher
from itertools import combinations
from time import monotonic
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
N = int(os.environ.get("JARVIS_SAMPLES", "5"))
ARMS = os.environ.get("JARVIS_ARMS", "current,ledger2,combined,warm").split(",")
VERBOSE = os.environ.get("VERBOSE") == "1"
FIXTURE = ("Relevant memory (fictional test record): the user said they like"
           " herons and otters. Source: user message. Certainty: confirmed.")
FAMILIES = {
    "calendar": "My calendar just booked a meeting to discuss why I have"
                " too many meetings.",
    "printer": "The printer jammed the moment I actually needed it. Classic.",
    "greeting": "Morning. Just got back from a run.",
    "ideas": "Give me an idea for something fun to build this weekend.",
    "focused": "My server's disk is at 97% and the nightly backup starts"
               " in an hour.",
    "recall": "Which animals do I like?",
}
SAMPLING = {
    "current": {},
    "qwen": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0},
    "qwen_pp": {"temperature": 0.7, "top_p": 0.8, "top_k": 20, "min_p": 0.0,
                "presence_penalty": 1.5},
    "ledger": {}, "ledger2": {}, "nooffer": {}, "combined": {},
    "warm": {"temperature": 0.95},
}
LEDGER_ARMS = {"ledger", "ledger2", "combined", "warm"}
NO_OFFER_ARMS = {"nooffer", "combined", "warm"}
NO_OFFER = ("Finish when the request is answered. Do not end with an offer of"
            " further help or a question unless the user must decide something"
            " before you can continue.")
ADDRESS = re.compile(r"\b(sir|good morning|good evening|good afternoon)\b", re.I)
OFFER = re.compile(r"\?\s*$|\b(shall i|should i|would you like|want me to"
                   r"|shall we|let me know|i can help)\b", re.I)
SIR = re.compile(r"\bsir\b", re.I)
ANIMALS = re.compile(r"\b(cats?|dogs?|penguins?|raccoons?|turtles?|foxes|fox"
                     r"|owls?|whales?|dolphins?|horses?|birds?)\b", re.I)


class StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Serve empty modules for open_webui.* so its database layer never loads."""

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
    version = re.search(r"^version:\s*(\S+)", src, re.M)
    return ns, params, ns["Filter"]().personality, version[1] if version else None


def chat(system, user, options, fmt=None):
    body = {"model": "qwen3:14b", "think": False, "stream": False,
            "options": options, "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}]}
    if fmt:
        body["format"] = fmt
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    started = monotonic()
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        text = json.loads(r.read())["message"]["content"].strip()
    return text, monotonic() - started


def ledger_note(previous, keep_address=False):
    """Temporary cross-chat phrasing state: recent openings and repeated phrases.

    With keep_address, forms of address and greetings are never listed, so the
    note cannot discourage "sir" or an ordinary greeting.
    """
    if not previous:
        return ""
    openings = list(dict.fromkeys(" ".join(r.split()[:3]) for r in previous))
    if keep_address:
        openings = [o for o in openings if not ADDRESS.search(o)]
    grams = {}
    for reply in previous:
        words = re.findall(r"[a-z']+", reply.lower())
        for gram in {" ".join(words[i:i + 4]) for i in range(len(words) - 3)}:
            grams[gram] = grams.get(gram, 0) + 1
    repeated = [g for g, n in grams.items() if n >= 2
                and not (keep_address and ADDRESS.search(g))][:6]
    lines = []
    if openings:
        lines.append("Your recent replies in other conversations began with "
                     + ", ".join(json.dumps(o) for o in openings[-6:])
                     + ". Do not start with those words.")
    if repeated:
        lines.append("You have recently repeated these phrases or ideas; use"
                     " something different: "
                     + ", ".join(json.dumps(g) for g in repeated) + ".")
    return "\n".join(lines)


def system_for(ns, params, personality, intent, family, note, no_offer=False):
    parts = [params.get("system") or ""]
    closing = "\n" + NO_OFFER if no_offer else ""
    if family == "recall":
        parts.append(personality + "\n\n" + FIXTURE + closing)
    elif intent in ns["COMPACT_DELIVERY"]:
        compact = ns["compact_personality"](ns["ROLE"])
        parts.append(compact + "\n\n" + ns["COMPACT_DELIVERY"][intent])
    else:
        parts.append(personality + "\n" + ns["PROJECT_CHECKPOINTS"] + closing)
    if note:
        parts.append(note)
    return "\n".join(parts)


def score(family, replies, seconds):
    sims = [SequenceMatcher(None, a.lower(), b.lower()).ratio()
            for a, b in combinations(replies, 2)]
    row = {"distinct": len(set(replies)),
           "max_sim": round(max(sims), 2) if sims else 0,
           "mean_sim": round(sum(sims) / len(sims), 2) if sims else 0,
           "openings": len({" ".join(r.lower().split()[:3]) for r in replies}),
           "sir": sum(bool(SIR.search(r)) for r in replies),
           "offers": sum(bool(OFFER.search(r)) for r in replies),
           "words": round(sum(len(r.split()) for r in replies) / len(replies)),
           "max_s": round(max(seconds), 1)}
    if family == "recall":
        row["correct"] = sum(("heron" in r.lower() and "otter" in r.lower()
                              and not ANIMALS.search(r)) for r in replies)
    return row


def main():
    ns, params, personality, version = load_pilot()
    base = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    print("Pilot", json.dumps({"version": version, "samples": N, "arms": ARMS,
                               "preset_sampling": base}))
    for family, prompt in FAMILIES.items():
        label, _ = chat(ns["INTENT_PROMPT"], prompt,
                        {"num_ctx": base.get("num_ctx", 12228), "temperature": 0,
                         "num_predict": 32, "seed": 17}, ns["INTENT_SCHEMA"])
        intent = json.loads(label).get("intent")
        for arm in ARMS:
            options = {**base, **SAMPLING[arm]}
            replies, seconds = [], []
            for i in range(N):
                use_ledger = arm in LEDGER_ARMS and (
                    arm == "ledger" or (family != "recall" and intent != "urgent"))
                note = ledger_note(replies, arm != "ledger") if use_ledger else ""
                system = system_for(ns, params, personality, intent, family, note,
                                    arm in NO_OFFER_ARMS)
                reply, took = chat(system, prompt, options)
                replies.append(reply)
                seconds.append(took)
                if VERBOSE:
                    print(f"R|{family}|{arm}|{i + 1}| {reply}")
            row = score(family, replies, seconds)
            print(f"S|{family}|{intent}|{arm}| " + json.dumps(row))


main()
