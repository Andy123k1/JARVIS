"""Turn the owner's in-chat corrections into standing-rule proposals, and act only on a clear yes.

Each step was measured on fictional messages before use: the mood call's feedback label (13 of 14),
rule drafting without invented scope, a pairwise clash check (8 of 8) and the reading of the owner's
answer (8 of 8). Matching a removal request to a rule uses the rule's own words. One proposal waits
per chat for 15 minutes; an unclear answer lets it lapse. Nothing is saved, replaced or removed
without the owner's approval, and JARVIS confirms a change only after storage reports success.
"""

import asyncio
import json
import re
import time

from open_webui.models.config import Config
from open_webui.routers.ollama import get_api_key, get_ollama_url, resolve_api_config, send_request, strip_provider_model_prefix

from integrations.personaforge_preferences import _RULE_ACCESS, _RULE_ITEMS, delete_rule, save_rule, set_rules


PROPOSAL_TTL = 15 * 60
MAX_AMENDS = 2
FEEDBACK_NOTE_PREFIX = "(Rule note: "
_PROPOSALS = {}
_DISPLAYS = {}
DRAFT_PROMPT = (
    "Write the user's feedback about JARVIS as one standing rule for JARVIS, in"
    " the imperative, under 15 words. Keep only what the user said: add no"
    " conditions, reasons or alternatives they did not mention.")
DRAFT_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["rule"],
                "properties": {"rule": {"type": "string"}}}
CLASH_PROMPT = (
    "Two rules for an assistant are shown. Answer whether both can be followed"
    " in the same reply. clash: following the new rule means breaking the"
    " existing one. compatible: both can be followed together, even if they"
    " are about related things.")
CLASH_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["verdict"],
                "properties": {"verdict": {"type": "string", "enum": ["clash", "compatible"]}}}
APPROVAL_PROMPT = (
    "JARVIS asked whether to keep a proposed standing rule. Classify the"
    " user's reply. approve: a clear yes. decline: a clear no. amend: they want"
    " different wording or scope. unclear: anything else, including a change"
    " of subject.")
APPROVAL_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["answer"],
                   "properties": {"answer": {"type": "string",
                                             "enum": ["approve", "decline", "amend", "unclear"]}}}
REMOVAL = re.compile(r"\b(forget|drop|remove|delete|scrap|get rid of|no longer)\b.*\brules?\b|\brules? about\b", re.I)
STOP = frozenset("""the and for with about rule rules user users jarvis reply replies each once not don dont
you your that this then when from more any all are was were have has can will would should just again
also only very really please thanks""".split())
# Wording measured with the rule reply probe on the live model (fictional turns): offers 4 of 4 on the ordinary path
# and 4 of 6 on the casual path with OFFER_STYLE, declines 8 of 8, confirmations 6 of 6. The outlet covers the rest.
PROPOSE = {
    "add": ("The user has just given feedback about how you behave. Follow it in this reply. Then ask whether to keep"
            " it as a standing rule for future conversations: use the words 'standing rule' and include the rule in"
            " quotation marks, word for word: “{rule}”."),
    "replace": ("The user has just given feedback about how you behave. Follow it in this reply. Then ask whether to"
                " replace a standing rule: use the words 'standing rule' and include both rules in quotation marks,"
                " word for word: the old rule “{old}” and the new rule “{rule}”."),
    "remove": ("The user wants a standing rule dropped. It is not removed yet. Ask whether to remove it: use the words"
               " 'standing rule' and include the rule in quotation marks, word for word: “{old}”."),
}
DONE = {
    "add": ("“{rule}” is now saved as a standing rule. Tell the user it is saved, quoting it word for word, in one"
            " short sentence that addresses them as sir."),
    "replace": ("“{rule}” is now saved as a standing rule in place of “{old}”. Tell the user, quoting both word for"
                " word, in one short sentence that addresses them as sir."),
    "remove": ("“{old}” is no longer a standing rule. Tell the user it is removed, quoting it word for word, in one"
               " short sentence that addresses them as sir."),
}
# The answer is read against the question as the probe framed it, whatever wording JARVIS used.
QUESTION = {
    "add": "Shall I keep this as a standing rule: '{rule}'?",
    "replace": "Shall I replace the standing rule '{old}' with '{rule}'?",
    "remove": "Shall I remove the standing rule '{old}'?",
}
# Shown under the reply when JARVIS asked no question at all.
ASK = {
    "add": "Shall I keep “{rule}” as a standing rule?",
    "replace": "Shall I replace the standing rule “{old}” with “{rule}”?",
    "remove": "Shall I remove the standing rule “{old}”?",
}
SAME = ("The user asked to change the proposed rule, but the rule already covers that. Say so briefly, then ask again"
        " whether to keep it as a standing rule: use the words 'standing rule' and include the rule in quotation"
        " marks, word for word: “{rule}”.")
