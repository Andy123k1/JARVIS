# JARVIS evaluation

## Direct Ollama baseline

Run on CachyOS against the Ollama address configured in Open WebUI. The address below was used in the previous session.

```bash
python3 benchmarks/ollama_latency.py http://192.168.68.84:11434
```

The script uses `qwen3:14b` by default. It reports the installed Ollama version, model quantization, allocated context, model residency and available NVIDIA readings. It records one initial request and three matched pairs of short prompts. The paired requests use the same context and sampling settings, with thinking varied per request. If the model is already resident, the script uses its reported context. If it is unloaded, the first request uses Ollama's configured context and the comparison uses the context Ollama actually allocates.

`first_token_s` measures time to the first streamed thinking or answer chunk. `first_answer_s` measures time to the first visible answer text. `wall_s` is request time through the final event. `load_ms`, `prefill_ms`, token counts and generation rate come from Ollama. Use the initial load time and the before/after residency reports to distinguish model loading from warm replies. GPU readings cover the complete run and can include other desktop workloads.

Record raw timings, answer quality and the active model settings before each experiment. Compare one change at a time. Use `--context 12288` for a separate matched test if the live WebUI setting is confirmed at that value. Preserve the known working context for longer conversations until the truncation case passes. Ollama publishes the request and timing fields in its API source. [Ollama API types](https://github.com/ollama/ollama/blob/main/api/types.go)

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
