# Work Log

Chronological record of merged PRs and closed issues, maintained automatically
by the Guide triage agent. Entries are grouped by date (UTC), newest first.

## Archives

- [2026-10](work_log/WORK_LOG_2026-10.md)
- [2026-09](work_log/WORK_LOG_2026-09.md)
- [2026-08](work_log/WORK_LOG_2026-08.md)

## Entries

### 2026-12-31

- **PR #1643**: Commit tracked record-lint edits by path
- **PR #1646**: Drop two commits from the clean artifact fallback test
- **PR #1650**: Check the OpenROAD mount override in the mixed-SPEF self-test
- **PR #1639**: Read host identity once per fleet shard snapshot
- **PR #1648**: Fold make_record() into _write_record()
- **PR #1645**: Check both allowed cocotb references in one pin-lint case
- **PR #1644**: Remove the duplicate legacy blob copy fixture
- **PR #1642**: Use one control-sites JSON writer in the RTL equivalence self-test
- **PR #1641**: Use the shared byte-preserving pin reader in the fleet stager
- **PR #1637**: Strip workflow comments once in the installer-wiring self-test
- **PR #1640**: Share one missing-design sandbox between the helper and runner checks
- **PR #1638**: Reuse the valid PDK reply in the failed lookup fixture
- **PR #1626**: Report the YoWASP identity probe's failure by exit status (#1597)
- **PR #1617**: test: reuse zero-row diagnostics in the transcript self-test
- **PR #1609**: Stage setup-env test scripts once for launcher and retry checks
- **PR #1622**: Share the byte-preserving pin read across lint and two verification self-tests
- **PR #1621**: Share the _repo_utils import scan in test_repo_utils.py
- **PR #1619**: Count supersedes normalizations without retaining their inputs in COUNTING_DRIVER
- **PR #1615**: Use the parsed repository root for the OpenRCX summary import
- **PR #1613**: Read staged tar members in one pass in the fleet self-test
- **PR #1618**: test: centralize openrcx-extract.json lookup in extractor regression test
- **PR #1614**: Drop the hard-coded YoWASP mismatch and tighten the prefix assertion
- **PR #1608**: test: write the pin-check Markdown exclusion fixture once
- **PR #1610**: Write the validated artifact manifest payload directly
- **PR #1611**: test: check the unchanged blob in the whole-tree symlink fixture
- **PR #1616**: test: drop redundant singleton supersedes case
- **PR #1591**: test: check each Loom suite skip message in one assertion
- **PR #1587**: test: read the fleet self-test's environment snapshot once
- **PR #1592**: test: drop redundant help prefix check from the artifact-store stub
- **PR #1593**: test: drop the duplicate exit-3 verdict probe from the KLT helper self-test
- **PR #1590**: Create record-index buckets only when an experiment first needs one
- **PR #1589**: test: reuse the manifest checker CLI helper in the mint self-test
- **PR #1586**: test: resolve runner paths once in the shared Bash preflight
- **PR #1585**: test: inline the keyword-only prefix check in case_sha256_contract
- **PR #1588**: test: drop the standalone added-blob collision case
- **PR #1584**: test: let git init create the self-test discovery fixture directories
- **PR #1583**: Consolidate the eight argument count checks in the Loom suite runner
- **PR #1457**: Filter pure additions in the record linter's Git diff
- **PR #1569**: test(check_pins): read SETUP_PINS from the checked source path
- **PR #1565**: Share strict-validation assertions in the SPICE converter self-test
- **PR #1560**: Use one byte mapping for the fleet stager's synthetic PDK fixture
- **PR #1561**: Share each OpenRCX output stem with the summary writer
- **PR #1555**: Remove the duplicate klt scratch ignore pattern
- **PR #1567**: Keep the tempfile probe inside the mutation fixture's cleanup scope
- **Issue #1627** (closed): Commit tracked record-lint edits by path
- **Issue #1628** (closed): Drop two commits from the clean artifact fallback test
- **Issue #1633** (closed): Check the OpenROAD mount override in the mixed-SPEF self-test
- **Issue #1625** (closed): Read host identity once per fleet shard snapshot
- **Issue #1631** (closed): Fold make_record() into _write_record()
- **Issue #1634** (closed): Check both allowed cocotb references in one pin-lint case
- **Issue #1632** (closed): Remove the duplicate legacy blob copy fixture
- **Issue #1636** (closed): Use one control-sites JSON writer for valid and refused RTL equivalence fixtures
- **Issue #1635** (closed): Use the shared byte-preserving pin reader in the fleet stager
- **Issue #1620** (closed): Strip workflow comments once in the installer-wiring self-test
- **Issue #1629** (closed): Share one missing-design sandbox between the helper and runner checks
- **Issue #1623** (closed): Reuse the valid PDK reply in the failed lookup fixture
- **Issue #1630** (closed): Format klt PDK lookup stderr only when a failure uses it
- **Issue #1597** (closed): Report the YoWASP identity probe's failure by exit status and drop its OK/ERROR tag protocol
- **Issue #1603** (closed): Reuse zero-row diagnostics in the transcript self-test
- **Issue #1607** (closed): Stage setup-env test scripts once for launcher and retry checks
- **Issue #1612** (closed): Share the byte-preserving pin read across lint and two verification self-tests
- **Issue #1594** (closed): Share the _repo_utils import scan in test_repo_utils.py
- **Issue #1606** (closed): Count supersedes normalizations without retaining their inputs in COUNTING_DRIVER
- **Issue #1598** (closed): Use the parsed repository root for the OpenRCX summary import
- **Issue #1605** (closed): Read staged tar members in one pass in the fleet self-test
- **Issue #1601** (closed): Centralize lookup of openrcx-extract.json in the extractor regression test
- **Issue #1596** (closed): Drop the hard-coded YoWASP mismatch and tighten the prefix assertion
- **Issue #1600** (closed): Write the pin-check Markdown exclusion fixture once
- **Issue #1595** (closed): Write the validated artifact manifest payload directly
- **Issue #1599** (closed): Check the unchanged blob in the whole-tree symlink fixture
- **Issue #1602** (closed): Use the stale-predecessor case to check singleton supersedes lists
- **Issue #1574** (closed): Check each Loom suite skip message in one assertion
- **Issue #1580** (closed): Read the fleet self-test’s environment snapshot once
- **Issue #1570** (closed): Remove the redundant help prefix check from the artifact-store stub
- **Issue #1572** (closed): Drop the duplicate exit-3 verdict probe from the KLT helper self-test
- **Issue #1575** (closed): Create record-index buckets only when an experiment first needs one
- **Issue #1576** (closed): Reuse the manifest checker CLI helper in the mint self-test
- **Issue #1582** (closed): Resolve runner paths once in the shared Bash test preflight
- **Issue #1581** (closed): Inline the keyword-only prefix check in case_sha256_contract
- **Issue #1578** (closed): Drop the standalone added-blob collision case
- **Issue #1571** (closed): Let git init create the self-test discovery fixture directories
- **Issue #1568** (closed): Consolidate the eight argument count checks in the Loom suite runner
- **Issue #1446** (closed): Filter pure additions in the record linter’s Git diff
- **Issue #1546** (closed): Read SETUP_PINS from the checked source path
- **Issue #1551** (closed): Share strict-validation assertions in the SPICE converter self-test
- **Issue #1548** (closed): Use one byte mapping for the fleet stager’s synthetic PDK fixture
- **Issue #1550** (closed): Share each OpenRCX output stem with the summary writer
- **Issue #1553** (closed): Remove the duplicate klt scratch ignore pattern
- **Issue #1547** (closed): Keep the tempfile probe inside the mutation fixture’s cleanup scope
- **PR #1556**: Drop unused fixture-text env overrides in the RTL equivalence self-test
- **PR #1563**: test: stage the read and parse counter inputs together
- **PR #1562**: Scope gate-level KLT test env overrides with mock.patch.dict
- **PR #1558**: Share one utility directory across the setup-env launcher probes
- **PR #1557**: Drop the redundant unrelated-file manifest fixture
- **PR #1566**: test: reuse consumer-skip fixture for literal basename check
- **PR #1564**: Share optional stub-log reads across OpenRCX and fleet self-tests
- **PR #1559**: Mark unused stdout bindings in the two equivalence self-tests
- **PR #1554**: Remove redundant direct supersedes checks from the minting self-test
- **PR #1537**: test: compute Markdown slice bounds inside _edit_table
- **PR #1539**: test: inline the CI installer test's expected pip line
- **PR #1526**: Use one Git lookup in the Bash self-test harness
- **PR #1538**: Use TemporaryDirectory for the fleet stager self-test's shell-safe scratch directory
- **PR #1519**: test: inline the setup retry fixture's single-use pin reader
- **PR #1527**: test: exercise KLT pin comment syntax during the version bump
- **PR #1516**: test: inline the seven-character HEAD slice in the mint collision tests
- **PR #1521**: test: reuse read_stub_calls for OpenRCX and fleet submitter argument logs
- **PR #1522**: test: derive self-test fixture directories without spawning dirname
- **PR #1529**: refactor: remove unused argv parameter from check_pins main
- **PR #1523**: test: use a bare Git repository for the no-worktree fixture
- **PR #1536**: scripts: use the suite suffix directly in the execution marker
- **PR #1528**: test: exercise checklist and historical digest exemptions together
- **PR #1515**: Use the nested checkout as the clean pin-lint case
- **PR #1514**: test: build the missing-flag cases from one required-option list
- **PR #1525**: Reuse grouped ports in the SPICE converter summary
- **PR #1524**: test: put each quoted staging directory on its fleet self-test case
- **PR #1520**: test: create stale fleet launchers at their lookup paths
- **PR #1517**: test: drop duplicate clean-seed run from test_check_records.py
- **PR #1518**: Inline the fixed Docker environment flags in the OpenROAD wrapper
- **Issue #1541** (closed): Drop unused fixture-text environment overrides in the RTL equivalence self-test
- **Issue #1552** (closed): Stage the read and parse counter inputs together
- **Issue #1544** (closed): Scope both gate-level KLT test environment overrides with mock.patch.dict
- **Issue #1542** (closed): Share one utility directory across the setup-env launcher probes
- **Issue #1535** (closed): Drop the redundant unrelated-file manifest fixture
- **Issue #1543** (closed): Reuse the consumer-skip fixture for the literal basename check
- **Issue #1549** (closed): Share optional stub-log reads across OpenRCX and fleet self-tests
- **Issue #1545** (closed): Mark unused stdout bindings in the two equivalence self-tests
- **Issue #1540** (closed): Remove redundant direct supersedes checks from the minting self-test
- **Issue #1532** (closed): Calculate the Markdown slice boundaries inside _edit_table
- **Issue #1531** (closed): Inline the CI installer test’s expected pip line
- **Issue #1509** (closed): Use one Git lookup in the Bash self-test harness
- **Issue #1534** (closed): Use TemporaryDirectory for the fleet stager self-test's shell-safe scratch directory
- **Issue #1500** (closed): Inline the setup retry fixture’s single-use pin reader
- **Issue #1505** (closed): Exercise KLT pin comment syntax during the version bump
- **Issue #1497** (closed): Inline the seven-character HEAD slice in the two mint collision tests
- **Issue #1502** (closed): Reuse read_stub_calls for OpenRCX and fleet submitter argument logs
- **Issue #1513** (closed): Derive self-test fixture directories without spawning dirname
- **Issue #1510** (closed): Remove the unused argv parameter from the pin checker entry point
- **Issue #1512** (closed): Use a bare Git repository for the no-worktree fixture
- **Issue #1530** (closed): Use the suite suffix directly in the execution marker
- **Issue #1503** (closed): Test the checklist and historical digest exemptions together
- **Issue #1498** (closed): Use the nested checkout as the clean pin-lint case
- **Issue #1495** (closed): Build the missing-flag test cases from one required-option list
- **Issue #1506** (closed): Reuse grouped ports in the SPICE converter summary
- **Issue #1507** (closed): Put each quoted staging directory on its fleet self-test case
- **Issue #1508** (closed): Create stale fleet test launchers at their lookup paths
- **Issue #1501** (closed): Drop the duplicate clean-seed run from test_check_records.py
- **Issue #1493** (closed): Inline the fixed Docker environment flags in the OpenROAD wrapper

### 2026-12-30

