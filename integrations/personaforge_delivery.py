"""Select brief delivery for casual and urgent turns on the PersonaForge Pilot."""

import asyncio
import json

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from open_webui.models.config import Config
from open_webui.models.models import Models
from open_webui.routers.ollama import get_api_key, get_ollama_url, resolve_api_config, send_request, strip_provider_model_prefix
from open_webui.utils.misc import add_or_update_system_message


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
INTENT_PROMPT = (
    "Classify the latest user message. Return one intent only. "
    "urgent: an immediate hazard that needs action now. "
    "recall: the user asks what they previously said, liked, or discussed. "
    "help: the user asks a question or wants advice or action, even if worded playfully. "
    "casual: a low-stakes remark or playful observation with no task or request. "
    "A mundane action described with a mildly absurd purpose can be casual even without an explicit joke. "
    "Use other if the purpose is unclear. Judge the actual request and urgency from the message."
)
INTENTS = ("casual", "help", "urgent", "recall", "other")
INTENT_SCHEMA = {
    "type": "object", "properties": {"intent": {"type": "string", "enum": list(INTENTS)}},
    "required": ["intent"], "additionalProperties": False,
}
COMPACT_DELIVERY = {
    "casual": (
        "For a playful remark, give one dry observation about a detail of the remark. "
        "For an ordinary social remark, respond naturally. Use one short sentence ending in a period. "
        "Use any prior mention as a past conversation."
    ),
    "urgent": (
        "Begin with the immediate action the user should take, followed by at most one essential check once safe. "
        "Use only conditions the user reported. Speak in plain language and end after the check."
    ),
}


def compact_personality(role):
    profile = role["personality_profile"]
    core = ", ".join(profile["core_traits"]["values"])
    tone = ", ".join(profile["speaking_style"]["tone_markers"])
    return f"You are JARVIS, a composed British personal assistant.\nCore values: {core}\nSpeaking style: {tone}."


async def _pilot_intent(request, text):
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
            return intent if intent in INTENTS else None
    except (HTTPException, TimeoutError, ValueError, KeyError, TypeError, IndexError):
        return None


async def apply_pilot_delivery(body, metadata, model, request, personality, compact):
    if model.get("id") != "jarvis-personaforge-pilot":
        return body
    try:
        saved = await Models.get_model_by_id(model["id"])
    except SQLAlchemyError:
        saved = None
    if not saved or saved.params.model_dump().get("system") != PILOT_SYSTEM:
        return body

    messages = body.get("messages") or []
    if messages and request is not None and model.get("owned_by") == "ollama" and saved.base_model_id == "qwen3:14b":
        first, last = messages[0], messages[-1]
        system, text = first.get("content"), last.get("content")
        if (
            first.get("role") == "system" and isinstance(system, str) and personality in system
            and last.get("role") == "user" and isinstance(text, str) and 0 < len(text.strip()) <= 1600
            and not last.get("files") and not body.get("files") and not any(metadata.get(key) for key in (
                "task", "internal", "subagent", "automation_id", "regeneration_message_id", "assistant_message_id",
            ))
        ):
            intent = await _pilot_intent(request, text)
            if intent in COMPACT_DELIVERY:
                first["content"] = system.replace(personality, f"{compact}\n\n{COMPACT_DELIVERY[intent]}", 1)
                return body

    body["messages"] = add_or_update_system_message(PROJECT_CHECKPOINTS, messages)
    return body
