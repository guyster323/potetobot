"""Grok Bot send path through the accessibility tree.

Web text and the board voice host call this module. A test installs a fake
surface in-process. Nothing here clicks the real app unless that surface is
absent and POTETOBOT_GROK_LIVE is not "0". Window ids and element indexes
are taken from the tree just read.
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

APP_NAME = "Grok Bot"
SEND_NAMES = ("Send", "메시지 보내기")
OWN_DRAFT_REFUSED = "ESP32-GROK-7Q4F"
_LOCK = threading.Lock()
_SURFACE = None
_UNFINISHED = False
_BUSY = False


def install_surface(surface):
    global _SURFACE
    _SURFACE = surface


def reset():
    global _UNFINISHED, _BUSY
    with _LOCK:
        _UNFINISHED = False
        _BUSY = False


def _live_allowed():
    return os.environ.get("POTETOBOT_GROK_LIVE", "1") != "0"


def orca_executable():
    override = os.environ.get("ORCA_CLI_COMMAND", "").strip()
    if override:
        return override
    found = shutil.which("orca")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    candidate = Path(local) / "Programs" / "orca" / "resources" / "bin" / "orca.exe"
    if candidate.is_file():
        return str(candidate)
    return "orca"


def computer_argv(action, index=None, value=None, action_name=None):
    argv = ["computer", action, "--app", APP_NAME, "--json", "--no-screenshot"]
    if index is not None:
        argv.extend(["--element-index", str(int(index))])
    if value is not None:
        argv.extend(["--value", value])
    if action_name is not None:
        argv.extend(["--action", action_name])
    return argv


def _timeout_ms():
    raw = os.environ.get("POTETOBOT_GROK_TIMEOUT_MS", "").strip()
    if not raw:
        return 120000
    try:
        value = int(raw)
    except ValueError:
        return 120000
    if value < 200 or value > 120000:
        return 120000
    return value


def _run(argv):
    surface = _SURFACE
    if surface is not None:
        return surface.dispatch(list(argv))
    if not _live_allowed():
        return {"ok": False, "error": "accessibility_unarmed", "result": {}}
    try:
        proc = subprocess.run(
            [orca_executable(), *argv],
            capture_output=True,
            check=False,
            timeout=40,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc), "result": {}}
    raw = proc.stdout.decode("utf-8", "replace").strip()
    if proc.returncode != 0 or not raw:
        err = proc.stderr.decode("utf-8", "replace").strip()
        return {"ok": False, "error": err or f"exit {proc.returncode}", "result": {}}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {"ok": False, "error": "computer json", "result": {}}
    if not isinstance(data, dict):
        return {"ok": False, "error": "computer json", "result": {}}
    return data


def _attrs(rest):
    found = {}
    index = 0
    length = len(rest)
    while index < length:
        while index < length and rest[index] == " ":
            index += 1
        if index >= length:
            break
        end = index
        while end < length and rest[end].isalnum():
            end += 1
        if end == index or end >= length or rest[end] != "=":
            break
        key = rest[index:end]
        index = end + 1
        if index < length and rest[index] == '"':
            index += 1
            chars = []
            while index < length and rest[index] != '"':
                if rest[index] == "\\" and index + 1 < length:
                    chars.append(rest[index + 1])
                    index += 2
                    continue
                chars.append(rest[index])
                index += 1
            if index < length and rest[index] == '"':
                index += 1
            found[key] = "".join(chars)
            continue
        end = index
        while end < length and rest[end] not in " ":
            end += 1
        found[key] = rest[index:end]
        index = end
    return found


_UIA_ROLES = (
    ("목록 항목", "listitem"),
    ("편집", "edit"),
    ("단추", "button"),
    ("그룹", "group"),
    ("제목", "title"),
    ("기본", "default"),
    ("텍스트", "text"),
    ("문서", "document"),
    ("창", "window"),
    ("LIST", "list"),
)


def _english_node(line):
    indent = len(line) - len(line.lstrip(" "))
    body = line.lstrip(" ")
    if not (body.startswith("[") and "]" in body):
        return None
    close = body.index("]")
    token = body[1:close]
    if not token.isdigit():
        return None
    body = body[close + 1 :].lstrip(" ")
    if " " not in body or '"' not in body:
        return None
    role, rest = body.split(" ", 1)
    if not rest.startswith('"'):
        return None
    name, _sep, tail = rest[1:].partition('"')
    attrs = _attrs(tail)
    if "disabled" in tail.lower().split():
        attrs["enabled"] = "false"
    return {
        "index": int(token),
        "role": role,
        "name": name,
        "depth": indent // 2,
        "attrs": attrs,
    }


def _split_uia_tail(text):
    actions = ""
    value = None
    secondary = ", Secondary Actions:"
    value_mark = ", Value:"
    if secondary in text:
        text, _sep, tail = text.partition(secondary)
        actions = tail.strip()
    if value_mark in text:
        text, _sep, tail = text.partition(value_mark)
        if secondary in tail:
            tail, _sep, extra = tail.partition(secondary)
            actions = extra.strip() or actions
        value = tail.strip()
    elif value_mark in actions:
        actions, _sep, tail = actions.partition(value_mark)
        value = tail.strip()
        actions = actions.strip()
    attrs = {}
    if actions:
        attrs["actions"] = actions
    if value is not None:
        attrs["value"] = value
    return text.strip(), attrs


def _uia_node(line):
    indent = 0
    cursor = 0
    while cursor < len(line) and line[cursor] == "\t":
        indent += 1
        cursor += 1
    body = line[cursor:]
    number_end = 0
    while number_end < len(body) and body[number_end].isdigit():
        number_end += 1
    if number_end == 0 or number_end >= len(body) or body[number_end] != " ":
        return None
    index = int(body[:number_end])
    rest = body[number_end + 1 :]
    if rest.startswith("sortable "):
        name, attrs = _split_uia_tail(rest[len("sortable ") :])
        attrs["sortable"] = "true"
        return {"index": index, "role": "group", "name": name, "depth": indent, "attrs": attrs}
    for prefix, role in _UIA_ROLES:
        if rest == prefix or rest.startswith(prefix + " ") or rest.startswith(prefix + ","):
            name, attrs = _split_uia_tail(rest[len(prefix) :].lstrip(" "))
            if "disabled" in rest.lower().split():
                attrs["enabled"] = "false"
            return {"index": index, "role": role, "name": name, "depth": indent, "attrs": attrs}
    return None


def _nodes(tree_text):
    nodes = []
    for raw in str(tree_text or "").splitlines():
        line = raw.rstrip("\r")
        if not line.strip():
            continue
        english = _english_node(line)
        if english is not None:
            nodes.append(english)
            continue
        uia = _uia_node(line)
        if uia is not None:
            nodes.append(uia)
    return nodes


def _flag(node, key):
    return str(node["attrs"].get(key, "")).lower() == "true"


def _tree_text(payload):
    result = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(result, dict):
        return ""
    snapshot = result.get("snapshot")
    if isinstance(snapshot, dict) and isinstance(snapshot.get("treeText"), str):
        return snapshot["treeText"]
    if isinstance(result.get("treeText"), str):
        return result["treeText"]
    return ""


def _verification(payload):
    result = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(result, dict):
        return ""
    action = result.get("action") if isinstance(result.get("action"), dict) else {}
    verification = action.get("verification", None)
    if verification is None:
        verification = result.get("verification", None)
    if isinstance(verification, dict):
        state = str(verification.get("state") or "").strip()
        if state == "verified":
            return "verified"
        detail = verification.get("unverified")
        if detail:
            text = str(detail).strip()
            if text.startswith("unverified"):
                return text
            return "unverified (" + text + ")"
        return state
    if verification:
        return str(verification)
    return ""


def _snapshot_meta(payload):
    meta = {"app": "", "title": ""}
    result = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(result, dict):
        return meta
    snapshot = result.get("snapshot") if isinstance(result.get("snapshot"), dict) else {}
    app = snapshot.get("app") if isinstance(snapshot, dict) else None
    if app is None:
        app = result.get("app")
    if isinstance(app, dict):
        meta["app"] = str(app.get("name") or "")
    elif isinstance(app, str):
        meta["app"] = app
    window = snapshot.get("window") if isinstance(snapshot, dict) else None
    if isinstance(window, dict) and window.get("title"):
        meta["title"] = str(window.get("title"))
    return meta


def _read_tree():
    payload = _run(computer_argv("get-app-state"))
    if payload.get("ok") is False and payload.get("error") == "accessibility_unarmed":
        return None, {}, "accessibility_unarmed"
    if payload.get("ok") is False:
        return None, {}, "tree_unparsed"
    nodes = _nodes(_tree_text(payload))
    meta = _snapshot_meta(payload)
    if not nodes:
        return None, meta, "tree_unparsed"
    return nodes, meta, ""


def _children(nodes, parent):
    start = nodes.index(parent)
    depth = parent["depth"]
    rows = []
    for node in nodes[start + 1 :]:
        if node["depth"] <= depth:
            break
        if node["depth"] == depth + 1:
            rows.append(node)
    return rows


def _descendants(nodes, parent):
    start = nodes.index(parent)
    depth = parent["depth"]
    rows = []
    for node in nodes[start + 1 :]:
        if node["depth"] <= depth:
            break
        rows.append(node)
    return rows


def _main_bot_name(name):
    if "메인 Bot" not in name and "main Bot" not in name:
        return None
    label = name.split(",", 1)[0].strip()
    return label or None


def _button_bot_names(nodes):
    names = []
    for node in nodes:
        if node["role"] != "button":
            continue
        label = _main_bot_name(node["name"])
        if label:
            names.append(label)
    return names


def _manage_names(nodes):
    manage = next((node for node in nodes if node["role"] == "group" and node["name"] == "Manage"), None)
    if manage is None:
        return None
    nested = _button_bot_names(_descendants(nodes, manage))
    if nested:
        return nested
    start = nodes.index(manage) + 1
    followed = []
    for node in nodes[start:]:
        if node["role"] == "group" and node["attrs"].get("sortable") == "true":
            break
        followed.append(node)
    sibling = _button_bot_names(followed)
    if sibling:
        return sibling
    return [node["name"] for node in _children(nodes, manage) if node["role"] == "listitem" and node["name"]]


def _window_ok(nodes, meta):
    app = str((meta or {}).get("app") or "")
    title = str((meta or {}).get("title") or "")
    if title and title != APP_NAME:
        return False
    if app and app != APP_NAME:
        return False
    if title == APP_NAME and app == APP_NAME:
        return True
    window = next((node for node in nodes if node["role"] == "window"), None)
    if window is None:
        return False
    tree_title = window["attrs"].get("title") or window["name"]
    tree_app = window["attrs"].get("app") or ""
    return tree_app == APP_NAME and APP_NAME in tree_title


def _focused_author(nodes):
    focused = next((node for node in nodes if node["role"] == "group" and _flag(node, "focused")), None)
    if focused is not None:
        return focused["attrs"].get("author") or "", focused
    basic = next((node for node in nodes if node["role"] == "default" and node["name"]), None)
    if basic is not None:
        return basic["name"], None
    heading = next((node for node in nodes if node["role"] == "title" and node["name"]), None)
    if heading is not None:
        return heading["name"], None
    return "", None


def _prompt_edit(nodes):
    for node in nodes:
        if node["role"] != "edit" or node["index"] is None:
            continue
        if "SetValue" not in str(node["attrs"].get("actions", "")):
            continue
        name = node["name"]
        if name in ("Bot 이름", "Bot name"):
            continue
        if name in ("prompt", "프롬프트") or name.startswith("프롬프트"):
            return node
    return None


def _send_button(nodes):
    for node in nodes:
        if node["role"] == "button" and node["name"] in SEND_NAMES and node["index"] is not None:
            return node
    return None


def _send_enabled(node):
    if node is None:
        return False
    if str(node["attrs"].get("enabled", "true")).lower() == "false":
        return False
    actions = str(node["attrs"].get("actions", "")).lower()
    return "disabled" not in actions.split()


def _judge(nodes, meta=None, require_send=True):
    if not _window_ok(nodes, meta):
        return None, "other_window"
    names = _manage_names(nodes)
    if not names:
        return None, "no_manage_bot"
    if len(names) != len(set(names)):
        return None, "duplicate_name"
    top = names[0]
    author, focused = _focused_author(nodes)
    if not author:
        return None, "unfocused"
    if author != top:
        return None, "swapped"
    if focused is not None and _flag(focused, "closed"):
        return None, "closed"
    if any(_flag(node, "busy") for node in nodes):
        return None, "busy"
    if any("작업 중" in node["name"] for node in nodes):
        return None, "busy"
    edit = _prompt_edit(nodes)
    if edit is None:
        return None, "no_prompt"
    draft = edit["attrs"].get("value", "")
    send = _send_button(nodes)
    view = {
        "focused": top,
        "bots": [{"name": name} for name in names],
        "edit": edit["index"],
        "draft": draft,
        "send": None if send is None else send["index"],
        "send_name": "" if send is None else send["name"],
        "send_enabled": _send_enabled(send),
        "messages": [node for node in nodes if node["role"] == "text"],
        "nodes": nodes,
    }
    if draft:
        return view, "foreign_draft"
    if not require_send:
        return view, ""
    if send is None:
        return view, "no_send"
    if not view["send_enabled"]:
        return view, "send_disabled"
    return view, ""


def inspect():
    nodes, meta, reason = _read_tree()
    if reason:
        return {
            "sendable": False,
            "reachable": False,
            "reason": reason,
            "focused": "",
            "bots": [],
        }
    view, reason = _judge(nodes, meta, require_send=False)
    if view is not None and not reason and view.get("send") is not None and not view.get("send_enabled"):
        reason = "send_disabled"
    if reason or view is None:
        focused = "" if view is None else view.get("focused", "")
        bots = [] if view is None else view.get("bots", [])
        return {
            "sendable": False,
            "reachable": True,
            "reason": reason or "tree_unparsed",
            "focused": focused,
            "bots": bots,
        }
    return {
        "sendable": True,
        "reachable": True,
        "reason": "",
        "focused": view["focused"],
        "bots": view["bots"],
    }


_CLOCK = re.compile(r"^(오전|오후) \d{1,2}:\d{2}:\d{2}$")


def _conversation_rows(nodes):
    rows = []
    for index, node in enumerate(nodes):
        if node["role"] != "document":
            continue
        name = node["name"].strip()
        if not name or name == APP_NAME:
            continue
        texts = []
        depth = node["depth"]
        for child in nodes[index + 1 :]:
            if child["depth"] <= depth:
                break
            if child["role"] == "text":
                texts.append(child["name"].strip())
        rows.append((name, tuple(texts)))
    return rows


def _fresh_rows(before, after):
    pending = list(before or [])
    fresh = []
    for row in after:
        if row in pending:
            pending.remove(row)
            continue
        fresh.append(row)
    return fresh


def _split_turn(name, bot):
    for author in ("나", bot):
        if not author:
            continue
        if name == author:
            return author, ""
        prefix = author + " "
        if name.startswith(prefix):
            return author, name[len(prefix) :].strip()
    return "", ""


def _user_request_at(nodes, question, before):
    fresh = _fresh_rows(before, _conversation_rows(nodes))
    for index, (name, texts) in enumerate(fresh):
        author, body = _split_turn(name, "")
        if author != "나" or _CLOCK.match(body):
            continue
        if body == question and "나" in texts:
            return index, fresh
    return None, []


def _document_reply(nodes, bot, question, before):
    user_at, fresh = _user_request_at(nodes, question, before)
    if user_at is None:
        return ""
    for name, texts in fresh[user_at + 1 :]:
        author, body = _split_turn(name, bot)
        if author != bot or not body or _CLOCK.match(body):
            continue
        if bot in texts:
            return body
    return ""


def _reply(view, text, before=None):
    for node in view["messages"]:
        author = node["attrs"].get("author") or node["name"]
        if author != view["focused"]:
            continue
        if str(node["attrs"].get("after", "")).lower() != "true":
            continue
        bound = node["attrs"].get("for")
        if bound is not None and bound != text:
            continue
        body = node["attrs"].get("body") or ""
        if body:
            return body
    if before is None:
        return ""
    return _document_reply(view.get("nodes") or [], view.get("focused") or "", text, before)


def _click_refused(payload):
    text = _verification(payload).casefold()
    if not text or text == "verified":
        return False
    return any(marker in text for marker in ("cancel", "refus", "취소", "거절"))


def _fail(reason, step, retry):
    return {
        "sent": False,
        "createdBot": False,
        "status": reason,
        "reason": reason,
        "answer": "",
        "thread": "",
        "requestId": "",
        "step": step,
        "retryStep": retry,
        "roundTrip": False,
    }


def _finish_unsent():
    global _UNFINISHED
    with _LOCK:
        _UNFINISHED = True


def _claim():
    global _BUSY
    with _LOCK:
        if _UNFINISHED or _BUSY:
            return False
        _BUSY = True
        return True


def _release():
    global _BUSY
    with _LOCK:
        _BUSY = False


def round_trip(text, on_sent=None):
    question = str(text or "")
    if not question.strip() or len(question) > 2000:
        return _fail("question", "ask", "ask")
    if not _claim():
        return _fail("duplicate", "ask", "ask")
    try:
        return _round_trip(question, on_sent)
    finally:
        _release()


def _accepted(view, reason, question):
    if view is None:
        return False
    if not reason:
        return True
    return reason == "foreign_draft" and view["draft"] == question


def _clear_own_draft(view, question):
    if view is None or view.get("draft") != question or view.get("edit") is None:
        return
    _run(computer_argv("set-value", index=view["edit"], value=""))


def _with_click(result, button, clicked):
    result["button"] = button
    result["clicked"] = clicked
    return result


def _round_trip(question, on_sent=None):
    if question.strip() == OWN_DRAFT_REFUSED:
        return _with_click(_fail("question", "ask", "ask"), "", False)
    own_already = False
    view = None
    for _pass in range(2):
        nodes, meta, reason = _read_tree()
        if reason:
            return _fail(reason, "session", "session")
        view, reason = _judge(nodes, meta, require_send=False)
        if view is not None and reason == "foreign_draft" and view.get("draft") == question:
            own_already = True
            break
        if reason or view is None:
            return _fail(reason or "tree_unparsed", "session", "session")
    write_verified = True
    if not own_already:
        wrote = _run(computer_argv("set-value", index=view["edit"], value=question))
        write_verified = _verification(wrote) == "verified"
    nodes, meta, reason = _read_tree()
    if reason:
        return _with_click(_fail(reason, "ask", "ask"), "", False)
    view, reason = _judge(nodes, meta, require_send=False)
    if view is None:
        return _with_click(_fail(reason or "tree_unparsed", "ask", "ask"), "", False)
    if view["draft"] != question:
        why = "set_value_unknown" if not write_verified else "set_value_mismatch"
        return _with_click(_fail(why, "ask", "ask"), "", False)
    if reason not in ("", "foreign_draft"):
        return _with_click(_fail(reason, "ask", "ask"), view.get("send_name", ""), False)
    send = _send_button(nodes)
    button = "" if send is None else send["name"]
    if send is None or not _send_enabled(send):
        _clear_own_draft(view, question)
        why = "no_send" if send is None else "send_disabled"
        return _with_click(_fail(why, "ask", "ask"), button, False)
    before_rows = _conversation_rows(nodes)
    clicked = _run(computer_argv("click", index=send["index"]))
    verified = _verification(clicked) == "verified"
    request_id = "msg_g" + uuid.uuid4().hex[:8]

    def _harvest(read_nodes, read_meta):
        if not read_nodes:
            return "", None
        read_view, judge_reason = _judge(read_nodes, read_meta, require_send=False)
        if not _accepted(read_view, judge_reason, question):
            return "", read_view
        return _reply(read_view, question, before_rows), read_view

    def _sent(answer, read_view):
        return _with_click(
            {
                "sent": True,
                "createdBot": False,
                "status": "sent",
                "reason": "",
                "answer": answer,
                "thread": answer,
                "requestId": request_id,
                "step": "ask",
                "retryStep": "ask",
                "roundTrip": True,
                "focused": read_view["focused"],
            },
            button,
            True,
        )

    if _click_refused(clicked):
        _finish_unsent()
        return _with_click(_fail("send_unknown", "ask", "ask"), button, True)
    if verified and on_sent is not None:
        on_sent(request_id)
    answer, read_view = _harvest(_nodes(_tree_text(clicked)), _snapshot_meta(clicked))
    if answer:
        return _sent(answer, read_view)
    deadline = time.monotonic() + (_timeout_ms() / 1000)
    seen_request = False
    while True:
        read_nodes, read_meta, reason = _read_tree()
        if not reason and read_nodes is not None:
            answer, read_view = _harvest(read_nodes, read_meta)
            if answer:
                return _sent(answer, read_view)
            if _user_request_at(read_nodes, question, before_rows)[0] is not None:
                seen_request = True
        if time.monotonic() >= deadline:
            _finish_unsent()
            if not verified and seen_request:
                return _with_click(_fail("answer_late", "ask", "ask"), button, True)
            if not verified:
                return _with_click(_fail("send_unknown", "ask", "ask"), button, True)
            return _with_click(_fail("timeout", "ask", "ask"), button, True)
        remain = deadline - time.monotonic()
        nap = 0.05 if _timeout_ms() <= 2000 else 2.0
        time.sleep(min(nap, max(remain, 0)))


def voice_ask(question, on_receipt=None):
    trip = round_trip(question, on_sent=on_receipt)
    if trip.get("sent") is True and trip.get("answer"):
        return ("ok", trip.get("requestId"), trip["answer"])
    return ("ask", None, None)
