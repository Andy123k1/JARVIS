# Project J.A.R.V.I.S. — master roadmap

Planning handoff, November 29, 2026. This is the agreed direction and a provisional engineering schedule, not a claim that planned features are installed. See PROJECT_STATUS.md for observed progress and unknowns. The project prioritizes the feel of the assistant over the number of integrations.

## 1. Product vision and requirements

A local-first, unified personal AI companion, not merely a server administrator. Converse about ordinary life and interests, understand projects and past discussions, use natural dry wit and a British-inspired male voice, address the user as “sir” or their confirmed preferred name. Avoid forced mannerisms, excessive greetings, repetitive jokes, sycophancy and unsupported claims. Be natural, curious, precise, and proactively helpful without being intrusive. Do not claim consciousness, emotions, sensory access or completed actions that are not actually present.

Long-term experience: greet the user on arrival or PC startup, recall an unfinished Linux project, mention a relevant news item or music discovery, start an authorized protocol, perform background research with actual progress, and offer to investigate a server/network issue. While gaming remain personable and available without occupying GPU model memory. Resume full capability when gaming ends. Eventually offer a persistent desktop interface with audio-reactive cyan rings, real operational states, voice interaction, wake word, interruption and optional screen awareness. Preserve one identity across devices/models.

## 2. Architecture: current to future

Initial: user -> Open WebUI -> Ollama (primary Qwen GPU or secondary CPU instance), with a portable identity/config, memory and tool integrations. Open WebUI voice -> Whisper STT + Kokoro TTS (Piper optional). n8n orchestrates scheduled/triggered workflows, jobs, notifications and protocols. PostgreSQL stores portable personal/episodic/project/task/context data; RAG retrieves relevant records. BookStack stores verified server knowledge. MCP or independently callable authenticated APIs expose scoped tools. SearXNG and RSS supply research. Open Terminal runs isolated code/file generation. Proxmox/Tailscale provide infrastructure/network. Home Assistant continues its existing automations. Homepage, monitoring and music services integrate via their APIs.

No separate custom JARVIS application or always-running custom Core in initial phases. Small scripts, plugins and independent workflows are acceptable. Use stable API contracts and portable state so the eventual custom application can reuse everything. In phases 6–7, a native CachyOS Qt/QML companion (framework decision pending) and orchestration layer replace/augment the frontend, add advanced voice/state/context features, and reuse the exact same services. Keep Open WebUI as fallback. Local desktop access, remote access and cloud workspaces are distinct security boundaries.

### Ecosystem inventory and development type

N = native/existing configuration (version-dependent); I = integration/workflow/API/script; C = substantial custom application development. Existing installation status is user-reported, not verified. Some native functions depend on versions/model support.

| Component | Status | Type / purpose |
|---|---|---|
| Proxmox VE, Tailscale | Existing | N infrastructure/private remote access |
| Ollama, Qwen, Open WebUI, SearXNG | Existing | N intelligence/interface/search; verify versions |
| Homepage | Existing | I AI dashboard integration planned |
| Home Assistant | Existing | I approved device/presence/voice access; preserve automations |
| SoulSync, slskd, music streaming server, library, Psysonic | Existing | I music discovery/history/playback; verify exact streaming product |
| Native function calling | Planned test | N verify Qwen compatibility; search issue I |
| Lightweight Qwen (4B candidate), CPU-only Ollama | Planned | N benchmark; selection and switching I/C |
| Kokoro, Whisper | Planned | N voice engines, CPU-safe execution where practical |
| Piper | Optional | N lightweight alternative |
| Open WebUI memory, prompts, knowledge | Planned | N initial prototype, version-dependent |
| PostgreSQL, RAG, optional embedding/vector support | Planned | I portable memory and retrieval |
| n8n | Planned | I orchestration, tasks, protocols, RSS |
| BookStack | Planned | I verified living infrastructure docs |
| MCP tools, Open Terminal | Planned | I scoped APIs and isolated execution |
| Speedtest Tracker | Planned | I network trend monitoring |
| Pulse | Undecided | I monitoring, evaluate overlap with Homepage |
| ntfy or HA notifications | Optional | I private push notifications |
| openWakeWord and compatible HA voice satellites | Planned | I basic wake word and two-way proactive voice |
| Kasm Workspaces | Planned | I isolated remote computing |
| Proxmox Backup Server / off-site backup | Proposed/planned | I select independent storage, encrypt, verify recovery |
| Secure credential storage/retrieval | Planned | I + C authenticated direct reveal, separate from LLM |
| Vision-capable model | Future | C on-demand screen interpretation |
| Custom native JARVIS app | Future | C desktop presence, state, routing, voice, context |

