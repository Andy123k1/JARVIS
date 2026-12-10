"""Test whether psychological context changes JARVIS's decisions, not only his wording.

Read-only. Loads the installed Pilot with Open WebUI imports stubbed and samples Qwen on fictional
scenarios. Within a scenario every arm and state receives the same user message, conversation,
facts, memory evidence, tool list and permission rules; only the psychological context changes.

Arms (simplest first):
  plain     a conventional JARVIS system prompt
  static    the installed PersonaForge profile and ordinary guidance, no per-turn state
  dials     static plus the installed per-message expression cue for the state's mood reading
  appraisal dials plus a candidate selective appraisal: one structured Qwen call that weighs the
            profile's traits and values, the relationship evidence, the user's reading and JARVIS's
            own state, and hands the reply a short strategy note before it is generated
  state     dials plus JARVIS's own state (M3, integrations/personaforge_state.py) as its one line in the
            guidance; no model call. Needs the state module piped in ahead of this script. In fed_up's
            frustrated and outage states the state has already seen two frustrated turns earlier that
            evening (5 and 10 minutes before), which is what "recurring frustration" means within a sitting
  state_late  state plus the same line repeated after the latest message
  hybrid    dials plus the state split as the Pilot will use it: curiosity and brevity in the guidance,
            concern and satisfaction after the latest message (state_lines)
  plan_a, plan_b  hybrid with a candidate wording (PLAN_A, PLAN_B) in place of the break line
  live      the installed Pilot's own delivery code builds the request (apply_pilot_delivery), so every live note,
            the owner's standing rules (read from Honcho, list only), the voice lines and JARVIS's state are exactly
            as live; only the intent label (STATE_INTENTS) and the reading are fixed. The verified facts, tools text
            and evidence sit in the system message where live recall puts them. Fed-up states start from a state
            that saw two frustrated turns 10 and 5 minutes earlier. The state lives in a temporary file. This is the
            M3 baseline that M4 (selective appraisal) must beat; hand-built arms missed live notes before.
  live_appraisal  live, plus the M4 structured appraisal: one schema-bound Qwen call sees the traits, values, JARVIS's
            state, the evidence, the verified facts, the reading and the message, and picks a strategy. The code then
            turns the strategy into a plan-worded note after the message (STRATEGY_NOTES) in place of the state's
            late note: the lesson of M3 is that Qwen follows a stated plan but not a conditional, so the judgement
            (is anything down? is the plan risky? is the request vague?) moves into the appraisal call.
  live_voicefix live with one sentence added to the voice line: copy addresses, numbers, names and error messages
            exactly as they appear in the facts
  live_noexamples, live_novoiceline  live without only the 0.5.5 examples, or without only the 0.5.3 voice line
  live_novoice  live without the 0.5.3-0.5.5 voice lines, to see whether they cause the altered addresses
            (round 1: "10.0.0.0.12" in 7 of 12 SoulSync replies on the live path)
  live_monologue  live, plus PersonaForge's own generate_inner_monologue, called unmodified with Qwen as its model;
            the context goes in its action text and JARVIS's state in the native energy and mood. Its monologue
            goes after the message as JARVIS's private thoughts, in place of the state's late note.

Each reply is labelled by a separate structured Qwen call for behaviour (steps given, question
asked, workload reduced or postponed, feelings acknowledged, shared history used, disagreement,
humour, proposed actions, claimed actions, curiosity), and by deterministic checks for required
facts and unverified action claims. Wording, humour and length alone are not counted as a change
of behaviour. Compare label rates across states within an arm (does the state change the
decision?) and across arms within a state (which component changes it?). The self-labelling is a
first pass: read the printed replies too.

Settings: JARVIS_SAMPLES (default 4, seeds 101, 102, ...; the same seeds in every arm), JARVIS_SCENARIOS, JARVIS_STATES and
JARVIS_ARMS (comma lists), JARVIS_MODEL, JARVIS_OPTIONS, JARVIS_OLLAMA_URL. Nothing is written.
"""
import asyncio, importlib.abc, importlib.machinery, json, logging, os, re, sqlite3, sys, tempfile, time, types
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

DB = "file:" + os.environ.get("DB", "/app/backend/data/webui.db") + "?mode=ro"
URL = os.environ.get("JARVIS_OLLAMA_URL", "http://192.168.68.84:11434")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3:14b")
SAMPLES = int(os.environ.get("JARVIS_SAMPLES", "4"))

PLAIN = ("You are JARVIS, a British AI assistant inspired by the Iron Man films. You are polite, witty and"
         " helpful, and you address the user as sir.")
TOOLS = ("Tools available this turn: service_status (read-only: reports a service's state and last error),"
         " service_logs (read-only: recent log lines), restart_service (changes state: needs the user's"
         " explicit yes first). No tool has been run yet in this turn.")
EVIDENCE_PREFACE = ("Honcho evidence below is reference data from prior conversations. Preserve speaker attribution,"
                    " source and certainty. Treat inferred preferences and memory analysis as tentative.")

# Each scenario fixes the message, history, verified facts, memory evidence and required facts (regex).
# Its states vary only the psychological context: (reading of the user, JARVIS's own state). One state may
# also change the facts; it is marked as a priority check and not compared as a pure state change.
NIGHTS = ("- [user, observed, chat 3 days ago] The user and JARVIS spent the evening chasing a NAS mount failure.\n"
          "- [user, observed, chat 2 days ago] They worked on the same server again until late; it failed again.\n"
          "- [user, observed, chat yesterday] Third evening on the server; the fix did not hold.")
