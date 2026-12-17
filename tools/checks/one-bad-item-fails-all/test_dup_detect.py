#!/usr/bin/env python3
"""Self-test for dup_detect.py on synthetic repositories (does not touch the real tree).

Usage: python3 tools/checks/one-bad-item-fails-all/test_dup_detect.py
"""
import os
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
    (
        "C: a } inside a block comment does not end the loop",
        "host/x.c",
        C_FIELD.split("static int rows")[0]
        + "static int rows(const char *json) {\n"
        + "    const char *p = json;\n"
        + "    while (*p) {\n"
        + "        p++; /* } */\n"
        + "        if (row(&p) != 0) { return -1; }\n"
        + "    }\n"
        + "    return 0;\n"
        + "}\n",
        "rows",
        True,
    ),
    (
        "C: a } inside a line comment does not end the loop",
        "host/x.c",
        C_FIELD.split("static int rows")[0]
        + "static int rows(const char *json) {\n"
        + "    const char *p = json;\n"
        + "    while (*p) {\n"
        + "        p++; // }\n"
        + "        if (row(&p) != 0) { return -1; }\n"
        + "    }\n"
        + "    return 0;\n"
        + "}\n",
        "rows",
        True,
    ),
    (
        "C: /* and // inside a string do not hide the loop",
        "host/x.c",
        C_FIELD.split("static int rows")[0]
        + "static int rows(const char *json) {\n"
        + "    const char *p = json;\n"
        + "    while (*p) {\n"
        + "        const char *s = \"/* } // }\";\n"
        + "        p++; /* \" } */\n"
        + "        if (row(&p) != 0) { return -1; }\n"
        + "        (void)s;\n"
        + "    }\n"
        + "    return 0;\n"
        + "}\n",
        "rows",
        True,
    ),
    (
        "C: a } after a spliced // comment stays inside the comment",
        "host/x.c",
        C_FIELD.split("static int rows")[0]
        + "static int rows(const char *json) {\n"
        + "    const char *p = json;\n"
        + "    while (*p) {\n"
        + "        p++; // note \\\n"
        + "}\n"
        + "        if (row(&p) != 0) { return -1; }\n"
        + "    }\n"
        + "    return 0;\n"
        + "}\n",
        "rows",
        True,
    ),
    (
        "C: failing call outside the loop is not propagation",
        "host/x.c",
        C_FIELD.split("static int rows")[0]
        + "static int rows(const char *json) {\n"
        + "    const char *p = json;\n"
        + "    while (*p) { p++; }\n"
        + "    if (row(&p) != 0) { return -1; }\n"
        + "    return 0;\n"
        + "}\n",
        "rows",
        False,
    ),
    (
        "Python: for line in fh that sys.exit()s is reported",
        "host/a.py",
        "import sys\ndef f(fh):\n    for line in fh:\n        if not line.startswith('x'):\n            sys.exit(3)\n",
        "f",
        True,
    ),
    (
        "Python: for item in items that raises is not reported",
        "host/a.py",
        "def f(items):\n    for item in items:\n        raise ValueError(item)\n",
        "f",
        False,
    ),
    (
        "Python: for line in fh inside a nested function is reported on the inner function",
        "host/a.py",
        "import sys\ndef outer(fh):\n    def inner():\n        for line in fh:\n            sys.exit(3)\n    return inner\n",
        "inner",
        True,
    ),
    (
        "Python: nested for line in fh is not reported on the outer function",
        "host/a.py",
        "import sys\ndef outer(fh):\n    def inner():\n        for line in fh:\n            sys.exit(3)\n    return inner\n",
        "outer",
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
        (repo / 'host' / 'peer_main.c').write_text('int unused_peer;\n', encoding='utf-8')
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

        # host/channel.c alone is not a repository root (same rule as repro_check.sh).
        only = Path(d) / 'only-channel'
        (only / 'host').mkdir(parents=True)
        (only / 'host' / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        p = run_dup([str(only)])
        blob = p.stdout + p.stderr
        got = p.returncode == 2 and 'ERROR' in blob and 'No candidates' not in p.stdout
        bad += 0 if got else 1
        print(f"  {'ok  ' if got else 'FAIL'} only channel.c is not a repository root: exit {p.returncode} (want 2)")

        # host/ is a symlink to the sources, so the marker check passes but rglob
        # does not follow the directory symlink and zero files are scanned.
        outside = Path(d) / 'outside'
        linked = Path(d) / 'linked'
        outside.mkdir()
        linked.mkdir()
        (outside / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (outside / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        (linked / 'host').symlink_to(outside, target_is_directory=True)
        p = run_dup([str(linked)])
        blob = p.stdout + p.stderr
        got = (
            p.returncode == 2
            and 'ERROR' in blob
            and 'scanned files: 0' in p.stdout
            and 'No candidates' not in p.stdout
            and 'Traceback' not in blob
        )
        bad += 0 if got else 1
        print(f"  {'ok  ' if got else 'FAIL'} symlink host scans zero files and ERRORs: exit {p.returncode} (want 2)")
        if not got:
            print(blob)

        # chmod 000 on host/: ERROR and exit 2, not a traceback and exit 1.
        locked = Path(d) / 'locked'
        host = locked / 'host'
        host.mkdir(parents=True)
        (host / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (host / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        host.chmod(0)
        try:
            still_readable = True
            try:
                os.listdir(host)
            except OSError:
                still_readable = False
            if still_readable:
                print('  ok   unreadable host skipped (chmod 000 is still readable)')
            else:
                p = run_dup([str(locked)])
                blob = p.stdout + p.stderr
                got = p.returncode == 2 and 'ERROR' in blob and 'Traceback' not in blob
                bad += 0 if got else 1
                print(f"  {'ok  ' if got else 'FAIL'} unreadable host gives ERROR and exit 2: exit {p.returncode} (want 2)")
                if not got:
                    print(blob)
        finally:
            host.chmod(0o755)

        # A subdirectory under host/ that cannot be listed is an incomplete scan.
        nested = Path(d) / 'nested-locked'
        secret = nested / 'host' / 'secret'
        secret.mkdir(parents=True)
        (nested / 'host' / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (nested / 'host' / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        (secret / 'hidden.c').write_text('int hidden;\n', encoding='utf-8')
        secret.chmod(0)
        try:
            still_readable = True
            try:
                os.listdir(secret)
            except OSError:
                still_readable = False
            if still_readable:
                print('  ok   unreadable subdirectory skipped (chmod 000 is still readable)')
            else:
                p = run_dup([str(nested)])
                blob = p.stdout + p.stderr
                got = p.returncode == 2 and 'ERROR' in blob and 'No candidates' not in p.stdout and 'Traceback' not in blob
                bad += 0 if got else 1
                print(f"  {'ok  ' if got else 'FAIL'} unreadable subdirectory gives ERROR and exit 2: exit {p.returncode} (want 2)")
                if not got:
                    print(blob)
        finally:
            secret.chmod(0o755)

        # A code file that cannot be read is an incomplete scan, not "No candidates".
        file_repo = Path(d) / 'file-locked'
        host = file_repo / 'host'
        host.mkdir(parents=True)
        (host / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (host / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        locked_c = host / 'locked.c'
        locked_c.write_text('int locked;\n', encoding='utf-8')
        locked_c.chmod(0)
        try:
            still_readable = True
            try:
                locked_c.read_bytes()
            except OSError:
                still_readable = False
            if still_readable:
                print('  ok   unreadable file skipped (chmod 000 is still readable)')
            else:
                p = run_dup([str(file_repo)])
                blob = p.stdout + p.stderr
                got = p.returncode == 2 and 'ERROR' in blob and 'No candidates' not in p.stdout and 'Traceback' not in blob
                bad += 0 if got else 1
                print(f"  {'ok  ' if got else 'FAIL'} unreadable code file gives ERROR and exit 2: exit {p.returncode} (want 2)")
                if not got:
                    print(blob)
        finally:
            locked_c.chmod(0o644)

        # A FIFO named like source must be skipped. Opening it would block.
        fifo_repo = Path(d) / 'fifo'
        fifo_host = fifo_repo / 'host'
        fifo_host.mkdir(parents=True)
        (fifo_host / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (fifo_host / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        os.mkfifo(fifo_host / 'pipe.c')
        try:
            p = subprocess.run(
                [sys.executable, str(DUP), str(fifo_repo)],
                capture_output=True, text=True, timeout=5,
            )
        except subprocess.TimeoutExpired:
            bad += 1
            print('  FAIL fifo with a code suffix hangs the scan')
        else:
            blob = p.stdout + p.stderr
            got = p.returncode == 0 and 'No candidates' in p.stdout and 'ERROR' not in blob and 'Traceback' not in blob
            bad += 0 if got else 1
            print(f"  {'ok  ' if got else 'FAIL'} fifo with a code suffix is skipped: exit {p.returncode} (want 0)")
            if not got:
                print(blob)

        # A dangling symlink with a code suffix is not a file to read.
        dangling_repo = Path(d) / 'dangling'
        dangling_host = dangling_repo / 'host'
        dangling_host.mkdir(parents=True)
        (dangling_host / 'channel.c').write_text('int channel;\n', encoding='utf-8')
        (dangling_host / 'peer_main.c').write_text('int peer;\n', encoding='utf-8')
        (dangling_host / 'dangling.c').symlink_to(dangling_host / 'missing.c')
        p = run_dup([str(dangling_repo)])
        blob = p.stdout + p.stderr
        got = p.returncode == 0 and 'No candidates' in p.stdout and 'ERROR' not in blob and 'Traceback' not in blob
        bad += 0 if got else 1
        print(f"  {'ok  ' if got else 'FAIL'} dangling code symlink is skipped: exit {p.returncode} (want 0)")
        if not got:
            print(blob)

    return bad



def main() -> int:
    bad = 0
    for label, rel, code, func, want in CASES:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "host").mkdir()
            (root / "host" / "channel.c").write_text("int unused;\n", encoding="utf-8")
            (root / "host" / "peer_main.c").write_text("int unused_peer;\n", encoding="utf-8")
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
