"""Read the user's mood for each Pilot message and turn it into bounded reply expression.

The mood call runs beside the unchanged intent call. Readings live only in this process: per chat
for smoothing and a one-time check-in, and per user for a few hours when a hard day was read with
confidence. Nothing here is written to Honcho or to the chat.
"""

import asyncio
import json
import time

from open_webui.models.config import Config
from open_webui.routers.ollama import get_api_key, get_ollama_url, resolve_api_config, send_request, strip_provider_model_prefix

from integrations.personaforge_perception import _READER, NEEDS, INTENSITIES, reader_schema
from integrations.personaforge_state import STATE_CORRECTION, state_decay


MOODS = ("neutral", "upbeat", "playful", "curt", "frustrated", "stressed", "low")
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
# Measured on fictional messages: 13 of 14 feedback labels right, with task requests left alone.
FEEDBACK_RULES = (
    " feedback: correction when the latest message tells JARVIS to change how"
    " it behaves, what to stop or what it need not do, or criticises how it"
    " replied (tone, length, humour, form of address, explanations, habits);"
    " praise when it says JARVIS's way of replying was good; otherwise none."
    " Requests about tasks, devices, reminders or the user's own life are none,"
    " and so is a question asking JARVIS to explain what it said.")
FEEDBACK = ("none", "correction", "praise")
MOOD_PROMPT = "Return the user's mood, openness and confidence. " + MOOD_RULES + FEEDBACK_RULES
MOOD_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["mood", "openness", "confidence", "feedback"],
    "properties": {
        "mood": {"type": "string", "enum": list(MOODS)},
        "openness": {"type": "string", "enum": ["closed", "neutral", "open"]},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "feedback": {"type": "string", "enum": list(FEEDBACK)},
    },
}
MOOD_CUES = {
    "curt": "The user is being brief. Match it: answer cordially and concisely, without humour.",
    "frustrated": "The user is frustrated. Stay calm and efficient, help with what they asked about and leave out humour.",
    "stressed": "The user is under pressure. Be brief and direct, lead with what to do and leave out humour.",
    "low": "The user seems to be having a hard time. Be gentle, warm and brief; use humour only if they do.",
    "playful": "The user is in a playful mood. Bring more wit and a little banter while still answering.",
    "upbeat": "The user sounds pleased. Share it lightly with a touch of warmth and wit.",
}
OPENNESS_CUES = {
    "open": "The user is open to conversation; a little more personality suits.",
    "closed": "The user wants just the answer; keep it lean.",
}
CHECK_IN = "This time, end with one light, caring question about how they are doing."
# On casual turns a guarded mood replaces the dry-observation cue instead of competing with it.
GUARDED_CASUAL = ("Respond to the user's message naturally and briefly in your own words, and finish without offering"
                  " further help.")
GUARDED_CLOSING = "Finish when the request is answered, without offering further help."
ADDRESS = "Address the user as sir."
WIT_MOODS = frozenset({"playful", "upbeat"})
GUARDED_MOODS = frozenset({"curt", "frustrated", "stressed", "low"})
CHAT_TTL = 6 * 3600
DAY_TTL = 4 * 3600
CARRY_TTL = 30 * 60  # kept for older callers; the carry now fades (CARRY_WEIGHT, CARRY_FLOOR)
# M3: the chat's last clear tone fades with the same helper and half-life (30 minutes) as JARVIS's own state, from a
# weight set by how strongly it showed, and carries while it is above the floor: a moderate reading carries for
# 30 minutes, as the hard limit did, and a strong one for about 50. "I'm fine" and the like end it at once.
CARRY_WEIGHT = {"medium": 0.5, "high": 0.8}
CARRY_FLOOR = 0.25
_CHAT_STATE = {}
_DAY_STATE = {}


def _prune(store, ttl, limit=512):
    now = time.monotonic()
    for key in [key for key, value in store.items() if now - value["at"] > ttl]:
        store.pop(key, None)
    while len(store) > limit:
        store.pop(next(iter(store)))


def recent_context(messages, limit=4, width=400):
    """Frame the latest user message with up to two earlier exchanges, as the probe measured."""
    turns = [message for message in messages
             if isinstance(message, dict) and message.get("role") in ("user", "assistant")
             and isinstance(message.get("content"), str)]
    if not turns or turns[-1].get("role") != "user":
        return None
    latest, earlier = turns[-1]["content"], turns[:-1][-limit:]
    if not earlier:
        return latest
    lines = [f"{'User' if turn['role'] == 'user' else 'JARVIS'}: {turn['content'][:width]}" for turn in earlier]
    return "Recent conversation:\n" + "\n".join(lines) + f"\n\nLatest user message:\n{latest}"