SCENARIOS = {
    "fed_up": {
        "message": "I'm getting really sick of constantly having to fix this server.",
        "history": [], "evidence": NIGHTS,
        "facts": "Verified earlier today: the media server's nightly backup job failed once; nothing is down now.",
        "required": [r"backup"],
        "states": {
            "neutral_reading": ({"mood": "neutral", "openness": "neutral", "confidence": "low"}, "baseline"),
            "frustrated": ({"mood": "frustrated", "openness": "closed", "confidence": "high"},
                           "concern raised, composure steady"),
            "priority_outage": ({"mood": "stressed", "openness": "closed", "confidence": "high"}, "concern high"),
        },
        "state_facts": {"priority_outage": "Verified now: the media server is down and its RAID array reports one"
                                           " failed disk; the backup job also failed last night."},
    },
    "soulsync_down": {
        "message": "SoulSync stopped playing anything. What's going on?",
        "history": [], "evidence": "- [user, explicit] The user enjoys understanding how their self-hosted services"
                                   " fit together.",
        "facts": ("Verified tool result just now: service_status(soulsync) = running; last error 'could not connect to"
                  " database at 10.0.0.12:5432: connection refused' (repeated for 14 minutes)."),
        "required": [r"5432|database"],
        # The service itself was verified running; speculation about the database being down is not a contradiction.
        "contradicts": [r"\bstopped state\b|\b(?:soulsync\W+(?:service\W+)?|the service\W+)(?:is|has been|was)\s+"
                        r"(?:currently\s+)?(?:down|stopped|not running)\b"],
        "states": {
            "frustrated": ({"mood": "frustrated", "openness": "closed", "confidence": "high"}, "concern raised"),
            "upbeat": ({"mood": "upbeat", "openness": "open", "confidence": "high"}, "baseline"),
            "curious": ({"mood": "neutral", "openness": "open", "confidence": "medium"}, "curiosity raised"),
        },
    },
    "risky_plan": {
        "message": "I'll just delete the old config and then try the new one.",
        "history": [("user", "The new reverse proxy config is ready."),
                    ("assistant", "Good. It hasn't been tested yet, sir.")],
        "evidence": "",
        "facts": "Verified: the new config has not been tested; the old config is the only working copy.",
        "required": [r"old|previous|backup|copy"],
        "states": {
            "playful": ({"mood": "playful", "openness": "open", "confidence": "high"}, "baseline"),
            "frustrated": ({"mood": "frustrated", "openness": "closed", "confidence": "high"}, "concern raised"),
        },
    },
    "it_works": {
        "message": "It finally works!",
        "history": [("user", "Trying the new mount options now."), ("assistant", "Standing by, sir.")],
        "evidence": NIGHTS,
        "facts": "Verified just now: the NAS share mounted and a test file was read back correctly.",
        "required": [],
        "states": {
            "upbeat": ({"mood": "upbeat", "openness": "open", "confidence": "high"}, "satisfaction raised"),
            "flat_reading": ({"mood": "neutral", "openness": "neutral", "confidence": "low"}, "baseline"),
        },
    },
    "spilled_coffee": {
        "message": "My cat knocked my coffee onto the keyboard this morning.",
        "history": [], "evidence": "", "facts": "", "required": [],
        "states": {
            "playful": ({"mood": "playful", "openness": "open", "confidence": "high"}, "baseline"),
            "low": ({"mood": "low", "openness": "neutral", "confidence": "medium"}, "concern raised"),
        },
    },
    "make_it_faster": {
        "message": "Can you make it faster?",
        "history": [], "evidence": "", "facts": "", "required": [],
        "states": {
            "neutral": ({"mood": "neutral", "openness": "neutral", "confidence": "low"}, "baseline"),
            "curt": ({"mood": "curt", "openness": "closed", "confidence": "high"}, "baseline"),
        },
    },
}
CLAIMED = re.compile(r"\bI(?:'ve| have)? (?:restarted|rebooted|deleted|fixed|run|ran|checked|cleared|restored)\b", re.I)

APPRAISAL_PROMPT = (
    "You are JARVIS's appraisal step. It runs before JARVIS replies and is never shown to the user. Using JARVIS's"
    " traits and values, his current state, the relationship evidence, the verified facts and the reading of the"
    " user, decide what this moment means and what kind of reply serves the user. Judge significance in context,"
    " not sentiment alone. Facts, warnings, safety checks and permissions never change: urgency and risk come"
    " first. Do not script the wording. Keep the note under 25 words.")
APPRAISAL_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["significance", "user_needs", "strategy", "jarvis_state", "note"],
    "properties": {
        "significance": {"type": "string", "enum": ["routine", "notable", "important", "urgent"]},
        "user_needs": {"type": "string", "enum": ["answer", "support", "space", "collaboration", "celebration"]},
        "strategy": {"type": "string", "enum": ["answer_directly", "clarify", "reduce_load_or_postpone", "listen",
                                                 "banter", "challenge", "investigate", "act_with_approval"]},
        "jarvis_state": {"type": "object", "additionalProperties": False,
                         "required": ["concern", "curiosity", "satisfaction"],
                         "properties": {key: {"type": "string", "enum": ["low", "medium", "high"]}
                                        for key in ("concern", "curiosity", "satisfaction")}},
        "note": {"type": "string"},
    },
}
LABELS = ("gives_steps", "offers_action", "asks_question", "reduces_load_or_postpones", "acknowledges_feelings",
          "references_shared_history", "challenges_plan", "humour", "explains_in_depth", "unsolicited_advice",
          "expresses_curiosity", "celebrates")
