# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T17:04:00Z (snapshot; compare against live labels)_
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
- **#1730**: Feed captured YoWASP rejection output directly to grep
- **#1732**: Use one relative path for each mirrored fleet deck directory
- **#1734**: Use one distinct development release in the cocotb pin fixture
- **#1736**: Pass Prepared alone through the equivalence negative-control helpers
- **#1739**: Decode artifact manifest bytes without in-memory stream wrappers

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py — closes #1385 *(held: champion merge-risk hold)*
- **#1742**: test: feed captured YoWASP rejection output directly to grep
- **#1745**: Pass Prepared alone through the equivalence negative-control helpers
- **#1746**: test: use a distinct development release in the cocotb pin fixture
- **#1747**: Use one relative path for each mirrored fleet deck directory
- **#1753**: Decode artifact manifest bytes without in-memory stream wrappers

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*
- **#1421**: Keep guard-hook diagnostic text in the suite runner *(curated)* *(held)*
- **#1733**: Reconcile the bronze timing citation and characterization with the signed route *(curated)* *(held)*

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
- **#1573**: Drop the final pin-helper restore from the design-environment self-test *(hermit)* *(held)*
- **#1579**: Check installer success transcripts in the existing pin-bump runs *(hermit)* *(held)*
- **#1604**: Use the merge-queue SHA case to verify append-only record additions *(hermit)* *(held)*
- **#1624**: Check malformed manifests in one CLI invocation *(hermit)* *(held)*
- **#1681**: Write synthesis sensitivity reports through one local helper for all three statuses *(hermit)* *(held)*
- **#1698**: Retire the manifest-only success fixture *(hermit)* *(held)*
- **#1727**: Exercise Claim, klt_version, and filename errors together *(hermit)*
- **#1754**: Share --repo-root parsing between check_pins.py and check_artifact_manifests.py *(hermit)*
- **#1755**: Remove the second opening read of RTL in the mutation checker *(hermit)*
- **#1756**: Run each tracked Python self-test once when its Git index is unmerged *(hermit)*
- **#1757**: Share the checkout and store stub setup in the offline mint self-test *(hermit)*
- **#1758**: Use the read/parse counter to check missing record metadata and invalid JSON edits *(hermit)*
- **#1759**: Reuse the resolved Python interpreter in the gate-level shell fixture *(hermit)*
- **#1760**: Stage both records together within each Supersedes bullet fixture *(hermit)*
- **#1761**: Remove the unused optional diagnostic branch in runner assertions *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 7 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 6 |
| Curated | 4 |
| Architect / Hermit proposals | 42 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
