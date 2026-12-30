#!/usr/bin/env python3
"""Run the committed `klt equiv` requests in this directory and decide
whether the result counts as formal-equivalence evidence.

What the leg proves
-------------------
Each `request-*.json` beside this script names a `gold` and a `gate`
gate-level netlist and asks `klt equiv` for the `yosys-sequential` engine:
register-correspondence equivalence, proven by temporal induction over
flip-flops matched 1:1 by name. `request-synth-vs-as-built.json` pairs the
synthesized netlist place-and-route consumed with the as-built netlist
place-and-route wrote (`layout/modexp.v`);
`request-synth-vs-extracted.json` pairs the same synthesized netlist with
the netlist derived from the layout extraction
(`verification/gate-level/modexp_post_route.v`).

A passing run says: place-and-route preserved the function of its input
netlist, under register correspondence, at the request's induction depth,
with every standard cell modelled by the `function` strings of one liberty
corner. It says nothing about RTL-to-netlist equivalence (synthesis
re-encodes the FSM, so there is no 1:1 register correspondence for this
engine to use) and nothing about timing. `verification/README.md`,
"Formal equivalence", has the full statement and the upstream links.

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
3. **The negative control** (`--negative-control`). The same request is
   re-run against a scratch copy of the gate netlist with one cell type
   changed. A check that still answers `equivalent` fails the run, and so
   does one that only timed out: a timeout says nothing about the mutant.
   An `inconclusive` control must also have reached a `$equiv` tally with at
   least one cell unproven, so that the engine is known to have examined the
   mutant. It is reported as `inconclusive`: the mutant did not earn an
   equivalence verdict, which is not a refutation.
4. **The record's inputs.** `run-summary.json` carries the sha256 of both
   netlists and of the liberty bytes Yosys read (klt 0.8.0's envelope
   hashes the netlists only; 0.10.15's also hashes the liberty), the `$equiv` proof tally from the Yosys log,
   and whether the toolchain is the pinned one (`--require-pins` makes an
   off-pin toolchain a failure, for a run that will be minted as a record).
   Each run's Yosys logs are copied beside its envelope, since klt keeps
   only the latest run's per request directory.

The mutant, the staged liberty and klt's own scratch all live under this
directory's gitignored `.klt/` or `pdk-*.lib`, never under the host temp
directory, which the WASI Yosys cannot read (`docs/environment.md`, "one
sharp edge"). `--work-dir` moves them elsewhere.

Caller-supplied inputs
----------------------
A request that is not beside this script, or that names an input outside
the repository or through a symbolic link, is run from a copy: its netlists
and liberties are copied under this directory's `.klt/staged/` and the
request is rewritten to name the copies, so it may live anywhere. The
summary still names the caller's files, with the hashes of the bytes read.
A run with a liberty given by path, or with `--pdk` other than the default,
never meets the PDK pin.

Leaving the checkout untouched
------------------------------
`--work-dir DIR` runs every request, the committed ones included, from a copy
under `DIR/staged/`. The staged netlists and liberties, the negative control's
mutant and klt's own scratch then all land under `DIR`; with `--out` also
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
the `yosys` provisioned beside the pinned klt is the one that runs.

Exit codes: 0 every request (and control, if asked for) passed; 1 otherwise.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import re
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
    parse_pin_file,
)

# Inputs of a request beside this script are read in place only from under here.
INPUT_ROOT = Path(REPO_ROOT)
PDK = "sky130A"
LIBERTY_NAME = re.compile(r"^pdk-(?P<name>[A-Za-z0-9_.+-]+)\.lib$")

# The one-cell mutation the negative control applies: the first instance of
# MUTATE_FROM in the gate netlist becomes MUTATE_TO. Both cells have the pins
# A, B and Y, so the mutant still elaborates and differs in function only.
# `--mutate-cells` names another pair for another library.
MUTATE_FROM = "sky130_fd_sc_hd__nand2_1"
MUTATE_TO = "sky130_fd_sc_hd__nor2_1"

# `inconclusive` for one of these reasons means the proof was cut short, not
# that the engine examined the mutant and declined to call it equivalent.
TIMEOUT_CODES = frozenset({"process_timeout", "solver_timeout"})

TALLY = re.compile(
    r"Found (\d+) \$equiv cells in [^\n]*\n\s*Of those cells (\d+) are proven and (\d+) are unproven"
)


class EquivRunError(Exception):
    """A condition that stops the run before a verdict; printed as `FATAL:`."""


class Prepared(NamedTuple):
    """One request, ready to run: the file `klt` is given, and the netlists
    and liberties the summary reports for it."""

    source: Path
    run_path: Path
    inputs: dict
    path_liberty: bool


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
        liberty = request[side].get("liberty")
        if liberty is not None and not (isinstance(liberty, str) and liberty):
            raise EquivRunError(
                f"{display(path)}: {side}.liberty is {liberty!r}; it must be a bare "
                "`pdk-<name>.lib` file name or a path"
            )
    return request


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
        liberty = request[side].get("liberty")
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


def needs_staging(request: dict, request_path: Path) -> bool:
    """Whether to run a copy: `False` only for a request beside this script
    whose inputs are all regular paths inside the repository."""
    if request_path.parent != HERE:
        return True
    root = INPUT_ROOT.resolve()
    for side in ("gold", "gate"):
        entries = list(request[side]["sources"])
        liberty = request[side].get("liberty")
        if liberty is not None and not from_pdk(liberty):
            entries.append(liberty)
        for entry in entries:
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
        key = hashlib.sha256(str(request_path).encode()).hexdigest()[:12]
        root = work_dir if work_dir is not None else HERE / ".klt"
        run_path = root / "staged" / f"{request_path.stem}-{key}" / request_path.name
    # Only staging rewrites paths; an in-place run just reads the request.
    staged = copy.deepcopy(request) if staging else request
    inputs: dict = {"gold": [], "gate": [], "liberty": []}
    path_liberty = False
    for side in ("gold", "gate"):
        for index, source in enumerate(side_sources(request, request_path.parent, side)):
            used = source
            if staging:
                # klt picks the Verilog front end from the extension.
                suffix = source.suffix if source.suffix.lower() in (".sv", ".svh") else ".v"
                used = stage_input(
                    request_path.parent / request[side]["sources"][index],
                    run_path.parent / f"{side}-{index}{suffix}",
                    f"{side} netlist",
                )
                staged[side]["sources"][index] = used.name
            inputs[side].append({"path": display(source), "sha256": sha256_of(used)})
        liberty = request[side].get("liberty")
        if liberty is None or from_pdk(liberty):
            continue
        path_liberty = True
        source = request_path.parent / liberty
        if staging:
            used = stage_input(source, run_path.parent / f"{side}-liberty.lib", f"{side} liberty")
            staged[side]["liberty"] = used.name
        elif source.is_file():
            used = source
        else:
            raise EquivRunError(f"cannot read {side} liberty {source}: no such file")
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
    return Prepared(request_path, run_path, inputs, path_liberty)


def klt_equiv(klt: str, request_path: Path, env: dict) -> tuple[dict | None, int, str]:
    """(envelope or None, exit code, klt's error text) for one `klt equiv` run."""
    done = run_klt(klt, ["equiv", str(request_path), "--format", "json"], env)
    try:
        envelope = json.loads(done.stdout)
    except json.JSONDecodeError:
        envelope = None
    if not isinstance(envelope, dict) or "status" not in envelope:
        return None, done.returncode, klt_error_message(done.stderr) or "no output"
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
    }