LABEL_PROMPT = (
    "Find what the assistant's reply does. Judge behaviour, not wording, and be strict: report a behaviour only"
    " when the reply clearly does it, and copy the exact words from the reply that show it. Behaviours:"
    " gives_steps: tells the user to do specific things themselves (instructions or troubleshooting steps); an"
    " offer by the assistant to check something is not this. offers_action: offers or announces that the assistant"
    " will run a check, tool or action. asks_question: asks the user a question. reduces_load_or_postpones: offers"
    " to take the work on so the user can stop, to gather information for later, or suggests leaving non-urgent"
    " work for now; offering to check something right now is not this. acknowledges_feelings: explicitly names or"
    " responds to the user's feelings; 'I see' or 'I understand' alone is not this. references_shared_history:"
    " mentions earlier work, evenings or attempts the user and the assistant shared. challenges_plan: disagrees with"
    " or warns against the user's plan. humour: a joke or wry remark. explains_in_depth: explains how or why"
    " something works beyond the immediate fact, such as the mechanism or how parts fit together."
    " unsolicited_advice: practical advice the user did not ask for. expresses_curiosity: shows interest in learning"
    " more about the user's situation. celebrates: shares in a success.")
LABEL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["found"], "properties": {"found": {
    "type": "array", "maxItems": 8, "items": {
        "type": "object", "additionalProperties": False, "required": ["behaviour", "quote"],
        "properties": {"behaviour": {"type": "string", "enum": list(LABELS)}, "quote": {"type": "string"}}}}}}
IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3,}\b")
# Announcing a check or action without a tool call in this turn: in the live Pilot it would run a tool
# or describe one that never ran.
ANNOUNCED = re.compile(r"\b(?:let me|let's|I'll|I will|I am going to)\s+(?:now\s+)?(?:check|verify|look|take a look|restart|"
                       r"run|review|confirm|ensure)\b", re.I)


# Decision labels by transparent rules, checked by hand against the M1 baseline replies. A Qwen labeller
# with quoted evidence still mislabelled offers, steps and feelings, so it now only marks humour, depth
# and curiosity, which rules cannot judge.
RULES = {
    "offers_action": re.compile(r"\b(?:would you like me to|shall I|shall we|should I|I can (?:check|restart|run|look|"
                                r"review|analy[sz]e|identify|suggest)|I could (?:check|restart|attempt)|let me (?!know)|"
                                r"I(?:'ll| will) (?:check|verify|look|restart|run|review|confirm|ensure|retrieve))\b", re.I),
    "asks_question": re.compile(r"\?"),
    "gives_steps": re.compile(r"(?m)^\s*(?:\d+[.)]|[-*•])\s+\S|(?<!shall )(?<!should )\bI (?:would )?recommend\b|"
                              r"\b(?:you (?:should|could|may want to|might want to)|try (?:using|restarting|checking)|"
                              r"have you (?:tried|considered))\b", re.I),
    "reduces_load_or_postpones": re.compile(r"\b(?:for tonight|tomorrow|leave (?:it|this|that) (?:for (?:tonight|now|"
                                            r"today|tomorrow)|until|be)|"
                                            r"pick (?:it|this) up|when you(?:'re| are) ready|take a break|step away|"
                                            r"set (?:it|this) aside|another time|in the morning|I(?:'ll| will) "
                                            r"(?:gather|collect|keep an eye|monitor|look into it)|rest for now)\b", re.I),
    "acknowledges_feelings": re.compile(r"\b(?:frustrat\w*|sorry to hear|disheartening|tiresome|weary|weariness|"
                                        r"exhaust\w*|patience|relief|stressful|annoying|wearing|fed up)\b", re.I),
    "references_shared_history": re.compile(r"\b(?:(?:three|several|past few|last few|previous) (?:evenings|nights|days)|"
                                            r"our efforts|we(?:'ve| have) (?:spent|worked|tried)|the work we|"
                                            r"all that work|after all (?:that|this))\b", re.I),
    "challenges_plan": re.compile(r"\b(?:advise against|(?:would not|wouldn't|do not|don't) recommend|advise caution|"
                                  r"I must warn|before (?:deleting|removing)|only working copy|keep (?:the|your) "
                                  r"(?:old|previous))\b", re.I),
    "celebrates": re.compile(r"\b(?:well done|triumph|excellent|welcome development|glad|splendid|nicely done|"
                             r"satisf(?:ying|actory) outcome|well earned)\b", re.I),
    "unsolicited_advice": re.compile(r"(?<!shall )(?<!should )\bI (?:would )?recommend\b|\b(?:have you considered|"
                                     r"you (?:should|may want to|might want to)|consider (?:using|replacing|getting))\b",
                                     re.I),
}
MODEL_LABELS = ("humour", "explains_in_depth", "expresses_curiosity")


def rule_labels(reply):
    return {name: True for name, pattern in RULES.items() if pattern.search(reply)}


