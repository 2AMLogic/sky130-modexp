#!/usr/bin/env bash
# usage (repo root): run-sta.sh <route>...
A=verification/records/sta-corner-sweep/artifacts/20261229-195724-aaee0aa
S=.artifact-staging/20261229-195724-aaee0aa
python3 "$A/make-sta-requests.py" "$@" || exit 1
for r in "$@"; do
  "$A/extract-openrcx-trial.sh" "$S/$r" || { echo "openrcx $r failed"; tail "$S/$r"/*.log; continue; }
  for k in sta sta-openrcx; do
    PDK=sky130A timeout 900 uvx --from "klayout-tools==0.10.0" klt sta "$A/$r/$k-request.json" --format json > "$S/$r/$k-results.json" 2>"$S/$r/$k.err"
    echo "$r $k $?"; tail -3 "$S/$r/$k.err"
  done
done