- **PR #1492**: test: init git only for artifact-manifest cases that reach the collision scan
- **PR #1481**: test: compare complete execution marker lists in the suite-runner self-test
- **Issue #860** (closed): Batch invalid artifact manifests in one CLI fixture
- **Issue #1468** (closed): Compare complete execution marker lists in the Loom suite-runner self-test
- **PR #1494**: test: use patch.object for sys.executable in klt resolver self-test
- **PR #1488**: refactor: use a path-to-variable mapping for shared pin files
- **PR #1478**: Share the two-argument shift across Loom suite runner options
- **PR #1482**: Skip missing Python launchers using the lookup exit status
- **PR #1485**: Drop the duplicate staged-blob collision fixture
- **PR #1480**: test: exercise the implicit upstream exclusion path in loom-suite fixtures
- **PR #1479**: Count SPEF net markers with a literal scan
- **PR #1489**: Scope temporary state in the equivalence self-tests with unittest.mock
- **PR #1491**: Skip the equivalence request copy for in-place runs
- **PR #1486**: Use one literal skip-reason lookup in run-loom-suites.sh
- **PR #1487**: Remove the second override input from the local OpenRCX env() helper
- **PR #1484**: flow: read the OpenRCX version's last line without a tail subprocess
- **PR #1483**: test: remove the extra non-work-tree probe from self-test discovery
- **PR #1462**: Remove the copied release number from the RTL proof summary assertion
- **PR #1430**: test: derive KLT pin-check mutations from the active release
- **PR #1436**: test: inline the single KLT stub installation in the gate-level self-test
- **PR #1461**: Use the shared-input CLI test for committed stale hashes
- **PR #1459**: Derive the vendored module's expected top level from its scratch checkout
- **PR #1456**: Inline the collection verdict checks in the fleet corner self-test
- **PR #1454**: Fold the mixed cocotb fixture into the multi-name import case
- **PR #1452**: test: share retry command extraction across pip and Ciel setup tests
- **PR #1455**: Inline the single-use last_line helper in the OpenRCX symlink probe
- **Issue #1490** (closed): Use patch.object for sys.executable in the klt resolver self-test
- **Issue #1467** (closed): Use a path-to-variable mapping for shared pin files
- **Issue #1463** (closed): Share the two-argument shift across Loom suite runner options
- **Issue #1473** (closed): Skip missing Python launchers using the lookup exit status
- **Issue #1475** (closed): Drop the duplicate staged-blob collision fixture
- **Issue #1469** (closed): Exercise the implicit upstream exclusion path in guard-hooks fixtures
- **Issue #1451** (closed): Count SPEF net markers with a literal scan
- **Issue #1472** (closed): Scope temporary state in the equivalence self-tests with unittest.mock
- **Issue #1465** (closed): Skip the equivalence request copy for in-place runs
- **Issue #1470** (closed): Use one literal skip-reason lookup in run-loom-suites.sh
- **Issue #1471** (closed): Remove the second override input from the local OpenRCX `env()` helper
- **Issue #1474** (closed): Read the OpenRCX version’s last line without a tail subprocess
- **Issue #1476** (closed): Remove the extra non-work-tree probe from self-test discovery
- **Issue #1448** (closed): Remove the copied release number from the RTL proof summary assertion
- **Issue #1397** (closed): Derive KLT pin-check mutations from the active release
- **Issue #1431** (closed): Inline the single KLT stub installation in the gate-level self-test
- **Issue #1445** (closed): Use the shared-input CLI test for committed stale hashes
- **Issue #1449** (closed): Derive the vendored module’s expected top level from its scratch checkout
- **Issue #1447** (closed): Inline the collection verdict checks in the fleet corner self-test
- **Issue #1441** (closed): Fold the mixed cocotb fixture into the multi-name import case
- **Issue #1443** (closed): Share retry command extraction across pip and Ciel setup tests
- **Issue #1444** (closed): Inline the single-use last_line helper in the OpenRCX symlink probe
- **PR #1439**: Share the stub log and run summary readers in the two equivalence self-tests
- **PR #1458**: Resolve the default OpenROAD pin file once
- **PR #1460**: Share one checked mktemp preflight across the Bash harnesses
- **PR #1453**: Deduplicate OpenRCX corner flags while parsing
- **PR #1414**: Share the evidence linter's experiment-directory lookup
- **PR #1423**: Write launch markers into the stale and symlink test stubs in one pass
- **PR #1416**: Capture launcher provisioning calls in the existing test transcript
- **PR #1425**: test: scope the store and revision doubles in two offline mint tests
- **PR #1424**: Read the documented pin table without copying the Markdown suffix
- **PR #1440**: verification: centralize the stock check-count footer in _check.py
- **PR #1420**: test: omit git template files from the record-linter self-test seed
- **PR #1419**: Share checker invocation in the artifact-manifest self-test
- **PR #1433**: Share the fleet shard probe trace between collection and snapshot assertions
- **PR #1435**: test: copy lint-only inputs only into fleet stager fixtures that run pin lint
- **PR #1418**: test: use one positive fixture for a synchronized cocotb development pin
- **PR #1432**: Reuse the inline comment insertion in the EOF fixture
- **PR #1426**: Scope environment and argv overrides in the no-klt diagnostic self-test
- **PR #1434**: Extend the SPICE self-test argv directly from extra
- **PR #1411**: test(design-env): use one YoWASP failure run for transcript and xpg_echo coverage
- **PR #1412**: test: remove last-element assumption from the KLT wiring fixture
- **PR #1410**: Remove Staged.sentinel_ran and consume launches() in the assertion
- **PR #1415**: Skip unused mint test directories when the caller supplies TMPDIR
- **PR #1417**: test: reuse _head_revision for the DUT driver mint fixture's base
- **PR #1407**: Skip git staging in artifact-manifest fixtures without tracked blobs
- **PR #1409**: flow: use the checked DEF path in the OpenRCX summary
- **PR #1304**: refactor: remove unused example_limit override from read_transcript
- **PR #1379**: Use the canonical standalone-pin parser to seed the pin-check self-test
- **PR #1348**: ci: remove the merge-pr-suites job
- **PR #1383**: Extract the synthesis flow identity once per shuffled variant
- **PR #1401**: verification: re-run item 3 DRC at klt 0.10.15
- **PR #1346**: Retire the two one-off reducers of the OpenRCX cross-check and their self-tests
- **PR #1340**: Reuse the existing staged-file success run in the discovery fixture
- **PR #1378**: Handle the fleet stager KLT override before automatic discovery
- **PR #1375**: test: source pin-check fixture locations from check_pins.py
- **PR #1330**: refactor: collect record field continuations in one pass
- **PR #1356**: Require the selected PDK in both equivalence liberty staging helpers
- **PR #1376**: test(repo-utils): replace private environment overlay with patch.dict
- **PR #1382**: test(mutation-check): read the stub request log once per run
- **PR #1321**: chore: bump klt pin to 0.10.15 and attest item 10 by presence/yaml
- **PR #1331**: Remove single-use pin path aliases from the fleet stager
- **PR #1349**: Count record-lint diagnostics without retaining printed messages
- **PR #1326**: test: read setup retry fixture pins with the shared pin-block parser
- **PR #1381**: Fold the committed v3 stale-record case into the v2-to-v3 hash probe
- **PR #1355**: Scan pin-bump stub transcripts in one awk pass
- **PR #1342**: Scope the offline mint fixture's temporary overrides with unittest.mock
- **PR #1377**: test(check-pins): remove the redundant YoWASP digest re-pin case
- **PR #1372**: Drop unused SPICE converter instance state
- **PR #1350**: test(check-pins): keep one KLT duplicate-assignment fixture
- **PR #1371**: test: restore PATH in _path_standins with mock.patch.dict
- **PR #1357**: test(artifact-manifests): use the shared check() reporter
- **PR #1358**: Use patch.dict to restore the exhaustive fake-DUT test environment
- **PR #1370**: test: share CI installer expectations across success and failure tests
- **PR #1334**: Stop reading the open_pdks pin at the first matching assignment
- **PR #1351**: Read the setup pin block through one iterator
- **PR #1336**: Inline the single-use test_names helper in run_widths
- **PR #1332**: Use the shared equality assertion for empty suite markers
- **PR #1369**: Drop the unused launch list from synth-order self-test's run_cli
- **PR #1343**: Use one whole-tree fallback in the artifact manifest checker
- **PR #1354**: verification: share the record-id pattern between the filename and prose regexes
- **PR #1333**: Avoid building temporary match lists in the Supersedes bullet check
- **PR #1325**: refactor(flow): reuse the checked OpenRCX rule path for Tcl and the summary
- **PR #1339**: Resolve and validate the OpenRCX output directory in one Python process
- **PR #1347**: Skip eight unused klt launchers in the fleet stager self-test
- **Issue #1427** (closed): Share the stub log and run summary readers in the two equivalence self-tests
- **Issue #1450** (closed): Resolve the default OpenROAD pin file once
- **Issue #1437** (closed): Use one checked mktemp preflight for the Bash harnesses
- **Issue #1438** (closed): Deduplicate OpenRCX corner flags while parsing
- **Issue #1387** (closed): Share the evidence linter’s experiment-directory lookup
- **Issue #1396** (closed): Write launch markers into the stale and symlink test stubs in one pass
- **Issue #1392** (closed): Capture launcher provisioning calls in the existing test transcript
- **Issue #1408** (closed): Scope the store and revision doubles in two offline mint tests
- **Issue #1389** (closed): Read the documented pin table without copying the Markdown suffix
- **Issue #1429** (closed): Centralize the standard check-count footer in _check.py
- **Issue #1398** (closed): Omit sample hooks from the record-linter self-test seed
- **Issue #1400** (closed): Share subprocess argv construction for the artifact checker self-test
- **Issue #1393** (closed): Share the fleet shard probe trace between collection and snapshot assertions
- **Issue #1422** (closed): Copy lint-only inputs only into fleet stager fixtures that run pin lint
- **Issue #1390** (closed): Use one positive fixture for a synchronized cocotb development pin
- **Issue #1403** (closed): Reuse the inline comment insertion in the EOF fixture
- **Issue #1402** (closed): Scope environment and argv overrides in the no-executable diagnostic test
- **Issue #1405** (closed): Extend the SPICE self-test argv directly from extra
- **Issue #1384** (closed): Use one YoWASP failure run for transcript and xpg_echo coverage
- **Issue #1388** (closed): Remove the last-element assumption from the KLT wiring fixture
- **Issue #1386** (closed): Remove Staged.sentinel_ran and consume launches() in the assertion
- **Issue #1394** (closed): Skip unused mint test directories when the caller supplies TMPDIR
- **Issue #1428** (closed): Simplify the Loom runner’s skipped-suite loop to direct array iteration
- **Issue #1399** (closed): Reuse _head_revision for the DUT driver mint fixture’s pre-mint base
- **Issue #1380** (closed): Skip Git staging in artifact-manifest fixtures without tracked blobs
- **Issue #1374** (closed): Use the checked DEF path in the OpenRCX summary
- **Issue #915** (closed): Remove the unused example_limit override from read_transcript and retain the first five mismatches
- **Issue #1366** (closed): Use the canonical standalone-pin parser to seed the pin-check self-test
- **Issue #784** (closed): Remove the merge-pr-suites CI job: merge-pr.sh has no local fix left, and the test the job was added to run is one of the 21 it skips
- **Issue #1368** (closed): Extract the synthesis flow identity once per shuffled variant
- **Issue #1319** (closed): Re-run item 3 DRC at the pinned klt: the tier report marks the cited run's deck stale
- **Issue #865** (closed): Retire the two one-off reducers of the OpenRCX cross-check (spef-net-compare.py, sta-matrix-report.py) and their self-tests
- **Issue #1292** (closed): Reuse the existing staged-file success run in the discovery fixture
- **Issue #1359** (closed): Handle the fleet stager KLT override before automatic discovery
- **Issue #1353** (closed): Source pin-check fixture locations from check_pins.py
- **Issue #1310** (closed): Collect record field continuations in one pass
- **Issue #1316** (closed): Require the selected PDK in both equivalence liberty staging helpers
- **Issue #1352** (closed): Replace the repo-utils self-test’s private environment overlay with patch.dict
- **Issue #1345** (closed): Read the mutation self-test’s stub request log once per run
- **Issue #777** (closed): Attest README.md, docs/environment.md and ci.yml by presence in T1 item 10: their content hashes forced 33 re-attestations and nothing else reads them
- **Issue #1300** (closed): Bump the klt pin from 0.8.0 to 0.10.x and move item 10 to klt's presence/yaml attestation entries
- **Issue #1317** (closed): Remove single-use pin path aliases from the fleet stager
- **Issue #1313** (closed): Count record-lint diagnostics without retaining printed messages
- **Issue #1293** (closed): Read setup retry fixture pins with the shared pin-block parser
- **Issue #1344** (closed): Fold the committed v3 stale-record case into the v2-to-v3 hash probe
- **Issue #1315** (closed): Scan pin-bump stub transcripts in one awk pass
- **Issue #1294** (closed): Scope the offline mint fixture’s temporary overrides with unittest.mock
- **Issue #1367** (closed): Remove the redundant YoWASP digest re-pin case
- **Issue #1364** (closed): Drop unused SPICE converter instance state
- **Issue #1296** (closed): Keep one KLT duplicate-assignment fixture with the end-of-file case
- **Issue #1360** (closed): Remove manual PATH restoration from _path_standins.py
- **Issue #1324** (closed): Deduplicate PASS/FAIL reporting in test_check_artifact_manifests.py
- **Issue #1335** (closed): Use patch.dict to restore the exhaustive fake-DUT test environment
- **Issue #1363** (closed): Share the CI installer expectations across success and failure tests
- **Issue #1298** (closed): Stop reading the open_pdks pin at the first matching assignment
- **Issue #1311** (closed): Read the setup pin block through one iterator
- **Issue #1318** (closed): Keep the sorted test names in run_widths and remove the single-use test_names helper
- **Issue #1320** (closed): Use the shared equality assertion for empty suite markers
- **Issue #1365** (closed): Drop the unused launch list from test_synth_order_sensitivity.py’s run_cli return value
- **Issue #1287** (closed): Use one whole-tree fallback in the artifact manifest checker
- **Issue #1338** (closed): Share the date-time and hex pattern between the filename and prose regexes
- **Issue #1362** (closed): Remove unused log_warn and YELLOW from Loom runtime capability checker
- **Issue #1290** (closed): Avoid building temporary match lists in the Supersedes bullet check
- **Issue #1295** (closed): Reuse the checked OpenRCX rule path for Tcl and the summary
- **Issue #1309** (closed): Resolve and validate the OpenRCX output directory in one Python process
- **Issue #1328** (closed): Skip eight unused klt launchers in the fleet stager self-test
- **Issue #1288** (closed): Set up the fleet submitter stand-in when the command is checked
- **PR #1341**: Set up the fleet submitter stand-in when the command is checked
- **Issue #1308** (closed): Reuse fail() for unclassified self-tests in the discovery runner
- **PR #1337**: Reuse fail() for unclassified self-tests in the discovery runner
- **Issue #1291** (closed): Share the record-linter test launcher with the nested checkout probes
- **PR #1323**: test: share the record-linter launcher with the nested checkout probes
- **Issue #1314** (closed): Read the pin-check fixture’s setup pins once through the shared parser
- **PR #1327**: Read the pin-check fixture's setup pins once through the shared parser
- **Issue #1297** (closed): Share attestation output checks for explicit KLT and default uvx
- **PR #1329**: test(docs-post-stage): share attestation output checks
- **Issue #1299** (closed): Pass the required CI jobs directly to the installer-wiring check
- **PR #1322**: Pass required CI jobs to wiring_failures as arguments
- **Issue #955** (closed): Remove the unused limit argument from klt_error_message and keep the 600-character stderr fallback
- **PR #1312**: refactor: drop the unused limit argument from klt_error_message
- **Issue #904** (closed): Extend the shared stub installer to seven remaining offline verification fixtures
- **PR #1305**: test(verification): install seven more suites' stubs through write_executable
- **Issue #899** (closed): Check all seven invalid supersedes diagnostics in one record-linter run
- **PR #1306**: test: check all seven invalid supersedes values in one record-linter run
- **Issue #906** (closed): Remove the uncalled --pdk-root option from setup-env.sh: PDK_ROOT already does it and the documented form exits 1
- **PR #1301**: fix(setup-env): show the --pdk-root=/path form in the usage header
- **Issue #905** (closed): Remove the second origin/main fetch from the evidence-records CI job
- **PR #1307**: ci: use checkout's origin/main snapshot in the records job
- **Issue #871** (closed): Remove the live-checkout launcher from the bad mint argument test
- **PR #1303**: test: run bad mint argument cases in throwaway repos
- **Issue #887** (closed): Remove the uncalled --no-regen switch from the gate-level runner and correct its --format usage line
- **PR #1302**: Remove the --no-regen switch from the gate-level runner
- **Issue #950** (closed): Run the exhaustive WIDTH 4 and 5 sweep once in CI instead of twice
- **Issue #931** (closed): Remove the --json second-report option from the synthesis-order sensitivity driver
- **Issue #900** (closed): Remove the unset OPENROAD_PIN_FILE override from the OpenROAD Docker wrapper
- **Issue #851** (closed): Run the pin-check fixture matrix in one Python process
- **Issue #1274** (closed): Have the Python compatibility probe return a verdict directly
- **PR #1289**: Have the Python compatibility probe return a verdict directly
- **Issue #1271** (closed): Name Loom suite-runner marker directories by phase and drop the counter
- **PR #1280**: Name Loom suite-runner marker directories by phase and drop the counter
- **Issue #1262** (closed): Remove the repeated requested-corners column from negative verdict fixtures
- **PR #1281**: Remove the repeated requested-corners column from negative verdict fixtures
- **Issue #1275** (closed): Share the inherited REPO_ROOT failure checks in the discovery fixture
- **PR #1285**: test: share the inherited REPO_ROOT failure checks in the discovery fixture
- **Issue #1273** (closed): Assert argv and cwd together for direct KLT and uvx invocations
- **PR #1282**: test: assert docs-post-stage KLT argv and cwd together
- **Issue #1276** (closed): Share the record linter’s append-only Git failure handler
- **PR #1286**: Share the record linter's append-only Git failure handler
- **Issue #1272** (closed): Use one copy loop for the five pin-check inputs
- **PR #1283**: Share one fixture context manager in test_check_pins
- **Issue #1267** (closed): Pass the fixture checkout explicitly to run_setup_env
- **PR #1279**: test: pass the fixture checkout explicitly to run_setup_env
- **Issue #1263** (closed): Replace the cross-check first-mismatch fixture’s manual environment restoration with patch.dict
- **PR #1284**: test: isolate the first-mismatch fixture with patch.dict
- **Issue #1268** (closed): Share skip reporting and reason extraction in run-loom-suites.sh
- **PR #1278**: Share skip reporting and reason extraction in run-loom-suites.sh
- **Issue #1259** (closed): Remove unused RTL proof directories and keep dotted netlist labels in artifact filenames
- **PR #1269**: fix: remove unused RTL proof directories and keep dotted netlist labels (#1259)
- **Issue #1244** (closed): Let the SPICE converter test helper own its scratch directory
- **PR #1254**: Let the SPICE converter test helper own its scratch directory
- **Issue #1258** (closed): Consolidate three repeated package version checks in the pinned versions table
- **PR #1264**: Consolidate the three package version checks in check_pins
- **Issue #1261** (closed): Remove the cut pipelines from the YoWASP setup identity check
- **PR #1265**: Remove the cut pipelines from the YoWASP setup identity check
- **Issue #1239** (closed): Replace the docs post-stage fixture’s KLT path argument with a stub toggle
- **PR #1256**: Replace the docs post-stage fixture's KLT path argument with a stub toggle
- **Issue #1233** (closed): Group stub Yosys scripts by header in one transcript scan
- **PR #1247**: Group stub Yosys scripts by header in one transcript scan
- **Issue #1260** (closed): Install one Git shim for the self-test runner’s two fault cases
- **PR #1266**: test: install one git shim for the self-test runner's two fault cases
- **Issue #1240** (closed): Filter duplicate shared pins once in check_pins.check
- **PR #1252**: Filter duplicate shared pins once in check_pins.check
- **Issue #1242** (closed): Use one YoWASP wheel requirement for setup and retry
- **PR #1249**: Use one YoWASP wheel requirement for setup and retry
- **Issue #1241** (closed): Resolve the merge-queue SHA once in test_check_records.py
- **PR #1251**: Resolve the merge-queue SHA once in test_check_records.py
- **Issue #1238** (closed): Pass the artifact-manifest fixture identity directly to Git commits
- **PR #1257**: Pass the artifact-manifest fixture identity directly to Git commits
- **Issue #1245** (closed): Reuse the committed request bytes in the fleet shard self-test
- **PR #1255**: Reuse the committed request bytes in the fleet shard self-test
- **Issue #1243** (closed): Skip default root discovery when the pin and manifest checkers receive --repo-root
- **PR #1253**: Skip default root discovery when the checkers receive --repo-root
- **Issue #1234** (closed): Share the docs hook test's assertions for worktree and index mismatches
- **PR #1250**: Share the docs hook test's assertions for worktree and index mismatches
- **Issue #1231** (closed): Reuse _minted for record and manifest discovery in cross-check mint self-tests
- **PR #1246**: Reuse _minted for output discovery in cross-check mint self-tests
- **Issue #1237** (closed): Drop three redundant rev-parse calls from the taken-ID regression
- **PR #1248**: test: drop three redundant rev-parse calls from the taken-ID regression
- **Issue #1219** (closed): Reuse the two fixture manifest paths in the Loom suite-runner self-test
- **PR #1228**: test: reuse the two fixture manifest paths in the suite-runner self-test
- **Issue #1217** (closed): Stage the RTL liberty directly without a synthetic equivalence request
- **PR #1225**: Stage the RTL liberty directly without a synthetic equivalence request
- **Issue #1215** (closed): Read the pip transcript once per setup retry case
- **PR #1226**: test: read the pip transcript once per setup retry case
- **Issue #1203** (closed): Pass STUB_STAGE_FILES input into fleet collection assertions
- **PR #1214**: Reuse the staged-file mapping in fleet collection assertions
- **Issue #1224** (closed): Share the no-record and no-manifest assertions across seven offline mint cases
- **PR #1235**: test: share the no-record and no-manifest assertions across offline mint cases
- **Issue #1218** (closed): Share decoded Docker, KLT, and tripwire logs with OpenRCX failure messages
- **PR #1229**: Share decoded stub logs with OpenRCX self-test failure messages
- **Issue #1221** (closed): Return the validated fleet shard slices directly
- **PR #1227**: refactor: return the validated fleet shard slices directly
- **PR #1222**: Stage each synthetic PDK tree once in the gate-level shell self-test
- **Issue #1199** (closed): Stage each synthetic PDK tree once in the gate-level shell self-test
- **PR #1216**: refactor: keep signoff report status handling local to the klt command
- **PR #1212**: Reuse the partial-copy shard run for reversed-subset checks
- **PR #1213**: Set mutation vector counts once per leg and remove _leg_cases
- **PR #1208**: test: read klt_ver from the fixture in two diagnostic callbacks
- **PR #1211**: Drop the unused empty-text branch in the pin-check fixture appender
- **PR #1207**: Resolve host Yosys once before printing its location
- **PR #1209**: test: reuse test-b.sh for the prefixed manifest's missing-reason assertion
- **PR #1210**: Pass the design-env test helper and function as Bash arguments
- **PR #1197**: Drop the basepoint branch from two-commit fixtures
- **PR #1181**: Use one pip retry stub with a per-run failure selector
- **PR #1183**: Centralize Bash %q formatting of failed setup commands in setup-env.sh
- **PR #1164**: test: exercise the docs hook's inventory trigger in the uvx override case
- **PR #1195**: Read each docs post-stage fixture envelope once per assertion
- **PR #1193**: Reuse capture_main in the gate-level self-test and drop its sys.argv override
- **PR #1174**: test: return 7 directly from the self-test simulator stub
- **PR #1194**: Reuse the saved manifest bytes in the artifact-store self-test
- **PR #1192**: Use one fresh KLT invocation record in each helper self-test
- **PR #1191**: test: reuse the baseline command in the fleet stager's submit controls
- **PR #1163**: Name the four self-test fixture repositories explicitly and drop SANDBOX_SEQ
- **PR #1170**: Use Bash to match Loom suite names against the loaded manifests
- **PR #1168**: test: share the _scratch helper across the cross-check suites
- **PR #1184**: Reuse the shared check reporter in the SPEF and STA matrix self-tests
- **PR #1172**: fix(docs-post-stage): need scratch only when a uv directory uses it
- **PR #1169**: Centralize the argument-count check in run-loom-suites.sh
- **PR #1180**: Resolve the design-env KLT PATH fallback with one lookup
- **PR #1173**: Use one metadata lookup per artifact collision candidate
- **PR #1171**: Use streaming file digests for OpenRCX summary inputs
- **PR #1166**: test: read the retained build root once per assertion
- **PR #1167**: Derive and quote execution markers in the Loom suite-runner self-test
- **PR #1165**: test: build each brute-force domain once in the exhaustive self-test
- **PR #1146**: Generate the gate-level PDK reply fixtures in one Python invocation
- **PR #1142**: test: count transcript reads in the existing all-killed mutation self-test
- **PR #1153**: test: snapshot OpenRCX fixture input digests before the override runs
- **PR #1150**: Delegate fleet stager self-test reporting to shared check(), keeping its counter
- **PR #1130**: test: reuse successful fleet stager runs for the five quoted paths
- **PR #1147**: Write one JSONL row per stub uvx invocation
- **PR #1152**: Reuse the bare SHA-256 helper in the OpenRCX self-test
- **PR #1151**: Reuse write_executable for the mutation self-test's two tool stubs
- **PR #1143**: test: inline broken-pin fixture setup and expected diagnostics
- **PR #1141**: Check live Loom suite logs with the existing mid-list failure fixture
- **PR #1115**: test: reuse the all-pass cross-check run as the complete-transcript control
- **Issue #1200** (closed): Keep signoff report status handling local to the klt command
- **Issue #1206** (closed): Reuse the partial-copy shard run for reversed-subset checks
- **Issue #1187** (closed): Set mutation vector counts once per leg and remove _leg_cases
- **Issue #1205** (closed): Remove the duplicate klt_ver argument from two diagnostic callbacks
- **Issue #1196** (closed): Drop the unused empty-text branch in the pin-check fixture appender
- **Issue #1204** (closed): Resolve host Yosys once before printing its location
- **Issue #1201** (closed): Reuse test-b.sh for the prefixed manifest's missing-reason assertion
- **Issue #1202** (closed): Pass the design-env test helper and function as Bash arguments
- **Issue #1188** (closed): Drop the basepoint branch from two-commit fixtures
- **Issue #1175** (closed): Use one pip retry stub with a per-run failure selector
- **Issue #1177** (closed): Centralize Bash %q formatting of failed setup commands in setup-env.sh
- **Issue #1154** (closed): Exercise the docs hook’s inventory trigger in the uvx override case
- **Issue #1189** (closed): Read each docs post-stage fixture envelope once per assertion
- **Issue #1190** (closed): Reuse capture_main in the gate-level self-test and drop its sys.argv override
- **Issue #1156** (closed): Return 7 directly from the self-test simulator stub
- **Issue #1182** (closed): Reuse the saved manifest bytes in the artifact-store self-test
- **Issue #1185** (closed): Use one fresh KLT invocation record in each helper self-test
- **Issue #1186** (closed): Reuse the baseline command in the fleet stager’s hand-written submit controls
- **Issue #1148** (closed): Name the four self-test fixture repositories explicitly and drop SANDBOX_SEQ
- **Issue #1155** (closed): Use Bash to match Loom suite names against the loaded manifests
- **Issue #1149** (closed): Consolidate eight TMPDIR mkdir pairs in test_cross_check_fail.py using the exhaustive suite’s _scratch
- **Issue #1176** (closed): Reuse the shared check reporter in the SPEF and STA matrix self-tests
- **Issue #1161** (closed): Remove the unused TMPDIR dependency when the uv tool path and default cache are usable
- **Issue #1162** (closed): Centralize the eight repeated argument counts in the Loom suite runner
- **Issue #1179** (closed): Resolve the design-env KLT PATH fallback with one lookup
- **Issue #1159** (closed): Use one metadata lookup per artifact collision candidate
- **Issue #1160** (closed): Use streaming file digests for OpenRCX summary inputs
- **Issue #1158** (closed): Read the retained artifact location once for zero cases and malformed klt verdicts
- **Issue #1157** (closed): Derive and quote execution markers in the Loom suite-runner self-test
- **Issue #1145** (closed): Build each brute-force domain once for the exhaustive self-test
- **Issue #1134** (closed): Generate the gate-level PDK reply fixtures in one Python invocation
- **Issue #1127** (closed): Count transcript reads in the existing all-killed mutation self-test
- **Issue #1140** (closed): Snapshot OpenRCX fixture input digests before the five override runs
- **Issue #1137** (closed): Delegate fleet stager self-test reporting to shared check while keeping its counter
- **Issue #1125** (closed): Reuse successful fleet stager runs for the five quoted paths
- **Issue #1139** (closed): Write one JSONL row per stub uvx invocation
- **Issue #1132** (closed): Reuse the bare SHA-256 helper in the OpenRCX self-test
- **Issue #1135** (closed): Reuse write_executable for the mutation self-test’s two tool stubs
- **Issue #1136** (closed): Inline broken-pin fixture setup and expected diagnostics in the design-env self-test
- **Issue #1138** (closed): Check live Loom suite logs with the existing mid-list failure fixture
- **Issue #1105** (closed): Reuse the all-pass cross-check run as the complete-transcript control
- **PR #1123**: Check relative REPO_ROOT in the discovery runner happy-path fixture
- **PR #1131**: test: share the outside-worktree probe for lazy import, lenient lookup, and missing attributes
- **PR #1128**: test: use the outside-directory verdict for the vendored record checker
- **PR #1118**: test: reuse the successful extraction as the OpenRCX malformed-reply preservation fixture
- **PR #1122**: test: reuse one committed checkout seed in the offline mint self-test
- **PR #1116**: test: exercise escaped exclusion prefix in the shared C2 run
- **PR #1119**: test: reuse the offline mint launcher for repeated --supersedes, keeping the PATH decoy
- **PR #1120**: test: generate offline mint transcripts once per supersedes and record-ID test
- **PR #1117**: Run the fleet snapshot write-failure self-test directly
- **PR #1121**: test: drop two missing-assignment cases that leave identical pin files
- **PR #1114**: test: reuse the staged failure fixture for the discovery syntax-error check
- **PR #1112**: test: restore only the two patched globals in the RTL-equivalence self-test
- **PR #1089**: test: share one design-env runner list between missing-design and missing-helper checks
- **PR #1100**: test(design-env): run the signoff pin-bump check in the shared KLT fixture
- **PR #1099**: test(loom-suites): write runner fixtures as plain Bash input
- **PR #1101**: Create the gate-level Icarus and PDK stand-ins alongside the pinned klt binary
- **PR #1103**: test(cross-check-mint): use the runner's testbench and DUT driver defaults in the offline fixture
- **PR #1098**: test(docs-post-stage): install the klt and uvx stubs once
- **PR #1088**: Parse Loom suite manifests in one awk pass per file
- **PR #1090**: test: check writable-home uvx paths in the pinned-release self-test
- **PR #1091**: test(docs-post-stage): build the host-tool allowlist directory once
- **PR #1086**: Stage the missing pin helper once for all four shell consumers
- **PR #1087**: Stage the discovery fixture before creating its untracked test
- **PR #1085**: Remove unset STUB_SLEEP setting from RTL-equivalence self-test stub
- **PR #1074**: test: reuse the default equivalence runs for permissive off-pin checks
- **PR #1073**: test: set up each broken pin once for all its shell consumers
- **PR #1067**: Require the klt executable in store_files()
- **PR #1075**: test: restore the resolver probe's environment through _env
- **PR #1070**: test: reuse the independent file digest helper in the mint self-test
- **PR #1044**: Share the artifact-store self-test assertion for failed writes
- **PR #1069**: test: reuse one committed checkout seed in the docs post-stage self-test
- **PR #1068**: test: drop the unused widget DEF and venv restore from design-env fixture
- **PR #1057**: Remove the redundant chmod on the openroad wrapper link in setup-env.sh
- **PR #1061**: ci: stream Loom regression suite logs instead of buffering them
- **PR #1059**: test: check mutant rationale and equivalence once, via table_problems
- **PR #1060**: test: reuse observed values in five mint self-test assertions
- **PR #1058**: test: check all file-digest formats in one self-test fixture
- **PR #1056**: test: reuse the first-run transcript snapshot in the exhaustive self-test
- **PR #1053**: Remove the redundant bullet match from record continuation scanning
- **PR #1050**: test: remove unused initial marker directory from suite-runner self-test
- **PR #1045**: test: use the exact retry fixture as the setup-env pin baseline
- **PR #1043**: Reuse the populated discovery fixture for the self-test root lookup checks
- **PR #1042**: test: assert the unclassified discovery transcript once
- **PR #1041**: test: exercise the real run_width default in the first-mismatch self-test
- **PR #1035**: test: reuse the default wrapper probes in the OpenRCX self-test
- **PR #1037**: Check each successful fleet shard verdict once in the offline self-test
- **PR #1034**: test: share the executable preflight across both runner self-tests
- **PR #1033**: Read each stub log once per docs post-stage self-test case
- **PR #1030**: test: reuse record-linter fixture helpers for the seed and claim edit
- **PR #1028**: test: assert each discovery launch line precedes its child output
- **PR #1008**: Share the offline mint CLI launcher with the taken-record-ID test
- **PR #1021**: test: rewrite the staged middle script for the SIGTERM check
- **PR #1023**: Reuse the PDK fetch arguments in the Ciel retry command
- **PR #1020**: test: parse the fleet stager once for checksum, resolver and PDK wiring assertions
- **PR #1014**: refactor: derive the Loom suite count from matched and skipped suites
- **PR #1006**: Drop the duplicate artifact-manifest seed write
- **PR #1009**: Remove the unused sudo stub and copy only python3 into the pip retry fixture
- **PR #1016**: Remove the uncalled --quiet flag from spice_to_verilog.py
- **PR #1012**: test: reuse the stubbed signoff launcher in the version-pin tests
- **PR #1010**: Read the run_equiv stub log once per group of checks
- **PR #1011**: test: capture the unprefixed classification run once for phases C-G
- **PR #1013**: test: set run_equiv.HERE directly to self.req_dir
- **PR #1007**: Check the records directory once per lint run
- **PR #989**: Use one fixture runner in the docs post-stage self-test
- **PR #990**: flow: read each SPEF once when building the OpenRCX summary
- **PR #978**: test: drop the unused tol argument from the SPEF self-test's approx helper
- **PR #1002**: test: replace _mut_script and _mut_doc with _mut_file (#981)
- **PR #991**: test: reuse the seeded repo in the record linter's auxiliary checks
- **PR #997**: test: assert child cwd and PWD on the relative REPO_ROOT launch
- **PR #983**: test: batch the installer wiring controls in one workflow fixture
- **PR #977**: test: check newly tracked self-tests in the empty-index fixture
- **PR #984**: Simplify the self-test classifier's binary read with Path.read_bytes()
- **PR #979**: test: let write_executable create the stub directories in the cross-check self-tests
- **PR #963**: Record trial place-and-route settings against the slow-corner periods (#927)
- **PR #980**: test: drop unused liberty override from the caller-request fixture
- **PR #975**: test: run the prefixed Loom fixture once for matching and reason checks
- **PR #976**: test: make run_base_case always write the valid artifact manifest
- **PR #974**: test: use one Python stub for CI installer success and pip failure
- **Issue #1110** (closed): Check relative REPO_ROOT in the discovery runner happy-path fixture
- **Issue #1126** (closed): Share the outside-worktree probe for lazy import, lenient lookup, and missing attributes
- **Issue #1124** (closed): Use the outside-directory verdict for the vendored record checker
- **Issue #1107** (closed): Reuse the successful extraction as the artifact-preservation fixture for malformed OpenRCX replies
- **Issue #1082** (closed): Reuse one committed checkout seed in the offline mint self-test
- **Issue #1106** (closed): Test escaped exclusion prefixes with the C2 transcript
- **Issue #1108** (closed): Reuse the offline mint launcher for repeated --supersedes while keeping the PATH decoy
- **Issue #1113** (closed): Generate the offline mint transcripts once per supersedes and record-ID test
- **Issue #1109** (closed): Run the fleet snapshot write-failure self-test directly
- **Issue #1102** (closed): Drop two missing-assignment cases that leave identical pin files
- **Issue #1104** (closed): Reuse the staged failure fixture for the Python discovery syntax-error check
- **Issue #1079** (closed): Restore only the two patched globals in the RTL-equivalence self-test
- **Issue #1076** (closed): Use one design-env runner list for the missing-design and missing-helper checks
- **Issue #1093** (closed): Run the signoff pin-bump check in the shared KLT fixture
- **Issue #1095** (closed): Write Loom suite-runner fixtures as plain Bash input
- **Issue #1097** (closed): Create the gate-level Icarus and PDK stand-ins alongside the pinned klt binary
- **Issue #1094** (closed): Use the runner’s testbench and DUT driver defaults in the offline mint fixture
- **Issue #1096** (closed): Install the docs post-stage self-test stubs once
- **Issue #1083** (closed): Parse Loom suite manifests in one awk pass per file
- **Issue #1081** (closed): Check the writable-home uvx paths in the existing pinned-release self-test
- **Issue #1078** (closed): Build the docs post-stage self-test tool allowlist once
- **Issue #1084** (closed): Stage the missing pin helper once for all four shell consumers
- **Issue #1080** (closed): Stage the discovery fixture before creating its untracked test
- **Issue #1077** (closed): Remove the unset STUB_SLEEP setting from the RTL-equivalence self-test's stub Yosys
- **Issue #1071** (closed): Reuse the default equivalence self-test runs for permissive off-pin checks
- **Issue #1063** (closed): Set up each broken pin once for all its shell consumers
- **Issue #1066** (closed): Require the resolved klt executable in store_files() and drop its unused PATH default
- **Issue #1072** (closed): Use _env to restore PATH and KLT after each resolver probe
- **Issue #1064** (closed): Reuse the independent file digest helper in the mint self-test
- **Issue #1031** (closed): Share the artifact-store self-test assertion for failed writes
- **Issue #1065** (closed): Reuse one committed checkout seed in the docs post-stage self-test
- **Issue #1062** (closed): Drop the unused widget DEF and venv restore from the design-env fixture
- **Issue #1052** (closed): Remove the redundant chmod on the openroad wrapper link in setup-env.sh
- **Issue #1046** (closed): Stream Loom regression suite logs and drop the per-suite transcript buffer
- **Issue #1049** (closed): Use table_problems once for rationale and equivalence checks in the mutation self-test
- **Issue #1054** (closed): Reuse the observed values in five mint self-test assertions
- **Issue #1051** (closed): Check all file-digest formats in one self-test fixture
- **Issue #1055** (closed): Keep the fake-DUT output snapshot for JSON row and byte comparisons
- **Issue #1047** (closed): Remove the redundant bullet match from record continuation scanning
- **Issue #1048** (closed): Remove the unused initial marker directory from the Loom suite-runner self-test
- **Issue #1038** (closed): Use the exact retry fixture as the setup-env pin baseline
- **Issue #1039** (closed): Reuse the populated discovery fixture for the self-test root lookup checks
- **Issue #1032** (closed): Assert the unclassified discovery transcript once
- **Issue #1029** (closed): Exercise the real run_width default in the first-mismatch self-test
- **Issue #1025** (closed): Reuse the default wrapper probes in the OpenRCX self-test
- **Issue #1024** (closed): Check each successful fleet shard verdict once in the offline self-test
- **Issue #1019** (closed): Share the executable preflight across both runner self-tests
- **Issue #1027** (closed): Read each stub log once per docs post-stage self-test case
- **Issue #1022** (closed): Reuse the record-linter fixture helpers for the seed and committed claim edit
- **Issue #1026** (closed): Assert each discovery launch line precedes its child output
- **Issue #996** (closed): Share the offline mint CLI launcher with the taken-record-ID test
- **Issue #999** (closed): Rewrite the staged middle script for the SIGTERM check
- **Issue #1017** (closed): Reuse the PDK fetch arguments in the Ciel retry command
- **Issue #998** (closed): Parse the fleet stager once for checksum, resolver and PDK wiring assertions
- **Issue #1003** (closed): Derive the Loom suite count from matched and skipped suites
- **Issue #992** (closed): Drop the duplicate artifact-manifest seed write
- **Issue #1004** (closed): Remove the unused sudo stub and copy only python3 into the pip retry fixture
- **Issue #993** (closed): Remove the uncalled --quiet flag from spice_to_verilog.py
- **Issue #994** (closed): Reuse the stubbed signoff launcher in the version-pin tests
- **Issue #1005** (closed): Read the run_equiv stub log once per group of checks
- **Issue #995** (closed): Capture the unprefixed classification transcript once for phases C through G
- **Issue #1001** (closed): Set run_equiv.HERE directly to self.req_dir in test_run_equiv.py
- **Issue #1000** (closed): Check the records directory once per lint run
- **Issue #982** (closed): Use one fixture runner in the docs post-stage self-test
- **Issue #987** (closed): Read each SPEF once when building the OpenRCX summary
- **Issue #973** (closed): Drop the unused tol argument from the SPEF self-test’s approx helper
- **Issue #981** (closed): Replace _mut_script and _mut_doc with _mut_file in test_check_pins.py
- **Issue #986** (closed): Reuse the seeded Git repository in test_check_records.py’s three auxiliary checks
- **Issue #988** (closed): Use the relative REPO_ROOT launch to verify child cwd and PWD
- **Issue #962** (closed): Batch the installer wiring controls in one workflow fixture
- **Issue #970** (closed): Use the empty-index fixture to test newly tracked self-tests
- **Issue #966** (closed): Simplify the self-test classifier’s binary read with Path.read_bytes()
- **Issue #960** (closed): Let write_executable create the stub directories in the cross-check self-tests
- **Issue #927** (closed): Try new place-and-route settings against the slow-corner periods and record what closes
- **Issue #967** (closed): Drop the unused liberty override from the caller-request self-test fixture
- **Issue #968** (closed): Run the prefixed Loom fixture once for matching and reason checks
- **Issue #972** (closed): Make run_base_case always write the valid artifact manifest
- **Issue #965** (closed): Use one Python stub for CI installer success and pip failure

