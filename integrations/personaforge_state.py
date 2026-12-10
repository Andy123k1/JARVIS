"""JARVIS's own state between messages: what carries over, how it fades, and the one line it adds to a reply.

Four dimensions, each kept within [0, 1]: concern (for the user and the task), curiosity, satisfaction (with a
shared result) and engagement. Engagement is PersonaForge's native `energy_level` (0-100) and the state also sets
the native `current_mood` label, so the profile's own DynamicState stays the record; concern, curiosity and
satisfaction are the only added fields. PersonaForge's keyword state updater is not used.

How a turn changes the state, with no model call of its own:
1. Time decay: since the last turn each dimension has drifted back toward its baseline (half-life 30 minutes).
2. Appraisal: rules over this turn's reading of the user (the perception reader's mood, intensity, need and
   feedback), the intent label and the previous reply's tool outcome set targets for some dimensions and give a
   reason for each. Dimensions without a target aim at their baseline, so a state fades unless something renews it.
   Frustration that recurs while concern is still raised aims higher ("recurring"), so a run of hard turns in one
   sitting builds up where a single one does not. (Recurrence across days needs memory and belongs to M5.)
3. Carry-over: the new value blends the previous state with the target. The blend is the "leaky integrator" from
   AICO (https://github.com/boeni-industries/aico at aad0a88, core/services/emotion_engine.py, MIT licence),
   rewritten here: the previous state starts with weight 0.4, which shrinks by 0.1 for each turn since the dimension
   last changed, and an urgent turn cuts it to 30% so that turn dominates at once.
4. Bounds: no dimension moves more than 0.3 in one turn, and every value stays within [0, 1].
5. Corrections: when the owner says he is fine or tells JARVIS to stop worrying, concern returns to baseline
   outright, ahead of every rule above.

State is per user, stored as numbers, timestamps and short reason codes only (never message text) in a small
private file in Open WebUI's data directory, so it survives restarts. It is never written to Honcho. The last 50
changes are kept for the why-report, and `reset` clears a user's state.
"""

import json
import os
import re
import time
from pathlib import Path

STATE_DIMENSIONS = ("concern", "curiosity", "satisfaction", "engagement")
STATE_HALF_LIFE = 30 * 60
STATE_MAX_STEP = 0.3
STATE_HISTORY = 50
STATE_SHOW_AT = 0.15  # a deviation from baseline this large changes the reply
STATE_STRONG_AT = 0.35  # concern this far above baseline adds the offer to take work off the user
STATE_FILE = Path(os.environ.get("JARVIS_STATE_FILE", "/app/backend/data/.jarvis-state.json"))
STATE_CORRECTION = re.compile(r"\b(?:i'?m (?:fine|ok|okay|alright|good)|i am (?:fine|ok|okay|alright|good)|stop worrying|"
                        r"no need to worry|don'?t worry about me|i'?m not (?:upset|stressed|worried))\b", re.I)
_STATE_LEVEL = {"low": 1, "medium": 2, "high": 3}
# The user's own messages say something is broken right now; the break suggestion is then never offered.
STATE_ACTIVE_PROBLEM = re.compile(r"\b(?:is|are|went|gone|been|keeps? going|still) (?:down|offline)\b|\boutage\b|"
                                  r"\b(?:not|isn'?t|aren'?t|won'?t|doesn'?t|can'?t|stopped|stops) (?:responding|loading"
                                  r"|starting|start|boot|booting|reachable|reach|connect|connecting|working|work|load|play"
                                  r"|playing)\b|\b(?:dropped|dropping|drops|fell|falling|keeps? dropping) off\b|"
                                  r"\b(?:crash(?:ed|es|ing)?|failed disk|disk failed|degraded|data loss|corrupt(?:ed)?)\b",
                                  re.I)
# A later message that says it is working again ends the problem.
STATE_RESOLVED = re.compile(r"\b(?:works?|working) (?:now|again)\b|\b(?:it'?s|is|are|it is|they'?re) (?:back|up)"
                            r"(?: (?:up|now|again|online))?\b|\b(?:fixed|sorted|solved|resolved)\b|\bback online\b",
                            re.I)


def state_baselines(role):
    """Resting values: the owner-approved numbers in the profile, else derived from the Big Five and native energy."""
    approved = ((role.get("jarvis_state") or {}).get("baselines") or {})
    profile = role.get("personality_profile") or {}
    big = (profile.get("core_traits") or {}).get("big_five") or {}
    energy = ((profile.get("dynamic_state") or {}).get("energy_level"))
    derived = {
        "concern": 0.1 + 0.3 * big.get("neuroticism", 0.2) + 0.15 * big.get("agreeableness", 0.5),
        "curiosity": 0.2 + 0.5 * big.get("openness", 0.5),
        "satisfaction": 0.45 + 0.1 * big.get("agreeableness", 0.5),
        "engagement": (energy / 100) if isinstance(energy, (int, float)) else 0.4 + 0.4 * big.get("extraversion", 0.5),
    }
    return {key: round(_state_clip(approved.get(key, derived[key])), 2) for key in STATE_DIMENSIONS}


