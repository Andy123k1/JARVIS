"""Score perception_eval.py output against the owner's private labels. Local only; no model calls.

    python3 benchmarks/perception_score.py EVAL_OUTPUT.txt LABELS.json [--guesses GUESSES.json] [--show]

LABELS.json holds {"labels": {"<id>": [mood, intensity, intent, want, sarcastic]}} as read from the
owner's private sheet; it is never committed. Of items 1-60, odd IDs are the tuning half and even IDs
the held-out half; items 61-100 are the fresh held-out batch. Each group is reported separately. Measures:

  mood                accuracy; confident mistakes (wrong with high confidence)
  over-reaction       a strong reading of a mild message: installed confidence high on a non-neutral
                      mood the owner rated low intensity (the live cue is then strong); candidate
                      intensity above the owner's
  intensity           candidate only: exact and within one step
  intent              installed intent call, with the mood call's feedback label standing in for
                      "feedback about JARVIS"
  want                candidate only
  sarcasm             candidate only: hits and false alarms
  latency             mean and slowest call per arm

--guesses adds Claude's prefilled guesses (items 14-60) as a reference row. --show lists each miss.
"""
import json
import sys
from pathlib import Path

INTENT = {"casual": "casual chat", "inform": "telling JARVIS something", "help": "asking for help",
          "ideas": "asking for ideas", "urgent": "urgent", "recall": "asking what he remembers", "other": "other"}
WANT = {"answer": "a straight answer", "advice": "advice or steps", "action": "JARVIS to do something",
        "support": "support", "space": "to be left alone", "banter": "banter", "heard": "just to be heard"}
STEPS = {"low": 0, "medium": 1, "high": 2}


def read_output(path):
    readings = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("P "):
            entry = json.loads(line[2:])
            readings.setdefault(entry["arm"], {})[str(entry["id"])] = entry
    return readings


def check_items():
    here = Path(__file__).parent
    ns = {"__name__": "perception_eval"}
    exec(compile((here / "perception_eval.py").read_text(encoding="utf-8"), "perception_eval", "exec"), ns)
    if ns["ITEMS"] != json.loads((here / "perception_set.json").read_text(encoding="utf-8"))["items"]:
        raise SystemExit("perception_eval.py's embedded items differ from perception_set.json")


def predict(arm, entry):
    """(mood, confidence, intensity, intent, want, sarcastic) predicted for one item; None where absent."""
    mood = entry.get("mood") or {}
    if arm == "installed":
        feedback = mood.get("feedback") not in (None, "none")
        intent = "feedback about JARVIS" if feedback else INTENT.get((entry.get("intent") or {}).get("intent"))
        return mood.get("mood"), mood.get("confidence"), None, intent, None, None
    return (mood.get("mood"), mood.get("confidence"), mood.get("intensity"), None, WANT.get(mood.get("need")),
            ("yes" if mood.get("sarcastic") else "no") if "sarcastic" in mood else None)


def score(rows, labels, show):
    """rows: {id: (mood, confidence, intensity, intent, want, sarcastic)}."""
    out = {}
    groups = (("tuning", lambda i: int(i) <= 60 and int(i) % 2), ("held-out", lambda i: int(i) <= 60 and not int(i) % 2),
              ("fresh", lambda i: int(i) > 60), ("all", lambda i: True))
    for half, keep in groups:
        ids = [i for i in rows if i in labels and keep(i)]
        if not ids:
            continue
        stats = {"n": len(ids)}
        for name, index, label_index in (("mood", 0, 0), ("intent", 3, 2), ("want", 4, 3), ("sarcasm", 5, 4)):
            scored = [i for i in ids if rows[i][index] is not None]
            if scored:
                stats[name] = sum(rows[i][index] == labels[i][label_index] for i in scored) / len(scored)
        stats["confident_mistakes"] = sum(1 for i in ids if rows[i][1] == "high" and rows[i][0] != labels[i][0])
        intense = [i for i in ids if rows[i][2] is not None]
        if intense:
            stats["intensity"] = sum(rows[i][2] == labels[i][1] for i in intense) / len(intense)
            stats["intensity_within_one"] = sum(abs(STEPS[rows[i][2]] - STEPS[labels[i][1]]) <= 1 for i in intense) / len(intense)
            stats["over_reaction"] = sum(STEPS[rows[i][2]] > STEPS[labels[i][1]] for i in intense)
        elif ids and rows[ids[0]][1] is not None:
            stats["over_reaction"] = sum(1 for i in ids if rows[i][1] == "high" and rows[i][0] != "neutral"
                                         and labels[i][1] == "low")
        sarcasm = [i for i in ids if rows[i][5] is not None]
        if sarcasm:
            stats["sarcasm_hits"] = f"{sum(rows[i][5] == 'yes' and labels[i][4] == 'yes' for i in sarcasm)}" \
                                    f"/{sum(labels[i][4] == 'yes' for i in sarcasm)}"
            stats["sarcasm_false_alarms"] = sum(rows[i][5] == "yes" and labels[i][4] == "no" for i in sarcasm)
        out[half] = stats
    if show:
        for i in sorted(rows, key=int):
            if i not in labels:
                continue
            misses = [f"{name} {rows[i][index]} (owner {labels[i][label_index]})"
                      for name, index, label_index in (("mood", 0, 0), ("intensity", 2, 1), ("intent", 3, 2),
                                                       ("want", 4, 3), ("sarcasm", 5, 4))
                      if rows[i][index] is not None and rows[i][index] != labels[i][label_index]]
            if misses:
                print(f"    {i:>2}: " + "; ".join(misses))
    return out


def main(argv):
    output, labels_path = argv[0], argv[1]
    show = "--show" in argv
    check_items()
    labels = json.loads(Path(labels_path).read_text(encoding="utf-8"))["labels"]
    readings = read_output(output)
    for arm, entries in readings.items():
        print(f"\n{arm}")
        rows = {i: predict(arm, entry) for i, entry in entries.items()}
        for half, stats in score(rows, labels, show).items():
            print(f"  {half:<9} " + ", ".join(f"{key} {value:.0%}" if isinstance(value, float) else f"{key} {value}"
                                              for key, value in stats.items()))
        times = [ms for entry in entries.values() for ms in (entry.get("ms") or {}).values()]
        if times:
            print(f"  latency   mean {sum(times) / len(times):.0f} ms per call, slowest {max(times)} ms")
    if "--guesses" in argv:
        guesses = json.loads(Path(argv[argv.index("--guesses") + 1]).read_text(encoding="utf-8"))["guesses"]
        print("\nclaude guesses (items 14-60, reference only)")
        rows = {i: (g[0], None, g[1], g[2], g[3], g[4]) for i, g in guesses.items()}
        for half, stats in score(rows, labels, show).items():
            print(f"  {half:<9} " + ", ".join(f"{key} {value:.0%}" if isinstance(value, float) else f"{key} {value}"
                                              for key, value in stats.items()))


if __name__ == "__main__":
    main(sys.argv[1:])
