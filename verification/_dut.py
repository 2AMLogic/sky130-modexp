"""Shared DUT-driving helpers for `modexp.v` cocotb testbenches.

`reset()` and `run_modexp()` are the reset sequencing / start-done handshake
/ timeout loop shared, byte-identical, by `test_modexp.py`, `cross_check_tb.py`,
and `repro_out_of_domain_mismatch.py`. Centralizing them here means a future
change to the reset pulse width or the handshake protocol only needs to
happen once instead of being replayed in three files that could otherwise
drift out of sync.

This module is a plain sibling import (`from _dut import reset, run_modexp`),
not a cocotb test module itself -- pytest and cocotb both leave it alone
since it defines no `@cocotb.test()` cases.

Both coroutines change every input, the `rst_n` release included, at a
falling `clk` edge (issue #921). On a netlist with cell delays the clock tree
delays the rising edge at the flops, so an input changed right after the
bench's rising edge would already be new when the flops sample it.

`start_clock()` applies the idle input values before the first clock edge, so
SDF timing monitors see no input change next to that edge.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

CLK_PERIOD_NS = 10


def _drive_idle(dut):
    """`rst_n` asserted and every other input zero."""
    dut.rst_n.value = 0
    dut.start.value = 0
    dut.base_in.value = 0
    dut.exp_in.value = 0
    dut.mod_in.value = 0


async def start_clock(dut):
    """Apply the initial input values, then one period later start `clk`.

    The half-period wait comes first because a previous test in the same
    simulation ends on a rising edge: writing at once would change the inputs
    at that edge.
    """
    await Timer(CLK_PERIOD_NS // 2, unit="ns")
    _drive_idle(dut)
    await Timer(CLK_PERIOD_NS, unit="ns")
    cocotb.start_soon(Clock(dut.clk, CLK_PERIOD_NS, unit="ns").start())


async def reset(dut):
    _drive_idle(dut)
    await ClockCycles(dut.clk, 3)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await RisingEdge(dut.clk)


async def run_modexp(dut, base, exp, mod, timeout_cycles=20000):
    """Drive one start/done handshake; return the core's result.

    The cycle budget is generous: the core is O(WIDTH^2) -- WIDTH exponent
    steps, each up to two WIDTH-bit interleaved modular multiplies -- so a
    16-bit operand needs a few hundred cycles worst case.
    """
    await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.base_in.value = base
    dut.exp_in.value = exp
    dut.mod_in.value = mod
    dut.start.value = 1
    await FallingEdge(dut.clk)  # one rising edge has sampled `start`
    dut.start.value = 0

    for _ in range(timeout_cycles):
        await RisingEdge(dut.clk)
        if dut.done.value == 1:
            return int(dut.result.value)
    raise RuntimeError(
        f"modexp({base}, {exp}, {mod}) did not assert done within "
        f"{timeout_cycles} cycles"
    )
