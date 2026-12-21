#!/usr/bin/env bash
#
# scripts/run-self-tests.sh -- discover and run the tracked Python self-tests
# under verification/, so `npm run lint:checks` gates a new self-test without
# an edit to package.json (issue #712: the glob-over-list decision of issue
# #525, applied to the hand-kept list that used to sit on that one JSON line,
# where every PR adding a self-test conflicted with every other).
#
# A self-test is a tracked test_*.py under verification/ (the frozen evidence
# under verification/records/ excluded) with a module-level
# `if __name__ == "__main__":` statement. A tracked test_*.py with no guard
# that imports cocotb is a testbench module for the cross-check leg, and is
# skipped. A tracked test_*.py with neither would drop out of this run
# silently, so it fails the step instead.
#
# The guard and the import are found by parsing the file (`ast`), not by
# grepping its lines, so an example inside a docstring or comment can never
# satisfy either check. A file that does not parse is run as a self-test, so
# the interpreter's own SyntaxError fails the step.
#
# Tracked files only (`git ls-files`): a brand-new self-test joins `npm run
# lint` once it is `git add`ed; CI is unaffected. Each file is printed before
# it runs, and the first failure stops the run, as `&&` did in the old chain.
#
# Usage: ./scripts/run-self-tests.sh
#   exit 0 all passed; else the first failing self-test's exit code, or 1.
# The repo root is $REPO_ROOT, else the repo this script lives in.

set -uo pipefail

cd "${REPO_ROOT:-"$(dirname "${BASH_SOURCE[0]}")/.."}" || exit 1
REPO_ROOT="$(git rev-parse --show-toplevel)" || { echo "FAIL: not inside a git work tree" >&2; exit 1; }

# classify <file>: prints "main" (module-level `if __name__ == "__main__":`,
# which outranks a cocotb import), "cocotb" (an import statement of cocotb or
# a cocotb submodule), "syntax" (does not parse), or "none".
classify() {
    python3 -I -c '
import ast, sys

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

try:
    with open(sys.argv[1], "rb") as fh:
        tree = ast.parse(fh.read(), sys.argv[1])
except (SyntaxError, ValueError):
    print("syntax")
    raise SystemExit(0)
if any(is_main_guard(n) for n in tree.body):
    print("main")
elif any((isinstance(n, ast.Import) and any(is_cocotb(a.name) for a in n.names))
         or (isinstance(n, ast.ImportFrom) and n.level == 0 and n.module and is_cocotb(n.module))
         for n in ast.walk(tree)):
    print("cocotb")
else:
    print("none")
' "$1"
}

mapfile -d '' -t candidates < <(
    git ls-files -z -- ':(glob)verification/**/test_*.py' ':(exclude)verification/records/**'
)
if (( ${#candidates[@]} == 0 )); then
    echo "FAIL: no tracked test_*.py under verification/ was found" >&2
    exit 1
fi

unclassified=()
for f in "${candidates[@]}"; do
    kind="$(classify "$f")" || { echo "FAIL: could not classify $f" >&2; exit 1; }
    case "$kind" in
        main | syntax)
            echo "== python3 $f"
            python3 "$f" || { rc=$?; echo "FAIL: $f exited $rc" >&2; exit "$rc"; }
            ;;
        cocotb)
            echo "-- skip $f (cocotb testbench module)"
            ;;
        none)
            unclassified+=("$f")
            ;;
        *)
            echo "FAIL: could not classify $f" >&2
            exit 1
            ;;
    esac
done

if (( ${#unclassified[@]} > 0 )); then
    for f in "${unclassified[@]}"; do
        echo "FAIL: $f is a tracked test_*.py under verification/ with neither an \`if __name__ == \"__main__\":\` guard nor a cocotb import -- add the guard so it runs here, or the import if it is a cocotb testbench module" >&2
    done
    exit 1
fi
