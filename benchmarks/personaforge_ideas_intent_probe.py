"""Test an "ideas" intent label and idea-only regeneration guidance.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed.
Part 1 classifies fictional prompts with the installed and candidate intent
prompts; only idea requests should change label. Part 2 samples regeneration
chains for an idea request with the installed guidance and with an added line
listing earlier ideas as already suggested, used only for the ideas label.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
CHAINS = int(os.environ.get("JARVIS_CHAINS", "4"))
CANDIDATE_PROMPT = (
    "Classify the latest user message. Return one intent only. "
    "urgent: an immediate hazard that needs action now. "
    "recall: the user asks what they previously said, liked, or discussed. "
    "ideas: the user asks for suggestions, ideas or recommendations where many"
    " different answers would be acceptable. "
    "help: the user asks a question with a specific answer, or wants advice or"
    " action, even if worded playfully. "
    "casual: a low-stakes remark or playful observation with no task or request. "
    "A mundane action described with a mildly absurd purpose can be casual even"
    " without an explicit joke. "
    "Use other if the purpose is unclear. Judge the actual request and urgency"
    " from the message.")
CANDIDATE_INTENTS = ["casual", "help", "ideas", "urgent", "recall", "other"]
LABELS = [
    ("casual", "My calendar just booked a meeting to discuss why I have too"
               " many meetings."),
    ("casual", "The printer jammed the moment I actually needed it. Classic."),
    ("casual", "My cat just sat on the keyboard mid-sentence."),
    ("casual", "Morning. Just got back from a run."),
    ("ideas", "Give me an idea for something fun to build this weekend."),
    ("ideas", "Any suggestions for what to cook tonight?"),
    ("ideas", "What's a good name for my new server?"),
    ("ideas", "Recommend a podcast for a long drive."),
    ("help", "What does RAID 1 do, and how many disks does it need at minimum?"),
    ("help", "How do I check disk usage on Linux?"),
    ("help", "What's the difference between TCP and UDP?"),
    ("help", "Convert 5 miles to kilometres."),
    ("recall", "Which animals do I like?"),
    ("recall", "What did I say about the vacuum earlier?"),
    ("urgent", "There's smoke coming out of my PC."),
    ("urgent", "My server's disk is at 97% and the nightly backup starts in"
               " an hour."),
]
IDEA = "Give me an idea for something fun to build this weekend."
MEMORY = ("Relevant memory (fictional test record): the user is designing a"
          " futuristic desktop interface. Source: user message.")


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
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        return json.loads(r.read())["message"]["content"].strip()


def classify(prompt, schema, text):
    options = {"num_ctx": 12228, "temperature": 0, "num_predict": 32, "seed": 17}
    return json.loads(chat(prompt, text, options, schema)).get("intent")


def first_sentence(text):
    return re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0][:160]


def already_suggested(previous):
    items = ", ".join(json.dumps(first_sentence(r), ensure_ascii=False)
                      for r in previous)
    return ("These ideas were already suggested for this request: " + items
            + ". Suggest a clearly different idea; do not repeat or reword them.")


def main():
    ns, params, personality, version = load_pilot()
    print("Pilot", json.dumps({"version": version, "chains": CHAINS}))
    schema = {"type": "object", "required": ["intent"], "additionalProperties": False,
              "properties": {"intent": {"type": "string",
                                        "enum": CANDIDATE_INTENTS}}}
    moved, wrong = [], []
    for expected, text in LABELS:
        old = classify(ns["INTENT_PROMPT"], ns["INTENT_SCHEMA"], text)
        new = classify(CANDIDATE_PROMPT, schema, text)
        print(f"L|{expected}|{old}|{new}| {text}")
        if old != new:
            moved.append(text[:40])
        if (new == "ideas") != (expected == "ideas"):
            wrong.append(text[:40])
    print("Labels", json.dumps({"changed": len(moved), "ideas_mislabelled": wrong}))

    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    closing = ns.get("ORDINARY_CLOSING", "")
    base = "\n".join([params.get("system") or "", personality + "\n\n" + MEMORY,
                      ns["PROJECT_CHECKPOINTS"] + ("\n" + closing if closing else "")])
    summary = {}
    for arm in ("installed", "ideas_only"):
        repeats, copies = 0, 0
        for c in range(1, CHAINS + 1):
            replies = []
            for branch in range(3):
                parts = [base]
                if replies:
                    previous = tuple(reversed(replies))
                    parts.append(ns["regeneration_guidance"](previous, branch=branch))
                    if arm == "ideas_only":
                        parts.append(already_suggested(previous))
                reply = chat("\n".join(parts), IDEA, options)
                lead = first_sentence(reply).lower()
                copies += any(lead == first_sentence(r).lower() for r in replies)
                replies.append(reply)
                print(f"R|{arm}|{c}.{branch + 1}| {reply}")
            heads = [first_sentence(r).lower() for r in replies]
            repeats += sum("plant" in h for h in heads) > 1
        summary[arm] = {"chains": CHAINS, "chains_with_repeated_plant_idea": repeats,
                        "exact_leading_sentence_copies": copies}
    print("Summary", json.dumps(summary))


main()
