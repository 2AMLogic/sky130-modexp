# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T20:56:43Z (snapshot; compare against live labels)_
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
- **#1385**: Define the default venv Python path once in verification/_repo_utils.py
- **#1387**: Share the evidence linter’s experiment-directory lookup
- **#1392**: Capture launcher provisioning calls in the existing test transcript
- **#1396**: Write launch markers into the stale and symlink test stubs in one pass
- **#1397**: Derive KLT pin-check mutations from the active release
- **#1427**: Share the stub log and run summary readers in the two equivalence self-tests
- **#1431**: Inline the single KLT stub installation in the gate-level self-test
- **#1437**: Use one checked mktemp preflight for the Bash harnesses
- **#1438**: Deduplicate OpenRCX corner flags while parsing
- **#1441**: Fold the mixed cocotb fixture into the multi-name import case
- **#1443**: Share retry command extraction across pip and Ciel setup tests
- **#1444**: Inline the single-use last_line helper in the OpenRCX symlink probe
- **#1445**: Use the shared-input CLI test for committed stale hashes
- **#1446**: Filter pure additions in the record linter’s Git diff
- **#1447**: Inline the collection verdict checks in the fleet corner self-test
- **#1448**: Remove the copied release number from the RTL proof summary assertion
- **#1449**: Derive the vendored module’s expected top level from its scratch checkout
- **#1450**: Resolve the default OpenROAD pin file once

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#828**: chore: retire Curator pins and restore the upstream prompt
- **#1430**: test: derive KLT pin-check mutations from the active release
- **#1452**: test: share retry command extraction across pip and Ciel setup tests
- **#1453**: Deduplicate OpenRCX corner flags while parsing
- **#1454**: Fold the mixed cocotb fixture into the multi-name import case
- **#1455**: Inline the single-use last_line helper in the OpenRCX symlink probe
- **#1456**: Inline the collection verdict checks in the fleet corner self-test
- **#1457**: Filter pure additions in the record linter's Git diff
- **#1458**: Resolve the default OpenROAD pin file once
- **#1459**: Derive the vendored module's expected top level from its scratch checkout
- **#1460**: Share one checked mktemp preflight across the Bash harnesses
- **#1461**: Use the shared-input CLI test for committed stale hashes
- **#1462**: Remove the copied release number from the RTL proof summary assertion

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1414**: Share the evidence linter's experiment-directory lookup
- **#1416**: Capture launcher provisioning calls in the existing test transcript
- **#1423**: Write launch markers into the stale and symlink test stubs in one pass
- **#1436**: test: inline the single KLT stub installation in the gate-level self-test
- **#1439**: Share the stub log and run summary readers in the two equivalence self-tests

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*
- **#1421**: Keep guard-hook diagnostic text in the suite runner *(hermit)* *(curated)* *(held)*

## Proposed (Architect / Hermit)

- **#684**: Promote WIDTH=32 to the verified set: the spec's Decision 1 trigger passes on an unrecorded run *(architect)* *(held)*
- **#830**: Retire the unused consumer skip manifest from the Loom CI suite runner *(hermit)* *(held)*
- **#860**: Batch invalid artifact manifests in one CLI fixture *(hermit)* *(held)*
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
- **#1421**: Keep guard-hook diagnostic text in the suite runner *(hermit)* *(curated)* *(held)*
- **#1442**: Check KLT Git URLs and literal installer versions in the same CI workflow *(hermit)* *(held)*
- **#1451**: Count SPEF net markers with a literal scan *(hermit)*
- **#1463**: Share the two-argument shift across Loom suite runner options *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 4 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 19 |
| Held, no other bucket | 4 |
| PRs awaiting review | 13 |
| Approved PRs awaiting merge | 5 |
| Curated | 3 |
| Architect / Hermit proposals | 25 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
