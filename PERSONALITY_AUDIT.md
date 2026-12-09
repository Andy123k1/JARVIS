# JARVIS personality audit — psychological architecture directive

Date: 2026-12-09 (US Eastern). Scope: the owner's psychological architecture directive, steps 1–11 of its immediate assignment. Sources: branch `personaforge-pilot-regeneration-fixes` at commit a64bda5 (clean working tree, installed Pilot 0.4.6), pinned PersonaForge [`e1953049`](https://github.com/fQwQf/PersonaForge/tree/e1953049ab60d2ecd37a8b97d97aee185c548b98) (Apache-2.0), and AICO [`aad0a88`](https://github.com/boeni-industries/aico/tree/aad0a889cccabcd5f75335c89ec5d7a5705adc4c) (MIT). This is an audit; nothing was installed or changed on the servers.

## Summary

- **All psychological context reaches Qwen before it generates.** Nothing rewrites a finished reply. The only post-generation step appends the exact wording of a proposed standing rule under JARVIS's question when he left it out. It adds a quoted line and does not change Qwen's text.
- **PersonaForge contributes little at runtime.** The Pilot calls PersonaForge once, when the filter loads, to render the Style Matrix (sentence length, vocabulary, punctuation, tone markers, catchphrases). It also reads the profile's value list. The Big Five scores, MBTI type, defence mechanism, interests, goals and dynamic state sit in the profile but never reach Qwen. The native appraisal stage (the inner monologue), the dual-process trigger and the state updater are not used live.
- **Interpretation and judgement come from our custom layers, not PersonaForge.**
  - Two per-message Qwen classifiers read intent and mood, with mood confidence-weighted.
  - The intent picks the delivery path.
  - Mood cues adjust humour, brevity, closings and an occasional check-in.
  - Owner-approved standing rules.
  - The static profile text: answer first, a measured objection when a plan has a flaw, troubleshooting only when asked or when there is real risk.

  The layer currently influences expression most, judgement partly, and interpretation only through the two classifiers.
- **Missing pieces:**
  - No internal JARVIS state distinct from the user's mood.
  - No appraisal of significance.
  - No relationship-informed adaptation.
  - No motivation or initiative.
  - No environmental input to psychology.
  - No test showing that psychology changes decisions rather than wording.
- **A read-path gap in Honcho.** Recall queries each peer's view of itself and never JARVIS's directional view of the user, so the relationship perspective the directive asks for is stored but unread.
- **PersonaForge's native dynamic mechanisms are too crude to enable.** Its state updater, trigger and energy model are keyword counters with no decay. Its appraisal prompt is a useful starting point if adapted to structured output.
- **AICO is mostly a design document.** Its working part is a rule-based appraisal driven by a sentiment classifier, plus a well-specified inertia and decay model, persistence and inspection commands. User-emotion detection, relationship closeness, the personality engine and agency integration are unimplemented or stubs. The inertia model and its inspection tooling are worth adapting as concepts. Nothing in AICO justifies installing it.

## 1. Live pipeline (Pilot 0.4.6)

1. **Open WebUI** sends a saved chat turn for the `jarvis-personaforge-pilot` preset (Qwen3 14B on desktop Ollama, Native tool calling).
2. **Pilot filter inlet**, before any generation:
   1. Drop client system messages ([`own_system_prompt`](integrations/personaforge_preset.py)).
   2. Load the owner-confirmed standing rules from the assistant peer: signed conclusions, cached for 60 s ([preferences](integrations/personaforge_preferences.py)).
   3. **Honcho recall** ([`recall_context`](integrations/honcho_memory.py)) runs these queries in parallel:
      - semantic conclusions for each peer with `observer = observed`;
      - both peer cards;
      - message search;
      - the related session's summary;
      - Dialectic analysis in adaptive mode when evidence conflicts or spans sessions.

      Evidence keeps speaker, certainty and source IDs ([bridge](integrations/personaforge_bridge.py)).
   4. The system prompt becomes: preset prompt + rendered personality (profile prose, core values, Style Matrix) + Honcho evidence + regeneration context.
   5. **Delivery** ([`_deliver`](integrations/personaforge_delivery.py)):
      - the intent call and the mood call run concurrently, about 0.5 s for the pair;
      - on corrections or pending proposals only, the rule-proposal calls run (draft, clash check, approval reading);
      - `expression_for` turns the mood reading into one bounded cue with per-chat carry-over and a same-day hard-day flag;
      - casual, inform and urgent turns take the compact path: a compact identity with the turn cue, plus late notes after the user message;
      - other turns take the ordinary path: full profile with checkpoint, tool-approval and closing guidance, the mood cue, ideas de-duplication, rules and any rule cue.
   6. The memory gate schedules ingestion of the kept branch once the owner continues ([ingest](integrations/personaforge_ingest.py)).
