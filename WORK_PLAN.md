# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. Date the snapshot with `git log -1 -- WORK_PLAN.md`.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T18:28:35Z (snapshot; compare against live labels)_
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
- **#1319**: Re-run item 3 DRC at the pinned klt: the tier report marks the cited run's deck stale *(held)*

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

_None._

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#761**: Retire the #154 Curator pin: the frozen prompt requires a validator that is not installed and never runs curation-complete
- **#784**: Remove the merge-pr-suites CI job: merge-pr.sh has no local fix left, and the test the job was added to run is one of the 21 it skips
- **#865**: Retire the two one-off reducers of the OpenRCX cross-check (spef-net-compare.py, sta-matrix-report.py) and their self-tests
- **#915**: Remove the unused example_limit override from read_transcript and retain the first five mismatches
- **#1287**: Use one whole-tree fallback in the artifact manifest checker
- **#1290**: Avoid building temporary match lists in the Supersedes bullet check
- **#1292**: Reuse the existing staged-file success run in the discovery fixture
- **#1293**: Read setup retry fixture pins with the shared pin-block parser
- **#1294**: Scope the offline mint fixture’s temporary overrides with unittest.mock
- **#1295**: Reuse the checked OpenRCX rule path for Tcl and the summary
- **#1296**: Keep one KLT duplicate-assignment fixture with the end-of-file case
- **#1298**: Stop reading the open_pdks pin at the first matching assignment
- **#1300**: Bump the klt pin from 0.8.0 to 0.10.x and move item 10 to klt's presence/yaml attestation entries
- **#1309**: Resolve and validate the OpenRCX output directory in one Python process
- **#1310**: Collect record field continuations in one pass
- **#1311**: Read the setup pin block through one iterator
- **#1313**: Count record-lint diagnostics without retaining printed messages
- **#1315**: Scan pin-bump stub transcripts in one awk pass
- **#1316**: Require the selected PDK in both equivalence liberty staging helpers
- **#1317**: Remove single-use pin path aliases from the fleet stager
- **#1318**: Keep the sorted test names in run_widths and remove the single-use test_names helper
- **#1320**: Use the shared equality assertion for empty suite markers
- **#1324**: Deduplicate PASS/FAIL reporting in test_check_artifact_manifests.py
- **#1328**: Skip eight unused klt launchers in the fleet stager self-test
- **#1335**: Use patch.dict to restore the exhaustive fake-DUT test environment
- **#1338**: Share the date-time and hex pattern between the filename and prose regexes

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

- **#1304**: refactor: remove unused example_limit override from read_transcript
- **#1330**: refactor: collect record field continuations in one pass
- **#1334**: Stop reading the open_pdks pin at the first matching assignment
- **#1336**: Inline the single-use test_names helper in run_widths
- **#1349**: Count record-lint diagnostics without retaining printed messages
- **#1351**: Read the setup pin block through one iterator
- **#1354**: verification: share the record-id pattern between the filename and prose regexes
- **#1355**: Scan pin-bump stub transcripts in one awk pass
- **#1356**: Require the selected PDK in both equivalence liberty staging helpers
- **#1357**: test(artifact-manifests): use the shared check() reporter
- **#1358**: Use patch.dict to restore the exhaustive fake-DUT test environment

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#1325**: refactor(flow): reuse the checked OpenRCX rule path for Tcl and the summary — closes #1295
- **#1326**: test: read setup retry fixture pins with the shared pin-block parser — closes #1293
- **#1331**: Remove single-use pin path aliases from the fleet stager — closes #1317
- **#1332**: Use the shared equality assertion for empty suite markers — closes #1320
- **#1333**: Avoid building temporary match lists in the Supersedes bullet check — closes #1290
- **#1339**: Resolve and validate the OpenRCX output directory in one Python process — closes #1309
- **#1340**: Reuse the existing staged-file success run in the discovery fixture — closes #1292
- **#1342**: Scope the offline mint fixture's temporary overrides with unittest.mock — closes #1294
- **#1343**: Use one whole-tree fallback in the artifact manifest checker — closes #1287
- **#1346**: Retire the two one-off reducers of the OpenRCX cross-check and their self-tests — closes #865
- **#1347**: Skip eight unused klt launchers in the fleet stager self-test — closes #1328
- **#1348**: ci: remove the merge-pr-suites job — closes #784
- **#1350**: test(check-pins): keep one KLT duplicate-assignment fixture — closes #1296

## Proposed

Issues carrying `loom:curated`.

- **#374**: cross_check_tb.py docstring still says it is driven by cocotb's Runner API, not klt *(curated)* *(held)*
- **#939**: cross_check_tb starts the clock at time 0, so SDF runs report start-up setup violations *(curated)* *(held)*
- **#1300**: Bump the klt pin from 0.8.0 to 0.10.x and move item 10 to klt's presence/yaml attestation entries *(curated)*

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
- **#1324**: Deduplicate PASS/FAIL reporting in test_check_artifact_manifests.py *(hermit)*
- **#1328**: Skip eight unused klt launchers in the fleet stager self-test *(hermit)*
- **#1335**: Use patch.dict to restore the exhaustive fake-DUT test environment *(hermit)*
- **#1338**: Share the date-time and hex pattern between the filename and prose regexes *(hermit)*
- **#1344**: Fold the committed v3 stale-record case into the v2-to-v3 hash probe *(hermit)*
- **#1345**: Read the mutation self-test’s stub request log once per run *(hermit)*
- **#1352**: Replace the repo-utils self-test’s private environment overlay with patch.dict *(hermit)*
- **#1353**: Source pin-check fixture locations from check_pins.py *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 0 |
| Very important | 0 |
| Important | 5 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 0 |
| In Progress (`loom:building`) | 26 |
| Held, no other bucket | 4 |
| PRs awaiting review | 11 |
| Approved PRs awaiting merge | 13 |
| Curated | 3 |
| Architect / Hermit proposals | 24 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
