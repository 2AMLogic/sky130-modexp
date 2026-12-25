#!/usr/bin/env python3
"""Prove `rtl/modexp.v` equivalent to its two committed netlists across the
FSM re-encoding synthesis performs, driving the pinned Yosys directly.

This is the second formal-equivalence leg. The first (`run_equiv.py`, through
`klt equiv`) pairs flip-flops by name, so it starts at the synthesized
netlist: synthesis re-encodes the three-bit RTL `state` into six one-hot
bits, and a re-encoded register has no 1:1 name correspondence. The pinned
klt has no field for the encoding map (klayout-tools#10176), so this runner
calls the pinned Yosys itself, as a bounded stopgap; `klt` still resolves
the environment and the PDK. `verification/README.md`, "Formal equivalence",
states the retirement condition.

What a passing run proves, per pair (RTL, netlist)
--------------------------------------------------
WIDTH = 16, every standard cell the `function`/`ff` model of one liberty
corner (`tt_025C_1v80`, the corner the synthesis and place-and-route
requests name):

1. **Reset base case.** `equiv_make -make_assert -encfile` turns every
   mapped pair into an `$assert` (`gold === gate`), and
   `sat -seq 1 -set rst_n 1'b0 -prove-asserts -enable_undef -set-def-inputs
   -set-init-def` proves them. After `clk2fflogic` the reset acts within a
   step whatever defined values the registers held before, so this says: from
   any defined initial register state, one step of reset makes every mapped
   pair equal. The RTL's reset values are constants, so an equal pair is a
   defined one, and a netlist whose reset leaves `state` zero-hot or two-hot
   decodes to undefined and fails. The log must import one assert per pair.
2. **Preservation.** `equiv_make -encfile` pairs the other registers by
   name and the FSM through the map (the netlist's one-hot `state` is
   decoded to the RTL's code and compared). `equiv_simple -undef` and
   `equiv_induct -undef -seq 4` prove every `$equiv` cell: when all pairs
   correspond, with defined values, for N cycles, they correspond one cycle
   later, for any inputs, including inputs outside DR-0001. The induction
   must close at step 1, the depth of the reset base case.

The gate side is flattened before its first `opt_clean`: run earlier, it
removes tie cells that drive only an unread netlist wire, and leaves those
bits undriven.

Together: from reset on, for every input sequence, the mapped registers
(`done` and `result` among them) stay equal.

`-undef` is load-bearing. Without it Yosys resolves a `state` that matches
two codes, or none, to one of them, so a netlist that can reach such a
state proves clean. With it such a state is undefined and the obligation
stays unproven. The run requires the log to show undef modelling, and the
`gate-two-hot` control is also proven without `-undef` and recorded: on the
pinned build that is a false pass.

Not proven: correctness against `pow` (the simulation legs), timing, other
WIDTHs, and register states reset never reaches.

Negative controls (`--negative-control`)
----------------------------------------
The same recipe on scratch copies; the committed design inputs are only
read. A control is detected only when its proof runs to `equiv_status` and
leaves at least one cell unproven, and its reset check reaches a verdict with
every assert imported. A crash, a parse error or a timeout is "not
established" and fails the run.

- `rtl-ge-to-gt`: the RTL's `mm_sum >= mm_m2` becomes `>`.
- `rtl-exp-bit-inverted`: the RTL's exponent-bit test is inverted.
- `gate-two-hot`: as-built instance `_0596_` becomes an `or2_1`, which can
  set a second FSM bit.
- `gate-reset-zero-hot`: as-built state flop `_1293_` resets to 0, not 1.
- `gate-reset-two-hot`: as-built state flop `_1294_` resets to 1, not 0.
- `map-swapped`: the first two codes of the map exchange their encodings.

The reset checks of the last three must find a model, which shows the reset
check can fail.

Other netlists, liberty and control sites
-----------------------------------------
`--netlist LABEL=PATH` (repeatable) replaces both committed netlists,
`--liberty PATH` replaces the PDK corner and resolves no PDK, and
`--control-sites FILE` replaces the three `gate-*` sites, which name
instances and cells of the as-built netlist. The file is
`{"sites": [{"name", "netlist", "find", "replace", "reset_must_fail"}]}`:
`netlist` is a label, `find` must occur exactly once in that netlist, and
`reset_must_fail` is optional (false). The RTL and map controls run against
the netlist labelled `synth`, or the first one given. A control that cannot
be built fails the run. The run without `-undef` happens only for a site
named `gate-two-hot`. A run with `--liberty` never meets the PDK pin.

Scratch and inputs
------------------
The pinned Yosys is a WASI build. It cannot read the host temp directory or
a link with an absolute target (klayout-tools#10195), so everything it
reads apart from the RTL and the committed netlists is a regular file under
`--out`: a caller's netlists and liberty are copied there, as is the liberty
from the PDK `klt pdk find` resolves, and hashed as read; the map is generated there
by `synth -encfile`, and each script and its log is kept there. The map is
`fsm_recode`'s export from the `fsm` pass that `synth` runs; the runner
stops `synth` after its `coarse` stage (`-run begin:fine`), the stage that
calls `fsm`, since no later stage re-encodes. A missing or malformed map is
fatal before any proof runs.

Usage:
    run_rtl_equiv.py [--netlist LABEL=PATH ...] [--liberty PATH]
                     [--negative-control] [--control-sites FILE]
                     [--require-pins] [--timeout-s N] [--out DIR]

`klt` is `$KLT`, else `<repo root>/.venv/bin/klt`, else the one on `$PATH`.
`yosys` is `$YOSYS`, else the one beside that `klt`, else the one on `$PATH`.

Exit codes: 0 every pair is proven and reset-proven (and every control, if
asked for, is detected); 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Callable, NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import run_equiv as klt_leg  # noqa: E402  (environment, PDK and pin resolution)
from _repo_utils import REPO_ROOT, resolve_klt, sha256_of  # noqa: E402

EquivRunError = klt_leg.EquivRunError
display = klt_leg.display
PDK = klt_leg.PDK

TOP = "modexp"
RTL_PATH = REPO_ROOT / "rtl/modexp.v"
NETLIST_PATHS = {
    "synth": REPO_ROOT
    / "verification/records/place-and-route/artifacts/20261027-013900-98bf55d/modexp_synth_tied.v",
    "as-built": REPO_ROOT / "layout/modexp.v",
}
# The corner `flow/synthesize-modexp.json` and `flow/par-modexp.json` name.
LIBERTY = "sky130_fd_sc_hd__tt_025C_1v80"
INDUCTION_SEQ = 4
RESET_SEQ = 1
RESET_SIGNAL = "rst_n"
RESET_VALUE = "1'b0"
RESET_FLAGS = "-enable_undef -set-def-inputs -set-init-def"
DEFAULT_TIMEOUT_S = 600
UNDEF_OFF_CONTROL = "gate-two-hot"


class Site(NamedTuple):
    """A control: one edit of one input, applied to a scratch copy."""

    name: str
    netlist: str
    side: str
    find: str
    replace: str
    reset_must_fail: bool = False


CONTROL_SITES = {
    "rtl-ge-to-gt": Site(
        "rtl-ge-to-gt", "synth", "gold", "(mm_sum >= mm_m2)", "(mm_sum > mm_m2)"
    ),
    "rtl-exp-bit-inverted": Site(
        "rtl-exp-bit-inverted", "synth", "gold",
        "if (exp_r[WIDTH-1]) begin", "if (!exp_r[WIDTH-1]) begin",
    ),
    "gate-two-hot": Site(
        "gate-two-hot", "as-built", "gate",
        "sky130_fd_sc_hd__and2_1 _0596_ (", "sky130_fd_sc_hd__or2_1 _0596_ (",
    ),
    "gate-reset-zero-hot": Site(
        "gate-reset-zero-hot", "as-built", "gate",
        "sky130_fd_sc_hd__dfstp_2 _1293_ (.CLK(clknet_4_4_0_clk),\n"
        "    .D(_0002_),\n    .SET_B(rst_n),",
        "sky130_fd_sc_hd__dfrtp_2 _1293_ (.CLK(clknet_4_4_0_clk),\n"
        "    .D(_0002_),\n    .RESET_B(rst_n),",
        reset_must_fail=True,
    ),
    "gate-reset-two-hot": Site(
        "gate-reset-two-hot", "as-built", "gate",
        "sky130_fd_sc_hd__dfrtp_1 _1294_ (.CLK(clknet_4_4_0_clk),\n"
        "    .D(_0003_),\n    .RESET_B(rst_n),",
        "sky130_fd_sc_hd__dfstp_1 _1294_ (.CLK(clknet_4_4_0_clk),\n"
        "    .D(_0003_),\n    .SET_B(rst_n),",
        reset_must_fail=True,
    ),
    "map-swapped": Site("map-swapped", "synth", "map", "", "", reset_must_fail=True),
}

NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
MAP_LINE = re.compile(r"^\.map ([01-]+) ([01-]+)$")
PAIR = re.compile(
    r"^Presumably equivalent wires: (\S+) \(.*?\), (\S+) \(.*?\) -> (\S+)$", re.M
)
PROVED = re.compile(r"^Proved (\d+) previously unproven \$equiv cells\.", re.M)
GROUPS = re.compile(r"^Found \d+ unproven \$equiv cells \((\d+) groups?\) in ", re.M)
INDUCTION_STEPS = re.compile(r"^  Proving induction step (\d+)\.", re.M)
UNDEF = re.compile(r"Undef modelling: force def on (\d+) initial reg values and (\d+) inputs\.")
UNPROVEN_CELL = re.compile(r"^  Unproven \$equiv \S+: \\([A-Za-z_][\w$]*)", re.M)
INPUT_PORT = re.compile(r"\binput\s+wire\s+(?:\[[^\]]*\]\s*)?([A-Za-z_]\w*)")
ASSERTS = re.compile(r"^Import proof for assert: ", re.M)
MODEL_ROW = re.compile(r"^\s*\d+ \\\S+\s+\d+\s+\S+\s+[01xz]+\s*$")
SUCCESS = "Equivalence successfully proven!"
SAT_SUCCESS = "SAT proof finished - no model found: SUCCESS!"
SAT_FAIL = "SAT proof finished - model found: FAIL!"


class Netlist(NamedTuple):
    """A netlist under test: the file the caller named, and the regular file
    Yosys reads (the same one for the committed netlists)."""

    source: Path
    path: Path


def netlist_entry(netlist: Netlist) -> dict:
    return {"path": display(netlist.source), "sha256": sha256_of(netlist.path)}


def parse_netlists(values: list[str]) -> dict[str, Path]:
    """`--netlist LABEL=PATH` values as {label: absolute path}."""
    netlists: dict[str, Path] = {}
    for value in values:
        label, separator, path = value.partition("=")
        if not separator or not path or not NAME.match(label):
            raise EquivRunError(f"--netlist wants LABEL=PATH, got {value!r}")
        if label in netlists:
            raise EquivRunError(f"--netlist label {label!r} is given twice")
        netlists[label] = Path(path).absolute()
    return netlists


def load_control_sites(path: Path) -> dict[str, Site]:
    """The control table with the `gate-*` sites replaced by the file's."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise EquivRunError(f"cannot read control sites {path}: {exc}") from None
    entries = document.get("sites") if isinstance(document, dict) else None
    if not isinstance(entries, list) or not entries:
        raise EquivRunError(f"{display(path)}: `sites` must be a non-empty list")
    kept = {name: site for name, site in CONTROL_SITES.items() if site.side != "gate"}
    sites: dict[str, Site] = {}
    for entry in entries:
        entry = entry if isinstance(entry, dict) else {}
        texts = [entry.get(key) for key in ("name", "netlist", "find", "replace")]
        must_fail = entry.get("reset_must_fail", False)
        if not all(isinstance(t, str) and t for t in texts) or not isinstance(must_fail, bool):
            raise EquivRunError(
                f"{display(path)}: each site needs non-empty strings `name`, `netlist`, `find` "
                f"and `replace`, and a boolean `reset_must_fail` if given: {entry!r}"
            )
        name, netlist, find, replace = texts
        if not NAME.match(name) or name in sites or name in kept:
            raise EquivRunError(f"{display(path)}: unusable or repeated site name {name!r}")
        if find == replace:
            raise EquivRunError(f"{display(path)}: site {name!r} changes nothing")
        sites[name] = Site(name, netlist, "gate", find, replace, must_fail)
    return {**kept, **sites}


