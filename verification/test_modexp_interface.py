"""cocotb regression for the `modexp` interface contract.

`test_modexp.py` and `cross_check_tb.py` check *what* the core computes: each
reads `result` once, on the first cycle `done` is seen high. This module
checks *how the ports behave around that cycle*, which is what decision
record 0001 Decision 3 ratifies and what decision record 0023 corrects:

| Contract clause | Record | Test |
|---|---|---|
| after reset: idle, `done == 0`, `result == 0`, ready for `start` | 0001 | `test_reset_leaves_outputs_cleared_and_the_core_ready` |
| `done` is high for exactly one cycle per accepted `start` | 0001 | `test_done_is_a_single_cycle_pulse` |
| `start` while busy is dropped, not queued | 0001 | `test_start_while_busy_is_dropped` |
| `rst_n` low mid-computation clears `done`/`result` at once; the core recovers | 0001 | `test_reset_mid_computation_clears_outputs_and_recovers` |
| latency is `WIDTH*(WIDTH+3) + popcount(exp_in)*(WIDTH+2) + 2` | 0001 | `test_latency_matches_the_dr0001_formula` |
| `result` is the answer, and `< mod_in`, on the `done` cycle | 0001 | `test_result_is_valid_and_below_the_modulus_on_the_done_cycle` |
| `result` keeps that answer while the core is idle | 0001 | `test_result_holds_while_idle_after_done` |
| `result` is unspecified while the core is busy (observed, not asserted) | 0023 | `test_result_while_busy_is_reported` |
| operands are captured on the `start` cycle and may change afterwards | 0001 | `test_operands_are_captured_on_the_start_cycle` |
| `start` held across the return to idle restarts from the ports | 0001 | `test_start_held_through_done_restarts_from_the_ports` |

Sampling and counting convention
--------------------------------

Every number in this file is stated in **cycles as a synchronous consumer of
the ports sees them**:

- The bench drives inputs and samples outputs at the *falling* edge of `clk`,
  in the read-only phase. All of the core's registers update on the rising
  edge, so at the falling edge every port has been stable for half a period:
  the sample is exactly what the next rising edge captures, for the core
  (inputs) and for a flop reading the core (outputs), with no dependence on
  how a simulator orders a clock edge against the assignments it triggers.
- A transaction's cycle 0 is the cycle in which `start` is high, so the core
  samples `start` on the rising edge that ends cycle 0. Its **latency** `L` is
  the index of the cycle in which `done` is high, so a consumer samples
  `done == 1` exactly `L` rising edges after the edge that sampled `start`.

`L` is the count decision record 0001's formula gives. The rising edge that
*launches* `done` is edge `L - 1`: a count that reads `done` immediately after
an edge, rather than at the next one, comes out one lower than the formula.
That is a difference of convention, not of behaviour, and it is the reason
the convention is written down here.

The core is **busy** in cycles `1 .. L-1` (a `start` there is dropped) and
idle again in cycle `L` itself: a `start` in the `done` cycle is accepted.

What this module deliberately does not assert
---------------------------------------------

Nothing about `result` while the core is busy. Decision record 0023 leaves
the port unspecified there, so it may move, hold, read zero or carry `X`/`Z`
bits: a later datapath is free to suppress or change its working values.
`test_result_while_busy_is_reported` logs what the port does, for 0023's
measurement. `done` must be resolved in every cycle, and `result` in every
cycle after reset in which the core is not busy.

The bench uses the port list only (`clk`, `rst_n`, `start`, the three
operands, `done`, `result`), never a hierarchical reference.

This file is *input* to `klt functional-verification` (see
`request-modexp-interface.json`, and `interface_check.py` for the multi-`WIDTH`
run), not a pytest module: every test takes a cocotb-injected `dut`.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, ReadOnly, RisingEdge, Timer

CLK_PERIOD_NS = 10
# Idle cycles watched after `done` when a test has no reason to watch longer.
IDLE_TAIL = 4
# Random in-domain vectors per randomized loop (per elaborated WIDTH).
RANDOM_VECTORS = 16


def dr0001_latency(width: int, exp: int) -> int:
    """Decision record 0001's latency, in the cycles defined in the module
    docstring. Written from the record's text, not from the RTL."""
    return width * (width + 3) + exp.bit_count() * (width + 2) + 2


