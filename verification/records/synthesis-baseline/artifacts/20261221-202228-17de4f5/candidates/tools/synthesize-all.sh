#!/usr/bin/env bash
# Price the side-channel candidates of issue #709 through `klt synthesize`.
#
# The control leg is the committed request, flow/synthesize-modexp.json, run
# unmodified. Each candidate leg is a copy of that request with only
# `sources` swapped, pointing at the candidate's copy of rtl/modexp.v. Same
# resolved PDK, same liberty corner (sky130_fd_sc_hd / tt_025C_1v80), same
# unconstrained constraints block, so the only variable is the RTL source.
#
# Usage (from the repository root, pinned .venv first on $PATH so `yosys`
# resolves to the pinned yowasp build):
#   flow/build/candidates/tools/synthesize-all.sh <candidates-dir> <out-dir>
#
# <candidates-dir> holds rtl/<variant>.v for the three candidates (the control
# is the committed rtl/modexp.v); <out-dir> receives, per variant,
# the scratch request (candidates only), the raw `klt synthesize` envelope,
# the mapped netlist and the generated Yosys script, plus a one-line-per-
# variant summary table on stdout. Exits nonzero if any leg is not `ok`.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "usage: $0 <candidates-dir> <out-dir>" >&2
  exit 2
fi
CANDS="$1"
OUT="$2"
mkdir -p "${OUT}/requests" "${OUT}/results"

VARIANTS=(
  "control:rtl/modexp.v"
  "c1-fixed-latency:${CANDS}/rtl/c1-fixed-latency.v"
  "c2-held-result:${CANDS}/rtl/c2-held-result.v"
  "c3-fixed-latency-held-result:${CANDS}/rtl/c3-fixed-latency-held-result.v"
)

command -v yosys >/dev/null || { echo "FATAL: no yosys on \$PATH" >&2; exit 1; }
: "${PDK:=sky130A}"
export PDK

for entry in "${VARIANTS[@]}"; do
  name="${entry%%:*}"
  src="${entry#*:}"
  [ -f "${src}" ] || { echo "FATAL: ${src} not found" >&2; exit 1; }
  if [ "${name}" = "control" ]; then
    request="flow/synthesize-modexp.json"
  else
    request="${OUT}/requests/synth-${name}.json"
    python3 - "${request}" "${src}" <<'PYEOF'
import json, os, sys
request_path, src = sys.argv[1], sys.argv[2]
committed = json.load(open("flow/synthesize-modexp.json", encoding="utf-8"))
committed["sources"] = [os.path.relpath(src, os.path.dirname(request_path))]
with open(request_path, "x", encoding="utf-8") as handle:
    json.dump(committed, handle, indent=2)
    handle.write("\n")
PYEOF
  fi
  envelope="${OUT}/results/${name}-synthesize-output.json"
  klt synthesize "${request}" --format json > "${envelope}"
  netlist=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["netlist_path"]["path"])' "${envelope}")
  script=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["script_path"]["path"])' "${envelope}" 2>/dev/null || python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run_script_path"]["path"])' "${envelope}")
  cp "${netlist}" "${OUT}/results/${name}-modexp_synth.v"
  cp "${script}" "${OUT}/results/${name}-synth_modexp.ys"
  python3 - "${envelope}" "${name}" <<'PYEOF'
import json, sys
env = json.load(open(sys.argv[1], encoding="utf-8"))
counts = env.get("instance_counts_by_type") or {}
flops = sum(n for t, n in counts.items() if t.startswith("sky130_fd_sc_hd__df"))
print(f"{sys.argv[2]:<32} status={env['status']:<4} cells={env['instance_count']:>4} "
      f"area_um2={env['area_um2']:<10.3f} seq_area_um2={env['sequential_area_um2']:<9.4f} flops={flops}")
PYEOF
done
