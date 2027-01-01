#!/usr/bin/env python3
"""Discover and run the tracked Python self-tests under verification/, so
`npm run lint:checks` gates a new self-test without an edit to package.json
(issue #712: the glob-over-list decision of issue #525, applied to the
hand-kept list that used to sit on that one JSON line, where every PR adding
a self-test conflicted with every other).

`scripts/run-self-tests.sh`, the entry point package.json, CI, the fixture
suite and verification/README.md name, execs this file under `python3 -I`.
One interpreter parses every candidate and dispatches on the classifier's
return value; the Bash loop it replaced (issue #829) started an isolated
interpreter per file.

A self-test is a tracked test_*.py under verification/ (the frozen evidence
under verification/records/ excluded) with a module-level
`if __name__ == "__main__":` statement. A tracked test_*.py with no guard
that imports cocotb is a testbench module for the cross-check leg, and is
skipped. A tracked test_*.py with neither would drop out of this run
silently, so it fails the step instead.

The guard and the import are found by parsing the file (`ast`), not by
grepping its lines, so an example inside a docstring or comment can never
satisfy either check. A file that does not parse is run as a self-test, so
the interpreter's own SyntaxError fails the step.

Tracked files only (`git ls-files`): a brand-new self-test joins `npm run
lint` once it is `git add`ed; CI is unaffected. Each self-test runs in an
ordinary child interpreter of its own, is printed before it runs, and the
first failure stops the run with that child's status, as `&&` did in the
old chain.

Usage: ./scripts/run-self-tests.sh
  exit 0 all passed; else the first failing self-test's exit code, or 1.
The repo root is $REPO_ROOT, else the repo this script lives in.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

LS_FILES = [
    "git", "ls-files", "-z", "--",
    ":(glob)verification/**/test_*.py",
    ":(exclude)verification/records/**",
]
UNCLASSIFIED = (
    "is a tracked test_*.py under verification/ with neither an "
    '`if __name__ == "__main__":` guard nor a cocotb import -- add the '
    "guard so it runs here, or the import if it is a cocotb testbench module"
)


def is_main_guard(node):
    if not isinstance(node, ast.If):
        return False
    t = node.test
    if not (isinstance(t, ast.Compare) and len(t.ops) == 1 and isinstance(t.ops[0], ast.Eq)):
        return False
    sides = [t.left, t.comparators[0]]
    return (any(isinstance(n, ast.Name) and n.id == "__name__" for n in sides)
            and any(isinstance(n, ast.Constant) and n.value == "__main__" for n in sides))


def is_cocotb(name):
    return name == "cocotb" or name.startswith("cocotb.")


def classify(path):
    """Return "run" (module-level `if __name__ == "__main__":`, which outranks
    a cocotb import, or the file does not parse), "cocotb" (an import statement
    of cocotb or a cocotb submodule), or "none"."""
    try:
        tree = ast.parse(Path(path).read_bytes(), path)
    except (SyntaxError, ValueError):
        return "run"
    if any(is_main_guard(n) for n in tree.body):
        return "run"
    if any((isinstance(n, ast.Import) and any(is_cocotb(a.name) for a in n.names))
           or (isinstance(n, ast.ImportFrom) and n.level == 0 and n.module and is_cocotb(n.module))
           for n in ast.walk(tree)):
        return "cocotb"
    return "none"


def shell_status(returncode):
    """What `$?` held in the shell loop this replaced: the child's exit code,
    or 128 + the number of the signal that killed it (`subprocess` reports
    that as a negative returncode)."""
    return 128 - returncode if returncode < 0 else returncode


def fail(message, status=1):
    print(f"FAIL: {message}", file=sys.stderr, flush=True)
    sys.exit(status)


def enter(root):
    """`cd root` as the shell loop's `cd` did it: the working directory changes
    and $PWD / $OLDPWD follow, so a self-test that resolves a path through
    $PWD sees the repo root, not wherever the runner was started from."""
    previous = os.environ.get("PWD") or os.getcwd()
    try:
        os.chdir(root)
    except OSError as exc:
        fail(f"could not enter {root}: {exc.strerror}")
    os.environ["PWD"], os.environ["OLDPWD"] = os.getcwd(), previous


def main():
    enter(os.environ.get("REPO_ROOT") or Path(__file__).resolve().parent.parent)

    if "REPO_ROOT" in os.environ:
        # An inherited $REPO_ROOT stays exported for the self-tests, naming the
        # top level now, as the shell's own
        # `REPO_ROOT="$(git rev-parse --show-toplevel)"` left it: a relative one
        # passed through as given is resolved by each child against its own
        # working directory (verification/_repo_utils.py).
        probe = subprocess.run(["git", "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE)
        if probe.returncode != 0:
            fail("not inside a git work tree")
        os.environ["REPO_ROOT"] = os.fsdecode(probe.stdout.rstrip(b"\n"))

    listed = subprocess.run(LS_FILES, stdout=subprocess.PIPE)
    if listed.returncode != 0:
        fail(f"git ls-files exited {listed.returncode}; its output is not used")

    # An unmerged path is listed once per index stage, but is one working-tree
    # file: keep the first of each, in Git's order.
    candidates = list(dict.fromkeys(p for p in os.fsdecode(listed.stdout).split("\0") if p))
    if not candidates:
        fail("no tracked test_*.py under verification/ was found")

    unclassified = []
    for path in candidates:
        try:
            kind = classify(path)
        except OSError as exc:
            fail(f"could not classify {path}: {exc.strerror}")
        if kind == "run":
            print(f"== python3 {path}", flush=True)
            child = subprocess.run([sys.executable, path])
            if child.returncode != 0:
                status = shell_status(child.returncode)
                fail(f"{path} exited {status}", status)
        elif kind == "cocotb":
            print(f"-- skip {path} (cocotb testbench module)", flush=True)
        else:
            unclassified.append(path)

    if unclassified:
        fail("\nFAIL: ".join(f"{path} {UNCLASSIFIED}" for path in unclassified))


if __name__ == "__main__":
    main()