def control_netlist(site: Site, netlists: dict[str, Netlist]) -> str:
    """The label a control runs against. An RTL or map control edits no
    netlist, so it takes the first one when its own label is not given."""
    if site.netlist in netlists:
        return site.netlist
    if site.side != "gate":
        return next(iter(netlists))
    raise EquivRunError(
        f"no netlist is labelled {site.netlist!r}, so the control cannot be built"
    )


def resolve_yosys(klt: str) -> str | None:
    """Path to the Yosys that proves, or `None` when nothing resolves.

    `$YOSYS` wins when set, even when the path does not exist, so a typo'd
    pin fails loudly at the first Yosys call instead of silently reaching
    another build. Then the `yosys` beside the resolved `klt` (the venv
    `scripts/setup-env.sh` provisions holds the pinned build under that
    name), then `$PATH`.
    """
    override = os.environ.get("YOSYS")
    if override:
        return override
    if os.sep in klt:
        beside = Path(klt).parent / "yosys"
        if beside.is_file() and os.access(beside, os.X_OK):
            return str(beside)
    return shutil.which("yosys")


def stage_liberty(out_dir: Path, libs_ref: Path) -> Path:
    """Copy the corner's liberty from the PDK into the run directory.

    The klt leg's staging rule, reused: a copy, never a link, replaced
    whenever its bytes differ from the PDK's. `stage_liberties` stages the
    liberties a request names, so it is handed that shape: both sides naming
    the bare `pdk-<name>.lib` this leg reads.
    """
    liberty = f"pdk-{LIBERTY}.lib"
    return klt_leg.stage_liberties(
        {"gold": {"liberty": liberty}, "gate": {"liberty": liberty}},
        out_dir / "request.json",
        libs_ref,
    )[0]


