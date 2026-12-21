#!/usr/bin/env bash
# Test suite for scripts/run-self-tests.sh (issue #712).
#
# Usage: ./scripts/tests/test-run-self-tests.sh
#
# `npm run lint:checks` used to name every Python self-test by hand on one
# JSON line. `scripts/run-self-tests.sh` replaced that list with discovery,
# and this suite pins the discovery, so a self-test cannot regress into
# dropping out of the run silently -- the near miss only review caught in
# #353.
#
# Everything runs in `mktemp -d` sandboxes, each a throwaway `git init` repo
# of synthetic test_*.py files, with the real runner pointed at it through
# $REPO_ROOT. Nothing touches the real repo and no real self-test runs; `git
# add` is all a sandbox needs, since the runner reads the index.
#
# What is pinned here, and why each one matters:
#
#   A. the happy path: every guarded test_*.py runs, at any depth under
#      verification/, in sorted order, each one printed before it runs; a
#      guard outranks a cocotb import; a non-test_*.py is never matched
#   B. a cocotb testbench module (no guard, imports cocotb) is skipped
#   C. a guarded self-test that fails stops the run with that exit code and
#      the ones after it do not run -- the `&&` semantics the hand list had
#   D. THE #712 INVARIANT: a tracked test_*.py with neither the guard nor a
#      cocotb import fails the step, naming the file
#   E. only tracked files are found: an untracked test_*.py does not run,
#      and runs once added
#   F. verification/records/ is excluded both ways: not run, and not held to
#      the guard-or-cocotb rule
#   H. classification is by parsing, not grepping (the Judge's #716 finding):
#      a main guard or a cocotb import shown inside a docstring does not
#      classify a file, a real `import cocotb, sys` does, and a guard nested
#      under a function or an `if` is not module-level
#   G. the fail-closed exits a green build can never exercise: a $REPO_ROOT
#      that is not a git work tree, and a repo with no tracked test_*.py
#
# Exit 0 = all pass, 1 = one or more failures.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUNNER="$REPO_ROOT/scripts/run-self-tests.sh"

PASS=0
FAIL=0

RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

ok()  { PASS=$((PASS + 1)); printf "  ${GREEN}✓${NC} %s\n" "$1"; }
bad() { FAIL=$((FAIL + 1)); printf "  ${RED}✗${NC} %s\n" "$1"; [[ -n "${2:-}" ]] && printf "      %s\n" "$2"; }

assert_eq() { # <label> <expected> <actual>
    if [[ "$2" == "$3" ]]; then ok "$1"; else bad "$1" "expected [$2], got [$3]"; fi
}
assert_contains() { # <label> <needle> <haystack>
    if [[ "$3" == *"$2"* ]]; then ok "$1"; else bad "$1" "expected to contain [$2], got [$3]"; fi
}
assert_not_contains() { # <label> <needle> <haystack>
    if [[ "$3" != *"$2"* ]]; then ok "$1"; else bad "$1" "expected NOT to contain [$2], got [$3]"; fi
}
ran_lines() { printf '%s\n' "$out" | grep -E '^RAN ' || true; }

[[ -x "$RUNNER" ]] || { printf "${RED}FATAL${NC}: %s is missing or not executable\n" "$RUNNER"; exit 1; }
command -v git >/dev/null || { printf '%sFATAL%s: git is required\n' "$RED" "$NC"; exit 1; }

TMPROOT="$(mktemp -d)"
trap 'rm -rf "$TMPROOT"' EXIT

write_py() { # <path relative to the sandbox> <source lines...>
    local rel=$1
    shift
    mkdir -p "$SANDBOX/$(dirname "$rel")"
    printf '%s\n' "$@" >"$SANDBOX/$rel"
}

guarded() { # <path> <name> [exit-code]: a self-test that prints "RAN <name>"
    write_py "$1" 'if __name__ == "__main__":' "    print(\"RAN $2\")" "    raise SystemExit(${3:-0})"
}

run_runner() { # sets $out and $rc
    out="$(REPO_ROOT="$SANDBOX" "$RUNNER" 2>&1)"
    rc=$?
}

