"""Speak ends with one tagged idle after one speaking loop.

The clock is fake. Nothing here sleeps for the loop, opens a COM port,
or binds 127.0.0.1:8765.
"""

import inspect
import subprocess
import sys
import tempfile
from pathlib import Path

HOST = Path(__file__).resolve().parent
sys.path.insert(0, str(HOST))

import gui_session
import mvp_host


def fail(message):
    raise SystemExit(message)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class ReleaseClock:
    """First read stays put. After release, the next read jumps one loop."""

    def __init__(self, cycle):
        self.cycle = cycle
        self.now = 0.0
        self.release = False

    def __call__(self):
        value = self.now
        if self.release:
            self.now = self.cycle
        return value


def aud(utt, pcm):
    hex_text = pcm.hex()
    length = len(pcm)
    return (
        f"AUD v1 {utt} 0 {length} {hex_text}\n"
        f"AUD v1 {utt} end {length} 1\n"
    ).encode("ascii")


def cues(link):
    return bytes(link.sent).decode("utf-8")


def write_stub(folder):
    path = Path(folder) / "stub_ask.py"
    path.write_text(
        "import sys\n"
        "args = sys.argv\n"
        "answer = args[args.index('--answer-file') + 1]\n"
        "sys.stderr.buffer.write(b'request msg_idle\\n')\n"
        "sys.stderr.buffer.flush()\n"
        "open(answer, 'wb').write('서울'.encode('utf-8'))\n",
        encoding="utf-8",
    )
    dest = Path(folder) / "dest.json"
    dest.write_text('{"provider":"orca_bots","botId":"Poteto"}\n', encoding="utf-8")
    return path, dest


def check_cycle():
    frames, fps, seconds = mvp_host.speaking_cycle(
        '{"speaking", 6, 1}',
        '{"poteto", "speaking", 4, k_poteto_speaking}',
    )
    if (frames, fps) != (4, 6) or seconds != 4 / 6:
        fail(f"synthetic cycle {frames} {fps} {seconds}")
    live = mvp_host.speaking_cycle()
    if live != (4, 6, 4 / 6):
        fail(f"live cycle {live}")
    print(f"cycle {live[0]} frames / {live[1]} fps = {live[2]}")


def check_one_success():
    frames, fps, cycle = mvp_host.speaking_cycle()
    clock = FakeClock()
    gate = mvp_host.SpeakIdle(clock, cycle)
    link = mvp_host.InjectLink(b"")
    gate.note_key3(3)
    if not mvp_host.apply_cue(link, 3, "speak", "서울"):
        fail("speak write")
    spoken = bytes(link.sent)
    if not gate.arm(3):
        fail("arm")
    due = gate.due
    if due != cycle or frames / fps != cycle:
        fail(f"due {due} cycle {cycle}")
    clock.now = due - 1e-9
    if gate.poll(link):
        fail("idle before one loop")
    if bytes(link.sent) != spoken:
        fail("bubble changed before idle")
    clock.now = due
    if not gate.poll(link):
        fail("idle missing after one loop")
    if gate.poll(link):
        fail("duplicate idle")
    text = cues(link)
    expect = "CUE v1 3 speak 서울\nCUE v1 3 idle\n"
    if text != expect:
        fail(f"success cues {text!r}")
    if not text.startswith(spoken.decode("utf-8")):
        fail("speak bubble was rewritten")
    if "CUE v1 idle" in text or "error" in text:
        fail(f"bad idle form {text!r}")
    print(f"one success {text!r}")


def check_new_and_late():
    _frames, _fps, cycle = mvp_host.speaking_cycle()
    clock = FakeClock()
    gate = mvp_host.SpeakIdle(clock, cycle)
    link = mvp_host.InjectLink(b"")
    gate.note_key3(1)
    mvp_host.apply_cue(link, 1, "speak", "서울")
    if not gate.arm(1):
        fail("arm old")
    gate.note_key3(4)
    clock.advance(cycle * 4)
    if gate.poll(link):
        fail("old idle after a new KEY3 utterance")
    if "idle" in cues(link):
        fail(f"old idle bytes {cues(link)!r}")
    if mvp_host.queue_speak_idle(link, 1, 4):
        fail("late utterance number was written")
    if mvp_host.queue_speak_idle(link, None, 4):
        fail("untagged idle was written")
    if mvp_host.queue_speak_idle(link, 1, None):
        fail("idle without an active utterance")
    if "idle" in cues(link):
        fail(f"late idle bytes {cues(link)!r}")
    mvp_host.apply_cue(link, 4, "speak", "서울")
    if not gate.arm(4):
        fail("arm current")
    clock.now = gate.due
    if not gate.poll(link):
        fail("current idle missing")
    if gate.poll(link) or gate.arm(4):
        fail("second idle for the same success")
    text = cues(link)
    if "CUE v1 1 idle" in text or text.count("idle") != 1:
        fail(f"interrupt cues {text!r}")
    if "CUE v1 4 speak 서울\nCUE v1 4 idle\n" not in text:
        fail(f"current bubble {text!r}")
    print(f"new utterance drops old idle {text!r}")


