# verification/gate-level — post-route gate-level simulation

Running the **committed, unmodified** bit-exact suite
(`verification/test_modexp.py`) against a gate-level netlist of the **routed
layout** (`layout/modexp.gds`), rather than against `rtl/modexp.v`.

**Both legs pass the committed suite on the committed layout.** Leg 1 checks
functional equivalence at zero delay. Leg 2 annotates the SDF from the
[SDF-exporting P&R run](../records/place-and-route/records/20261027-050000-163f791.md),
which reproduced the committed DEF, GDS and Verilog byte-for-byte. The
regression passes with cell (`IOPATH`) delays annotated. That SDF carries no
nonzero net delay. [Leg 2](#leg-2) details the annotation limits.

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

The *pre*-route synthesis netlist is not simulated. It is the input to P&R, it
lacks the clock-tree, timing-fixup and drive-strength changes P&R makes, and
it would have *passed*.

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

`test_spice_to_verilog.py` is the converter's own self-test, covering every
guard above with synthetic fixtures and checking the committed
`modexp_post_route.v` against the extraction report. It needs no PDK and no
simulator, so it runs in CI alongside `test_check_records.py`.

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
  raw to iverilog.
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

**Leg 2 (SDF) is not run by that script, or by any script here.** It needs the
SDF that a `klt place-and-route` run exports. The committed one, and the run
that replays it, are described in the
[live Leg 2 record](../records/gate-level-sim/records/20261229-064000-2f0c1e7.md). Its request and envelopes are in that record's artifacts.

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
**identical** to the RTL run's (`test_modexp_known_vectors` 23765.0 ns,
`test_modexp_random` 180495.0 ns) — the routed design is not merely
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
The [last recorded run](../records/gate-level-sim/records/20260911-071039-ce2b24c.md)
used the previous layout (`sha256:9fa0dbe1…`). No record covers the committed one.

### The `WIDTH` reduction, stated and justified

The RTL cross-check covers `WIDTH` = 4, 6, 8, 16. This leg covers **`WIDTH` =
16 only**, and cannot cover more: the netlist is an extraction of one fixed
physical layout of one elaboration. `WIDTH` is a Verilog parameter of
`rtl/modexp.v`; it does not survive synthesis, let alone place-and-route.
Covering another `WIDTH` at gate level would require synthesizing, routing,
and DRC/LVS-ing a second macro — a different issue's work, not a narrowing of
this one. The case count is **not** reduced (500, matching the RTL claim).

## Leg 2

The [live replay](../records/gate-level-sim/records/20261229-064000-2f0c1e7.md)
runs the committed suite against `layout/modexp.v` with the nominal-corner
(`tt_025C_1v80`) SPEF-derived SDF, unfiltered, at the `min` column. All three
runs passed both tests with `environment.sdf.annotated: true`. T1 item 7 cites
it.

- **Cell delays.** The SDF's 1,959 `IOPATH` entries are annotated; 1,829 are
  nonzero, up to 1.171 ns.
- **Net delays are not exercised.** All 1,921 `INTERCONNECT` entries are zero
  in every column. `klt` 0.8.0 removes 49 of them, which Icarus cannot attach.
- **Timing checks.** Delay annotation drops the `TIMINGCHECK` sections. A
  separate run with `options.sdf.timing_checks` (`klt` 0.10.14, since 0.8.0,
  the pin then, lacks the option) evaluated 650 of 1,170 declared checks and
  found no violation. It did not evaluate 390 checks with no non-negative
  limit at `min`, `HOLD` and `RECOVERY` limits among them, or 130 whose events
  never occurred.
- **The bench matters.** `_dut.py` changes inputs on the falling clock edge.
  Before issue #921 it changed them right after the rising edge. With cell
  delays, the clock tree delays that edge at the flops, so they sampled the new
  values, and the same replay fails 0/2. Earlier records attributed that
  failure to the cell models under Icarus and filtered `IOPATH` out.

The nominal P&R run reported WNS +4.28617 ns. Its `spef_sta` block reported
+4.05365 ns worst setup slack and zero setup or hold violations, with SPEF
coverage of 754 of 758 nets. [P&R record](../records/place-and-route/records/20261027-050000-163f791.md)

Earlier Leg 2 attempts were blocked, failed, or passed without cell delays. To
find them, follow the `Supersedes` lines back from the live record.

## Known upstream gaps (friction protocol, `CLAUDE.md`)

This work hit the klayout-tools gaps below. All are fixed, and the pinned klt
has the fixes.

| Gap | Issue | Fixed by |
|---|---|---|
| `klt place-and-route` exported no as-built netlist | [#996](https://github.com/2AMLogic/klayout-tools/issues/996) | [#997](https://github.com/2AMLogic/klayout-tools/pull/997) |
| No SDF export, and no SDF option for simulation | [#1002](https://github.com/2AMLogic/klayout-tools/issues/1002) | [#1007](https://github.com/2AMLogic/klayout-tools/pull/1007) |
| A simulation request could not set compile-time defines | [#1001](https://github.com/2AMLogic/klayout-tools/issues/1001) | [#1006](https://github.com/2AMLogic/klayout-tools/pull/1006) |
| The testbench had to sit next to the request | [#1003](https://github.com/2AMLogic/klayout-tools/issues/1003) | [#1005](https://github.com/2AMLogic/klayout-tools/pull/1005) |
| Icarus could not attach `INTERCONNECT` entries at top-level ports | [#1056](https://github.com/2AMLogic/klayout-tools/issues/1056), [#1619](https://github.com/2AMLogic/klayout-tools/issues/1619) | [#1069](https://github.com/2AMLogic/klayout-tools/pull/1069), [#1857](https://github.com/2AMLogic/klayout-tools/pull/1857), [#2304](https://github.com/2AMLogic/klayout-tools/pull/2304) |
| Icarus could not attach a zero-delay `INTERCONNECT` entry to an antenna diode | [#2363](https://github.com/2AMLogic/klayout-tools/issues/2363) | [#2399](https://github.com/2AMLogic/klayout-tools/pull/2399) |

Two other reports were not klt faults. SDF runs need Icarus 13 or later
([#1004](https://github.com/2AMLogic/klayout-tools/issues/1004)), which
`docs/environment.md` covers. The failure with cell delays
([#2364](https://github.com/2AMLogic/klayout-tools/issues/2364)) came from this
repo's bench, as [Leg 2](#leg-2) explains.

## What this does and does not model

**Leg 1 (zero-delay)** models the standard cells and signal connectivity
recovered from the routed GDS, including clock-tree cells, timing-fixup
buffers, resized gates and tie cells. It uses the PDK's functional cell
models. Extraction ran without `--parasitics`. With no SPEF or SDF input,
Leg 1 has no process corner or characterized delays. The 1 ns `UNIT_DELAY`
on flop outputs prevents clock-edge races. The simulation checks whether the
extracted connectivity behaves correctly. Its only view of the geometry is
the netlist supplied by `klt extract`.

**Leg 2 (SDF)** uses the same Verilog library's `specify` branch with the
nominal-corner (`tt_025C_1v80`) SPEF-derived SDF: cell delays, and net delays
that are all zero. It is one nominal-corner export at one column, not a timing
sign-off. For timing across corners, see the committed layout's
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
- [Leg 1, as-built netlist with `options.defines`](../records/gate-level-sim/records/20261229-064100-2f0c1e7.md)
- [Leg 2, committed-layout SDF replay](../records/gate-level-sim/records/20261229-064000-2f0c1e7.md)
