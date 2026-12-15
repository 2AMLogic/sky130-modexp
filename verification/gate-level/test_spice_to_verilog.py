#!/usr/bin/env python3
"""Self-test for `verification/gate-level/spice_to_verilog.py`.

That script is the only thing standing between "we simulated the routed
layout" and "we simulated something that merely looks like it". A converter
that silently drops instances, mis-binds a positional SPICE argument to the
wrong pin, or quietly stops noticing that its output no longer matches the
extraction report would produce a *passing* gate-level run against the wrong
netlist -- a failure mode with no test failure attached to it. So each
property the conversion relies on gets an executable case here.

Two independent halves, both dependency-free (no PDK, no simulator, so this
runs in CI exactly as `verification/test_check_records.py` does):

1. **Synthetic fixture cases** -- a hand-written miniature SPICE
   abstraction + LEF are written to a temp dir and the *real*
   `spice_to_verilog.py` is run against them as a subprocess. Covers pin
   binding, power-pin dropping, structural port-direction derivation, bus
   reassembly (both top-level ports and, issue #83, an internal
   DEF-net-named bus), and every validation path the converter has. Each
   has a negative control that asserts a nonzero `--check` exit *and* the
   converter's own diagnostic: the six provenance guards (per-cell-type
   instance counts, `pin_count`, `nets[]` membership -- both an omitted
   labelled net and an unescaped `$<n>` vs `\\$<n>` spelling -- at most one
   driver per net, every cell input driven, `X`-card arity) and the
   structural `--check` paths (a cell pin with no LEF `DIRECTION` plus the
   SPICE-vs-LEF signal pin-set mismatch, a power/signal overlap on a
   non-top rail net, an unconnected top-level pin, mixed directions across
   a bus, non-contiguous bit indices on a port bus and on an internal bus).
   In the positive direction, a real top-level `VDD`/`VSS` power port pair
   (issue #83) is covered: recognized rather than misreported as a
   short/unconnected.

2. **Committed-artifact consistency** -- the checked-in
   `modexp_post_route.v` is parsed and its instance count, per-cell-type
   instance counts, cell-type set, and top-level port bits are asserted
   against `layout/lvs/modexp_layout_extract_report.json` and
   `layout/lvs/modexp_layout_abstracted.spice`. This is what catches a
   *stale* committed netlist: if the layout extraction is ever re-run and
   the netlist is not regenerated, this fails.

Usage:
    python3 verification/gate-level/test_spice_to_verilog.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
CONVERTER = HERE / "spice_to_verilog.py"
COMMITTED_NETLIST = HERE / "modexp_post_route.v"
EXTRACT_REPORT = REPO_ROOT / "layout" / "lvs" / "modexp_layout_extract_report.json"
ABSTRACTED_SPICE = REPO_ROOT / "layout" / "lvs" / "modexp_layout_abstracted.spice"

# --------------------------------------------------------------------------
# Synthetic fixture: a two-flop shift register plus an inverter, with the
# same shape as the real extraction -- `$N` internal nets, labelled
# top-level pins, alphabetically-ordered .SUBCKT pin lists including power
# pins, and one bus port.
# --------------------------------------------------------------------------
FIXTURE_SPICE = """* extracted by klt extract --deck sky130

* cell tiny
.SUBCKT tiny clk d_in[0] d_in[1] q_out[0] q_out[1] rst_n
Xdff0 clk d_in[0] \\$10 rst_n \\$99 \\$98 \\$98
+ sky130_fd_sc_hd__dfrtp_1
Xdff1 clk \\$10 q_out[0] rst_n \\$99 \\$98 \\$98
+ sky130_fd_sc_hd__dfrtp_1
Xinv0 d_in[1] \\$99 \\$98 \\$98 q_out[1]
+ sky130_fd_sc_hd__clkinv_1
.ENDS tiny

* cell sky130_fd_sc_hd__dfrtp_1
.SUBCKT sky130_fd_sc_hd__dfrtp_1 CLK D Q RESET_B VGND VPB VPWR
.ENDS sky130_fd_sc_hd__dfrtp_1

