#!/usr/bin/env python3
"""Run the committed `klt equiv` requests in this directory and decide
whether the result counts as formal-equivalence evidence.

What the legs prove
-------------------
Each `request-*.json` beside this script names a `gold` and a `gate` design
and asks `klt equiv` for the `yosys-sequential` engine: equivalence under
register correspondence, proven by temporal induction.

Leg 1 pairs netlists, whose flip-flops match 1:1 by name.
`request-synth-vs-as-built.json` pairs the synthesized netlist
place-and-route consumed with the as-built netlist place-and-route wrote
(`layout/modexp.v`); `request-synth-vs-extracted.json` pairs the same
synthesized netlist with the netlist derived from the layout extraction
(`verification/gate-level/modexp_post_route.v`). A passing run says:
place-and-route preserved the function of its input netlist, at the
request's induction depth, with every standard cell modelled by the
`function` strings of one liberty corner.

Leg 2 pairs the RTL with a netlist. Synthesis re-encodes the FSM, so those
two have no 1:1 register correspondence; `request-rtl-vs-synth.json` and
`request-rtl-vs-as-built.json` name the encoding map synthesis exports as
`fsm_encoding`, and klt decodes the netlist's state through it and adds a
reset base case (`reset_check`). This script writes that map (item 5). A
passing run says: from reset on, for every input sequence, the paired
registers stay equal.

Neither leg says anything about timing. `verification/README.md`, "Formal
equivalence", has the full statements, their limits and the upstream links.

What this wrapper adds to a bare `klt equiv`
--------------------------------------------
1. **The liberty.** In klt 0.8.0, which this was written against,
   `klt equiv` takes a liberty by path only: its request has no PDK block,
   so it cannot resolve one the way `klt sta` resolves
   `pdk.cell_library` (klayout-tools#10194). A committed request must not
   carry a host path, so each request names its liberty as a bare
   `pdk-<name>.lib` and this script stages that file beside the request from
   the PDK `klt pdk find` resolves (gitignored, re-checked on every run). It
   is copied, not linked: the pinned Yosys is a WASI build whose sandbox
   cannot open a symbolic link with an absolute target, and reports the file
   as missing (klayout-tools#10195). Any other `liberty` string is a path,
   absolute or relative to the request; a run whose requests name no
   `pdk-<name>.lib` resolves no PDK.
2. **The verdict gate.** Exit 0 needs `status: "equivalent"` from every
   request, and `klt equiv <request> --check <envelope>` agreeing that the
   envelope's input hash is the request's two netlists.
3. **The negative controls** (`--negative-control`). By default the same
   request is re-run against a scratch copy of the gate netlist with one
   cell type changed. A check that still answers `equivalent` fails the run,
   and so does one that only timed out: a timeout says nothing about the
   mutant. An `inconclusive` control must also have reached a `$equiv` tally
   with at least one cell unproven, so that the engine is known to have
   examined the mutant. It is reported as `inconclusive`: the mutant did not
   earn an equivalence verdict, which is not a refutation.
4. **The record's inputs.** `run-summary.json` carries the sha256 of both
   netlists and of the liberty bytes Yosys read (klt 0.8.0's envelope
   hashes the netlists only; 0.10.15's also hashes the liberty), the `$equiv` proof tally from the Yosys log,
   and whether the toolchain is the pinned one (`--require-pins` makes an
   off-pin toolchain a failure, for a run that will be minted as a record).
   Each run's Yosys logs are copied beside its envelope, since klt keeps
   only the latest run's per request directory. Under `--out`, a request
   writes to `<name>/` and each of its controls to `<name>/controls/<control>/`
   (`<name>-<hash of its path>/` for requests that share a name), so no run
   overwrites another's evidence.

5. **A request's checks.** `checks-<name>.json` beside
   `request-<name>.json` holds two things. It is optional for a request with
   no FSM map:

       {"fsm_encoding_from": "<klt synthesize request>",
        "controls": [{"name": ..., "edit": "gold" | "gate" | "fsm_encoding",
                      "find": ..., "replace": ..., "expect": ...}]}

   `controls` replaces the cell swap with named controls. Each edits one
   input: `find` must occur exactly once in its files and becomes `replace`.
   `expect` is `unproven` (the default: the rule of item 3) or
   `reset_check_failed`: every `$equiv` cell proven, `reset_check.status`
   `failed` and the diagnostic `fsm_reset_mismatch`. That second outcome is
   what shows the reset check can fail, so anything else fails the run,
   including a reset check that did not run.

   `fsm_encoding_from` is required for a request with an FSM map, and is
   where the map comes from. The request names the map as a bare
   `synth-<name>.enc`, and this script writes that file beside the request
   (gitignored) on every run: it runs `klt synthesize` on a scratch copy of
   the named synthesis request, which must synthesize the request's gold
   side, and copies the map klt writes. No map is committed, so an RTL edit
   that moves an FSM state cannot leave a stale one behind. The summary
   carries the map's sha256, and a copy is kept with the logs. Synthesis
   maps to the liberty the request's gate side names, the same bytes the
   proof reads, so it looks up no PDK of its own.
6. **The reset base case, for a request with an FSM map.** Exit 0 needs
   `reset_check.status: "proven"` and, in klt's reset log, one distinct
   imported assert per paired signal that is not an input port. The pairs
   are the stage-1 log's, so the reset check is held to what the induction
   assumed. The reset script and log are kept with the other logs.

The mutants, the staged liberty, the generated map and klt's own scratch all
live under this directory's gitignored `.klt/`, `pdk-*.lib` or `synth-*.enc`,
never under the host temp directory, which the WASI Yosys cannot read
(`docs/environment.md`, "one sharp edge"). `--work-dir` moves them
elsewhere. Every `klt` call is given a temp directory there too: klt
elaborates the `--check` of a run with an FSM map in the temp directory,
and under the host's klt 0.10.15 reports an unchanged envelope as `drifted`.

Caller-supplied inputs
----------------------
A request that is not beside this script, or that names an input outside
the repository or through a symbolic link, is run from a copy: its sources
and liberties are copied under this directory's `.klt/staged/` and the
request is rewritten to name the copies, so it may live anywhere. Its FSM
map, if it names one, is written beside that copy. The
summary still names the caller's files, with the hashes of the bytes read.
A run with a liberty given by path, or with `--pdk` other than the default,
never meets the PDK pin.

Leaving the checkout untouched
------------------------------
`--work-dir DIR` runs every request, the committed ones included, from a copy
under `DIR/staged/`. The staged inputs, the negative controls'
mutants and klt's own scratch then all land under `DIR`; with `--out` also
outside the checkout, a run writes nothing inside it (Python's `__pycache__`
aside). The WASI Yosys must be able to read `DIR`, so it cannot be under the
host temp directory. The summary names the source request and netlists as
before, and a PDK liberty by the bare name the request gives it.

Usage:
    run_equiv.py [--request FILE ...] [--pdk NAME] [--negative-control]
                 [--mutate-cells FROM TO] [--require-pins] [--out DIR]
                 [--work-dir DIR]

`klt` is `$KLT`, else `<repo root>/.venv/bin/klt`, else the one on `$PATH`.
The directory holding it is put first on the `klt` subprocess's `$PATH`, so
the `yosys` provisioned beside the pinned klt is the one that runs, unless
`$KLT_YOSYS_BINARY` names another. `klt equiv` reads that variable and
`klt synthesize` does not, so the Yosys chosen is bound to both: the map and
every proof come from the one build the pin check looks at. A request that
names its own `yosys_binary` is refused.

Exit codes: 0 every request (and control, if asked for) passed; 1 otherwise.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from _repo_utils import (  # noqa: E402
    REPO_ROOT,
    KltPdkFindError,
    klt_error_message,
    resolve_klt,
    run_klt_pdk_find,
    sha256_of,
)
from check_pins import (  # noqa: E402
    KLT_PIN_REL,
    SCRIPT_REL,
    ParseError,
    parse_pin_block,
    read_pin_file,
)

# Inputs of a request beside this script are read in place only from under here.
INPUT_ROOT = Path(REPO_ROOT)
PDK = "sky130A"
LIBERTY_NAME = re.compile(r"^pdk-(?P<name>[A-Za-z0-9_.+-]+)\.lib$")
# The two ways a request side names a liberty; klt reads `liberty` before the
# side's sources and `liberty_fallback` after them.
LIBERTY_KEYS = ("liberty", "liberty_fallback")
# The FSM encoding map a request names: a bare file name this script writes
# beside the request from `klt synthesize`, on every run.
MAP_NAME = re.compile(r"^synth-[A-Za-z0-9_.+-]+\.enc$")

# The one-cell mutation the negative control applies: the first instance of
# MUTATE_FROM in the gate netlist becomes MUTATE_TO. Both cells have the pins
# A, B and Y, so the mutant still elaborates and differs in function only.
# `--mutate-cells` names another pair for another library.
MUTATE_FROM = "sky130_fd_sc_hd__nand2_1"
MUTATE_TO = "sky130_fd_sc_hd__nor2_1"

# `inconclusive` for one of these reasons means the proof was cut short, not
# that the engine examined the mutant and declined to call it equivalent.
TIMEOUT_CODES = frozenset({"process_timeout", "solver_timeout"})

# The verdicts `klt equiv` defines, each with its exit code. Any other pair is
# not a verdict, whatever the envelope says.
VERDICTS = (("equivalent", 0), ("counterexample", 3), ("inconclusive", 4))

TALLY = re.compile(
    r"Found (\d+) \$equiv cells in [^\n]*\n\s*Of those cells (\d+) are proven and (\d+) are unproven"
)
# `equiv_make` logs one such line per pair it forms; the name after `->` is
# the paired signal's.
PAIRED = re.compile(r"^Presumably equivalent wires: .* -> (\S+)$", re.M)
IMPORTED_ASSERT = re.compile(r"^Import proof for assert: (\S+)", re.M)

# A control named in a request's `checks-*.json`. `name` is part of file names.
CONTROL_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
CONTROL_EDITS = ("gold", "gate", "fsm_encoding")
# The name of the scratch PDK `klt synthesize` is given (`generate_fsm_encoding`).
SCRATCH_PDK = "request-liberty"
# What a control must end as: `unproven` is a verdict other than `equivalent`
# that examined the mutant; `reset_check_failed` is every `$equiv` cell proven
# and the reset base case failed on a mismatch.
CONTROL_EXPECTATIONS = ("unproven", "reset_check_failed")
# The control a request gets when its `checks-*.json` names none.
CELL_SWAP = "cell-swap"
RESET_MISMATCH = "fsm_reset_mismatch"


class EquivRunError(Exception):
    """A condition that stops the run before a verdict; printed as `FATAL:`."""


class Control(NamedTuple):
    """A negative control: the one occurrence of `find` in one input becomes
    `replace`, on a scratch copy. For the default cell swap, `find` and
    `replace` are cell types and the first instance is the one changed."""

    name: str
    edit: str
    find: str
    replace: str
    expect: str = "unproven"


class Checks(NamedTuple):
    """What a request's `checks-*.json` asks for: the synthesis request that
    regenerates its FSM map, and its named controls (`None`: the cell swap)."""

    path: Path
    fsm_encoding_from: Path | None = None
    controls: tuple[Control, ...] | None = None


class Prepared(NamedTuple):
    """One request, ready to run: the file `klt` is given, the document in
    it, the inputs the summary reports for it, and its checks."""

    source: Path
    run_path: Path
    request: dict
    inputs: dict
    path_liberty: bool
    checks: Checks


class Mutation(NamedTuple):
    """A control's edit, located: `text[start:end]` of `source`, the
    `index`-th file of the input `edit` names, becomes `replacement`.
    `record` is what the summary says about it."""

    edit: str
    index: int
    source: Path
    text: str
    start: int
    end: int
    replacement: str
    record: dict


def display(path: Path) -> str:
    """`path` relative to the repo root when inside it, for host-free output."""
    try:
        return path.resolve().relative_to(Path(REPO_ROOT).resolve()).as_posix()
    except ValueError:
        return str(path)


def cannot_run_klt(klt: str, exc: OSError) -> EquivRunError:
    return EquivRunError(f"cannot run klt ({klt}): {exc}")


def run_klt(klt: str, args: list[str], env: dict) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [klt, *args], capture_output=True, text=True, env=env, check=False
        )
    except OSError as exc:
        raise cannot_run_klt(klt, exc) from None


def bind_yosys(env: dict, shim_dir: Path) -> None:
    """Make every `klt` command given `env` run the same Yosys.

    `klt equiv` takes `$KLT_YOSYS_BINARY`, else the `yosys` on `$PATH`;
    `klt synthesize` only ever takes the one on `$PATH`. Left alone, the FSM
    map can come from a build the pin check never sees. The binary `klt equiv`
    would take is written back to the variable, and a `yosys` that runs it is
    put first on `$PATH`. With no Yosys at all, `env` is left for klt to
    report on.
    """
    named = env.get("KLT_YOSYS_BINARY")
    yosys = shutil.which(named or "yosys", path=env.get("PATH"))
    if yosys is None:
        if named:
            raise EquivRunError(f"$KLT_YOSYS_BINARY names no runnable Yosys: {named}")
        return
    yosys = os.path.abspath(yosys)
    # A script, not a link: Yosys finds its data files from the path it is run by.
    shim = shim_dir / "yosys"
    try:
        shim_dir.mkdir(parents=True, exist_ok=True)
        shim.unlink(missing_ok=True)
        shim.write_text(f'#!/bin/sh\nexec {shlex.quote(yosys)} "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
    except OSError as exc:
        raise EquivRunError(f"cannot write the Yosys launcher: {exc}") from None
    env["KLT_YOSYS_BINARY"] = yosys
    env["PATH"] = os.pathsep.join([str(shim_dir), env.get("PATH", "")])


def path_key(path: Path) -> str:
    """A short name for `path`, to tell apart requests that share a file name."""
    return hashlib.sha256(str(path).encode()).hexdigest()[:12]


def output_labels(requests: list[Path]) -> list[str]:
    """The directory under `--out` each request writes to: its name without
    `request-`, plus its path's key when another request has the same one."""
    labels = [path.stem.removeprefix("request-") for path in requests]
    return [
        label if labels.count(label) == 1 else f"{label}-{path_key(path)}"
        for label, path in zip(labels, requests)
    ]


