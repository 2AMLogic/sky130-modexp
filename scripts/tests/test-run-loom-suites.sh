#!/usr/bin/env bash
# Test suite for scripts/run-loom-suites.sh (issue #338).
#
# Usage: ./scripts/tests/test-run-loom-suites.sh
#
# The suite-classification algorithm this exercises used to exist only as two
# near-identical heredocs inside `.github/workflows/ci.yml`, which made it the
# one piece of classification logic in the repo with no self-test -- while being
# the logic that decides whether the `guard-hooks` job
# actually ran anything. #338 extracted it to a repo-owned script; this is the
# self-test that makes the extraction worth having, in the same spirit as
# `verification/test_check_records.py` and `verification/test_check_pins.py`.
#
# Everything runs in a `mktemp -d` sandbox with synthetic suites and synthetic
# manifests -- no vendored Loom suite is executed, nothing touches the real
# repo, and the whole suite finishes in well under a second.
#
# What is pinned here, and why each one matters:
#
#   A. the happy path: every suite runs, `::group::` framing, exit 0
#   B. THE #107 INVARIANT: a suite failing in the middle must not stop the
#      ones after it -- that is the `set +e` override's entire purpose, and the
#      blind spot (a false "did not run" pass) the guard-hooks job exists to close.
#      The same failing suite checks that its stdout and stderr stream while
#      it is running, and that an unterminated last line does not swallow
#      `::endgroup::`
#   C. skip classification by the upstream manifest, with and without
#      --manifest-prefix, including that a prefix confines matching
#   D. skip classification by the repo-owned consumer supplement (#185)
#   E. reasons printed verbatim, including `#NNNN` in the reason text, and the
#      `<no reason given>` fallback
#   F. the four fail-closed exits a green build can never exercise: either
#      manifest missing, the glob matching nothing, and every suite skipped
#   G. argument validation
#
# Exit 0 = all pass, 1 = one or more failures.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RUNNER="$REPO_ROOT/scripts/run-loom-suites.sh"

# shellcheck source=runner-assertions.sh
. "$SCRIPT_DIR/runner-assertions.sh" || {
    echo "FATAL: cannot source $SCRIPT_DIR/runner-assertions.sh -- it must travel with this script." >&2
    exit 1
}

require_executable_runner "$RUNNER"

create_tmproot

# ---------------------------------------------------------------------------
# Sandbox: a fake consumer repo with a fake suite directory and both manifests.
# ---------------------------------------------------------------------------
SANDBOX="$TMPROOT/repo"
mkdir -p "$SANDBOX/suites" "$SANDBOX/.loom/scripts/tests"

# The upstream manifest sits at the runner's DEFAULT path, and ordinary runs do
# not override it: the guard-hooks job relies on that default.
UPSTREAM_MANIFEST=.loom/scripts/tests/ci-excluded.txt

make_suite() { # <suffix> <exit-code>
    local suffix=$1 rc=$2 name="test-$1.sh"
    cat >"$SANDBOX/suites/$name" <<EOF
echo "output of $name"
touch "\$MARKER_DIR/ran-$suffix"
exit $rc
EOF
}

# Glob order is lexical, so these names fix the execution order:
#   test-a (pass) -> test-b -> test-c (pass) -> test-d (pass)
# test-b passes for phase A, is the live-output probe for phase B, and is an
# ordinary FAILING suite from phase C on.
make_suite a 0
make_suite b 0
make_suite c 0
make_suite d 0

# Phases A and B need both manifests present with no entries. Phase C fills in
# the same two files.
printf '# empty\n' >"$SANDBOX/$UPSTREAM_MANIFEST"
printf '# empty\n' >"$SANDBOX/consumer.txt"

# Shared invocation. Runs from inside the sandbox so the glob is relative, the
# way the CI jobs run it from the repo root.
run_runner() { # [extra args...]
    (
        cd "$SANDBOX" || exit 99
        MARKER_DIR="$MARKER_DIR" "$RUNNER" \
            --glob 'suites/test-*.sh' \
            --label 'suites/test-*.sh' \
            --missing-manifest-note 'cannot tell which suites are daemon-backed' \
            --skip-note 'daemon-backed or consumer carve-out, see #185' \
            --empty-note 'every one is in a skip list' \
            --consumer-skips consumer.txt \
            "$@" 2>&1
    )
}

# Each phase gets a FRESH marker directory rather than a cleared one, so no
# phase can be polluted by a previous phase's markers and nothing here has to
# delete a path held in a variable.
# Plain mkdir: a repeated phase name stops the run instead of sharing markers.
fresh_markers() { # <phase>
    MARKER_DIR="$TMPROOT/markers-$1"
    mkdir "$MARKER_DIR" || exit 1
}

