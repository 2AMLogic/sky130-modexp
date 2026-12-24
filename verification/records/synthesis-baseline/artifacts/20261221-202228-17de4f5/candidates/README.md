# Candidates for record 20261221-202228-17de4f5 (issue #709)

**Nothing in this directory is landed.** The committed design is
`rtl/modexp.v` and its number is the control row of record
`../../records/20261221-202228-17de4f5.md`: **717 cells, 7144.352 um^2,
130 flops** through `flow/synthesize-modexp.json` on the pinned toolchain,
and its committed layout is `layout/modexp.def`, which meets all 18
DR-0021 periods (record `20261214-060400-cf4ab83`). Every figure for the
files below is in that record and in `results.json` here. The decision they
price is proposed, not ratified: `spec/decision-records/0025-...md`.

## What is here

- `rtl/` -- three copies of `rtl/modexp.v`, each with one or two edits
  (`diff -u rtl/modexp.v <file>` is the whole change):
  - `c1-fixed-latency.v` -- **fixed latency**. `S_AFTER` always follows the
    square with the multiply and commits the product only when the exponent
    bit is set. Control logic only; the `S_MM_RUN` datapath is untouched.
  - `c2-held-result.v` -- **held result**. The working power moves to an
    internal register `acc`; `result` loads from it in `S_FINISH`, with
    `done`, and is no longer written on `start`.
  - `c3-fixed-latency-held-result.v` -- both edits.
- `tools/` -- the harness, frozen as run from `flow/build/candidates/tools/`
  (copy this directory's `rtl/` and `tools/` there to re-run; that tree is
  gitignored). The control is the committed `rtl/modexp.v`, read from the
  repository, so nothing else needs staging:
  - `synthesize-all.sh <candidates-dir> <out-dir>` -- the control through
    the committed request, each candidate through a copy of it with only
    `sources` swapped; `klt synthesize` at the pinned klt.
  - `run-candidates.py --candidates-dir <dir> --out-dir <dir>` -- the
    gate and the measurement. The gate is `verification/cross_check.py`'s
    own `build_request()` / `run_width()` with `sources` pointed at the
    candidate (WIDTH 4/6/8/16, 500 cases each, pinned seeds). The
    measurement is `latency_hold_tb.py` through the same request shape:
    exhaustive in-domain at WIDTH 4 and 5, 2000 seeded random vectors at
    WIDTH 16 and 32.
  - `latency_hold_tb.py` -- the cocotb testbench: cycles from `start` to
    `done` in the DR-0001 convention, checked against record 0001's formula
    (control schedule) or the fixed bound, and the busy edges on which
    `result` differs from its pre-`start` value.
  - `collect.py --evidence <dir> --out results.json [--tables]` -- derives
    `results.json` and the record's tables from the stored envelopes.
- `requests/` -- the scratch requests, frozen as emitted. Their relative
  paths are as run from `flow/build/candidates/`: the three synthesis
  requests point back at `../../rtl/<candidate>.v`, the place-and-route
  requests at the tied netlist beside them, the STA requests at the routed
  DEF. Each equals the committed request it copies on every key but the one
  named in the record.
- `results.json` -- every measured number, collected from the envelopes.

## Where the raw outputs are

The envelopes, mapped and routed netlists, DEF/GDS, STA results and the
per-vector transcripts are in the artifact store under
`manifests/artifacts/synthesis-baseline-20261221-202228-17de4f5.manifest.json`
(`klt artifact verify` on it from a fleet worker); none of those bytes is
committed.

## Read the cell deltas with care

Issue #698 has since landed (record `20261221-185133-989f722`, `docs/baseline.md`): reordering declarations alone moves the **control** between 702 and 743 cells (the as-written file plus 32 seeded shuffles; a span of 41). The single-run increases of +23 (`c1`) and +29 (`c2`) are smaller than that span and +71 (`c3`) exceeds it. In absolute counts `c1`'s 740 lies within the sampled control range, while `c2`'s 746 and `c3`'s 788 exceed its upper end by 3 and 45. The baseline's rule is that two RTL versions are compared band against band, with the same seed and variant count; no band was measured for any candidate, so no conclusion about a cell-count difference between these versions is drawn.

The +16 flops of the held-result edit follow from its 16-bit register. The
timing rows are the firmer difference: as routed with the committed recipe, the
fixed-latency candidates meet 9 of the 18 DR-0021 periods and the held-result
candidate 10, where the committed layout meets 18.
