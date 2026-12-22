"""cocotb testbench: cycles from `start` to `done`, and whether `result` holds.

Driven by `run-candidates.py` through `klt functional-verification`, with
the same request shape `verification/cross_check.py` builds (one `WIDTH` per
request, `request.parameters`). One test, `test_latency_hold`, draws
in-domain vectors (`mod_in > 1`, `base_in < mod_in`, the domain of decision
record 0001 Decision 1) and, for each, measures three things:

- `cycles` -- the DR-0001 count: the number of `clk` edges from the one at
  which `start` is sampled through the one that registers `done`, inclusive.
  Everything is read on the `negedge` after each edge, which is the value
  that edge registered (the pre-NBA value the next edge sees), so this is
  the convention `verification/cycle-price/cycle_price_tb.v` is calibrated
  to. `LH_EXPECT=control` asserts the count equals record 0001's formula
  `WIDTH*(WIDTH+3) + popcount(exp_in)*(WIDTH+2) + 2` on every vector, which
  calibrates the counting method here against the shipped schedule.
- `hold_violations` -- how many busy edges find `result` different from the
  value it held on the eve of `start`. A busy edge is one from the
  start-sampling edge up to, but not including, the one that registers
  `done` (`cycles - 1` edges per vector). `LH_HOLD=1` asserts 0 on every
  vector.
- the result on the cycle `done` registers, bit-exact against Python
  `pow(base, exp, mod)`.

Configuration is entirely through environment variables:

- `LH_MODE` -- `exhaustive` (every in-domain `(base, exp, mod)` triple at
  this `WIDTH`) or `random` (`LH_CASES` draws from `random.Random(LH_SEED)`).
- `LH_EXPECT` -- `control` (record 0001's formula) or `fixed`
  (`WIDTH*(2*WIDTH+5) + 2`, the all-ones bound at every `exp_in`).
- `LH_HOLD` -- `1` to require `result` to hold through every busy edge.
- `LH_TRANSCRIPT` -- one JSON line per vector, plus a final `summary` line.
"""

import json
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge

sys.path.insert(0, os.environ["LH_HELPER_DIR"])
from _dut import reset as _reset  # noqa: E402

_TIMEOUT_CYCLES = 20000


def _expected_cycles(expect: str, width: int, exp: int) -> int:
    if expect == "control":
        return width * (width + 3) + exp.bit_count() * (width + 2) + 2
    if expect == "fixed":
        return width * (2 * width + 5) + 2
    raise ValueError(f"LH_EXPECT={expect!r}: expected 'control' or 'fixed'")


def _vectors(mode: str, width: int, cases: int, seed: int) -> list[tuple[int, int, int]]:
    hi = (1 << width) - 1
    if mode == "exhaustive":
        return [(base, exp, mod) for mod in range(2, hi + 1) for base in range(mod) for exp in range(hi + 1)]
    if mode == "random":
        rng = random.Random(seed)
        vecs = []
        for _ in range(cases):
            mod = rng.randint(2, hi)
            vecs.append((rng.randint(0, mod - 1), rng.randint(0, hi), mod))
        return vecs
    raise ValueError(f"LH_MODE={mode!r}: expected 'exhaustive' or 'random'")


async def _measure(dut, base: int, exp: int, mod: int) -> tuple[int, int, int]:
    """One start/done handshake, driven and sampled on `negedge`s.

    Returns `(cycles, hold_violations, result_at_done)`. Enters on a
    `negedge` at which the core is idle and `done` is low; leaves on the
    `negedge` after the edge that registered `done`.
    """
    await FallingEdge(dut.clk)  # the edge after the one that registered `done` clears it
    if int(dut.done.value) != 0:
        raise RuntimeError("entered _measure with `done` still high")
    pre_start = int(dut.result.value)
    dut.base_in.value = base
    dut.exp_in.value = exp
    dut.mod_in.value = mod
    dut.start.value = 1
    await FallingEdge(dut.clk)  # the posedge just past sampled start: edge 1
    dut.start.value = 0
    cycles = 1
    hold_violations = 0
    while int(dut.done.value) == 0:
        hold_violations += int(dut.result.value) != pre_start
        if cycles > _TIMEOUT_CYCLES:
            raise RuntimeError(
                f"modexp({base}, {exp}, {mod}) did not assert done within {_TIMEOUT_CYCLES} cycles"
            )
        await FallingEdge(dut.clk)
        cycles += 1
    # `done` reads high: the posedge just past is the one that registered
    # it and closes the count; it is not a busy edge.
    return cycles, hold_violations, int(dut.result.value)


