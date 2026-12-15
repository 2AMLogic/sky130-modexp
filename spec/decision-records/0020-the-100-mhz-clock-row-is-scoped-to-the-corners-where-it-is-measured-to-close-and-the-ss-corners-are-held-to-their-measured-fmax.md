# 0020: The 100 MHz Clock row is scoped to the corners where it is measured to close; the ss corners are held to their measured Fmax (a supersession of the "target is not lowered" bar in records `0004`, `0005` and `0007`)

- **Status**: ratified
- **Date**: 2026-12-10
- **Decided by**: Builder proposal on issue #520, executing the operator's
  2026-12-09 ruling (option `a`, attended `/fleet:decide` round `20261209-r33`,
  `r33-q61`). The operator is the ratifying key: merging this PR ratifies this
  record, as for record `0017`. This record edits no spec text
  and no ratified record file: `spec/modexp.md` and the files of records
  `0001`-`0019` are textually unchanged. It does, however, **supersede in
  effect** the forward-binding "target is not lowered" bar of records `0004`,
  `0005` and `0007`; see "What this record supersedes" below.
- **Superseded in part by**: [0021](0021-seven-slow-corner-periods-move-to-their-propagated-clock-measurements-and-supersede-record-0020-decision-2-at-those-corners-only.md#what-this-record-supersedes)
  (Decision 2 at the seven slow-silicon corners listed in DR-0021's table only;
  Decision 1, `ss_n40C_1v28`, Decisions 3-5, and the supersessions of `0004`,
  `0005`, and `0007` stand)

## Context

`spec/modexp.md` Decision 2 ratifies 100 MHz as the Phase 2 clock target and
names its revisit trigger: the first OpenROAD timing-closure run reports an
achievable Fmax, and that measured result becomes the number future work is
held to. Record `0004` disclosed T1 item 5 as unmet for this reason, and records
`0011`-`0019` probed carry-save, retiming, depth, q-loop and pipelined-halves
kernels without closing the binding corner (best probe-only result: -1.006 ns at
10 ns, record `0019`). Agents may not relax the ratified spec, so no further
sweep can change the grade.

The evidence is the STA record `20261027-013950-98bf55d`
(`verification/records/sta-corner-sweep/records/20261027-013950-98bf55d.md`),
whose artifact directory is `20261027-013900-98bf55d`
(`verification/records/sta-corner-sweep/artifacts/20261027-013900-98bf55d/sta-corner-sweep-results.json`,
`klt sta`, open_pdks f6eeac7, routed `layout/modexp.def`, 18 corners, setup and
hold both reported). Hold has 0 violations at all 18 corners. Setup closes at
10 of 18 and fails at 8. All numbers below are quoted from that file; no new
sweep was run.

**Measurement conditions, which bound every number below.** The run is
`clock_mode: "ideal"` with `clock_propagation: null`, no clock uncertainty and
no SPEF (`spef_path: null`, no wire-load model), although `layout/modexp.def`
is post-CTS. At every corner `constraint_completeness` is `"incomplete"`: 17
endpoints (`done`, `result[0..15]`) are unconstrained. The setup and hold
figures here are therefore ideal-clock, no-wire-RC figures: an optimistic
bound on setup, and a hold margin from which launch/capture skew has been
removed. They are not propagated-clock signoff numbers.

| corner | setup WNS (ns) | Fmax (MHz) | hold WNS (ns) | setup violations |
| --- | --- | --- | --- | --- |
| ff_100C_1v65 | +5.964 | 247.78 | +0.289 | 0 |
| ff_100C_1v95 | +6.851 | 317.60 | +0.230 | 0 |
| ff_n40C_1v56 | +4.787 | 191.81 | +0.326 | 0 |
| ff_n40C_1v65 | +5.499 | 222.18 | +0.289 | 0 |
| ff_n40C_1v76 | +6.127 | 258.17 | +0.254 | 0 |
| ff_n40C_1v95 | +6.834 | 315.83 | +0.214 | 0 |
| ff_n40C_1v95_ccsnoise | +6.834 | 315.83 | +0.214 | 0 |
| tt_025C_1v80 | +4.824 | 193.22 | +0.346 | 0 |
| tt_100C_1v80 | +4.899 | 196.05 | +0.354 | 0 |
| ss_n40C_1v76 | +1.422 | 116.57 | +0.541 | 0 |
| ss_100C_1v60 | -0.181 | 98.22 | +0.700 | 8 |
| ss_n40C_1v60 | -1.915 | 83.93 | +0.715 | 16 |
| ss_n40C_1v60_ccsnoise | -1.915 | 83.93 | +0.715 | 16 |
| ss_100C_1v40 | -4.816 | 67.49 | +1.011 | 16 |
| ss_n40C_1v44 | -8.946 | 52.78 | +1.091 | 16 |
| ss_n40C_1v40 | -12.002 | 45.45 | +1.238 | 16 |
| ss_n40C_1v35 | -17.268 | 36.67 | +1.498 | 16 |
| ss_n40C_1v28 | -30.332 | 24.79 | +2.069 | 103 |

The binding corner is `ss_n40C_1v28` (24.79 MHz).

## Decision

This record is an addition to the `spec/modexp.md` Clock row; the ratified text
is not edited.

1. **The 100 MHz target applies at the 10 corners where it is measured to
   close** (the table's first ten rows: all `ff`, both `tt`, and
   `ss_n40C_1v76`), at 10.0 ns with non-negative setup and hold slack.
2. **At the 8 failing `ss` corners the held target is the measured period,
   ratified as a period in ns rounded *up* to 0.01 ns** (the period is the
   quantity `klt sta` takes, and rounding the frequency can land past the
   measurement: 83.93 MHz is 11.9147 ns, shorter than the measured 11.91477
   ns, so a frequency quoted to 2 dp would grade `unmet` at two corners).
   Measured from record `20261027-013950-98bf55d` (period = 10 ns minus
   setup WNS): 10.19 ns (`ss_100C_1v60`), 11.92 (`ss_n40C_1v60`, `_ccsnoise`),
   14.82 (`ss_100C_1v40`), 18.95 (`ss_n40C_1v44`), 22.01 (`ss_n40C_1v40`),
   27.27 (`ss_n40C_1v35`) and 40.34 ns (`ss_n40C_1v28`); the table's Fmax column
   is the approximate frequency of each. This is Decision 2's own revisit
   trigger: the measured result becomes the number work is held to. These
   periods are **ideal-clock, no-SPEF measurements with zero margin** (see
   "Measurement conditions"). They are the figures the ratified record
   holds work to, not a claim that a propagated-clock, SPEF-annotated run of
   this layout meets them. A later re-measure that disagrees is recorded by a
   new decision record under point 5, not absorbed here.
3. **Hold is unchanged**: non-negative hold slack at all 18 corners. The
   present evidence for it is the ideal-clock run above, whose thinnest margin
   (+0.214 ns at `ff_n40C_1v95`) is of the order of CTS skew; "0 violations"
   is an ideal-clock statement and is not established under a propagated
   clock by this record.
4. **The corner set (record `0001` Decision 4) is unchanged**, as is the 500 MHz
   stretch goal.
5. The target moves with the design: a later layout that raises a corner's Fmax
   is recorded by a new decision record, and does not retroactively change this
   one.

## What this record supersedes

The 2026-12-09 option-`a` ruling lowers the 100 MHz target at 8 of 18 corners.
Three ratified records bar that, and this record overrides them on that one
point. It must be read as superseding:

- **Record `0004` Decision 1, bound 1 and option (b).** Bound 1 says the
  exception is "a FAIL, not a pass-with-caveats" and that the Clock row "is
  not amended, the corner matrix is not narrowed"; option (b), re-ratifying
  the target down to the measured floor, was "Rejected, and named here so it
  is not attempted later". This record is option (b) applied per corner,
  chosen by the operator. Its premise is also gone: `0004` rejected (b)
  because row 6 was "a live, measured demonstration that 100 MHz is
  *reachable*" at all eighteen corners, and record `0005` Decision 1
  withdrew that claim (17 of 18, 94.57 MHz on reproduction); records
  `0011`-`0019` then showed no probed design closes the binding corner.
- **Record `0005` Decision 1, "What must still not happen".** The statement
  that the 100 MHz target is not lowered no longer holds. Its other clause,
  that the eighteen-corner matrix is not narrowed, still holds (below).
- **Record `0007`'s restatement of the operator's 2026-10-02 ruling**
  ("Lowering the 100 MHz target or dropping corners stays ruled out"), and
  the matching line in record `0019` ("Lower 100 MHz or drop corners --
  ruled out"). The 2026-12-09 ruling reverses the first half of that
  earlier operator ruling; the later ruling is the live one.

**What is not superseded.** Record `0001` Decision 4 is untouched: the corner
set stays at 18 and no corner is dropped. The target is lowered at 8 of them;
the other half of what `0007` barred, dropping corners, is not done here.

**Record `0004`'s three bounds, restated** (it requires that anything citing
it restate them):

1. *FAIL, not pass-with-caveats; Clock row not amended; matrix not
   narrowed.* **Lifted by this record** as to the Clock row, which is scoped
   here. The matrix is not narrowed. Until a re-grade lands,
   `block-manifest.json` still cites the failing sweep and item 5 still
   renders `unmet`.
2. *No claim may say the block "closes 100 MHz" without naming the corner
   set* (record `0002` Decision 1). **Still honoured**: see "What
   sim-validated no longer claims".
3. *Time-bounded by a named, measured exit* (`0004` Decision 2).
   **Not changed** by this record beyond the per-corner Fmax figures above.

## What "sim-validated" no longer claims

"Sim-validated" for this block no longer means "meets 100 MHz across the full
PVT matrix". It means: bit-exact correct (the cocotb suite, unchanged), setup
and hold closed at 100 MHz at 10 of 18 corners, hold closed at all 18, and the
8 slow-silicon corners characterised by measured Fmax, down to 24.79 MHz, where
"closed" and the Fmax figures are ideal-clock, no-SPEF results with 17
unconstrained endpoints at every corner (`constraint_completeness:
"incomplete"`); whether they hold with propagated clocks is open until the
re-run in Consequences. The
block is not claimed to run at 100 MHz at low voltage and slow process. Any
statement about the clock must carry the corner it was measured at. No claim is
made, or implied, about any external figure.

## Alternatives considered

- **Commission a new architecture track beyond records `0011`-`0019`** (option
  `b`) — not chosen by the operator; six probes have missed, and the latency
  clause of record `0001` would likely need superseding.
- **Leave item 5 unmet and close #520 as not planned** (option `c`) — not chosen
  by the operator; it leaves epic #12 unable to complete.
- **Lower a single global ss target** — a single number would either be the
  24.79 MHz binding value, which understates eight corners, or would fail
  again; per-corner measured Fmax is the more honest statement.

## Consequences

- **Item 5 re-grade is deferred past ratification, not blocked by the grader.**
  T1 item 5 grades a `klt sta` citation by the corner set the cited run itself
  declared, requiring `timing_status: "constrained"` and non-negative setup and
  hold slack at each reported corner; it states no period requirement. The
  ratified targets are expressible with a `klt sta` request that carries a
  per-corner period map (`constraints.clocks[].period_ns` as a
  `{corner: period}` map, valid with `pdk.corners`), with 10.0 ns at the 10
  closing corners and each failing corner's measured-Fmax period at the other
  8, over the same 18-corner set and with no edit to `spec/modexp.md`. That
  re-run is not done in this PR: the operator's merge is the second key, and
  the grader and the cited evidence are not edited to force `met`.
- **Tool-version prerequisite for the re-grade.** The period map is **not**
  accepted by the klt this repository pins: `scripts/setup-env.sh` and
  `verification/signoff/run-signoff.sh` pin klt 0.8.0, and with that version a
  request carrying a clock-period map is rejected (`klt sta` exits 1 with
  `request.constraints.clock_port is required`; its scalar `clock_period_ns`
  validator also rejects a map). Period maps are implemented upstream in
  `2AMLogic/klayout-tools#5244`. The re-grade therefore requires bumping the
  pin to a klt release that includes that change, as its own reviewed change,
  or running the request from a throwaway environment at such a version; this
  record does not bump it, and the post-merge re-grade must name the version it
  used.
- **How the re-grade is accepted.** The periods in Decisions 1-2 are exact:
  the re-run must apply them as written (the Decision 2 periods are already
  rounded up to 0.01 ns), with **no added margin**, since a pass at a slower
  clock (for example 27.28 ns at `ss_n40C_1v35`) does not establish the 27.27
  ns target. The pinned grader's STA predicate only checks non-negative slack
  and `timing_status`; it does not compare the applied period to the target
  and it passes a null hold slack. The reviewer of the re-grade therefore
  checks, before accepting item 5, that (a) the 18 applied periods equal
  Decisions 1-2, and (b) measured setup *and* hold slack are present and
  non-negative at each of the 18 corners. A grader version that echoes the
  applied period per corner (the upstream change noted above; the signoff
  `sta` citation detail in the pinned version does not echo `clock_targets`,
  tracked as `2AMLogic/klayout-tools#9645`) makes check (a) mechanical; until
  the pin is bumped to it, check (a) is done by reading the request file.
- The cited setup and hold figures come from an ideal-clock STA run
  (`clock_mode: "ideal"`, `constraint_completeness: "incomplete"`, 17
  unconstrained endpoints, no SPEF); they are the figures future work is held
  to, with that caveat, and it applies to Decisions 1-3 alike, not only the
  Fmax values. The re-run described above should set
  `constraints.propagated_clock: true`; if it does not hold at these periods,
  that is a new fact for a new record.
- **Divergence from sibling practice, stated.** The sibling digital canary
  `sky130-hyperram-ctrl` measures its post-route timing with
  `propagated_clock: true`; this record ratifies ideal-clock figures because
  that is the only complete 18-corner measurement of the committed layout that
  exists, the operator's 2026-12-09 ruling was made on it, and Decision 2's
  revisit trigger names the measured result. It does not argue the figures are
  as strong as a propagated run, and the re-run above closes the gap.
- `spec/modexp.md` still reads 100 MHz unscoped; readers must consult this
  record. Design work targeting the ss corners is held to the table above.
- Records `0017` and `0019` are unaffected in effect. Record `0004`'s file is
  textually unchanged, but its bound 1 and option (b) are superseded as set
  out above; the item 5 exception it discloses remains disclosed until a
  re-grade lands.
