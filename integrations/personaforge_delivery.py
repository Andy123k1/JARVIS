"""Select brief delivery for casual, inform and urgent turns on the PersonaForge Pilot."""

import asyncio
import contextvars
from datetime import datetime, timezone
import hashlib
import json
import logging
import re
import time

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from open_webui.models.config import Config
from open_webui.models.models import Models
from open_webui.routers.ollama import get_api_key, get_ollama_url, resolve_api_config, send_request, strip_provider_model_prefix
from open_webui.utils.misc import add_or_update_system_message

from integrations.personaforge_bridge import _MEMORY_NOTE, earlier_ideas, ideas_regeneration_note
from integrations.personaforge_preferences import RULES_NOTE_PREFIX, _RULE_CACHE, _RULES, add_rules_note, rules_text
from integrations.personaforge_feedback import (
    ANSWER_CUE, ANSWER_STAGES, FEEDBACK_NOTE_PREFIX, OFFER_STYLE, add_feedback_note, feedback_cue, remember_display,
    rule_turn)
from integrations.personaforge_expression import (
    ADDRESS, GUARDED_CASUAL, GUARDED_CLOSING, GUARDED_MOODS, _pilot_mood, expression_for, reading_for_intent,
    recent_context,
)
from integrations.personaforge_appraisal import (
    APPRAISAL_NO_CAPABILITY, APPRAISAL_PROMPT, APPRAISAL_SCHEMA, appraisal_context, appraisal_note, appraisal_trigger,
    guard_strategy, verified_key_fact)
from integrations.personaforge_runtime import PROFILE
from integrations.personaforge_state import state_active_problem, state_baselines, state_lines, state_turn


PILOT_LOG = logging.getLogger("jarvis_pilot")
_INTENT_NOTE = contextvars.ContextVar("jarvis_pilot_intent_note", default=None)
SKIP_KEYS = ("task", "internal", "subagent", "automation_id", "regeneration_message_id", "assistant_message_id")
PILOT_SYSTEM = (
    "You are JARVIS. Refer to yourself in the first person when the user asks about JARVIS.\n\n"
    "Use tools when they supply evidence needed for the request. For private system status, use the connected tool when available. "
    "Ask one focused question about the service if access is missing. Ground claims about actions and state in verified evidence. "
    "Preserve the source's attribution when using remembered details. Finish every turn with a visible reply. "
    "Keep commands plain and copyable and cite links exactly as returned. "
    "Wait for explicit approval before saving a project checkpoint and confirm the save after it succeeds."
)
PROJECT_CHECKPOINTS = (
    "When asked where a project left off or what comes next, look up the checkpoint using its exact saved project key. "
    "Ask for the key if needed. Report the checkpoint or lookup error. Offer an update when the user reports a completed milestone and next step."
)
# JARVIS asks before consequential tool use, in its own words. Qwen writes each question, so the wording varies.
TOOL_APPROVAL = (
    "Before using a tool that creates, changes, sends or deletes something, such as a calendar event, a note or a "
    "saved checkpoint, ask the user in your own words to confirm exactly what you would do, then wait for a clear "
    "yes. Read-only lookups need no confirmation. Never say an action happened unless a tool result confirms it."
)
# Measured on the live model: ideas replies ended with an offer 5/5 without this rule, 2/5 with it.
# Measured with benchmarks/personaforge_promise_probe.py (help turns alone) and then
# benchmarks/personaforge_promise_history_probe.py (the same turns after a greeting exchange, as live chats arrive).
# After a greeting, 0.4.10's note still let 10 of 25 problem replies promise or offer checks no tool can make
# ("I will look into it immediately"). The note below, which names those phrases (offers included) and asks for the
# first few things the user can check or try, gave none in 25, practical help in 23 of 30, the fewest closing offers,
# and every checkpoint question still called the tool.
CAPABILITY = ("You can act only through the tools listed for this turn. You cannot reach the user's servers, devices"
              " or services, so never say you will check, investigate, monitor, fix or report back on them later."
              " Help with what the user can do now, and say plainly when something needs checking on their side.")