### 2026-12-29

- **PR #964**: test: remove the empty case_valid callback from the record-linter self-test
- **PR #961**: test: share the final results and exit check across the two runner self-tests
- **PR #958**: Forward package and pin path directly in pin_env_ci_install
- **PR #954**: test: drop unused callback arguments in the docs post-stage self-test
- **PR #952**: Simplify self-test discovery: merge main and syntax into one run result
- **PR #951**: test: create the design-env klt stubs at their lookup paths
- **PR #947**: test: share the independent SHA-256 expectation between the equivalence suites
- **PR #946**: refactor: inline single-use report_hash wrapper
- **PR #945**: test: pass self-tests when TMPDIR is a symlink
- **PR #942**: Remove ten redundant import-path insertions from the repository-utility self-test
- **PR #940**: test: inline the single widget sandbox setup in test-design-env.sh
- **PR #936**: test: share the setup run between pip transcript and retry assertions
- **PR #934**: chore(loom): resync installed Loom to v0.20.203
- **PR #935**: Share the two-executable cross-check stub fixture across both self-tests
- **PR #930**: verification: remove the unused path override from load_mutants
- **PR #929**: docs: Guide document maintenance update
- **PR #926**: test(scripts): share the clean-shell pin check in the design env suite
- **PR #923**: test(scripts): stop checking the archived run-corner-sweep.sh defaults
- **PR #922**: fix(verification): drive bench inputs on the falling edge so SDF replays with cell delays pass
- **PR #920**: chore(loom): resync installed Loom to v0.20.200
- **Issue #959** (closed): Remove the empty case_valid callback from the record-linter self-test
- **Issue #957** (closed): Share the final results and exit check across the two runner self-tests
- **Issue #956** (closed): Forward package and pin path directly in pin_env_ci_install
- **Issue #953** (closed): Drop unused callback arguments in the docs post-stage self-test
- **Issue #949** (closed): Simplify self-test discovery by merging main and syntax into one run result
- **Issue #948** (closed): Create the design-env klt stubs directly at their lookup paths
- **Issue #943** (closed): Share the independent SHA-256 expectation in the two equivalence self-tests
- **Issue #944** (closed): Inline the single-use report_hash wrapper in gen_characterization_envelope.py
- **Issue #941** (closed): Self-tests test_run_equiv, test_run_rtl_equiv and test_synth_order_sensitivity fail when TMPDIR is a symlink
- **Issue #938** (closed): Remove ten redundant import-path insertions from the repository-utility self-test
- **Issue #937** (closed): Inline the single widget sandbox setup in test-design-env.sh
- **Issue #933** (closed): Share the setup run between pip transcript and retry assertions
- **Issue #932** (closed): Share the existing two-executable cross-check stub fixture across both self-tests
- **Issue #928** (closed): Remove the unused path override from the interface mutant loader
- **Issue #925** (closed): Share the clean-shell pin checks in the design environment suite
- **Issue #794** (closed): Stop running the archived run-corner-sweep.sh in CI: drop its three end-to-end checks from test-design-env.sh
- **Issue #921** (closed): Benches drive inputs on the rising clock edge, so gate-level runs with cell delays fail

