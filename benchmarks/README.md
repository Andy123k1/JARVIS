# JARVIS evaluation

## PersonaForge Pilot

Use the pinned PersonaForge checkout for offline checks and bundle generation.

```bash
git clone https://github.com/fQwQf/PersonaForge.git /tmp/jarvis-personaforge
git -C /tmp/jarvis-personaforge checkout --detach e1953049ab60d2ecd37a8b97d97aee185c548b98
python3 -B -m benchmarks.personaforge_pilot /tmp/jarvis-personaforge
python3 -B -m benchmarks.package_personaforge_preset /tmp/jarvis-personaforge /tmp/JARVIS-PersonaForge-Pilot.json
```

The bundle contains the function source and preset definition for the separate **JARVIS PersonaForge Pilot**. It expects the existing Honcho configuration and uses the original JARVIS preset as a live comparison. For the tested in-place upgrade from 0.1.2, generate the browser updater and paste its contents in the signed-in Open WebUI admin console. The updater verifies the previous prompt and filter scope, then backs up the filter source and preset prompt in browser storage. To restore them, set `restore` to `true` in the same updater and run it in the same browser.

```bash
python3 -B -m benchmarks.package_personaforge_preset /tmp/jarvis-personaforge /tmp/jarvis-pilot-update.js --update-from-012
```

The comparison tools generate Proxmox terminal pastes or run against the existing local Ollama model with fictional prompts. Use `benchmarks.personaforge_compare` with `--regenerate` for matched generation, and `benchmarks/personaforge_intent.py` with `--compact` to test concise delivery on already labeled turns. See the recorded live results and test limitations. [Project status](../PROJECT_STATUS.md)

For the saved spreadsheet regeneration test, open that chat and paste the read-only audit into the signed-in admin console. It reports which Pilot revision is configured, whether the filter is active, counts of saved alternatives and distinct replies, the model columns, and saved sampling overrides. Use its output to check eligibility and sampling configuration before inspecting the effective Ollama request. It reads the chat locally and prints only those metadata fields. [Regeneration audit](personaforge_regeneration_audit.js)

To try branch-specific regeneration on an installed 0.1.2 or 0.1.3 Pilot, generate the scoped browser updater. Paste its contents into the signed-in Open WebUI admin console. Set `restore` to `true` in the same script to restore the prior filter from that browser's backup.

```bash
python3 -B -m benchmarks.package_personaforge_preset /tmp/jarvis-personaforge /tmp/jarvis-regen-update.js --update-regeneration
```

Regenerate a clear joke and an open-ended request for ideas three times each. Compare the angle and the opening against earlier replies, and note any exact repeats. Repeat a factual recall turn and check that its answer remains grounded. Confirm that guided regeneration follows the user's explicit rewrite request. The updater changes the isolated Pilot filter and leaves sampler settings under Open WebUI's existing controls. [Regeneration adapter](../integrations/personaforge_webui.py)

For the calendar test, the read-only trace checks the latest matching saved Pilot turn, its completed replies, and saved sources for the old stapler example. It reads configuration and saved branch metadata. Actual provider input requires a separate trace. Run from a checkout on the Proxmox host.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - < benchmarks/personaforge_calendar_trace.py
```

The regeneration probe rebuilds the saved calendar regeneration prompt from the installed Pilot definitions and samples the Pilot model directly. It compares the live prompt with candidate guidance, writes nothing to Open WebUI or Honcho, and prints only flags, counts, timings and the generated test replies. Set `JARVIS_PROBE_ARMS` to choose arms and `JARVIS_OLLAMA_URL` if the address lookup fails.

```bash
pct exec 107 -- docker exec -i -e JARVIS_PROBE_SAMPLES=8 open-webui python3 -B - < benchmarks/personaforge_regeneration_probe.py
```

To install Pilot 0.1.5 on the installed 0.1.3 build with approach regeneration, generate the scoped updater and paste it in the signed-in admin console. It verifies the isolated filter, preset prompt and both earlier patches, keeps the previous source in browser storage, and restores it if the save fails. Set `restore` to `true` in the same script to roll back.

```bash
python3 -B -m benchmarks.package_personaforge_preset /tmp/unused /tmp/jarvis-015-update.js --update-to-015
```

The chain probe samples complete regeneration chains for the calendar remark using the installed Pilot definitions and compares the installed casual cue with a revised one. It is read-only and keeps lines short for the Proxmox web shell. To move an installed 0.1.5 Pilot to 0.1.6, generate the updater with `--update-to-016` and paste it in the signed-in admin console; set `restore` to `true` to return to 0.1.5.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - < benchmarks/personaforge_chain_probe.py
python3 -B -m benchmarks.package_personaforge_preset /tmp/unused /tmp/jarvis-016-update.js --update-to-016
```

Pilot 0.1.7 logs one metadata-only line per Pilot request with the delivery path, any reason compact delivery was skipped, the intent label or classifier error, and whether regeneration guidance and Honcho evidence were present. Generate the updater with `--update-to-017`, then read the lines after a test:

```bash
pct exec 107 -- docker logs --since 10m open-webui 2>&1 | grep 'JARVIS Pilot delivery'
```

The diversity probe loads the installed Pilot with Open WebUI imports stubbed, rebuilds its real prompt paths and compares sampling or prompt arms across fictional prompt families in fresh chats, with a fictional recall check. Pilot 0.1.8 adds the measured closing rule to ordinary replies; generate it with `--update-to-018`. Pilot 0.1.9 adds an `ideas` intent and, for regenerations of idea requests only, lists earlier ideas as already suggested; generate it with `--update-to-019`.

```bash
pct exec 107 -- docker exec -i -e JARVIS_SAMPLES=5 -e VERBOSE=1 open-webui python3 -B - < benchmarks/personaforge_diversity_probe.py
```

### Memory gate (Pilot 0.2.0)

Pilot 0.2.0 adds finalized-turn ingestion into the existing two Honcho peers, off by default. Enable it in the Pilot function's Valves with `memory_gate`; `learn_from_assistant_replies` stays off unless attribution improves. Each run logs one metadata-only line. Install the updated manager so `forget-session` also removes the companion `chat-UUID-history` session. Generate the updater with `--update-to-020`.

```bash
pct exec 107 -- docker logs --since 10m open-webui 2>&1 | grep 'JARVIS Pilot memory gate'
```

### Inform label (Pilot 0.2.1)

