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
  [`docs/design-evidence-tiers.md`](https://github.com/2AMLogic/klayout-tools/blob/v0.10.15/docs/design-evidence-tiers.md)
  **bundled inside the pinned `klayout-tools==0.10.15` wheel**
  (`klayout_tools/data/design-evidence-tiers.md`, sha256
  `4a1c43fa4e3860646d346eff3a580a74ad2799dae86804e669b5d8bd3c11888b` ; this
  directory once vendored an earlier revision as `design-evidence-tiers.md`,
  retained in Git history). `run-signoff.sh` passes no `--tiers-doc` and
  clears an inherited `KLT_TIERS_DOC` override, so the graded invocation
  always reads the pinned wheel's copy. The report's
  `source_doc_content_hash` pins the graded checklist bytes either way.
  A checklist revision now arrives with a klt pin bump — re-run
  `./run-signoff.sh` on the new pin and commit the refreshed report — rather
  than as a doc edit in this repo.
- `tier-report.json` — the committed output of `klt signoff --manifest
  block-manifest.json --format json` on the pinned klt
  (`klayout-tools==0.10.15`, see `docs/environment.md`). Regenerate with
  `KLT=<path to a klt 0.10.15> ./run-signoff.sh`.
- `inventory-item{1,9,10}.json` — the versioned attestation inventories
  (`schema_version: 1`) for items 1, 9 and 10. The envelopes
  `evidence/item-{1,9,10}-*.json` are **produced by**
  `klt signoff --attest N --inventory inventory-itemN.json -o <envelope>`
  (run from the repo root, on klt 0.10.15 with `cocotb==2.1.0` and `iverilog` on
  the path for item 9's cold start); do not hand-edit them. CI re-attests each
  with `--check` (the `signoff` job), so a changed inventoried file or a
  changed check outcome fails the build. Re-attest after editing any
  content-pinned inventoried file (e.g. `rtl/modexp.v`, `spec/modexp.md`).
  Item 10 declares three files with klt's other entry forms (issue #777):
  `README.md` and `docs/environment.md` are `attest: presence` (they must
  exist; their bytes are not recorded), and `.github/workflows/ci.yml` is
  `attest: yaml` (the parsed workflow is pinned, so a change to a job or step
  drifts it and a comment-only edit does not).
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
  by the manifest (item 6).
- `run-signoff.sh` — the runner (and the `--check` gate CI runs). Uses `$KLT`,
  else `klt` on `PATH`, and refuses any build whose `--version` is not
  `klt <KLT_VERSION>` (sourced from `scripts/klt-pin.sh` — the shared PyPI
  release pin read by `scripts/setup-env.sh`, CI, and `flow/stage-par-corners-fleet.py`;
  a `.devN+g<sha>` git build is refused too).

## Current verdict

`tier-report.json` is the verdict, and this page keeps no copy of it. To read
it as text, with each item's status, cited evidence and hash check, run this
from the repository root on the pinned klt:

```bash
klt signoff --manifest verification/signoff/block-manifest.json
```

What the verdicts do not cover:

- **Item 2:** reproduction was observed on one host and one OpenROAD build
  (`layout/README.md`).
- **Item 3:** see "Item 3's DRC coverage disclosure" below.
- **Items 4 and 11:** LVS shows pin-to-net connectivity, not rail continuity,
  and the grader cannot tell whether the cited LVS run matches the current
  deck (`docs/signoff-claim.md`). Item 11's substrate check proves at least one
  tap reaches `VGND`, not every tap (`layout/erc/README.md`).
- **Item 5:** see "Item 5's timing disclosure" below.
- **Item 6** is `not_applicable`, not `met`: the ratified spec has no
  statistical row (`evidence/item-6-no-statistical-rows.md`). A new statistical
  row would reopen it.
- **Item 7:** the cited run exercises no net delay and is not timing-check
  verification (`verification/gate-level/README.md`).
- **Item 9:** the cold start is a 5-case cross-check at `WIDTH=4`. It runs no
  gate-level simulation, DRC, LVS or STA.
- **Item 10:** whether CI passed is not checked, because that needs forge
  access.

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
editing the audited bytes turns the item `stale_evidence` and the CI `--check`
fails.

- **Item 1 / 9 / 10** are bound to the attestation inventories
  (`inventory-item{1,9,10}.json`) and their envelopes are produced by
  `klt signoff --attest` (the pinned klt), which runs the item's mechanical checks.
  The hand-written `kind: generic` envelopes of issue #165 carried no
  `attestation` block and ran no check; the current tiers doc no longer
  accepts that form as the item's evidence. The `.md` records under
  `evidence/` are kept as human-readable context and are no longer graded.
  Editing an inventory means re-attesting (envelope) and re-pinning the
  envelope's input hash in `block-manifest.json` in the same change (the
  `manifest entry:` line `--attest` prints: the inventory's hash for items 9
  and 10, and for item 1 the digest over the inventory and every file in it,
  so an RTL or netlist edit re-pins item 1 too); the report is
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
  item 8 by `evidence/item-8-characterization.json`.

Freshness pins (`content_hash`) are set on every citation whose envelope
carries a checkable input hash. Item 3 pins the DRC report's input layout
hash (`sha256:cc970173…`, the current `layout/modexp.gds` as DRC'd by record
`20261230-194227-db460aa`). Item 4's LVS report is cited by bare path in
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
this report it lists **23 `deck_scope` chapters** — a **curated starter
subset** of the sky130 DRM, not the full design rule manual; "clean" is
measured inside that scope (`layout/drc/README.md`) — plus **18
`layers_in_stream_without_rules`** and **58 `rules_skipped`**. A deck update
changes those lists in the report without this file noticing, which is the
point: one source of truth instead of a copy that silently rots.

Item 7's `body_bias` disclosure does not apply to the current citation:
that field rides a `klt pex` report, and item 7's citation here is a
`functional-verification` envelope (the item 7 limits above are this item's
honest disclosure instead).

## Item 5's timing disclosure (reported, not graded — read it here)

The grader renders item 5 `met` on the cited STA and functional-verification
envelopes. What the verdict does **not** carry, and what anything citing this
item must:

- **The measured result and its limits are stated in the signoff claim and
  are not hand-copied here.** Read the "Multi-corner timing (T1 item 5)"
  section of [`docs/signoff-claim.md`](../../docs/signoff-claim.md): it
  states the cited run's measured setup and hold slack, that run's limits,
  the SPEF-annotated result on the same layout, and the port and reset timing
  that later records measure. A new timing record is added there, not here.
- **The periods are DR-0021's (with eleven carried forward from DR-0020), per
  corner**. The tier report lists all 18 applied periods in item 5's
  `citation.detail.corner_clock_targets`
  ([`tier-report.json`](tier-report.json)) but does not grade them against
  DR-0021. Compare them there: 10.0 ns at ten corners, 40.34 ns at `ss_n40C_1v28`, and
  10.22 ns to 27.32 ns at the seven revised slow-silicon corners. The grader
  would render the same corners `met` at a slow enough clock, which is why the
  review compares the periods.
- **17 endpoints are unconstrained at every corner of the cited envelope**
  (`done`, `result[0..15]`: its request carries no I/O delays), so
  `constraint_completeness` is `incomplete` everywhere; the pinned grader
  does not grade it.
- **Electrical limit checks are reported, not graded**: the cited envelope's
  `electrical_checks` lists max-transition and max-capacitance violations at
  `ss_n40C_1v60` and `ss_n40C_1v60_ccsnoise`. No T1 item grades them and no
  claim is made about them.

Full record of the cited run: `verification/records/sta-corner-sweep/records/20261214-060400-cf4ab83.md`.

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