def _resolved(handle, name: str) -> int:
    """`handle`'s value as an int. An `X`/`Z` bit is a failure here, never
    silently read as 0."""
    value = handle.value
    assert value.is_resolvable, f"`{name}` carries an unresolved bit: {value}"
    return int(value)


def _value_or_none(handle) -> int | None:
    """`handle`'s value as an int, or `None` if any bit is `X`/`Z`. For
    `result`, which record 0023 leaves unspecified while the core is busy.
    `None` equals no int, so a comparison outside the busy window still fails."""
    value = handle.value
    return int(value) if value.is_resolvable else None


@dataclass(frozen=True)
class Sample:
    """The ports in one cycle, as the rising edge that ends it captures them."""

    start: int
    done: int
    result: int | None  # `None`: unresolved bits


@dataclass(frozen=True)
class Txn:
    """One `start` and everything sampled up to `tail` cycles past `done`.

    `window[0]` is the cycle `start` is high; `window[latency]` is the cycle
    `done` is first high.
    """

    operands: tuple[int, int, int]
    window: tuple[Sample, ...]
    latency: int

    @property
    def at_done(self) -> Sample:
        return self.window[self.latency]

    @property
    def busy(self) -> tuple[Sample, ...]:
        return self.window[1 : self.latency]

    @property
    def tail(self) -> tuple[Sample, ...]:
        return self.window[self.latency + 1 :]

    @property
    def done_cycles(self) -> list[int]:
        return [k for k, sample in enumerate(self.window) if sample.done]


class Bench:
    """Falling-edge driver/sampler for the `modexp` ports."""

    def __init__(self, dut):
        self.dut = dut
        self.width = len(dut.result)
        self.mask = (1 << self.width) - 1
        # Bound on every wait for `done`: several times the longest latency
        # any exponent can produce, so a hung core fails the test that hung
        # it instead of running the simulator to its wall-clock limit.
        self.wait_cap = 8 * self.width * (self.width + 4) + 64

    async def cycle(self, start: int = 0, base: int = 0, exp: int = 0, mod: int = 0) -> Sample:
        """Advance one cycle: drive the inputs, then sample every port."""
        dut = self.dut
        await FallingEdge(dut.clk)
        dut.start.value = start
        dut.base_in.value = base
        dut.exp_in.value = exp
        dut.mod_in.value = mod
        await ReadOnly()
        return Sample(start, _resolved(dut.done, "done"), _value_or_none(dut.result))

    async def idle(self, cycles: int) -> list[Sample]:
        return [await self.cycle() for _ in range(cycles)]

    async def assert_reset_between_edges(self, after_ns: int, *, clk_high: bool) -> Sample:
        """Drive `rst_n` low strictly between two `clk` edges and sample the
        outputs 1 ns later, still before the next edge.

        With `clk_high` the strike lands `after_ns` after the next rising
        edge (clock high), otherwise `after_ns` after the current falling
        edge (clock low). Either way no `clk` edge separates the strike from
        the returned sample, so it can only reflect an *asynchronous* reset.
        """
        assert 0 < after_ns < CLK_PERIOD_NS // 2 - 1, after_ns
        dut = self.dut
        if clk_high:
            await RisingEdge(dut.clk)
        await Timer(after_ns, unit="ns")
        dut.rst_n.value = 0
        dut.start.value = 0
        await Timer(1, unit="ns")
        await ReadOnly()
        return Sample(0, _resolved(dut.done, "done"), _value_or_none(dut.result))

    async def release_reset(self) -> None:
        """Release `rst_n` at a falling edge, half a period away from the
        rising edge -- the synchronized release the contract asks of the
        integrator."""
        await FallingEdge(self.dut.clk)
        self.dut.rst_n.value = 1


async def bring_up(dut) -> tuple[Bench, list[Sample]]:
    """Clock, reset and release. Every test owns its own bring-up.

    Returns the bench and what it sampled: three cycles with `rst_n` low,
    then two idle cycles after the release.
    """
    dut.rst_n.value = 0
    dut.start.value = 0
    dut.base_in.value = 0
    dut.exp_in.value = 0
    dut.mod_in.value = 0
    # The first clock edge must not coincide with the values above (issue #921).
    await Timer(CLK_PERIOD_NS, unit="ns")
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, unit="ns").start())
    bench = Bench(dut)
    seen = await bench.idle(3)
    await bench.release_reset()
    seen += await bench.idle(2)
    return bench, seen