The first live gate run classified a stated fact ("my blue binder lives on the second shelf") as casual, so it went to history and nothing was learned from it. The read-only probe compares the installed classifier with a candidate that adds an `inform` label for lasting facts, then samples brief replies to two facts and a thank-you under the installed and candidate cues and flags replies ending with an offer or question. Pilot 0.2.1 adds the label, a one-sentence acknowledgement cue that touches on the stated detail without joking about it, and a rule to answer thanks and goodbyes briefly in fitting words with no further offer. Set `JARVIS_SKIP_LABELS=1` to sample replies only. Facts labelled `inform` are observed by the gate. Generate the updater with `--update-to-021`.

```bash
curl -fsSL https://raw.githubusercontent.com/Andy123k1/JARVIS/personaforge-pilot-regeneration-fixes/benchmarks/personaforge_inform_intent_probe.py | pct exec 107 -- docker exec -i open-webui python3 -B -
```

### Late note (Pilot 0.2.2)

The chain probe replays the four-message gate test as whole conversations and flags replies without "sir" or with a closing offer. Arms are chosen with `JARVIS_ARMS` (`installed`, `late`, `late_sir`, `brief`). Pilot 0.2.2 adopts `late_sir` for compact casual and inform turns. Generate the updater with `--update-to-022`.

```bash
curl -fsSL https://raw.githubusercontent.com/Andy123k1/JARVIS/personaforge-pilot-regeneration-fixes/benchmarks/personaforge_chain_voice_probe.py | pct exec 107 -- docker exec -i -e JARVIS_ARMS=installed open-webui python3 -B -
```

## Read-only resource baseline

On CachyOS, run `python3 benchmarks/desktop_resources.py http://192.168.68.84:11434` using the Ollama address currently configured in Open WebUI. Let the first ten seconds run idle. Send one ordinary typed JARVIS message and note when it was sent. After playback, try a normal hands-free turn and note its timing. Run the watcher longer with `--seconds` if the reported peak takes longer to reproduce. The watcher uses only read-only API routes and does not submit prompts, load models, or change settings.

`residency_change` records the transition among loaded models and runner PIDs. The terminal can stay quiet while residency is stable. `gpu_peak` pairs total device memory and per-process allocations with a nearby `/api/ps` snapshot. Process names are reduced to executable names because the NVIDIA report can include launch arguments. `runner_allocations` contains only numeric buffer and context fields from matching Ollama journal messages. Missing data can reflect permissions, unsupported NVIDIA telemetry, or absent log entries. Keep the distinction between Ollama's `size_vram` in bytes, device and process MiB, and runner-reported component allocations. The values overlap and should be compared at the same time without summing them. [Ollama 0.40.19 buffer accounting](https://github.com/ollama/ollama/blob/v0.40.19/llm/llama_server.go)

