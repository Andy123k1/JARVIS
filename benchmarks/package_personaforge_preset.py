"""Package the isolated PersonaForge preset as an Open WebUI import bundle."""

import argparse
import ast
from base64 import b64encode
import gzip
import json
from pathlib import Path
import subprocess
from textwrap import wrap

from benchmarks.personaforge_pilot import PINNED_REVISION, PROFILE


ROOT = PROFILE.parents[1]
FUNCTION_ID = "jarvis_personaforge_pilot"
PILOT_012_SYSTEM = (
    "You are JARVIS. Refer to yourself in the first person when the user asks about JARVIS.\n\n"
    "When asked where a project left off or what comes next, look up the checkpoint using its exact saved project key. "
    "Ask for the key if needed. Report the checkpoint or lookup error. Offer an update when the user reports a completed milestone and next step. "
    "Wait for explicit approval before saving and confirm the save after it succeeds.\n\n"
    "Use tools when they supply evidence needed for the request. For private system status, use the connected tool when available. "
    "Ask one focused question about the service if access is missing. Ground claims about actions and state in verified evidence. "
    "Preserve the source's attribution when using remembered details. Finish every turn with a visible reply. "
    "Keep commands plain and copyable and cite links exactly as returned."
)
BUNDLED_IMPORTS = {
    "personaforge.personality_model",
    "integrations.honcho_memory",
    "integrations.personaforge_bridge",
    "integrations.personaforge_delivery",
    "integrations.personaforge_runtime",
    "integrations.personaforge_webui",
    "integrations.personaforge_ingest",
    "integrations.personaforge_expression",
    "integrations.personaforge_preferences",
    "integrations.personaforge_feedback",
    "integrations.personaforge_perception",
    "integrations.personaforge_state",
    "integrations.personaforge_appraisal",
}


def module_source(path):
    module = ast.parse(path.read_text(encoding="utf-8"))
    if ast.get_docstring(module):
        module.body.pop(0)
    module.body = [
        node for node in module.body
        if not (isinstance(node, ast.ImportFrom) and node.module in BUNDLED_IMPORTS)
    ]
    return ast.unparse(module)


def build_bundle(checkout):
    revision = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"], check=True, capture_output=True, text=True,
    ).stdout.strip()
    if revision != PINNED_REVISION:
        raise SystemExit(f"Expected PersonaForge revision {PINNED_REVISION}.")
    subprocess.run(
        ["git", "-C", str(checkout), "diff", "--quiet", "HEAD", "--", "personaforge", "LICENSE"], check=True,
    )
    role = json.loads(PROFILE.read_text(encoding="utf-8"))
    model = json.loads(PROFILE.with_name("personaforge_preset.json").read_text(encoding="utf-8"))
    integrations = ROOT / "integrations"
    modules = (
        ("PersonaForge profile types", checkout / "personaforge/personality_model.py", ""),
        ("PersonaForge agent", checkout / "personaforge/dual_process_agent.py", ""),
        ("JARVIS evidence format", integrations / "personaforge_bridge.py", ""),
        ("JARVIS Honcho recall", integrations / "honcho_memory.py", "HonchoMemory = Filter"),
        ("JARVIS regeneration", integrations / "personaforge_webui.py", "Regeneration = Filter"),
        ("JARVIS style rendering", integrations / "personaforge_runtime.py", ""),
        ("JARVIS perception reader", integrations / "personaforge_perception.py", ""),
        ("JARVIS mood and expression", integrations / "personaforge_expression.py", ""),
        ("JARVIS standing rules", integrations / "personaforge_preferences.py", ""),
        ("JARVIS own state", integrations / "personaforge_state.py", ""),
        ("JARVIS selective appraisal", integrations / "personaforge_appraisal.py", ""),
        ("JARVIS rule proposals", integrations / "personaforge_feedback.py", ""),
        ("JARVIS turn-specific delivery", integrations / "personaforge_delivery.py", ""),
        ("JARVIS memory gate", integrations / "personaforge_ingest.py", ""),
        ("JARVIS pilot filter", integrations / "personaforge_preset.py", "PersonaForgePilot = Filter"),
    )
    sections = [
        '"""\ntitle: JARVIS PersonaForge Pilot\ndescription: Isolated Honcho and PersonaForge pilot with an optional memory gate.\n'
        'version: 0.6.2\n"""',
        f"# PersonaForge source at {PINNED_REVISION}, Apache-2.0.",
        "\n".join(f"# {line}" for line in (checkout / "LICENSE").read_text(encoding="utf-8").splitlines()),
        "from types import SimpleNamespace",
    ]
    for heading, path, alias in modules:
        sections.append(f"# {heading}\n{module_source(path)}")
        if alias:
            sections.append(alias)
    sections.append(
        f"ROLE = {role!r}\n\n"
        "class Filter(PersonaForgePilot):\n"
        "    def __init__(self):\n"
        "        native = SimpleNamespace(PersonalityProfile=PersonalityProfile, DualProcessAgent=DualProcessAgent)\n"
        "        super().__init__(personality=render_personality(native, ROLE), compact=compact_personality(ROLE))"
    )
    content = "\n\n".join(sections) + "\n"
    compile(content, "jarvis_personaforge_pilot.py", "exec")
    return {
        "format": "jarvis-personaforge-pilot-v1",
        "personaforge_revision": PINNED_REVISION,
        "function": {
            "id": FUNCTION_ID,
            "name": "JARVIS PersonaForge Pilot",
            "content": content,
            "meta": {"description": "Read-only Honcho recall and PersonaForge style for the isolated preset"},
        },
        "model": model,
    }