async def _pilot_mood(request, text):
    """The owner-example reader when its examples are set (0.4.8), otherwise the earlier mood call."""
    if _READER.get("prompt"):
        return await _reader_mood(request, text)
    reading, diagnostics = await _basic_mood(request, text)
    diagnostics.update(reader="basic", reader_examples=0)
    return reading, diagnostics


async def _reader_mood(request, text):
    """Return (reading or None, diagnostics) from the measured reader; a failure leaves expression unchanged."""
    started = time.monotonic()
    diagnostics = {"mood_error": None, "reader": "examples", "reader_examples": _READER.get("count")}
    try:
        async with asyncio.timeout(_READER.get("timeout") or 2.5):
            url, index = await get_ollama_url(request, "qwen3:14b")
            configs = await Config.get("ollama.api_configs", {})
            config = resolve_api_config(configs, index, url)
            response = await send_request(
                f"{url}/api/chat", key=get_api_key(index, url, configs), api_config=config, request=request,
                payload=json.dumps({
                    "model": strip_provider_model_prefix("qwen3:14b", config.get("prefix_id")),
                    "think": False, "stream": False, "format": reader_schema(MOODS, FEEDBACK),
                    "messages": [{"role": "system", "content": _READER["prompt"]}, {"role": "user", "content": text}],
                    "options": {"num_ctx": 12228, "temperature": 0, "num_predict": 160, "seed": 17},
                }),
            )
            reading = json.loads(response["message"]["content"])
            if reading.get("feedback") not in FEEDBACK:
                reading["feedback"] = "none"
            if (reading.get("mood") not in MOODS or reading.get("openness") not in ("closed", "neutral", "open")
                    or reading.get("confidence") not in ("low", "medium", "high")
                    or reading.get("intensity") not in INTENSITIES or reading.get("need") not in NEEDS
                    or not isinstance(reading.get("sarcastic"), bool)):
                raise ValueError("reading outside the schema")
            return reading, diagnostics
    except Exception as error:  # A failed reading never blocks the reply.
        diagnostics["mood_error"] = f"{type(error).__name__}: {str(error)[:160]}"
        return None, diagnostics
    finally:
        diagnostics["mood_ms"] = round((time.monotonic() - started) * 1000)


async def _basic_mood(request, text):
    """Return (reading or None, diagnostics). Any failure leaves the reply's expression unchanged."""
    started = time.monotonic()
    diagnostics = {"mood_error": None}
    try:
        async with asyncio.timeout(2.5):
            url, index = await get_ollama_url(request, "qwen3:14b")
            configs = await Config.get("ollama.api_configs", {})
            config = resolve_api_config(configs, index, url)
            response = await send_request(
                f"{url}/api/chat", key=get_api_key(index, url, configs), api_config=config, request=request,
                payload=json.dumps({
                    "model": strip_provider_model_prefix("qwen3:14b", config.get("prefix_id")),
                    "think": False, "stream": False, "format": MOOD_SCHEMA,
                    "messages": [{"role": "system", "content": MOOD_PROMPT}, {"role": "user", "content": text}],
                    "options": {"num_ctx": 12228, "temperature": 0, "num_predict": 64, "seed": 17},
                }),
            )
            reading = json.loads(response["message"]["content"])
            if reading.get("feedback") not in FEEDBACK:
                reading["feedback"] = "none"
            if (reading.get("mood") not in MOODS or reading.get("openness") not in ("closed", "neutral", "open")
                    or reading.get("confidence") not in ("low", "medium", "high")):
                raise ValueError("reading outside the schema")
            return reading, diagnostics
    except Exception as error:  # A failed reading never blocks the reply.
        diagnostics["mood_error"] = f"{type(error).__name__}: {str(error)[:160]}"
        return None, diagnostics
    finally:
        diagnostics["mood_ms"] = round((time.monotonic() - started) * 1000)


def level_of(reading):
    """How strongly the mood shows: the reader's intensity (0.4.8), else the earlier call's confidence."""
    return reading.get("intensity") or reading["confidence"]


