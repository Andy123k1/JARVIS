"""Owner-operated Honcho inspection, correction and deletion from the local shell."""

import argparse
import fcntl
import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID


WORKSPACE = "/v3/workspaces/jarvis-experimental"
PEERS = ("jarvis-user", "jarvis-assistant")
DATA = Path(os.environ.get("JARVIS_HONCHO_DATA", "/app/backend/data"))
CLIENT = build_opener(ProxyHandler({}))


CONFIRMED_PREFIX = re.compile(r"^\[owner-confirmed:[0-9a-f]{64}\] ")


def local_config():
    return json.loads((DATA / ".jarvis-honcho.json").read_text())


def request(method, path, payload=None, *, missing=False):
    token = local_config()["token"]
    host = os.environ.get("JARVIS_HONCHO_API", "http://jarvis-honcho-api:8000")
    wanted = Request(f"{host}{WORKSPACE}{path}",
                     json.dumps(payload).encode() if payload is not None else None,
                     {"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                     method=method)
    try:
        with CLIENT.open(wanted, timeout=15) as response:
            body = response.read()
            return json.loads(body) if body else None
    except HTTPError as error:
        if missing and error.code == 404:
            return None
        raise SystemExit(f"Honcho returned HTTP {error.code} for {method} {path}.") from None


def conclusions(filters):
    page = 1
    while page is not None:
        result = request("POST", f"/conclusions/list?size=100&page={page}", {"filters": filters})
        yield from result["items"]
        page = page + 1 if page < (result["pages"] or 0) else None


def print_json(value):
    print(json.dumps(value, indent=2, ensure_ascii=True))


def selected_conclusion(identifier):
    if not re.fullmatch(r"[A-Za-z0-9_-]{6,80}", identifier):
        raise SystemExit("Use an exact Honcho conclusion ID.")
    original = request("GET", f"/conclusions/{identifier}", missing=True)
    if original is None:
        raise SystemExit("The selected conclusion is no longer active.")
    return original


def descendants(initial):
    items = {item["id"]: item for item in initial}
    pending = list(items)
    removal_order = []
    while pending:
        identifier = pending.pop()
        removal_order.append(identifier)
        for child in conclusions({"source_ids": {"contains": identifier}}):
            if child["id"] not in items:
                items[child["id"]] = child
                pending.append(child["id"])
    return items, removal_order[::-1]


def confirm(args, subject, items, replacement=None):
    plan = {
        "operation": args.operation, "subject": subject, "replacement": replacement,
        "conclusions": [[item["id"], item["content"]] for item in sorted(items, key=lambda item: item["id"])],
    }
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()[:20]
    if args.confirm == digest:
        return True
    print_json(plan)
    print(f"To apply this exact plan, rerun the same command with --confirm {digest}")
    return False


def save_replacement(peer, text):
    config = local_config()
    key = config.get("review_key") or config["token"]
    signature = hmac.digest(key.encode(), f"{peer}\n{text}".encode(), "sha256").hex()
    text = f"[owner-confirmed:{signature}] {text}"
    existing = conclusions({"observer_id": peer, "observed_id": peer})
    if any(item["content"] == text and not item.get("source_message_ids") for item in existing):
        return
    created = request("POST", "/conclusions", {"conclusions": [{
        "observer_id": peer, "observed_id": peer, "content": text,
    }]})
    if len(created) != 1 or created[0]["content"] != text:
        raise SystemExit("Honcho did not confirm the replacement. The original conclusion is still active.")


def refresh_cards(items):
    pairs = {
        (item.get("observer_id"), item.get("observed_id")) for item in items
        if item.get("observer_id") in PEERS and item.get("observed_id") in PEERS
    }
    for observer, observed in sorted(pairs):
        try:
            request("POST", "/schedule_dream", {
                "observer": observer, "observed": observed, "dream_type": "card_refresh", "rebuild": True,
            })
        except (SystemExit, OSError):
            print(f"Card refresh for {observer}/{observed} needs a separate retry.")
        else:
            print(f"Queued card refresh for {observer}/{observed}.")


def remove_conclusions(order):
    for identifier in order:
        request("DELETE", f"/conclusions/{identifier}", missing=True)


def session_id(value):
    try:
        if value.startswith("chat-") and str(UUID(value[5:])) == value[5:]:
            return value
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use an exact Honcho chat-UUID session ID.")


def delete_session(session):
    try:
        request("DELETE", f"/sessions/{session}")
    except SystemExit as error:
        if "HTTP 404" in str(error):
            return False
        raise
    return True


def forget_session(args):
    # The Pilot's memory gate keeps history-only turns in a companion chat-UUID-history session.
    sessions = [args.id, f"{args.id}-history"]
    active = [session for session in sessions
              if request("GET", f"/sessions/{session}/context?tokens=250", missing=True) is not None]
    if not active:
        raise SystemExit("The selected Honcho session is no longer active.")
    found = [item for session in active for item in conclusions({"session_id": session})]
    affected, order = descendants(found)
    if not confirm(args, args.id, affected.values()):
        return
    # Keep Open WebUI from re-ingesting these sessions if the original chat is opened again.
    with os.fdopen(os.open(DATA / ".jarvis-honcho-forgotten", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as blocked:
        blocked.write("".join(f"{session}\n" for session in sessions))
        blocked.flush()
        os.fsync(blocked.fileno())
    remove_conclusions(order)
    # The context probe also answers for a session that was never created, so a 404 here
    # only means there was nothing to delete (usually the -history companion).
    deleted = [session for session in active if delete_session(session)]
    print(f"Removed {len(order)} conclusion(s). Honcho accepted the deletion of "
          f"{len(deleted)} session(s) and queued their message cleanup.")
    refresh_cards(affected.values())

def forget_observed(args):
    """Remove conclusions about one peer that the owner never confirmed; optionally only the listed IDs."""
    wanted = {item for item in (args.ids or "").split(",") if item}
    if any(not re.fullmatch(r"[A-Za-z0-9_-]{6,80}", item) for item in wanted):
        raise SystemExit("Use exact Honcho conclusion IDs, separated by commas.")
    found = [item for item in conclusions({"observed_id": args.peer})
             if not CONFIRMED_PREFIX.match(item.get("content") or "")
             and (not wanted or item["id"] in wanted)]
    missing = wanted - {item["id"] for item in found}
    if missing:
        raise SystemExit(f"Not found, already removed or owner-confirmed: {', '.join(sorted(missing))}")
    if not found:
        raise SystemExit("No unconfirmed conclusions about this peer remain.")
    affected, order = descendants(found)
    if not confirm(args, args.peer, affected.values()):
        return
    remove_conclusions(order)
    print(f"Removed {len(order)} conclusion(s) about {args.peer}.")
    refresh_cards(affected.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    listing = commands.add_parser("list")
    listing.add_argument("--peer", choices=PEERS)
    listing.add_argument("--limit", type=int, default=20, choices=range(1, 101), metavar="1-100")
    commands.add_parser("sessions")
    commands.add_parser("cards")
    commands.add_parser("status")
    show = commands.add_parser("show")
    show.add_argument("id")
    for operation in ("delete", "correct", "forget-session"):
        edit = commands.add_parser(operation)
        edit.add_argument("id", type=session_id if operation == "forget-session" else str)
        edit.add_argument("--confirm")
        if operation == "correct":
            edit.add_argument("text")
    added = commands.add_parser("add")
    added.add_argument("peer", choices=PEERS)
    added.add_argument("text", nargs="+", help="One or more statements, each in its own quotes")
    added.add_argument("--confirm")
    observed = commands.add_parser("forget-observed")
    observed.add_argument("peer", choices=PEERS)
    observed.add_argument("--ids", help="Comma-separated conclusion IDs; omit to select all unconfirmed ones")
    observed.add_argument("--confirm")
    dream = commands.add_parser("consolidate")
    dream.add_argument("peer", choices=PEERS)
    args = parser.parse_args()
    with os.fdopen(os.open(DATA / ".jarvis-honcho-manage.lock", os.O_WRONLY | os.O_CREAT, 0o600), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run(args)


def run(args):
    if args.operation == "list":
        filters = {"observed_id": args.peer} if args.peer else {}
        result = request("POST", f"/conclusions/list?size={args.limit}", {"filters": filters})
        print_json(result["items"])
    elif args.operation == "sessions":
        rows, page = [], 1
        while page is not None:
            result = request("POST", f"/sessions/list?size=100&page={page}", {})
            rows.extend(result["items"])
            page = page + 1 if page < (result["pages"] or 0) else None
        rows.sort(key=lambda row: row["created_at"], reverse=True)  # Newest first.
        print_json([{"id": row["id"], "created_at": row["created_at"]} for row in rows[:25]])
    elif args.operation == "cards":
        print_json({peer: request("GET", f"/peers/{peer}/card")["peer_card"] for peer in PEERS})
    elif args.operation == "status":
        dreams = request("POST", "/dreams/list?size=5", {})["items"]
        print_json({"queue": request("GET", "/queue/status"), "recent_consolidation": [
            {key: row.get(key) for key in ("dream_type", "observer_id", "observed_id", "status", "finished_at")}
            for row in dreams
        ]})
    elif args.operation == "show":
        print_json(selected_conclusion(args.id))
    elif args.operation == "consolidate":
        request("POST", "/schedule_dream", {"observer": args.peer, "observed": args.peer, "dream_type": "omni"})
        print("Honcho accepted the consolidation request. Processing runs in the background.")
    elif args.operation == "forget-session":
        forget_session(args)
    elif args.operation == "forget-observed":
        forget_observed(args)
    elif args.operation == "add":
        texts = [text.strip() for text in args.text]
        if any(not text or len(text) > 500 or any(ord(character) < 32 for character in text) for text in texts):
            raise SystemExit("Provide confirmed sentences of 1–500 characters each.")
        if not confirm(args, args.peer, [], texts):
            return
        for text in texts:
            save_replacement(args.peer, text)
        print(f"Saved {len(texts)} owner-confirmed statement(s) about {args.peer}.")
        refresh_cards([{"observer_id": args.peer, "observed_id": args.peer}])
    else:
        original = selected_conclusion(args.id)
        affected, order = descendants([original])
        replacement = None
        if args.operation == "correct":
            text = args.text.strip()
            if not text or len(text) > 500 or any(ord(character) < 32 for character in text):
                raise SystemExit("Provide one confirmed sentence of 1–500 characters.")
            if original.get("observed_id") not in PEERS:
                raise SystemExit("The conclusion must belong to one of the two JARVIS peers.")
            replacement = text
        if not confirm(args, args.id, affected.values(), replacement):
            return
        if replacement:
            save_replacement(original["observed_id"], replacement)
        remove_conclusions(order)
        print(f"Removed {len(order)} active conclusion records from Honcho.")
        refresh_cards(affected.values())


if __name__ == "__main__":
    main()