def load_request(path: Path) -> dict:
    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EquivRunError(f"cannot read request {display(path)}: {exc}") from None
    for side in ("gold", "gate"):
        sources = request.get(side, {}).get("sources") if isinstance(request, dict) else None
        if not isinstance(sources, list) or not sources:
            raise EquivRunError(f"{display(path)}: {side}.sources must be a non-empty list")
        if not all(isinstance(entry, str) and entry for entry in sources):
            raise EquivRunError(f"{display(path)}: {side}.sources entries must be paths")
        for key in LIBERTY_KEYS:
            liberty = request[side].get(key)
            if liberty is not None and not (isinstance(liberty, str) and liberty):
                raise EquivRunError(
                    f"{display(path)}: {side}.{key} is {liberty!r}; it must be a bare "
                    "`pdk-<name>.lib` file name or a path"
                )
    if request.get("yosys_binary") is not None:
        raise EquivRunError(
            f"{display(path)}: a request cannot name its own yosys_binary, since one Yosys "
            "generates the FSM maps and runs every proof; set $KLT_YOSYS_BINARY instead"
        )
    encoding = request.get("fsm_encoding")
    if encoding is not None and not (
        isinstance(encoding, str) and MAP_NAME.fullmatch(encoding)
    ):
        raise EquivRunError(
            f"{display(path)}: fsm_encoding is {encoding!r}; it must be a bare "
            "`synth-<name>.enc` file name, which this script writes from `klt synthesize` "
            "on every run (a map given by path could be stale)"
        )
    return request


