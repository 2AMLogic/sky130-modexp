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
# $REPO_ROOT (or, for the default path, a copy of the runner living in it).
# Nothing touches the real repo and no real self-test runs; `git add` is all a
# sandbox needs, since the runner reads the index.
#
# What is pinned here, and why each one matters:
#
#   A. the happy path: every guarded test_*.py runs, at any depth under
#      verification/, in sorted order, each one printed before it runs; a
#      guard outranks a cocotb import; a non-test_*.py is never matched
#   B. a cocotb testbench module (no guard, imports cocotb) is skipped
#   C. a guarded self-test that fails stops the run with that exit code and
#      the ones after it do not run -- the `&&` semantics the hand list had;
#      one killed by a signal stops it with 128 + the signal, the status the
#      shell loop reported (issue #829 moved that loop into Python)
#   D. THE #712 INVARIANT: a tracked test_*.py with neither the guard nor a
#      cocotb import fails the step, naming the file -- every such file in
#      one pass, whatever its shape, none of them run or skipped
#   E. only tracked files are found: an untracked test_*.py does not run,
#      and runs once added
#   F. verification/records/ is excluded both ways: not run, and not held to
#      the guard-or-cocotb rule
#   I. a checkout path containing spaces, in the directory and in a file
#      name, is one path end to end (issue #829)
#   J. what a self-test sees of the repo root, as the shell loop left it: its
#      working directory and $PWD naming it, and an inherited $REPO_ROOT
#      handed on resolved to the top level (issue #829; a plain os.chdir and
#      a pass-through environ both silently changed this)
#   H. classification is by parsing, not grepping (the Judge's #716 finding):
#      a main guard or a cocotb import shown inside a docstring does not
#      classify a file, a real `import cocotb, sys` does, and a guard nested
#      under a function or an `if` is not module-level; the negative shapes
#      sit in D's sandbox, where one run names them all
#   G. the fail-closed exits a green build can never exercise: a $REPO_ROOT
#      that is not a git work tree, a repo with no tracked test_*.py, and a
#      `git ls-files` that fails -- reported as that failure, never read as
#      an empty index
#   K. with $REPO_ROOT unset the runner never asks Git for the top level; an
#      inherited one, exported empty included, still does (issue #842)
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
launched_lines() { printf '%s\n' "$out" | grep -E '^== python3 ' || true; }
skipped_lines() { printf '%s\n' "$out" | grep -E '^-- skip ' || true; }