# Markers are fixed alphanumeric names created by make_suite, so a glob is both
# safe and sufficient -- no `ls` output parsing.
marker_list() {
    local m out=
    for m in "$MARKER_DIR"/*; do
        [[ -e "$m" ]] || continue
        out+="${m##*/} "
    done
    printf '%s' "$out"
}

# ---------------------------------------------------------------------------
echo "(A) happy path: no skips, every suite runs, exit 0"
# ---------------------------------------------------------------------------
fresh_markers happy-path
out=$(run_runner)
rc=$?
assert_eq "(a) exit 0 when every suite passes" "0" "$rc"
assert_contains "(b) summary reports 4 ran, 0 skipped" \
    "Summary: ran 4 suite(s), skipped 0 suite(s)" "$out"
assert_contains "(c) ::group:: framing is emitted per suite" "::group::suites/test-a.sh" "$out"
assert_contains "(d) ::endgroup:: framing is emitted" "::endgroup::" "$out"
assert_contains "(e) suite stdout is relayed" "output of test-a.sh" "$out"
assert_not_contains "(f) no SKIPPED line" "SKIPPED" "$out"
assert_not_contains "(g) no ::error:: line" "::error::" "$out"
for m in ran-a ran-b ran-c ran-d; do
    if [[ -f "$MARKER_DIR/$m" ]]; then ok "(h) $m executed"; else bad "(h) $m executed" "marker absent"; fi
done
# For phase B the mid-list suite inspects the runner's log WHILE it is still
# running, so no sleeps are needed: a runner that buffers the transcript has
# written neither line yet.
cat >"$SANDBOX/suites/test-b.sh" <<'EOF'
echo "live stdout"
echo "live stderr" >&2
grep -qx "live stdout" "$LIVE_LOG" && grep -qx "live stderr" "$LIVE_LOG" || exit 3
printf 'unterminated tail'
exit 7
EOF

# ---------------------------------------------------------------------------
echo "(B) the #107 invariant: a mid-list failure must not stop later suites"
# ---------------------------------------------------------------------------
fresh_markers mid-list-failure
LIVE_LOG="$TMPROOT/live.log"
# shellcheck disable=SC2094  # reading the log while it is written is the test
LIVE_LOG="$LIVE_LOG" run_runner >"$LIVE_LOG"
rc=$?
out=$(cat "$LIVE_LOG")
assert_eq "(a) exit 1 when a suite fails" "1" "$rc"
# The mid-list suite exits 7 only if it saw both lines in the log, else 3.
assert_contains "(b) the failing suite is named with its rc; both streams were live" \
    "FAILED: suites/test-b.sh (exit 7)" "$out"
if [[ -f "$MARKER_DIR/ran-c" && -f "$MARKER_DIR/ran-d" ]]; then
    ok "(c) suites AFTER the failing one still ran (set +e override holds)"
else
    bad "(c) suites AFTER the failing one still ran (set +e override holds)" \
        "ran-c/ran-d markers: $(marker_list)"
fi
assert_contains "(d) they are still counted as ran, not silently dropped" \
    "Summary: ran 4 suite(s), skipped 0 suite(s)" "$out"
assert_not_contains "(e) a passing suite is not reported FAILED" \
    "FAILED: suites/test-c.sh" "$out"
assert_contains "(f) ::endgroup:: starts its own line after unterminated output" \
    $'unterminated tail\n::endgroup::\n' "$out"
make_suite b 1   # from here on an ordinary mid-list failure

# From here on both manifests carry entries.
cat >"$SANDBOX/$UPSTREAM_MANIFEST" <<'EOF'
# Upstream exclusion manifest (synthetic). Comment lines and blanks are ignored.

