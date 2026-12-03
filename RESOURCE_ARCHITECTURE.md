# JARVIS — Distributed resource architecture and VRAM optimization

Approved direction: 2026-12-02 (US Eastern). This is an implementation and measurement plan, not a claim of new hardware deployment. It supersedes earlier resource sequencing and the CPU-only restriction for gaming fallback in older documents: the existing Proxmox GTX 970 is now an approved candidate alongside CPU-only inference, with no new GPU purchase. Preserve existing production services and all intelligence objectives.

## Current evidence and objectives

- User reports desktop GPU usage recently reached approximately 15 of 16 GB during model use; cause and measurement units/process attribution are not verified. Earlier recorded Qwen3 14B Q4_K_M at about 12,228 context was fully GPU-resident and reported about 10,497 MiB model allocation in one run; this is not the total system VRAM and is not directly comparable to the new peak.
- Desktop: CachyOS, Ryzen 9 7950X3D, RTX 4080 SUPER 16 GB, existing Ollama/Qwen3 14B, desktop compositor/browser and hands-free client. Proxmox host: previously reported Ryzen 7 9700X; user confirms existing GTX 970 (nominal 4 GB, Maxwell SM 5.2). Verify actual PCI identity, VRAM, driver, allocation, current services, guest 107 capacity and any existing passthrough before changing anything.
- Reduce desktop peak memory and maintain safe headroom while retaining Qwen quality, personality, native tools, Honcho and voice. Initial aspirational target: roughly 11–12 GB total desktop VRAM during ordinary use (about 4–5 GB free nominally), not a guaranteed limit. Report measured peaks, baseline desktop usage and practical headroom. Maintain approximately five seconds to first visible ordinary answer where feasible; measure voice separately.
- Do not pool GPU memory across machines or assume remote layer offload is supported. Distribute independent requests/workloads across local-network endpoints. Moving secondary inference does not reduce the primary model's own weight allocation.

## Phase 0 — Read-only inventory and baseline

Before installations or changes, capture current model digests/quantizations, loaded runner options, context allocation and actual residency (/api/ps, nvidia-smi), process GPU allocations, total/free VRAM, desktop baseline and peaks, CPU/RAM and thermal/load data. Sample throughout idle, cold/warm typed and hands-free generation, embeddings, Honcho deriver/Dialectic/Dream, simultaneous requests and browser/desktop activity. Correlate request/job timing without logging private prompts or secrets. Determine whether 15 GB includes multiple resident models, parallel slots, runner reloads, cache, other applications or actual model memory. Inspect effective Ollama environment/configuration and service management, not just UI settings. Record backups and rollback, check storage and guest resource headroom. Capture conversational diversity baseline with controlled memory while doing this.

## Phase 1 — Optimize existing desktop inference without compromising quality

- Keep Qwen3 14B Q4_K_M as initial production baseline. Do not immediately lower weight quantization to Q3/Q2 or change primary model size. Verify the exact installed Ollama version supports proposed options.
- Test Flash Attention if not already enabled; evaluate OLLAMA_KV_CACHE_TYPE=q8_0 with Flash Attention (approximately half the FP16 KV cache size, not half of total VRAM). Q4 cache only as a later measured candidate if needed. Verify supported runtime and actual effect, including output quality and throughput. Test OLLAMA_NUM_PARALLEL=1 where appropriate; measure queueing under concurrent chat/background requests. Inspect loaded-model limit, keep-alive, context-specific runner reloads and task-model overrides before tuning them. Keep warm model responsiveness where practical but allow explicit unload for gaming/training.
- Optimize bounded context from Honcho and future PersonaForge. Do not truncate memory, tool schemas or conversation so aggressively that correctness suffers. Check context limits and actual prompt length, prevent duplicate injection. Test one change at a time using saved original settings, matched prompts and memory, with user approval for service restart or live mutation. Document memory, latency, correctness, diversity and tool impact.
- If these changes and workload migration do not provide adequate headroom, compare lower-weight quantizations or alternate configurations as isolated candidates; do not promote a lower-quality model just to meet a memory target.

## Phase 2 — Evaluate Proxmox GTX 970 and CPU, then deploy only justified workloads

The GTX 970 is an existing secondary accelerator candidate, not a confirmed modern inference device in this environment. Verify current official Ollama NVIDIA support (including SM 5.2), driver/CUDA/runtime version requirements, Maxwell support in exact builds, Proxmox kernel/IOMMU and guest/container architecture. NVIDIA R580 is the last driver branch supporting Maxwell per prior discussion; verify actual maintained driver and package compatibility. A support list is not proof that the installed binary runs on this card. Do not blindly install newest CUDA/driver, downgrade desktop drivers, bind VFIO, change boot parameters or restart Proxmox without an approved plan and rollback. Inspect whether GPU is already used by host/guest, IOMMU grouping, device ownership and security. Choose supported host/container device access or dedicated VM passthrough based on inventory; do not expose unrestricted devices or compromise unrelated workloads. If GPU setup is unsupported or slower, use Ryzen 9700X CPU rather than force it.

Establish an isolated LAN-only secondary inference endpoint on Proxmox (Ollama preferred if supported), scoped network/firewall access from authorized services, no public exposure. Ollama APIs may not provide native authentication; use appropriate network restrictions or authenticated gateway. Keep credentials outside Git and logs. Use a distinct endpoint and explicit provider routing, not a transparent fallback that can accidentally reload desktop GPU. Verify actual execution placement using telemetry and representative requests. Benchmark CPU vs GTX 970 at equivalent model/quantization/context: cold/warm time, throughput, RAM, VRAM, power if available, stability and impact on other services. Do not assume an old GPU beats this CPU.

