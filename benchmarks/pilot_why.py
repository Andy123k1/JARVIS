"""Explain the Pilot's recent decisions from Open WebUI's log, turn by turn, without message text.

Read-only. Pipe the container log in and optionally name a chat by its ID from the browser
address bar (the log stores only a short hash of it):

    pct exec 107 -- docker logs --since 2h open-webui 2>&1 | python3 pilot_why.py [CHAT_ID] [--last N]

For each turn it shows the delivery path and intent, the mood reading, the expression cue,
what memory supplied, standing rules, any rule proposal, timings, and from the outlet the
tools used and how the reply ended, and from 0.5.0 JARVIS's own state (concern, curiosity,
satisfaction, engagement), why it moved and whether it was shown; from 0.6.0 whether the selective appraisal ran,
why, and the strategy it chose. Turns logged before Pilot 0.4.7 lack the memory and
outcome lines. Read a fault from the top down: perception (intent, mood), memory, expression
and rules, then whether Qwen followed them (reply flags) and tools.
"""
import hashlib
import json
import sys

DELIVERY, OUTCOME = "JARVIS Pilot delivery ", "JARVIS Pilot outcome "


def short_id(value):
    return hashlib.sha256(value.encode()).hexdigest()[:10]


def parse(lines):
    turns, order = {}, []
    for number, line in enumerate(lines):
        for marker, kind in ((DELIVERY, "delivery"), (OUTCOME, "outcome")):
            if marker not in line:
                continue
            try:
                entry = json.loads(line.split(marker, 1)[1])
            except ValueError:
                continue
            key = entry.get("turn") or f"line-{number}"
            if key not in turns:
                turns[key] = {}
                order.append(key)
            turns[key][kind] = entry
    return [(key, turns[key]) for key in order]


def describe(key, turn):
    d, o = turn.get("delivery") or {}, turn.get("outcome") or {}
    stamp = (d.get("at") or o.get("at") or "")[11:19] or "--:--:--"
    lines = [f"{stamp}  turn {key[:10]}  path {d.get('path', '?')}"
             f"  intent {d.get('intent')}"
             + (f" ({d['intent_ms']} ms)" if d.get("intent_ms") is not None else "")
             + (f", treated as help (reader: wants advice or action)" if d.get("intent_override") else "")
             + (f"  intent error: {d['intent_error']}" if d.get("intent_error") else "")]
    if d.get("reasons"):
        lines.append(f"  not compact: {', '.join(d['reasons'])}")
    if d:
        reading = d.get("mood")
        lines.append(f"  perception: mood {reading} ({d.get('mood_confidence')}), openness {d.get('openness')},"
                     f" feedback {d.get('feedback')}"
                     + (f", intensity {d.get('intensity')}, wants {d.get('need')}, sarcastic {d.get('sarcastic')}"
                        if d.get("intensity") else "")
                     + (f", reader {d['reader']} ({d.get('reader_examples')} examples)" if d.get("reader") else "")
                     + (f" ({d['mood_ms']} ms)" if d.get("mood_ms") is not None else "")
                     + (f"  mood error: {d['mood_error']}" if d.get("mood_error") else ""))
        expression = d.get("expression") or {}
        if expression:
            lines.append(f"  expression: {expression.get('mood')} {expression.get('strength') or ''}".rstrip()
                         + (f", carried from {expression['carried']}" if expression.get("carried") else "")
                         + (", check-in" if expression.get("check_in") else ""))
        state = d.get("state")
        if state and state.get("error"):
            lines.append(f"  JARVIS state: not applied ({state['error']})")
        elif state:
            values = state.get("values") or {}
            shown = [part for flag, part in (("guidance", "guidance"), ("late", "note after the message")) if state.get(flag)]
            lines.append("  JARVIS state: " + ", ".join(f"{key} {value:.2f}" for key, value in values.items())
                         + f"; because {', '.join(state.get('reasons') or []) or 'nothing new (fading to baseline)'}"
                         + (f"; shown in {' and '.join(shown)}" if shown else "; near baseline, not shown")
                         + ("; something is broken now (no break suggested)" if state.get("active_problem") else ""))
        appraisal = d.get("appraisal")
        if appraisal and appraisal.get("error"):
            lines.append(f"  appraisal: triggered by {appraisal.get('trigger')} but failed ({appraisal['error']});"
                         f" M3 path used ({appraisal.get('ms')} ms)")
        elif appraisal:
            lines.append(f"  appraisal: triggered by {appraisal.get('trigger')}; chose {appraisal.get('chosen')}"
                         + (f", guarded to {appraisal.get('strategy')} ({appraisal.get('guard')})" if appraisal.get("guard")
                            else "") + f" ({appraisal.get('ms')} ms)")
            if appraisal.get("plan"):
                lines.append(f"    plan: {appraisal['plan'][:400]}")
        memory = d.get("memory")
        if memory is None:
            lines.append(f"  memory: not recorded (honcho evidence {'yes' if d.get('honcho_evidence') else 'no'})")
        elif not memory.get("available"):
            lines.append("  memory: recall unavailable or skipped")
        else:
            kinds = ", ".join(f"{kind} {count}" for kind, count in (memory.get("kinds") or {}).items()) or "none"
            peers = ", ".join(f"{peer} {count}" for peer, count in (memory.get("peers") or {}).items()) or "none"
            lines.append(f"  memory: {memory.get('items', 0)} items ({kinds}); about {peers};"
                         f" dialectic {'yes' if memory.get('dialectic') else 'no'},"
                         f" related session {'yes' if memory.get('related_session') else 'no'}")
        extras = [f"rules {d.get('rules')}" + (f" (error: {d['rules_error']})" if d.get("rules_error") else "")]
        if d.get("proposal"):
            extras.append("proposal " + json.dumps(d["proposal"]))
        for flag, label in (("regeneration_guidance", "regeneration"), ("ideas_regeneration", "ideas de-duplicated"),
                            ("late_note", "late note"), ("capability_note", "capability note"),
                            ("state_note", "state note")):
            if d.get(flag):
                extras.append(label)
        lines.append("  " + "; ".join(extras))
        lines.append(f"  filter {d.get('filter_ms')} ms, system prompt {d.get('system_chars')} chars")
    if o:
        tools = ", ".join(o.get("tools") or []) or "none"
        lines.append(f"  reply: {o.get('reply_chars')} chars, sir {'yes' if o.get('sir') else 'no'},"
                     f" ends with a question {'yes' if o.get('ends_with_question') else 'no'};"
                     f" tools {tools}, results {o.get('tool_results')}, failures {o.get('tool_failures')}")
    elif d:
        lines.append("  reply: no outcome line (stopped, failed, or logged before 0.4.7)")
    return "\n".join(lines)


def main(argv):
    last, chat = 20, None
    args = list(argv)
    if "--last" in args:
        index = args.index("--last")
        last = int(args[index + 1])
        del args[index:index + 2]
    if args:
        chat = short_id(args[0])
    turns = parse(sys.stdin)
    if chat:
        turns = [(key, turn) for key, turn in turns
                 if chat in ((turn.get("delivery") or {}).get("chat"), (turn.get("outcome") or {}).get("chat"))]
    if not turns:
        print("No Pilot turns found" + (" for that chat." if chat else "."))
        return
    for key, turn in turns[-last:]:
        print(describe(key, turn))
        print()


if __name__ == "__main__":
    main(sys.argv[1:])
