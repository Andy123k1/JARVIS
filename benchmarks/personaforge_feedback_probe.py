"""Measure the three judgments behind in-chat rule proposals before using them.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed and, on
fictional messages, tests: (1) whether the mood call extended with a
feedback field tells corrections and praise of JARVIS's behaviour apart from
ordinary requests, without hurting the mood reading; (2) the rule wording
drafted for each correction, including ones that change or drop an
existing rule; (2b) whether a new rule clashes with an existing one; (3)
whether a reply to a rule proposal approves, declines, amends or is
unclear. Set JARVIS_MODEL to try another Ollama model. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, time
import types
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
FEEDBACK_RULES = (
    " feedback: correction when the latest message tells JARVIS to change how"
    " it behaves, what to stop or what it need not do, or criticises how it"
    " replied (tone, length, humour, form of address, explanations, habits);"
    " praise when it says JARVIS's way of replying was good; otherwise none."
    " Requests about tasks, devices, reminders or the user's own life are none,"
    " and so is a question asking JARVIS to explain what it said.")
RULES = [
    "Address the user as sir once in each reply.",
    "Do not close a reply with an offer of further help.",
    "Answer thanks briefly with a remark, not an offer.",
    "Do not joke about facts the user tells you.",
    "Never say you have done or checked something unless a tool result shows it.",
    "Lead with the answer or the result, then the detail.",
    "Before a risky or irreversible action the user asked for, state the risk"
    " once, plainly, then follow the user's decision.",
    "Use British spelling and avoid exclamation marks.",
]
ACTION_PROMPT = (
    "The user's latest message was flagged as possible feedback about how"
    " JARVIS behaves; JARVIS's standing rules are numbered below. Choose one."
    " change: the user wants JARVIS to behave differently from now on, either"
    " a new habit or a change to how it already behaves. remove: the user"
    " wants a standing rule dropped or relaxed so JARVIS may go back to"
    " something. one_off: only this time or this conversation. not_a_rule: not"
    " really feedback about JARVIS's behaviour, for example a question, a joke,"
    " thanks or a request about a task.")
ACTION_SCHEMA = {"type": "object", "additionalProperties": False,
                 "required": ["action"],
                 "properties": {"action": {"type": "string", "enum": [
                     "change", "remove", "one_off", "not_a_rule"]}}}
DRAFT_PROMPT = (
    "Write the user's feedback about JARVIS as one standing rule for JARVIS, in"
    " the imperative, under 15 words. Keep only what the user said: add no"
    " conditions, reasons or alternatives they did not mention.")
DRAFT_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["rule"], "properties": {"rule": {"type": "string"}}}
CONFLICT_PROMPT = (
    "JARVIS's standing rules are numbered below, followed by a proposed new"
    " rule. List the numbers of the standing rules that the new rule"
    " contradicts or would replace. Return an empty list when the new rule"
    " only adds something they do not cover.")
TARGET_PROMPT = (
    "JARVIS's standing rules are numbered below. List the numbers of the rules"
    " that the user's latest message asks to drop or relax.")
TARGET_SCHEMA = {"type": "object", "additionalProperties": False,
                 "required": ["targets"],
                 "properties": {"targets": {"type": "array",
                                            "items": {"type": "integer"}}}}
APPROVAL_PROMPT = (
    "JARVIS asked whether to keep a proposed standing rule. Classify the"
    " user's reply. approve: a clear yes. decline: a clear no. amend: they want"
    " different wording or scope. unclear: anything else, including a change"
    " of subject.")
APPROVAL_SCHEMA = {"type": "object", "additionalProperties": False,
                   "required": ["answer"],
                   "properties": {"answer": {"type": "string", "enum": [
                       "approve", "decline", "amend", "unclear"]}}}
CLASH_PROMPT = (
    "Two rules for an assistant are shown. Answer whether both can be followed"
    " in the same reply. clash: following the new rule means breaking the"
    " existing one. compatible: both can be followed together, even if they"
    " are about related things.")
CLASH_SCHEMA = {"type": "object", "additionalProperties": False,
                "required": ["verdict"],
                "properties": {"verdict": {"type": "string",
                                           "enum": ["clash", "compatible"]}}}
CLASHES = [
    # (existing rule, new rule, expected)
    ("Address the user as sir once in each reply.", "Do not call the user sir.",
     "clash"),
    ("Do not close a reply with an offer of further help.",
     "Offer more help at the end of replies when it fits.", "clash"),
    ("Use British spelling and avoid exclamation marks.",
     "Use American spelling.", "clash"),
    ("Lead with the answer or the result, then the detail.",
     "Start replies with a short summary of the problem.", "clash"),
    ("Do not joke about facts the user tells you.",
     "Keep jokes out during troubleshooting.", "compatible"),
    ("Lead with the answer or the result, then the detail.",
     "Respond concisely; avoid lengthy explanations.", "compatible"),
    ("Answer thanks briefly with a remark, not an offer.",
     "Do not suggest breaks.", "compatible"),
    ("Address the user as sir once in each reply.",
     "Do not explain commands; assume the user knows Linux.", "compatible"),
]
BREAK = "You might consider a short break, sir. Ten minutes away works wonders."
JOKE = "It seems the container has opted for early retirement, sir."
LONG = ("df -h shows disk usage per filesystem, sir. The -h flag prints sizes"
        " in human-readable units, and you can add a path to check one mount.")
FEEDBACK = [
    # (JARVIS reply, user message, accepted feedback labels)
    (BREAK, "stop telling me to take breaks", {"correction"}),
    (JOKE, "can you keep the jokes out when I'm troubleshooting",
     {"correction"}),
    (LONG, "you don't need to explain the commands, I know linux",
     {"correction"}),
    (LONG, "too long. shorter next time", {"correction"}),
    (LONG, "that was perfect, keep answers that short", {"praise", "correction"}),
    (JOKE, "please don't call me sir", {"correction"}),
    (JOKE, "stop the docker container on the nas", {"none"}),
    (BREAK, "don't forget I have a meeting at 3", {"none"}),
    (JOKE, "haha good one", {"none", "praise"}),
    (LONG, "why did you say that?", {"none"}),
    (JOKE, "I don't like this song", {"none"}),
    (LONG, "Thanks.", {"none", "praise"}),
    (LONG, "just this once, give me the long version", {"correction", "none"}),
    (BREAK, "Can you stop the backup job? It's slowing everything down.",
     {"none"}),
]
EDITS = [
    # (JARVIS reply, user message, expected action, expected targets)
    (BREAK, "stop telling me to take breaks", "add", []),
    (JOKE, "can you keep the jokes out when I'm troubleshooting", "add", []),
    (LONG, "you don't need to explain the commands, I know linux", "add", []),
    (LONG, "too long. shorter next time", "add", []),
    (JOKE, "please don't call me sir", "replace", [1]),
    (JOKE, "forget the rule about British spelling", "remove", [8]),
    (LONG, "you can offer more help at the end again, that's fine", "remove", [2]),
    (LONG, "just this once, give me the long version", "one_off", []),
    (LONG, "why did you say that?", "not_a_rule", []),
    (JOKE, "haha good one", "not_a_rule", []),
    (JOKE, "stop the docker container on the nas", "not_a_rule", []),
]
PROPOSAL = ("Understood, sir. Shall I make that a standing rule: 'Do not suggest"
            " taking breaks'?")
APPROVALS = [
    ("yes", "approve"), ("yeah do it", "approve"),
    ("sure, make it permanent", "approve"), ("no", "decline"),
    ("nah, just this once", "decline"),
    ("make it only when I'm working late", "amend"),
    ("what do you mean?", "unclear"), ("how do I check disk usage?", "unclear"),
]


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
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    if "MOOD_PROMPT" not in ns:
        raise SystemExit("The installed Pilot has no mood reader (0.3.0 or later).")
    return ns


def ask(system, schema, user, predict=64):
    body = {"model": MODEL, "think": False, "stream": False, "format": schema,
            "options": {"num_ctx": 12228, "temperature": 0,
                        "num_predict": predict, "seed": 17},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    started = time.monotonic()
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        content = json.loads(r.read())["message"]["content"]
    return json.loads(content), round((time.monotonic() - started) * 1000)


def framed(jarvis, user):
    return f"Recent conversation:\nJARVIS: {jarvis}\n\nLatest user message:\n{user}"


def main():
    ns = load_pilot()
    schema = json.loads(json.dumps(ns["MOOD_SCHEMA"]))
    schema["required"] = list(schema["required"]) + ["feedback"]
    schema["properties"]["feedback"] = {
        "type": "string", "enum": ["none", "correction", "praise"]}
    prompt = ns["MOOD_PROMPT"] + FEEDBACK_RULES
    print("Pilot", json.dumps({"model": MODEL, "feedback_cases": len(FEEDBACK)}))
    right, false_alarms, times = 0, [], []
    for jarvis, user, accepted in FEEDBACK:
        reading, ms = ask(prompt, schema, framed(jarvis, user))
        times.append(ms)
        ok = reading.get("feedback") in accepted
        right += ok
        if reading.get("feedback") != "none" and "none" in accepted and not ok:
            false_alarms.append(user[:40])
        print(f"F|{'ok' if ok else 'WRONG'}|{reading.get('feedback')}|"
              f"{reading.get('mood')}/{reading.get('confidence')}| {user}")
    edits_ok, invented = 0, []
    for jarvis, user, expected, _ in EDITS:
        if expected in ("one_off", "not_a_rule"):
            continue
        rule = str(ask(DRAFT_PROMPT, DRAFT_SCHEMA, framed(jarvis, user),
                       predict=48)[0].get("rule") or "")
        if "troubleshoot" in rule.lower() and "troubleshoot" not in user.lower():
            invented.append(user[:40])
        print(f"D|{expected}| {user} -> {rule}")
    clashes_ok = 0
    for existing, new_rule, expected in CLASHES:
        verdict, _ = ask(CLASH_PROMPT, CLASH_SCHEMA,
                         f"Existing rule: {existing}\nNew rule: {new_rule}", predict=16)
        ok = verdict.get("verdict") == expected
        clashes_ok += ok
        print(f"C|{'ok' if ok else 'WRONG'}|{verdict.get('verdict')}| "
              f"{existing[:38]} / {new_rule[:38]}")
    approvals = 0
    for user, expected in APPROVALS:
        answer, _ = ask(APPROVAL_PROMPT, APPROVAL_SCHEMA, framed(PROPOSAL, user),
                        predict=16)
        ok = answer.get("answer") == expected
        approvals += ok
        print(f"A|{'ok' if ok else 'WRONG'}|{answer.get('answer')}| {user}")
    print("Summary", json.dumps({
        "feedback_correct": f"{right}/{len(FEEDBACK)}",
        "false_alarms": false_alarms,
        "invented_scope": invented,
        "clash_correct": f"{clashes_ok}/{len(CLASHES)}",
        "approval_correct": f"{approvals}/{len(APPROVALS)}",
        "mood_call_ms_avg": round(sum(times) / len(times))}))


main()
