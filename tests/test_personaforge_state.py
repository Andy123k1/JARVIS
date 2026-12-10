"""Unit tests for JARVIS's own state (M3): bounds, decay, override, correction precedence and restart.

Run with: python3 tests/test_personaforge_state.py
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import personaforge_state as state  # noqa: E402

ROLE = json.loads((Path(__file__).resolve().parents[1] / "identity" / "personaforge_profile.json").read_text())
BASE = state.state_baselines(ROLE)
FRUSTRATED = {"mood": "frustrated", "intensity": "high", "need": "advice"}
CALM = {"mood": "neutral", "intensity": "low", "need": "answer"}


def test_baselines_from_profile():
    assert BASE == {"concern": 0.23, "curiosity": 0.61, "satisfaction": 0.52, "engagement": 0.82}, BASE
    approved = dict(ROLE, jarvis_state={"baselines": {"concern": 0.3, "curiosity": 1.7}})
    assert state.state_baselines(approved)["concern"] == 0.3 and state.state_baselines(approved)["curiosity"] == 1.0


def test_bounds():
    entry = None
    for minute in range(12):
        entry = state.state_advance(entry, BASE, {"mood": "stressed", "intensity": "high"}, "urgent", "", now=minute * 60)
        values, previous = entry["values"], entry["history"][-2]["values"] if len(entry["history"]) > 1 else BASE
        assert all(0.0 <= values[key] <= 1.0 for key in state.STATE_DIMENSIONS), values
        assert all(abs(values[key] - previous[key]) <= state.STATE_MAX_STEP + 1e-9 for key in state.STATE_DIMENSIONS), values


def test_carry_over_fades_by_turns():
    entry = state.state_advance(None, BASE, FRUSTRATED, "help", "", now=0)
    raised = entry["values"]["concern"]
    concerns = []
    for turn in range(1, 5):
        entry = state.state_advance(entry, BASE, CALM, "help", "", now=turn)
        concerns.append(entry["values"]["concern"])
    assert raised > concerns[0] > concerns[1] >= concerns[2], (raised, concerns)
    assert abs(concerns[-1] - BASE["concern"]) < 0.01, concerns


def test_time_decay_returns_to_baseline():
    entry = state.state_advance(None, BASE, FRUSTRATED, "help", "", now=0)
    later = state.state_advance(entry, BASE, None, None, "", now=6 * 3600)
    assert all(abs(later["values"][key] - BASE[key]) < 0.01 for key in state.STATE_DIMENSIONS), later["values"]
    half = state.state_decay(BASE["concern"] + 0.4, BASE["concern"], state.STATE_HALF_LIFE)
    assert abs(half - (BASE["concern"] + 0.2)) < 1e-9


def test_urgent_overrides_inertia():
    calm = state.state_advance(None, BASE, CALM, "help", "", now=0)
    urgent = state.state_advance(calm, BASE, {"mood": "stressed", "intensity": "high"}, "urgent", "", now=1)
    ordinary = state.state_advance(calm, BASE, {"mood": "stressed", "intensity": "high"}, "help", "", now=1)
    assert urgent["values"]["concern"] >= ordinary["values"]["concern"], (urgent["values"], ordinary["values"])
    assert state.state_blend(0.2, 0.8, 0, urgent=True) > state.state_blend(0.2, 0.8, 0)
    assert abs(state.state_blend(0.2, 0.8, 0) - (0.4 * 0.2 + 0.6 * 0.8)) < 1e-9
    assert state.state_blend(0.2, 0.8, 5) == 0.8


def test_recurrence_builds_and_strong_line():
    first = state.state_advance(None, BASE, {"mood": "frustrated", "intensity": "medium"}, "help", "", now=0)
    assert "picking it up tomorrow" not in (state.state_line(first["values"], BASE) or "")
    second = state.state_advance(first, BASE, {"mood": "frustrated", "intensity": "medium"}, "help", "", now=300)
    assert "user_frustrated_recurring" in second["history"][-1]["reasons"]
    assert "picking it up tomorrow" in state.state_line(second["values"], BASE)
    guidance, late = state.state_lines(second["values"], BASE)
    assert guidance is None and late.startswith("JARVIS is concerned") and "in this reply, acknowledge the run" in late
    assert "no troubleshooting steps" in late and "always comes first" in late and "exactly as verified" in late
    again = state.state_lines(second["values"], BASE, break_offered=True)[1]
    assert again == "JARVIS is concerned for the user: stay composed and leave out humour."
    down = state.state_lines(second["values"], BASE, active_problem=True)[1]
    assert "help with it now" in down and "picking it up tomorrow" not in down
    for message in ("Plex is down again", "the NAS won't start", "SoulSync isn't playing", "it crashed", "outage on the VM", "SoulSync stopped playing anything"):
        assert state.state_active_problem(message), message
    for message in ("I'm sick of fixing this server", "slow down a bit", "it works now", "", None):
        assert not state.state_active_problem(message), message
    # The live 0.5.0 chat: the problem carries over messages that do not repeat it, until it is resolved.
    earlier = ["hey jarvis", "The NAS dropped off again."]
    assert state.state_active_problem("Ugh, same thing as last week, this is getting old.", earlier)
    assert state.state_active_problem("I'm sick of fixing this server.", earlier + ["Ugh, this is getting old."])
    assert not state.state_active_problem("I'm sick of fixing this server.", earlier + ["OK it's back up now."])
    assert not state.state_active_problem("Sick of it.", ["The NAS dropped off overnight. It's back now, third time."])
    assert not state.state_active_problem("Sick of it.", ["Plex crashed.", "a", "b", "c"])  # only the last three


def test_correction_takes_precedence():
    entry = state.state_advance(None, BASE, FRUSTRATED, "help", "", now=0)
    entry = state.state_advance(entry, BASE, FRUSTRATED, "help", "I'm fine, just answer it", now=60)
    assert entry["values"]["concern"] == BASE["concern"] and "owner_correction" in entry["history"][-1]["reasons"]


def test_success_and_brevity_lines():
    success = state.state_advance(None, BASE, {"mood": "upbeat", "intensity": "high", "need": "banter"}, "inform", "", now=0)
    assert "acknowledge the shared effort" in state.state_line(success["values"], BASE)
    curt = state.state_advance(None, BASE, {"mood": "curt", "intensity": "medium", "need": "space"}, "casual", "", now=0)
    assert state.state_line(curt["values"], BASE) == "Keep this reply brief."
    assert state.state_lines(curt["values"], BASE) == ("Keep this reply brief.", None)
    assert state.state_lines(success["values"], BASE)[1].startswith("JARVIS is quietly pleased")
    assert state.state_line(BASE, BASE) is None


def test_restart_and_reset_and_history():
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "state.json"
        values, reasons = state.state_turn("owner", BASE, FRUSTRATED, "help", "", now=0, path=path)
        reloaded = state.load_state(path)  # a fresh process reads the same file
        assert reloaded["owner"]["values"] == values and reasons == ["user_frustrated"]
        assert oct(path.stat().st_mode & 0o777) == "0o600"
        text = path.read_text()
        assert "frustrated" in text and "help" not in text.replace("user_frustrated", ""), "numbers and codes only"
        for minute in range(1, 60):
            state.state_turn("owner", BASE, CALM, "help", "", now=minute * 60, path=path)
        assert len(state.load_state(path)["owner"]["history"]) == state.STATE_HISTORY
        state.state_turn("other", BASE, CALM, None, "", now=0, path=path)
        state.reset_state("owner", path=path)
        assert "owner" not in state.load_state(path) and "other" in state.load_state(path)
        state.reset_state(path=path)
        assert state.load_state(path) == {}


def test_native_fields():
    assert state.state_native_fields(BASE) == {"energy_level": 82, "current_mood": "neutral"}
    assert state.state_native_fields(dict(BASE, concern=0.6))["current_mood"] == "concerned"


def test_unwritable_store_keeps_turn():
    values, _ = state.state_turn("owner", BASE, CALM, None, "", now=0, path=Path("/nonexistent/dir/state.json"))
    assert values["concern"] == BASE["concern"]


if __name__ == "__main__":
    tests = [value for name, value in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
    print(f"{len(tests)} state tests passed.")
