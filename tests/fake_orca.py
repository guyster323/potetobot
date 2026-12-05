"""Stand-in for the orca binary. Reads POTETOBOT_FAKE_* and does not call orca."""

import json
import os
import sys
from pathlib import Path

OPEN = "11111111-2222-3333-4444-555555555555"
OTHER = "22222222-3333-4444-5555-666666666666"
CLOSED = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def scenario_name():
    path = os.environ.get("POTETOBOT_FAKE_SCENARIO_FILE", "").strip()
    if path:
        file = Path(path)
        if file.is_file():
            text = file.read_text(encoding="utf-8").strip()
            if text:
                return text
    return os.environ.get("POTETOBOT_FAKE_SCENARIO", "one").strip() or "one"


def chats_for(name):
    closed = {"id": CLOSED, "title": "Closed", "closed": True}
    home = {"id": OPEN, "title": "Home", "closed": False}
    office = {"id": OTHER, "title": "Office", "closed": False}
    if name == "no_open":
        return [closed]
    if name in ("ambiguous", "pick", "two-busy"):
        return [home, office]
    return [home, closed]


def open_chat_id(name):
    rows = [row for row in chats_for(name) if not row.get("closed")]
    if not rows:
        return OPEN
    return rows[0]["id"]


def log_call(args):
    path = os.environ.get("POTETOBOT_FAKE_LOG", "").strip()
    if not path:
        return
    file = Path(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"argv": args}, ensure_ascii=True) + "\n")
        handle.flush()


def main():
    args = sys.argv[1:]
    log_call(args)
    name = scenario_name()
    if "send" in args:
        sys.stdout.write(json.dumps({"messageId": "msg_route001"}) + "\n")
        return 0
    if "inbox" in args:
        phase = os.environ.get("POTETOBOT_FAKE_PHASE", "same").strip() or "same"
        if phase in ("timeout", "foreign"):
            ident = "msg_foreign01"
            body = "foreign-answer"
        else:
            ident = "msg_route001"
            body = "route-answer"
        message = {
            "thread_id": ident,
            "body": body,
            "from_handle": "orca_session_id:" + open_chat_id(name),
            "payload": {"requestId": ident},
        }
        sys.stdout.write(json.dumps({"ok": True, "messages": [message]}) + "\n")
        return 0
    if "chats" in args:
        sys.stdout.write(json.dumps({"result": {"chats": chats_for(name)}}) + "\n")
        return 0
    if "show" in args:
        if name in ("busy", "two-busy"):
            sys.stdout.write(json.dumps({"state": "working"}) + "\n")
        else:
            sys.stdout.write("{}\n")
        return 0
    if "list" in args and "bot" in args:
        payload = {
            "result": {
                "bots": [
                    {
                        "id": "poteto-bot",
                        "name": "Poteto",
                        "agent": "claude",
                        "specialty": "board",
                        "paused": False,
                    },
                    {
                        "id": "sunny-bot",
                        "name": "Sunny",
                        "agent": "claude",
                        "specialty": "face",
                        "paused": False,
                    },
                ],
                "unreachable": [],
            }
        }
        sys.stdout.write(json.dumps(payload) + "\n")
        return 0
    if "terminal" in args and "list" in args:
        payload = {
            "ok": True,
            "result": {
                "terminals": [
                    {
                        "handle": "term_fixture-live",
                        "title": "potetobot-host",
                        "connected": True,
                        "orphaned": False,
                        "writable": True,
                    }
                ]
            },
        }
        sys.stdout.write(json.dumps(payload) + "\n")
        return 0
    if "create" in args:
        sys.stdout.write(json.dumps({"handle": "term_goal31ui"}) + "\n")
        return 0
    sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
