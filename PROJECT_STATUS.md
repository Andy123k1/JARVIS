# Project status / session handoff

Baseline prepared from the planning conversation, 2026-11-29 (US Eastern). No live inspection, deployment or testing performed by this handoff. Reported facts below must be verified on the actual hosts.

## Reported existing ecosystem
- Proxmox VE; approximately 8 TB server storage, no RAID. Backup destination/recovery status not verified. Tailscale in use.
- Ollama, Qwen, Open WebUI and SearXNG installed. Homepage installed/configured but not integrated with AI.
- Home Assistant installed with existing automations (do not replace them); Govee bulbs/switch among devices.
- SoulSync, slskd, music streaming server, music library/storage; Psysonic on CachyOS desktop. Exact streaming server name unknown.
- CachyOS gaming desktop with Ryzen 9 7950X3D, KDE Plasma and other desktop customization interests; GPU reported 16 GB, model occupies close to 10 GB VRAM. Exact GPU model/vendor and which machine hosts inference not verified. RAM, OS/container placement and host network details unknown.

## Current known issue
Open WebUI was producing bogus/404 links in AI search responses. User tested SearXNG directly and it returned working URLs. Turning off Open WebUI web search query generation resulted in a working link in at least one test. User recalls setting function calling to Legacy and not yet trying Native. Treat these as observations, not proven root cause. Preserve the working setting, record baseline, compare Legacy/Native in fresh chats with actual tool traces and returned source URLs; avoid unnecessary changes. The exact Qwen tag and quantization are unknown (user recalls download size roughly 7–9 GB; runtime VRAM near 10 GB). Verify model capability and actual placement with live evidence.

## Decisions already made
- Open WebUI first; no separate running custom JARVIS service until later migration. Configuration repository is not a new application.
- Primary Qwen full power during normal desktop use including YouTube; gaming uses CPU-only model for personable conversation, shared voice/memory, minimal tool/background load. Auto restore when game closes. No second GPU.
- Natural British male voice, dry wit, familiarity, 'sir' or chosen preferred name (not yet provided). Seed personal profile with consent; no fixed identity assumption.
- n8n, BookStack, PostgreSQL, Whisper, Kokoro, Speedtest Tracker, Kasm, Open Terminal, MCP planned, not installed by this handoff. Pulse undecided, Piper optional, ntfy optional, backup solution to select. Exclude Node-RED, Vaultwarden, ComfyUI/image generation.
- User wants credential retrieval; implement secure direct authenticated reveal, never pass plaintext through LLM. No credentials collected here.
- Plan: 20 baseline seven-hour sessions; 140 hours base, 210 hours with contingency; advanced app/voice could take longer. Quality gates over completion count.

## Discovery checklist (not yet verified)
- [ ] Physical host topology; which machine actually runs Ollama, WebUI, SearXNG; guest/container/Docker/native method, OS and network path.
- [ ] Exact GPU vendor/model/VRAM, CPU, RAM, driver and available disk; current inference acceleration and memory usage.
- [ ] `ollama list`, `ollama ps` during inference, Ollama version, primary model tag/context/quantization.
- [ ] Open WebUI version, deployment config, current model parameters, function calling and web search settings.
- [ ] SearXNG endpoint and response/source URLs; direct vs assistant traces; no secret output.
- [ ] Current backup status and safe backup location for configs before modifications.
- [ ] Existing server documentation location (user has a document of commands and config paths; not supplied in this handoff).
- [ ] Music server product/version, Home Assistant version, voice hardware, preferred form of address.

## Completed implementation
None verified in this handoff beyond the user's reports of existing services. Night 1 has not started.

## Next action
Start Night 1: read-only inventory on correct host(s), establish a web search/voice/conversation baseline, then reversible Native tool test. If Codex cannot access remote host, ask the user to run the minimum read-only commands or authorize scoped access; do not invent connection information.

## Session log template (append per session)
- Date / night / actual labor:
- Host and verified versions:
- Changes (files, commands, services):
- Evidence/tests (redacted):
- Rollback/backup location (no secrets):
- Decisions and deviations:
- Unresolved risks/blockers:
- Next exact action:
