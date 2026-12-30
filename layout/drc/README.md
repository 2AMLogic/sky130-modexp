# layout/drc

`klt drc` run against the routed GDS (`layout/modexp.gds`, from #7). See
`docs/signoff-claim.md` for the overall DRC/LVS claim this substantiates and
the deck's documented coverage gaps.

## Contents

- `modexp-drc-report.json` — the full `klt drc --deck sky130 --format json`
  report for the committed `layout/modexp.gds`, including the `coverage` block
  and `provenance` (deck `content_hash`, `klt`/`klayout` versions, input
  `content_hash`).

## Reproducing cold

```bash
./scripts/setup-env.sh && source .venv/bin/activate
klt drc layout/modexp.gds --deck sky130 --format json
```

Exit code `0` (`status: "clean"`), 0 violations.

## Current result (issue #232): CLEAN — 0 violations

Taken from `modexp-drc-report.json`:

- `status`: `"clean"`, `violation_count`: `0`.
- Input (`layout/modexp.gds`) `content_hash`:
  `sha256:cc970173409a1fcb28f6bc8c1c916f90d0f5fedf88fff3690cb91102f2734372`.
- Deck (`sky130`) `content_hash`:
  `sha256:35f4e081620dbf5416ec0cdc3982552344c33d7a28a6c2027a001d6ff79a99e8`.
- `klt` `0.10.15` (the `scripts/klt-pin.sh` release), klayout `0.30.14`.

## The PDK's own decks (issue #790)

The two KLayout decks the pinned sky130A PDK ships were run on the same GDS
through `klt drc --engine klayout`: `sky130A_mr.drc` (FEOL, BEOL, off-grid and
seal-ring checks on) reports 0 violations in 256 rule categories, and
`met_min_ca_density.lydrc` reports 0 violations. The second is a
maximum-density check only and says nothing about a minimum-density or
CMP-fill requirement. Record
`verification/records/drc-lvs/records/20261224-111617-aca46a5.md` holds the
numbers, the negative controls and the bounds; `docs/signoff-claim.md`'s
"Deck coverage gaps" carries the summary. Nothing here replaces the curated
report above, which stays the committed artifact of this directory.

Issue #797 then turned the deck's floating-metal group on as well
(`floating_met=true`): 0 violations in 261 rule categories on the same GDS,
`m1.x` to `m5.x` reporting 0 with a planted floating shape on each metal
reported at its location. Record
`verification/records/drc-lvs/records/20261225-190204-47d7390.md`.

## Deck coverage

The deck is a curated subset of the sky130 design rules, not the full design
rule manual. `klt deck info --format json` reports the installed build's own
current coverage; `docs/signoff-claim.md`'s "Deck coverage gaps" section lists
the documented gaps.

## Evidence record

The DRC run for this GDS is
`verification/records/drc-lvs/records/20261230-194227-db460aa.md`; its
artifact report is byte-identical to `modexp-drc-report.json`. The LVS record
for the same GDS hash is `20261027-030000-1c651cc`. Records are
append-only (`verification/README.md`); each names the one it supersedes.

## History

Earlier results (the 10-violation run of issue #8, the clean run of issue #55,
the 234 `nwell` violations of issue #79 and their closure in issue #81) are
preserved in `verification/records/drc-lvs/` (per-run reports and
`classification.json`), in `git log -- layout/drc/README.md`, and in the "DRC"
section of `docs/signoff-claim.md`.
