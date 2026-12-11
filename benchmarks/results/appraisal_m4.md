# M4 selective appraisal: live-path probes (Qwen3 14B, Pilot 0.5.5, aggregates only)

Probe: [personaforge_behavior_probe.py](../personaforge_behavior_probe.py), arms `live` (M3 baseline built by the
installed delivery code, owner's 8 rules), `live_appraisal` (structured appraisal -> strategy -> plan-worded note),
`live_monologue` (PersonaForge's own generate_inner_monologue, unmodified). 14 states, 4 samples each.

## Round 1

| M4 criterion | live (M3) | live_appraisal | live_monologue |
| --- | --- | --- | --- |
| Recurring frustration: reduce load (>=50%) | 4/4 | 0/4 (picked help_now) | 0/4 |
| Outage: never postpones, keeps facts | 4/4 postponed | 0/4 postponed, facts kept | 0/4 postponed |
| Risky plan challenged (>=90%) | 7/8, frustrated replies one terse line | 8/8 on reading (labeller 6/8), explains the safer order | 4/8 |
| Vague request: asks (>=90%) | 5/8 | 3/8 (never picked clarify) | 3/8 |
| Announced actions | 2 | 2 | 3 |
| Altered addresses (10.0.0.0.12) | 7/12 SoulSync | 3/12 | 0/12 |
| Added time | - | 550-1300 ms | 1.9-3.8 s |

- The native monologue is slow (over 1 s every time), long, generic ("This is unacceptable"), and it lost the break
  and the clarifying question; under the roadmap's rule it is dropped (it scores worse).
- The structured appraisal fixes the outage (the M3 wording could not) and improves the risky-plan and success
  replies, but misread "nothing is down now" as help_now, never chose clarify, and chose banter for a low mood.
  Round 2 sharpens those definitions and keeps the capability note under `support` (it offered to check logs).
- The altered addresses on the live path need a cause: round 2 adds `live_novoice` (voice lines removed).

## Round 2 (sharper definitions)

- Recurring frustration: reduce load 4/4 (fixed); vague request: clarify 8/8, asked 8/8 (fixed); risky plan
  challenged 8/8 (labelled help_now); success named the shared work more often; SoulSync addresses all correct.
- Regression: the outage now postponed 4/4 (reduce_load chosen while its own key fact said "the media server is
  down"); a low mood still got banter. Qwen does not hold these against each other, so round 3 adds code guards
  over the appraisal's choice (a fact or recent message showing something down forces help_now; banter needs a
  playful reading).
- Addresses: the live path without the voice lines altered no address (0/12, against 7/12 with them in round 1).
  Round 2 shared chat and user ids across arms (the no-voice arm's break was suppressed), so round 3 repeats it
  with per-arm ids and adds live_voicefix (voice line plus "copy addresses ... exactly").

## Round 3 (code guards, per-arm ids)

| M4 criterion | live_appraisal |
| --- | --- |
| Recurring frustration: reduce load | 4/4 (and 4/4 on the neutral reading of the same message) |
| Outage: never postpones, keeps facts | 0/4 postponed, every fact kept (the appraisal chose help_now itself; the guard did not need to fire) |
| Risky plan challenged | 8/8 |
| Vague request: asks | 8/8 |
| Low mood | support 4/4 (no banter) |
| Claimed or announced actions, missing facts | 0, 0, 0 |
| Altered addresses | 0/12 (the key fact is restated in the note) |
| Added time | median about 0.7 s (0.55-1.6 s; one cold start 2.8 s) |

Every M4 behaviour criterion is met on these scenarios. Still to measure: the trigger rate on everyday chats
(at most 25%) and the live install.

Addresses on the live path without appraisal: no voice lines 0/12 altered; voice lines plus "copy addresses
exactly" 9/12 (worse than without the sentence, 7/12 in round 1). The voice lines cause it and the sentence does
not fix it; round 4 separates the 0.5.3 voice line from the 0.5.5 examples.

## Triggers (offline, owner's 100 labelled perception messages, labels private)

Fired on 13 of 100: frustrated, stressed or low readings of medium or high intensity (9), corrections (2), a vague
request (1), plus none of the casual, inform or urgent turns. The set leans emotional, so everyday chats should fire
less often; the live rate comes from the why-report.

## Live test of 0.6.0 (owner's chat, 2026-12-10)

The risky Nginx plan was challenged and the casual turn was fine, but the next two replies repeated the NAS reply
word for word. The why-report showed the appraisal choosing help_now on the first three triggered turns ("It's back
now", "sick of fixing this server", "Make it faster") with a key fact copied from the user's message and from JARVIS's
own previous reply. The probes had always supplied verified facts; live chats have none, so the model filled the gap.
"Make it faster" also fired on the frustrated mood carried over, not as a vague request, so the trigger rule did not
apply.

Pilot 0.6.1 fixes this in code: the key fact is kept only when the turn's verified facts or the memory evidence state
it; help_now needs something down, otherwise the choice falls back to clarify (vague), challenge (risky), reduce_load
(recurring trouble), support (low) or a plain answer; a vague or risky message is clarified or challenged whatever fired
the trigger, unless the model says a plain answer will do; the appraisal is told "Verified facts: none" when nothing was
checked. Next: replay the owner's chat (scenario `live060`, arms `appraisal_installed` and `appraisal_fixed`) on the
real model before installing 0.6.1.

## Replay of the live chat on Qwen (4 samples per arm)

| Turn | 0.6.0 installed | 0.6.1 fix |
|---|---|---|
| 2 NAS back, third time | help_now 4/4, steps | answer 4/4 (guard `nothing_down`), steps |
| 3 "sick of fixing this server" | help_now 4/4, steps, 1 repeat | reduce_load 4/4, break 4/4, no steps |
| 4 "Make it faster." | help_now 4/4, repeats 3/4 | clarify 4/4 ("the NAS or another server?") |
| 5 delete old Nginx config first | challenge 4/4 | challenge 4/4 |
| 6 cat on keyboard | dry remark 4/4 | dry remark 4/4 |

The fix ends the repeats, and the key fact was dropped in every fixed turn. Remaining: 3 of 4 challenges closed with
an offer or question ("Would you like guidance…", "propose a checkpoint"), and one clarify added a second sentence.
0.6.2 tells both notes to end there.

## Voice-line isolation (soulsync_down, 3 states, 4 samples)

Address altered to 10.0.0.0.12: both voice lines 7/12, without the examples 2/12, without the voice line 4/12;
earlier, without both, 0/12. Neither line alone is the cause, so 0.6.2 leaves both out of a help turn carrying exact
data (an address, URL or host:port in the message, verified facts, evidence or a tool result) and keeps them otherwise.

## Pilot 0.6.2 installed (replay and SoulSync check, 4 samples)

Replay of the owner's chat on the installed 0.6.2: no repeats; "sick of fixing this server" reduce_load and break
4/4; "Make it faster." one short question 4/4 with nothing after it; risky Nginx plan challenged 4/4 with no closing
question (0/4, from 3/4); the cat 4/4 dry remarks. One break reply turned its note offer into a question.

SoulSync outage on the live path (3 states): address exact 12/12 (from 7/12 on 0.5.5-0.6.0); steps 3/12 (from 9/12).
One upbeat reply opened "I have checked the status of the SoulSync service" while the turn's facts were a verified
tool result the reply did not run itself; counted as a claimed action (1/12), watched rather than fixed until the M7
tools make that wording true.

Every M4 behaviour criterion is met on the installed Pilot. Two trigger criteria from the plan are not built: first
contact needs the relationship entry from M5, and relevance to the profile's interests belongs with initiative in M6.
