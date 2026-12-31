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
#      guard outranks a cocotb import, single-quoted or reversed alike; a
#      non-test_*.py is never matched
#   B. a cocotb testbench module (no guard, imports cocotb, as `import
#      cocotb, sys` or `from cocotb.x import y`) is skipped
#   C. a guarded self-test that fails stops the run with that exit code and
#      the ones after it do not run -- the `&&` semantics the hand list had;
#      one killed by a signal stops it with 128 + the signal, the status the
#      shell loop reported (issue #829 moved that loop into Python)
#   D. THE #712 INVARIANT: a tracked test_*.py with neither the guard nor a
#      cocotb import fails the step, naming the file -- every such file in
#      one pass, whatever its shape (a lookalike `import cocotbext` is one),
#      none of them run or skipped
#   E. only tracked files are found: an untracked test_*.py does not run,
#      and runs once added
#   F. verification/records/ is excluded both ways: not run, and not held to
#      the guard-or-cocotb rule
#   I. a checkout path containing spaces, in the directory and in a file
#      name, is one path end to end (issue #829); A's sandbox is such a
#      checkout
#   J. what a self-test sees of the repo root, as the shell loop left it: its
#      working directory and $PWD naming it, and an inherited $REPO_ROOT
#      handed on resolved to the top level (issue #829; a plain os.chdir and
#      a pass-through environ both silently changed this)
#   H. classification is by parsing, not grepping (the Judge's #716 finding):
#      a main guard or a cocotb import shown inside a docstring does not
#      classify a file, and a guard nested under a function or an `if` is
#      not module-level; the negative shapes sit in D's sandbox, where one
#      run names them all, and a file that does not parse is run, so the
#      interpreter's own SyntaxError fails the step
#   G. the fail-closed exits a green build can never exercise: a repo with
#      no tracked test_*.py, and a `git ls-files` that fails -- reported as
#      that failure, never read as an empty index, and nothing it listed
#      before failing is run
#   K. with $REPO_ROOT unset the runner never asks Git for the top level; an
#      inherited one, exported empty included, still does (issue #842), and a
#      failed lookup exits 1 as not a git work tree with nothing run
#   L. an unmerged path, listed by Git once per index stage, runs once, in its
#      place among the others (issue #1756)
#
# Exit 0 = all pass, 1 = one or more failures.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# shellcheck source=runner-assertions.sh
. "$SCRIPT_DIR/runner-assertions.sh" || {
    echo "FATAL: cannot source $SCRIPT_DIR/runner-assertions.sh -- it must travel with this script." >&2
    exit 1
}

require_executable_runner run-self-tests.sh
REAL_GIT="$(command -v git)" || { printf '%sFATAL%s: git is required\n' "$RED" "$NC"; exit 1; }

create_tmproot

write_py() { # <path relative to the sandbox> <source lines...>
    local path="$SANDBOX/$1"
    shift
    mkdir -p "${path%/*}"
    printf '%s\n' "$@" >"$path"
}

guarded() { # <path> <name> [exit-code]: a self-test that prints "RAN <name>"
    write_py "$1" 'if __name__ == "__main__":' "    print(\"RAN $2\")" "    raise SystemExit(${3:-0})"
}

run_runner() { # sets $out and $rc
    out="$(REPO_ROOT="$SANDBOX" "$RUNNER" 2>&1)"
    rc=$?
}

new_sandbox() { # a fresh empty git repo, "$TMPROOT/$1"; its index is the runner's view
    SANDBOX="$TMPROOT/$1"
    git init -q "$SANDBOX"
}

# ---------------------------------------------------------------------------
echo "(A) happy path, (B) cocotb module, (E) untracked, (F) records/, (I) spaces in the path, (J) repo root"
new_sandbox "repo with spaces"
guarded verification/test_zeta.py zeta
guarded verification/test_alpha.py alpha
guarded verification/gate-level/test_mid.py mid
write_py verification/test_both.py \
    'def unused():' \
    '    import cocotb' \
    'if __name__ == "__main__":' \
    '    print("RAN both")'
write_py verification/test_multi_import.py \
    'raise SystemExit("the cocotb testbench module must not run here")' \
    'import sys, cocotb'
write_py verification/test_from_sub.py 'from cocotb.triggers import Timer'
write_py verification/test_single_quote.py "if __name__ == '__main__':" "    print('RAN single')"
write_py verification/test_reversed.py "if '__main__' == __name__:" "    print('RAN reversed')"
guarded "verification/test_with space.py" with-space
guarded verification/check_not_a_test.py not-a-test
guarded verification/records/drc-lvs/test_frozen.py frozen
write_py verification/records/drc-lvs/test_frozen_bare.py 'print("RAN frozen-bare")'
# (J) The probe of what a self-test sees of the repo root.
write_py verification/test_root.py \
    'import os' \
    'if __name__ == "__main__":' \
    '    real = os.path.realpath' \
    '    root = os.environ["REPO_ROOT"]' \
    '    print("RAN cwd", real(os.getcwd()) == real(root), real(os.environ["PWD"]) == real(root),' \
    '        real(os.environ["OLDPWD"]) != real(root))' \
    '    print("RAN root", root)'
