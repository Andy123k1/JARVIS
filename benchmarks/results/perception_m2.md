# M2 perception comparison, first run (2026-12-09)

Run: `perception_eval.py` at d9fdc7f against the live Pilot 0.4.7 on qwen3:14b, 60 items, one pass, temperature 0.
Scored locally with `perception_score.py` against the owner's private labels (sheet revision 87). The labels themselves
stay out of the repository; only aggregate scores are recorded here.

Caveat: the owner labelled items 1–13 himself and accepted most prefilled guesses for 14–60, so the labels may
lean towards those guesses. Per-item misses were inspected on both halves, so the held-out half is no longer fully
blind for the next candidate; a fresh check on new messages or live chats is needed before a change ships.

| | installed (mood + intent calls) | candidate (single contextual call) |
|---|---|---|
| mood, tuning / held-out | 80% / 73% | 77% / 67% |
| intent, tuning / held-out | 73% / 70% | not measured |
| want (what the owner wants) | not measured | 57% / 60% |
| intensity exact / within one step | not measured | 58% / 100% |
| sarcasm hits / false alarms | not measured | 3 of 5 / 0 |
| confident mistakes (wrong mood, high confidence) | 3 | 17 |
| over-reaction | 6 | 23 |
| latency per turn | ~0.6 s for both calls (first call 2.4 s cold) | ~0.8 s |

Exit criteria (held-out mood ≥90%, want ≥85%, no confident mistakes on urgent or low messages, under 1 s): neither arm passes.

## What went wrong

Candidate:
- Always reports high confidence, so the confidence field is useless.
- Defaults intensity to medium. Every intensity miss is one step off, mostly medium against the owner's low.
- Reads any negative mood as wanting support: 12 misses where the owner wanted advice, an action, banter or just to
  be heard. This is the unsolicited wellbeing behaviour the owner does not want.
- Calls a plain "hey" or "It works." upbeat.

Installed:
- Folds "telling JARVIS something" into casual chat (7 misses). Mostly harmless, because both take the compact path.
- Calls two non-urgent problems urgent: the NAS dropping off, and the presentation laptop.
- Reads playful grumbles about a mishap as frustrated, e.g. "Backup's done, finally. That took forever."

Both arms disagree with the owner's mood label in the same way on 10 items: sarcasm about a mishap, short questions
read as irritated, and plain sign-offs or idea requests read as neutral rather than upbeat. That is either a shared
model blind spot or a genuinely ambiguous message.

## Decision

Do not ship the candidate as written. Keep the installed mood and intent calls. Next steps:
1. Candidate v2, worded from tuning-half patterns:
   - intensity defaults to low unless the message is emphatic;
   - support only when he says he feels bad and asks for nothing else;
   - a described problem wants advice;
   - no confidence field (or a calibrated one).
2. A CPU specialist emotion classifier trial (needs owner approval) to see whether it beats the LLM on mood at lower
   latency.

## Second run: candidate2 (949b098, 2026-12-09)

Candidate2 is worded only from the first run's tuning-half misses: intensity starts low, mood needs visible feeling
words, support only when the user says they feel bad, a described problem wants advice, venting wants to be heard,
and confidence is high only when the feeling is named.

| | installed | candidate | candidate2 |
|---|---|---|---|
| mood, tuning / held-out | 80% / 73% | 77% / 67% | 87% / 73% |
| want (seven options), tuning / held-out | not measured | 57% / 60% | 67% / 47% |
| want grouped (task / light / feelings / back off), tuning / held-out | not measured | 73% / 70% | 80% / 70% |
| feelings reply where the owner wanted something else | not measured | 13 | 4 |
| intensity exact, tuning / held-out | not measured | 63% / 53% | 67% / 77% |
| sarcasm hits / false alarms | not measured | 3 of 5 / 0 | 4 of 5 / 0 |
| confident mistakes | 3 | 17 | 1 |
| over-reaction | 6 | 23 | 6 |
| latency per call | ~0.33 s | ~0.8 s | ~0.8 s |

Calibration is fixed: confident mistakes fell from 17 to 1 and over-reaction from 23 to 6. Intensity and sarcasm are
usable. Held-out mood ties the installed call, at 73%. "Want" swung from over-using support to over-using "a straight
answer" (half of all readings), mostly where the owner wanted banter on good news or a statement. Deriving want from
the installed intent call scores no better (47% / 50%). Neither run meets the exit criteria. The gap between the tuning
and held-out halves suggests that rewording the prompt against this set is reaching its limit.

## Third run: candidate3, the owner's own examples (73d584e, 2026-12-09)

Candidate3 uses candidate2's wording plus the owner's labels on the 30 tuning items as worked examples. The examples
are piped in from a private file and are never committed; held-out items are refused. Tuning-half scores are 100%
because the examples contain those answers, so only the held-out half counts.

