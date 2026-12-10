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