# `-f`: a global excludes file on the host must not empty the index.
git -C "$SANDBOX" add -f -- verification
# Created after staging, so it stays untracked.
guarded verification/test_untracked.py untracked
# A relative $REPO_ROOT, given from inside the sandbox.
out="$(cd "$SANDBOX/verification" && REPO_ROOT=.. "$RUNNER" 2>&1)"
rc=$?
top="$(cd "$SANDBOX" && pwd -P)"

assert_eq "(a) a relative \$REPO_ROOT is honoured: exit 0" 0 "$rc"
assert_eq "(b) the whole transcript: each launch just before its child's output, the cocotb skips, in sorted order, nothing else; the self-tests inherit \$REPO_ROOT resolved to the top level, with cwd and \$PWD naming it and \$OLDPWD not" \
    "== python3 verification/gate-level/test_mid.py
RAN mid
== python3 verification/test_alpha.py
RAN alpha
== python3 verification/test_both.py
RAN both
-- skip verification/test_from_sub.py (cocotb testbench module)
-- skip verification/test_multi_import.py (cocotb testbench module)
== python3 verification/test_reversed.py
RAN reversed
== python3 verification/test_root.py
RAN cwd True True True
RAN root $top
== python3 verification/test_single_quote.py
RAN single
== python3 verification/test_with space.py
RAN with-space
== python3 verification/test_zeta.py
RAN zeta" "$out"

# ---------------------------------------------------------------------------
echo "(C) a failing self-test is fatal"
new_sandbox failure
guarded verification/test_aaa_first.py first
guarded verification/test_bbb_broken.py broken 3
guarded verification/test_ccc_after.py after
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(m) the run stops with the self-test's own exit code" 3 "$rc"
assert_contains "(n) the ones before it ran" "RAN first" "$out"
assert_contains "(o) the failing one is named" "FAIL: verification/test_bbb_broken.py" "$out"
assert_not_contains "(p) the ones after it did not run" "after" "$out"

# The middle path is already staged and the runner reads its contents from the
# worktree, so overwriting it is all the signal case needs.
write_py verification/test_bbb_broken.py \
    'import os, signal' \
    'if __name__ == "__main__":' \
    '    os.kill(os.getpid(), signal.SIGTERM)'
run_runner

assert_eq "(am) a self-test killed by a signal ends the run with the shell's status for it, 128 + 15" 143 "$rc"
assert_contains "(an) ...naming the file" "FAIL: verification/test_bbb_broken.py exited 143" "$out"
assert_not_contains "(ao) ...and the ones after it did not run" "after" "$out"

# ---------------------------------------------------------------------------
echo "(H) classification parses the file: a file that does not parse is run"
# The same staged path again, now holding a syntax error.
write_py verification/test_bbb_broken.py 'def (:'
run_runner

assert_eq "(ak) a syntactically broken file is run, so the step fails: exit 1" 1 "$rc"
# The last line whole: naming the file is not enough, since the unclassified
# failure names it too and also exits 1.
assert_eq "(al) ...reported as the child's own failure" \
    "FAIL: verification/test_bbb_broken.py exited 1" "${out##*$'\n'}"

# ---------------------------------------------------------------------------
echo "(D) a tracked test_*.py that is neither a self-test nor a cocotb module, every shape of it named in one pass"
new_sandbox unclassified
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
write_py verification/test_lookalike.py 'import cocotbext' 'def test_x():' '    pass'
git -C "$SANDBOX" add -f -- verification
run_runner

assert_eq "(q) exit 1" 1 "$rc"
why='is a tracked test_*.py under verification/ with neither an `if __name__ == "__main__":` guard nor a cocotb import -- add the guard so it runs here, or the import if it is a cocotb testbench module'
assert_eq "(r) the whole transcript: the runnable self-test alone is launched, then every other file is named once, in Git's order, and nothing is skipped" \
    "== python3 verification/test_fine.py
RAN fine
FAIL: verification/test_bare.py $why
FAIL: verification/test_doc_cocotb.py $why
FAIL: verification/test_doc_guard.py $why
FAIL: verification/test_lookalike.py $why
FAIL: verification/test_nested_guard.py $why" "$out"

# ---------------------------------------------------------------------------
echo "(G) fail-closed exits"
new_sandbox hidden
guarded verification/test_hidden.py hidden
run_runner
assert_eq "(v) a repo with no tracked test_*.py exits 1" 1 "$rc"
assert_contains "(k) ...and says that is why" "no tracked test_*.py" "$out"