def checks_path(request_path: Path) -> Path:
    """`checks-<name>.json` beside `request-<name>.json`."""
    return request_path.with_name(f"checks-{request_path.stem.removeprefix('request-')}.json")


def load_checks(request_path: Path, request: dict) -> Checks:
    """The request's `checks-*.json`, validated; empty when there is none.

    A request with an FSM map needs one, to name the synthesis request the
    map is generated from. An unknown key is refused: a misspelt `expect`
    would otherwise judge a control by the default rule.
    """
    path = checks_path(request_path)
    document: object = {}
    if path.is_file():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise EquivRunError(f"cannot read {display(path)}: {exc}") from None
    if not isinstance(document, dict) or set(document) - {"fsm_encoding_from", "controls"}:
        raise EquivRunError(
            f"{display(path)}: expected an object with `fsm_encoding_from` and `controls` only"
        )
    mapped = request.get("fsm_encoding") is not None
    synthesis = document.get("fsm_encoding_from")
    if synthesis is not None and not (isinstance(synthesis, str) and synthesis):
        raise EquivRunError(f"{display(path)}: `fsm_encoding_from` must be a path")
    if mapped != (synthesis is not None):
        raise EquivRunError(
            f"{display(request_path)} names {'an' if mapped else 'no'} FSM map, so "
            f"{display(path)} must name {'the' if mapped else 'no'} `fsm_encoding_from` "
            "synthesis request: the map is generated from it on every run"
        )
    if synthesis is not None:
        synthesis = path.parent / synthesis
    entries = document.get("controls")
    if entries is None:
        return Checks(path, synthesis)
    if not isinstance(entries, list) or not entries:
        raise EquivRunError(f"{display(path)}: `controls` must be a non-empty list")
    controls: list[Control] = []
    for entry in entries:
        entry = entry if isinstance(entry, dict) else {}
        fields = [entry.get(key) for key in ("name", "edit", "find", "replace")]
        fields.append(entry.get("expect", "unproven"))
        if not all(isinstance(field, str) for field in fields) or set(entry) - set(
            Control._fields
        ):
            raise EquivRunError(
                f"{display(path)}: each control is an object of strings `name`, `edit`, "
                f"`find`, `replace` and, optionally, `expect`: {entry!r}"
            )
        control = Control(*fields)
        if not CONTROL_NAME.fullmatch(control.name) or control.name in {
            c.name for c in controls
        }:
            raise EquivRunError(
                f"{display(path)}: unusable or repeated control name {control.name!r}"
            )
        if control.edit not in CONTROL_EDITS or (control.edit == "fsm_encoding" and not mapped):
            raise EquivRunError(
                f"{display(path)}: control {control.name!r} edits {control.edit!r}; it must "
                f"be one of {', '.join(CONTROL_EDITS)}, and the request must name that input"
            )
        if control.expect not in CONTROL_EXPECTATIONS:
            raise EquivRunError(
                f"{display(path)}: control {control.name!r} expects {control.expect!r}; it "
                f"must be one of {', '.join(CONTROL_EXPECTATIONS)}"
            )
        if not control.find or control.find == control.replace:
            raise EquivRunError(f"{display(path)}: control {control.name!r} changes nothing")
        controls.append(control)
    return Checks(path, synthesis, tuple(controls))


def side_sources(request: dict, request_dir: Path, side: str) -> list[Path]:
    return [(request_dir / entry).resolve() for entry in request[side]["sources"]]


def resolve_pdk(klt: str, env: dict, pdk: str = PDK) -> tuple[Path, str]:
    """(`libs.ref`, version) of the installed PDK, via `klt pdk find`.

    The query and its decode are `_repo_utils.run_klt_pdk_find()`'s, shared
    with the gate-level cross-check and the fleet stager (issue #764): a
    non-zero exit is a PDK that did not resolve, whatever is on stdout.
    """
    try:
        report = run_klt_pdk_find(klt, pdk, env=env)
    except OSError as exc:
        raise cannot_run_klt(klt, exc) from None
    except KltPdkFindError as exc:
        raise EquivRunError(
            f"`klt pdk find --pdk {pdk}` did not resolve a PDK "
            f"({exc.detail}) -- run ./scripts/setup-env.sh"
        ) from None
    return Path(report["assets"]["libs_ref"]), str(report["version"])


def from_pdk(liberty: str | None) -> bool:
    return liberty is not None and LIBERTY_NAME.fullmatch(liberty) is not None


def stage_liberty(libs_ref: Path, name: str, dest_dir: Path, pdk: str) -> Path:
    """Copy the PDK's `<name>.lib` to `dest_dir` as `pdk-<name>.lib`.

    `<name>.lib` is looked up in the cell library its name starts with. The
    copy is a regular file, never a link, replaced whenever its bytes differ
    from the PDK's, so a stale one is never read.
    """
    source = libs_ref / name.split("__", 1)[0] / "lib" / f"{name}.lib"
    if not source.is_file():
        raise EquivRunError(f"the {pdk} PDK has no liberty {source}")
    target = dest_dir / f"pdk-{name}.lib"
    if target.is_symlink() or not target.is_file() or sha256_of(target) != sha256_of(source):
        target.unlink(missing_ok=True)
        shutil.copyfile(source, target)
    return target


