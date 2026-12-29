#!/usr/bin/env bash
# usage (repo root): run-checks.sh <route>  -- DRC, LVS, equivalence, gate sim
set -u
r=$1
S=.artifact-staging/20261229-195724-aaee0aa
O=$S/$r/checks
ART=verification/records/sta-corner-sweep/artifacts/20261229-195724-aaee0aa
HD=$HOME/.ciel/sky130A/libs.ref/sky130_fd_sc_hd
export PDK=sky130A
K=(uvx --from klayout-tools==0.8.0 klt)
mkdir -p "$O"
"${K[@]}" drc "$S/$r/modexp.gds" --deck sky130 --format json >"$O/drc-klt.json" 2>"$O/drc-klt.err"; echo "drc-klt $?"
"${K[@]}" drc --engine klayout --pdk sky130A --deck-file "$HOME/.ciel/sky130A/libs.tech/klayout/drc/sky130A_mr.drc" \
  --deck-var feol=true --deck-var beol=true --deck-var offgrid=true --deck-var seal=true --deck-var floating_met=true \
  --deck-var sram_exclude=false --deck-var top_cell=modexp --top modexp --deck-var thr=2 --timeout-s 1800 \
  --expect-rule-categories 261 --format json "$S/$r/modexp.gds" >"$O/drc-native.json" 2>"$O/drc-native.err"; echo "drc-native $?"
"${K[@]}" extract "$S/$r/modexp.gds" --deck sky130 --abstract-cells 'sky130_fd_sc_hd__*' \
  --abstract-cell-lef "$HD/lef/sky130_fd_sc_hd.lef" --def-net-names --def-pins "$S/$r/modexp.def" \
  -o "$O/modexp_layout_abstracted.spice" --format json >"$O/extract.json" 2>"$O/extract.err"; echo "extract $?"
for e in klayout netgen; do
  printf '{"schema":"klt.lvs.request/1","engine":"%s","layout":{"netlist":"modexp_layout_abstracted.spice","top":"modexp"},"reference":{"netlist":"../modexp.v","top":"modexp","form":"gate-level-verilog","library":"sky130_fd_sc_hd","pdk":"sky130A"}}\n' "$e" >"$O/lvs-$e-request.json"
  "${K[@]}" lvs "$O/lvs-$e-request.json" --format json >"$O/lvs-$e.json" 2>"$O/lvs-$e.err"; echo "lvs-$e $?"
done
python3 verification/equiv/run_rtl_equiv.py --netlist "synth=verification/records/place-and-route/artifacts/20261027-013900-98bf55d/modexp_synth_tied.v" \
  --netlist "as-built=$S/$r/modexp.v" --out "$O/rtl-equiv" >"$O/rtl-equiv.log" 2>&1; echo "rtl-equiv $?"
sed "s#\"../../layout/modexp.v\"#\"../../../../../../$S/$r/modexp.v\"#; s#\"../records/#\"../../../../#" \
  verification/equiv/request-synth-vs-as-built.json >"$ART/$r/request-synth-vs-trial.json"
python3 verification/equiv/run_equiv.py --request "$ART/$r/request-synth-vs-trial.json" --negative-control --out "$O/equiv" >"$O/equiv.log" 2>&1; echo "equiv $?"
python3 - "$O" "$S/$r/modexp.v" "$HD/verilog" <<'PY'
import json, os, sys
o, netlist, hd = sys.argv[1:]
req = json.load(open("verification/gate-level/request-modexp-gate-level.json"))
req["sources"] = [f"{hd}/primitives.v", f"{hd}/sky130_fd_sc_hd.v", os.path.abspath(netlist)]
req["testbench"]["search_path"] = os.path.abspath("verification")
json.dump(req, open(f"{o}/gate-sim-request.json", "w"), indent=2)
PY
uvx --from "klayout-tools[functional-verification]==0.8.0" --with cocotb==2.1.0 klt functional-verification "$O/gate-sim-request.json" --format json >"$O/gate-sim.json" 2>"$O/gate-sim.err"; echo "gate-sim $?"
# same extract + klayout LVS with a newer klt, for the power-pin verdict
N=(uvx --from klayout-tools==0.10.10 klt)
mkdir -p "$O/klt-0.10.10"
"${N[@]}" extract "$S/$r/modexp.gds" --deck sky130 --abstract-cells 'sky130_fd_sc_hd__*' \
  --abstract-cell-lef "$HD/lef/sky130_fd_sc_hd.lef" --def-net-names --def-pins "$S/$r/modexp.def" \
  -o "$O/klt-0.10.10/modexp_layout_abstracted.spice" --format json >"$O/klt-0.10.10/extract.json" 2>"$O/klt-0.10.10/extract.err"; echo "extract-new $?"
sed 's#"../modexp.v"#"../../modexp.v"#' "$O/lvs-klayout-request.json" >"$O/klt-0.10.10/lvs-klayout-request.json"
"${N[@]}" lvs "$O/klt-0.10.10/lvs-klayout-request.json" --format json >"$O/klt-0.10.10/lvs-klayout.json" 2>"$O/klt-0.10.10/lvs.err"; echo "lvs-new $?"
