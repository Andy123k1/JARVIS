# Review training examples

The local queue stores selected examples for later Qwen training. Each record is pending until the owner approves its exact content. The included starter cases are fictional and cover a new conversational angle, a corrected memory preference, and checkpoint approval.

```bash
python3 -B training/review_examples.py intake training/starter_examples.json
python3 -B training/review_examples.py list
python3 -B training/review_examples.py show EXAMPLE_ID
python3 -B training/review_examples.py approve EXAMPLE_ID
```

The default queue is `~/.local/share/jarvis-training/examples.sqlite3`. Set `--db` before the action to use a private database elsewhere outside the checkout. Keep input files that contain real examples outside the repository. Review and redact the full example, including source references, context, visible messages, chosen reply and optional rejected reply. Exclude secrets, identifiable personal details, internal reasoning and private tool inputs from the review corpus. Use `delete EXAMPLE_ID` to remove an entry. A corrected example has a new ID and goes through review again. Reimporting the same example preserves its existing approval.

## Drafts from Open WebUI ratings

`collect_ratings.py` reads Open WebUI's database read-only, inside the container, and drafts candidates from the owner's thumbs-up and thumbs-down ratings of the Pilot. `JARVIS_MODE=inspect` (the default) prints only counts and field names. `JARVIS_MODE=export` prints drafts: a thumbs-down reply with a thumbs-up alternative for the same message becomes a preferred/rejected pair, a thumbs-up reply becomes a chosen example, and a thumbs-down reply without an alternative needs the owner to write the reply they wanted as `chosen` (intake refuses the file until every such draft is filled in or removed). Drafts carry the visible user and assistant turns of the rated branch, at most 12 before the reply, and the rating, reason, comment and tags. Their source kind is `rating`; review each with `show` and redact anything that should not be trained on before approving.

```bash
(umask 077; curl -s RAW_URL/training/collect_ratings.py | pct exec 107 -- docker exec -i -e JARVIS_MODE=export open-webui python3 -B - > ~/jarvis-rating-drafts.json)
python3 -B training/review_examples.py intake ~/jarvis-rating-drafts.json
```

The queue itself has no live connection to Honcho, Open WebUI or model training; ratings arrive only when the owner exports and intakes them. Later training uses approved examples grouped by scenario family so related prompts and their alternatives can stay together in the train or evaluation split. [Training strategy](../TRAINING_STRATEGY.md)