def stage_liberties(
    request: dict, request_path: Path, libs_ref: Path, pdk: str
) -> list[Path]:
    """Copy each PDK liberty the request names to beside the request.

    A request names one as a bare `pdk-<name>.lib`, staged by
    `stage_liberty`. A liberty named any other way is a path, and is left to
    the caller.
    """
    staged: list[Path] = []
    for side in ("gold", "gate"):
        for key in LIBERTY_KEYS:
            liberty = request[side].get(key)
            if not from_pdk(liberty) or request_path.parent / liberty in staged:
                continue
            name = LIBERTY_NAME.fullmatch(liberty).group("name")
            staged.append(stage_liberty(libs_ref, name, request_path.parent, pdk))
    return staged


def stage_input(source: Path, target: Path, what: str) -> Path:
    """Copy a caller-supplied input to `target` as a regular file, which the
    WASI Yosys can open wherever the original is."""
    try:
        data = source.read_bytes()
    except OSError as exc:
        raise EquivRunError(f"cannot read {what} {source}: {exc.strerror}") from None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.unlink(missing_ok=True)
    target.write_bytes(data)
    return target


def path_input(source: Path, target: Path, what: str, staging: bool) -> Path:
    """The regular file a liberty or map given by path is read from: the copy
    at `target` when staging, else `source`, which must exist."""
    if staging:
        return stage_input(source, target, what)
    if not source.is_file():
        raise EquivRunError(f"cannot read {what} {source}: no such file")
    return source


def needs_staging(request: dict, request_path: Path) -> bool:
    """Whether to run a copy: `False` only for a request beside this script
    whose inputs are all regular paths inside the repository."""
    if request_path.parent != HERE:
        return True
    root = INPUT_ROOT.resolve()
    entries: list = []
    for side in ("gold", "gate"):
        entries += request[side]["sources"]
        # A bare `pdk-<name>.lib` is staged from the PDK, not read as a path.
        entries += [
            liberty
            for liberty in (request[side].get(key) for key in LIBERTY_KEYS)
            if not from_pdk(liberty)
        ]
    for entry in entries:
        if entry is None:
            continue
        path = request_path.parent / entry
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            return True
    return False


def prepare_request(
    request_path: Path, request: dict, libs_ref: Path | None, pdk: str,
    work_dir: Path | None = None,
) -> Prepared:
    """Stage a request's inputs and say what the summary reports for them.

    Given `work_dir`, every request is staged, under it.
    """
    staging = work_dir is not None or needs_staging(request, request_path)
    run_path = request_path
    if staging:
        root = work_dir if work_dir is not None else HERE / ".klt"
        run_path = (
            root / "staged" / f"{request_path.stem}-{path_key(request_path)}" / request_path.name
        )
    # Only staging rewrites paths; an in-place run just reads the request.
    staged = copy.deepcopy(request) if staging else request
    inputs: dict = {"gold": [], "gate": [], "liberty": []}
    path_liberty = False
    for side in ("gold", "gate"):
        for index, entry in enumerate(request[side]["sources"]):
            input_path = request_path.parent / entry
            source = input_path.resolve()
            used = source
            if staging:
                # klt picks the Verilog front end from the extension.
                suffix = source.suffix if source.suffix.lower() in (".sv", ".svh") else ".v"
                used = stage_input(
                    input_path, run_path.parent / f"{side}-{index}{suffix}", f"{side} netlist"
                )
                staged[side]["sources"][index] = used.name
            inputs[side].append({"path": display(source), "sha256": sha256_of(used)})
        for key in LIBERTY_KEYS:
            liberty = request[side].get(key)
            if liberty is None or from_pdk(liberty):
                continue
            path_liberty = True
            source = request_path.parent / liberty
            kind = key.replace("_", "-")
            used = path_input(
                source, run_path.parent / f"{side}-{kind}.lib", f"{side} {kind}", staging
            )
            if staging:
                staged[side][key] = used.name
            entry = {"path": display(source), "sha256": sha256_of(used)}
            if entry not in inputs["liberty"]:
                inputs["liberty"].append(entry)
    if staging:
        write_json(run_path, staged)
    if libs_ref is not None:
        inputs["liberty"] += [
            # Under `work_dir` the copy's path is the caller's scratch.
            {"path": p.name if work_dir is not None else display(p), "sha256": sha256_of(p)}
            for p in stage_liberties(staged, run_path, libs_ref, pdk)
        ]
    return Prepared(
        request_path, run_path, staged, inputs, path_liberty, load_checks(request_path, request)
    )


def klt_equiv(klt: str, request_path: Path, env: dict) -> tuple[dict | None, int, str]:
    """(envelope or None, exit code, klt's error text) for one `klt equiv` run."""
    done = run_klt(klt, ["equiv", str(request_path), "--format", "json"], env)
    try:
        envelope = json.loads(done.stdout)
    except json.JSONDecodeError:
        envelope = None
    if not isinstance(envelope, dict) or "status" not in envelope:
        return None, done.returncode, klt_error_message(done.stderr) or "no output"
    if (envelope["status"], done.returncode) not in VERDICTS:
        return None, done.returncode, (
            f"status {envelope['status']!r} with that exit code is not a verdict klt defines"
        )
    return envelope, done.returncode, ""


def proof_tally(envelope: dict) -> tuple[dict | None, dict | None]:
    """The final `$equiv` tally of the stage-1 log, and its stage record."""
    log_path = (envelope.get("artifacts") or {}).get("log_path")
    if not log_path or not Path(log_path).is_file():
        return None, None
    tallies = TALLY.findall(Path(log_path).read_text(encoding="utf-8", errors="replace"))
    cells = None
    if tallies:
        total, proven, unproven = (int(n) for n in tallies[-1])
        cells = {"total": total, "proven": proven, "unproven": unproven}
    stage = None
    commit = Path(log_path).with_name("stage1.commit.json")
    if commit.is_file():
        try:
            doc = json.loads(commit.read_text(encoding="utf-8"))
            stage = {
                "refinements": doc.get("refinements"),
                "blacklisted_wires": len(doc.get("blacklist") or []),
            }
        except json.JSONDecodeError:
            stage = None
    return cells, stage


def describe(envelope: dict) -> dict:
    """The verdict-bearing fields of an envelope, for the summary."""
    cells, stage = proof_tally(envelope)
    return {
        "status": envelope.get("status"),
        "engine": envelope.get("engine"),
        "engine_version": envelope.get("engine_version"),
        "induction_depth": envelope.get("induction_depth"),
        "elapsed_s": envelope.get("elapsed_s"),
        "diagnostics": [d.get("code") for d in envelope.get("diagnostics") or []],
        "input_content_hash": ((envelope.get("provenance") or {}).get("input") or {}).get(
            "content_hash"
        ),
        "equiv_cells": cells,
        "stage1": stage,
        # The reset base case of a run with an FSM map; None without a map,
        # and when the check did not run.
        "reset_check": envelope.get("reset_check"),
    }


