# Roadmap

`sky130-modexp` takes an RSA modular-exponentiation core from RTL to a
DRC/LVS-clean GDS on sky130 with the open digital flow, and reports every
place where klayout-tools (`klt`) gets in the way.

Status as of 2026-12-25, `main` @ `e02ef08`.

This page is the hand-written direction. The live
[issues](https://github.com/2AMLogic/sky130-modexp/issues) and
[pull requests](https://github.com/2AMLogic/sky130-modexp/pulls) are the
queue and the merge history, and `verification/signoff/tier-report.json` is
the graded verdict of record; where they disagree with this page on a fact,
they win.

## Where it stands

The graded T1 report (`verification/signoff/tier-report.json`, regenerated
by `verification/signoff/run-signoff.sh`, checked in CI) reads **10 of 11
items met, 1 not applicable, 0 unmet**:

| T1 item | Verdict | Evidence |
|---|---|---|
| 1 Design sources | met | `verification/signoff/evidence/item-1-design-sources.json` |
| 2 Layout | met | `verification/signoff/evidence/item-2-layout.json` |
| 3 DRC clean | met | `layout/drc/modexp-drc-report.json`; deck gaps listed in `docs/signoff-claim.md` |
| 4 LVS clean | met | `layout/lvs/modexp_lvs_report.json` (DR-0012) |
| 5 Full corner verification | met | `verification/records/sta-corner-sweep/artifacts/20261214-060400-cf4ab83/sta-dr0021-results.json` |
| 6 Statistical claims | not applicable | bound statement, no statistical spec row |
| 7 Post-layout verification | met | SDF-annotated gate-level regression; `TIMINGCHECK` not annotated, disclosed |
| 8 Characterization report | met | `verification/signoff/evidence/item-8-characterization.json` |
| 9 Testbenches shipped | met | `verification/signoff/evidence/item-9-testbenches.json` |
| 10 Repo hygiene | met | `verification/signoff/evidence/item-10-repo-hygiene.json` |
| 11 Power delivery (structural) | met | `layout/erc/modexp-erc-supply-report.json` |

Item 5 changed meaning, not only verdict. It is met against the **ratified
per-corner targets**, not against 100 MHz at every corner. DR-0020 scoped the
100 MHz Clock row to the corners where it is measured to close and held the
ss corners to their measured Fmax; DR-0021 moved seven slow-corner periods
to their propagated-clock measurements. Both are `ratified` by the operator.
The earlier probes (DR-0011, DR-0013 to DR-0016, DR-0019) did not close
100 MHz at the binding corner `ss_n40C_1v28`, and that remains true; the
number the block is held to at that corner is now the measured one. Setup
margins at the seven revised corners are thin, and the sweep used no SPEF or
clock uncertainty (`README.md`, `docs/signoff-claim.md`). The SPEF run has
since been done: [record
`20261221-170000-977d117`](../verification/records/sta-corner-sweep/records/20261221-170000-977d117.md)
times the same layout with its extracted SPEF, and eight of the 18 corners
miss setup, with slack from -1.44350 ns at `ss_100C_1v60` to -6.06777 ns at
`ss_n40C_1v28`. The other ten corners still meet their periods. Item 5 stays
graded on the no-SPEF run, and what the block is held to at the eight
corners is the operator's choice
([DR-0024](../spec/decision-records/0024-the-eight-slow-corner-periods-miss-setup-under-the-extracted-spef-and-the-choice-is-the-operators.md),
`proposed`). Read those before quoting item 5.

Each decision record's status is in its own header; `spec/README.md` has the
one-line command that lists them all. This page names only the records its
open questions depend on.

On the ladder in `spec/modexp.md`: RTL + bit-exact verification, synthesis
baseline, and DRC/LVS-clean GDS are evidenced, and so is timing closure
against the ratified per-corner targets, on a run without parasitics (see
above). Shuttle seat and measured silicon have not started (`measurements/`
holds only a `README.md`).

## Now

See the [open issues](https://github.com/2AMLogic/sky130-modexp/issues) for
the current queue.

1. **Ratify or decline DR-0018, DR-0019, DR-0022, DR-0024 and DR-0026.**
   These five are the records this page's open questions depend on: DR-0018
   and DR-0019 gate the entry-constant and pipelined-halves work under Later,
   DR-0022 is the live evidence for the 18-corner sweep, DR-0024 decides what
   the block is held to at the eight corners that miss setup with the
   extracted SPEF (the silicon-path question under Later), and DR-0026
   decides whether the interface contract carries the measured input and
   `rst_n` hold windows. Read DR-0027 with DR-0024: a second extractor
   confirms the eight misses and finds a ninth corner short at `max` RC.
   DR-0023 (`result` while the core is busy) and DR-0025 (the priced
   side-channel closures, none adopted) are `proposed` too and pick nothing;
   read them before integrating the block and with the silicon-path question
   under Later. Done when each of the five carries a final status through the
   two-key step. Operator decision, not agent work.

## Next

- **Mint a fresh width-cross-check record through the artifact store**
  (#224). Done when a real `cross_check.py --mint-record` run writes a
  manifest whose every `uri` starts `artifact:` and `klt artifact verify`
  exits 0. The blocker #315 is closed; the hold now waits on the first
  deliberate mint campaign tracked at `2AMLogic/2am#5553`. The mint is
  permanent, so no Builder picks it up before then.
- **Correct the `cross_check_tb.py` docstring** (#374), which still says it
  is driven by cocotb's Runner API. Held as `loom:blocked`; per #224 it
  needs a superseding record in the same PR.

## Later

- **Silicon path.** Shuttle seat and measured silicon. Question: is the block
  submitted on the ratified per-corner targets, given that item 5 is met
  against DR-0020/DR-0021 rather than 100 MHz everywhere, and that the
  extracted-SPEF run misses setup at eight corners (DR-0024, under Now)?
- **`WIDTH=32`.** `spec/modexp.md` Decision 1 defers it until a bit-exact
  run at 32 passes with 0 mismatches. Question: does it pass unchanged, and
  can the record be minted (see #224)?
- **Entry-constant source and pipelined halves** (DR-0018, DR-0019). Only
  relevant if the operator reopens the single-cycle kernel decision.

## Blocked and waiting

- **Operator decisions:** the five ratifications under Now; #224 (when the
  first mint campaign runs).
- **Infrastructure:** #184 (audit host lacks Python and Icarus).
- **Held:** #374 (`loom:blocked`).

## Not planned

- Dropping corners to make item 5 pass (DR-0004, DR-0007). DR-0020 scopes
  the clock target per corner; it does not remove any of the 18 corners.
- Landing the 17-of-18 bit-serial re-spin (DR-0007).
- Any number-to-number comparison with externally published cell counts
  (`docs/baseline.md`, `CLAUDE.md`).