CAPABILITY_NOTE = ("(Capability: you cannot reach the user's devices or services. Do not say or offer that you will look"
                   " into, look up, check, investigate, see to or follow up on anything; give the first two or three"
                   " things the user can check or try, briefly, unless one of this turn's tools answers the question.)")

# The owner found help replies flat ("Sir, and then answer"). Voice probe (benchmarks/personaforge_voice_probe.py, 3
# samples x 6 technical questions): stock help-desk phrases 1.4 per reply installed, 0.6 with this in the guidance and
# 0.5 as a late note; the owner picked this placement blind in 5 of 6 questions (the late note 1, installed 0).
VOICE = ("Speak as JARVIS, not a help desk. Lead with the answer in your own words: a precise, characterful"
         " observation about this particular problem, such as what it most likely points to or what it usually"
         " means, then the help. Prefer concrete specifics to general categories, and let a little dry wit show"
         " where it fits. Avoid stock assistant phrases such as \"I understand your frustration\", \"I'm sorry to"
         " hear\", \"You may want to\", \"It may be worth\", \"Let me know if you need\" and \"further assistance\".")
# Shown, not described: example exchanges on topics far from a homelab, so there is nothing to borrow (examples on
# nearby topics cut hedges to 0 but 2 of 3 NAS replies reused the printer example's fix). Voice probe round 3 on the
# owner's homelab questions: stock phrases 0.7 -> 0.1 per reply, closing offers 4 -> 1 of 21, hedges 10 -> 7, no
# borrowed wording or facts (results/voice_m3.md).
VOICE_EXAMPLES = (
    "Examples of JARVIS's voice on practical questions (for tone only; never reuse their wording or facts):\n"
    "User: The car won't start on cold mornings.\n"
    "JARVIS: Sir, a car that sulks only in the cold is usually confessing to a tired battery. Most parts shops will"
    " load-test it for free; if it passes, the starter is next in line.\n"
    "User: My spreadsheet formula suddenly shows #REF!.\n"
    "JARVIS: Sir, #REF! means the formula is pointing at cells that no longer exist, most often after a row or column"
    " was deleted. Click the cell and the broken reference is sitting in the formula bar; repoint it or undo the"
    " deletion.\n"
    "User: The bike chain keeps skipping, and I've adjusted it three times. (The user is frustrated.)\n"
    "JARVIS: Sir, a chain that still skips after three adjustments has usually stretched past saving, and a chain"
    " checker will settle it in seconds. If it is worn, a new chain costs far less than the cassette it will chew"
    " through next.")

ORDINARY_CLOSING = (
    "Finish when the request is answered. Do not end with an offer of further help or a question unless the user "
    "must decide something before you can continue, such as approving a checkpoint update."
)
INTENT_PROMPT = (
    "Classify the latest user message. Return one intent only. "
    "urgent: an immediate hazard that needs action now. "
    "recall: the user asks what they previously said, liked, or discussed. "
    "ideas: the user asks for suggestions, ideas or recommendations where many different answers would be acceptable. "
    "help: the user asks a question with a specific answer, or wants advice or action, even if worded playfully. "
    "inform: the user states a lasting fact about themselves, their belongings, people, plans or preferences "
    "without asking for anything, such as where something is kept or what they like. "
    "casual: a low-stakes remark, greeting, thanks or playful observation with no task, request or lasting fact. "
    "A mundane action described with a mildly absurd purpose can be casual even without an explicit joke. "
    "Use other if the purpose is unclear. Judge the actual request and urgency from the message."
)
INTENTS = ("casual", "inform", "help", "ideas", "urgent", "recall", "other")
INTENT_SCHEMA = {
    "type": "object", "properties": {"intent": {"type": "string", "enum": list(INTENTS)}},
    "required": ["intent"], "additionalProperties": False,
}
COMPACT_DELIVERY = {
    "casual": (
        "For a playful remark, react with one dry observation that adds something new: "
        "an implication, a consequence or a wry comparison. Do not restate or paraphrase the remark. "
        "For an ordinary social remark, respond naturally. For thanks or a goodbye, reply briefly in words that fit "
        "the moment and offer nothing further. "
        "Use one or two short sentences. "
        "End on the observation itself: no offers of help, questions or suggestions unless the user asked for them. "
        "A playful remark needs no tool. Use any prior mention as a past conversation."
    ),
    "inform": (
        "The user is telling you a detail about their life. Acknowledge it in one short sentence in your own words "
        "that touches on the detail itself, without joking at its expense or repeating it back in full. "
        "Add no question, offer or suggestion unless they asked for one."
    ),
    "urgent": (
        "Begin with the immediate action the user should take, followed by at most one essential check once safe. "
        "Use only conditions the user reported. Speak in plain language and end after the check."
    ),
}


