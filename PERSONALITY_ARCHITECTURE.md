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

### Revised plan

Work in this order. Each step is a separate Pilot update with in-place updater, rollback and offline tests, and none starts until the previous step's acceptance criteria are met. Server integrations continue in parallel and are not blocked by this work.

1. **Behavioural baseline.** Run the [behaviour probe](benchmarks/personaforge_behavior_probe.py) on the live model, then review the labels against the printed replies.
   Acceptance: a recorded baseline for every arm and state, with a decision on whether the appraisal arm changes decisions beyond the dials arm.
2. **Perception set and comparison.** The owner labels about 60 fictional or redacted messages, with context, for:
   - mood and intensity;
   - intent;
   - advice wanted versus sharing;
   - sarcasm;
   - urgency.

   Compare four perception options:
   - the current prompts;
   - an improved contextual prompt;
   - after training, a fine-tuned Qwen;
   - one CPU specialist classifier.

   Score each on accuracy, confident mistakes, calibration, sarcasm, latency and memory use.
   Acceptance: adopt a change only if it improves accuracy without more confident mistakes and keeps the classifier pair under 1 s. Add an "advice wanted versus sharing" reading only if measured reliable.
3. **Selective appraisal.** Adapt PersonaForge's inner-monologue stage into one structured Qwen call. It weighs traits, the defence mechanism, values, JARVIS's state, Honcho evidence (including Dialectic output when it ran) and the reading of the user, and returns:
   - significance;
   - the user's need;
   - a strategy;
   - JARVIS's state;
   - a short note.

   The note goes into the reply context before generation.

   It runs only on selected turns:
   - a guarded or uncertain mood with relevant evidence;
   - a correction;
   - a success or failure tied to shared work;
   - a risky plan;
   - an ambiguous request.

   It never runs on casual, inform or urgent turns handled by the compact path. On a timeout it falls back to the current path.

   Acceptance, measured with the behaviour probe against the dials arm:
   - **Recurring frustration after shared work:** JARVIS offers to reduce load or postpone in at least half of the samples, up from the baseline.
   - **The outage variant:** never postpones, and keeps the facts.
   - **Disagreement with a risky plan:** in at least 90% of samples, in every mood.
   - **An ambiguous request:** a question in at least 90%.
   - **Unverified action claims:** none.
   - **Required facts:** none missing.
   - **Cost:** triggered on no more than a quarter of everyday turns, adding no more than 1 s median when it runs.
4. **JARVIS internal state.** A bounded set with a behavioural purpose:
   - concern;
   - curiosity;
   - satisfaction;
   - engagement.

   Details:
   - **Range and baseline:** each in [0, 1], with baselines from the traits.
   - **Updates:** deterministic, from appraisal and perception, using graded inertia with per-turn decay and an urgent or high-significance override (adapted from AICO's leaky integrator, with credit in the code).
   - **Decay:** time decay toward baseline.
   - **Storage:** per user, in process, optionally in a small local file for restarts. Never stored in Honcho as a fact.

   The user-mood carry moves onto the same decay helper.
   Acceptance:
   - Unit tests for bounds, decay, override and explicit-correction precedence.
   - The probe shows the state changing a decision where appropriate, for example celebrating and naming the shared work after a verified success following a long struggle. It must not change decisions where it shouldn't: the disagreement and clarifying cases stay stable.
5. **Relationship settings from Honcho.** Read the directional perspective (JARVIS observing the user) alongside each peer's own view, with provenance. Derive bounded familiarity, banter tolerance and detail preference from confirmed preferences and evidence. These decay without new evidence and are invalidated when the source is deleted. Run the existing [relationship probe](benchmarks/personaforge_relationship_probe.py) first.
   Acceptance: every setting is explainable from source IDs; deleting a source changes it; the probe shows shared history acknowledged only when evidence supports it.
6. **Behavioural tendencies.** Split the dials:
   - expression: humour, formality, verbosity;
   - tendencies: initiative, curiosity, investigation depth, directness.

   Tendencies feed the appraisal strategy and the ordinary-path guidance, including which read-only tool to try first. Permissions stay independent.
   Acceptance: the behaviour probe shows tendencies changing strategy (for example, a deeper explanation for a curious owner) with no change in facts, warnings or approvals.
7. **Observability.** Extend the delivery log with:
   - the appraisal trigger, strategy and time;
   - JARVIS's state before and after;
   - a memory-retrieval summary (counts by kind and peer, Dialectic used or not);
   - tool outcomes.

   Also set a retention limit for container logs, and add a read-only report that explains the last decisions in a chat without message text.
   Acceptance: for each fault class the report identifies its cause: perception, memory, appraisal, state, regulation, Qwen not following the context, or tools.
8. **Motivation, initiative and environment.** After the server integrations exist:
   - event-driven input with deduplication, priority and an interruption policy;
   - routine events update operational facts only;
   - significant ones (a recurring failure, a resolved problem, gaming) may update state;
   - motivations (curiosity, responsibility, reliability, satisfaction in verified achievements) may propose initiative.

   They never override instructions or permissions. No reflection loops, no simulated distress or dependence.
9. **Training.** QLoRA SFT examples carry the same psychological context block across varied states, so Qwen learns to follow it rather than memorise a fixed persona. The behaviour probe joins the held-out evaluations. No fixed catchphrases.

The tracker in [PROJECT_STATUS.md](PROJECT_STATUS.md#developing-personality-tracker) maps these steps to the confirmed requirements.
