"""Confirmed write of one approved character image.

The dry-run stays in gui_onboard. A normal Web write runs when the caller
sets action to write, confirm to true, and the port matches the approved
pack. Tests inject a fake esptool and do not open a device. A missing
installed esptool path is a tool setup error and starts no process. This
module never kills a process it does not own.
"""

import os
import re
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

import gui_onboard

from gui_packs import APP_LIMIT, read_approved

APP_OFFSET = "0x10000"
CHIP = "esp32s3"
PORT_RE = re.compile(r"^COM([1-9][0-9]{0,2})$")

_LEASES = {}
_LOCK = threading.Lock()


def reset_leases():
    with _LOCK:
        _LEASES.clear()


def hold(port, owner):
    with _LOCK:
        _LEASES[port] = owner


def lease_holder(port):
    with _LOCK:
        return _LEASES.get(port, "voice")


def _release(port):
    with _LOCK:
        if _LEASES.get(port) == "esptool":
            _LEASES[port] = "voice"


def voice_reserve(port):
    """Take a voice-owned port for a session. Empty means this caller owns it."""
    with _LOCK:
        owner = _LEASES.get(port, "voice")
        if owner != "voice":
            return owner
        _LEASES[port] = "session"
        return ""


def voice_release(port):
    """Return a session lease to voice. An esptool lease stays until its own finally."""
    if not port:
        return
    with _LOCK:
        if _LEASES.get(port) == "session":
            _LEASES[port] = "voice"


def _claim(port):
    """Take a voice-owned port for esptool. Attempt phase is not ownership."""
    with _LOCK:
        owner = _LEASES.get(port, "voice")
        if owner != "voice":
            return owner
        _LEASES[port] = "esptool"
        return ""


def _claim_upload(port, supervisor, result):
    """Claim esptool. A connected same-port session is stopped before the second claim."""
    blocker = _claim(port)
    if blocker != "session" or supervisor is None:
        return blocker
    current = supervisor.status()
    if current.get("state") == "connected" and current.get("port") == port:
        supervisor.stop()
        result["releasedVoice"] = True
        return _claim(port)
    return blocker