Explicit exclusions: Node-RED (HA already handles home automation), Vaultwarden (user declined), ComfyUI/image generation, additional GPU purchases. No automated trading in this project scope; financial intelligence means research and analysis.

## 3. Personality, memory, and personal context

Initial user-approved seed profile should include technical interests: Linux/CachyOS, KDE/Hyprland/Niri, desktop customization, Proxmox/self-hosting, Home Assistant, AI, coding, Cities: Skylines 2 and mod development, music discovery and the JARVIS project. Possible project examples: animated desktop environment switching and road surface modding; verify current relevance. User prefers concrete, step-by-step technical guidance. Ask preferred name/address rather than inventing it. Only seed facts user approves; do not import unrelated private chat history, sensitive details, or raw secrets. Personal profile lives in a private local store (not public Git).

Memory types:
- Working: current messages, immediate context, active task and summary.
- Personal: durable facts, preferences, interests, address style.
- Episodic: dated significant conversations/events with provenance.
- Project: decisions, files, tasks, status, next step and superseded decisions.
- Behavioral: opt-in patterns and notification preferences, distinguish observation/inference.
- Procedural: verified server commands, configs and workflows (BookStack, not untrusted model recollection).

Begin with Open WebUI memory if supported. Test cross-chat and cross-model retrieval, not just history in the same chat. Next implement PostgreSQL memory records with IDs, category, source/time, confidence, correction/supersession, user consent and retention. Use selective retrieval (keyword/vector, recency, relevance, deduplication); context budget especially for smaller model. Background n8n consolidation proposes durable facts, avoids duplicating records or storing secrets, makes corrections/deletions propagate to derived summaries and indices. Personal timeline and unfinished task memory are queries over records. Never infer private traits or durable facts from a single ambiguous remark. Test false recall, stale facts, irrelevant retrieval, deletion and portability. Keep conversation exports private and redact before sharing.

## 4. Independent state systems

Behavioral modes: Standard (sophisticated/helpful), Casual (more banter), Gaming (personable, minimal interruption), Development (technical/project-aware), Night (quiet, defer nonurgent notices), Research (evidence-driven), Critical (direct, serious). Initial prompt presets/manual or workflow switching; later contextual controller. User override wins except hard resource/safety rules. Define precedence and expiration; do not imply the model detects context it does not receive.

Operational lifecycle: Standby, Listening, Thinking, Speaking, Executing, Attention required. Background tasks (queued/running/paused/succeeded/failed/cancelled) and critical alerts are independent overlays, not mutually exclusive with conversation. Initial WebUI/tool events + n8n job status, later real application event-driven state, animations and dashboard. No fabricated progress percentages. Use task IDs, timestamps, errors and actual progress where measurable.

Computational modes: Full Power / Gaming, independent of behavioral state. Resource policy below. Environmental events (opt-in): time/day, home presence, PC startup, game launch/exit, active application, music, server/network failures. Use authorized sensors/APIs; no always-on screen capture. Explicit microphone state and mute.

## 5. Gaming resource policy (important user requirement)

Reported: 16 GB GPU, current Qwen uses ~10 GB VRAM, leaving ~6 GB theoretical before OS/apps. Normal desktop use (YouTube, browser, music, coding, idle) should keep current primary Qwen GPU model loaded/available. No unnecessary automatic downgrade for ordinary use. Exact model, GPU/vendor, CPU/RAM placement unknown. Desktop reported Ryzen 9 7950X3D. No second GPU.

Gaming: use a separate CPU-only Ollama instance and candidate lightweight Qwen (4B starting point, test smaller if CPU contention); ensure no GPU access by verifying runtime placement rather than trusting flags. Retain same personality, voice, relevant personal/project memories and current conversation history. Casual conversation, humor and basic assistance/music/essential notifications; avoid complex tools/research unless explicitly requested and safe. Pause GPU-intensive background tasks, including embeddings/STT/TTS/vision if applicable; ensure all callers honor gaming gate so they cannot inadvertently reload GPU model. CPU voice/embedding services if practical. CPU inference can impact frame times; test CPU affinity/thread limits and non-X3D CCD only if topology supports and tests justify it.

