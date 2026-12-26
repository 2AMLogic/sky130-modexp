# flow

Synthesis and place-and-route recipes (Yosys, OpenROAD), driven through
`klt`. Two committed request documents, run in sequence:

1. `synthesize-modexp.json` — `klt synthesize` (Yosys), unconstrained,
   giving **717** instances under the pinned toolchain. `docs/baseline.md`'s
   682-cell figure was measured with klt 0.2.0 and is *not* reproduced by the
   pinned klt (see `docs/baseline.md#the-measurement` and record
   `20261015-210722-a4653a5`).
2. `par-modexp.json` — `klt place-and-route` (OpenROAD), the nominal-corner
   (`tt_025C_1v80`), 100 MHz-constrained floorplan → place → cts → route run
   whose artifacts land in `layout/` and whose measurements are recorded
   under `verification/records/place-and-route/`.

## Cold start

```bash
./scripts/setup-env.sh          # provisions klt, sky130A (ciel), openroad
source .venv/bin/activate

# 1. Synthesize (unconstrained; 717 instances under the pinned klt --
#    docs/baseline.md's 682 is the klt 0.2.0 figure)
PDK=sky130A klt synthesize flow/synthesize-modexp.json --format json

# 2. Retained no-op at the current pin (issue #308). klayout-tools#854 is
#    fixed in the pinned klt, which emits real sky130_fd_sc_hd__conb_1 tie
#    cells itself, so this finds no bare literal and copies the netlist
#    through unchanged. Still run it: flow/par-modexp.json names the
#    _tied.v path as its input (as does flow/run-corner-sweep.sh), and
#    those bytes are hashed by live evidence records. See "Known upstream
#    gaps" below.
python3 flow/tie_constants.py \
  flow/.klt/synthesize/modexp_synth.v \
  flow/.klt/synthesize/modexp_synth_tied.v

# 3. Place and route (nominal corner, 100 MHz, seed pinned in the request).
#    Use the wrapper, not bare `klt place-and-route`: it captures the DEF,
#    the GDS AND the as-built post-route netlist (`verilog_path`) into one
#    directory and fails if any of the three is missing.
flow/run-par.sh <out_dir>
```

**Commit the as-built netlist (issue #139, decision record 0006).** Every
P&R run whose DEF/GDS may be committed must commit its `verilog_path`
netlist (`modexp.v`) and the raw `par-output.json` envelope alongside them,
so always run `flow/run-par.sh` for a run you intend to pin: it captures
the DEF, GDS, as-built netlist and envelope into one directory and fails if
any is missing. The committed `layout/modexp.{def,gds,v}` were produced
that way and the flow was shown reproducible — two sequential
`flow/run-par.sh` runs gave byte-identical outputs (issue #232, record
`verification/records/place-and-route/records/20261027-013900-98bf55d.md`).

Step 3's artifacts land in `flow/.klt/place-and-route/` (gitignored scratch,
like every other `klt` working directory — see `.gitignore`'s `.klt/`
entry): `modexp.def` / `modexp.gds`, one `pnr_modexp_<stage>.tcl` script and
`<stage>.odb` checkpoint per stage, and the per-stage `-metrics` JSON dumps.
The committed copies of the routed DEF/GDS (with their provenance) live in
`layout/`; the measurement is recorded under
`verification/records/place-and-route/`.

## Re-running a single corner, or the full ratified corner set

`flow/par-modexp.json` is pinned to the nominal corner
(`tt_025C_1v80`) that Decision 2 of
`spec/decision-records/0001-input-domain-interface-and-corner-matrix.md`
holds the 100 MHz Phase 2 target to; that record's Decision 4 corner matrix
(all eighteen installed `sky130_fd_sc_hd` liberty corners) is the full
ratified set. Each kind of corner analysis has one entry point:

- **Nominal single build**: `flow/run-par.sh <out_dir>` (Cold start step 3
  above), which runs `flow/par-modexp.json` exactly as committed.
