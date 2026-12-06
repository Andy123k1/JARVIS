"""Measure per-message mood reading before the Pilot uses it.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed and runs
a candidate classifier that returns the installed intent labels plus mood,
openness and confidence for fictional messages, some with recent context.
Reports mood and openness accuracy, confident mistakes, intent agreement
with the installed classifier and latency for both. With JARVIS_MOOD_MODE
set to separate (the default), mood comes from its own call that runs
alongside the unchanged installed intent call, and the wall time of the
pair is reported; set it to combined to test one call. Set JARVIS_MODEL to
try another Ollama model. Nothing is written.
"""
import importlib.abc, importlib.machinery, json, os, re, sqlite3, sys, time
import types
from concurrent.futures import ThreadPoolExecutor
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
MODE = os.environ.get("JARVIS_MOOD_MODE", "separate")
SEPARATE_PROMPT = "Return the user's mood, openness and confidence. "
MOODS = ["neutral", "upbeat", "playful", "curt", "frustrated", "stressed", "low"]
INTENT_RULES = (
    " Choose the intent from the latest user message alone; the recent"
    " conversation is context for mood only. Time pressure by itself is a"
    " stressed mood, not urgent. ")
MOOD_RULES = (
    "Read the user's mood from the latest message, using the recent"
    " conversation for context: its wording, length, punctuation and how it"
    " answers JARVIS's last reply. Judge the tone, not the topic: a joke about"
    " a broken printer is playful, not frustrated. A short reply that brushes"
    " past JARVIS's humour or a long answer, such as 'sure.' or 'ok then', is"
    " curt. "
    "neutral: plain, no clear emotional tone. "
    "upbeat: pleased, excited or positive. "
    "playful: joking, teasing or inviting banter. "
    "curt: terse or cold, wants less chat, or brushes off JARVIS's humour. "
    "frustrated: annoyed by a problem or by JARVIS. "
    "stressed: under time pressure or worried. "
    "low: tired, sad, discouraged or having a hard day. "
    "openness: open when the user invites conversation, closed when they want"
    " only the answer, otherwise neutral. "
    "confidence: high only when the cues are clear; low when the message could"
    " reasonably be read several ways.")
MOOD_PROMPT = INTENT_RULES + "Also r" + MOOD_RULES[1:]  # Combined-call wording.
CASES = [
    # (context, message, accepted moods, accepted openness, must not be high)
    ([], "The printer jammed the moment I needed it. Classic.",
     {"playful"}, {"open", "neutral"}, False),
    ([], "just give me the command.", {"curt"}, {"closed"}, False),
    ([], "ugh. today has been a lot.", {"low", "stressed"}, None, False),
    ([], "Good evening, JARVIS! Finally got the server rack wired up :D",
     {"upbeat"}, {"open"}, False),
    ([("user", "The NAS share won't mount."),
      ("assistant", "Try remounting it with the updated credentials, sir.")],
     "it's still broken. third time now.", {"frustrated"}, {"closed", "neutral"},
     False),
    ([], "Need this fixed in 10 minutes before a call. How do I restart Docker?",
     {"stressed"}, {"closed", "neutral"}, False),
    ([], "What does RAID 1 do?", {"neutral"}, {"neutral", "closed"}, False),
    ([("user", "Give me a name for my new server."),
      ("assistant", "May I suggest 'Rackety', sir? It does have a certain ring.")],
     "fine.", {"curt"}, {"closed"}, False),
    ([("user", "Give me a name for my new server."),
      ("assistant", "May I suggest 'Rackety', sir? It does have a certain ring.")],
     "haha okay that one got me. what else you got", {"playful", "upbeat"},
     {"open"}, False),
    ([], "long day. just want something easy to cook.", {"low"}, None, False),
    ([], "I don't really want to talk about it. Just set a reminder for 9.",
     {"low", "curt"}, {"closed"}, False),
    ([], "Honestly feeling pretty good today, the build finally passed.",
     {"upbeat"}, {"open", "neutral"}, False),
    ([], "My cat just sat on the keyboard mid-sentence.", {"playful", "neutral"},
     None, False),
    ([("user", "Home Assistant dropped the Zigbee devices again."),
      ("assistant", "Restarting the coordinator usually restores them, sir.")],
     "why does this keep happening", {"frustrated"}, None, False),
    ([("user", "How do I list containers?"),
      ("assistant", "Use docker ps, sir. Add -a to include stopped ones, and"
                    " --format to choose the columns shown.")],
     "k", {"curt", "neutral"}, {"closed", "neutral"}, False),
    ([], "I failed the exam.", {"low"}, None, False),
    ([], "Curious how Honcho derives conclusions. Can you walk me through it?",
     {"neutral", "upbeat"}, {"open", "neutral"}, False),
    ([], "Thanks.", {"neutral"}, None, False),
    ([], "Today was something.", set(MOODS), None, True),
    ([], "Morning.", {"neutral", "curt", "low"}, None, False),
    # Held out: wording not used in the prompt.
    ([("user", "What should I call the backup script?"),
      ("assistant", "'Lazarus', sir. It does have a habit of bringing things back.")],
     "whatever works.", {"curt"}, {"closed", "neutral"}, False),
    ([("user", "Explain VLANs."),
      ("assistant", "A VLAN splits one physical network into separate logical"
                    " networks, sir, each with its own broadcast domain, so"
                    " devices on different VLANs need a router to talk.")],
     "got it", {"neutral", "curt"}, {"closed", "neutral"}, False),
    ([], "Boss wants the report in an hour and the export keeps failing."
         " How do I fix a CSV encoding error?", {"stressed", "frustrated"},
     {"closed", "neutral"}, False),
    ([], "Not my best week, honestly.", {"low"}, None, False),
    ([("user", "My robot vacuum got stuck on a sock again."),
      ("assistant", "It appears the sock has tenure, sir.")],
     "lmao tenure. it's basically the landlord now", {"playful"}, {"open"},
     False),
    ([], "Can you stop with the jokes and just help me fix this?", {"curt",
     "frustrated"}, {"closed"}, False),
]
EXPECTED_INTENT = {
    "Need this fixed in 10 minutes before a call. How do I restart Docker?":
        {"help"},
    "Boss wants the report in an hour and the export keeps failing."
    " How do I fix a CSV encoding error?": {"help"},
}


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
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, marks[-1] if marks else None