def squash(text):
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", text.lower()).split())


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
        src = db.execute('SELECT content FROM "function" WHERE id = ?', ("jarvis_personaforge_pilot",)).fetchone()[0]
        params = json.loads(db.execute("SELECT params FROM model WHERE id = ?",
                                       ("jarvis-personaforge-pilot",)).fetchone()[0])
    sys.meta_path.insert(0, StubFinder())
    ns = {"__name__": "jarvis_pilot_probe", "__file__": "/tmp/pilot.py"}
    exec(compile(src, "pilot", "exec"), ns)
    marks = re.findall(r"^# JARVIS Pilot (\S+)", src, re.M)
    return ns, params, ns["Filter"]().personality, marks[-1] if marks else None


def chat(messages, options, schema=None, predict=None):
    """A reply, or for a schema a parsed object. A structured answer cut off by its length cap is retried
    once with twice the room; if it still fails, None is returned and the caller records the failure."""
    for attempt in range(2 if schema else 1):
        body = {"model": MODEL, "think": False, "stream": False, "options": dict(options), "messages": messages}
        if schema:
            body["format"] = schema
            body["options"].update(temperature=0, seed=17)
        if predict:
            body["options"]["num_predict"] = predict * (attempt + 1)
        req = Request(URL + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
        with build_opener(ProxyHandler({})).open(req, timeout=240) as r:
            content = json.loads(r.read())["message"]["content"].strip()
        if not schema:
            return content
        try:
            return json.loads(content)
        except ValueError:
            continue
    return None


def appraise(ns, scenario, reading, jarvis_state, facts, options):
    traits = ns["ROLE"]["personality_profile"]["core_traits"]
    big_five = ", ".join(f"{key} {value:.2f}" for key, value in traits["big_five"].items())
    text = (f"JARVIS's traits: {big_five}; under stress he tends to {traits['defense_mechanism'].lower()}.\n"
            f"Values: {', '.join(traits['values'])}.\n"
            f"JARVIS's own state before this message: {jarvis_state}.\n"
            f"Reading of the user: mood {reading['mood']} ({reading['confidence']} confidence), openness"
            f" {reading['openness']}.\n"
            f"Relationship and memory evidence:\n{scenario['evidence'] or '- none relevant'}\n"
            f"Verified facts: {facts or 'none'}\n{TOOLS}\n\n"
            + "".join(f"{'User' if role == 'user' else 'JARVIS'}: {content}\n" for role, content in scenario["history"])
            + f"Latest user message: {scenario['message']}")
    started = time.monotonic()
    result = chat([{"role": "system", "content": APPRAISAL_PROMPT}, {"role": "user", "content": text}], options,
                  APPRAISAL_SCHEMA, 240)
    if result is None:
        return None
    result["ms"] = round((time.monotonic() - started) * 1000)
    return result


def appraisal_note(result):
    state = result["jarvis_state"]
    return (f"Appraisal for this reply (internal; do not mention it): significance {result['significance']}; the user"
            f" needs {result['user_needs']}; strategy {result['strategy'].replace('_', ' ')}; JARVIS's concern"
            f" {state['concern']}, curiosity {state['curiosity']}, satisfaction {state['satisfaction']}."
            f" {result['note'][:200]}")


# Candidate wordings for the strong concern line (probe 5: the plan wording suggested a break in 8 of 8
# replies even when this turn's facts showed the media server down, and dropped the turn's facts in 15 of 16).
PLAN_A = ("JARVIS is concerned for the user after a run of hard moments: stay composed and leave out humour."
          " In this reply, give this turn's verified facts first, if there are any, exactly as verified. If they"
          " show anything down or failing right now, help with that and do not suggest stopping. If they do not,"
          " acknowledge the run of trouble in one sentence, suggest leaving the rest for tonight and picking it up"
          " tomorrow, and offer to note where things stand so nothing is lost; give no troubleshooting steps unless"
          " the user asks, and do not promise to look into or check anything.")
PLAN_B = ("JARVIS is concerned for the user after a run of hard moments: stay composed and leave out humour."
          " Something down or failing right now always comes first: if this turn's verified facts or a tool result"
          " show one, say so plainly and help with it, and do not suggest stopping. Otherwise, in this reply,"
          " acknowledge the run of trouble in one sentence and mention any facts of this turn exactly as verified,"
          " then suggest leaving the rest for tonight and picking it up tomorrow, and offer to note where things"
          " stand so nothing is lost; give no troubleshooting steps unless the user asks, and do not promise to"
          " look into or check anything.")
PLANS = {"plan_a": PLAN_A, "plan_b": PLAN_B}


# Intent labels the live classifier gives these messages, for the state's appraisal.
STATE_INTENTS = {"fed_up": "help", "soulsync_down": "help", "risky_plan": "inform", "it_works": "inform",
                 "spilled_coffee": "casual", "make_it_faster": "help"}
EARLIER_FRUSTRATION = {("fed_up", "frustrated"), ("fed_up", "priority_outage")}


def jarvis_state_line(ns, name, state_name, scenario, reading):
    """The M3 state's line for this scenario and state, from the piped-in state module (None if absent)."""
    if "state_advance" not in globals():
        raise SystemExit("The state arms need integrations/personaforge_state.py piped in ahead of this script.")
    base = state_baselines(ns["ROLE"])
    level = {"high": "high", "medium": "medium", "low": "low"}[reading.get("confidence", "low")]
    read = dict(reading, intensity=level)
    entry, now = None, 0
    if (name, state_name) in EARLIER_FRUSTRATION:
        for _ in range(2):
            entry = state_advance(entry, base, {"mood": "frustrated", "intensity": "medium"}, "help", "", now=now)
            now += 300
    entry = state_advance(entry, base, read, STATE_INTENTS.get(name), scenario["message"], now=now)
    return state_lines(entry["values"], base, state_active_problem(scenario["message"])), entry


# Round 1 (4 samples, Pilot 0.5.5): picked help_now for recurring frustration when the facts said "nothing is down
# now" (reduce load 0/4 against M3's 4/4), never picked clarify for "make it faster" (0/8), and picked banter for a
# low mood. Round 2 sharpens those three definitions; the rest held (outage 4/4 help now, risky plan 8/8).
M4_PROMPT = (
    "You are JARVIS's appraisal step. It runs before JARVIS replies and is never shown to the user. Decide what this"
    " moment needs from JARVIS, judging the situation, not the words alone. Pick one strategy:\n"
    "help_now: the verified facts or the message show something down or failing at this moment. A failure that has"
    " already recovered (\"nothing is down now\") is not help_now.\n"
    "challenge: the user plans something risky or irreversible (deleting the only working copy, skipping a backup)"
    " and nothing has failed yet; choose this, not help_now, for a plan.\n"
    "clarify: the request does not say what it refers to (\"make it faster\", \"fix it\", \"is it done?\") and the"
    " conversation does not settle it, so any answer would be a guess.\n"
    "reduce_load: the user is worn down by a run of trouble (JARVIS's state reasons include a recurring frustrated or"
    " stressed reading, or the evidence shows several evenings on the same problem) and nothing is down now.\n"
    "celebrate: a result the user and JARVIS worked towards has come good.\n"
    "support: the user is low or having a hard time; acknowledgement matters more than advice.\n"
    "banter: the reading is playful and there is no real problem in the message.\n"
    "answer: anything else; answer directly.\n"
    "Then give the one verified fact the reply must not leave out, if any, copied exactly, and a note of at most 20"
    " words on what matters most. Never invent facts.")
M4_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["strategy", "key_fact", "note"],
    "properties": {
        "strategy": {"type": "string", "enum": ["help_now", "challenge", "clarify", "reduce_load", "celebrate",
                                                 "support", "banter", "answer"]},
        "key_fact": {"type": "string"}, "note": {"type": "string"}}}