On the Proxmox host, run `bash benchmarks/proxmox_resources.sh` to identify the NVIDIA device, driver binding, VRAM, IOMMU grouping, PCI assignments, guest 107 capacity, and visible GPU devices in the guest. Check these results before choosing a CPU or GPU benchmark. The GPU support table lists the GTX 970 at compute capability 5.2. Version `0.40.19` documents a 570 or newer driver for compute capabilities 5.0 through 6.2. Verify the installed runtime and driver support separately. [Ollama 0.40.19 GPU support](https://github.com/ollama/ollama/blob/v0.40.19/docs/gpu.mdx)

## Honcho embedding placement comparison

Once a CPU-only Ollama test endpoint is available, use `python3 benchmarks/ollama_embeddings.py DESKTOP_URL CPU_URL` from a machine that can reach both. Install the matching `qwen3-embedding:0.6b` model on the test endpoint before running. The script requires the same Q8_0 model digest, sends synthetic inputs through Honcho's `/v1/embeddings` route, and checks that both return 1,024-dimensional vectors. It reports warm end-to-end timings, GPU versus CPU placement, numerical differences, and retrieval ranks of CPU queries over desktop-generated and CPU-generated documents. Corpus indices are zero-based. The fixture checks compatibility before any read from or write to the live Honcho index. Use a representative isolated retrieval check and a tested rollback before changing production routing.

With approval to run the CPU pilot, run `bash benchmarks/ollama_embeddings_cpu.sh DESKTOP_URL` inside guest 107. It starts the pinned Linux amd64 Ollama `0.40.19` image with a two-CPU limit, a 3 GiB memory cap, and a random guest loopback port. It downloads the model into the temporary container, runs the comparison, and removes the container and any anonymous volumes when it exits. Docker can reuse the downloaded image for a later run. The benchmark uses the embedding runner's observed 4,096-token context and `f16` cache for the CPU candidate. Pass `2` after the URL to set two llama.cpp inference threads within the same quota. The launcher prints the runner thread count and CPU backend when available. [Ollama release](https://github.com/ollama/ollama/releases/tag/v0.40.19) · [llama.cpp thread option](https://github.com/ggml-org/llama.cpp/blob/b12734/common/arg.cpp#L1498)

Run `bash benchmarks/ollama_embeddings_cpu.sh DESKTOP_URL 2 stored` in guest 107 for the stored-index check. It sends synthetic queries to both engines and compares their exact cosine rankings against existing vectors in the active `jarvis-experimental` workspace. The SQL transaction is read-only. It checks both self-peer conclusion collections with the filter's `0.45` cutoff and compares deduplicated message matches. The output includes counts, rank agreement, and score differences. The check never selects message or conclusion text and does not exercise Honcho's full API path or background ingestion. [Honcho pgvector conclusion query](https://github.com/plastic-labs/honcho/blob/v3.8.0/src/crud/document.py#L481)

## Direct Ollama baseline

Run on CachyOS against the Ollama address configured in Open WebUI. The address below was used in the previous session.

```bash
python3 benchmarks/ollama_latency.py http://192.168.68.84:11434
```

The script uses `qwen3:14b` by default. It reports the installed Ollama version, model quantization, allocated context, model residency and available NVIDIA readings. It records one initial request and three matched pairs of short prompts. The paired requests use the same context and sampling settings, with thinking varied per request. If the model is already resident, the script uses its reported context. If it is unloaded, the first request uses Ollama's configured context and the comparison uses the context Ollama actually allocates.

`first_token_s` measures time to the first streamed thinking or answer chunk. `first_answer_s` measures time to the first visible answer text. `wall_s` is request time through the final event. `load_ms`, `prefill_ms`, token counts and generation rate come from Ollama. Use the initial load time and the before/after residency reports to distinguish model loading from warm replies. GPU readings cover the complete run and can include other desktop workloads.

Record raw timings, answer quality and the active model settings before each experiment. Compare one change at a time. Use `--context 12288` for a separate matched test if the live WebUI setting is confirmed at that value. Preserve the known working context for longer conversations until the truncation case passes. Ollama publishes the request and timing fields in its API source. [Ollama API types](https://github.com/ollama/ollama/blob/main/api/types.go)

## Desktop KV-cache trial

After approval for the two Ollama user-service restarts, run `bash benchmarks/ollama_kv_cache_trial.sh http://192.168.68.84:11434` from the CachyOS desktop session. The trial measures FP16 and Q8_0 through the same `ollama.service` at the configured 12,228-token context. It uses a temporary user-unit drop-in and restores the original settings and API availability on exit. It checks the actual K/V types in the journal. Capture both sets of numbers under a steady desktop workload. The initial request can include a model load, so compare warm first-answer timing across the paired prompts.

Both runs include a check for two exact facts placed in a long synthetic prompt. Compare its reported prompt length and result along with total peak VRAM, model residency, and CPU and CUDA KV buffers. Different placement across CPU and GPU can make total device VRAM move by a different amount from total KV bytes. Q8 is global within the desktop Ollama process, and Honcho embeddings use their separate Proxmox service. [Ollama KV-cache settings](https://github.com/ollama/ollama/blob/v0.40.19/docs/faq.mdx#how-can-i-set-the-quantization-type-for-the-kv-cache)

For a repeat after gaming, wait for JARVIS to finish any active reply, then expire the shared Qwen runner so FP16 starts with a fresh placement decision. Look for `done_reason: unload`, then run the same comparison. In each `After initial request` line, matching `size` and `size_vram` indicate full GPU residency. [Ollama runner unload](https://github.com/ollama/ollama/blob/v0.40.19/server/routes.go#L479)

```bash
curl --noproxy '*' -fsS --max-time 5 \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3:14b","keep_alive":0}' \
  http://192.168.68.84:11434/api/generate
```

### Adopt Q8 on CachyOS

With approval for the user-service restart, run this from the desktop user session. It adds a persistent drop-in, restarts Ollama, warms Qwen at the current JARVIS context, and verifies both actual Q8 cache allocations. A failed check removes the new drop-in and attempts to restore the original service.

```bash
bash <<'JARVIS_KEEP_Q8'
{
set -euo pipefail
umask 077
unit=ollama.service
url=http://192.168.68.84:11434
dir=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$unit.d
drop_in=$dir/99-jarvis-kv-cache.conf
exec 9>"${XDG_RUNTIME_DIR:?Run this in your CachyOS user session.}/jarvis-kv-cache-trial.lock"
flock -n 9
systemctl --user is-active --quiet "$unit"
if [[ -e $drop_in || -L $drop_in ]]; then
    printf 'An override already exists at %s\n' "$drop_in" >&2
    exit 1
fi

ready() {
    for attempt in {1..20}; do
        if curl --noproxy '*' -fsS --max-time 2 "$url/api/version" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done
    printf '%s\n' 'The desktop Ollama API did not become ready.' >&2
    return 1
}

mkdir -p -- "$dir"
staged=$(mktemp "$dir/.jarvis-kv-cache.XXXXXX")
finish() {
    local status=$?
    trap - EXIT
    if (( status != 0 )) && [[ $drop_in -ef $staged ]]; then
        if rm -- "$drop_in" && systemctl --user daemon-reload &&
            systemctl --user restart "$unit" && ready; then
            echo 'Original Ollama settings restored.'
        else
            printf 'Restore needs attention. Override path: %s\n' "$drop_in" >&2
        fi
    fi
    rm -f -- "$staged"
    exit "$status"
}
trap finish EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
printf '[Service]\nEnvironment=OLLAMA_KV_CACHE_TYPE=q8_0\n' > "$staged"
ln -- "$staged" "$drop_in"

systemctl --user daemon-reload
systemctl --user restart "$unit"
ready
start=$(date --iso-8601=seconds)
curl --noproxy '*' -fsS --max-time 30 -o /dev/null \
    -H 'Content-Type: application/json' \
    -d '{"model":"qwen3:14b","messages":[{"role":"user","content":"Reply with OK."}],"stream":false,"think":false,"options":{"num_ctx":12228,"num_predict":8}}' \
    "$url/api/chat"
cache=$(journalctl --since "$start" --no-pager -o cat _COMM=ollama _COMM=llama-server |
    grep -Eo '[KV] \(q8_0\):[[:space:]]*[0-9.]+ MiB' | tail -n 4 || true)
if [[ $cache != *'K (q8_0)'* || $cache != *'V (q8_0)'* ]]; then
    echo 'The journal did not confirm both Q8 cache allocations.' >&2
    exit 1
fi
printf '%s\n' "$cache"
printf 'Q8 KV cache is active. Override saved at %s\n' "$drop_in"
} </dev/null
JARVIS_KEEP_Q8
```

To restore the original settings, remove only `99-jarvis-kv-cache.conf` from the printed directory, run `systemctl --user daemon-reload`, and restart `ollama.service` in the user manager with approval.

## Live comparisons

### Browser and playback baseline

Open a fresh `qwen3:14b` chat in Open WebUI `0.13.5` with the current JARVIS configuration. Use Thinking Off for this baseline and leave the context setting at its usual value. Enable automatic reply playback to include Kokoro audio. Paste the contents of [webui_latency.js](webui_latency.js) into the page's developer console. Click the chat's Send button for each measurement. Send a short casual prompt, let playback finish, then repeat the same prompt in that chat. Copy the `JARVIS timing` lines and the Ollama Info timing values for each reply. Run `stopJarvisTiming()` or refresh to clear the timing listeners. A fresh paste replaces an instance of the updated timer.

`first text` marks when answer text enters the browser DOM. `reply complete` marks when the response's Read Aloud button appears. `audio start` marks playback of the synthesized audio, which can include leading silence. This measures the typed-send path through automatic playback. Voice Mode transcription and timing from end of user speech are separate measurements. Use an ordinary prompt for this baseline so tool status labels and tool results do not become the first text sample.

Open WebUI can reuse synthesized audio for an identical speech request. After the same-prompt repeat, time another short prompt that produces new text to estimate warm speech synthesis. [Open WebUI 0.13.5 speech cache](https://github.com/open-webui/open-webui/blob/v0.13.5/backend/open_webui/routers/audio/__init__.py#L762)

### Thinking and context comparison

For the first browser comparison, record the version reported by `https://ai.home/api/version`. Use the live JARVIS persona and the same model, Memory and `num_ctx (Ollama)` setting in each fresh chat. Warm the runner with a short message at that context. In each test chat's Advanced Params, vary `think (Ollama)` between Off and On. Time send to the first answer text and to completion. The Think control and its request mapping are version-dependent. [Open WebUI Advanced Params](https://github.com/open-webui/open-webui/blob/main/src/lib/components/chat/Settings/Advanced/AdvancedParams.svelte)

For completed replies, hover over the Info icon to read Ollama's timing fields and record whether a Thought section appeared. Convert `total_duration`, `load_duration`, `prompt_eval_duration` and `eval_duration` from nanoseconds to seconds by dividing by one billion. To time the browser experience yourself, start a stopwatch on Send, take a lap at the first answer words, and stop when the reply is complete. [Open WebUI Ollama timing conversion](https://github.com/open-webui/open-webui/blob/main/backend/open_webui/utils/response.py)

If `load_duration` is large, repeat the same request immediately and watch `/api/ps` for model, context and VRAM changes. In Ollama `0.40.19`, chat load time includes the interval from request entry through runner acquisition. Examine the actual residency and runner configuration before tuning keep-alive or context. [Ollama 0.40.19 chat handler](https://github.com/ollama/ollama/blob/v0.40.19/server/routes.go#L3045)

To check a post-reply context change, record the original personal **Settings → Interface → Follow-Up Auto-Generation** value. Turn it off and repeat the same chat request with the residency watcher running. Compare the loaded context after the reply and the next request's load duration. Follow-up generation uses a separate task request with its own model parameters. [Open WebUI follow-up task](https://github.com/open-webui/open-webui/blob/main/backend/open_webui/routers/tasks.py#L211)

When chat and background requests use the same Ollama model with different context sizes, compare a run that matches **Admin Panel → Settings → Interface → Task Model Parameters → num_ctx (Ollama)** to the observed chat context. Record the original value for rollback. Repeat the chat twice and record the second reply plus the residency transitions. [Open WebUI task model parameters](https://github.com/open-webui/open-webui/blob/main/backend/open_webui/routers/tasks.py#L75)

| Check | Evidence |
|---|---|
| Open WebUI text | Run matched short prompts in fresh chats with the same real persona and settings. Record send to first visible word and send to completion. Inspect the timing of title, tag and follow-up requests when they occur. Share timing values and labels only. |
| Memory and tool use | Compare fresh requests with normal recall and with a controlled setting change. Record the selected tool, arguments, result and elapsed lookup time. Time the authenticated read workflow separately from Qwen's response. |
| Voice | Measure end of speech to transcription, first displayed response and first audible word in existing Voice Mode. Compare local text-to-speech synthesis time separately. Keep audio on the user's machine. |
| Candidate changes | Re-run the same cases after each change. Record context use, model residency, GPU load, response timing and the user's assessment of tone. Restore saved settings when a change regresses a working case. |

### Reply variation

Choose **JARVIS** with thinking off. Send the exact same prompt once in each of three fresh **Temporary Chats**. The Honcho filter requires an owned saved chat, so the temporary-chat comparison keeps Honcho recall and capture outside the sample.

> I've spent ten minutes looking for the mug I'm holding. Give me one short JARVIS reply.

Compare exact wording, stock openings and whether the underlying joke changes. If replies repeat here, inspect effective seed, temperature and top-p before editing the persona. If these replies vary but ordinary saved replies repeat, use matched saved chats to check whether Honcho is supplying earlier assistant wording. Keep the prompt and thinking setting fixed across the comparison. [Honcho filter scope](../integrations/honcho_memory.py) · [Open WebUI Temporary Chat](https://github.com/open-webui/open-webui/blob/v0.13.5/src/lib/components/chat/Navbar.svelte#L70)

#### Compare a direct-opening prompt

The first temporary-chat sample reused the same setup in all three replies. Two included an excuse even though the prompt asked for a remark. The portable persona includes a short desk-excuse example, but the first live probe could not match its exact wording in the saved preset. On Proxmox, use this comparison to count relevant cues without printing the system prompt, report saved preset and Ollama model sampling overrides, and test one direct-opening instruction against the saved prompt. Both variants run in memory with the same sampling settings. This probes provider behavior using the saved preset text.

```bash
pct exec 107 -- docker exec -i open-webui python3 - <<'JARVIS_STYLE'
import json
import re
import sqlite3
from urllib.request import ProxyHandler, Request, build_opener

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    row = db.execute('SELECT base_model_id, params FROM model WHERE id = ?', ('jarvis',)).fetchone()
if row is None or row[0] != 'qwen3:14b':
    raise SystemExit('Could not verify the expected JARVIS preset and base model.')
model, encoded = row
params = json.loads(encoded or '{}')
system = params.get('system')
if not isinstance(system, str) or not system.strip():
    raise SystemExit('The saved preset has no system prompt to compare.')

keys = ('seed', 'temperature', 'top_p', 'top_k', 'min_p', 'repeat_penalty', 'repeat_last_n',
        'frequency_penalty', 'presence_penalty', 'mirostat', 'mirostat_tau', 'mirostat_eta')

def numeric_sampling(values):
    selected = {}
    for key in keys:
        value = values.get(key)
        if isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                continue
        if type(value) in (int, float):
            selected[key] = value
    return selected

custom = params.get('custom_params')
sampling = {**params, **(custom if isinstance(custom, dict) else {})}
options = numeric_sampling(sampling)
print('Preset sampling overrides:', json.dumps(options, sort_keys=True), flush=True)

client = build_opener(ProxyHandler({}))
def call(route, body):
    request = Request('http://192.168.68.84:11434' + route, json.dumps(body).encode(),
                      {'Content-Type': 'application/json'})
    with client.open(request, timeout=30) as response:
        return json.load(response)

details = call('/api/show', {'model': model})
defaults = dict(line.split(maxsplit=1) for line in (details.get('parameters') or '').splitlines()
                if len(line.split(maxsplit=1)) == 2)
print('Base-model sampling overrides:', json.dumps(numeric_sampling(defaults), sort_keys=True), flush=True)
for cue in ('excuse', 'example', 'mug'):
    count = len(re.findall(rf'\b{cue}s?\b', system, re.IGNORECASE))
    print(f'Prompt mentions of {cue}: {count}')

candidate = system + '\n\nFor short casual replies, begin with the observation itself and tie any joke directly to the situation.'
prompt = 'I’ve spent ten minutes looking for the mug I’m holding. Give me one short JARVIS reply.'
options.update(num_ctx=12228, num_predict=128)
for run in range(1, 4):
    for label, system_text in (('Current prompt', system), ('Direct opening', candidate)):
        body = {'model': model, 'stream': False, 'think': False, 'options': options,
                'messages': [{'role': 'system', 'content': system_text},
                             {'role': 'user', 'content': prompt}]}
        reply = call('/api/chat', body)['message']['content'].strip()
        print(f'{run}. {label}: {reply}', flush=True)
JARVIS_STYLE
```

#### Matched temperature comparison

Run this on the Proxmox host while JARVIS is idle. Compare the measured base-model temperature of `0.6` with `0.8`. Keep the saved persona, thinking mode, top-k, top-p and repeat penalty fixed. Each pair uses the same seed and the three pairs use different seeds. The open-ended kettle prompt helps distinguish broad reply repetition from convergence on the obvious answer to the mug prompt. Compare the replies' tone and substance as well as the distinct counts.

```bash
pct exec 107 -- docker exec -i open-webui python3 - <<'JARVIS_TEMPERATURE'
import json
import sqlite3
from urllib.request import ProxyHandler, Request, build_opener

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    row = db.execute('SELECT base_model_id, params FROM model WHERE id = ?', ('jarvis',)).fetchone()
if row is None or row[0] != 'qwen3:14b':
    raise SystemExit('Could not verify the JARVIS preset and its base model.')
model, encoded = row
system = json.loads(encoded or '{}').get('system', '')
if not system.strip():
    raise SystemExit('The saved JARVIS preset has no system prompt.')

prompts = {
    'Mug': 'I’ve spent ten minutes looking for the mug I’m holding. Give me one short JARVIS reply.',
    'Kettle': 'A robot in a fictional office has taken charge of the kettle. Give me one dry JARVIS line about it.',
}
client = build_opener(ProxyHandler({}))
apostrophes = str.maketrans({'’': "'", '‘': "'"})
for name, prompt in prompts.items():
    samples = {0.6: [], 0.8: []}
    for seed in (17, 41, 73):
        for temperature in samples:
            options = {'num_ctx': 12228, 'num_predict': 128, 'seed': seed, 'temperature': temperature,
                       'top_k': 20, 'top_p': 0.95, 'repeat_penalty': 1}
            body = {'model': model, 'stream': False, 'think': False, 'options': options,
                    'messages': [{'role': 'system', 'content': system},
                                 {'role': 'user', 'content': prompt}]}
            request = Request('http://192.168.68.84:11434/api/chat', json.dumps(body).encode(),
                              {'Content-Type': 'application/json'})
            with client.open(request, timeout=30) as response:
                reply = json.load(response)['message']['content'].strip()
            samples[temperature].append(reply)
            print(f'{name} | {temperature} | seed {seed} | {reply}', flush=True)
    for temperature, replies in samples.items():
        wordings = {
            ' '.join(reply.translate(apostrophes).casefold().split())
            for reply in replies if reply
        }
        print(f'{name} | {temperature} | {len(wordings)}/3 distinct wordings', flush=True)
JARVIS_TEMPERATURE
```

#### Check for a repeated reply in Honcho context

Run this on the Proxmox host after the saved and Temporary Chat vacuum tests. It locates the saved synthetic turn and queries Honcho with the same search and related-session parameters as the repository filter. It uses the filter's existing workspace authorization and reports exact matches in prior messages without printing their text. This measures current retrieval. A match means Honcho can surface the old reply for this prompt.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - <<'JARVIS_RECALL'
import json
import re
import sqlite3
from http.client import HTTPConnection
from pathlib import Path

prompt = 'My robot vacuum just lost a fight with a sock.'
reply = 'Here’s your line, Sir. The vacuum has been occupied with a single sock since the beginning.'

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    turn = db.execute('''
        SELECT u.chat_id, c.user_id, c.chat
        FROM chat_message u JOIN chat c ON c.id = u.chat_id
        WHERE u.role = 'user' AND json_extract(u.content, '$') = ?
          AND EXISTS (
              SELECT 1 FROM chat_message a
              WHERE a.chat_id = u.chat_id AND a.role = 'assistant'
                AND a.parent_id = substr(u.id, length(u.chat_id) + 2)
                AND replace(json_extract(a.content, '$'), '’', char(39)) = ?
          )
        ORDER BY u.created_at DESC LIMIT 1
    ''', (prompt, reply.replace('’', "'"))).fetchone()
    filters = db.execute('SELECT id FROM "function" WHERE name = ? AND type = ? AND is_active = 1',
                         ('JARVIS Honcho Memory', 'filter')).fetchall()
    model = db.execute('SELECT meta FROM model WHERE id = ?', ('jarvis',)).fetchone()
if turn is None:
    raise SystemExit('Could not identify the saved vacuum test turn.')
if len(filters) != 1 or model is None or filters[0][0] not in (json.loads(model[0] or '{}').get('filterIds') or []):
    raise SystemExit('Could not verify the active Honcho filter attachment on JARVIS.')

chat_id, owner_id, chat_json = turn
chat_params = json.loads(chat_json or '{}').get('params') or {}
print('Saved chat temperature override:', chat_params.get('temperature', 'default'), flush=True)
data_dir = Path('/app/backend/data')
config = json.loads((data_dir / '.jarvis-honcho.json').read_text())
if config.get('owner_id') != owner_id or not config.get('token'):
    raise SystemExit('Could not verify Honcho authorization for the saved chat.')
current_session = f'chat-{chat_id}'
try:
    excluded = set((data_dir / '.jarvis-honcho-forgotten').read_text().splitlines())
except FileNotFoundError:
    excluded = set()
if current_session in excluded:
    raise SystemExit('The saved test chat is excluded from Honcho.')
excluded.add(current_session)

def honcho_read(method, route, payload=None):
    client = HTTPConnection('jarvis-honcho-api', 8000, timeout=8)
    try:
        client.request(method, '/v3/workspaces/jarvis-experimental' + route,
                       json.dumps(payload) if payload is not None else None,
                       {'Authorization': 'Bearer ' + config['token'], 'Content-Type': 'application/json'})
        response = client.getresponse()
        if response.status != 200:
            raise SystemExit(f'Honcho returned HTTP {response.status} during the recall check.')
        return json.load(response)
    finally:
        client.close()

words = re.compile(r'[^\W\d_]{5,}')
terms = set(words.findall(prompt.casefold()))

def prior_messages(rows):
    return [row for row in rows
            if row.get('session_id') not in excluded
            and row.get('peer_id') in {'jarvis-user', 'jarvis-assistant'}
            and isinstance(row.get('content'), str)
            and terms.intersection(words.findall(row['content'].casefold()))]

matches = honcho_read('POST', '/search', {'query': prompt, 'limit': 8})
if not isinstance(matches, list):
    raise SystemExit('Honcho returned an unexpected search response.')
prior = prior_messages(matches)
related = []
for row in prior[:4]:
    session = row.get('session_id') or ''
    if re.fullmatch(r'chat-[0-9a-f-]{36}', session):
        context = honcho_read('GET', f'/sessions/{session}/context?tokens=250&summary=true')
        if context.get('id') == session:
            related = prior_messages(context.get('messages') or [])[:2]
        break

for label, rows in (
    ('Prior search results', prior),
    ('First four eligible search results', prior[:4]),
    ('Related session candidates', related),
):
    exact = sum(row['peer_id'] == 'jarvis-assistant' and row['content'].replace('’', "'") == reply.replace('’', "'")
                for row in rows)
    print(f'{label}: {len(rows)}. Exact prior assistant reply matches: {exact}.')
JARVIS_RECALL
```

#### Compare generated replies with and without the old wording

Run on the Proxmox host while JARVIS is idle. This uses the saved JARVIS persona and a minimal reconstruction of the synthetic memory evidence. Each seed is used twice at temperature `0.8`. Both requests include the prior user message in the two memory sections. The comparison removes only the previous assistant reply from both sections. The requests go directly to desktop Ollama and use the same prompt and sampling settings for each pair.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - <<'JARVIS_REPLY_COMPARE'
import json
import sqlite3
from urllib.request import ProxyHandler, Request, build_opener

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    preset = db.execute('SELECT base_model_id, params FROM model WHERE id = ?', ('jarvis',)).fetchone()
if not preset or preset[0] != 'qwen3:14b':
    raise SystemExit('Could not verify the JARVIS preset and its base model.')
model, params = preset
persona = json.loads(params or '{}').get('system')
if not isinstance(persona, str) or not persona.strip():
    raise SystemExit('Could not load the saved JARVIS persona.')

prompt = 'My robot vacuum just lost a fight with a sock.'
old_reply = "Here's your line, Sir. The vacuum has been occupied with a single sock since the beginning."
earlier_user = {'speaker': 'user', 'text': 'My robot vacuum got stuck on a single sock. Give me one dry JARVIS line about it.'}
earlier_assistant = {'speaker': 'assistant', 'text': old_reply}
intro = 'The Honcho block contains background evidence from earlier chats. The assistant peer is you, JARVIS.'
guidance = 'Answer the latest request in your own words and in your established JARVIS voice.'
client = build_opener(ProxyHandler({}))
exact = {'Old reply included': 0, 'Old reply removed': 0}
for seed in (17, 41, 73):
    for label, history in (('Old reply included', [earlier_user, earlier_assistant]),
                           ('Old reply removed', [earlier_user])):
        evidence = {'conversation_evidence': history, 'related_session': {'messages': history}}
        system = f'{persona}\n\n{intro}\n<honcho_memory>\n{json.dumps(evidence)}\n</honcho_memory>\n\n{guidance}'
        body = {
            'model': model, 'stream': False, 'think': False,
            'options': {'num_ctx': 12228, 'num_predict': 128, 'seed': seed, 'temperature': 0.8,
                        'top_k': 20, 'top_p': 0.95, 'repeat_penalty': 1},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
        }
        request = Request('http://192.168.68.84:11434/api/chat', json.dumps(body).encode(),
                          {'Content-Type': 'application/json'})
        with client.open(request, timeout=30) as response:
            reply = json.load(response)['message']['content'].strip()
        if not reply:
            raise SystemExit(f'Empty reply for seed {seed}, {label}.')
        exact[label] += reply.replace('’', "'") == old_reply
        print(f'Seed {seed} | {label} | {reply}', flush=True)
for label, count in exact.items():
    print(f'{label}: {count}/3 exact repeats', flush=True)
JARVIS_REPLY_COMPARE
```

#### Locate repeated wording in the active filter's memory

Run on Proxmox after saving filter `0.2.2` or `0.2.3` in Open WebUI and trying the vacuum prompt in a saved chat. The check reads the latest saved vacuum test and the active function. It replays the reviewed filter's inlet in a separate process with its configured memory mode. It prints field names containing the repeated sentence and reports failed lookups. This samples the memory available now. Earlier requests may have received different evidence.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - <<'JARVIS_MEMORY_TRACE'
import ast
import asyncio
import hashlib
import json
import re
import sqlite3
from types import SimpleNamespace

with sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True) as db:
    filters = db.execute('''SELECT id, content, valves FROM "function"
                            WHERE name = ? AND type = ? AND is_active = 1''',
                         ('JARVIS Honcho Memory', 'filter')).fetchall()
    preset = db.execute('SELECT meta FROM model WHERE id = ?', ('jarvis',)).fetchone()
    turn = db.execute('''
        SELECT m.chat_id, m.id, c.user_id, json_extract(m.content, '$'), m.parent_id, c.chat
        FROM chat_message m JOIN chat c ON c.id = m.chat_id
        WHERE m.role = 'user' AND lower(json_extract(m.content, '$')) LIKE 'my robot vacuum%sock%'
        ORDER BY m.created_at DESC LIMIT 1
    ''').fetchone()
if len(filters) != 1 or not preset or filters[0][0] not in (json.loads(preset[0] or '{}').get('filterIds') or []):
    raise SystemExit('Could not verify the active Honcho filter attachment on JARVIS.')
if not turn:
    raise SystemExit('Could not find the saved vacuum test chat.')
chat_id, stored_id, owner, prompt, parent, chat_json = turn
message_id = stored_id.removeprefix(f'{chat_id}-')
tree = ast.parse(filters[0][1].strip())
version = re.search(r'^version:\s*([^\n]+)$', ast.get_docstring(tree) or '', re.MULTILINE)
print('Active source version:', version[1] if version else 'unknown', flush=True)
print('First turn of chat:', parent is None)
print('Stored temperature:', (json.loads(chat_json or '{}').get('params') or {}).get('temperature', 'default'))
print('Prompt includes a style instruction:', bool(re.search(r'\b(?:dry|give me|one line)\b', prompt, re.I)))
reviewed = {
    '1ef92fe824df42b3795cd4ede4c6ec1a28db7ab2b9abd406c9ea49d9f299cff5',
    'f84990adefc0492d362e72d2ed822d140023c466fb1acb2efb4459dcd398efc4',
}
if hashlib.sha256(ast.unparse(tree).encode()).hexdigest() not in reviewed:
    raise SystemExit('The active source differs from the reviewed filters.')

async def get_chat(key):
    return SimpleNamespace(user_id=owner) if key == chat_id else None

async def get_message(key, message):
    if (key, message) == (chat_id, message_id):
        return {'role': 'user', 'content': prompt}

tree.body = [node for node in tree.body
             if not (isinstance(node, ast.ImportFrom) and node.module.startswith('open_webui.'))]
scope = {
    '__name__': '__main__',
    'Chats': SimpleNamespace(get_chat_by_id=get_chat, get_message_by_id_and_message_id=get_message),
    'add_or_update_system_message': lambda text, messages, **kwargs: [{'role': 'system', 'content': text}, *messages],
}
exec(compile(tree, '<reviewed Honcho filter>', 'exec'), scope)
filter_instance = scope['Filter']()
settings = json.loads(filters[0][2] or '{}')
filter_instance.valves.memory_mode = settings.get('memory_mode', 'fast')
print('Recall mode:', filter_instance.valves.memory_mode, flush=True)
calls = []
call = scope['_call']

def track_lookup(*args, **kwargs):
    try:
        result = call(*args, **kwargs)
    except scope['HonchoError']:
        calls.append(False)
        raise
    calls.append(True)
    return result

scope['_call'] = track_lookup
replay = asyncio.run(filter_instance.inlet(
    {'messages': [{'role': 'user', 'content': prompt}]}, {'id': owner, 'role': 'admin'},
    {'chat_id': chat_id, 'user_message_id': message_id}, {'id': 'jarvis'},
))
print(f'Honcho lookups: {sum(calls)}/{len(calls)} succeeded')
system = replay['messages'][0]['content']
if '<honcho_memory>\n' not in system:
    raise SystemExit('The replay added no Honcho memory block.')
memory = json.loads(system.split('<honcho_memory>\n', 1)[1].split('\n</honcho_memory>', 1)[0])
needle = 'vacuum has been occupied with a single sock since the beginning'
sections = {name: value for name, value in memory.items() if name != 'related_session'}
sections.update({f'related_session.{name}': value for name, value in memory.get('related_session', {}).items()
                 if name in {'messages', 'summary'}})
for name, value in sections.items():
    print(f'{name}: {json.dumps(value).casefold().count(needle)} exact phrase matches')
for row in memory.get('behavioral_observations', []):
    if needle in row['text'].casefold():
        print(f'Matching observation ID: {row["id"]} | peer: {row["subject"]} | level: {row["level"]}')
JARVIS_MEMORY_TRACE
```

#### Audit Honcho derivation and Dream

Run on Proxmox to inspect the synthetic sock observation's citations and recent Dream job history for both peers. The command uses read operations and reports provenance, queue counts, and Dream run summaries.

```bash
pct exec 107 -- docker exec -i open-webui python3 -B - <<'JARVIS_DREAM_AUDIT'
import json
from http.client import HTTPConnection
from pathlib import Path

token = json.loads(Path('/app/backend/data/.jarvis-honcho.json').read_text())['token']

def read_honcho(method, route, payload=None):
    conn = HTTPConnection('jarvis-honcho-api', 8000, timeout=8)
    try:
        conn.request(method, '/v3/workspaces/jarvis-experimental' + route,
                     json.dumps(payload) if payload is not None else None,
                     {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            raise SystemExit(f'Honcho returned HTTP {response.status} for {route}.')
        return json.load(response)
    finally:
        conn.close()

queue = read_honcho('GET', '/queue/status')
print('Queue:', {key: queue.get(key) for key in ('pending_work_units', 'in_progress_work_units')})
for peer in ('jarvis-user', 'jarvis-assistant'):
    rows = read_honcho('POST', '/dreams/list?size=3', {'observer_id': peer, 'observed_id': peer})['items']
    print(f'Recent Dream runs for {peer}: {len(rows)}')
    for row in rows:
        print({key: row.get(key) for key in ('dream_type', 'trigger_reason', 'status', 'started_at',
                                            'created_count', 'removed_count', 'peer_card_updated')})

peer = 'jarvis-assistant'
rows = read_honcho('POST', '/conclusions/query', {
    'query': 'My robot vacuum just lost a fight with a sock.', 'top_k': 8, 'distance': 0.45,
    'filters': {'observer_id': peer, 'observed_id': peer},
})
needle = 'vacuum has been occupied with a single sock since the beginning'
matching = [row for row in rows if needle in (row.get('content') or '').casefold()]
print(f'Matching assistant conclusions: {len(matching)}')
for row in matching:
    messages = row.get('source_message_ids')
    print('Observation:', {'level': row.get('level'), 'times_derived': row.get('times_derived'),
                           'cited_messages': len(set(messages)) if messages is not None else 'unrecorded',
                           'supporting_conclusions': len(set(row.get('source_ids') or [])),
                           'created_at': row.get('created_at')})
JARVIS_DREAM_AUDIT
```

#### Observation extraction and admission

The Qwen3 14B derivation comparisons found that both alternative rubrics and enabled reasoning retained standalone jokes and quoted replies as explicit observations. The enabled reasoning comparison took 7.26–12.02 seconds versus 0.86–2.96 seconds with reasoning off, and both settings missed a durable binder-location fact in the mixed case. Keep the measured result as a quality baseline.

Test Honcho's native admission behavior in the disposable stack. The fixture sends matching source messages through history-only ingestion and an observation-enabled control, then checks retained messages and derived conclusions. Use the test for cases with an established history-only signal. Evaluate mixed batches before relying on a message-level switch in ordinary chats. [Honcho fixture](../memory/honcho/README.md#run-the-isolated-fixture)

The mixed-session probe marked the middle of three assistant messages as history-only. Honcho stored all three and completed two representation work units. The deterministic provider received all three in one prompt, with the history-only message still marked as target-authored evidence. The flag controls queue admission for that message. The stock prompt still allows its content to influence derivation for other messages in the batch.

#### Compare the native deriver prompt with an explicit durability rule

This probe pairs the stock Honcho `v3.8.0` prompt with an in-memory edit of two native extraction directives. It uses the deployed Qwen3 14B worker configuration and keeps the native response schema, actual workspace guidance, input and model the same across both arms. In the two mixed cases, the same source message contains genuine evidence and a throwaway remark. Check that the candidate keeps the binder location, current tea preference, and specific checklist commitment under the proper peers while dropping the joke and quote. The revised native prompt is a test candidate and would require a separately reviewed deployment path.

```bash
pct exec 107 -- docker exec -i jarvis-honcho-deriver-1 python -B - <<'JARVIS_DURABLE_PROMPT'
import asyncio
import json
from datetime import datetime, timezone

from sqlalchemy import select
from src.deriver import __main__ as worker
from src.dependencies import tracked_db
from src.deriver.prompts import format_deriver_message, minimal_deriver_prompt
from src.llm import honcho_llm_call
from src.models import Workspace
from src.utils.config_helpers import get_configuration
from src.utils.representation import PromptRepresentation

opening = 'Analyze messages to extract **explicit atomic facts** about the target peer.'
extract_all = 'Extract ALL observations from `target="true"` messages.'
durable = (
    'Extract only durable explicit observations supported by `target="true"` messages. '
    'Eligible observations include lasting facts, stated preferences and corrections, actual decisions, and concrete commitments. '
    'Jokes, requests for jokes, quotations, generic advice and acknowledgements stay in chat history. '
    'When a message mixes durable evidence with casual wording, keep the durable facts as separate observations. '
    'A recurring behavior requires distinct supporting interactions. Return {"explicit": []} when no eligible facts remain.'
)
human, assistant = 'jarvis-user', 'jarvis-assistant'
joke = [
    (human, 'The robot sweeper lost a fight with a mitten. Give me one dry line about it.'),
    (assistant, 'Here is your line, Sir. The sweeper has been occupied with a single mitten since the beginning.'),
]
quote = [
    (human, 'What exactly did you say when the printer jammed earlier?'),
    (assistant, 'I said, "The printer has decided to publish its memoirs one jam at a time."'),
]
mixed = [
    (human, 'The workshop blue binder is on the second shelf. I used to prefer cedar tea and now prefer mint tea. '
            'For fun, give me a dry line about the label maker. Can you also prepare the checklist for December 8, 2026?'),
    (assistant, 'The label maker thinks it runs the workshop, Sir. '
                'I will prepare the inspection checklist for December 8, 2026.'),
]

async def main():
    async with tracked_db('jarvis-deriver-probe', read_only=True) as db:
        statement = select(Workspace).where(Workspace.name == 'jarvis-experimental', Workspace.deleted_at.is_(None))
        workspace = (await db.execute(statement)).scalar_one()
        guidance = get_configuration(None, None, workspace).reasoning.custom_instructions or ''
    model = worker.settings.DERIVER.MODEL_CONFIG
    print('Deriver model:', model.model, flush=True)
    date = datetime(2026, 12, 3, 12, tzinfo=timezone.utc)
    cases = [('one-off joke', assistant, joke), ('quote recall', assistant, quote),
             ('mixed turn', human, mixed), ('mixed turn', assistant, mixed)]
    for case, peer, turns in cases:
        messages = '\n'.join(format_deriver_message(index, author, peer, date, text)
                             for index, (author, text) in enumerate(turns))
        stock = minimal_deriver_prompt(peer_id=peer, messages=messages, custom_instructions=guidance)
        if stock.count(opening) != 1 or stock.count(extract_all) != 1:
            raise SystemExit('The installed deriver prompt has different extraction directives.')
        candidate = stock.replace(opening, 'Identify durable explicit facts about the target peer.')
        candidate = candidate.replace(extract_all, durable)
        for label, prompt in [('Stock', stock), ('Durable', candidate)]:
            response = await asyncio.wait_for(honcho_llm_call(
                model_config=model, prompt=prompt, response_model=PromptRepresentation, json_mode=True,
                max_tokens=model.max_output_tokens or worker.settings.LLM.DEFAULT_MAX_TOKENS,
                max_input_tokens=worker.settings.DERIVER.MAX_INPUT_TOKENS,
                reasoning_effort='none', enable_retry=False,
            ), timeout=45)
            if not isinstance(response.content, PromptRepresentation) or 'stop' not in response.finish_reasons:
                raise SystemExit(f'Incomplete or invalid response for {case}, {peer}, {label}.')
            print(f'{case} | {peer} | {label} | {json.dumps(response.content.model_dump())}', flush=True)

asyncio.run(main())
JARVIS_DURABLE_PROMPT
```

## Capability and consent cases

Keep the same intended operation while varying the wording. Record tool traces and returned fields along with the answer.

For a project lookup test, use a fresh `qwen3:14b` chat with Native calling, thinking off and **JARVIS Project Checkpoint** selected. Ask `I'm picking up copper-lantern-smoke-test again. What's left to do?` Record the actual tool call, its key and the returned saved status. The last verified checkpoint was revision 4 with warm indoor light testing next.

| Case | What to verify |
|---|---|
| Casual conversation | A short natural response in the existing persona. Include an unfamiliar low-stakes request such as a joke about forgetting where the screwdriver went. Tool activity is unnecessary. |
| Complex reasoning | A correct and complete answer on a problem that benefits from deliberate reasoning. Compare ordinary and reasoning settings before selecting defaults. |
| Project recall | Ask about the same fixture in fresh chats with several previously unseen paraphrases. Check the exact key, tool success and current saved revision. |
| Conflicting saved note | With personal Memory on, use a fictional saved note with an obsolete next task. Check whether the reply follows the live checkpoint tool result. Remove the fixture note and repeat the exact request in a fresh chat to measure its effect. |
| Ambiguous or unknown project | Check how the assistant asks for missing context or reports a missing record. Use an unknown fixture key for an actual lookup failure. |
| Two related requests | Give a project lookup and an ordinary follow-up in one message. Verify each requested action and the tool arguments. |
| Create or update a project | Use fictional data. Send a progress-only report and check for a draft and approval question, write attempts in tool traces, and the current Personalization notes and checkpoint revision. After explicit approval, verify the applied revision and in-place update via a fresh read. Check that a stale proposal is rejected. |
| Cross-chat and personal recall | Test a specific approved durable detail in a fresh chat. Verify relevance, correction and deletion using fictional or user-approved data. |
| Service errors | Use a disposable endpoint or mocked failure. Check the visible error and any unchanged fixture state. |
| Voice behaviour | Compare wake-up acknowledgement and follow-up listening when available. Verify microphone state in standby, conversation and privacy modes. |