# (E) The same file, now staged in the same index; phase K shows it runs.
git -C "$SANDBOX" add -f -- verification
# One `git` shim, first on $PATH, serves G and K; each launch names the
# subcommand that fails in $SHIM_FAULT, and every other one is the real Git's.
# A failing `ls-files` lists the index for real first, so the run gets as far
# as the listing, and the listing names the staged file: a runner that
# dispatched from it before reading Git's status would run it here. A failing
# `rev-parse` says nothing but the diagnostic.
mkdir -p "$SANDBOX/bin"
cat >"$SANDBOX/bin/git" <<'SHIM'
#!/usr/bin/env bash
case "$SHIM_FAULT:$1" in
    ls-files:ls-files)
        "$SHIM_REAL_GIT" "$@"
        echo "simulated: index unreadable" >&2
        exit 128
        ;;
    rev-parse:rev-parse)
        echo "simulated: no top level" >&2
        exit 128
        ;;
esac
exec "$SHIM_REAL_GIT" "$@"
SHIM
chmod +x "$SANDBOX/bin/git"
# Each launch puts the shim first on $PATH: the first argument is the subcommand
# it fails, the rest go to `env` to launch the runner.
run_with_git_fault() {
    local fault="$1"
    shift
    out="$(PATH="$SANDBOX/bin:$PATH" SHIM_FAULT="$fault" SHIM_REAL_GIT="$REAL_GIT" \
        env "$@" 2>&1)"
    rc=$?
}
run_with_git_fault ls-files REPO_ROOT="$SANDBOX" "$RUNNER"
assert_eq "(as) a failing git ls-files exits 1" 1 "$rc"
assert_contains "(at) ...and is reported as the Git failure it is" "FAIL: git ls-files exited 128" "$out"
assert_not_contains "(au) ...not as a repo holding no self-test" "no tracked test_*.py" "$out"
assert_not_contains "(av) ...and nothing ran from the failed listing" "RAN hidden" "$out"

# ---------------------------------------------------------------------------
echo "(K) with \$REPO_ROOT unset, Git is not asked for the top level"
# G's last sandbox is reused, `git` shim and all: test_hidden.py is still
# staged in it.
# The default path enters the repo the runner lives in, so the copy that runs
# lives in the sandbox; the real runner would enter the real repo. The shim's
# failing `rev-parse` stands in for the lookup: consulting the top level fails
# the run.
mkdir -p "$SANDBOX/scripts"
cp "$REPO_ROOT/scripts/run-self-tests.py" "$REPO_ROOT/scripts/run-self-tests.sh" "$SANDBOX/scripts/"
run_with_git_fault rev-parse -u REPO_ROOT "$SANDBOX/scripts/run-self-tests.sh"
assert_eq "(ba) with \$REPO_ROOT unset the run does without the top level: exit 0" 0 "$rc"
assert_contains "(bb) ...and the self-test ran" "RAN hidden" "$out"

for inherited in "$SANDBOX" ""; do
    run_with_git_fault rev-parse REPO_ROOT="$inherited" "$SANDBOX/scripts/run-self-tests.sh"
    label="REPO_ROOT='$inherited'"
    assert_eq "(bc) an inherited $label still goes through the top-level lookup: exit 1" 1 "$rc"
    assert_contains "(bd) ...with $label reported as the work-tree failure it is" "FAIL: not inside a git work tree" "$out"
    assert_not_contains "(be) ...and with $label nothing ran" "RAN hidden" "$out"
done

# ---------------------------------------------------------------------------
echo "(L) an unmerged path runs once"
new_sandbox unmerged
guarded verification/test_aaa_first.py first
guarded "verification/test_bbb un merged.py" unmerged
guarded verification/test_ccc_last.py last
git -C "$SANDBOX" add -f -- verification
# Replace the middle path's stage-0 entry with stages 1, 2 and 3. The all-zero
# mode line drops stage 0; the working-tree file is left as it is.
middle="verification/test_bbb un merged.py"
blob="$(git -C "$SANDBOX" hash-object -w -- "$middle")"
{
    printf '0 %040d\t%s\n' 0 "$middle"
    for stage in 1 2 3; do
        printf '100644 %s %s\t%s\n' "$blob" "$stage" "$middle"
    done
} | git -C "$SANDBOX" update-index --index-info
assert_eq "(bf) the fixture's index lists the unmerged path three times" 3 \
    "$(git -C "$SANDBOX" ls-files -- "$middle" | wc -l | tr -d ' ')"
run_runner
assert_eq "(bg) exit 0" 0 "$rc"
assert_eq "(bh) each file is launched once, the unmerged one in its place" \
    "== python3 verification/test_aaa_first.py
RAN first
== python3 $middle
RAN unmerged
== python3 verification/test_ccc_last.py
RAN last" "$out"

# ---------------------------------------------------------------------------
finish_runner_checks
