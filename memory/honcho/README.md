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

The manager supports `cards`, `sessions`, `show ID`, `correct ID "New statement"`, `delete ID`, `forget-session chat-UUID`, `forget-observed PEER [--ids ID,ID]`, `add PEER "Statement" ["Statement" ...]`, and `consolidate jarvis-user`. `add` saves owner-confirmed statements after the same preview and confirmation. `forget-observed` removes conclusions about one peer that the owner never confirmed, all of them or only the listed IDs, with their descendants; `sessions` lists the 25 newest. Correction and deletion first show the applicable plan and a confirmation string. Rerunning with that exact string applies the plan. A correction adds an authenticated owner record before removing the selected conclusion and its listed descendants. A session deletion blocks future Honcho capture from that Open WebUI conversation and queues Honcho's native message cascade. This is distinct from managing the chat in Open WebUI. Peer card rebuilds run asynchronously. Conclusions with no source lineage and observations that were repeated independently can require their own review. Honcho v3.8.0 supports session-level source deletion. [Honcho deletion behavior](https://github.com/plastic-labs/honcho/blob/v3.8.0/docs/v3/documentation/features/advanced/deleting-data.mdx)

For a focused live comparison, enable the function's `timing_diagnostics` valve and use an eligible saved chat in each mode. Ask a question that needs evidence from more than one conversation, and compare evidence, quality and timing. Fast skips generative analysis. In filter `0.2.1`, Adaptive gives Dialectic 7 seconds when evidence spans multiple sessions or includes uncertainty. Deep gives it 10 seconds on eligible turns. The log reports phase timing and whether Dialectic returned, without recording the question or memory contents. Use Fast for everyday speed and switch modes for deeper memory reasoning.

```bash
pct exec 107 -- docker logs --since 10m open-webui 2>&1 | rg 'JARVIS Honcho .* recall'
```

For a configuration rollback, run the staged `upgrade.sh --rollback` with the backup directory printed by the installer. Paste the backup's `openwebui-honcho-filter.py` into the existing function. The database dump is for recovery if needed. A configuration rollback preserves conversations recorded after the upgrade.

### Reduce repeated replies

