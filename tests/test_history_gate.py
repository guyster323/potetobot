r"""Bubble history gate. Speak and error insert one line. Idle does not.

Build from the repository root:

cl /nologo /O2 /std:c11 /utf-8 /I firmware\main /Fo:host\build\ /Fe:host\build\history_gate.exe host\test_history_gate.c firmware\main\bubble_slot.c firmware\main\companion.c
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "host" / "build" / "history_gate.exe"
BUILD = (
    r"cl /nologo /O2 /std:c11 /utf-8 /I firmware\main /Fo:host\build\ "
    r"/Fe:host\build\history_gate.exe host\test_history_gate.c "
    r"firmware\main\bubble_slot.c firmware\main\companion.c"
)


def fail(message):
    raise SystemExit(message)


def compile_prefix():
    vswhere = Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft Visual Studio" / "Installer" / "vswhere.exe"
    if not vswhere.exists():
        return ""
    found = subprocess.run(
        [str(vswhere), "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64", "-property", "installationPath"],
        capture_output=True,
        text=True,
        check=False,
    )
    root = found.stdout.strip()
    if root == "":
        return ""
    bat = Path(root) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    if not bat.exists():
        return ""
    return f'call "{bat}" && '


def check_capture_uses_append():
    text = (ROOT / "firmware" / "main" / "app_main.c").read_text(encoding="utf-8")
    if "show_companion(board->expression, board->bubble_set, board->bubble)" in text:
        fail("accepted cue still pushes bubble_set")
    if "poteto_companion_apply(board, cue, &append)" not in text:
        fail("capture does not apply the history gate")
    if "show_companion(board->expression, append, board->bubble)" not in text:
        fail("show_companion does not receive the append flag")


def main():
    check_capture_uses_append()
    if BUILD not in Path(__file__).read_text(encoding="utf-8"):
        fail("build command is missing beside this test")
    EXE.parent.mkdir(parents=True, exist_ok=True)
    built = subprocess.run(compile_prefix() + BUILD, cwd=ROOT, capture_output=True, check=False, shell=True)
    if built.returncode != 0:
        sys.stderr.write(built.stdout.decode("utf-8", "replace"))
        sys.stderr.write(built.stderr.decode("utf-8", "replace"))
        fail(f"history gate build exit {built.returncode}")
    ran = subprocess.run([str(EXE)], cwd=ROOT, capture_output=True, check=False)
    stdout = ran.stdout.decode("utf-8", "replace")
    stderr = ran.stderr.decode("utf-8", "replace")
    if ran.returncode != 0:
        sys.stderr.write(stdout)
        sys.stderr.write(stderr)
        fail(f"history gate exit {ran.returncode}")
    expect = "speak 1\nidle 1\nnext 2\nprepare 1\nerror 1\nhistory gate ok\n"
    if stdout.replace("\r\n", "\n") != expect:
        fail(f"history counts:\n{stdout}")
    if stderr != "":
        fail(f"history gate wrote stderr:\n{stderr}")
    print(stdout, end="")


if __name__ == "__main__":
    main()
