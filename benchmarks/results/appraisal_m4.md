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