# Casual and inform cues are repeated after the latest user message, where Qwen weighs them most.
# Measured in whole conversations: this stopped closing offers on thanks without losing the address.
LATE_NOTE_INTENTS = frozenset({"casual", "inform"})
LATE_NOTE_PREFIX = "(Guidance for this reply: "


def add_mood_note(message, text):
    """Repeat a guarded mood's guidance after the latest user message on ordinary turns."""
    content = message.get("content")
    if message.get("role") != "user" or not isinstance(content, str) or LATE_NOTE_PREFIX in content:
        return False
    message["content"] = f"{content}\n\n{LATE_NOTE_PREFIX}{text})"
    return True


def add_capability_note(message):
    """Repeat the capability limit after the latest user message on ordinary turns."""
    content = message.get("content")
    if message.get("role") != "user" or not isinstance(content, str) or CAPABILITY_NOTE in content:
        return False
    message["content"] = f"{content}\n\n{CAPABILITY_NOTE}"
    return True


def add_late_note(message, intent, mood_cue=None, cue=None):
    """Append the turn's cue to the outgoing user message only; the saved chat is unchanged."""
    content = message.get("content")
    if intent not in LATE_NOTE_INTENTS or not isinstance(content, str) or LATE_NOTE_PREFIX in content:
        return False
    mood = f" {mood_cue}" if mood_cue else ""
    message["content"] = f"{content}\n\n{LATE_NOTE_PREFIX}{cue or COMPACT_DELIVERY[intent]}{mood} Address the user as sir.)"
    return True


# M3: JARVIS's own state (integrations/personaforge_state.py). Concern and satisfaction are repeated after the latest
# user message, where they change the reply; brevity and curiosity sit in the guidance (state probes 1-4).
STATE_NOTE_PREFIX = "(JARVIS's state for this reply: "
_STATE_BASE = {}
_LAST_OUTCOME = {}  # chat -> the previous reply's tool summary, read once by the next turn's state
_BREAK_OFFERED = {}  # chat -> when the break was suggested, and for which user message
BREAK_REPEAT_AFTER = 3 * 3600  # once suggested, not again in the same chat for this long


def state_base():
    """Baselines from the profile; the inline Pilot carries the profile as ROLE."""
    if "base" not in _STATE_BASE:
        role = globals().get("ROLE") or json.loads(PROFILE.read_text(encoding="utf-8"))
        _STATE_BASE["base"] = state_baselines(role)
    return _STATE_BASE["base"]


def remember_outcome(chat_id, tools, failures):
    if not isinstance(chat_id, str) or not chat_id:
        return
    _LAST_OUTCOME.pop(chat_id, None)
    _LAST_OUTCOME[chat_id] = {"tools": tools, "tool_failures": failures}
    while len(_LAST_OUTCOME) > 256:
        del _LAST_OUTCOME[next(iter(_LAST_OUTCOME))]


