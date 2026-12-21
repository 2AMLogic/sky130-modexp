# spec

Ratified specification and decision records.

- [`modexp.md`](modexp.md) — the ratified `modexp` block specification,
  including the decision record for the open questions closed by issue #1.
- [`decision-records/`](decision-records/) — post-ratification decisions
  that extend `modexp.md` without editing its ratified text (per
  `modexp.md` Decision 3). Each record cites the spec text it extends.
  Each record's own `**Status**:` and `**Decided by**:` header fields are
  authoritative for ratification status; the list below indexes every record
  and mirrors those fields. When a record is ratified (via the two-key step
  or an operator merge where the record makes that merge the ratifying event),
  update `**Status**:` from `proposed` to `ratified` in the record's header
  and keep the index below in sync (in the ratifying PR, or in a follow-up
  metadata PR when the merge itself is the ratifying event). Partial
  supersessions are recorded in the superseded record's header via
  `**Superseded in part by**:` without editing its decision text.
  - [`TEMPLATE.md`](decision-records/TEMPLATE.md) — copy this to start a
    new decision record.
  - [`0001-input-domain-interface-and-corner-matrix.md`](decision-records/0001-input-domain-interface-and-corner-matrix.md)
    — issue #6, status `ratified`.
  - [`0002-slow-corner-timing-closure-and-mm-red-critical-path.md`](decision-records/0002-slow-corner-timing-closure-and-mm-red-critical-path.md)
    — issue #16, status `ratified`.
  - [`0003-lvs-closure-methodology-recommendation.md`](decision-records/0003-lvs-closure-methodology-recommendation.md)
    — issue #87, status `ratified`.
  - [`0004-slow-corner-closure-is-cell-selection-bound-and-the-disclosed-t1-item-5-exception.md`](decision-records/0004-slow-corner-closure-is-cell-selection-bound-and-the-disclosed-t1-item-5-exception.md)
    — issue #132, status `ratified`.
  - [`0005-the-priced-exit-was-run-and-does-not-reproduce.md`](decision-records/0005-the-priced-exit-was-run-and-does-not-reproduce.md)
    — issue #141, status `ratified`.
  - [`0006-lvs-item-4-stays-unmet-for-the-current-pin-and-every-pr-run-commits-its-as-built-netlist.md`](decision-records/0006-lvs-item-4-stays-unmet-for-the-current-pin-and-every-pr-run-commits-its-as-built-netlist.md)
    — issue #139, status `ratified`.
  - [`0007-the-17-of-18-bit-serial-re-spin-is-declined-not-planned.md`](decision-records/0007-the-17-of-18-bit-serial-re-spin-is-declined-not-planned.md)
    — issue #144, status `proposed`.
  - [`0008-requalification-under-open-pdks-f6eeac7.md`](decision-records/0008-requalification-under-open-pdks-f6eeac7.md)
    — issue #191, status `proposed`.
  - [`0009-openroad-legs-requalified-under-open-pdks-f6eeac7.md`](decision-records/0009-openroad-legs-requalified-under-open-pdks-f6eeac7.md)
    — issue #191, status `proposed`.
  - [`0010-lvs-evidence-regenerated-with-the-pinned-klt-power-connectivity-measured-mismatch.md`](decision-records/0010-lvs-evidence-regenerated-with-the-pinned-klt-power-connectivity-measured-mismatch.md)
    — issue #194, status `proposed`.
  - [`0011-no-microarchitecture-closes-the-binding-corner-at-100-mhz-a-carry-save-montgomery-datapath-is-the-open-lead.md`](decision-records/0011-no-microarchitecture-closes-the-binding-corner-at-100-mhz-a-carry-save-montgomery-datapath-is-the-open-lead.md)
    — issue #234, status `proposed`.
  - [`0012-lvs-item-4-met-on-the-as-built-netlist-and-the-vpb-mismatch-was-an-extraction-artifact-of-the-earlier-klt-build.md`](decision-records/0012-lvs-item-4-met-on-the-as-built-netlist-and-the-vpb-mismatch-was-an-extraction-artifact-of-the-earlier-klt-build.md)
    — issue #233, status `proposed`.
  - [`0013-the-carry-save-montgomery-kernel-reaches-85-95-mhz-at-the-binding-corner-and-the-flow-merges-duplicated-control.md`](decision-records/0013-the-carry-save-montgomery-kernel-reaches-85-95-mhz-at-the-binding-corner-and-the-flow-merges-duplicated-control.md)
    — issue #271, status `proposed`.
  - [`0014-no-quotient-retiming-of-the-carry-save-montgomery-kernel-closes-the-binding-corner.md`](decision-records/0014-no-quotient-retiming-of-the-carry-save-montgomery-kernel-closes-the-binding-corner.md)
    — issue #271, status `proposed`.
  - [`0015-depth-levers-on-the-carry-save-montgomery-kernel-do-not-move-the-quotient-recurrence.md`](decision-records/0015-depth-levers-on-the-carry-save-montgomery-kernel-do-not-move-the-quotient-recurrence.md)
    — issue #271, status `proposed`.
  - [`0016-q-loop-single-mux2-restructure-does-not-meet-100-mhz-at-the-binding-corner.md`](decision-records/0016-q-loop-single-mux2-restructure-does-not-meet-100-mhz-at-the-binding-corner.md)
    — issue #271, status `proposed`.
  - [`0017-pipelined-column-halves-cost-two-cycles-per-montgomery-iteration-a-priced-contingent-supersession-of-the-0001-latency-clause.md`](decision-records/0017-pipelined-column-halves-cost-two-cycles-per-montgomery-iteration-a-priced-contingent-supersession-of-the-0001-latency-clause.md)
    — issue #280, status `ratified`.
  - [`0018-derive-the-montgomery-entry-constant-by-split-modular-doubling.md`](decision-records/0018-derive-the-montgomery-entry-constant-by-split-modular-doubling.md)
    — issue #401, status `proposed`.
  - [`0019-pipelined-column-halves-do-not-meet-100-mhz-at-the-binding-corner-dr-0017-contingency-lapses.md`](decision-records/0019-pipelined-column-halves-do-not-meet-100-mhz-at-the-binding-corner-dr-0017-contingency-lapses.md)
    — issue #446, status `proposed`.
  - [`0020-the-100-mhz-clock-row-is-scoped-to-the-corners-where-it-is-measured-to-close-and-the-ss-corners-are-held-to-their-measured-fmax.md`](decision-records/0020-the-100-mhz-clock-row-is-scoped-to-the-corners-where-it-is-measured-to-close-and-the-ss-corners-are-held-to-their-measured-fmax.md)
    — issue #520, status `ratified`.
  - [`0021-seven-slow-corner-periods-move-to-their-propagated-clock-measurements-and-supersede-record-0020-decision-2-at-those-corners-only.md`](decision-records/0021-seven-slow-corner-periods-move-to-their-propagated-clock-measurements-and-supersede-record-0020-decision-2-at-those-corners-only.md)
    — issue #520, status `ratified`.
  - [`0022-the-18-corner-rebuild-sweep-is-requalified-under-open-pdks-f6eeac7-all-18-corners-moved-and-the-cause-is-not-attributed.md`](decision-records/0022-the-18-corner-rebuild-sweep-is-requalified-under-open-pdks-f6eeac7-all-18-corners-moved-and-the-cause-is-not-attributed.md)
    — issue #657, status `proposed`.
  - [`0023-result-is-unspecified-while-the-core-is-busy-record-0001-decision-3-result-row-superseded-in-part.md`](decision-records/0023-result-is-unspecified-while-the-core-is-busy-record-0001-decision-3-result-row-superseded-in-part.md)
    — issue #669, status `proposed`.
  - [`0024-the-eight-slow-corner-periods-miss-setup-under-the-extracted-spef-and-the-choice-is-the-operators.md`](decision-records/0024-the-eight-slow-corner-periods-miss-setup-under-the-extracted-spef-and-the-choice-is-the-operators.md)
    — issue #683, status `proposed`.
  - [`0025-the-two-recorded-side-channel-exposures-are-priced-on-record-20261221-202228-17de4f5-and-neither-closure-is-adopted.md`](decision-records/0025-the-two-recorded-side-channel-exposures-are-priced-on-record-20261221-202228-17de4f5-and-neither-closure-is-adopted.md)
    — issue #709, status `proposed`.
  - [`0026-data-inputs-and-the-rst_n-release-need-a-hold-window-after-the-clk-edge-a-number-record-0001-does-not-carry.md`](decision-records/0026-data-inputs-and-the-rst_n-release-need-a-hold-window-after-the-clk-edge-a-number-record-0001-does-not-carry.md)
    — issue #710, status `proposed`.