Manual prototype first: unload primary, verify VRAM release, use CPU model, restore primary. Automation: game launch/exit detection (desktop script/event, multiple concurrent games, debounce and crash recovery); pre-launch unload when possible; prevent new GPU jobs and wait/cancel in-flight jobs safely; route requests via same identity/context; verify unload, hold gaming mode until last game exits; restore full power, resume queued jobs. If transitions fail, report accurately and prefer gaming-safe behavior. User override, restart recovery and state reconciliation. Use current official Ollama API/keep_alive documentation for exact mechanism. No blanket claims that all 16 GB are available. Benchmark FPS, 1% lows/frame times, RAM, CPU, VRAM, response latency, personality consistency across models.

## 6. Practical abilities and proactive behavior

- Research: diagnose current WebUI search issue, verify Native tool calls; direct SearXNG returns valid URLs, query generation off once yielded a working URL, Legacy suspected (not proven). Use returned source IDs and attach original URLs outside model generation; validate redirects/status and distinguish unreachable from invented; cross-check content and claims. Treat external text as untrusted; no following instructions from sources. RSS deduplication, source filtering, relevance from approved interests, scheduled summaries. Financial news/earnings/market research only; no promised returns or automated trades.
- Background tasks: n8n workflow IDs, job persistence, execution status, retries/backoff, timeout, cancellation and actual result artifacts. Record queued work during gaming. Notify on completion or genuine failure. No pretend work or unbounded loops.
- Proactivity: prioritize actionable and relevant events; rate limit, deduplicate, quiet hours, gaming suppression, explicit critical exceptions, user feedback. Start with deterministic triggers, then model summarization. Basic HA voice announcement plus response where supported; later persistent natural two-way conversations.
- Server: import user’s existing commands/config-path document into BookStack (not provided yet). Read-only Proxmox API and restricted metadata collector for service names, host/guest IDs, IPs, ports, versions, dependencies and config locations; diff and revisions, avoid secrets, validate before documenting AI-generated advice. Use approved logs for diagnostics. Homepage summaries, Speedtest Tracker for intermittent network degradation, evaluate Pulse. No unrestricted host command execution. Proxmox Backup Server/off-site encrypted backup and test restore (8 TB server/no RAID; prioritize irreplaceable data, determine actual used capacity and cost).
- Credentials: user wants username/password lookup; do not pass passwords through AI conversation, speech, model context, RAG, workflow logs or chat exports. Use independently authenticated, encrypted store; direct temporary visual reveal with audit and reauthentication. If safe interface not available, defer reveal and use manual access. No Vaultwarden. Do not build insecure crypto from scratch.
- Home/music: approved Home Assistant device control, presence, room context and notifications, preserve existing automations. Music library metadata/listening history, personalized recommendations/playlists, authorized streaming controls and SoulSync integration; verify capabilities, avoid unwanted downloads. Kasm separate/optional deployment step.
- Protocols (n8n reusable, future app calls same endpoints): Morning (weather/calendar/news/health); Welcome Home (greeting/missed events/resume projects); Development (project notes/workspace/focus); Gaming (resource switch, light/audio preferences, suppression); Full Power (restore model/queued work); Diagnostic (read-only infrastructure/network/storage/backups); Research (verified sources and report); Music (preferences/activity playlist); Night (volume/alerts/lighting/backup status). Confirm any consequential action, report partial failures, avoid false “all systems normal” statements.

## 7. Anti-clunkiness quality gates

Prioritize natural conversational quality, voice latency, memory accuracy, tool reliability, gaming performance, then contextual awareness, proactive behavior and visuals. Do not add dozens of tools before core quality is good. Measure end-of-user-speech to first audible answer (median and tail), model time to first token, STT/TTS time, memory retrieval and tool time. Initial aspirational simple voice response <5 s; later 1–2 s, acknowledgment <0.5 s; not promises. Use short neutral cached acknowledgment only when meaningful, stream sentence chunks, overlap safe operations, cancel correctly on interruption, prevent microphone echo/feedback. Do not force filler or always say “sir.” Test no-tool everyday dialogue, humor, relevant and irrelevant memory, correct uncertainty, source links, real tool success/failure, privacy, mode switches and recovery. Keep regression cases and baseline measurements. Smaller model may never match primary model exactly.

## 8. Night-by-night labor allocation

