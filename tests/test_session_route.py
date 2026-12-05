"""Session route through a fake orca. This file does not call the real orca send."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tests"))
import mvp_host
import support_fake_orca
from fake_orca import CLOSED, OPEN, OTHER

ROUTE_BUILD = (
    r"cl /nologo /O2 /std:c11 /I firmware\main /I host "
    r"/Fe:host\build\route_main.exe host\route_main.c host\channel.c host\destination.c"
)
TEST_BUILD = (
    r"cl /nologo /O2 /std:c11 /I firmware\main /I host "
    r"/Fe:host\build\test_route.exe host\test_route.c host\channel.c host\destination.c"
)


def fail(message):
    raise SystemExit(message)


def read_log(path):
    rows = []
    file = Path(path)
    if not file.is_file():
        return rows
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def sends(rows):
    return [row for row in rows if "send" in row.get("argv", [])]


def shows(rows):
    return [row for row in rows if "show" in row.get("argv", [])]


def chat_value(row):
    argv = row["argv"]
    if "--chat" not in argv:
        return ""
    return argv[argv.index("--chat") + 1]


def run_route(exe, launcher, log_path, mode, scenario, chat_id=""):
    dest = Path(log_path).with_suffix(".destination.json")
    sender = Path(log_path).with_suffix(".sender.json")
    dest.write_text('{"provider":"orca_bots","botId":"Poteto"}\n', encoding="utf-8")
    sender.write_text('{"handle":"term_route01"}\n', encoding="utf-8")
    if Path(log_path).exists():
        Path(log_path).unlink()
    env = os.environ.copy()
    env["ORCA_CLI_COMMAND"] = str(launcher)
    env["POTETOBOT_FAKE_LOG"] = str(log_path)
    env["POTETOBOT_FAKE_SCENARIO"] = scenario
    env["POTETOBOT_DESTINATION_FILE"] = str(dest)
    env["POTETOBOT_SENDER_FILE"] = str(sender)
    env.pop("POTETOBOT_CHAT_ID", None)
    env.pop("POTETOBOT_PORT", None)
    if chat_id:
        env["POTETOBOT_CHAT_ID"] = chat_id
    proc = subprocess.run(
        [str(exe), mode, "ping"],
        cwd=str(ROOT),
        capture_output=True,
        check=False,
        env=env,
        timeout=30,
    )
    return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace"), read_log(log_path)


def assert_no_send(rows, label):
    if sends(rows):
        fail(f"{label} sent {sends(rows)}")
    for row in rows:
        if "new" in row.get("argv", []):
            fail(f"{label} used chat new {row}")


def main():
    mvp_host.BUILD.mkdir(parents=True, exist_ok=True)
    mvp_host.run_compile(TEST_BUILD)
    mvp_host.run_compile(ROUTE_BUILD)
    exe = mvp_host.BUILD / "test_route.exe"
    route = mvp_host.BUILD / "route_main.exe"
    if not exe.is_file() or not route.is_file():
        fail("route test binaries missing")
    folder = Path(tempfile.mkdtemp(prefix="potetobot-goal31-route-"))
    launcher = support_fake_orca.build_launcher(folder, ROOT / "tests" / "fake_orca.py", "fake_orca.exe")
    log_path = folder / "calls.jsonl"

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "no_open")
    if "channel status no_open_session" not in err:
        fail(f"no_open stderr {err!r} out {out!r}")
    assert_no_send(rows, "no_open")
    if shows(rows):
        fail("no_open called agent show")
    print("no_open_session ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "busy")
    if "channel status busy" not in err or sends(rows):
        fail(f"busy {err!r} {sends(rows)}")
    if not shows(rows):
        fail("busy skipped agent show")
    assert_no_send(rows, "busy")
    print("busy ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "ambiguous")
    if "channel status ambiguous" not in err or "Home" not in err or "Office" not in err:
        fail(f"ambiguous stderr {err!r}")
    assert_no_send(rows, "ambiguous")
    if shows(rows):
        fail("ambiguous called agent show")
    print("ambiguous ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "one")
    sent = sends(rows)
    if code != 0 or len(sent) != 1:
        fail(f"one send count {code} {sent} err {err!r} out {out!r}")
    if chat_value(sent[0]) != OPEN or "new" in sent[0]["argv"]:
        fail(f"one chat arg {sent[0]['argv']}")
    if CLOSED in sent[0]["argv"]:
        fail("one targeted the closed chat")
    if not err.startswith("request ") and "\nrequest " not in "\n" + err:
        if "request msg_route001" not in err:
            fail(f"one missing request line {err!r}")
    if "rc 0" not in out or "route-answer" not in out:
        fail(f"one answer {out!r} {err!r}")
    print("one open chat --chat id ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "pick", OTHER)
    sent = sends(rows)
    if len(sent) != 1 or chat_value(sent[0]) != OTHER or "new" in sent[0]["argv"]:
        fail(f"pick {sent} {err!r} {out!r}")
    if OPEN in sent[0]["argv"]:
        fail("pick used the other open chat")
    print("picked chat ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "once", "refused", OTHER)
    if "channel status refused" not in err:
        fail(f"refused stderr {err!r}")
    assert_no_send(rows, "refused")
    print("refused pick ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "twice", "one")
    sent = sends(rows)
    if len(sent) != 1 or "channel status duplicate" not in err or "rc2 -1" not in out:
        fail(f"duplicate {len(sent)} {err!r} {out!r}")
    if "new" in sent[0]["argv"] or chat_value(sent[0]) != OPEN:
        fail(f"duplicate chat {sent[0]['argv']}")
    print("duplicate ok")

    code, out, err, rows = run_route(exe, launcher, log_path, "late", "one")
    sent = sends(rows)
    if len(sent) != 1 or chat_value(sent[0]) != OPEN or "new" in sent[0]["argv"]:
        fail(f"late sends {sent}")
    if "timeout msg_route001" not in err:
        fail(f"late timeout {err!r} {out!r}")
    if "foreign-answer" in out:
        fail(f"late accepted foreign answer {out!r}")
    if "rc1 -1" not in out or "rc2 -1" not in out or "rc3 0" not in out or "rc4 -1" not in out:
        fail(f"late rc {out!r} {err!r}")
    if out.count("route-answer") != 1:
        fail(f"late read count {out!r}")
    if err.count("channel status duplicate") < 2:
        fail(f"late duplicate count {err!r}")
    print("timeout and late foreign request id ok")

    env = os.environ.copy()
    env["ORCA_CLI_COMMAND"] = str(launcher)
    env["POTETOBOT_FAKE_LOG"] = str(log_path)
    env["POTETOBOT_FAKE_SCENARIO"] = "ambiguous"
    env.pop("POTETOBOT_PORT", None)
    if Path(log_path).exists():
        Path(log_path).unlink()
    proc = subprocess.run(
        [str(route), "--bot", "Poteto"],
        cwd=str(ROOT),
        capture_output=True,
        check=False,
        env=env,
        timeout=20,
    )
    payload = json.loads(proc.stdout.decode("utf-8").strip().splitlines()[-1])
    titles = payload.get("titles") or []
    if payload.get("sendable") is not False or "Home" not in titles or "Office" not in titles:
        fail(f"route json {payload}")
    if sends(read_log(log_path)):
        fail("route_main sent")
    source = (ROOT / "host" / "channel.c").read_text(encoding="utf-8")
    if "--chat new" in source:
        fail("channel.c still contains --chat new")
    print("route_main ambiguous titles ok")
    print("session route ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