async def transact(
    bench: Bench,
    operands: tuple[int, int, int],
    *,
    tail: int = IDLE_TAIL,
    keep_operands: bool = False,
    extra_start: tuple[int, int, int] | None = None,
    extra_start_at: frozenset[int] = frozenset(),
    scenario: str = "",
) -> Txn:
    """Pulse `start` for one cycle with `operands` and sample until `tail`
    cycles past the first `done`.

    After the `start` cycle the operand ports carry the bitwise complement
    of what was launched unless `keep_operands` is set, so every transaction
    also exercises "operands need not remain stable". `extra_start_at` names
    later cycles in which `start` is driven high again, with `extra_start`
    on the operand ports.

    Asserts only that `done` arrives within the bench's wait cap and that
    `result` is resolved outside the busy window (the `start` cycle, the
    `done` cycle and the tail). The caller must start from an idle core.
    """
    base, exp, mod = operands
    later = operands if keep_operands else tuple(~v & bench.mask for v in operands)
    window = [await bench.cycle(1, base, exp, mod)]
    latency = None
    while latency is None:
        k = len(window)
        assert k <= bench.wait_cap, (
            f"modexp{operands}{scenario}: no `done` within {bench.wait_cap} "
            f"cycles of `start` (WIDTH={bench.width})"
        )
        if k in extra_start_at:
            sample = await bench.cycle(1, *extra_start)
        else:
            sample = await bench.cycle(0, *later)
        window.append(sample)
        if sample.done:
            latency = k
    for _ in range(tail):
        window.append(await bench.cycle(0, *later))
    for k in (0, *range(latency, len(window))):
        assert window[k].result is not None, (
            f"modexp{operands}{scenario}: `result` carries an unresolved bit in "
            f"cycle {k}, outside the busy window (WIDTH={bench.width})"
        )
    return Txn(operands, tuple(window), latency)


def _rng(label: str) -> random.Random:
    """Per-test generator derived from the run's seed (`options.random_seed`,
    echoed as `environment.random_seed`), so a test's vectors do not depend
    on which other tests ran before it."""
    return random.Random(f"{cocotb.RANDOM_SEED}:{label}")


def _random_vector(
    rng: random.Random, width: int, mod_max: int | None = None
) -> tuple[int, int, int]:
    """One in-domain vector (decision record 0001 Decision 1): `mod > 1`,
    `base < mod`, any exponent."""
    hi = (1 << width) - 1
    mod = rng.randint(2, mod_max if mod_max is not None else hi)
    return rng.randint(0, mod - 1), rng.randint(0, hi), mod


def _directed_vectors(width: int) -> list[tuple[int, int, int]]:
    """In-domain corner vectors that exist at every WIDTH >= 4."""
    hi = (1 << width) - 1
    top = 1 << (width - 1)
    return [
        (3, 5, 13),
        (7, 0, 11),  # zero exponent: no multiply phase runs
        (5, 3, 7),
        (0, 0, 7),  # 0**0 == 1
        (0, 5, 7),  # the answer is 0
        (2, 2, 4),  # the answer is 0 through a pre-reduction sum equal to the modulus
        (6, 2, 9),  # the answer is 0 through a pre-reduction sum equal to twice the modulus
        (1, hi, 2),  # smallest modulus, every multiply phase runs
        (hi - 1, hi, hi),  # largest operands, every multiply phase runs
        (2, top, hi),  # only the top exponent bit set
        (hi - 2, 1, hi - 1),  # only the bottom exponent bit set
    ]


def _vectors(bench: Bench, label: str) -> list[tuple[int, int, int]]:
    rng = _rng(label)
    return _directed_vectors(bench.width) + [
        _random_vector(rng, bench.width) for _ in range(RANDOM_VECTORS)
    ]