* cell sky130_fd_sc_hd__clkinv_1
.SUBCKT sky130_fd_sc_hd__clkinv_1 A VGND VPB VPWR Y
.ENDS sky130_fd_sc_hd__clkinv_1
"""

FIXTURE_LEF = """VERSION 5.7 ;

MACRO sky130_fd_sc_hd__dfrtp_1
  PIN CLK
    DIRECTION INPUT ;
  END CLK
  PIN D
    DIRECTION INPUT ;
  END D
  PIN Q
    DIRECTION OUTPUT ;
  END Q
  PIN RESET_B
    DIRECTION INPUT ;
  END RESET_B
  PIN VGND
    DIRECTION INOUT ;
  END VGND
  PIN VPB
    DIRECTION INOUT ;
  END VPB
  PIN VPWR
    DIRECTION INOUT ;
  END VPWR
END sky130_fd_sc_hd__dfrtp_1

MACRO sky130_fd_sc_hd__clkinv_1
  PIN A
    DIRECTION INPUT ;
  END A
  PIN VGND
    DIRECTION INOUT ;
  END VGND
  PIN VPB
    DIRECTION INOUT ;
  END VPB
  PIN VPWR
    DIRECTION INOUT ;
  END VPWR
  PIN Y
    DIRECTION OUTPUT ;
  END Y
END sky130_fd_sc_hd__clkinv_1

MACRO tie_pdn
  PIN HI
    DIRECTION OUTPUT ;
  END HI
  PIN VGND
    DIRECTION INOUT ;
  END VGND
  PIN VPB
    DIRECTION INOUT ;
  END VPB
  PIN VPWR
    DIRECTION INOUT ;
  END VPWR
END tie_pdn

END LIBRARY
"""

# `nets[].name` in the fixture report below is written the way this repo's
# pinned `klt` actually spells it (schema_version 3, klayout-tools#1162): an
# unlabelled `$<n>` net backslash-escapes its leading `$`, matching the
# abstracted SPICE deck's own node-reference spelling -- NOT the plain
# `$<n>` an older `klt` used to write. `check_against_report` must re-escape
# before comparing (`report_net_spelling`), so this exercises that.
FIXTURE_REPORT = {
    "pin_count": 6,
    "net_count": 8,
    "nets": [
        {"name": n}
        for n in (
            "clk", "d_in[0]", "d_in[1]", "q_out[0]", "q_out[1]", "rst_n",
            "\\$10", "\\$99", "\\$98",
        )
    ],
    "abstracted_cells": [
        {"cell": "sky130_fd_sc_hd__dfrtp_1", "instance_count": 2},
        {"cell": "sky130_fd_sc_hd__clkinv_1", "instance_count": 1},
    ],
}

# --------------------------------------------------------------------------
# Synthetic fixture: a PDN-equipped layout -- a real top-level VDD/VSS pin
# pair, one instance (a stand-in for a synthesis-inserted tie-high cell)
# whose non-power HI output pin the router merged directly onto the VDD
# strap (electrically identical, a legitimate optimization -- see issue
# #83), same as the real `sky130_fd_sc_hd__conb_1` instance this fixture
# shape was found against in `layout/lvs/modexp_layout_abstracted.spice`.
# --------------------------------------------------------------------------
FIXTURE_SPICE_PDN = """* extracted by klt extract --deck sky130

* cell tiny_pdn
.SUBCKT tiny_pdn VDD VSS clk d_in q_out rst_n
Xdff0 clk d_in q_out rst_n VSS VDD VDD
+ sky130_fd_sc_hd__dfrtp_1
Xtie0 VDD VSS VDD VDD
+ tie_pdn
.ENDS tiny_pdn

* cell sky130_fd_sc_hd__dfrtp_1
.SUBCKT sky130_fd_sc_hd__dfrtp_1 CLK D Q RESET_B VGND VPB VPWR
.ENDS sky130_fd_sc_hd__dfrtp_1

