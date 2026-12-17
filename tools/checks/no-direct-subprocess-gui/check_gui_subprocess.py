#!/usr/bin/env python3
"""Lint: host/gui_*.py must not start subprocesses directly (PB-5 / PB-11 type).

PB-5 (gui_providers.list_orca_bots) and PB-11 (gui_onboard._orca_json / _ask_orca):
a request handler calls subprocess.run itself. When the executable is missing or the
child times out, FileNotFoundError / TimeoutExpired escapes the handler and the HTTP
connection is dropped without a response. gui_onboard also resolves the Orca executable
differently from gui_providers (plain "orca" vs. the installed orca.exe).

Rule: in host/gui_*.py, subprocess.run, call, check_call and check_output may only be used
inside the body of a function named run_process (--wrapper NAME) that is defined at module
top level. A method or a nested definition with that name outside such a function does not
count. Names imported with "from subprocess import ..." (including "as" aliases and
"import *") are checked by the name that was actually imported. A star import brings in
run, call, check_call and check_output. Attribute paths such as self.subprocess.run are
the same APIs. subprocess.Popen is out of scope.
--wrapper NAME must be a Python function name and not a keyword.
There is no exception list: a call that already catches exceptions locally, or one in
self-test code, is reported as well.

Usage: check_gui_subprocess.py [REPO] [--wrapper NAME]
Exit: 0 = no direct use, 1 = direct use found, 2 = could not run or bad arguments.
"""
from __future__ import annotations

import argparse
import ast
import keyword
import sys
from pathlib import Path

FORBIDDEN = {"run", "call", "check_call", "check_output"}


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


def imported_names(tree: ast.AST) -> tuple[set[str], dict[str, str]]:
    """Return (local names of the subprocess module, {local name: original name} for
    names imported from subprocess that this lint forbids)."""
    modules: set[str] = set()
    functions: dict[str, str] = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "subprocess":
                    modules.add(a.asname or "subprocess")
        elif isinstance(n, ast.ImportFrom) and n.module == "subprocess" and n.level == 0:
            for a in n.names:
                if a.name == "*":
                    for name in FORBIDDEN:
                        functions.setdefault(name, name)
                elif a.name in FORBIDDEN:
                    functions[a.asname or a.name] = a.name
    return modules, functions


def forbidden_attr(node: ast.AST, modules: set[str]) -> str | None:
    """Forbidden subprocess API used as an attribute, or None.

    Matches subprocess.run when subprocess is the imported module, and also
    self.subprocess.run (any object's .subprocess.run/call/check_call/check_output).
    """
    if not isinstance(node, ast.Attribute) or node.attr not in FORBIDDEN:
        return None
    value = node.value
    if isinstance(value, ast.Name) and value.id in modules:
        return node.attr
    if isinstance(value, ast.Attribute) and value.attr == "subprocess":
        return node.attr
    return None


def scan_file(path: Path, wrapper: str) -> list[dict]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules, functions = imported_names(tree)
    parents: dict[ast.AST, ast.AST] = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            parents[c] = n
    hits = []
    for n in ast.walk(tree):
        what = forbidden_attr(n, modules)
        if what is None and isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in functions:
            what = functions[n.id]
        if what is None:
            continue
        funcs: list[str] = []
        top_level = None
        in_main = False
        p = parents.get(n)
        while p is not None:
            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.append(p.name)
                if isinstance(parents.get(p), ast.Module):
                    top_level = p
            if is_main_guard(p):
                in_main = True
            p = parents.get(p)
        if top_level is not None and top_level.name == wrapper:
            continue  # inside the body of the module-level shared wrapper
        hits.append(
            {
                "line": n.lineno,
                "function": funcs[0] if funcs else "(module)",
                "api": what,
                "self_test": in_main or (bool(funcs) and funcs[0] == "self_test"),
            }
        )
    hits.sort(key=lambda h: h["line"])
    return hits


def wrapper_name(value: str) -> str:
    if not value.isidentifier() or keyword.iskeyword(value):
        raise argparse.ArgumentTypeError(f"not a Python function name: {value!r}")
    return value


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Fail when host/gui_*.py uses subprocess.run/call/check_call/check_output "
        "outside the shared wrapper function."
    )
    parser.add_argument("repo", nargs="?", help="path to the potetobot repository (default: detect)")
    parser.add_argument(
        "--wrapper",
        type=wrapper_name,
        default="run_process",
        metavar="NAME",
        help="module-level function allowed to start subprocesses (default: run_process)",
    )
    args = parser.parse_args(argv)  # bad arguments exit with status 2

    script_dir = Path(__file__).resolve().parent
    if args.repo:
        repo = Path(args.repo).resolve()
    elif (Path.cwd() / "host").is_dir():
        repo = Path.cwd()
    elif (script_dir / "../../../host").is_dir():
        repo = (script_dir / "../../..").resolve()
    else:
        parser.print_usage(sys.stderr)
        return 2
    files = sorted((repo / "host").glob("gui_*.py"))
    if not files:
        print(f"error: no host/gui_*.py under {repo}", file=sys.stderr)
        return 2

    print("== lint: no direct subprocess.run/call/check_call/check_output in host/gui_*.py")
    print(f"repo: {repo}")
    print(f"allowed only inside module-level function: {args.wrapper}()")
    total = 0
    for f in files:
        try:
            hits = scan_file(f, args.wrapper)
        except (SyntaxError, UnicodeDecodeError) as exc:
            print(f"error: cannot parse {f}: {exc}", file=sys.stderr)
            return 2
        for h in hits:
            total += 1
            tag = "  (self-test / __main__ code)" if h["self_test"] else ""
            print(f"  {f.relative_to(repo).as_posix()}:{h['line']}  in {h['function']}()  direct subprocess.{h['api']}{tag}")
    if total == 0:
        print("OK: no direct subprocess use in host/gui_*.py")
        return 0
    print(f"FAIL: {total} direct subprocess call(s) in host/gui_*.py")
    print(
        "Fix: start external commands only through one shared wrapper (e.g. "
        + args.wrapper
        + "()) that catches OSError/FileNotFoundError and subprocess.TimeoutExpired and"
        " returns a result value, and locate executables through one shared resolver"
        " (gui_providers.orca_executable())."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
