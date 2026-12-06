"""Memory gate: finalized-turn ingestion for the PersonaForge Pilot.

A turn becomes final when the owner sends the next message: the new message's parent is
the reply they kept, so abandoned regenerations are never ingested. Each final turn is
written to the existing two Honcho peers with stable source IDs (replays deduplicate).

Admission (from the live attribution audit and Friday's calendar incident):
- Casual remarks, memory questions, unclassified turns and any turn whose reply used a
  tool are stored as history only, in a separate `chat-UUID-history` session with
  reasoning disabled. They stay quotable but never become conclusions. A separate
  session is required: history-only records inside an observed session still reached
  later derivation as target-authored evidence in the pinned Honcho fixture.
- Other turns are stored in the chat's session. The user's message is observed. The
  assistant's reply is stored with reasoning disabled unless the owner enables it,
  because every suspect in the audit was a user interest the assistant had repeated
  and Honcho then attributed to the assistant.
"""

import asyncio
import logging
import re
import time

from open_webui.models.chat_messages import ChatMessages

from integrations.honcho_memory import PEERS, HonchoError, _call, _record, _scope, _text, _uuid
from integrations.personaforge_delivery import cached_intent
from integrations.personaforge_webui import PILOT_MODEL

GATE_LOG = logging.getLogger("jarvis_pilot_gate")
HISTORY_INTENTS = frozenset({"casual", "recall"})
INTENT_KEY = "jarvis_intent"
TOOL_ITEMS = frozenset({"function_call", "function_call_output", "tool_call", "tool_result"})
_PENDING = set()
HONCHO_HELPERS = ("PEERS", "HonchoError", "_call", "_record", "_scope", "_text", "_uuid")


def bind_honcho_helpers(namespace):
    """Use the helpers from the namespace where the installed Honcho code runs.

    Fresh bundles share one namespace. A Pilot assembled by the browser installer may run
    the Honcho module elsewhere; the gate then uses that module's own helpers. Returns the
    names that could not be found, in which case the gate stays inactive.
    """
    if not isinstance(namespace, dict):
        return list(HONCHO_HELPERS)
    missing = [name for name in HONCHO_HELPERS if name not in namespace]
    if not missing:
        globals().update({name: namespace[name] for name in HONCHO_HELPERS})
    return missing


def tool_activity(message):
    """True when the reply ran a tool, whatever the tool did."""
    output = message.get("output")
    if isinstance(output, list) and any(
        isinstance(item, dict) and item.get("type") in TOOL_ITEMS for item in output
    ):
        return True
    content = message.get("content")
    return isinstance(content, str) and "<details" in content and "tool_calls" in content


def admission(intent, reply):
    """Return (decision, reason): decision is "observe" or "history"."""
    if tool_activity(reply):
        return "history", "tool"
    if intent is None:
        return "history", "unclassified"
    if intent in HISTORY_INTENTS:
        return "history", intent
    return "observe", intent


def is_recall_turn(message):
    """A stored question about earlier conversations, or the answer to one, carries no new fact."""
    metadata = message.get("metadata") if isinstance(message, dict) else None
    return isinstance(metadata, dict) and metadata.get(INTENT_KEY) == "recall"


def skip_recall_turns(history):
    """Wrap Honcho's _history so search results from earlier recall turns are not evidence."""
    if getattr(history, "skips_recall_turns", False):
        return history

    def filtered(result, *args, **kwargs):
        if isinstance(result, list):
            result = [message for message in result if not is_recall_turn(message)]
        return history(result, *args, **kwargs)

    filtered.skips_recall_turns = True
    return filtered


def install_recall_filter(recall_context):
    """Apply skip_recall_turns where the installed Honcho recall looks up _history. Returns success."""
    namespace = getattr(recall_context, "__globals__", None)
    if not isinstance(namespace, dict) or not callable(namespace.get("_history")):
        return False
    namespace["_history"] = skip_recall_turns(namespace["_history"])
    return True

