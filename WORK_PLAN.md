# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-26T15:21:31Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

_None._

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#224**: Run a real cross_check --mint-record on a fleet worker and verify the manifest *(held)*
- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#761**: Retire the #154 Curator pin: the frozen prompt requires a validator that is not installed and never runs curation-complete

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides).

_None._

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#777**: Attest README.md, docs/environment.md and ci.yml by presence in T1 item 10: their content hashes forced 33 re-attestations and nothing else reads them *(hermit)* *(held)*
- **#784**: Remove the merge-pr-suites CI job: merge-pr.sh has no local fix left, and the test the job was added to run is one of the 21 it skips *(hermit)* *(held)*
- **#794**: Stop running the archived run-corner-sweep.sh in CI: drop its three end-to-end checks from test-design-env.sh *(hermit)* *(held)*
- **#799**: Remove the OpenROAD toolchain smoke test: nothing runs it and real place-and-route has since covered its purpose *(hermit)* *(held)*
- **#801**: Remove the antenna report summarizer and its self-test: they served one recorded run and refuse a newer klt's report format *(hermit)* *(held)*
- **#804**: Trim the four no-verdict legs from the cross-check runner's self-test once #770 lands: the shared klt helper's own case already checks them *(hermit)* *(held)*
- **#824**: Remove flow/run-sta-corner-sweep.sh: document the single klt sta command it wraps *(hermit)* *(held)*
- **#830**: Retire the unused consumer skip manifest from the Loom CI suite runner *(hermit)* *(held)*
- **#832**: Use KltInvocationError directly in both interface regression paths and retire NoVerdict *(hermit)* *(held)*
- **#834**: Retire the unused VENV_PYTHON override from the shared venv re-exec helper *(hermit)* *(held)*
- **#836**: Retire the one-off out-of-domain mismatch harness: decision record 0001 already holds its result *(hermit)* *(held)*
- **#837**: Remove OpenRCX’s parser for the Docker wrapper’s image defaults *(hermit)* *(held)*
- **#851**: Run the pin-check fixture matrix in one Python process *(hermit)* *(held)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 1 |
| Held, no other bucket | 4 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 0 |
| Curated | 1 |
| Architect / Hermit proposals | 14 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
