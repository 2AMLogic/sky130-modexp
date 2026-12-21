# 0024: The eight slow-silicon corner periods miss setup when the committed layout is timed with its extracted SPEF; what the block is held to is the operator's choice

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder proposal on issue #683. This record states a
  measurement and sets out choices. It picks none, and no operator ruling
  covers it. Ratification follows the same two-key step as the other records.
  No spec value is set, changed or relaxed: `spec/modexp.md` is unchanged, the
  Clock row of records `0020` and `0021` is untouched, and no earlier record
  is edited.

## Context

Record `0021` moved seven slow-silicon periods to their propagated-clock,
no-SPEF measurements and kept the other eleven corners at their record `0020`
periods. It states that these periods "are not a claim that a SPEF-annotated
run of this layout meets them, and they leave no allowance for one" (Decision
1), and that a SPEF-annotated run "may need slower periods again, which would
be one more record of this kind" (Consequences). Its Decision 4 adds that "a
later re-measure that disagrees is a new fact for a new record". Record `0004`
named extracted parasitics "the principled resolution" and declined an 18-of-18
result whose "closure verdict flips with the parasitic basis".

Issue #683 ran that measurement. Record `20261221-170000-977d117` times the
committed `layout/modexp.def` over the same 18 corners, the same per-corner
period map and a propagated clock, first with no SPEF (a control that
reproduces record `20261214-060400-cf4ab83` at every corner, largest slack
difference 0.0 ns) and then with the layout's own post-route SPEF
(`sha256:b0190962...`, from a P&R re-run whose DEF, GDS and Verilog are
byte-identical to `layout/modexp.*`; `klt sta` annotates 754 of 754 nets at
all 18 corners). The no-SPEF numbers are unchanged. What is new is below.

**Measured setup slack with the SPEF** (ns; the control column is the graded
no-SPEF run):

| corner | DR-0021 period | no-SPEF slack | SPEF slack | setup violators |
| --- | --- | --- | --- | --- |
| ss_100C_1v40 | 14.87 | +0.00869 | -2.11231 | 16 |
| ss_100C_1v60 | 10.22 | +0.00534 | -1.44350 | 16 |
| ss_n40C_1v28 (binding) | 40.34 | +0.01511 | -6.06777 | 16 |
| ss_n40C_1v35 | 27.32 | +0.00858 | -4.07510 | 16 |
| ss_n40C_1v40 | 22.05 | +0.00387 | -3.25914 | 16 |
| ss_n40C_1v44 | 18.98 | +0.00641 | -2.79387 | 16 |
| ss_n40C_1v60 | 11.95 | +0.00544 | -1.70644 | 16 |
| ss_n40C_1v60_ccsnoise | 11.95 | +0.00544 | -1.70644 | 16 |
| ss_n40C_1v76 | 10.00 | +1.41285 | +0.20954 | 0 |
| the other nine 10.0 ns `ff` / `tt` corners | 10.00 | +4.77324 to +6.83826 | +3.98877 to +6.35464 | 0 |

Hold slack is non-negative at all 18 corners with the SPEF (smallest
+0.24664 ns). So the eight corners whose period was set to the measured
critical-path delay all miss, and every corner held to 100 MHz, including
`ss_n40C_1v76`, still meets it.

Limits on this reading, from the record: one SPEF, extracted at interconnect
corner `nom`, annotates all 18 Liberty corners (a `max` RC reading was not
run and could be worse); no clock uncertainty, derate or I/O delays; the
extractor is the repository's own `klt extract` and was not cross-checked.

## Decision

1. **The measurement is recorded as fact.** The committed layout does not meet
   the record `0021`/`0020` periods at the eight corners above when timed with
   its extracted wire RC at interconnect corner `nom`, and does meet the ten
   100 MHz corners. This is evidence in `verification/records/sta-corner-sweep/`
   and is not an opinion about what the block should be held to.
2. **Nothing else changes in this record.** No period, no grade, no
   `block-manifest.json` citation and no line of `spec/modexp.md` is edited.
   T1 item 5 stays graded on `20261214-060400-cf4ab83`, a no-SPEF run, and
   `docs/signoff-claim.md` carries one sentence pointing at the new record.
3. **What the block is held to at these eight corners is left to the operator.**
   The choices are listed below, in no order of preference.

## Alternatives considered

None of these is chosen here.

- **A. Keep the ratified periods as no-SPEF targets and disclose the
  shortfall.** No period moves, and item 5 stays `met` on the basis the grader
  accepts today. The cost is that the block does not meet its own ratified
  periods at eight corners once wire delay is included, so the answer to
  `docs/ROADMAP.md`'s "is the block submitted on the ratified per-corner
  targets?" on a parasitic-inclusive basis is no. This is the situation
  record `0004` described: "a design whose closure verdict flips with the
  parasitic basis has no margin".
- **B. Move the eight periods to a SPEF-annotated measurement.** This would be
  a new record superseding record `0021` Decision 1 at those corners only, as
  `0021` did for `0020`. Arithmetic on the reported slack (`T - WNS`, **no STA
  was run at these periods**) puts the zero-slack periods 14.1 to 15.0 % above
  the current ones, for example 46.40777 ns (21.548 MHz) at `ss_n40C_1v28`
  against 40.34 ns (24.80 MHz) now; the record lists all eight. Moving them
  needs a measurement at the new periods and a re-grade run first. A
  zero-margin period set that way repeats record `0021`'s thin margin, with no
  allowance for a `max` RC corner, clock uncertainty or I/O delays.
- **C. Change the layout or RTL so the ratified periods close with the SPEF.**
  This is the only choice that keeps both the periods and a parasitic-inclusive
  claim. It reopens placement and routing or the datapath. Records `0004` and
  `0011` to `0019` document earlier attempts to close the slow corners by cell
  selection and microarchitecture changes, and this record makes no estimate
  that a layout or RTL change could close these periods. Any such change must
  pass the bit-exact cocotb suite at every verified `WIDTH` and re-run DRC,
  LVS and the corner sweep.
- **D. Measure further before choosing.** Extract `min` and `max` RC SPEFs and
  run the Liberty x interconnect matrix (`klt sta` map-form `spef`), so the
  choice rests on the worst RC reading and not only on `nom`. This delays the
  choice and costs one more P&R-class run.
- **Rejected before this record: pad the periods to leave room for
  parasitics.** Record `0021` considered and declined padding without a
  measurement, and a padded period here would still be unmeasured.

## Consequences

- Until the operator chooses, the spec is as ratified and the block's recorded
  verdict is unchanged: item 5 `met` at the DR-0021 periods on a no-SPEF,
  propagated-clock run. That verdict now sits next to a measured result that
  eight of those periods do not hold with wire RC, which is a disclosure
  `docs/signoff-claim.md` points at but does not resolve.
- Choosing A leaves a standing gap between the graded basis and the
  parasitic-inclusive reading. Choosing B changes the Clock row at eight
  corners and the binding-corner fmax. Choosing C is the largest piece of work
  and may not succeed. Choosing D defers all three.
- This record does not say which is right. It is the measurement
  record `0021` said would be "one more record of this kind", and it routes the
  decision to the person who owns what the block is held to.
