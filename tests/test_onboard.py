"""Loopback onboarding on an ephemeral port. The upload path does not open a COM port."""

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
import grok_access
import gui_onboard
import gui_server
import mvp_host
import support_fake_orca
from fake_orca import OPEN, OTHER
from fake_surface import FakeSurface


def fail(message):
    raise SystemExit(message)


def orca_rows(path):
    rows = []
    file = Path(path)
    if not file.is_file():
        return rows
    for line in file.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def orca_sends(path):
    found = []
    for row in orca_rows(path):
        argv = row.get("argv") or []
        if "send" in argv:
            found.append(argv)
    return found


def chat_arg(argv):
    if "--chat" not in argv:
        return ""
    return argv[argv.index("--chat") + 1]


def main():
    folder = Path(tempfile.mkdtemp(prefix="potetobot-goal31-onboard-"))
    gui_file = folder / "gui.json"
    gui_file.write_text(
        json.dumps(
            {
                "uiLanguage": "en",
                "sttLanguage": "en",
                "provider": "orca_bots",
                "botId": "",
                "grokBotId": "",
                "characterId": "poteto",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    scenario = folder / "scenario.txt"
    scenario.write_text("one\n", encoding="utf-8")
    log_path = folder / "orca.jsonl"
    launcher = support_fake_orca.build_launcher(folder, ROOT / "tests" / "fake_orca.py", "fake_orca.exe")
    os.environ["POTETOBOT_GUI_FILE"] = str(gui_file)
    os.environ["ORCA_CLI_COMMAND"] = str(launcher)
    os.environ["POTETOBOT_FAKE_LOG"] = str(log_path)
    os.environ["POTETOBOT_FAKE_SCENARIO_FILE"] = str(scenario)
    os.environ["POTETOBOT_UPLOAD_FAIL_FIRST"] = "1"
    os.environ["POTETOBOT_GROK_LIVE"] = "0"
    os.environ.pop("POTETOBOT_PORT", None)
    os.environ.pop("POTETOBOT_DESTINATION_FILE", None)
    server = gui_server.make_server(0)
    bound = server.server_address
    if bound[0] != "127.0.0.1" or bound[1] in (0, 8765):
        fail(f"bad bind {bound}")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://{bound[0]}:{bound[1]}"

    def request(method, path, payload=None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(base + path, data=data, method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
            req.add_header("Origin", base)
            req.add_header("X-Potetobot-Token", server.token)
        try:
            with urllib.request.urlopen(req, timeout=150) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    try:
        for page in ("/", "/?proof=1"):
            status, raw = request("GET", page)
            if status != 200 or server.token.encode("ascii") not in raw:
                fail(f"page {page} {status}")
        if orca_sends(log_path):
            fail(f"page GET sent {orca_sends(log_path)}")
        status, raw = request("GET", "/api/bots?provider=grok_bot")
        grok = json.loads(raw.decode("utf-8"))
        if grok.get("reachable") is not False or grok.get("reason") != "accessibility_unarmed":
            fail(f"grok http {grok}")
        if grok.get("sendable") is not False or grok.get("listApi") is not False:
            fail(f"grok http sendable {grok}")
        if grok.get("deepLinkSends") is not False or grok.get("modelApiSubstitute") is not False:
            fail("grok http offered a send substitute")
        status, raw = request("GET", "/api/bots?provider=orca_bots")
        listed = json.loads(raw.decode("utf-8"))
        names = {bot["name"] for bot in listed.get("bots") or []}
        if not listed.get("ok") or "Poteto" not in names:
            fail(f"bots {listed}")
        status, raw = request("POST", "/api/character", {"id": "sunny"})
        chosen = json.loads(raw.decode("utf-8"))
        if status != 200 or chosen["choice"]["characterId"] != "sunny":
            fail(f"character {status} {chosen}")
        status, raw = request(
            "POST",
            "/api/session-choice",
            {"provider": "orca_bots", "botId": "Poteto", "chatId": "", "grokBotId": ""},
        )
        session = json.loads(raw.decode("utf-8"))
        if session["characterId"] != "sunny" or session["botId"] != "Poteto":
            fail(f"session cleared character {session}")
        status, raw = request("GET", "/api/route?provider=orca_bots&botId=Poteto&chatId=")
        decision = json.loads(raw.decode("utf-8"))
        if decision.get("sendable") is not True or decision.get("chatId") != OPEN:
            fail(f"sendable route {decision}")
        if decision["choice"]["characterId"] != "sunny":
            fail(f"route cleared character {decision}")
        scenario.write_text("no_open\n", encoding="utf-8")
        status, raw = request("GET", "/api/route?provider=orca_bots&botId=Poteto&chatId=")
        blocked = json.loads(raw.decode("utf-8"))
        if blocked.get("sendable") is not False or blocked.get("status") != "no_open_session":
            fail(f"session failure {blocked}")
        if blocked["choice"]["characterId"] != "sunny" or blocked["choice"]["botId"] != "Poteto":
            fail(f"session failure cleared choice {blocked}")
        status, raw = request("POST", "/api/ask", {"text": "should not send"})
        asked = json.loads(raw.decode("utf-8"))
        if status == 200 or asked.get("sent") is True or asked.get("choice", {}).get("characterId") != "sunny":
            fail(f"unsendable ask {status} {asked}")
        status, raw = request("POST", "/api/character", {"id": "mint", "fail": True})
        broken = json.loads(raw.decode("utf-8"))
        if broken.get("ok") is not False or broken.get("retryStep") != "character":
            fail(f"character failure {broken}")
        if broken["choice"]["characterId"] != "sunny" or broken["choice"]["botId"] != "Poteto":
            fail(f"character failure cleared session {broken}")
        scenario.write_text("one\n", encoding="utf-8")
        status, raw = request("GET", "/api/route?provider=orca_bots&botId=Poteto&chatId=" + OPEN)
        ready = json.loads(raw.decode("utf-8"))
        if ready.get("sendable") is not True or ready["choice"]["characterId"] != "sunny":
            fail(f"retry session {ready}")
        status, raw = request("POST", "/api/ask", {"text": "goal31 ping"})
        asked = json.loads(raw.decode("utf-8"))
        if status != 200 or asked.get("sent") is not True or "route-answer" not in (asked.get("answer") or ""):
            fail(f"ask {status} {asked}")
        if asked["choice"]["characterId"] != "sunny":
            fail(f"ask cleared character {asked}")
        grok_access.reset()
        blocked_surface = FakeSurface("send_disabled")
        grok_access.install_surface(blocked_surface)
        status, raw = request(
            "POST",
            "/api/session-choice",
            {"provider": "grok_bot", "botId": "Poteto", "chatId": "", "grokBotId": ""},
        )
        switched = json.loads(raw.decode("utf-8"))
        if status != 200 or switched["characterId"] != "sunny":
            fail(f"grok session cleared character {status} {switched}")
        status, raw = request("GET", "/api/route?provider=grok_bot&botId=Poteto&chatId=&grokBotId=")
        gated = json.loads(raw.decode("utf-8"))
        if gated.get("sendable") is not False or gated.get("status") != "send_disabled":
            fail(f"grok gate {gated}")
        if gated["choice"]["characterId"] != "sunny":
            fail(f"grok gate cleared character {gated}")
        status, raw = request("POST", "/api/ask", {"text": "goal31 accessibility ping"})
        denied = json.loads(raw.decode("utf-8"))
        if status == 200 or denied.get("sent") is True or denied.get("error") != "send_disabled":
            fail(f"grok denied ask {status} {denied}")
        if denied["choice"]["characterId"] != "sunny":
            fail(f"grok deny cleared character {denied}")
        disabled_values = [
            row[row.index("--value") + 1]
            for row in blocked_surface.calls
            if len(row) > 1 and row[1] == "set-value"
        ]
        if disabled_values != ["goal31 accessibility ping", ""] or any(row[1] == "click" for row in blocked_surface.calls):
            fail(f"disabled surface {disabled_values}")
        grok_access.reset()
        ready_surface = FakeSurface("ready")
        grok_access.install_surface(ready_surface)
        status, raw = request("GET", "/api/route?provider=grok_bot&botId=&chatId=&grokBotId=")
        opened = json.loads(raw.decode("utf-8"))
        if opened.get("sendable") is not True or opened.get("grok", {}).get("focused") != "Desk Bot":
            fail(f"grok ready route {opened}")
        status, raw = request("POST", "/api/ask", {"text": "goal31 accessibility ping"})
        grok_asked = json.loads(raw.decode("utf-8"))
        if status != 200 or grok_asked.get("answer") != "goal31-ack" or grok_asked.get("sent") is not True:
            fail(f"grok ask {status} {grok_asked}")
        if grok_asked["choice"]["characterId"] != "sunny" or grok_asked["choice"]["botId"] != "Poteto":
            fail(f"grok ask cleared choice {grok_asked}")
        grok_kinds = [row[1] for row in ready_surface.calls]
        if "set-value" not in grok_kinds or "click" not in grok_kinds:
            fail(f"grok ask commands {grok_kinds}")
        if "perform-secondary-action" in grok_kinds or "type-text" in grok_kinds:
            fail(f"grok ask used the wrong action {grok_kinds}")
        log = log_path.read_text(encoding="utf-8")
        if "--chat new" in log or '"new"' in log:
            fail("onboard used chat new")
        if OPEN not in log:
            fail("onboard send log missed the open chat")

        def choice(chat_id):
            return request(
                "POST",
                "/api/session-choice",
                {"provider": "orca_bots", "botId": "Poteto", "chatId": chat_id, "grokBotId": ""},
            )

        log_path.write_text("", encoding="utf-8")
        scenario.write_text("pick\n", encoding="utf-8")
        status, raw = choice("new")
        rejected = json.loads(raw.decode("utf-8"))
        if status != 400 or rejected.get("error") != "chat":
            fail(f"new chat stored {status} {rejected}")
        status, raw = request("GET", "/api/onboard")
        onboard = json.loads(raw.decode("utf-8"))
        if onboard.get("chatId"):
            fail(f"new chat remained {onboard}")
        status, raw = choice(OTHER)
        picked = json.loads(raw.decode("utf-8"))
        if status != 200 or picked.get("chatId") != OTHER or picked.get("characterId") != "sunny":
            fail(f"pick choice {status} {picked}")
        if "chatId" in json.loads(gui_file.read_text(encoding="utf-8")):
            fail("pick wrote chatId into settings")
        status, raw = request("GET", "/api/route?provider=orca_bots&botId=Poteto&chatId=" + OTHER)
        office = json.loads(raw.decode("utf-8"))
        if office.get("sendable") is not True or office.get("chatId") != OTHER:
            fail(f"office route {office}")
        status, raw = request("POST", "/api/ask", {"text": "picked office"})
        asked = json.loads(raw.decode("utf-8"))
        sent = orca_sends(log_path)
        if status != 200 or asked.get("sent") is not True or len(sent) != 1:
            fail(f"web pick {status} {asked} {sent}")
        if chat_arg(sent[0]) != OTHER or "new" in sent[0] or OPEN in sent[0]:
            fail(f"web pick chat {sent[0]}")

        log_path.write_text("", encoding="utf-8")
        status, raw = choice("")
        status, raw = request("POST", "/api/ask", {"text": "two open no pick"})
        asked = json.loads(raw.decode("utf-8"))
        if asked.get("sent") is True or asked.get("error") != "ambiguous" or orca_sends(log_path):
            fail(f"multiple sent {asked} {orca_sends(log_path)}")
        if any("new" in (row.get("argv") or []) for row in orca_rows(log_path)):
            fail("multiple used chat new")

        log_path.write_text("", encoding="utf-8")
        scenario.write_text("one\n", encoding="utf-8")
        status, raw = choice(OTHER)
        status, raw = request("POST", "/api/ask", {"text": "office closed"})
        asked = json.loads(raw.decode("utf-8"))
        if asked.get("sent") is True or asked.get("error") != "refused" or orca_sends(log_path):
            fail(f"closed sent {asked} {orca_sends(log_path)}")

        log_path.write_text("", encoding="utf-8")
        scenario.write_text("two-busy\n", encoding="utf-8")
        status, raw = request("POST", "/api/ask", {"text": "office busy"})
        asked = json.loads(raw.decode("utf-8"))
        if asked.get("sent") is True or asked.get("error") != "busy" or orca_sends(log_path):
            fail(f"busy sent {asked} {orca_sends(log_path)}")
        if not any("show" in (row.get("argv") or []) for row in orca_rows(log_path)):
            fail(f"busy skipped show {orca_rows(log_path)}")

        if not mvp_host.AUD.is_file():
            mvp_host.run_compile(mvp_host.AUD_BUILD)
        gui_onboard.ensure_ask()
        sender = folder / "sender.json"
        sender.write_text('{"handle":"term_fixture-live"}\n', encoding="utf-8")
        supervisor = server.supervisor

        def arm_voice(transcripts):
            supervisor.use_virtual = True
            supervisor.probe = True
            supervisor.transcripts = list(transcripts)
            supervisor.ask_cmd = [str(mvp_host.ASK)]
            supervisor.ask_timeout = 12
            supervisor.ask_env = {
                "ORCA_CLI_COMMAND": str(launcher),
                "POTETOBOT_FAKE_LOG": str(log_path),
                "POTETOBOT_FAKE_SCENARIO_FILE": str(scenario),
                "POTETOBOT_SENDER_FILE": str(sender),
                "POTETOBOT_CHAT_ID": "should-not-leak",
            }

        def wait_pred(pred, timeout):
            deadline = time.monotonic() + timeout
            last = None
            while time.monotonic() < deadline:
                last = pred()
                if last:
                    return last
                time.sleep(0.05)
            return last

        def child_tail():
            path = getattr(supervisor, "child_log", None)
            if path and Path(path).is_file():
                return Path(path).read_text(encoding="utf-8", errors="replace")[-1500:]
            return ""

        def start_voice(chat_id, transcripts, provider="orca_bots", auto_send=False):
            arm_voice(transcripts)
            status, raw = request(
                "POST",
                "/api/session/start",
                {
                    "port": "VIRTUAL",
                    "provider": provider,
                    "botId": "Poteto",
                    "chatId": chat_id,
                    "grokBotId": "fromshare",
                    "sttLanguage": "en",
                    "autoSend": auto_send,
                },
            )
            return status, json.loads(raw.decode("utf-8"))

        try:
            log_path.write_text("", encoding="utf-8")
            scenario.write_text("pick\n", encoding="utf-8")
            status, started = start_voice("new", ["hello-board"])
            if status != 400 or supervisor.proc is not None:
                fail(f"voice new {status} {started} proc={supervisor.proc}")
            log_path.write_text("", encoding="utf-8")
            status, started = start_voice(OTHER, ["held", "hello-board", "hello-again"])
            if status != 200 or started.get("state") != "connected":
                fail(f"voice start {status} {started} {child_tail()}")
            spec = json.loads((Path(supervisor.folder) / "spec.json").read_text(encoding="utf-8"))
            if spec.get("askEnv", {}).get("POTETOBOT_CHAT_ID") != OTHER:
                fail(f"ask env {spec.get('askEnv')}")
            dest_text = Path(supervisor.dest_path).read_text(encoding="utf-8")
            if "chatId" in dest_text or OTHER in dest_text:
                fail(f"destination stored the chat {dest_text}")
            if "chatId" in json.loads(gui_file.read_text(encoding="utf-8")):
                fail("voice start wrote chatId into settings")
            if started.get("autoSend") is not False or orca_sends(log_path):
                fail(f"default approval {started}")
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            if not wait_pred(lambda: supervisor.status().get("heard") == "held", 12) or orca_sends(log_path):
                fail(f"unapproved utterance sent {orca_sends(log_path)} {child_tail()}")
            status, _ = request("POST", "/api/session/arm", {"autoSend": True})
            if status != 200 or not wait_pred(lambda: supervisor.status().get("autoSend") is True, 3):
                fail(f"approval {status} {supervisor.status()}")
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            heard = wait_pred(
                lambda: any("speak route-answer" in line for line in (supervisor.status().get("cues") or [])),
                15,
            )
            sent = orca_sends(log_path)
            if not heard or len(sent) != 1 or chat_arg(sent[0]) != OTHER or "new" in sent[0] or OPEN in sent[0]:
                fail(f"first utterance {sent} {child_tail()}")
            scenario.write_text("two-busy\n", encoding="utf-8")
            before = len(sent)
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            wait_pred(
                lambda: sum(line.endswith("error") for line in (supervisor.status().get("cues") or [])) >= 1,
                12,
            )
            if len(orca_sends(log_path)) != before:
                fail(f"busy utterance sent {orca_sends(log_path)} {child_tail()}")
            supervisor.stop()

            log_path.write_text("", encoding="utf-8")
            scenario.write_text("pick\n", encoding="utf-8")
            status, started = start_voice("", ["hello-multi"], auto_send=True)
            if status != 200 or started.get("state") != "connected":
                fail(f"multi start {status} {started} {child_tail()}")
            multi_spec = json.loads((Path(supervisor.folder) / "spec.json").read_text(encoding="utf-8"))
            if (multi_spec.get("askEnv") or {}).get("POTETOBOT_CHAT_ID"):
                fail(f"empty pick pinned a chat {multi_spec.get('askEnv')}")
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            wait_pred(
                lambda: any(line.endswith("error") for line in (supervisor.status().get("cues") or [])),
                12,
            )
            if orca_sends(log_path):
                fail(f"multiple utterance sent {orca_sends(log_path)} {child_tail()}")
            supervisor.stop()

            log_path.write_text("", encoding="utf-8")
            scenario.write_text("one\n", encoding="utf-8")
            status, started = start_voice(OTHER, ["hello-closed"], auto_send=True)
            if status != 200 or started.get("state") != "connected":
                fail(f"closed start {status} {started} {child_tail()}")
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            wait_pred(
                lambda: any(line.endswith("error") for line in (supervisor.status().get("cues") or [])),
                12,
            )
            if orca_sends(log_path):
                fail(f"closed utterance sent {orca_sends(log_path)} {child_tail()}")
            supervisor.stop()

            log_path.write_text("", encoding="utf-8")
            scenario.write_text("pick\n", encoding="utf-8")
            status, started = start_voice(OTHER, ["goal31 accessibility ping"], provider="grok_bot", auto_send=True)
            if status != 200 or started.get("state") != "connected":
                fail(f"grok voice start {status} {started} {child_tail()}")
            grok_spec = json.loads((Path(supervisor.folder) / "spec.json").read_text(encoding="utf-8"))
            if "POTETOBOT_CHAT_ID" in (grok_spec.get("askEnv") or {}):
                fail(f"grok voice pinned an orca chat {grok_spec.get('askEnv')}")
            supervisor.offer(mvp_host.aud_stream(bytes([1, 2, 3, 4])))
            grok_done = wait_pred(
                lambda: any(line.endswith("error") for line in (supervisor.status().get("cues") or [])),
                12,
            )
            if not grok_done or orca_sends(log_path):
                fail(f"grok voice sent {orca_sends(log_path)} {child_tail()}")
            supervisor.stop()
        finally:
            try:
                supervisor.stop()
            except Exception:
                pass
        scenario.write_text("one\n", encoding="utf-8")

        status, raw = request("POST", "/api/upload", {"characterId": "sunny"})
        unconfirmed = json.loads(raw.decode("utf-8"))
        if unconfirmed.get("ok") is not False or unconfirmed.get("error") != "confirm required":
            fail(f"unconfirmed upload {unconfirmed}")
        status, raw = request("POST", "/api/upload", {"confirm": True, "characterId": "sunny"})
        failed = json.loads(raw.decode("utf-8"))
        if failed.get("ok") is not False or failed.get("error") != "flash failed" or failed.get("retryStep") != "upload":
            fail(f"flash fail {status} {failed}")
        if failed.get("openedPort") is not False or failed.get("virtual") is not True or failed.get("handoff") != 0:
            fail(f"flash fail opened a port {failed}")
        if failed["choice"]["botId"] != "Poteto" or failed["choice"]["characterId"] != "sunny":
            fail(f"flash fail cleared choice {failed}")
        status, raw = request("POST", "/api/upload", {"confirm": True, "characterId": "sunny"})
        uploaded = json.loads(raw.decode("utf-8"))
        if status != 200 or uploaded.get("ok") is not True or uploaded.get("openedPort") is not False:
            fail(f"flash retry {status} {uploaded}")
        if uploaded.get("character") != "sunny" or uploaded.get("dryRun") is not True or uploaded.get("virtual") is not True:
            fail(f"flash retry pack {uploaded}")
        if "FLASH ok sunny" not in (uploaded.get("wire") or ""):
            fail(f"flash wire {uploaded}")
        if uploaded.get("handoff") != 1 or uploaded.get("verified") is not True or uploaded.get("holder") != "voice":
            fail(f"flash handoff {uploaded}")
        if uploaded["choice"]["botId"] != "Poteto":
            fail("upload cleared the session")
        print(f"onboard ok {base}")
    finally:
        server.shutdown()
        os.environ.pop("POTETOBOT_UPLOAD_FAIL_FIRST", None)
        os.environ.pop("POTETOBOT_GROK_LIVE", None)
        grok_access.install_surface(None)
        grok_access.reset()
        os.environ.pop("POTETOBOT_FAKE_SCENARIO_FILE", None)
        os.environ.pop("ORCA_CLI_COMMAND", None)
        os.environ.pop("POTETOBOT_FAKE_LOG", None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