* cell tie_pdn
.SUBCKT tie_pdn HI VGND VPB VPWR
.ENDS tie_pdn
"""

FIXTURE_REPORT_PDN = {
    "pin_count": 6,
    "net_count": 6,
    "nets": [
        {"name": n} for n in ("VDD", "VSS", "clk", "d_in", "q_out", "rst_n")
    ],
    "abstracted_cells": [
        {"cell": "sky130_fd_sc_hd__dfrtp_1", "instance_count": 1},
        {"cell": "tie_pdn", "instance_count": 1},
    ],
}

# --------------------------------------------------------------------------
# Synthetic fixture: an *internal* (non-port) net bus. `klt extract
# --def-net-names` can label an interior net `base[idx]` just as readily as
# a top-level port -- issue #83 found this against the real design's own
# regenerated extraction (an internal net the DEF calls e.g. `mm_p[3]`).
# --------------------------------------------------------------------------
FIXTURE_SPICE_INTERNAL_BUS = """* extracted by klt extract --deck sky130

* cell tiny_ibus
.SUBCKT tiny_ibus clk d_in q_out rst_n
Xdff0 clk d_in ibus[0] rst_n \\$98 \\$98 \\$98
+ sky130_fd_sc_hd__dfrtp_1
Xdff1 clk ibus[0] ibus[1] rst_n \\$98 \\$98 \\$98
+ sky130_fd_sc_hd__dfrtp_1
Xdff2 clk ibus[1] q_out rst_n \\$98 \\$98 \\$98
+ sky130_fd_sc_hd__dfrtp_1
.ENDS tiny_ibus

