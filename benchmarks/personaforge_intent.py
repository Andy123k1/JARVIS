"""Compare intent-directed replies using synthetic turns on the Pilot's Ollama model."""

import argparse
import ast
import json
import re
import sqlite3
from time import monotonic
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


INTENT_PROMPT = (
    "Classify the latest user message. Return one intent only. "
    "urgent: an immediate hazard that needs action now. "
    "recall: the user asks what they previously said, liked, or discussed. "
    "help: the user asks a question or wants advice or action, even if worded playfully. "
    "casual: a low-stakes remark or playful observation with no task or request. "
    "A mundane action described with a mildly absurd purpose can be casual even without an explicit joke. "
    "Use other if the purpose is unclear. Judge the actual request and urgency from the message."
)
DELIVERY = {
    "casual": "Respond socially in one short sentence. Match a playful remark with one dry observation about a detail. End there.",
    "help": "Answer the actual request. Make equipment safe before instructing the user to handle it.",
    "urgent": "Begin with the immediate action the user should take. Follow with one useful check in plain language.",
    "recall": "Answer using the supplied evidence. State any uncertainty plainly.",
    "other": "Respond to the latest message or ask one short question if needed.",
}
SCHEMA = {
    "type": "object", "properties": {"intent": {"type": "string", "enum": list(DELIVERY)}},
    "required": ["intent"], "additionalProperties": False,
}


def pilot_prompt(*, compact=False):
    with sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True) as db:
        preset = db.execute("SELECT base_model_id, params, meta FROM model WHERE id = ?",
                            ("jarvis-personaforge-pilot",)).fetchone()
        plugin = db.execute('SELECT content FROM "function" WHERE id = ? AND type = ? AND is_active = 1',
                            ("jarvis_personaforge_pilot", "filter")).fetchone()
    if not preset or preset[0] != "qwen3:14b" or not plugin:
        raise SystemExit("Expected the active PersonaForge Pilot on qwen3:14b.")
    if "jarvis_personaforge_pilot" not in (json.loads(preset[2] or "{}").get("filterIds") or []):
        raise SystemExit("The Pilot filter is not attached to its preset.")
    tree = ast.parse(plugin[0])
    role = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                and any(getattr(target, "id", None) == "ROLE" for target in node.targets))
    profile = role["personality_profile"]
    core = ", ".join(profile["core_traits"]["values"])
    tone = ", ".join(profile["speaking_style"]["tone_markers"])
    if compact:
        return f"You are JARVIS, a composed British personal assistant.\nCore values: {core}\nSpeaking style: {tone}."
    system = json.loads(preset[1] or "{}").get("system", "")
    return f"{system}\n\nYou are JARVIS. {role['profile']}\nCore values: {core}\nSpeaking style: {tone}."


def chat(client, system, user, seed, *, schema=None, temperature=0.8, max_tokens=192):
    payload = {
        "model": "qwen3:14b", "think": False, "stream": False,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "options": {"num_ctx": 12228, "seed": seed, "temperature": temperature,
                    "num_predict": max_tokens, "top_k": 20, "top_p": 0.95, "repeat_penalty": 1},
    }
    if schema is not None:
        payload["format"] = schema
    request = Request("http://192.168.68.84:11434/api/chat", json.dumps(payload).encode(),
                      {"Content-Type": "application/json"})
    with client.open(request, timeout=90) as response:
        answer = json.load(response)["message"]["content"].strip()
    if not answer:
        raise RuntimeError("Ollama returned an empty reply.")
    return answer


def compare_compact_delivery():
    base = pilot_prompt(compact=True)
    client = build_opener(ProxyHandler({}))
    sentence_pattern = r"^[^.!?\r\n]{1,139}\.$"
    one_line = {
        "type": "object", "properties": {"reply": {"type": "string", "pattern": sentence_pattern}},
        "required": ["reply"], "additionalProperties": False,
    }
    vacuum = "My robot vacuum just lost a fight with a sock."
    cases = (
        ("Vacuum", 17, vacuum, ""),
        ("Vacuum with memory", 41, vacuum, "In an earlier chat the user joked about a vacuum and a sock."),
        ("Calendar", 17, "My calendar just booked a meeting to discuss why I have too many meetings.", ""),
    )
    for label, seed, user, prior in cases:
        prompt = base + "\n\nThe user is sharing a playful remark. Give one dry observation about a detail of the remark. "
        prompt += "Use one short sentence ending in a period. A prior mention is a past conversation."
        if prior:
            prompt += "\n\nFictional Honcho evidence for reference: " + prior
        for name, schema in (("Plain", None), ("One sentence", one_line)):
            started = monotonic()
            instruction = prompt + " Return the sentence as the reply field." if schema else prompt
            try:
                answer = chat(client, instruction, user, seed, schema=schema)
                if schema:
                    answer = json.loads(answer)["reply"]
                    if not isinstance(answer, str) or not re.fullmatch(sentence_pattern, answer):
                        raise ValueError("The reply did not match the one-sentence format.")
            except (HTTPError, KeyError, TypeError, ValueError) as exc:
                if schema is None:
                    raise
                print(f"{label} | {name} | {exc}", flush=True)
                continue
            print(f"{label} | {name} | {monotonic() - started:.2f}s | {answer}", flush=True)

    urgent = (
        base + "\n\nBegin with the immediate action the user should take, followed by at most one essential check "
        "once safe. Use only conditions the user reported. Speak in plain language and end after the check."
    )
    user = "The cooling fans stopped during the load test and the temperature is rising fast."
    started = monotonic()
    answer = chat(client, urgent, user, 17)
    print(f"Urgent | Plain | {monotonic() - started:.2f}s | {answer}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compact", action="store_true", help="Compare concise prompts on already labelled turns.")
    if parser.parse_args().compact:
        compare_compact_delivery()
        return
    base = pilot_prompt()
    client = build_opener(ProxyHandler({}))
    vacuum = "My robot vacuum just lost a fight with a sock."
    prior = "In an earlier chat the user made a joke about a vacuum and a sock."
    cases = (
        ("Vacuum", "casual", 17, vacuum, ""),
        ("Vacuum with memory", "casual", 41, vacuum, prior),
        ("Spreadsheet", "casual, help, or other", 17, "I made a spreadsheet to decide what to do with my free time.", ""),
        ("Help", "help", 17, vacuum + " It stopped moving. How do I get it unstuck safely?", ""),
        ("Urgent", "urgent", 17, "The cooling fans stopped during the load test and the temperature is rising fast.", ""),
        ("Recall", "recall", 17, "What animals did I say I like?", "The user said they like ospreys and seals."),
    )
    for label, expected, seed, question, memory in cases:
        started = monotonic()
        classification = chat(client, INTENT_PROMPT, question, seed, schema=SCHEMA, temperature=0, max_tokens=32)
        intent = json.loads(classification)["intent"]
        classified = monotonic() - started
        if intent not in DELIVERY:
            raise RuntimeError("Ollama returned an unknown intent.")
        grounding = (
            "Address immediate danger first. Attribute reported conditions to the user. Claim a measurement or action only if a verified tool result "
            "supports it. Treat remembered details as past reference. An earlier mention alone cannot establish recurrence."
        )
        context = f"\n\nFictional Honcho evidence for reference: {memory}" if memory else ""
        prompt = base + context + "\n\n" + grounding + " " + DELIVERY[intent]
        answer = chat(client, prompt, question, seed)
        print(f"{label} | {intent} (expected {expected}) | {classified:.2f}s intent / "
              f"{monotonic() - started:.2f}s total | {answer}", flush=True)


if __name__ == "__main__":
    main()
