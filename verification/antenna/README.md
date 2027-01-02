# verification/antenna/ — antenna-ratio evidence for the routed GDS

The antenna-ratio verdict on `layout/modexp.gds`, from two engines, and the
one derivation behind the numbers cited for it. Record
`verification/records/antenna/records/20261221-182512-1c952ca.md` (issue
#707) is the evidence; this directory is how its `klt` half is reproduced.

**Verdict, with its bound.** `klt erc --pdk sky130` at klt 0.8.0, the pin when the record was made, passes
every one of the 1842 gates on `li1`, `met1` and `met2` (worst cumulative
ratio 18.35 / 75, 62.52 / 400, 81.79 / 400). `met3`, `met4` and `met5` are
`unchecked` there (`missing_antenna_limit`), so they rest on OpenROAD's
`antenna_violation_count: 0` alone; the gate level is the ratio's reference
and is never graded. Read the record for what each engine's number does and
does not mean.

## Contents

This README is the directory's only file. The record's committed summary was
reduced from the stored full report by `summarize_erc_antenna.py`, which
reads the klt 0.8.0 report format only and refuses a later klt's compacted
one; it served that one recorded run, so it and its self-test are not on
`main` (issue #801). Commit `695a3dd` holds both:
`git show 695a3dd:verification/antenna/summarize_erc_antenna.py` and
`git show 695a3dd:verification/antenna/test_summarize_erc_antenna.py`. To run
either, check out that commit: the summarizer imports `verification/_repo_utils`
from next to its own location, so a copy written elsewhere does not run.

Why a summary: `--pdk` is the only `klt erc` form that grades antenna ratios
and the only one that cannot be made small (`--omit-antenna-tables` is refused
once a level is graded), so the graded report is 5.9 MB of mostly passing
rows. Per `verification/README.md` ("Artifact store") those bytes live in the
artifact store and git keeps a 6 kB summary. Nothing on `main` re-derives
that summary: a new antenna record (after a layout rebuild or a klt pin bump)
needs the summarizer restored from `695a3dd` (extended first if the pin has
moved past 0.8.0), or a new summary method.

## Where the evidence lives

- Record: `verification/records/antenna/records/20261221-182512-1c952ca.md`
- Committed summary:
  `verification/records/antenna/artifacts/20261221-182512-1c952ca/antenna-summary.json`
- Full report (artifact store, not committed):
  `manifests/artifacts/antenna-20261221-182512-1c952ca.manifest.json`

## Reproduce

With klt 0.8.0, the release that produced the record, not the current pin
(`scripts/klt-pin.sh`): 0.10.15 writes different report bytes, so the digest
does not match and a replay of the stored report reads `drifted`. `uvx` runs
0.8.0 from a throwaway environment. From the repository root. The spec is the
one T1 item 11 used when the record was made; item 11 now uses
`layout/erc/item-11-supply-spec.json`. `--pdk sky130` is klt's built-in limit
table, so no PDK install is consulted.

A fresh run (3 s). The report carries no path or timestamp, and every run at
0.8.0 has produced the same bytes, so the fresh report is checked against
the record by digest: it must hash to the `source_report.sha256` the
committed summary records.

```bash
klt08() { uvx --from "klayout-tools==0.8.0" klt "$@"; }
mkdir -p .artifact-staging/20261221-182512-1c952ca        # gitignored
klt08 erc layout/modexp.gds layout/erc/erc-supply-spec.json --pdk sky130 --format json \
  > .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json       # exit 0
sha256sum .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json # be4fe1f0... == source_report.sha256
```

The stored report, re-graded from itself (`--force` lets it replace the copy
above):

```bash
klt08 artifact get manifests/artifacts/antenna-20261221-182512-1c952ca.manifest.json --force \
  -o .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json
klt08 erc --check .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json --rerun   # status: match
```

**Retrieve it inside the checkout.** `klt erc --check` resolves the report's
`spec` against the current directory and its repo-scoped `file.path` against
the git checkout the report sits in. A copy outside any checkout fails both
ways: cheap `--check` prints `status: drifted` with `actual: null` for the
layout (the bytes are identical), and `--rerun` says the report has no `file`
field to rerun. Filed as
[klayout-tools#10218](https://github.com/2AMLogic/klayout-tools/issues/10218).

## Negative control (not committed)

The record's `pass` is a computed verdict: one over-limit strip on one gate
net flips exactly one gate. To rebuild the control, write a scratch copy of
the GDS with one box on `met2` (69/20) rising from the die's top edge, where
nothing else is drawn — a 0.14 µm × 1000 µm strip overlapping the top-edge
`met2` shape of the net the report labels `A0`:

```python
import klayout.db as db
ly = db.Layout(); ly.read("layout/modexp.gds"); top = ly.top_cell()
top.shapes(ly.layer(69, 20)).insert(db.Box(90780, 148870, 90920, 1150870))  # 1 nm units
ly.write("/tmp/modexp-antenna-control.gds")
```

Then:

```bash
klt08 erc /tmp/modexp-antenna-control.gds layout/erc/erc-supply-spec.json --pdk sky130 --format json \
  > /tmp/erc-control.json                              # exit 3
jq '{status,
    antenna_verdicts: ([.gates[].antenna_verdict] | group_by(.) | map({(.[0]): length}) | add),
    violating: [.gates[] | select(.antenna_verdict == "violate")
                | {net, levels: [.levels[] | select(.verdict == "violate")
                                 | {layer, antenna_ratio, antenna_ratio_max}]}]}' \
  /tmp/erc-control.json
```

Expect `status: violations`, `antenna_verdicts: {"pass_partial": 1841,
"violate": 1}`, and one `violating` entry: net `A0`, `met2` `antenna_ratio`
580.317071 against `antenna_ratio_max` 400. Gate ids are assigned in iteration
order, so compare gates as a multiset when diffing against the committed
report: exactly one differs. (GDS timestamps make each write's bytes differ;
the report does not.)