test-c.sh  Needs a built loom-daemon; wired in the "Native Port Suites" job (#7952).
v/s/test-d.sh  A prefixed entry under a DIFFERENT prefix.
v\057s/test-a.sh  Prefixed entry, reason mentions #4455 and #185.
v\057s/test-b.sh
EOF

cat >"$SANDBOX/consumer.txt" <<'EOF'
# Repo-owned consumer carve-out supplement (synthetic, #185).

test-d.sh  Consumer hook/suite version skew (#185); retire when a resync fixes it.
EOF

# ---------------------------------------------------------------------------
echo "(C) skip classification via the upstream exclusion manifest"
# ---------------------------------------------------------------------------
# This one unprefixed run also serves D, E and G's real-run comparison, so its
# transcript and marker directory are saved under their own names.
fresh_markers unprefixed
unprefixed_markers=$MARKER_DIR
unprefixed_out=$(run_runner)
rc=$?
assert_eq "(a) exit 1 (test-b still fails) with skips applied" "1" "$rc"
assert_contains "(b) bare-basename entry skips the suite" \
    "SKIPPED (listed in $UPSTREAM_MANIFEST): test-c.sh --" "$unprefixed_out"
if [[ ! -f "$MARKER_DIR/ran-c" ]]; then ok "(c) a skipped suite is NOT executed"; else
    bad "(c) a skipped suite is NOT executed" "marker ran-c exists"; fi
assert_contains "(d) summary counts 2 ran / 2 skipped" \
    "Summary: ran 2 suite(s), skipped 2 suite(s)" "$unprefixed_out"
assert_contains "(e) skip-note is rendered in the trailing list" \
    "  not run (daemon-backed or consumer carve-out, see #185): test-c.sh" "$unprefixed_out"

echo "(C2) --manifest-prefix confines which manifest entries can match"
# One prefixed run serves C2, E(c) and E2. Its no-reason entry for E2 skips
# test-b, which the unprefixed run ignores.
# The prefix is literal: decoding its backslash escape would read `v/s/`.
fresh_markers prefixed
prefixed_out=$(run_runner --manifest-prefix 'v\057s/')
assert_contains "(a) a prefixed entry skips by basename" \
    "SKIPPED (listed in $UPSTREAM_MANIFEST): test-a.sh --" "$prefixed_out"
assert_not_contains "(b) a bare-basename entry does NOT match under a prefix" \
    "SKIPPED (listed in $UPSTREAM_MANIFEST): test-c.sh" "$prefixed_out"
assert_not_contains "(c) an entry under a different prefix does NOT match" \
    "SKIPPED (listed in $UPSTREAM_MANIFEST): test-d.sh" "$prefixed_out"
if [[ -f "$MARKER_DIR/ran-c" ]]; then ok "(d) the unprefixed suite therefore runs"; else
    bad "(d) the unprefixed suite therefore runs" "marker ran-c absent"; fi

# ---------------------------------------------------------------------------
echo "(D) skip classification via the repo-owned consumer supplement (#185)"
# ---------------------------------------------------------------------------
assert_contains "(a) consumer-skips entry skips the suite, naming that file" \
    "SKIPPED (listed in consumer.txt): test-d.sh --" "$unprefixed_out"
if [[ ! -f "$unprefixed_markers/ran-d" ]]; then ok "(b) it is not executed"; else
    bad "(b) it is not executed" "marker ran-d exists"; fi

# ---------------------------------------------------------------------------
echo "(E) reasons are printed verbatim from the manifest"
# ---------------------------------------------------------------------------
assert_contains "(a) upstream reason kept verbatim, including its #NNNN" \
    'test-c.sh -- Needs a built loom-daemon; wired in the "Native Port Suites" job (#7952).' "$unprefixed_out"
assert_contains "(b) consumer reason kept verbatim, including its #NNNN" \
    'test-d.sh -- Consumer hook/suite version skew (#185); retire when a resync fixes it.' "$unprefixed_out"
assert_contains "(c) a prefixed reason with two #NNNN survives comment-stripping" \
    'test-a.sh -- Prefixed entry, reason mentions #4455 and #185.' "$prefixed_out"

echo "(E2) an entry with no reason falls back to <no reason given>"
assert_contains "(a) <no reason given> placeholder" \
    "SKIPPED (listed in $UPSTREAM_MANIFEST): test-b.sh -- <no reason given>" "$prefixed_out"

echo "(E3) a consumer basename is looked up literally"
# Its own directory, so the other phases' suite counts are unaffected.
mkdir "$SANDBOX/literal" || exit 1
: >"$SANDBOX/literal/test-\\057.sh"
printf '%s\n' 'test-\057.sh  Literal basename reason (#1470).' >"$SANDBOX/literal.txt"
out=$(run_runner --glob 'literal/test-*.sh' --consumer-skips literal.txt --dry-run)
assert_contains "(a) the exact reason is printed for a backslash basename" \
    'SKIPPED (listed in literal.txt): test-\057.sh -- Literal basename reason (#1470).' "$out"

# ---------------------------------------------------------------------------
echo "(F) fail-closed paths a green build can never exercise"
# ---------------------------------------------------------------------------
out=$(run_runner --excluded-manifest does-not-exist.txt)
rc=$?
assert_eq "(a) missing upstream manifest exits 1" "1" "$rc"
assert_contains "(b) ...with an ::error:: naming the file and the note" \
    "::error::missing does-not-exist.txt -- cannot tell which suites are daemon-backed" "$out"

out=$(run_runner --consumer-skips does-not-exist.txt)
rc=$?
assert_eq "(c) missing consumer supplement exits 1" "1" "$rc"
assert_contains "(d) ...with its own ::error::" \
    "::error::missing does-not-exist.txt -- cannot tell which suites are carved out for this repo" "$out"

out=$(run_runner --glob 'suites/no-such-prefix-*.sh')
rc=$?
assert_eq "(e) a glob matching nothing exits 1 rather than running a literal" "1" "$rc"
assert_contains "(f) ...with an ::error:: naming the glob" \
    "::error::no file matched suites/no-such-prefix-*.sh" "$out"

echo "(F2) every suite skipped must fail, never go green having run nothing"
cat >"$SANDBOX/all-skipped.txt" <<'EOF'
test-a.sh  skipped for this test
test-b.sh  skipped for this test
test-c.sh  skipped for this test
test-d.sh  skipped for this test
EOF
fresh_markers all-skipped
out=$(run_runner --excluded-manifest all-skipped.txt)
rc=$?
assert_eq "(a) exits 1 with nothing run" "1" "$rc"
assert_contains "(b) ::error:: names the label and the empty-note" \
    "::error::no suites/test-*.sh suite was run -- every one is in a skip list" "$out"
assert_contains "(c) the summary still reports 0 ran / 4 skipped first" \
    "Summary: ran 0 suite(s), skipped 4 suite(s)" "$out"
assert_eq "(d) no suite was executed" "" "$(marker_list)"

# ---------------------------------------------------------------------------
echo "(G) --dry-run classifies identically without executing anything"
# ---------------------------------------------------------------------------
fresh_markers dry-run
dry=$(run_runner --dry-run)
dry_rc=$?
assert_eq "(a) exit 0 -- no suite ran, so no suite could fail" "0" "$dry_rc"
assert_eq "(b) no suite was executed" "" "$(marker_list)"
assert_contains "(c) the same summary counts as a real run" \
    "Summary: ran 2 suite(s), skipped 2 suite(s)" "$dry"
assert_not_contains "(d) no suite output is relayed" "output of test-a.sh" "$dry"
# The classification half must match a real run line-for-line -- that property
# is what makes --dry-run usable as a before/after comparison against the old
# inline runners.
real_class=$(printf '%s\n' "$unprefixed_out" | grep -E '^(SKIPPED|Summary:|  not run)' || true)
dry_class=$(printf '%s\n' "$dry" | grep -E '^(SKIPPED|Summary:|  not run)' || true)
assert_eq "(e) dry-run classification is byte-identical to a real run" "$real_class" "$dry_class"

# ---------------------------------------------------------------------------
echo "(H) argument validation"
# ---------------------------------------------------------------------------
out=$("$RUNNER" --label x --missing-manifest-note x --skip-note x --empty-note x 2>&1)
rc=$?
assert_eq "(a) a missing --glob exits 2" "2" "$rc"
assert_contains "(b) ...naming the flag" "--glob is required" "$out"

out=$("$RUNNER" --glob 'x' --missing-manifest-note x --skip-note x --empty-note x 2>&1)
assert_contains "(c) a missing --label is reported" "--label is required" "$out"

out=$("$RUNNER" --glob 'x' --label x --skip-note x --empty-note x 2>&1)
assert_contains "(d) a missing --missing-manifest-note is reported" \
    "--missing-manifest-note is required" "$out"

out=$("$RUNNER" --glob 'x' --label x --missing-manifest-note x --empty-note x 2>&1)
assert_contains "(e) a missing --skip-note is reported" "--skip-note is required" "$out"

out=$("$RUNNER" --glob 'x' --label x --missing-manifest-note x --skip-note x 2>&1)
assert_contains "(f) a missing --empty-note is reported" "--empty-note is required" "$out"

out=$("$RUNNER" --nonsense 2>&1)
rc=$?
assert_eq "(g) an unknown flag exits 2" "2" "$rc"
assert_contains "(h) ...naming it" "unknown argument: --nonsense" "$out"

out=$("$RUNNER" --glob 2>&1)
rc=$?
assert_eq "(i) a flag with no value exits 2" "2" "$rc"
assert_contains "(j) ...saying so" "--glob requires a value" "$out"

out=$("$RUNNER" --help 2>&1)
rc=$?
assert_eq "(k) --help exits 0" "0" "$rc"
assert_contains "(l) --help prints usage" "Usage: scripts/run-loom-suites.sh" "$out"

# ---------------------------------------------------------------------------
finish_runner_checks
