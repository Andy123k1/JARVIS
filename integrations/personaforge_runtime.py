"""Render the pinned PersonaForge profile for Open WebUI's native reply path."""

from copy import deepcopy
import json
from pathlib import Path


PROFILE = Path(__file__).resolve().parents[1] / "identity" / "personaforge_profile.json"
STYLE_HEADING = "**Strictly follow this speaking style (Style Matrix)**:"


def native_profile(native, role):
    fields = deepcopy(role["personality_profile"])
    fields["style_examples"] = deepcopy(role["style_examples"])
    return native.PersonalityProfile.from_dict(fields)


class _CapturePrompt:
    def chat(self, prompt):
        return prompt


def render_personality(native, role):
    profile = native_profile(native, role)
    agent = native.DualProcessAgent(_CapturePrompt(), language="en")
    rendered = agent.generate_styled_response("", profile, [], "", "User")
    _, start, after_heading = rendered.partition(STYLE_HEADING)
    style, end, _ = after_heading.partition("\nCurrent context:\n")
    if not start or not end:
        raise RuntimeError("Expected the pinned PersonaForge English style template.")

    values = ", ".join(profile.core_traits.values)
    return (
        f"You are {role['role_name']}. {role['profile']}\n\n"
        f"Core values: {values}\n\n"
        f"{STYLE_HEADING}{style.rstrip()}\n\n"
        "Write a fresh reply grounded in the details of the user's message. "
        "Use I, me, and my when the user refers to you as JARVIS. "
        "Use the conversation and verified tool results for claims about current project or equipment state."
    )


def load_personality():
    import personaforge

    role = json.loads(PROFILE.read_text(encoding="utf-8"))
    return render_personality(personaforge, role)
