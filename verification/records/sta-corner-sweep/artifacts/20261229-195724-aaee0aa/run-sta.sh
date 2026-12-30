#!/usr/bin/env bash
# usage (repo root): run-sta.sh <route>...
# Exits non-zero if any requested extraction or STA run fails; a failed route
# is left without a result file, never with an earlier run's.
A=verification/records/sta-corner-sweep/artifacts/20261229-195724-aaee0aa
S=.artifact-staging/20261229-195724-aaee0aa
[ "$#" -gt 0 ] || set -- control t1-ss-p40 t2-ss-p20 t3-tt-p2 t4-ss-p20-fanout8 t5-ss-p20-util55
# drop the previous results before any input is replaced
for r in "$@"; do
  rm -f "$S/$r/sta-results.json" "$S/$r/sta-openrcx-results.json" || exit 1
done
python3 "$A/make-sta-requests.py" "$@" || exit 1
status=0
for r in "$@"; do
  "$A/extract-openrcx-trial.sh" "$S/$r" || { echo "openrcx $r failed"; tail "$S/$r"/*.log; status=1; continue; }
  for k in sta sta-openrcx; do
    PDK=sky130A timeout 900 uvx --from "klayout-tools==0.10.0" klt sta "$A/$r/$k-request.json" --format json > "$S/$r/$k-results.json" 2>"$S/$r/$k.err"
    rc=$?
    echo "$r $k $rc"; tail -3 "$S/$r/$k.err"
    if [ "$rc" -ne 0 ]; then
      mv -f "$S/$r/$k-results.json" "$S/$r/$k-failed.json"
      status=1
    fi
  done
done
exit "$status"