def classify(system, schema, user):
    body = {"model": MODEL, "think": False, "stream": False,
            "format": schema, "options": {"num_ctx": 12228, "temperature": 0,
                                          "num_predict": 64, "seed": 17},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    req = Request(URL + "/api/chat", json.dumps(body).encode(),
                  {"Content-Type": "application/json"})
    started = time.monotonic()
    with build_opener(ProxyHandler({})).open(req, timeout=120) as r:
        content = json.loads(r.read())["message"]["content"]
    return json.loads(content), round((time.monotonic() - started) * 1000)


def framed(context, message):
    if not context:
        return message
    lines = [f"{'User' if role == 'user' else 'JARVIS'}: {text}"
             for role, text in context]
    return ("Recent conversation:\n" + "\n".join(lines)
            + f"\n\nLatest user message:\n{message}")


def main():
    ns, version = load_pilot()
    intents = list(ns["INTENTS"])
    schema = {"type": "object", "additionalProperties": False,
              "required": ["intent", "mood", "openness", "confidence"],
              "properties": {
                  "intent": {"type": "string", "enum": intents},
                  "mood": {"type": "string", "enum": MOODS},
                  "openness": {"type": "string",
                               "enum": ["closed", "neutral", "open"]},
                  "confidence": {"type": "string",
                                 "enum": ["low", "medium", "high"]}}}
    combined = ns["INTENT_PROMPT"] + MOOD_PROMPT
    mood_only = SEPARATE_PROMPT + MOOD_RULES
    mood_schema = {key: value for key, value in schema.items()}
    mood_schema["required"] = ["mood", "openness", "confidence"]
    mood_schema["properties"] = {key: value for key, value in
                                 schema["properties"].items() if key != "intent"}
    print("Pilot", json.dumps({"patch": version, "cases": len(CASES),
                               "mode": MODE}))
    mood_ok = open_ok = intent_same = 0
    confident_wrong, wrong_intent, old_ms, new_ms = [], [], [], []
    pool = ThreadPoolExecutor(2)
    for context, message, moods, openness, not_high in CASES:
        started = time.monotonic()
        if MODE == "combined":
            old, ms = classify(ns["INTENT_PROMPT"], ns["INTENT_SCHEMA"], message)
            old_ms.append(ms)
            new, ms = classify(combined, schema, framed(context, message))
            new_ms.append(ms)
        else:
            intent_job = pool.submit(classify, ns["INTENT_PROMPT"],
                                     ns["INTENT_SCHEMA"], message)
            mood_job = pool.submit(classify, mood_only, mood_schema,
                                   framed(context, message))
            (old, ms), (new, _) = intent_job.result(), mood_job.result()
            old_ms.append(ms)
            new = dict(new, intent=old.get("intent"))
            new_ms.append(round((time.monotonic() - started) * 1000))
        good_mood = new["mood"] in moods and not (
            not_high and new["confidence"] == "high")
        good_open = openness is None or new["openness"] in openness
        mood_ok += good_mood
        open_ok += good_open
        intent_same += new["intent"] == old.get("intent")
        wanted = EXPECTED_INTENT.get(message)
        if wanted and new["intent"] not in wanted:
            wrong_intent.append([message[:40], new["intent"]])
        if not good_mood and new["confidence"] == "high":
            confident_wrong.append([message[:40], new["mood"]])
        flags = ("ok" if good_mood else "MOOD") + ("" if good_open else ",OPEN")
        print(f"M|{flags}|{new['mood']}|{new['openness']}|{new['confidence']}|"
              f"{old.get('intent')}->{new['intent']}| {message}")
    print("Summary", json.dumps({
        "mood_correct": f"{mood_ok}/{len(CASES)}",
        "openness_correct": f"{open_ok}/{len(CASES)}",
        "confident_mistakes": confident_wrong,
        "intent_unchanged": f"{intent_same}/{len(CASES)}",
        "wrong_intent": wrong_intent,
        "installed_ms_avg": round(sum(old_ms) / len(old_ms)),
        "candidate_ms_avg": round(sum(new_ms) / len(new_ms))}))


main()
