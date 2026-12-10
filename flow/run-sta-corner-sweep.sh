#!/usr/bin/env bash
#
# flow/run-sta-corner-sweep.sh -- run a standalone multi-corner static timing
# analysis (`klt sta`) over the **one committed, already-routed**
# layout/modexp.def, at every corner in the ratified sky130_fd_sc_hd corner
# matrix (spec/decision-records/0001-..., Decision 4), and write the response
# out as a single `klt sta` JSON envelope.
#
# Usage:
#   ./flow/run-sta-corner-sweep.sh                # all 18 ratified corners
#   ./flow/run-sta-corner-sweep.sh -o out.json    # write the envelope elsewhere
#   ./flow/run-sta-corner-sweep.sh -h | --help
#
# Options:
#   -o, --output <file>   destination for the `klt sta` JSON envelope. It
#                         names the output file only: the corner set is the
#                         one in the committed request, so `-o` does not
#                         select a corner subset. For a subset, run `klt sta`
#                         on a separate request (see flow/README.md).
#   -h, --help            print this help and exit 0; needs no klt.
#
# <design> (flow/sta-<design>.json, layout/<design>.def) is $DESIGN, else the
# stem of the repo's single rtl/*.v file; the repo root is $REPO_ROOT, else
# `git rev-parse --show-toplevel`. `klt` is $KLT, else
# <repo root>/.venv/bin/klt, else whatever is on $PATH -- set $KLT to run
# this sweep against a specific klayout-tools pin. All three contracts are
# resolved by scripts/design-env.sh, which must travel with this script.
#
# Default output: flow/sta-corner-sweep-results.json (gitignored; the evidence
# record under verification/records/sta-corner-sweep/artifacts/ freezes a copy
# of this sweep's 100 MHz run. block-manifest.json cites a different klt sta
# envelope for T1 item 5 since decision record 0020 -- see flow/README.md).
#
# The workflow this sweep belongs to, its prerequisites (an `openroad` on
# $PATH, a resolvable sky130A PDK) and the recorded evidence are documented in
# flow/README.md, "Multi-corner STA of the committed layout".

set -euo pipefail

REPO_ROOT="${REPO_ROOT:-$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)}"
# shellcheck source=../scripts/design-env.sh
. "${REPO_ROOT}/scripts/design-env.sh" || {
  echo "FATAL: cannot source ${REPO_ROOT}/scripts/design-env.sh -- it must travel with this script." >&2
  exit 2
}
design_env_require_design
FLOW_DIR="${REPO_ROOT}/flow"
REQUEST="${FLOW_DIR}/sta-${DESIGN}.json"
ROUTED_DEF="${REPO_ROOT}/layout/${DESIGN}.def"
OUT="${FLOW_DIR}/sta-corner-sweep-results.json"

while [ "$#" -gt 0 ]; do
  case "$1" in
    -o|--output) OUT="$2"; shift 2 ;;
    -h|--help) sed -n '2,/^set -euo/{/^set -euo/d;p;}' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "FATAL: unknown argument '$1' (see --help)" >&2; exit 2 ;;
  esac
done

if [ ! -f "${ROUTED_DEF}" ]; then
  echo "FATAL: ${ROUTED_DEF} not found." >&2
  exit 1
fi
if [ ! -f "${REQUEST}" ]; then
  echo "FATAL: ${REQUEST} not found." >&2
  exit 1
fi

design_env_require_klt

echo "klt:  ${KLT}" >&2
echo "def:  ${ROUTED_DEF}" >&2
echo "req:  ${REQUEST}" >&2

PDK="${PDK:-sky130A}" "${KLT}" sta "${REQUEST}" --format json > "${OUT}"

python3 - "${OUT}" <<'PYEOF'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    response = json.load(handle)

corners = response.get("corners") or []
print(f"status={response.get('status')}  corners={len(corners)}")
closed = 0
for entry in corners:
    setup = entry.get("worst_slack_ns")
    hold = entry.get("worst_hold_slack_ns")
    ok = (
        entry.get("timing_status") == "constrained"
        and setup is not None
        and setup >= 0
        and hold is not None
        and hold >= 0
    )
    closed += ok
    print(
        f"  {entry.get('corner', '?'):<24} "
        f"setup={setup!s:>10}  hold={hold!s:>9}  "
        f"fmax={entry.get('fmax_mhz')!s:>9}  "
        f"{entry.get('timing_status')}  {'PASS' if ok else 'FAIL'}"
    )
print(f"closed at {closed}/{len(corners)} corners")
PYEOF

echo "wrote ${OUT}" >&2
