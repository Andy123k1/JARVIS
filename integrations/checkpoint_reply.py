"""
title: JARVIS Checkpoint Reply
description: Shows and speaks the checkpoint draft or save receipt directly from the tool result.
version: 0.2.0
"""

import json
from uuid import uuid4

from open_webui.utils.misc import convert_output_to_messages, get_output_text, get_tool_results


class Filter:
    def stream(self, event: dict, __body__: dict | None = None) -> dict:
        if not isinstance(event, dict) or not isinstance(__body__, dict):
            return event
        choices = event.get("choices") or []
        if not choices or not isinstance(choices[0].get("delta"), dict):
            return event

        state = __body__.get("_jarvis_checkpoint_reply")
        if state is None:
            messages = __body__.get("messages") or []
            if not messages or messages[-1].get("role") != "tool":
                return event
            start = next(
                (index + 1 for index in range(len(messages) - 1, -1, -1)
                 if messages[index].get("role") == "user"),
                0,
            )
            text = self._checkpoint_text(messages[start:])
            if text is None:
                return event
            state = {"text": text, "sent": False}
            __body__["_jarvis_checkpoint_reply"] = state

        choice = choices[0]
        delta = choice["delta"]
        replacement = {"role": delta["role"]} if "role" in delta else {}
        replacement["content"] = "" if state["sent"] else state["text"]
        choice["delta"] = replacement
        if choice.get("finish_reason") == "tool_calls":
            choice["finish_reason"] = "stop"
        state["sent"] = True
        return event

    def outlet(self, body: dict) -> dict:
        messages = body.get("messages") or []
        if not messages:
            return body
        reply = messages[-1]
        if reply.get("role") != "assistant" or reply.get("id") != body.get("id"):
            return body
        output = reply.get("output")
        if not isinstance(output, list) or any(not isinstance(item, dict) for item in output):
            return body

        text = self._checkpoint_text(convert_output_to_messages(output))
        if text is None or get_output_text(output) == text:
            return body

        reply["content"] = text
        reply["output"] = [item for item in output if item.get("type") != "message"] + [{
            "type": "message",
            "id": f"msg_{uuid4().hex}",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": text}],
        }]
        return body

    def _checkpoint_text(self, messages: list[dict]) -> str | None:
        saves = get_tool_results(messages, "save_project_checkpoint")
        if saves:
            return self._save_reply(saves[-1])
        drafts = get_tool_results(messages, "propose_project_checkpoint")
        if len(drafts) == 1:
            return self._draft_reply(drafts[0])
        if drafts:
            return "I found more than one checkpoint draft, Sir. Please send that progress update again."
        return None

    @staticmethod
    def _draft_reply(result: str) -> str:
        try:
            draft = json.loads(result)
            review = draft.get("review")
            if isinstance(draft.get("proposal"), dict) and isinstance(review, str) and review.strip():
                return review
            if isinstance(draft.get("error"), str):
                return draft["error"]
        except (AttributeError, TypeError, ValueError):
            pass
        return "I couldn't prepare a checkpoint draft, Sir."

    @staticmethod
    def _save_reply(result: str) -> str:
        try:
            response = json.loads(result)
            receipt = response.get("save") or {}
            revision = receipt.get("revision")
            if receipt.get("status") == "saved" and type(revision) is int and revision > 0:
                return f"Saved the project checkpoint at revision {revision}, Sir."
            if isinstance(response.get("error"), str):
                return response["error"]
        except (AttributeError, TypeError, ValueError):
            pass
        return "I couldn't confirm the checkpoint save, Sir."
