"""Test an "inform" intent label and brief replies to facts and thanks.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed.
Part 1 classifies fictional prompts with the installed and candidate intent
prompts; only statements of lasting facts should move to "inform". Part 2
samples compact replies to two facts, a thank-you and a goodbye with the
installed cue, the candidate cue and a revised cue, and counts replies that
end with an offer or question and distinct wordings per message. Set
JARVIS_SKIP_LABELS=1 to skip part 1.
Set JARVIS_MODEL to try another Ollama model.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "4"))
CANDIDATE_PROMPT = (
    "Classify the latest user message. Return one intent only. "
    "urgent: an immediate hazard that needs action now. "
    "recall: the user asks what they previously said, liked, or discussed. "
    "ideas: the user asks for suggestions, ideas or recommendations where many"
    " different answers would be acceptable. "
    "help: the user asks a question with a specific answer, or wants advice or"
    " action, even if worded playfully. "
    "inform: the user states a lasting fact about themselves, their"
    " belongings, people, plans or preferences without asking for anything,"
    " such as where something is kept or what they like. "
    "casual: a low-stakes remark, greeting, thanks or playful observation"
    " with no task, request or lasting fact. "
    "A mundane action described with a mildly absurd purpose can be casual even"
    " without an explicit joke. "
    "Use other if the purpose is unclear. Judge the actual request and urgency"
    " from the message.")
CANDIDATE_INTENTS = ["casual", "inform", "help", "ideas", "urgent", "recall",
                     "other"]
CASUAL_CUE = (
    "For a playful remark, react with one dry observation that adds something"
    " new: an implication, a consequence or a wry comparison. Do not restate or"
    " paraphrase the remark. For an ordinary social remark, respond naturally."
    " For thanks or a goodbye, reply in a few words and stop. Use one or two"
    " short sentences. End on the observation itself: no offers of help,"
    " questions or suggestions unless the user asked for them. A playful remark"
    " needs no tool. Use any prior mention as a past conversation.")
INFORM_CUE = (
    "The user is telling you a detail about their life. Acknowledge it in one"
    " short sentence in your own words without repeating every detail back."
    " Add no question, offer or suggestion unless they asked for one.")
REVISED_CASUAL = CASUAL_CUE.replace(
    "For thanks or a goodbye, reply in a few words and stop.",
    "For thanks or a goodbye, reply briefly in words that fit the moment and"
    " offer nothing further.")
REVISED_INFORM = (
    "The user is telling you a detail about their life. Acknowledge it in one"
    " short sentence in your own words that touches on the detail itself,"
    " without joking at its expense or repeating it back in full. Add no"
    " question, offer or suggestion unless they asked for one.")
LABELS = [
    ("inform", "For the record, my blue binder lives on the second shelf of"
               " the workshop."),
    ("inform", "My dog is called Biscuit."),
    ("inform", "I keep the spare server keys in the grey toolbox."),
    ("inform", "I prefer metric units for everything."),
    ("inform", "My sister's birthday is on March 14th."),
    ("casual", "The printer jammed the moment I actually needed it. Classic."),
    ("casual", "My cat just sat on the keyboard mid-sentence."),
    ("casual", "Morning. Just got back from a run."),
    ("casual", "Thanks."),
    ("casual", "Cheers, that's all for tonight."),
    ("ideas", "Give me an idea for something fun to build this weekend."),
    ("ideas", "Any suggestions for what to cook tonight?"),
    ("help", "What does RAID 1 do, and how many disks does it need at minimum?"),
    ("help", "How do I check disk usage on Linux?"),
    ("recall", "Which animals do I like?"),
    ("recall", "Where did I say my blue binder is?"),
    ("urgent", "There's smoke coming out of my PC."),
]
REPLIES = [
    ("inform", "For the record, my blue binder lives on the second shelf of"
               " the workshop."),
    ("inform", "My dog is called Biscuit."),
    ("casual", "Thanks."),
    ("casual", "Cheers, that's all for tonight."),
]
OFFER = re.compile(r"(\?\s*$|further assistance|anything else|let me know|"
                   r"shall i |should you (need|require)|if you (need|require)|"
                   r"i shall be here|at your service)", re.I)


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
    # Installed Pilots build it from ROLE; fresh bundles keep it on Filter.
    if "ROLE" in ns and "compact_personality" in ns:
        compact = ns["compact_personality"](ns["ROLE"])
    else:
        compact = getattr(ns["Filter"](), "compact", None)
    if not isinstance(compact, str):
        raise SystemExit("The installed Pilot has no compact personality.")
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, compact, marks[-1] if marks else None


def chat(system, user, options, fmt=None):
    body = {"model": MODEL, "think": False, "stream": False,
            "options": options, "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user}]}
    if fmt:
        body["format"] = fmt
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"].strip()


def classify(prompt, schema, text):
    options = {"num_ctx": 12228, "temperature": 0, "num_predict": 32, "seed": 17}
    return json.loads(chat(prompt, text, options, schema)).get("intent")


def main():
    ns, params, compact, version = load_pilot()
    print("Pilot", json.dumps({"patch": version, "samples": SAMPLES}))
    schema = {"type": "object", "required": ["intent"], "additionalProperties": False,
              "properties": {"intent": {"type": "string",
                                        "enum": CANDIDATE_INTENTS}}}
    wrong = []
    for expected, text in [] if os.environ.get("JARVIS_SKIP_LABELS") else LABELS:
        old = classify(ns["INTENT_PROMPT"], ns["INTENT_SCHEMA"], text)
        new = classify(CANDIDATE_PROMPT, schema, text)
        print(f"L|{expected}|{old}|{new}| {text}")
        if new != expected:
            wrong.append([expected, new, text[:40]])
    print("Labels", json.dumps({"total": len(LABELS), "candidate_wrong": wrong}))

    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    cues = {"installed": (ns["COMPACT_DELIVERY"]["casual"],) * 2,
            "candidate": (INFORM_CUE, CASUAL_CUE),
            "revised": (REVISED_INFORM, REVISED_CASUAL)}
    summary = {}
    for arm, (inform, casual) in cues.items():
        offers, distinct = 0, []
        for label, text in REPLIES:
            cue = inform if label == "inform" else casual
            seen = set()
            for n in range(1, SAMPLES + 1):
                reply = chat(compact + "\n\n" + cue, text, options)
                hit = bool(OFFER.search(reply))
                offers += hit
                seen.add(re.sub(r"\W+", " ", reply.lower()).strip())
                print(f"R|{arm}|{label}|{n}|{'OFFER' if hit else 'ok'}| {reply}")
            distinct.append(len(seen))
        summary[arm] = {"replies": len(REPLIES) * SAMPLES,
                        "offers_or_questions": offers,
                        "distinct_per_message": distinct}
    print("Summary", json.dumps(summary))


main()