### 2026-12-28

- **PR #919**: chore(loom): resync installed Loom to v0.20.199
- **PR #918**: run_equiv: add --work-dir so a run can leave the checkout untouched; tighten the negative control
- **PR #914**: chore(loom): resync installed Loom to v0.20.196
- **Issue #917** (closed): run_equiv.py: let the caller choose where staged inputs go, so a run can leave the checkout untouched

### 2026-12-27

- **PR #913**: refactor(scripts): share the Bash assertion helpers across both runner self-tests
- **PR #908**: chore(loom): resync installed Loom to v0.20.192
- **PR #911**: test(verification): share the in-process CLI capture in the two equivalence self-tests
- **Issue #912** (closed): Share the five Bash assertion helpers across both runner self-tests
- **Issue #910** (closed): Share the in-process CLI capture logic in the two equivalence self-tests

### 2026-12-26

- **PR #903**: test(verification): share one check() helper across the thirteen self-tests that copy it
- **PR #902**: test(scripts): make the failed git ls-files fixture list a path before failing
- **PR #901**: test(verification): keep the cross-check CLI launchers' build roots out of the caller's $TMPDIR
- **PR #896**: verification: remove the uncalled --skip-default and --mutant-width switches from interface_check
- **PR #893**: refactor(verification): drop the unused CROSS_CHECK_KEEP_BUILD switch from the cross-check runner
- **PR #892**: fix(scripts): run every setup pip command through the venv's Python
- **PR #890**: refactor(scripts): tally CI installer calls per job inside the workflow reader's awk
- **PR #882**: test(scripts): share the broken-pin failure matrix with the signoff check
- **PR #889**: test(verification): share one executable-stub writer across the offline self-tests
- **PR #886**: refactor(verification): build the artifact collision sets as each manifest passes validation
- **PR #883**: test(verification): read the docs hook self-test's pin with the shared pin parser
- **PR #869**: flow: remove run-sta-corner-sweep.sh for the direct klt sta command
- **PR #877**: fix(gate-level): decode the klt pdk find reply once and stop on an incomplete one
- **PR #876**: test(scripts): check each CI installer's exit and exact transcript together
- **PR #875**: test(scripts): fold the import, guard and path variants into two existing discovery fixtures
- **PR #867**: flow: record in the OpenRCX summary the image reference the wrapper gave Docker
- **PR #872**: test(verification): generate the valid manifest once in the artifact-store rejection self-test
- **PR #862**: test(verification): build the record-linter self-test fixture once and copy it per case
- **PR #863**: chore(scripts): remove the OpenROAD toolchain smoke test
- **PR #864**: verification: drop the cross-check runner's duplicate no-verdict legs from its self-test
- **PR #866**: verification: remove the antenna report summarizer and its self-test
- **PR #854**: test(scripts): batch the unclassified-file cases into one self-test sandbox
- **PR #859**: flow: read each SPEF once so its digest and size describe the parsed bytes
- **PR #858**: refactor(scripts): share the pinned CI pip install step across both installers
- **PR #855**: chore(loom): resync installed Loom to v0.20.187
- **Issue #895** (closed): Share one check() helper across the thirteen verification self-tests that copy it
- **Issue #898** (closed): Reuse the empty-index sandbox to test a failed Git listing that returns paths
- **Issue #897** (closed): test_cross_check_mint.py leaves a kept-evidence build root in the ambient $TMPDIR on every run
- **Issue #888** (closed): Remove the uncalled --skip-default and --mutant-width switches from the interface-contract runner
- **Issue #891** (closed): Remove the unused CROSS_CHECK_KEEP_BUILD environment switch from the cross-check runner
- **Issue #884** (closed): Use the virtualenv’s Python for every setup pip command
- **Issue #879** (closed): Tally workflow command matches in awk
- **Issue #878** (closed): Share the broken-pin fixture matrix with the signoff check
- **Issue #885** (closed): Share the executable stub writer across the offline verification tests
- **Issue #881** (closed): Build the artifact collision sets as each manifest passes validation
- **Issue #880** (closed): Reuse the canonical KLT pin parser in the docs hook self-test
- **Issue #824** (closed): Remove flow/run-sta-corner-sweep.sh: document the single klt sta command it wraps
- **Issue #870** (closed): Decode the gate-level PDK reply once and stop on an incomplete response
- **Issue #874** (closed): Check each CI installer exit and exact transcript together in test-design-env.sh
- **Issue #873** (closed): Fold classification and path variants into two existing discovery fixtures
- **Issue #837** (closed): Remove OpenRCX’s parser for the Docker wrapper’s image defaults
- **Issue #868** (closed): Generate the valid manifest once in the artifact-store rejection self-test
- **Issue #861** (closed): Initialize the record-linter test matrix base history once
- **Issue #799** (closed): Remove the OpenROAD toolchain smoke test: nothing runs it and real place-and-route has since covered its purpose
- **Issue #804** (closed): Trim the four no-verdict legs from the cross-check runner's self-test once #770 lands: the shared klt helper's own case already checks them
- **Issue #801** (closed): Remove the antenna report summarizer and its self-test: they served one recorded run and refuse a newer klt's report format
- **Issue #836** (closed): Retire the one-off out-of-domain mismatch harness: decision record 0001 already holds its result
- **Issue #832** (closed): Use KltInvocationError directly in both interface regression paths and retire NoVerdict
- **Issue #853** (closed): Batch unclassified-file cases in the self-test discovery suite
- **Issue #857** (closed): Read each SPEF once so comparison metadata matches the parsed bytes
- **Issue #856** (closed): Share the pinned pip install step across both CI installers
- **PR #850**: test(scripts): share the pin-bump case and restore each bumped pin after it
- **PR #848**: refactor: normalize each evidence record's supersedes once per lint run
- **PR #846**: flow: remove report-power.tcl, superseded by the klt sta power estimate
- **PR #844**: verification: reuse run_width's first mismatch instead of rereading each failing mutant transcript
- **PR #845**: self-tests: skip the unused Git top-level lookup when REPO_ROOT is absent
- **PR #841**: refactor(verification): reuse the manifest entries the artifact check decoded
- **PR #838**: chore(loom): resync installed Loom to v0.20.186
- **PR #827**: feat: estimate routed power from gate-level switching activity
- **PR #835**: refactor(pins): share the pin-table check for setup and standalone pins
- **PR #831**: self-tests: run the discovery loop in one Python process (#829)
- **PR #826**: fix: restore upstream Loom guard for checkout writes and scratch cleanup
- **Issue #849** (closed): Share the pin-bump test and restore each fixture pin before the next case
- **Issue #847** (closed): Normalize each evidence record’s supersedes field once
- **Issue #843** (closed): Remove flow/report-power.tcl: the klt sta power estimate replaced it
- **Issue #840** (closed): Reuse the first mismatch from run_width instead of rereading each failing mutant transcript
- **Issue #842** (closed): Skip the unused Git top-level lookup when REPO_ROOT is absent in the self-test runner
- **Issue #839** (closed): Reuse parsed artifact manifest entries after validation
- **Issue #798** (closed): Estimate block power from gate-level switching activity with the post-route SPEF annotated
- **Issue #833** (closed): Share the pin-table check for setup and standalone pins
- **Issue #829** (closed): Run verification self-test discovery in one Python process
- **Issue #763** (closed): Retire the guard-destructive-generic.sh fork: it lacks an upstream write-confinement fix and denies the documented scratch cleanup