def reset_coverage(envelope: dict) -> dict | None:
    """How many paired signals the reset check had to assert, and how many
    asserts it imported; None when klt's artifacts do not say.

    The pairs are the stage-1 proof's, so the reset check is held to what the
    induction assumed. A paired input port is shared between the sides and
    gets no assert; the ports are read from the paired module of the reset
    design, the one holding the `$assert` cells. klt imports each assert once
    per time step, so the distinct names are counted.
    """
    artifacts = envelope.get("artifacts") or {}
    try:
        log = Path(artifacts["log_path"]).read_text(encoding="utf-8", errors="replace")
        reset_log = Path(artifacts["reset_log_path"]).read_text(
            encoding="utf-8", errors="replace"
        )
        design = json.loads(Path(artifacts["reset_design_path"]).read_text(encoding="utf-8"))
        paired_modules = [
            module
            for module in design["modules"].values()
            if any(cell.get("type") == "$assert" for cell in module.get("cells", {}).values())
        ]
        (module,) = paired_modules
        inputs = {
            name for name, port in module["ports"].items() if port.get("direction") == "input"
        }
    except (KeyError, TypeError, AttributeError, OSError, ValueError):
        return None
    paired = set(PAIRED.findall(log))
    return {
        "paired_signals": len(paired),
        "input_ports": sorted(paired & inputs),
        "to_assert": len(paired - inputs),
        "imported_asserts": len(set(IMPORTED_ASSERT.findall(reset_log))),
    }


def reset_failure(run: dict) -> str | None:
    """Why an `equivalent` run with an FSM map has no complete reset base
    case, or None."""
    status = (run["reset_check"] or {}).get("status")
    if status != "proven":
        return f"the reset check is {status or 'not reported'}, not 'proven'"
    coverage = run["reset_asserts"]
    if coverage is None:
        return (
            "klt's stage-1 log, reset log and reset design do not show which paired "
            "signals the reset check asserted"
        )
    if not coverage["to_assert"] or coverage["imported_asserts"] != coverage["to_assert"]:
        return (
            f"the reset check imported {coverage['imported_asserts']} distinct assert(s) for "
            f"{coverage['to_assert']} paired signal(s) that are not input ports"
        )
    return None


def keep_logs(envelope: dict, out_dir: Path, run_dir: Path) -> list[str]:
    """Copy the run's Yosys logs and cut-point blacklist to `run_dir`, beside
    its envelope. Returns their paths relative to `out_dir`.

    klt writes them to one `.klt/equiv/` per request directory, so the next
    request run from the same directory overwrites them. The proof tally in
    the summary is read from the stage-1 log; keeping the log is what lets a
    reader check it.
    """
    kept: list[str] = []
    artifacts = envelope.get("artifacts") or {}
    for key in (
        "log_path", "stage2_log_path", "stage1_blacklist_path",
        "reset_script_path", "reset_log_path",
    ):
        source = artifacts.get(key)
        if source and Path(source).is_file():
            target = run_dir / Path(source).name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            kept.append(target.relative_to(out_dir).as_posix())
    return kept


def write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def generate_fsm_encoding(
    klt: str, prepared: Prepared, env: dict
) -> tuple[dict | None, str | None]:
    """Write the FSM map a request names, from `klt synthesize`.
    Returns (summary block, failure or None).

    The map is generated on every run and never committed, so an RTL edit
    that moves an FSM state cannot leave a stale one behind. The request's
    checks name the `klt synthesize` request it comes from, which must
    synthesize the request's gold side: the same sources, top, parameters
    and defines. That request is run from a scratch copy that reads the gold
    files the proof reads, and the map it writes is copied beside the
    request under the name the request gives. Only `sources` is rewritten,
    so any other path in the synthesis request must be absolute.

    The synthesis request is read once. The scratch copy is written from
    those bytes and the summary's digest is of them, so the two name one
    request whatever is at that path by the time synthesis returns.

    `klt synthesize` takes its liberty from an installed PDK only, which it
    would look up by `$PDK`. It is given a scratch one instead, whose
    descriptor maps the library and corner the synthesis request names to a
    copy of the gate side's liberty. Synthesis then reads the bytes the proof
    reads, whichever PDK or path they came from.
    """
    synthesis = prepared.checks.fsm_encoding_from
    shown = display(synthesis)
    try:
        raw = synthesis.read_bytes()
        document = json.loads(raw.decode("utf-8"))
        sources = [(synthesis.parent / entry).resolve() for entry in document["sources"]]
        top = document["hdl_toplevel"]
        library = str(document["pdk"]["cell_library"])
        corner = str(document["pdk"].get("corner") or "request")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        return None, f"cannot read the synthesis request {shown}: {exc!r}"
    gold = prepared.request["gold"]
    # `display()` wrote each path relative to the repository root, or absolute.
    root = Path(REPO_ROOT).resolve()
    gold_sources = [root / entry["path"] for entry in prepared.inputs["gold"]]
    same_design = sources == gold_sources and top == gold.get("top") and all(
        (document.get(key) or {}) == (gold.get(key) or {}) for key in ("parameters", "defines")
    )
    if not same_design:
        return None, (
            f"{shown} does not synthesize the request's gold side (the same "
            "sources, top, parameters and defines), so its FSM map is not this request's"
        )
    gate = prepared.request["gate"]
    liberty = next((gate[key] for key in LIBERTY_KEYS if gate.get(key)), None)
    if liberty is None:
        return None, (
            "the request's gate side names no liberty for `klt synthesize` to map to (a "
            "`liberty_fallback` is enough)"
        )
    request_dir = prepared.run_path.parent
    stage_dir = request_dir / ".klt" / "fsm-encoding" / prepared.run_path.stem
    shutil.rmtree(stage_dir, ignore_errors=True)
    pdk_root = stage_dir / "pdk"
    stage_input(request_dir / liberty, pdk_root / "gate.lib", "gate liberty")
    write_json(pdk_root / "klt-pdk.json", {
        "schema_version": 1, "variant": SCRATCH_PDK, "assets": {},
        "liberty": {library: {corner: "gate.lib"}},
    })
    read = side_sources(prepared.request, request_dir, "gold")
    write_json(stage_dir / "synthesize.json", {**document, "sources": [str(p) for p in read]})
    done = run_klt(
        klt,
        ["synthesize", str(stage_dir / "synthesize.json"), "--pdk", SCRATCH_PDK,
         "--pdk-root", str(pdk_root), "--format", "json"],
        env,
    )
    try:
        response = json.loads(done.stdout)
        run_id, engine_version = response["run_id"], response.get("engine_version")
    except (ValueError, KeyError, TypeError, AttributeError):
        run_id = engine_version = None
    # klt writes `<top>_fsm.enc` in the run directory beside the request it
    # was given, and reports no path for a request outside a repository.
    fresh = stage_dir / ".klt" / "synthesize" / str(run_id) / f"{top}_fsm.enc"
    if done.returncode != 0 or not fresh.is_file():
        return None, (
            f"`klt synthesize` of {shown} wrote no FSM map (exit "
            f"{done.returncode}): {klt_error_message(done.stderr) or 'no error text'}"
        )
    target = request_dir / prepared.request["fsm_encoding"]
    target.unlink(missing_ok=True)
    shutil.copyfile(fresh, target)
    return {
        "path": target.name,
        "sha256": sha256_of(target),
        "synthesis_request": shown,
        # Of the snapshot, not of a second read: the file may have changed.
        "synthesis_request_sha256": f"sha256:{hashlib.sha256(raw).hexdigest()}",
        "engine_version": engine_version,
    }, None


