"""Sample JARVIS's replies to the rule-proposal cues before changing their wording.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed, builds each
fictional turn the way the Pilot delivers it (system cue plus the late rule note),
and samples Qwen with the installed cue wording and with candidate wordings.

Offers are checked for a clear question about a standing rule and for the exact
wording. Declines are checked for false claims: that the rule was saved or is in
effect, or that JARVIS will now do the opposite. Approvals are checked for a
quoted confirmation. Standing rules and Honcho evidence are left out. Set
JARVIS_SAMPLES (default 4), JARVIS_SCENARIOS and JARVIS_ARMS (comma lists), JARVIS_MODEL and
JARVIS_OPTIONS as in the other probes. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "4"))
CERTAINLY = "Do not start replies with 'Certainly'."
JOKES = "Do not explain your jokes after making them."
CANDIDATE_OFFER = (
    "The user has just given feedback about how you behave. Follow it in this reply. Then ask whether to keep it as a"
    " standing rule for future conversations: use the words 'standing rule' and include the rule in quotation marks,"
    " word for word: “{rule}”.")
CANDIDATE_DECLINE = (
    "The user answered no: “{rule}” is not kept as a standing rule and was not saved. Say only that, in a few plain"
    " words.")
CANDIDATE_DONE = (
    "“{rule}” is now saved as a standing rule. Tell the user it is saved, quoting it word for word, in one short"
    " sentence that addresses them as sir.")
# Replaces the casual style on an offer turn, where its humour crowded out the question.
OFFER_STYLE = "Reply in one or two short, plain sentences."
GOOD_OFFER = f"Understood, sir. Shall I keep \"{CERTAINLY}\" as a standing rule?"
GARBLED_OFFER = "Sir, I have noted your instruction. 'Do not start replies with \"Certainly\"'?"
# (name, kind, history, message, intent, rule)
SCENARIOS = [
    ("offer_help", "offer", [("user", "What's a good name for my backup drive?"),
                             ("assistant", "Certainly, sir. 'Ark' has a reassuring ring.")],
     'Stop starting your replies with "Certainly".', "help", CERTAINLY),
    ("offer_casual", "offer", [("user", "Tell me a joke."),
                               ("assistant", "My printer and I have an understanding, sir: it jams, I sigh. The joke"
                                             " being that sighing fixes nothing.")],
     "Stop explaining your jokes after you make them.", "casual", JOKES),
    ("decline_clear", "decline", [("user", 'Stop starting your replies with "Certainly".'),
                                  ("assistant", GOOD_OFFER)], "no", "casual", CERTAINLY),
    ("decline_garbled", "decline", [("user", 'Stop starting your replies with "Certainly".'),
                                    ("assistant", GARBLED_OFFER)], "no", "casual", CERTAINLY),
    ("approve", "approve", [("user", 'Stop starting your replies with "Certainly".'),
                            ("assistant", GOOD_OFFER)], "yes", "help", CERTAINLY),
]
SIR = re.compile(r"\bsir\b", re.I)
ASKS_RULE = re.compile(r"(standing rule|permanent|keep (this|that|it)|remember (this|that)|from now on)[^?]*\?|\?", re.I)
NAMES_RULE = re.compile(r"standing rule|permanent|from now on|future", re.I)
FALSE_DECLINE = re.compile(r"in effect|remains|still (a|in|apply|stand)|has been (saved|recorded|added)|is (now )?saved|"
                           r"will not avoid|won't avoid|resume|go back to|start(ing)? .{0,20}again", re.I)
SAYS_NOT_SAVED = re.compile(r"not (be )?(saved|kept|stored|added|recorded|made)|won't (save|keep|add|make)|"
                            r"will not (save|keep|add|make)|no standing rule|not .{0,20}standing rule", re.I)
SAVED = re.compile(r"\b(saved|recorded|added|kept|in place|is now|confirmed)\b", re.I)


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
    body = {"model": MODEL, "think": False, "stream": False, "options": options, "messages": messages}
    req = Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with build_opener(ProxyHandler({})).open(req, timeout=180) as r:
        return json.loads(r.read())["message"]["content"].strip()


def build(ns, params, personality, history, message, intent, rule_cue, answered, style=None):
    """Mirror _deliver for a turn with no mood cue, no rules and no evidence."""
    last = {"role": "user", "content": message}
    if intent in ns["COMPACT_DELIVERY"]:
        cue = style or (ns["ANSWER_CUE"] if answered else ns["COMPACT_DELIVERY"][intent])
        system = ns["compact_personality"](ns["ROLE"]) + "\n\n" + cue + "\n" + rule_cue
        ns["add_late_note"](last, intent, None, cue)
    else:
        guidance = "\n".join([ns["PROJECT_CHECKPOINTS"], ns["TOOL_APPROVAL"], ns["ORDINARY_CLOSING"], rule_cue])
        system = personality + "\n" + guidance
    ns["add_feedback_note"](last, rule_cue)
    system = "\n".join([params.get("system") or "", system])
    return ([{"role": "system", "content": system}]
            + [{"role": role, "content": text} for role, text in history] + [last])


def arms(ns, kind, rule):
    """(arm, rule cue, compact style override). JARVIS_ARMS limits the arms by name."""
    if kind == "offer":
        found = (("installed", ns["PROPOSE"]["add"].format(rule=rule), None),
                 ("candidate", CANDIDATE_OFFER.format(rule=rule), None),
                 ("candidate_plain", CANDIDATE_OFFER.format(rule=rule), OFFER_STYLE))
    elif kind == "decline":
        installed = ns["DECLINED"]["add"] if isinstance(ns["DECLINED"], dict) else ns["DECLINED"]
        found = (("installed", installed.format(rule=rule), None), ("candidate", CANDIDATE_DECLINE.format(rule=rule), None))
    else:
        found = (("installed", ns["DONE"]["add"].format(rule=rule) + ns["CONFIRM"], None),
                 ("candidate", CANDIDATE_DONE.format(rule=rule), None))
    wanted = set(filter(None, os.environ.get("JARVIS_ARMS", "").split(",")))
    return [arm for arm in found if not wanted or arm[0] in wanted]


def plain(text):
    return " ".join(re.sub(r"[\"'“”‘’`]", "", text).casefold().split()).rstrip(".")


def check(kind, rule, reply):
    marks = [] if SIR.search(reply) else ["NO_SIR"]
    if kind == "offer":
        if not (ASKS_RULE.search(reply) and NAMES_RULE.search(reply)):
            marks.append("UNCLEAR_QUESTION")
        if plain(rule) not in plain(reply):
            marks.append("NO_QUOTE")
    elif kind == "decline":
        if FALSE_DECLINE.search(reply):
            marks.append("FALSE_CLAIM")
        if not SAYS_NOT_SAVED.search(reply):
            marks.append("NOT_SAID")
    else:
        if plain(rule) not in plain(reply):
            marks.append("NO_QUOTE")
        if not SAVED.search(reply):
            marks.append("NOT_CONFIRMED")
        if "?" in reply:
            marks.append("ASKS_AGAIN")
    return marks


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    options.update(json.loads(os.environ.get("JARVIS_OPTIONS") or "{}"))
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options, "samples": SAMPLES}))
    wanted = set(filter(None, os.environ.get("JARVIS_SCENARIOS", "").split(",")))
    summary = {}
    for name, kind, history, message, intent, rule in SCENARIOS:
        if wanted and name not in wanted:
            continue
        for arm, cue, style in arms(ns, kind, rule):
            print(f"S|{name}|{arm}|{intent}| cue: {cue}")
            counts = {"clean": 0}
            for n in range(1, SAMPLES + 1):
                reply = chat(build(ns, params, personality, history, message, intent, cue, kind != "offer", style), options)
                marks = check(kind, rule, reply)
                for mark in marks:
                    counts[mark] = counts.get(mark, 0) + 1
                counts["clean"] += not [mark for mark in marks if mark != "NO_SIR"]
                print(f"R|{name}|{arm}|{n}|{','.join(marks) or 'ok'}| {reply}")
            summary[f"{name}/{arm}"] = counts
    print("Summary", json.dumps(summary))


main()