def _state_clip(value):
    return max(0.0, min(1.0, float(value)))


def state_blend(previous, target, turns_since_change, urgent=False):
    """AICO's leaky integrator (MIT), rewritten: the previous state's weight starts at 0.4 and shrinks by 0.1 per state_turn
    since it last changed; an urgent turn cuts it to 30%."""
    weight = max(0.0, 0.4 - 0.1 * max(0, turns_since_change))
    if urgent:
        weight *= 0.3
    return weight * previous + (1 - weight) * target


def state_decay(value, base, seconds):
    """Drift back toward the baseline over time (half-life STATE_HALF_LIFE)."""
    if seconds <= 0:
        return value
    return base + (value - base) * 0.5 ** (seconds / STATE_HALF_LIFE)


def state_appraise(reading, intent=None, message="", outcome=None, raised=None):
    """Targets (as offsets above or below baseline) and reason codes for this state_turn. Returns (offsets, urgent, reasons,
    correction). `reading` is the perception reader's output or None; `outcome` the previous reply's tool summary;
    `raised` the dimensions already well above baseline before this state_turn."""
    raised = raised or set()
    offsets, reasons = {}, []
    reading = reading or {}
    mood, need = reading.get("mood"), reading.get("need")
    level = _STATE_LEVEL.get(reading.get("intensity") or reading.get("confidence"), 1)
    urgent = intent == "urgent"
    correction = bool(STATE_CORRECTION.search(message or ""))

    def push(key, amount, reason):
        offsets[key] = max(offsets.get(key, -1.0), amount) if amount > 0 else min(offsets.get(key, 1.0), amount)
        reasons.append(reason)

    if urgent:
        push("concern", 0.6, "urgent")
        push("engagement", 0.15, "urgent")
    if mood in ("frustrated", "stressed", "low") and level >= 2:
        recurring = "concern" in raised
        push("concern", 0.2 + 0.15 * (level - 1) + (0.15 if recurring else 0.0),
             f"user_{mood}" + ("_recurring" if recurring else ""))
    if mood == "low" and need in ("support", "heard"):
        push("concern", 0.35, "user_wants_support")
    if reading.get("feedback") == "praise":
        push("satisfaction", 0.3, "praise")
    if reading.get("feedback") == "correction":
        push("satisfaction", -0.15, "correction")
    if mood == "upbeat" and level >= 2 and intent in ("inform", "casual", None) and need in ("banter", None):
        push("satisfaction", 0.35, "shared_success")
    if mood == "playful":
        push("engagement", 0.1, "banter")
    if intent == "ideas" or need == "advice" and mood == "neutral":
        push("curiosity", 0.2, "open_question")
    elif reading.get("openness") == "open" and mood in ("neutral", "upbeat"):
        push("curiosity", 0.15, "user_open")
    if mood == "curt" or need == "space":
        push("engagement", -0.3, "wants_brevity")
    if outcome and outcome.get("tool_failures"):
        push("concern", 0.25, "tool_failed")
    elif outcome and outcome.get("tools") and not outcome.get("tool_failures"):
        push("satisfaction", 0.15, "tool_succeeded")
    return offsets, urgent, reasons, correction


def state_advance(entry, base, reading, intent=None, message="", outcome=None, now=None):
    """One state_turn: state_decay, state_appraise, state_blend, bound, correct. Returns the new entry (the input is not changed)."""
    now = time.time() if now is None else now
    entry = entry or {}
    values = dict(entry.get("values") or base)
    turns = dict(entry.get("turns") or {key: 0 for key in STATE_DIMENSIONS})
    elapsed = now - entry.get("at", now)
    current = {key: state_decay(values.get(key, base[key]), base[key], elapsed) for key in STATE_DIMENSIONS}
    raised = {key for key in STATE_DIMENSIONS if current[key] - base[key] >= STATE_SHOW_AT}
    offsets, urgent, reasons, correction = state_appraise(reading, intent, message, outcome, raised)
    new = {}
    for key in STATE_DIMENSIONS:
        previous = current[key]
        target = _state_clip(base[key] + offsets.get(key, 0.0))
        value = state_blend(previous, target, turns.get(key, 0), urgent and key in offsets)
        value = previous + max(-STATE_MAX_STEP, min(STATE_MAX_STEP, value - previous))
        new[key] = round(_state_clip(value), 3)
        turns[key] = 0 if key in offsets else turns.get(key, 0) + 1
    if correction:
        new["concern"] = base["concern"]
        turns["concern"] = 0
        reasons.append("owner_correction")
    history = list(entry.get("history") or [])
    history.append({"at": round(now), "values": new, "reasons": reasons})
    return {"values": new, "turns": turns, "at": now, "history": history[-STATE_HISTORY:]}


