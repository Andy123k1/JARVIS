"""Load the owner's standing rules for JARVIS from Honcho and render them for every Pilot reply.

A rule is an owner-confirmed statement on the assistant peer, saved with the Honcho manager's `add
jarvis-assistant` command. Only statements whose signature matches the owner's review key are used, so
Honcho's own conclusions about the assistant never become rules. Rules are read once a minute and kept in
this process; deleting one with the manager removes it within that minute.
"""

import asyncio
import contextvars
import hmac
import re
import time

RULE_PEER = "jarvis-assistant"
RULE_SIGNATURE = re.compile(r"^\[owner-confirmed:([0-9a-f]{64})\] ")
RULES_TTL = 60
MAX_RULES = 12
RULE_WIDTH = 200
RULES_HEADING = "Standing rules from the user; follow them unless the user asks otherwise in this message:"
RULES_NOTE_PREFIX = "(Standing rules: "
_RULES = contextvars.ContextVar("jarvis_pilot_rules", default=())
_RULE_CACHE = {"at": None, "rules": (), "error": None}


def verified_rules(items, review_key):
    """Return the texts of owner-confirmed statements about the assistant, oldest first."""
    rules = []
    for item in sorted((item for item in items or [] if isinstance(item, dict)),
                       key=lambda item: str(item.get("created_at") or "")):
        content = item.get("content")
        if item.get("observer_id") != RULE_PEER or item.get("observed_id") != RULE_PEER or not isinstance(content, str):
            continue
        signature = RULE_SIGNATURE.match(content)
        if not signature:
            continue
        text = content[signature.end():]
        expected = hmac.digest(review_key.encode(), f"{RULE_PEER}\n{text}".encode(), "sha256").hex()
        text = " ".join(text.split())[:RULE_WIDTH]
        if hmac.compare_digest(expected, signature.group(1)) and text and text not in rules:
            rules.append(text)
    return tuple(rules[:MAX_RULES])


def fetch_rules(call, token, review_key, timeout=1.0):
    """Read every owner-confirmed rule; `call` is the Honcho helper (token, path, payload, timeout)."""
    items, page, pages = [], 1, 1
    while page <= pages and page <= 5:
        result = call(token, f"/conclusions/list?page={page}&size=100",
                      {"filters": {"observer_id": RULE_PEER, "observed_id": RULE_PEER}}, timeout)
        items.extend(result.get("items") or [])
        pages = result.get("pages") or 1
        page += 1
    return verified_rules(items, review_key)


async def load_rules(call, token, review_key):
    """Cached rules for this reply; a failed read keeps the last good set."""
    now = time.monotonic()
    if _RULE_CACHE["at"] is None or now - _RULE_CACHE["at"] > RULES_TTL:
        try:
            _RULE_CACHE["rules"] = await asyncio.to_thread(fetch_rules, call, token, review_key)
            _RULE_CACHE["error"] = None
        except Exception as error:  # Rules are best effort; the reply never waits on a failure.
            _RULE_CACHE["error"] = f"{type(error).__name__}: {str(error)[:120]}"
        _RULE_CACHE["at"] = now
    _RULES.set(_RULE_CACHE["rules"])
    return _RULE_CACHE["rules"]


def rules_text():
    rules = _RULES.get()
    return RULES_HEADING + "\n" + "\n".join(f"- {rule}" for rule in rules) if rules else ""


def add_rules_note(message):
    """Repeat the rules briefly after the latest user message; measured to keep the address and drop offers."""
    rules, content = _RULES.get(), message.get("content")
    if not rules or message.get("role") != "user" or not isinstance(content, str) or RULES_NOTE_PREFIX in content:
        return False
    message["content"] = f"{content}\n\n{RULES_NOTE_PREFIX}{' '.join(rules)})"
    return True


async def load_pilot_rules(user, metadata, model):
    """Load the owner's rules for a Pilot turn in the owner's chat; any other turn gets none."""
    _RULES.set(())
    pilot = globals().get("PILOT_MODEL", "jarvis-personaforge-pilot")
    scope, call = globals().get("_scope"), globals().get("_call")
    if metadata.get("model_id") != pilot or not (scope and call):
        return ()
    found = await scope(user, metadata, model, model_id=pilot)
    if found is None:
        return ()
    return await load_rules(call, found[0], found[4])
