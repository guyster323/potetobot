"""Korean UIA fixture. POTETOBOT_GROK_LIVE stays 0. No live window is read."""

import os
import sys
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))

os.environ["POTETOBOT_GROK_LIVE"] = "0"

import grok_access


def fail(message):
    raise SystemExit(message)


TREE = (
    "0 창 Grok Bot\n"
    "\t20 sortable Manage, Secondary Actions: Collapse\n"
    "\t\t22 LIST\n"
    "\t\t\t23 목록 항목 Desk Bot오늘 미리보기\n"
    "\t\t\t24 단추 Desk Bot, 메인 Bot\n"
    "\t\t\t25 목록 항목 Other Bot다른 미리보기\n"
    "\t\t\t26 단추 Other Bot, 메인 Bot\n"
    "\t80 기본 Desk Bot\n"
    "\t82 그룹 Desk Bot\n"
    "\t83 제목 Desk Bot\n"
    "\t239 편집 프롬프트, Secondary Actions: SetValue\n"
    "\t248 편집 Bot 이름, Value: Desk Bot, Secondary Actions: SetValue\n"
)


class FixtureSurface:
    def __init__(self, tree, app="Grok Bot", title="Grok Bot"):
        self.tree = tree
        self.app_name = app
        self.title = title
        self.calls = []
        self.prompt_value = None

    def _shown(self):
        if self.prompt_value is None:
            return self.tree
        lines = []
        for line in self.tree.splitlines():
            if "편집 프롬프트" in line:
                if ", Secondary Actions:" in line:
                    head, tail = line.split(", Secondary Actions:", 1)
                    line = f"{head}, Value: {self.prompt_value}, Secondary Actions:{tail}"
                else:
                    line = f"{line}, Value: {self.prompt_value}"
            lines.append(line)
        return "\n".join(lines) + "\n"

    def dispatch(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        action = argv[1] if len(argv) > 1 else ""
        if action == "set-value":
            self.prompt_value = argv[argv.index("--value") + 1]
        if action != "get-app-state":
            return {"ok": True, "result": {"action": {"verification": "verified"}}}
        return {
            "ok": True,
            "result": {
                "snapshot": {
                    "app": {"name": self.app_name},
                    "window": {"title": self.title},
                    "treeText": self._shown(),
                }
            },
        }


def kinds(surface):
    return [call[1] for call in surface.calls if len(call) > 1]


OWN_BEFORE = (
    "0 창 Grok Bot\n"
    "\t20 sortable Manage, Secondary Actions: Collapse\n"
    "\t\t24 단추 Me · CEO, 메인 Bot\n"
    "\t80 기본 Me · CEO\n"
    "\t100 문서 나 다른 요청\n"
    "\t\t101 텍스트 나\n"
    "\t110 문서 Me · CEO 이전 답변\n"
    "\t\t111 텍스트 Me · CEO\n"
    "\t239 편집 프롬프트, Secondary Actions: SetValue\n"
    "\t260 단추 메시지 보내기\n"
    "\t261 단추 음성 채팅 시작\n"
)

OWN_POSTED = (
    "0 창 Grok Bot\n"
    "\t20 sortable Manage, Secondary Actions: Collapse\n"
    "\t\t24 단추 Me · CEO, 메인 Bot\n"
    "\t80 기본 Me · CEO\n"
    "\t100 문서 나 다른 요청\n"
    "\t\t101 텍스트 나\n"
    "\t110 문서 Me · CEO 이전 답변\n"
    "\t\t111 텍스트 Me · CEO\n"
    "\t193 문서 나 goal31-own\n"
    "\t\t194 텍스트 나\n"
    "\t239 편집 프롬프트, Secondary Actions: SetValue\n"
)

OWN_AFTER = (
    "0 창 Grok Bot\n"
    "\t20 sortable Manage, Secondary Actions: Collapse\n"
    "\t\t24 단추 Me · CEO, 메인 Bot\n"
    "\t80 기본 Me · CEO\n"
    "\t100 문서 나 다른 요청\n"
    "\t\t101 텍스트 나\n"
    "\t110 문서 Me · CEO 이전 답변\n"
    "\t\t111 텍스트 Me · CEO\n"
    "\t193 문서 나 goal31-own\n"
    "\t\t194 텍스트 나\n"
    "\t198 문서 Me · CEO 오후 1:00:00\n"
    "\t199 문서 Me · CEO 받은 goal31-own\n"
    "\t\t200 텍스트 Me · CEO\n"
    "\t239 편집 프롬프트, Secondary Actions: SetValue\n"
)


class OwnReadSurface:
    """One unverified click. The first extra read is the user line; the next has the answer."""

    def __init__(self, mode="delayed"):
        self.mode = mode
        self.calls = []
        self.prompt = ""
        self.clicked = False
        self.post_reads = 0
        self.post_trees = []
        self.click_tree = ""

    def _shown(self, tree):
        if not self.prompt:
            return tree
        lines = []
        for line in tree.splitlines():
            if "편집 프롬프트" in line and ", Secondary Actions:" in line:
                head, tail = line.split(", Secondary Actions:", 1)
                line = f"{head}, Value: {self.prompt}, Secondary Actions:{tail}"
            lines.append(line)
        return "\n".join(lines) + "\n"

    def _pre_tree(self):
        return self._shown(OWN_BEFORE)

    def _post_tree(self):
        if self.mode == "unknown":
            return OWN_BEFORE
        if self.mode == "delayed" and self.post_reads == 0:
            return OWN_POSTED
        if self.mode in ("delayed", "cancelled"):
            return OWN_AFTER
        return OWN_POSTED

    def dispatch(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        action = argv[1] if len(argv) > 1 else ""
        if action == "set-value":
            self.prompt = argv[argv.index("--value") + 1]
            return self._payload(self._pre_tree(), "verified")
        if action == "click":
            shown = self._pre_tree()
            self.click_tree = shown
            self.clicked = True
            self.prompt = ""
            if self.mode == "cancelled":
                verification = {"state": "unverified", "unverified": "취소"}
            elif self.mode == "verified":
                verification = "verified"
            else:
                verification = {
                    "state": "unverified",
                    "unverified": "accessibility action unasserted",
                }
            return self._payload(shown, verification)
        if action == "get-app-state":
            if self.clicked:
                tree = self._post_tree()
                self.post_reads += 1
                self.post_trees.append(tree)
                return self._payload(tree, None)
            return self._payload(self._pre_tree(), None)
        return {"ok": False, "error": "unexpected_action", "result": {}}

    def _payload(self, tree, verification):
        result = {
            "snapshot": {
                "app": {"name": "Grok Bot"},
                "window": {"title": "Grok Bot"},
                "treeText": tree,
            }
        }
        if verification is not None:
            result["action"] = {"verification": verification}
        return {"ok": True, "result": result}


def main():
    grok_access.reset()
    surface = FixtureSurface(TREE)
    grok_access.install_surface(surface)
    try:
        report = grok_access.inspect()
        if report["sendable"] is not True or report["reason"] != "" or report["focused"] != "Desk Bot":
            fail(f"empty composer {report}")
        print("uia empty tree without a send button is sendable")
        if report["bots"] != [{"name": "Desk Bot"}, {"name": "Other Bot"}]:
            fail(f"glued list item used as the bot name {report['bots']}")
        trip = grok_access.round_trip("goal31-label")
        if trip["reason"] != "no_send" or trip["sent"] is not False or trip.get("clicked") is not False:
            fail(f"trip {trip}")
        values = [call[call.index("--value") + 1] for call in surface.calls if "set-value" in call]
        if values != ["goal31-label", ""] or "click" in kinds(surface):
            fail(f"empty stage left the draft {values} {kinds(surface)}")
        print("uia empty stage writes then clears when no send button appears")

        grok_access.reset()
        titled = FixtureSurface(TREE, title="Notepad")
        grok_access.install_surface(titled)
        other = grok_access.inspect()
        if other["reason"] != "other_window":
            fail(f"title {other}")
        print("uia other_window from snapshot title")

        grok_access.reset()
        busy_tree = TREE + "\t90 텍스트 작업 중\n"
        busy = FixtureSurface(busy_tree)
        grok_access.install_surface(busy)
        blocked = grok_access.round_trip("goal31-label")
        if blocked["reason"] != "busy" or "set-value" in kinds(busy):
            fail(f"busy {blocked} {kinds(busy)}")
        print("uia busy does not send")

        grok_access.reset()
        send_tree = TREE + "\t260 단추 메시지 보내기\n\t261 단추 음성 채팅 시작\n"
        sender = FixtureSurface(send_tree)
        grok_access.install_surface(sender)
        os.environ["POTETOBOT_GROK_TIMEOUT_MS"] = "200"
        sent = grok_access.round_trip("goal31-label")
        clicks = [call for call in sender.calls if "click" in call]
        if len(clicks) != 1 or clicks[0][clicks[0].index("--element-index") + 1] != "260":
            fail(f"send control was ignored {kinds(sender)} {sent}")
        if "perform-secondary-action" in kinds(sender) or any("261" in call for call in clicks):
            fail(f"voice start or invoke was used {kinds(sender)}")
        indexes = []
        for call in sender.calls:
            if "set-value" in call:
                indexes.append(call[call.index("--element-index") + 1])
        if indexes != ["239"]:
            fail(f"edit index moved {indexes}")
        print("uia send name is clicked once without Invoke")

        grok_access.reset()
        sibling = (
            "0 창 Grok Bot\n"
            "\t20 sortable Manage, Secondary Actions: Collapse\n"
            "\t21 그룹\n"
            "\t\t22 LIST\n"
            "\t\t\t24 단추 Desk Bot, 메인 Bot\n"
            "\t26 sortable Later, Secondary Actions: Collapse\n"
            "\t\t\t30 단추 Stranger, 메인 Bot\n"
            "\t80 기본 Desk Bot\n"
            "\t239 편집 프롬프트, Secondary Actions: SetValue\n"
        )
        side = FixtureSurface(sibling)
        grok_access.install_surface(side)
        report = grok_access.inspect()
        if report["bots"] != [{"name": "Desk Bot"}] or report["focused"] != "Desk Bot" or report["sendable"] is not True or report["reason"] != "":
            fail(f"sibling manage {report}")
        print("uia manage bots stay in the manage section")

        def click_rows(surface):
            return [call for call in surface.calls if "click" in call]

        def one_click(surface, trip):
            clicks = click_rows(surface)
            if len(clicks) != 1 or clicks[0][clicks[0].index("--element-index") + 1] != "260":
                fail(f"click count {kinds(surface)} {trip}")
            if any("261" in call for call in clicks) or "perform-secondary-action" in kinds(surface):
                fail(f"voice or invoke {kinds(surface)}")
            values = [call[call.index("--value") + 1] for call in surface.calls if "set-value" in call]
            if values != ["goal31-own"]:
                fail(f"draft writes {values}")

        def refusal(verification):
            return grok_access._click_refused({"result": {"action": {"verification": verification}}})

        if refusal({"state": "unverified", "unverified": "accessibility action unasserted"}):
            fail("unasserted counted as a refusal")
        if refusal("unverified (suspected noop)"):
            fail("suspected noop counted as a refusal")
        if not refusal({"state": "cancelled"}):
            fail("cancelled was not a refusal")
        if not refusal({"state": "unverified", "unverified": "거절"}):
            fail("거절 was not a refusal")
        print("uia refusal markers ignore an unasserted click")

        grok_access.reset()
        own = OwnReadSurface("delayed")
        grok_access.install_surface(own)
        os.environ["POTETOBOT_GROK_TIMEOUT_MS"] = "400"
        trip = grok_access.round_trip("goal31-own")
        one_click(own, trip)
        if trip["sent"] is not True or trip["answer"] != "받은 goal31-own" or trip["reason"] != "":
            fail(f"own read {trip}")
        if len(own.post_trees) != 2:
            fail(f"own read extra reads {len(own.post_trees)}")
        if "문서 나 goal31-own" not in own.post_trees[0] or "받은 goal31-own" in own.post_trees[0]:
            fail("first extra read was not the user line alone")
        if "받은 goal31-own" not in own.post_trees[1]:
            fail("second read missed the answer")
        if "받은 goal31-own" in own.click_tree or "문서 나 goal31-own" in own.click_tree:
            fail("click snapshot already held the new turn")
        print("uia goal31-own read reconciles without another click")

        grok_access.reset()
        posted = OwnReadSurface("posted")
        grok_access.install_surface(posted)
        late = grok_access.round_trip("goal31-own")
        one_click(posted, late)
        if late["sent"] is not False or late["reason"] != "answer_late" or late.get("clicked") is not True:
            fail(f"answer late {late}")
        if not posted.post_trees or any("받은 goal31-own" in tree for tree in posted.post_trees):
            fail("answer late saw a bot answer")
        if any("문서 나 goal31-own" not in tree for tree in posted.post_trees):
            fail("answer late lost the user line")
        again = grok_access.round_trip("goal31-own")
        if again["reason"] != "duplicate" or again["sent"] is not False or len(click_rows(posted)) != 1:
            fail(f"answer late clicked again {again}")
        print("uia posted request without an answer is answer_late")

        grok_access.reset()
        quiet = OwnReadSurface("unknown")
        grok_access.install_surface(quiet)
        unknown = grok_access.round_trip("goal31-own")
        one_click(quiet, unknown)
        if unknown["sent"] is not False or unknown["reason"] != "send_unknown":
            fail(f"send unknown {unknown}")
        if not quiet.post_trees or any("문서 나 goal31-own" in tree for tree in quiet.post_trees):
            fail("send unknown saw the request line")
        print("uia unverified click with no request line is send_unknown")

        grok_access.reset()
        checked = OwnReadSurface("verified")
        grok_access.install_surface(checked)
        expired = grok_access.round_trip("goal31-own")
        one_click(checked, expired)
        if expired["sent"] is not False or expired["reason"] != "timeout":
            fail(f"verified timeout {expired}")
        if not checked.post_trees or any("받은 goal31-own" in tree for tree in checked.post_trees):
            fail("timeout saw a bot answer")
        print("uia verified click without an answer is timeout")

        grok_access.reset()
        cancelled = OwnReadSurface("cancelled")
        grok_access.install_surface(cancelled)
        stopped = grok_access.round_trip("goal31-own")
        one_click(cancelled, stopped)
        if stopped["sent"] is not False or stopped["reason"] != "send_unknown" or stopped.get("clicked") is not True:
            fail(f"cancelled {stopped}")
        if cancelled.post_reads != 0 or "받은 goal31-own" in cancelled.click_tree:
            fail(f"cancelled kept reading {cancelled.post_reads}")
        again = grok_access.round_trip("goal31-own")
        if again["reason"] != "duplicate" or len(click_rows(cancelled)) != 1:
            fail(f"cancelled clicked again {again}")
        print("uia cancelled click does not read or click again")
        print("grok uia parser ok")
    finally:
        grok_access.install_surface(None)
        grok_access.reset()
        os.environ["POTETOBOT_GROK_LIVE"] = "0"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
