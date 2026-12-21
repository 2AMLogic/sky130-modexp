# 0026: The data inputs and the `rst_n` release of the committed layout need a hold window after the `clk` edge, a number record `0001`'s handshake and reset clauses do not carry; the wording is the operator's

- **Status**: proposed
- **Date**: 2026-12-21
- **Decided by**: Builder proposal on issue #710, which asks for a
  `proposed` record when a measured number contradicts ratified text. This
  record states a measurement and leaves the wording of record `0001`'s
  handshake and reset clauses to the operator. It sets no spec value,
  changes no period and relaxes nothing. It is **not an operator ruling**:
  at the time of this proposal no operator ruling covers this record, and it
  waives no review or ratification step. It edits no spec text and no
  decision text: `spec/modexp.md` and the files of records `0001`-`0022`
  are unchanged.

## Context

Record `0001` ratified the interface contract without a number on any port.
Its handshake clause says `base_in`/`exp_in`/`mod_in` "need only be valid on
the single `clk` edge at which `start` is sampled high while idle -- they
are captured into internal registers ... and need not remain stable
afterward." Its reset contract assumes "an `rst_n` whose release is already
synchronized to `clk`." Every timing number this repo held was register to
register: the envelope behind T1 item 5 (record `20261214-060400-cf4ab83`)
constrains the clock only and reports 17 unconstrained endpoints.

Issue #710 asked for a zero-delay characterization rather than a budget.
Record `20261221-214306-d83d6ba`
(`verification/records/sta-corner-sweep/records/20261221-214306-d83d6ba.md`)
re-times the committed `layout/modexp.def` (`sha256:9cfbe9ee...`, the #232
layout) at the 18 ratified corners, the DR-0021 periods and the propagated
clock, with zero input delay on `rst_n`, `start` and the 48 operand bits and
zero output delay on `done` and `result[0..15]`. No SPEF, no clock
uncertainty, no derate. Its control run reproduces the item 5 envelope at
every corner, and the characterization run's setup slack and Fmax equal the
control's, so the register-to-register picture is unchanged.

Measured, per corner, at the `clk` port (full 18-row tables in the record):

- **Every one of the 49 data inputs needs a hold window after the edge.**
  The operand bits 0.14072 ns (`ff_100C_1v95`) to 1.20538 ns
  (`ss_n40C_1v28`); `start` 0.14672 to 1.25836 ns. All 49 fail a zero-delay
  hold check at all 18 corners.
- **The outputs** are valid 0.46579 to 4.12036 ns after the edge and keep
  their previous value for 0.40576 to 3.66223 ns.
- **The `rst_n` release.** A release at the edge fails removal at all 130
  asynchronous pins. A release after the edge must come 0.41382 to 4.23473 ns
  after it; a release at or before the edge meets recovery at every corner.

The window is the capture register's clock-network insertion delay (the
0.219769 to 1.797556 ns the item 5 envelope reports) plus its library hold
or removal time, minus a port-to-pin delay of 0.05 to 1.02 ns. It is the
propagated-clock consequence of the block's own clock tree, measured on the
committed layout, and it does not depend on the zero-delay assumption: a
different assumed input delay moves the slack, not the required time.

## Decision

Proposed, for the operator to word. The interface contract of record `0001`
carries the per-corner windows of record `20261221-214306-d83d6ba` as
conditions an integrator must meet:

1. `start`, `base_in`, `exp_in` and `mod_in` are sampled at the `clk` edge
   and must be held stable after it for the record's per-corner hold time
   (up to 1.25836 ns at `ss_n40C_1v28`, 0.14672 ns at `ff_100C_1v95`).
   "Need not remain stable afterward" is not met as written by the committed
   layout under a propagated clock.
2. An `rst_n` release synchronized to `clk` must reach the port no earlier
   than the record's per-corner removal time (up to 4.23473 ns at
   `ss_n40C_1v28`) after the edge it is launched on. A release at or before a
   `clk` edge meets recovery at every corner. The `rst_n` port drives all
   130 asynchronous pins directly (0.471948 pF at `tt_025C_1v80`).
3. `done` and `result` are valid at most 4.12036 ns after the edge at the
   slowest corner and 0.46579 ns at the fastest, and hold their previous
   value for at least 3.66223 ns and 0.40576 ns respectively.

Whether record `0001`'s clauses are reworded to carry these windows, whether
the block is instead changed to remove them (hold buffers or input registers
at the ports, a layout change no record has made), and which corner bounds
the integration contract are the operator's to decide.

## Alternatives considered

- **Reword record `0001`'s clauses here** -- a Builder does not edit
  ratified text; the measurement is stated, the wording is left open.
- **Change the layout to remove the windows** -- a design change outside
  issue #710, with its own cell-count and cycle cost; the measurement is
  what makes it decidable, not a substitute for deciding it.
- **Choose an I/O budget and grade against it** -- invents a requirement;
  rejected for the same reason in issues #683 and #710.
- **Read the windows as an artifact of the zero assumption** -- the path
  decomposition in the record attributes each window to the clock tree's
  insertion delay at the capture register, which no external delay changes.

## Consequences

- An integrator that changes the operands or `start` at the `clk` edge, with
  no hold, fails the input hold check at every corner. The fix belongs to
  the integrator's launch registers or to the block's ports; this record
  prices neither.
- A reset release launched by a register on `clk` clears the removal window
  only if its clock-to-Q, with the skew between the two clock trees, exceeds
  the per-corner removal time; each integration must check that against its
  own reset path.
- No grade changes. T1 item 5 stays on record `20261214-060400-cf4ab83`; the
  characterization envelope is not cited by `block-manifest.json`.
- The numbers carry the cited record's limits: no SPEF (wire parasitics are
  the engine's estimate), no clock uncertainty, no derate. Issue #683's SPEF
  leg will move them as it moves the periods.
