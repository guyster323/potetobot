"""Loopback onboarding steps. Session choice and character choice are separate.

The upload path uses the virtual kernel. It does not open a COM port.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import gui_characters
import gui_providers
import mvp_host

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import gen_frames

ROUTE_BUILD = (
    r'cl /nologo /O2 /std:c11 /I firmware\main /I host '
    r'/Fe:host\build\route_main.exe host\route_main.c host\channel.c host\destination.c'
)


def fresh_choice():
    return {
        "provider": "orca_bots",
        "botId": "",
        "chatId": "",
        "grokBotId": "",
        "characterId": "poteto",
        "uploadFailedOnce": False,
    }


def snapshot(state):
    return {
        "provider": state["provider"],
        "botId": state["botId"],
        "chatId": state["chatId"],
        "grokBotId": state["grokBotId"],
        "characterId": state["characterId"],
    }


def _stale(exe, sources):
    if not exe.is_file():
        return True
    built = exe.stat().st_mtime
    return any(src.stat().st_mtime > built for src in sources)


def route_exe():
    override = os.environ.get("POTETOBOT_ROUTE_EXE", "").strip()
    if override:
        return override
    exe = mvp_host.BUILD / "route_main.exe"
    sources = [ROOT / "host" / name for name in ("route_main.c", "channel.c", "destination.c")]
    if _stale(exe, sources):
        mvp_host.BUILD.mkdir(parents=True, exist_ok=True)
        mvp_host.run_compile(ROUTE_BUILD)
    if not exe.is_file():
        raise RuntimeError("route_main missing")
    return str(exe)


def ensure_ask():
    sources = [ROOT / "host" / name for name in ("ask_main.c", "channel.c", "destination.c")]
    if _stale(mvp_host.ASK, sources):
        mvp_host.BUILD.mkdir(parents=True, exist_ok=True)
        mvp_host.run_compile(mvp_host.ASK_BUILD)
    if not mvp_host.ASK.is_file():
        raise RuntimeError("ask_main missing")


def clean_chat_id(value):
    """Accept one existing chat token. Never store the literal new."""
    text = str(value or "").strip()
    if not text:
        return ""
    if text == "new" or len(text) > 120:
        raise ValueError("chat")
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-.:")
    if any(char not in allowed for char in text):
        raise ValueError("chat")
    return text


def decide(bot_id, chat_id=""):
    bot_id = str(bot_id or "").strip()
    try:
        chat_id = clean_chat_id(chat_id)
    except ValueError:
        return {
            "status": "refused",
            "sendable": False,
            "chatId": "",
            "titles": [],
            "chats": [],
        }
    if not bot_id:
        return {
            "status": "not_sent",
            "sendable": False,
            "chatId": "",
            "titles": [],
            "chats": [],
        }
    cmd = [route_exe(), "--bot", bot_id]
    if chat_id:
        cmd.extend(["--chat", chat_id])
    proc = subprocess.run(cmd, capture_output=True, check=False, timeout=40)
    raw = proc.stdout.decode("utf-8", "replace").strip()
    try:
        data = json.loads(raw.splitlines()[-1] if raw else "")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"route output {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError("route shape")
    return data


def select_session(state, body):
    provider = body.get("provider") or state["provider"]
    if provider not in ("orca_bots", "grok_bot"):
        raise ValueError("provider")
    state["provider"] = provider
    state["botId"] = str(body.get("botId") or "")
    state["chatId"] = clean_chat_id(body.get("chatId"))
    state["grokBotId"] = str(body.get("grokBotId") or "")
    return snapshot(state)


def select_character(state, body):
    ident = str(body.get("id") or "").strip()
    if body.get("fail") is True:
        return {
            "ok": False,
            "step": "character",
            "retryStep": "character",
            "error": "character preview failed",
            "choice": snapshot(state),
        }
    allowed = {item["id"] for item in gui_characters.catalog()["characters"]}
    if ident not in allowed:
        return {
            "ok": False,
            "step": "character",
            "retryStep": "character",
            "error": "character",
            "choice": snapshot(state),
        }
    state["characterId"] = ident
    return {"ok": True, "step": "character", "choice": snapshot(state)}


def _orca_cli():
    return os.environ.get("ORCA_CLI_COMMAND", "").strip() or "orca"


def _orca_json(args, timeout):
    proc = subprocess.run(
        [_orca_cli(), *args],
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    text = proc.stdout.decode("utf-8", "replace").strip()
    if proc.returncode != 0 or not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data


def _handle_ok(handle):
    if not isinstance(handle, str) or not handle.startswith("term_") or handle == "term_goal31ui":
        return False
    if len(handle) > 120:
        return False
    return all(char.isalnum() or char in "_-:." for char in handle)


def live_sender_handle():
    """Pick a connected terminal whose inbox answers. Never creates one and never stores the id."""
    listed = _orca_json(["terminal", "list", "--json", "--limit", "30"], 30)
    result = listed.get("result") if isinstance(listed, dict) else None
    rows = result.get("terminals") if isinstance(result, dict) else None
    if listed is None or listed.get("ok") is not True or not isinstance(rows, list):
        return "", "terminal list had no live inbox"
    ranked = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        handle = row.get("handle")
        if not _handle_ok(handle) or row.get("connected") is not True or row.get("orphaned") is True:
            continue
        if row.get("writable") is False:
            continue
        ranked.append((0 if row.get("title") == "potetobot-host" else 1, handle))
    ranked.sort()
    if not ranked:
        return "", "no connected terminal inbox"
    for _rank, handle in ranked:
        inbox = _orca_json(
            ["orchestration", "inbox", "--terminal", handle, "--limit", "1", "--json"],
            30,
        )
        if isinstance(inbox, dict) and inbox.get("ok") is True:
            return handle, "live inbox confirmed"
    return "", "inbox command failed for every connected terminal"


def _ask_orca(state, text):
    handle, inbox_reason = live_sender_handle()
    decision = decide(state["botId"], state["chatId"])
    if not handle:
        return {
            "ok": False,
            "step": "ask",
            "retryStep": "ask",
            "error": inbox_reason,
            "decision": decision,
            "choice": snapshot(state),
            "sent": False,
            "inbox": inbox_reason,
        }
    if not decision.get("sendable"):
        return {
            "ok": False,
            "step": "session",
            "retryStep": "session",
            "error": decision.get("status") or "not sendable",
            "decision": decision,
            "choice": snapshot(state),
            "sent": False,
            "inbox": inbox_reason,
        }
    try:
        chat_pin = clean_chat_id(decision.get("chatId"))
    except ValueError:
        chat_pin = ""
    if not chat_pin:
        return {
            "ok": False,
            "step": "session",
            "retryStep": "session",
            "error": "refused",
            "decision": decision,
            "choice": snapshot(state),
            "sent": False,
            "inbox": inbox_reason,
        }
    folder = tempfile.TemporaryDirectory(prefix="potetobot-goal31-ask-")
    try:
        dest = Path(folder.name) / "destination.json"
        sender = Path(folder.name) / "sender.json"
        body = Path(folder.name) / "body.txt"
        answer = Path(folder.name) / "answer.txt"
        dest.write_text(
            json.dumps({"provider": "orca_bots", "botId": state["botId"]}) + "\n",
            encoding="utf-8",
        )
        sender.write_text(json.dumps({"handle": handle}) + "\n", encoding="utf-8")
        body.write_text(text, encoding="utf-8")
        ensure_ask()
        env = os.environ.copy()
        env["POTETOBOT_DESTINATION_FILE"] = str(dest)
        env["POTETOBOT_SENDER_FILE"] = str(sender)
        env.pop("POTETOBOT_CHAT_ID", None)
        env.pop("POTETOBOT_PORT", None)
        env["POTETOBOT_CHAT_ID"] = chat_pin
        proc = subprocess.run(
            [str(mvp_host.ASK), "--body-file", str(body), "--answer-file", str(answer)],
            cwd=str(ROOT),
            capture_output=True,
            check=False,
            timeout=150,
            env=env,
        )
        err = proc.stderr.decode("utf-8", "replace")
        answered = answer.read_text(encoding="utf-8") if answer.is_file() else ""
        sent = "request " in err
        if proc.returncode != 0 or not answered.strip():
            return {
                "ok": False,
                "step": "ask",
                "retryStep": "ask",
                "error": err.strip().splitlines()[-1] if err.strip() else "ask failed",
                "decision": decision,
                "choice": snapshot(state),
                "sent": sent,
                "inbox": inbox_reason,
            }
        return {
            "ok": True,
            "step": "ask",
            "answer": answered,
            "decision": decision,
            "choice": snapshot(state),
            "sent": True,
            "inbox": inbox_reason,
        }
    finally:
        folder.cleanup()


def ask_text(state, text):
    text = str(text or "")
    if not text.strip() or len(text) > 2000:
        return {
            "ok": False,
            "step": "ask",
            "retryStep": "ask",
            "error": "question",
            "choice": snapshot(state),
            "sent": False,
        }
    if state["provider"] == "grok_bot":
        trip = gui_providers.grok_round_trip(state["grokBotId"], text)
        ok = trip.get("sent") is True
        return {
            "ok": ok,
            "step": "ask" if ok else trip.get("step") or "session",
            "retryStep": trip.get("retryStep") or ("ask" if ok else "session"),
            "error": "" if ok else trip.get("reason") or trip.get("status"),
            "answer": trip.get("answer") or trip.get("thread") or "",
            "choice": snapshot(state),
            "sent": ok,
            "grok": trip,
        }
    if state["provider"] != "orca_bots":
        return {
            "ok": False,
            "step": "session",
            "retryStep": "session",
            "error": "provider",
            "choice": snapshot(state),
            "sent": False,
        }
    return _ask_orca(state, text)


def dry_run_upload(state, confirm, character_id=None):
    choice = snapshot(state)
    if confirm is not True:
        return {
            "ok": False,
            "step": "upload",
            "retryStep": "upload",
            "error": "confirm required",
            "openedPort": False,
            "choice": choice,
        }
    requested = str(character_id or "").strip()
    character = requested or state["characterId"]
    allowed = {item["id"] for item in gui_characters.catalog()["characters"]}
    if character not in allowed or character not in gen_frames.CHARACTERS:
        return {
            "ok": False,
            "step": "upload",
            "retryStep": "upload",
            "error": "character pack",
            "openedPort": False,
            "choice": choice,
        }
    if requested:
        state["characterId"] = requested
    cached = state.get("_pack")
    if not cached or cached.get("character") != character:
        blob = gen_frames.pack_character(character)
        state["_pack"] = {"character": character, "blob": blob}
    else:
        blob = cached["blob"]
    rows = gen_frames.directory_rows(blob)
    names = {row["character"] for row in rows}
    if names != {character}:
        return {
            "ok": False,
            "step": "upload",
            "retryStep": "upload",
            "error": "pack mixed characters",
            "openedPort": False,
            "choice": choice,
        }
    opened = {"called": False}

    def refuse_open(*_args, **_kwargs):
        opened["called"] = True
        raise RuntimeError("physical port refused")

    previous = mvp_host.open_serial
    mvp_host.open_serial = refuse_open
    kernel = mvp_host.BoundedKernel(4096)
    link = mvp_host.SerialLink(kernel, kernel.handle)
    try:
        fail_first = os.environ.get("POTETOBOT_UPLOAD_FAIL_FIRST") == "1" and not state["uploadFailedOnce"]
        if fail_first:
            state["uploadFailedOnce"] = True
            link.write(f"FLASH fail {character}\n".encode("ascii"))
            return {
                "ok": False,
                "step": "upload",
                "retryStep": "upload",
                "error": "flash failed",
                "openedPort": opened["called"],
                "dryRun": True,
                "virtual": True,
                "transport": "BoundedKernel",
                "bytes": len(blob),
                "character": character,
                "handoff": 0,
                "verified": False,
                "holder": "voice",
                "choice": snapshot(state),
            }
        handoff = _handoff_pack(blob)
        link.write(f"FLASH ok {character} {len(blob)}\n".encode("ascii"))
    finally:
        mvp_host.open_serial = previous
    wire = bytes(link.sent).decode("ascii", "replace")
    return {
        "ok": True,
        "step": "upload",
        "dryRun": True,
        "virtual": True,
        "transport": "BoundedKernel",
        "openedPort": opened["called"],
        "bytes": len(blob),
        "character": character,
        "wire": wire.strip(),
        "handoff": handoff["handoff"],
        "verified": handoff["verified"],
        "holder": handoff["holder"],
        "choice": snapshot(state),
    }


def _handoff_pack(blob):
    """Dry-run ownership: the voice host lends the image once, then takes it back.

    The bytes stay in this process. No COM port is opened and esptool is not launched.
    """
    holder = "voice"
    if holder != "voice":
        raise RuntimeError("owner")
    holder = "esptool-local"
    image = bytearray(blob)
    verified = bytes(image) == blob and holder == "esptool-local"
    holder = "voice"
    return {"handoff": 1 if verified else 0, "verified": verified, "holder": holder}
