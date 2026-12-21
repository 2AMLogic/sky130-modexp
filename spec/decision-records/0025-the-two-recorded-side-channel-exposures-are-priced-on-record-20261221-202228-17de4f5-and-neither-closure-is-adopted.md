# 0025: The two recorded side-channel exposures are priced on record `20261221-202228-17de4f5`: a fixed latency gives one cycle count per width but misses 9 of the 18 ratified periods as routed, a held result costs 16 flops, and neither closure is adopted

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder proposal on issue #709, which the Champion promoted with
  the instruction to price and not to land. This proposal is **not an operator
  ruling**: at the time of writing no operator ruling covers it, and it waives no
  review or ratification step. Ratification follows the same two-key step as the
  other records. No spec value is set, changed or relaxed: `spec/modexp.md` is
  unchanged, and no decision text of records `0001`-`0022` is edited. Record
  `0001`'s decision to record the latency side channel and undertake no
  constant-time countermeasure stands.

## Context

`CLAUDE.md` names this block the security-sensitive canary and sets
`rtl-security.md` as its review bar. Two operand-dependent observables are on
record against it, and until now neither had a price.

- **Latency.** Cycles to `done` are `WIDTH*(WIDTH+3) + popcount(exp_in)*(WIDTH+2) + 2`
  (record `0001`, Decision 3's latency clause), so an observer counting cycles
  learns `popcount(exp_in)`. The cause is one branch: `rtl/modexp.v`'s `S_AFTER`
  skips the multiply when the exponent bit is clear.
- **The `result` port.** It is the working accumulator, so it shows the running
  power after every multiply commit. Issue #669 measured this; its PR proposes
  record `0023`, correcting record `0001`'s `result` row.

Both were recorded and deliberately left open, because an RTL change stales the
committed layout and the T1 evidence. That is a sound reason to defer, but it
left the operator with no price: nobody had measured what closing them costs,
so the roadmap's silicon-path question (`docs/ROADMAP.md`, Later) could not
weigh it. This repo's practice for a deferred option is to ship the
measurement with the deferral (`verification/README.md`, the `candidates/`
subtree convention of issue #132).

Issue #709 priced two edits on scratch copies outside the checkout. Record
`20261221-202228-17de4f5`
(`verification/records/synthesis-baseline/records/20261221-202228-17de4f5.md`)
is the committed form of that measurement. Its main claim is the committed
design: `rtl/modexp.v` through the committed `flow/synthesize-modexp.json`
reproduces **717 cells, 7144.352 um^2, 130 flops** on the pinned toolchain,
exactly as records `20261015-205100-4d8d397` and `20261015-210722-a4653a5`
measured. Under it, a `candidates/` subtree carries three copies of the source,
each gated before it was reported: each passed the bit-exact suite through the
gate's own `klt functional-verification` path at every verified `WIDTH`
(4, 6, 8, 16; 500 cases each, pinned seed; 0 mismatches), and the four
variants' transcripts are byte-identical at each `WIDTH`.

**What was checked for this record.** Every figure below is read from the
record's own envelopes, which are in the artifact store under its manifest
(`klt artifact verify`: 81 of 81 objects ok). The control's place-and-route row
is the committed layout's own record `20261027-013900-98bf55d`, not a re-run.
The control's STA column is the committed `layout/modexp.def` re-timed in the
same session as the candidates and with the same request and tool; it equals
record `20261214-060400-cf4ab83` at all 18 corners to the last digit, which is
what lets the candidate columns be read beside it.

## Decision

This record extends the evidence index of records `0001`, `0020` and `0021`; no
spec text is edited. It prices two exposures and adopts neither. The block stays
as it is until the operator chooses (4).

### 1. The synthesis price

Cells, area and flops from `klt synthesize` on the pinned toolchain, delta
against the control:

| variant | cells | area (um^2) | flops |
| --- | ---: | ---: | ---: |
| `rtl/modexp.v`, the committed design | 717 | 7144.352 | 130 |
| `c1` -- fixed latency | 740 (+23) | 7249.453 (+1.47%) | 130 |
| `c2` -- held result | 746 (+29) | 7641.078 (+6.95%) | 146 (+16) |
| `c3` -- both | 788 (+71) | 7838.768 (+9.72%) | 146 (+16) |

The fixed-latency edit is control logic only: `S_AFTER` always follows the
square with the multiply and commits the product only when the exponent bit is
set. It adds no state. The held-result edit moves the working power into an
internal register and loads `result` from it in `S_FINISH`, with `done`; its
+16 flops are 16 `dfrtp_1` (+400.384 um^2 of sequential area). The remaining
+96.342 um^2 is 13 cells net of combinational logic, consistent with the load
enable the edit puts on the output register; the decomposition is ABC's and
is not claimed beyond that.

These are this repository's own sky130 numbers and are comparable to nothing
outside it (`docs/baseline.md`, the overclaim rule).

**The cell deltas are single runs.** Issue #698 has since landed (record `20261221-185133-989f722`, `docs/baseline.md`): reordering declarations alone moves the **control** between 702 and 743 cells (the as-written file plus 32 seeded shuffles; a span of 41). The single-run increases of +23 (`c1`) and +29 (`c2`) are smaller than that span and +71 (`c3`) exceeds it. In absolute counts `c1`'s 740 lies within the sampled control range, while `c2`'s 746 and `c3`'s 788 exceed its upper end by 3 and 45. The baseline's rule is that two RTL versions are compared band against band, with the same seed and variant count; no band was measured for any candidate, so no conclusion about a cell-count difference between these versions is drawn. The +16 flops follow from the edit's
16-bit register.

### 2. What each candidate closes, and what it does not

- **Fixed latency (`c1`, `c3`) removes the cycle-count observable.** Measured
  over every in-domain input at `WIDTH` 4 (1,904 vectors) and 5 (15,840) and
  2,000 seeded random vectors at `WIDTH` 16 and 32, the count is one value per
  width regardless of `exp_in`: 54, 77, 594 and 2,210 cycles, which is
  `WIDTH*(2*WIDTH+5) + 2`, the committed design's all-ones bound. The control
  reproduces record `0001`'s formula on every one of the same vectors (at
  `WIDTH` 16, mean 449.9 over the 2,000 drawn, against the formula's 306 to
  594 over all exponents). The mean rises 32% at `WIDTH` 16; the worst case
  does not change.
- **That is all it closes.** The multiply it runs on a clear bit is a discarded
  operation. It does nothing for power or EM analysis and nothing against fault
  injection, because the datapath still processes operand-dependent values on
  operand-dependent data. **The result is not constant-time and the block is not
  hardened**; one timing observable is closed and no claim is made about any
  other.
- **Held result (`c2`, `c3`) closes the `result`-port observable.** `result`
  equals its pre-`start` value on every busy cycle: 0 of 897,838 busy cycles at
  `WIDTH` 16 and 0 of 3,335,032 at `WIDTH` 32 for `c2`, where the committed
  design differs on 897,539 and on all 3,335,032; `c3`, on the longer
  fixed-latency schedule, is 0 of 1,186,000 and 0 of 4,418,000. This is the correction record `0023`
  (status `proposed`) documents for the committed design, here obtained by
  construction rather than by a spec correction.
- **It leaves the latency observable untouched.** On every measurement leg
  `c2`'s cycle counts equal the control's: the same minimum, maximum, mean and
  set of distinct counts.

### 3. The timing cost, which the issue did not expect

The issue assumed neither edit lengthens the critical path, since neither
touches the `S_MM_RUN` datapath that `docs/signoff-claim.md` names as the worst
setup path, and asked for one place-and-route of the combined candidate to
measure it. It was measured, and the assumption does not hold.

Place and route with the committed recipe (`flow/par-modexp.json`, nominal
corner, seed 42, OpenROAD `26Q3-1510-g6cb3f2b704`, the build the committed
layout was routed with), then `klt sta` at the 18 ratified DR-0021 periods with
a propagated clock and no SPEF, as record `20261214-060400-cf4ab83` re-graded
the committed layout:

| layout | meets its DR-0021 period | `tt_025C_1v80` setup slack (ns) | `ss_n40C_1v76` (ns) | `ss_n40C_1v28`, the binding corner (ns) | Fmax at `tt_025C_1v80` (MHz) |
| --- | ---: | ---: | ---: | ---: | ---: |
| committed `layout/modexp.def` | **18 of 18** | +4.80678 | +1.41285 | +0.01511 | 192.559 |
| `c1`, fixed latency | **9 of 18** | +3.75454 | -0.51133 | -13.43860 | 160.116 |
| `c2`, held result | **10 of 18** | +4.52544 | +0.94618 | -2.76784 | 182.663 |
| `c3`, both | **9 of 18** | +3.76009 | -0.49951 | -13.37200 | 160.259 |

1. **The binding path class is unchanged.** In all four layouts the worst setup
   path is the `S_MM_RUN` reduction, `mm_a[15]/Q` to `mm_p/D`. No edit created
   a new critical path. But the candidates' routed instances of that path are
   slower at every one of the 18 corners.
2. **The fixed-latency edit carries the cost.** `c3` tracks `c1` to within
   0.07 ns at every corner, so the two edits' costs do not add. The held-result
   edit costs less and keeps `ss_n40C_1v76`, the one 100 MHz corner the
   committed layout holds on the `ss` side; it still misses the eight `ss`
   corners whose period is a measured one.
3. **The cause is not attributed.** One run per candidate at seed 42. Each
   candidate is a re-mapped netlist (ABC re-optimises the whole design, +23 to
   +71 cells in a different cell mix) placed into a larger die. Whether the
   slowdown is the edit's own logic, the re-mapping of untouched logic, or
   placement and routing is not isolated, and this record does not claim it is.
   A closure result at the binding corner would need the single-variable
   comparisons this record does not commission.
4. **These are not signoff numbers, on either side.** No SPEF, no clock
   uncertainty, no timing derate, 17 unconstrained endpoints, as in record
   `20261214-060400-cf4ab83`. Record `0024` (proposed, PR #699) reads the
   committed layout's slow corners under the extracted SPEF; that reading and
   this one are different bases and are not mixed here.

### 4. The choices, none picked

The record sets out the options for the operator and chooses none:

**No candidate meets the existing targets as routed**: `c2` misses 8 of the 18
ratified periods, `c1` and `c3` miss 9 (3). Adopting any of them at those
targets therefore requires timing work first.

- **Leave both exposures recorded.** Nothing changes. The cost is that the
  silicon-path question is answered with the exposures open, as `CLAUDE.md`
  accepts for this stage of the program.
- **Adopt at the next RTL re-spin.** When an RTL change is made for another
  reason and the layout and T1 evidence are re-run anyway, either edit or both
  can ride along, but only with the clock row re-closed: for the held-result
  edit (+16 flops) that means its eight missed periods, and for the
  fixed-latency edit its nine.
- **Re-spin now for one or both edits.** This stales the layout and every T1
  item that hashes it, and needs the same timing work: none of `c1`, `c2` or
  `c3` meets the ratified clock row as routed.

Ratification of this record ratifies the price and the record that nothing is
adopted; it does not select an option. Selecting one is its own decision.

## Alternatives considered

- **Change `rtl/modexp.v` now.** Rejected, as in the issue: it stales the layout
  and every T1 item that hashes it, and record `0001` reserves that scope for
  its own decision. The Champion's instruction was to price and not to land.
- **Price a Montgomery ladder.** Not chosen: it also runs two multiplies per
  bit, needs a second `WIDTH`-bit register, and addresses more than the latency
  observable. Worth pricing only if the operator asks for that.
- **Operand blinding or masking.** Needs a randomness source the block's
  interface does not have.
- **Route only the combined candidate, as the issue's step 3 names.** Its result
  (9 of 18) could not say which edit cost the timing, and the issue's own
  assumption row is about each edit. `c1` and `c2` were routed the same way
  so the record can attribute the cost to the fixed-latency edit (3.2).
- **Report the candidates without timing.** The issue provides for this only
  if the route cannot be run. It ran, so the measurement is reported.

## Consequences

- **The silicon-path question has its input.** The cost of each recorded
  exposure is on the record beside the exposures themselves, at the synthesis,
  latency and timing level.
- **Nothing in the design changes.** No RTL, layout, signoff manifest or T1
  grade is touched, and no re-grade follows: `git diff origin/main -- rtl/
  layout/` is empty for the PR that carries this record. `layout/` is not
  regenerated and its DRC/LVS evidence stands.
- **The assumption that these edits are timing-free is retired.** Any later
  proposal to adopt either edit, the held-result one included, must carry a
  timing closure at the 18 ratified periods, or propose accepting a lower Fmax,
  and cannot cite the edit leaving the `S_MM_RUN` datapath untouched as
  evidence that it is free.
- **The candidates are not designs.** They are copies under a record's
  `artifacts/` tree, gated and measured; `candidates/` is not a library and a
  future re-spin re-derives its own source rather than importing one.
- **Two figures moved against the issue's exploratory table.** The control and
  `c1` reproduce it exactly; `c2` and `c3` measure 746 and 788 cells against
  the issue's 740 and 775, because the committed held-result text is this
  record's and the issue's scratch copy was never committed. The +16 flops
  agree. The record discloses this and attributes nothing.
- **`c2`'s place-and-route envelope reports an estimated power (2.3331 mW) out
  of line with the other three (0.88 to 0.96 mW).** It is the flow's own
  estimate, it is not explained by the envelope, and no claim is made on it.
  Power and EM side-channel analysis remain out of scope and undone.
- **The `WIDTH` 32 legs are not the roadmap's `WIDTH=32` verification**
  (`docs/ROADMAP.md`, #224). They are part of the latency protocol and mint
  nothing for it.
- **The cell deltas are not yet a comparison.** Stating one needs a band for each
  candidate, measured with the seed and variant count of record
  `20261221-185133-989f722` (1).
- This record reads `proposed` until it is ratified, and until then the price
  it records is a proposal's evidence.