def locate_cell_swap(prepared: Prepared, control: Control) -> Mutation:
    """The default control's site: the first instance of cell `control.find`
    in the gate netlist, which becomes a `control.replace`."""
    pattern = re.compile(r"(?<![\w$])" + re.escape(control.find) + r"\s+([^\s(]+)")
    sources = side_sources(prepared.request, prepared.run_path.parent, "gate")
    for index, source in enumerate(sources):
        text = source.read_text(encoding="utf-8")
        site = pattern.search(text)
        if site:
            return Mutation(
                "gate", index, source, text, site.start(), site.start() + len(control.find),
                control.replace,
                {
                    "instance": site.group(1),
                    "line": text.count("\n", 0, site.start()) + 1,
                    "from": control.find,
                    "to": control.replace,
                },
            )
    raise EquivRunError(
        f"{display(prepared.source)}: no {control.find} instance in the gate netlist "
        "to mutate, so no negative control can be built"
    )


def locate_edit(prepared: Prepared, control: Control) -> Mutation:
    """A named control's site: the one occurrence of `control.find` in the
    files of the input it edits."""
    request_dir = prepared.run_path.parent
    if control.edit == "fsm_encoding":
        sources = [request_dir / prepared.request["fsm_encoding"]]
    else:
        sources = side_sources(prepared.request, request_dir, control.edit)
    sites = []
    for index, source in enumerate(sources):
        try:
            text = source.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise EquivRunError(f"cannot read {source}: {exc}") from None
        sites += [(index, source, text)] * text.count(control.find)
    if len(sites) != 1:
        raise EquivRunError(
            f"expected exactly one `{control.find}` in the request's {control.edit} input, "
            f"found {len(sites)}; the control cannot be built"
        )
    index, source, text = sites[0]
    start = text.index(control.find)
    return Mutation(
        control.edit, index, source, text, start, start + len(control.find), control.replace,
        {
            "find": control.find,
            "replace": control.replace,
            "line": text.count("\n", 0, start) + 1,
        },
    )


def build_control(prepared: Prepared, name: str, mutation: Mutation) -> tuple[Path, dict]:
    """Stage a control: the mutant file and the request that names it.
    Returns (mutant request path, summary block).

    The request is the prepared one with the edited input pointed at the
    mutant and every other path made absolute, since it runs from a scratch
    directory. The inputs themselves are only read.
    """
    request = prepared.request
    request_dir = prepared.run_path.parent
    stage_dir = request_dir / ".klt" / "negative-control" / prepared.run_path.stem / name
    stage_dir.mkdir(parents=True, exist_ok=True)
    mutant = stage_dir / mutation.source.name
    mutant.write_text(
        mutation.text[: mutation.start] + mutation.replacement + mutation.text[mutation.end :],
        encoding="utf-8",
    )
    mutant_request = copy.deepcopy(request)
    for side in ("gold", "gate"):
        mutant_request[side]["sources"] = [
            str(p) for p in side_sources(request, request_dir, side)
        ]
        for key in LIBERTY_KEYS:
            if mutant_request[side].get(key) is not None:
                mutant_request[side][key] = str(request_dir / mutant_request[side][key])
    if mutant_request.get("fsm_encoding") is not None:
        mutant_request["fsm_encoding"] = str(request_dir / mutant_request["fsm_encoding"])
    if mutation.edit == "fsm_encoding":
        mutant_request["fsm_encoding"] = str(mutant)
        # The generated map, by the name the request gives it.
        mutated_source = request["fsm_encoding"]
    else:
        mutant_request[mutation.edit]["sources"][mutation.index] = str(mutant)
        # The caller's file, which `mutation.source` may be a staged copy of.
        mutated_source = prepared.inputs[mutation.edit][mutation.index]["path"]
    mutant_request_path = stage_dir / "request.json"
    write_json(mutant_request_path, mutant_request)
    return mutant_request_path, {
        "name": name,
        "edit": mutation.edit,
        "mutation": mutation.record,
        "mutated_source": mutated_source,
        "mutant_sha256": sha256_of(mutant),
    }


def control_failure(block: dict, expect: str) -> str | None:
    """Why a control's verdict is not the one it must be, or None."""
    status = block["status"]
    if status == "equivalent":
        return "the mutant was reported equivalent"
    timeouts = sorted(TIMEOUT_CODES.intersection(block["diagnostics"]))
    if timeouts:
        return (
            f"ended {status} on a timeout ({', '.join(timeouts)}), which says nothing "
            "about the mutant -- raise `timeout_s`"
        )
    tally = block["equiv_cells"]
    if expect == "reset_check_failed":
        # Only the reset base case may refuse this mutant, and it must be seen
        # to: the induction proves every cell, then the reset check fails.
        if not tally or not tally["total"] or tally["unproven"]:
            found = f"{tally['proven']} of {tally['total']}" if tally else "no tally of"
            return (
                f"ended {status} with {found} `$equiv` cells proven; the control must "
                "prove every cell, so that only the reset check can refuse it"
            )
        reset = (block["reset_check"] or {}).get("status")
        if reset != "failed" or RESET_MISMATCH not in block["diagnostics"]:
            return (
                f"the reset check {f'is {reset}' if reset else 'did not run'} "
                f"(diagnostics: {', '.join(block['diagnostics']) or 'none'}); the control "
                f"must fail it with `{RESET_MISMATCH}`"
            )
        return None
    if status == "inconclusive" and (not tally or not tally["unproven"]):
        found = "a `$equiv` tally with 0 cells unproven" if tally else "no `$equiv` tally"
        return (
            f"ended inconclusive with {found}, which does not show that the engine "
            "examined the mutant"
        )
    return None


def run_control(
    klt: str, prepared: Prepared, env: dict, out_dir: Path, run_dir: Path,
    control: Control, mutation: Mutation,
) -> tuple[dict, str | None]:
    """Run one control's mutant, keeping its evidence in `run_dir`.
    Returns (summary block, failure or None)."""
    mutant_request_path, block = build_control(prepared, control.name, mutation)
    block["expect"] = control.expect
    envelope, exit_code, error = klt_equiv(klt, mutant_request_path, env)
    block["exit_code"] = exit_code
    if envelope is None:
        block["status"] = None
        return block, f"`klt equiv` gave no verdict (exit {exit_code}): {error}"
    envelope_path = run_dir / "envelope.json"
    write_json(envelope_path, envelope)
    block.update(describe(envelope))
    block["envelope"] = envelope_path.relative_to(out_dir).as_posix()
    block["logs"] = keep_logs(envelope, out_dir, run_dir)
    return block, control_failure(block, control.expect)