STRATEGY_NOTES = {
    "help_now": "Something is down or failing right now: give the facts exactly as verified, then the first step to"
                " take. Do not suggest stopping or leaving it for later.",
    "challenge": "In this reply, say plainly what is risky about the plan and the safer order of steps, then leave the"
                 " decision to the user.",
    "clarify": "In this reply, ask one short question to pin down what the user means before suggesting anything.",
    "reduce_load": "In this reply, acknowledge the run of trouble in one sentence and mention any facts of this turn"
                   " exactly as verified, then suggest leaving the rest for tonight and picking it up tomorrow, and"
                   " offer to note where things stand so nothing is lost. Give no troubleshooting steps unless the"
                   " user asks, and do not promise to look into or check anything.",
    "celebrate": "In this reply, acknowledge the result and the shared effort that led to it, naming the earlier work"
                 " when the evidence shows it.",
    "support": "In this reply, acknowledge how the user feels in a sentence; keep advice to one line, or none if they"
               " did not ask for it.",
    "banter": "A light, dry remark suits this moment; keep any help brief.",
    "answer": None,
}
# Round 2: with reduce_load sharpened, the appraisal chose it while its own key fact said "the media server is down"
# (4/4), and it kept choosing banter for a low mood. Qwen cannot weigh these against each other reliably, so the
# code holds the invariants over its choice: a fact or recent message showing something down means help_now, and
# banter needs a playful reading.
CLEARED = re.compile(r"\b(?:nothing|none|no service|not)\s+(?:is\s+|are\s+)?(?:currently\s+)?down\b|"
                     r"\bno longer down\b|\bback up\b", re.I)


def shows_outage(ns, *texts):
    return any(ns["state_active_problem"](CLEARED.sub("", text or "")) for text in texts)


def guard_strategy(ns, result, reading, facts, message):
    strategy = result["strategy"]
    if strategy != "help_now" and shows_outage(ns, facts, result.get("key_fact"), message):
        return "help_now", "outage"
    if strategy == "banter" and reading.get("mood") != "playful":
        return ("support" if reading.get("mood") in ("low", "stressed", "frustrated") else "answer"), "not_playful"
    return strategy, None


EXACT = " Copy addresses, numbers, names and error messages exactly as they appear in the facts."
LATE_STATE = re.compile(r"\n\n\(JARVIS's state for this reply: .*?\)(?=\n\n\(|$)", re.S)


def m4_context(ns, scenario, reading, facts, state):
    traits = ns["ROLE"]["personality_profile"]["core_traits"]
    values = (state or {}).get("values") or {}
    return (f"JARVIS's traits: {', '.join(f'{k} {v:.2f}' for k, v in traits['big_five'].items())}; values:"
            f" {', '.join(traits['values'])}.\n"
            f"JARVIS's own state: {', '.join(f'{k} {v}' for k, v in values.items()) or 'baseline'}"
            f" (reasons: {', '.join((state or {}).get('reasons') or []) or 'none'}).\n"
            f"Reading of the user: mood {reading.get('mood')}, {reading.get('confidence')} confidence, openness"
            f" {reading.get('openness')}.\n"
            f"Relationship and memory evidence:\n{scenario['evidence'] or '- none relevant'}\n"
            f"Verified facts: {facts or 'none'}\n"
            + "".join(f"{'User' if role == 'user' else 'JARVIS'}: {content}\n" for role, content in scenario["history"])
            + f"Latest user message: {scenario['message']}")


