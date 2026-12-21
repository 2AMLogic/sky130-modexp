# 0021: Seven slow-corner Clock periods move to their propagated-clock measurements; record `0020` Decision 2 is superseded at those corners only

- **Status**: ratified
- **Date**: 2026-12-10
- **Decided by**: Ratified by the operator (`rjwalters`) on PR #544: the
  2026-12-13 attended-session ruling "DR-0021 is ratified at head
  `ea6a5bbe30fb00f2a413a41b44db1e608f21f9b1`" (comment 7688437582), with the
  human-merge hold released at 2026-12-14T05:19:00Z (comment 7688472064)
  and the PR merged at 2026-12-14T05:19:05Z. The text below this ruling is the original automated
  proposal, kept as history. It was a Builder proposal on issue #520 that
  executed option `a` of the decision on the propagated-clock re-run (the
  seven periods as measured, then re-run and re-grade), auto-selected under
  `--yolo` (confidence 88%, attended `/fleet-decide` round `20261210-r37`,
  `r37-q02`). That auto-selection was **not an operator ruling**; at the time
  of the proposal no operator ruling covered this record (the operator's
  2026-12-09 ruling (option `a`) and the 2026-12-10 ruling that ratified
  record `0020` on PR #540 both addressed record `0020`). The operator was the
  ratifying key, as for records `0017` and `0020`. The normal two-key step
  (EE key, then market key) and its `relax-after-measured-FAIL` check applied
  to that PR and were not waived. This record edits no spec text and no record
  file: `spec/modexp.md` and the files of records `0001`-`0020` are textually
  unchanged. It supersedes record `0020` Decision 2 at seven corners only; see
  "What this record supersedes".

## Context

Record `0020` scoped the Clock row and held each of the eight slow-silicon
corners to the period measured by the ideal-clock sweep of record
`20261027-013950-98bf55d`. It called those periods "ideal-clock, no-SPEF
measurements with zero margin", asked for the re-grade run to set
`constraints.propagated_clock: true`, and made a propagated-clock miss at them
"a new fact for a new record". The operator ratified record `0020` on
2026-12-10 (PR #540). Its file still reads `Status: proposed`, because nothing
has edited it since, and this record does not edit it either.

That re-grade run is record `20261210-205343-00f63a1`
(`verification/records/sta-corner-sweep/records/20261210-205343-00f63a1.md`,
envelope
`verification/records/sta-corner-sweep/artifacts/20261210-205343-00f63a1/sta-dr0020-results.json`):
one `klt sta` request over the committed `layout/modexp.def`
(`sha256:9cfbe9ee…`) at the record `0020` periods, exact and unpadded, over
the same 18 corners, with `constraints.propagated_clock: true` (`klt` 0.10.0
in a throwaway environment, open_pdks f6eeac7).

**Result: 11 of the 18 corners meet their record `0020` period and seven do
not.** Setup misses by 0.02359 ns to 0.04142 ns at seven `ss` corners, with 14
violating endpoints in total across them. The ten 100 MHz corners and
`ss_n40C_1v28` meet theirs. Hold slack is non-negative at all 18 corners
(+0.23018 ns at `ff_n40C_1v95` to +2.14828 ns at `ss_n40C_1v28`) and
`timing_status` is `constrained` at all 18, so the failure is purely setup.
T1 item 5 therefore still grades `unmet` (`check_failed`), and no further
sweep can change that: the periods are ratified, and agents do not relax the
spec to make a result pass. What the Clock row holds work to at those seven
corners is a decision. This record is a proposal for it.

**Why the seven miss.** The record's control run, the same request under the
ideal clock, closes all 18 corners at the record `0020` periods, by 0.00165 ns
to 0.00897 ns at the eight `ss` corners whose period is a measured one. That
margin is only record `0020`'s round-up to 0.01 ns. Propagating the clock costs
0.02767 ns to 0.04529 ns of setup slack at the seven corners. At
`ss_n40C_1v28`, it increases the passing margin from 0.00795 ns to
0.01511 ns. The seven misses reflect the clock-tree cost at periods derived
from zero-margin ideal-clock measurements. They are not a
change of layout, tool or corner set: both runs use the same DEF and the same
18 liberty decks, the control reproduces the earlier record's ideal-clock
numbers exactly, and the worst setup path is the same one at every corner
(`_1271_/Q` to `_1241_/D` or `_1244_/D`, the single-cycle `S_MM_RUN` datapath
of `rtl/modexp.v`).

**Measurement conditions, which bound every number below.** The cited run is
`clock_mode: "propagated"` over a post-CTS clock tree of 130 sinks, with a
network latency of 0.219769 ns (`ff_n40C_1v95`) to 1.797556 ns
(`ss_n40C_1v28`). It has no SPEF (`spef_path: null`, `parasitics_source:
"none"`), no clock uncertainty, no timing derate and no I/O delays, and at
every corner `constraint_completeness` is `"incomplete"`: 17 endpoints (`done`,
`result[0..15]`) are unconstrained. The figures below are therefore
propagated-clock figures without wire parasitics and with an incomplete
constraint set. They are a less optimistic reading of this layout than record
`0020`'s, not SPEF-annotated signoff numbers.

Every number in this record is quoted from record `20261210-205343-00f63a1`
and its envelope. No new sweep was run for this record.

## Decision

This record is an addition to the `spec/modexp.md` Clock row; the ratified
text is not edited.

1. **At the seven `ss` corners that miss their record `0020` period under the
   propagated clock, the period held to becomes that period plus the setup
   shortfall, rounded *up* to 0.01 ns.**

   | corner | period in record `0020` (ns) | setup slack (ns) | hold slack (ns) | period held to (ns) | about (MHz) |
   | --- | --- | --- | --- | --- | --- |
   | ss_100C_1v60 | 10.19 | -0.02466 | +0.73906 | 10.22 | 97.85 |
   | ss_n40C_1v60 | 11.92 | -0.02456 | +0.76008 | 11.95 | 83.68 |
   | ss_n40C_1v60_ccsnoise | 11.92 | -0.02456 | +0.76008 | 11.95 | 83.68 |
   | ss_100C_1v40 | 14.82 | -0.04131 | +1.06367 | 14.87 | 67.25 |
   | ss_n40C_1v44 | 18.95 | -0.02359 | +1.14404 | 18.98 | 52.69 |
   | ss_n40C_1v40 | 22.01 | -0.03613 | +1.30844 | 22.05 | 45.35 |
   | ss_n40C_1v35 | 27.27 | -0.04142 | +1.58094 | 27.32 | 36.60 |

   Setup and hold slack are the propagated-clock values of record
   `20261210-205343-00f63a1`. For example 27.27 + 0.04142 = 27.31142, which
   rounds up to 27.32. The last column is 1000 divided by the period held to,
   and is approximate. Each period is the measured critical-path delay of its
   corner under the propagated clock: the envelope's `fmax_mhz` is 97.8985 at
   `ss_100C_1v60`, 83.7201 at both `ss_n40C_1v60` corners, 67.2888 at
   `ss_100C_1v40`, 52.7048 at `ss_n40C_1v44`, 45.3594 at `ss_n40C_1v40` and
   36.6147 at `ss_n40C_1v35`.

   **These periods are propagated-clock, no-SPEF, zero-margin figures** (see
   "Measurement conditions"). Zero margin means that if a corner's critical
   path delay is unchanged at its new period, that corner passes by the
   round-up remainder only, 0.00387 ns to 0.00869 ns. Nothing has measured
   that; the re-run in Consequences is the test. Once ratified, these are the
   figures work is held to. They are not a claim that a SPEF-annotated run of
   this layout meets them, and they leave no allowance for one.

2. **The other 11 corners keep their record `0020` periods.** Record `0020`
   Decision 1 stands: 10.0 ns at the ten corners where 100 MHz is measured to
   close, all of which meet it under the propagated clock. Record `0020`
   Decision 2 stands at `ss_n40C_1v28`: 40.34 ns, which that corner met with
   +0.01511 ns to spare under the propagated clock. The binding corner is
   still `ss_n40C_1v28`.

3. **Hold is unchanged.** Record `0020` Decision 3 stands: non-negative hold
   slack at all 18 corners. Record `0020` left hold under a propagated clock
   open; record `20261210-205343-00f63a1` measures it non-negative at all 18,
   still without a SPEF.

4. **The corner set (record `0001` Decision 4) is unchanged**, as is the
   500 MHz stretch goal and record `0020` Decision 5: a later re-measure that
   disagrees is a new fact for a new record and does not retroactively change
   this one.

## What this record supersedes

- **Record `0020` Decision 2, at the seven corners in the table, and only
  there.** Their periods move from the ideal-clock measurement to the
  propagated-clock one, by 0.03 ns to 0.05 ns each. This is the step record
  `0020` named for a re-measure that disagrees. Its text, including its
  Context table, stays as written. Once this record is ratified, it governs
  where the two differ at those seven corners.
- **Nothing else in record `0020`.** Decision 1, the `ss_n40C_1v28` period,
  Decisions 3-5, and its supersession of records `0004`, `0005` and `0007` all
  stand.

**This record lowers no corner that record `0020` held to 100 MHz.** Every
corner in the table was already off the 100 MHz target by record `0020`. What
record `0020` superseded is neither widened nor narrowed here, and no corner
is dropped.

**Record `0004`'s three bounds on the item 5 exception, as record `0020`
restated them.** It requires that anything citing them restate them:

1. *FAIL, not pass-with-caveats; Clock row not amended; matrix not narrowed.*
   Unchanged since record `0020`: the Clock row is scoped as record `0020` set
   out, the matrix is not narrowed, and item 5 still renders `unmet` from the
   cited evidence until a re-run at ratified periods passes.
2. *No claim may say the block "closes 100 MHz" without naming the corner
   set* (record `0002` Decision 1). **Still honoured**: see "What
   sim-validated no longer claims".
3. *Time-bounded by a named, measured exit* (`0004` Decision 2). **Not
   changed** by this record.

## What "sim-validated" no longer claims

"Sim-validated" for this block does not mean "meets 100 MHz across the full
PVT matrix". It means: bit-exact correct (the cocotb suite, unchanged); at the
ten corners of record `0020` Decision 1, setup and hold closed at 10.0 ns,
under the propagated clock as well as the ideal one; hold closed at all 18
corners; and the eight slow-silicon corners characterised by measured period,
down to 40.34 ns at `ss_n40C_1v28`.

Under this record the Clock row is **lowered again at seven of those eight
corners**, from record `0020`'s ideal-clock figures to the propagated-clock
ones in the table. Seven of the eight periods are now propagated-clock figures
with zero margin; the eighth (`ss_n40C_1v28`) is still record `0020`'s
ideal-clock figure, which the propagated run met. All of them are no-SPEF
results with 17 unconstrained endpoints at every corner, and no run has yet
applied the seven new periods.

The block is not claimed to run at 100 MHz at low voltage and slow process.
Any statement about the clock must carry the corner it was measured at and
the clock mode it was measured under: at the record `0020` periods, the same
layout has 0.02767 ns to 0.04529 ns more setup slack at the seven corners
under the ideal clock than under the propagated one. No claim is made, or
implied, about any external figure.

## Alternatives considered

- **Grade item 5 on the ideal-clock control.** The control run closes all 18
  corners at the record `0020` periods. Not chosen by the `r37-q02` selection:
  record `0020` asks for the propagated re-run, and an ideal clock assumes no
  clock-tree delay and no skew, so it is the more optimistic reading of the
  same layout. The control envelope stays in the artifact store, uncited,
  should the operator rule otherwise.
- **Change the layout to recover the 23.6 to 41.4 ps.** Record `0020`'s
  periods would then stand, but a new layout is a new design revision whose
  timing must be re-measured at all 18 corners and recorded by a new record
  (record `0020` Decision 5). Not chosen by the `r37-q02` selection.
- **Pad the periods** beyond the round-up to 0.01 ns, to leave room for a
  SPEF-annotated run. Not chosen by the `r37-q02` selection, which fixes the
  periods at the measured value rounded up to 0.01 ns. A padded period is a
  weaker target than the layout's measured limit, so a pass against it would
  say less about the layout.

## Consequences

- **Nothing is re-graded by this PR, and no run has applied the seven periods
  yet.** Until this record is ratified and the re-run below is committed,
  `verification/signoff/block-manifest.json` cites the propagated-clock run at
  the record `0020` periods, and T1 item 5 stays `unmet` (`check_failed`).
- **The re-run is the test of these periods, and it comes after ratification.**
  That a period increased by its shortfall closes is **not verified**: it
  assumes the critical path delay at each corner is the same at the new period
  as at the record `0020` period. After the operator ratifies this record, the
  same 18-corner `klt sta` is re-run as one request over the same
  `layout/modexp.def` and the same corner set, with
  `constraints.propagated_clock: true` and `constraints.clocks[0].period_ns`
  set to the periods of Decision 1 at the seven corners and of record `0020`
  Decisions 1-2 at the other 11, exact and unpadded. It needs a klt that
  accepts a period map, at or past the 0.10.0 of record
  `20261210-205343-00f63a1`: the repository's pinned 0.8.0 rejects one
  (`scripts/setup-env.sh`, `verification/signoff/run-signoff.sh`), and a pin
  bump is its own reviewed change. The result is recorded append-only under
  `verification/records/` with the request file attached, and the manifest
  cites it.
- **How the re-run is accepted.** The pinned grader's STA check requires
  `timing_status: "constrained"` and non-negative setup slack at each reported
  corner. It accepts null hold slack and rejects any negative measured hold
  slack. In a klt 0.8.0 check with temporary manifests outside the repository,
  an envelope with passing setup and null hold slack at every corner graded
  item 5 `met` when paired with the functional-verification citation below.
  The grader does not compare applied periods with ratified periods. Before
  accepting item 5, the reviewer checks the attached request against Decisions
  1 and 2, then verifies the following in the cited STA results envelope.

  - The envelope reports `clock_mode: "propagated"`. Its `corners[]` contains
    exactly one result for each of the 18 corner names in
    `flow/sta-modexp.json` (`pdk.corners`), with no additional corners.
  - For each named result, `clock_targets.clocks[0].period_ns` for `clk`
    equals the ratified period for that corner in Decisions 1 and 2.
  - That same result reports `timing_status: "constrained"`, and both
    `worst_slack_ns` (setup) and `worst_hold_slack_ns` are measured numbers
    greater than or equal to zero.

  A missing measurement or a mismatch in any of these checks prevents
  acceptance, even if the pinned grader reports `met`.
- **Item 5 also needs a functional-verification citation.** The item asks for
  a `klt sta` report and a `klt functional-verification` report, and the
  pinned grader enforces both: in the same check, a passing `sta` citation on
  its own leaves item 5 `unmet` (`partial_coverage`), and the same citation
  with the existing item 7 functional-verification evidence grades `met`. The
  re-grade therefore adds that existing citation to item 5.
- **If a corner still fails under the propagated clock, that is another new
  fact for a new record.** The periods, the grader, the corner set and
  `spec/modexp.md` are not edited to force `met`.
- **What is given up.** The Clock row is 0.03 ns to 0.05 ns slower at seven
  corners than record `0020` states, and the figures the block is held to
  carry no margin, no SPEF and an unconstrained interface (`done`,
  `result[0..15]`). A SPEF-annotated or uncertainty-limited run of this layout
  may need slower periods again, which would be one more record of this kind.
- **Divergence from sibling practice is partly closed.** Record `0020` stated
  that the sibling digital canary `sky130-hyperram-ctrl` measures its
  post-route timing with a propagated clock. At seven of the eight slow
  corners this record does the same; `ss_n40C_1v28` keeps an ideal-clock
  figure.
- `spec/modexp.md` still reads 100 MHz unscoped; readers must consult record
  `0020` and this one. Once this record is ratified, design work targeting
  the `ss` corners is held to the table above.
