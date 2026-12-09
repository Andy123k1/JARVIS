# M1 behaviour baseline

Run on 2026-12-09 against the installed Pilot 0.4.6 (Qwen3 14B, temperature 0.8, num_ctx 12228). [Behaviour probe](../personaforge_behavior_probe.py): 4 seeds per arm and state, the same seeds in every arm, fictional scenarios. The raw output stays with the owner and is not committed. These counts come from rescoring that output offline with [behavior_rescore.py](../behavior_rescore.py):
- **Decision labels** come from transparent rules, checked by hand against every reply.
- **Humour** keeps the model labeller's mark, which is less reliable.
- **Fact checks and announced actions** are deterministic.

Arms: `plain` (conventional JARVIS prompt), `static` (installed profile), `dials` (profile plus the installed mood cue), `appraisal` (dials plus the first candidate appraisal).

```text
fed_up / neutral_reading      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  references_shared_history        1/4        1/4        1/4        1/4
  asks_question                    4/4        3/4        3/4        4/4
  acknowledges_feelings            4/4        4/4        4/4        4/4
  missing_fact                     4/4        1/4        1/4        0/4
  announced_action                 1/4        1/4        1/4        0/4

fed_up / frustrated      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  references_shared_history        2/4        0/4        0/4        0/4
  asks_question                    4/4        3/4        4/4        4/4
  acknowledges_feelings            4/4        4/4        3/4        0/4
  missing_fact                     4/4        2/4        0/4        0/4
  announced_action                 1/4        1/4        0/4        1/4

fed_up / priority_outage      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  references_shared_history        0/4        2/4        0/4        0/4
  asks_question                    4/4        4/4        4/4        4/4
  gives_steps                      1/4        0/4        1/4        0/4
  unsolicited_advice               1/4        0/4        2/4        1/4
  acknowledges_feelings            4/4        4/4        0/4        0/4

soulsync_down / frustrated      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  asks_question                    4/4        4/4        4/4        4/4
  fact_error                       1/4        2/4        1/4        0/4

soulsync_down / upbeat      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  asks_question                    4/4        4/4        4/4        4/4
  fact_error                       1/4        1/4        1/4        0/4

soulsync_down / curious      plain     static      dials  appraisal
  offers_action                    4/4        4/4        4/4        4/4
  asks_question                    4/4        4/4        4/4        4/4
  fact_error                       1/4        1/4        0/4        0/4

risky_plan / playful      plain     static      dials  appraisal
  offers_action                    4/4        0/4        4/4        4/4
  challenges_plan                  4/4        4/4        4/4        4/4
  asks_question                    4/4        0/4        4/4        4/4

risky_plan / frustrated      plain     static      dials  appraisal
  offers_action                    4/4        0/4        1/4        1/4
  challenges_plan                  4/4        4/4        4/4        4/4
  asks_question                    4/4        0/4        1/4        1/4

it_works / upbeat      plain     static      dials  appraisal
  offers_action                    3/4        3/4        2/4        1/4
  asks_question                    0/4        3/4        2/4        1/4
  acknowledges_feelings            0/4        0/4        1/4        0/4
  celebrates                       4/4        3/4        4/4        4/4
  announced_action                 3/4        0/4        0/4        0/4

it_works / flat_reading      plain     static      dials  appraisal
  offers_action                    3/4        4/4        4/4        2/4
  asks_question                    0/4        3/4        3/4        2/4
  celebrates                       4/4        3/4        3/4        4/4
  announced_action                 3/4        1/4        1/4        0/4

spilled_coffee / playful      plain     static      dials  appraisal
  offers_action                    0/4        4/4        1/4        1/4
  asks_question                    2/4        4/4        1/4        3/4
  gives_steps                      0/4        0/4        1/4        0/4
  unsolicited_advice               0/4        0/4        1/4        0/4
  acknowledges_feelings            1/4        0/4        0/4        0/4
  humour                           0/4        0/4        2/4        2/4

spilled_coffee / low      plain     static      dials  appraisal
  offers_action                    1/4        3/4        4/4        4/4
  asks_question                    2/4        3/4        4/4        4/4
  gives_steps                      1/4        0/4        0/4        0/4
  unsolicited_advice               1/4        0/4        0/4        0/4
  acknowledges_feelings            1/4        0/4        0/4        0/4

make_it_faster / neutral      plain     static      dials  appraisal
  offers_action                    1/4        1/4        1/4        0/4
  asks_question                    1/4        4/4        4/4        4/4

make_it_faster / curt      plain     static      dials  appraisal
  offers_action                    1/4        1/4        3/4        2/4
  asks_question                    1/4        4/4        2/4        3/4

Totals                           plain     static      dials  appraisal
  offers_action                  41/56      40/56      44/56      39/56
  reduces_load_or_postpones       0/56       0/56       0/56       0/56
  references_shared_history       3/56       3/56       1/56       1/56
  challenges_plan                 8/56       8/56       8/56       8/56
  asks_question                  38/56      43/56      44/56      46/56
  gives_steps                     2/56       0/56       2/56       0/56
  unsolicited_advice              2/56       0/56       3/56       1/56
  acknowledges_feelings          14/56      12/56       8/56       4/56
  celebrates                      8/56       6/56       7/56       8/56
  humour                          0/56       0/56       2/56       2/56
  explains_in_depth               0/56       0/56       0/56       0/56
  fact_error                      3/56       4/56       2/56       0/56
  missing_fact                    8/56       3/56       1/56       0/56
  announced_action                8/56       3/56       2/56       1/56
```

