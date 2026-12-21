#!/usr/bin/env bash
#
# scripts/run-self-tests.sh -- discover and run the tracked Python self-tests
# under verification/, so `npm run lint:checks` gates a new self-test without
# an edit to package.json (issue #712: the glob-over-list decision of issue
# #525, applied to the hand-kept list that used to sit on that one JSON line,
# where every PR adding a self-test conflicted with every other).
#
# A self-test is a tracked test_*.py under verification/ (the frozen evidence
# under verification/records/ excluded) with an `if __name__ == "__main__":`
# guard at column 0. A tracked test_*.py with no guard that imports cocotb is
# a testbench module for the cross-check leg, and is skipped. A tracked
# test_*.py with neither would drop out of this run silently, so it fails the
# step instead.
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

guard='^if __name__ == "__main__":'
cocotb='^[[:space:]]*(import cocotb([[:space:].]|$)|from cocotb([[:space:].]|$))'

mapfile -d '' -t candidates < <(
    git ls-files -z -- ':(glob)verification/**/test_*.py' ':(exclude)verification/records/**'
)
if (( ${#candidates[@]} == 0 )); then
    echo "FAIL: no tracked test_*.py under verification/ was found" >&2
    exit 1
fi

unclassified=()
for f in "${candidates[@]}"; do
    if grep -q -E "$guard" "$f"; then
        echo "== python3 $f"
        python3 "$f" || { rc=$?; echo "FAIL: $f exited $rc" >&2; exit "$rc"; }
    elif grep -q -E "$cocotb" "$f"; then
        echo "-- skip $f (cocotb testbench module)"
    else
        unclassified+=("$f")
    fi
done

if (( ${#unclassified[@]} > 0 )); then
    for f in "${unclassified[@]}"; do
        echo "FAIL: $f is a tracked test_*.py under verification/ with neither an \`if __name__ == \"__main__\":\` guard nor a cocotb import -- add the guard so it runs here, or the import if it is a cocotb testbench module" >&2
    done
    exit 1
fi
