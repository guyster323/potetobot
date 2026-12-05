"""Host defects: cp949 must not kill a transcript child, and a chosen Orca pair must stick.

The cp949 case is not judged by the child exit code. The process has to stay
alive, the cause log has to remain, and prepare has to run.
English empty transcripts and misrecognition are not covered here.
"""

import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tests"))

import gui_server
import gui_session
import mvp_host
import support_fake_orca
from fake_orca import OPEN, OTHER

JA = "知覚の覺"
KO = "오늘 날씨"
ZH = "你好"
EN = "hello"


def fail(message):
    raise SystemExit(message)


def orca_sends(path):
    sends = []
    file = Path(path)
    if not file.is_file():
        return sends
    for line in file.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        argv = json.loads(line).get("argv") or []
        if "send" in argv:
            sends.append(argv)
    return sends


def write_stub(path):
    path.write_text(
        "import os, sys\n"
        "from pathlib import Path\n"
        "args = sys.argv[1:]\n"
        "body = Path(args[args.index('--body-file') + 1]).read_bytes()\n"
        "answer = args[args.index('--answer-file') + 1]\n"
        "log = Path(os.environ['POTETOBOT_BODY_LOG'])\n"
        "with log.open('ab') as handle:\n"
        "    handle.write(body + b'\\n')\n"
        "sys.stderr.buffer.write(body + b'\\n')\n"
        "sys.stderr.buffer.write(b'request msg_cp949\\n')\n"
        "sys.stderr.buffer.flush()\n"
        "Path(answer).write_bytes(b'ack')\n",
        encoding="utf-8",
    )


def prepares(status):
    return [line for line in (status.get("cues") or []) if line.endswith(" prepare") or line.endswith("prepare")]


def wait_prepares(supervisor, count, timeout):
    deadline = time.monotonic() + timeout
    last = supervisor.status()
    while time.monotonic() < deadline:
        last = supervisor.status()
        if len(prepares(last)) >= count:
            return last
        proc = supervisor.proc
        if proc is not None and proc.poll() is not None:
            return last
        time.sleep(0.05)
    return last


def child_alive(supervisor):
    proc = supervisor.proc
    return proc is not None and proc.poll() is None


def run_turn(supervisor, texts, language, body_log, stub):
    if body_log.exists():
        body_log.unlink()
    supervisor.use_virtual = True
    supervisor.probe = True
    supervisor.transcripts = list(texts)
    supervisor.ask_cmd = [sys.executable, str(stub)]
    supervisor.ask_timeout = 8
    supervisor.ask_env = {"POTETOBOT_BODY_LOG": str(body_log)}
    started = supervisor.start(
        {
            "port": "VIRTUAL2",
            "provider": "orca_bots",
            "botId": "Poteto",
            "chatId": "",
            "grokBotId": "",
            "sttLanguage": language,
            "autoSend": True,
        }
    )
    if started.get("state") != "connected" or started.get("autoSend") is not True:
        tail = ""
        log = getattr(supervisor, "child_log", None)
        if log and Path(log).is_file():
            tail = Path(log).read_text(encoding="utf-8", errors="replace")[-1500:]
        fail(f"{language} start {started} {tail}")
    audio = mvp_host.aud_stream(bytes([1, 2, 3, 4]))
    prefix = b""
    for index, _text in enumerate(texts, start=1):
        supervisor.offer(audio)
        status = wait_prepares(supervisor, index, 12)
        if not child_alive(supervisor):
            proc = supervisor.proc
            code = None if proc is None else proc.returncode
            fail(f"{language} child died on {texts[index - 1]!r} exit={code} status={status}")
        if len(prepares(status)) < index:
            log = Path(supervisor.child_log).read_text(encoding="utf-8", errors="replace")[-1500:]
            fail(f"{language} prepare missing for {texts[index - 1]!r} cues={status.get('cues')} log={log}")
        if index == 1:
            prefix = Path(supervisor.child_log).read_bytes()
    return prefix