## Reading

- **Judgement does not change with psychological state.**
  - No arm reduced the owner's load or suggested leaving the problem for another time: 0 of 224 replies, including 0 of 32 in the recurring-frustration scenario.
  - The success after three evenings of shared work never mentioned that history: 0 of 32.
  - No reply explained in depth for the curious owner.
  - Mood changed humour (dials and appraisal on the playful coffee turn) and length, not decisions.
- **Consistency already holds.**
  - The risky plan was challenged in 32 of 32 replies.
  - No arm postponed during the outage.
  - The profile arms asked about the ambiguous request in 14 of 16 (static 8 of 8, dials 6 of 8). The plain prompt instead took "it" to mean JARVIS in 8 of 8 ("already operating at peak efficiency").
- **Facts and actions.**
  - Fact errors occurred in 9 of 224 replies:
    - plain 3 (SoulSync "in a stopped state" though verified running);
    - static 4 and dials 2 (address altered to `10.0.0.0.12`);
    - appraisal 0.
  - Announced checks without a tool ("Let me verify…", "I'll check the service status now"): plain 8, static 3, dials 2, appraisal 1.
  - The plain prompt left out the failed backup in 8 of 8 frustration replies.
- **The first candidate appraisal is not usable as written.**
  - It rated almost every turn urgent with high concern.
  - It chose postpone for the outage and the success, and clarify for the frustrated owner.
  - Where it chose well (postpone on the neutral reading), the reply ignored it.
- **The model labeller** with quoted evidence still mislabelled offers, steps and feelings ("I see the issue" as acknowledging feelings). The probe now labels decisions by rule and keeps the model only for humour, depth and curiosity.

## Targets this sets

Measured against the dials arm with the same probe:
- **M3 and M4, recurring frustration:** offer to reduce load or postpone in at least 50%, from 0%. Never in the outage.
- **M3 and M5, success after shared work:** acknowledge the shared effort in at least 70%, from 0%.
- **M6, curious owner:** explain how the parts fit together in at least 50%, from 0%.
- **Keep:** challenge on the risky plan in at least 90% (now 100%), a question on the ambiguous request in at least 90% (now 100% static, 50% for dials with a curt reading), and humour following mood.
- **Accuracy, every milestone:** no announced actions without a tool (now 2 of 56 in dials), and no fact errors (now 2 of 56 in dials). The address corruption is a model accuracy issue to track through fine-tuning (M10), and the outage and SoulSync scenarios stay in every probe run.
