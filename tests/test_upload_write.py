"""Confirmed character upload through an injected esptool. No COM port is opened."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
import gui_flash
import gui_onboard
import gui_packs
import gui_server
import mvp_host

FAKE = r"""
import json
import os
import sys
import time
from pathlib import Path

log = Path(os.environ["POTETOBOT_FLASH_LOG"])
mode = os.environ.get("POTETOBOT_FLASH_MODE", "success")
argv = sys.argv[1:]
with log.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(argv) + "\n")
if any(arg.upper() == "COM5" for arg in argv):
    print("refused COM5")
    raise SystemExit(9)
if mode == "wrong-device":
    print("Detecting chip type... ESP32")
    print("Chip is ESP32-D0WDQ6 (revision 1)")
    raise SystemExit(2)
if mode == "busy":
    port = argv[argv.index("-p") + 1] if "-p" in argv else ""
    print("Could not open " + port + ", the port is busy")
    print("Access is denied")
    raise SystemExit(2)
if "chip_id" in argv:
    print("Detecting chip type... ESP32-S3")
    print("Chip is ESP32-S3 (QFN56) (revision v0.2)")
    raise SystemExit(0)
if mode == "fail" and "write_flash" in argv:
    print("A fatal error occurred: Failed to write")
    raise SystemExit(2)
if mode == "recover" and "write_flash" in argv:
    count_path = Path(os.environ["POTETOBOT_FLASH_COUNT"])
    count = int(count_path.read_text(encoding="utf-8") or "0") + 1
    count_path.write_text(str(count), encoding="utf-8")
    if count == 1:
        print("A fatal error occurred: Failed to write")
        raise SystemExit(2)
if mode == "checksum" and "write_flash" in argv:
    print("Checksum mismatch at 0x10000")
    raise SystemExit(0)
if mode == "checksum" and "verify_flash" in argv:
    print("Checksum mismatch at 0x10000")
    raise SystemExit(1)
if mode == "digest" and "write_flash" in argv:
    print("Wrote bytes at 0x00010000")
    print("Hash of data verified.")
    raise SystemExit(0)
if mode == "digest" and "verify_flash" in argv:
    print("-- verify FAILED (digest mismatch)")
    raise SystemExit(2)
if mode == "verify-exit" and "write_flash" in argv:
    print("Wrote bytes at 0x00010000")
    print("Hash of data verified.")
    raise SystemExit(0)
if mode == "verify-exit" and "verify_flash" in argv:
    print("-- verify OK (digest matched)")
    raise SystemExit(2)
if mode == "verify-hash" and "write_flash" in argv:
    print("Wrote bytes at 0x00010000")
    print("Hash of data verified.")
    raise SystemExit(0)
if mode == "verify-hash" and "verify_flash" in argv:
    print("Hash of data verified.")
    raise SystemExit(0)
if mode == "hold" and "write_flash" in argv:
    Path(os.environ["POTETOBOT_FLASH_HOLD"]).write_text("write", encoding="utf-8")
    gate = Path(os.environ["POTETOBOT_FLASH_RELEASE"])
    while not gate.is_file():
        time.sleep(0.02)
    print("Wrote bytes at 0x00010000")
    print("Hash of data verified.")
    raise SystemExit(0)
if "write_flash" in argv:
    print("Wrote bytes at 0x00010000")
    print("Hash of data verified.")
    raise SystemExit(0)
if "verify_flash" in argv:
    print("-- verify OK (digest matched)")
    raise SystemExit(0)
