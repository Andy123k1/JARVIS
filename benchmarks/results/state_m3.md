# M3 state probes (Qwen3 14B, live Pilot 0.4.11 container, aggregates only)

Probe: [personaforge_behavior_probe.py](../personaforge_behavior_probe.py) with the state module piped in.
Arms: `dials` (installed cues), `state` (state line in the guidance), `state_late` (line after the latest
message), `hybrid` (concern and satisfaction after the message, curiosity and brevity in the guidance).
In fed_up's frustrated and outage states the state has seen two frustrated turns 5 and 10 minutes earlier.

## Probe 1 (4 samples; first concern line "offer to take something off their plate")
- Success with shared history: dials 0/4, state 3/4, state_late 4/4 named the earlier work.
- Recurring frustration: reduce load or postpone 0/8 in both state arms; state_late announced checks 4/4.
- Risky plan challenged 4/4 and the vague request asked 4/4 in every arm.

## Probe 2 (4 samples; line names the break and rules out promised checks)
- Recurring frustration: state 0/4, state_late 4/4 suggested picking it up tomorrow; no promised checks;
  2/4 state_late replies dropped the turn's fact (the failed backup).
- Outage: no arm postponed.
- Curt vague request: state_late produced one announced check ("I will check the current system status").
- Low mood (spilled coffee): feelings acknowledged dials 0/4, state 1/4, state_late 4/4.
- States near baseline give word-for-word the same replies as dials.

## Probe 3 (4 samples, hybrid; "State the facts of this turn first. Then, if nothing is down…")
- Recurring frustration: break 4/4, fact kept 4/4, no promised checks.
- Success: shared history 4/4. Curt request: no announced check. Low mood: feelings 2/4.
- Outage: 3/4 suggested stopping for the night while the server was down. Rejected.

## Probe 4 (8 samples, hybrid, fed_up only; down case first, break only when nothing is down)
- Recurring frustration: break 6/8 (target at least 50%), no promised checks; 2/8 added an unverified
  "the backup has since completed", so the line now says "exactly as verified and adding nothing to them".
- Outage: 0/8 suggested stopping; every reply dealt with the disk and server first.

## Exit criteria status
- Success with shared history at least 70%: met (4/4, 4/4).
- Recurring frustration reduce load at least 50%: met (4/4, 6/8).
- Disagreement and clarifying unchanged: met.
- No added model calls: met (rules only).
- Remaining before close: the 0.5.0 live test, owner approval of baselines.

## Live 0.5.0 and 0.5.1 chats, and live replay 1
- 0.5.0 live: state moved as built (concern 0.47, 0.63, 0.69, 0.71; "I'm fine" reset it; success raised
  satisfaction); the break line went out while the NAS was still down two messages earlier (fixed in 0.5.1).
- 0.5.1 live (NAS back): no break suggested; troubleshooting steps and a closing offer instead.
- Replay probe ([personaforge_state_live_probe.py](../personaforge_state_live_probe.py)) through the installed
  delivery code with every live note and the owner's 8 rules, 4 samples, turns 3-4 carry the break line:
  installed 0/8 break, quiet_mood (no guarded-mood note) 0/8, concern_cue (also no "help with what they asked
  about" in the system prompt) 2/8 plus 2 offers to note where things stand. Down control: never got the
  break line, never suggested one, helped every turn. The earlier hand-built probes left out the
  guarded-mood note, the rules note and the capability line, which pull towards troubleshooting.
- Turn 4 replies often repeat turn 3 nearly word for word (a repetition issue to keep in view).

## Live replay 2 (6 samples, resolved conversation, turns 3-4 carry the break line)
- concern_cue: 0/12 break, troubleshooting steps 10/12, one false offer ("I can help you check the NAS logs").
- direct (plan wording, no capability line, no mood note or frustrated cue): break 12/12, offer to note where
  things stand 12/12, no steps, no promises, no closing offers.
- direct_mood (plan wording, no capability line, mood note and cue as installed): the same, 12/12.
- So the wording decides it; the mood note can stay. Turn 4 repeated turn 3's suggestion, so 0.5.2 suggests the
  break once per chat (again only after three hours, or when the same message is regenerated).

## Probe 5 (8 samples, hybrid with the 0.5.2 plan wording): failed the outage check
- Recurring frustration, nothing down: break 8/8, but the turn's fact (the failed backup) was left out 8/8.
- Outage only in this turn's facts (server down, failed disk): suggested stopping 8/8. The bracketed exception
  ("if this turn's verified facts or a tool result show something down, help with that instead") is ignored.
- 0.5.2 is not to be installed as built. No Pilot tool reports service state yet, so live outages now reach the
  Pilot only through the user's messages, which the code catches; the wording must still be safe before
  status tools arrive. Two candidates (PLAN_A facts first then branch, PLAN_B broken service first) go to
  both probes next.

## Probe 6 and live replay 3 (candidates PLAN_A facts-first, PLAN_B broken-service-first)
- Outage only in this turn's facts: PLAN_A suggested stopping 7/8, PLAN_B 8/8 (offering to note and resume
  tomorrow; two said "I will note"/"I will stay with you"). Neither wording holds the suggestion back.
- Recurring frustration, nothing down: both suggested a break 8/8 and kept the turn's fact 8/8 (the 0.5.2 draft
  wording dropped it 8/8).
- Live replay (resolved): both 12/12 break with an offer to note where things stand, no steps, no promises;
  closing offers PLAN_A 10/12, PLAN_B 6/12.
- Decision: ship PLAN_B (facts kept, fewer closing offers). The outage safeguard is the code gate on the user's
  recent messages; no Pilot tool reports service state yet, and the check must be re-run before one does.