SANDBOX_SEQ=0
new_sandbox() { # a fresh empty git repo; its index is the runner's view
    SANDBOX_SEQ=$((SANDBOX_SEQ + 1))
    SANDBOX="$TMPROOT/repo-$SANDBOX_SEQ"
    mkdir -p "$SANDBOX"
    git -C "$SANDBOX" init -q
}

# ---------------------------------------------------------------------------
echo "(A) happy path, (B) cocotb module, (E) untracked, (F) records/"
new_sandbox
guarded verification/test_zeta.py zeta
guarded verification/test_alpha.py alpha
guarded verification/gate-level/test_mid.py mid
write_py verification/test_both.py \
    'def unused():' \
    '    import cocotb' \
    'if __name__ == "__main__":' \
    '    print("RAN both")'
write_py verification/test_cocotb_module.py \
    'raise SystemExit("the cocotb testbench module must not run here")' \
    'import cocotb' \
    'from cocotb.clock import Clock'
guarded verification/check_not_a_test.py not-a-test
guarded verification/test_untracked.py untracked
guarded verification/records/drc-lvs/test_frozen.py frozen
write_py verification/records/drc-lvs/test_frozen_bare.py 'print("RAN frozen-bare")'
# `-f`: a global excludes file on the host must not empty the index.
git -C "$SANDBOX" add -f -- verification/test_zeta.py verification/test_alpha.py \
    verification/gate-level verification/test_both.py verification/test_cocotb_module.py \
    verification/check_not_a_test.py verification/records
run_runner

assert_eq "(a) exit 0" 0 "$rc"
assert_eq "(b) every guarded self-test ran, in sorted order, nested ones included" \
    "RAN mid
RAN alpha
RAN both
RAN zeta" "$(ran_lines)"
assert_contains "(c) each file is printed before it runs, nested" "== python3 verification/gate-level/test_mid.py" "$out"
assert_contains "(d) ...and top-level" "== python3 verification/test_zeta.py" "$out"
assert_contains "(e) a cocotb testbench module is reported as skipped" "skip verification/test_cocotb_module.py" "$out"
assert_not_contains "(f) ...and it did not run" "must not run here" "$out"
assert_not_contains "(g) a non-test_*.py with a guard is not matched" "not-a-test" "$out"
assert_not_contains "(h) an untracked test_*.py does not run" "untracked" "$out"
assert_not_contains "(i) a tracked test_*.py under verification/records/ does not run" "RAN frozen" "$out"
assert_not_contains "(j) ...and records/ is not held to the guard-or-cocotb rule" "test_frozen_bare" "$out"

git -C "$SANDBOX" add -f -- verification/test_untracked.py
run_runner
assert_eq "(k) exit 0 once that file is tracked" 0 "$rc"
assert_contains "(l) the same file runs once it is tracked" "RAN untracked" "$out"

# ---------------------------------------------------------------------------
echo "(C) a failing self-test is fatal"
new_sandbox
guarded verification/test_aaa_first.py first
guarded verification/test_bbb_broken.py broken 3
guarded verification/test_ccc_after.py after
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(m) the run stops with the self-test's own exit code" 3 "$rc"
assert_contains "(n) the ones before it ran" "RAN first" "$out"
assert_contains "(o) the failing one is named" "FAIL: verification/test_bbb_broken.py" "$out"
assert_not_contains "(p) the ones after it did not run" "after" "$out"

# ---------------------------------------------------------------------------
echo "(D) a tracked test_*.py that is neither a self-test nor a cocotb module"
new_sandbox
guarded verification/test_fine.py fine
write_py verification/test_bare.py 'print("RAN bare")'
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(q) exit 1" 1 "$rc"
assert_contains "(r) the file is named" "FAIL: verification/test_bare.py" "$out"
assert_not_contains "(s) it is not run" "RAN bare" "$out"
assert_contains "(t) the runnable self-tests still ran" "RAN fine" "$out"