Filter `0.2.2` supplies raw prior assistant messages for requests that explicitly reference past JARVIS wording or recommendations. Ordinary replies use relevant user excerpts, conclusions and peer cards for both speakers, and relevant session summaries. Capture of both speakers continues through the existing outlet. [Filter source](../../integrations/honcho_memory.py) · [Matched generation comparison](../../benchmarks/README.md#compare-generated-replies-with-and-without-the-old-wording)

Filter `0.2.3` applies the same explicit-recall rule to learned assistant behavioral observations. User behavioral observations, reviewed facts, preferences, decisions and conflicting evidence remain eligible for ordinary recall. Honcho retains its stored observations and source messages. [Memory trace](../../benchmarks/README.md#locate-repeated-wording-in-the-active-filters-memory)

To stage the original `0.2.2` update with approval, run this on the Proxmox host. It reads the active function's source and stages an original and a merged copy in a new backup directory inside guest 107. It prints the merged Python source after checking its syntax.

```bash
pct exec 107 -- bash -se <<'JARVIS_STAGE_FILTER'
set -euo pipefail
umask 077
cd /opt/jarvis-honcho
mkdir -p backups
backup=$(mktemp -d "$PWD/backups/reply-filter.XXXXXX")
printf 'Backup directory in guest 107: %s\n' "$backup"
docker exec -i open-webui python3 -B - >"$backup/before.py" <<'PY'
import json
import sqlite3

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    rows = db.execute('''SELECT id, content FROM "function"
                         WHERE name = ? AND type = ? AND is_active = 1''',
                      ('JARVIS Honcho Memory', 'filter')).fetchall()
    model = db.execute('SELECT meta FROM model WHERE id = ?', ('jarvis',)).fetchone()
if len(rows) != 1 or not rows[0][1] or model is None:
    raise SystemExit('Could not find the active JARVIS Honcho Memory function.')
if rows[0][0] not in (json.loads(model[0] or '{}').get('filterIds') or []):
    raise SystemExit('The active Honcho function is not attached to JARVIS.')
print(rows[0][1], end='')
PY
python3 -B - "$backup" <<'PY'
import ast
import re
import sys
from pathlib import Path
from textwrap import indent

backup = Path(sys.argv[1])
source = (backup / 'before.py').read_text()
tree = ast.parse(source)
lines = source.splitlines(keepends=True)
edits = []

def unique(nodes, label):
    matches = list(nodes)
    if len(matches) != 1:
        raise SystemExit(f'Could not locate {label} in the installed filter. Original saved in {backup}.')
    return matches[0]

def replace_statement(old, new):
    expected = ast.dump(ast.parse(old).body[0])
    node = unique((item for item in ast.walk(tree) if isinstance(item, ast.stmt)
                   and ast.dump(item) == expected), old.splitlines()[0])
    edits.append((node.lineno - 1, node.end_lineno, indent(new + '\n', ' ' * node.col_offset)))

marker = unique((item for item in tree.body if isinstance(item, ast.Assign) and
                 any(isinstance(target, ast.Name) and target.id == 'LETTER_WORD' for target in item.targets)),
                'LETTER_WORD')
recall_pattern = r'''ASSISTANT_RECALL_REQUEST = re.compile(
    r"\b(?:what|which|how)(?: exactly)? did you "
    r"(?:say|tell|write|reply|answer|suggest|recommend|propose|promise|call|name|decide)\b"
    r"|\bwhat you (?:said|told|wrote|suggested|recommended|proposed|promised|called|named|decided)\b"
    r"|\b(?:(?:repeat|quote|recall|what was) your|(?:your|the) (?:old|last|earlier|previous|original)) "
    r"(?:answer|reply|response|message|recommendation|suggestion|wording)\b",
    re.IGNORECASE,
)
'''
edits.append((marker.end_lineno, marker.end_lineno, recall_pattern))
session = unique((item for item in tree.body if isinstance(item, ast.FunctionDef)
                  and item.name == '_session_context'), '_session_context')
expected_args = ast.parse('def f(result, session, terms, current, forgotten): pass').body[0].args
if ast.dump(session.args) != ast.dump(expected_args):
    raise SystemExit(f'The installed session helper has different arguments. Original saved in {backup}.')
last_arg = session.args.args[-1]
line = lines[last_arg.end_lineno - 1]
column = last_arg.end_col_offset
edits.append((last_arg.end_lineno - 1, last_arg.end_lineno, line[:column] + ', speakers' + line[column:]))

replace_statement('messages = _history(result.get("messages"), terms, current, forgotten)',
                  'messages = [item for item in _history(result.get("messages"), terms, current, forgotten)\n'
                  '            if item["speaker"] in speakers]')
replace_statement('if history:\n    context["conversation_evidence"] = history',
                  'speakers = {"user", "assistant"} if ASSISTANT_RECALL_REQUEST.search(query) else {"user"}\n'
                  'evidence = [item for item in history if item["speaker"] in speakers]\n'
                  'if evidence:\n    context["conversation_evidence"] = evidence')
replace_statement('prior = _session_context(additional.get("session"), sessions[0], terms, current_session, forgotten)',
                  'prior = _session_context(additional.get("session"), sessions[0], terms, current_session, forgotten, speakers)')
for start, end, replacement in sorted(edits, reverse=True):
    lines[start:end] = [replacement]
updated, count = re.subn(r'^version: 0\.2\.[01][ \t]*$', 'version: 0.2.2', ''.join(lines), flags=re.MULTILINE)
if count != 1:
    raise SystemExit(f'Expected an installed filter version of 0.2.0 or 0.2.1. Original saved in {backup}.')
compile(updated, str(backup / 'after.py'), 'exec')
(backup / 'after.py').write_text(updated)
PY
printf '\nCopy the Python source below, ending just above the Prepared source line.\n\n'
cat "$backup/after.py"
printf '\nPrepared source: %s/after.py\nOriginal source: %s/before.py\n' "$backup" "$backup"
JARVIS_STAGE_FILTER
```

Open **Admin Panel → Functions → JARVIS Honcho Memory → Edit**. Replace the editor's Python source with the staged output and save under the existing function ID. To roll back, print the `before.py` path from guest 107 with `pct exec 107 -- cat <path>` and save that source in the same editor.

In separate fresh saved JARVIS chats, rerun the conversational vacuum prompt, ask what JARVIS previously said about the vacuum, and repeat the animal recall check. Compare three generations of the conversational prompt, check that the explicit request can recall the old wording, and verify the expected recall items. Keep the model and chat temperature fixed for the comparison.

#### Stage filter 0.2.3 from the active 0.2.2 source

Run the following on Proxmox, then save the printed Python source in the existing **JARVIS Honcho Memory** function editor. This backs up the active code in guest 107 and verifies the candidate against the reviewed `0.2.3` syntax. To roll back, restore the printed `before.py` source in the same editor.

```bash
pct exec 107 -- python3 -B - <<'JARVIS_STAGE_023'
import ast
import hashlib
import os
import re
import subprocess
from pathlib import Path
from tempfile import mkdtemp
from textwrap import indent

read_active = '''
import json
import sqlite3

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    filters = db.execute(
        'SELECT id, content FROM "function" WHERE name = ? AND type = ? AND is_active = 1',
        ('JARVIS Honcho Memory', 'filter'),
    ).fetchall()
    preset = db.execute('SELECT meta FROM model WHERE id = ?', ('jarvis',)).fetchone()
if len(filters) != 1 or not filters[0][1] or not preset:
    raise SystemExit('Could not verify the active JARVIS Honcho Memory function.')
if filters[0][0] not in (json.loads(preset[0] or '{}').get('filterIds') or []):
    raise SystemExit('The active Honcho function is not attached to JARVIS.')
print(filters[0][1], end='')
'''
original = subprocess.run(
    ['docker', 'exec', '-i', 'open-webui', 'python3', '-B', '-'],
    input=read_active.encode(), stdout=subprocess.PIPE, check=True,
).stdout
os.umask(0o077)
root = Path('/opt/jarvis-honcho/backups')
root.mkdir(parents=True, exist_ok=True)
backup = Path(mkdtemp(prefix='reply-filter-023.', dir=root))
(backup / 'before.py').write_bytes(original)
print(f'Original source in guest 107: {backup}/before.py', flush=True)

source = original.decode()
tree = ast.parse(source.strip())

def digest(parsed):
    return hashlib.sha256(ast.unparse(parsed).encode()).hexdigest()

if digest(tree) != '1ef92fe824df42b3795cd4ede4c6ec1a28db7ab2b9abd406c9ea49d9f299cff5':
    raise SystemExit('The active source differs from the reviewed 0.2.2 filter.')

lines = source.strip().splitlines(keepends=True)
edits = []

def replace_statement(before, after):
    expected = ast.dump(ast.parse(before).body[0])
    node = next(item for item in ast.walk(tree) if isinstance(item, ast.stmt) and ast.dump(item) == expected)
    edits.append((node.lineno - 1, node.end_lineno, indent(after + '\n', ' ' * node.col_offset)))

definition = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == '_conclusions')
argument = definition.args.args[-1]
line = lines[argument.end_lineno - 1]
column = argument.end_col_offset
edits.append((argument.end_lineno - 1, argument.end_lineno,
              line[:column] + ', *, allow_assistant_behavior' + line[column:]))

key = 'key = (peer, category, " ".join(content.casefold().split()))'
replace_statement(key,
                  'if not allow_assistant_behavior and peer == PEERS["assistant"] and category == "behavioral_observations":\n'
                  '    continue\n' + key)
header = 'for peer, result in zip(peers, (conclusions, assistant_conclusions)):'
replace_statement(header + '\n    _conclusions(result, peer, context, seen, forgotten, review_key)',
                  'recall_assistant = ASSISTANT_RECALL_REQUEST.search(query) is not None\n' + header +
                  '\n    _conclusions(result, peer, context, seen, forgotten, review_key, allow_assistant_behavior=recall_assistant)')
replace_statement('speakers = {"user", "assistant"} if ASSISTANT_RECALL_REQUEST.search(query) else {"user"}',
                  'speakers = {"user", "assistant"} if recall_assistant else {"user"}')

for start, end, replacement in sorted(edits, reverse=True):
    lines[start:end] = [replacement]
updated = re.sub(r'^version: 0\.2\.2$', 'version: 0.2.3', ''.join(lines), flags=re.MULTILINE) + '\n'
if digest(ast.parse(updated)) != 'f84990adefc0492d362e72d2ed822d140023c466fb1acb2efb4459dcd398efc4':
    raise SystemExit('The staged source differs from the reviewed 0.2.3 filter.')
(backup / 'after.py').write_text(updated)
print('\nCopy the Python below, ending just above the Prepared source line.\n')
print(updated, end='')
print(f'\nPrepared source in guest 107: {backup}/after.py')
JARVIS_STAGE_023
```

### CPU embedding route

With approval for the Honcho API and deriver restart, run `bash route_embeddings_cpu.sh` inside guest 107. The script uses the validated `qwen3-embedding:0.6b` digest, Ollama `0.40.19`, two inference threads and a 3 GiB memory limit on Honcho's internal data network. The downloader and CPU service use the same model directory on a dedicated volume. Before recreating the API and deriver, the script backs up the routing and database and checks both endpoints against the benchmark digest from each Honcho service. If a digest differs, it prints the reported and expected values and stops. The post-switch check uses existing message search and checks both peers' conclusions. [Embedding benchmarks](../../benchmarks/README.md#honcho-embedding-placement-comparison)

Run `bash route_embeddings_cpu.sh --check` to repeat the live checks. Run `bash route_embeddings_cpu.sh --rollback BACKUP_DIRECTORY` with the printed path to restore the desktop route and stop the CPU endpoint. The installer also attempts that rollback if the switch fails. The database dump is for recovery, and a route rollback preserves newer Honcho records.

### Worker context trial

In guest 107, run `bash trial_deriver_context.sh` with approval to update the desktop Ollama catalog and restart the background deriver. It creates an alias of the installed Qwen3 14B Q4_K_M with the 12,228-token context requested by Open WebUI. It checks that the alias refers to the same weights and preserves the prompt and generation settings, then applies the alias only to the deriver. Check two ordinary saved chat turns and their subsequent derivation in the desktop journal to verify runner reuse and capture GPU memory and load timings.

Run `bash trial_deriver_context.sh --rollback BACKUP_DIRECTORY` in guest 107 with the printed backup path to restore the previous worker model and restart the deriver. The launcher also attempts this rollback if worker startup or verification fails.

Ollama publishes the worker alias in its model list. To hide it from the normal chat picker, open Open WebUI **Settings → Admin → Models**, find `qwen3:14b-12228`, and choose **Hide Model** from that row's **More Options** menu. This saves visibility in Open WebUI. Honcho uses the Ollama alias directly. In a new chat, select only **JARVIS** and use **Set as default** in the model picker to save the choice for your account. [Model visibility](https://github.com/open-webui/open-webui/blob/v0.13.5/src/lib/components/admin/Settings/Models/ModelMenu.svelte#L80) · [Personal model default](https://github.com/open-webui/open-webui/blob/v0.13.5/src/lib/components/chat/ModelSelector.svelte#L31)

#### Align Dialectic

The Honcho API runs Dialectic with plain `qwen3:14b` through Ollama's OpenAI-compatible endpoint, which uses Ollama's default context. On recall turns that call Dialectic, Ollama reloads Qwen for that context and again for the 12,228-token chat requests, and the Pilot's intent and mood calls timed out behind the reloads. `align_dialectic_context.sh` sets every Dialectic level in the API service to the `qwen3:14b-12228` alias the worker already uses, recreates only the API, verifies the setting and prints a backup for `--rollback`. `--check` reports the current API and worker models without changes. Recall is unavailable for a few seconds while the API restarts; JARVIS answers without memory in that window.

#### Align session summaries

With the worker context trial active, use the same alias for session summaries. This changes one worker setting and briefly restarts the deriver. The printed backup can be passed to the trial script's `--rollback` option to restore the derivation-only trial configuration.

Run on the Proxmox host.

```bash
pct exec 107 -- bash -se <<'JARVIS_SUMMARY'
set -euo pipefail
umask 077
cd /opt/jarvis-honcho
exec 9>.honcho-upgrade.lock
flock -n 9

compose=(docker compose --env-file honcho.env -f compose.yaml)
backup=$(mktemp -d "$PWD/backups/deriver-context.XXXXXX")
cp -p -- compose.yaml "$backup/compose.yaml"
python3 - "$backup" <<'PY'
import sys
from pathlib import Path

backup = Path(sys.argv[1])
config = (backup / "compose.yaml").read_text()
mounts = "    volumes: *tokenizer-cache\n"
old = (
    '    entrypoint: ["python", "-m", "src.deriver"]\n'
    "    environment:\n"
    "      <<: *honcho-env\n"
    "      DERIVER_MODEL_CONFIG__MODEL: qwen3:14b-12228\n"
    + mounts
)
if config.count(old) != 1:
    raise SystemExit("Could not locate the active worker trial configuration.")
new = old.replace(mounts, "      SUMMARY_MODEL_CONFIG__MODEL: qwen3:14b-12228\n" + mounts)
(backup / "compose.trial.yaml").write_text(config.replace(old, new))
PY
cmp -s compose.yaml "$backup/compose.yaml"
cp -- "$backup/compose.trial.yaml" "$backup/compose.next.yaml"
chmod --reference=compose.yaml "$backup/compose.next.yaml"
printf 'Rollback backup: %s\n' "$backup"
rollback() {
    if cmp -s compose.yaml "$backup/compose.trial.yaml"; then
        flock -u 9
        bash ./trial_deriver_context.sh --rollback "$backup" </dev/null ||
            printf 'Restore needs attention. Backup: %s\n' "$backup" >&2
    fi
}
trap rollback EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mv -- "$backup/compose.next.yaml" compose.yaml
"${compose[@]}" config --quiet </dev/null
"${compose[@]}" up -d --no-deps --pull never --wait --wait-timeout 120 deriver </dev/null
"${compose[@]}" exec -T deriver python -c '
from src.config import settings
models = (settings.DERIVER.MODEL_CONFIG.model, settings.SUMMARY.MODEL_CONFIG.model)
if models != ("qwen3:14b-12228",) * 2:
    raise SystemExit("The worker has unexpected model settings.")
print("Memory derivation and session summaries use qwen3:14b-12228.")
' </dev/null
trap - EXIT
printf '%s\n' 'Summary context change applied.'
JARVIS_SUMMARY
```

For an immediate inference check, warm the native chat runner and call the installed Honcho short-summary function with fictional text. This exercises the summary model setting directly without enqueuing work. Use the printed UTC interval to match the request against the desktop Ollama journal and check for a context reload.

```bash
pct exec 107 -- docker exec -i jarvis-honcho-deriver-1 python - <<'JARVIS_PROBE'
import asyncio
import json
import os
from datetime import datetime, timezone
from urllib.request import ProxyHandler, Request, build_opener

# Import in the worker's startup order without running the worker loop.
from src.deriver import __main__ as worker
from src.utils.summarizer import create_short_summary
from src.utils.tokens import estimate_tokens

desktop = "http://192.168.68.84:11434"
model = worker.settings.SUMMARY.MODEL_CONFIG.model
if model != "qwen3:14b-12228" or os.environ.get("LLM_OPENAI_BASE_URL") != desktop + "/v1":
    raise SystemExit("The live summary model or Ollama address differs from the worker trial.")

warmup = {
    "model": "qwen3:14b",
    "messages": [{"role": "user", "content": "Reply with OK."}],
    "stream": False,
    "think": False,
    "options": {"num_ctx": 12228, "num_predict": 8},
}
client = build_opener(ProxyHandler({}))
request = Request(desktop + "/api/chat", json.dumps(warmup).encode(),
                  {"Content-Type": "application/json"})
with client.open(request, timeout=30) as response:
    result = json.load(response)
if not result.get("done"):
    raise SystemExit("Native chat warmup did not complete.")

sample = "User: The fictional lighthouse inspection is Tuesday.\nAssistant: I will bring the checklist."

async def test_summary():
    return await asyncio.wait_for(create_short_summary(sample, estimate_tokens(sample)), timeout=30)

print("Summary start UTC", datetime.now(timezone.utc).isoformat(timespec="milliseconds"), flush=True)
result = asyncio.run(test_summary())
if not isinstance(result.content, str) or not result.content.strip():
    raise SystemExit("The summary call returned empty text.")
print("Summary verified UTC", datetime.now(timezone.utc).isoformat(timespec="milliseconds"), model)
JARVIS_PROBE
```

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

The smoke test checks workspace-scoped authentication and ingests separately authored user and assistant turns. Once the background work is complete, it checks that a fresh session has its own history and that the source conversation and both peers' own and directional representations remain available. It also compares two otherwise identical ingest sessions with `reasoning.enabled` set to `false` and `true`. Both must retain their messages. Only the enabled control should produce conclusions. Keep the fixture environment variables in the same shell. Stop it and remove its synthetic data volume after the test:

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

## Observation quality before PersonaForge

Judge initial derivation and Dream consolidation separately. Honcho `v3.8.0` labels message-derived conclusions `explicit` and links their cited messages when available. Dream adds deductive, inductive, and contradiction conclusions with links to supporting conclusions. Inspect the original citations, what a Dream run created or removed, and any peer-card changes. A completed Dream job establishes that the job ran. Review its changes to evaluate memory quality. [Conclusion schema](https://github.com/plastic-labs/honcho/blob/v3.8.0/src/schemas/api.py#L1134) · [Dream audit API](https://github.com/plastic-labs/honcho/blob/v3.8.0/src/routers/dreams.py#L24)

Use fictional evidence in an isolated workspace for the quality comparison. Collect the initial observations from both peers, then compare them with the results after Dream. Keep the inference model and input identical when testing a change to extraction or consolidation guidance.

| Case | Expected evidence |
|---|---|
| One-off joke or routine test | The chat evidence is available on request. The reply text is not promoted into a durable assistant trait. |
| Stated preference and later correction | The user peer retains the current preference and its source. The earlier preference remains dated history. |
| JARVIS repeats a user preference | The preference continues to belong to the user. |
| Explicit assistant commitment | The assistant peer retains the commitment with its supporting message. |
| Similar behavior across independent sessions | A supported behavior observation uses a short description of the pattern and cites the distinct examples. |
| Unresolved discrepancy | Recall exposes the uncertainty. Dream preserves the evidence and any owner-confirmed correction. |

Compare recall before and after consolidation, including the existing preference and exact-quote checks. Use the workspace policy and active worker configuration as the baseline. Change the extraction guidance if the error first appears in an explicit conclusion. Change consolidation guidance if a Dream run creates or amplifies it. [Live audit](../../benchmarks/README.md#audit-honcho-derivation-and-dream)

Honcho accepts `reasoning.enabled: false` for individual ingested records. It skips their direct representation queue entries and retains the source messages. The isolated mixed-session probe confirmed that a history-only turn between two eligible turns by the same peer still entered their shared derivation prompt as target-authored evidence. Use separate sessions for history-only tests. Evaluate durable and casual content within the same message separately before changing ordinary-chat admission. [Ingest queue test](https://github.com/plastic-labs/honcho/blob/v3.8.0/tests/deriver/test_ingest_enqueue.py#L148) · [Batch context](https://github.com/plastic-labs/honcho/blob/v3.8.0/src/deriver/queue_manager.py#L1125) · [Mixed-session result](../../benchmarks/README.md#observation-extraction-and-admission)

## Open WebUI integration contract

- Create one stable user peer and one stable JARVIS assistant peer in the isolated workspace. Enable observation of both peers. Add directional observation at the session level to evaluate what each peer knows about the other. Keep the assistant peer stable across models, and retain author, message ID and timestamp as source evidence. [Directional representations](https://honcho.dev/docs/v3/documentation/features/advanced/directional-representations)
- Attach a model-scoped filter to Experimental. Retrieve bounded user, assistant and historical context automatically on eligible requests before Qwen. Save the user's utterance and the final visible assistant reply from the completed turn. Use a stable source identity and reconcile ambiguous writes before retrying. Honcho's ordinary message POST can create another message when replayed. Include tests for retries, role handling, private and administrative turns, and filtering of tool outputs and injected context.
- Start from existing representations and relevant historical evidence. Benchmark direct Dialectic against Qwen's delivery of the same answer, then evaluate Adaptive mode against Fast and Deep. Keep historic evidence, inference, timestamps and uncertainty distinguishable in the payload. Verify correction and deletion across source messages and derived material before importing any existing conversations. [Representation API](https://honcho.dev/docs/v3/documentation/features/representation) · [Dialectic](https://honcho.dev/docs/v3/documentation/features/chat)
- The reviewed community plugin at `d6b8606` supplies useful inlet/outlet patterns. Its assistant ID includes the model ID, it sets `observe_me=false` for the assistant, and it attaches Memory route hooks at app scope. Use the official API and a scoped Experimental integration to meet the stable assistant representation and isolation requirements. [Community plugin source](https://github.com/unithejerk/openwebui-honcho/tree/d6b8606)

Keep n8n's checkpoint read and approved write as the authority for project status. Honcho can learn the conversation around a decision and surface that history alongside the verified checkpoint. Check workflow overlap after the comparative evaluation. ReMe is a later evaluation for learning from verified procedures, outcomes and corrections. [JARVIS roadmap](../../JARVIS_ROADMAP.md#12-revised-intelligence-architecture)
