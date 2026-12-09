#!/usr/bin/env python3
"""Find duplicates of the PB-1 / PB-3 type: one unparseable item fails the whole operation.

Usage: dup_detect.py [REPO]
  Without REPO, the repository that contains this script is checked (when the current
  directory is not a potetobot repository).
Exit: 0 = no candidates, 1 = at least one candidate, 2 = could not run.

Heuristics (C and Python):
  1. A small fgets() buffer in the same function as an abort (return/exit) when a
     parsed line is rejected, instead of skipping that line.
  2. A loop that walks items or JSON objects and returns -1 (or raises/exits)
     when a single item fails to parse, instead of continuing to the next item.
  3. (PB-8 extension) A loop in which a take_string() call that fails (!= 0) leads to
     "return -1", even when the function does not walk '{'/'}' objects itself
     (it parses the fields of one row that a caller loops over). This is how
     host/channel.c fill_chat was missed by heuristic 2.
  4. (propagation) A loop in a C function that calls another function of the same file
     already reported by heuristic 2 or 3 (or by this rule) and returns -1 when that
     call fails. This reports callers such as collect_open_chats, which turn one bad
     row in fill_chat into a failure of the whole list. Repeated until nothing new is found.
  5. (Python, AST) Inside one function: a loop that reads lines (readline(), or iterates
     splitlines()/readlines()/stdin) and, in the same loop body, calls sys.exit() or raises a
     new exception outside an except handler. A bare re-raise of an I/O error inside an
     except handler is not a bad-line abort and is not reported.

Output is a list of candidates for a human to review. It is not a pass/fail verdict:
whether the bug type is fixed is decided by repro_check.sh.

Known instances: PB-1 host/peer_main.c, PB-3 host/channel.c
  (object_answer / poteto_channel_match / count_chat_id), PB-8 host/channel.c fill_chat.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

SKIP_DIRS = {".git", "build", "dist", "out", "coverage", "target", "node_modules", "assets"}
CODE_SUFFIXES = {".c", ".h", ".cc", ".cpp", ".hpp", ".py"}

FGETS_RE = re.compile(r"\bfgets\s*\(\s*([A-Za-z_]\w*)\s*,")
BUF_DECL_RE = re.compile(r"\bchar\s+([A-Za-z_]\w*)\s*\[\s*(\d+)\s*\]")
ABORT_RE = re.compile(r"\b(return\s+\d+|exit\s*\(|abort\s*\()")
REJECT_HINT_RE = re.compile(r"rejected line|poteto_apply_say\s*\(")
CONTINUE_RE = re.compile(r"\bcontinue\s*;")

# Loops over objects/rows/messages, then fail-closed on a parse error.
ITEM_LOOP_RE = re.compile(
    r"while\s*\([^)]+\)\s*\{|"
    r"for\s*\([^;]*;[^;]*;[^)]*\)\s*\{"
)
LOOP_KINDS = {
    "loop-return-minus-one-on-item-parse-fail",
    "loop-take-string-fail-return-minus-one",
    "loop-propagates-item-failure-return-minus-one",
}
PARSE_FAIL_RETURN_RE = re.compile(
    r"(take_string|object_answer|json_string_at|poteto_apply_say|poteto_apply_line|"
    r"sscanf|fgets)\s*\([^;]*\)\s*(?:!=\s*0|<\s*0|==\s*NULL)"
)
RETURN_MINUS_ONE_RE = re.compile(r"\breturn\s+-1\s*;")
GOT_LT0_RE = re.compile(r"\bif\s*\(\s*(\w+)\s*<\s*0\s*\)\s*\{?\s*return\s+-1")
# PB-8: take_string(...) != 0 ) { return -1;  (may span lines)
TAKE_STRING_FAIL_RETURN_RE = re.compile(
    r"take_string\s*\([^;]*?\)\s*!=\s*0\s*\)\s*\{\s*return\s+-1\s*;",
    re.S,
)
BRACE_WALK_RE = re.compile(r"match_brace|\*\w+\s*!=\s*'\{'|\*p\s*==\s*'\{'")


def iter_code_files(repo: Path):
    for path in repo.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in CODE_SUFFIXES:
            continue
        # Only directories inside the repo count. Comparing the absolute path would skip
        # every file when the repo itself is located under e.g. .../build/ (PB-13).
        if any(part in SKIP_DIRS for part in path.relative_to(repo).parts[:-1]):
            continue
        yield path


def functions_in_c(text: str):
    """Very small C function splitter: name and body between balanced braces at column 0-ish."""
    # Match "type name(...) {" including static / pointers, start at line beginnings.
    start_re = re.compile(
        r"(?m)^(?:[A-Za-z_][\w\s\*]*?)\b([A-Za-z_]\w*)\s*\([^;]*\)\s*\{"
    )
    for m in start_re.finditer(text):
        name = m.group(1)
        body_start = m.end() - 1  # the '{'
        i = body_start
        depth = 0
        in_str = None
        esc = False
        while i < len(text):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == in_str:
                    in_str = None
            else:
                if ch in ('"', "'"):
                    in_str = ch
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        yield name, m.start(), text[m.start() : i + 1]
                        break
            i += 1


def line_no(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def scan_c_file(path: Path, text: str, repo: Path) -> list[dict]:
    hits = []
    rel = path.relative_to(repo).as_posix()
    funcs = list(functions_in_c(text))
    for name, start, body in funcs:
        fn_line = line_no(text, start)
        decls = {m.group(1): int(m.group(2)) for m in BUF_DECL_RE.finditer(body)}
        for fm in FGETS_RE.finditer(body):
            buf = fm.group(1)
            size = decls.get(buf)
            if size is None or size > 1024:
                continue
            # Aborting the function/process on a rejected line, without skipping.
            if ABORT_RE.search(body) and not (
                CONTINUE_RE.search(body) and "rejected" not in body
            ):
                # Present if parse-fail leads to return/exit rather than continue.
                abort_after = False
                window = body[fm.start() :]
                if REJECT_HINT_RE.search(window) and re.search(
                    r"return\s+[1-9]|exit\s*\(", window
                ):
                    abort_after = True
                if abort_after or (size <= 512 and re.search(r"return\s+3\s*;", body)):
                    hits.append(
                        {
                            "file": rel,
                            "line": fn_line + body[: fm.start()].count("\n"),
                            "function": name,
                            "kind": "fgets-abort-on-bad-line",
                            "detail": f"fgets({buf}) into a {size}-byte buffer; a rejected line aborts the function",
                        }
                    )
        if BRACE_WALK_RE.search(body) and ITEM_LOOP_RE.search(body):
            # Per-item parse failure returns -1 for the whole function.
            if GOT_LT0_RE.search(body) or (
                PARSE_FAIL_RETURN_RE.search(body) and RETURN_MINUS_ONE_RE.search(body)
            ):
                # Skip obvious "invalid top-level input" only helpers if they have no item loop.
                hits.append(
                    {
                        "file": rel,
                        "line": fn_line,
                        "function": name,
                        "kind": "loop-return-minus-one-on-item-parse-fail",
                        "detail": "walks objects/rows and returns -1 when one item fails to parse",
                    }
                )
        # PB-8 extension: loop + take_string failure -> return -1, without requiring a brace walk.
        if ITEM_LOOP_RE.search(body) and TAKE_STRING_FAIL_RETURN_RE.search(body):
            already = any(
                h["function"] == name and h["line"] == fn_line and h["file"] == rel for h in hits
            )
            if not already:
                hits.append(
                    {
                        "file": rel,
                        "line": fn_line,
                        "function": name,
                        "kind": "loop-take-string-fail-return-minus-one",
                        "detail": "loop reads a field with take_string() and returns -1 when it fails",
                    }
                )
    # Heuristic 4: propagate. A looping caller that returns -1 when an already-flagged
    # function of this file fails turns one bad item into a failure of the whole call.
    flagged = {h["function"] for h in hits if h["kind"] in LOOP_KINDS}
    changed = True
    while changed:
        changed = False
        for name, start, body in funcs:
            if name in flagged or not ITEM_LOOP_RE.search(body):
                continue
            callee = next(
                (
                    c
                    for c in sorted(flagged)
                    if re.search(
                        r"\b" + re.escape(c) + r"\s*\([^;]*?\)\s*(?:!=\s*0|<\s*0)\s*\)\s*\{\s*return\s+-1\s*;",
                        body,
                        re.S,
                    )
                ),
                None,
            )
            if callee is None:
                continue
            call = re.search(r"\b" + re.escape(callee) + r"\s*\(", body)
            call_line = line_no(text, start) + body[: call.start()].count("\n")
            hits.append(
                {
                    "file": rel,
                    "line": line_no(text, start),
                    "function": name,
                    "kind": "loop-propagates-item-failure-return-minus-one",
                    "detail": f"loop calls {callee}() (line {call_line}) and returns -1 when one item fails, so one bad item fails the whole call",
                }
            )
            flagged.add(name)
            changed = True
    return hits


def _loop_nodes(loop):
    """Nodes of one loop body, without entering nested functions, classes or lambdas."""
    stack = list(loop.body) + list(loop.orelse)
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        stack.extend(ast.iter_child_nodes(node))


def _in_except_handler(loop, target) -> bool:
    for node in _loop_nodes(loop):
        if isinstance(node, ast.ExceptHandler):
            for inner in ast.walk(node):
                if inner is target:
                    return True
    return False


def scan_python_file(path: Path, text: str, repo: Path) -> list[dict]:
    hits = []
    rel = path.relative_to(repo).as_posix()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return hits
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for loop in ast.walk(fn):
            if not isinstance(loop, (ast.For, ast.While)):
                continue
            reads_lines = False
            if isinstance(loop, ast.For):
                it = ast.unparse(loop.iter)
                reads_lines = any(k in it for k in ("splitlines", "readlines", "stdin"))
            aborts = []
            for node in _loop_nodes(loop):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "readline"
                ):
                    reads_lines = True
                if isinstance(node, ast.Call) and ast.unparse(node.func) in ("sys.exit", "exit"):
                    aborts.append(node)
                elif isinstance(node, ast.Raise) and node.exc is not None and not _in_except_handler(loop, node):
                    aborts.append(node)
            if reads_lines and aborts:
                hits.append(
                    {
                        "file": rel,
                        "line": aborts[0].lineno,
                        "function": fn.name,
                        "kind": "python-exit-on-bad-line",
                        "detail": f"loop at line {loop.lineno} reads lines and exits or raises instead of skipping a bad line",
                    }
                )
    return hits


def main() -> int:
    repo_arg = sys.argv[1] if len(sys.argv) > 1 else ""
    script_dir = Path(__file__).resolve().parent
    if repo_arg:
        repo = Path(repo_arg).resolve()
    elif (Path.cwd() / "host" / "channel.c").is_file():
        repo = Path.cwd()
    elif (script_dir / "../../../host/channel.c").is_file():
        repo = (script_dir / "../../..").resolve()
    else:
        print("usage: dup_detect.py /path/to/potetobot", file=sys.stderr)
        return 2
    if not (repo / "host" / "channel.c").is_file():
        print(f"ERROR: {repo} does not look like potetobot (missing host/channel.c)", file=sys.stderr)
        return 2

    hits: list[dict] = []
    scanned = 0
    for path in iter_code_files(repo):
        scanned += 1
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if path.suffix.lower() in {".c", ".h", ".cc", ".cpp", ".hpp"}:
            hits.extend(scan_c_file(path, text, repo))
        elif path.suffix.lower() == ".py":
            hits.extend(scan_python_file(path, text, repo))

    # Dedup by file+line+kind
    seen = set()
    unique = []
    for h in hits:
        key = (h["file"], h["line"], h["kind"], h["function"])
        if key in seen:
            continue
        seen.add(key)
        unique.append(h)

    unique.sort(key=lambda h: (h["file"], h["line"], h["kind"]))
    print(f"== type: one-bad-item-fails-all  (duplicate scan)")
    print(f"repo: {repo}")
    print(f"scanned files: {scanned}")
    if scanned == 0:
        print("ERROR: no code files were scanned; the scan could not run", file=sys.stderr)
        return 2
    if not unique:
        print("No candidates.")
        return 0
    print(f"{len(unique)} candidate(s):")
    for h in unique:
        print(f"  {h['file']}:{h['line']}  {h['function']}  [{h['kind']}]")
        print(f"    {h['detail']}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
