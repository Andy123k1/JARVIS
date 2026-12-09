"""Review explicitly selected examples in a private local SQLite queue."""

import argparse
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from stat import S_IMODE


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path.home() / ".local/share/jarvis-training/examples.sqlite3"
FIELDS = {"family", "source", "context", "messages", "chosen", "rejected"}


def open_queue(path):
    path = path.expanduser().resolve()
    if path.is_relative_to(PROJECT):
        raise ValueError("Place the training queue outside the JARVIS checkout.")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_RDWR | os.O_CREAT, 0o600), "rb") as file:
        if S_IMODE(os.fstat(file.fileno()).st_mode) & 0o077:
            raise ValueError("The local training queue must be private to its owner.")
    db = sqlite3.connect(path)
    db.execute("PRAGMA secure_delete = ON")
    db.execute("""CREATE TABLE IF NOT EXISTS examples (
        id TEXT PRIMARY KEY,
        payload TEXT NOT NULL,
        approved_at TEXT
    )""")
    return db


def required_text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be nonempty text.")
    return value.strip()


def review_record(record):
    if not isinstance(record, dict) or record.keys() - FIELDS:
        raise ValueError("Use the review example fields from training/starter_examples.json.")
    source = record.get("source")
    if not isinstance(source, dict) or source.get("kind") not in ("synthetic", "redacted", "rating"):
        raise ValueError("Use a synthetic, manually redacted or owner-rated source.")
    if source.get("kind") == "rating" and not (isinstance(record.get("chosen"), str) and record["chosen"].strip()):
        raise ValueError(f"Write the reply you wanted as 'chosen' for {source.get('reference')}, or remove that draft."
                         " No changes applied.")
    result = {key: required_text(record.get(key), key) for key in ("family", "chosen")}
    result["source"] = {"kind": source["kind"], "reference": required_text(source.get("reference"), "source.reference")}
    context = record.get("context", {})
    if not isinstance(context, dict):
        raise ValueError("Context must be an object.")
    result["context"] = context
    messages = record.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("Supply the reviewed visible messages for the example.")
    turns = []
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant", "tool"):
            raise ValueError("Each message needs a user, assistant or tool role.")
        turns.append({"role": message["role"], "content": required_text(message.get("content"), "message.content")})
    if turns[-1]["role"] not in ("user", "tool"):
        raise ValueError("End the example history at the user message or verified tool result being answered.")
    result["messages"] = turns
    if "rejected" in record:
        rejected = required_text(record["rejected"], "rejected")
        if rejected == result["chosen"]:
            raise ValueError("A preference pair needs two distinct replies.")
        result["rejected"] = rejected
    return json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False)


def ingest(db, path):
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("The input must be a JSON list of review examples.")
    payloads = [review_record(record) for record in records]
    for payload in payloads:
        identity = sha256(payload.encode()).hexdigest()[:24]
        cursor = db.execute("INSERT OR IGNORE INTO examples (id, payload) VALUES (?, ?)", (identity, payload))
        print(identity, "queued for review" if cursor.rowcount else "already queued")


def change_review(db, action, identities):
    for identity in dict.fromkeys(identities):
        if action == "approve":
            cursor = db.execute("""UPDATE examples SET approved_at = COALESCE(approved_at, CURRENT_TIMESTAMP)
                                  WHERE id = ?""", (identity,))
        else:
            cursor = db.execute("DELETE FROM examples WHERE id = ?", (identity,))
        if cursor.rowcount != 1:
            raise ValueError(f"Example {identity} was not found. No changes applied.")
    print(f"{len(set(identities))} examples {action}d.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("intake", help="Queue manually selected, redacted examples").add_argument("file", type=Path)
    actions.add_parser("list", help="List IDs, families and approval status")
    actions.add_parser("show", help="Display a reviewed example locally").add_argument("id")
    actions.add_parser("approve", help="Approve exact examples after review").add_argument("ids", nargs="+")
    actions.add_parser("delete", help="Remove examples from the local queue").add_argument("ids", nargs="+")
    args = parser.parse_args()
    try:
        with closing(open_queue(args.db)) as db, db:
            if args.action == "intake":
                ingest(db, args.file)
            elif args.action == "list":
                for identity, payload, approved_at in db.execute("SELECT id, payload, approved_at FROM examples ORDER BY id"):
                    print(identity, "approved" if approved_at else "pending", json.loads(payload)["family"])
            elif args.action == "show":
                row = db.execute("SELECT payload FROM examples WHERE id = ?", (args.id,)).fetchone()
                if row is None:
                    raise ValueError("Example was not found.")
                print(json.dumps(json.loads(row[0]), indent=2, ensure_ascii=False))
            else:
                change_review(db, args.action, args.ids)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
