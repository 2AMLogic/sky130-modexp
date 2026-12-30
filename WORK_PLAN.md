# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T00:31:17Z (snapshot; compare against live labels)_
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
- **#702**: Supersede the live width cross-check record that claims no repetition *(held)*
- **#927**: Try new place-and-route settings against the slow-corner periods and record what closes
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
- **#927**: Try new place-and-route settings against the slow-corner periods and record what closes
- **#960**: Let write_executable create the stub directories in the cross-check self-tests
- **#962**: Batch the installer wiring controls in one workflow fixture
- **#965**: Use one Python stub for CI installer success and pip failure
- **#966**: Simplify the self-test classifier’s binary read with Path.read_bytes()
- **#967**: Drop the unused liberty override from the caller-request self-test fixture
- **#968**: Run the prefixed Loom fixture once for matching and reason checks
- **#970**: Use the empty-index fixture to test newly tracked self-tests
- **#972**: Make run_base_case always write the valid artifact manifest
- **#973**: Drop the unused tol argument from the SPEF self-test’s approx helper

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt *(held)*
- **#974**: test: use one Python stub for CI installer success and pip failure
- **#975**: test: run the prefixed Loom fixture once for matching and reason checks
- **#976**: test: make run_base_case always write the valid artifact manifest
- **#977**: test: check newly tracked self-tests in the empty-index fixture
- **#978**: test: drop the unused tol argument from the SPEF self-test's approx helper
- **#979**: test: let write_executable create the stub directories in the cross-check self-tests
- **#980**: test: drop unused liberty override from the caller-request fixture
- **#983**: test: batch the installer wiring controls in one workflow fixture
- **#984**: Simplify the self-test classifier's binary read with Path.read_bytes()

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

_None._

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#927**: Try new place-and-route settings against the slow-corner periods and record what closes *(curated)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#777**: Attest README.md, docs/environment.md and ci.yml by presence in T1 item 10: their content hashes forced 33 re-attestations and nothing else reads them *(hermit)* *(held)*
- **#784**: Remove the merge-pr-suites CI job: merge-pr.sh has no local fix left, and the test the job was added to run is one of the 21 it skips *(hermit)* *(held)*
- **#830**: Retire the unused consumer skip manifest from the Loom CI suite runner *(hermit)* *(held)*
- **#851**: Run the pin-check fixture matrix in one Python process *(hermit)* *(held)*
- **#860**: Batch invalid artifact manifests in one CLI fixture *(hermit)* *(held)*
- **#865**: Retire the two one-off reducers of the OpenRCX cross-check (spef-net-compare.py, sta-matrix-report.py) and their self-tests *(hermit)* *(held)*
- **#871**: Remove the live-checkout launcher from the bad mint argument test *(hermit)* *(held)*
- **#887**: Remove the uncalled --no-regen switch from the gate-level runner and correct its --format usage line *(hermit)* *(held)*
- **#894**: Remove the --dry-run switch from the CI suite runner: the inline runners it was compared against are gone *(hermit)* *(held)*
- **#899**: Check all seven invalid supersedes diagnostics in one record-linter run *(hermit)* *(held)*
- **#900**: Remove the unset OPENROAD_PIN_FILE override from the OpenROAD Docker wrapper *(hermit)* *(held)*
- **#904**: Extend the shared stub installer to seven remaining offline verification fixtures *(hermit)* *(held)*
- **#905**: Remove the second origin/main fetch from the evidence-records CI job *(hermit)* *(held)*
- **#906**: Remove the uncalled --pdk-root option from setup-env.sh: PDK_ROOT already does it and the documented form exits 1 *(hermit)* *(held)*
- **#915**: Remove the unused example_limit override from read_transcript and retain the first five mismatches *(hermit)* *(held)*
- **#924**: Remove the unset PDK_ROOT_SHIPPED override from the fleet corner runner *(hermit)* *(held)*
- **#931**: Remove the --json second-report option from the synthesis-order sensitivity driver *(hermit)* *(held)*
- **#950**: Run the exhaustive WIDTH 4 and 5 sweep once in CI instead of twice *(hermit)* *(held)*
- **#955**: Remove the unused limit argument from klt_error_message and keep the 600-character stderr fallback *(hermit)* *(held)*
- **#960**: Let write_executable create the stub directories in the cross-check self-tests *(hermit)*
- **#962**: Batch the installer wiring controls in one workflow fixture *(hermit)*
- **#965**: Use one Python stub for CI installer success and pip failure *(hermit)*
- **#966**: Simplify the self-test classifier’s binary read with Path.read_bytes() *(hermit)*
- **#967**: Drop the unused liberty override from the caller-request self-test fixture *(hermit)*
- **#968**: Run the prefixed Loom fixture once for matching and reason checks *(hermit)*
- **#970**: Use the empty-index fixture to test newly tracked self-tests *(hermit)*
- **#971**: Remove the unused limit and per_entry arguments from _failing_tests_block and keep the 600 and 300 bounds *(hermit)* *(held)*
- **#972**: Make run_base_case always write the valid artifact manifest *(hermit)*
- **#973**: Drop the unused tol argument from the SPEF self-test’s approx helper *(hermit)*
- **#981**: Replace _mut_script and _mut_doc with _mut_file in test_check_pins.py *(hermit)*
- **#982**: Use one fixture runner in the docs post-stage self-test *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 11 |
| Held, no other bucket | 5 |
| PRs awaiting review | 10 |
| Approved PRs awaiting merge | 0 |
| Curated | 3 |
| Architect / Hermit proposals | 32 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