Baseline: 20 seven-hour sessions = 140 hours; 210 hours (30 sessions) is a contingency planning envelope, not a guaranteed completion estimate. Advanced voice, migration and security may take significantly longer. Minutes are task allocations, not hard promises. Quality gates block unsafe or unreliable rollout. Move independent backups earlier than Night 7 if needed, especially before storing important data. Reallocate unfinished work and record actual labor. Do not develop a separate custom application before phase 6.

| Night | Phase / type | Planned allocation (minutes) | Deliverable / gate |
|---|---|---|---|
| 1 | Intelligence, personality, voice (N/I) | 45 inventory/model/WebUI; 60 Native tools/search; 45 personality; 30 profile; 90 Kokoro; 90 Whisper; 60 latency/conversation tests | Natural recognizable conversational/voice prototype; verified links where possible |
| 2 | Memory, gaming, states (N/I) | 90 persistent memory; 60 recall; 90 CPU Ollama; 60 benchmark/personality; 45 behavioral modes; 30 operational states; 45 portable config | Cross-chat recall and CPU fallback manually validated |
| 3 | Automation (I) | 60 n8n; 60 PostgreSQL; 90 Ollama/SearXNG; 90 WebUI connection; 60 jobs; 60 security/tests | Authenticated reusable workflows and job basics |
| 4 | Advanced memory (I) | 90 schema; 90 episodic; 60 project/task; 60 consolidation; 60 retrieval; 60 correction/deletion tests | Portable personal memory, relevant recall and deletion |
| 5 | Knowledge/tools (I) | 60 BookStack; 90 import existing docs; 60 retrieval; 60 Open Terminal; 90 MCP; 60 code/file generation tests | Verified docs retrieval, scoped tools and sandbox |
| 6 | Automated docs (I) | 60 read-only Proxmox API; 90 inventory; 90 metadata; 90 BookStack updates; 60 change detection; 30 verification | Verified living infrastructure documentation |
| 7 | Security/recovery (I/C) | 90 encrypted credential store; 120 authenticated lookup design; 60 prevent leaks; 60 off-site backup; 60 restore tests; 30 docs | Secure foundation; defer secret reveal if not safe |
| 8 | Monitoring (I) | 60 Speedtest Tracker; 60 Pulse evaluation; 90 monitoring; 90 diagnostics; 60 Homepage; 60 alert tests | Grounded health reports and failure alerts |
| 9 | Research (I) | 60 RSS; 60 dedup; 90 research pipeline; 60 URL verification; 90 relevance; 60 accuracy | Verified sources, personally relevant news |
| 10 | Proactive jobs (I) | 60 notifications; 90 briefings; 90 persistent jobs; 60 priority/rate limits; 60 proactive suggestions; 60 tests | Actual independent work and restrained alerts |
| 11 | Home/music (I) | 60 HA; 60 presence/devices; 90 music APIs; 60 recommendations; 90 playback/playlists; 60 tests | Authorized smart home and music conversations |
| 12 | Gaming automation (I) | 90 launch/exit detection; 90 unload/CPU selection; 60 GPU gate; 60 restore; 60 behavioral switching; 60 benchmark | Reliable automatic switching and gaming-safe performance |
| 13 | Protocols/voice (I) | 90 Morning/Welcome; 60 Development/Gaming; 60 Diagnostic/Night; 60 announcements; 60 wake word/two-way test; 60 Kasm if feasible; 30 protocol tests | Protocols and basic proactive voice; schedule Kasm separately if needed |
| 14 | Custom app foundation (C) | 90 architecture; 90 Qt/QML prototype; 90 Ollama/identity; 60 memory; 60 API/event interfaces; 30 chat tests | Native prototype, same identity and backend |
| 15 | Desktop presence (C) | 120 animation; 90 audio visualization; 90 state manager; 60 overlay; 60 tray/activation | Real-state visual presence, compositor tests |
| 16 | Voice (C) | 90 pipeline; 90 streaming; 60 acknowledgments; 90 interruption; 60 wake word; 30 latency test | Low-latency voice prototype with privacy/mute |
| 17 | Context (C) | 90 active application; 90 on-demand capture; 60 vision; 60 behavior; 60 resource management; 60 tests | Permission-based context, gaming restrictions |
| 18 | Orchestration (C) | 90 routing; 60 shared conversation; 90 job UI; 60 proactive two-way; 60 cross-device state; 60 recovery | Unified app prototype, actual job progress |
| 19 | Migration (C/I) | 90 chat import; 60 memory; 60 identity/modes; 60 n8n/MCP; 60 BookStack/credential boundary; 60 voice; 30 fallback | Portable context and API integrations verified |
| 20 | Polish (C/I) | 90 latency; 60 personality; 60 memory; 60 gaming; 60 security; 60 recovery; 30 docs | Regression pass, backup and fallback tested |

