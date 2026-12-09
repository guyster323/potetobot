#!/usr/bin/env python3
"""Self-test for check_gui_subprocess.py, on synthetic files (does not touch the repository).

Usage: python3 tools/checks/no-direct-subprocess-gui/test_check_gui_subprocess.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "check_gui_subprocess.py"

CASES = {
    "direct call is flagged": (
        "import subprocess\ndef f():\n    return subprocess.run(['x'])\n", 1),
    "aliased import is flagged": (
        "import subprocess as sp\ndef f():\n    return sp.run(['x'])\n", 1),
    "from-import is flagged": (
        "from subprocess import run\ndef f():\n    return run(['x'])\n", 1),
    "call inside the shared wrapper is allowed": (
        "import subprocess\ndef run_process(a):\n    return subprocess.run(a)\ndef f():\n    return run_process(['x'])\n", 0),
    "locally caught call is still direct": (
        "import subprocess\ndef f():\n    try:\n        return subprocess.run(['x'])\n    except OSError:\n        return None\n", 1),
    "Popen is out of scope": (
        "import subprocess\ndef f():\n    return subprocess.Popen(['x'])\n", 0),
}


def main() -> int:
    bad = 0
    for label, (code, want) in CASES.items():
        with tempfile.TemporaryDirectory() as d:
            host = Path(d) / "host"
            host.mkdir()
            (host / "gui_sample.py").write_text(code, encoding="utf-8")
            rc = subprocess.run([sys.executable, str(CHECK), d], capture_output=True, text=True).returncode
        ok = rc == want
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: exit {rc} (want {want})")
    print("self-test ok" if bad == 0 else f"self-test failed: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
