# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-30

- **Issue #271** (closed): T1 item 5: build out the carry-save Montgomery datapath (DR-0011's open lead) and measure ss_n40C_1v28 at 100 MHz

### 2026-10-29

- **PR #282**: docs: price pipelined column halves at 2 cycles per Montgomery iteration, propose contingent 0001 latency supersession (DR-0017)
- **Issue #280** (closed): T1 item 5: price pipelined column halves and propose supersession of 0001 Decision 3 (operator ruling branch c)
- **PR #281**: docs: record q-loop single-mux2 kernel probe P12 and DR-0016; probe (b) fails
- **PR #279**: docs: condense layout/README to current state and fix stale no-PDN citation
- **Issue #278** (closed): Condense layout/README.md: stale 'LVS mismatch / signoff not met' and superseded-layout history contradict the current verdict
- **Issue #135** (closed): README: embed the fleet burndown chart (one line)
### 2026-10-28

- **PR #277**: docs: record depth-lever kernel probes P10-P11c; quotient recurrence binds, no kernel closes
- **PR #275**: docs: remove stale LVS-mismatch and no-PDN claims from baseline
- **PR #274**: docs: record registered-quotient kernel probes and DR-0014 (no re-timing closes 100 MHz)
- **Issue #268** (closed): docs/baseline.md: stale 'LVS not clean' and 'no PDN' claims contradict the current verdict
- **PR #272**: docs: record P1 kernel re-measure (best 85.95 MHz, misses 100 MHz); gate complete build
- **PR #265**: docs: update signoff-claim Signoff-row and missing-stages sections to current verdict
- **Issue #263** (closed): docs: update remaining stale 'still not met' wording in signoff-claim.md
- **PR #269**: feat: attest T1 items 1, 9, 10 with klt signoff --attest and refresh tiers doc to v0.8.0
- **PR #264**: docs: condense stale signoff-claim sections to the current verdict
- **Issue #266** (closed): T1 grading: re-grade items 1, 9, 10 against the current tiers doc with klt signoff --attest envelopes
- **Issue #262** (closed): docs/signoff-claim.md: 'Reading the spec's Signoff row' and 'What this GDS has not been through' still say 'still not met'
- **PR #261**: docs: condense signoff-claim.md to the current DRC/LVS verdict
- **Issue #242** (closed): Condense docs/signoff-claim.md: superseded verdict and history sections still read 'not met'

### 2026-10-27

- **PR #259**: docs: update signoff-claim Leg 2 bullet to current PASS
- **Issue #258** (closed): docs: update stale Leg 2 FAIL text in docs/signoff-claim.md (follow-on from PR #257)
- **PR #257**: docs: replace stale Leg 2 FAIL status in baseline.md with current PASS pointer
- **PR #254**: docs: condense layout/lvs/README.md into a current-state page
- **Issue #253** (closed): Condense docs/baseline.md Leg 2 section: stale 'still FAIL' contradicts gate-level README
- **Issue #228** (closed): Condense layout/lvs/README.md: six stacked 'Update — read this first' sections
- **Issue #249** (closed): layout/README.md pin table cites removed KLT_REV constant
- **Issue #248** (closed): Condense verification/gate-level/README.md: superseded Leg 2 history sections
- **PR #252**: docs: mark layout README klt revision as historical KLT_REV pin
- **PR #251**: docs: condense superseded Leg 2 history in gate-level README
- **Issue #246** (closed): Bump klayout-tools pin 7755612adb51, d1dc0fc090d4 → 0.8.0
- **PR #247**: chore(env): pin klayout-tools==0.8.0 from PyPI for all legs
- **Issue #243** (closed): Condense layout/drc/README.md: superseded result sections and a stale evidence-record pointer
- **Issue #236** (closed): Re-run the SDF-annotated gate-level replay (T1 item 7) against the regenerated layout
- **Issue #235** (closed): T1 item 11 (power delivery): re-cite the power-delivery row once LVS power_connectivity reads match
- **Issue #234** (closed): T1 item 5 (corner verification): find a microarchitecture that closes ss_n40C_1v28 at the ratified 100 MHz without the bit-serial throughput loss
- **Issue #233** (closed): T1 item 4 (LVS clean): LVS match against the committed as-built netlist, and root-cause the VPB power_connectivity mismatch
- **Issue #232** (closed): T1 item 2 (layout): reproducible P&R re-run of layout/modexp.gds with its as-built netlist committed, so the item-2 envelope can pass
- **PR #244**: docs(drc): condense layout/drc README to current result and record pointer
- **PR #241**: evidence(gate-level): replay SDF on the committed layout and re-point T1 item 7
- **PR #240**: evidence(erc): declare a checked n-well tie and re-grade T1 item 11 as met
- **PR #239**: evidence(lvs): LVS match on the as-built netlist; VPB mismatch was an extraction artifact of the earlier klt build
- **PR #238**: evidence: candidate study finds no microarchitecture closing ss_n40C_1v28 at 100 MHz
- **PR #237**: feat(layout): regenerate routed layout with as-built netlist, show P&R reproducible