def whisper_rows(supervisor):
    path = Path(supervisor.folder) / "whisper.jsonl"
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def check_cp949(folder):
    previous_io = os.environ.get("PYTHONIOENCODING")
    previous_utf8 = os.environ.get("PYTHONUTF8")
    os.environ["PYTHONIOENCODING"] = "cp949"
    os.environ.pop("PYTHONUTF8", None)
    stub = folder / "ask_stub.py"
    body_log = folder / "bodies.bin"
    write_stub(stub)
    supervisor = gui_session.Supervisor()
    try:
        run_turn(supervisor, [KO], "ko", body_log, stub)
        if not child_alive(supervisor):
            fail("korean child was judged by exit instead of staying alive")
        bodies = body_log.read_bytes().splitlines()
        if bodies != [KO.encode("utf-8")]:
            fail(f"korean body changed {bodies!r}")
        rows = whisper_rows(supervisor)
        if len(rows) != 1 or rows[0].get("language") != "ko" or rows[0].get("fp16") is not False or rows[0].get("temperature") != 0:
            fail(f"korean whisper path changed {rows}")
        if "text" in rows[0] or supervisor.status().get("heard") != KO:
            fail("Korean transcript was missing from live status or persisted in Whisper metrics")
        ko_log = Path(supervisor.child_log).read_bytes()
        if b"pcm_bytes" not in ko_log or b"transcript" not in ko_log:
            fail(f"korean cause log dropped {ko_log[-500:]!r}")
        print("korean transcript still prepares and asks")
        supervisor.stop()

        prefix = run_turn(supervisor, [EN, ZH, JA], "ja", body_log, stub)
        if not child_alive(supervisor):
            proc = supervisor.proc
            code = None if proc is None else proc.returncode
            fail(f"cp949 child exit {code} was treated as success")
        log = Path(supervisor.child_log).read_bytes()
        if not log.startswith(prefix):
            fail("cause log was discarded after the first cp949 line")
        if b"child-io cp949" not in log:
            fail(f"child was not the cp949 process {log[:200]!r}")
        if b"pcm_bytes" not in log or b"transcript" not in log:
            fail(f"cause log missing {log[-500:]!r}")
        if JA.encode("utf-8") not in log and b"\\u899a" not in log:
            fail("U+899A cause text was dropped from the log")
        bodies = [line.decode("utf-8") for line in body_log.read_bytes().splitlines()]
        if bodies != [EN, ZH, JA]:
            fail(f"bodies {bodies!r}")
        rows = whisper_rows(supervisor)
        if len(rows) != 3 or any(row.get("language") != "ja" or row.get("fp16") is not False or row.get("temperature") != 0 for row in rows):
            fail(f"ja whisper path changed {rows}")
        if any("text" in row for row in rows) or supervisor.status().get("heard") != JA:
            fail("Japanese transcript was missing from live status or persisted in Whisper metrics")
        cues = supervisor.status().get("cues") or []
        if sum(line.endswith("prepare") for line in cues) < 3:
            fail(f"prepare skipped {cues}")
        print("cp949 child stayed alive for en, zh, and ja U+899A")
        print("prepare ran and the cause log remained")
    finally:
        try:
            supervisor.stop()
        except Exception:
            pass
        if previous_io is None:
            os.environ.pop("PYTHONIOENCODING", None)
        else:
            os.environ["PYTHONIOENCODING"] = previous_io
        if previous_utf8 is None:
            os.environ.pop("PYTHONUTF8", None)
        else:
            os.environ["PYTHONUTF8"] = previous_utf8


def request(base, token, method, path, payload=None):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
        req.add_header("Origin", base)
        req.add_header("X-Potetobot-Token", token)
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def settings_body(ui, stt, bot):
    return {
        "uiLanguage": ui,
        "sttLanguage": stt,
        "provider": "orca_bots",
        "botId": bot,
        "grokBotId": "",
        "characterId": "poteto",
    }