### 2026-12-25

- **PR #825**: sta: cross-check the extracted SPEF with OpenRCX at min, nom and max RC and re-time the 18 corners
- **PR #823**: drc: run the floating-metal group of the native deck and measure the areaid:ce rules
- **PR #822**: chore(loom): resync installed Loom to v0.20.184
- **Issue #796** (closed): Cross-check the extracted SPEF with OpenRCX at min, nom and max RC and re-time the 18 corners
- **Issue #797** (closed): Run the floating-metal group of the PDK's native DRC deck and measure the areaid:ce rules it skipped
- **PR #819**: Let the equivalence runners take a netlist and liberty other than the committed sky130 ones
- **Issue #817** (closed): Let the equivalence runners take a netlist and liberty other than the committed sky130 ones
- **PR #814**: signoff: drop six tooling self-tests from the T1 item 9 inventory
- **Issue #770** (closed): Drop six tooling self-tests from the T1 item 9 inventory: they forced 24 of 44 envelope re-attestations and the attestation never runs them
- **PR #812**: test: produce the mint fixture's summaries with run_width()
- **Issue #778** (closed): Generate the mint test summaries with run_width and retire the AST key check
- **PR #807**: verification: let Bash read the fleet stager's submit command against a stand-in submitter
- **PR #805**: docs: make spec/decision-records/ its own index; drop the per-record rows from spec/README.md
- **Issue #781** (closed): Check the fleet stager's submit command by letting Bash read it against a recorder stand-in: the test's own shell reader took 16 review rounds and passes five argument regressions
- **Issue #776** (closed): Make spec/decision-records/ its own index: the row per record in spec/README.md mirrors each header and was the sole conflict in 6 merges
- **PR #802**: docs: disclose the extracted-SPEF setup misses in README, roadmap and item 8 report
- **Issue #795** (closed): README, roadmap and characterization report omit that eight corners miss setup with the extracted SPEF

