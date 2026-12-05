"""In-process accessibility surface. It never calls orca computer."""


def _line(depth, index, role, name, attrs):
    parts = [f'{"  " * depth}[{index}] {role} "{name}"']
    for key, value in attrs:
        if isinstance(value, bool):
            parts.append(f"{key}={'true' if value else 'false'}")
        else:
            text = str(value).replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'{key}="{text}"')
    return " ".join(parts)


class FakeSurface:
    def __init__(self, scenario="ready", first_failure="", first_reads=0):
        self.scenario = scenario
        self.first_failure = first_failure
        self.first_reads = first_reads
        self.calls = []
        self.reads = 0
        self.reply_reads = 0
        self.draft = ""
        self.sent_text = ""
        self.invoked = 0
        self.edit_index = None
        self.send_index = None
        self.history = []
        self.used_edit = None
        self.edit_before_set = None
        self.used_send = None
        self.send_before_invoke = None
        self.answer_visible = False

    def _mode(self):
        if self.first_failure and self.reads <= self.first_reads:
            return self.first_failure
        return self.scenario

    def _envelope(self, tree, verification="verified"):
        result = {"app": "Grok Bot", "snapshot": {"treeText": tree}}
        if verification is not None:
            result["action"] = {"verification": verification}
        return {"ok": True, "result": result}

    def _tree(self):
        mode = self._mode()
        self.answer_visible = False
        base = 100 + (self.reads * 10)
        self.edit_index = base + 6
        self.send_index = base + 7
        self.history.append({"read": self.reads, "edit": self.edit_index, "send": self.send_index, "mode": mode})
        app = "Notepad" if mode == "other_window" else "Grok Bot"
        title = app
        lines = [
            _line(0, base, "window", title, (("title", title), ("app", app))),
            _line(1, base + 1, "group", "Manage", ()),
            _line(2, base + 2, "listitem", "Desk Bot", ()),
            _line(2, base + 3, "listitem", "Other Bot", ()),
            _line(
                1,
                base + 4,
                "group",
                "conversation",
                (("focused", True), ("author", "Desk Bot"), ("closed", False)),
            ),
        ]
        if self.sent_text:
            lines.append(
                _line(
                    2,
                    base + 5,
                    "text",
                    "user",
                    (("author", "user"), ("after", True), ("for", self.sent_text), ("body", self.sent_text)),
                )
            )
        lines.append(
            _line(
                2,
                base + 8,
                "text",
                "Desk Bot",
                (("author", "Desk Bot"), ("after", False), ("for", self.sent_text), ("body", "too-early")),
            )
        )
        if self.invoked and mode == "late" and self.reply_reads == 1:
            lines.append(
                _line(
                    2,
                    base + 9,
                    "text",
                    "Desk Bot",
                    (("author", "Desk Bot"), ("after", True), ("for", "other-question"), ("body", "late-other")),
                )
            )
        elif self.invoked and mode == "late":
            lines.append(self._answer(base + 9))
        elif self.invoked and mode == "other_author":
            lines.append(
                _line(
                    2,
                    base + 9,
                    "text",
                    "Stranger",
                    (("author", "Stranger"), ("after", True), ("for", self.sent_text), ("body", "stranger-says")),
                )
            )
        elif self.invoked and mode == "waiting":
            if self.reply_reads >= 1:
                lines.append(self._answer(base + 9))
                self.answer_visible = True
        elif self.invoked and mode == "ready":
            lines.append(self._answer(base + 9))
            self.answer_visible = True
        value = "foreign draft" if mode == "foreign_draft" else self.draft
        lines.append(
            _line(
                1,
                self.edit_index,
                "edit",
                "prompt",
                (("value", value), ("actions", "SetValue")),
            )
        )
        enabled = mode != "send_disabled"
        lines.append(
            _line(
                1,
                self.send_index,
                "button",
                "Send",
                (("enabled", enabled), ("actions", "Invoke")),
            )
        )
        lines.append(_line(1, base + 11, "status", "session", (("busy", mode == "busy"),)))
        return "\n".join(lines) + "\n"

    def _answer(self, index):
        return _line(
            2,
            index,
            "text",
            "Desk Bot",
            (("author", "Desk Bot"), ("after", True), ("for", self.sent_text), ("body", "goal31-ack")),
        )

    def _arg(self, argv, flag):
        position = argv.index(flag)
        return argv[position + 1]

    def dispatch(self, argv):
        argv = list(argv)
        self.calls.append(argv)
        if len(argv) < 2 or argv[0] != "computer":
            return {"ok": False, "error": "unexpected_action", "result": {}}
        kind = argv[1]
        if kind in ("type-text", "press-key", "hotkey", "paste-text"):
            return {"ok": False, "error": "unexpected_action", "result": {}}
        if kind == "click":
            index = int(self._arg(argv, "--element-index"))
            self.used_send = index
            self.send_before_invoke = self.send_index
            if index != self.send_index:
                return self._envelope(self._tree(), verification="unverified (suspected noop)")
            self.invoked += 1
            if self._mode() == "send_unknown":
                return self._envelope(self._tree(), verification=None)
            self.draft = ""
            return self._envelope(self._tree(), verification="verified")
        if kind == "get-app-state":
            self.reads += 1
            if self.invoked:
                self.reply_reads += 1
            return self._envelope(self._tree())
        if kind == "set-value":
            index = int(self._arg(argv, "--element-index"))
            value = self._arg(argv, "--value")
            self.used_edit = index
            self.edit_before_set = self.edit_index
            if index != self.edit_index:
                return self._envelope(self._tree(), verification="unverified (text mismatch)")
            if self._mode() == "set_unknown":
                return self._envelope(self._tree(), verification=None)
            self.sent_text = value
            self.draft = "OTHER-DRAFT" if self._mode() == "mismatch" else value
            return self._envelope(self._tree(), verification="verified")
        if kind == "perform-secondary-action":
            index = int(self._arg(argv, "--element-index"))
            action = self._arg(argv, "--action")
            self.used_send = index
            self.send_before_invoke = self.send_index
            if action != "Invoke" or index != self.send_index:
                return self._envelope(self._tree(), verification="unverified (suspected noop)")
            self.invoked += 1
            if self._mode() == "send_unknown":
                return self._envelope(self._tree(), verification=None)
            self.draft = ""
            return self._envelope(self._tree(), verification="verified")
        return {"ok": False, "error": "unexpected_action", "result": {}}
