# 0023: `result` is unspecified while the core is busy; the hold-during-computation clause of record `0001` Decision 3's `result` row is superseded

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder proposal on issue #669 (an Architect finding, promoted
  by the Champion on 2026-12-21). No operator ruling covers this record, and it
  waives no review or ratification step: ratification follows the same two-key
  step (EE key, then market key) as the other records. This record changes no
  RTL, no layout and no spec value. It edits no existing text: `spec/modexp.md`
  and the file of record `0001` are unchanged. The `**Superseded in part by**:`
  header line that `spec/README.md` provides for is to be added to record
  `0001` when this record is ratified, not before.
  **It does narrow what the port table promises**: it withdraws a guarantee
  that the as-built RTL has never met. That is a correction of a descriptive
  row against a measurement, and it is also a weaker promise to a consumer
  than the ratified one. The alternative that keeps the promise is under
  "Alternatives considered"; choosing between them is the ratifying keys' call.

## Context

Record `0001` Decision 3 ratified a port table for `modexp`. Its `result` row
says the port carries `base_in ** exp_in mod mod_in`, "valid the cycle `done`
pulses; holds the previous result at all other times, including during a
computation."

The last clause is false for the RTL that record describes. `result` is the
accumulator of the square-and-multiply loop, not a register beside it
(`rtl/modexp.v` as of `098d68f`): it is loaded with 1 when `start` is accepted
(line 102), read back as the multiplier operand (lines 112-118), and
overwritten with the product at every multiply commit (lines 131-132).