@lru_cache(maxsize=8)
def _has_esptool(python):
    try:
        check = subprocess.run(
            [str(python), "-c", "import esptool"],
            capture_output=True, check=False, timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return check.returncode == 0


def installed_prefix():
    """Use the configured or installed ESP-IDF Python without probing a port."""
    exe = os.environ.get("POTETOBOT_ESPTOOL_PYTHON", "").strip()
    script = os.environ.get("POTETOBOT_ESPTOOL_SCRIPT", "").strip()
    if script:
        if exe and Path(exe).is_file() and Path(script).is_file():
            return [exe, script], "injected", ""
        return [], "injected", "tool setup"

    active = os.environ.get("IDF_PYTHON_ENV_PATH", "").strip()
    if exe:
        candidates = [Path(exe)]
    elif active:
        candidates = [Path(active) / "Scripts" / "python.exe"]
    else:
        tools = Path(os.environ.get("IDF_TOOLS_PATH") or Path.home() / ".espressif")
        installed = sorted((tools / "python_env").glob("idf5.5_py*/Scripts/python.exe"), reverse=True)
        candidates = [Path(sys.executable), *installed]
    for python in candidates:
        if python.is_file() and _has_esptool(python):
            return [str(python), "-m", "esptool"], "esptool", ""
    return [], "esptool", "tool setup"


def device_will_open(runner, tool_error):
    return runner == "esptool" and tool_error == ""


def _job(state):
    job = state.get("_flash")
    if not isinstance(job, dict):
        job = {"attempt": 0, "phase": "idle", "packId": "", "port": ""}
        state["_flash"] = job
    return job


def _blank(state, status):
    return {
        "ok": False,
        "step": "upload",
        "retryStep": "upload",
        "error": status,
        "status": status,
        "openedPort": False,
        "deviceOpened": False,
        "dryRun": False,
        "virtual": False,
        "branch": "write",
        "verified": False,
        "killed": [],
        "restartedVoice": False,
        "releasedVoice": False,
        "holder": "voice",
        "runner": installed_prefix()[1],
        "toolError": installed_prefix()[2],
        "choice": gui_onboard.snapshot(state),
        "commands": [],
    }


def clean_port(value):
    port = str(value or "").strip()
    if not PORT_RE.fullmatch(port):
        raise ValueError("port")
    if os.environ.get("POTETOBOT_FORBID_COM5") == "1" and port.upper() == "COM5":
        raise ValueError("port refused")
    return port


def _tool_fields(prefix, runner, tool_error):
    return {
        "runner": runner,
        "esptool": prefix,
        "toolError": tool_error,
        "deviceWriteArmed": device_will_open(runner, tool_error),
        "deviceOpened": False,
    }


def approved_plan(character):
    prefix, runner, tool_error = installed_prefix()
    tool = _tool_fields(prefix, runner, tool_error)
    image = read_approved(character)
    if "error" in image:
        return {"ok": False, "character": character, "uploadable": False, **image, **tool}
    return {
        "ok": True,
        "character": character,
        "packId": character + ":" + image["sha256"],
        "bound": APP_LIMIT,
        "ptr1": character,
        "chip": CHIP,
        "offset": APP_OFFSET,
        "uploadable": True,
        **image,
        **tool,
    }


def _run(argv, timeout):
    proc = subprocess.run(argv, capture_output=True, check=False, timeout=timeout)
    text = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
    return proc.returncode, text


def _chip(text):
    for line in text.splitlines():
        low = line.lower()
        if "chip is" in low or "chip type" in low or "detecting chip type" in low:
            if "esp32-s3" in low:
                return "ESP32-S3"
            if "esp" in low:
                return "other"
    return ""


def _busy(code, text):
    if code == 0:
        return False
    low = text.lower()
    return any(phrase in low for phrase in ("could not open", "access is denied", "port is busy", "resource busy"))


def _command_ok(kind, text):
    """Success lines are per esptool command. A write hash is not a verify digest."""
    if kind == "write":
        return "Hash of data verified" in text
    if kind == "verify":
        return "-- verify OK (digest matched)" in text
    return False


def _argv(prefix, port, *tail):
    return [*prefix, "--chip", CHIP, "-p", port, *tail]


def commit_upload(state, body, supervisor=None):
    result = _blank(state, "confirm required")
    if body.get("confirm") is not True:
        return result
    if body.get("action") != "write":
        result["error"] = "action"
        result["status"] = "action"
        return result
    try:
        port = clean_port(body.get("port"))
        match = clean_port(body.get("matchPort"))
    except ValueError as exc:
        result["error"] = str(exc)
        result["status"] = str(exc)
        return result
    if port != match:
        result["error"] = "port mismatch"
        result["status"] = "port mismatch"
        result["port"] = port
        return result
    character = str(body.get("characterId") or "").strip()
    plan = approved_plan(character)
    result["runner"] = plan.get("runner", result["runner"])
    result["port"] = port
    result["character"] = character
    if plan.get("ok") is not True:
        result["error"] = plan.get("error") or "character pack"
        result["status"] = result["error"]
        return result
    pack_id = str(body.get("packId") or "")
    digest = str(body.get("sha256") or "")
    if pack_id != plan["packId"] or digest != plan["sha256"]:
        result["error"] = "pack id"
        result["status"] = "pack id"
        result["packId"] = plan["packId"]
        return result
    if plan.get("toolError"):
        result["error"] = "tool setup"
        result["status"] = "tool setup"
        result["toolError"] = "tool setup"
        result["deviceOpened"] = False
        result["openedPort"] = False
        return result
    result.update({
        "packId": plan["packId"],
        "sha256": plan["sha256"],
        "bytes": plan["bytes"],
        "bound": plan["bound"],
        "path": plan["path"],
        "ptr1": plan["ptr1"],
        "chip": "",
        "offset": plan["offset"],
        "expressions": plan["expressions"],
    })
    blocker = _claim_upload(port, supervisor, result)
    if blocker:
        result["error"] = "port busy"
        result["status"] = "port busy"
        result["holder"] = blocker
        return result
    job = None
    try:
        state["characterId"] = character
        result["choice"] = gui_onboard.snapshot(state)
        job = _job(state)
        job["phase"] = "writing"
        job["port"] = port
        job["packId"] = plan["packId"]
        job["attempt"] = int(job.get("attempt") or 0) + 1
        result["attempt"] = job["attempt"]
        prefix = plan["esptool"]
        runner = plan["runner"]
        timeout = 180 if runner == "esptool" else 30
        image = plan["absolute"]
        probe = _argv(prefix, port, "chip_id")
        write = _argv(
            prefix, port, "-b", "460800", "--before", "default_reset", "--after", "no_reset",
            "write_flash", "--flash_mode", "dio", "--flash_size", "16MB", "--flash_freq", "80m",
            APP_OFFSET, image,
        )
        verify = _argv(prefix, port, "verify_flash", "--diff", "yes", APP_OFFSET, image)
        if supervisor is not None and result.get("releasedVoice") is not True:
            current = supervisor.status()
            if current.get("state") == "connected" and current.get("port") == port:
                supervisor.stop()
                result["releasedVoice"] = True
        result["deviceOpened"] = runner == "esptool"
        result["openedPort"] = result["deviceOpened"]

        def fail_run(status):
            result["error"] = status
            result["status"] = status
            job["phase"] = "failed"

        try:
            code, text = _run(probe, timeout)
        except subprocess.TimeoutExpired:
            fail_run("flash failed")
            return result
        except FileNotFoundError:
            fail_run("flash failed")
            return result
        result["commands"].append(probe)
        result["probe"] = text.strip()
        if _busy(code, text):
            fail_run("port busy")
            return result
        chip = _chip(text)
        result["chip"] = chip
        if code != 0 or chip != "ESP32-S3":
            fail_run("wrong device" if chip and chip != "ESP32-S3" else "flash failed")
            return result
        try:
            code, text = _run(write, timeout)
        except subprocess.TimeoutExpired:
            fail_run("flash failed")
            return result
        except FileNotFoundError:
            fail_run("flash failed")
            return result
        result["commands"].append(write)
        result["write"] = text.strip()
        if _busy(code, text):
            fail_run("port busy")
            return result
        if code != 0:
            fail_run("flash failed")
            return result
        if not _command_ok("write", text):
            fail_run("checksum")
            return result
        try:
            code, text = _run(verify, timeout)
        except subprocess.TimeoutExpired:
            fail_run("checksum")
            return result
        except FileNotFoundError:
            fail_run("flash failed")
            return result
        result["commands"].append(verify)
        result["verify"] = text.strip()
        if code != 0 or not _command_ok("verify", text):
            fail_run("checksum")
            return result
        job["phase"] = "verified"
        result["ok"] = True
        result["verified"] = True
        result["error"] = ""
        result["status"] = "verified"
        return result
    except subprocess.TimeoutExpired:
        result["error"] = "flash failed"
        result["status"] = "flash failed"
        if job is not None:
            job["phase"] = "failed"
        return result
    except FileNotFoundError:
        result["error"] = "flash failed"
        result["status"] = "flash failed"
        if job is not None:
            job["phase"] = "failed"
        return result
    finally:
        _release(port)
        result["holder"] = lease_holder(port)
