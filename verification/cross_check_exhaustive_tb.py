"""cocotb testbench module for the exhaustive in-domain sweep at small `WIDTH`.

Driven by `verification/cross_check.py --exhaustive`, which names this
module in the `klt functional-verification` request it writes per `WIDTH`.
It is the enumerating counterpart of `cross_check_tb.py`: that module
*draws* `CROSS_CHECK_CASES` vectors from a seeded `random.Random`, this one
*enumerates* every vector of the DR-0001 input domain (`base < mod`,
`mod > 1`, every `exp`) and asserts bit-exactness against Python's own
`pow(base, exp, mod)` for each.

It is a separate module, not a mode of `cross_check_tb.py`, because live
evidence records pin that file's content hash (issue #670): editing it
would turn the record lint red.

One test, `test_cross_check_exhaustive`. The `WIDTH` comes from
`len(dut.result)` and the loop bounds from the `WIDTH` alone -- this module
reads neither `CROSS_CHECK_CASES` nor `CROSS_CHECK_SEED`. The driver
computes the domain size on its own, in closed form, and requires the
transcript to hold exactly that many lines, so the count is derived twice
and the two must agree.

Every vector is appended to `CROSS_CHECK_TRANSCRIPT` as one JSON line with
the same seven sorted keys `cross_check_tb.py` writes. The enumeration
order is fixed, so two runs produce byte-identical transcripts by
construction.
"""

import json
import os
import sys

import cocotb
from cocotb.clock import Clock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _dut import reset as _reset  # noqa: E402
from _dut import run_modexp as _run_modexp  # noqa: E402

# The domain grows roughly as 2^(3*WIDTH - 1): 1,904 vectors at WIDTH=4, 15,840 at
# WIDTH=5, 128,960 at WIDTH=6. `cross_check.py` carries the same pair as
# `EXHAUSTIVE_WIDTHS`; `test_cross_check_exhaustive.py` holds the two equal.
SUPPORTED_WIDTHS = (4, 5)


def in_domain_vectors(width):
    """Every in-domain `(mod, base, exp)` at `width`, each exactly once.

    The order is fixed: `mod` ascending 2..2^width-1, then `base` ascending
    0..mod-1, then `exp` ascending 0..2^width-1. Raises `ValueError` at
    once, before anything is yielded, for a `width` outside
    `SUPPORTED_WIDTHS`.
    """
    if width not in SUPPORTED_WIDTHS:
        raise ValueError(
            f"exhaustive sweep supports WIDTH in {SUPPORTED_WIDTHS}, "
            f"got WIDTH={width}"
        )
    top = 1 << width
    return (
        (mod, base, exp)
        for mod in range(2, top)
        for base in range(mod)
        for exp in range(top)
    )


@cocotb.test()
async def test_cross_check_exhaustive(dut):
    """Exhaustive bit-exact cross-check over the whole input domain.

    `CROSS_CHECK_TRANSCRIPT` is the path the per-vector JSONL transcript is
    written to. Any `WIDTH` outside `SUPPORTED_WIDTHS` fails here, before
    the clock starts and before a transcript exists.
    """
    width = len(dut.result)
    vectors = in_domain_vectors(width)
    transcript_path = os.environ["CROSS_CHECK_TRANSCRIPT"]

    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await _reset(dut)

    total = 0
    mismatch_count = 0
    examples = []
    with open(transcript_path, "w", encoding="utf-8") as transcript:
        for case, (mod, base, exp) in enumerate(vectors):
            got = await _run_modexp(dut, base, exp, mod)
            want = pow(base, exp, mod)
            if got != want:
                mismatch_count += 1
                if len(examples) < 5:
                    examples.append((case, base, exp, mod, got, want))
            transcript.write(
                json.dumps(
                    {
                        "width": width,
                        "case": case,
                        "base": base,
                        "exp": exp,
                        "mod": mod,
                        "got": got,
                        "want": want,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
            total = case + 1

    assert not mismatch_count, (
        f"{mismatch_count}/{total} mismatches at WIDTH={width}: "
        f"{examples}{'...' if mismatch_count > len(examples) else ''}"
    )