### 2026-12-24

- **PR #792**: drc: run the PDK's own sky130 decks on the committed GDS and record it
- **Issue #790** (closed): Run the PDK's own sky130 DRC and density decks on the committed GDS and record the result
- **PR #789**: chore(loom): resync installed Loom to v0.20.176
- **PR #780**: chore: retire guard-loom-workflow.sh fork, adopt upstream hook
- **PR #725**: chore(ci): replace stale workflow comment copies with pointers
- **Issue #744** (closed): Retire the guard-loom-workflow.sh fork: it has drifted from upstream and leaves 'workspace set-weight' unguarded
- **Issue #715** (closed): Replace stale CI workflow summaries with pointers to the verification guide and suite runner
- **PR #767**: chore: retire worktree-recovery suite pin, restore upstream copy
- **Issue #766** (closed): Retire the test-worktree-unclaimed-recovery.sh pin: its retire condition is met upstream and the pinned copy no longer runs the documented check

### 2026-12-23

- **PR #756**: Bump Repo Skills 0.29.20 -> 0.29.29

### 2026-12-22

- **Issue #782** (closed): ci.yml guard-hooks comment is off by one after the guard-loom-workflow.sh pin retirement
- **PR #774**: test: discover mint self-test cases from their test_* functions
- **Issue #773** (closed): Drop the numbered case list from test_cross_check_mint.py's module docstring: it repeats the per-test docstrings and conflicted in 11 of the file's 13 conflicted merges
- **PR #772**: docs: point the item 5 timing disclosure at the signoff claim
- **PR #769**: docs: shrink signoff-claim friction entries to a status list
- **PR #765**: fix: share one klt pdk find decode across three scripts
- **PR #762**: docs: shrink eight verification README bullets to role and pointer
- **PR #758**: chore(loom): resync installed Loom to v0.20.165
- **Issue #771** (closed): Shrink the item 5 timing disclosure in verification/signoff/README.md to pointer form: three timing records reached only docs/signoff-claim.md
- **Issue #768** (closed): Shrink "Friction filed upstream" in docs/signoff-claim.md to a status list: it reports a fixed deck approximation as current and points at three removed passages
- **Issue #764** (closed): Share the klt pdk find decode across three scripts: a missing PDK is reported three ways, one of them a traceback
- **Issue #760** (closed): Shrink eight verification/README.md "Contents" bullets to pointers: two are stale and the rest restate docstrings in part
- **PR #757**: fix: validate a stored manifest with the CI checker before writing it
- **PR #754**: refactor: share klt functional-verification decoding across runners
- **Issue #755** (closed): Reuse the CI manifest validator before publishing a minted artifact manifest
- **Issue #753** (closed): Share klt functional-verification response handling across RTL and interface runners
- **PR #750**: chore(loom): resync installed Loom to v0.20.164
- **PR #748**: docs: record SPEF-annotated port and reset timing at all 18 corners
- **Issue #741** (closed): Measure port and reset timing with the extracted SPEF at all 18 corners
- **PR #745**: fix: re-attest T1 item 10 in Guide docs PRs via post-stage hook
- **Issue #740** (closed): Guide docs PRs that touch README.md always drift T1 item 10's attestation: no re-attest in the docs-PR path
- **PR #742**: feat(verification): add the RTL-to-netlist formal-equivalence leg
- **PR #739**: chore: compose check:all from check:ci
- **PR #726**: test: price two side-channel closures and propose record 0025
- **Issue #697** (closed): Prove rtl/modexp.v equivalent to its netlists across the FSM re-encoding and record it as the second formal-equivalence leg
- **Issue #737** (closed): Define check:all on top of check:ci so it stops skipping the mutation check
- **Issue #709** (closed): Price closing the two recorded side-channel exposures: fixed latency and a held result, as a proposed decision record

### 2026-12-21

- **PR #733**: docs: record the port and reset timing of the committed layout at 18 corners and propose DR-0026
- **PR #699**: docs: record SPEF-annotated timing at 18 corners and propose 0024
- **Issue #710** (closed): Time the port and reset paths: the 18-corner sweep constrains only the clock, so no input, output or reset-release timing is on record
- **Issue #683** (closed): Time the 18 ratified clock periods with extracted parasitics (SPEF) and record the result
- **PR #730**: feat(verification): gate CI on the seeded-mutant check with an exhaustive leg
- **Issue #671** (closed): Measure the bit-exact gate's detection power with a seeded-mutant check of rtl/modexp.v
- **PR #703**: fix: pin the shared DUT driver in minted width-cross-check records
- **PR #690**: test: add modexp interface-contract regression and propose record 0023
- **PR #708**: feat: add a klt equiv leg proving P&R preserved the netlist
- **PR #724**: feat: record the synthesis cell count's declaration-order noise band
- **Issue #696** (closed): Include the shared DUT driver in width-cross-check provenance
- **Issue #669** (closed): Pin the DR-0001 interface contract with a regression and correct its false `result`-holds-during-computation claim
- **Issue #691** (closed): Prove the as-built netlist equivalent to the synthesized netlist with klt equiv and record it as the first formal-equivalence evidence
- **Issue #698** (closed): Measure the cell-count baseline's noise floor: a no-op declaration reorder moves it between 696 and 746 cells
- **PR #729**: fix: cite one git revision throughout a minted cross-check record
- **PR #679**: fix: store cross-check mint artifacts through the selected klt
- **Issue #728** (closed): Reuse one Git revision lookup when minting width-cross-check records
- **Issue #673** (closed): Use the selected klt executable for width-cross-check artifact uploads
- **PR #686**: feat: add seeded-mutant check measuring the gate's detection power
- **PR #717**: docs: replace run-corner-sweep.sh's stale rationale with a pointer
- **PR #719**: feat: add the antenna-ratio record and its report summarizer
- **PR #714**: fix: reject repeated --widths values before the cross-check runs
- **PR #716**: chore: replace lint:checks' hand-kept self-test list with discovery
- **PR #723**: docs: condense _repo_utils.py overview, drop its consumer census
- **PR #687**: fix: fail a cross-check WIDTH whose rows report another width
- **PR #718**: docs: link the roadmap's "Now" queue status to the work plan
- **PR #682**: feat: add exhaustive in-domain sweep at WIDTH 4 and 5 to cross-check
- **PR #721**: docs(baseline): condense superseded mapping-only sweep to a pointer
- **PR #695**: fix(setup-env): reuse the pinned requirements in the pip retry hint
- **PR #722**: fix: fail a cross-check run whose transcript holds no vectors
- **PR #713**: fix(signoff): build the item 9 cold start in a per-run temp dir
- **PR #685**: fix: describe cross-check record sampling as draws with replacement
- **PR #706**: fix: scope the record freshness exemption to its own experiment
- **Issue #704** (closed): Replace the stale rationale in flow/run-corner-sweep.sh's header with a pointer to flow/README.md
- **Issue #707** (closed): Record an antenna verdict for the committed GDS and correct the signoff claim that says none exists
- **Issue #705** (closed): Reject repeated widths before the cross-check counts the same transcript twice
- **Issue #712** (closed): Replace the hand-kept self-test list in package.json's lint:checks with discovery: all four open PRs that add a self-test conflict on that one line
- **Issue #720** (closed): Condense the shared verification helper overview and retire its hand-maintained consumer census
- **Issue #676** (closed): Check the observed DUT width before accepting a multi-width run
- **Issue #711** (closed): Link the roadmap’s “Now” section to the work plan for queue status
- **Issue #670** (closed): Add an exhaustive in-domain sweep at WIDTH=4 and 5 to the bit-exact gate
- **Issue #701** (closed): Condense the superseded mapping-only sweep section of docs/baseline.md: an exact copy of its record's table, with a floorplan claim that is now false
- **Issue #692** (closed): Reuse the pinned package list in setup-env’s pip retry command
- **Issue #693** (closed): A zero-case cross-check run mints a record it proved nothing with
- **Issue #689** (closed): T1 item 9's cold start builds in the fixed /tmp/signoff-item9-cold-start, so two attestations on one host can collide
- **Issue #678** (closed): Describe randomized evidence as sampling with replacement
- **Issue #694** (closed): Scope evidence freshness checks to the experiment that superseded a record
- **PR #688**: fix: refuse a cross-check mint whose record id is already taken
- **PR #680**: fix: reject custom seeds when minting cross-check evidence
- **Issue #677** (closed): Preserve append-only evidence when two mints select the same record ID
- **Issue #674** (closed): Reject exploratory seeds when minting width-cross-check evidence
- **PR #672**: docs: replace fleet self-test README bullets with docstring pointers
- **Issue #668** (closed): Shrink the two fleet self-test bullets in verification/README.md to pointers: they replay the module docstrings and have drifted behind them
- **PR #326**: docs: roadmap as of 2026-12-21

### 2026-12-19

- **PR #664**: docs(spec): DR-0022 re-qualifies the 18-corner rebuild sweep
- **Issue #657** (closed): All 18 corners of the corner-rebuild sweep moved under klt 0.8.0; ss_n40C_1v76 now closes 100 MHz
- **Issue #351** (closed): Stage 2: delete flow/tie_constants.py at the next place-and-route record re-mint
- **PR #662**: ci: drop retired consumer carve-out for installed-file-writes suite
- **Issue #660** (closed): Retire the installed-file guard suite’s consumer CI exclusion
- **PR #658**: feat(flow): parametrize the corner sweep and record the fleet re-run
- **Issue #211** (closed): Make flow/verification tooling reusable as vendored common/ copies: parametrize design name, resolve repo root without path depth
- **Issue #500** (closed): Route the corner sweep to a worker with the batch-runner-submit profile

### 2026-12-18

