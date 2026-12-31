# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T10:45:23Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#224**: Run a real cross_check --mint-record on a fleet worker and verify the manifest *(held)*
- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(held)*
- **#702**: Supersede the live width cross-check record that claims no repetition *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#761**: Retire the #154 Curator pin: the frozen prompt requires a validator that is not installed and never runs curation-complete
- **#1385**: Define the default venv Python path once in verification/_repo_utils.py
- **#1647**: Apply the byte-preserving KLT pin reader to both equivalence runners
- **#1649**: Pass YoWASP probe stub output through the environment
- **#1651**: Use one vendored-helper checkout for both REPO_ROOT import tests
- **#1653**: Inline the single-use _first_cell helper in check_pins
- **#1654**: Reuse the accepted TMPDIR run to test failed mutation fixture setup
- **#1655**: Resolve the design-env fixture interpreter once
- **#1656**: Drop the duplicate Bash syntax checks from the OpenRCX self-test
- **#1657**: Keep control-site fixture paths as Path until the RTL equivalence CLI boundary
- **#1658**: Share the Git fault launch setup across discovery fixture phases G and K
- **#1659**: Use the shared KLT pin reader in the fleet stager self-test
- **#1674**: Unlink the missing provenance input in the record-linter fixture
- **#1675**: Stop rewriting 100,000 OpenRCX pin assignments

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt *(held)*
- **#1676**: test: write the long OpenRCX pin file once
- **#1677**: test: unlink the missing provenance input in the record-linter fixture

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py — closes #1385 *(held: champion merge-risk hold)*
- **#1662**: Pass YoWASP probe stub output through the environment
- **#1663**: test: reuse the accepted TMPDIR run for the failed-setup probe regression
- **#1664**: Use the shared KLT pin reader in the fleet stager self-test
- **#1665**: test: share the Git fault launch setup across phases G and K
- **#1666**: fix: reject a CRLF KLT pin in both equivalence runners
- **#1667**: Resolve the design-env fixture interpreter once
- **#1668**: refactor: inline single-use _first_cell helper in check_pins
- **#1669**: test: use one fixture checkout for both REPO_ROOT import tests
- **#1670**: test: drop duplicate Bash syntax checks from the OpenRCX self-test
- **#1673**: Keep control-site fixture paths as Path until the RTL equivalence CLI boundary

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#830**: Retire the unused consumer skip manifest from the Loom CI suite runner *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 14 |
| Held, no other bucket | 5 |
| PRs awaiting review | 3 |
| Approved PRs awaiting merge | 11 |
| Curated | 2 |
| Architect / Hermit proposals | 2 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
