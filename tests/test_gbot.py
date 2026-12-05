"""Grok send uses the in-process accessibility surface, not gbot."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tests"))
import grok_access
import gui_providers
import mvp_host
import support_fake_orca
from fake_surface import FakeSurface

QUESTION = "goal31 accessibility ping"
REAL_RUN = subprocess.run


def fail(message):
    raise SystemExit(message)


def guard_run(argv, *args, **kwargs):
    flat = list(argv) if isinstance(argv, (list, tuple)) else [str(argv)]
    if any(str(part) == "computer" for part in flat):
        fail(f"subprocess computer {flat}")
    return REAL_RUN(argv, *args, **kwargs)


def flags_hold(status):
    return (
        status["deepLinkSends"] is False
        and status["webhookHttp200IsAnswer"] is False
        and status["modelApiSubstitute"] is False
        and status["listApi"] is False
    )


def kinds(surface):
    return [row[1] for row in surface.calls if row[:1] == ["computer"]]


def use(scenario):
    grok_access.reset()
    surface = FakeSurface(scenario)
    grok_access.install_surface(surface)
    return surface


def main():
    os.environ["POTETOBOT_GROK_LIVE"] = "0"
    os.environ["POTETOBOT_GROK_TIMEOUT_MS"] = "400"
    subprocess.run = guard_run
    saved_path = os.environ.get("PATH", "")
    folder = Path(tempfile.mkdtemp(prefix="potetobot-goal31-gbot-"))
    log_path = folder / "gbot.jsonl"
    try:
        exe = support_fake_orca.build_launcher(folder, ROOT / "tests" / "fake_gbot.py", "gbot.exe")
        os.environ["PATH"] = str(folder) + os.pathsep + saved_path
        os.environ["POTETOBOT_GBOT_LOG"] = str(log_path)
        os.environ["POTETOBOT_GBOT_BOTS"] = json.dumps({"bots": [{"id": "ceo-1", "name": "Desk Bot"}]})
        grok_access.install_surface(None)
        grok_access.reset()
        missing = gui_providers.grok_status()
        if missing["reason"] != "accessibility_unarmed" or missing["sendable"] is not False:
            fail(f"unarmed status {missing}")
        if missing["bots"] != [] or missing["reachable"] is not False or not flags_hold(missing):
            fail(f"unarmed boundary {missing}")
        if missing["gbot"] is not False:
            fail("gbot presence became the send path")
        refused = gui_providers.grok_round_trip("ceo-1", QUESTION)
        if refused["sent"] is not False or refused["reason"] != "accessibility_unarmed":
            fail(f"unarmed trip {refused}")
        if log_path.exists() and "send" in log_path.read_text(encoding="utf-8"):
            fail("unarmed called gbot send")
        print("unarmed gbot ignored ok")

        cases = (
            ("other_window", "other_window"),
            ("foreign_draft", "foreign_draft"),
            ("busy", "busy"),
            ("send_disabled", "send_disabled"),
            ("mismatch", "set_value_mismatch"),
            ("set_unknown", "set_value_unknown"),
            ("send_unknown", "send_unknown"),
            ("other_author", "timeout"),
            ("before", "timeout"),
        )
        for scenario, reason in cases:
            surface = use(scenario)
            trip = grok_access.round_trip(QUESTION)
            if trip["sent"] is not False or trip["reason"] != reason:
                fail(f"{scenario} {trip}")
            if "type-text" in kinds(surface) or "perform-secondary-action" in kinds(surface):
                fail(f"{scenario} used the wrong action {kinds(surface)}")
            if scenario in ("other_window", "foreign_draft", "busy") and "set-value" in kinds(surface):
                fail(f"{scenario} set a value {kinds(surface)}")
            if scenario == "send_disabled":
                values = [
                    row[row.index("--value") + 1]
                    for row in surface.calls
                    if len(row) > 1 and row[1] == "set-value"
                ]
                if values != [QUESTION, ""] or "click" in kinds(surface):
                    fail(f"send_disabled did not clear only the draft {values} {kinds(surface)}")
            if scenario in ("mismatch", "set_unknown") and "click" in kinds(surface):
                fail(f"{scenario} clicked send")
            if scenario == "send_unknown" and surface.invoked != 1:
                fail(f"unknown click count {surface.invoked}")
            print(f"{scenario} ok")

        surface = use("timeout")
        first = grok_access.round_trip(QUESTION)
        if first["reason"] != "timeout" or surface.invoked != 1:
            fail(f"timeout {first} invokes {surface.invoked}")
        second = grok_access.round_trip(QUESTION)
        if second["reason"] != "duplicate" or second["sent"] is not False or surface.invoked != 1:
            fail(f"duplicate {second} invokes {surface.invoked}")
        print("duplicate send ok")

        surface = use("late")
        late = grok_access.round_trip(QUESTION)
        if late["sent"] is not True or late["answer"] != "goal31-ack":
            fail(f"late {late}")
        if "late-other" in (late["answer"] or ""):
            fail("late accepted another request")
        print("late other request ok")

        surface = use("ready")
        if log_path.exists():
            log_path.unlink()
        sent = gui_providers.grok_round_trip("not-an-address", QUESTION)
        if sent["sent"] is not True or sent["answer"] != "goal31-ack" or sent["createdBot"] is not False:
            fail(f"ready {sent}")
        if not flags_hold(sent) or sent["roundTrip"] is not True:
            fail(f"ready flags {sent}")
        order = kinds(surface)
        if order[:5] != [
            "get-app-state",
            "get-app-state",
            "set-value",
            "get-app-state",
            "click",
        ]:
            fail(f"ready order {order}")
        if surface.used_edit != surface.edit_before_set or surface.used_edit == surface.history[0]["edit"]:
            fail(f"stale edit {surface.used_edit} {surface.history[0]['edit']} {surface.edit_before_set}")
        if surface.used_send != surface.send_before_invoke:
            fail(f"stale send {surface.used_send} {surface.send_before_invoke}")
        if any("--window-id" in row or "pid:" in " ".join(row) for row in surface.calls):
            fail(f"hardcoded window {surface.calls}")
        invoke = next(row for row in surface.calls if row[1] == "click")
        if "--app" not in invoke or invoke[invoke.index("--app") + 1] != "Grok Bot":
            fail(f"app {invoke}")
        if log_path.exists():
            fail("ready called gbot")
        print("set-value invoke read-back ok")

        grok_access.reset()
        surface = FakeSurface("ready")
        grok_access.install_surface(surface)
        dest = folder / "grok-dest.json"
        dest.write_text('{"provider":"grok_bot","botId":"Desk Bot"}\n', encoding="utf-8")
        seen = []
        status, request, answer = mvp_host.ask_stream(
            ["ask-should-not-run"],
            QUESTION,
            dest,
            seen.append,
            5,
        )
        if status != "ok" or answer != "goal31-ack" or not request or seen != [request]:
            fail(f"voice {status} {request} {answer} {seen}")
        if "click" not in kinds(surface):
            fail(f"voice did not share the adapter {kinds(surface)}")
        if kinds(surface).count("click") != 1 or surface.invoked != 1:
            fail(f"voice duplicated the send {kinds(surface)}")
        print("voice shares adapter ok")

        grok_access.reset()
        waiting = FakeSurface("waiting")
        grok_access.install_surface(waiting)
        marks = []

        def on_receipt(request_id):
            marks.append((request_id, waiting.reply_reads, waiting.answer_visible, waiting.invoked))

        status, request, answer = mvp_host.ask_stream(
            ["ask-should-not-run"],
            QUESTION,
            dest,
            on_receipt,
            5,
        )
        if status != "ok" or answer != "goal31-ack" or not request or waiting.invoked != 1:
            fail(f"waiting voice {status} {request} {answer} invokes={waiting.invoked}")
        if marks != [(request, 0, False, 1)] or kinds(waiting).count("click") != 1:
            fail(f"prepare was not during the wait {marks} {kinds(waiting)}")
        print("voice prepare while waiting ok")

        grok_access.reset()
        session_surface = FakeSurface("waiting")
        grok_access.install_surface(session_surface)
        session_marks = []
        real_apply = mvp_host.apply_cue

        def watch_cue(link, utt, verb, text=None, observe=False):
            if verb == "prepare":
                session_marks.append((session_surface.reply_reads, session_surface.answer_visible, session_surface.invoked))
            return real_apply(link, utt, verb, text, observe)

        mvp_host.apply_cue = watch_cue
        link = mvp_host.InjectLink(mvp_host.retag(bytes([1, 2, 3, 4]), 8))
        try:
            ok, errors = mvp_host.run_session(
                link,
                dest,
                ["ask-should-not-run"],
                lambda _pcm: QUESTION,
                observe=False,
                ask_timeout=5,
            )
        finally:
            mvp_host.apply_cue = real_apply
        cue_text = bytes(link.sent).decode("utf-8")
        prepares = cue_text.count(" prepare")
        speaks = cue_text.count(" speak ")
        if ok != 1 or errors != 0 or prepares != 1 or speaks != 1 or " error" in cue_text:
            fail(f"session cues {ok} {errors} {cue_text!r}")
        if session_surface.invoked != 1 or session_marks != [(0, False, 1)]:
            fail(f"session prepare {session_marks} invokes={session_surface.invoked}")
        if "CUE v1 8 prepare\n" not in cue_text or "CUE v1 8 speak goal31-ack\n" not in cue_text:
            fail(f"session cue order {cue_text!r}")
        print("session loop prepare then speak ok")

        grok_access.reset()
        refused_surface = FakeSurface("send_disabled")
        grok_access.install_surface(refused_surface)
        refused = grok_access.round_trip(QUESTION)
        if refused["reason"] != "send_disabled" or refused.get("clicked") is not False or refused_surface.invoked != 0:
            fail(f"unsent refusal {refused}")
        ready_surface = FakeSurface("ready")
        grok_access.install_surface(ready_surface)
        first_ready = grok_access.round_trip(QUESTION)
        if first_ready["sent"] is not True or first_ready["answer"] != "goal31-ack" or ready_surface.invoked != 1:
            fail(f"request after unsent refusal {first_ready} invokes={ready_surface.invoked}")
        second_ready = grok_access.round_trip(QUESTION + " two")
        if second_ready["sent"] is not True or second_ready["answer"] != "goal31-ack" or ready_surface.invoked != 2:
            fail(f"second request without reset {second_ready} invokes={ready_surface.invoked}")
        print("unsent refusal then requests without reset ok")

        grok_access.reset()
        late_surface = FakeSurface("late")
        grok_access.install_surface(late_surface)
        late_trip = grok_access.round_trip(QUESTION)
        if late_trip["reason"] == "timeout" or late_trip["sent"] is not True or late_trip["answer"] != "goal31-ack":
            fail(f"late answer looked like a timeout {late_trip}")
        grok_access.reset()
        expired_surface = FakeSurface("timeout")
        grok_access.install_surface(expired_surface)
        expired = grok_access.round_trip(QUESTION)
        if expired["reason"] != "timeout" or expired_surface.invoked != 1:
            fail(f"real timeout {expired} invokes={expired_surface.invoked}")
        repeated = grok_access.round_trip(QUESTION)
        if repeated["reason"] != "duplicate" or repeated["sent"] is not False or expired_surface.invoked != 1:
            fail(f"unclear click was sent again {repeated} invokes={expired_surface.invoked}")
        print("timeout stays blocked and late answer is not timeout")
    finally:
        subprocess.run = REAL_RUN
        os.environ["PATH"] = saved_path
        os.environ.pop("POTETOBOT_GBOT_LOG", None)
        os.environ.pop("POTETOBOT_GBOT_BOTS", None)
        os.environ.pop("POTETOBOT_GROK_TIMEOUT_MS", None)
        grok_access.install_surface(None)
        grok_access.reset()
    print("accessibility ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