CONFIRM = ""
# Replaces the casual style on an offer turn, where its humour crowded out the question.
OFFER_STYLE = "Reply in one or two short, plain sentences."
ANSWER_STAGES = ("approve", "decline", "amend")
NOT_FOUND = ("The user asked to drop a standing rule, but none of the standing rules matches. Say plainly that"
             " no standing rule matched, so nothing was removed.")
FAILED = "Changing the standing rules failed, so nothing changed. Say so plainly in one sentence."
# Named explicitly: "nothing changed" alone was read as the rule staying in effect.
DECLINED = {
    "add": "The user answered no: “{rule}” is not kept as a standing rule and was not saved. Say only that, in a few plain words.",
    "replace": ("The user answered no: “{old}” stays a standing rule and “{rule}” was not saved. Say only that, in a few"
                " plain words."),
    "remove": "The user answered no: “{old}” stays a standing rule and was not removed. Say only that, in a few plain words.",
}
ANSWER_CUE = "Reply in one short, plain sentence."


def _plain(text):
    """Compare wording without quote style, case or a final full stop."""
    return " ".join(re.sub(r"[\"'“”‘’`]", "", text).casefold().split()).rstrip(".")


def _stems(text):
    return {word[:5] for word in re.findall(r"[a-z]{3,}", text.lower()) if word not in STOP}


async def _ask(request, system, schema, text, predict):
    async with asyncio.timeout(2.5):
        url, index = await get_ollama_url(request, "qwen3:14b")
        configs = await Config.get("ollama.api_configs", {})
        config = resolve_api_config(configs, index, url)
        response = await send_request(
            f"{url}/api/chat", key=get_api_key(index, url, configs), api_config=config, request=request,
            payload=json.dumps({
                "model": strip_provider_model_prefix("qwen3:14b", config.get("prefix_id")),
                "think": False, "stream": False, "format": schema,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
                "options": {"num_ctx": 12228, "temperature": 0, "num_predict": predict, "seed": 17},
            }),
        )
        return json.loads(response["message"]["content"])


async def _draft(request, text):
    rule = " ".join(str((await _ask(request, DRAFT_PROMPT, DRAFT_SCHEMA, text, 48)).get("rule") or "").split())
    return rule[:200] if 3 <= len(rule) else None


async def _proposal(request, latest, context):
    """Build add, replace or remove for a correction, or None when no rule can be drafted."""
    rules = _RULE_ITEMS.get()
    if REMOVAL.search(latest):  # A removal request never becomes a new rule.
        wanted = _stems(latest)
        scored = sorted(((len(wanted & _stems(text)), rule_id, text) for rule_id, text in rules), reverse=True)
        if scored and scored[0][0] >= 1:
            return {"kind": "remove", "rule": "", "target": scored[0][1], "old": scored[0][2]}
        return {"kind": "missing"}
    rule = await _draft(request, context)
    if not rule:
        return None
    related = [(rule_id, text) for rule_id, text in rules if _stems(text) & _stems(rule)][:3]
    verdicts = await asyncio.gather(*(
        _ask(request, CLASH_PROMPT, CLASH_SCHEMA, f"Existing rule: {text}\nNew rule: {rule}", 16) for _, text in related))
    for (rule_id, text), verdict in zip(related, verdicts):
        if verdict.get("verdict") == "clash":
            return {"kind": "replace", "rule": rule, "target": rule_id, "old": text}
    return {"kind": "add", "rule": rule, "target": None, "old": ""}


async def _apply(proposal):
    if proposal["kind"] in ("add", "replace"):
        new_id = await save_rule(proposal["rule"])
        items = [item for item in _RULE_ITEMS.get() if item[0] != proposal["target"]] + [(new_id, proposal["rule"])]
    else:
        items = [item for item in _RULE_ITEMS.get() if item[0] != proposal["target"]]
    if proposal["target"]:
        await delete_rule(proposal["target"])  # A replacement is saved first, so a failed delete loses nothing.
    set_rules(items)  # This reply already follows the change.


async def feedback_cue(request, reading, chat_id, latest, context, regenerating):
    """Return (cue or None, log summary) for this turn's rule proposal flow."""
    cue, summary = await _feedback_cue(request, reading, chat_id, latest, context, regenerating)
    if summary is not None:
        summary["ms"] = round((time.monotonic() - summary.pop("_started")) * 1000)
    return cue, summary


