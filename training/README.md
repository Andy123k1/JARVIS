# Review training examples

The local queue stores selected examples for later Qwen training. Each record is pending until the owner approves its exact content. The included starter cases are fictional and cover a new conversational angle, a corrected memory preference, and checkpoint approval.

```bash
python3 -B training/review_examples.py intake training/starter_examples.json
python3 -B training/review_examples.py list
python3 -B training/review_examples.py show EXAMPLE_ID
python3 -B training/review_examples.py approve EXAMPLE_ID
```

The default queue is `~/.local/share/jarvis-training/examples.sqlite3`. Set `--db` before the action to use a private database elsewhere outside the checkout. Keep input files that contain real examples outside the repository. Review and redact the full example, including source references, context, visible messages, chosen reply and optional rejected reply. Exclude secrets, identifiable personal details, internal reasoning and private tool inputs from the review corpus. Use `delete EXAMPLE_ID` to remove an entry. A corrected example has a new ID and goes through review again. Reimporting the same example preserves its existing approval.

The queue is designed for explicit batch review. It has no connection to live Honcho, Open WebUI ratings or model training. Later training uses approved examples grouped by scenario family so related prompts and their alternatives can stay together in the train or evaluation split. [Training strategy](../TRAINING_STRATEGY.md)