def build_update(bundle):
    delivery = module_source(ROOT / "integrations" / "personaforge_delivery.py")
    wrapper = """

# JARVIS Pilot compact delivery 0.1.3
_Pilot012 = Filter
class Filter(_Pilot012):
    async def inlet(self, body, __user__, __metadata__, __model__, __request__=None):
        body = await super().inlet(body, __user__, __metadata__, __model__)
        return await apply_pilot_delivery(body, __metadata__, __model__, __request__,
                                          self.personality, compact_personality(ROLE))
"""
    config = {
        "oldSystem": PILOT_012_SYSTEM,
        "system": bundle["model"]["params"]["system"],
        "patch": "\n\n" + delivery + wrapper + "\n",
    }
    return render_update(config, "personaforge_update.js.in")


def build_regeneration_update():
    bridge = ast.parse((ROOT / "integrations" / "personaforge_bridge.py").read_text(encoding="utf-8"))
    approach = next(node for node in bridge.body if isinstance(node, ast.Assign)
                    and any(getattr(target, "id", None) == "REGENERATION_APPROACHES" for target in node.targets))
    guidance = next(node for node in bridge.body if isinstance(node, ast.FunctionDef)
                    and node.name == "regeneration_guidance")
    adapter = module_source(ROOT / "integrations" / "personaforge_webui.py")
    patch = "\n\n".join((
        "# JARVIS Pilot approach regeneration 1\n_PilotBeforeRegeneration = Filter",
        ast.unparse(approach), ast.unparse(guidance), adapter,
        "Regeneration = Filter\nFilter = _PilotBeforeRegeneration",
    ))
    return render_update({"patch": "\n\n" + patch + "\n"}, "personaforge_regeneration_update.js.in")


PATCH_015_WRAPPER = """
_PilotBefore015 = Filter


class Filter(_PilotBefore015):
    async def inlet(self, body, __user__, __metadata__, __model__, __request__=None):
        body = own_system_prompt(body, __metadata__, __model__)
        body = await super().inlet(body, __user__, __metadata__, __model__, __request__)
        if __metadata__.get("model_id") != PILOT_MODEL or (__model__ or {}).get("id") != PILOT_MODEL:
            return body
        messages = body.get("messages") or []
        system = " ".join(str(message.get("content") or "") for message in messages
                          if isinstance(message, dict) and message.get("role") == "system")
        try:
            compact = compact_personality(ROLE)
        except Exception:
            compact = None
        if self.personality not in system and (compact is None or compact not in system):
            # Honcho returned no eligible context, so the base filter skipped the profile and regeneration.
            body["messages"] = add_or_update_system_message(self.personality, messages, append=True)
            regeneration = getattr(self, "regeneration", None)
            if regeneration is not None and "The user asked for a new reply to the same message" not in system:
                body = await regeneration.inlet(body, __user__, __metadata__)
        return body
"""
# Installed either as the full 0.1.3 bundle or as 0.1.2 plus the 0.1.3 in-place update.
UPDATE_015_ANY_OF = ("PersonaForgePilot = Filter", "# JARVIS Pilot compact delivery 0.1.3")
UPDATE_015_REQUIRED = (
    "# JARVIS Pilot approach regeneration 1",
    "async def apply_pilot_delivery(",
    "COMPACT_DELIVERY = ",
    "def regeneration_guidance(",
    "add_or_update_system_message",
    "PILOT_MODEL = ",
)


def top_level(path, *names):
    module = ast.parse(path.read_text(encoding="utf-8"))
    found = {}
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            found[node.name] = node
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if getattr(target, "id", None) in names:
                    found[target.id] = node
    missing = set(names) - found.keys()
    if missing:
        raise SystemExit(f"Missing definitions in {path.name}: {sorted(missing)}")
    return [ast.unparse(found[name]) for name in names]


# Each in-place updater reproduces exactly only at the commit that introduced it, because later
# commits change the module source it copies.


def build_015_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.1.5",
        *top_level(integrations / "personaforge_delivery.py", "COMPACT_DELIVERY"),
        *top_level(integrations / "personaforge_bridge.py", "REGENERATION_APPROACHES", "regeneration_guidance"),
        *top_level(integrations / "personaforge_preset.py", "own_system_prompt"),
        PATCH_015_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "required": list(UPDATE_015_REQUIRED),
              "anyOf": list(UPDATE_015_ANY_OF), "system": system}
    return render_update(config, "personaforge_015_update.js.in")


def build_016_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join(("# JARVIS Pilot 0.1.6", *top_level(integrations / "personaforge_delivery.py", "COMPACT_DELIVERY")))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system,
              "required": ["# JARVIS Pilot 0.1.5", "COMPACT_DELIVERY = ", "async def apply_pilot_delivery("]}
    return render_update(config, "personaforge_016_update.js.in")