- **PR #655**: refactor(flow): require a separate stderr file in the fleet shard runner
- **Issue #606** (closed): Require separate JSON and diagnostic files in the fleet shard runner

### 2026-12-16

- **PR #653**: Bump Repo Skills 0.27.3 -> 0.29.20
- **PR #651**: test(flow): derive the stager self-test's archive check from staging
- **Issue #649** (closed): Remove duplicate archive state from the fleet stager self-test
- **PR #647**: chore(loom): resync installed Loom to v0.20.144
- **PR #646**: test(flow): reuse the committed-pin run for the plain-path assertion
- **PR #643**: test(flow): read the submit command's arguments from one word list
- **PR #644**: test(flow): build one synthetic PDK for the fleet stager self-test
- **PR #641**: test(flow): fold the snapshot read probe into the reversed-subset case
- **Issue #645** (closed): Remove the repeated committed-pin staging run
- **Issue #639** (closed): Use one token list in the fleet stager quoting test
- **Issue #642** (closed): Reuse one synthetic PDK in the fleet stager self-test
- **Issue #638** (closed): Check snapshot logging in the reversed-subset fleet self-test
- **PR #637**: refactor(scripts): read shared version pins through one helper
- **PR #635**: test(flow): check reversed report rows in the collection success case
- **PR #634**: test(flow): run each submit quoting check's shell validation once
- **PR #631**: test: arm the ignored-database probe in every collection case
- **PR #630**: test(flow): skip fleet staging for hand-written submit command checks
- **PR #629**: test(flow): read stager archives only in the payload assertions
- **PR #626**: test(flow): drop the redundant committed-order shard verdict row
- **PR #619**: test(flow): launch the pin lint only in stager cases that change a pin
- **Issue #636** (closed): Share Bash validation of the KLT and cocotb version pins
- **Issue #633** (closed): Check reversed fleet report rows in the successful collection case
- **Issue #632** (closed): Run each hand-written fleet submit quoting check once
- **Issue #628** (closed): Exercise the ignored database in the existing shard collection success case
- **Issue #622** (closed): Skip fleet staging for hand-written submit command checks
- **Issue #625** (closed): Read staged archives only for fleet payload assertions
- **Issue #624** (closed): Reuse the reversed-subset run for the committed-order shard verdict
- **Issue #617** (closed): Run pin lint only in fleet stager tests that check pin compatibility
- **PR #623**: test(flow): fold the shard snapshot self-test into one success case
- **PR #621**: test(flow): share the parent-PATH stand-ins of the fleet self-tests
- **PR #595**: test(flow): check the stager's submit-command quoting through its CLI
- **PR #616**: refactor(flow): log the environment snapshot without re-reading it
- **Issue #620** (closed): Exercise successful shard snapshot logging in one self-test case
- **Issue #615** (closed): Share the PATH stand-ins for the fleet self-tests
- **Issue #593** (closed): Check fleet submit-path quoting through the stager CLI
- **Issue #614** (closed): Reuse the fleet environment snapshot for logging
- **PR #613**: refactor(flow): select shard corners without a JSON round trip
- **PR #611**: perf(flow): check suffix before file type in the shard collector
- **PR #610**: perf(flow): size the staged deck from the tarball's own members
- **PR #607**: test(flow): give the shard self-test child a fixture-only environment
- **Issue #612** (closed): Remove the JSON round trip when selecting rebuild corners
- **Issue #609** (closed): Filter by suffix before checking file type in the fleet shard collector
- **Issue #608** (closed): Reuse archive metadata for the fleet stager’s deck size
- **Issue #604** (closed): Keep host EDA tools out of the fleet shard self-test
- **PR #603**: perf(flow): walk each fleet corner's stage directory once
- **Issue #601** (closed): Walk each fleet corner output directory once
- **PR #602**: test(flow): give the stager self-test child a fixture-only environment
- **Issue #600** (closed): Remove the fleet stager self-test’s dependency on the host KLT
- **PR #599**: test: reuse the artifact-store stub in the mint CLI self-test
- **Issue #597** (closed): Reuse the artifact-store stub in the end-to-end mint self-test
- **PR #598**: refactor(ci): share one pinned klt installer across CI jobs
- **Issue #596** (closed): Share the pinned KLT installer across the cross-check and signoff CI jobs
- **PR #589**: fix(flow): resolve the fleet stager's klt through the shared resolver
- **Issue #574** (closed): Use the shared KLT resolver when staging fleet corner sweeps
- **PR #594**: refactor: hash each shared provenance input once per lint run
- **Issue #591** (closed): Hash each shared provenance input once per record-lint run
- **PR #592**: test(scripts): drop the redundant fleet stager pin check
- **Issue #590** (closed): Drop the redundant fleet stager pin check from the shell suite
- **PR #588**: refactor: share one chunked file hash with the fleet stager
- **Issue #587** (closed): Consolidate file checksums with bounded memory
- **PR #584**: refactor(ci): share one pinned cocotb installer across CI jobs
- **Issue #582** (closed): Share the CI cocotb installer and remove workflow shell extraction
- **PR #586**: fix(flow): read fleet-staging pins with the pin lint's own parsers
- **Issue #585** (closed): Use the same pin parsers in fleet staging and pin lint

### 2026-12-15

- **PR #581**: test: pin stub klt via KLT in cross-check self-tests
- **Issue #580** (closed): verification: in-checkout .venv klt defeats the PATH stubs in test_cross_check_mint/fail, so npm run lint is red locally and green in CI
- **PR #579**: test: add negative controls for untested spice_to_verilog guards
- **Issue #576** (closed): verification(gate-level): add negative-control self-tests for nets[]-membership and structural --check guards in spice_to_verilog.py
- **PR #554**: docs(spec): record ratification status and partial supersession pointers
- **PR #573**: chore: split npm lint scripts and run record linter once in CI
- **Issue #545** (closed): spec: record ratification status and partial supersession are not represented on the spec surface
- **Issue #571** (closed): Run the evidence-record linter once per CI records job
- **PR #570**: fix(flow): require exact corner coverage in the fleet shard verdict
- **Issue #569** (closed): Verify exact corner coverage in the fleet shard verdict
- **Issue #12** (closed): Track the gap to T1 sim-validated / bronze (klayout-tools design-evidence tiers)

### 2026-12-14

- **PR #567**: docs: consolidate corner rebuild dispatch into the fleet run section
- **PR #565**: refactor: read and parse each evidence record once per lint run
- **PR #562**: refactor(env): share one cocotb pin between setup and CI
- **Issue #566** (closed): Remove stale batch-dispatch guidance from the corner rebuild runbook
- **Issue #563** (closed): Read and parse each evidence record once per linter run
- **Issue #558** (closed): Share the cocotb version pin between setup and CI
- **PR #561**: fix(flow): shell-quote paths in the printed corner submit command
- **PR #559**: docs: use stager-printed submit command in corner rebuild runbook
- **Issue #560** (closed): Quote staging paths in the generated corner rebuild submit command
- **Issue #557** (closed): Use the generated fleet submit command in the corner rebuild runbook
- **PR #555**: chore(loom): resync installed Loom to v0.20.136
- **PR #553**: refactor(env): consolidate klayout-tools pin into scripts/klt-pin.sh
- **PR #550**: feat(signoff): record DR-0021 propagated-clock STA sweep and re-grade T1 item 5
- **PR #544**: docs(spec): DR-0021 holds seven ss corners to propagated-clock periods
- **Issue #201** (closed): Re-qualify the 18-corner P&R rebuild sweep under open_pdks f6eeac7 (split from #191)
- **Issue #551** (closed): Use one klayout-tools version pin for setup, CI, and signoff
- **Issue #520** (closed): T1 item 5: close the corner-verification gap

### 2026-12-13

- **PR #547**: chore(loom): resync installed Loom to v0.20.125

### 2026-12-10

- **PR #542**: feat(signoff): cite the DR-0020 re-grade sweep for T1 item 5
- **PR #540**: docs(spec): DR-0020 scopes the 100 MHz Clock row to measured-closing corners

### 2026-12-08

- **PR #538**: chore(loom): resync installed Loom to v0.20.112
- **PR #537**: feat(flow): add the 18-corner place-and-route request and its batch-fleet runner
- **PR #534**: chore(loom): resync installed Loom to v0.20.108

### 2026-12-07

- **PR #532**: chore(loom): resync installed Loom to v0.20.103
- **PR #524**: chore(loom): resync installed Loom to v0.20.101
- **PR #425**: docs: condense superseded DRC/gate-level/timing layers in signoff-claim.md
- **Issue #525** (closed): Replace CI's hand-maintained syntax-check list with a tracked-file glob (14 repo scripts sit outside it)
- **Issue #423** (closed): Condense superseded Update layers and duplicate gate-level/STA narratives in docs/signoff-claim.md
- **PR #530**: docs(flow): route physical corner rebuilds to the batch workflow, archive the local loop
- **PR #528**: ci: replace the hand-kept syntax-check list with a tracked-file glob
- **PR #527**: fix(scripts): slice setup-env.sh --help header by sentinel, not line number
- **PR #523**: docs(flow): shorten STA sweep help and fix -o corner-subset guidance
- **Issue #529** (closed): Point the flow README’s physical corner rebuild instructions at the batch workflow
- **Issue #522** (closed): Shorten STA sweep help and clarify corner selection
- **Issue #526** (closed): setup-env.sh --help truncates mid-sentence: replace the hand-maintained `sed -n '2,31p'` slice with the sentinel form the other runners use

### 2026-12-05

- **PR #517**: chore(loom): resync installed Loom to v0.20.92
- **PR #514**: chore(loom): resync installed Loom to v0.20.87

### 2026-12-04

- **PR #510**: chore(loom): resync installed Loom to v0.20.84

### 2026-12-03

- **Issue #472** (closed): Retire the now-redundant test-merge-pr-release-hold.sh entry in .github/ci-suites-consumer-skips.txt
- **PR #508**: ci: drop retired consumer carve-out for test-merge-pr-release-hold.sh
- **Issue #465** (closed): Resync Loom to install the split docs-only review and mechanical-resync instructions
- **PR #507**: chore(loom): resync installed Loom to v0.20.82

### 2026-12-02

- **Issue #487** (closed): Inline single-caller scripts/spice_lef_parsing.py into spice_to_verilog.py and retire SPICE_LEF_PARSING_DIR
- **PR #498**: refactor(verification): inline spice_lef_parsing into spice_to_verilog
- **Issue #492** (closed): gate_level_cross_check.py --compare-rtl crashes on an absolute path outside the repo (relative_to REPO_ROOT)
- **PR #495**: fix: gate-level --compare-rtl: show out-of-repo paths as given
- **Issue #496** (closed): Remove dangling worktree:return script from package.json
- **PR #497**: chore(package.json): drop the dangling worktree:return script entry
- **Issue #491** (closed): Consolidate duplicated klt cross-check runner and seed constants into _repo_utils.py
- **PR #493**: refactor(verification): consolidate klt cross-check runner and seed constants into _repo_utils
- **PR #488**: Bump Repo Skills 0.26.1 -> 0.27.3
- **Issue #481** (closed): Reuse _add_record in six record-linter self-test cases
- **PR #485**: test: reuse the record fixture helper in six linter cases
- **Issue #483** (closed): Condense superseded #133 Leg 2 layer and fix stale counts/scope in verification/gate-level/README.md
- **PR #486**: docs: report the committed-layout Leg 2 replay and its exclusions
- **PR #477**: docs(erc): collapse update layers, fix stale counts and klt pin
- **Issue #474** (closed): Condense stacked Updated-by layers and fix stale pre-#232/#301 counts in layout/erc/README.md
- **PR #478**: docs: deduplicate checker/CI prose and fix stale pin claims in verification/README.md
- **Issue #475** (closed): Deduplicate checker/CI prose and fix stale pre-#246/#266 claims in verification/README.md

### 2026-12-01

- **Issue #468** (closed): Pinned ci-wired.txt/ci-excluded.txt drift from the resynced suite directory: 120 -> 132 unclassified suites, plus entries naming deleted suites
- **PR #469**: fix(ci): retire the ci-wired/ci-excluded manifest pins, classify the two repo-local suites in the consumer supplement

### 2026-11-30

- **PR #463**: docs: condense pre-#246 klt pin logs, correct stale OpenROAD claims
- **Issue #460** (closed): Condense superseded pre-#246 klt pin logs and fix stale OpenROAD/yosys claims in docs/environment.md
- **Issue #459** (closed): install-metadata.json: 10 phantom installed_files entries + loom_source_remote names the wrong upstream after v0.20.59 resync
- **PR #462**: fix(loom): drop 10 retired manifest entries, stamp canonical loom_source_remote
- **PR #458**: docs: regenerate WORK_PLAN.md plan-body region with render_plan_body
- **Issue #456** (closed): WORK_PLAN.md guide:plan-body region has drifted from render_plan_body: missing 'Issues with Open PRs' section and the 'Held, no other bucket' count (4 parked issues render nowhere)
- **PR #452**: chore: resync installed Loom surfaces