* cell sky130_fd_sc_hd__dfrtp_1
.SUBCKT sky130_fd_sc_hd__dfrtp_1 CLK D Q RESET_B VGND VPB VPWR
.ENDS sky130_fd_sc_hd__dfrtp_1
"""


def run_converter(
    workdir: Path, spice: str, report: dict | None, extra=(), top="tiny", lef=FIXTURE_LEF
):
    """Run the real converter as a subprocess. Returns (exit_code, stdout+stderr, verilog_text)."""
    spice_path = workdir / "layout.spice"
    lef_path = workdir / "cells.lef"
    out_path = workdir / "out.v"
    spice_path.write_text(spice)
    lef_path.write_text(lef)
    argv = [
        sys.executable, str(CONVERTER), str(spice_path), str(lef_path), str(out_path),
        "--top", top,
    ]
    if report is not None:
        report_path = workdir / "report.json"
        report_path.write_text(json.dumps(report))
        argv += ["--report", str(report_path)]
    argv += list(extra)
    proc = subprocess.run(argv, capture_output=True, text=True)
    verilog = out_path.read_text() if out_path.exists() else ""
    return proc.returncode, proc.stdout + proc.stderr, verilog


# --------------------------------------------------------------------------
# Synthetic cases
# --------------------------------------------------------------------------
def case_happy_path():
    """Baseline: clean conversion, no validation problems, correct shape."""
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, v = run_converter(Path(tmp), FIXTURE_SPICE, FIXTURE_REPORT, ["--check"])
    problems = []
    if rc != 0:
        problems.append(f"exit {rc}, expected 0 -- output:\n{out}")
    if "validation: OK" not in out:
        problems.append("did not report a clean validation")

    # Structural port derivation: q_out is driven by cell outputs -> output;
    # everything else -> input. The bus is reassembled, not left as bits.
    for want in (
        "input  wire clk;" .replace(";", ""),
        "input  wire [1:0] d_in",
        "input  wire rst_n",
        "output wire [1:0] q_out",
    ):
        if want not in v:
            problems.append(f"missing port declaration {want!r}")

    # Pin binding: positional SPICE args bound by the .SUBCKT pin order.
    if ".CLK(clk)" not in v or ".D(d_in[0])" not in v or ".Q(n10)" not in v:
        problems.append("dff0's pins are not bound to the expected nets")
    if ".RESET_B(rst_n)" not in v:
        problems.append("dff0.RESET_B is not bound to rst_n")
    # Power pins dropped entirely.
    for banned in (".VPWR(", ".VGND(", ".VPB(", ".VNB("):
        if banned in v:
            problems.append(f"power pin {banned} was emitted; it must be dropped")
    # `$`-prefixed extracted net names are remapped to legal identifiers.
    if "$" in v:
        problems.append("a raw `$`-prefixed extracted net name leaked into the Verilog")
    if "wire n10;" not in v:
        problems.append("internal net $10 was not declared as wire n10")
    # A power-only net must not be declared as a signal wire.
    if "wire n98;" in v or "wire n99;" in v:
        problems.append("a power-only net was declared as a signal wire")
    return problems


def case_multi_driver():
    """Two cell outputs on one net is a short -- must be reported."""
    spice = FIXTURE_SPICE.replace(
        "Xinv0 d_in[1] \\$99 \\$98 \\$98 q_out[1]",
        "Xinv0 d_in[1] \\$99 \\$98 \\$98 \\$10",
    )
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "has 2 drivers" not in out:
        problems.append(f"did not name the two-driver short -- output:\n{out}")
    return problems


def case_floating_input():
    """A cell input on a net nothing drives must be reported."""
    spice = FIXTURE_SPICE.replace(
        "Xdff1 clk \\$10 q_out[0] rst_n",
        "Xdff1 clk \\$77 q_out[0] rst_n",
    )
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "is undriven but read by" not in out:
        problems.append(f"did not name the floating net -- output:\n{out}")
    return problems


def case_report_mismatch():
    """A per-cell-type instance count that disagrees with the extraction
    report must be reported -- this is the check that makes a silently
    dropped instance impossible to miss."""
    report = json.loads(json.dumps(FIXTURE_REPORT))
    report["abstracted_cells"][0]["instance_count"] = 3
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), FIXTURE_SPICE, report, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "instance count for sky130_fd_sc_hd__dfrtp_1" not in out:
        problems.append(f"did not name the count disagreement -- output:\n{out}")
    return problems


def case_pin_count_mismatch():
    """A top-level pin count disagreeing with the report must be reported."""
    report = json.loads(json.dumps(FIXTURE_REPORT))
    report["pin_count"] = 7
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), FIXTURE_SPICE, report, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "top-level pin count" not in out:
        problems.append(f"did not name the pin-count disagreement -- output:\n{out}")
    return problems


def case_report_net_missing():
    """A labelled net the netlist uses that the extraction report's nets[]
    omits must be reported -- the guard against a fabricated net. The other
    report-driven guards (cell counts, pin count) are left intact so this
    diagnostic can only come from the nets[] membership check."""
    report = json.loads(json.dumps(FIXTURE_REPORT))
    report["nets"] = [n for n in report["nets"] if n["name"] != "clk"]
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), FIXTURE_SPICE, report, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "1 net(s) in the netlist are absent from the extract report's nets[]: clk" not in out:
        problems.append(f"did not name the net missing from nets[] -- output:\n{out}")
    return problems


def case_report_net_escaping():
    """An unlabelled `$<n>` net is compared against the report's
    SPICE-escaped spelling `\\$<n>` (schema_version 3, klayout-tools#1162).
    A report that spells it unescaped must read as absent, and *only* that
    net: the happy path is the positive control (its report carries `\\$10`
    and passes), so this proves `report_net_spelling` is what makes the
    comparison, not a match that ignores the backslash."""
    report = json.loads(json.dumps(FIXTURE_REPORT))
    for n in report["nets"]:
        if n["name"] == "\\$10":
            n["name"] = "$10"
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), FIXTURE_SPICE, report, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "1 net(s) in the netlist are absent from the extract report's nets[]: $10" not in out:
        problems.append(f"did not name the unescaped net -- output:\n{out}")
    return problems


def case_pin_arity_mismatch():
    """An X card whose positional-argument count disagrees with its cell's
    .SUBCKT arity must be a hard error, never a silent partial binding."""
    spice = FIXTURE_SPICE.replace(
        "Xinv0 d_in[1] \\$99 \\$98 \\$98 q_out[1]",
        "Xinv0 d_in[1] \\$99 \\$98 q_out[1]",
    )
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None)
    problems = []
    if rc == 0:
        problems.append("exit 0, expected a hard failure")
    if "positional nets but its `.SUBCKT` declares" not in out:
        problems.append(f"did not name the arity mismatch -- output:\n{out}")
    return problems


def case_power_signal_overlap():
    """A non-top rail net carrying a cell's signal pin is a rail short and
    must be reported. The dff0.Q -> dff1.D handoff net is moved onto the
    VGND rail net `$99`: it keeps a driver and a reader, so every other
    guard stays quiet and this is the fixture's one validation problem.
    (A top-level VDD/VSS port overlapping is the *expected* PDN case, which
    `case_pdn_power_ports` covers in the positive direction.)"""
    spice = FIXTURE_SPICE.replace("\\$10", "\\$99")
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "net $99 is used as both a power pin and a signal pin" not in out:
        problems.append(f"did not name the power/signal overlap -- output:\n{out}")
    if "1 validation problem(s)" not in out:
        problems.append(f"expected the overlap to be the only problem -- output:\n{out}")
    return problems


def case_unconnected_top_pin():
    """A top-level pin that no cell pin drives or reads must be reported.
    The inverter's input is re-pointed at the `$10` handoff net, leaving
    `d_in[1]` connected to nothing -- and nothing else wrong."""
    spice = FIXTURE_SPICE.replace(
        "Xinv0 d_in[1] \\$99 \\$98 \\$98 q_out[1]",
        "Xinv0 \\$10 \\$99 \\$98 \\$98 q_out[1]",
    )
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "top-level pin d_in[1] is connected to no cell pin" not in out:
        problems.append(f"did not name the unconnected top pin -- output:\n{out}")
    if "1 validation problem(s)" not in out:
        problems.append(f"expected the unconnected pin to be the only problem -- output:\n{out}")
    return problems


def case_mixed_bus_directions():
    """Bits of one top-level bus whose structurally derived directions
    disagree cannot be emitted as a single Verilog port -- must be reported.
    The handoff net is renamed onto the `d_in[1]` port bit, so a cell output
    drives one bit of an otherwise-input bus."""
    spice = FIXTURE_SPICE.replace("\\$10", "d_in[1]")
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "bus d_in has mixed pin directions (input and output)" not in out:
        problems.append(f"did not name the mixed-direction bus -- output:\n{out}")
    return problems


def case_noncontiguous_port_bus():
    """A top-level bus whose bit indices have a gap must be reported, not
    papered over by emitting the wider range. `d_in[1]` is renumbered
    `d_in[2]` everywhere (top `.SUBCKT` and the `X` card alike), so the
    port bus is `[0, 2]` and nothing else changes."""
    spice = FIXTURE_SPICE.replace("d_in[1]", "d_in[2]")
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"])
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "bus d_in has non-contiguous bit indices" not in out:
        problems.append(f"did not name the non-contiguous port bus -- output:\n{out}")
    return problems


def case_noncontiguous_internal_bus():
    """The same guard on the *internal* bus path (`to_verilog`'s wire
    declarations): `ibus[1]` is renumbered `ibus[2]` so the internal
    DEF-net-named bus is `[0, 2]`. The port-bus guard cannot see this bus
    (it is not a port), so this path needs its own control."""
    spice = FIXTURE_SPICE_INTERNAL_BUS.replace("ibus[1]", "ibus[2]")
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), spice, None, ["--check"], top="tiny_ibus")
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "bus ibus has non-contiguous bit indices" not in out:
        problems.append(f"did not name the non-contiguous internal bus -- output:\n{out}")
    return problems


def case_pin_missing_lef_direction():
    """A cell pin with no LEF `PIN` entry at all has no DIRECTION, which
    must be reported per instance -- and the same omission is a SPICE-vs-LEF
    signal pin-set mismatch (`main()`), since the extracted `.SUBCKT` still
    declares `Q`. Both diagnostics are asserted. Note a `PIN` that is
    *present* without a `DIRECTION` line is not this case: the parser
    defaults it to INPUT, so the entry has to be removed outright."""
    lef = FIXTURE_LEF.replace("  PIN Q\n    DIRECTION OUTPUT ;\n  END Q\n", "")
    if "PIN Q" in lef:
        return ["fixture mutation failed: the dfrtp Q PIN entry is still in the LEF"]
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, _v = run_converter(Path(tmp), FIXTURE_SPICE, None, ["--check"], lef=lef)
    problems = []
    if rc == 0:
        problems.append("exit 0 with --check, expected nonzero")
    if "pin Q has no LEF DIRECTION" not in out:
        problems.append(f"did not name the directionless pin -- output:\n{out}")
    if (
        "sky130_fd_sc_hd__dfrtp_1: extracted signal pins ['CLK', 'D', 'Q', 'RESET_B'] "
        "!= LEF signal pins ['CLK', 'D', 'RESET_B']"
    ) not in out:
        problems.append(f"did not name the SPICE/LEF pin-set mismatch -- output:\n{out}")
    return problems


def case_pdn_power_ports():
    """A real top-level VDD/VSS pin pair (issue #83): recognized as power
    ports, not flagged as unconnected or as a power/signal short, dropped
    from the module's port list, and declared supply1/supply0 so the
    tie-cell-style instance wired directly onto the rail reads a real
    constant. Existing no-PDN behavior (covered by every other case above,
    all of whose fixtures carry no VDD/VSS pin) must be unaffected."""
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, v = run_converter(
            Path(tmp), FIXTURE_SPICE_PDN, FIXTURE_REPORT_PDN, ["--check"], top="tiny_pdn",
        )
    problems = []
    if rc != 0:
        problems.append(f"exit {rc}, expected 0 -- output:\n{out}")
    if "validation: OK" not in out:
        problems.append(f"did not report a clean validation -- output:\n{out}")
    for banned in ("input  wire VDD", "output wire VDD", "input  wire VSS",
                   "output wire VSS", "wire VDD;", "wire VSS;"):
        if banned in v:
            problems.append(f"{banned!r} found -- VDD/VSS must not be an ordinary port/wire")
    if "supply1 VDD;" not in v:
        problems.append("VDD was not declared supply1")
    if "supply0 VSS;" not in v:
        problems.append("VSS was not declared supply0")
    if ".HI(VDD)" not in v:
        problems.append("tie0's HI pin is not wired to VDD in the emitted instantiation")
    return problems


def case_internal_bus_grouping():
    """An internal (non-port) DEF-net-named bus must be declared once as a
    ranged `wire`, not once per bit. Regression: emitting `wire ibus[0];`
    then `wire ibus[1];` has Icarus parse each as a SystemVerilog
    unpacked-array declaration of a *different* size for the same name
    `ibus` -- a redeclaration error compiling the second one, not the two
    bits of one 2-bit net."""
    with tempfile.TemporaryDirectory(prefix="s2v-selftest-") as tmp:
        rc, out, v = run_converter(
            Path(tmp), FIXTURE_SPICE_INTERNAL_BUS, None, ["--check"], top="tiny_ibus",
        )
    problems = []
    if rc != 0:
        problems.append(f"exit {rc}, expected 0 -- output:\n{out}")
    if "wire [1:0] ibus;" not in v:
        problems.append(f"internal bus was not declared as a single ranged wire -- output:\n{v}")
    for banned in ("wire ibus[0];", "wire ibus[1];"):
        if banned in v:
            problems.append(f"{banned!r} found -- bus was declared per-bit instead of ranged")
    return problems


# --------------------------------------------------------------------------
# Committed-artifact consistency (no PDK, no simulator)
# --------------------------------------------------------------------------
_INST_RE = re.compile(r"^  (sky130_fd_sc_hd__\w+) (\S+) \($", re.MULTILINE)
_PORT_RE = re.compile(r"^    (input|output)\s+wire\s*(?:\[(\d+):(\d+)\])?\s*(\w+)", re.MULTILINE)
_SUPPLY_RE = re.compile(r"^  supply[01] (\w+);$", re.MULTILINE)


def case_committed_netlist_matches_extraction():
    problems = []
    for path in (COMMITTED_NETLIST, EXTRACT_REPORT, ABSTRACTED_SPICE):
        if not path.exists():
            return [f"{path} not found"]

    text = COMMITTED_NETLIST.read_text()
    report = json.loads(EXTRACT_REPORT.read_text())

    instances = _INST_RE.findall(text)
    by_type = Counter(cell for cell, _inst in instances)
    expected = {c["cell"]: c["instance_count"] for c in report["abstracted_cells"]}
    total_expected = sum(expected.values())

    if len(instances) != total_expected:
        problems.append(
            f"committed netlist has {len(instances)} instances, extraction "
            f"report says {total_expected}"
        )
    if dict(by_type) != expected:
        for cell in sorted(set(expected) | set(by_type)):
            if expected.get(cell) != by_type.get(cell):
                problems.append(
                    f"instance count for {cell}: netlist {by_type.get(cell)}, "
                    f"report {expected.get(cell)}"
                )
    if len(set(inst for _c, inst in instances)) != len(instances):
        problems.append("committed netlist has duplicate instance names")

    # Top-level port bits, plus any recognized top-level power port
    # (declared `supply1`/`supply0` instead of an ordinary port -- issue
    # #83), must together equal the extraction's own pin count and the
    # abstracted SPICE's own top .SUBCKT pin list.
    port_bits = 0
    for _dir, msb, lsb, _name in _PORT_RE.findall(text):
        port_bits += 1 if msb == "" else abs(int(msb) - int(lsb)) + 1
    power_port_bits = len(_SUPPLY_RE.findall(text))
    if port_bits + power_port_bits != report["pin_count"]:
        problems.append(
            f"committed netlist declares {port_bits} port bits + "
            f"{power_port_bits} top-level power port(s), extraction report "
            f"says pin_count={report['pin_count']}"
        )

    spice_text = ABSTRACTED_SPICE.read_text()
    m = re.search(r"^\.SUBCKT modexp (.*?)$(\n^\+.*$)*", spice_text, re.MULTILINE)
    if not m:
        problems.append("could not find `.SUBCKT modexp` in the abstracted SPICE")
    else:
        spice_top = m.group(0).replace("\n+", " ")[len(".SUBCKT modexp "):].split()
        if len(spice_top) != report["pin_count"]:
            problems.append(
                f"abstracted SPICE top .SUBCKT declares {len(spice_top)} pins, "
                f"report says {report['pin_count']}"
            )

    # The netlist header must not have drifted from the artifact it cites.
    if "modexp_layout_abstracted.spice" not in text:
        problems.append("committed netlist header does not cite its source extraction")
    return problems


CASES = (
    ("happy path: clean conversion, correct shape", case_happy_path),
    ("validation: two-output short is reported", case_multi_driver),
    ("validation: undriven cell input is reported", case_floating_input),
    ("validation: per-cell instance count vs extraction report", case_report_mismatch),
    ("validation: top-level pin count vs extraction report", case_pin_count_mismatch),
    ("validation: net absent from report nets[] is reported", case_report_net_missing),
    ("validation: unescaped `$<n>` in report nets[] is reported", case_report_net_escaping),
    ("hard error: X-card arity vs .SUBCKT arity", case_pin_arity_mismatch),
    ("validation: cell pin with no LEF DIRECTION + SPICE/LEF pin-set mismatch",
     case_pin_missing_lef_direction),
    ("validation: power/signal overlap on a non-top rail net is reported",
     case_power_signal_overlap),
    ("validation: unconnected top-level pin is reported", case_unconnected_top_pin),
    ("validation: mixed directions across a top-level bus are reported",
     case_mixed_bus_directions),
    ("validation: non-contiguous top-level port bus is reported",
     case_noncontiguous_port_bus),
    ("validation: non-contiguous internal bus is reported", case_noncontiguous_internal_bus),
    ("PDN case: real VDD/VSS top-level power ports", case_pdn_power_ports),
    ("internal DEF-net-named bus declared once, ranged", case_internal_bus_grouping),
    ("committed modexp_post_route.v matches the extraction", case_committed_netlist_matches_extraction),
)


def main() -> int:
    if not CONVERTER.exists():
        print(f"FATAL: {CONVERTER} not found", file=sys.stderr)
        return 1

    print(f"== spice_to_verilog.py self-test ({len(CASES)} cases) ==")
    failures = 0
    for name, fn in CASES:
        problems = fn()
        if problems:
            failures += 1
            print(f"FAIL: {name}")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"OK:   {name}")

    print()
    if failures:
        print(f"FAIL: {failures}/{len(CASES)} self-test case(s) did not behave as specified")
        return 1
    print(f"PASS: all {len(CASES)} self-test cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