def _timestamp(record):
    value = record.get("timestamp")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        value = record.get("created_at")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    if value > 10 ** 17:
        return value / 10 ** 9
    if value > 10 ** 12:
        return value / 1000
    return value


def _as_message(record, message_id):
    message = dict(record)
    message["id"] = message_id
    message["timestamp"] = _timestamp(record)
    return message


async def finalized_turn(chat_id, user_message_id, owner_id):
    """Return the previous user message and the reply the owner continued from."""
    def owned(record, role):
        return record.get("role") == role and record.get("user_id") == owner_id

    current = (await ChatMessages.get_messages_map_by_message_ids(
        chat_id, [user_message_id])).get(user_message_id) or {}
    reply_id = current.get("parentId")
    if not owned(current, "user") or not _uuid(reply_id):
        return None
    reply = (await ChatMessages.get_messages_map_by_message_ids(chat_id, [reply_id])).get(reply_id) or {}
    prior_id = reply.get("parentId")
    if (not owned(reply, "assistant") or reply.get("done") is not True or reply.get("error")
            or reply.get("model") != PILOT_MODEL or not _uuid(prior_id)):
        return None
    prior = (await ChatMessages.get_messages_map_by_message_ids(chat_id, [prior_id])).get(prior_id) or {}
    if not owned(prior, "user"):
        return None
    return (prior_id, prior), (reply_id, reply)


async def ingest_finalized(user, metadata, model, classify, *, learn_from_assistant=False):
    """Write the turn the owner just continued from. Returns a metadata-only summary."""
    scope = await _scope(user, metadata, model, model_id=PILOT_MODEL)
    if scope is None:
        return {"status": "out_of_scope"}
    token, chat_id, message_id, _, _ = scope
    turn = await finalized_turn(chat_id, message_id, user["id"])
    if turn is None:
        return {"status": "no_final_turn"}
    (prior_id, prior), (reply_id, reply) = turn
    intent = cached_intent(prior_id)
    if intent is None:
        text = _text(prior)
        intent = await classify(text) if text else None
    decision, reason = admission(intent, reply)
    session = f"chat-{chat_id}" if decision == "observe" else f"chat-{chat_id}-history"
    records = [_record(_as_message(prior, prior_id), session), _record(_as_message(reply, reply_id), session)]
    if any(record is None for record in records):
        return {"status": "unrecordable", "decision": decision, "reason": reason}
    learn = [decision == "observe", decision == "observe" and learn_from_assistant]
    for record, enabled in zip(records, learn):
        record["configuration"] = {"reasoning": {"enabled": enabled}}
        # Honcho returns message metadata with search results, so recall can skip earlier recall turns.
        record.setdefault("metadata", {}).update({INTENT_KEY: intent or "unclassified", "jarvis_admission": reason})
    try:
        await asyncio.to_thread(_call, token, "/sessions", {
            "id": session, "peers": {peer: {"observe_me": True, "observe_others": True} for peer in PEERS.values()},
        }, 3)
        result = await asyncio.to_thread(_call, token, "/ingest", {"records": records}, 3)
    except HonchoError as error:
        return {"status": "honcho_error", "error": str(error), "decision": decision, "reason": reason}
    outcomes = [item.get("outcome") for item in (result or {}).get("records", []) if isinstance(item, dict)]
    return {"status": "written", "decision": decision, "reason": reason, "outcomes": outcomes,
            "learned": learn}


def schedule_ingest(user, metadata, model, classify, *, learn_from_assistant=False):
    """Run the gate after the reply starts, without delaying it. Logs metadata only."""
    async def run():
        started = time.monotonic()
        try:
            summary = await ingest_finalized(user, metadata, model, classify,
                                             learn_from_assistant=learn_from_assistant)
        except Exception as error:  # The gate never affects the reply.
            summary = {"status": "failed", "error": type(error).__name__}
        summary["ms"] = round((time.monotonic() - started) * 1000)
        GATE_LOG.warning("JARVIS Pilot memory gate %s", summary)

    task = asyncio.create_task(run())
    _PENDING.add(task)
    task.add_done_callback(_PENDING.discard)
    return task