def jarvis_state(metadata, reading, intent, text, regenerating, messages=()):
    """Advance this user's state for the turn; returns (guidance, late, log summary). Never raises."""
    try:
        user_id, base = metadata.get("user_id"), state_base()
        if not isinstance(user_id, str) or not user_id:
            return None, None, {"error": "no_user"}
        outcome = _LAST_OUTCOME.pop(metadata.get("chat_id"), None)
        # A regenerated reply answers the same message again, so it must not count that message twice.
        values, reasons = state_turn(user_id, base, None if regenerating else reading,
                                     None if regenerating else intent, "" if regenerating else text,
                                     None if regenerating else outcome)
        earlier = [message.get("content") for message in list(messages)[:-1]
                   if isinstance(message, dict) and message.get("role") == "user"]
        active = state_active_problem(text, earlier)
        chat_id, asked = metadata.get("chat_id"), metadata.get("user_message_id")
        offered = _BREAK_OFFERED.get(chat_id) if isinstance(chat_id, str) else None
        # The user carried on after the suggestion: say it once, not every turn (replay 2 repeated it on turn 4).
        # A regenerated reply to the same message may suggest it again.
        repeat = bool(offered) and time.time() - offered["at"] < BREAK_REPEAT_AFTER and (
            asked is None or offered["message"] != asked)
        guidance, late = state_lines(values, base, active, repeat)
        if late and "picking it up tomorrow" in late and isinstance(chat_id, str):
            _BREAK_OFFERED.pop(chat_id, None)
            _BREAK_OFFERED[chat_id] = {"at": time.time(), "message": asked}
            while len(_BREAK_OFFERED) > 256:
                del _BREAK_OFFERED[next(iter(_BREAK_OFFERED))]
        return guidance, late, {"values": values, "reasons": reasons, "active_problem": active,
                                "break_already_offered": repeat, "guidance": bool(guidance), "late": bool(late)}
    except Exception as error:  # The state is an addition; any failure leaves the reply as it was.
        return None, None, {"error": f"{type(error).__name__}: {str(error)[:120]}"}


# M4: the selective appraisal (integrations/personaforge_appraisal.py). Owner switch and time limit come from the
# Pilot's valves; a timeout or failure leaves the M3 path in place.
_APPRAISAL = {"enabled": True, "timeout": 2.5}
APPRAISAL_EVIDENCE = re.compile(r"<honcho_evidence>(.*?)</honcho_evidence>", re.S)
# Verified facts reach the system message only from sources that state them (M7 events later; the probes now).
APPRAISAL_FACTS = re.compile(r"Verified facts for this turn: ([^\n]+)")


def set_appraisal(enabled, timeout):
    """From the Pilot's valves: the owner's switch, and the time limit clamped to 1-5 s (invalid means 2.5)."""
    _APPRAISAL["enabled"] = bool(enabled)
    try:
        _APPRAISAL["timeout"] = min(5.0, max(1.0, float(timeout)))
    except (TypeError, ValueError):
        _APPRAISAL["timeout"] = 2.5


async def _appraise(request, text):
    url, index = await get_ollama_url(request, "qwen3:14b")
    configs = await Config.get("ollama.api_configs", {})
    config = resolve_api_config(configs, index, url)
    response = await send_request(
        f"{url}/api/chat", key=get_api_key(index, url, configs), api_config=config, request=request,
        payload=json.dumps({
            "model": strip_provider_model_prefix("qwen3:14b", config.get("prefix_id")),
            "think": False, "stream": False, "format": APPRAISAL_SCHEMA,
            "messages": [{"role": "system", "content": APPRAISAL_PROMPT}, {"role": "user", "content": text}],
            "options": {"num_ctx": 12228, "temperature": 0, "num_predict": 160, "seed": 17},
        }),
    )
    return json.loads(response["message"]["content"])


