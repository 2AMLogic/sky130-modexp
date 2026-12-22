# Signoff manifest — this block's graded T1 state

This directory holds **the machine-readable verdict of record for this
block's gap to T1** (issue #130): a `klt signoff --manifest` block manifest,
and the committed tier-verdict report it renders against the tier checklist
bundled inside the pinned klt wheel (below). The fleet roll-up
(2AMLogic/2am#956) consumes the manifest's `block` field to identify this
repo's row.

It replaces the hand-maintained T1 checkbox list that used to live in issue
#12 — a hand-read checklist cannot survive the checklist itself changing
(the T1 list grew an eleventh item on 2026-09-17, klayout-tools#2025, which
invalidated every prior hand-read fleet-wide at a stroke). **The graded
report here is the verdict of record**; issue #12 points at it rather than
duplicating it.

## Contents

- `block-manifest.json` — the block manifest `klt signoff --manifest`
  reads: `block: sky130-modexp`, `kind: digital` (this is a digital
  RTL→GDS block — RTL, synthesis, P&R; no schematic capture, no analog
  partition), and the per-item evidence citations (below).
- **The tier checklist is not vendored here.** `klt signoff` grades against
  the copy of `2AMLogic/klayout-tools`'s
  [`docs/design-evidence-tiers.md`](https://github.com/2AMLogic/klayout-tools/blob/v0.8.0/docs/design-evidence-tiers.md)
  **bundled inside the pinned `klayout-tools==0.8.0` wheel**
  (`klayout_tools/data/design-evidence-tiers.md`, sha256
  `a26b90262320d0fbd32b3f549a02b6300832706041797a559d8bf6bdb62efdc7` — the
  same bytes this directory used to vendor as `design-evidence-tiers.md`,
  retained in Git history). `run-signoff.sh` passes no `--tiers-doc` and
  clears an inherited `KLT_TIERS_DOC` override, so the graded invocation
  always reads the pinned wheel's copy. The report's
  `source_doc_content_hash` pins the graded checklist bytes either way.
  A checklist revision now arrives with a klt pin bump — re-run
  `./run-signoff.sh` on the new pin and commit the refreshed report — rather
  than as a doc edit in this repo.
- `tier-report.json` — the committed output of `klt signoff --manifest
  block-manifest.json --format json` on the pinned klt
  (`klayout-tools==0.8.0`, see `docs/environment.md`). Regenerate with
  `KLT=<path to a klt 0.8.0> ./run-signoff.sh`.
- `inventory-item{1,9,10}.json` — the versioned attestation inventories
  (`schema_version: 1`) for items 1, 9 and 10. The envelopes
  `evidence/item-{1,9,10}-*.json` are **produced by**
  `klt signoff --attest N --inventory inventory-itemN.json -o <envelope>`
  (run from the repo root, on klt 0.8.0 with `cocotb==2.1.0` and `iverilog` on
  the path for item 9's cold start); do not hand-edit them. CI re-attests each
  with `--check` (the `signoff` job), so a changed inventoried file or a
  changed check outcome fails the build. Re-attest after editing any
  inventoried file (e.g. `.github/workflows/ci.yml`, `rtl/modexp.v`).
- `check_netlist_freshness.py`, `netlist-derivations.json` — item 1's
  freshness check for the derived netlists: a hash-binding check (RTL hash,
  netlist hash, and the synthesis record's own recorded input hash), **not** a
  re-synthesis, since Yosys needs the PDK that CI does not fetch and its
  mapping is not cross-host reproducible.
- `evidence/` — the artifact-anchored `generic` envelopes for items 1, 2, 8, 9,
  10 and the audit records they are bound to. Item 8's envelope is generated,
  not hand-edited: `python3 gen_characterization_envelope.py` rewrites it and
  the manifest pin from `evidence/characterization.md`; `--check` (run by the
  CI `signoff` job) fails if the report changed without regenerating.
- `evidence/item-6-no-statistical-rows.md`, `evidence/item-6-na-statement.json`,
  `evidence/modexp-spec-rows.json` — the item 6 `not_applicable` statement
  (issue #204): the human statement, its graded JSON form (one entry per spec
  row), and a JSON row index of `spec/modexp.md` whose `source_hash` pins the
  spec. `run-signoff.sh` fails if the spec, index and statement disagree. Cited
  by the manifest (item 6) — see the item 6 row below.
- `run-signoff.sh` — the runner (and the `--check` gate CI runs). Uses `$KLT`,
  else `klt` on `PATH`, and refuses any build whose `--version` is not
  `klt <KLT_VERSION>` (sourced from `scripts/klt-pin.sh` — the shared PyPI
  release pin read by `scripts/setup-env.sh`, CI, and `flow/stage-par-corners-fleet.py`;
  a `.devN+g<sha>` git build is refused too).

## Current verdict (2026-12-10, this manifest)

**10 of 11 T1 items met, 1 not applicable; `tier: "T1"`** (was 9 of 11 before issue #520's DR-0021 re-grade, 8 of 11 before issue #235, 6 of 11 before issue #232, 5 of 11 before issue #205, and 2 of 11 before issue #165). This is the honest graded state —
an all-`unmet` manifest would have been a correct result too (issue #130);
nothing here inflates a row to green.

| Item | Status | Why |
|---|---|---|
| 3 DRC clean | **met** | `layout/drc/modexp-drc-report.json`: `status: clean`, 0 violations, input pinned by `content_hash` (freshness verified by the grader). Coverage disclosure below. |
| 4 LVS clean | **met** | `layout/lvs/modexp_lvs_report.json`: `status: match`, `power_connectivity.status: match` (issue #233, against the as-built netlist). The envelope pins its netlist input by `provenance.input.content_hash`; see "Citation policy" below. |
| 7 Post-layout verification | **met** | The cited gate-level `klt functional-verification` run (record `20261027-050100-163f791`, issue #236, on the committed layout) passes **with** `environment.sdf.annotated: true` — the SDF-annotated post-layout regression item 7 requires (issue #138). Its own disclosure rides with it: the annotation is `partial`, covering the 1,920 net-delay `INTERCONNECT` entries only (1 antenna-diode entry dropped) — every `IOPATH` cell-arc entry is excluded (annotating `IOPATH` on these models under Icarus kills a timing-clean design; isolation evidence in the record), and Icarus implements SDF `IOPATH`/`INTERCONNECT` but not `TIMINGCHECK`, so the `TIMINGCHECK` sections are dropped and `$setup`/`$hold` run against the cell library's placeholder limits. **This is net-delay back-annotation, not timing-check verification** — the setup/hold question is item 5's. |
| 5 Corner verification | **met** | **Cited and passing at all 18 ratified corners under DR-0021** (issue #520). `block-manifest.json` cites two envelopes: the DR-0021 propagated-clock STA re-grade run `verification/records/sta-corner-sweep/artifacts/20261214-060400-cf4ab83/sta-dr0021-results.json` (record `20261214-060400-cf4ab83`, produced by klt 0.10.0 in a throwaway environment since the pinned 0.8.0 rejects a per-corner period map) and the existing item 7 functional-verification envelope `verification/records/gate-level-sim/artifacts/20261027-050100-163f791/klt-functional-verification-sdf-run1.json`. All 18 corners report `clock_mode: "propagated"`, `timing_status: "constrained"`, non-negative setup and hold slack, and **0 setup and 0 hold violations**. At the seven revised `ss` corners, setup slack is +0.00387 to +0.00869 ns (the round-up remainder only); at `ss_n40C_1v28` it is +0.01511 ns; at the ten 100 MHz corners it is +1.41285 to +6.83826 ns; hold slack is +0.23018 to +2.14828 ns. **Disclosed limitations (DR-0021)**: the margins at the seven revised slow corners are thin and have **no SPEF** and **no clock uncertainty** (see "Item 5's timing disclosure" below). |
| 11 Power delivery (structural) | **met** (issue #235) | Compound entry: `layout/erc/modexp-erc-supply-report.json` (`erc_finding_count: 0`, `VPWR`/`VGND` one island each, the `nwell_tap` tie in `erc_coverage.checked`, input pinned to the current GDS) + the item-4 LVS report (`power_connectivity.status: match`) + the item-2 flow run's P&R envelope `20261027-013900-98bf55d/par-run1-output.json` (`power.pdn: true`, `tapcell_master: sky130_fd_sc_hd__tapvpwrvgnd_1`, straps met1/met4/met5 inside the spec's stackup). **Disclosure:** only the n-well tie is computed; the p-substrate tie is not expressible non-degenerately on this klt (see `layout/erc/README.md`). |
| 1 Design sources | **met** | Tool-produced attestation `evidence/item-1-design-sources.json` (`attestation.producer: klt signoff --attest`), bound to `inventory-item1.json` (RTL + flow recipe + the two netlists derived from it). Re-attested by `klt signoff --attest 1` over `inventory-item1.json` (issue #266): sources present, and both derived netlists pass `check_netlist_freshness.py` (hash-binding, not re-synthesis; see above). |
| 2 Layout | **met** | `evidence/item-2-layout.json`, bound to `layout/modexp.gds` (same hash the DRC citation pins). Issue #232 regenerated `layout/modexp.{def,gds,v}` from the committed flow and **observed** reproduction: two sequential `flow/run-par.sh` runs gave byte-identical GDS, DEF and as-built netlist (record `verification/records/place-and-route/records/20261027-013900-98bf55d.md`). The claim is bounded to one host and OpenROAD build; it is not a cross-host claim. The envelope's `status: pass` is the repo's own hand-written attestation of that audit, unlike items 1/9/10's tool-produced `--attest` envelopes (see "Citation policy" below). |
| 9 Testbenches shipped | **met** | `evidence/item-9-testbenches.json`, bound to `inventory-item9.json` (testbenches present, a reduced cold-start run of the cross-check that exits 0, PDK and tool pins). `evidence/testbenches.md` remains the human-readable claim-to-testbench map. Tool-run checks (DRC/LVS/STA) are outside the claim. The gate-level simulation is not in the cold start (needs the PDK). |
| 10 Repo hygiene | **met** | `evidence/item-10-repo-hygiene.json`, bound to `inventory-item10.json` (README, LICENSE, spec, environment doc, CI workflow present; `check_pins.py`, `check_records.py` and `bash -n scripts/setup-env.sh` exit 0). `evidence/repo-hygiene.md` remains the human-readable checklist. CI-run success is not an inventoried check (it needs forge access). |
| 6 Monte Carlo | `not_applicable` (`t1_not_applicable_count: 1`) | This block's ratified spec has **no statistical spec row** (functional correctness, Fmax, timing closure — none statistical), stated explicitly per the tier doc rather than left implicit; there is no Monte-Carlo claim to evidence. The manifest cites the bound spec row index (`evidence/modexp-spec-rows.json`) and statement (`evidence/item-6-na-statement.json`) by content hash, graded by the pinned klt 0.8.0 (klayout-tools#2865, PR #3200). `run-signoff.sh` also refuses to run if `spec/modexp.md` changed without re-deriving the index, or if spec and statement row ids differ. If a statistical spec row is ever ratified, this item must be re-evaluated. |
| 8 Characterization | **met** | `evidence/item-8-characterization.json`, bound to `evidence/characterization.md` (issue #205): every row of the ratified spec table with a verdict or "reported, no ratified bound" and its record id, Fmax and setup/hold slack at all 18 corners, synthesized and routed area, and one power estimate at `tt_025C_1v80` (record `power-estimate/20261027-014000-98bf55d`; stated default activity, no parasitics, one corner). The report carries the item 5 DR-0021 per-corner pass with its thin-margin / no-SPEF / no-clock-uncertainty caveats, and states the item 4 LVS `match` read from the committed report with its engine and scope caveats (netgen's gate-level leg, and `power_connectivity` being pin-to-net consistency rather than rail continuity). The envelope is generated and checked by `gen_characterization_envelope.py`. |

## Citation policy (what is cited, and why the rest is deliberately not)

Before klt 0.7.0, `klt signoff` graded items 1, 2, 9 and 10 on *"some passing
envelope was cited"*, not on topical relevance, and rejected `generic`
evidence for them; the only way to turn them green was to borrow an unrelated
passing envelope, which this manifest refused to do (issue #165's first
attempt, PR #166, concluded "no honest citations" on that basis).
klayout-tools 0.7.0 (klayout-tools#2718) accepts an **artifact-anchored
`generic` envelope** for these four: it declares `t1_item`, names the audited
artifact in `provenance.input.path` with its `content_hash`, and the manifest
pins the same hash; the grader re-hashes the artifact (`input_verified`), so
editing the audited bytes turns the row `stale_evidence` and the CI `--check`
fails.

- **Item 1 / 9 / 10** are bound to the attestation inventories
  (`inventory-item{1,9,10}.json`) and their envelopes are produced by
  `klt signoff --attest` (klt 0.8.0), which runs the item's mechanical checks.
  The hand-written `kind: generic` envelopes of issue #165 carried no
  `attestation` block and ran no check; the current tiers doc no longer
  accepts that form as the item's evidence. The `.md` records under
  `evidence/` are kept as human-readable context and are no longer graded.
  Editing an inventory means re-attesting (envelope) and re-pinning the
  inventory hash in `block-manifest.json` in the same change; the report is
  regenerated with `run-signoff.sh`.
- **Item 2** is bound to the committed routed GDS itself. Its envelope
  attests `status: pass` since issue #232, which observed bit-identical
  regeneration (record `20261027-013900-98bf55d`); until then it attested
  `fail` (the run behind the previous GDS could not be reproduced, issue #55,
  decision record 0006).
- For item 2 `status: pass` is the attestation of the audit, not a tool
  measurement (it is still a hand-written envelope; no `--attest` producer exists for it). A borrowed native envelope is never used for them.
- **Items 6 and 8** are both cited now, each pinned by `content_hash` in
  `block-manifest.json`: item 6 by a `not_applicable` block naming
  `evidence/modexp-spec-rows.json` and `evidence/item-6-na-statement.json`,
  item 8 by `evidence/item-8-characterization.json`. They grade
  `not_applicable` and **met** respectively — `not_applicable` is not `met`,
  and **items 4, 5, and 11** grade **met**, reaching **tier `T1`** (10 met, 1 not applicable). Reasons for all five are in the table
  above.

Freshness pins (`content_hash`) are set on every citation whose envelope
carries a checkable input hash. Item 3 pins the DRC report's input layout
hash (`sha256:cc970173…`, the current `layout/modexp.gds` as DRC'd by record
`20261027-013910-98bf55d`). Item 4's LVS report is cited by bare path in
`block-manifest.json`, yet freshness is still machine-checked: the report
itself populates `provenance.input.content_hash` (the as-built netlist,
`sha256:c8e432f3…`), which `klt signoff` re-hashes — `tier-report.json`
reports `input_verified: true` for item 4 (regenerated by issue #233).
Item 7's `functional-verification` envelope has no provenance block by
design (that verb's verdict depends on no PDK and no deck), so no pin is
possible there either — pinning it is documented upstream to always render
`stale_evidence`.

**Manifest key gotcha:** for a non-`mixed-signal` manifest, per-kind item
keys must be the **bare** item id (`"7"`), not the partition-qualified
`"7.digital"` the upstream manifest docs describe — a partition-qualified
key on a pure-`digital` manifest is silently ignored by the grader
(renders `no_evidence` instead of grading the cited evidence). Filed
upstream as klayout-tools#2362.

## Item 3's DRC coverage disclosure (reported, not graded — read it here)

The grader renders item 3 `met` on `status: clean` alone; the deck-coverage
caveats travel with the claim, not the verdict. The coverage figures are
**not hand-copied here** — the cited envelope's own `coverage` block is the
source of truth, read it there: `layout/drc/modexp-drc-report.json`, also
surfaced verbatim in `verification/signoff/tier-report.json`'s item 3
`citation.coverage` (kept fresh by `run-signoff.sh --check` in CI). As of
this report it lists **20 `deck_scope` chapters** — a **curated starter
subset** of the sky130 DRM, not the full design rule manual; "clean" is
measured inside that scope (`layout/drc/README.md`) — plus **18
`layers_in_stream_without_rules`** and **47 `rules_skipped`**. A deck update
changes those lists in the report without this file noticing, which is the
point: one source of truth instead of a copy that silently rots.

Item 7's `body_bias` disclosure does not apply to the current citation:
that field rides a `klt pex` report, and item 7's citation here is a
`functional-verification` envelope (the dropped-`TIMINGCHECK` caveat in the
table above is this item's honest disclosure instead).

## Item 5's timing disclosure (reported, not graded — read it here)

The grader renders item 5 `met` on the cited STA and functional-verification
envelopes. What the verdict does **not** carry, and what anything citing this
row must:

- **The periods are DR-0021's (with eleven carried forward from DR-0020), per
  corner**, and the grader neither echoes nor compares them (tracked as
  klayout-tools#9645; neither the pinned 0.8.0 nor 0.10.0 echoes them). Read
  them from the cited record's request and from each `corners[].clock_targets`
  in the envelope: 10.0 ns at ten corners, 40.34 ns at `ss_n40C_1v28`, and
  10.22 ns to 27.32 ns at the seven revised slow-silicon corners. The grader
  would render the same corners `met` at a slow enough clock, which is why the
  review reads the request.
- **The clock is propagated** in the cited run (`clock_mode: "propagated"`,
  130 clock sinks), so its numbers include the clock tree's insertion delay
  and skew. All 18 corners close with 0 setup and 0 hold violations; hold
  slack is non-negative at all 18 (worst +0.23018 ns).
- **Thin margins, no SPEF, and no clock uncertainty (DR-0021).** At the seven
  revised slow corners, setup slack is +0.00387 to +0.00869 ns (the round-up
  remainder only). None of these runs has a SPEF (`spef_path: null`,
  `parasitics_source: "none"`) or clock uncertainty: they time against
  LEF/DEF-derived parasitics rather than an extracted or routing-estimated
  basis, which makes them **optimistic**. They are not SPEF-annotated signoff
  numbers and leave no allowance for wire parasitics.
- **17 endpoints are unconstrained at every corner** (`done`,
  `result[0..15]`: the request carries no I/O delays), so
  `constraint_completeness` is `incomplete` everywhere; the pinned grader
  does not grade it.
- **Electrical limit checks are reported, not graded**: the cited envelope's
  `electrical_checks` lists max-transition and max-capacitance violations at
  `ss_n40C_1v60` and `ss_n40C_1v60_ccsnoise`. No T1 item grades them and no
  claim is made about them.

Full record: `verification/records/sta-corner-sweep/records/20261214-060400-cf4ab83.md`.

## Running it

```bash
# needs klayout-tools at the pinned release (KLT_VERSION in scripts/klt-pin.sh), e.g. a throwaway venv:
#   . scripts/klt-pin.sh && uv venv /tmp/v && uv pip install --python /tmp/v/bin/python "klayout-tools==${KLT_VERSION}"
KLT=/tmp/v/bin/klt ./verification/signoff/run-signoff.sh          # regenerate tier-report.json
KLT=/tmp/v/bin/klt ./verification/signoff/run-signoff.sh --check  # what CI runs
```

CI (`.github/workflows/ci.yml`, `signoff` job) installs the pinned klt
and runs `--check`: a manifest citing an artifact that has since
changed (hash pin no longer matches) or any un-regenerated report drift
fails the build rather than rotting. The report leg shares its klt pin
with the PDK-heavy legs; it is tracked in `docs/environment.md`.

Paths inside `block-manifest.json` are relative to the repository root;
the runner always executes `klt signoff` from the root. `source_doc` in
the committed report is the root-relative literal for the same reason.

## Guide docs-maintenance PRs: `.loom/docs-post-stage.sh` re-attests item 10

Loom's Guide docs-maintenance tick stages `README.md` whenever it detects
architectural changes, and `README.md` is one of the five paths item 10
attests by content hash. Nothing on that path re-attested item 10, so every
such PR failed the `signoff` job's `Re-attest T1 item 10` step on the stale
`README.md` hash while `fresh_status` still read `pass` (issue #740; seen on
PR #738).

The repo now installs Loom's post-stage hook for that tick,
`.loom/docs-post-stage.sh` (the contract is Loom's, `guide-documents.md`,
"Post-stage hook"). The tick runs it in the docs worktree after staging its
files and stages the paths it prints. The hook:

- does nothing (exit 0, no output) unless a staged path is in this item's
  `hygiene` list. The list is read from the index's copy of
  `inventory-item10.json`, never
  mirrored in the hook, so a path added to the inventory is covered without
  an edit to the hook; of the tick's staging set only `README.md` is in the
  list today;
- otherwise re-runs `klt signoff --attest 10` on the pinned klt
  (`KLT_VERSION` from `scripts/klt-pin.sh`: `$KLT` when it is set and its
  `--version` answers the pin, else `uvx --from "klayout-tools==$KLT_VERSION"`;
  never the host's `klt`). On the `uvx` path an unset `UV_TOOL_DIR` becomes a
  scratch directory, and so does an unset `UV_CACHE_DIR` when the default
  cache is not writable (a runner with a read-only home). It then prints
  `verification/signoff/evidence/item-10-repo-hygiene.json` for the tick to
  stage. The PR then carries its own re-attestation and CI's `--check` reads
  `status: match` on the first push;
- refuses, once triggered, the inventory or any `hygiene` path that differs
  from the index (edited, deleted or untracked), whether or not the tick
  staged it: klt hashes the worktree copy of all of them, which the PR would
  not carry;
- exits non-zero when the attestation fails, so the tick opens no PR. A PR
  carrying the regenerated envelope leaves the docs-only fast path for a
  full review, by Loom's design.

Regenerating the envelope changes no manifest pin: `block-manifest.json`
pins the inventory's hash, not the envelope's, so no re-pin and no
`tier-report.json` regeneration is needed. The hook's self-test is
`verification/test_docs_post_stage.py` (stub `klt` and `uvx`, no network).
A hand-written PR that edits an inventoried file still re-attests by hand,
as described above.