@cocotb.test()
async def test_reset_leaves_outputs_cleared_and_the_core_ready(dut):
    """After reset `done == 0` and `result == 0`, and the core takes a `start`
    on the first rising edge after `rst_n` is released."""
    bench, seen = await bring_up(dut)
    for index, sample in enumerate(seen):
        assert (sample.done, sample.result) == (0, 0), (
            f"reset sample {index}: done={sample.done} result={sample.result}, "
            f"want done=0 result=0 (WIDTH={bench.width})"
        )

    operands = (3, 5, 13)
    want = pow(*operands)
    reference = await transact(bench, operands)
    assert reference.at_done.result == want, (
        f"modexp{operands} after reset: result={reference.at_done.result}, "
        f"want {want} (WIDTH={bench.width})"
    )

    # Reset again, then raise `start` in the same half period that releases
    # `rst_n`: the first rising edge out of reset is the one that samples it.
    await bench.assert_reset_between_edges(2, clk_high=False)
    await bench.idle(1)
    await bench.release_reset()
    dut.start.value = 1
    dut.base_in.value, dut.exp_in.value, dut.mod_in.value = operands
    after = []
    while not after or not after[-1].done:
        assert len(after) < bench.wait_cap, (
            f"modexp{operands} started on the first edge out of reset: no "
            f"`done` within {bench.wait_cap} cycles (WIDTH={bench.width})"
        )
        after.append(await bench.cycle())
    assert (len(after), after[-1].result) == (reference.latency, want), (
        f"modexp{operands} started on the first edge out of reset: `done` "
        f"after {len(after)} cycles with result={after[-1].result}, want "
        f"{reference.latency} cycles and {want} (WIDTH={bench.width})"
    )


@cocotb.test()
async def test_done_is_a_single_cycle_pulse(dut):
    """`done` is low from the `start` cycle through the busy window, high for
    exactly one cycle, and low afterwards."""
    bench, _ = await bring_up(dut)
    for index, operands in enumerate(_vectors(bench, "done")):
        # The first vector is watched for twice its own latency afterwards,
        # so a late second pulse cannot hide behind a short tail.
        tail = IDLE_TAIL if index else 2 * dr0001_latency(bench.width, operands[1])
        txn = await transact(bench, operands, tail=tail)
        assert txn.done_cycles == [txn.latency], (
            f"modexp{operands}: `done` high in cycles {txn.done_cycles} of a "
            f"{len(txn.window)}-cycle window, want exactly [{txn.latency}] "
            f"(WIDTH={bench.width})"
        )


@cocotb.test()
async def test_start_while_busy_is_dropped(dut):
    """A second `start` in any busy cycle changes nothing: one `done`, at the
    first computation's latency, with the first computation's answer, and no
    second computation afterwards."""
    bench, _ = await bring_up(dut)
    first = (2, (1 << (bench.width - 1)) | 1, 13)
    second = (6, 3, 11)
    want = pow(*first)
    assert want != pow(*second), "the two computations must be distinguishable"

    # Latencies are measured here, not taken from the formula, so this test
    # stands or falls on the handshake alone.
    reference = await transact(bench, first)
    second_reference = await transact(bench, second)
    assert reference.at_done.result == want, (
        f"undisturbed modexp{first}: result={reference.at_done.result}, want {want}"
    )
    # Long enough for a queued or late-accepted `second` to finish.
    quiet = second_reference.latency + IDLE_TAIL

    busy_cycles = range(1, reference.latency)
    scenarios = [(f"`start` pulsed in busy cycle {k}", frozenset({k})) for k in busy_cycles]
    scenarios.append(("`start` held through every busy cycle", frozenset(busy_cycles)))
    for label, extra_start_at in scenarios:
        txn = await transact(
            bench,
            first,
            tail=quiet,
            extra_start=second,
            extra_start_at=extra_start_at,
            scenario=f" with {label}",
        )
        assert txn.done_cycles == [reference.latency], (
            f"modexp{first} with {label}: `done` high in cycles "
            f"{txn.done_cycles}, want exactly [{reference.latency}] "
            f"(WIDTH={bench.width})"
        )
        assert txn.at_done.result == want, (
            f"modexp{first} with {label}: result={txn.at_done.result}, want "
            f"{want}; modexp{second} would give {pow(*second)} (WIDTH={bench.width})"
        )
        moved = [s.result for s in txn.tail if s.result != want]
        assert not moved, (
            f"modexp{first} with {label}: `result` left {want} for {moved[0]} "
            f"within {quiet} idle cycles of `done` -- a second computation "
            f"started (WIDTH={bench.width})"
        )


