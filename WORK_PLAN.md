# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-22T15:34:07Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#756**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#767**: chore: retire worktree-recovery suite pin, restore upstream copy *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#224**: Run a real cross_check --mint-record on a fleet worker and verify the manifest *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#715**: Replace stale CI workflow summaries with pointers to the verification guide and suite runner
- **#766**: Retire the test-worktree-unclaimed-recovery.sh pin: its retire condition is met upstream and the pinned copy no longer runs the documented check
- **#773**: Drop the numbered case list from test_cross_check_mint.py's module docstring: it repeats the per-test docstrings and conflicted in 11 of the file's 13 conflicted merges

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#774**: test: discover mint self-test cases from their test_* functions

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#756**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#767**: chore: retire worktree-recovery suite pin, restore upstream copy — closes #766 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#744**: Retire the guard-loom-workflow.sh fork: it has drifted from upstream and leaves 'workspace set-weight' unguarded *(hermit)* *(held)*
- **#761**: Retire the #154 Curator pin: the frozen prompt requires a validator that is not installed and never runs curation-complete *(hermit)* *(held)*
- **#763**: Retire the guard-destructive-generic.sh fork: it lacks an upstream write-confinement fix and denies the documented scratch cleanup *(hermit)* *(held)*
- **#770**: Drop six tooling self-tests from the T1 item 9 inventory: they forced 24 of 44 envelope re-attestations and the attestation never runs them *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 4 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 2 |
| Curated | 1 |
| Architect / Hermit proposals | 5 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
