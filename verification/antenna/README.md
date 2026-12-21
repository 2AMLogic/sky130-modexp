# verification/antenna/ — antenna-ratio evidence for the routed GDS

The antenna-ratio verdict on `layout/modexp.gds`, from two engines, and the
one derivation behind the numbers cited for it. Record
`verification/records/antenna/records/20261221-182512-1c952ca.md` (issue
#707) is the evidence; this directory is how its `klt` half is reproduced.

**Verdict, with its bound.** `klt erc --pdk sky130` at the pinned klt passes
every one of the 1842 gates on `li1`, `met1` and `met2` (worst cumulative
ratio 18.35 / 75, 62.52 / 400, 81.79 / 400). `met3`, `met4` and `met5` are
`unchecked` there (`missing_antenna_limit`), so they rest on OpenROAD's
`antenna_violation_count: 0` alone; the gate level is the ratio's reference
and is never graded. Read the record for what each engine's number does and
does not mean.

## Contents

- `summarize_erc_antenna.py` — reduces a full `klt erc --pdk ... --format
  json` report to the committed per-level summary (verdict counts, worst
  ratio and its limit, gates with conductor on the level, coverage counts and
  skip reasons per level, the GDS and spec content hashes, and every
  violating gate verbatim). `--check` byte-compares a committed summary
  against a report.
- `test_summarize_erc_antenna.py` — its self-test, run by `npm run lint`.

Why a summary: `--pdk` is the only `klt erc` form that grades antenna ratios
and the only one that cannot be made small (`--omit-antenna-tables` is refused
once a level is graded), so the graded report is 5.9 MB of mostly passing
rows. Per `verification/README.md` ("Artifact store") those bytes live in the
artifact store, git keeps a 6 kB summary, and the summarizer is the committed
definition of how one comes from the other. It refuses a report that is not a
`--pdk` run or is not internally consistent (`gate_count` vs `gates[]`, one
layer order, a level graded exactly when it has a limit, coverage counts equal
to the graded verdicts) rather than summarizing it.

## Where the evidence lives

- Record: `verification/records/antenna/records/20261221-182512-1c952ca.md`
- Committed summary:
  `verification/records/antenna/artifacts/20261221-182512-1c952ca/antenna-summary.json`
- Full report (artifact store, not committed):
  `manifests/artifacts/antenna-20261221-182512-1c952ca.manifest.json`

## Reproduce

With the pinned klt (`scripts/klt-pin.sh`) as `$KLT`, from the repository
root. The spec is the T1 item 11 one, unmodified; `--pdk sky130` is klt's
built-in limit table, so no PDK install is consulted.

A fresh run, checked against the committed summary (3 s; two runs at the pin
produced byte-identical reports):

```bash
mkdir -p .artifact-staging/20261221-182512-1c952ca        # gitignored
$KLT erc layout/modexp.gds layout/erc/erc-supply-spec.json --pdk sky130 --format json \
  > .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json       # exit 0
python3 verification/antenna/summarize_erc_antenna.py \
  .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json \
  --check verification/records/antenna/artifacts/20261221-182512-1c952ca/antenna-summary.json
```

The stored report, re-graded from itself (`--force` lets it replace the copy
above):

```bash
klt artifact get manifests/artifacts/antenna-20261221-182512-1c952ca.manifest.json --force \
  -o .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json
klt erc --check .artifact-staging/20261221-182512-1c952ca/erc-antenna-report.json --rerun   # status: match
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
$KLT erc /tmp/modexp-antenna-control.gds layout/erc/erc-supply-spec.json --pdk sky130 --format json \
  > /tmp/erc-control.json                              # exit 3
python3 verification/antenna/summarize_erc_antenna.py /tmp/erc-control.json
```

Expect `status: violations`, `gate_verdicts: {"pass_partial": 1841,
"violate": 1}`, and one `violating_gates` entry: net `A0`, `met2` ratio
580.317071 against 400. Gate ids are assigned in iteration order, so compare
gates as a multiset when diffing against the committed report: exactly one
differs. (GDS timestamps make each write's bytes differ; the report does not.)