def run_yosys(
    yosys: str, script: Path, env: dict, timeout_s: float
) -> tuple[str, int | None, bool]:
    """Run one script, keep its log beside it. Returns (log, exit code or
    None when timed out, timed out)."""
    log_path = script.with_suffix(".log")
    try:
        done = subprocess.run(
            [yosys, "-s", str(script)],
            capture_output=True,
            text=True,
            cwd=str(script.parent),
            env=env,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout if isinstance(exc.stdout, str) else ""
        partial += exc.stderr if isinstance(exc.stderr, str) else ""
        log = partial + f"\n(run_rtl_equiv: killed after {timeout_s:g} s)\n"
        log_path.write_text(log, encoding="utf-8")
        return log, None, True
    except OSError as exc:
        raise EquivRunError(f"cannot run yosys ({yosys}): {exc}") from None
    log = done.stdout + done.stderr
    log_path.write_text(log, encoding="utf-8")
    return log, done.returncode, False


def error_lines(log: str) -> list[str]:
    return [line.strip() for line in log.splitlines() if line.startswith("ERROR")]


def generate_map(
    yosys: str, out_dir: Path, map_path: Path, env: dict, timeout_s: float
) -> dict:
    """Write the FSM encoding map with the pinned Yosys and read it back."""
    script = out_dir / "map.ys"
    script.write_text(
        "\n".join(
            [
                "# run_rtl_equiv: map rtl",
                f"read_verilog {RTL_PATH}",
                f"hierarchy -check -top {TOP}",
                f"synth -top {TOP} -encfile {map_path} -run begin:fine",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    map_path.unlink(missing_ok=True)
    log, code, timed_out = run_yosys(yosys, script, env, timeout_s)
    if timed_out:
        raise EquivRunError(f"`synth -encfile` timed out after {timeout_s:g} s; no FSM map")
    if code != 0:
        raise EquivRunError(
            f"`synth -encfile` exited {code}; no FSM map: "
            + ("; ".join(error_lines(log)) or f"see {display(script.with_suffix('.log'))}")
        )
    if not map_path.is_file():
        raise EquivRunError(f"`synth -encfile` wrote no FSM map at {display(map_path)}")
    data = map_path.read_bytes()
    return {
        "path": display(map_path),
        "sha256": sha256_of(map_path),
        "bytes": len(data),
        "text": data.decode("utf-8"),
    }


def parse_map(text: str) -> list[tuple[str, str]]:
    """The (old code, new code) pairs of a `.fsm`/`.map` file for `TOP`."""
    lines = text.splitlines()
    fsm = [line for line in lines if line.startswith(".fsm")]
    if len(fsm) != 1 or fsm[0].split()[:2] != [".fsm", TOP]:
        raise EquivRunError(
            f"the FSM map has no single `.fsm {TOP} ...` line, so it does not describe "
            f"this design: {fsm or 'no .fsm line'}"
        )
    maps = [line for line in lines if line.startswith(".map")]
    others = [line for line in lines if line and not line.startswith((".fsm", ".map"))]
    if others:
        raise EquivRunError(f"the FSM map has lines that are neither .fsm nor .map: {others[0]!r}")
    if len(maps) < 2:
        raise EquivRunError(
            f"the FSM map has {len(maps)} .map line(s); a re-encoded FSM has at least two states"
        )
    pairs = []
    for line in maps:
        match = MAP_LINE.match(line)
        if match is None:
            raise EquivRunError(f"the FSM map has a malformed .map line: {line!r}")
        pairs.append((match.group(1), match.group(2)))
    olds = {old for old, _ in pairs}
    news = {new for _, new in pairs}
    if len(olds) != len(pairs) or len(news) != len(pairs):
        raise EquivRunError("the FSM map repeats a code; it is not a one-to-one encoding")
    if len({len(old) for old in olds}) != 1 or len({len(new) for new in news}) != 1:
        raise EquivRunError("the FSM map mixes code widths")
    return pairs


def swap_codes(text: str) -> tuple[str, dict]:
    """The map with its first two codes' encodings exchanged."""
    lines = text.splitlines()
    maps = [i for i, line in enumerate(lines) if line.startswith(".map ")]
    if len(maps) < 2:
        raise EquivRunError("the map has fewer than two .map lines, so no codes can be swapped")
    a, b = maps[0], maps[1]
    old_a, new_a = lines[a].split()[1:]
    old_b, new_b = lines[b].split()[1:]
    lines[a], lines[b] = f".map {old_a} {new_b}", f".map {old_b} {new_a}"
    return "\n".join(lines) + ("\n" if text.endswith("\n") else ""), {
        "swapped": [[old_a, new_a, new_b], [old_b, new_b, new_a]]
    }


def mutate(text: str, site: Site, source: Path) -> tuple[str, dict]:
    """`text` with the control's one edit applied."""
    count = text.count(site.find)
    if count != 1:
        raise EquivRunError(
            f"expected exactly one `{site.find}` in {display(source)}, found {count}; "
            "the control cannot be built"
        )
    return text.replace(site.find, site.replace), {
        "find": site.find,
        "replace": site.replace,
        "line": text.count("\n", 0, text.index(site.find)) + 1,
    }


def prep_lines(gold: Path, gate: Path, liberty: Path) -> list[str]:
    """klt's side preparation for the `yosys-sequential` engine, unchanged."""
    return [
        f"read_verilog {gold}",
        "proc",
        "opt_clean",
        f"hierarchy -check -top {TOP}",
        "flatten",
        "opt_clean",
        "opt -noff",
        "design -stash gold_design",
        f"read_liberty -ignore_miss_func {liberty}",
        f"read_verilog {gate}",
        "proc",
        # No `opt_clean` before `flatten` here: it would remove tie cells
        # that drive only an unread netlist wire.
        f"hierarchy -check -top {TOP}",
        "flatten",
        "opt_clean",
        "opt -noff",
        "design -stash gate_design",
        f"design -copy-from gold_design -as gold {TOP}",
        f"design -copy-from gate_design -as gate {TOP}",
    ]


def proof_script(
    gold: Path, gate: Path, liberty: Path, map_path: Path, label: str, *, undef: bool
) -> str:
    flag = " -undef" if undef else ""
    return (
        "\n".join(
            [
                f"# run_rtl_equiv: proof {label}{'' if undef else ' no-undef'}",
                *prep_lines(gold, gate, liberty),
                f"equiv_make -encfile {map_path} gold gate equiv",
                "hierarchy -top equiv",
                "clk2fflogic",
                f"equiv_simple{flag}",
                f"equiv_induct{flag} -seq {INDUCTION_SEQ}",
                "equiv_status",
            ]
        )
        + "\n"
    )


def reset_script(
    gold: Path, gate: Path, liberty: Path, map_path: Path, label: str, pairs: list[list[str]]
) -> str:
    shows = " ".join(f"-show {gold_wire} -show {gate_wire}" for gold_wire, gate_wire, _ in pairs)
    return (
        "\n".join(
            [
                f"# run_rtl_equiv: reset {label}",
                *prep_lines(gold, gate, liberty),
                f"equiv_make -make_assert -encfile {map_path} gold gate equiv2",
                "hierarchy -top equiv2",
                "clk2fflogic",
                f"sat -seq {RESET_SEQ} -set {RESET_SIGNAL} {RESET_VALUE} -prove-asserts "
                f"{RESET_FLAGS} -show-ports {shows} equiv2",
            ]
        )
        + "\n"
    )


def parse_proof(log: str, code: int | None, timed_out: bool) -> dict:
    """What the proof log establishes: the final `$equiv` tally, what each
    pass closed, the induction step reached, the undef modelling, the pairs
    and the cells left unproven (by paired signal). `verdict` is `proven`
    only when Yosys ran to `equiv_status`, every cell is proven and it said
    so; `unproven` when it ran to `equiv_status` and did not; else
    `no_verdict`."""
    tallies = klt_leg.TALLY.findall(log)
    tally = None
    if tallies:
        total, proven, unproven = (int(n) for n in tallies[-1])
        tally = {"total": total, "proven": proven, "unproven": unproven}
    closed = [int(n) for n in PROVED.findall(log)]
    steps = [int(n) for n in INDUCTION_STEPS.findall(log)]
    groups = GROUPS.search(log)
    undef = UNDEF.search(log)
    result = {
        "returncode": code,
        "timed_out": timed_out,
        "tally": tally,
        "groups": int(groups.group(1)) if groups else None,
        "pairs": [[m[0], m[1], m[2]] for m in PAIR.findall(log)],
        "closed_by_simple": closed[0] if closed else None,
        "closed_by_induct": closed[1] if len(closed) > 1 else None,
        "induction_step": max(steps) if steps else None,
        "undef": (
            {"reg_values": int(undef.group(1)), "inputs": int(undef.group(2))} if undef else None
        ),
        "unproven": dict(
            Counter(wire.removesuffix("_gold") for wire in UNPROVEN_CELL.findall(log))
        ),
        "success_phrase": SUCCESS in log,
        "errors": error_lines(log),
    }
    complete = code == 0 and not timed_out and tally is not None
    if complete and tally["unproven"] == 0 and result["success_phrase"]:
        result["verdict"] = "proven"
    elif complete and tally["unproven"] > 0:
        result["verdict"] = "unproven"
    else:
        result["verdict"] = "no_verdict"
    return result


def parse_reset(log: str, code: int | None, timed_out: bool) -> dict:
    """What the reset log establishes: `success`, `fail` (a model: some
    paired signal differs one step after reset) or `no_verdict`."""
    if SAT_SUCCESS in log:
        verdict = "success"
    elif SAT_FAIL in log:
        verdict = "fail"
    else:
        verdict = "no_verdict"
    rows = []
    if verdict == "fail":
        rows = [
            " ".join(line.split())
            for line in log.split(SAT_FAIL, 1)[1].splitlines()
            if MODEL_ROW.match(line)
        ]
    if code != 0 or timed_out:
        verdict = "no_verdict"
    return {
        "returncode": code,
        "timed_out": timed_out,
        "asserts": len(ASSERTS.findall(log)),
        "verdict": verdict,
        "model_rows": rows,
    }


def prove(
    yosys: str,
    name_stem: Callable[[str], Path],
    gold: Path,
    gate: Path,
    liberty: Path,
    map_path: Path,
    label: str,
    env: dict,
    timeout_s: float,
    *,
    undef: bool = True,
    with_reset: bool = True,
) -> tuple[dict, dict | None, list[str]]:
    """Prove one (gold, gate, map) triple: the induction, then the reset
    check, whose `-show` list is the pairing the proof logged. `name_stem`
    maps a script stem to its path. Returns (proof, reset or None, files)."""
    files: list[str] = []
    script = name_stem("proof" if undef else "proof-no-undef").with_suffix(".ys")
    script.write_text(
        proof_script(gold, gate, liberty, map_path, label, undef=undef), encoding="utf-8"
    )
    log, code, timed_out = run_yosys(yosys, script, env, timeout_s)
    proof = parse_proof(log, code, timed_out)
    files += [script.name, script.with_suffix(".log").name]
    reset = None
    if with_reset:
        script = name_stem("reset").with_suffix(".ys")
        script.write_text(
            reset_script(gold, gate, liberty, map_path, label, proof["pairs"]), encoding="utf-8"
        )
        log, code, timed_out = run_yosys(yosys, script, env, timeout_s)
        reset = parse_reset(log, code, timed_out)
        files += [script.name, script.with_suffix(".log").name]
    return proof, reset, files


def file_entry(path: Path) -> dict:
    return {"path": display(path), "sha256": sha256_of(path)}


def read_source(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError as exc:
        raise EquivRunError(f"cannot read {display(path)}: {exc}") from None


def proof_failure(prefix: str, proof: dict) -> str | None:
    """Why a proof that must pass does not, or None."""
    if proof["verdict"] == "proven":
        if proof["undef"] is None:
            return (
                f"{prefix}: the log shows no undef modelling in equiv_induct, so this is "
                "not the -undef proof"
            )
        if proof["induction_step"] != RESET_SEQ:
            return (
                f"{prefix}: the induction closed at step {proof['induction_step']}, but the "
                f"reset base case covers {RESET_SEQ} step"
            )
        return None
    tally = proof["tally"]
    complete = proof["returncode"] == 0 and not proof["timed_out"] and tally is not None
    if complete and tally["unproven"] == 0:
        return (
            f"{prefix}: Yosys ran to equiv_status with every cell proven but did not "
            f"print `{SUCCESS}`"
        )
    if proof["verdict"] == "no_verdict":
        state = "timed out" if proof["timed_out"] else f"exit {proof['returncode']}"
        detail = "; ".join(proof["errors"])[:300]
        return f"{prefix}: the proof gave no verdict ({state}){': ' + detail if detail else ''}"
    return (
        f"{prefix}: {tally['total']} $equiv cells, of those {tally['proven']} are proven "
        f"and {tally['unproven']} are unproven"
    )


def asserted_signals(pairs: list[list[str]]) -> int:
    """How many paired signals the reset check must assert: every pair but the
    RTL's input ports, which `equiv_make` shares between the sides."""
    inputs = set(INPUT_PORT.findall(read_source(RTL_PATH)))
    return sum(1 for _, _, name in pairs if name not in inputs)


def assert_shortfall(prefix: str, reset: dict, paired: int) -> str | None:
    """Why a reset verdict does not cover every paired signal, or None."""
    if paired and reset["asserts"] == paired:
        return None
    return (
        f"{prefix}: the reset check imported {reset['asserts']} assert(s) for {paired} "
        "paired signal(s)"
    )


def reset_failure(prefix: str, reset: dict, paired: int) -> str | None:
    """Why a reset check that must pass does not, or None."""
    if reset["verdict"] == "success":
        return assert_shortfall(prefix, reset, paired)
    if reset["verdict"] == "fail":
        return (
            f"{prefix}: the reset check found a model: a paired signal differs one step "
            "after reset"
        )
    state = "timed out" if reset["timed_out"] else f"exit {reset['returncode']}"
    return f"{prefix}: the reset check gave no verdict ({state})"


def run_pair(yosys: str, out_dir: Path, label: str, netlist: Netlist, liberty: Path,
             map_path: Path, env: dict, timeout_s: float) -> tuple[dict, list[str]]:
    run_dir = out_dir / label
    run_dir.mkdir(parents=True, exist_ok=True)
    block: dict = {"label": label, "gate": netlist_entry(netlist)}
    proof, reset, files = prove(
        yosys, lambda stem: out_dir / f"{label}-{stem}", RTL_PATH, netlist.path, liberty, map_path,
        label, env, timeout_s,
    )
    block.update(proof=proof, reset=reset, files=files)
    failures = [f for f in (proof_failure(label, proof), reset_failure(label, reset, asserted_signals(proof["pairs"]))) if f]
    return block, failures


def build_control(
    out_dir: Path, site: Site, gate: Path, map_path: Path, map_text: str
) -> tuple[Path, Path, Path, Path, dict]:
    """Write a control's one scratch input. Returns (gold, gate, map, the
    mutant, the mutation record); the other two inputs stay the committed
    files, which are only ever read."""
    control_dir = out_dir / "controls" / site.name
    control_dir.mkdir(parents=True, exist_ok=True)
    gold, gold_gate, control_map = RTL_PATH, gate, map_path
    if site.side == "gold":
        text, mutation = mutate(read_source(RTL_PATH), site, RTL_PATH)
        gold = control_dir / "gold.v"
    elif site.side == "gate":
        text, mutation = mutate(read_source(gate), site, gate)
        gold_gate = control_dir / "gate.v"
    else:
        text, mutation = swap_codes(map_text)
        control_map = control_dir / "fsm.map"
    mutant = gold if site.side == "gold" else gold_gate if site.side == "gate" else control_map
    mutant.write_text(text, encoding="utf-8")
    return gold, gold_gate, control_map, mutant, mutation


def run_control(
    yosys: str, out_dir: Path, site: Site, netlists: dict[str, Netlist], liberty: Path,
    map_path: Path, map_text: str, env: dict, timeout_s: float,
) -> tuple[dict, tuple[Path, Path, Path] | None, list[str]]:
    """Build a control's scratch input and prove it. Detection is unproven
    obligations; a run that crashes, times out or is cut short establishes
    nothing and fails. Returns (the summary block, the gold, gate and map it
    proved with, the failures)."""
    control_dir = out_dir / "controls" / site.name
    block: dict = {
        "name": site.name,
        "netlist": site.netlist,
        "gate": None,
        "reset_must_fail": site.reset_must_fail,
        "detected": False,
    }
    prefix = f"negative control {site.name}"
    try:
        label = control_netlist(site, netlists)
        block.update(netlist=label, gate=netlist_entry(netlists[label]))
        gold, gold_gate, control_map, mutant, block["mutation"] = build_control(
            out_dir, site, netlists[label].path, map_path, map_text
        )
    except EquivRunError as exc:
        block["failure"] = str(exc)
        return block, None, [f"{prefix}: {exc}"]
    block["mutant"] = file_entry(mutant)
    proof, reset, files = prove(
        yosys, lambda stem: control_dir / stem, gold, gold_gate, liberty, control_map,
        f"ctl-{site.name}", env, timeout_s,
    )
    block.update(proof=proof, reset=reset, files=[mutant.name, *files])
    failures = []
    if proof["verdict"] == "proven":
        total = proof["tally"]["total"]
        failures.append(
            f"{prefix}: the mutant was reported equivalent ({total} of {total} $equiv cells proven)"
        )
    elif proof["verdict"] == "unproven":
        block["detected"] = True
    else:
        state = "timed out" if proof["timed_out"] else f"exit {proof['returncode']}"
        detail = "; ".join(proof["errors"])[:300]
        failures.append(
            f"{prefix}: not established -- the proof gave no verdict ({state}); a crash, "
            f"parse error or timeout is not a detection{': ' + detail if detail else ''}"
        )
    if reset["verdict"] == "no_verdict":
        state = "timed out" if reset["timed_out"] else f"exit {reset['returncode']}"
        failures.append(f"{prefix}: not established -- the reset check gave no verdict ({state})")
    elif shortfall := assert_shortfall(prefix, reset, asserted_signals(proof["pairs"])):
        failures.append(shortfall)
    if site.reset_must_fail and reset["verdict"] != "fail":
        failures.append(
            f"{prefix}: the reset check did not find a model "
            f"(verdict {reset['verdict']}), so the reset check cannot fail"
        )
    return block, (gold, gold_gate, control_map), failures

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Prove the RTL equivalent to its netlists across the FSM re-encoding."
    )
    parser.add_argument(
        "--netlist", action="append", metavar="LABEL=PATH",
        help="netlist to prove the RTL against (repeatable); replaces the committed "
        f"ones ({', '.join(NETLIST_PATHS)})",
    )
    parser.add_argument(
        "--liberty", type=Path, metavar="PATH",
        help="liberty that models the cells; no PDK is resolved (default: the "
        f"{LIBERTY} corner of {PDK})",
    )
    parser.add_argument(
        "--control-sites", type=Path, metavar="FILE",
        help="with --negative-control: JSON sites that replace the gate-* controls",
    )
    parser.add_argument(
        "--negative-control", action="store_true",
        help="also prove the scratch mutants and require each to leave obligations unproven",
    )
    parser.add_argument(
        "--require-pins", action="store_true",
        help="fail unless klt, Yosys and the PDK are the pinned builds (docs/environment.md)",
    )
    parser.add_argument(
        "--timeout-s", type=float, default=DEFAULT_TIMEOUT_S, metavar="N",
        help="seconds each Yosys invocation may run (default: %(default)s)",
    )
    parser.add_argument(
        "--out", type=Path, default=HERE / ".klt" / "rtl-equiv", metavar="DIR",
        help="where the map, the liberty copy, the scripts, the logs and run-summary.json "
        "live (default: %(default)s)",
    )
    args = parser.parse_args(argv)
    if args.control_sites and not args.negative_control:
        parser.error("--control-sites configures --negative-control; pass both")

    env = dict(os.environ)
    try:
        klt = resolve_klt(preferred=Path(REPO_ROOT) / ".venv" / "bin" / "klt")
        if klt is None:
            raise EquivRunError("no 'klt' found -- set $KLT, or run ./scripts/setup-env.sh first")
        yosys = resolve_yosys(klt)
        if yosys is None:
            raise EquivRunError(
                "no 'yosys' found -- set $YOSYS, or run ./scripts/setup-env.sh first"
            )
        version = klt_leg.run_klt(klt, ["--version"], env)
        klt_version = version.stdout.strip().removeprefix("klt ").strip()
        libs_ref, pdk_version = None, None
        if args.liberty is None:
            libs_ref, pdk_version = klt_leg.resolve_pdk(klt, env)
        sites = CONTROL_SITES
        if args.control_sites:
            sites = load_control_sites(args.control_sites.absolute())
        identity = klt_leg.yosys_identity(yosys)
        if identity["version"] is None:
            raise EquivRunError(f"cannot run yosys ({yosys}): `yosys -V` gave no version")
        given = parse_netlists(args.netlist or [])
        for path in (RTL_PATH, *([] if given else NETLIST_PATHS.values())):
            if not path.is_file():
                raise EquivRunError(f"missing design input {display(path)}")
        out_dir = args.out.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        netlists = {label: Netlist(path, path) for label, path in NETLIST_PATHS.items()}
        if given:
            netlists = {
                label: Netlist(
                    path,
                    klt_leg.stage_input(
                        path, out_dir / "inputs" / f"netlist-{label}.v", "netlist"
                    ),
                )
                for label, path in given.items()
            }
        if args.liberty is None:
            liberty = stage_liberty(out_dir, libs_ref)
            liberty_entry = file_entry(liberty)
        else:
            source = args.liberty.absolute()
            liberty = klt_leg.stage_input(source, out_dir / "inputs" / "liberty.lib", "liberty")
            liberty_entry = {"path": display(source), "sha256": sha256_of(liberty)}
    except EquivRunError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1

    print(f"klt:   {klt} ({klt_version}) -- environment and PDK resolution only")
    print(f"yosys: {yosys} ({identity['version']})")
    if libs_ref is None:
        print(f"pdk:   none (liberty {liberty_entry['path']})")
    else:
        print(f"pdk:   {PDK} ({pdk_version})")

    try:
        map_info = generate_map(yosys, out_dir, out_dir / "fsm.map", env, args.timeout_s)
        codes = parse_map(map_info["text"])
    except EquivRunError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1
    print(f"map:   {map_info['path']} ({len(codes)} codes, sha256 {map_info['sha256']})")

    failures: list[str] = []
    pairs = []
    for label, netlist in netlists.items():
        block, failed = run_pair(
            yosys, out_dir, label, netlist, liberty, out_dir / "fsm.map", env, args.timeout_s
        )
        pairs.append(block)
        tally = block["proof"]["tally"]
        shown = (
            f"{tally['proven']}/{tally['total']} $equiv cells proven" if tally else "no tally"
        )
        print(f"{'FAIL' if failed else 'PASS'} {label}: {block['proof']['verdict']}, {shown}; "
              f"reset {block['reset']['verdict']}")
        failures += failed

    controls = []
    control_inputs: dict[str, tuple[Path, Path, Path]] = {}
    undef_off = None
    if args.negative_control:
        for site in sites.values():
            block, inputs, failed = run_control(
                yosys, out_dir, site, netlists, liberty, out_dir / "fsm.map", map_info["text"], env,
                args.timeout_s,
            )
            controls.append(block)
            if inputs is not None:
                control_inputs[site.name] = inputs
            proof = block.get("proof")
            if proof is None:
                shown, reset = block["failure"], "not run"
            else:
                tally = proof["tally"]
                shown = (
                    f"{tally['unproven']} of {tally['total']} unproven"
                    if tally
                    else proof["verdict"]
                )
                reset = block["reset"]["verdict"]
            print(f"{'FAIL' if failed else 'PASS'} control {site.name}: {shown}; reset {reset}")
            failures += failed
        if UNDEF_OFF_CONTROL in control_inputs:
            # Informational: the same mutant without undef modelling. On the
            # pinned build it proves, which is why the leg requires -undef.
            site = sites[UNDEF_OFF_CONTROL]
            gold, gate, control_map = control_inputs[UNDEF_OFF_CONTROL]
            control_dir = out_dir / "controls" / site.name
            proof, _, files = prove(
                yosys, lambda stem: control_dir / stem, gold, gate, liberty, control_map,
                f"ctl-{site.name}", env, args.timeout_s, undef=False, with_reset=False,
            )
            false_pass = proof["verdict"] == "proven"
            undef_off = {
                "control": site.name,
                "proof": proof,
                "false_pass": false_pass,
                "files": files,
            }
            print(f"     without -undef, {site.name}: {proof['verdict']} "
                  f"({'false pass' if false_pass else 'not a false pass'}; recorded, not gated)")

    pins = klt_leg.compare_pins(klt_version, identity, pdk_version)
    if args.liberty is not None:
        klt_leg.disqualify_pdk_pin(pins, "a liberty was supplied by path")
    on_pins = all(entry["match"] for entry in pins.values())
    if not on_pins:
        off = klt_leg.describe_off_pin(pins)
        print(
            f"{'  off-pin toolchain' if args.require_pins else 'note: off-pin toolchain'}: {off}",
            file=sys.stderr,
        )
        if args.require_pins:
            failures.append(f"off-pin toolchain: {off}")

    summary = {
        "schema_version": 1,
        "toolchain": {
            "klt_version": klt_version,
            "yosys_binary": display(Path(yosys)),
            "yosys_version": identity["version"],
            "yosys_wasm_sha256": identity["wasm_sha256"],
            "pdk": None if libs_ref is None else {"name": PDK, "version": pdk_version},
        },
        "pins": pins,
        "on_pins": on_pins,
        "runner": {
            "path": display(HERE / "run_rtl_equiv.py"),
            "sha256": sha256_of(HERE / "run_rtl_equiv.py"),
            "klt_leg": {
                "path": display(HERE / "run_equiv.py"),
                "sha256": sha256_of(HERE / "run_equiv.py"),
            },
        },
        "recipe": {
            "induction_seq": INDUCTION_SEQ,
            "reset": f"sat -seq {RESET_SEQ} -set {RESET_SIGNAL} {RESET_VALUE} -prove-asserts {RESET_FLAGS}",
            "undef": True,
        },
        "inputs": {
            "rtl": file_entry(RTL_PATH),
            "netlists": {label: netlist_entry(n) for label, n in netlists.items()},
            "liberty": liberty_entry,
            "map": map_info,
        },
        "map_files": ["map.ys", "map.log"],
        "negative_control_requested": args.negative_control,
        "control_sites": file_entry(args.control_sites.absolute()) if args.control_sites else None,
        "pairs": pairs,
        "controls": controls,
        "undef_off_check": undef_off,
        "result": "FAIL" if failures else "PASS",
    }
    klt_leg.write_json(out_dir / "run-summary.json", summary)
    for failure in failures:
        print(f"  {failure}", file=sys.stderr)
    print(f"wrote {display(out_dir)}")
    print(f"RESULT: {'FAIL' if failures else 'PASS'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