def run_request(
    klt: str, prepared: Prepared, env: dict, out_dir: Path, label: str,
    control: tuple[str, str] | None,
) -> tuple[dict, list[str]]:
    """Run one request and, given the default control's cell pair, its
    controls: the ones its checks name, else the cell swap. The evidence goes
    to `out_dir/label/`, each control's to its own directory there.
    Returns (summary, failures)."""
    request_path = prepared.run_path
    run_dir = out_dir / label
    run: dict = {
        "request": display(prepared.source),
        "request_sha256": sha256_of(prepared.source),
        **prepared.inputs,
    }
    failures: list[str] = []
    mapped = prepared.request.get("fsm_encoding") is not None
    if mapped:
        generated, failure = generate_fsm_encoding(klt, prepared, env)
        if generated is None:
            run["status"] = None
            return run, [f"{failure}; without the map there is nothing to prove"]
        # The map this run proved with, kept beside its envelope.
        kept = run_dir / generated["path"]
        kept.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(request_path.parent / generated["path"], kept)
        run["fsm_encoding"] = {**generated, "kept": kept.relative_to(out_dir).as_posix()}

    envelope, exit_code, error = klt_equiv(klt, request_path, env)
    run["exit_code"] = exit_code
    if envelope is None:
        run["status"] = None
        staged = ""
        if request_path != prepared.source:
            staged = (
                f" (run from staged copies in {display(request_path.parent)}: gold-N and gate-N "
                f"are {display(prepared.source)}'s sources)"
            )
        return run, [f"`klt equiv` gave no verdict (exit {exit_code}): {error}{staged}"]
    envelope_path = run_dir / "envelope.json"
    write_json(envelope_path, envelope)
    run.update(describe(envelope))
    run["envelope"] = envelope_path.relative_to(out_dir).as_posix()
    run["logs"] = keep_logs(envelope, out_dir, run_dir)
    run["yosys_binary"] = envelope.get("yosys_binary")
    if mapped and run["fsm_encoding"]["engine_version"] != run["engine_version"]:
        failures.append(
            f"the FSM map was generated by Yosys {run['fsm_encoding']['engine_version']} and "
            f"proved with Yosys {run['engine_version']}; one build must do both"
        )
    if envelope["status"] != "equivalent":
        failures.append(
            f"status is {envelope['status']!r}, not 'equivalent' "
            f"(diagnostics: {', '.join(run['diagnostics']) or 'none'})"
        )
    elif mapped:
        run["reset_asserts"] = reset_coverage(envelope)
        failure = reset_failure(run)
        if failure:
            failures.append(failure)

    checked = run_klt(
        klt, ["equiv", str(request_path), "--check", str(envelope_path), "--format", "json"], env
    )
    try:
        run["check"] = json.loads(checked.stdout).get("status")
    except (json.JSONDecodeError, AttributeError):
        run["check"] = None
    if checked.returncode != 0 or run["check"] != "match":
        failures.append(
            f"`klt equiv --check` of the envelope reported {run['check'] or 'no result'} "
            f"(exit {checked.returncode}): the envelope does not bind the request's netlists"
        )

    if control:
        named = prepared.checks.controls
        run["negative_controls"] = []
        for item in named or (Control(CELL_SWAP, "gate", *control),):
            try:
                locate = locate_edit if named else locate_cell_swap
                mutation = locate(prepared, item)
                block, failure = run_control(
                    klt, prepared, env, out_dir, run_dir / "controls" / item.name, item, mutation
                )
            except EquivRunError as exc:
                block, failure = {"name": item.name, "status": None}, str(exc)
            run["negative_controls"].append(block)
            if failure:
                failures.append(f"negative control {item.name}: {failure}")
    return run, failures


def yosys_identity(yosys_binary: str | None) -> dict:
    """`yosys -V` and, for the YoWASP wheel, the sha256 of its wasm module.

    The digest is the pinned build identity (`docs/environment.md`, "Yosys
    and the embedded ABC build"): `yosys -V` does not tell two builds apart.
    It is reported only when the binary that ran is the wheel's own launcher.
    """
    identity: dict = {"binary": yosys_binary, "version": None, "wasm_sha256": None}
    if not yosys_binary:
        return identity
    try:
        shown = subprocess.run(
            [yosys_binary, "-V"], capture_output=True, text=True, timeout=120, check=False
        )
        identity["version"] = shown.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        pass
    binary = Path(yosys_binary)
    if binary.resolve().name == "yowasp-yosys":
        modules = sorted(
            binary.parent.parent.glob("lib/python*/site-packages/yowasp_yosys/yosys.wasm")
        )
        if len(modules) == 1:
            identity["wasm_sha256"] = sha256_of(modules[0], prefix=False)
    return identity


def read_pins() -> dict:
    """The klt, Yosys and PDK pins, read with the pin lint's own parsers."""
    pins: dict = {"klt": None, "yowasp_yosys_wasm_sha256": None, "pdk": None}
    try:
        pins["klt"] = read_pin_file(REPO_ROOT, KLT_PIN_REL, "KLT_VERSION")
        block = parse_pin_block((REPO_ROOT / SCRIPT_REL).read_text(encoding="utf-8"))
        pins["yowasp_yosys_wasm_sha256"] = block.get("YOWASP_YOSYS_WASM_SHA256") or None
        pins["pdk"] = block.get("CIEL_SKY130_VERSION") or None
    except (OSError, ParseError):
        pass
    return pins


def compare_pins(klt_version: str, yosys: dict, pdk_version: str) -> dict:
    pinned = read_pins()
    observed = {
        "klt": klt_version,
        "yowasp_yosys_wasm_sha256": yosys["wasm_sha256"],
        "pdk": pdk_version,
    }
    result = {}
    for name, pin in pinned.items():
        seen = observed[name]
        if name == "pdk":
            match = bool(pin) and pin in (seen or "")
        else:
            match = bool(pin) and seen == pin
        result[name] = {"pinned": pin, "observed": seen, "match": match}
    return result


def disqualify_pdk_pin(pins: dict, reason: str) -> None:
    """A run whose cell models are not the pinned PDK's does not meet its pin."""
    pins["pdk"] = {**pins["pdk"], "match": False, "reason": reason}


