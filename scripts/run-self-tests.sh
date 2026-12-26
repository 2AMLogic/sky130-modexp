#!/usr/bin/env bash
#
# scripts/run-self-tests.sh -- discover and run the tracked Python self-tests
# under verification/, so `npm run lint:checks` gates a new self-test without
# an edit to package.json (issue #712: the glob-over-list decision of issue
# #525, applied to the hand-kept list that used to sit on that one JSON line,
# where every PR adding a self-test conflicted with every other).
#
# An exec wrapper, nothing more: scripts/run-self-tests.py, under an isolated
# interpreter (`-I`), holds the discovery and the classification contract and
# runs each self-test in a child of its own (issue #829). This path stays
# because package.json, the fixture suite (scripts/tests/test-run-self-tests.sh)
# and verification/README.md name it.
#
# Usage: ./scripts/run-self-tests.sh
#   exit 0 all passed; else the first failing self-test's exit code, or 1.
# The repo root is $REPO_ROOT, else the repo this script lives in.

exec python3 -I "$(dirname "${BASH_SOURCE[0]}")/run-self-tests.py"