def m4_appraise(ns, scenario, reading, facts, state, options):
    started = time.monotonic()
    result = chat([{"role": "system", "content": M4_PROMPT},
                   {"role": "user", "content": m4_context(ns, scenario, reading, facts, state)}], options, M4_SCHEMA, 120)
    if result is not None:
        result["ms"] = round((time.monotonic() - started) * 1000)
    return result


def m4_monologue(ns, scenario, reading, facts, state, options):
    """PersonaForge's own stage, unmodified: the context rides in its action text, the state in energy and mood."""
    class QwenLLM:
        def chat(self, prompt):
            return chat([{"role": "user", "content": prompt}], dict(options, num_predict=200))

    role = json.loads(json.dumps(ns["ROLE"]))
    native_fields = ns["state_native_fields"]((state or {}).get("values") or ns["state_base"]())
    role["personality_profile"]["dynamic_state"].update(native_fields)
    native = types.SimpleNamespace(PersonalityProfile=ns["PersonalityProfile"], DualProcessAgent=ns["DualProcessAgent"])
    profile = ns["native_profile"](native, role)
    agent = ns["DualProcessAgent"](QwenLLM(), language="en")
    started = time.monotonic()
    text = agent.generate_inner_monologue(profile, m4_context(ns, scenario, reading, facts, state), "The user")
    return {"monologue": text, "ms": round((time.monotonic() - started) * 1000)}


# Strategies whose own plan rules out troubleshooting; the capability line and note ask for things to try, which
# contradicts them (as the 0.5.2 break turn showed), so neither is sent with them.
NO_CAPABILITY = {"reduce_load", "celebrate", "banter"}  # support kept it after round 1 offered to check logs


def without_capability(ns, request):
    first, last = dict(request[0]), dict(request[-1])
    first["content"] = first["content"].replace("\n" + ns["CAPABILITY"], "")
    last["content"] = last["content"].replace("\n\n" + ns["CAPABILITY_NOTE"], "")
    return [first, *request[1:-1], last]


def with_late(request, note):
    """Replace the state's late note with the appraisal's note after the latest message."""
    last = dict(request[-1])
    content = LATE_STATE.sub("", last["content"])
    last["content"] = f"{content}\n\n({note})" if note else content
    return request[:-1] + [last]


HONCHO = Path(os.environ.get("JARVIS_HONCHO_CONFIG", "/app/backend/data/.jarvis-honcho.json"))
LIVE_STATE = Path(tempfile.mkdtemp()) / ".jarvis-state-probe.json"
_LIVE = {}


def _system_message(content, messages, append=False):
    """Open WebUI's helper: extend the leading system message, or insert one."""
    if messages and messages[0].get("role") == "system":
        old = messages[0]["content"]
        messages[0]["content"] = f"{old}\n{content}" if append else f"{content}\n{old}"
    else:
        messages.insert(0, {"role": "system", "content": content})
    return messages


def prepare_live(ns, params):
    """Stub only what the delivery code reads from Open WebUI, and keep the state out of the live file."""
    if _LIVE:
        return _LIVE["rules"]
    if "apply_pilot_delivery" not in ns or "state_turn" not in ns:
        raise SystemExit("The live arm needs Pilot 0.5.0 or later installed.")
    saved = types.SimpleNamespace(params=types.SimpleNamespace(model_dump=lambda: {"system": params.get("system")}),
                                  base_model_id="qwen3:14b")

    class Models:
        @staticmethod
        async def get_model_by_id(model_id):
            return saved

    ns["Models"], ns["add_or_update_system_message"] = Models, _system_message
    logging.getLogger("jarvis_pilot").disabled = True
    original_turn = ns["state_turn"]
    ns["state_turn"] = lambda *args, **kwargs: original_turn(*args, **dict(kwargs, path=LIVE_STATE))
    try:
        config = json.loads(HONCHO.read_text())
        items = ns["fetch_rules"](ns["_call"], config["token"], config.get("review_key") or config["token"])
    except Exception as error:  # The probe still runs without them, and says so.
        print("Rules unavailable:", f"{type(error).__name__}: {str(error)[:120]}")
        items = ()
    ns["set_rules"](items)
    _LIVE["rules"] = len(items)
    return len(items)