def describe_off_pin(pins: dict) -> str:
    return ", ".join(
        f"{name}: {entry['reason']}"
        if "reason" in entry
        else f"{name} is {entry['observed']!r}, pinned {entry['pinned']!r}"
        for name, entry in pins.items()
        if not entry["match"]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the committed `klt equiv` requests and gate on their verdicts."
    )
    parser.add_argument(
        "--request", action="append", type=Path, metavar="FILE",
        help="request to run (repeatable); default: every request-*.json beside this script",
    )
    parser.add_argument(
        "--negative-control", action="store_true",
        help="also run each request's controls -- the ones its checks-*.json names, else a "
        "one-cell mutant of its gate netlist -- and require each one's expected verdict",
    )
    parser.add_argument(
        "--mutate-cells", nargs=2, metavar=("FROM", "TO"),
        help="with --negative-control: the cell type swapped in the gate netlist and "
        f"its replacement, for a request whose checks name no controls "
        f"(default: {MUTATE_FROM} {MUTATE_TO})",
    )
    parser.add_argument(
        "--pdk", default=PDK, metavar="NAME",
        help="PDK the `pdk-<name>.lib` liberties come from (default: %(default)s)",
    )
    parser.add_argument(
        "--require-pins", action="store_true",
        help="fail unless klt, Yosys and the PDK are the pinned builds (docs/environment.md)",
    )
    parser.add_argument(
        "--out", type=Path, default=HERE / ".klt" / "run", metavar="DIR",
        help="where the envelopes and run-summary.json are written (default: %(default)s)",
    )
    parser.add_argument(
        "--work-dir", type=Path, metavar="DIR",
        help="run every request from a copy under DIR, which also receives the negative "
        "control's files and klt's scratch; not under the host temp directory "
        "(default: beside this script)",
    )
    args = parser.parse_args(argv)
    if args.mutate_cells and not args.negative_control:
        parser.error("--mutate-cells configures --negative-control; pass both")
    mutate_cells = tuple(args.mutate_cells or (MUTATE_FROM, MUTATE_TO))
    if mutate_cells[0] == mutate_cells[1]:
        parser.error("--mutate-cells needs two different cells")

    try:
        requests = list(dict.fromkeys(
            p.resolve() for p in args.request or sorted(HERE.glob("request-*.json"))
        ))
        if not requests:
            raise EquivRunError(f"no request-*.json found in {display(HERE)}")
        klt = resolve_klt(preferred=Path(REPO_ROOT) / ".venv" / "bin" / "klt")
        if klt is None:
            raise EquivRunError("no 'klt' found -- set $KLT, or run ./scripts/setup-env.sh first")
        env = dict(os.environ)
        if os.sep in klt:
            env["PATH"] = os.pathsep.join([str(Path(klt).parent), env.get("PATH", "")])
        work_dir = None if args.work_dir is None else args.work_dir.resolve()
        # klt elaborates a `--check` of a run with an FSM map in the temp
        # directory, and the WASI Yosys cannot read the host's: without this,
        # klt 0.10.15 reports an unchanged envelope as `drifted`.
        scratch = work_dir if work_dir is not None else HERE / ".klt"
        temp_dir = scratch / "tmp"
        try:
            temp_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise EquivRunError(f"cannot create klt's temp directory: {exc}") from None
        env["TMPDIR"] = str(temp_dir)
        bind_yosys(env, scratch / "bin")
        version = run_klt(klt, ["--version"], env)
        klt_version = version.stdout.strip().removeprefix("klt ").strip()
        loaded = {path: load_request(path) for path in requests}
        libs_ref, pdk_version = None, None
        if any(
            from_pdk(request[side].get(key))
            for request in loaded.values()
            for side in ("gold", "gate")
            for key in LIBERTY_KEYS
        ):
            libs_ref, pdk_version = resolve_pdk(klt, env, args.pdk)
        try:
            prepared = [
                prepare_request(path, loaded[path], libs_ref, args.pdk, work_dir)
                for path in requests
            ]
        except OSError as exc:
            raise EquivRunError(f"cannot stage the request: {exc}") from None
    except EquivRunError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1

    print(f"klt:  {klt} ({klt_version})")
    if libs_ref is None:
        print("pdk:  none (no request names a PDK liberty)")
    else:
        print(f"pdk:  {args.pdk} ({pdk_version})")

    out_dir = args.out.resolve()
    runs: list[dict] = []
    failed = False
    for item, label in zip(prepared, output_labels(requests)):
        try:
            run, failures = run_request(
                klt, item, env, out_dir, label, mutate_cells if args.negative_control else None
            )
        except EquivRunError as exc:
            print(f"FATAL: {exc}", file=sys.stderr)
            return 1
        runs.append(run)
        cells = run.get("equiv_cells")
        tally = f", {cells['proven']}/{cells['total']} $equiv cells proven" if cells else ""
        print(f"{'FAIL' if failures else 'PASS'} {run['request']}: {run['status']}{tally}")
        reset = run.get("reset_check")
        if reset:
            asserts = run.get("reset_asserts") or {}
            print(
                f"     reset check: {reset.get('status')}, "
                f"{asserts.get('imported_asserts', '?')} distinct assert(s) for "
                f"{asserts.get('to_assert', '?')} paired signal(s)"
            )
        for control in run.get("negative_controls") or []:
            site = control.get("mutation")
            if site is None:
                print(f"     negative control {control['name']}: not built")
                continue
            what = (
                f"{site['instance']}: {site['from']} -> {site['to']}"
                if "instance" in site
                else f"{control['edit']} line {site['line']}"
            )
            cells = control.get("equiv_cells")
            tally = f", {cells['unproven']} of {cells['total']} unproven" if cells else ""
            reset = (control.get("reset_check") or {}).get("status")
            print(
                f"     negative control {control['name']} ({what}): {control['status']}{tally}"
                f"{f', reset check {reset}' if reset else ''} "
                f"[{', '.join(control.get('diagnostics') or []) or 'no diagnostics'}]"
            )
        for failure in failures:
            print(f"  {run['request']}: {failure}", file=sys.stderr)
        failed = failed or bool(failures)

    yosys = yosys_identity(next((r["yosys_binary"] for r in runs if r.get("yosys_binary")), None))
    pins = compare_pins(klt_version, yosys, pdk_version)
    if any(item.path_liberty for item in prepared):
        disqualify_pdk_pin(pins, "a liberty was supplied by path")
    elif libs_ref is None:
        disqualify_pdk_pin(pins, "no PDK was used")
    elif args.pdk != PDK:
        disqualify_pdk_pin(pins, f"the PDK is {args.pdk}, the pin is for {PDK}")
    on_pins = all(entry["match"] for entry in pins.values())
    print(f"yosys: {yosys['binary']} ({yosys['version']})")
    if not on_pins:
        off = describe_off_pin(pins)
        print(
            f"{'  off-pin toolchain' if args.require_pins else 'note: off-pin toolchain'}: {off}",
            file=sys.stderr,
        )
        failed = failed or args.require_pins

    summary = {
        # 2: `negative_controls`, a list, replaced the single `negative_control`.
        "schema_version": 2,
        "toolchain": {
            "klt_version": klt_version,
            "yosys_version": yosys["version"],
            "yosys_wasm_sha256": yosys["wasm_sha256"],
            "pdk": None if libs_ref is None else {"name": args.pdk, "version": pdk_version},
        },
        "pins": pins,
        "on_pins": on_pins,
        "negative_control_requested": args.negative_control,
        "runs": [{k: v for k, v in run.items() if k != "yosys_binary"} for run in runs],
        "result": "FAIL" if failed else "PASS",
    }
    write_json(out_dir / "run-summary.json", summary)
    print(f"wrote {display(out_dir)}")
    print(f"RESULT: {'FAIL' if failed else 'PASS'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
