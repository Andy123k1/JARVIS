"""
title: JARVIS PersonaForge Regeneration Context
description: Supplies earlier visible alternatives for ordinary regeneration on the isolated PersonaForge preset.
version: 0.1.0
"""

import logging
from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError

from open_webui.models.chat_messages import ChatMessages
from open_webui.models.chats import Chats
from open_webui.utils.misc import add_or_update_system_message, get_output_text

from integrations.personaforge_bridge import regeneration_guidance


PILOT_MODEL = "jarvis-personaforge-pilot"
LOG = logging.getLogger(__name__)


def _is_saved_id(value):
    if not isinstance(value, str):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


async def _previous_replies(metadata, owner_id):
    if any(metadata.get(key) for key in (
        "task", "internal", "subagent", "automation_id", "assistant_message_id", "regeneration_message_id",
    )):
        return ()
    chat_id = metadata.get("chat_id")
    parent_id = metadata.get("user_message_id")
    current_id = metadata.get("message_id")
    if not all(_is_saved_id(message_id) for message_id in (chat_id, parent_id, current_id)):
        return ()

    chat = await Chats.get_chat_metadata_by_id(chat_id)
    if not chat or chat.user_id != owner_id or (chat.meta or {}).get("internal"):
        return ()

    turn = await ChatMessages.get_messages_map_by_message_ids(chat_id, [parent_id, current_id])
    parent = turn.get(parent_id) or {}
    current = turn.get(current_id) or {}
    if parent.get("role") != "user" or parent.get("user_id") != owner_id:
        return ()
    if (
        current.get("role") != "assistant" or current.get("done") is not False
        or current.get("parentId") != parent_id or current.get("model") != PILOT_MODEL
        or current.get("user_id") != owner_id
    ):
        return ()

    sibling_ids = [message_id for message_id in parent.get("childrenIds", []) if message_id != current_id][-12:]
    if not sibling_ids:
        return ()
    siblings = await ChatMessages.get_messages_map_by_message_ids(chat_id, sibling_ids)
    column = current.get("modelIdx") or 0
    replies = []
    for message_id in reversed(sibling_ids):
        message = siblings.get(message_id) or {}
        if (
            message.get("role") != "assistant" or message.get("done") is not True or message.get("error")
            or message.get("parentId") != parent_id or message.get("model") != PILOT_MODEL
            or message.get("user_id") != owner_id or (message.get("modelIdx") or 0) != column
        ):
            continue
        output = message.get("output")
        text = get_output_text(output) if output else message.get("content")
        if not isinstance(text, str) or "<details" in text:
            continue
        text = text.strip()[:420]
        if text and text not in replies:
            replies.append(text)
        if len(replies) == 3:
            break
    return tuple(replies)


class Filter:
    async def inlet(self, body: dict, __user__: dict, __metadata__: dict) -> dict:
        owner_id = __user__.get("id")
        if not owner_id or __user__.get("role") != "admin" or __metadata__.get("model_id") != PILOT_MODEL:
            return body
        try:
            replies = await _previous_replies(__metadata__, owner_id)
        except SQLAlchemyError:
            LOG.warning("JARVIS PersonaForge could not read the prior alternatives")
            return body
        if replies:
            body["messages"] = add_or_update_system_message(
                regeneration_guidance(replies), body["messages"], append=True,
            )
        return body
