# Testbench inventory (T1 item 9)

Human-readable context for T1 item 9; the graded artifact is
`../inventory-item9.json` (attested by `klt signoff --attest 9`), not this file.
Paths are repo-root-relative. Environment: `./scripts/setup-env.sh &&
source .venv/bin/activate` (cocotb 2.1.0, Icarus Verilog), per
`docs/environment.md`, which also pins the PDK revision (`sky130A`,
`open_pdks` `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`).

## Claimed measurements and their testbenches

| Claim | Testbench | Cold-start invocation |
|---|---|---|
| Bit-exact `base^exp mod m` vs Python `pow`, RTL, `WIDTH=16` | `verification/test_modexp.py` (+ `verification/_dut.py`) | `klt functional-verification verification/request-modexp.json --format json` |
| Same, at `WIDTH` = 4, 6, 8, 16, 500 pinned-seed random cases each | `verification/cross_check_tb.py`, driven by `verification/cross_check.py` | `python3 verification/cross_check.py` (`npm run test`; run by CI job `cross-check`) |
| Interface contract of decision records 0001 (Decision 3) and 0023 at the RTL: `done` is a one-cycle pulse, `start` while busy is dropped, reset mid-computation clears the outputs at once and the core recovers, latency follows the 0001 formula, `result` is the answer and below the modulus on the `done` cycle, and holds while idle (nothing is asserted about it while busy) | `verification/test_modexp_interface.py`, driven by `verification/interface_check.py` (`verification/request-modexp-interface.json`) | `python3 verification/interface_check.py` (`npm run test:interface`; default `WIDTH`, then `WIDTH` = 4, 6, 8, 16; run by CI job `cross-check`) |
| Each asserting interface test fails on a one-line RTL mutant written for it | `verification/interface-mutants.json`, applied by `verification/interface_check.py --mutants` through `klt functional-verification --mutations` | `python3 verification/interface_check.py --mutants` (`npm run test:interface:mutants`; run by CI job `cross-check`) |
| The interface driver's verdicts, and the mutant list against the RTL and the test module | `verification/test_interface_check.py` | `python3 verification/test_interface_check.py` (in `npm run lint`) |
| Same suite, unmodified, against the gate-level netlist derived from the routed layout, with net-delay SDF back-annotation | `verification/test_modexp.py` via `verification/gate-level/` (`gate_level_cross_check.py`, `request-modexp-gate-level.json`) | `./verification/gate-level/run-gate-level-sim.sh` (local; needs the sky130A PDK) |
| The gate-level netlist converter | `verification/gate-level/test_spice_to_verilog.py` | `python3 verification/gate-level/test_spice_to_verilog.py` (in `npm run lint`) |
| Evidence-record linter and pin-sync checker | `verification/test_check_records.py`, `verification/test_check_pins.py` | `npm run lint` (CI job `records`) |
| Shared `klt` plumbing: `$KLT`/interpreter-adjacent/`$PATH` resolution and the stderr error-envelope unwrap used by both cross-check drivers | `verification/test_repo_utils.py` (self-test of `verification/_repo_utils.py`) | `npm run lint` (CI job `records`) |
| No-`klt` FATAL in the RTL cross-check gate (the documented pin-check recipe reaching `npm run test`) | `verification/test_cross_check_klt_resolution.py` | `npm run lint` (CI job `records`) |
| `klt pdk find` driven through the resolved binary in the gate-level cross-check | `verification/test_gate_level_klt_resolution.py` | `npm run lint` (CI job `records`) |

## Claimed measurements with no testbench in the cocotb sense

DRC, LVS, `klt sta` corner timing and place-and-route metrics are
tool-run checks, not testbenches: their requests are committed
(`flow/*.json`, `layout/drc`, `layout/lvs`) and their results are
append-only records under `verification/records/`. They are out of this
inventory's claim.

## What CI runs

CI runs the RTL cross-check, the interface-contract regression with its
mutants, and the lint/self-tests. It does not run the gate-level simulation, which needs the PDK and is run locally and recorded
(`verification/records/gate-level-sim/`).