### 2026-10-24

- **Issue #227** (closed): CI red on main: test-merge-pr-feature-branch-close.sh needs a built loom-daemon (blocks docs PRs, e.g. #226)
- **PR #229**: ci: skip daemon-backed merge-pr feature-branch-close suite in consumer CI

### 2026-10-23

- **Issue #220** (closed): Remove docs/issue-54-decomposition.md: finished, unreferenced process note
- **Issue #218** (closed): Move the signoff-report klt pin off PyPI 0.7.0 to a git SHA with the item 6 not_applicable grader, unblocking #204
- **Issue #217** (closed): Bump the evidence-leg klt pin (KLT_REV) past klayout-tools PR #3605 so #201 can submit the 18-corner rebuild to the batch fleet
- **Issue #216** (closed): Adopt the common artifact store for sim evidence (manifests in git, bytes via klt artifact)
- **PR #223**: docs: remove finished issue-54 decomposition note
- **PR #222**: build: pin signoff-report klt to the SHA with the item 6 not_applicable grader
- **PR #221**: build: bump evidence-leg klt pin to klayout-tools#3605 merge commit
- **PR #219**: feat(verification): keep new run evidence bytes in the artifact store, commit manifests
### 2026-10-21

- **Issue #214** (closed): CI red on main: test-guard-installed-file-writes.sh classifies checkout as 'consumer' after v0.19.1201 resync
- **PR #215**: ci: skip layout-bound guard installed-file-writes suite in consumer CI
- **PR #213**: Bump Repo Skills 0.24.3 -> 0.24.7
- **PR #181**: fix(ci): repair Loom guard-hook regression suites (#180)

### 2026-10-20

- **Issue #193** (closed): setup-env.sh enables only sky130_fd_pr, so a fresh provision cannot run klt synthesize (no sky130_fd_sc_hd)
- **PR #197**: fix(setup-env): fetch sky130_fd_sc_hd and fail when it is missing
### 2026-10-17

- **Issue #206** (closed): Bump the evidence-leg klt pin (KLT_REV) past klayout-tools#3443 and #3550 to unblock #199 (T1 item 7) and #201
- **Issue #205** (closed): T1 item 8: aggregated characterization report (Fmax, area, power across corners) with a generated generic envelope
- **Issue #199** (closed): Gate-level SDF leg (T1 item 7) is blocked at open_pdks f6eeac7: klt rejects an interleaved SDF warning
- **PR #212**: feat(flow): resolve repo root via git and take design name from DESIGN for vendored reuse
- **PR #210**: feat(verification): record annotated SDF gate-level pass at open_pdks f6eeac7
- **PR #209**: feat(signoff): add hash-bound item 6 not_applicable statement and spec-drift guard
- **PR #208**: chore(env): bump evidence-leg KLT_REV to 36956c6
- **PR #207**: feat(signoff): add T1 item 8 characterization report with generated envelope
### 2026-10-16

