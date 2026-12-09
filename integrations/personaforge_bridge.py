"""Select evidence for the isolated PersonaForge pilot from Honcho's reply context."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
import contextvars
import json
import re


FACT_CATEGORIES = (
    "confirmed_personal_facts",
    "stated_preferences",
    "personal_facts",
    "previous_decisions",
    "historical_events",
    "shared_experiences",
    "uncertain_or_conflicting",
    "inferred_preferences",
    "memory_conclusions",
)
PEERS = {"user": "jarvis-user", "assistant": "jarvis-assistant"}


@dataclass(frozen=True)
class Evidence:
    kind: str
    subject: str
    text: str
    certainty: str
    source_ids: tuple[str, ...]
    observed_at: str | None = None
    complete: bool = False


def _dialectic_evidence(memory: Mapping[str, object]) -> Evidence | None:
    analysis = memory.get("memory_analysis")
    if not isinstance(analysis, Mapping):
        return None
    text = analysis.get("text")
    if not isinstance(text, str) or not text.strip():
        return None

    source_ids = []
    sources = analysis.get("sources")
    if isinstance(sources, Mapping):
        for kind in ("messages", "conclusions"):
            ids = sources.get(kind)
            if isinstance(ids, list):
                source_ids.extend(item for item in ids[:8] if isinstance(item, str) and item.strip())
    return Evidence("memory_analysis", PEERS["user"], text[:1000], "inferred", tuple(dict.fromkeys(source_ids)))


def select_evidence(memory: Mapping[str, object], *, exact_quote: bool = False) -> tuple[Evidence, ...]:
    """Keep relevant facts, excerpts and tentative analysis in a bounded evidence list."""
    selected: list[Evidence] = []
    seen: set[str] = set()
    for category in FACT_CATEGORIES:
        rows = memory.get(category)
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            subject, text, source = row.get("subject"), row.get("text"), row.get("id")
            if category in {"inferred_preferences", "memory_conclusions"} and subject != PEERS["user"]:
                continue
            if subject not in PEERS.values() or not isinstance(text, str) or not text.strip():
                continue
            if not isinstance(source, str) or not source or source in seen:
                continue
            sources = [source]
            for field in ("message_sources", "conclusion_sources"):
                links = row.get(field)
                if isinstance(links, list):
                    sources.extend(link for link in links[:6] if isinstance(link, str) and link)
            observed_at = row.get("time")
            certainty = row.get("certainty")
            selected.append(Evidence(
                category, subject, text[:420], certainty if isinstance(certainty, str) else "unknown",
                tuple(dict.fromkeys(sources)), observed_at if isinstance(observed_at, str) else None,
            ))
            seen.add(source)

    related = memory.get("related_session")
    excerpts = [memory.get("conversation_evidence")]
    if isinstance(related, dict):
        excerpts.append(related.get("messages"))
    speakers = PEERS if exact_quote else ("user",)
    kind = "quotation" if exact_quote else "user_message"
    for rows in excerpts:
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            speaker, text, source = row.get("speaker"), row.get("text"), row.get("source")
            if not isinstance(speaker, str) or speaker not in speakers or not isinstance(text, str) or not text.strip():
                continue
            if not isinstance(source, str) or not source or source in seen:
                continue
            observed_at = row.get("time")
            selected.append(Evidence(
                kind, PEERS[speaker], text[:420], "source_excerpt", (source,),
                observed_at if isinstance(observed_at, str) else None,
                complete=row.get("complete") is True and len(text) <= 420,
            ))
            seen.add(source)

    # Quote requests give the source excerpts room even when other evidence is present.
    if exact_quote:
        selected.sort(key=lambda item: item.kind != "quotation")
    elif (analysis := _dialectic_evidence(memory)) is not None:
        return (*selected[:11], analysis)
    return tuple(selected[:12])


def exact_assistant_quote(evidence: tuple[Evidence, ...], source_id: str) -> str | None:
    """Return the complete text of a previously resolved assistant message."""
    for item in evidence:
        if item.kind == "quotation" and item.subject == PEERS["assistant"] and item.source_ids == (source_id,):
            return item.text if item.complete else None
    return None


def format_evidence(evidence: tuple[Evidence, ...]) -> str:
    return json.dumps([asdict(item) for item in evidence], ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")


# What recall supplied to this turn, as counts only, for the decision log. Set per request.
_MEMORY_NOTE = contextvars.ContextVar("jarvis_pilot_memory_note", default=None)


def memory_summary(memory, evidence):
    """Counts by evidence kind and peer, and which deeper reads ran. No text."""
    if memory is None:
        return {"available": False}
    kinds, peers = {}, {}
    for item in evidence:
        kinds[item.kind] = kinds.get(item.kind, 0) + 1
        role = next((role for role, peer in PEERS.items() if peer == item.subject), "other")
        peers[role] = peers.get(role, 0) + 1
    return {"available": True, "items": len(evidence), "kinds": kinds, "peers": peers,
            "dialectic": isinstance(memory.get("memory_analysis"), Mapping),
            "related_session": bool(memory.get("related_session"))}


# First sentences of earlier replies to the current turn, recorded per request so the
# delivery step can use them once it knows the intent. Reset at the start of each request.
_EARLIER_IDEAS = contextvars.ContextVar("jarvis_pilot_earlier_ideas", default=())


def reset_earlier_ideas():
    _EARLIER_IDEAS.set(())


def earlier_ideas() -> tuple[str, ...]:
    return _EARLIER_IDEAS.get()


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0][:160]


def ideas_regeneration_note(points: tuple[str, ...]) -> str:
    """Live probe: idea-request chains repeating an idea fell from 3/4 to 0/4, with no copies."""
    items = ", ".join(
        json.dumps(point, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e")
        for point in points
    )
    return (f"These ideas were already suggested for this request: {items}. "
            "Suggest a clearly different idea; do not repeat or reword them.")


REGENERATION_APPROACHES = (
    "Anchor the reply in a different concrete detail or aspect of the situation.",
    "Change the angle of the response. Look at a different implication, viewpoint, or useful option grounded in the request.",
    "Change the conversational move. For example, where a prior reply explained the situation, give a fitting reaction or a different practical option if advice was requested.",
)


def regeneration_guidance(previous_replies: tuple[str, ...], *, branch: int = 1) -> str:
    """Ask for a fresh alternative without showing earlier wording Qwen could copy.

    Live probes on Qwen3 14B copied a full earlier reply supplied as reference text, and
    narrated the request ("Here's a different take"). Only the first three words of each
    earlier reply are passed, so the model can avoid the same opening.
    """
    _EARLIER_IDEAS.set(tuple(dict.fromkeys(
        point for point in (_first_sentence(reply) for reply in previous_replies) if point)))
    openings = []
    for reply in previous_replies:
        words = " ".join(reply.split()[:3])
        if words and words not in openings:
            openings.append(words)
    approach = REGENERATION_APPROACHES[(branch - 1) % len(REGENERATION_APPROACHES)]
    lines = ["The user asked for a new reply to the same message. Earlier replies exist, so write a fresh one "
             "with a different idea, structure and wording."]
    if openings:
        quoted = ", ".join(
            json.dumps(item, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e") for item in openings
        )
        lines.append(f"Earlier replies began with {quoted}. Begin with different words.")
    lines.append(approach)
    lines.append("Respond to the user directly. Never mention earlier replies, alternatives, takes or perspectives, "
                 "and do not announce what you are giving them.")
    lines.append("For factual recall, exact quotes, urgent guidance and verified tool results, keep the same facts, "
                 "requested wording and immediate actions.")
    return "\n".join(lines)
