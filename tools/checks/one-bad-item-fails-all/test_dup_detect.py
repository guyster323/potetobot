#!/usr/bin/env python3
"""Self-test for dup_detect.py on synthetic repositories (does not touch the real tree).

Usage: python3 tools/checks/one-bad-item-fails-all/test_dup_detect.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

DUP = Path(__file__).resolve().parent / "dup_detect.py"

C_FIELD = """
static int field(const char *p) { return p ? 0 : -1; }
static int row(const char **pp) {
    while (**pp) {
        if (take_string(pp, 0, 0, 0) != 0) {
            return -1;
        }
    }
    return 0;
}
static int rows(const char *json) {
    const char *p = json;
    while (*p) {
        if (row(&p) != 0) {
            return -1;
        }
    }
    return 0;
}
"""

C_SKIPPING = C_FIELD.split("static int rows")[0] + """static int rows(const char *json) {
    const char *p = json;
    while (*p) {
        if (row(&p) != 0) {
            p++;
            continue;
        }
    }
    return 0;
}
"""

CASES = [
    ("C: loop + take_string failure is reported", "host/x.c", C_FIELD, "row", True),
    ("C: caller that propagates the failure is reported", "host/x.c", C_FIELD, "rows", True),
    ("C: caller that skips the bad row is not reported", "host/x.c", C_SKIPPING, "rows", False),
    (
        "Python: loop that reads lines and sys.exit()s is reported",
        "host/a.py",
        "import sys\ndef f(h):\n    while True:\n        line = h.readline()\n        if not line.startswith('x'):\n            sys.exit(3)\n",
        "f",
        True,
    ),
    (
        "Python: bare re-raise in an except handler is not reported",
        "host/a.py",
        "def f(h):\n    while True:\n        try:\n            line = h.readline()\n        except OSError:\n            raise\n",
        "f",
        False,
    ),
    (
        "Python: readline in one function and raise in another is not reported",
        "host/a.py",
        "def f(h):\n    return h.readline()\ndef g():\n    for i in range(3):\n        raise ValueError(i)\n",
        "f",
        False,
    ),
]


def run_dup(args, cwd=None):
    return subprocess.run([sys.executable, str(DUP), *args], capture_output=True, text=True, cwd=cwd)


def extra_cases() -> int:
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        # A repository located under a directory named build/ must still be scanned (PB-13).
        repo = Path(d) / 'build' / 'repo'
        (repo / 'host').mkdir(parents=True)
        (repo / 'host' / 'channel.c').write_text(C_FIELD, encoding='utf-8')
        p = run_dup([str(repo)])
        got = p.returncode == 1 and 'row  [' in p.stdout and 'rows  [' in p.stdout
        bad += 0 if got else 1
        print(f"  {'ok  ' if got else 'FAIL'} repo under build/ is still scanned: exit {p.returncode} (want 1)")

        # An empty directory: ERROR and exit 2, not 'No candidates' and exit 0.
        empty = Path(d) / 'empty'
        empty.mkdir()
        p = run_dup([str(empty)])
        got = p.returncode == 2 and 'ERROR' in (p.stdout + p.stderr) and 'No candidates' not in p.stdout
        bad += 0 if got else 1
        print(f"  {'ok  ' if got else 'FAIL'} empty directory gives ERROR and exit 2: exit {p.returncode} (want 2)")

    return bad



def main() -> int:
    bad = 0
    for label, rel, code, func, want in CASES:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "host").mkdir()
            (root / "host" / "channel.c").write_text("int unused;\n", encoding="utf-8")
            (root / rel).write_text(code, encoding="utf-8")
            out = subprocess.run([sys.executable, str(DUP), d], capture_output=True, text=True).stdout
        got = any(f"  {rel}:" in line and f"  {func}  [" in line for line in out.splitlines())
        ok = got == want
        bad += 0 if ok else 1
        print(f"  {'ok  ' if ok else 'FAIL'} {label}: reported={got} (want {want})")
    bad += extra_cases()
    print("self-test ok" if bad == 0 else f"self-test failed: {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