- **Timing the committed layout at every corner**: the standalone STA sweep
  in [Multi-corner STA of the committed layout](#multi-corner-sta-of-the-committed-layout)
  below — one `klt sta` request against `layout/modexp.def`, no P&R.
- **Physical rebuild per corner** (a fresh `floorplan → place → cts →
  route` at each corner, so eighteen differently-placed designs rather than
  one layout re-timed): one `klt` multi-corner `place-and-route` request,
  [`flow/par-modexp-corners.json`](par-modexp-corners.json)
  (`pdk.rebuild_corners` = all eighteen corners), run on the batch fleet —
  never a hand-run loop (decision record
  [0009](../spec/decision-records/0009-openroad-legs-requalified-under-open-pdks-f6eeac7.md)
  §3). See [Fleet run of the corner rebuild](#fleet-run-of-the-corner-rebuild-par-modexp-cornersjson)
  below. That run re-qualified the sweep under the current PDK: record
  [`20261219-181017-9a0e7d6`](../verification/records/place-and-route/records/20261219-181017-9a0e7d6.md)
  (issue
  [#211](https://github.com/2AMLogic/sky130-modexp/issues/211)).

**Archived: `flow/run-corner-sweep.sh`.** The per-corner rebuild loop
behind record
[`20260816-072918-d8eafca`](../verification/records/place-and-route/records/20260816-072918-d8eafca.md)
is kept deliberately (the [#369](https://github.com/2AMLogic/sky130-modexp/issues/369)
retention ruling) but **archived/frozen**: kept for the record, not the
recommended path — a fresh 18-corner rebuild goes through the batch request
above, not through re-running this loop. It is how issue #56's "how much of
the slow-corner gap is mapping-attributable" question was answered (that
one genuinely needed per-corner rebuilds): the *same* IO/clock/seed request
as `flow/par-modexp.json` at every corner in the Decision 4 matrix, each
corner an independent `klt place-and-route` run, under a revised,
mapping-only floorplan (utilization 55%, `core_margin_um` 2) explored per
`spec/decision-records/0002-slow-corner-timing-closure-and-mm-red-critical-path.md`
Decision 3's named first step. That floorplan lived only in the archived
script until `flow/par-modexp-corners.json` carried it into the multi-corner
request; `flow/par-modexp.json` itself is left byte-identical, at the 35%/4
floorplan that produced the committed
`layout/modexp.def`/`layout/modexp.gds`, because live evidence records
hash its content. The record's "Run configuration" is the replay recipe;
its artifact directory holds the raw
[`corner-sweep-results.json`](../verification/records/place-and-route/artifacts/20260816-072918-d8eafca/corner-sweep-results.json)
and the frozen copy of the script that produced it,
[`run-corner-sweep.sh`](../verification/records/place-and-route/artifacts/20260816-072918-d8eafca/run-corner-sweep.sh).
The live script no longer matches that frozen copy. Since
[#211](https://github.com/2AMLogic/sky130-modexp/issues/211)
it takes the design from `DESIGN` (else the stem of the repo's one
`rtl/*.v`), the repository root from `$REPO_ROOT` (else `git rev-parse
--show-toplevel`) and `klt` from `$KLT`, through the same
[environment variables and shared helper](../docs/environment.md#reusing-the-scripts-from-another-depth-common-copies)
the other runners take, so a `common/` copy works from any depth. Two
checks in `scripts/test-design-env.sh` hold its defaults: run against a
request-capture stub, the eighteen requests it issues are byte-identical
to the archived script's and equal `flow/par-modexp-corners.json` on the
corner ids, the frozen netlist and every physical input. That checks the
requests; it is not a claim that the loop and `klt`'s native
`pdk.rebuild_corners` sweep route identically. The live evidence for the
per-corner rebuild sweep is the successor record
[`20261219-181017-9a0e7d6`](../verification/records/place-and-route/records/20261219-181017-9a0e7d6.md),
which supersedes the archived one.

## Fleet run of the corner rebuild (`par-modexp-corners.json`)

[`flow/par-modexp-corners.json`](par-modexp-corners.json) is the archived
sweep's recipe as one request: the predecessor's own corner request (its
nominal- and binding-corner snapshots differ only in `pdk.corner`) with
`pdk.rebuild_corners` listing the eighteen corners in the archived script's
order, `netlist` pointed at the predecessor's frozen post-tie netlist (so the
rebuild isolates the PDK and tool change, as decision record 0009's leg A
did), and nothing else changed — no `power` block, 10 ns clock, seed 42.

At the pinned klt (0.8.0) `klt place-and-route --help` lists `--backend
{local,batch}`, "one job per corner to the Spot batch fleet". That path is
not usable from this repo: `--backend batch` submits to the fleet's **sim**
runner image, whose klt is a newer major.minor than the pin and refuses the
request at its version gate (`batch_runner_version_mismatch`, measured
2026-12-08, jobs `klt-par-affd0636a508` and `klt-par-11b98c5135fb`), and
that image carries no OpenROAD (its pin set bakes none, and the 2026-11-04
attempt on #201 failed there with `could not launch openroad`). The
OpenROAD executor is the fleet's **heavy** image (2AMLogic/2am#6548),
reached through the `repo-script` job kind, so the request runs there
instead:

```bash
# 1. Stage the tarball: the request, the frozen netlist at its repo-relative
#    path, the runner, and a pruned sky130A deck (the heavy image resolves
#    no deck of its own). The host klt that finds the deck is $KLT if set
#    (a $KLT that cannot run stops staging), else this checkout's
#    .venv/bin/klt, else klt on $PATH. Prints the tarball's sha256, the
#    shard layout, and the complete submit command, carrying --issue for
#    the tracked rebuild.
flow/stage-par-corners-fleet.py --out <stage-dir> \
    --expect-netlist-sha256 67a218e16cf51e4f3010e5f87404b829f0574d9765b2569278abd54a4fdc7486 \
    --issue 211

# 2. Submit: run the command the stager printed, as printed, from a checkout
#    of 2AMLogic/2am -- it invokes that repo's infra/aws/repo-script-submit.py.
```

The printed command is the `infra/aws/repo-script-submit.py` invocation, and
it is generated rather than copied into this page: the stager reads the
`--pip` release from `scripts/klt-pin.sh`, cuts the committed corner list
into contiguous, near-equal `--shard` slices (three by default; `--shards N`
changes the count), and carries the `--issue` given above, so a pin bump
cannot leave the runbook on a stale release and no corner slice is filled in
by hand. Each `--shard` is one fleet job running ONE `klt place-and-route`
request over its slice of the committed corner list, under the pinned klt;
the run directory lands at `<stage-dir>/run`. `flow/run-par-corners-fleet.py`
derives each shard's request from the committed one (only
`pdk.rebuild_corners` is the shard's slice), runs `klt place-and-route …
--pdk-root <shipped deck> --backend local`, and returns the `klt` report,
the per-corner stage metrics and OpenROAD logs, and a sha256 index of the
routed DEF/GDS/Verilog under `build/par-corners/`. The heavy profile runs at
most four 16-vCPU shards at once and caps a job at two hours, so slice
finely; the dispatch host runs nothing. The `f6eeac7d…` re-qualification of
this sweep ran this way on 2026-12-19 as fleet group
`rs-20261219T174514Z` (three shards, heavy image, `klayout-tools==0.8.0`),
collected with `repo-script-submit.py --collect`, and is recorded in
[`20261219-181017-9a0e7d6`](../verification/records/place-and-route/records/20261219-181017-9a0e7d6.md)
(issue
[#211](https://github.com/2AMLogic/sky130-modexp/issues/211);
the worker-routing request was
[#500](https://github.com/2AMLogic/sky130-modexp/issues/500)).
Each shard's `klt` report, shard request, routed-artifact index and the
environment its image provided are frozen under that record's artifact
directory.

## Multi-corner STA of the committed layout

**Added by issue #86; rewritten as a single `klt sta` envelope by issue
#132; run as a direct `klt sta` command since issue #824, which removed the
`flow/run-sta-corner-sweep.sh` wrapper around it.** This sweep answers a
different question from `run-corner-sweep.sh` above, and is the one to reach
for when you want per-corner timing **of the layout this repo actually
ships**:

```bash
PDK=sky130A klt sta flow/sta-modexp.json --format json > /tmp/sta-corner-sweep.json
```

It runs `klt sta` — a standalone OpenSTA analysis of an already-routed DEF
(klayout-tools#1099, available at this repo's pinned `klt` revision; see
`docs/cli/sta.md`) — against the committed `layout/modexp.def`. It never
places, routes, or runs CTS, so **the geometry is byte-identical across all
eighteen corners**: the response characterizes one design at eighteen
corners, rather than measuring eighteen differently-optimized designs the
way a per-corner rebuild necessarily does. It also needs no synthesis
netlist and no P&R run, and completes in seconds per corner rather than
minutes. `klt` is the one on `$PATH` (`source .venv/bin/activate`, as in
Cold start, runs the pinned release; to time against another
`klayout-tools` pin, put that pin's `klt` first on `$PATH`). Its own
scratch lands in the gitignored `flow/.klt/sta/`, and the response goes
wherever stdout is redirected. Read the per-corner result from the
response's `corners[]`: one entry per corner, with `worst_slack_ns`,
`worst_hold_slack_ns`, `fmax_mhz` and `timing_status`.

**One envelope, not eighteen (issue #132).** The sweep used to shell out
to `klt sta` once per corner with the scalar `pdk.corner` and staple the
eighteen responses into a hand-rolled JSON array. That array is not a
`klt sta` envelope, so `klt signoff --manifest` could not read it as T1
item-5 evidence — the gap `verification/signoff/README.md` named
explicitly. The committed request `flow/sta-modexp.json` carries
`pdk.corners` (a list —
[klayout-tools#1871](https://github.com/2AMLogic/klayout-tools/issues/1871)),
which characterizes the same loaded geometry at N corners inside one
request/response round trip and whose response **is** a signoff-readable
envelope with a `corners[]` array. Because the corner list lives in the
committed request, not on the command line, the command above always times
all 18 corners. For a subset, copy `flow/sta-modexp.json` to a sibling file
in `flow/` (its `def` path is relative), trim the copy's `pdk.corners`
list, and run `PDK=sky130A klt sta <copy> --format json`. Leave
`flow/sta-modexp.json` itself untouched: the live STA record pins it by
content hash
([`20261027-013950-98bf55d`](../verification/records/sta-corner-sweep/records/20261027-013950-98bf55d.md)),
so editing it would stale that evidence.

`run-corner-sweep.sh`, the per-corner rebuild loop, is kept deliberately
but **archived/frozen** — its record, recipe and frozen evidence are
described once, in the archival note under [Re-running a single corner, or
the full ratified corner set](#re-running-a-single-corner-or-the-full-ratified-corner-set)
above. `klt sta` on `flow/sta-modexp.json` (the command above) is the
current answer to the corner question for the committed
`layout/modexp.def`. STA results:
[`verification/records/sta-corner-sweep/`](../verification/records/sta-corner-sweep/)
and `docs/baseline.md`.

Requires an `openroad` on `$PATH` (`docs/environment.md`'s "OpenROAD"
section; `scripts/openroad-docker.sh` is the pinned route) and a resolvable
`sky130A` (`PDK_ROOT` / `$PDK`, per `docs/environment.md`). On a host that
has both a `~/.ciel` directory and a legacy `~/.volare` PDK install, set
`PDK_ROOT` explicitly (`PDK_ROOT=~/.ciel`) so `scripts/openroad-docker.sh`
bind-mounts the same root `klt pdk find` resolves — see issue #90. That
wrapper also checks the root's `sky130A/SOURCES` against the pin in
`scripts/setup-env.sh` and refuses to run on a mismatch (a stray `~/.volare`
at the previous pin is never silently used).

The sweep's evidence record is
`verification/records/sta-corner-sweep/records/20261027-013950-98bf55d.md`;
frozen copies of the wrapper's earlier revisions stay under
`verification/records/sta-corner-sweep/artifacts/`. That record's clock is
the committed request's flat 10 ns (100 MHz) at every corner, not the
per-corner periods of decision records 0020 and 0021, and it is no longer
what `verification/signoff/block-manifest.json`
cites for T1 item 5: since decision record 0021 (PR #544) the STA citation is
the propagated-clock re-grade run of record
`verification/records/sta-corner-sweep/records/20261214-060400-cf4ab83.md`,
whose request sits beside its evidence (a per-corner period map and
`constraints.propagated_clock: true`, over the same DEF and corner list; run
with klt 0.10.0, since the pinned 0.8.0 rejects a period map). What that run
measures and its limits, and what the later SPEF-annotated and port-timing
records measure, are stated in the "Multi-corner timing (T1 item 5)" section
of [`docs/signoff-claim.md`](../docs/signoff-claim.md); this page does not
restate them.

## A second parasitic extraction of the committed layout (`extract-openrcx.sh`)

**Added by issue #796.** The SPEF behind the SPEF-annotated timing records
was written by `klt extract` at one interconnect corner, `nom`. Record
[`20261221-170000-977d117`](../verification/records/sta-corner-sweep/records/20261221-170000-977d117.md)
named that as a limit twice over: no `min` or `max` RC reading, and no second
extractor. `flow/extract-openrcx.sh` closes both with one command:

```bash
./flow/extract-openrcx.sh <out-dir>                              # min, nom and max
./flow/extract-openrcx.sh <out-dir> --corner nom --family magic   # one corner, another family
```

It runs OpenROAD's OpenRCX — the repository's pinned OpenROAD through
`scripts/openroad-docker.sh`, not a host install — on the committed
`layout/<design>.def`, once per corner in a fresh session, with the pinned
PDK's own OpenRCX rule files (`rules.openrcx.sky130A.<corner>.<family>` under
`libs.tech/librelane/`). `flow/extract-openrcx.tcl` is the script it runs:
the two LEFs `klt sta` links, the DEF, `set_extraction_rules_file`, then
`extract_parasitics` and `write_spef` with every option at its default, so
the rule file is the only thing that differs between corners. The default
family is `calibre`, the set the pinned PDK's `libs.tech/librelane/config.tcl`
selects whenever its files exist (it replaces the `.spef_extractor` set with
them; `.magic` is never selected there). `<out-dir>` must be under the
repository root, the tree the wrapper mounts; the wrapper also checks the PDK
root against the open_pdks pin in `scripts/setup-env.sh`.

What lands in `<out-dir>`: `<design>_openrcx_<corner>.spef`, the `.tcl` OpenROAD
ran and its `.log`, and `openrcx-extract.json`, which records the DEF, LEF and
rule-file hashes, the OpenROAD build and the image and digest the wrapper
passed to Docker (`OPENROAD_DOCKER_IMAGE` / `OPENROAD_DOCKER_DIGEST` overrides
included; see `docs/environment.md`, "How it's wired up"), and each SPEF's hash.
Commit that summary with the record that uses it and keep the SPEFs
themselves in the artifact store (`verification/README.md`, "Artifact store").
OpenRCX does not write the DEF's power and ground nets, so `klt sta` reports
`design_nets_annotated` two short of `design_nets_total` on these SPEFs and
`annotation_complete: false`; a record that uses them says so. `write_spef`
stamps the time in `*DATE`, so a re-run gives new SPEF hashes.

Two derivations turn the outputs into a record's numbers, so the record is
not transcribed by hand:

- `flow/spef-net-compare.py A.spef B.spef` -- per-net total capacitance
  (every `*CAP` of the net, grounded and coupling) and total resistance (every
  `*RES`), each read in its file's own units, with the largest differences
  listed and a writer-neutral count of how each file builds its RC network.
  It is what showed that the `klt extract` default puts every pin at 0 ohm
  from its net's capacitance and leaves its non-zero resistors on dangling
  stubs (klayout-tools#11265), so a "total resistance per net" comparison
  across the two writers is not a wire-resistance comparison.
- `flow/sta-matrix-report.py --reference R.json --control C.json --matrix M.json`
  -- reduces three `klt sta` envelopes (the stored run, its re-timed
  control, and the map-form `spef` matrix over the OpenRCX corners) to the
  per-corner table, after checking that the control reproduces the reference,
  that every matrix entry is annotated and constrained, that one SPEF hash
  belongs to each interconnect corner, and that all three ran on the same
  builds. It exits 1 and names every check that failed.

Both have a self-test under `verification/` that `npm run lint` runs
(`test_spef_net_compare.py`, `test_sta_matrix_report.py`). The measurement
itself is record
[`20261225-200326-693dcae`](../verification/records/sta-corner-sweep/records/20261225-200326-693dcae.md)
and proposed decision record
[`0027`](../spec/decision-records/0027-the-openrcx-cross-check-confirms-the-eight-slow-corner-misses-and-finds-a-ninth-at-max-rc-the-choice-stays-the-operators.md);
this page does not restate them.

## What this flow does *not* produce

`flow/par-modexp.json` carries a `power` block (tapcell + PDN + filler-cell
insertion, added upstream by
[klayout-tools#1120](https://github.com/2AMLogic/klayout-tools/pull/1120)),
so the committed nominal-corner DEF/GDS has all three;
`flow/run-corner-sweep.sh`'s archived sweep recipe does **not** carry the
block and its layouts have none of them. Also absent from this flow:
routing-layer CMP metal (density) fill — not the same thing as
standard-cell row fillers — plus `DONT_USE_CELLS` exclusion, and
core-only floorplanning means no IO ring. The current DRC/LVS verdict for
the committed GDS is stated once in `docs/signoff-claim.md`; this page does
not restate it.

## Known upstream gaps (friction protocol, `CLAUDE.md`)

Both gaps below were filed and **fixed upstream** at
`2AMLogic/klayout-tools`, in commits later than the pin that was in force
when they were written (`af5791b557fc7c669c3981335a294256ccf37e6f`,
2026-08-04) — so each bullet describes a local workaround this repo needed
at *that* pin.

**Both gaps are now closed at the current pin.** `docs/environment.md` pins
`klt` to PyPI release `0.8.0` (commit `c572046be644`), several re-pins past
both fixes. The per-bullet `Update` notes below record what that means for
each workaround; neither workaround is still required for correctness. Read
the rest of each bullet as the historical account of the gap, not as a
current requirement.

- **`klt synthesize` emits unroutable bare constant-tie literals**
  ([klayout-tools#854](https://github.com/2AMLogic/klayout-tools/issues/854),
  fixed by [klayout-tools#864](https://github.com/2AMLogic/klayout-tools/pull/864),
  merged 2026-08-12). `rtl/modexp.v`'s zero-extension of the reduction
  datapath (`mm_p2`/`mm_m1`/`mm_m2`) constant-propagates through Yosys's
  `synth`/`abc` passes to a bare `1'h0`/`2'h0` Verilog literal in the mapped
  netlist. OpenROAD's `link_design` accepts that literal as an implicit,
  unnamed net without complaint, but `detailed_route` (TritonRoute)
  classifies it as an inferred power/ground *special* net and refuses to
  route it (`[ERROR DRT-0305] Net zero_ of signal type GROUND is not
  routable by TritonRoute`) — four stages after the netlist that caused it,
  with no pointer back to the actual cause. `flow/tie_constants.py` was the
  local, interim substitute for the now-merged upstream fix: it rewrites
  every bare literal into a reference to a real
  `sky130_fd_sc_hd__conb_1` tie-cell instance, bit by bit, before the
  netlist reaches `klt place-and-route`.

  **Update (issue #308, 2026-11-13): this gap is closed at the current pin.**
  `klt synthesize` emits real `sky130_fd_sc_hd__conb_1` tie cells itself at
  `klt` 0.8.0, so `flow/tie_constants.py` has nothing left to rewrite. Run
  against the netlist behind the committed layout
  (`verification/records/place-and-route/artifacts/20261027-013900-98bf55d/modexp_synth_tied.v`)
  it prints "no bare literal constants found, copied unchanged" and writes a
  byte-identical file; that netlist carries four `sky130_fd_sc_hd__conb_1`
  instances and none of the script's `_tie_cell_` / `_tie_zero_` /
  `_tie_one_` markers. `layout/README.md` and
  `verification/signoff/evidence/design-sources.md` record the same finding
  for the run that produced it. The DRT-0305 failure described above is
  therefore no longer reachable from this flow, and cold-start step 2 is a
  no-op. The script is retained for now not because the flow needs it, but
  because live evidence records hash its bytes and because
  `flow/par-modexp.json` and `flow/run-corner-sweep.sh` name the
  `modexp_synth_tied.v` path it writes: dropping it means re-pointing those
  at `modexp_synth.v`, which stales every live record that hashes them, so
  it waits for the next record re-mint rather than a run of its own.

- **No multi-corner timing sweep in `klt place-and-route`**
  ([klayout-tools Epic #700](https://github.com/2AMLogic/klayout-tools/issues/700)
  Phase 3, [klayout-tools#949](https://github.com/2AMLogic/klayout-tools/issues/949),
  fixed by [klayout-tools#955](https://github.com/2AMLogic/klayout-tools/pull/955),
  merged 2026-08-14). One `klt
  place-and-route` request used to resolve exactly one liberty corner
  (`request.pdk.corner`), with no way to re-run only the post-route STA
  stage against an already-routed design at a different corner, so
  `flow/run-corner-sweep.sh`'s N-independent-full-builds loop (each corner
  a full `floorplan → place → cts → route` run) was the local interim
  substitute. **Closed at the current pin** (`klayout-tools==0.8.0`) on
  both halves: `klt sta`'s `pdk.corners` list re-times one physical build
  at N corners in a single request (`flow/sta-modexp.json`, in
  [Multi-corner STA of the committed layout](#multi-corner-sta-of-the-committed-layout)
  above), and one `klt place-and-route` request
  carrying `pdk.rebuild_corners` (from
  [klayout-tools#3550](https://github.com/2AMLogic/klayout-tools/pull/3550);
  verified against the `0.8.0` release's `docs/cli/place-and-route.md`,
  "Physical rebuild per corner") re-runs the whole flow once per named
  corner into one aggregated `corner_runs[]` report. The script's loop is
  therefore an interim substitute whose exit condition is met; the loop is
  archived, and the run that supersedes it is dispatched from [Fleet run of
  the corner rebuild](#fleet-run-of-the-corner-rebuild-par-modexp-cornersjson)
  above, which is this page's only description of how to run it. The
  caveat once noted here is now measured (record
  [`20261219-181017-9a0e7d6`](../verification/records/place-and-route/records/20261219-181017-9a0e7d6.md)):
  at the pinned klt the aggregated `rebuild_corners` response carries no
  per-corner wall-clock, where the archived script computed `elapsed_s`
  itself, so only each shard's `klt` wall time is on record.

The gate-level re-simulation (issue #9) found further upstream gaps —
netlist/SDF export, compile-time defines, testbench search path, and the
Icarus version — and their residuals; those filings are documented once,
in `verification/gate-level/README.md`'s "Known upstream gaps" table.
