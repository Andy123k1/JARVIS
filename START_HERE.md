# Start Project JARVIS in Codex

Extract the handoff into a private project directory (for example `~/Projects/JARVIS`). Open that directory as the workspace in Codex, or use a local terminal with Codex CLI installed and authenticated:

```bash
cd ~/Projects/JARVIS
codex
```

If you already have a repository, merge these documents without overwriting existing project instructions or work. Use the local workspace/CLI for actual desktop access; a cloud workspace is not automatically connected to your Proxmox network. No remote access credentials are included. Keep the project private.

## Paste this as the first Codex message

> We are continuing Project JARVIS from a long ChatGPT planning conversation. Read AGENTS.md, JARVIS_ROADMAP.md and PROJECT_STATUS.md completely. They are the project handoff and source of truth; distinguish reported facts from verified facts. I am home and ready to start Night 1, with about seven hours available. Help me implement the project hands-on, step by step. Start with a read-only inventory of my actual Ollama/Open WebUI/SearXNG deployment and hardware, determine whether you are on the correct host, and establish a baseline for our web-search issue. Don't make changes until we understand the environment and have a rollback plan. Then test Native function calling and continue toward personality, personal profile, Kokoro voice and Whisper according to the plan. Do not start a separate custom JARVIS app yet. Keep the roadmap, decisions, evidence and next step updated in PROJECT_STATUS.md so future Codex chats can resume without losing context. Avoid printing secrets. Ask me only for information or approvals you actually need.

## Future Codex chats

Open the same folder and say:

> Read AGENTS.md, JARVIS_ROADMAP.md and PROJECT_STATUS.md. Continue from the last verified checkpoint. Confirm any assumptions that have changed; update the status after work.

These files transfer project context, not the literal original ChatGPT conversation or its interactive widgets. This is intentionally a curated handoff; unrelated personal information is excluded. Keep the original ChatGPT conversation as a reference if exact wording is needed.
