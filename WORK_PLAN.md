# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-21T20:49:05Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

- **#710**: Time the port and reset paths: the 18-corner sweep constrains only the clock, so no input, output or reset-release timing is on record

## Important

`loom:important`; taken before unlabelled work.

- **#224**: Run a real cross_check --mint-record on a fleet worker and verify the manifest *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#710**: Time the port and reset paths: the 18-corner sweep constrains only the clock, so no input, output or reset-release timing is on record

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#669**: Pin the DR-0001 interface contract with a regression and correct its false `result`-holds-during-computation claim
- **#673**: Use the selected klt executable for width-cross-check artifact uploads
- **#683**: Time the 18 ratified clock periods with extracted parasitics (SPEF) and record the result
- **#691**: Prove the as-built netlist equivalent to the synthesized netlist with klt equiv and record it as the first formal-equivalence evidence
- **#696**: Include the shared DUT driver in width-cross-check provenance
- **#698**: Measure the cell-count baseline's noise floor: a no-op declaration reorder moves it between 696 and 746 cells
- **#709**: Price closing the two recorded side-channel exposures: fixed latency and a held result, as a proposed decision record
- **#715**: Replace stale CI workflow summaries with pointers to the verification guide and suite runner

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#699**: docs: record SPEF-annotated timing at 18 corners and propose 0024
- **#708**: feat: add a klt equiv leg proving P&R preserved the netlist
- **#724**: feat: record the synthesis cell count's declaration-order noise band
- **#726**: test: price two side-channel closures and propose record 0025

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#679**: fix: store cross-check mint artifacts through the selected klt — closes #673
- **#690**: test: add modexp interface-contract regression and propose record 0023 — closes #669
- **#703**: fix: pin the shared DUT driver in minted width-cross-check records — closes #696

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#697**: Prove rtl/modexp.v equivalent to its netlists across the FSM re-encoding and record it as the second formal-equivalence leg *(architect)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 1 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 8 |
| Held, no other bucket | 3 |
| PRs awaiting review | 4 |
| Approved PRs awaiting merge | 3 |
| Curated | 1 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
