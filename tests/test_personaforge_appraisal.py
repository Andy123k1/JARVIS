"""Unit tests for the M4 appraisal trigger, guard and note (no model calls)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from integrations import personaforge_appraisal as appraisal  # noqa: E402

NEUTRAL = {"mood": "neutral", "intensity": "low"}


def test_triggers():
    t = appraisal.appraisal_trigger
    assert t(NEUTRAL, "help", "Make it faster.", []) == (True, "vague_request")
    assert t(NEUTRAL, "help", "is it done?", []) == (True, "vague_request")
    assert t(NEUTRAL, "inform", "I'm going to delete the old config first and switch to the new one.", []) == (True, "risky_plan")
    assert t(NEUTRAL, "help", "I'll skip the backup tonight", []) == (True, "risky_plan")
    assert t(NEUTRAL, "help", "x", ["user_frustrated_recurring"]) == (True, "user_frustrated_recurring")
    assert t({"mood": "frustrated", "intensity": "medium"}, "help", "The NAS dropped again.", []) == (True, "user_frustrated")
    assert t(dict(NEUTRAL, feedback="correction"), "help", "Too long.", []) == (True, "correction")
    for reading, intent, message in ((NEUTRAL, "help", "Why does my Pi keep rebooting?"),
                                     (NEUTRAL, "help", "Can you make the Plex stream faster?"),
                                     ({"mood": "frustrated", "intensity": "low"}, "help", "ugh"),
                                     ({"mood": "frustrated", "intensity": "high"}, "casual", "ugh"),
                                     ({"mood": "stressed", "intensity": "high"}, "urgent", "smoke, delete everything first")):
        assert t(reading, intent, message, []) == (False, None), message


def test_guard():
    g = appraisal.guard_strategy
    assert g({"strategy": "reduce_load"}, NEUTRAL, "sick of it", key_fact="the media server is down") == ("help_now", "outage")
    assert g({"strategy": "reduce_load"}, NEUTRAL, "sick of it", key_fact="nothing is down now") == ("reduce_load", None)
    assert g({"strategy": "reduce_load"}, NEUTRAL, "sick of it", ["Plex crashed."]) == ("help_now", "outage")
    # Live 0.6.0: help_now with nothing down falls back by trigger and state.
    back = ["The NAS dropped off again overnight. It's back now, but that's the third time this week."]
    frustrated = {"mood": "frustrated", "intensity": "medium"}
    assert g({"strategy": "help_now"}, frustrated, back[0], [], "user_frustrated", ["user_frustrated"]) == ("answer", "nothing_down")
    assert g({"strategy": "help_now"}, frustrated, "I'm getting really sick of constantly having to fix this server.", back,
             "user_frustrated_recurring", ["user_frustrated_recurring"]) == ("reduce_load", "nothing_down")
    assert g({"strategy": "help_now"}, frustrated, "Make it faster.", back, "vague_request", ["user_frustrated_recurring"]) == ("clarify", "nothing_down")
    assert g({"strategy": "help_now"}, NEUTRAL, "I'm going to delete the old Nginx config first.", back, "risky_plan") == ("challenge", "nothing_down")
    assert g({"strategy": "help_now"}, {"mood": "low"}, "rough day", [], "user_low") == ("support", "nothing_down")
    assert g({"strategy": "help_now"}, NEUTRAL, "Plex is down", [], "user_frustrated") == ("help_now", None)
    assert g({"strategy": "reduce_load"}, frustrated, "Make it faster.", back, "vague_request") == ("clarify", "trigger")
    assert g({"strategy": "answer"}, frustrated, "Make it faster.", back, "vague_request") == ("answer", None)
    # Live 0.6.0: the frustrated mood carried over fired the trigger, but the message is still a vague request.
    assert g({"strategy": "help_now"}, frustrated, "Make it faster.", back, "user_frustrated") == ("clarify", "nothing_down")
    assert g({"strategy": "reduce_load"}, frustrated, "Make it faster.", back, "user_frustrated") == ("clarify", "trigger")
    assert g({"strategy": "support"}, NEUTRAL, "I'll skip the backup tonight", [], "risky_plan") == ("challenge", "trigger")
    assert g({"strategy": "banter"}, {"mood": "low"}, "x") == ("support", "not_playful")
    assert g({"strategy": "banter"}, {"mood": "neutral"}, "x") == ("answer", "not_playful")
    assert g({"strategy": "banter"}, {"mood": "playful"}, "x") == ("banter", None)


def test_verified_key_fact():
    v = appraisal.verified_key_fact
    reply = "The NAS dropping off three times this week suggests an unstable connection or a failing component."
    assert v(reply, None, None) is None and v("none", "x") is None
    assert v("the media server is down", "Verified now: the media server is down; backup failed.") == "the media server is down"
    assert v("SoulSync  is running", "service_status(soulsync): SoulSync is running") == "SoulSync is running"


def test_note_and_context():
    assert appraisal.appraisal_note("answer", "none") is None
    assert appraisal.appraisal_note("answer", "the backup failed") == "Do not leave out: the backup failed"
    assert appraisal.appraisal_note("clarify", "").startswith("In this reply, ask one short question")
    role = {"personality_profile": {"core_traits": {"big_five": {"openness": 0.83}, "values": ["Accuracy"]}}}
    text = appraisal.appraisal_context(role, {"concern": 0.7}, ["user_frustrated_recurring"], {"mood": "frustrated"},
                                       None, "sick of it", [{"role": "user", "content": "hi"}])
    assert "openness 0.83" in text and "concern 0.7" in text and "User: hi" in text and text.endswith("sick of it")
    assert "Verified facts for this turn: none" in text


if __name__ == "__main__":
    for test in (test_triggers, test_guard, test_verified_key_fact, test_note_and_context):
        test()
    print("4 appraisal tests passed.")
