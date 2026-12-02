# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-02T18:59:59Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#466**: chore: resync installed Loom surfaces to v0.20.62 *(held: champion merge-risk hold)*
- **#479**: chore(loom): resync installed Loom to v0.20.70 *(held: champion merge-risk hold)*
- **#490**: chore(loom): resync installed Loom to v0.20.72 *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#201**: Re-qualify the 18-corner P&R rebuild sweep under open_pdks f6eeac7 (split from #191) *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#211**: Make flow/verification tooling reusable as vendored common/ copies: parametrize design name, resolve repo root without path depth
- **#423**: Condense superseded Update layers and duplicate gate-level/STA narratives in docs/signoff-claim.md
- **#465**: Resync Loom to install the split docs-only review and mechanical-resync instructions
- **#487**: Inline single-caller scripts/spice_lef_parsing.py into spice_to_verilog.py and retire SPICE_LEF_PARSING_DIR

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#425**: docs: condense superseded DRC/gate-level/timing layers in signoff-claim.md
- **#498**: refactor(verification): inline spice_lef_parsing into spice_to_verilog

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#466**: chore: resync installed Loom surfaces to v0.20.62 — closes #465 *(held: champion merge-risk hold)*
- **#479**: chore(loom): resync installed Loom to v0.20.70 — closes #465 *(held: champion merge-risk hold)*
- **#490**: chore(loom): resync installed Loom to v0.20.72 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#201**: Re-qualify the 18-corner P&R rebuild sweep under open_pdks f6eeac7 (split from #191) *(curated)* *(held)*
- **#211**: Make flow/verification tooling reusable as vendored common/ copies: parametrize design name, resolve repo root without path depth *(curated)*
- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#465**: Resync Loom to install the split docs-only review and mechanical-resync instructions *(curated)*
- **#487**: Inline single-caller scripts/spice_lef_parsing.py into spice_to_verilog.py and retire SPICE_LEF_PARSING_DIR *(curated)*

## Proposed (Architect / Hermit)

_None._

## Epics

- **#12**: Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 3 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 4 |
| Held, no other bucket | 5 |
| PRs awaiting review | 2 |
| Approved PRs awaiting merge | 3 |
| Curated | 5 |
| Architect / Hermit proposals | 0 |
| Active epics | 1 |
<!-- guide:plan-body:end -->
