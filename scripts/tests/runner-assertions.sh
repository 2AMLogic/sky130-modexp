# shellcheck shell=bash
#
# scripts/tests/runner-assertions.sh -- the one implementation of the
# pass/fail counters, the colours, the assertion helpers, the runner and scratch
# directory preflights and the final results check shared by this directory's two runner self-tests,
# `test-run-loom-suites.sh` and `test-run-self-tests.sh` (issue #912).
#
# Both suites carried this block as byte-identical copies, so a change to a
# diagnostic meant two edits. It is moved here verbatim; each suite keeps its
# own fixture setup and its own runner-specific checks. The executable preflight
# is the same in both, so it lives here too and each suite passes its runner's
# filename, and so does the checked scratch directory allocation (issue #1437).
#
# SOURCED, NEVER EXECUTED (no shebang, mode 644), like `scripts/pin-env.sh`.
# The suites run under `set -uo pipefail` without `-e`, so a failed `source`
# would not stop them: each caller follows the source with an explicit
# failure exit, because without this file neither `ok` nor `bad` exists and
# nothing would be counted. Each caller resolves `$SCRIPT_DIR` itself, on one
# line, before sourcing this file:
#
#   SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
#   . "${SCRIPT_DIR}/runner-assertions.sh" || { echo "FATAL: ..." >&2; exit 1; }
#
# so it must TRAVEL WITH its callers: a copy of either suite needs this file
# next to it.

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

# Sets two globals from the caller's $SCRIPT_DIR: REPO_ROOT, the root of the
# checkout holding the suite, and RUNNER, the runner under test at
# $REPO_ROOT/scripts/<runner-filename>. Exits 1, before the caller builds any
# fixture, unless RUNNER is present and executable. Not counted as a pass or a
# failure. Call it directly, never in a subshell.
require_executable_runner() { # <runner-filename>
    REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
    RUNNER="$REPO_ROOT/scripts/$1"
    [[ -x "$RUNNER" ]] || { printf "${RED}FATAL${NC}: %s is missing or not executable\n" "$RUNNER"; exit 1; }
}

# Sets the global TMPROOT to a new `mktemp -d` directory and removes it on EXIT.
# Exits 1 if the allocation fails: without `-e` an empty TMPROOT would put the
# caller's fixtures under the filesystem root. Call it directly, never in a
# subshell, and before building any fixture.
create_tmproot() {
    TMPROOT="$(mktemp -d)" || { printf "${RED}FATAL${NC}: mktemp -d failed\n" >&2; exit 1; }
    trap 'rm -rf "$TMPROOT"' EXIT
}

# Prints the totals, then exits 1 if anything failed and 0 otherwise. Each
# suite calls this last.
finish_runner_checks() {
    echo
    echo "Results: $PASS passed, $FAIL failed"
    if [[ "$FAIL" -gt 0 ]]; then
        exit 1
    fi
    exit 0
}