async def run_appraisal(request, why, reading, state, system, message, messages):
    """Appraise this turn; returns a log summary with the guarded strategy and its note, or an error."""
    started = time.monotonic()
    summary = {"trigger": why}
    try:
        role = globals().get("ROLE") or json.loads(PROFILE.read_text(encoding="utf-8"))
        found = APPRAISAL_EVIDENCE.search(system or "")
        evidence = found.group(1).strip() if found else None
        facts = APPRAISAL_FACTS.search(system or "")
        facts = facts.group(1).strip() if facts else None
        history = [m for m in messages[:-1] if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
        earlier = [m.get("content") for m in history if m.get("role") == "user"]
        reasons = (state or {}).get("reasons")
        text = appraisal_context(role, (state or {}).get("values"), reasons, reading, evidence, message, history, facts)
        async with asyncio.timeout(_APPRAISAL.get("timeout") or 2.5):
            result = await _appraise(request, text)
        fact = verified_key_fact(result.get("key_fact"), facts, evidence)
        strategy, guard = guard_strategy(result, reading, message, earlier, why, reasons, fact)
        summary.update(chosen=result.get("strategy"), strategy=strategy, guard=guard, fact_kept=bool(fact),
                       plan=appraisal_note(strategy, fact))
    except Exception as error:  # Any failure keeps the M3 path.
        summary["error"] = f"{type(error).__name__}: {str(error)[:160]}"
    summary["ms"] = round((time.monotonic() - started) * 1000)
    return summary


# Addresses, URLs and host:port pairs in the turn. With the voice lines Qwen altered "10.0.0.12" to "10.0.0.0.12" in
# 7 of 12 replies, without them in 0 of 12 (dropping only one line still gave 2 or 4 of 12), so the voice lines are
# left out of a turn that carries exact data: the user's message, verified facts, memory evidence or tool results.
EXACT_DATA = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b|\bhttps?://\S+|\b[a-z][\w-]*(?:\.[\w-]+)*:\d{2,5}\b", re.I)


def exact_data_turn(messages):
    """True when the latest user message, the turn's verified facts or evidence, or a later tool result has exact data."""
    texts = []
    system = messages[0].get("content") if messages and messages[0].get("role") == "system" else None
    if isinstance(system, str):
        texts += [found.group(1) for pattern in (APPRAISAL_FACTS, APPRAISAL_EVIDENCE) if (found := pattern.search(system))]
    last_user = max((i for i, m in enumerate(messages) if isinstance(m, dict) and m.get("role") == "user"), default=None)
    if last_user is not None:
        texts += [m.get("content") for m in messages[last_user:] if m.get("role") in ("user", "tool")]
    return any(isinstance(text, str) and EXACT_DATA.search(text) for text in texts)


def add_appraisal_note(message, plan):
    content = message.get("content")
    if not plan or message.get("role") != "user" or not isinstance(content, str) or f"({plan})" in content:
        return False
    message["content"] = f"{content}\n\n({plan})"
    return True


def add_state_note(message, late):
    content = message.get("content")
    if not late or message.get("role") != "user" or not isinstance(content, str) or STATE_NOTE_PREFIX in content:
        return False
    message["content"] = f"{content}\n\n{STATE_NOTE_PREFIX}{late})"
    return True


_INTENT_CACHE = {}
INTENT_TTL = 6 * 3600


def remember_intent(message_id, intent):
    """Keep the label for a user message so the memory gate can reuse it without another model call."""
    if not isinstance(message_id, str) or not intent:
        return
    now = time.monotonic()
    if len(_INTENT_CACHE) >= 512:
        for key, (_, expires) in list(_INTENT_CACHE.items()):
            if expires <= now:
                del _INTENT_CACHE[key]
        while len(_INTENT_CACHE) >= 512:
            del _INTENT_CACHE[next(iter(_INTENT_CACHE))]
    _INTENT_CACHE[message_id] = (intent, now + INTENT_TTL)


def cached_intent(message_id):
    entry = _INTENT_CACHE.get(message_id)
    if entry and entry[1] > time.monotonic():
        return entry[0]
    return None


def compact_personality(role):
    profile = role["personality_profile"]
    core = ", ".join(profile["core_traits"]["values"])
    tone = ", ".join(profile["speaking_style"]["tone_markers"])
    return f"You are JARVIS, a composed British personal assistant.\nCore values: {core}\nSpeaking style: {tone}."


async def _pilot_intent(request, text):
    started = time.monotonic()
    note = {"intent": None, "intent_error": None}
    _INTENT_NOTE.set(note)
    try:
        async with asyncio.timeout(2.5):
            url, index = await get_ollama_url(request, "qwen3:14b")
            configs = await Config.get("ollama.api_configs", {})
            config = resolve_api_config(configs, index, url)
            response = await send_request(
                f"{url}/api/chat", key=get_api_key(index, url, configs), api_config=config, request=request,
                payload=json.dumps({
                    "model": strip_provider_model_prefix("qwen3:14b", config.get("prefix_id")),
                    "think": False, "stream": False, "format": INTENT_SCHEMA,
                    "messages": [{"role": "system", "content": INTENT_PROMPT}, {"role": "user", "content": text}],
                    "options": {"num_ctx": 12228, "temperature": 0, "num_predict": 32, "seed": 17},
                }),
            )
            intent = json.loads(response["message"]["content"])["intent"]
            note["intent"] = intent
            return intent if intent in INTENTS else None
    except Exception as error:  # Any classifier failure falls back to ordinary delivery.
        note["intent_error"] = f"{type(error).__name__}: {str(error)[:160]}"
        return None
    finally:
        note["intent_ms"] = round((time.monotonic() - started) * 1000)


def _ineligible(body, metadata, model, request, personality, base_model_id):
    """List why a turn cannot use compact delivery, without recording its text."""
    messages = body.get("messages") or []
    if not messages:
        return ["no_messages"]
    first, last = messages[0], messages[-1]
    system, text = first.get("content"), last.get("content")
    reasons = []
    if request is None:
        reasons.append("no_request")
    if model.get("owned_by") != "ollama":
        reasons.append(f"owned_by={model.get('owned_by')}")
    if base_model_id != "qwen3:14b":
        reasons.append("base_model")
    if first.get("role") != "system" or not isinstance(system, str):
        reasons.append("no_system_message")
    elif personality not in system:
        reasons.append("profile_missing")
    if last.get("role") != "user":
        reasons.append("last_not_user")
    elif not isinstance(text, str):
        reasons.append(f"user_content={type(text).__name__}")
    elif not 0 < len(text.strip()) <= 1600:
        reasons.append("user_length")
    if last.get("files") or body.get("files"):
        reasons.append("files")
    reasons.extend(f"flag={key}" for key in SKIP_KEYS if metadata.get(key))
    return reasons


async def _deliver(body, metadata, model, request, personality, compact):
    try:
        saved = await Models.get_model_by_id(model["id"])
    except SQLAlchemyError:
        saved = None
    if not saved or saved.params.model_dump().get("system") != PILOT_SYSTEM:
        return body, "untouched", ["preset_prompt_mismatch"]

    reasons = _ineligible(body, metadata, model, request, personality, saved.base_model_id)
    messages = body.get("messages") or []
    mood_cue = expression = rule_cue = state_guidance = state_late = appraisal = None
    if not reasons:
        first, last = messages[0], messages[-1]
        # The mood call runs beside the intent call; its own diagnostics come back with the reading.
        mood_task = asyncio.create_task(_pilot_mood(request, recent_context(messages) or last["content"]))
        intent = await _pilot_intent(request, last["content"])
        reading, mood_notes = await mood_task
        regenerating = "The user asked for a new reply" in str(first.get("content") or "")
        note = _INTENT_NOTE.get()
        if note is None:
            note = {}
            _INTENT_NOTE.set(note)
        note.update(mood_notes, reading=reading)
        # 0.4.9: a message the intent call files as casual or a statement, but which the reader says wants advice or
        # an action, gets the ordinary help path (the M2 runs: 10 right, 0 wrong on items 1-100).
        if reading and reading.get("need") in ("advice", "action") and intent in ("casual", "inform"):
            note["intent_override"] = intent
            intent = "help"
        if intent != "urgent" or rule_turn(metadata.get("chat_id"), last["content"]):
            # Runs before the rules are rendered, so an approved change already shapes this reply.
            rule_cue, note["proposal"] = await feedback_cue(
                request, reading, metadata.get("chat_id"), last["content"],
                recent_context(messages) or last["content"], regenerating)
        # A bare answer to a rule question ("no", "yes") says nothing about the user's mood.
        answered = (note.get("proposal") or {}).get("stage") in ANSWER_STAGES
        offered = bool(rule_cue) and (note.get("proposal") or {}).get("stage") in ("proposed", "amend")
        if offered:
            remember_display(metadata.get("message_id"), metadata.get("chat_id"))
        mood_cue, expression = expression_for(
            reading_for_intent(reading, intent), metadata.get("chat_id"), metadata.get("user_id"), regenerating,
            last["content"],
        ) if intent != "urgent" and not answered else (None, None)
        note["expression"] = expression
        # A bare answer to a rule question says nothing new about the user, so the state only decays on it.
        state_guidance, state_late, note["state"] = jarvis_state(
            metadata, None if answered else reading, intent, last["content"], regenerating, messages)
        if _APPRAISAL.get("enabled") and not answered and not offered:
            fired, why = appraisal_trigger(
                reading, intent, last["content"], (note.get("state") or {}).get("reasons"),
                [m.get("content") for m in messages[:-1] if isinstance(m, dict) and m.get("role") == "user"])
            if fired:
                if intent in ("casual", "inform"):  # only a risky plan fires here; it gets the ordinary path
                    note["intent_override"] = note.get("intent_override") or intent
                    intent = "help"
                appraisal = note["appraisal"] = await run_appraisal(
                    request, why, reading, note.get("state"), first.get("content"), last["content"], messages)
        remember_intent(metadata.get("user_message_id"), intent)
        if intent in COMPACT_DELIVERY:
            cue = COMPACT_DELIVERY[intent]
            if intent == "casual" and mood_cue and (expression or {}).get("mood") in GUARDED_MOODS:
                cue = GUARDED_CASUAL
            if answered and not offered:
                cue = ANSWER_CUE
            elif offered:
                cue = OFFER_STYLE
            rules = rules_text()
            first["content"] = first["content"].replace(
                personality, f"{compact}\n\n{cue}" + (f"\n{rules}" if rules else "")
                + (f"\n{rule_cue}" if rule_cue else ""), 1)
            add_late_note(last, intent, mood_cue, cue)
            add_rules_note(last)
            add_feedback_note(last, rule_cue)
            if intent != "urgent" and not offered and not answered:  # Compact replies are already brief and ask nothing.
                add_state_note(last, state_late)
            return body, f"compact_{intent}", []
        reasons = [f"intent={intent}"]

    # The strong concern line suggests a break and rules out promised checks itself. The capability line and note
    # ask for things to try, which contradicts it, so neither is sent with it (replay 2: 12/12 breaks this way).
    breaking = bool(state_late) and "picking it up tomorrow" in state_late
    # M4: when the appraisal ran, its plan replaces the state's late note, and its strategy decides whether the
    # capability line and note (things to try) fit; a failed appraisal leaves the M3 path as it was.
    plan = (appraisal or {}).get("plan")
    planned = (appraisal or {}).get("strategy")
    if planned:
        breaking = planned in APPRAISAL_NO_CAPABILITY
    guidance = f"{PROJECT_CHECKPOINTS}\n{TOOL_APPROVAL}\n{ORDINARY_CLOSING}" + ("" if breaking else f"\n{CAPABILITY}")
    if mood_cue:
        guidance += f"\n{mood_cue} {ADDRESS}"
        if (expression or {}).get("mood") in GUARDED_MOODS:
            add_mood_note(messages[-1], f"{mood_cue} {GUARDED_CLOSING} {ADDRESS}")
    if reasons == ["intent=ideas"] and (points := earlier_ideas()):
        guidance += "\n" + ideas_regeneration_note(points)
    if rules := rules_text():
        guidance += "\n" + rules
        if messages:
            add_rules_note(messages[-1])
    if state_guidance:
        guidance += "\n" + state_guidance
    if messages and reasons == ["intent=help"] and not breaking:  # Measured on help turns; ideas lost variety.
        add_capability_note(messages[-1])
    if rule_cue and messages:
        guidance += "\n" + rule_cue
        add_feedback_note(messages[-1], rule_cue)
    if messages and not rule_cue:
        if planned:
            add_appraisal_note(messages[-1], plan)
        else:
            add_state_note(messages[-1], state_late)
    if reasons == ["intent=help"] and not breaking:  # measured on help turns; a break turn has its own plan
        if exact_data_turn(messages):
            reasons.append("voice_off=exact_data")
        else:
            guidance += "\n" + VOICE + "\n" + VOICE_EXAMPLES
    body["messages"] = add_or_update_system_message(guidance, messages)
    return body, "ordinary", reasons


def short_id(value):
    """A stable short hash so the log can join a chat's turns without storing its IDs."""
    return hashlib.sha256(value.encode()).hexdigest()[:10] if isinstance(value, str) and value else None


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log_outcome(body):
    """After the reply: which tools ran and how it ended, without its text."""
    messages = body.get("messages") or []
    reply = messages[-1] if messages and isinstance(messages[-1], dict) else {}
    if reply.get("role") != "assistant":
        return
    output = reply.get("output") if isinstance(reply.get("output"), list) else []
    items = [item for item in output if isinstance(item, dict)]
    calls = [item for item in items if item.get("type") == "function_call"]
    results = [item for item in items if item.get("type") == "function_call_output"]
    content = reply.get("content") if isinstance(reply.get("content"), str) else ""
    failures = sum(1 for item in results if item.get("status") in ("failed", "error", "incomplete") or item.get("error"))
    remember_outcome(body.get("chat_id"), [str(item.get("name"))[:60] for item in calls][:8], failures)
    PILOT_LOG.warning("JARVIS Pilot outcome %s", json.dumps({
        "at": _now(), "chat": short_id(body.get("chat_id")), "turn": short_id(reply.get("id") or body.get("id")),
        "tools": [str(item.get("name"))[:60] for item in calls][:8], "tool_results": len(results),
        "tool_failures": failures,
        "reply_chars": len(content), "sir": bool(re.search(r"\bsir\b", content, re.I)),
        "ends_with_question": content.rstrip().endswith("?"),
    }))


def _log_delivery(body, metadata, path, reasons, started):
    messages = body.get("messages") or []
    system = messages[0].get("content") if messages and messages[0].get("role") == "system" else ""
    system = system if isinstance(system, str) else ""
    note = _INTENT_NOTE.get() or {}
    PILOT_LOG.warning("JARVIS Pilot delivery %s", json.dumps({
        "at": _now(), "chat": short_id(metadata.get("chat_id")), "turn": short_id(metadata.get("message_id")),
        "memory": _MEMORY_NOTE.get(), "path": path, "reasons": reasons, "intent": note.get("intent"), "intent_error": note.get("intent_error"),
        "intent_ms": note.get("intent_ms"), "intent_override": note.get("intent_override"), "regeneration_guidance": "The user asked for a new reply" in system,
        "honcho_evidence": "<honcho_evidence>" in system,
        "ideas_regeneration": "These ideas were already suggested" in system,
        "late_note": bool(messages) and LATE_NOTE_PREFIX in str(messages[-1].get("content") or ""),
        "mood": (note.get("reading") or {}).get("mood"), "mood_confidence": (note.get("reading") or {}).get("confidence"),
        "openness": (note.get("reading") or {}).get("openness"), "mood_ms": note.get("mood_ms"),
        "intensity": (note.get("reading") or {}).get("intensity"), "need": (note.get("reading") or {}).get("need"),
        "sarcastic": (note.get("reading") or {}).get("sarcastic"), "reader": note.get("reader"),
        "reader_examples": note.get("reader_examples"),
        "mood_error": note.get("mood_error"), "expression": note.get("expression"),
        "rules": len(_RULES.get()), "rules_error": _RULE_CACHE.get("error"),
        "rules_note": bool(messages) and RULES_NOTE_PREFIX in str(messages[-1].get("content") or ""),
        "feedback": (note.get("reading") or {}).get("feedback"), "proposal": note.get("proposal"),
        "rule_note": bool(messages) and FEEDBACK_NOTE_PREFIX in str(messages[-1].get("content") or ""),
        "capability_note": bool(messages) and CAPABILITY_NOTE in str(messages[-1].get("content") or ""),
        "state": note.get("state"), "appraisal": note.get("appraisal"),
        "state_note": bool(messages) and STATE_NOTE_PREFIX in str(messages[-1].get("content") or ""),
        "last_role": messages[-1].get("role") if messages and isinstance(messages[-1], dict) else None,
        "message_count": len(messages),
        "system_messages": sum(
            1 for message in messages if isinstance(message, dict) and message.get("role") == "system"),
        "system_chars": len(system), "filter_ms": round((time.monotonic() - started) * 1000),
    }))


async def apply_pilot_delivery(body, metadata, model, request, personality, compact):
    if model.get("id") != "jarvis-personaforge-pilot":
        return body
    started = time.monotonic()
    _INTENT_NOTE.set(None)
    body, path, reasons = await _deliver(body, metadata, model, request, personality, compact)
    try:
        _log_delivery(body, metadata, path, reasons, started)
    except Exception:  # Diagnostics never block a reply.
        pass
    return body