[[ -x "$RUNNER" ]] || { printf "${RED}FATAL${NC}: %s is missing or not executable\n" "$RUNNER"; exit 1; }
command -v git >/dev/null || { printf '%sFATAL%s: git is required\n' "$RED" "$NC"; exit 1; }
REAL_GIT="$(command -v git)"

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
new_sandbox() { # a fresh empty git repo, "$TMPROOT/$1" (default repo-<n>); its index is the runner's view
    SANDBOX="$TMPROOT/${1:-repo-$((SANDBOX_SEQ + 1))}"
    SANDBOX_SEQ=$((SANDBOX_SEQ + 1))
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

new_sandbox
guarded verification/test_aaa_first.py first
write_py verification/test_bbb_signal.py \
    'import os, signal' \
    'if __name__ == "__main__":' \
    '    os.kill(os.getpid(), signal.SIGTERM)'
guarded verification/test_ccc_after.py after
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(am) a self-test killed by a signal ends the run with the shell's status for it, 128 + 15" 143 "$rc"
assert_contains "(an) ...naming the file" "FAIL: verification/test_bbb_signal.py exited 143" "$out"
assert_not_contains "(ao) ...and the ones after it did not run" "after" "$out"

# ---------------------------------------------------------------------------
echo "(D) a tracked test_*.py that is neither a self-test nor a cocotb module, every shape of it named in one pass"
new_sandbox
guarded verification/test_fine.py fine
write_py verification/test_bare.py 'print("RAN bare")'
write_py verification/test_doc_guard.py \
    '"""Usage:' \
    '' \
    'if __name__ == "__main__":' \
    '    run()' \
    '"""' \
    'def test_x():' \
    '    print("RAN doc-guard")'
write_py verification/test_doc_cocotb.py \
    '"""A testbench module would say:' \
    '    import cocotb' \
    '"""' \
    'def test_x():' \
    '    pass'
write_py verification/test_nested_guard.py \
    'def f():' \
    '    if __name__ == "__main__":' \
    '        print("RAN nested")'
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(q) exit 1" 1 "$rc"
assert_contains "(r) the bare file is named" "FAIL: verification/test_bare.py" "$out"
assert_contains "(w) ...and a file whose only guard is inside a docstring" "FAIL: verification/test_doc_guard.py" "$out"
assert_contains "(z) ...and one whose only cocotb import is inside a docstring" "FAIL: verification/test_doc_cocotb.py" "$out"
assert_contains "(ag) ...and one whose guard is nested in a function" "FAIL: verification/test_nested_guard.py" "$out"
assert_eq "(s) the runnable self-test alone is launched" "== python3 verification/test_fine.py" "$(launched_lines)"
assert_eq "(ab) nothing is reported as a cocotb skip" "" "$(skipped_lines)"
assert_contains "(t) the runnable self-tests still ran" "RAN fine" "$out"

# ---------------------------------------------------------------------------
echo "(H) classification parses the file: a real guard or cocotb import classifies, a lookalike does not, and a file that does not parse is run"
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
echo "(I) a checkout path containing spaces"
new_sandbox "repo with spaces"
guarded verification/test_plain.py plain
guarded "verification/test_with space.py" with-space
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(ap) a checkout under a path containing spaces exits 0" 0 "$rc"
assert_contains "(aq) ...a self-test whose own name contains a space is launched as one path" "== python3 verification/test_with space.py" "$out"
assert_eq "(ar) ...and they ran, in Git's order" "RAN plain
RAN with-space" "$(ran_lines)"

# ---------------------------------------------------------------------------
echo "(J) what a self-test sees of the repo root: its cwd, \$PWD and \$REPO_ROOT"
new_sandbox
write_py verification/test_root.py \
    'import os' \
    'if __name__ == "__main__":' \
    '    real = os.path.realpath' \
    '    root = os.environ["REPO_ROOT"]' \
    '    print("RAN cwd", real(os.getcwd()) == real(root), real(os.environ["PWD"]) == real(root),' \
    '        real(os.environ["OLDPWD"]) != real(root))' \
    '    print("RAN root", root)'
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(aw) its working directory and \$PWD name the repo root and \$OLDPWD does not: exit 0" 0 "$rc"
assert_contains "(ax) ...as the shell cd left them" "RAN cwd True True True" "$out"

# A relative $REPO_ROOT, given from inside the sandbox.
out="$(cd "$SANDBOX/verification" && REPO_ROOT=.. "$RUNNER" 2>&1)"
rc=$?
assert_eq "(ay) a relative \$REPO_ROOT is honoured: exit 0" 0 "$rc"
assert_eq "(az) ...and the self-tests inherit it resolved, naming the top level" \
    "$(cd "$SANDBOX" && pwd -P)" "$(printf '%s\n' "$out" | sed -n 's/^RAN root //p')"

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

new_sandbox
guarded verification/test_hidden.py hidden
git -C "$SANDBOX" add -f -- verification
# A `git` first on $PATH whose `ls-files` fails; every other subcommand is
# the real one, so the run gets as far as the listing.
mkdir -p "$SANDBOX/bin"
# shellcheck disable=SC2016  # $1 and $@ are the shim's own, not this suite's
printf '#!/usr/bin/env bash\n[ "$1" != ls-files ] || { echo "simulated: index unreadable" >&2; exit 128; }\nexec "%s" "$@"\n' \
    "$REAL_GIT" >"$SANDBOX/bin/git"
chmod +x "$SANDBOX/bin/git"
out="$(PATH="$SANDBOX/bin:$PATH" REPO_ROOT="$SANDBOX" "$RUNNER" 2>&1)"
rc=$?
assert_eq "(as) a failing git ls-files exits 1" 1 "$rc"
assert_contains "(at) ...and is reported as the Git failure it is" "FAIL: git ls-files exited 128" "$out"
assert_not_contains "(au) ...not as a repo holding no self-test" "no tracked test_*.py" "$out"
assert_not_contains "(av) ...and nothing ran from the failed listing" "RAN hidden" "$out"

# ---------------------------------------------------------------------------
echo "(K) with \$REPO_ROOT unset, Git is not asked for the top level"
new_sandbox
guarded verification/test_default.py default
git -C "$SANDBOX" add -f -- verification
# The default path enters the repo the runner lives in, so the copy that runs
# lives in the sandbox; the real runner would enter the real repo. A `git`
# first on $PATH whose `rev-parse` fails stands in for the lookup: consulting
# the top level fails the run.
mkdir -p "$SANDBOX/scripts" "$SANDBOX/bin"
cp "$REPO_ROOT/scripts/run-self-tests.py" "$REPO_ROOT/scripts/run-self-tests.sh" "$SANDBOX/scripts/"
# shellcheck disable=SC2016  # $1 and $@ are the shim's own, not this suite's
printf '#!/usr/bin/env bash\n[ "$1" != rev-parse ] || { echo "simulated: no top level" >&2; exit 128; }\nexec "%s" "$@"\n' \
    "$REAL_GIT" >"$SANDBOX/bin/git"
chmod +x "$SANDBOX/bin/git"
out="$(PATH="$SANDBOX/bin:$PATH" env -u REPO_ROOT "$SANDBOX/scripts/run-self-tests.sh" 2>&1)"
rc=$?
assert_eq "(ba) with \$REPO_ROOT unset the run does without the top level: exit 0" 0 "$rc"
assert_contains "(bb) ...and the self-test ran" "RAN default" "$out"

out="$(PATH="$SANDBOX/bin:$PATH" REPO_ROOT="$SANDBOX" "$SANDBOX/scripts/run-self-tests.sh" 2>&1)"
rc=$?
assert_eq "(bc) an inherited \$REPO_ROOT still goes through the top-level lookup: exit 1" 1 "$rc"
assert_contains "(bd) ...reported as the work-tree failure it is" "FAIL: not inside a git work tree" "$out"
assert_not_contains "(be) ...and nothing ran" "RAN default" "$out"

out="$(PATH="$SANDBOX/bin:$PATH" REPO_ROOT="" "$SANDBOX/scripts/run-self-tests.sh" 2>&1)"
rc=$?
assert_eq "(bf) an exported empty \$REPO_ROOT is inherited too: exit 1" 1 "$rc"
assert_contains "(bg) ...with the same diagnostic" "FAIL: not inside a git work tree" "$out"

# ---------------------------------------------------------------------------
echo
echo "Results: $PASS passed, $FAIL failed"
if [[ "$FAIL" -gt 0 ]]; then
    exit 1
fi
exit 0