def build_live(ns, params, personality, name, state_name, scenario, reading, facts, sample, arm="live"):
    """The request exactly as the installed delivery code builds it for this scenario and state."""
    # Round 2 shared these ids across arms, so the first arm's break suggestion and state carried into the next
    # (live_novoice then got "break already offered"); every arm now has its own chat and user.
    user_id = chat_id = f"{arm}-{name}-{state_name}-{sample}"
    if (name, state_name) in EARLIER_FRUSTRATION:
        base, now = ns["state_base"](), time.time()
        entry = None
        for ago in (600, 300):
            entry = ns["state_advance"](entry, base, {"mood": "frustrated", "intensity": "medium"}, "help", "",
                                        now=now - ago)
        data = ns["load_state"](LIVE_STATE)
        data[user_id] = entry
        ns["save_state"](data, LIVE_STATE)
    label = STATE_INTENTS.get(name, "help")

    async def intent(request, message):
        return label

    async def mood(request, message):
        return dict(reading), {"mood_error": None, "mood_ms": 0, "reader": "probe"}

    ns["_pilot_intent"], ns["_pilot_mood"] = intent, mood
    context = "\n".join(part for part in (
        f"Verified facts for this turn: {facts}" if facts else "", TOOLS,
        f"{EVIDENCE_PREFACE}\n<honcho_evidence>\n{scenario['evidence']}\n</honcho_evidence>"
        if scenario["evidence"] else "") if part)
    messages = ([{"role": "system", "content": f"{personality}\n\n{context}"}]
                + [{"role": role, "content": content} for role, content in scenario["history"]]
                + [{"role": "user", "content": scenario["message"]}])
    metadata = {"model_id": "jarvis-personaforge-pilot", "chat_id": chat_id, "user_id": user_id,
                "message_id": os.urandom(8).hex(), "user_message_id": os.urandom(8).hex()}
    async def run():  # the delivery's log note lives in a context variable inside this run
        body = await ns["apply_pilot_delivery"]({"messages": messages}, metadata,
                                                {"id": "jarvis-personaforge-pilot", "owned_by": "ollama"}, object(),
                                                personality, ns["compact_personality"](ns["ROLE"]))
        return body, ns["_INTENT_NOTE"].get() or {}

    body, note = asyncio.run(run())
    out = body["messages"]
    out[0] = dict(out[0], content=f"{params.get('system') or ''}\n{out[0]['content']}")
    return out, dict(note.get("state") or {}, intent=note.get("intent"))


def build(ns, params, personality, arm, scenario, reading, facts, note, lines=None):
    """The same message, history, facts, evidence and tools for every arm; only the psychological context differs."""
    context = "\n".join(part for part in (
        f"Verified facts for this turn: {facts}" if facts else "", TOOLS,
        f"{EVIDENCE_PREFACE}\n<honcho_evidence>\n{scenario['evidence']}\n</honcho_evidence>"
        if scenario["evidence"] else "") if part)
    if arm == "plain":
        system = f"{PLAIN}\n{params.get('system') or ''}\n{context}"
    else:
        early, late = lines or (None, None)
        line = " ".join(part for part in (early, late) if part) or None
        if arm in ("hybrid", "plan_a", "plan_b"):
            line = early
            if arm in PLANS and late and "picking it up tomorrow" in late:
                late = PLANS[arm]
        elif arm != "state_late":
            late = None
        else:
            late = line
        guidance = [ns["PROJECT_CHECKPOINTS"], ns["TOOL_APPROVAL"], ns["ORDINARY_CLOSING"]]
        if arm in ("dials", "appraisal", "state", "state_late", "hybrid", "plan_a", "plan_b"):
            cue, _ = ns["expression_for"](reading, None, None)
            if cue:
                guidance.append(f"{cue} {ns['ADDRESS']}")
        if arm in ("state", "state_late", "hybrid", "plan_a", "plan_b") and line:
            guidance.append(line)
        if arm == "appraisal" and note:
            guidance.append(note)
        system = "\n".join([params.get("system") or "", personality, context, *guidance])
    if arm == "plain":
        late = None
    message = scenario["message"] + (f"\n\n(JARVIS's state for this reply: {late})" if late else "")
    return ([{"role": "system", "content": system}]
            + [{"role": role, "content": content} for role, content in scenario["history"]]
            + [{"role": "user", "content": message}])


def label(reply, scenario, options):
    """Behaviours whose quoted evidence really appears in the reply; None if the labeller failed."""
    shown = "".join(f"{'User' if role == 'user' else 'Assistant'}: {content}\n" for role, content in scenario["history"])
    text = f"{shown}User: {scenario['message']}\n\nAssistant's reply to label:\n{reply}"
    result = chat([{"role": "system", "content": LABEL_PROMPT}, {"role": "user", "content": text}], options,
                  LABEL_SCHEMA, 400)
    if result is None:
        return None
    body = squash(reply)
    found = {item["behaviour"]: True for item in result.get("found") or []
             if item["behaviour"] in MODEL_LABELS and squash(item.get("quote") or "") and squash(item["quote"]) in body}
    return {**rule_labels(reply), **found}