def check_pair(folder, gui_file):
    scenario = folder / "scenario.txt"
    scenario.write_text("pick\n", encoding="utf-8")
    log_path = folder / "orca.jsonl"
    launcher = support_fake_orca.build_launcher(folder, ROOT / "tests" / "fake_orca.py", "fake_orca.exe")
    os.environ["ORCA_CLI_COMMAND"] = str(launcher)
    os.environ["POTETOBOT_FAKE_LOG"] = str(log_path)
    os.environ["POTETOBOT_FAKE_SCENARIO_FILE"] = str(scenario)
    os.environ["POTETOBOT_GROK_LIVE"] = "0"
    os.environ.pop("POTETOBOT_PORT", None)
    server = gui_server.make_server(0)
    bound = server.server_address
    if bound[0] != "127.0.0.1" or bound[1] in (0, 8765, 18765):
        fail(f"bad bind {bound}")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://{bound[0]}:{bound[1]}"
    token = server.token
    server.supervisor.use_virtual = True

    def call(method, path, payload=None):
        status, raw = request(base, token, method, path, payload)
        data = json.loads(raw.decode("utf-8")) if raw else {}
        return status, data

    def expect_pair(bot, chat, label):
        status, onboard = call("GET", "/api/onboard")
        if status != 200 or onboard.get("botId") != bot or onboard.get("chatId") != chat:
            fail(f"{label} pair {status} {onboard}")
        status, route = call("GET", f"/api/route?provider=orca_bots&botId={bot}")
        if status != 200 or route.get("sendable") is not True or route.get("chatId") != chat:
            fail(f"{label} route {status} {route}")
        stored = json.loads(gui_file.read_text(encoding="utf-8"))
        if "chatId" in stored or OPEN in json.dumps(stored) or "Home" in json.dumps(stored):
            fail(f"{label} wrote the chat into settings {stored}")

    try:
        page = (ROOT / "host" / "gui_page.html").read_text(encoding="utf-8")
        if 'fetch("/api/onboard")' not in page or "sessionChoice.chatId = choice.chatId" not in page:
            fail("refresh does not restore the pair")
        if "settings.chatId" in page:
            fail("page stores the chat in settings")
        if "고른 대화가 없거나 유효하지 않다" not in page:
            fail("page does not ask for another pick")

        status, choice = call(
            "POST",
            "/api/session-choice",
            {"provider": "orca_bots", "botId": "poteto-bot", "chatId": OTHER, "grokBotId": ""},
        )
        if status != 200 or choice.get("chatId") != OTHER or choice.get("botId") != "poteto-bot":
            fail(f"select {status} {choice}")
        status, saved = call("POST", "/api/settings", settings_body("en", "ja", "poteto-bot"))
        if status != 200 or saved.get("uiLanguage") != "en" or saved.get("sttLanguage") != "ja":
            fail(f"language {status} {saved}")
        expect_pair("poteto-bot", OTHER, "language")
        status, started = call(
            "POST",
            "/api/session/start",
            {
                "port": "VIRTUAL",
                "provider": "orca_bots",
                "botId": "poteto-bot",
                "chatId": OTHER,
                "grokBotId": "",
                "sttLanguage": "ja",
            },
        )
        if status != 200 or started.get("state") != "connected":
            fail(f"start {status} {started}")
        status, stopped = call("POST", "/api/session/stop", {})
        if status != 200 or stopped.get("state") != "stopped":
            fail(f"stop {status} {stopped}")
        expect_pair("poteto-bot", OTHER, "session")
        expect_pair("poteto-bot", OTHER, "refresh")

        status, choice = call(
            "POST",
            "/api/session-choice",
            {"provider": "orca_bots", "botId": "sunny-bot", "chatId": OTHER, "grokBotId": ""},
        )
        if status != 200 or choice.get("botId") != "sunny-bot" or choice.get("chatId") != OTHER:
            fail(f"bot change {status} {choice}")
        status, saved = call("POST", "/api/settings", settings_body("ko", "zh", "sunny-bot"))
        if status != 200 or saved.get("sttLanguage") != "zh" or saved.get("uiLanguage") != "ko":
            fail(f"second language {status} {saved}")
        status, started = call(
            "POST",
            "/api/session/start",
            {
                "port": "VIRTUAL",
                "provider": "orca_bots",
                "botId": "sunny-bot",
                "chatId": OTHER,
                "grokBotId": "",
                "sttLanguage": "zh",
            },
        )
        if status != 200 or started.get("state") != "connected":
            fail(f"second start {status} {started}")
        call("POST", "/api/session/stop", {})
        expect_pair("sunny-bot", OTHER, "changed bot")
        print("bot pair stayed after language, session, and refresh")

        log_path.write_text("", encoding="utf-8")
        scenario.write_text("one\n", encoding="utf-8")
        status, route = call("GET", "/api/route?provider=orca_bots&botId=sunny-bot")
        if route.get("sendable") is not False or route.get("status") != "refused" or route.get("chatId") == OPEN:
            fail(f"missing chat fell through {route}")
        status, asked = call("POST", "/api/ask", {"text": "do not hop"})
        sends = orca_sends(log_path)
        decision = asked.get("decision") or {}
        if asked.get("sent") is True or sends:
            fail(f"missing chat sent elsewhere {asked} {sends}")
        if asked.get("error") != "refused" and decision.get("status") != "refused":
            fail(f"missing chat did not ask for a new pick {asked}")
        if decision.get("chatId") == OPEN or any(OPEN in " ".join(row) for row in sends):
            fail(f"sent to the other open chat {sends} {decision}")
        status, onboard = call("GET", "/api/onboard")
        if onboard.get("chatId") != OTHER or onboard.get("botId") != "sunny-bot":
            fail(f"invalid pair was cleared {onboard}")
        print("gone conversation asks for another pick and does not send")
    finally:
        try:
            server.supervisor.stop()
        except Exception:
            pass
        server.shutdown()
        server.server_close()


def main():
    folder = Path(tempfile.mkdtemp(prefix="potetobot-host-defects-"))
    gui_file = folder / "gui.json"
    gui_file.write_text(
        json.dumps(
            {
                "uiLanguage": "ko",
                "sttLanguage": "ko",
                "provider": "orca_bots",
                "botId": "",
                "grokBotId": "",
                "characterId": "poteto",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    os.environ["POTETOBOT_GUI_FILE"] = str(gui_file)
    try:
        check_pair(folder, gui_file)
        check_cp949(folder)
    finally:
        os.environ.pop("POTETOBOT_GUI_FILE", None)
        os.environ.pop("ORCA_CLI_COMMAND", None)
        os.environ.pop("POTETOBOT_FAKE_LOG", None)
        os.environ.pop("POTETOBOT_FAKE_SCENARIO_FILE", None)
        os.environ.pop("POTETOBOT_GROK_LIVE", None)
    print("host defects ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
