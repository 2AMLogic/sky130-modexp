# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T14:45:24Z (snapshot; compare against live labels)_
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
- **#1203**: Pass STUB_STAGE_FILES input into fleet collection assertions
- **#1215**: Read the pip transcript once per setup retry case
- **#1217**: Stage the RTL liberty directly without a synthetic equivalence request
- **#1218**: Share decoded Docker, KLT, and tripwire logs with OpenRCX failure messages
- **#1219**: Reuse the two fixture manifest paths in the Loom suite-runner self-test
- **#1221**: Return the validated fleet shard slices directly

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt *(held)*
- **#1225**: Stage the RTL liberty directly without a synthetic equivalence request
- **#1226**: test: read the pip transcript once per setup retry case
- **#1227**: refactor: return the validated fleet shard slices directly
- **#1228**: test: reuse the two fixture manifest paths in the suite-runner self-test
- **#1229**: Share decoded stub logs with OpenRCX self-test failure messages

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1214**: Reuse the staged-file mapping in fleet collection assertions — closes #1203

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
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
- **#971**: Remove the unused limit and per_entry arguments from _failing_tests_block and keep the 600 and 300 bounds *(hermit)* *(held)*
- **#1015**: Invoke the isolated Python self-test runner directly and retire its Bash wrapper *(hermit)* *(held)*
- **#1018**: Fix the shared run_modexp timeout at 20,000 cycles and remove its unused override *(hermit)* *(held)*
- **#1092**: Use the suite glob in the all-skipped error and drop the separate label *(hermit)* *(held)*
- **#1111**: Test both base-ref outcomes against the same legacy blob history *(hermit)* *(held)*
- **#1133**: Stage WORK_LOG and README in sequence in the docs hook self-test *(hermit)* *(held)*
- **#1178**: Reuse the plain mint for the sampling-description checks *(hermit)* *(held)*
- **#1198**: Forward the PyPI distribution directly in pin_env_ci_install *(hermit)* *(held)*
- **#1215**: Read the pip transcript once per setup retry case *(hermit)*
- **#1217**: Stage the RTL liberty directly without a synthetic equivalence request *(hermit)*
- **#1218**: Share decoded Docker, KLT, and tripwire logs with OpenRCX failure messages *(hermit)*
- **#1219**: Reuse the two fixture manifest paths in the Loom suite-runner self-test *(hermit)*
- **#1220**: Make netlist validation failures always fatal in spice_to_verilog.py and remove the --check switch *(hermit)* *(held)*
- **#1224**: Share the no-record and no-manifest assertions across seven offline mint cases *(hermit)*
- **#1221**: Return the validated fleet shard slices directly *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 7 |
| Held, no other bucket | 4 |
| PRs awaiting review | 6 |
| Approved PRs awaiting merge | 1 |
| Curated | 2 |
| Architect / Hermit proposals | 30 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