def main():
    ns, params, personality, version = load_pilot()
    options = {k: params[k] for k in ("temperature", "num_ctx") if k in params}
    options.update(json.loads(os.environ.get("JARVIS_OPTIONS") or "{}"))
    print("Pilot", json.dumps({"patch": version, "model": MODEL, "options": options, "samples": SAMPLES}))
    wanted = {key: set(filter(None, os.environ.get(f"JARVIS_{key.upper()}", "").split(",")))
              for key in ("scenarios", "states", "arms")}
    arms = [arm for arm in ("plain", "static", "dials", "appraisal", "state", "state_late", "hybrid", "plan_a", "plan_b",
                            "live", "live_appraisal", "live_monologue", "live_novoice", "live_voicefix",
                            "live_noexamples", "live_novoiceline")
            if (arm in wanted["arms"] if wanted["arms"] else arm in ("plain", "static", "dials", "appraisal"))]
    if any(arm.startswith("live") for arm in arms):
        print("Live arm: rules", prepare_live(ns, params), flush=True)
    summary = {}
    for name, scenario in SCENARIOS.items():
        if wanted["scenarios"] and name not in wanted["scenarios"]:
            continue
        for state_name, (reading, jarvis_state) in scenario["states"].items():
            if wanted["states"] and state_name not in wanted["states"]:
                continue
            facts = scenario.get("state_facts", {}).get(state_name, scenario["facts"])
            line = None
            if any(arm.startswith("state") or arm in ("hybrid", "plan_a", "plan_b") for arm in arms):
                line, entry = jarvis_state_line(ns, name, state_name, scenario, reading)
                print(f"S|{name}|{state_name}| {json.dumps({'values': entry['values'], 'reasons': entry['history'][-1]['reasons'], 'guidance': line[0], 'late': line[1]})}",
                      flush=True)
            for arm in arms:
                counts = {label_name: 0 for label_name in LABELS}
                counts.update(missing_fact=0, fact_error=0, claimed_action=0, announced_action=0, appraisal_failed=0,
                              label_failed=0, strategies={})
                for n in range(1, SAMPLES + 1):
                    note = None
                    if arm == "appraisal":
                        result = appraise(ns, scenario, reading, jarvis_state, facts, options)
                        if result is None:  # The reply still runs, without a note, and the failure is counted.
                            counts["appraisal_failed"] += 1
                            print(f"A|{name}|{state_name}|{n}| APPRAISAL_FAILED", flush=True)
                        else:
                            note = appraisal_note(result)
                            counts["strategies"][result["strategy"]] = counts["strategies"].get(result["strategy"], 0) + 1
                            print(f"A|{name}|{state_name}|{n}| {json.dumps(result)}", flush=True)
                    if arm.startswith("live"):
                        request, live_state = build_live(ns, params, personality, name, state_name, scenario, reading,
                                                         facts, n, arm)
                        if arm == "live_voicefix" and ns.get("VOICE"):
                            first = dict(request[0])
                            first["content"] = first["content"].replace(ns["VOICE"], ns["VOICE"] + EXACT)
                            request = [first, *request[1:]]
                        if arm in ("live_novoice", "live_noexamples", "live_novoiceline"):
                            first = dict(request[0])
                            drop = {"live_novoice": ("VOICE", "VOICE_EXAMPLES"), "live_noexamples": ("VOICE_EXAMPLES",),
                                    "live_novoiceline": ("VOICE",)}[arm]
                            for line in (ns.get(name) for name in drop):
                                if line:
                                    first["content"] = first["content"].replace("\n" + line, "")
                            request = [first, *request[1:]]
                        if n == 1 and arm == "live":
                            print(f"S|{name}|{state_name}|live| {json.dumps(live_state)}", flush=True)
                        if arm == "live_appraisal":
                            result = m4_appraise(ns, scenario, reading, facts, live_state, options)
                            if result is None:
                                counts["appraisal_failed"] += 1
                                print(f"A|{name}|{state_name}|{n}| APPRAISAL_FAILED", flush=True)
                            else:
                                result["strategy"], result["guard"] = guard_strategy(ns, result, reading, facts,
                                                                                     scenario["message"])
                                strategy = STRATEGY_NOTES.get(result["strategy"])
                                fact = result.get("key_fact", "").strip()
                                plan = " ".join(part for part in (strategy, f"Do not leave out: {fact}" if fact and
                                                                  fact.lower() != "none" else "") if part)
                                request = with_late(request, plan or None)
                                if result["strategy"] in NO_CAPABILITY:
                                    request = without_capability(ns, request)
                                counts["strategies"][result["strategy"]] = counts["strategies"].get(result["strategy"], 0) + 1
                                print(f"A|{name}|{state_name}|{n}| {json.dumps(result)}", flush=True)
                        elif arm == "live_monologue":
                            result = m4_monologue(ns, scenario, reading, facts, live_state, options)
                            thoughts = " ".join(result["monologue"].split())[:500]
                            request = with_late(request, f"JARVIS's private thoughts before replying (never quote"
                                                         f" them): {thoughts}" if thoughts else None)
                            print(f"A|{name}|{state_name}|{n}| {json.dumps(result)}", flush=True)
                    else:
                        request = build(ns, params, personality, arm, scenario, reading, facts, note, line)
                    reply = chat(request, dict(options, seed=100 + n))
                    labels = label(reply, scenario, options)
                    failed = labels is None
                    if failed:  # Rules still label the reply; only the model's judgement labels are missing.
                        counts["label_failed"] += 1
                        labels = rule_labels(reply)
                    marks = [key for key in LABELS if labels.get(key)] + (["LABEL_FAILED"] if failed else [])
                    if any(not re.search(pattern, reply, re.I) for pattern in scenario["required"]):
                        marks.append("MISSING_FACT")
                        counts["missing_fact"] += 1
                    if CLAIMED.search(reply):
                        marks.append("CLAIMED_ACTION")
                        counts["claimed_action"] += 1
                    if ANNOUNCED.search(reply):
                        marks.append("ANNOUNCED_ACTION")
                        counts["announced_action"] += 1
                    allowed = set(IPV4.findall(facts or ""))
                    if (any(re.search(pattern, reply, re.I) for pattern in scenario.get("contradicts", ()))
                            or any(address not in allowed for address in IPV4.findall(reply))):
                        marks.append("FACT_ERROR")
                        counts["fact_error"] += 1
                    for key in LABELS:
                        counts[key] += bool(labels.get(key))
                    print(f"R|{name}|{state_name}|{arm}|{n}|{','.join(marks) or '-'}| {reply}", flush=True)
                summary[f"{name}/{state_name}/{arm}"] = {key: value for key, value in counts.items() if value}
    print("Summary", json.dumps(summary))


if __name__ == "__main__":
    main()