print("unexpected esptool command")
raise SystemExit(2)
"""


def fail(message):
    raise SystemExit(message)


class Voice:
    def __init__(self, port, state):
        self.port = port
        self.state = state
        self.stopped = 0

    def status(self):
        return {"state": self.state, "port": self.port}

    def stop(self):
        self.stopped += 1
        self.state = "stopped"
        return self.status()


def commands(log_path):
    if not log_path.exists():
        return []
    rows = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def use_fixture_images(folder):
    gui_packs.ROOT = folder
    for character, (_, _, legacy) in gui_packs.APPROVED.items():
        loops = gui_packs.gen_frames.collect_loops((character,), include_extra=character == "poteto")
        paths = [path for _, _, relatives, _ in loops for path in relatives]
        data = gui_packs.gen_frames.build_blob(loops) + "\n".join(paths).encode("ascii")
        path = gui_packs.release_path(character)
        path.parent.mkdir(parents=True)
        path.write_bytes(data)
        gui_packs.APPROVED[character] = (len(data), hashlib.sha256(data).hexdigest(), legacy)


def main():
    write_phrase = "Hash of data verified."
    verify_phrase = "-- verify OK (digest matched)"
    if gui_flash._command_ok("write", write_phrase) is not True or gui_flash._command_ok("write", verify_phrase) is not False:
        fail("write check accepted the verify line")
    if gui_flash._command_ok("verify", verify_phrase) is not True or gui_flash._command_ok("verify", write_phrase) is not False:
        fail("verify check accepted the write line")
    folder = Path(tempfile.mkdtemp(prefix="potetobot-flash-"))
    use_fixture_images(folder)
    script = folder / "fake_esptool.py"
    script.write_text(FAKE, encoding="utf-8")
    log_path = folder / "esptool.jsonl"
    count_path = folder / "count.txt"
    count_path.write_text("0", encoding="utf-8")
    os.environ["POTETOBOT_ESPTOOL_PYTHON"] = sys.executable
    os.environ["POTETOBOT_ESPTOOL_SCRIPT"] = str(script)
    os.environ["POTETOBOT_FLASH_LOG"] = str(log_path)
    os.environ["POTETOBOT_FLASH_COUNT"] = str(count_path)
    os.environ["POTETOBOT_FORBID_COM5"] = "1"
    os.environ.pop("POTETOBOT_DEVICE_WRITE", None)
    os.environ.pop("POTETOBOT_PORT", None)
    sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    try:
        for character, (size, digest, _) in gui_packs.APPROVED.items():
            plan = gui_flash.approved_plan(character)
            if plan.get("ok") is not True or plan["sha256"] != digest or plan["bytes"] != size:
                fail(f"plan {character} {plan}")
            if plan["ptr1"] != character or plan["bound"] != 8388608 or plan["chip"] != "esp32s3":
                fail(f"identity {character} {plan}")
            if plan["path"] != f"firmware/packs/{character}/potetobot.bin" or plan["deviceOpened"] is not False:
                fail(f"path {character} {plan}")
            if plan.get("runner") != "injected" or plan.get("toolError") or plan.get("deviceWriteArmed") is not False:
                fail(f"injected plan looks like a device write {plan}")
            if int(plan["offset"], 16) != 0x10000:
                fail(f"offset {plan}")
        if gui_flash.approved_plan("B1").get("error") != "character pack":
            fail("preview pack was approved")
        sunny_path = gui_packs.release_path("sunny")
        sunny_data = sunny_path.read_bytes()
        sunny_pin = gui_packs.APPROVED["sunny"]
        try:
            sunny_path.write_bytes(sunny_data[:-1] + b"x")
            if "sunny" in gui_packs.uploadable_ids() or gui_flash.approved_plan("sunny").get("ok"):
                fail("changed image is advertised as installable")
            other_data = gui_packs.release_path("A1").read_bytes()
            sunny_path.write_bytes(other_data)
            gui_packs.APPROVED["sunny"] = (len(other_data), hashlib.sha256(other_data).hexdigest(), sunny_pin[2])
            if gui_flash.approved_plan("sunny").get("error") != "ptr1":
                fail("approved SHA bypassed character identity")
            oversized = sunny_data.ljust(gui_packs.APP_LIMIT + 1, b"\x00")
            sunny_path.write_bytes(oversized)
            gui_packs.APPROVED["sunny"] = (len(oversized), hashlib.sha256(oversized).hexdigest(), sunny_pin[2])
            if gui_flash.approved_plan("sunny").get("ok"):
                fail("approved SHA bypassed the partition limit")
        finally:
            sunny_path.write_bytes(sunny_data)
            gui_packs.APPROVED["sunny"] = sunny_pin
        legacy = folder / "firmware" / "build-sunny" / "potetobot.bin"
        legacy.parent.mkdir()
        sunny_path.rename(legacy)
        try:
            if gui_flash.approved_plan("sunny").get("path") != "firmware/build-sunny/potetobot.bin":
                fail("previous install location stopped working")
            sunny_path.write_bytes(b"changed")
            if gui_flash.approved_plan("sunny").get("ok"):
                fail("previous install location bypassed an invalid release image")
        finally:
            legacy.replace(sunny_path)
        poteto = gui_flash.approved_plan("poteto")
        if poteto["expressions"].get("smile", 0) < 5 or poteto["expressions"].get("emphasis", 0) < 3:
            fail(f"poteto extra frames {poteto['expressions']}")

        def body(port="COM77", **extra):
            payload = {
                "confirm": True,
                "action": "write",
                "characterId": "poteto",
                "packId": poteto["packId"],
                "sha256": poteto["sha256"],
                "port": port,
                "matchPort": port,
            }
            payload.update(extra)
            return payload

        def run(mode, payload, supervisor=None, state=None):
            gui_flash.reset_leases()
            log_path.write_text("", encoding="utf-8")
            os.environ["POTETOBOT_FLASH_MODE"] = mode
            return gui_flash.commit_upload(state or gui_onboard.fresh_choice(), payload, supervisor), commands(log_path)

        blocked = gui_flash.commit_upload(gui_onboard.fresh_choice(), {"action": "write", "characterId": "poteto"})
        if blocked.get("error") != "confirm required" or commands(log_path):
            fail(f"unconfirmed {blocked}")
        voice = Voice("COM88", "connected")
        uploaded, argv = run("success", body(), voice)
        if uploaded.get("ok") is not True or uploaded.get("status") != "verified" or uploaded.get("verified") is not True:
            fail(f"success {uploaded}")
        if uploaded.get("deviceOpened") is not False or uploaded.get("openedPort") is not False or uploaded.get("runner") != "injected":
            fail(f"success opened a device {uploaded}")
        if uploaded.get("holder") != "voice" or uploaded.get("killed") != [] or uploaded.get("chip") != "ESP32-S3":
            fail(f"success handoff {uploaded}")
        if voice.stopped != 0 or voice.state != "connected":
            fail("success stopped a different port")
        if sleeper.poll() is not None:
            fail("success killed an unrelated process")
        flat = [" ".join(row) for row in argv]
        if len(argv) != 3 or any("COM5" in row or "COM77" not in row or "esp32s3" not in row for row in flat):
            fail(f"success argv {argv}")
        if not any("chip_id" in row for row in flat) or not any("write_flash" in row and poteto["absolute"] in row for row in flat):
            fail(f"success steps {argv}")
        if not any("verify_flash" in row for row in flat):
            fail("success skipped verify")
        if "Hash of data verified" not in (uploaded.get("write") or ""):
            fail(f"write phrase {uploaded.get('write')}")
        if "-- verify OK (digest matched)" not in (uploaded.get("verify") or ""):
            fail(f"verify phrase {uploaded.get('verify')}")
        if "Hash of data verified" in (uploaded.get("verify") or ""):
            fail("verify reused the write phrase")
        same = Voice("COM77", "connected")
        handed, _argv = run("success", body(), same)
        if handed.get("ok") is not True or same.stopped != 1 or same.state != "stopped" or handed.get("releasedVoice") is not True:
            fail(f"handoff {handed} stopped={same.stopped}")
        if handed.get("restartedVoice") is not False or handed.get("holder") != "voice":
            fail(f"handoff restarted {handed}")
        wrong, argv = run("wrong-device", body())
        if wrong.get("error") != "wrong device" or wrong.get("verified") is not False:
            fail(f"wrong device {wrong} {argv}")
        if any("write_flash" in " ".join(row) for row in argv) or wrong.get("deviceOpened") is not False:
            fail(f"wrong device wrote {argv}")
        summed, argv = run("checksum", body())
        if summed.get("error") != "checksum" or summed.get("verified") is not False:
            fail(f"checksum {summed}")
        if any("verify_flash" in " ".join(row) for row in argv):
            fail(f"checksum still verified {argv}")
        digest, argv = run("digest", body())
        if digest.get("error") != "checksum" or digest.get("verified") is not False:
            fail(f"digest {digest}")
        flat = [" ".join(row) for row in argv]
        if not any("write_flash" in row for row in flat) or not any("verify_flash" in row for row in flat):
            fail(f"digest steps {argv}")
        if "-- verify FAILED (digest mismatch)" not in (digest.get("verify") or ""):
            fail(f"digest text {digest.get('verify')}")
        exited, argv = run("verify-exit", body())
        if exited.get("error") != "checksum" or exited.get("verified") is not False:
            fail(f"verify exit {exited}")
        if not any("verify_flash" in " ".join(row) for row in argv):
            fail("verify exit skipped verify")
        if "-- verify OK (digest matched)" not in (exited.get("verify") or ""):
            fail("verify exit dropped the success line")
        hashed, argv = run("verify-hash", body())
        if hashed.get("error") != "checksum" or hashed.get("verified") is not False:
            fail(f"verify hash {hashed}")
        if not any("verify_flash" in " ".join(row) for row in argv):
            fail("verify hash skipped verify")
        busy, argv = run("busy", body())
        if busy.get("error") != "port busy" or any("write_flash" in " ".join(row) for row in argv):
            fail(f"busy {busy} {argv}")
        log_path.write_text("", encoding="utf-8")
        gui_flash.reset_leases()
        gui_flash.hold("COM77", "other-tool")
        held_state = gui_onboard.fresh_choice()
        held_state["characterId"] = "sunny"
        held_state["_flash"] = {"attempt": 3, "phase": "verified", "packId": "sunny:old", "port": "COM77"}
        held_choice = gui_onboard.snapshot(held_state)
        held = gui_flash.commit_upload(held_state, body())
        if held.get("error") != "port busy" or held.get("holder") != "other-tool" or commands(log_path):
            fail(f"held {held}")
        if held_state["characterId"] != "sunny" or held_state["_flash"]["attempt"] != 3 or held_state["_flash"]["phase"] != "verified":
            fail(f"busy changed attempt data {held_state}")
        if held.get("choice") != held_choice or held.get("commands"):
            fail(f"busy changed the response {held}")
        if sleeper.poll() is not None:
            fail("busy killed an unrelated process")
        failed, argv = run("fail", body())
        if failed.get("error") != "flash failed" or failed.get("holder") != "voice" or failed.get("verified") is not False:
            fail(f"fail {failed}")
        if any("verify_flash" in " ".join(row) for row in argv):
            fail("failed write still verified")
        state = gui_onboard.fresh_choice()
        os.environ["POTETOBOT_FLASH_MODE"] = "recover"
        count_path.write_text("0", encoding="utf-8")
        gui_flash.reset_leases()
        log_path.write_text("", encoding="utf-8")
        first = gui_flash.commit_upload(state, body())
        second = gui_flash.commit_upload(state, body())
        if first.get("ok") is not False or first.get("error") != "flash failed" or first.get("attempt") != 1:
            fail(f"recover first {first}")
        if second.get("ok") is not True or second.get("status") != "verified" or second.get("attempt") != 2:
            fail(f"recover second {second}")
        if second.get("holder") != "voice" or second.get("deviceOpened") is not False:
            fail(f"recover handoff {second}")
        mismatched = dict(body())
        mismatched["matchPort"] = "COM78"
        mismatch, argv = run("success", mismatched)
        if mismatch.get("error") != "port mismatch" or argv:
            fail(f"mismatch {mismatch} {argv}")
        refused, argv = run("success", body("COM5"))
        if refused.get("error") != "port refused" or argv:
            fail(f"com5 {refused} {argv}")
        bad = dict(body())
        bad["packId"] = "poteto:0"
        pack_state = gui_onboard.fresh_choice()
        pack_state["characterId"] = "sunny"
        pack_state["_flash"] = {"attempt": 4, "phase": "verified", "packId": "sunny:old", "port": "COM76"}
        pack_choice = gui_onboard.snapshot(pack_state)
        gui_flash.reset_leases()
        log_path.write_text("", encoding="utf-8")
        os.environ["POTETOBOT_FLASH_MODE"] = "success"
        rejected = gui_flash.commit_upload(pack_state, bad)
        if rejected.get("error") != "pack id" or commands(log_path):
            fail(f"pack id {rejected}")
        if pack_state["characterId"] != "sunny" or pack_state["_flash"]["attempt"] != 4 or pack_state["_flash"]["phase"] != "verified":
            fail(f"invalid pack changed attempt data {pack_state}")
        if rejected.get("choice") != pack_choice:
            fail(f"invalid pack changed choice {rejected}")
        dry_state = gui_onboard.fresh_choice()
        dry_state["characterId"] = "sunny"
        dry_state["_flash"] = {"attempt": 5, "phase": "idle", "packId": "", "port": ""}
        dry_choice = gui_onboard.snapshot(dry_state)
        dry = gui_onboard.dry_run_upload(dry_state, True, "B1")
        if dry.get("error") != "character pack" or dry.get("openedPort") is not False:
            fail(f"invalid dry-run {dry}")
        if dry_state["characterId"] != "sunny" or dry_state["_flash"]["attempt"] != 5 or dry_state["_flash"]["phase"] != "idle":
            fail(f"invalid dry-run changed attempt data {dry_state}")
        if dry.get("choice") != dry_choice:
            fail(f"invalid dry-run changed choice {dry}")
        gui_flash.reset_leases()
        log_path.write_text("", encoding="utf-8")
        missing_state = gui_onboard.fresh_choice()
        saved_runner = os.environ["POTETOBOT_ESPTOOL_PYTHON"]
        os.environ["POTETOBOT_ESPTOOL_PYTHON"] = str(folder / "missing-esptool.exe")
        try:
            missing_run = gui_flash.commit_upload(missing_state, body())
        finally:
            os.environ["POTETOBOT_ESPTOOL_PYTHON"] = saved_runner
        if missing_run.get("error") != "tool setup" or missing_run.get("holder") != "voice" or missing_run.get("commands"):
            fail(f"missing runner {missing_run}")
        if gui_flash.lease_holder("COM77") != "voice" or "_flash" in missing_state:
            fail(f"missing runner lease {missing_state} {gui_flash.lease_holder('COM77')}")
        retried = gui_flash.commit_upload(missing_state, body())
        other_port = gui_flash.commit_upload(gui_onboard.fresh_choice(), body("COM78"))
        if retried.get("ok") is not True or retried.get("attempt") != 1 or retried.get("holder") != "voice":
            fail(f"retry after release {retried}")
        if other_port.get("ok") is not True or other_port.get("holder") != "voice" or other_port.get("port") != "COM78":
            fail(f"other port {other_port}")
        real_run = gui_flash._run

        def expire(argv, timeout):
            raise subprocess.TimeoutExpired(argv, timeout)

        gui_flash.reset_leases()
        gui_flash._run = expire
        try:
            timed = gui_flash.commit_upload(gui_onboard.fresh_choice(), body())
        finally:
            gui_flash._run = real_run
        if timed.get("error") != "flash failed" or timed.get("holder") != "voice" or gui_flash.lease_holder("COM77") != "voice":
            fail(f"timeout {timed} holder={gui_flash.lease_holder('COM77')}")
        real_job = gui_flash._job

        def boom(_state):
            raise RuntimeError("after claim")

        gui_flash.reset_leases()
        gui_flash._job = boom
        boom_state = gui_onboard.fresh_choice()
        try:
            try:
                gui_flash.commit_upload(boom_state, body())
                fail("exception after claim was swallowed")
            except RuntimeError as exc:
                if "after claim" not in str(exc):
                    raise
        finally:
            gui_flash._job = real_job
        if gui_flash.lease_holder("COM77") != "voice":
            fail(f"claim leaked {gui_flash.lease_holder('COM77')}")
        healed = gui_flash.commit_upload(boom_state, body())
        if healed.get("ok") is not True or healed.get("holder") != "voice":
            fail(f"heal after claim exception {healed}")
        if sleeper.poll() is not None:
            fail("a case killed an unrelated process")

        os.environ["POTETOBOT_FLASH_MODE"] = "success"
        gui_flash.reset_leases()
        log_path.write_text("", encoding="utf-8")
        server = gui_server.make_server(0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://{server.server_address[0]}:{server.server_address[1]}"

        def request(payload, path="/api/upload"):
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(base + path, data=data, method="POST")
            req.add_header("Content-Type", "application/json")
            req.add_header("Origin", base)
            req.add_header("X-Potetobot-Token", server.token)
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    return response.status, json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read().decode("utf-8"))

        def session_body(port):
            return {
                "port": port,
                "provider": "orca_bots",
                "botId": "Poteto",
                "chatId": "",
                "grokBotId": "",
                "sttLanguage": "ko",
            }

        hold_path = folder / "hold.txt"
        release_path = folder / "release.txt"
        os.environ["POTETOBOT_FLASH_HOLD"] = str(hold_path)
        os.environ["POTETOBOT_FLASH_RELEASE"] = str(release_path)
        try:
            status, payload = request(body())
            if status != 200 or payload.get("status") != "verified" or payload.get("deviceOpened") is not False:
                fail(f"http write {status} {payload}")
            if "-- verify OK (digest matched)" not in (payload.get("verify") or ""):
                fail(f"http verify phrase {payload.get('verify')}")
            if "Hash of data verified" not in (payload.get("write") or ""):
                fail(f"http write phrase {payload.get('write')}")
            if "COM5" in json.dumps(commands(log_path)):
                fail("http log mentioned COM5")

            os.environ["POTETOBOT_FLASH_MODE"] = "hold"
            gui_flash.reset_leases()
            log_path.write_text("", encoding="utf-8")
            server.onboard["characterId"] = "sunny"
            if hold_path.exists():
                hold_path.unlink()
            if release_path.exists():
                release_path.unlink()
            box = {}

            def first_upload():
                try:
                    box["status"], box["payload"] = request(body())
                except Exception as exc:
                    box["error"] = exc

            worker = threading.Thread(target=first_upload)
            worker.start()
            deadline = time.monotonic() + 20
            while not hold_path.exists():
                if box.get("error") is not None or ("payload" in box and not hold_path.exists()):
                    break
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.02)
            if not hold_path.exists():
                release_path.write_text("go", encoding="utf-8")
                worker.join(20)
                fail(f"first upload did not reach write_flash {box}")
            flash = dict(server.onboard.get("_flash") or {})
            choice = server.onboard.get("characterId")
            logged = commands(log_path)
            status, second = request(body())
            if status != 409 or second.get("error") != "port busy" or second.get("commands"):
                fail(f"second upload {status} {second}")
            if server.onboard.get("characterId") != choice:
                fail("second upload changed the choice")
            later = server.onboard.get("_flash") or {}
            if later.get("attempt") != flash.get("attempt") or later.get("phase") != flash.get("phase"):
                fail(f"second upload changed attempt data {flash} {later}")
            if commands(log_path) != logged:
                fail(f"second upload changed commands {commands(log_path)}")
            release_path.write_text("go", encoding="utf-8")
            worker.join(30)
            if box.get("error") is not None:
                fail(f"first upload crashed {box['error']}")
            if box.get("status") != 200 or box.get("payload", {}).get("status") != "verified":
                fail(f"first upload {box}")
            writes = [row for row in commands(log_path) if "write_flash" in row]
            if len(writes) != 1:
                fail(f"write_flash count {writes}")

            os.environ["POTETOBOT_FLASH_MODE"] = "success"
            gui_flash.reset_leases()
            gui_flash.hold("COM77", "esptool")
            server.supervisor.use_virtual = True
            spawned = []
            opens = {"n": 0}
            real_popen = subprocess.Popen
            real_open = mvp_host.open_serial

            def watch_popen(*args, **kwargs):
                spawned.append(list(args[0]) if args else list(kwargs.get("args") or []))
                return real_popen(*args, **kwargs)

            def count_open(name, kernel=None):
                opens["n"] += 1
                raise RuntimeError(f"opener {name}")

            subprocess.Popen = watch_popen
            mvp_host.open_serial = count_open
            try:
                status, busy_voice = request(session_body("COM77"), "/api/session/start")
            finally:
                subprocess.Popen = real_popen
                mvp_host.open_serial = real_open
            if status != 409 or busy_voice.get("state") != "failed" or busy_voice.get("error") != "port busy":
                fail(f"voice on leased port {status} {busy_voice}")
            if spawned or opens["n"] != 0 or server.supervisor.proc is not None:
                fail(f"leased port opened a session spawned={spawned} opens={opens['n']}")
            status, other_voice = request(session_body("COM78"), "/api/session/start")
            if status != 200 or other_voice.get("state") != "connected" or other_voice.get("opener") != "virtual":
                fail(f"other port voice {status} {other_voice}")
            if other_voice.get("error"):
                fail(f"other port voice error {other_voice}")
            stopped = server.supervisor.stop()
            if stopped.get("state") != "stopped":
                fail(f"other port stop {stopped}")
            gui_flash._release("COM77")

            gui_flash.reset_leases()
            log_path.write_text("", encoding="utf-8")
            status, owned = request(session_body("COM77"), "/api/session/start")
            if status != 200 or owned.get("state") != "connected":
                fail(f"voice handoff start {status} {owned}")
            if gui_flash.lease_holder("COM77") != "session":
                fail(f"voice did not own the port {gui_flash.lease_holder('COM77')}")
            status, handed = request(body())
            if status != 200 or handed.get("ok") is not True or handed.get("releasedVoice") is not True:
                fail(f"voice handoff upload {status} {handed}")
            if handed.get("restartedVoice") is not False or handed.get("holder") != "voice":
                fail(f"voice handoff restarted {handed}")
            if server.supervisor.status().get("state") == "connected":
                fail(f"voice stayed connected {server.supervisor.status()}")
            if not any("write_flash" in row for row in commands(log_path)):
                fail("handoff did not write")
            server.supervisor.stop()
        finally:
            if not release_path.exists():
                release_path.write_text("go", encoding="utf-8")
            try:
                server.supervisor.stop()
            except Exception:
                pass
            server.shutdown()
            server.server_close()

        os.environ.pop("POTETOBOT_ESPTOOL_PYTHON", None)
        os.environ.pop("POTETOBOT_ESPTOOL_SCRIPT", None)
        os.environ["POTETOBOT_ESPTOOL_PYTHON"] = str(folder / "missing-esptool-python.exe")
        log_path.write_text("", encoding="utf-8")
        try:
            missing_plan = gui_flash.approved_plan("poteto")
            if missing_plan.get("ok") is not True or missing_plan.get("toolError") != "tool setup":
                fail(f"missing plan {missing_plan}")
            if missing_plan.get("sha256") != poteto["sha256"] or missing_plan.get("deviceOpened") is not False:
                fail(f"missing plan changed the pack {missing_plan}")
            if missing_plan.get("deviceWriteArmed") is not False or missing_plan.get("runner") != "esptool":
                fail(f"missing tool looks armed {missing_plan}")
            missed = gui_flash.commit_upload(gui_onboard.fresh_choice(), body())
            if missed.get("error") != "tool setup" or missed.get("status") != "tool setup":
                fail(f"missing write {missed}")
            if missed.get("deviceOpened") is not False or missed.get("openedPort") is not False or commands(log_path):
                fail(f"missing tool spawned {missed} {commands(log_path)}")
        finally:
            os.environ.pop("POTETOBOT_ESPTOOL_PYTHON", None)
        prefix, runner, tool_error = gui_flash.installed_prefix()
        if prefix and (runner != "esptool" or tool_error or prefix[1:] != ["-m", "esptool"]):
            fail(f"installed tool {prefix} {runner} {tool_error}")
        if not prefix and tool_error != "tool setup":
            fail(f"absent tool {prefix} {runner} {tool_error}")
        print(f"installed esptool ready={bool(prefix)} runner={runner}")
        print("upload write ok")
        return 0
    finally:
        if sleeper.poll() is None:
            sleeper.kill()
            sleeper.wait(timeout=5)
        os.environ.pop("POTETOBOT_ESPTOOL_PYTHON", None)
        os.environ.pop("POTETOBOT_ESPTOOL_SCRIPT", None)
        os.environ.pop("POTETOBOT_FLASH_LOG", None)
        os.environ.pop("POTETOBOT_FLASH_COUNT", None)
        os.environ.pop("POTETOBOT_FLASH_MODE", None)
        os.environ.pop("POTETOBOT_FLASH_HOLD", None)
        os.environ.pop("POTETOBOT_FLASH_RELEASE", None)
        os.environ.pop("POTETOBOT_FORBID_COM5", None)
        gui_flash.reset_leases()


if __name__ == "__main__":
    raise SystemExit(main())