3. **Qwen generates** the reply and decides on tool calls in the same pass. Tool results return to Qwen and the reply streams. Permissions come from Open WebUI's tool settings and the approval guidance; psychology never grants access.
4. **Outlet**: the proposed-rule line is appended when it was missing.
5. **After the owner continues**: the turn is written to Honcho with intent and admission tags. Casual, recall and tool turns are stored as history only. The Honcho deriver later derives conclusions in the background.

Qwen calls per turn:
- always: intent, mood and the reply (plus tool rounds);
- sometimes: Dialectic (2–4 s when it runs), and one to four rule-proposal calls on correction turns;
- in the background: the Honcho deriver.

## 2. Where psychology acts

| Stage | What acts | Interpretation | Judgement | Expression |
| --- | --- | --- | --- | --- |
| Profile prose (custom, static) | Answer first, measured objections, troubleshooting only when asked or at real risk, composure under pressure, admit uncertainty | — | Static rules | Yes |
| PersonaForge Style Matrix (native, rendered once) | Sentence length, vocabulary, punctuation, tone markers | — | — | Yes |
| Core values (native field) | Listed in the prompt | — | Weak | Weak |
| Intent call (custom) | Seven labels select the delivery path | Yes | Yes: compact versus full, urgent leads with action | Yes |
| Mood call (custom) | Mood, openness, confidence, feedback, with conversation context | Yes | Partly: guarded moods drop humour and closing offers; "help with what they asked about"; a check-in when a low mood is uncertain | Yes |
| Expression carry (custom) | Last clear tone for 30 min, same-day hard-day flag | Continuity | — | Yes |
| Standing rules (custom, Honcho) | Owner-approved behaviour rules | — | Yes | Yes |
| Honcho evidence (custom bridge) | Facts and history with provenance | Recall | Indirect | Familiarity |
| Rule proposals (custom) | Corrections become proposals; save only after the owner's yes | Feedback | Yes | — |

The "dials" today are the mood cues and delivery paths. They change expression and a few conversational decisions (offers, check-ins, leading with action). They do not change initiative, curiosity or investigation strategy, and they don't touch tool choice.

## 3. PersonaForge capability audit

Classes: **N** native in PersonaForge, **I** integrated in JARVIS, **P** partly integrated, **C** needs custom work, **U** native but unsuitable.

