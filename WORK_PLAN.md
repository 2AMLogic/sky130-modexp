# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T03:04:51Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py *(held: champion merge-risk hold)*
- **#1457**: Filter pure additions in the record linter's Git diff *(held: champion merge-risk hold)*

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
- **#1446**: Filter pure additions in the record linter’s Git diff
- **#1546**: Read SETUP_PINS from the checked source path
- **#1547**: Keep the tempfile probe inside the mutation fixture’s cleanup scope
- **#1548**: Use one byte mapping for the fleet stager’s synthetic PDK fixture
- **#1550**: Share each OpenRCX output stem with the summary writer
- **#1551**: Share strict-validation assertions in the SPICE converter self-test
- **#1553**: Remove the duplicate klt scratch ignore pattern

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt *(held)*

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py — closes #1385 *(held: champion merge-risk hold)*
- **#1457**: Filter pure additions in the record linter's Git diff — closes #1446 *(held: champion merge-risk hold)*
- **#1555**: Remove the duplicate klt scratch ignore pattern — closes #1553
- **#1560**: Use one byte mapping for the fleet stager's synthetic PDK fixture — closes #1548
- **#1561**: Share each OpenRCX output stem with the summary writer — closes #1550
- **#1565**: Share strict-validation assertions in the SPICE converter self-test — closes #1551
- **#1569**: test(check_pins): read SETUP_PINS from the checked source path — closes #1546

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*
- **#1421**: Keep guard-hook diagnostic text in the suite runner *(curated)* *(held)*
- **#1546**: Read SETUP_PINS from the checked source path *(curated)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#830**: Retire the unused consumer skip manifest from the Loom CI suite runner *(hermit)* *(held)*
- **#924**: Remove the unset PDK_ROOT_SHIPPED override from the fleet corner runner *(hermit)* *(held)*
- **#971**: Remove the unused limit and per_entry arguments from _failing_tests_block and keep the 600 and 300 bounds *(hermit)* *(held)*
- **#1015**: Invoke the isolated Python self-test runner directly and retire its Bash wrapper *(hermit)* *(held)*
- **#1018**: Fix the shared run_modexp timeout at 20,000 cycles and remove its unused override *(hermit)* *(held)*
- **#1092**: Use the suite glob in the all-skipped error and drop the separate label *(hermit)* *(held)*
- **#1111**: Test both base-ref outcomes against the same legacy blob history *(hermit)* *(held)*
- **#1133**: Stage WORK_LOG and README in sequence in the docs hook self-test *(hermit)* *(held)*
- **#1178**: Reuse the plain mint for the sampling-description checks *(hermit)* *(held)*
- **#1198**: Forward the PyPI distribution directly in pin_env_ci_install *(hermit)* *(held)*
- **#1220**: Make netlist validation failures always fatal in spice_to_verilog.py and remove the --check switch *(hermit)* *(held)*
- **#1232**: Assert each PDK fixture’s expected setup exit status *(hermit)* *(held)*
- **#1236**: Check the cached run_git root override in one probe *(hermit)* *(held)*
- **#1270**: Reuse one fixture digest across the OpenRCX self-test’s 15 SPEF outputs *(hermit)* *(held)*
- **#1373**: Run two full corner sweeps in the OpenRCX override self-test *(hermit)* *(held)*
- **#1391**: Keep one Ciel failure replay with xpg_echo enabled *(hermit)* *(held)*
- **#1395**: Use the shared executable-stub writer for fleet stand-ins *(hermit)* *(held)*
- **#1404**: Batch the Supersedes bullet fixtures into two record-linter runs *(hermit)* *(held)*
- **#1406**: Test Markdown continuation parsing without a seeded repository *(hermit)* *(held)*
- **#1421**: Keep guard-hook diagnostic text in the suite runner *(hermit)* *(held)*
- **#1442**: Check KLT Git URLs and literal installer versions in the same CI workflow *(hermit)* *(held)*
- **#1466**: Use the mint CLI launcher’s temporary directory for the width transcript checks *(hermit)* *(held)*
- **#1477**: Reuse the first pip install failure for the full interpreter transcript *(hermit)* *(held)*
- **#1496**: Check experiment-scoped freshness before and after adding the second successor *(hermit)* *(held)*
- **#1499**: Scope failure handling to the Curator CI suite invocation *(hermit)* *(held)*
- **#1533**: Use the installed exclusion path for the missing-file and all-skipped probes *(hermit)* *(held)*
- **#1546**: Read SETUP_PINS from the checked source path *(hermit)*
- **#1568**: Consolidate the eight argument count checks in the Loom suite runner *(hermit)*
- **#1570**: Remove the redundant help prefix check from the artifact-store stub *(hermit)*
- **#1571**: Let git init create the self-test discovery fixture directories *(hermit)*
- **#1572**: Drop the duplicate exit-3 verdict probe from the KLT helper self-test *(hermit)*
- **#1573**: Drop the final pin-helper restore from the design-environment self-test *(hermit)*
- **#1574**: Check each Loom suite skip message in one assertion *(hermit)*
- **#1575**: Create record-index buckets only when an experiment first needs one *(hermit)*
- **#1576**: Reuse the manifest checker CLI helper in the mint self-test *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 2 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 9 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 7 |
| Curated | 4 |
| Architect / Hermit proposals | 36 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
