#!/usr/bin/env python3
"""Lint: host/gui_*.py must not call subprocess.run directly (PB-5 / PB-11 type).

PB-5 (gui_providers.list_orca_bots) and PB-11 (gui_onboard._orca_json / _ask_orca):
a request handler calls subprocess.run itself. When the executable is missing or the
child times out, FileNotFoundError / TimeoutExpired escapes the handler and the HTTP
connection is dropped without a response. gui_onboard also resolves the Orca executable
differently from gui_providers (plain "orca" vs. the installed orca.exe).

Rule: in host/gui_*.py, every subprocess.run call must live inside the shared wrapper
(default name: run_process). External commands should also be located through the
shared resolver (gui_providers.orca_executable is the existing candidate).

Usage: check_gui_subprocess.py [REPO] [--wrapper NAME]
Exit: 0 = no direct calls, 1 = direct calls found, 2 = could not run.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

SPAWN = {"run"}  # subprocess.run only; Popen (long-lived child processes) is out of scope.


def is_main_guard(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    t = node.test
    return (
        isinstance(t, ast.Compare)
        and isinstance(t.left, ast.Name)
        and t.left.id == "__name__"
        and len(t.comparators) == 1
        and isinstance(t.comparators[0], ast.Constant)
        and t.comparators[0].value == "__main__"
    )


def subprocess_names(tree: ast.AST) -> tuple[set[str], bool]:
    names: set[str] = set()
    from_import = False
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "subprocess":
                    names.add(a.asname or "subprocess")
        elif isinstance(n, ast.ImportFrom) and n.module == "subprocess":
            from_import = True
    return names, from_import


def scan_file(path: Path, wrapper: str) -> list[dict]:
    src = path.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(path))
    names, from_import = subprocess_names(tree)
    parents: dict[ast.AST, ast.AST] = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    hits = []
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        fn = n.func
        direct = (
            isinstance(fn, ast.Attribute)
            and isinstance(fn.value, ast.Name)
            and fn.value.id in names
            and fn.attr in SPAWN
        ) or (from_import and isinstance(fn, ast.Name) and fn.id in SPAWN)
        if not direct:
            continue
        funcs: list[str] = []
        in_main = False
        p = parents.get(n)
        while p is not None:
            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append(p.name)
            if is_main_guard(p):
                in_main = True
            p = parents.get(p)
        if wrapper in funcs:
            continue  # the shared wrapper itself may call subprocess.run
        hits.append(
            {
                "line": n.lineno,
                "function": funcs[0] if funcs else "(module)",
                "self_test": in_main or (bool(funcs) and funcs[0] == "self_test"),
            }
        )
    return hits


def main(argv: list[str]) -> int:
    wrapper = "run_process"
    args = list(argv)
    if "--wrapper" in args:
        i = args.index("--wrapper")
        wrapper = args[i + 1]
        del args[i : i + 2]
    script_dir = Path(__file__).resolve().parent
    if args:
        repo = Path(args[0]).resolve()
    elif (Path.cwd() / "host").is_dir():
        repo = Path.cwd()
    elif (script_dir / "../../../host").is_dir():
        repo = (script_dir / "../../..").resolve()
    else:
        print("usage: check_gui_subprocess.py /path/to/potetobot", file=sys.stderr)
        return 2
    files = sorted((repo / "host").glob("gui_*.py"))
    if not files:
        print(f"error: no host/gui_*.py under {repo}", file=sys.stderr)
        return 2

    print("== lint: no direct subprocess.run in host/gui_*.py")
    print(f"repo: {repo}")
    print(f"allowed wrapper function: {wrapper}()")
    total = 0
    for f in files:
        try:
            hits = scan_file(f, wrapper)
        except SyntaxError as exc:
            print(f"error: cannot parse {f}: {exc}", file=sys.stderr)
            return 2
        for h in hits:
            total += 1
            tag = "  (self-test / __main__ code)" if h["self_test"] else ""
            print(f"  {f.relative_to(repo)}:{h['line']}  in {h['function']}()  direct subprocess.run{tag}")
    if total == 0:
        print("OK: no direct subprocess.run in host/gui_*.py")
        return 0
    print(f"FAIL: {total} direct subprocess.run call(s) in host/gui_*.py")
    print(
        "Fix: call external commands only through one shared wrapper (e.g. "
        + wrapper
        + "()) that catches OSError/FileNotFoundError and subprocess.TimeoutExpired and"
        " returns a result value, and locate executables through one shared resolver"
        " (gui_providers.orca_executable())."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
