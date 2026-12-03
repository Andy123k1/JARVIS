"""Provision the isolated workspace and return its scoped credential to the installer."""

import json
import sys
from urllib.request import Request, urlopen

from src.security import JWTParams, create_jwt


WORKSPACE_ID = "jarvis-experimental"
ATTRIBUTION = (
    "jarvis-user is the human and jarvis-assistant is the AI assistant. Keep the author of a message separate "
    "from the person it describes. If JARVIS says 'You like jazz', the preference belongs to the user, so omit "
    "it from the assistant's own observations. Under jarvis-assistant, keep evidence of the assistant's own "
    "behavior, interactions, suggestions, and commitments. Attribute reported tool results to the tool. "
    "Use the user's direct statements for observations about their interests, possessions, and projects. "
    "Skip routine test questions and recaps that add no durable fact about the target peer."
)
TYPED_MEMORY = (
    "Start each explicit observation with exactly one label: [fact] for a sourced fact, [preference] for a "
    "preference the target stated, [event] for a past event, [decision] for a recorded decision, [shared] for a "
    "shared experience, [behavior] for the target's own observable behavior, or [uncertain] for an ambiguity. "
    "A question or recap alone establishes no personal fact. Preserve dates, qualifiers and cited message indexes."
)
DREAM_GUIDANCE = (
    "Keep conclusions about the correct peer. Prefer newer explicit statements for current preferences and preserve "
    "dated history. Mark inferred tastes [preference], recurring patterns [behavior], and unresolved differences "
    "[uncertain]. Derive patterns from independent sources. Preserve owner-confirmed conclusions and peer card "
    "entries verbatim, including their label."
)
CONTEXT_GUIDANCE = (
    "Preserve who said or did what. Identify Andy as jarvis-user and JARVIS as jarvis-assistant. Distinguish quoted "
    "history, advice, current facts and unresolved conflicts. Keep relevant dates and evidence references."
)


def request(token, path, payload, *, method="POST"):
    http_request = Request(
        f"http://127.0.0.1:8000/v3{path}", json.dumps(payload).encode(),
        {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method=method,
    )
    with urlopen(http_request, timeout=5) as response:
        return json.load(response)


def configure_deriver(token):
    workspace = request(token, "/workspaces", {"id": WORKSPACE_ID, "auto": True})
    configuration = workspace["configuration"]
    before = json.dumps(configuration, sort_keys=True)
    for section, rule in (("reasoning", ATTRIBUTION), ("reasoning", TYPED_MEMORY), ("dream", DREAM_GUIDANCE),
                          ("peer_card", DREAM_GUIDANCE), ("summary", CONTEXT_GUIDANCE), ("dialectic", CONTEXT_GUIDANCE)):
        settings = configuration.setdefault(section, {})
        fallback = configuration.get("custom_instructions") if section != "peer_card" else None
        existing = settings.get("custom_instructions", fallback) or ""
        if rule not in existing:
            settings["custom_instructions"] = f"{existing}\n\n{rule}".strip()
    summary = configuration["summary"]
    summary.setdefault("enabled", True)
    short = summary.setdefault("messages_per_short_summary", 10)
    summary.setdefault("messages_per_long_summary", max(30, short + 1))
    if json.dumps(configuration, sort_keys=True) == before:
        return
    updated = request(token, f"/workspaces/{WORKSPACE_ID}", {"configuration": configuration}, method="PUT")
    for section in ("reasoning", "dream", "peer_card", "summary", "dialectic"):
        if updated["configuration"].get(section) != configuration.get(section):
            raise RuntimeError(f"Honcho did not confirm the updated {section} settings")


if __name__ == "__main__":
    admin = create_jwt(JWTParams(ad=True))
    if sys.argv[1:] == ["--backup-config"]:
        current = request(admin, "/workspaces", {"id": WORKSPACE_ID, "auto": True})
        print(json.dumps(current["configuration"]))
        raise SystemExit(0)
    configure_deriver(admin)
    if sys.argv[1:] == ["--configure-only"]:
        print("Honcho confirmed typed observations, peer card guidance, consolidation guidance and session summaries.")
        raise SystemExit(0)
    scoped = request(admin, f"/keys?workspace_id={WORKSPACE_ID}", {})["key"]
    for peer in ("jarvis-user", "jarvis-assistant"):
        request(scoped, f"/workspaces/{WORKSPACE_ID}/peers", {
            "id": peer, "configuration": {"observe_me": True},
        })
    print(json.dumps({"token": scoped}))
