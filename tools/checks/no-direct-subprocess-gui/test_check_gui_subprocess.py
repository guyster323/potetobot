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

# (label, source of host/gui_sample.py, extra args, expected exit code)
CASES = [
    ("direct run is flagged", "import subprocess\ndef f():\n    return subprocess.run(['x'])\n", [], 1),
    ("aliased module is flagged", "import subprocess as sp\ndef f():\n    return sp.run(['x'])\n", [], 1),
    ("from-import of run is flagged", "from subprocess import run\ndef f():\n    return run(['x'])\n", [], 1),
    ("from-import alias (run as srun) is flagged",
     "from subprocess import run as srun\ndef f():\n    return srun(['x'])\n", [], 1),
    ("from-import of PIPE only: a local run() is not flagged",
     "from subprocess import PIPE\ndef run(x):\n    return x\ndef f():\n    return run(PIPE)\n", [], 0),
    ("from-import of PIPE only with an alias: not flagged",
     "from subprocess import PIPE as P\ndef run(x):\n    return x\ndef f():\n    return run(P)\n", [], 0),
    ("subprocess.call is flagged", "import subprocess\ndef f():\n    return subprocess.call(['x'])\n", [], 1),
    ("subprocess.check_call is flagged", "import subprocess\ndef f():\n    subprocess.check_call(['x'])\n", [], 1),
    ("subprocess.check_output is flagged", "import subprocess\ndef f():\n    return subprocess.check_output(['x'])\n", [], 1),
    ("a reference (run = subprocess.run) is flagged", "import subprocess\nrun = subprocess.run\n", [], 1),
    ("locally caught call is still flagged",
     "import subprocess\ndef f():\n    try:\n        return subprocess.run(['x'])\n    except OSError:\n        return None\n", [], 1),
    ("call inside module-level run_process is allowed",
     "import subprocess\ndef run_process(a):\n    return subprocess.run(a)\ndef f():\n    return run_process(['x'])\n", [], 0),
    ("nested helper inside run_process is allowed",
     "import subprocess\ndef run_process(a):\n    def inner():\n        return subprocess.run(a)\n    return inner()\n", [], 0),
    ("method named run_process is not the wrapper",
     "import subprocess\nclass A:\n    def run_process(self):\n        return subprocess.run(['x'])\n", [], 1),
    ("nested run_process inside another function is not the wrapper",
     "import subprocess\ndef f():\n    def run_process():\n        return subprocess.run(['x'])\n    return run_process()\n", [], 1),
    ("Popen is out of scope", "import subprocess\ndef f():\n    return subprocess.Popen(['x'])\n", [], 0),
    ("--wrapper NAME changes the allowed function",
     "import subprocess\ndef safe_run(a):\n    return subprocess.run(a)\n", ["--wrapper", "safe_run"], 0),
    ("--wrapper=NAME is accepted",
     "import subprocess\ndef safe_run(a):\n    return subprocess.run(a)\n", ["--wrapper=safe_run"], 0),
    ("--wrapper without a value exits 2", "import subprocess\n", ["--wrapper"], 2),
    ("--wrapper with an invalid name exits 2", "import subprocess\n", ["--wrapper=not a name"], 2),
    ("from subprocess import * is flagged",
     "from subprocess import *\ndef f():\n    return run(['x'])\n", [], 1),
    ("from subprocess import * inside module-level run_process is allowed",
     "from subprocess import *\ndef run_process(a):\n    return run(a)\n", [], 0),
    ("self.subprocess.run is flagged",
     "class A:\n    def f(self):\n        return self.subprocess.run(['x'])\n", [], 1),
    ("self.subprocess.run inside a method named run_process is still flagged",
     "class A:\n    def run_process(self, a):\n        return self.subprocess.run(a)\n", [], 1),
    ("self.subprocess.run inside module-level run_process is allowed",
     "def run_process(a):\n    return a.subprocess.run(['x'])\n", [], 0),
    ("--wrapper with a Python keyword exits 2", "import subprocess\n", ["--wrapper=class"], 2),
]


def main() -> int:
    bad = 0
    for label, code, extra, want in CASES:
        with tempfile.TemporaryDirectory() as d:
            host = Path(d) / "host"
            host.mkdir()
            (host / "gui_sample.py").write_text(code, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(CHECK), d, *extra], capture_output=True, text=True
            )
        ok = proc.returncode == want and "Traceback" not in proc.stderr
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: exit {proc.returncode} (want {want})")
    print("self-test ok" if bad == 0 else f"self-test failed: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
