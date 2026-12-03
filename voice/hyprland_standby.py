"""Install a persistent standby shortcut for the running Hyprland session."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


STANDBY = "systemctl --user kill --kill-whom=main --signal=SIGUSR1 jarvis-handsfree.service"
DESCRIPTION = "JARVIS: Return to standby"
SHORTCUTS = ((72, "SUPER ALT", "Super+Alt+J"), (73, "SUPER SHIFT ALT", "Super+Shift+Alt+J"))


def hypr(*args):
    return subprocess.check_output(["hyprctl", *args], text=True, timeout=5).strip()


def hypr_json(command):
    return json.loads(hypr("-j", command))


def current_config(signature):
    instance = next(item for item in hypr_json("instances") if item.get("instance") == signature)
    proc = Path("/proc") / str(instance["pid"])
    args = [os.fsdecode(part) for part in (proc / "cmdline").read_bytes().split(b"\0") if part]
    for index, arg in enumerate(args):
        if arg in {"-c", "--config"} and index + 1 < len(args):
            return proc.joinpath("cwd") / args[index + 1]
        if arg.startswith("--config="):
            return proc.joinpath("cwd") / arg.split("=", 1)[1]
    settings = dict(os.fsdecode(part).split("=", 1) for part in (proc / "environ").read_bytes().split(b"\0")
                    if part.startswith((b"HYPRLAND_CONFIG=", b"XDG_CONFIG_HOME=")))
    if explicit := settings.get("HYPRLAND_CONFIG"):
        return proc.joinpath("cwd") / explicit
    home_config = Path.home() / ".config"
    config_home = Path(settings.get("XDG_CONFIG_HOME") or home_config)
    for root in dict.fromkeys((config_home, home_config)):
        for filename in ("hyprland.lua", "hyprland.conf"):
            candidate = root / "hypr" / filename
            if candidate.is_file():
                return candidate
    raise RuntimeError(f"Hyprland config was not found under {config_home / 'hypr'} or {home_config / 'hypr'}.")


def binding_file(config):
    if config.suffix == ".lua":
        # Illogical Impulse loads user overrides from this Lua module.
        custom = config.parent / "custom/keybinds.lua"
        content = config.read_text()
        if custom.is_file() and any(f"require({quote}custom.keybinds{quote})" in content for quote in ('"', "'")):
            return custom.resolve()
    return config.resolve(strict=True)


def key_bindings(mask):
    return [bind for bind in hypr_json("binds") if bind.get("modmask") == mask
            and (str(bind.get("key", "")).lower() == "j" or bind.get("keycode") == 44)]


def is_standby(bind):
    return bind.get("arg") == STANDBY or bind.get("description") == DESCRIPTION


def replace_contents(path, contents):
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".jarvis-standby-", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(contents)
            stream.close()
            shutil.copymode(path, staged)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def install(signature):
    config = current_config(signature)
    if config.suffix not in {".conf", ".lua"}:
        raise RuntimeError(f"Unsupported Hyprland file format for {config}.")
    target = binding_file(config)
    for mask, modifiers, label in SHORTCUTS:
        same_keys = key_bindings(mask)
        if all(is_standby(bind) for bind in same_keys):
            break
    else:
        raise RuntimeError("Both suggested Hyprland shortcuts are already assigned.")

    if config.suffix == ".lua":
        chord = modifiers.replace(" ", " + ") + " + J"
        line = f'hl.bind("{chord}", hl.dsp.exec_cmd("{STANDBY}"), {{description = "{DESCRIPTION}"}})'
        comment = "-- JARVIS standby"
    else:
        line = f"bind = {modifiers}, J, exec, {STANDBY}"
        comment = "# JARVIS standby"
    previous = target.read_bytes()
    updated = previous
    errors = hypr("configerrors")
    if line.encode() not in previous.splitlines():
        backup = target.with_name(target.name + ".before-jarvis-standby")
        if not backup.exists():
            shutil.copy2(target, backup)
        block = f"{comment}\n{line}\n\n".encode()
        updated = previous + b"\n" + block if config.suffix == ".lua" else block + previous
        replace_contents(target, updated)
    try:
        if previous != updated or not same_keys:
            if hypr("reload", "config-only") != "ok" or hypr("configerrors") != errors:
                raise RuntimeError("Hyprland reported an error loading the shortcut.")
            loaded = key_bindings(mask)
            if not loaded or not all(is_standby(bind) for bind in loaded):
                raise RuntimeError(f"Hyprland did not load the shortcut from {target}.")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        if previous != updated and target.read_bytes() == updated:
            replace_contents(target, previous)
            hypr("reload", "config-only")
        raise
    print(f"Standby shortcut installed: {label}.")


if __name__ == "__main__":
    signature = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    if signature and shutil.which("hyprctl"):
        try:
            install(signature)
        except (OSError, ValueError, StopIteration, RuntimeError, subprocess.SubprocessError) as error:
            print(f"Shortcut setup needs attention: {error}")
            print(f"Standby command: {STANDBY}")
    else:
        print(f"Bind this standby command in your desktop's keyboard settings: {STANDBY}")