def build_017_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.1.7\nimport contextvars\nimport logging\nimport time",
        *top_level(integrations / "personaforge_delivery.py", "PILOT_LOG", "_INTENT_NOTE", "SKIP_KEYS",
                   "_pilot_intent", "_ineligible", "_deliver", "_log_delivery", "apply_pilot_delivery"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.1.6", "PILOT_SYSTEM = ", "PROJECT_CHECKPOINTS = ", "INTENT_SCHEMA = ", "INTENT_PROMPT = ",
        "COMPACT_DELIVERY = ", "get_ollama_url", "send_request", "resolve_api_config", "Models", "SQLAlchemyError"]}
    return render_update(config, "personaforge_017_update.js.in")


def build_018_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join(("# JARVIS Pilot 0.1.8", *top_level(
        integrations / "personaforge_delivery.py", "ORDINARY_CLOSING", "_deliver")))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.1.7", "async def _deliver(", "def _ineligible(", "PROJECT_CHECKPOINTS = ",
        "COMPACT_DELIVERY = ", "_pilot_intent", "Models", "SQLAlchemyError"]}
    return render_update(config, "personaforge_018_update.js.in")


def build_019_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.1.9\nimport contextvars\nimport re",
        *top_level(integrations / "personaforge_bridge.py", "_EARLIER_IDEAS", "reset_earlier_ideas",
                   "earlier_ideas", "_first_sentence", "ideas_regeneration_note",
                   "REGENERATION_APPROACHES", "regeneration_guidance"),
        *top_level(integrations / "personaforge_delivery.py", "INTENT_PROMPT", "INTENTS", "INTENT_SCHEMA",
                   "_deliver", "_log_delivery"),
        *top_level(integrations / "personaforge_preset.py", "own_system_prompt"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.1.8", "ORDINARY_CLOSING", "async def _deliver(", "def _log_delivery(",
        "def regeneration_guidance(", "def own_system_prompt(", "INTENT_PROMPT = ", "_pilot_intent",
        "add_or_update_system_message"]}
    return render_update(config, "personaforge_019_update.js.in")


PATCH_020_WRAPPER = """
from pydantic import BaseModel as _GateBaseModel

_PilotBefore020 = Filter
_GateBaseValves = getattr(_PilotBefore020, "Valves", None) or _GateBaseModel


class Filter(_PilotBefore020):
    class Valves(_GateBaseValves):
        memory_gate: bool = False
        learn_from_assistant_replies: bool = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.valves = self.Valves()
        honcho = type(getattr(self, "honcho", None))
        spaces = [getattr(getattr(honcho, name, None), "__globals__", None)
                  for name in ("outlet", "__init__", "inlet", "recall_context")]
        space = next((ns for ns in spaces if isinstance(ns, dict) and "_scope" in ns), None)
        self.gate_missing = bind_honcho_helpers(space)

    async def inlet(self, body, __user__, __metadata__, __model__, __request__=None):
        body = await super().inlet(body, __user__, __metadata__, __model__, __request__)
        if getattr(self.valves, "memory_gate", False) and __metadata__.get("model_id") == PILOT_MODEL:
            if self.gate_missing:
                GATE_LOG.warning("JARVIS Pilot memory gate inactive; missing %s", self.gate_missing)
            else:
                schedule_ingest(__user__, __metadata__, __model__, lambda text: _pilot_intent(__request__, text),
                                learn_from_assistant=getattr(self.valves, "learn_from_assistant_replies", False))
        return body
"""


def build_020_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.2.0\nimport asyncio\nimport logging\nimport re\nimport time",
        *top_level(integrations / "personaforge_delivery.py", "TOOL_APPROVAL", "_INTENT_CACHE", "INTENT_TTL",
                   "remember_intent", "cached_intent", "_deliver"),
        module_source(integrations / "personaforge_ingest.py"),
        PATCH_020_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.1.9", "PILOT_MODEL = ", "async def _deliver(", "_pilot_intent", "HonchoMemory",
        "ORDINARY_CLOSING", "ideas_regeneration_note", "add_or_update_system_message"]}
    return render_update(config, "personaforge_020_update.js.in")


def build_021_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join(("# JARVIS Pilot 0.2.1", *top_level(
        integrations / "personaforge_delivery.py", "INTENT_PROMPT", "INTENTS", "INTENT_SCHEMA", "COMPACT_DELIVERY")))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.2.0", "INTENT_PROMPT = ", "INTENT_SCHEMA = ", "COMPACT_DELIVERY = ",
        "_pilot_intent", "remember_intent", "HISTORY_INTENTS", "def admission("]}
    return render_update(config, "personaforge_021_update.js.in")