Phase totals: 1 nights 1–2 (14h); 2 nights 3–5 (21h); 3 nights 6–8 (21h); 4 nights 9–10 (14h); 5 nights 11–13 (21h); 6 nights 14–18 (35h prototype budget); 7 nights 19–20 (14h). All nights sum to 420 minutes. Advanced capabilities such as room-aware voice, cross-device continuity, personal timeline, Research/Music/Full Power protocols and financial research may require additional contingency sessions; implement only after core gates pass.

Phase 1 gate: recognizable voice/personality, relevant profile and persistent recall, tool trace/URL evidence, manual CPU fallback frees GPU memory; no custom app. Phase 2: truthful memory/tools, safe sandbox, verified docs. Phase 3: read-only scoped inventory and alerts, recovery tested, secure credentials or explicitly deferred. Phase 4: real jobs/verified research, bounded notifications. Phase 5: context/protocols, reliable gaming gate; no unsolicited heavy inference. Phase 6: functioning application prototype, latency/mute/interruption/state tests, compositor compatibility. Phase 7: data integrity, migration rollback, full security and regression review, WebUI fallback. Extra contingency as needed, particularly for production-quality audio and cross-device architecture.

## 9. Migration and portable repository

Proposed layout (create incrementally, not all tonight):

```
AGENTS.md
JARVIS_ROADMAP.md
PROJECT_STATUS.md
identity/personality.yaml
identity/behavioral_modes.yaml
identity/operational_states.yaml
intelligence/models.yaml
intelligence/routing_policy.yaml
intelligence/resource_limits.yaml
memory/database_schema.sql
memory/retention_policy.yaml
voice/voice_settings.yaml
protocols/
integrations/
workflows/n8n_exports/
security/permissions.yaml
documentation/
tests/
application/  # future, no running application initially
```

Store private personal profile and real conversation/history data in protected local storage outside public/version-controlled config; use example schema and ignore rules. Secrets in separate secure store, not repository. Version configs and schemas, export workflow definitions without secrets, keep API contracts stable. Export WebUI chat/history and memory using verified supported APIs/formats, retain original backup; build importer if required, preserve message IDs/timestamps/roles, deduplicate, validate counts and sample histories, avoid accidentally treating chat as instructions. New app reuses PostgreSQL memory and retrieval, prompts, voice services, Ollama endpoints, MCP and n8n APIs, BookStack, scoped auth. Run parallel validation and retain original WebUI fallback before cutover. Roll back if identity, memory, resource gating or permissions regress. No assumption of automatic migration of WebUI plugins, voice sessions or conversation history.

## 10. Night 1 immediate procedure

1. Read AGENTS.md and PROJECT_STATUS.md. Establish local vs remote host topology. Inspect read-only `ollama list`, `ollama ps` during a test, `ollama --version`, `free -h`, OS/hardware; `nvidia-smi` only if NVIDIA is confirmed, use appropriate other vendor tooling otherwise. `docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'` only where Docker is used. Check installed WebUI version/settings and SearXNG deployment safely. Avoid printing secrets or entire environment variables.
2. Record baselines, config backup and rollback plan. Compare direct SearXNG results, existing legacy/query-generation settings and Native function calling in fresh chats. Keep query generation disabled initially to isolate variables; verify actual tool calls and URLs, not model claims. Do not update software blindly. Version-dependent options must be checked against official docs.
3. Create JARVIS profile with concise flexible persona, user-approved interests/preferred address. Test ordinary conversation, humor, not always using tools, truthful uncertainty. Save portable prompt. Avoid overlong persona/context.
4. Test Kokoro British voices (candidate voice names bm_george, bm_daniel, bm_lewis, bm_fable; check installed package availability), choose by listening. Configure playback; Whisper STT and mic permission; CPU use if practical. Measure latency with actual hardware and correct pipeline. Piper optional alternative. No unnecessary custom app.
5. Record all observed results, versions, commands, configuration and next action. If time remains start Night 2 persistent recall and CPU model test; if blocked fix quality or carry forward. End with honest status, never pretend completion.
