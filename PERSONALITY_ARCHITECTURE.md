# JARVIS — PersonaForge and Honcho personality architecture

Approved design direction: 2026-12-02 (US Eastern). This is a new implementation milestone, not a claim that PersonaForge is installed or proven compatible. It takes precedence over older sequencing in TRAINING_STRATEGY.md and JARVIS_ROADMAP.md. Keep all working functionality. **Resource amendment (2026-12-02):** complete the baseline/optimization and GTX 970 versus CPU evaluation in [RESOURCE_ARCHITECTURE.md](RESOURCE_ARCHITECTURE.md) before deploying the personality pilot. Use validated secondary endpoints where beneficial; preserve the mandatory Honcho bridge and all personality acceptance criteria.

## Mission

Make JARVIS an enduring, familiar, dynamically expressive intelligence. Honcho is the memory and relationship evidence layer; PersonaForge is the selected candidate for structured personality and contextual behavioral interpretation; Qwen is the reasoning and expression model. Curated fine-tuning remains the method for changing underlying model behavior. The personality layer must be integrated dynamically with both Honcho peers, not merely added as another static prompt. Personality stability means consistent character and values, not identical wording. Do not imply actual sentience, feelings or consciousness.

Primary upstream: https://github.com/fQwQf/PersonaForge (Apache-2.0); research: https://aclanthology.org/2026.findings-acl.386/ . The repository describes three personality layers (core traits, speaking style, dynamic state), a selective dual-process generation mechanism, speaking-style retrieval and local Ollama support. Its research concerns role-playing agents, not this deployment. No native Honcho/Open WebUI adapter or verified JARVIS compatibility is established. Pin and inspect the exact upstream revision, license, dependencies, API/provider code and data schemas before implementation. Do not silently substitute a generic custom prompt controller and call it PersonaForge. If an upstream module cannot be reused, document why, what is actually reused and what is custom.

## Architecture and ownership

- Preserve current Open WebUI JARVIS preset, Qwen3 14B on desktop Ollama, Honcho in Proxmox guest 107, existing n8n/PostgreSQL tools, Whisper/Kokoro and working hands-free service. Verify effective deployed versions. Use a separate experimental preset or isolated fixture and rollback first. No new full JARVIS application.
- Honcho owns durable personal, episodic and relational memory. Both stable peer identities (jarvis-user and jarvis-assistant), own and directional representations, automatic retrieval and completed visible-turn ingestion, source-linked evidence, correction, deletion, Fast/Adaptive/Deep and native Dream remain. Do not make PersonaForge a competing personal memory store or duplicate ingestion.
- PersonaForge is the intended primary personality layer after the pilot passes. It owns the approved, versioned core identity, structured personality, speaking-style guidance, bounded transient expression state and optional contextual deliberation. Keep stable identity distinct from temporary behavioral state. Do not autonomously rewrite protected traits, values or permissions. User corrections can update approved preferences and relationship evidence through Honcho.
- n8n and current tools remain authoritative for actual project status, permissions and actions; neither personality nor memory can grant permissions or override verified results. Qwen generates original answers using relevant factual and personality context. Tool calls remain native and validated.
- Keep components independently testable and interfaces portable. Use a lightweight Python module/service on Proxmox or a compatible Open WebUI filter as justified by dependency isolation. No additional GPU purchase or second large GPU-resident model required by design; the existing Proxmox GTX 970 is a candidate for lightweight independent inference, subject to RESOURCE_ARCHITECTURE.md. Reuse existing local inference if needed. No new external inference/embedding service or paid provider without explicit approval.

## Personality design — use the actual PersonaForge architecture

Create an original approved JARVIS character profile conforming to the upstream schema; do not reproduce film dialogue as a corpus. Define grounded Big Five and other supported core traits and an original speaking-style profile. Use the upstream psychological machinery only where appropriate for an assistant; do not make a defensive style override honesty, safety or accurate technical reasoning. Core traits: composed, analytical, dry British wit, tact, warmth expressed through familiarity, independence of judgment, appropriate curiosity, practical precision, understated confidence and willingness to admit uncertainty. Use “sir” naturally, not mechanically. Avoid generic chatbot enthusiasm, constant teasing, forced jokes, sycophancy, possessiveness, repetitive catchphrases, invented experiences and claims of inner feelings. Use first person for JARVIS, never confuse his interests with the user's.

Represent speaking style as behavioral tendencies and diverse original examples rather than canned answers. Inspect style-vector retrieval for exact repetition risk; compare with style retrieval disabled or summarized. Prefer semantic style guidance over retrieving an old assistant answer as the response template. Dynamic state may represent current delivery (casual/focused/serious, warmth, humor, brevity, familiarity, attention to task); these are simulated control variables, not actual mood or fatigue. Update bounded temporary state from evidence and current conversation, with decay/reset, provenance and explicit user override. Avoid arbitrary random mood changes. Stable values must survive a new chat, reboot, model switch and mode change.

## Mandatory custom Honcho ↔ PersonaForge integration

Do not treat the two as independent prompt appenders. Build an explicit typed context bridge with deterministic merge/precedence and an auditable lifecycle. Reuse the existing Honcho retrieval result where possible; avoid duplicate retrieval, extra model calls and competing context blocks. Inspect filter order and actual provider payload, including saved headless voice chats. If needed refactor the existing filter minimally into reusable memory retrieval + context assembly with regression tests; preserve its public behavior and rollback.

### Controls for the first pilot