def sim_blocks(text):
    blocks = []
    current = None
    for line in text.splitlines():
        if line.startswith("expression "):
            current = {"expression": line.split(" ", 1)[1]}
            blocks.append(current)
        elif current is not None and line.startswith("bubble ") and not line.startswith("bubble_set "):
            current["bubble"] = line.split(" ", 1)[1]
        elif current is not None and line.startswith("frame "):
            current["frame"] = line
    return blocks


def check_sim_keeps_answer():
    """The board sim must keep bubble 서울 on idle and show the idle frame.

    The link target is host/build-idle/sim_companion.exe. The locked
    sim_companion.exe is not rebuilt.
    """
    exe = mvp_host.SIM
    exe.parent.mkdir(parents=True, exist_ok=True)
    mvp_host.run_compile(mvp_host.SIM_BUILD)
    script = "cue CUE v1 1 speak 서울\ncue CUE v1 1 idle\nend\n"
    proc = subprocess.run(
        [str(exe)],
        cwd=mvp_host.ROOT,
        input=script.encode("utf-8"),
        capture_output=True,
        check=False,
    )
    out = proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace")
    print(out, end="")
    if err:
        print(err, end="", file=sys.stderr)
    if proc.returncode != 0:
        fail(f"sim exit {proc.returncode}")
    blocks = sim_blocks(out)
    if len(blocks) != 2:
        fail(f"sim blocks {blocks}")
    if blocks[0] != {"expression": "speaking", "bubble": "서울", "frame": "frame 0 4 poteto/speaking/f00.png"}:
        fail(f"sim speak {blocks[0]}")
    if blocks[1] != {"expression": "idle", "bubble": "서울", "frame": "frame 0 3 poteto/idle/f00.png"}:
        fail(f"sim idle cleared the answer {blocks[1]}")
    print("sim idle keeps bubble 서울 on frame 0 3 poteto/idle/f00.png")


def check_key3_start_hook():
    starts = []
    event = mvp_host.next_pcm(
        mvp_host.LineReader(mvp_host.InjectLink(aud(7, bytes([1, 2, 3, 4])))),
        on_start=starts.append,
    )
    if starts != [7] or event[0] != "pcm" or event[1] != 7:
        fail(f"key3 start {starts} {event}")
    print(f"key3 start notifies {starts[0]}")


def check_entries_share_function():
    cli = inspect.getsource(mvp_host.main)
    gui = inspect.getsource(gui_session._child)
    session = inspect.getsource(mvp_host.run_session)
    poll = inspect.getsource(mvp_host.SpeakIdle.poll)
    if cli.count("run_session(") < 2:
        fail("CLI entry does not call run_session")
    if "mvp_host.run_session(" not in gui:
        fail("GUI session does not call run_session")
    if "idle" in cli or "queue_speak_idle" in cli:
        fail("CLI has its own idle branch")
    if "idle" in gui or "queue_speak_idle" in gui:
        fail("GUI has its own idle branch")
    if "SpeakIdle(" not in session or "note_key3" not in session:
        fail("run_session does not own the idle gate")
    if "queue_speak_idle(" not in poll:
        fail("poll does not write through queue_speak_idle")
    if gui_session.mvp_host.run_session is not mvp_host.run_session:
        fail("GUI run_session is a different object")
    if gui_session.mvp_host.queue_speak_idle is not mvp_host.queue_speak_idle:
        fail("GUI queue_speak_idle is a different object")
    print("CLI main and gui_session._child both call run_session")
    print("queue_speak_idle is the only idle write")


def session(link, transcribe, clock, folder):
    stub, dest = write_stub(folder)
    return mvp_host.run_session(
        link,
        dest,
        [sys.executable, str(stub)],
        transcribe,
        observe=False,
        ask_timeout=5,
        clock=clock,
    )


