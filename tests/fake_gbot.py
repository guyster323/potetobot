"""Stand-in for a local gbot binary. It never creates a bot."""

import json
import os
import sys
from pathlib import Path


def log_call(args):
    path = os.environ.get("POTETOBOT_GBOT_LOG", "").strip()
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
    if args[:3] == ["bots", "list", "--json"]:
        raw = os.environ.get("POTETOBOT_GBOT_BOTS", "{\"bots\":[]}")
        sys.stdout.write(raw if raw.endswith("\n") else raw + "\n")
        return 0
    if "create" in args:
        return 3
    if args[:1] == ["send"]:
        return 0
    if args[:1] == ["thread"]:
        sys.stdout.write("thread-answer\n")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