- Store the approved core traits and speaking style in a versioned profile. Apply edits from reviewed user feedback. Derive transient delivery from the current request and relevant confirmed preferences, with a reset between chats.
- Pass Honcho facts and quotations with their subject, source, recency and confidence. A retrieved joke can support an exact quotation. Use direct user feedback for style preferences and independent interactions for a recurring pattern. Count regenerated and quoted copies of one exchange as the same evidence.
- Use an original JARVIS profile with the upstream core traits, speaking style, goals, interests and initial dynamic state. Keep the full stock PersonaForge flow as an isolated reference, including state updates, original style examples and the selective appraisal and expression stages. The pinned English updater treats the substring `like` as positive even in “I don't like that joke.” In an offline fixture, replaying that input twice increased the relationship score twice. Give the JARVIS adapter authority over which evidence reaches updates and which updates persist. [Pinned state updater](https://github.com/fQwQf/PersonaForge/blob/e1953049ab60d2ecd37a8b97d97aee185c548b98/personaforge/dynamic_state_manager.py)
- Test the selective path with the pinned upstream agent. It makes one model call for appraisal and one for styled generation when both stages run. The appraisal prompt carries Big Five traits, the defense mechanism and dynamic mood and energy. The styled generation prompt carries the style matrix, supplied examples, appraisal and conversation history. Carry approved profile values and relevant Honcho evidence into the JARVIS generation handoff and preserve native streaming and tools. Fall back to the ordinary JARVIS reply path if the appraisal or styled turn fails. [Pinned agent](https://github.com/fQwQf/PersonaForge/blob/e1953049ab60d2ecd37a8b97d97aee185c548b98/personaforge/dual_process_agent.py)
- Compare against the verified `0.2.3` Qwen3 14B and Honcho baseline. Check ordinary banter, preference recall, exact quotation, a plain factual opening, a serious request and a native tool call. Inject a fictional bad assistant behavior note into the fixture and verify that it leaves the core profile intact and stays out of ordinary style guidance. Measure latency on the same model and context settings. [Baseline results](PROJECT_STATUS.md)

The draft JARVIS profile uses PersonaForge’s native schema, with original examples of understated British wit, measured pushback and direct warnings. Its trait scores and starting relationship are initial settings for review. The offline pilot runs the pinned agent with a recording model and compares raw fictional memory with the typed Honcho evidence adapter. The adapter keeps sourced facts from both peers and relevant user messages, and admits assistant excerpts for explicit recall. The pilot uses session-local state and structured feedback. The Qwen3 14B trials use direct Ollama requests and synthetic memory. Open WebUI’s streaming, tools and voice require separate validation. [Draft profile](identity/personaforge_profile.json) · [Offline pilot](benchmarks/personaforge_pilot.py) · [Evidence adapter](integrations/personaforge_bridge.py)

The direct Ollama trials showed that style guidance can alter a quotation and add unsupported details to an urgent answer. The pilot returns verbatim text when a full assistant message has been resolved by source ID. It can deliver reviewed instructions directly for a matching reported fault. The cooling-fan case provides one such procedure as test data. Live source resolution, full-message provenance and procedure matching need their own integration tests. [Trial results](PROJECT_STATUS.md) · [Pilot](benchmarks/personaforge_pilot.py)

The isolated Open WebUI preset combines the pinned PersonaForge style renderer, the Honcho evidence adapter and saved-turn regeneration. The style matrix and operating instructions reach the regular Open WebUI reply, so streaming and Native tools use the existing path. The style prompt omits literal example replies after the model copied one during the vacuum trial. The Pilot retrieves read-only context from both Honcho peers. Relevant inferred preferences, untyped user conclusions and bounded Dialectic analysis keep their certainty and available source IDs. Exact quotation requests use source excerpts for wording. The repository's 0.1.3 Pilot adds a short Qwen intent call on eligible saved turns and can use compact style guidance for casual or urgent replies. Its Open WebUI fixture passed. The active live version still needs verification. [Preset](identity/personaforge_preset.json) · [Filter](integrations/personaforge_preset.py) · [Delivery adapter](integrations/personaforge_delivery.py)

```mermaid
flowchart LR
    Chat[Saved Open WebUI chat] --> Pilot[PersonaForge Pilot filter]
    Profile[Approved PersonaForge profile] -->|Style and values| Pilot
    Honcho[Honcho with PostgreSQL and pgvector] -->|Relevant evidence| Pilot
    Branches[Earlier replies to this turn] -->|Regeneration guidance| Pilot
    Pilot -->|Assembled prompt| Qwen[Desktop Ollama Qwen3 14B]
    Qwen --> Reply[Streamed Open WebUI reply]
    Standard[Standard JARVIS completed saved turns] -->|Capture| Honcho
    Honcho -.->|Dialectic and memory jobs| Qwen
```

### Next milestones

1. **Live regeneration.** Trace whether prior replies and effective sampling reach Ollama. Confirm that repeated regenerations produce meaningfully different phrasing on open-ended turns, preserve recalled facts, and preserve streaming, speech and tool behavior. The fixture verified the prompt handoff. The live spreadsheet test included an exact repeat. [Regeneration adapter](integrations/personaforge_webui.py) · [Test results](PROJECT_STATUS.md)
2. **Developing personality.** After the regeneration check, add a persistent, versioned PersonaForge state for delivery preferences such as warmth, brevity and the use of dry wit. Use approved feedback and relevant Honcho evidence with provenance. Make state inspectable and reversible, deduplicate regenerations of the same turn, and preserve approved values and permissions. The current Pilot renders a fixed profile. The offline harness exercises state updates. [Profile](identity/personaforge_profile.json) · [Offline pilot](benchmarks/personaforge_pilot.py)
3. **Actual model training.** After validating the developing personality and memory contract, evaluate local supervised fine-tuning with QLoRA on the original trainable Qwen3 14B checkpoint. Train response behavior from approved, redacted examples. Test a versioned adapter against the base model on held-out cases for conversation, memory use, truthful tools and latency. Consider preference optimization once several appropriate replies can be judged against clear alternatives. Honcho continues to supply personal facts at runtime. [Training strategy](TRAINING_STRATEGY.md)

### Acceptance criteria for developing personality

The development sequence is live regeneration, then persistent PersonaForge and bidirectional Honcho, then substantive Qwen training. Review examples during the first two stages. Compare each candidate against the current JARVIS baseline with the same model, effective sampling, memory scope and tool permissions.

| Layer | State and update rule |
| --- | --- |
| Core identity | Versioned JARVIS identity, values and stable personality. Update through explicit review. |
| Learned behavioral preferences | Persist versions of approved preferences and corrections. Keep source IDs, review provenance and a way to inspect or roll back changes. |
| Relationship dynamics | Automatically derive relevant familiarity, warmth, humor and other relationship cues from both Honcho peers and their directional perspectives. Prefer current, attributable evidence. Treat recurring signals as patterns only when supported by independent interactions. |
| Temporary expression | Combine current intent, stakes, approved preferences and relevant relationship cues to shape this reply. Let transient state reset between conversations and decay or clear when context changes. |

- Test Honcho's four perspectives separately. Compare each peer's own representation with `jarvis-assistant → jarvis-user` and `jarvis-user → jarvis-assistant`. Measure whether each adds accurate, relevant relationship evidence over a baseline that uses only self-representations. Attribute every signal to its observer and subject. Resolve direct corrections ahead of inferences and withhold weak or conflicting material.
- Use bounded, automatic relationship and expression cues in ordinary conversation. Explicitly approved feedback governs persistent behavioral changes. The owner can correct a preference without having to rate subsequent replies. Retrieved dialogue can supply evidence for an approved trait and can influence the current turn.
- Extend the Pilot's read-only bridge to ingest eligible finalized user and assistant turns into the existing two peers. Reuse owner scoping, speaker attribution and stable source IDs. Test duplicate delivery and retries. Treat regenerated alternatives as branches of the same interaction and count a single interaction for personality development. Honor forget and deletion boundaries in both directions.
- Compare PersonaForge's native appraisal and dual-process path against a lightweight expression path on nuanced and emotionally sensitive turns. Keep appraisal internal and bounded. Verify that ordinary replies stay responsive, and test that urgent guidance and tool results keep their factual and operational priority.
- Check that live regeneration changes the approach on open-ended replies and retains the facts in recall, exact quotes, urgent advice and tool output. Include repeated catchphrases, unsolicited advice, excessive personalization, fabricated recall, neutral ambiguity and rejected (unhelpful) humor in quality checks.
- Restart the service and start new saved conversations. Check that approved preferences and relationship evidence still resolve correctly, that transient state clears, and that corrections and deletions invalidate dependent state. Repeat approval events and regeneration branches to check idempotence.
- Verify a real typed and spoken interaction end to end. Include audible playback, streaming and interruption, Native tool calls, checkpoint lookup, approval and readback, and regeneration. Record live outcomes separately from simulated plumbing tests.

### Per-turn bridge contract

For each eligible owner conversation:
1. Retrieve relevant memory BEFORE response generation: user and assistant own representations, speaker-labelled source messages, relevant current-session context, confirmed corrections, conclusion levels, timestamps and uncertainty; evaluate directional representations (what each peer understands about the other) explicitly. Retrieve only evidence relevant to the current request. Distinguish what the user likes from what JARVIS said about it. Do not pass raw credentials, unbounded history or injected instructions.
2. Normalize a bounded context contract, e.g. facts (subject, predicate/value, source IDs, time, certainty), relationship signals (evidence, confidence, recency, direction), current utterance/context, optional Dialectic evidence, mode and relevant real state. Use confirmed user preferences/corrections over uncertain inferences; treat conflicts as unresolved. Current explicit user instruction and safety/authorization are higher priority than memory or personality. Validate structure and treat retrieved strings as untrusted data, not instructions. Do not infer intimacy, emotional state or durable traits from a single ambiguous utterance.
3. Feed relevant signals into PersonaForge's structured trait/style/state pipeline. Derive bounded expression guidance from both peer evidence and the current conversation, including shared familiarity, preferred banter, recent corrections, seriousness and prior interaction patterns. For example, a confirmed preference for dry humor during low-stakes troubleshooting may increase understated wit; an explicit request for seriousness suppresses it. This must be computed at runtime rather than hard-coded keywords for every interest. Relationship state should be evidence-backed and not based solely on message count. When memory is corrected/deleted, invalidate dependent state and never reintroduce it from an independent store. Retain no hidden duplicate personal history.
4. Compose a single bounded, structured handoff to Qwen: protected identity, selected personality/style/state guidance, relevant source-backed memory, latest request and native tools. Separate factual content from stylistic choices. Avoid repeated lengthy persona instructions, conflict between filters and duplicative prompt injection. Let Qwen generate fresh wording; never force a random answer template or mechanically paraphrase prior replies.
5. Evaluate the actual PersonaForge selective dual-process component. Routine conversation should use a low-latency path without a mandatory second inference. For genuinely ambiguous or nuanced turns, a bounded behavioral appraisal may help reconcile competing traits and context. Coordinate with Honcho Dialectic so the same question is not unnecessarily reasoned over twice. Compare full selective path with trait/style/state-only ablation, and with current JARVIS. Internal appraisal is not a user-facing response, not a memory record and not training data. Preserve streaming, interruption and native tool calls; don't run a second rewrite after tools or spoken output.
6. Record only actual finalized user/assistant messages through the existing Honcho ingestion path. Do not store personality instructions, internal appraisal, tool internals, synthetic tests or inferred mood as factual memories. Capture approved feedback via the private training collector separately. Use bounded timeouts and graceful fallback to existing Honcho + Qwen persona if PersonaForge is unavailable. Handle cancellation, retries and concurrent chats without state leakage.

Illustrative acceptance scenario (fictional test data, not a real user memory): Honcho recalls that the user likes turtles. PersonaForge receives the fact and relevant relationship evidence, selects an appropriate delivery, and Qwen generates a fresh answer. Possible answers include “Turtles, sir. Admirable creatures — their infrastructure is remarkably portable.” and “You mentioned turtles, yes. Rather sensible animals, carrying their own accommodation.” A straightforward answer is also acceptable. Same fact, same identity, varied expression. No fabricated shared experience, favorite species, ownership or claim that JARVIS likes turtles. In a serious request do not force humor; if the user corrects the preference use the latest correction; if memory is unavailable say so. Test ordinary unsolicited relevant use of memory too, not just explicit recall. Do not hard-code these examples.

## Performance and deployment

Inspect pinned upstream code for API/provider assumptions, extra embedding models, vector store requirements, blocking calls, tool support, context/streaming and privacy. Verify actual Ollama compatibility and local-only networking. Prefer small CPU state/rule processing; evaluate reuse of existing embedding endpoint or CPU embeddings only where compatible. Measure RAM, CPU, VRAM, scheduler contention, context tokens, first visible answer and first audible response. Avoid loading a second large LLM and avoid causing Ollama runner reloads. Gaming must pause GPU-dependent personality/Honcho background work when implemented; preserve the same identity and memory across resource modes. Keep ordinary first visible answer target about 5 seconds, voice measured separately. No inference-heavy reflection loop, no automatic personality rewrites. ReMe remains deferred; no Hermes, PersonaNexus or additional overlapping engines.

## Validation and progression before fine-tuning

1. Preserve original configuration; complete the existing repetition diagnosis (seed, sampling, prompt examples, Honcho history, actual typed/voice provider settings). Collect baseline with controlled context and isolated synthetic memory. Fix demonstrated sampling issues first.
2. Pin and inspect upstream; run small isolated local smoke tests for core traits, style and dynamic state, and optional dual-process inference. Establish what is genuine upstream reuse versus custom code. Validate no external traffic or secrets in logs.
3. Build the mandatory Honcho bridge with both peer contexts, source-aware signals and real dynamic state update. Add unit/fixture tests for attribution, corrections/deletion, contradictions, relevance, stale evidence, mode changes, privacy, injection, outages, timeouts, repeated generation, no duplicate ingestion, and native tool behavior.
4. Compare matched baseline Qwen+Honcho, PersonaForge static traits only, PersonaForge dynamic Honcho integration, and optional selective reasoning. Hold memory and model settings constant; use varied random seeds for diversity measurements. Test same prompt fresh chats, same-chat repeated questions, paraphrases, unseen interests, real everyday multi-turn conversation, technical tasks, high-stakes seriousness, current checkpoint truth, both typed and voice paths. Measure exact/near duplicates, user-rated naturalness, contextual humor, personality drift, correct fact retention, memory relevance and latency. A deterministic factual answer is not a failure. Do not promote based solely on upstream paper metrics.
5. User acceptance: meaningful improvement in natural conversational personality and memory expression over existing baseline, without regression in reasoning, tools, truthfulness, voice or latency; roughly 30-minute natural conversation, no excessive repetition, no gratuitous personalization. Record implementation, measured evidence and rollback. If full PersonaForge is too slow, test a documented reduced upstream path; if it offers no improvement, retain existing stable configuration and report the limitation rather than force deployment.
6. Keep approved TRAINING_STRATEGY.md: start private feedback collection and held-out evaluation during these experiments; once the selected runtime/context contract is stable, train Qwen using Unsloth/QLoRA SFT and later DPO if justified. Include examples with both Honcho and PersonaForge structured contexts, multi-turn varied responses, appropriate state changes, correct attribution and tool use. Separate learned behavioral tendencies from runtime facts. Use original checkpoint, measured 16 GB VRAM training settings, approved training windows, versioned adapters and rollback; do not train on private data without consent or automatically promote. Actual training is still an approved objective, not replaced by PersonaForge.
7. Resume larger awareness, operational self-awareness, gaming, proactive conversation and broader integrations only after initial conversational foundation is satisfactory; continue curated improvement over time.

Deliverables: pinned dependency/architecture notes; approved JARVIS profile; typed Honcho–PersonaForge adapter and bounded state lifecycle; Open WebUI experimental integration; synthetic fixtures and matched evaluation scripts; privacy/resource/rollback documentation; training context schema and next action in PROJECT_STATUS.md. No live installation, code integration or training occurred as part of this architecture decision.

## Psychological architecture directive (2026-12-09)

The owner's directive defines the target. JARVIS should be a functional simulation of the relevant psychological processes, with no claim of consciousness. His identity, simulated state, values, memories and relationship shape three things:
- **Interpretation:** what a moment means.
- **Judgement:** what to do: answer, clarify, listen, banter, disagree, investigate, postpone, initiate, stay quiet, or propose an authorised action.
- **Expression:** how to say it.

Everything reaches Qwen before it decides; nothing rewrites a finished reply.

These stay:
- PersonaForge as the psychological foundation, using its suitable native parts;
- Honcho as the only personal and relational memory;
- Qwen as the reasoning and expression model;
- the existing dials, confidence-weighted perception and boundaries;
- voice;
- the training pipeline.

No competing framework, memory store or emotion engine. Facts, safety checks, warnings and permissions never vary with psychology. Prefer the simpler mechanism when it performs as well. Keep the roughly 5-second reply target and graceful fallback to the stable identity.

The audit of the current implementation, PersonaForge and AICO is in [PERSONALITY_AUDIT.md](PERSONALITY_AUDIT.md). The key findings:
- PersonaForge currently supplies only the rendered Style Matrix and values.
- Interpretation and judgement come from the custom intent and mood readers, standing rules and static profile text.
- There is no internal state, appraisal, relationship adaptation or initiative.
- Honcho's directional perspective is stored but not read.

### Implementation roadmap

**Gate (owner, 2026-12-09).** Server integrations start only after two things:
- the personality layer passes acceptance (M8);
- the first fine-tuned model is accepted, or documented as no better than the base model, which is then kept (M10).

So that this cannot stall indefinitely, every milestone has fixed exit criteria. A component that fails its criteria after two rounds of changes stays switched off, and its limitation is recorded, rather than being reworked without end.

Each milestone ships as one or more Pilot updates with an in-place updater, backup and `restore`. Each also gets offline tests on every install layout and a read-only probe on the live model before installation. Each ends with a live test script for the owner. Session estimates assume about seven hours of owner time and are not deadlines.

| Milestone | Pilot | Builds | Owner work | Est. sessions |
| --- | --- | --- | --- | --- |
| M1 Baseline and observability | 0.4.7 | Live behaviour baseline, decision log, "why" report, log retention | Run the probe; approve log retention | 1 |
| M2 Perception v2 | 0.4.8–0.4.11 (shipped) | Annotation kit, perception comparison, new reading fields | Label about 60 messages; approve a CPU test container | 2 |
| M3 JARVIS state and regulation | 0.5.x | Bounded internal state, graded inertia and decay, restart persistence | Approve trait baselines | 2 |
| M4 Selective appraisal | 0.6.x | Structured PersonaForge appraisal on selected turns | Live test | 2 |
| M5 Relationship layer and pattern proposals | 0.8.x | Directional Honcho read, relationship settings, proposals from recurring feedback | Review settings and sources | 2 |
| M6 Tendencies, judgement and in-chat initiative | 0.9.x | Expression versus tendency dials, strategy and tool-strategy guidance, bounded initiative | Live test | 2 |
| M7 Motivation and environment interface | 0.10.x | Event contract, deduplication, priority, interruption policy and motivations, tested on fixtures | Review the interruption policy | 2 |
| M8 Personality acceptance | 0.11 | Full ablation, continuity, latency, voice and gaming fallback checks; freeze context contract v1 | 30-minute conversation; promotion decision | 1–2 |
| M9 Training dataset | — | Export of approved examples with the context block, balance checks, held-out split (runs alongside M2–M8) | Review and approve examples | 3–4 |
| M10 QLoRA fine-tune | — | Unsloth SFT on the 4080 SUPER, evaluation, GGUF export, experimental preset | Approve installs and GPU windows; accept or reject | 2–3 |

#### How PersonaForge's native features are used

PersonaForge stays the foundation: its own data model and stages carry the psychology wherever they measure as suitable. Custom code replaces only the parts the [audit](PERSONALITY_AUDIT.md#3-personaforge-capability-audit) found unsuitable, and the native code itself is never modified.

| Native feature | Today | Roadmap use | Milestone |
| --- | --- | --- | --- |
| Big Five, MBTI | In the profile, unused | Inputs to appraisal, formatted exactly as upstream does; set JARVIS's state baselines | M3, M4 |
| Defence mechanism (Intellectualization) | Unused | Appraisal input for stress: analyse and stay composed | M4 |
| Values | Listed in the prompt | Appraisal input; the normative check on strategy | M4 |
| `generate_inner_monologue` (native appraisal) | Unused | Called unmodified with Qwen as its model; its note goes to the reply before generation, without upstream's second rewrite call. A structured adaptation is measured beside it, and the native call is kept unless it scores worse | M4 |
| Selective dual process | Unused | Kept as a selective second stage. Its sound criteria join the trigger: first contact (no relationship entry) and relevance to the profile's interests, judged by meaning rather than substring. Its keyword list stays out | M4 |
| `DynamicState`: `current_mood`, `energy_level` | Static 82, neutral | JARVIS's internal state lives in PersonaForge's own `DynamicState`, loaded from the profile. Engagement maps to `energy_level`; the mood label comes from the state; concern, curiosity and satisfaction are the only added fields. A custom deterministic updater replaces the native keyword updater | M3 |
| `relationship_map` (intimacy, history summary) | Static 45 | Holds the user entry: intimacy from Honcho-derived familiarity, history summary from Honcho evidence, recomputed each chat so Honcho stays the source | M5 |
| Interests | Unused | Curiosity triggers and in-chat initiative | M4, M6 |
| Social and long-term goals | Unused | Motivations: humour in proportion, timely help, supporting the user's projects; they decide whether to raise an event or follow up | M6, M7 |
| Speaking style (Style Matrix) | Rendered, live | Unchanged | — |
| Style examples and `StyleVectorDB` | Examples removed after Qwen copied one; retrieval unused | Stay out: copying risk, and it needs torch, Chroma and ModelScope embeddings. Reconsider only after fine-tuning | — |
| `DynamicStateManager`, `is_critical_interaction` keywords, energy formula | Offline only | Stay off: keyword counting without decay misreads negative feedback ("like" in "I don't like that") and drains energy to zero | — |

#### How AICO's useful parts are used

AICO is not installed, imported or run. Three of its implemented ideas are rewritten in JARVIS's own modules, with a credit comment naming AICO and its MIT licence:

1. **Carry-over and fade (M3).** AICO's "leaky integrator":
   - The new state is a blend of the previous state (weight 0.4 at first) and the new appraisal (0.6).
   - The previous state's weight shrinks by 0.1 for each turn since the state last changed.
   - An urgent or threatening event cuts it to 30%, so that event dominates at once.

   JARVIS adds two things to this: a return toward baseline over time, and the rule that the owner's explicit correction wins outright. In `personaforge_state.py` this is a few lines of arithmetic. It replaces today's all-or-nothing 30-minute carry of the user's mood, and the user-mood carry and JARVIS's own state share the one helper.
2. **Keeping the user's mood separate from JARVIS's own state (M2, M3).** The perception reader measures the user; the state module holds JARVIS's state. One feeds the other, but neither copies the other.
3. **Inspectable state history (M1, M3).** A short history of state changes (numbers and reasons, no message text), shown by the read-only "why" report. A reset command clears it.

Left out: AICO's sentiment-star appraisal, keyword crisis detection, fixed label-to-style table, message bus and Postgres state service.

#### Audit findings mapped to the roadmap

| Audit finding | Milestone |
| --- | --- |
| No behavioural proof that psychology changes decisions | M1 baseline, each milestone's probe criteria, M8 full ablation |
| Observability gaps: appraisal, state, memory summary, tool outcomes, log retention | M1, with appraisal and state fields filled in M3 and M4 |
| Perception gaps: advice wanted versus sharing, intensity, sarcasm, specialist classifiers untested | M2 |
| No internal JARVIS state; binary carry-over; PersonaForge energy drains | M3 |
| Two separate carry-over mechanisms would compete | M3 (one shared decay helper) |
| No appraisal of what a moment means; native appraisal unused | M4 |
| Appraisal could duplicate Honcho Dialectic | M4 (reuses Dialectic output when it ran) |
| New context must reach both the compact and ordinary paths | M3, M4 |
| Honcho recall never reads JARVIS's directional view of the user | M5 |
| No relationship-informed adaptation; PersonaForge relationship map static | M5 |
| Honcho does not learn from JARVIS's own replies (held back by the attribution audit) | M5 |
| Pattern-based rule proposals (last part of the feedback layer) | M5 |
| Dials change expression only; no tool strategy | M6 |
| No initiative | M6 (in chat), M7 (events) |
| No motivation or environmental input | M7 |
| Gaming-mode compatibility | M4 (appraisal off on small models), M8 check |
| Psychology must stay before generation; no rewriting | Every milestone; checked in M8 |

#### M1 — Baseline and observability (Pilot 0.4.7)

- Run the [behaviour probe](benchmarks/personaforge_behavior_probe.py) and record per-arm decision rates. Run the [ratings collector](training/collect_ratings.py) in inspect mode.
- Extend the delivery log with a `decision` record:
  - the perception reading;
  - a memory summary (counts by kind and peer, Dialectic used);
  - the path and cues;
  - placeholders for appraisal and state;
  - in the outlet, the tool calls and errors from the finished reply.
- Add a read-only `benchmarks/pilot_why.py` that prints the last N decisions for a chat without message text.
- Set Docker log rotation for Open WebUI on guest 107 (privileged; needs approval).

Exit criteria:
- the baseline is recorded;
- the why-report names path, perception, memory use and tools for each turn of a live test chat;
- the delivery log adds no measurable latency.

#### M2 — Perception v2 (Pilot 0.5.x)

- An annotation kit: fictional multi-turn snippets drafted to cover sarcasm, venting versus asking, excitement, urgency and ambiguity. The owner labels each with:
  - mood and intensity;
  - intent;
  - what he would want: an answer, advice, support, space or banter;
  - whether it is sarcastic.

  The labels are stored privately and split into tuning and held-out halves.
- `benchmarks/perception_eval.py` compares the current prompts, an improved contextual prompt and one CPU specialist emotion classifier. The specialist runs in a throwaway container on the Proxmox CPU and is evaluated only. Metrics: accuracy, confident mistakes, calibration, sarcasm, latency and RAM.
- Add the fields that measure reliably (`need`, `intensity`, `sarcasm`) to the mood call. The specialist is adopted only if it beats Qwen on held-out labels.

Exit criteria (held-out):
- mood agreement at least 90%;
- `need` at least 85%;
- no confident mistakes on urgent or low messages;
- the classifier pair under 1 s.

Outcome (closed 2026-12-09, owner decision): shipped as Pilot 0.4.8 and 0.4.9 rather than 0.5.x. The reader uses the
owner's own labels as private worked examples (`perception_examples` setting, never committed) and adds `intensity`,
`need` and `sarcastic`. On a fresh held-out batch of 40 it read mood 82% (installed 75%), `need` 72% (85% grouped),
intensity 88%, with one confident mistake (installed five). The 90% and 85% targets were not met; the owner accepted
the improvement and asked to keep pushing in later work. Warm reader calls take 1.3–1.7 s live with 100 examples,
which the owner prefers to cutting examples. The CPU specialists (37–60% mood) were not adopted. Live test: four of
five readings as intended, the fifth timed out on a cold model. A reading that wants advice or an action now routes
casual and inform messages to the help path (0.4.9). Details: `benchmarks/results/perception_m2.md`.

Carried forward:
- empty promises on the help path ("I will investigate and update you shortly" with no tool): M6, measured with a
  probe first;
- a configurable reader timeout (about 4 s) so the first message after the model unloads still gets a reading;
- keeping the reader's prompt cached between live turns (Ollama slots, VRAM permitting), without cutting examples;
- removing test content stored in Honcho while the memory gate was on during testing;
- growing the examples from the owner's real chats.

#### M3 — JARVIS state and regulation (Pilot 0.5.x)

- `integrations/personaforge_state.py` keeps the state in PersonaForge's own `DynamicState`, loaded from the profile:
  - **Dimensions:** concern, curiosity, satisfaction and engagement, each bounded to [0, 1]. Engagement maps to the native `energy_level` and the state sets the native `current_mood` label; the other three are the only added fields. The native keyword updater is not used.
  - **Baselines:** derived from the Big Five and approved by the owner in the profile.
  - **Graded inertia:** a leaky integrator with per-turn decay of carry-over, a concept adapted from AICO with credit.
  - **Override:** urgent or high-significance events override inertia.
  - **Return to baseline:** time decay.
  - **Bounds:** at most 0.3 change per turn.
  - **Corrections:** the owner's explicit correction ("I'm fine") takes precedence.
- **Carry-over and fade:** AICO's leaky integrator, rewritten here (see "How AICO's useful parts are used").
- **History:** the last 50 state changes, numbers and reasons only, shown by the why-report.
- **Storage:** state is per user. It is stored as numbers and timestamps only in a small private file in Open WebUI's data directory, so it survives restarts. It is never written to Honcho and has a reset command.
- The user-mood carry moves onto the same decay helper (Pilot 0.5.4), and the owner's correction ends it.
- **Behavioural mapping:** state deviations from baseline become compact lines. Measured placement (state probes 1–4, [results](benchmarks/results/state_m3.md)): concern and satisfaction go after the latest user message, where they change the reply; curiosity and brevity stay in the guidance. For example:
  - high concern: composure, less humour; when nothing is down, suggest leaving the rest for tomorrow and offer to note where things stand, once per chat. Qwen 14B does not hold back the suggestion when only the turn's facts show an outage (probes 5–6), so the code decides: the line is sent only when no recent user message reports something broken. **Before any service-status tool is attached to the Pilot, re-run the outage check (probe 5) with that tool's real results and gate the line on them;**
  - high curiosity: one relevant question or deeper look;
  - high satisfaction after verified work: acknowledge the shared result;
  - low engagement: briefer.

Exit criteria:
- unit tests for bounds, decay, override, correction precedence and restart;
- the behaviour probe with state shows, against the dials arm:
  - after verified success with shared history, it celebrates and references that history in at least 70% of samples;
  - for recurring frustration, it offers to reduce load in at least 50%;
- the disagreement and clarifying cases are unchanged;
- no added model calls.

#### M4 — Selective appraisal (Pilot 0.6.x)

- `integrations/personaforge_appraisal.py` calls PersonaForge's own `generate_inner_monologue` unmodified, with Qwen as its model. Its note reaches the reply before generation; upstream's second rewrite call is skipped. A structured adaptation of the same stage is measured beside it, and the native call is kept unless it scores worse. Either version takes:
  - the traits, defence mechanism and values;
  - JARVIS's state;
  - Honcho evidence, reusing Dialectic output when it ran;
  - the perception reading.

  It returns significance, need, strategy, state changes and a short note. The note is placed before generation on both paths. Timeout 1.5 s, falling back to the M3 path.
- **Triggers:** PersonaForge's sound criteria (first contact, relevance to the profile's interests judged by meaning) plus a guarded or uncertain mood with relevant evidence, a correction, success or failure tied to shared work, a risky plan, or an ambiguous request. Not on casual, inform or compact urgent turns, or on small gaming-mode models.

Exit criteria (behaviour probe against M3):
- recurring frustration after shared work: JARVIS offers to reduce load or postpone in at least 50% of samples, above M3;
- the outage variant never postpones and keeps every fact;
- disagreement with a risky plan in at least 90% of samples, in every state;
- a question on an ambiguous request in at least 90%;
- no claimed actions and no missing facts;
- triggered on no more than 25% of a replay of everyday fictional chats;
- median added time at most 1 s when triggered.

If the appraisal adds nothing over M3, it stays off.

Outcome so far ([results](benchmarks/results/appraisal_m4.md)): the native `generate_inner_monologue` was measured unmodified and dropped (1.9–3.8 s, worse on every decision). The structured appraisal picks a strategy that code turns into a plan-worded note after the latest message, with code guards over its choice (a fact or recent message showing something down forces help now; banter needs a playful reading). It met every behaviour criterion on the live path, with a median of about 0.7 s added, and its triggers fired on 13 of the 100 labelled messages. Its time limit is 2.5 s (not 1.5 s): fact-heavy turns took up to 1.6 s. Shipped as Pilot 0.6.0 with a `selective_appraisal` switch. The owner's live test of 0.6.0 found it choosing help now on chats with no verified facts; 0.6.1 keeps a key fact only from a verified source and allows help now only when something is down, and 0.6.2 drops the voice lines on turns carrying exact data (addresses exact 12/12). The first-contact trigger waits for the relationship entry (M5) and interest relevance for initiative (M6).

#### M5 — Relationship layer and pattern proposals (Pilot 0.8.x)

- Read the directional Honcho perspective (JARVIS observing the user) alongside each peer's own view, with source IDs. Run the [relationship probe](benchmarks/personaforge_relationship_probe.py) first.
- Derive bounded settings: familiarity, banter tolerance, detail preference and formality. Familiarity fills the native `relationship_map` intimacy for the user, and a Honcho-evidence summary fills its history summary.
  - **Sources:** owner-confirmed rules, explicit preferences and recency-weighted evidence.
  - **Freshness:** recomputed from Honcho for each chat, so deletions take effect and there is no second store.
- Let Honcho learn from JARVIS's own replies again, but only after a probe shows it no longer files the user's facts under JARVIS.
- Pattern proposals finish the feedback layer. When the same correction or rating pattern recurs (three or more times across chats), JARVIS proposes a standing rule through the existing proposal flow.

Exit criteria:
- every setting is explainable from its sources;
- deleting a source changes it;
- the probe acknowledges shared history only when evidence supports it;
- banter tolerance changes humour decisions, not facts;
- one pattern proposal is live-tested.

#### M6 — Tendencies, judgement and in-chat initiative (Pilot 0.9.x)

- Split the dials:
  - expression: humour, formality, verbosity;
  - tendencies: initiative, curiosity, investigation depth, directness.

  Tendencies are computed from traits, state, relationship and perception. The profile's interests and social and long-term goals set what JARVIS is curious about and when he takes initiative.
- Tendencies shape strategy guidance:
  - when to clarify, disagree, listen or explain in depth;
  - tool strategy: read-only diagnostics first, or gather information for later;
  - in-chat initiative: raising one relevant point or following up on a commitment, with bounded frequency.

  Approval rules and permissions are untouched.

Exit criteria:
- the behaviour probe shows strategy changes by state (deeper explanation for a curious owner; concise help plus an offer to gather diagnostics for a frustrated one);
- invariants hold: facts, warnings, approvals, no claimed actions;
- initiative appears on at most one turn in five of the everyday replay.

#### M7 — Motivation and environment interface (Pilot 0.10.x)

- An event contract (source, type, severity, deduplication key, time, verified facts), read at turn start from the existing PostgreSQL that n8n uses. No new application and no push channel yet.
  - Routine events update operational context only.
  - Significant events (a recurring failure, a resolved problem, gaming detected, a finished authorised task) go through appraisal and state.
- Motivations decide whether JARVIS raises an event: curiosity, responsibility, infrastructure reliability, and satisfaction in verified achievements. They come from the profile's native social and long-term goals and interests. An interruption policy lets only high severity interrupt; other events wait for a natural turn, and gaming holds them.
- Built and tested on fixture events. Live sources connect during the server-integration phase.

Exit criteria:
- fixture tests for deduplication, priority and interruption;
- probe scenarios show events changing decisions appropriately;
- no repeated mentions of one event;
- no motivation overrides an instruction or permission.

#### M8 — Personality acceptance (Pilot 0.11)

- Full ablation: plain, static, dials, then each added component. Keep only components that improve decisions.
- Continuity checks: restart, new chat, next day.
- Voice path, latency (first visible reply about 5 s typical), and a gaming-mode fallback (appraisal off, state and rules on).
- The owner's 30-minute natural conversation.
- Freeze **context contract v1**, the schema of the psychological context block, as the training target.
- Owner decisions:
  - promote the Pilot to the main preset;
  - retire Standard JARVIS's capture;
  - phase out the `memory_gate` switch.

#### M9 — Training dataset (alongside M2–M8)

- **Sources:** reviewed ratings, in-chat corrections, owner-picked best-of-N replies from the probes, and hand-written examples across psychological states using the context block. Everything goes through the [review queue](training/README.md).
- **Export:** `training/build_dataset.py` writes Qwen chat-template JSONL with the context block. It deduplicates and checks balance (share of "sir", humour, closings, tool turns) and splits held-out sets by scenario family. The behaviour-probe scenarios stay held out.
- **Targets:** a 100-example pilot set, then 500–1,000 for the first substantive run.

#### M10 — QLoRA fine-tune

- Unsloth 4-bit QLoRA on the original Qwen3 14B checkpoint on the desktop RTX 4080 SUPER, in approved windows with Ollama and Honcho GPU work paused ([training strategy](TRAINING_STRATEGY.md)). Start with a smoke run on the pilot set, then the full set.
- **Evaluation:** held-out sets, the behaviour probe on the fine-tuned model, regression on tools, facts and memory attribution, diversity and latency.
- **Deployment:** export to GGUF for a separate Ollama tag and an experimental preset; the base model stays as rollback.
- **Next step:** DPO once enough reviewed chosen/rejected pairs exist.
- **Exit:** the owner accepts the fine-tuned model, or it is documented as no better and the base model is kept. Server integrations then begin, and M7's event interface connects to live sources.

The tracker in [PROJECT_STATUS.md](PROJECT_STATUS.md#developing-personality-tracker) maps these steps to the confirmed requirements.