@cocotb.test()
async def test_latency_hold(dut):
    mode = os.environ["LH_MODE"]
    expect = os.environ["LH_EXPECT"]
    require_hold = os.environ["LH_HOLD"] == "1"
    cases = int(os.environ.get("LH_CASES", "0"))
    seed = int(os.environ.get("LH_SEED", "0"))
    transcript_path = os.environ["LH_TRANSCRIPT"]

    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await _reset(dut)
    await FallingEdge(dut.clk)

    width = len(dut.result)
    vectors = _vectors(mode, width, cases, seed)
    bad_result = []
    bad_cycles = []
    hold_failures = []
    cycle_counts: dict[int, int] = {}
    hold_violation_total = 0
    cycle_total = 0

    with open(transcript_path, "w", encoding="utf-8") as transcript:
        for case, (base, exp, mod) in enumerate(vectors):
            cycles, hold_violations, got = await _measure(dut, base, exp, mod)
            want = pow(base, exp, mod)
            expected_cycles = _expected_cycles(expect, width, exp)
            if got != want:
                bad_result.append((case, base, exp, mod, got, want))
            if cycles != expected_cycles:
                bad_cycles.append((case, base, exp, mod, cycles, expected_cycles))
            if require_hold and hold_violations:
                hold_failures.append((case, base, exp, mod, hold_violations))
            cycle_counts[cycles] = cycle_counts.get(cycles, 0) + 1
            cycle_total += cycles
            hold_violation_total += hold_violations
            transcript.write(
                json.dumps(
                    {
                        "width": width,
                        "case": case,
                        "base": base,
                        "exp": exp,
                        "mod": mod,
                        "popcount": exp.bit_count(),
                        "cycles": cycles,
                        "hold_violations": hold_violations,
                        "got": got,
                        "want": want,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        summary = {
            "summary": True,
            "width": width,
            "mode": mode,
            "expect": expect,
            "hold_required": require_hold,
            "vectors": len(vectors),
            "result_mismatches": len(bad_result),
            "cycle_mismatches": len(bad_cycles),
            "hold_failures": len(hold_failures),
            "cycles_min": min(cycle_counts),
            "cycles_max": max(cycle_counts),
            "cycles_mean": cycle_total / len(vectors) if vectors else 0.0,
            "distinct_cycle_counts": len(cycle_counts),
            "busy_cycles": cycle_total - len(vectors),
            "hold_violation_cycles": hold_violation_total,
        }
        transcript.write(json.dumps(summary, sort_keys=True) + "\n")

    assert not bad_result, (
        f"{len(bad_result)}/{len(vectors)} result mismatches at WIDTH={width}: "
        f"{bad_result[:5]}{'...' if len(bad_result) > 5 else ''}"
    )
    assert not bad_cycles, (
        f"{len(bad_cycles)}/{len(vectors)} cycle-count mismatches at WIDTH={width} "
        f"(LH_EXPECT={expect}): {bad_cycles[:5]}{'...' if len(bad_cycles) > 5 else ''}"
    )
    assert not hold_failures, (
        f"{len(hold_failures)}/{len(vectors)} vectors changed `result` while busy "
        f"at WIDTH={width}: {hold_failures[:5]}{'...' if len(hold_failures) > 5 else ''}"
    )
