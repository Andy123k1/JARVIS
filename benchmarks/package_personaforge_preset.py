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
        ("JARVIS turn-specific delivery", integrations / "personaforge_delivery.py", ""),
        ("JARVIS pilot filter", integrations / "personaforge_preset.py", "PersonaForgePilot = Filter"),
    )
    sections = [
        '"""\ntitle: JARVIS PersonaForge Pilot\ndescription: Isolated read-only Honcho and PersonaForge pilot.\n'
        'version: 0.1.4\n"""',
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
    args = parser.parse_args()
    if args.update_regeneration:
        output = build_regeneration_update()
    else:
        bundle = build_bundle(args.checkout.resolve())
        output = build_update(bundle) if args.update_from_012 else json.dumps(bundle, indent=2, ensure_ascii=False) + "\n"
    args.output.write_text(output, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
