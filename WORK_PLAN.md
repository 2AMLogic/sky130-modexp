# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-31T15:33:13Z (snapshot; compare against live labels)_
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

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1413**: Define the default venv Python path once in verification/_repo_utils.py — closes #1385 *(held: champion merge-risk hold)*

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
- **#1723**: Route pin lint’s Git discovery and REPO_ROOT probes through the matrix launcher *(hermit)*
- **#1724**: Define the CIEL_VERSION insertion anchor once in pin lint tests *(hermit)*
- **#1725**: Inline the record-linter fixture’s seed SHA lookup *(hermit)*
- **#1726**: Remove the repeated RTL byte check after refusing a reused mutation work directory *(hermit)*
- **#1727**: Exercise Claim, klt_version, and filename errors together *(hermit)*
- **#1728**: Share the full-line removal mutation across pin-lint fixtures *(hermit)*
- **#1729**: Use one work_roots() glob for each empty scratch assertion *(hermit)*
- **#1730**: Feed captured YoWASP rejection output directly to grep *(hermit)*
- **#1731**: Reuse the installed KLT stub in synthesis-order missing-tool tests *(hermit)*
- **#1732**: Use one relative path for each mirrored fleet deck directory *(hermit)*
- **#1734**: Use one distinct development release in the cocotb pin fixture *(hermit)*
- **#1735**: Share the byte snapshot used by the OpenRCX refusal tests *(hermit)*
- **#1736**: Pass Prepared alone through the equivalence negative-control helpers *(hermit)*
- **#1737**: Read optional stub logs without an existence check *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 5 |
| PRs awaiting review | 1 |
| Approved PRs awaiting merge | 1 |
| Curated | 4 |
| Architect / Hermit proposals | 47 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