def state_lines(values, base, active_problem=False, break_offered=False):
    """The state's effect on this reply as (guidance, late): either may be None when the state is near baseline.

    Measured (M3 state probe 2, Qwen3 14B, 4 samples): the concern and satisfaction lines only change behaviour
    after the latest message (recurring frustration: break suggested 4/4 late versus 0/4 in the system guidance;
    shared success named 4/4 late versus 3/4), while "Keep this reply brief." placed late produced an announced
    check ("I will check the current system status") that it never did in the guidance. So concern and
    satisfaction go late, curiosity and brevity stay in the guidance. `active_problem` (state_active_problem on the
    user's message) swaps the break suggestion for help now; `break_offered` (already suggested in this chat and
    the user carried on) gives the plain concern line instead, so JARVIS does not repeat it every turn.
    """
    guidance, late = [], []
    concern = values["concern"] - base["concern"]
    if concern >= STATE_STRONG_AT and active_problem:
        late.append("JARVIS is concerned for the user after a run of hard moments: stay composed and leave out humour."
                    " Something is broken right now: help with it now, one step at a time, and do not suggest stopping"
                    " for the night.")
    elif concern >= STATE_STRONG_AT and not break_offered:
        # Measured (results/state_m3.md): "offer to take something off their plate" read as an invitation to promise
        # checks; a conditional break line worked in hand-built probes but never live, where the mood note, the
        # standing rules and the capability line pull towards troubleshooting (replay 0/8). Worded as the reply's
        # plan it gave 12/12 live, and this version keeps the turn's facts (8/8; the shorter plan dropped them 8/8).
        # Qwen does not honour the "something down comes first" clause once a break is on the table (probes 5-6:
        # 15 of 16 suggested stopping while this turn's facts showed the server down). The code is the safeguard:
        # this line is only sent when no recent user message reports something broken. No Pilot tool reports
        # service state yet; before one does, this must be re-measured (PERSONALITY_ARCHITECTURE.md, M3).
        late.append("JARVIS is concerned for the user after a run of hard moments: stay composed and leave out humour."
                    " Something down or failing right now always comes first: if this turn's verified facts or a tool"
                    " result show one, say so plainly and help with it, and do not suggest stopping. Otherwise, in this"
                    " reply, acknowledge the run of trouble in one sentence and mention any facts of this turn exactly"
                    " as verified, then suggest leaving the rest for tonight and picking it up tomorrow, and offer to"
                    " note where things stand so nothing is lost; give no troubleshooting steps unless the user asks,"
                    " and do not promise to look into or check anything.")
    elif concern >= STATE_SHOW_AT:
        late.append("JARVIS is concerned for the user: stay composed and leave out humour.")
    if values["satisfaction"] - base["satisfaction"] >= STATE_SHOW_AT:
        late.append("JARVIS is quietly pleased with the result: acknowledge the shared effort that led here, naming"
                    " the earlier work when the evidence shows it.")
    if values["curiosity"] - base["curiosity"] >= STATE_SHOW_AT:
        guidance.append("One relevant question or a slightly deeper look suits this moment.")
    if base["engagement"] - values["engagement"] >= STATE_SHOW_AT:
        guidance.append("Keep this reply brief.")
    return " ".join(guidance) or None, " ".join(late) or None


def state_line(values, base, active_problem=False):
    """Both parts of the state's effect as one line, or None when it is near baseline."""
    return " ".join(part for part in state_lines(values, base, active_problem) if part) or None


def state_active_problem(message, earlier=()):
    """True when the user's latest message, or one of the few before it, says something is down or broken and no
    later message says it works again. `earlier` holds the preceding user messages, oldest first.

    Live 0.5.0: "The NAS dropped off again" was followed by two frustrated messages that never mentioned the NAS;
    the break line went out on both and Qwen rightly kept helping, so the problem now carries until it is resolved.
    """
    for text in [message, *reversed(list(earlier)[-3:])]:
        text = text if isinstance(text, str) else ""
        if STATE_RESOLVED.search(text):
            return False
        if STATE_ACTIVE_PROBLEM.search(text):
            return True
    return False


def state_native_fields(values):
    """The values PersonaForge's own DynamicState holds: energy_level (0-100) and a current_mood label."""
    mood = ("concerned" if values["concern"] >= 0.5 else "satisfied" if values["satisfaction"] >= 0.7
            else "curious" if values["curiosity"] >= 0.8 else "neutral")
    return {"energy_level": round(values["engagement"] * 100), "current_mood": mood}


def load_state(path=STATE_FILE):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(data, path=STATE_FILE):
    """Write atomically, readable by the owner only."""
    path = Path(path)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def state_turn(user_id, base, reading, intent=None, message="", outcome=None, now=None, path=STATE_FILE):
    """Advance and store one user's state; returns (values, reasons). Any storage failure keeps the turn going."""
    data = load_state(path)
    entry = state_advance(data.get(user_id), base, reading, intent, message, outcome, now)
    data[user_id] = entry
    try:
        save_state(data, path)
    except OSError:
        pass
    return entry["values"], entry["history"][-1]["reasons"]


def reset_state(user_id=None, path=STATE_FILE):
    """Clear one user's state, or everyone's."""
    data = load_state(path)
    if user_id is None:
        data = {}
    else:
        data.pop(user_id, None)
    save_state(data, path)
