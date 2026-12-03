# ReMe procedure pilot

This pilot uses ReMe `0.4.2.3` to retrieve a reviewed troubleshooting procedure by keyword. The only procedure records the verified Honcho embedding dimension repair. The Docker image runs ReMe's BM25 component alongside a fixed read-only health probe. It uses no model endpoint at runtime. The procedure directory is mounted read-only and the index is rebuilt from it at startup. [ReMe source](https://github.com/agentscope-ai/ReMe/tree/v0.4.2.3/reme/components/keyword_index)

## Install in Proxmox guest 107

Stage this directory, `workflows/reme-honcho-diagnostic.json`, and `integrations/reme_procedure.py` together as `/opt/jarvis-reme`. Run `bash /opt/jarvis-reme/install.sh` inside guest 107. The installer starts the new ReMe container on the existing `ai-search` network with no published port. It imports the unpublished workflow and its scoped credential into n8n and writes a 0600 credential file for Open WebUI. The first build downloads Python dependencies. The installed runtime reads from the local procedure directory.

1. In n8n, publish **JARVIS - Honcho startup diagnostic**.
2. In Open WebUI **Admin Panel → Functions**, create and enable **JARVIS Verified Procedures** from `reme_procedure.py`. In **Workspace → Models → JARVIS → Filters**, add it alongside **JARVIS Honcho Memory** and save.
3. In a fresh saved JARVIS chat, ask “Run a read-only health check on Honcho and tell me what fixed its startup error last time.” Verify that the reply gives the current API health and cites `ReMe procedures/honcho-vector-dimensions.md` when describing the earlier repair.

The workflow uses a fixed Honcho API probe and returns the live result separately from the retrieved procedure. It can report health as unverified while still supplying the historical repair. An authenticated diagnostic request is the only path that reads a procedure. The Open WebUI filter runs for eligible Honcho diagnostic requests in the owner's saved JARVIS chats. Other turns skip it. Add new procedures only after verifying the outcome and recording its source.

To pause the pilot, detach its filter and unpublish its workflow. To stop the container, run `pct exec 107 -- bash -c 'cd /opt/jarvis-reme && docker compose --env-file reme.env down'`. The procedure and installer files remain available.
