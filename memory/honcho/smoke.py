"""Verify the disposable Honcho stack over its authenticated REST API."""

import json
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from src.security import JWTParams, create_jwt


def request(path, *, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(f"http://127.0.0.1:8000{path}", payload, headers), timeout=10) as response:
        return json.load(response)


def require_rejection(path, *, token=None):
    try:
        request(path, token=token, body={})
    except HTTPError as error:
        if error.code in (401, 403):
            return
        raise
    raise AssertionError(f"Unexpected access to {path}")


def drain_queue(workspace_path, token):
    deadline = time.monotonic() + 45
    while time.monotonic() < deadline:
        queue = request(f"{workspace_path}/queue/status", token=token)
        if queue["completed_work_units"] and not (queue["pending_work_units"] or queue["in_progress_work_units"]):
            return queue["completed_work_units"]
        time.sleep(0.5)
    raise TimeoutError("Honcho did not finish deriving the fixture representations")


def main():
    assert request("/health")["status"] == "ok"
    workspace = f"jarvis-fixture-{uuid4().hex[:12]}"
    workspace_path = f"/v3/workspaces/{workspace}"
    admin = create_jwt(JWTParams(ad=True))
    request("/v3/workspaces", token=admin, body={"id": workspace})
    token = request(f"/v3/keys?workspace_id={workspace}", token=admin, body={})["key"]
    require_rejection(f"{workspace_path}/peers/list")
    require_rejection("/v3/workspaces/outside-fixture/peers/list", token=token)

    user = "fixture-user"
    assistant = "jarvis-assistant"
    for peer in (user, assistant):
        request(f"{workspace_path}/peers", token=token, body={"id": peer, "configuration": {"observe_me": True}})

    memberships = {peer: {"observe_me": True, "observe_others": True} for peer in (user, assistant)}
    request(f"{workspace_path}/sessions", token=token, body={"id": "source-chat", "peers": memberships})
    messages = [
        {"peer_id": user, "content": "For our fictional bench project I prefer keeping test notes in a paper log."},
        {"peer_id": assistant, "content": "I'll keep failed trials in the log too, so we can spot a pattern, Sir."},
    ]
    message_path = f"{workspace_path}/sessions/source-chat/messages"
    created = request(message_path, token=token, body={"messages": messages})
    assert [item["peer_id"] for item in created] == [user, assistant]
    work_units = drain_queue(workspace_path, token)

    request(f"{workspace_path}/sessions", token=token, body={"id": "fresh-chat", "peers": memberships})
    fresh = request(f"{workspace_path}/sessions/fresh-chat/messages/list", token=token, body={})
    assert fresh["items"] == []
    history = request(f"{message_path}/list", token=token, body={})["items"]
    assert {(item["peer_id"], item["content"]) for item in history} == {
        (item["peer_id"], item["content"]) for item in messages
    }

    for observer, other in ((user, assistant), (assistant, user)):
        for target in (None, other):
            body = {"max_conclusions": 8}
            if target is not None:
                body["target"] = target
            result = request(f"{workspace_path}/peers/{observer}/representation", token=token, body=body)
            if "[mock]" not in result["representation"]:
                raise AssertionError(f"No synthetic representation at peer {observer}, target {target}")

    print(f"Honcho fixture passed: scoped authentication, two authored messages, {work_units} work units, and both peers' own and directional representations from a fresh session.")


if __name__ == "__main__":
    main()