- **Issue #194** (closed): Committed layout/lvs abstracted extraction is not reproducible with the pinned klt (power_connectivity match depends on it)
- **Issue #191** (closed): Re-qualify PDK-dependent evidence records under open_pdks f6eeac7 (split from #190)
- **PR #203**: Bump Repo Skills 0.24.1 -> 0.24.3
- **PR #202**: verification: regenerate layout/lvs with the pinned klt; power_connectivity recorded as measured mismatch
### 2026-10-15

- **Issue #195** (closed): docs/baseline.md and flow/README.md say synthesis reproduces 682 cells; pinned toolchain gives 717
- **Issue #190** (closed): Re-pin open_pdks to f6eeac7 (ciel) — fleet retires volare c6d73a3
- **Issue #180** (closed): CI red on main: Loom guard-hook regression suites fail (4 suites), blocking merges
- **Issue #165** (closed): T1 signoff manifest: wire evidence for items 1, 2, 6, 8, 9, 10 (currently graded no_evidence)
- **PR #200**: docs: attribute 682 to 717 synthesis delta to the klt-generated Yosys script
- **PR #198**: verification: re-qualify place-and-route and STA corner sweep under open_pdks f6eeac7
- **PR #196**: verification: re-qualify synthesis, DRC/LVS and gate-level sim records under open_pdks f6eeac7
- **PR #192**: build: re-pin sky130 PDK to open_pdks f6eeac7 via ciel and verify resolved revision
- **PR #189**: Bump Repo Skills 0.19.5 -> 0.24.1
- **PR #176**: feat(signoff): klayout-tools 0.7.0 pin + artifact-anchored evidence for T1 items 1, 2, 9, 10
### 2026-10-14

- **Issue #185** (closed): CI: carve out daemon-backed and consumer-layout-skewed Loom suites so the two regression jobs can go green (unblocks #182)
- **PR #188**: fix(loom): replace retired label names in the pinned curator.md copies (2am#4345)
- **PR #187**: ci: carve out test-guard-loom-workspace.sh (hook/suite skew) (#185)

### 2026-10-13

- **Issue #182** (closed): Guard-hook regression suites red on main: forge-egress, installed-file-writes, mcp-tools, hook-wiring
- **PR #186**: chore(loom): drop onIdle [auditor] — follow the fleet idle-role setting
- **PR #183**: fix(guard): port upstream forge-egress block into pinned guard-loom-workflow.sh (part of #182)

### 2026-10-08

- **Issue #172** (closed): Audit .loom/resync-ignore pins (12 files): drop what is upstream, upstream or keep the rest
- **PR #174**: chore: audit .loom/resync-ignore pins; retire resync-installed pins (#172)
- **Issue #170** (closed): Main CI red: test-merge-pr-help.sh and test-merge-pr-merge-method.sh need loom-daemon but are not in ci-excluded.txt
- **PR #171**: fix: exclude test-merge-pr-help/-merge-method from toolchain-free CI (#170)

### 2026-10-07

- **Issue #167** (closed): Build/runtime failure on main: 3 daemon-backed merge-pr suites missing from ci-excluded.txt (CI red since resync)
- **PR #168**: fix: exclude 3 daemon-backed merge-pr suites from CI job (#167)

### 2026-10-03

- **Issue #144** (closed): Decide whether to land the 17/18 bit-serial re-spin (DR-0005 Decision 1 left it unlanded)
- **PR #164**: docs(spec): record 0007 declining the 17/18 bit-serial re-spin (not planned)

### 2026-10-02

- **Issue #139** (closed): LVS item 4: the last 12 mismatches need an as-built post-route netlist, which this GDS does not have
- **PR #163**: LVS item 4 stays unmet (DR-0006); P&R runs commit as-built netlist

### 2026-10-01

- **Issue #162** (closed): PR #155 head SHA not updating on GitHub despite branch ref correctly moving (persistent forge-sync anomaly)