Preferred workload evaluation, in order:
1. Honcho qwen3-embedding:0.6b currently configured against desktop Ollama. Move the embedding workload to the best measured Proxmox CPU/GPU endpoint if beneficial. Preserve exact model revision/digest, vector dimensions (1024), pooling/normalization/tokenization and retrieval behavior. Verify embedding outputs and search/ranking against baseline, schema compatibility and existing vectors. Do not rebuild, delete or mix incompatible vector spaces without a tested migration and backup. Test scoped endpoint overrides, indexing, retrieval, background ingestion, errors and rollback. Keep primary chat Qwen unchanged.
2. PersonaForge lightweight traits/style/state/bridge on Proxmox CPU where appropriate; inspect upstream dependencies and optional embedding backend. Use secondary embeddings or small classifier only if compatible and measured to help; no additional inference pass by default. Keep complex contextual behavioral reasoning on primary Qwen when needed and within latency budget. Do not run separate competing personality/memory engines.
3. Honcho derivation, summary, Dream and Dialectic: inspect each provider config and test smaller local specialist models only on isolated data. Compare extraction, correct subject attribution, uncertainty, source evidence, tool/structured output and reasoning quality. Do not silently downgrade these functions; retain primary Qwen where quality requires it. Coordinate scheduling, timeout and resource policies; offload or defer work only as justified.
4. Optional lightweight fallback/intent specialist: test Qwen3 0.6B, 1.7B or 4B class models only if the exact quantization, runtime and context fit. Model download size is not runtime VRAM. GTX 970 nominal 4 GB includes a segmented memory layout and has no Tensor Cores; measure fully resident placement and speed. No assumption of 4B + embeddings simultaneously fitting. Test scheduling/eviction or CPU fallback. Do not add new always-resident models unless justified.
5. Preserve working CPU Whisper and Kokoro initially. Optional GPU speech experiments only if verified compatible, useful and non-disruptive. Custom Qwen3-TTS/film-inspired voice remains deferred; do not revive it automatically.

## Target placement (candidate, subject to benchmarking)

| Component | Preferred target |
|---|---|
| Main Qwen3 14B chat/reasoning | RTX 4080 SUPER; Q4_K_M baseline |
| Honcho database/API/worker orchestration | existing Proxmox deployment |
| Honcho embeddings | Proxmox GTX 970 or Ryzen CPU, whichever wins while preserving quality |
| Honcho deriver/Dialectic/Dream | existing primary Qwen until validated specialist/CPU routing; avoid unnecessary contention |
| PersonaForge core traits, dynamic state and custom Honcho bridge | lightweight Proxmox CPU or appropriate existing filter host |
| Optional specialist reasoning/classification | measured local secondary endpoint when justified |
| Whisper/Kokoro, n8n/Open WebUI | existing working placement; preserve |
| QLoRA training | approved exclusive RTX 4080 SUPER windows |
| Gaming conversational fallback | Proxmox GTX 970 or CPU candidate; select by quality, latency and resource safety |

## Gaming and training resource safety

The future Gaming policy means desktop GPU exclusively available to the game, not necessarily CPU-only AI across the entire network. Preserve same user/assistant Honcho peers, conversation/identity, voice and PersonaForge behavior across model choices. Route all desktop GPU callers through an enforceable gate, including Honcho derivation, embeddings, Dream, Dialectic, PersonaForge, WebUI task requests and pending jobs. Pause/defer heavy work or route only validated gaming-safe tasks to the server. Cancel/drain in-flight work safely, verify primary model unload and no accidental reload; maintain multiple-game/session handling, explicit override and failure recovery. Restore Full Power only after game exit and safe state reconciliation. Test frame times, conversation quality and memory continuity; full automated gaming switch remains a later milestone, but design the endpoints now to support it. No cloud fallback without approval.

Training requires dedicated measured VRAM and approved windows. Keep dataset/feedback infrastructure CPU-side; unload primary inference and stop/defer competing GPU jobs before QLoRA, verify actual free memory, restore on completion/error. Do not attempt to aggregate 970+4080 memory for training, or run two large resident models. Preserve original model and adapters. The GTX 970 may keep lightweight approved services available during training if compatible and tested, but must not trigger desktop reload.

## Acceptance and sequence

1. Read-only hardware and live VRAM baseline; diagnose repeat generation in parallel where practical.
2. Reversible desktop memory optimization; document quality and latency.
3. Verify GTX 970 compatibility and benchmark server CPU vs GPU; create secondary endpoint only if useful, migrate embeddings first if validated. Record measured savings or explicitly record why CPU/existing placement wins. Preserve existing Honcho database, peers and API; no rebuilding unrelated components.
4. Proceed with [PERSONALITY_ARCHITECTURE.md](PERSONALITY_ARCHITECTURE.md): actual PersonaForge upstream evaluation, mandatory dynamic bridge with both Honcho peers, matched comparisons and low-latency path. Use measured resource routing and no duplicate memory.
5. Continue [TRAINING_STRATEGY.md](TRAINING_STRATEGY.md): approved private feedback, held-out evaluation, QLoRA/SFT and later DPO; validate combined context contract before substantive fine-tuning. Resume awareness/proactivity and broader capabilities after conversational foundation acceptance.

Deliverables: sanitized baseline and before/after measurements, actual host/driver/runtime compatibility evidence, versioned endpoint/routing configuration, reproducible benchmark scripts, regression results, backups/rollback, updated PROJECT_STATUS.md. No GPU changes, installations, measurements, migrations or training were performed by this documentation update. Reference entry points: https://docs.ollama.com/gpu ; https://docs.ollama.com/faq ; https://pve.proxmox.com/pve-docs/ ; verify version-specific NVIDIA driver/runtime support from NVIDIA documentation.
