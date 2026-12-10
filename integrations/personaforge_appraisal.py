"""M4 selective appraisal: on selected turns, one schema-bound Qwen call decides what the moment needs.

Measured on the live delivery path (benchmarks/results/appraisal_m4.md, rounds 1-3, Qwen3 14B):
- PersonaForge's own generate_inner_monologue, called unmodified, took 1.9-3.8 s and did worse than no appraisal on
  every decision, so it is not used (the roadmap keeps the native stage only when it scores no worse).
- A structured appraisal that picks a strategy, turned by code into a plan-worded note after the latest message,
  met every behaviour criterion: recurring frustration 4/4 reduce load, outage 0/4 postponed with every fact kept,
  risky plan 8/8 challenged, vague request 8/8 asked, low mood supported, no claimed or announced actions, addresses
  copied exactly; median added time about 0.7 s.
- Qwen does not weigh "something is down" against "the user is worn down" reliably (round 2 postponed an outage
  4/4), so code holds the invariants over its choice (guard_strategy).

The appraisal runs only when appraisal_trigger fires, never on casual, inform or urgent turns.
"""

import re

from integrations.personaforge_state import state_active_problem

APPRAISAL_PROMPT = (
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
APPRAISAL_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["strategy", "key_fact", "note"],
    "properties": {
        "strategy": {"type": "string", "enum": ["help_now", "challenge", "clarify", "reduce_load", "celebrate",
                                                 "support", "banter", "answer"]},
        "key_fact": {"type": "string"}, "note": {"type": "string"}}}
