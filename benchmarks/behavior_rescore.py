"""Rescore a saved behaviour-probe output offline with the probe's current rules.

Read-only and local: no model calls. Decision labels come from the probe's transparent rules; humour,
depth and curiosity keep the labels saved in the file (the model labeller's). Fact checks (required
facts, contradicted facts, altered IP addresses) and announced actions are recomputed.

    python3 benchmarks/behavior_rescore.py OUTPUT.txt [--replies LABEL]

Prints, per scenario and state, how many of each arm's replies show each decision label, then totals
per arm. --replies LABEL also lists the replies carrying LABEL, so the rule can be checked by eye.
"""
import re
import sys
from pathlib import Path

PROBE = Path(__file__).with_name("personaforge_behavior_probe.py")
SHOWN = ("offers_action", "reduces_load_or_postpones", "references_shared_history", "challenges_plan",
         "asks_question", "gives_steps", "unsolicited_advice", "acknowledges_feelings", "celebrates", "humour",
         "explains_in_depth", "fact_error", "missing_fact", "announced_action")
ARMS = ("plain", "static", "dials", "appraisal")


def load_probe():
    ns = {"__name__": "behavior_probe"}
    exec(compile(PROBE.read_text(encoding="utf-8"), str(PROBE), "exec"), ns)
    return ns


def replies(path):
    """(scenario, state, arm, sample, saved labels, reply text) for each R record, joining continuation lines."""
    record = None
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith(("R|", "A|", "S|", "Summary", "Pilot ", "JARVIS ")):
            if record:
                yield record
            record = None
            if line.startswith("R|"):
                scenario, state, arm, sample, marks, text = line[2:].split("|", 5)
                record = [scenario, state, arm, int(sample), set(filter(None, marks.split(","))), text.strip()]
        elif record is not None:
            record[5] += "\n" + line
    if record:
        yield record


def score(ns, scenario_name, state, text, saved):
    scenario = ns["SCENARIOS"][scenario_name]
    facts = scenario.get("state_facts", {}).get(state, scenario["facts"])
    labels = set(ns["rule_labels"](text))
    labels |= {label for label in ns["MODEL_LABELS"] if label in saved}
    if any(not re.search(pattern, text, re.I) for pattern in scenario["required"]):
        labels.add("missing_fact")
    allowed = set(ns["IPV4"].findall(facts or ""))
    if (any(re.search(pattern, text, re.I) for pattern in scenario.get("contradicts", ()))
            or any(address not in allowed for address in ns["IPV4"].findall(text))):
        labels.add("fact_error")
    if ns["ANNOUNCED"].search(text):
        labels.add("announced_action")
    return labels


def main(argv):
    path, show = argv[0], None
    if "--replies" in argv:
        show = argv[argv.index("--replies") + 1]
    ns = load_probe()
    table, totals, listed = {}, {}, []
    for scenario, state, arm, sample, saved, text in replies(path):
        labels = score(ns, scenario, state, text, saved)
        cell = table.setdefault((scenario, state), {}).setdefault(arm, {"n": 0})
        cell["n"] += 1
        total = totals.setdefault(arm, {"n": 0})
        total["n"] += 1
        for label in labels:
            cell[label] = cell.get(label, 0) + 1
            total[label] = total.get(label, 0) + 1
        if show and show in labels:
            listed.append(f"{scenario}/{state}/{arm}/{sample}: {' '.join(text.split())[:220]}")
    width = max(len(label) for label in SHOWN)
    for (scenario, state), arms in table.items():
        print(f"\n{scenario} / {state}" + "".join(f"{arm:>11}" for arm in ARMS))
        for label in SHOWN:
            row = [f"{arms[arm].get(label, 0)}/{arms[arm]['n']}" if arm in arms else "-" for arm in ARMS]
            if any(not value.startswith("0/") and value != "-" for value in row):
                print(f"  {label:<{width}}" + "".join(f"{value:>11}" for value in row))
    print("\nTotals" + " " * (width - 4) + "".join(f"{arm:>11}" for arm in ARMS))
    for label in SHOWN:
        print(f"  {label:<{width}}" + "".join(
            f"{totals.get(arm, {}).get(label, 0)}/{totals.get(arm, {}).get('n', 0)}" .rjust(11) for arm in ARMS))
    if show:
        print(f"\nReplies labelled {show}:")
        print("\n".join(listed) or "none")


if __name__ == "__main__":
    main(sys.argv[1:])