@cocotb.test()
async def test_reset_mid_computation_clears_outputs_and_recovers(dut):
    """`rst_n` driven low between clock edges forces `done == 0` and
    `result == 0` before the next edge, holds them there, and leaves the core
    able to run the next computation at its normal latency."""
    bench, _ = await bring_up(dut)
    operands = (2, (1 << (bench.width - 1)) | 1, 13)
    want = pow(*operands)
    assert want != 0, "the idle-reset case needs a non-zero answer on the port"
    reference = await transact(bench, operands)
    assert reference.at_done.result == want, (
        f"undisturbed modexp{operands}: result={reference.at_done.result}, want {want}"
    )
    latency = reference.latency

    # Cycles of a transaction at which reset strikes. `latency` is the
    # `done` cycle itself (reset must clear a high `done`), and
    # `latency + 2` is an idle cycle with the answer still on the port
    # (reset must clear a non-zero `result` whatever the busy window holds).
    strike_cycles = [1, 2, latency // 2, latency - 1, latency, latency + 2]
    outputs_were_live = False
    for index, strike in enumerate(strike_cycles):
        sample = await bench.cycle(1, *operands)
        for _ in range(strike):
            sample = await bench.cycle()
        outputs_were_live |= bool(sample.done or sample.result)
        where = f"reset in cycle {strike} of modexp{operands} (WIDTH={bench.width})"

        # Strikes alternate between the clock-low and clock-high half
        # periods and move within them, so none is aligned to a clock edge.
        after = await bench.assert_reset_between_edges(1 + index % 3, clk_high=bool(index % 2))
        assert (after.done, after.result) == (0, 0), (
            f"{where}: 1 ns after `rst_n` fell, with no clock edge in between, "
            f"done={after.done} result={after.result} (before: done={sample.done} "
            f"result={sample.result}), want done=0 result=0"
        )
        held = await bench.idle(2)
        await bench.release_reset()
        held += await bench.idle(3)
        stray = [(s.done, s.result) for s in held if (s.done, s.result) != (0, 0)]
        assert not stray, (
            f"{where}: outputs left reset state while idle: first (done, result)={stray[0]}"
        )

        txn = await transact(bench, operands, scenario=f" after {where}")
        assert txn.done_cycles == [latency] and txn.at_done.result == want, (
            f"{where}: the next computation gave `done` in cycles "
            f"{txn.done_cycles} with result={txn.at_done.result}, want "
            f"[{latency}] and {want}"
        )
    assert outputs_were_live, (
        "no reset strike found a non-zero output to clear -- the test proved nothing"
    )


@cocotb.test()
async def test_latency_matches_the_dr0001_formula(dut):
    """Cycles from `start` to `done` equal decision record 0001's formula for
    every exponent popcount class, whatever the base and modulus."""
    bench, _ = await bring_up(dut)
    width = bench.width
    hi = bench.mask
    top = 1 << (width - 1)
    alternating = int("01" * (width // 2), 2)
    rng = _rng("latency")
    exponents = [0, 1, top, top | 1, alternating, alternating << 1, hi >> 1, hi]
    exponents += [rng.randint(0, hi) for _ in range(RANDOM_VECTORS)]

    # The record's stated range, as a check on the helper above.
    assert dr0001_latency(width, 0) == width * (width + 3) + 2
    assert dr0001_latency(width, hi) == width * (2 * width + 5) + 2

    for exp in exponents:
        for base, mod in ((3, 13), (hi - 1, hi)):
            txn = await transact(bench, (base, exp, mod))
            want = dr0001_latency(width, exp)
            assert txn.latency == want, (
                f"modexp({base}, {exp}, {mod}): `done` in cycle {txn.latency} "
                f"after `start`, decision record 0001 gives {want} "
                f"(WIDTH={width}, popcount(exp)={exp.bit_count()})"
            )


@cocotb.test()
async def test_result_is_valid_and_below_the_modulus_on_the_done_cycle(dut):
    """On the `done` cycle `result < mod_in` and `result == pow(base, exp, mod)`."""
    bench, _ = await bring_up(dut)
    rng = _rng("result")
    vectors = _vectors(bench, "result-wide")
    # Small moduli make a partial product land exactly on the modulus (or on
    # twice it) often, which is where an unreduced result would come from.
    vectors += [_random_vector(rng, bench.width, mod_max=15) for _ in range(4 * RANDOM_VECTORS)]
    for operands in vectors:
        txn = await transact(bench, operands, tail=0)
        got = txn.at_done.result
        mod = operands[2]
        assert got < mod, (
            f"modexp{operands}: result={got} on the `done` cycle is not below "
            f"the modulus {mod} (WIDTH={bench.width})"
        )
        want = pow(*operands)
        assert got == want, (
            f"modexp{operands}: result={got} on the `done` cycle, want {want} "
            f"(WIDTH={bench.width})"
        )


@cocotb.test()
async def test_result_holds_while_idle_after_done(dut):
    """Once `done` has pulsed, `result` keeps the answer for as long as the
    core stays idle."""
    bench, _ = await bring_up(dut)
    for operands in _vectors(bench, "idle-hold"):
        tail = 2 * dr0001_latency(bench.width, operands[1])
        txn = await transact(bench, operands, tail=tail)
        answer = txn.at_done.result
        moved = [(k, s.result) for k, s in enumerate(txn.tail, 1) if s.result != answer]
        assert not moved, (
            f"modexp{operands}: `result` was {answer} on the `done` cycle and "
            f"{moved[0][1]} {moved[0][0]} idle cycle(s) later (WIDTH={bench.width})"
        )


@cocotb.test()
async def test_result_while_busy_is_reported(dut):
    """Report what `result` does while the core is busy, the measurement
    decision record 0023 cites.

    0023 leaves the port unspecified there, so nothing about the busy window
    is asserted. The assertions are on the idle cycle before each `start`.
    """
    bench, _ = await bring_up(dut)
    previous = 0  # the reset value
    for operands in ((3, 5, 13), (7, 0, 11), (5, 3, 7), (6, 9, 13)):
        txn = await transact(bench, operands)
        assert txn.window[0].result == previous, (
            f"modexp{operands}: expected the previous result {previous} on the "
            f"port in the `start` cycle, saw {txn.window[0].result}"
        )
        departures = sum(1 for s in txn.busy if s.result != previous)
        # The values the port took from the `start` cycle to the `done` cycle,
        # in order (`None`: unresolved bits). Reported, never asserted.
        seen = [txn.window[0].result]
        for sample in txn.window[1 : txn.latency + 1]:
            if sample.result != seen[-1]:
                seen.append(sample.result)
        dut._log.info(
            "modexp%s -> %d at WIDTH=%d: previous result %d; `result` changed %d "
            "time(s) from the `start` cycle to the `done` cycle (%s) and differed "
            "from the previous result in %d of %d busy cycles",
            operands,
            txn.at_done.result,
            bench.width,
            previous,
            len(seen) - 1,
            " -> ".join(str(v) for v in seen),
            departures,
            len(txn.busy),
        )
        previous = txn.at_done.result


@cocotb.test()
async def test_operands_are_captured_on_the_start_cycle(dut):
    """The operand ports matter only in the `start` cycle: holding them and
    changing them afterwards give the same answer at the same latency."""
    bench, _ = await bring_up(dut)
    for operands in _vectors(bench, "capture"):
        want = pow(*operands)
        held = await transact(bench, operands, keep_operands=True)
        changed = await transact(bench, operands, keep_operands=False)
        for label, txn in (("held", held), ("changed after `start`", changed)):
            assert txn.at_done.result == want, (
                f"modexp{operands} with operand ports {label}: "
                f"result={txn.at_done.result}, want {want} (WIDTH={bench.width})"
            )
        assert held.latency == changed.latency, (
            f"modexp{operands}: latency {held.latency} with operand ports held, "
            f"{changed.latency} with them changed after `start` (WIDTH={bench.width})"
        )


@cocotb.test()
async def test_start_held_through_done_restarts_from_the_ports(dut):
    """The hazard decision record 0001 documents: `start` still high in the
    `done` cycle launches a new computation on whatever the operand ports
    carry in that cycle."""
    bench, _ = await bring_up(dut)
    first = (2, (1 << (bench.width - 1)) | 1, 13)
    on_ports = (6, 3, 11)
    first_reference = await transact(bench, first)
    ports_reference = await transact(bench, on_ports)

    window = [await bench.cycle(1, *first)]
    want_done = [
        first_reference.latency,
        first_reference.latency + ports_reference.latency,
    ]
    for _ in range(want_done[-1] + IDLE_TAIL):
        # `start` stays high for good; from here on the ports carry `on_ports`.
        window.append(await bench.cycle(1, *on_ports))
    done_cycles = [k for k, s in enumerate(window) if s.done]
    assert done_cycles == want_done, (
        f"`start` held high from modexp{first} onwards with {on_ports} on the "
        f"ports: `done` in cycles {done_cycles}, want {want_done} "
        f"(WIDTH={bench.width})"
    )
    got = [window[k].result for k in done_cycles]
    want = [pow(*first), pow(*on_ports)]
    assert got == want, (
        f"`start` held high from modexp{first} onwards with {on_ports} on the "
        f"ports: results {got} on the two `done` cycles, want {want} "
        f"(WIDTH={bench.width})"
    )