# ---------------------------------------------------------------------------
echo "(H) classification parses the file; text inside a string classifies nothing"
new_sandbox
write_py verification/test_doc_guard.py \
    '"""Usage:' \
    '' \
    'if __name__ == "__main__":' \
    '    run()' \
    '"""' \
    'def test_x():' \
    '    print("RAN doc-guard")'
git -C "$SANDBOX" add -f -- verification
run_runner
assert_eq "(w) a column-zero guard inside a docstring does not classify the file: exit 1" 1 "$rc"
assert_contains "(x) ...and the file is named" "FAIL: verification/test_doc_guard.py" "$out"
assert_not_contains "(y) ...and it is not run" "== python3" "$out"

new_sandbox
write_py verification/test_doc_cocotb.py \
    '"""A testbench module would say:' \
    '    import cocotb' \
    '"""' \
    'def test_x():' \
    '    pass'
git -C "$SANDBOX" add -f -- verification
run_runner
assert_eq "(z) an indented cocotb import inside a docstring does not classify the file: exit 1" 1 "$rc"
assert_contains "(aa) ...and the file is named" "FAIL: verification/test_doc_cocotb.py" "$out"
assert_not_contains "(ab) ...and it is not reported as skipped" "skip verification" "$out"

new_sandbox
write_py verification/test_multi_import.py 'import cocotb, sys' 'def test_x():' '    pass'
write_py verification/test_from_sub.py 'from cocotb.triggers import Timer'
write_py verification/test_lookalike.py 'import cocotbext' 'def test_x():' '    pass'
git -C "$SANDBOX" add -f -- verification/test_multi_import.py verification/test_from_sub.py
run_runner
assert_eq "(ac) \`import cocotb, sys\` and \`from cocotb.x import y\` classify as cocotb modules: exit 0" 0 "$rc"
assert_contains "(ad) ...skipped" "skip verification/test_multi_import.py" "$out"
git -C "$SANDBOX" add -f -- verification/test_lookalike.py
run_runner
assert_eq "(ae) \`import cocotbext\` is not cocotb: exit 1" 1 "$rc"
assert_contains "(af) ...and the file is named" "FAIL: verification/test_lookalike.py" "$out"

new_sandbox
write_py verification/test_nested_guard.py \
    'def f():' \
    '    if __name__ == "__main__":' \
    '        print("RAN nested")'
git -C "$SANDBOX" add -f -- verification
run_runner
assert_eq "(ag) a guard nested in a function is not module-level: exit 1" 1 "$rc"

new_sandbox
write_py verification/test_single_quote.py "if __name__ == '__main__':" "    print('RAN single')"
write_py verification/test_reversed.py "if '__main__' == __name__:" "    print('RAN reversed')"
git -C "$SANDBOX" add -f -- verification
run_runner
assert_eq "(ah) single-quoted and reversed guards classify: exit 0" 0 "$rc"
assert_contains "(ai) ...the single-quoted one ran" "RAN single" "$out"
assert_contains "(aj) ...and the reversed one ran" "RAN reversed" "$out"

new_sandbox
write_py verification/test_broken.py 'def (:'
git -C "$SANDBOX" add -f -- verification
run_runner
assert_eq "(ak) a syntactically broken file is run, so the step fails: exit 1" 1 "$rc"
assert_contains "(al) ...naming the file" "FAIL: verification/test_broken.py" "$out"

# ---------------------------------------------------------------------------
echo "(G) fail-closed exits"
SANDBOX="$TMPROOT/not-a-repo"
mkdir -p "$SANDBOX/verification"
run_runner
assert_eq '(u) a $REPO_ROOT outside any git work tree exits 1' 1 "$rc"

new_sandbox
git -C "$SANDBOX" add -f -- verification 2>/dev/null
run_runner
assert_eq "(v) a repo with no tracked test_*.py exits 1" 1 "$rc"

# ---------------------------------------------------------------------------
echo
echo "Results: $PASS passed, $FAIL failed"
if [[ "$FAIL" -gt 0 ]]; then
    exit 1
fi
exit 0