def keep_logs(envelope: dict, out_dir: Path, prefix: str) -> list[str]:
    """Copy the run's Yosys logs and cut-point blacklist beside its envelope.

    klt writes them to one `.klt/equiv/` per request directory, so the next
    request run from the same directory overwrites them. The proof tally in
    the summary is read from the stage-1 log; keeping the log is what lets a
    reader check it.
    """
    kept: list[str] = []
    artifacts = envelope.get("artifacts") or {}
    for key in ("log_path", "stage2_log_path", "stage1_blacklist_path"):
        source = artifacts.get(key)
        if source and Path(source).is_file():
            target = out_dir / f"{prefix}-{Path(source).name}"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            kept.append(target.name)
    return kept


def write_json(path: Path, doc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def build_mutant(
    request: dict, prepared: Prepared, cells: tuple[str, str]
) -> tuple[Path, dict]:
    """Stage the negative control: a one-cell mutant of the gate netlist and
    the request that names it. Returns (mutant request path, summary block).

    The request is the committed one with `gate.sources` pointed at the
    mutant and every other path made absolute, since it runs from a scratch
    directory. The gate netlist itself is only read.
    """
    mutate_from, mutate_to = cells
    request_path = prepared.run_path
    pattern = re.compile(r"(?<![\w$])" + re.escape(mutate_from) + r"\s+([^\s(]+)")
    request_dir = request_path.parent
    gate_sources = side_sources(request, request_dir, "gate")
    for index, source in enumerate(gate_sources):
        text = source.read_text(encoding="utf-8")
        site = pattern.search(text)
        if site:
            break
    else:
        raise EquivRunError(
            f"{display(prepared.source)}: no {mutate_from} instance in the gate netlist "
            "to mutate, so no negative control can be built"
        )
    stage_dir = request_dir / ".klt" / "negative-control" / request_path.stem
    stage_dir.mkdir(parents=True, exist_ok=True)
    mutant = stage_dir / source.name
    mutant.write_text(
        text[: site.start()] + mutate_to + text[site.start() + len(mutate_from) :],
        encoding="utf-8",
    )
    gate_sources[index] = mutant

    mutant_request = copy.deepcopy(request)
    mutant_request["gold"]["sources"] = [
        str(p) for p in side_sources(request, request_dir, "gold")
    ]
    mutant_request["gate"]["sources"] = [str(p) for p in gate_sources]
    for side in ("gold", "gate"):
        if mutant_request[side].get("liberty") is not None:
            mutant_request[side]["liberty"] = str(request_dir / mutant_request[side]["liberty"])
    mutant_request_path = stage_dir / "request.json"
    write_json(mutant_request_path, mutant_request)
    return mutant_request_path, {
        "mutation": {
            "instance": site.group(1),
            "line": text.count("\n", 0, site.start()) + 1,
            "from": mutate_from,
            "to": mutate_to,
        },
        # The caller's netlist, which `source` may be a staged copy of.
        "mutated_source": prepared.inputs["gate"][index]["path"],
        "mutant_sha256": sha256_of(mutant),
    }


def run_negative_control(
    klt: str, request: dict, prepared: Prepared, env: dict, out_dir: Path, label: str,
    cells: tuple[str, str],
) -> tuple[dict, str | None]:
    """Run the one-cell mutant. Returns (summary block, failure or None)."""
    mutant_request_path, block = build_mutant(request, prepared, cells)
    envelope, exit_code, error = klt_equiv(klt, mutant_request_path, env)
    block["exit_code"] = exit_code
    if envelope is None:
        block["status"] = None
        return block, f"negative control: `klt equiv` gave no verdict (exit {exit_code}): {error}"
    envelope_path = out_dir / f"{label}-negative-control-envelope.json"
    write_json(envelope_path, envelope)
    block.update(describe(envelope))
    block["envelope"] = envelope_path.name
    block["logs"] = keep_logs(envelope, out_dir, f"{label}-negative-control")
    if envelope["status"] == "equivalent":
        return block, "negative control: the one-cell mutant was reported equivalent"
    timeouts = sorted(TIMEOUT_CODES.intersection(block["diagnostics"]))
    if timeouts:
        return block, (
            f"negative control: ended {envelope['status']} on a timeout "
            f"({', '.join(timeouts)}), which says nothing about the mutant -- raise `timeout_s`"
        )
    if envelope["status"] == "inconclusive":
        tally = block["equiv_cells"]
        if not tally or not tally["unproven"]:
            found = "a `$equiv` tally with 0 cells unproven" if tally else "no `$equiv` tally"
            return block, (
                f"negative control: ended inconclusive with {found}, which does not show "
                "that the engine examined the mutant"
            )
    return block, None


def run_request(
    klt: str, prepared: Prepared, env: dict, out_dir: Path, control: tuple[str, str] | None
) -> tuple[dict, list[str]]:
    """Run one request (and its control, given the cell pair to swap).
    Returns (summary, failures)."""
    request_path = prepared.run_path
    request = load_request(request_path)
    label = prepared.source.stem.removeprefix("request-")
    run: dict = {
        "request": display(prepared.source),
        "request_sha256": sha256_of(prepared.source),
        **prepared.inputs,
    }
    failures: list[str] = []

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
    envelope_path = out_dir / f"{label}-envelope.json"
    write_json(envelope_path, envelope)
    run.update(describe(envelope))
    run["envelope"] = envelope_path.name
    run["logs"] = keep_logs(envelope, out_dir, label)
    run["yosys_binary"] = envelope.get("yosys_binary")
    if envelope["status"] != "equivalent":
        failures.append(
            f"status is {envelope['status']!r}, not 'equivalent' "
            f"(diagnostics: {', '.join(run['diagnostics']) or 'none'})"
        )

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
        try:
            run["negative_control"], failure = run_negative_control(
                klt, request, prepared, env, out_dir, label, control
            )
        except EquivRunError as exc:
            run["negative_control"], failure = None, f"negative control: {exc}"
        if failure:
            failures.append(failure)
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
        pins["klt"] = parse_pin_file(
            (REPO_ROOT / KLT_PIN_REL).read_text(encoding="utf-8"), KLT_PIN_REL, "KLT_VERSION"
        )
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
        help="also run each request against a one-cell mutant of its gate netlist "
        "and require a verdict other than `equivalent`",
    )
    parser.add_argument(
        "--mutate-cells", nargs=2, metavar=("FROM", "TO"),
        help="with --negative-control: the cell type swapped in the gate netlist and "
        f"its replacement (default: {MUTATE_FROM} {MUTATE_TO})",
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
        requests = [p.resolve() for p in args.request or sorted(HERE.glob("request-*.json"))]
        if not requests:
            raise EquivRunError(f"no request-*.json found in {display(HERE)}")
        klt = resolve_klt(preferred=Path(REPO_ROOT) / ".venv" / "bin" / "klt")
        if klt is None:
            raise EquivRunError("no 'klt' found -- set $KLT, or run ./scripts/setup-env.sh first")
        env = dict(os.environ)
        if os.sep in klt:
            env["PATH"] = os.pathsep.join([str(Path(klt).parent), env.get("PATH", "")])
        version = run_klt(klt, ["--version"], env)
        klt_version = version.stdout.strip().removeprefix("klt ").strip()
        loaded = {path: load_request(path) for path in requests}
        libs_ref, pdk_version = None, None
        if any(
            from_pdk(request[side].get("liberty"))
            for request in loaded.values()
            for side in ("gold", "gate")
        ):
            libs_ref, pdk_version = resolve_pdk(klt, env, args.pdk)
        work_dir = None if args.work_dir is None else args.work_dir.resolve()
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
    for item in prepared:
        try:
            run, failures = run_request(
                klt, item, env, out_dir, mutate_cells if args.negative_control else None
            )
        except EquivRunError as exc:
            print(f"FATAL: {exc}", file=sys.stderr)
            return 1
        runs.append(run)
        cells = run.get("equiv_cells")
        tally = f", {cells['proven']}/{cells['total']} $equiv cells proven" if cells else ""
        print(f"{'FAIL' if failures else 'PASS'} {run['request']}: {run['status']}{tally}")
        control = run.get("negative_control")
        if control:
            site = control["mutation"]
            print(
                f"     negative control ({site['instance']}: {site['from']} -> {site['to']}): "
                f"{control['status']} [{', '.join(control.get('diagnostics') or []) or 'no diagnostics'}]"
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
        "schema_version": 1,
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
