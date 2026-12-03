# Honcho experimental foundation

JARVIS Standard is the working Open WebUI `0.13.5` configuration with the existing persona, `qwen3:14b` in desktop Ollama, and the verified n8n/PostgreSQL checkpoint tools. Honcho runs alongside it as the memory service for JARVIS Experimental. [Honcho v3.8.0 self-hosting](https://github.com/plastic-labs/honcho/blob/v3.8.0/docs/v3/contributing/self-hosting.mdx)

## Install in guest 107

Place `compose.yaml`, `install.sh`, `prepare_ollama.py`, `prepare_tokenizer_cache.py`, `provision.py` and `honcho_memory.py` together in `/opt/jarvis-honcho` in the Proxmox guest. The filter source is in `integrations/`. The deployment bundle puts the files in that location automatically.

```bash
pct exec 107 -- bash /opt/jarvis-honcho/install.sh
```

The installer checks the existing Open WebUI Docker network and local Ollama endpoint. It pulls `qwen3-embedding:0.6b` if needed and verifies the embedding dimension. Honcho starts with a separate pgvector volume and a single background deriver. API startup applies Honcho's database migrations and configures both vector columns for 1,024 dimensions. Honcho's schema tool skips matching columns and refuses to convert populated embedding tables. The API is available on the `ai-search` Docker network with workspace-scoped authentication. The password and signing secret stay in `honcho.env` in the installation directory. The scoped token is written to Open WebUI's data directory with mode `0600`. The two inference roles use the existing desktop Ollama service. Its scheduler can reload runners when model or context requests differ, so observe any changes in ordinary use.

1. In Open WebUI **Admin Panel → Functions**, add and activate `honcho_memory.py` as **JARVIS Honcho Memory**. Leave the function scoped to a model. On the Proxmox shell, `pct exec 107 -- cat /opt/jarvis-honcho/honcho_memory.py` displays the source for the editor.
2. In **Workspace → Models**, configure the Experimental preset with display name **JARVIS**, model ID `jarvis`, and base model `qwen3:14b`. Copy the working persona and model settings, and retain the current compatible tools and Checkpoint Reply filter. Select **JARVIS Honcho Memory** under **Filters** and save. An attached non-toggleable filter runs automatically for this preset. Turn off **Memory** in both **Features** and **Builtin Tools** for this preset. The filter is bound to the Open WebUI administrator selected at installation. The Honcho workspace is named `jarvis-experimental`.
3. Open a saved chat with **JARVIS**. Mention one fictional detail in ordinary conversation. After Honcho processes that turn, ask a related question in a new saved **JARVIS** chat. Fast retrieves relevant conclusions for both peers, peer cards, source messages and one related session. Adaptive also requests Dialectic when relevant evidence spans multiple sessions or includes uncertainty. Deep requests Dialectic on eligible turns with a longer timeout. A failed memory request falls back to the available chat context.

The filter records completed visible user and assistant turns with stable source IDs. It can use only a small subset of the memories that Honcho stores. It distinguishes owner-confirmed corrections, reported preferences, observations, inference and conflict. Session summaries and peer cards are secondary evidence. The persona and tool results remain authoritative for assistant identity and current project state.

## Upgrade guest 107 from the initial installation

Stage the release files in one directory and run its `upgrade.sh` inside guest 107. It backs up the existing Compose file, Honcho workspace configuration, database and the live function source. It applies only the new Dream environment settings and workspace configuration, then stages the new filter and management commands. Paste the entire staged filter into the existing **JARVIS Honcho Memory** function in Open WebUI. Its existing model attachment and valves remain in place.

Honcho consolidates when there are enough new observations and the conversation has been idle. The worker runs the native Dream specialists using the existing local Ollama server. Both groups of peer cards may start empty and populate after background processing.

Use the owner shell to review memory. This command prints personal observations in the terminal.

```bash
pct exec 107 -- /opt/jarvis-honcho/honcho list --peer jarvis-assistant
```

The manager supports `cards`, `sessions`, `show ID`, `correct ID "New statement"`, `delete ID`, `forget-session chat-UUID`, and `consolidate jarvis-user`. Correction and deletion first show the applicable plan and a confirmation string. Rerunning with that exact string applies the plan. A correction adds an authenticated owner record before removing the selected conclusion and its listed descendants. A session deletion blocks future Honcho capture from that Open WebUI conversation and queues Honcho's native message cascade. This is distinct from managing the chat in Open WebUI. Peer card rebuilds run asynchronously. Conclusions with no source lineage and observations that were repeated independently can require their own review. Honcho v3.8.0 supports session-level source deletion. [Honcho deletion behavior](https://github.com/plastic-labs/honcho/blob/v3.8.0/docs/v3/documentation/features/advanced/deleting-data.mdx)

For a focused live comparison, enable the function's `timing_diagnostics` valve and use an eligible saved chat in each mode. Ask a question that needs evidence from more than one conversation, and compare evidence, quality and timing. Fast skips generative analysis. In filter `0.2.1`, Adaptive gives Dialectic 7 seconds when evidence spans multiple sessions or includes uncertainty. Deep gives it 10 seconds on eligible turns. The log reports phase timing and whether Dialectic returned, without recording the question or memory contents. Use Fast for everyday speed and switch modes for deeper memory reasoning.

```bash
pct exec 107 -- docker logs --since 10m open-webui 2>&1 | rg 'JARVIS Honcho .* recall'
```

For a configuration rollback, run the staged `upgrade.sh --rollback` with the backup directory printed by the installer. Paste the backup's `openwebui-honcho-filter.py` into the existing function. The database dump is for recovery if needed. A configuration rollback preserves conversations recorded after the upgrade.

To pause capture, remove the Honcho filter from Experimental. To stop the service and keep the Honcho database, run:

```bash
pct exec 107 -- sh -c 'cd /opt/jarvis-honcho && docker compose --env-file honcho.env -f compose.yaml down'
```

## Run the isolated fixture

The fixture starts pinned Honcho `v3.8.0`, PostgreSQL with pgvector, the background deriver, and Honcho's deterministic provider. It uses a private Docker network with no published ports and its own data volume. It is for fictional data and verifies the service contract. Its synthetic conclusions and embeddings cannot measure the quality of any model or rank real memories. [Upstream sandbox limitations](https://github.com/plastic-labs/honcho/blob/v3.8.0/sandbox/README.md)

From the repository root on a Docker host with Compose, run:

```bash
export JARVIS_HONCHO_TOKENIZER_CACHE="$(mktemp -d)/tokenizers"
python3 memory/honcho/prepare_tokenizer_cache.py "$JARVIS_HONCHO_TOKENIZER_CACHE"
export JARVIS_HONCHO_FIXTURE_DB_PASSWORD="$(openssl rand -hex 24)"
export JARVIS_HONCHO_FIXTURE_JWT_SECRET="$(openssl rand -hex 32)"

docker compose -f memory/honcho/compose.fixture.yaml up -d --wait
docker compose -f memory/honcho/compose.fixture.yaml exec -T api python - < memory/honcho/smoke.py
```

Use a new cache directory for the fixture. The helper downloads two public tokenizer tables, checks them against tiktoken's SHA-256 values and stores the verified bytes under the filenames Honcho's tokenizer will read. The runtime mounts the cache read-only. [tiktoken table checksums](https://github.com/openai/tiktoken/blob/main/tiktoken_ext/openai_public.py)

The smoke test checks workspace-scoped authentication and ingests separately authored user and assistant turns. Once the background work is complete, it checks that a fresh session has its own history and that the source conversation and both peers' own and directional representations remain available. Keep the fixture environment variables in the same shell. Stop it and remove its synthetic data volume after the test:

```bash
docker compose -f memory/honcho/compose.fixture.yaml down --volumes
```

## Optional local inference tuning after use

Evaluate candidates against the same fictional conversations, including changing preferences, an assistant-specific commitment, conflicting evidence and irrelevant chat. Verify structured output on the deriver and tool calling on Dialectic through the local Ollama OpenAI-compatible endpoint. Compare the lower and higher-capacity models using the same prompts and context settings. The following memory estimates are planning ranges for one model at a time with moderate context. Measure real RSS, CPU and timings on the chosen host.

| Candidate | Role | Starting resource budget |
|---|---|---|
| Qwen3 4B, Q4 | CPU deriver and first Dialectic comparison | About 2–3 GiB of weights and 4–6 GiB RAM including runtime and context. |
| Qwen3 8B, Q4 | Higher-capacity comparison for extraction and Dialectic | About 4–6 GiB of weights and 7–10 GiB RAM including runtime and context. |
| Qwen3-Embedding 0.6B | CPU embedding candidate | Budget about 1–2 GiB RAM. Verify the Ollama endpoint's output against the published 1,024-dimensional default before creating a real vector store. |

Start with one worker and measure the API, database and deriver on top of that budget. Guest 107 last reported 8 GiB and two CPUs, and it already runs the working voice, web and automation services. Check current host and guest headroom before choosing placement. A separate Proxmox guest is a candidate for the evaluation. Keep the RTX 4080 SUPER's current Qwen3 14B runner available for chat while comparing memory models. [Ollama transport and output modes](https://github.com/plastic-labs/honcho/blob/v3.8.0/docs/v3/contributing/configuration.mdx) · [Qwen3 embedding dimensions](https://github.com/QwenLM/Qwen3-Embedding#available-models)

## Open WebUI integration contract

- Create one stable user peer and one stable JARVIS assistant peer in the isolated workspace. Enable observation of both peers. Add directional observation at the session level to evaluate what each peer knows about the other. Keep the assistant peer stable across models, and retain author, message ID and timestamp as source evidence. [Directional representations](https://honcho.dev/docs/v3/documentation/features/advanced/directional-representations)
- Attach a model-scoped filter to Experimental. Retrieve bounded user, assistant and historical context automatically on eligible requests before Qwen. Save the user's utterance and the final visible assistant reply from the completed turn. Use a stable source identity and reconcile ambiguous writes before retrying. Honcho's ordinary message POST can create another message when replayed. Include tests for retries, role handling, private and administrative turns, and filtering of tool outputs and injected context.
- Start from existing representations and relevant historical evidence. Benchmark direct Dialectic against Qwen's delivery of the same answer, then evaluate Adaptive mode against Fast and Deep. Keep historic evidence, inference, timestamps and uncertainty distinguishable in the payload. Verify correction and deletion across source messages and derived material before importing any existing conversations. [Representation API](https://honcho.dev/docs/v3/documentation/features/representation) · [Dialectic](https://honcho.dev/docs/v3/documentation/features/chat)
- The reviewed community plugin at `d6b8606` supplies useful inlet/outlet patterns. Its assistant ID includes the model ID, it sets `observe_me=false` for the assistant, and it attaches Memory route hooks at app scope. Use the official API and a scoped Experimental integration to meet the stable assistant representation and isolation requirements. [Community plugin source](https://github.com/unithejerk/openwebui-honcho/tree/d6b8606)

Keep n8n's checkpoint read and approved write as the authority for project status. Honcho can learn the conversation around a decision and surface that history alongside the verified checkpoint. Check workflow overlap after the comparative evaluation. ReMe is a later evaluation for learning from verified procedures, outcomes and corrections. [JARVIS roadmap](../../JARVIS_ROADMAP.md#12-revised-intelligence-architecture)