### 2026-11-26

- **Issue #446** (closed): T1 item 5: single-corner probe of DR-0017's pipelined column halves at ss_n40C_1v28 vs the ratified 100 MHz
- **PR #450**: verification: DR-0017 pipelined column halves probe misses 100 MHz at ss_n40C_1v28
- **Issue #445** (closed): Shorten cross-check CLI help and link to one working record-minting recipe
- **PR #447**: docs: shorten cross-check help and link to the minting recipe
- **Issue #444** (closed): Verify the remaining T1 corner-timing evidence before closing epic #12

### 2026-11-25

- **PR #440**: chore: ignore daemon account-ranking caches outside the managed gitignore block
- **PR #439**: fix(records-lint): per-occurrence supersedes negation exemption and wrap-limit docs
- **Issue #438** (closed): gitignore: cover daemon runtime state file .loom/account-ranking.codex (trips check-main-clean.sh)
- **Issue #433** (closed): Supersedes bullet cross-check: negation exemption is id-keyed rather than occurrence-keyed, and the wrap limit is undocumented
- **PR #437**: docs(baseline): drop issue suffix from P&R baseline heading to restore record anchor
- **Issue #435** (closed): docs/baseline.md: the P&R baseline heading's issue suffix breaks an inbound anchor cited by a place-and-route record

### 2026-11-24

- **PR #434**: docs(baseline): fix broken synthesis repro loop and condense superseded pre-#232 layout, STA, and gate-level layers
- **Issue #432** (closed): Condense superseded pre-#232 layout, STA, and gate-level layers and fix broken gcd loop in docs/baseline.md
- **PR #426**: feat: cross-check Supersedes prose bullet ids against record-meta
- **Issue #421** (closed): Evidence-record linter never cross-checks the **Supersedes** prose bullet against the meta value
- **PR #429**: docs(signoff): replace seven stale pre-#232/#246 README passages with the live manifest facts
- **Issue #427** (closed): Remove seven stale, self-contradictory pre-#232/#246 passages from verification/signoff/README.md
- **PR #414**: chore: remove the retired plain-element LVS control leg (modexp_reference.spice, build_reference_netlist.py)
- **Issue #310** (closed): Remove the unused LVS plain-element control leg: layout/lvs/modexp_reference.spice and build_reference_netlist.py

### 2026-11-23

- **PR #419**: fix: require complete current-run transcript in RTL and gate-level cross-checks
- **PR #417**: feat: accept list-valued supersedes in evidence-record linter and minter
- **Issue #418** (closed): Share transcript counting so incomplete RTL cross-checks fail
- **Issue #336** (closed): Make evidence-record `supersedes` a list: the twin-record workaround now needs five records per re-run
- **PR #413**: docs(flow): dedupe gate-level gap list and drop superseded update layers
- **Issue #412** (closed): Remove duplicated gate-level gap list and superseded Update layers from flow/README.md
- **PR #408**: docs: drop stale Leg 2 block from run-gate-level-sim.sh, slice --help by sentinel
- **PR #402**: docs: ratify DR-0017 via the two-key step (status-only flip)
- **Issue #407** (closed): Remove the stale Leg 2 FAIL block from run-gate-level-sim.sh: 4 supersessions old and truncated by --help
- **Issue #400** (closed): T1 item 5: open the ratification PR for DR-0017 (status flip only) so the EE key, market key and operator have a PR to act on

### 2026-11-20

- **PR #404**: docs: price Montgomery entry setup with split doubling and kernel reuse
- **Issue #401** (closed): T1 item 5: price the source of R^2 mod m for the Montgomery entry conversions (DR-0017's unpriced input) as a proposed decision record
- **PR #324**: ci: drop retired consumer carve-outs for two daemon-backed merge-pr suites
- **Issue #321** (closed): Remove two retired entries from .github/ci-suites-consumer-skips.txt: upstream ci-excluded.txt now lists both suites

### 2026-11-19

- **PR #397**: Grade T1 signoff against the wheel-bundled tier checklist
- **Issue #395** (closed): Use the pinned klayout-tools checklist for T1 signoff
- **Issue #335** (closed): Decide whether test_repo_utils.py belongs in T1 item 9's attestation inventory

### 2026-11-18

- **PR #391**: ci: report on merge_group events with an explicit queue base
- **Issue #390** (closed): Merge queue: add the merge_group trigger to the required-check workflow(s)
- **PR #388**: docs: mark run-corner-sweep.sh archived/frozen in flow README
- **Issue #369** (closed): Remove flow/run-corner-sweep.sh: superseded by klt sta sweep, frozen copy already in evidence

### 2026-11-17

- **PR #384**: refactor(verification): consolidate duplicated klt resolution + error unwrap into _repo_utils
- **Issue #382** (closed): Consolidate duplicated _resolve_klt() (and its twin self-tests) into _repo_utils
- **PR #353**: fix(verification): honour $KLT in gate-level cross-check klt resolution
- **Issue #350** (closed): gate_level_cross_check.py ignores $KLT when resolving the klt binary, so the documented pin-check recipe does not reach that leg
- **PR #380**: docs(environment): extend depth-reuse section to the Python entry points
- **PR #333**: refactor(verification): resolve the repo root and content hashes through _repo_utils
- **Issue #349** (closed): _repo_utils.py's new coverage sentence overstates completeness: two find_repo_root() copies remain unnamed in its exception list
- **Issue #334** (closed): docs(environment): extend the depth-reuse section to the verification Python entry points
- **Issue #329** (closed): Consolidate the last path-depth repo roots and duplicate sha256 helpers onto verification/_repo_utils.py
- **PR #377**: fix: honour $KLT ahead of the venv/$PATH probe in cross_check.py klt resolution
- **PR #375**: docs: correct klayout-tools#996 pin status in flow/README gate-level gaps
- **PR #373**: fix: surface and keep failing-run evidence when the cross-check gate goes red
- **PR #372**: gate-level: drive the 500-case deep run through klt functional-verification
- **PR #371**: docs(spec): add withdrawn-claim forward pointer from 0004 to 0005 Decision 1
- **PR #345**: refactor(shell): give $DESIGN and $KLT one implementation in scripts/design-env.sh
- **Issue #378** (closed): gate_level_cross_check.py's $KLT leg silently falls back on a nonexistent pin; cross_check.py and design-env.sh do not
- **Issue #376** (closed): verification/cross_check.py ignores $KLT when resolving the klt binary, so the documented pin-check recipe does not reach the correctness gate
- **Issue #361** (closed): A failing WIDTH in the cross-check gate reports counts only: klt's own output and the run dir are discarded
- **Issue #359** (closed): flow/README.md and verification/README.md still say klayout-tools#996 was fixed 'later than this repo's pin', contradicting the gate-level gap table
- **Issue #354** (closed): Record 0004 carries no forward pointer to 0005's withdrawal of its 18/18 claim
- **Issue #337** (closed): Consolidate the duplicated DESIGN/REPO_ROOT preamble in the three shell runners, and reconcile their three different klt resolutions
- **Issue #316** (closed): Two drivers still bypass klt via cocotb's Runner API: re-check whether their stated reasons are stale
- **PR #368**: fix: align mint-test fixture with run_width's klt_pass/klt_status keys
- **PR #366**: feat(verification): enforce COCOTB_VERSION pin in ci.yml and doc table
- **PR #332**: docs(signoff): item 8 report states the DR-0012 LVS match, warnings and engine caveats
- **PR #317**: refactor(verification): drive each cross-check WIDTH through klt functional-verification
- **Issue #365** (closed): check_pins.py does not cross-check ci.yml's cocotb installs against COCOTB_VERSION
- **Issue #360** (closed): cross_check mint test fixture still carries the removed cocotb_pass key
- **Issue #327** (closed): Item 8 characterization report still says LVS `mismatch`: update the Signoff row to the DR-0012 verdict and regenerate the envelope
- **Issue #314** (closed): Route verification/cross_check.py's per-WIDTH runs through klt functional-verification: the parameter-override gap is closed at the pinned klt
- **PR #364**: gate-level: supply cell-model defines via options.defines, drop the sim-defines side file
- **PR #363**: docs: drop hard-coded instance/cell-type counts the docstring claims it never hard-codes
- **PR #358**: docs: mark klayout-tools#1002 (SDF) fixed in flow and verification gap lists
- **PR #356**: docs(flow): record the per-corner-rebuild half of the multi-corner gap as closed at pin 0.8.0
- **PR #342**: refactor: extract the duplicated Loom suite runner from ci.yml to a tested script
- **PR #323**: docs: align gate-level netlist figures with the committed artifacts
- **PR #348**: chore(loom): resync installed Loom to v0.19.1306
- **PR #344**: docs: replace run-signoff.sh's stale git-SHA toolchain header with the shared PyPI pin
- **PR #343**: docs: state current item 4/5/6/8/11 grading in signoff citation policy
- **PR #339**: docs: correct README status to the graded DRC/LVS verdict and 10-of-18 corners
- **PR #331**: docs(spec): replace per-record prose index with a complete one-line record list
- **PR #325**: refactor(verification): reach the gate-level testbench via testbench.search_path
- **PR #318**: fix(verification): scope the committed-blob check to the merge-base diff
- **PR #313**: fix: route six Loom hook entries in settings.json through hook-wiring.sh
- **PR #309**: docs(flow): record klayout-tools#854 closed at the current klt pin
- **Issue #362** (closed): spice_to_verilog.py docstring claims counts are "never hard-coded here" while hard-coding two
- **Issue #355** (closed): flow/README.md and verification/README.md still call klayout-tools#1002 (SDF) open, and say it blocks delay-annotated gate-level sim
- **Issue #352** (closed): flow/README.md: the multi-corner gap bullet never records that the per-corner physical rebuild is closed too (only the STA half is)
- **Issue #338** (closed): Deduplicate the two identical Loom suite-runners in ci.yml: 43 of ~50 code lines are byte-identical across guard-hooks and merge-pr-suites
- **Issue #322** (closed): Replace the gate-level sim-defines file with options.defines (supersedes a signoff-cited gate-level-sim record)
- **Issue #319** (closed): Correct verification/gate-level/README.md: stale 718-instance / 'no PDN' / 'no netlist export' claims contradict the committed netlist
- **Issue #341** (closed): Remove the stale klt-0.7.0 citation-policy bullet in verification/signoff/README.md: it reports items 6/8 as unmet/no_evidence against its own graded table
- **Issue #340** (closed): Remove the stale git-SHA toolchain paragraph from run-signoff.sh: it contradicts the live PyPI pin 29 lines below it
- **Issue #330** (closed): Remove spec/README.md's per-record prose index: 11 of 17 decision records unlisted, stale since 0007
- **Issue #328** (closed): README status paragraph is stale: it says a clean DRC/LVS verdict is still open and cites 17/18 corners for the shipped layout
- **Issue #320** (closed): Retire the gate-level testbench symlinks via testbench.search_path, and correct the stale klt gap lists
- **Issue #315** (closed): A new width-cross-check record cannot be minted: its transcripts collide with the legacy committed bytes
- **Issue #311** (closed): CI red on main since Loom resync 421e4b5: test-hook-wiring.sh fails 13 assertions
- **Issue #308** (closed): Retire flow/tie_constants.py: no-op at the pinned klt, and flow/README.md still says it is required

### 2026-11-12

- **PR #306**: Bump Repo Skills 0.25.10 -> 0.26.1

### 2026-11-07

- **PR #303**: chore(erc): regenerate supply report without per-gate antenna tables
- **Issue #301** (closed): Shrink committed ERC report: regenerate with --omit-antenna-tables (3.5 MB of ungraded antenna data)
- **PR #300**: Bump Repo Skills 0.25.1 -> 0.25.10

### 2026-11-06

- **PR #298**: ci: skip daemon-backed test-merge-pr-release-hold.sh in merge-pr job
- **Issue #297** (closed): CI red on main: test-merge-pr-release-hold.sh needs loom-daemon, not in ci-excluded.txt

### 2026-11-04

- **PR #293**: fix(ci): exclude daemon-backed merge-pr suites from toolchain-free job
- **Issue #177** (closed): Build/runtime failure on main: test-merge-pr-workflow-scope-preflight.sh needs loom-daemon but is not in ci-excluded.txt (CI red, 4th recurrence)

### 2026-11-02

- **PR #291**: chore(lvs): remove unused concat-expansion script and expanded netlist
- **Issue #225** (closed): Retire expand_concat_assigns.py LVS workaround: upstream fix is merged and in our klt pin
- **PR #289**: feat(signoff): grade T1 item 6 not_applicable via manifest citation
- **Issue #204** (closed): T1 item 6: record the bound not_applicable statement (no statistical spec row) so the grader stops reporting no_evidence

### 2026-11-01

- **PR #286**: Bump Repo Skills 0.24.7 -> 0.25.1
