# sky130-modexp

An RSA modular-exponentiation core on the
[sky130](https://github.com/google/skywater-pdk) open PDK, taken from RTL to
DRC/LVS-clean GDS by AI agents driving
[klayout-tools](https://github.com/2AMLogic/klayout-tools) and the
open-source digital flow — cocotb + Icarus for verification, Yosys for
synthesis, OpenROAD for place-and-route.

**Status: T1 sim-validated.** The routed GDS is DRC clean and LVS `match`
against its as-built netlist. Gate-level verification passes, and the
committed layout meets the ratified per-corner timing targets at all 18
corners in a run without parasitics. Timed with its extracted SPEF, the same
layout misses setup at eight slow-silicon corners ([record
`20261221-170000-977d117`](verification/records/sta-corner-sweep/records/20261221-170000-977d117.md)),
and what the block is held to at those corners is left to the operator by
[DR-0024](spec/decision-records/0024-the-eight-slow-corner-periods-miss-setup-under-the-extracted-spef-and-the-choice-is-the-operators.md)
(`proposed`). The design has yet to tape out or be measured in silicon.

**Built agent-native.** Every line of RTL, every testbench, every decision
record and line of documentation in this repo was produced by AI agents
working from a ratified spec and an append-only evidence trail — not
human-authored work that agents merely assisted with. Verification is the
product: correctness is a bit-exact cocotb check against a reference model,
run before any optimization claim is entertained. Where the agents hit
friction with the open-source tooling — most often
[klayout-tools](https://github.com/2AMLogic/klayout-tools) itself — that
friction gets filed as a public issue against the tool, so the fix benefits
everyone using sky130, not just this repo.

## What this block is

Square-and-multiply modular exponentiation over a shared MSB-first
interleaved ("Blakley") modular multiplier — one real modular multiplier,
reused across exponent bits, rather than an unrolled datapath. Parameterized
on `WIDTH`, verified bit-exact against Python's `pow(base, exp, mod)` at
`WIDTH` = 4, 6, 8, and 16.

## Why a digital block, in a program of analog ones

The sibling canaries (`gf180-bandgap`, `gf180-pll`, and the rest) are analog
blocks on open PDKs. This one exists because **a mixed-signal design system
requires a digital flow underneath it** — you cannot build one on an
analog-only toolchain. This block is the prerequisite, not a detour: it
exercises synthesis, place-and-route, functional verification, and the seam
where digital output re-enters the layout tools, which the analog canaries
structurally cannot reach.

## The baseline, and what it is not

Our correct implementation synthesizes to **682 cells** at `WIDTH=16`
(`klt synthesize`, Yosys against `sky130_fd_sc_hd`/`tt_025C_1v80`, sky130A
via ciel). That number is recorded in
[`docs/baseline.md`](docs/baseline.md) with the exact reproduction recipe.

The task was chosen after Alibaba's Qwen3.8-Max post
([2026-08-02](https://qwen.ai/blog?id=qwen3.8)) reported an agent optimizing
a GCD/RSA modexp accelerator from 8,298 to 678 Yosys cells on a comparable
open stack. **Those numbers and ours are not comparable, in either
direction.** Yosys cell counts are standard-cell-library dependent, and that
work targeted Nangate45 while this block targets sky130. We did not beat 678
and we make no claim to have; equally, our 682 is not evidence that their
optimization was small. Different libraries are simply different
measurements.

What the comparison *did* produce is a useful structural finding: a
naturally-written correct core lands near their optimized scale, not their
starting scale, which means their published 8,298 figure describes a
deliberately un-optimized starting RTL rather than a natural implementation.
That starting RTL was never published, so it cannot be reconstructed. This
repo therefore optimizes from a good core rather than recreating a bad one —
the honest version of the exercise, and the one that produces a block worth
taping out.

## Target specification

The ratified spec, with a decision record for each previously-open
question, lives in [`spec/modexp.md`](spec/modexp.md).

Maturity ladder: RTL + bit-exact verification → synthesis baseline →
place-and-route with timing closure → DRC/LVS-clean GDS → shuttle seat →
measured silicon. **Current position: T1 sim-validated.** The
[graded tier report](verification/signoff/tier-report.json) records 10 items
met and one not applicable. Propagated-clock STA reports zero setup and hold
violations at all 18 ratified DR-0021 per-corner targets. Setup margins at the
seven revised slow corners are thin. The sweep used no SPEF or clock
uncertainty, so that result is for a run without parasitics. A later run of
the same layout with its extracted SPEF ([record
`20261221-170000-977d117`](verification/records/sta-corner-sweep/records/20261221-170000-977d117.md))
shows setup slack of -1.44350 ns to -6.06777 ns at eight slow-silicon
corners (worst at the binding corner `ss_n40C_1v28`), and the other ten
corners still meet their periods; what the block is held to at the eight is
the operator's choice
([DR-0024](spec/decision-records/0024-the-eight-slow-corner-periods-miss-setup-under-the-extracted-spef-and-the-choice-is-the-operators.md),
`proposed`). The delay-annotated gate-level regression passes
with partial SDF annotation. Cell delays are annotated, the SDF's net delays
are all zero, and the `TIMINGCHECK` sections are dropped. See the [signoff claim](docs/signoff-claim.md)
and [gate-level verification guide](verification/gate-level/README.md).

What the evidence has to do next is laid out in the T1→T4 ladder at
[`2AMLogic/klayout-tools`'s `docs/design-evidence-tiers.md`
(v0.10.15)](https://github.com/2AMLogic/klayout-tools/blob/v0.10.15/docs/design-evidence-tiers.md),
bundled inside the pinned `klayout-tools==0.10.15` wheel that grades
[`verification/signoff/tier-report.json`](verification/signoff/tier-report.json).

## Reproducing it

```bash
./scripts/setup-env.sh   # .venv + pinned klt + pinned Yosys/ABC build (verified
                         # by content hash) + pinned sky130A, and a report of
                         # any missing iverilog/openroad
npm run test             # WIDTH = 4/6/8/16 bit-exact cross-check under Icarus
npm run test:interface   # interface contract (done, start, reset, latency, result)
npm run test:mutation    # seeded-mutant check: the bit-exact gate can fail
npm run lint             # evidence-record lint and verification checks
```

Pinned tool and PDK versions are in [`docs/environment.md`](docs/environment.md).
CI runs the tool-light legs above on every PR; the PDK-heavy legs (`klt
synthesize`, and later place-and-route and DRC/LVS) are run locally against
that pinned environment and committed as append-only records under
`verification/records/`. That split is stated explicitly in
[`verification/README.md`](verification/README.md), which is the
authoritative description of the evidence-record format.

## Repo layout

```
spec/          ratified spec + decision records
rtl/           Verilog sources
verification/  cocotb testbenches, Icarus cross-checks, post-route
               gate-level simulation, append-only records
flow/          synthesis + place-and-route recipes (Yosys, OpenROAD)
layout/        GDS + DRC/LVS reports (klayout-tools driven)
docs/          baseline record, environment setup
measurements/  silicon characterization (empty until tape-out)
scripts/       environment provisioning
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