def build_022_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join(("# JARVIS Pilot 0.2.2", *top_level(
        integrations / "personaforge_delivery.py", "LATE_NOTE_INTENTS", "LATE_NOTE_PREFIX", "add_late_note",
        "_deliver", "_log_delivery")))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.2.1", "async def _deliver(", "def _log_delivery(", "def remember_intent(",
        "COMPACT_DELIVERY = ", "TOOL_APPROVAL = ", "ORDINARY_CLOSING", "ideas_regeneration_note", "earlier_ideas"]}
    return render_update(config, "personaforge_022_update.js.in")


PATCH_023_FILTER = """
_RECALL_FILTER = install_recall_filter(getattr(HonchoMemory, "recall_context", None))
logging.getLogger("jarvis_pilot_gate").warning("JARVIS Pilot recall filter %s",
                                               "installed" if _RECALL_FILTER else "unavailable")
"""


def build_023_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.2.3\nimport logging",
        *top_level(integrations / "personaforge_ingest.py", "INTENT_KEY", "is_recall_turn", "skip_recall_turns",
                   "install_recall_filter", "ingest_finalized"),
        PATCH_023_FILTER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.2.2", "async def ingest_finalized(", "def admission(", "def schedule_ingest(",
        "def finalized_turn(", "def cached_intent(", "HonchoMemory"]}
    return render_update(config, "personaforge_023_update.js.in")


def build_030_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.3.0\nimport asyncio\nimport json\nimport time",
        module_source(integrations / "personaforge_expression.py"),
        *top_level(integrations / "personaforge_delivery.py", "add_mood_note", "add_late_note", "_deliver",
                   "_log_delivery"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.2.3", "async def _pilot_intent(", "def remember_intent(", "LATE_NOTE_PREFIX = ",
        "COMPACT_DELIVERY = ", "_INTENT_NOTE = ", "earlier_ideas", "def _log_delivery("]}
    return render_update(config, "personaforge_030_update.js.in")


def build_031_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.3.1",
        *top_level(integrations / "personaforge_expression.py", "expression_for"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.3.0", "def expression_for(", "_CHAT_STATE = ", "CARRY_TTL = ", "GUARDED_MOODS = ",
        "MOOD_CUES = ", "CHECK_IN = "]}
    return render_update(config, "personaforge_031_update.js.in")


def build_032_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.3.2",
        *top_level(integrations / "personaforge_expression.py", "MOOD_CUES", "reading_for_intent"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.3.1", "async def _deliver(", "def expression_for(", "MOOD_CUES = ",
        "GUARDED_CASUAL", "def add_mood_note(", "def _pilot_mood("]}
    return render_update(config, "personaforge_032_update.js.in")


PATCH_033_WRAPPER = """
_PilotBefore033 = Filter


class Filter(_PilotBefore033):
    async def inlet(self, body, __user__, __metadata__, __model__, __request__=None):
        try:
            await load_pilot_rules(__user__, __metadata__, __model__)
        except Exception:  # Standing rules never block a reply.
            _RULES.set(())
        return await super().inlet(body, __user__, __metadata__, __model__, __request__)
"""


def build_033_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.3.3\nimport asyncio\nimport contextvars\nimport hmac\nimport re\nimport time",
        module_source(integrations / "personaforge_preferences.py"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver", "_log_delivery"),
        PATCH_033_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.3.2", "async def _deliver(", "def _log_delivery(", "def reading_for_intent(",
        "def add_mood_note(", "PILOT_MODEL = ", "class Filter("]}
    return render_update(config, "personaforge_033_update.js.in")


def build_034_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join(("# JARVIS Pilot 0.3.4", *top_level(integrations / "personaforge_delivery.py", "_log_delivery")))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.3.3", "def _log_delivery(", "RULES_NOTE_PREFIX = ", "_RULE_CACHE = ", "_RULES = "]}
    return render_update(config, "personaforge_034_update.js.in")


def build_040_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.0\nimport asyncio\nimport contextvars\nimport hmac\nimport json\nimport re\nimport time",
        *top_level(integrations / "personaforge_expression.py", "FEEDBACK_RULES", "FEEDBACK", "MOOD_PROMPT",
                   "MOOD_SCHEMA", "_pilot_mood"),
        module_source(integrations / "personaforge_preferences.py"),
        module_source(integrations / "personaforge_feedback.py"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver", "_log_delivery"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.3.4", "async def _deliver(", "def _log_delivery(", "async def _pilot_mood(",
        "MOOD_RULES = ", "async def load_pilot_rules(", "def recent_context(", "def expression_for(",
        "GUARDED_CASUAL", "class Filter("]}
    return render_update(config, "personaforge_040_update.js.in")


def build_041_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.1",
        *top_level(integrations / "personaforge_feedback.py", "DRAFT_PROMPT", "NOT_FOUND", "_proposal",
                   "_feedback_cue", "rule_turn"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.0", "async def _feedback_cue(", "def add_feedback_note(", "async def _deliver(",
        "_PROPOSALS = ", "QUESTION = ", "REMOVAL = "]}
    return render_update(config, "personaforge_041_update.js.in")


def build_042_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.2",
        *top_level(integrations / "personaforge_feedback.py", "PROPOSE", "CONFIRM", "ANSWER_STAGES"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.1", "def rule_turn(", "async def _deliver(", "PROPOSE = ", "CONFIRM = ",
        "async def _feedback_cue("]}
    return render_update(config, "personaforge_042_update.js.in")


PATCH_043_WRAPPER = """
_PilotBefore043 = Filter


class Filter(_PilotBefore043):
    def outlet(self, body: dict) -> dict:
        try:
            return show_proposal(body)
        except Exception:  # The display line is a convenience; the reply stands without it.
            return body
"""


def build_043_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.3",
        *top_level(integrations / "personaforge_feedback.py", "DECLINED", "ANSWER_CUE", "_DISPLAYS", "display_line",
                   "remember_display", "show_proposal"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
        PATCH_043_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.2", "ANSWER_STAGES = ", "async def _deliver(", "_PROPOSALS = ", "PROPOSAL_TTL = ",
        "class Filter("]}
    return render_update(config, "personaforge_043_update.js.in")


def build_044_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.4",
        *top_level(integrations / "personaforge_feedback.py", "SAME", "_plain", "_feedback_cue", "show_proposal"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.3", "def show_proposal(", "async def _feedback_cue(", "QUESTION = ", "MAX_AMENDS = "]}
    return render_update(config, "personaforge_044_update.js.in")


def build_045_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.5",
        *top_level(integrations / "personaforge_feedback.py", "DECLINED", "_feedback_cue"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.4", "async def _feedback_cue(", "SAME = ", "def _plain(", "QUESTION = "]}
    return render_update(config, "personaforge_045_update.js.in")


def build_046_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.6",
        *top_level(integrations / "personaforge_feedback.py", "PROPOSE", "DONE", "ASK", "SAME", "CONFIRM",
                   "OFFER_STYLE", "DECLINED", "display_line", "remember_display", "show_proposal"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.5", "def remember_display(", "def _plain(", "QUESTION = ", "async def _feedback_cue(",
        "ANSWER_CUE = ", "async def _deliver("]}
    return render_update(config, "personaforge_046_update.js.in")


PATCH_047_WRAPPER = """
_select_evidence_before_047 = select_evidence


def select_evidence(memory, *, exact_quote=False):
    \"\"\"Both install layouts call this global; recording here leaves their memory handling unchanged.\"\"\"
    evidence = _select_evidence_before_047(memory, exact_quote=exact_quote)
    try:
        _MEMORY_NOTE.set(memory_summary(memory, evidence))
    except Exception:  # Diagnostics never block a reply.
        pass
    return evidence


_PilotBefore047 = Filter


class Filter(_PilotBefore047):
    async def inlet(self, body: dict, __user__: dict, __metadata__: dict, __model__: dict, __request__=None) -> dict:
        _MEMORY_NOTE.set({"available": False})  # Replaced once recall supplies evidence.
        return await super().inlet(body, __user__, __metadata__, __model__, __request__)

    def outlet(self, body: dict) -> dict:
        try:
            body = show_proposal(body)
        except Exception:  # The display line is a convenience; the reply stands without it.
            pass
        try:
            log_outcome(body)
        except Exception:  # Diagnostics never block a reply.
            pass
        return body
"""


def build_047_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.7\nfrom collections.abc import Mapping\nimport contextvars\nfrom datetime import datetime, timezone"
        "\nimport hashlib\nimport json\nimport re",
        *top_level(integrations / "personaforge_bridge.py", "_MEMORY_NOTE", "memory_summary"),
        *top_level(integrations / "personaforge_delivery.py", "short_id", "_now", "log_outcome", "_log_delivery"),
        PATCH_047_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.6", "def show_proposal(", "def _log_delivery(", "def select_evidence(", "class Filter("]}
    return render_update(config, "personaforge_047_update.js.in")


PATCH_048_WRAPPER = """
_PilotBefore048 = Filter


class Filter(_PilotBefore048):
    class Valves(_PilotBefore048.Valves):
        # The owner's private perception labels (JSON); never committed. Empty keeps the earlier mood call.
        perception_examples: str = ""
        perception_max_examples: int = 100

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.valves = self.Valves()

    async def inlet(self, body: dict, __user__: dict, __metadata__: dict, __model__: dict, __request__=None) -> dict:
        try:
            set_reader(self.valves.perception_examples, self.valves.perception_max_examples, recent_context,
                       FEEDBACK_RULES)
        except Exception:  # A bad setting leaves the earlier mood call in place.
            pass
        return await super().inlet(body, __user__, __metadata__, __model__, __request__)
"""


def build_048_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.8\nimport asyncio\nimport json\nimport time",
        module_source(integrations / "personaforge_perception.py"),
        *top_level(integrations / "personaforge_expression.py", "_pilot_mood", "_reader_mood", "_basic_mood",
                   "level_of", "reading_for_intent", "expression_for"),
        *top_level(integrations / "personaforge_delivery.py", "_log_delivery"),
        PATCH_048_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.7", "async def _pilot_mood(", "def expression_for(", "def reading_for_intent(",
        "def _log_delivery(", "def recent_context(", "FEEDBACK_RULES = ", "MOOD_PROMPT = ", "class Filter("]}
    return render_update(config, "personaforge_048_update.js.in")


def build_049_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.9",
        *top_level(integrations / "personaforge_delivery.py", "_deliver", "_log_delivery"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.8", "async def _deliver(", "def _log_delivery(", "def set_reader(", "_READER = ",
        "def level_of(", "class Filter("]}
    return render_update(config, "personaforge_049_update.js.in")


PATCH_0410_WRAPPER = """
_PilotBefore0410 = Filter


class Filter(_PilotBefore0410):
    class Valves(_PilotBefore0410.Valves):
        # Seconds the reader may take (1-8); the first message after the model unloads needs about 3-4 s.
        perception_timeout: float = 4.0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.valves = self.Valves()

    async def inlet(self, body: dict, __user__: dict, __metadata__: dict, __model__: dict, __request__=None) -> dict:
        try:
            set_reader(self.valves.perception_examples, self.valves.perception_max_examples, recent_context,
                       FEEDBACK_RULES, self.valves.perception_timeout)
        except Exception:  # A bad setting leaves the earlier mood call in place.
            pass
        return await super().inlet(body, __user__, __metadata__, __model__, __request__)
"""


def build_0410_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.10\nimport asyncio\nimport json\nimport time",
        module_source(integrations / "personaforge_perception.py"),
        *top_level(integrations / "personaforge_expression.py", "_reader_mood"),
        *top_level(integrations / "personaforge_delivery.py", "CAPABILITY", "CAPABILITY_NOTE", "add_capability_note",
                   "_deliver", "_log_delivery"),
        PATCH_0410_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.9", "async def _deliver(", "def _log_delivery(", "def set_reader(", "_READER = ",
        "async def _reader_mood(", "perception_examples", "class Filter("]}
    return render_update(config, "personaforge_0410_update.js.in")


def build_0411_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.4.11",
        *top_level(integrations / "personaforge_delivery.py", "CAPABILITY_NOTE"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.10", "CAPABILITY_NOTE = ", "def add_capability_note(", "async def _deliver(",
        "class Filter("]}
    return render_update(config, "personaforge_0411_update.js.in")


def build_050_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.0\nimport json\nimport os\nimport re\nimport time\nfrom pathlib import Path",
        module_source(integrations / "personaforge_state.py"),
        *top_level(integrations / "personaforge_delivery.py", "STATE_NOTE_PREFIX", "_STATE_BASE", "_LAST_OUTCOME",
                   "state_base", "remember_outcome", "jarvis_state", "add_state_note", "_deliver", "log_outcome",
                   "_log_delivery"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.4.11", "async def _deliver(", "def log_outcome(", "def _log_delivery(",
        "CAPABILITY_NOTE = ", "def add_capability_note(", "def feedback_cue(", "ROLE = ", "class Filter("]}
    return render_update(config, "personaforge_050_update.js.in")


def build_051_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.1\nimport re",
        *top_level(integrations / "personaforge_state.py", "STATE_ACTIVE_PROBLEM", "STATE_RESOLVED",
                   "state_active_problem"),
        *top_level(integrations / "personaforge_delivery.py", "jarvis_state", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.0", "def jarvis_state(", "def state_turn(", "def state_lines(", "async def _deliver(",
        "STATE_NOTE_PREFIX = ", "class Filter("]}
    return render_update(config, "personaforge_051_update.js.in")


def build_052_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.2\nimport time",
        *top_level(integrations / "personaforge_state.py", "state_lines"),
        *top_level(integrations / "personaforge_delivery.py", "_BREAK_OFFERED", "BREAK_REPEAT_AFTER", "jarvis_state",
                   "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.1", "def state_active_problem(", "STATE_RESOLVED = ", "def jarvis_state(",
        "def state_lines(", "async def _deliver(", "STATE_STRONG_AT = ", "class Filter("]}
    return render_update(config, "personaforge_052_update.js.in")


def build_053_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.3",
        *top_level(integrations / "personaforge_delivery.py", "VOICE", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.2", "_BREAK_OFFERED = ", "def jarvis_state(", "def add_state_note(", "async def _deliver(",
        "CAPABILITY = ", "class Filter("]}
    return render_update(config, "personaforge_053_update.js.in")


def build_054_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.4\nimport time",
        *top_level(integrations / "personaforge_expression.py", "CARRY_WEIGHT", "CARRY_FLOOR", "expression_for"),
        *top_level(integrations / "personaforge_delivery.py", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.3", "VOICE = ", "def state_decay(", "STATE_CORRECTION = ", "def expression_for(",
        "_CHAT_STATE = ", "_DAY_STATE = ", "async def _deliver(", "class Filter("]}
    return render_update(config, "personaforge_054_update.js.in")


def build_055_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.5.5",
        *top_level(integrations / "personaforge_delivery.py", "VOICE_EXAMPLES", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.4", "VOICE = ", "CARRY_FLOOR = ", "def expression_for(", "async def _deliver(",
        "class Filter("]}
    return render_update(config, "personaforge_055_update.js.in")


PATCH_060_WRAPPER = """
_PilotBefore060 = Filter


class Filter(_PilotBefore060):
    class Valves(_PilotBefore060.Valves):
        # M4: one extra call on selected turns (about 13% of the labelled messages) to plan the reply; off keeps M3.
        selective_appraisal: bool = True
        appraisal_timeout: float = 2.5

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.valves = self.Valves()

    async def inlet(self, body: dict, __user__: dict, __metadata__: dict, __model__: dict, __request__=None) -> dict:
        try:
            set_appraisal(self.valves.selective_appraisal, self.valves.appraisal_timeout)
        except Exception:  # A bad setting leaves the appraisal as it was.
            pass
        return await super().inlet(body, __user__, __metadata__, __model__, __request__)
"""


def build_060_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.6.0\nimport asyncio\nimport json\nimport re\nimport time",
        module_source(integrations / "personaforge_appraisal.py"),
        *top_level(integrations / "personaforge_delivery.py", "_APPRAISAL", "APPRAISAL_EVIDENCE", "set_appraisal",
                   "_appraise", "run_appraisal", "add_appraisal_note", "_deliver", "_log_delivery"),
        PATCH_060_WRAPPER.strip(),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.5.5", "VOICE_EXAMPLES = ", "def state_active_problem(", "def jarvis_state(",
        "async def _deliver(", "def _log_delivery(", "get_ollama_url", "ROLE = ", "class Filter("]}
    return render_update(config, "personaforge_060_update.js.in")


def build_062_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.6.2\nimport re",
        *top_level(integrations / "personaforge_appraisal.py", "STRATEGY_NOTES"),
        *top_level(integrations / "personaforge_delivery.py", "EXACT_DATA", "exact_data_turn", "_deliver"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.6.1", "def verified_key_fact(", "APPRAISAL_FACTS = ", "APPRAISAL_EVIDENCE = ",
        "def add_appraisal_note(", "class Filter("]}
    return render_update(config, "personaforge_062_update.js.in")


def build_061_update():
    integrations = ROOT / "integrations"
    patch = "\n\n".join((
        "# JARVIS Pilot 0.6.1\nimport re",
        *top_level(integrations / "personaforge_appraisal.py", "verified_key_fact", "guard_strategy", "appraisal_context"),
        *top_level(integrations / "personaforge_delivery.py", "APPRAISAL_FACTS", "run_appraisal"),
    ))
    delivery = ast.parse((integrations / "personaforge_delivery.py").read_text(encoding="utf-8"))
    system = next(ast.literal_eval(node.value) for node in delivery.body if isinstance(node, ast.Assign)
                  and any(getattr(target, "id", None) == "PILOT_SYSTEM" for target in node.targets))
    config = {"patch": "\n\n" + patch + "\n", "system": system, "required": [
        "# JARVIS Pilot 0.6.0", "def appraisal_trigger(", "def shows_outage(", "def appraisal_note(",
        "async def run_appraisal(", "APPRAISAL_EVIDENCE = ", "class Filter("]}
    return render_update(config, "personaforge_061_update.js.in")


def render_update(config, template_name):
    compile(config["patch"], "jarvis_pilot_update.py", "exec")
    packed = b64encode(gzip.compress(json.dumps(config).encode(), mtime=0)).decode()
    data = ",\n".join(f'    "{line}"' for line in wrap(packed, 104))
    template = Path(__file__).with_name(template_name).read_text(encoding="utf-8")
    return template.replace("__PAYLOAD__", data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Local checkout of the pinned PersonaForge revision")
    parser.add_argument("output", type=Path, help="Output JSON bundle or browser updater")
    update = parser.add_mutually_exclusive_group()
    update.add_argument("--update-from-012", action="store_true", help="Generate the scoped updater to 0.1.3")
    update.add_argument("--update-regeneration", action="store_true", help="Upgrade regeneration on an installed Pilot")
    update.add_argument("--update-to-062", action="store_true",
                        help="write the in-place update from the installed 0.6.1 to 0.6.2 (exact-data voice gate)")
    update.add_argument("--update-to-061", action="store_true",
                        help="write the in-place update from the installed 0.6.0 to 0.6.1 (appraisal facts and guards)")
    update.add_argument("--update-to-060", action="store_true",
                        help="write the in-place update from the installed 0.5.5 to 0.6.0 (M4 selective appraisal)")
    update.add_argument("--update-to-055", action="store_true",
                        help="write the in-place update from the installed 0.5.4 to 0.5.5 (voice examples on help turns)")
    update.add_argument("--update-to-054", action="store_true",
                        help="write the in-place update from the installed 0.5.3 to 0.5.4 (mood carry fades; I'm fine ends it)")
    update.add_argument("--update-to-053", action="store_true",
                        help="write the in-place update from the installed 0.5.2 to 0.5.3 (JARVIS's voice on help turns)")
    update.add_argument("--update-to-052", action="store_true",
                        help="write the in-place update from the installed 0.5.1 to 0.5.2 (break line as a plan, once)")
    update.add_argument("--update-to-051", action="store_true",
                        help="write the in-place update from the installed 0.5.0 to 0.5.1 (problems carry over messages)")
    update.add_argument("--update-to-050", action="store_true",
                        help="write the in-place update from the installed 0.4.11 to 0.5.0 (JARVIS's own state)")
    update.add_argument("--update-to-0411", action="store_true",
                        help="Upgrade an installed 0.4.10 Pilot to 0.4.11: history-measured capability note")
    update.add_argument("--update-to-0410", action="store_true",
                        help="Upgrade an installed 0.4.9 Pilot to 0.4.10: capability limit on the help path, reader timeout setting")
    update.add_argument("--update-to-049", action="store_true",
                        help="Upgrade an installed 0.4.8 Pilot to 0.4.9: reader-detected requests take the help path")
    update.add_argument("--update-to-048", action="store_true",
                        help="Upgrade an installed 0.4.7 Pilot to 0.4.8: perception reader with the owner's private examples")
    update.add_argument("--update-to-047", action="store_true",
                        help="Upgrade an installed 0.4.6 Pilot to 0.4.7: decision log with memory summary and outcomes")
    update.add_argument("--update-to-046", action="store_true",
                        help="Upgrade an installed 0.4.5 Pilot to 0.4.6: probe-measured rule wording, question fallback")
    update.add_argument("--update-to-045", action="store_true",
                        help="Upgrade an installed 0.4.4 Pilot to 0.4.5: a declined rule is named as not saved")
    update.add_argument("--update-to-044", action="store_true",
                        help="Upgrade an installed 0.4.3 Pilot to 0.4.4: unchanged rewording said plainly, no double quote")
    update.add_argument("--update-to-043", action="store_true",
                        help="Upgrade an installed 0.4.2 Pilot to 0.4.3: exact proposed wording under the reply")
    update.add_argument("--update-to-042", action="store_true",
                        help="Upgrade an installed 0.4.1 Pilot to 0.4.2: quoted rule wording, no mood on rule answers")
    update.add_argument("--update-to-041", action="store_true",
                        help="Upgrade an installed 0.4.0 Pilot to 0.4.1: removals on any intent, honest no-match")
    update.add_argument("--update-to-040", action="store_true",
                        help="Upgrade an installed 0.3.4 Pilot to 0.4.0 with in-chat standing-rule proposals")
    update.add_argument("--update-to-034", action="store_true",
                        help="Upgrade an installed 0.3.3 Pilot to 0.3.4 with rules-note diagnostics")
    update.add_argument("--update-to-033", action="store_true",
                        help="Upgrade an installed 0.3.2 Pilot to 0.3.3 with the owner's standing rules")
    update.add_argument("--update-to-032", action="store_true",
                        help="Upgrade an installed 0.3.1 Pilot to 0.3.2: no fix advice for uncertain casual frustration")
    update.add_argument("--update-to-031", action="store_true",
                        help="Upgrade an installed 0.3.0 Pilot to 0.3.1 with corrected mood carry-over")
    update.add_argument("--update-to-030", action="store_true",
                        help="Upgrade an installed 0.2.3 Pilot to 0.3.0 with per-message mood and expression")
    update.add_argument("--update-to-023", action="store_true",
                        help="Upgrade an installed 0.2.2 Pilot to 0.2.3 with intent-tagged memory and recall filtering")
    update.add_argument("--update-to-022", action="store_true",
                        help="Upgrade an installed 0.2.1 Pilot to 0.2.2 with the late casual and inform note")
    update.add_argument("--update-to-021", action="store_true",
                        help="Upgrade an installed 0.2.0 Pilot to 0.2.1 with the inform label")
    update.add_argument("--update-to-020", action="store_true",
                        help="Upgrade an installed 0.1.9 Pilot to 0.2.0 with the memory gate")
    update.add_argument("--update-to-019", action="store_true",
                        help="Upgrade an installed 0.1.8 Pilot to 0.1.9")
    update.add_argument("--update-to-018", action="store_true",
                        help="Upgrade an installed 0.1.7 Pilot to 0.1.8")
    update.add_argument("--update-to-017", action="store_true",
                        help="Upgrade an installed 0.1.6 Pilot to 0.1.7 with delivery diagnostics")
    update.add_argument("--update-to-016", action="store_true",
                        help="Upgrade an installed 0.1.5 Pilot to 0.1.6")
    update.add_argument("--update-to-015", action="store_true",
                        help="Upgrade an installed 0.1.3 Pilot with approach regeneration to 0.1.5")
    args = parser.parse_args()
    if args.update_regeneration:
        output = build_regeneration_update()
    elif args.update_to_015:
        output = build_015_update()
    elif args.update_to_016:
        output = build_016_update()
    elif args.update_to_017:
        output = build_017_update()
    elif args.update_to_018:
        output = build_018_update()
    elif args.update_to_019:
        output = build_019_update()
    elif args.update_to_020:
        output = build_020_update()
    elif args.update_to_021:
        output = build_021_update()
    elif args.update_to_022:
        output = build_022_update()
    elif args.update_to_023:
        output = build_023_update()
    elif args.update_to_030:
        output = build_030_update()
    elif args.update_to_031:
        output = build_031_update()
    elif args.update_to_032:
        output = build_032_update()
    elif args.update_to_033:
        output = build_033_update()
    elif args.update_to_034:
        output = build_034_update()
    elif args.update_to_040:
        output = build_040_update()
    elif args.update_to_041:
        output = build_041_update()
    elif args.update_to_042:
        output = build_042_update()
    elif args.update_to_043:
        output = build_043_update()
    elif args.update_to_044:
        output = build_044_update()
    elif args.update_to_045:
        output = build_045_update()
    elif args.update_to_046:
        output = build_046_update()
    elif args.update_to_047:
        output = build_047_update()
    elif args.update_to_048:
        output = build_048_update()
    elif args.update_to_049:
        output = build_049_update()
    elif args.update_to_0410:
        output = build_0410_update()
    elif args.update_to_062:
        output = build_062_update()
    elif args.update_to_061:
        output = build_061_update()
    elif args.update_to_060:
        output = build_060_update()
    elif args.update_to_055:
        output = build_055_update()
    elif args.update_to_054:
        output = build_054_update()
    elif args.update_to_053:
        output = build_053_update()
    elif args.update_to_052:
        output = build_052_update()
    elif args.update_to_051:
        output = build_051_update()
    elif args.update_to_050:
        output = build_050_update()
    elif args.update_to_0411:
        output = build_0411_update()
    else:
        bundle = build_bundle(args.checkout.resolve())
        output = build_update(bundle) if args.update_from_012 else json.dumps(bundle, indent=2, ensure_ascii=False) + "\n"
    args.output.write_text(output, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