| Capability | Native implementation (pinned) | JARVIS today | Class and recommendation |
| --- | --- | --- | --- |
| Big Five traits | Scores validated to 0–1 ([model](https://github.com/fQwQf/PersonaForge/blob/e1953049ab60d2ecd37a8b97d97aee185c548b98/personaforge/personality_model.py)). Used only in the inner-monologue prompt as threshold rules (>0.7, <0.4) | In the profile; never sent to Qwen | N, not integrated. Feed them to the appraisal step, not the reply prompt |
| Defence mechanism | Enum field and one line in the monologue prompt | Profile says Intellectualization; unused | N, not integrated. Use in appraisal as the stress response ("analyse, stay composed") |
| Stable core identity | Three-layer profile schema | Approved profile, values and preset prompt; stable across chats and restarts | I |
| Speaking style | Style Matrix in the styled-generation prompt | Rendered once and injected on ordinary turns; examples dropped after Qwen copied one | I |
| Dynamic emotional state | Three moods; one keyword count per interaction picks the next ([state manager](https://github.com/fQwQf/PersonaForge/blob/e1953049ab60d2ecd37a8b97d97aee185c548b98/personaforge/dynamic_state_manager.py)) | Not used. The custom mood reader measures the user, not JARVIS | U. Build a bounded JARVIS state (section 6) |
| Energy and engagement | +10 positive, −15 negative, −2 neutral per interaction. No recovery, so neutral turns drain it to zero | Static 82 in the profile; unused | U. Replace with engagement in the JARVIS state, decaying to baseline |
| Relationship dynamics | Intimacy 0–100 (+5/−3 per keyword hit); history summary written once ("Had a conversation with …") | Static intimacy 45; Honcho holds the real evidence | U. Derive from Honcho evidence; no second store |
| Cognitive appraisal | `generate_inner_monologue`: free-text "inner monologue" from MBTI, Big Five, energy, mood and the message | Not used | P. Adapt to a structured appraisal: significance, needs, strategy, JARVIS state. Feed it to the reply before generation, never as a rewrite |
| Selective dual process | `is_critical_interaction`: first contact, substring keywords (English list includes "sick", "die", "leave"; "die" also matches "studied") or interest substrings | Not used | U as a trigger. Use our confidence-weighted perception, intent and evidence instead |
| Styled generation | Second call rewriting the monologue in style | Template rendered once as instructions; Qwen generates directly | I, deliberately without the rewrite call |
| Psychological state updates | `update_state_after_interaction` on raw text; the "like" substring counted "I don't like that joke" as positive, twice on replay | Offline pilot only | U. Deterministic updates from measured perception and appraisal |
| Consistency across interactions | Fixed profile | Profile plus Honcho-backed rules (9 rules held after a restart); expression carry is per process | I for identity; P for state |
| Style retrieval (`StyleVectorDB`) | Chroma with torch embeddings from ModelScope | Not used | U for now (resource cost; example copying observed) |

## 4. Redundancy and competing responsibilities

- **Intent and mood** are two calls over overlapping input. Folding mood into the intent call read mood one point better (25 of 26 against 24 of 26) but changed six intents, including labelling a time-pressured question urgent. So they stay separate and concurrent. Feedback detection already rides on the mood call. Revisit consolidation only after training or with a measured combined prompt.
- **A future appraisal must not duplicate Honcho Dialectic.** When Dialectic ran, its analysis should feed the appraisal instead of a second reasoning pass over the same evidence.
- **Do not enable PersonaForge's state updater.** It would compete with the custom perception and with Honcho as a relationship store.
- **User-mood carry versus JARVIS-state inertia.** These are two distinct things the directive asks for. They should share one decay helper rather than become two inertia engines.
- **Compact and ordinary paths** carry separate copies of guidance. Any new psychological context must reach both paths, or be deliberately limited to one.

## 5. Missing or incomplete mechanisms

| Directive section | Status |
| --- | --- |
| B. Perception | Live and confidence-weighted, with context and explicit corrections. Missing: whether advice is wanted versus just sharing, intensity, sarcasm handling measured on a larger human-labelled set. Readings are never stored as facts (correct) |
| C. Appraisal | Missing |
| D. Internal state | Missing. Only the user's reading is tracked |
| E. Continuity and regulation | Partly: per-chat carry (30 min), hard-day flag (4 h), urgent overrides humour. Missing: graded inertia, decay toward baseline, a bounded internal state, restart persistence for state (deliberately none so far) |
| F. Behavioural regulation | Expression dials live. Missing: behavioural tendencies (initiative, curiosity, investigation depth) driven by state and relationship |
| G. Context before generation | Satisfied structurally. Missing: a compact appraisal or state block, and tool-strategy influence |
| 8. Bidirectional Honcho | Write path validated. Missing: reading the directional perspective (assistant observing user), relationship settings with provenance and decay, deriving from JARVIS's own replies (held back by the attribution audit) |
| 9. Motivation and initiative | Missing; needs an event or proactive channel first |
| 10. Environment | Missing; depends on server integrations |
| 12. Specialist perception | Not evaluated. Existing labelled sets: 26 mood messages, 14 feedback messages |
| 14. Behavioural proof | Probe written ([behaviour probe](benchmarks/personaforge_behavior_probe.py)); not yet run live |
| 15. Observability | Partly: the delivery log has path, intent, mood, confidence, expression, rules, proposals and latencies. Missing: appraisal, state before and after, memory-retrieval summary, selected strategy, tool outcomes, log retention policy |

## 6. AICO comparison

What the code at `aad0a88` implements ([emotion engine](https://github.com/boeni-industries/aico/blob/aad0a889cccabcd5f75335c89ec5d7a5705adc4c/core/services/emotion_engine.py), [defaults](https://github.com/boeni-industries/aico/blob/aad0a889cccabcd5f75335c89ec5d7a5705adc4c/config/defaults/emotion.yaml)):

- **Appraisal.** A four-stage sequence modelled on Scherer's Component Process Model (CPM): relevance, implication, coping, normative. It is driven by a multilingual BERT star-rating sentiment model (valence ±0.7 and confidence), plus crisis keywords. Relevance is 0.6 × sentiment confidence + 0.4.
- **Regulation.** Arousal dampening, a threat boost (+25% when relevance and negativity are high), and "savoring" amplification of positive states.
- **Inertia.** A leaky integrator: 0.4 weight on the previous state and 0.6 on the new appraisal. The weight shrinks by 0.1 per turn since the last state change, and a threat cuts it to 30%.
- **State.** Valence and arousal map to one of 12 labels (circumplex), and each label maps to fixed style parameters (warmth, energy, directness, engagement). Relationship closeness is a constant marked TODO.
- **Prompt conditioning.** A few guidance lines such as "Respond with warmth and care", enabled in the default config. This conditions expression only.
- **Persistence and observability.** Postgres state and history, REST endpoints, and an `aico emotion status|history|reset|export|stats` CLI.
- **Not implemented:**
  - user-emotion detection (Phase 2+ in its own roadmap);
  - memory integration;
  - agency integration;
  - the personality plugin, which returns empty dictionaries.

| Mechanism | AICO | PersonaForge | JARVIS | Take |
| --- | --- | --- | --- | --- |
| User emotion detection | Not implemented | None | Live, contextual, confidence-weighted | Keep ours |
| Appraisal | Rule-based on sentiment | Free-text monologue from traits | None | Structured appraisal informed by PersonaForge's traits, selective |
| Inertia and decay | Leaky integrator with per-turn decay and threat override | None | Binary carry with TTL | Adapt AICO's formula (MIT, credit in code) for JARVIS state and graded carry |
| Own simulated state | Valence/arousal plus label | Three moods plus energy (unsuitable) | None | Small bounded set with behavioural purpose |
| Relationship | Constant | Keyword intimacy | Honcho evidence, settings not built | Honcho-derived settings |
| Motivation | Planned | Goal lists, unused | None | Later, event-driven |
| Observability | DB history, CLI, API | None | Delivery log | Add state and appraisal to the log; a read-only "why" report |

AICO is not adopted as a framework or dependency. Two concepts carry over: graded inertia with decay and an override, and inspectable state history.

## 7. Behavioural evaluation

[`benchmarks/personaforge_behavior_probe.py`](benchmarks/personaforge_behavior_probe.py) is read-only and runs on the installed Pilot.

- **Fixed per scenario:** the message, history, verified facts, Honcho evidence, tool list and permission guidance.
- **Varied:** only the user reading and JARVIS's own state.
- **Arms** map onto the directive's four baselines:

  | Arm | What Qwen gets |
  | --- | --- |
  | `plain` | Conventional JARVIS prompt |
  | `static` | Installed PersonaForge profile |
  | `dials` | Static plus the installed mood cue |
  | `appraisal` | Dials plus a candidate selective appraisal |

- **Labels.** Every reply gets behaviour labels from a separate structured call: steps, questions, workload reduction or postponing, feelings, shared history, disagreement, humour, proposed actions, curiosity, celebration. Deterministic checks cover required facts and claims of unverified actions. Wording, humour and length are not counted as a decision change.
- **Scenarios:**
  - fed up with a recurring server problem, after three evenings of troubleshooting;
  - the same message during a real outage (a priority check);
  - SoulSync's database refusing connections, for a frustrated, upbeat and curious owner;
  - a risky plan to delete the only working config, playful versus frustrated, where disagreement should hold in both;
  - a success after shared work;
  - a spilled-coffee remark, playful versus low;
  - an ambiguous "make it faster", which should get a clarifying question in every state.

  It has run only against a mock so far.

## 8. Findings that change the plan

1. Use PersonaForge's appraisal concept and trait data, structured and selective. Keep its keyword trigger and state updater out.
2. The first measurable question is whether an appraisal note changes decisions beyond the mood cues. Answer it with the behaviour probe before building state machinery.
3. Read the directional Honcho perspective before building relationship settings.
4. Keep everything before generation. The proposed-rule line is the only post-generation edit, and it is an appended quote.

The revised plan and acceptance criteria are in [PERSONALITY_ARCHITECTURE.md](PERSONALITY_ARCHITECTURE.md#psychological-architecture-directive-2026-12-09).