| held-out half | installed | candidate | candidate2 | candidate3 |
|---|---|---|---|---|
| mood | 73% | 67% | 73% | **77%** |
| want (seven options) | not measured | 60% | 47% | **77%** |
| want grouped (task / light / feelings / back off) | not measured | 70% | 70% | **90%** |
| feelings reply where the owner wanted something else | not measured | 8 | 2 | **1** |
| intensity exact | not measured | 53% | 77% | **80%** |
| sarcasm hits / false alarms | not measured | 3 of 4 / 0 | 3 of 4 / 0 | 3 of 4 / 0 |
| confident mistakes | 2 | 10 | 0 | **0** |
| latency per call | ~0.33 s | ~0.8 s | ~0.8 s | ~0.85 s (first call 3.2 s, cold) |

The owner's examples help most with "want", which rose from 47% to 77%, because that is the most personal judgement.
The remaining mood misses are mostly the items where both earlier readers also disagreed with the owner: sarcasm about
a mishap (owner: playful), plain statements (owner: upbeat or neutral) and one plain correction (owner: frustrated).
One bad miss remains: "Thanks JARVIS, that's all for tonight." was read as wanting support.

Next: grow the examples. For live use all 60 labels can serve as examples, but measuring that needs fresh held-out
messages.

## CPU specialist trial (73d584e, 2026-12-09)

These are three small Hugging Face models running on CPU in a throwaway container in guest 107, which the owner
approved. The container removed itself after the run. Each emotion model read the message alone (`_msg`) and with the
earlier turns (`_ctx`), and its labels were mapped onto JARVIS's moods with fixed tables.

| held-out half | ekman_msg | ekman_ctx | goemo_msg | goemo_ctx | candidate3 |
|---|---|---|---|---|---|
| mood | 37% | 37% | 53% | 60% | **77%** |
| confident mistakes | 4 | 3 | 5 | 6 | **0** |
| sarcasm hits / false alarms (irony model) | 3 of 4 / 7 | 3 of 4 / 5 | 3 of 4 / 7 | 3 of 4 / 5 | 3 of 4 / **0** |
| latency per call | ~35 ms | ~25 ms | ~42 ms | ~31 ms | ~850 ms |

The specialists are about 30 times faster but far less accurate:
- They call most plain messages neutral and read polite or sarcastic praise as admiration or approval: "Brilliant. Just
  brilliant." after a failed backup reads as admiration.
- The irony model flags plain messages such as "hey" and "ok", with 10 false alarms across the 60 items.
- None has "curt", and only GoEmotions has a counterpart for "playful".

Decision: no specialist classifier. Mood stays with the Qwen reader. Clean up with
`pct exec 107 -- docker rmi python:3.12-slim`.

## Fourth run: the fresh batch (7937791, 2026-12-09)

Items 61–100 were written after the first three runs, labelled by the owner (prefilled; he changed 6 of 40) and
never used as examples. They are the clean test. Candidate4 uses all 60 of the owner's labels on items 1–60 as
examples (private file, piped in); candidate3 uses the 30 odd-numbered ones.

| fresh batch, 40 items | installed | candidate2 | candidate3 | candidate4 |
|---|---|---|---|---|
| mood | 75% | 80% | 80% | **82%** |
| intent (installed) / want, seven options | 68% | 40% | 72% | **72%** |
| want grouped (task / light / feelings / back off) | not measured | 78% | 82% | **85%** |
| feelings reply where the owner wanted something else | not measured | 1 | 3 | **1** |
| intensity exact | not measured | 85% | 82% | **88%** |
| sarcasm hits / false alarms | not measured | 3 of 4 / 1 | 3 of 4 / 2 | 3 of 4 / 2 |
| confident mistakes | 5 | 1 | 1 | **1** |
| latency per call (items 29–100, warm) | ~0.5 s mood + ~0.14 s intent | ~0.8 s | ~0.81 s | ~0.85 s |

For reference, Claude's own prefilled guesses matched 90% of the owner's mood and want labels on this batch. They
were written with his earlier labels in view, and he accepted most of them, so they are not a fair test, but they give
a rough sense of how far apart two careful readers stay.

The candidate4 misses on the fresh batch:
- sarcasm about a mishap that the owner reads as playful (#64, #97);
- "do something" read as "answer" or "banter" (#63, #69, #70, #74);
- plain statements and corrections where the mood is a coin-flip (#68, #71, #72, #78);
- a sarcastic "Thanks, that's exactly what I needed." with no earlier turn (#94), which no reader caught.

Doubling the examples from 30 to 60 cost about 0.04 s per call (the prompt prefix is cached) and helped intensity and
grouped want slightly.

Decision: candidate4's reader is the best measured and goes into the next Pilot update in place of the mood call. The
owner's examples are private, so the Pilot reads them from a private store, never from the repository. Live chats
become the ongoing test.