def check_session_success():
    _frames, _fps, cycle = mvp_host.speaking_cycle()
    clock = ReleaseClock(cycle)
    calls = []
    real = mvp_host.queue_speak_idle

    def wrapped(link, utt, active, observe=False):
        calls.append((utt, active, observe))
        return real(link, utt, active, observe=observe)

    mvp_host.queue_speak_idle = wrapped
    try:
        link = mvp_host.InjectLink(aud(1, bytes([1, 2, 3, 4])))

        def transcribe(_pcm):
            clock.release = True
            return "서울"

        with tempfile.TemporaryDirectory(prefix="potetobot-idle-") as folder:
            ok, errors = session(link, transcribe, clock, folder)
        text = cues(link)
    finally:
        mvp_host.queue_speak_idle = real
    expect = "CUE v1 1 prepare\nCUE v1 1 speak 서울\nCUE v1 1 idle\n"
    if ok != 1 or errors != 0 or text != expect or calls != [(1, 1, False)]:
        fail(f"session success {ok} {errors} {calls} {text!r}")
    if text.count("idle") != 1 or "CUE v1 1 speak 서울\n" not in text:
        fail(f"bubble or duplicate {text!r}")
    print(f"session success {text!r}")


def check_session_error():
    _frames, _fps, cycle = mvp_host.speaking_cycle()
    clock = ReleaseClock(cycle)
    clock.release = True
    calls = []
    real = mvp_host.queue_speak_idle

    def wrapped(link, utt, active, observe=False):
        calls.append(utt)
        return real(link, utt, active, observe=observe)

    mvp_host.queue_speak_idle = wrapped
    try:
        dropped = mvp_host.InjectLink(b"AUD v1 1 drop queue\n")
        empty = mvp_host.InjectLink(aud(2, bytes([5, 6])))

        def transcribe(_pcm):
            return ""

        with tempfile.TemporaryDirectory(prefix="potetobot-idle-err-") as folder:
            drop_ok, drop_errors = session(dropped, transcribe, clock, folder)
            empty_ok, empty_errors = session(empty, transcribe, clock, folder)
        drop_text = cues(dropped)
        empty_text = cues(empty)
    finally:
        mvp_host.queue_speak_idle = real
    if drop_ok != 0 or drop_errors != 1 or drop_text != "CUE v1 1 error\n":
        fail(f"drop path {drop_ok} {drop_errors} {drop_text!r}")
    if empty_ok != 0 or empty_errors != 1 or empty_text != "CUE v1 2 error\n":
        fail(f"empty path {empty_ok} {empty_errors} {empty_text!r}")
    if calls or "idle" in drop_text or "idle" in empty_text or "speak" in drop_text or "speak" in empty_text:
        fail(f"error idle {calls} {drop_text!r} {empty_text!r}")
    print(f"error only {drop_text!r} {empty_text!r}")


def check_session_interrupt():
    _frames, _fps, cycle = mvp_host.speaking_cycle()
    clock = FakeClock()
    real_note = mvp_host.SpeakIdle.note_key3
    seen = []

    def note(self, utt):
        real_note(self, utt)
        seen.append(utt)
        if utt == 2:
            clock.advance(cycle * 4)

    mvp_host.SpeakIdle.note_key3 = note
    try:
        blob = aud(1, bytes([1, 2])) + aud(2, bytes([3, 4]))
        link = mvp_host.InjectLink(blob)

        def transcribe(_pcm):
            return "서울"

        with tempfile.TemporaryDirectory(prefix="potetobot-idle-next-") as folder:
            ok, errors = session(link, transcribe, clock, folder)
        text = cues(link)
    finally:
        mvp_host.SpeakIdle.note_key3 = real_note
    if ok != 2 or errors != 0:
        fail(f"interrupt session {ok} {errors} {text!r}")
    if seen[:2] != [1, 2]:
        fail(f"start order {seen}")
    if "idle" in text or "CUE v1 1 speak 서울\n" not in text or "CUE v1 2 speak 서울\n" not in text:
        fail(f"interrupt cues {text!r}")
    print(f"session interrupt has no old idle {text!r}")


def main():
    check_cycle()
    check_sim_keeps_answer()
    check_one_success()
    check_new_and_late()
    check_key3_start_hook()
    check_entries_share_function()
    check_session_success()
    check_session_error()
    check_session_interrupt()
    print("speak-idle ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