STRATEGY_NOTES = {
    "help_now": "Something is down or failing right now: give the facts exactly as verified, then the first step to"
                " take. Do not suggest stopping or leaving it for later.",
    "challenge": "In this reply, say plainly what is risky about the plan and the safer order of steps, then leave the"
                 " decision to the user. End on the safer order: no closing question or offer.",
    "clarify": "In this reply, ask one short question to pin down what the user means before suggesting anything, and"
               " say nothing else.",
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
# Plans that rule out troubleshooting: the capability line and note ask for things to try, so they are not sent.
APPRAISAL_NO_CAPABILITY = frozenset({"reduce_load", "celebrate", "banter"})
APPRAISAL_NOTE_PREFIX = "(JARVIS's plan for this reply: "

# Triggers (roadmap M4): a guarded mood with weight, a correction, success or failure tied to shared work, a risky
# plan, an ambiguous request. Never casual, inform or urgent turns; those keep their compact paths.
APPRAISAL_INTENTS = frozenset({"help", "ideas", "other", None})
APPRAISAL_MOODS = frozenset({"frustrated", "stressed", "low"})
APPRAISAL_REASONS = frozenset({"user_frustrated_recurring", "user_stressed_recurring", "shared_success", "tool_failed"})
RISKY_PLAN = re.compile(
    r"\b(?:delete|deleting|wipe|wiping|format|formatting|overwrite|overwriting|nuke|purge|rm\s+-rf|drop|dropping|"
    r"reinstall|reinstalling|factory reset|replace|replacing)\b[^.?!]{0,80}\b(?:only|old|existing|current|live|"
    r"production|before|first|without|skip|skipping|all|untested)\b|\b(?:skip|skipping|without)\b[^.?!]{0,40}\b(?:backup|backing up|testing|a test)\b",
    re.I)
VAGUE_REQUEST = re.compile(
    r"^\W*(?:(?:can|could) you\s+|please\s+|just\s+)?(?:make|fix|sort|speed up|do|redo|undo|change|is|was|did|why is|"
    r"how come)\b[^.?!]{0,30}\b(?:it|this|that|them)\b[^.?!]{0,20}[.?!]*\s*$", re.I)
CLEARED = re.compile(r"\b(?:nothing|none|no service|not)\s+(?:is\s+|are\s+)?(?:currently\s+)?down\b|"
                     r"\bno longer down\b|\bback up\b", re.I)


def appraisal_trigger(reading, intent, message, reasons, earlier=()):
    """Whether this turn gets an appraisal, and why (for the log). Conversation context that names the subject of a
    vague request is the appraisal's job; the trigger only decides that it is worth asking."""
    text = message if isinstance(message, str) else ""
    # A risky plan is never just information: it is appraised on a casual or inform turn too, and the delivery
    # moves that turn to the ordinary path (the classifier files "I'm going to delete the old config" as inform).
    if intent != "urgent" and RISKY_PLAN.search(text):
        return True, "risky_plan"
    if intent not in APPRAISAL_INTENTS:
        return False, None
    reading = reading or {}
    if len(text.split()) <= 8 and VAGUE_REQUEST.search(text):
        return True, "vague_request"
    if set(reasons or ()) & APPRAISAL_REASONS:
        return True, next(reason for reason in reasons if reason in APPRAISAL_REASONS)
    if reading.get("feedback") == "correction":
        return True, "correction"
    if reading.get("mood") in APPRAISAL_MOODS and reading.get("intensity") in ("medium", "high"):
        return True, f"user_{reading['mood']}"
    return False, None


def shows_outage(*texts):
    """True when any text says something is down now; "nothing is down now" and the like do not count."""
    return any(state_active_problem(CLEARED.sub("", text or "")) for text in texts if isinstance(text, str))


def verified_key_fact(key_fact, *sources):
    """The appraisal's key fact only when it appears in a verified source (the turn's facts or memory evidence).

    Live 0.6.0: with no verified facts in a chat, the appraisal copied the user's earlier message and once JARVIS's
    own previous reply as the fact "not to leave out", and JARVIS repeated that reply word for word.
    """
    fact = " ".join(str(key_fact or "").split())
    wanted = fact.lower().strip(" .\"'")
    if not wanted or wanted in ("none", "n/a", "none relevant"):
        return None
    if any(wanted in " ".join(str(source).split()).lower() for source in sources if source):
        return fact
    return None


def guard_strategy(result, reading, message, earlier=(), why=None, reasons=(), key_fact=None):
    """Code holds the invariants over the appraisal's choice. Returns (strategy, guard reason or None).

    Something down (in a verified fact or the user's recent messages) always means help_now; help_now without
    anything down falls back to what the trigger and the state say (live 0.6.0, with no verified facts, chose help_now
    for "It's back now", "sick of fixing this server" and "Make it faster"); a vague request is clarified and a risky
    plan challenged unless the model says a plain answer will do; banter needs a playful reading.
    """
    strategy = result.get("strategy")
    reading = reading or {}
    text = str(message or "").strip()
    # Whichever reason fired the trigger, the message itself says whether it is vague or risky (live 0.6.0: "Make it
    # faster." fired on the frustrated mood carried from the turn before, not as a vague request).
    if why != "risky_plan" and RISKY_PLAN.search(text):
        why = "risky_plan"
    elif why != "vague_request" and len(text.split()) <= 8 and VAGUE_REQUEST.search(text):
        why = "vague_request"
    down = shows_outage(key_fact, message) or state_active_problem(message, earlier)
    if strategy != "help_now" and down:
        return "help_now", "outage"
    if strategy == "help_now" and not down:
        if why == "vague_request":
            return "clarify", "nothing_down"
        if why == "risky_plan":
            return "challenge", "nothing_down"
        if set(reasons or ()) & {"user_frustrated_recurring", "user_stressed_recurring"}:
            return "reduce_load", "nothing_down"
        return ("support" if reading.get("mood") == "low" else "answer"), "nothing_down"
    # The trigger already knows what kind of moment this is for two of them; the model may only decline (answer).
    if why == "vague_request" and strategy not in ("clarify", "answer"):
        return "clarify", "trigger"
    if why == "risky_plan" and strategy not in ("challenge", "answer"):
        return "challenge", "trigger"
    if strategy == "banter" and reading.get("mood") != "playful":
        return ("support" if reading.get("mood") in ("low", "stressed", "frustrated") else "answer"), "not_playful"
    return strategy, None


def appraisal_context(role, values, reasons, reading, evidence, message, history=(), facts=None):
    """The appraisal call's input: traits, values, JARVIS's state, the reading, evidence, recent turns, the message."""
    traits = role["personality_profile"]["core_traits"]
    reading = reading or {}
    shown = "".join(f"{'User' if turn.get('role') == 'user' else 'JARVIS'}: {str(turn.get('content'))[:400]}\n"
                    for turn in list(history)[-4:] if isinstance(turn, dict) and turn.get("role") in ("user", "assistant"))
    return (f"JARVIS's traits: {', '.join(f'{k} {v:.2f}' for k, v in traits['big_five'].items())}; values:"
            f" {', '.join(traits['values'])}.\n"
            f"JARVIS's own state: {', '.join(f'{k} {v}' for k, v in (values or {}).items()) or 'baseline'}"
            f" (reasons: {', '.join(reasons or []) or 'none'}).\n"
            f"Reading of the user: mood {reading.get('mood')}, intensity {reading.get('intensity')}, wants"
            f" {reading.get('need')}.\n"
            f"Relationship and memory evidence:\n{evidence or '- none relevant'}\n"
            f"Verified facts for this turn: {facts or 'none (nothing has been checked this turn)'}\n"
            + shown + f"Latest user message: {message}")


def appraisal_note(strategy, key_fact):
    """The plan-worded note for the reply, or None when the strategy needs none."""
    plan = STRATEGY_NOTES.get(strategy)
    fact = (key_fact or "").strip()
    if fact and fact.lower() not in ("none", "n/a", ""):
        plan = f"{plan} Do not leave out: {fact[:300]}" if plan else f"Do not leave out: {fact[:300]}"
    return plan