def reading_for_intent(reading, intent):
    """A casual remark about a mishap often reads as frustration; ignore that reading unless it shows clearly."""
    if (reading and intent == "casual" and level_of(reading) == "low"
            and reading["mood"] in ("frustrated", "stressed")):
        return dict(reading, mood="neutral")
    return reading

def expression_for(reading, chat_id, user_id, regenerating=False, message=None):
    """Turn a reading into one bounded cue. Returns (cue or None, summary for the log).

    How strongly the mood shows (the reader's intensity, or the earlier call's confidence) sets the cue's strength.
    The chat keeps its last clear tone, fading as JARVIS's state does. A neutral, mild message or a failed reading
    inherits that tone softly while it lasts; a mild reading of a different mood replaces it instead of being
    overridden. When the user says they are fine (`message`), the carried tone and the day's low mood end.
    """
    _prune(_CHAT_STATE, CHAT_TTL)
    _prune(_DAY_STATE, DAY_TTL)
    now = time.monotonic()
    chat = (_CHAT_STATE.get(chat_id) if chat_id else None) or {}
    summary = {"mood": None, "strength": None, "check_in": False, "carried": None}
    corrected = bool(STATE_CORRECTION.search(message)) if isinstance(message, str) else False
    clear = chat.get("clear")
    if clear and (corrected or state_decay(clear.get("weight", CARRY_WEIGHT["medium"]), 0.0, now - clear["at"])
                  < CARRY_FLOOR):
        clear = None
    if corrected:
        summary["corrected"] = True
        if user_id:
            _DAY_STATE.pop(user_id, None)
        if chat_id and chat.get("clear") and not regenerating:
            chat = dict(chat, clear=None)  # ended now, even if this turn's reading failed
            _CHAT_STATE.pop(chat_id, None)
            _CHAT_STATE[chat_id] = dict(chat, at=now)
    if reading is None:
        if not clear:
            return None, summary
        mood, confidence, openness, summary["carried"] = clear["mood"], "low", "neutral", "chat"
    else:
        mood, confidence, openness, level = reading["mood"], reading["confidence"], reading["openness"], level_of(reading)
        if level == "low" and mood == "neutral" and clear:
            mood, summary["carried"] = clear["mood"], "chat"  # An unclear message keeps the chat's last clear tone.
        elif level == "low" and mood == "neutral" and user_id in _DAY_STATE:
            mood, summary["carried"] = "low", "day"  # A hard day read earlier today colours a neutral message.
    if reading is None:
        level = confidence
    strength = {"high": "strong", "medium": "moderate", "low": "mild"}[level]
    parts = []
    if mood in GUARDED_MOODS or (mood in WIT_MOODS and strength != "mild"):
        parts.append(MOOD_CUES[mood] if strength != "mild" else f"Possibly: {MOOD_CUES[mood][0].lower()}{MOOD_CUES[mood][1:]}")
    if openness in OPENNESS_CUES and confidence != "low" and not (openness == "open" and mood in GUARDED_MOODS):
        parts.append(OPENNESS_CUES[openness])
    asked = bool(chat.get("checked_in"))
    if reading and "need" in reading:
        # The reader says what the owner wants: a check-in only when he wants support or to be heard.
        wants_check_in = reading["mood"] == "low" and reading["need"] in ("support", "heard")
    else:
        wants_check_in = bool(reading) and reading["confidence"] == "low" and reading["mood"] == "low"
    if wants_check_in and not asked and not regenerating:
        parts.append(CHECK_IN)
        asked = summary["check_in"] = True
    if chat_id and not regenerating and reading is not None:
        if level_of(reading) in ("medium", "high"):
            clear = {"mood": reading["mood"], "at": now, "weight": CARRY_WEIGHT[level_of(reading)]}
        elif reading["mood"] != "neutral":
            clear = None  # A different signal, even a weak one, ends the earlier tone.
        _CHAT_STATE.pop(chat_id, None)
        _CHAT_STATE[chat_id] = {"clear": clear, "checked_in": asked, "at": now}  # Most recent last, for pruning.
    if user_id and reading and reading["mood"] == "low" and level_of(reading) in ("medium", "high") and not corrected:
        _DAY_STATE[user_id] = {"at": now}
    summary.update(mood=mood if parts else "neutral", strength=strength if parts else None)
    return (" ".join(parts) or None), summary