**Measured.** `verification/test_modexp_interface.py` samples the ports on
every cycle (issue #669). Its `test_result_while_busy_is_reported` runs four
computations back to back and reports what the port did between the `start`
cycle and the `done` cycle. At `WIDTH=8`:

| computation | answer | on the port before `start` | values the port took, in order | busy cycles in which the port differed from the previous result |
| --- | --- | --- | --- | --- |
| `modexp(3, 5, 13)` | 9 | 0 (reset) | 0, 1, 3, 9, 3, 9 | 109 of 109 |
| `modexp(7, 0, 11)` | 1 | 9 | 9, 1 | 89 of 89 |
| `modexp(5, 3, 7)` | 6 | 1 | 1, 5, 4, 6 | 23 of 109 |
| `modexp(6, 9, 13)` | 5 | 6 | 6, 1, 6, 10, 9, 3, 5 | 98 of 109 |

The value sequences are the same at `WIDTH` = 4 and 16; only the cycle counts
scale (41 of 41, 29 of 29, 15 of 41, 34 of 41 at `WIDTH=4`; 341 of 341, 305 of
305, 39 of 341, 322 of 341 at `WIDTH=16`). Reproduce with
`python3 verification/interface_check.py --out-dir <dir>` and read the
`previous result` lines of `<dir>/width-<n>/test_icarus.log`. These are
observations of the as-built RTL: the test reports them and asserts nothing
about the busy window.

The first row is the loop made visible: 3, 9, 3, 9 are `3**1`, `3**2`, `3**4`
and `3**5` modulo 13, the running power after each multiply commit for the
exponent `101` in binary.

**Why it matters beyond the wording.** `CLAUDE.md` names this block the
security-sensitive canary. Record `0001` already records one side channel:
the latency reveals `popcount(exp_in)`. The port is a second observable that
record does not mention, and the row it does have says the opposite. It is
also a wider one. Whoever can watch `result` through a computation sees the
running power after every commit, and when it changes; with the base and the
modulus known, that is enough to follow the exponent bit by bit in the
general case, not only to count its set bits. This paragraph is analysis from
the table above and the RTL. No attack was run.

Nothing in this repository consumes `result` outside a testbench, and every
testbench reads it on the `done` cycle, so no committed result depended on
the false clause.

## Decision

This record is an addition to record `0001` Decision 3; that record's text is
not edited.

1. **The Function entry of the `result` row reads:**

   > `base_in ** exp_in mod mod_in`, valid on the cycle `done` pulses. While
   > the core then stays idle the port keeps that value, until a `start` is
   > accepted or `rst_n` falls. From the cycle after a `start` is accepted
   > until the cycle `done` pulses, the port's value is unspecified: no
   > consumer may rely on it being held or on it changing.

   The row's direction, width and domain entries stand. The domain entry's
   "`< mod_in`" is a statement about the answer, so it applies where the
   answer is on the port: the `done` cycle and the idle cycles after it.

2. **A consumer may use `result` only when it has sampled `done` high, or
   afterwards while it knows the core is still idle.** There is no `busy`
   output (record `0001`, `start`-while-busy), so in practice that means:
   register `result` on `done`.

3. **While the core is busy the port is an observable of the computation.**
   An integration that binds `exp_in` to a secret must treat `result` as
   secret-dependent from the cycle after `start` until `done`, and must not
   expose it there (a bus that is readable mid-computation, a debug or scan
   observation point, a pad). No countermeasure is undertaken by this record;
   like the latency side channel in record `0001`, it is recorded, not closed.

4. **What the port does while busy is described, not specified.** As built it
   shows 1 from the cycle after `start` is accepted and the running product
   after each multiply commit (Context). A later datapath may change that,
   including by suppressing the intermediate values (holding the previous
   result, or driving a constant), without superseding this record, as long
   as items 1 and 2 still hold. Item 3 then applies to whatever the port
   still reveals.

## What this record supersedes

- **One clause of one row of record `0001` Decision 3**: in the `result` row,
  "holds the previous result at all other times, including during a
  computation". It is replaced by item 1. The part of that clause that was
  true is kept: the port does hold while the core is idle.
- **Nothing else.** The rest of the port table, the reset contract, the
  handshake, `start`-while-busy and its hazard, and the latency formula and
  its side-channel statement all stand, and Decisions 1, 2, 4, 5 and 6 of
  record `0001` are untouched.

## Alternatives considered

- **Make the clause true: add an output register that takes the accumulator
  only on the last commit.** This keeps the ratified promise and closes the
  exposure in item 3. Not chosen here because it is an RTL change: it adds
  `WIDTH` flops, changes the cell count and possibly timing, and invalidates
  the frozen layout and every T1 item bound to it; record `0001` Decision 2
  keeps RTL changes for their own record with their own measurements. It
  remains available, and nothing in this record argues against it.
- **Edit record `0001` in place.** It is ratified; records here are superseded,
  not rewritten.
- **Withdraw the idle hold as well ("valid only on the `done` cycle").** The
  idle hold is true, it is the part of the row a consumer can lean on, and it
  now has a test. Withdrawing a true ratified clause is not needed to correct
  a false one.
- **Specify the busy values (1 after `start`, the product after each
  commit).** That would turn today's working values into a contract and force
  a superseding record on any datapath change, for no consumer's benefit.
- **Leave the row and only add tests around it.** A ratified statement known
  to be false would stay the first thing an integrator reads about the port.

## Consequences

- **The Decision 3 contract now has a regression.**
  `verification/test_modexp_interface.py` has one test per clause (the table
  in its docstring maps them): reset state, `done` one cycle wide, `start`
  dropped in every busy cycle, reset between clock edges mid-computation and
  recovery, the latency formula, `result` valid and below the modulus on the
  `done` cycle, the idle hold, operand capture, and the held-`start` hazard.
  One further test reports the busy window without asserting on it, so the
  value there may be anything, including unresolved. CI runs it at the default `WIDTH` and at `WIDTH` =
  4, 6, 8, 16 (`.github/workflows/ci.yml`, job `cross-check`), and checks
  that each asserting test fails on a one-line mutant of the RTL written for it
  (`verification/interface-mutants.json`). T1 item 9's inventory lists the
  new files.
- **The latency clause is unchanged, and its counting convention is now
  written down.** Record `0001` counts "from the `clk` edge at which `start`
  is sampled to the `clk` edge at which `done` pulses". The formula holds
  exactly when the second edge is the one at which a consumer samples `done`
  high: the regression measures that at every `WIDTH` above, for 24 exponents
  and two base/modulus pairs each. A count that stops at the edge that
  launches `done` reads one less, which is what issue #669's exploratory
  count did (109 against 110 at `WIDTH=8`, `exp_in = 5`). The cycle-price
  bench of issue #280 (`verification/cycle-price/cycle_price_tb.v`, record
  `20261120-220957-238f5a3`) already reproduced the formula on the shipped RTL
  under the same reading, as the calibration of its own count; it is run by
  hand. No text of record `0001` is superseded by this; it is a reading, now
  held by a CI test and by the `done-one-cycle-early` mutant.
- **Not covered.** The regression runs against `rtl/modexp.v` under Icarus.
  It is not run against the routed gate-level netlist, so the interface
  contract is untested there: the gate-level request still runs
  `test_modexp.py` only. One local run under Verilator 5.050 at `WIDTH=8`
  passed all ten tests, with the linter's pre-existing width warning on
  `rtl/modexp.v:70` made non-fatal; that run is not in CI.
- **No layout, netlist, timing or cell-count evidence moves.** The RTL is
  byte-identical, so every record that pins its hash stays fresh.
- **Until this record is ratified, the false clause is still the ratified
  text.** Anyone integrating the block before then should read item 1.