async def _feedback_cue(request, reading, chat_id, latest, context, regenerating):
    if regenerating or not chat_id or not _RULE_ACCESS.get() or not isinstance(latest, str):
        return None, None
    now = started = time.monotonic()
    for key in [key for key, value in _PROPOSALS.items() if now - value["at"] > PROPOSAL_TTL]:
        _PROPOSALS.pop(key, None)
    summary = {"_started": started}
    pending = _PROPOSALS.get(chat_id)
    try:
        if pending:
            asked = QUESTION[pending["kind"]].format(**pending)
            framed = f"Recent conversation:\nJARVIS: {asked}\n\nLatest user message:\n{latest}"
            answer = (await _ask(request, APPROVAL_PROMPT, APPROVAL_SCHEMA, framed, 16)).get("answer")
            summary.update(stage=answer, kind=pending["kind"])
            if answer == "approve":
                _PROPOSALS.pop(chat_id, None)
                try:
                    await _apply(pending)
                except Exception as error:  # Storage failure: say so, never claim the change.
                    summary.update(saved=False, error=f"{type(error).__name__}: {str(error)[:120]}")
                    return FAILED, summary
                summary["saved"] = True
                return DONE[pending["kind"]].format(**pending) + CONFIRM, summary
            if answer == "decline":
                _PROPOSALS.pop(chat_id, None)
                return DECLINED[pending["kind"]].format(**pending), summary
            if answer == "amend" and pending["rounds"] < MAX_AMENDS and pending["kind"] != "remove":
                # Framed as the drafter was measured: the conversation, then the latest message.
                rule = await _draft(request, f"Recent conversation:\nUser: {pending['feedback']}\nJARVIS: {asked}"
                                             f"\n\nLatest user message:\n{latest}")
                if rule:
                    same = _plain(rule) == _plain(pending["rule"])
                    pending.update(rule=rule, rounds=pending["rounds"] + 1, at=now)
                    summary["unchanged"] = same
                    return (SAME if same else PROPOSE[pending["kind"]]).format(**pending), summary
            _PROPOSALS.pop(chat_id, None)  # Unclear or exhausted: the proposal lapses quietly.
        removal = bool(REMOVAL.search(latest))
        if not removal and (not reading or reading.get("feedback") != "correction"):
            return None, summary if len(summary) > 1 else None
        proposal = await _proposal(request, latest, context)
        if not proposal:
            return None, summary if len(summary) > 1 else None
        if proposal["kind"] == "missing":
            summary.update(stage="not_found", kind="remove")
            return NOT_FOUND, summary
        proposal.update(feedback=latest, rounds=0, at=now)
        _PROPOSALS[chat_id] = proposal
        summary.update(stage="proposed", kind=proposal["kind"])
        return PROPOSE[proposal["kind"]].format(**proposal), summary
    except Exception as error:  # A failed step never blocks the reply.
        summary["error"] = f"{type(error).__name__}: {str(error)[:120]}"
        return None, summary


def rule_turn(chat_id, latest):
    """Whether an urgent-labelled turn still belongs to the rule flow: a pending answer or a removal request."""
    return bool(chat_id in _PROPOSALS or (isinstance(latest, str) and REMOVAL.search(latest)))


def display_line(proposal):
    """The exact wording under JARVIS's question, so the owner approves text they can see."""
    if proposal["kind"] == "replace":
        line, quoted = f"Current rule: “{proposal['old']}”\nProposed rule: “{proposal['rule']}”", (proposal["old"], proposal["rule"])
    elif proposal["kind"] == "remove":
        line, quoted = f"Rule to remove: “{proposal['old']}”", (proposal["old"],)
    else:
        line, quoted = f"Proposed rule: “{proposal['rule']}”", (proposal["rule"],)
    return line, quoted, ASK[proposal["kind"]].format(**proposal)


def remember_display(message_id, chat_id):
    proposal = _PROPOSALS.get(chat_id)
    if not proposal or not isinstance(message_id, str):
        return
    now = time.monotonic()
    for key in [key for key, value in _DISPLAYS.items() if now - value[-1] > PROPOSAL_TTL]:
        _DISPLAYS.pop(key, None)
    _DISPLAYS[message_id] = (*display_line(proposal), now)


def show_proposal(body):
    """Outlet: add the proposed wording under the finished reply unless the reply already quotes it."""
    messages = body.get("messages") or []
    reply = messages[-1] if messages and isinstance(messages[-1], dict) else {}
    if reply.get("role") != "assistant" or not reply.get("id") or reply.get("id") != body.get("id"):
        return body
    entry = _DISPLAYS.pop(reply["id"], None)
    content = reply.get("content")
    if not entry or not isinstance(content, str):
        return body
    line, quoted, question, _ = entry
    if "?" not in content:  # No question was asked: ask it, with the exact wording.
        line = question
    elif all(_plain(text) in _plain(content) for text in quoted):
        return body
    addition = f"\n\n{line}"
    reply["content"] = content.rstrip() + addition
    for item in reversed(reply.get("output") if isinstance(reply.get("output"), list) else []):
        if isinstance(item, dict) and item.get("type") == "message" and isinstance(item.get("content"), list):
            for part in reversed(item["content"]):
                if isinstance(part, dict) and part.get("type") == "output_text" and isinstance(part.get("text"), str):
                    part["text"] = part["text"].rstrip() + addition
                    return body
    return body


def add_feedback_note(message, cue):
    content = message.get("content")
    if not cue or message.get("role") != "user" or not isinstance(content, str) or FEEDBACK_NOTE_PREFIX in content:
        return False
    message["content"] = f"{content}\n\n{FEEDBACK_NOTE_PREFIX}{cue})"
    return True
