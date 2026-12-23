# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-23T01:34:42Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#756**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#767**: chore: retire worktree-recovery suite pin, restore upstream copy *(held: champion merge-risk hold)*
- **#780**: chore: retire guard-loom-workflow.sh fork, adopt upstream hook *(held: champion merge-risk hold)*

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
- **#744**: Retire the guard-loom-workflow.sh fork: it has drifted from upstream and leaves 'workspace set-weight' unguarded
- **#766**: Retire the test-worktree-unclaimed-recovery.sh pin: its retire condition is met upstream and the pinned copy no longer runs the documented check

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

- **#756**: Bump Repo Skills 0.29.20 -> 0.29.29 *(held: champion merge-risk hold)*
- **#767**: chore: retire worktree-recovery suite pin, restore upstream copy — closes #766 *(held: champion merge-risk hold)*
- **#780**: chore: retire guard-loom-workflow.sh fork, adopt upstream hook — closes #744 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#761**: Retire the #154 Curator pin: the frozen prompt requires a validator that is not installed and never runs curation-complete *(hermit)* *(held)*
- **#763**: Retire the guard-destructive-generic.sh fork: it lacks an upstream write-confinement fix and denies the documented scratch cleanup *(hermit)* *(held)*
- **#770**: Drop six tooling self-tests from the T1 item 9 inventory: they forced 24 of 44 envelope re-attestations and the attestation never runs them *(hermit)* *(held)*
- **#776**: Make spec/decision-records/ its own index: the row per record in spec/README.md mirrors each header and was the sole conflict in 6 merges *(hermit)* *(held)*
- **#777**: Attest README.md, docs/environment.md and ci.yml by presence in T1 item 10: their content hashes forced 33 re-attestations and nothing else reads them *(hermit)* *(held)*
- **#778**: Generate the mint test summaries with run_width and retire the AST key check *(hermit)* *(held)*
- **#781**: Check the fleet stager's submit command by letting Bash read it against a recorder stand-in: the test's own shell reader took 16 review rounds and passes five argument regressions *(hermit)* *(held)*
- **#784**: Remove the merge-pr-suites CI job: merge-pr.sh has no local fix left, and the test the job was added to run is one of the 21 it skips *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 3 |
| Very important | 0 |
| Important | 1 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 3 |
| Held, no other bucket | 4 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 3 |
| Curated | 1 |
| Architect / Hermit proposals | 9 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
