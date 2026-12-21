# verification/gate-level — post-route gate-level simulation

Running the **committed, unmodified** bit-exact suite
(`verification/test_modexp.py`) against a gate-level netlist of the **routed
layout** (`layout/modexp.gds`), rather than against `rtl/modexp.v`.

Until this directory existed, every correctness claim in `docs/baseline.md`,
`README.md`, and `spec/modexp.md`'s Correctness row rested on *behavioural*
simulation of the RTL. Synthesis mapping, tie-cell insertion, CTS, and
OpenROAD's placement/timing optimizations were all unverified by simulation.

**Both legs pass on the committed layout.** Leg 1 checks functional equivalence
at zero delay. For Leg 2, the [SDF-exporting P&R run](../records/place-and-route/records/20261027-050000-163f791.md)
reproduced the committed DEF, GDS and Verilog byte-for-byte. The regression
passes with routed net delays on the as-built netlist.
[Leg 2](#leg-2) details the annotation limits.

## Why the netlist here is derived from the layout, not exported by P&R

`klt place-and-route` does export an as-built post-route netlist today: it is
committed as `layout/modexp.v`, and the P&R re-run cited above reproduced it
byte-for-byte along with the DEF and GDS. Leg 1 nevertheless simulates a
netlist **derived from the routed layout itself**, and does so deliberately.
An export describes what the router's database says it built; the extraction
describes what the drawn geometry actually connects. Keeping the
extraction-derived path makes Leg 1 a check of `klt extract`'s own reading of
the GDS that was DRC'd and LVS'd, rather than a second reading of the same
P&R database the export comes from:

```
layout/modexp.gds
  --( klt extract --abstract-cells, issue #8 )-->
layout/lvs/modexp_layout_abstracted.spice          3064 X-cards, 69 cell types
  --( verification/gate-level/spice_to_verilog.py )-->
verification/gate-level/modexp_post_route.v        3064 instantiations
```

The two views agree where they overlap. Set aside the 2343 `fill_*` and
`tapvpwrvgnd_1` cells the extraction sees and the P&R netlist export omits,
and the remaining 721 instances across 64 cell types match `layout/modexp.v`
type for type and count for count.

Before this repo had either a PDN or an as-built netlist export, the
*pre*-route synthesis netlist was the only Verilog artifact P&R produced, and
simulating it would have been a silent overclaim of exactly the kind
`CLAUDE.md` forbids — it is the input to P&R, missing the clock-tree,
timing-fixup and drive-strength changes P&R makes, and it would have *passed*.
The instance-by-instance argument, measured on the layout of the day, is in
the `verification/records/gate-level-sim/` records that made it; the upstream
export gap it rested on is in "Known upstream gaps" below, marked fixed.

`spice_to_verilog.py` is the converse of `layout/lvs/build_reference_netlist.py`
(gate-level Verilog → SPICE, for `klt lvs`; removed in #310) and follows its
conventions: it binds each positional `X`-card argument to the pin name from
that cell type's own `.SUBCKT` declaration, the same per-type pin order the
reference side reused.

### Provenance guards (the instance-count check, and five more)

A plausible-looking-but-wrong netlist is the failure mode this whole
directory exists to avoid, so the converter validates and, under `--check`,
refuses to write evidence:

| Guard | What it catches |
|---|---|
| per-cell-type instance counts vs `modexp_layout_extract_report.json` | a dropped or duplicated instance |
| `pin_count` vs the report | a lost or invented top-level pin |
| every net named in the netlist appears in the report's `nets[]` | a fabricated net |
| at most one driver per net | a two-cell-output short in the extraction or the layout |
| every cell input has a driver | a floating input that would simulate as `x` |
| `X`-card arity vs `.SUBCKT` arity | a mis-bound positional argument (hard error) |

Regenerated from the committed artifacts by `spice_to_verilog.py … --check`:
3064 instances, 69 distinct cell types, 70 top-level pins, 775 signal nets +
2 power-pin nets = 777 nets, which is exactly the extraction report's own
`net_count`. Zero shorts, zero floating inputs. Those figures are not
hand-maintained here — re-run the command in "Running it" below to reproduce
them.

`test_spice_to_verilog.py` is the converter's own self-test (17 cases): a
synthetic-fixture happy path; an executable negative case for **every** guard
above — the `nets[]`-membership guard has two, an omitted labelled net and an
unescaped `$<n>` where the report must spell it `\$<n>`; a negative case for
each structural `--check` path too (a cell pin with no LEF `DIRECTION`, which
is also a SPICE-vs-LEF signal pin-set mismatch; a power/signal overlap on a
non-top rail net; an unconnected top-level pin; mixed directions across a bus;
non-contiguous bit indices on a port bus and on an internal bus); a real-PDN
top-level-power-port case; an internal-bus declaration case; and a
consistency check of the **committed** `modexp_post_route.v` against the
extraction report — which is what catches a stale committed netlist. Every
negative case asserts both a nonzero `--check` exit and the converter's own
diagnostic. It needs no PDK and no simulator, so it runs in CI alongside
`test_check_records.py`.

## Cell models: which file, which defines

| What | Value |
|---|---|
| Library | `<sky130A>/libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v` (+ `primitives.v` for the UDPs) |
| Defines | `` `define FUNCTIONAL ``, `` `define UNIT_DELAY #1 `` — supplied through `options.defines` in `request-modexp-gate-level.json` (`{"FUNCTIONAL": null, "UNIT_DELAY": "#1"}`) |
| `USE_POWER_PINS` | **not** defined |
| PDK | sky130A, `open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` (the pin in `docs/environment.md`) |

- **`FUNCTIONAL` is required, not preferred.** It selects each cell's
  *functional* (behavioural) model instead of its `specify`-block timing
  model. The `` `ifndef FUNCTIONAL ``
  branch is the `specify`-block *timing* model, and Icarus does not implement
  the delayed-signal output arguments of `$setuphold`/`$recrem`. Compiling
  those models emits `warning: Timing checks are not supported and delayed
  signal "D_delayed" will not be driven.` — 620 of them for this netlist —
  and since those `_delayed` nets are what each cell's UDP is wired to, the
  entire design then simulates as `x`; under `FUNCTIONAL` the same cells are
  plain UDP/primitive models and compile with zero warnings. Measured both
  ways; the transcript is in this experiment's artifacts.
- **`UNIT_DELAY #1`** gives the sequential UDPs a 1 ns output delay (the
  models are `timescale 1ns/1ps`; the design's clock period is 10 ns).
  Combinational cells are unaffected. This is the standard way to keep a
  zero-delay gate-level netlist free of D/Q races at the clock edge. It is
  **not** a timing model of the routed design.
- **How the defines reach the compiler.** Through the request:
  `options.defines` is `{"FUNCTIONAL": null, "UNIT_DELAY": "#1"}` — a `null`
  value is a valueless macro (klt emits a plain `-DNAME` build arg, because
  cocotb serialises every *valued* define as an SV literal and cannot
  serialise `None` at all, klayout-tools#2884), and a string value is passed
  raw to iverilog. This replaced the former `sky130_fd_sc_hd_sim_defines.v`
  side file, which existed only because the request schema had no defines
  field (issue #322 minted the superseding record that removed it).
- **`USE_POWER_PINS` is deliberately not defined**, and the derived netlist
  carries no `VPWR`/`VGND`/`VPB`/`VNB` connections. This is not a shortcut:
  the gate-level netlist is signal-only. The layout does have a real PDN
  (`layout/README.md`: tapcell insertion, power grid and fillers), and the
  extraction reflects it — `VDD` and `VSS` come through as two genuine
  top-level power pins, not as the per-placement-row fragments an un-PDN'd
  layout extracts as. The converter drops them from the emitted module's
  port list and declares them `supply1`/`supply0` (issue #83), because
  `USE_POWER_PINS` stays undefined either way. The same scope caveat #8
  documented for LVS carries forward here verbatim.

## Running it

```bash
./scripts/setup-env.sh                                   # klt + cocotb + sky130A

# Leg 1a -- the committed klt suite, unmodified testbench:
./verification/gate-level/run-gate-level-sim.sh          # regenerates the netlist, then runs klt

# Leg 1b -- the deep 500-case run, matched to the RTL cross-check's vectors:
python3 verification/gate-level/gate_level_cross_check.py \
  --compare-rtl verification/records/width-cross-check/artifacts/20260808-031948-5488082/width-16.jsonl

# the converter's self-test (no PDK, no simulator needed):
python3 verification/gate-level/test_spice_to_verilog.py
```

`run-gate-level-sim.sh` resolves the PDK with `klt pdk find` and links its two
cell-model files into this directory as `pdk-primitives.v` /
`pdk-sky130_fd_sc_hd.v` (gitignored), so the committed request can name them
with machine-independent relative paths. Run the script rather than invoking
`klt functional-verification` on the request directly from a fresh checkout;
the links will not exist yet otherwise. This mirrors the precedent
`flow/par-modexp.json` already sets (its `netlist` path is a scratch artifact
an earlier step produces).

**Leg 2 (SDF) is not run by that script, or by any script here** — it needs a
fresh `klt place-and-route` re-run (`post_route_spef`/`post_route_sdf`, and
`openroad`). Its literal, copy-pasteable cold-start sequence —
`./scripts/setup-env.sh` → the P&R request carrying
`post_route_spef`/`post_route_sdf` → the SDF subset filter (the disclosed
IOPATH/antenna exclusion) → the `klt functional-verification` request
carrying `options.sdf` — is the **"Run configuration"** section of
`verification/records/gate-level-sim/records/20260923-054800-e26f603.md`. The
live T1-item-7 run, on the committed layout, is
`verification/records/gate-level-sim/records/20261027-050100-163f791.md`.

## What was run, and what it showed

### Leg 1a — `klt functional-verification`, unmodified `test_modexp.py`

`test_modexp.py` is **read-only** here, and there is no second copy of it:
the gate-level request reaches `verification/test_modexp.py` itself through
`testbench.search_path` (`".."`, resolved against the request's own
directory), so the *one* file is what passes against both views. Copying it
would have destroyed the very property the run exists to demonstrate. Verify
with `git ls-files verification/gate-level` — no `test_modexp.py` there — and
`jq -r '.testbench.search_path' verification/gate-level/request-modexp-gate-level.json`.

Result: `status: "pass"`, 2/2 tests, `failed_count: 0`. The simulated time is
**identical** to the RTL run's (`test_modexp_known_vectors` 23750.0 ns,
`test_modexp_random` 180480.0 ns) — the routed design is not merely
functionally correct, it is cycle-for-cycle identical to the RTL.

### Leg 1b — 500-case deep run, byte-identical vectors

47 vectors (7 directed + 40 random) is what `test_modexp.py` contains, but
the RTL correctness claim recorded in `verification/records/width-cross-check/`
is 500 randomized cases per `WIDTH`. Running only the 47 at gate level would
be a silent narrowing, so `gate_level_cross_check.py` reuses
`verification/cross_check_tb.py` **unmodified** at the same pinned seed
(`20260807 * 1000 + 16`) to draw the identical 500-vector stream.

Result: 500/500 match, 0 mismatches — **and the per-vector JSONL transcript is
byte-identical** to the committed RTL transcript
`verification/records/width-cross-check/artifacts/20260808-031948-5488082/width-16.jsonl`.
That is a sharper claim than "both runs passed": the routed netlist returned
exactly the same 500 results, in the same order, as the RTL did.

### The `WIDTH` reduction, stated and justified

The RTL cross-check covers `WIDTH` = 4, 6, 8, 16. This leg covers **`WIDTH` =
16 only**, and cannot cover more: the netlist is an extraction of one fixed
physical layout of one elaboration. `WIDTH` is a Verilog parameter of
`rtl/modexp.v`; it does not survive synthesis, let alone place-and-route.
Covering another `WIDTH` at gate level would require synthesizing, routing,
and DRC/LVS-ing a second macro — a different issue's work, not a narrowing of
this one. The case count is **not** reduced (500, matching the RTL claim).

## Leg 2

Issue #236 ran the committed suite against `layout/modexp.v` with nominal-corner
(`tt_025C_1v80`) SPEF-derived SDF. All three runs passed both tests, with
`environment.sdf.annotated: true`, zero unresolved net delays and the same
simulated times as Leg 1. T1 item 7 cites the
[committed-layout replay](../records/gate-level-sim/records/20261027-050100-163f791.md).

- **Net delays.** Of 1,921 raw `INTERCONNECT` entries, 1,920 were annotated.
  The filter dropped one unresolvable antenna-diode connection,
  `mod_in[8] ANTENNA_1.DIODE`, with delay `(0.000:0.000:0.000)`.
- **Cell delays and timing checks.** The filter excluded all 1,959 `IOPATH`
  entries. Icarus skipped all 130 `TIMINGCHECK` sections in the filtered SDF.
  A split warning line accounts for the 129 reported by `klt`.

The nominal P&R run reported WNS +4.28617 ns. Its `spef_sta` block reported
+4.05365 ns worst setup slack and zero setup or hold violations, with SPEF
coverage of 754 of 758 nets. [P&R record](../records/place-and-route/records/20261027-050000-163f791.md)

The `IOPATH` isolation tests come from #133. On that earlier route the
sky130 `specify` models stalled under Icarus 13 with full annotation at both
10 ns and 100 ns, while net-delay-only annotation passed. Issue #236 reused
the exclusion without repeating those tests. The isolation table and upstream
filings for the antenna and cell-arc cases (klayout-tools#2363 and klayout-tools#2364)
are in the [#133 record](../records/gate-level-sim/records/20260923-054800-e26f603.md).

### Earlier attempts (superseded; evidence in the append-only records)

- **2026-08-15, original run** — no SDF artifact from `klt place-and-route`
  and no SDF option in `klt functional-verification` (fixed by
  klayout-tools#1007); Icarus 12.0 on the then-host could not run the
  annotatable models (this host's Icarus is 13.0). Records:
  `verification/records/gate-level-sim/records/20260815-*.md`.
- **2026-08-16, issue #55** — first end-to-end SDF run: FAIL, 200 unresolved
  top-level-port `INTERCONNECT` entries (klayout-tools#1056, fixed by #1069).
  Record: `verification/records/gate-level-sim/records/20260816-174310-5e656e5.md`.
- **2026-09-09, issue #78** — after #1069: FAIL with a narrower residual of 49
  unresolved entries (klayout-tools#1619, fixed by #1857 + #2304). That run
  used a fresh P&R re-run, not `layout/modexp.gds`. Record:
  `verification/records/gate-level-sim/records/20260909-230216-92e00f2.md`.
- **2026-09-23, issue #133** — first passing `INTERCONNECT`-only Leg 2 run.
  It annotated 1,924 entries and dropped four antenna-diode entries on an
  earlier route. [Issue #236's replay](../records/gate-level-sim/records/20261027-050100-163f791.md)
  supersedes the [#133 run](../records/gate-level-sim/records/20260923-054800-e26f603.md)
  on the committed layout.

## Known upstream gaps (friction protocol, `CLAUDE.md`)

| Gap | Upstream |
|---|---|
| `klt place-and-route` exports no as-built (post-CTS/post-resize) netlist | [klayout-tools#996](https://github.com/2AMLogic/klayout-tools/issues/996) — filed by #8, **fixed** by [#997](https://github.com/2AMLogic/klayout-tools/pull/997) (merged 2026-08-15) — this repo's `klt` pin bumped past it by issue #55 |
| `klt place-and-route` has no SDF export; `klt functional-verification` has no SDF option | [klayout-tools#1002](https://github.com/2AMLogic/klayout-tools/issues/1002) — **fixed** by [#1007](https://github.com/2AMLogic/klayout-tools/pull/1007) (merged 2026-08-15) — this repo's `klt` pin bumped past it by issue #55 |
| Gate-level requests lacked compile-time defines for an `ifdef`-gated cell library | [klayout-tools#1001](https://github.com/2AMLogic/klayout-tools/issues/1001) — **fixed** by [#1006](https://github.com/2AMLogic/klayout-tools/pull/1006). See [Cell models](#cell-models-which-file-which-defines) for the request settings. |
| The accepted SDF re-sim recipe is conditional on Icarus >= 13; 12.0 has no `-ginterconnect` and cannot simulate `ifdef`-gated timing models at all | [klayout-tools#1004](https://github.com/2AMLogic/klayout-tools/issues/1004) (filed by this issue) — not a blocker on this repo's host (Icarus 13.0) |
| `klt functional-verification` requires the testbench module to sit next to the request, so one unmodified testbench cannot serve several requests | [klayout-tools#1003](https://github.com/2AMLogic/klayout-tools/issues/1003) (filed by this issue) — **fixed** by [#1005](https://github.com/2AMLogic/klayout-tools/pull/1005) (closed as completed 2026-08-15), and this repo's `klt` pin is past it; the request now uses `testbench.search_path`, and the committed `verification/gate-level/test_modexp.py` stand-in that worked around it is gone |
| Icarus `$sdf_annotate` cannot resolve a top-level-port-attached `INTERCONNECT` entry even under `-ginterconnect` | [klayout-tools#1056](https://github.com/2AMLogic/klayout-tools/issues/1056) (filed by issue #55) — **fixed** by [#1069](https://github.com/2AMLogic/klayout-tools/pull/1069) (merged 2026-08-17) — this repo's `klt` pin bumped past it by issue #78; the narrower residual it exposed is klayout-tools#1619 below |
| Sibling `INTERCONNECT` entries on a port-touching net fail even after `#1069`'s wrapper fix (a driver net fanning out to both a top-level port and internal instance-pin loads: the port entry resolves, its internal siblings do not) | [klayout-tools#1619](https://github.com/2AMLogic/klayout-tools/issues/1619) (filed by issue #78) — **fixed** by [#1857](https://github.com/2AMLogic/klayout-tools/pull/1857) + [#2304](https://github.com/2AMLogic/klayout-tools/pull/2304) — this repo's `klt` pin bumped past both by issue #133 |
| Icarus cannot resolve `INTERCONNECT` to a physical-only antenna-diode load | [klayout-tools#2363](https://github.com/2AMLogic/klayout-tools/issues/2363) — #236 excludes one zero-delay entry (`mod_in[8] ANTENNA_1.DIODE`, `(0.000:0.000:0.000)`). The earlier #133 route excluded four. |
| `IOPATH` back-annotation on the sky130 `specify`-branch models kills a timing-clean design under Icarus 13 (dead at 1× and 10× clock; `INTERCONNECT`-only passes) — the "all tests fail once `options.sdf` exists" shape is annotation-class-dependent, not purely a timing outcome | [klayout-tools#2364](https://github.com/2AMLogic/klayout-tools/issues/2364) (filed by issue #133) — **this is why Leg 2's passing run annotates net delays only**; the record's isolation table is the discriminating evidence [#1888](https://github.com/2AMLogic/klayout-tools/pull/1888)'s attribution lacked |

## What this does and does not model

**Leg 1 (zero-delay)** models the standard cells and signal connectivity
recovered from the routed GDS, including clock-tree cells, timing-fixup
buffers, resized gates and tie cells. It uses the PDK's functional cell
models. Extraction ran without `--parasitics`. With no SPEF or SDF input,
Leg 1 has no process corner or characterized delays. The 1 ns `UNIT_DELAY`
on flop outputs prevents clock-edge races. The simulation checks whether the
extracted connectivity behaves correctly. Its only view of the geometry is
the netlist supplied by `klt extract`.

**Leg 2 (net delays)** uses the same corner-independent Verilog library with
nominal-corner (`tt_025C_1v80`) SPEF-derived SDF `INTERCONNECT` delays. The
replay excludes `IOPATH` cell delays and exercises no `TIMINGCHECK` setup/hold
checks. For timing across corners, see the committed layout's
[18-corner `klt sta` sweep](../records/sta-corner-sweep/records/20261027-013950-98bf55d.md).

**Both legs** simulate at cell-instance granularity. The GDS includes a PDN,
but with `USE_POWER_PINS` undefined the models omit cell power connections.
Leg 1 represents the extracted `VDD` and `VSS` as `supply1` and `supply0`.
Neither leg simulates the power grid or individual transistors.

## Evidence record

Each append-only gate-level record links the inputs, simulator output and
artifacts for its run. The [verification guide](../README.md) describes the
record format.

- [Leg 1, extraction-derived netlist](../records/gate-level-sim/records/20261027-030100-1c651cc.md)
- [Leg 1, as-built netlist with `options.defines`](../records/gate-level-sim/records/20261117-112523-2abccc2.md)
- [Leg 2, committed-layout SDF replay](../records/gate-level-sim/records/20261027-050100-163f791.md)
