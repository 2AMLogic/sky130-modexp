#!/usr/bin/env python3
"""Self-test for `verification/equiv/run_equiv.py`, the `klt equiv` runner.

The runner decides whether a formal-equivalence run counts as evidence, so
each way it could report a pass it has not earned gets an executable
negative case here. Nothing is proven in this file: a stub `klt`, reached
through `$KLT` (the documented pin-check recipe, `docs/environment.md`'s
`KLT` row), answers `--version`, `pdk find`, `equiv <request>`,
`equiv <request> --check <envelope>` and `synthesize <request>` with the
status each case asks for, and hard-errors on any other argv. No real `klt` or Yosys is invoked.

The stub also refuses a request whose liberty is a symbolic link. That pins
the staging rule: the pinned Yosys is a WASI build that cannot open a link
with an absolute target, so the runner copies the PDK liberty beside the
request instead of linking it.

Cases:

1.  a request the stub proves `equivalent` -> exit 0, `RESULT: PASS`, the
    envelope, its proof log and a summary carrying the hashes of both
    netlists and the staged liberty, and a `--check` of that envelope (the
    fixture stands in for the committed layout: its request sits beside the
    runner, so it is run in place);
2.  the request ends `inconclusive` -> exit 1;
3.  the envelope's `--check` reports `drifted` -> exit 1;
4.  `klt equiv` exits without a verdict -> exit 1, klt's message on stderr;
5.  `--negative-control`, mutant ends `inconclusive` -> exit 0; the mutant
    differs from the gate netlist in exactly one cell type and the gate
    netlist itself is untouched;
6.  `--negative-control`, mutant ends `counterexample` -> exit 0;
7.  `--negative-control`, mutant is reported `equivalent` -> exit 1;
8.  `--negative-control`, mutant ends `inconclusive` on a timeout -> exit 1
    (a timeout says nothing about the mutant); likewise with no `$equiv`
    tally -- klt's, which is none for a stage 1 that did not complete,
    whatever its log says -- or one with 0 cells unproven (the engine is
    not known to have examined the mutant);
9.  `--negative-control`, mutant run exits without a verdict -> exit 1;
10. `--negative-control` on a gate netlist with no cell to mutate -> exit 1;
11. a request whose liberty is not a string, or is a path naming no file ->
    exit 1 before any `klt equiv` call, naming it;
12. the PDK has no such liberty -> exit 1 before any `klt equiv` call;
13. `--require-pins` against the off-pin stub -> exit 1; without the flag
    the run passes and the summary says it was off-pin (checked on case 1's
    default run);
14. `$KLT` names no executable -> exit 1 with a `FATAL:` line, no traceback;
15. `klt pdk find` resolves no PDK (exit 1, klt's error document on stderr)
    -> exit 1 with one `FATAL:` line carrying klt's message, unwrapped, and
    the `setup-env.sh` hint, before any `klt equiv` call;
16. `klt pdk find` exits non-zero with a report on stdout -> exit 1 before
    any `klt equiv` call: the query is judged by the shared
    `_repo_utils.run_klt_pdk_find()` (issue #764), where an exit status
    that says the query failed is never read as a resolved PDK. The runner
    used to ignore the exit status and stage liberties from that report;
17. a caller's request whose netlists and path liberty lie outside its
    directory, with PDK resolution failing if called -> exit 0, run from
    regular copies under `.klt/staged/`, the negative control included; the
    summary names the caller's files and hashes, no PDK, and is off-pin
    (so `--require-pins` fails it); the caller's directory is not written;
18. a request beside the runner with a symlinked netlist is staged too;
19. a caller's netlist or liberty that cannot be read -> exit 1, `FATAL:`
    naming it, before any `klt equiv` call;
20. `--pdk` names the PDK to resolve and is what the summary reports; a PDK
    other than the pinned one is off-pin;
21. `--mutate-cells` swaps the given pair; a cell the netlist does not
    instantiate fails the run; without `--negative-control`, or with one
    cell twice, the run is refused;
22. two requests in one run with `--negative-control` -> each gets its own
    control;
23. `--work-dir` and `--out` outside the fixture tree, with
    `--negative-control`: for a request beside the runner and for a caller's
    request -> exit 0, nothing in the tree created or modified, the summary
    naming the source files;
24. two requests sharing a file stem under one `--work-dir` get their own
    staged copies and mutants;
25. a liberty name with a trailing newline is a path, not the PDK's name;
26. a klt pin file with CRLF line endings is rejected and off-pin.

Requests with an FSM map (`fsm_encoding`), and a request's checks file:

27. a mapped request the stub proves `equivalent`, its reset check `proven`
    -> exit 0; the fallback liberty is staged, the map is written beside the
    request from one `klt synthesize` of a scratch request, the summary
    carries the map's hash, the reset check and its assert coverage, the
    map, reset script and log are kept, and every `klt` call gets the
    runner's temp directory. A synthesis request rewritten or deleted
    while `klt synthesize` runs -> exit 0 all the same, and the summary
    carries the digest of the bytes the map was generated from;
28. the map is generated on every run: one already beside the request is
    replaced, not read. A failed synthesis, or a synthesis request of
    another source, top or parameters -> exit 1 with nothing proved; a map
    with no `fsm_encoding_from`, or not named as a bare `synth-<name>.enc`
    -> `FATAL:` before any `klt` proof;
29. the reset log imports fewer or more distinct asserts than there are
    paired signals that are not input ports -> exit 1; so does a run whose
    reset artifacts are missing, and an `equivalent` verdict whose reset
    check is not `proven`;
30. named controls on the gold source, the map and the reset check -> exit 0;
    each runs from its own scratch directory against one edited input, the
    cell swap is not run, and a named control reported `equivalent` fails;
31. a `reset_check_failed` control passes only with every cell proven, the
    reset check `failed` and `fsm_reset_mismatch`: cells unproven, a verdict
    of `equivalent`, a reset check that did not run, proved or was
    inconclusive, another diagnostic, a timeout and a missing tally each
    -> exit 1;
32. a control whose text occurs twice or never -> exit 1, and it is not run;
33. a malformed checks file -> one `FATAL:` line before any `klt equiv` call;
34. a named control on a request with no map edits the gate netlist;
35. a caller's mapped request under `--work-dir`: the generated map and the
    fallback liberty are regular files beside the staged request, the tree
    is untouched, and the summary names the caller's files; with no PDK
    installed, and with `$PDK` naming another, synthesis maps to the caller's
    liberty.

One Yosys, one directory per run, and the verdicts klt defines:

36. `$KLT_YOSYS_BINARY` names one Yosys and `$PATH` holds another, which is
    where `klt equiv` and `klt synthesize` part ways: both run the named one.
    With that one pinned `--require-pins` passes; with the other way round it
    fails. A map whose reported Yosys is not the proof's -> exit 1. A
    variable naming no runnable file, or a request with its own
    `yosys_binary` -> `FATAL:` before any `klt` proof;
37. synthesis is given the gate side's liberty whatever `$PDK` and `--pdk`
    say; a gate side with no liberty -> exit 1 with nothing proved;
38. a request named like another request's control, and two requests that
    share a name in separate directories: each run keeps its own evidence,
    and a request given twice is run once;
39. a status klt does not define, or one with another status's exit code ->
    exit 1, for a request and for a control.

Usage: python3 verification/test_run_equiv.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR / "equiv"))

import run_equiv  # noqa: E402
from _check import capture_main, check, failures, read_run_summary, read_stub_calls  # noqa: E402
from _check import expected_sha256 as _sha  # noqa: E402
from _exec_stub import write_executable  # noqa: E402

# `STUB_LIBS_REF` alone says whether a PDK is installed: the directory
# `pdk find` reports, or empty for none. With none the query prints nothing
# on stdout and exits 1, its stderr being `STUB_PDK_FIND_STDERR` or, with
# that empty too, a line saying the lookup was made. With a directory,
# `STUB_PDK_FIND_STDERR` and `STUB_PDK_FIND_EXIT` are what klt adds beside the
# report. `Fixture.run()` sets these and every other `STUB_*` reply on every
# call and the stub reads each without a default, so none comes from the shell.
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, shutil, subprocess, sys
from pathlib import Path

def yosys_version(binary):
    return subprocess.run([binary, "-V"], capture_output=True, text=True).stdout.strip().removeprefix("Yosys ")

argv = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\n")
with open(os.environ["STUB_LOG"] + ".tmpdir", "a", encoding="utf-8") as log:
    log.write(json.dumps(os.environ.get("TMPDIR")) + "\n")

if argv == ["--version"]:
    print("klt 9.9-stub")
    sys.exit(0)

if argv == ["pdk", "find", "--pdk", os.environ["STUB_PDK"], "--format", "json"]:
    libs_ref = os.environ["STUB_LIBS_REF"]
    if not libs_ref:
        sys.exit(os.environ["STUB_PDK_FIND_STDERR"] or "stub klt: PDK resolution was called")
    print(json.dumps({"assets": {"libs_ref": libs_ref}, "version": "stub-pdk 1"}))
    sys.stderr.write(os.environ["STUB_PDK_FIND_STDERR"])
    sys.exit(int(os.environ["STUB_PDK_FIND_EXIT"]))

if (len(argv) == 6 and argv[0] == "equiv" and argv[2] == "--check"
        and argv[4:] == ["--format", "json"]):
    status = os.environ["STUB_CHECK"]
    print(json.dumps({"schema_version": 1, "mode": "check", "status": status, "checks": []}))
    sys.exit(0 if status == "match" else 3)

if (len(argv) == 8 and argv[0] == "synthesize" and argv[2] == "--pdk"
        and argv[4] == "--pdk-root" and argv[6:] == ["--format", "json"]):
    request_path = Path(argv[1])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    # As klt reads a descriptor-declared PDK root.
    root = Path(argv[5])
    descriptor = json.loads((root / "klt-pdk.json").read_text(encoding="utf-8"))
    corners = descriptor["liberty"][request["pdk"]["cell_library"]]
    liberty = root / corners[request["pdk"].get("corner") or next(iter(corners))]
    if descriptor["variant"] != argv[3] or liberty.is_symlink() or not liberty.is_file():
        sys.exit(f"stub klt: {root} declares no regular liberty file for {argv[3]}")
    # `klt synthesize` runs the `yosys` on $PATH, whatever $KLT_YOSYS_BINARY says.
    version = yosys_version("yosys")
    with open(os.environ["STUB_LOG"] + ".synth", "a", encoding="utf-8") as log:
        log.write(json.dumps({"yosys": version, "liberty": liberty.read_text()}) + "\n")
    if os.environ["STUB_SYNTH"] == "error":
        print(json.dumps({"schema_version": 1,
                          "error": {"command": "synthesize", "message": "stub: synth exploded"}}),
              file=sys.stderr)
        sys.exit(1)
    for source in request["sources"]:
        if not Path(source).is_absolute() or not Path(source).is_file():
            sys.exit(f"stub klt: synthesis source {source} is not an absolute regular file")
    run_dir = request_path.parent / ".klt" / "synthesize" / "run-stub"
    run_dir.mkdir(parents=True)
    (run_dir / f"{request['hdl_toplevel']}_fsm.enc").write_text(
        os.environ["STUB_FSM_MAP"], encoding="utf-8")
    # As klt reports a run directory its repository ignores.
    print(json.dumps({"schema_version": 1, "status": "ok", "run_id": "run-stub",
                      "engine_version": os.environ["STUB_SYNTH_VERSION"] or version,
                      "fsm_encoding_path": {"path": None, "scope": "external"}}))
    sys.exit(0)

if len(argv) == 4 and argv[0] == "equiv" and argv[2:] == ["--format", "json"]:
    request_path = Path(argv[1])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    # Where the runner writes a control's request; a directory further up
    # that happens to carry the name says nothing.
    mutant = request_path.match(".klt/negative-control/*/*/request.json")
    # A named control's own outcome, keyed by the directory it is staged in.
    override = json.loads(os.environ["STUB_CONTROLS"]).get(
        request_path.parent.name, {}) if mutant else {}
    status = override.get("status") or os.environ[
        "STUB_MUTANT_STATUS" if mutant else "STUB_STATUS"]
    if status == "error":
        print(json.dumps({"schema_version": 1,
                          "error": {"command": "equiv", "message": "stub: yosys exploded"}}),
              file=sys.stderr)
        sys.exit(1)
    named = [request[side][key] for side in ("gold", "gate")
             for key in ("liberty", "liberty_fallback") if request[side].get(key)]
    mapped = request.get("fsm_encoding")
    for name in named + ([mapped] if mapped else []):
        read = request_path.parent / name
        if read.is_symlink() or not read.is_file():
            sys.exit(f"stub klt: liberty or map {read} is not a regular file")
    out = request_path.parent / ".klt" / "equiv"
    out.mkdir(parents=True, exist_ok=True)
    unproven = override.get("unproven", 0 if status == "equivalent" else 2)
    tally = os.environ["STUB_MUTANT_TALLY"] if mutant else ""
    if tally == "proven":
        unproven = 0
    log_path = out / "equiv_seq_stage1.log"
    # Three pairs, as `equiv_make` logs them: an input port and two registers.
    pairs = "".join(
        f"Presumably equivalent wires: {n}_gold (\\{n}_gold), {n}_gate (\\{n}_gate) -> {n}\n"
        for n in ("clk", "state", "done")) if mapped else ""
    log_path.write_text(
        "stub: stopped early\n" if tally == "none" else
        pairs + "Found 7 $equiv cells in equiv:\n"
        f"  Of those cells {7 - unproven} are proven and {unproven} are unproven.\n",
        encoding="utf-8",
    )
    artifacts = {"log_path": str(log_path)}
    reset_check = None
    reset = override.get("reset") if mutant else os.environ["STUB_RESET"]
    if mapped and reset and (mutant or status == "equivalent"):
        reset_check = {"status": reset, "signals": ["state"], "resets": {"rst_n": "0"},
                       "reason": None if reset == "proven" else "stub", "elapsed_s": 0.1}
        if os.environ["STUB_RESET_ARTIFACTS"] == "yes":
            asserts = int(os.environ["STUB_RESET_ASSERTS"])
            # klt imports each assert once per time step: two steps here.
            (out / "equiv_seq_reset.log").write_text("".join(
                f"Import proof for assert: $auto$Eqx${n} when 1'1.\n"
                for _ in range(2) for n in range(asserts)), encoding="utf-8")
            (out / "equiv_seq_reset.ys").write_text("sat -seq 5\n", encoding="utf-8")
            (out / "equiv_seq_reset_design.json").write_text(json.dumps({"modules": {
                "equiv_reset": {
                    "ports": {"clk": {"direction": "input"}, "done": {"direction": "output"}},
                    "cells": {"a": {"type": "$assert"}, "b": {"type": "$assert"}}},
                "klt_fsm_map": {"ports": {"klt_state": {"direction": "input"}}, "cells": {}},
            }}), encoding="utf-8")
            artifacts.update(
                reset_log_path=str(out / "equiv_seq_reset.log"),
                reset_script_path=str(out / "equiv_seq_reset.ys"),
                reset_design_path=str(out / "equiv_seq_reset_design.json"))
    codes = override.get("diagnostics") or os.environ[
        "STUB_MUTANT_DIAGNOSTICS" if mutant else "STUB_DIAGNOSTICS"]
    # `klt equiv` prefers $KLT_YOSYS_BINARY to the `yosys` on $PATH.
    yosys = shutil.which(os.environ.get("KLT_YOSYS_BINARY") or "yosys")
    envelope = {
        "schema_version": 1, "engine": request.get("engine"),
        "engine_version": yosys_version(yosys), "yosys_binary": yosys, "status": status,
        "induction_depth": request.get("induction_depth"), "elapsed_s": 0.1,
        "diagnostics": [{"severity": "warning", "code": c, "message": c}
                        for c in codes.split(",") if c],
        "artifacts": artifacts,
        # As klt reports it: the stage-1 tally, `null` when stage 1 did not
        # complete, whatever its log holds.
        "coverage": {"equiv_cells": None if tally in ("none", "log-only") else {
            "total": 7, "proven": 7 - unproven, "unproven": unproven}},
        "provenance": {"klt_version": "9.9-stub",
                       "input": {"content_hash": "sha256:stub", "role": "source"}},
    }
    if mapped:
        envelope["reset_check"] = reset_check
    print(json.dumps(envelope))
    # Exit 1 for a status klt does not define, unless the case asks for another.
    code = os.environ["STUB_MUTANT_EXIT" if mutant else "STUB_EXIT"]
    sys.exit(int(code) if code else
             {"equivalent": 0, "counterexample": 3, "inconclusive": 4}.get(status, 1))

sys.exit(f"stub klt: unexpected argv {argv}")
'''

GOLD = """module t (a, b, y);
 input a;
 input b;
 output y;
 wire n1;
 sky130_fd_sc_hd__nand2_1 _1_ (.A(a),
    .B(b),
    .Y(n1));
 sky130_fd_sc_hd__nand2_1 _2_ (.A(n1),
    .B(b),
    .Y(y));
endmodule
"""
GATE = GOLD.replace("wire n1;", "wire n1;\n wire unused;")
GATE_NO_NAND = GATE.replace("sky130_fd_sc_hd__nand2_1", "sky130_fd_sc_hd__and2_1")
LIBERTY_BYTES = b"library (fakelib__tt) { }\n"
SYNTH_PDK = {"cell_library": "fakelib", "corner": "tt"}
MAP = ".fsm t state\n.map 0 -1\n.map 1 1-\n"
MAP_SWAPPED = ".fsm t state\n.map 0 1-\n.map 1 -1\n"
GOLD_EDIT = {"name": "gold-edit", "edit": "gold", "find": ".Y(y));", "replace": ".Y(n1));"}
MAP_EDIT = {"name": "map-edit", "edit": "fsm_encoding",
            "find": ".map 0 -1\n.map 1 1-", "replace": ".map 0 1-\n.map 1 -1"}
RESET_X = {"name": "reset-x", "edit": "gold", "find": ".A(a),", "replace": ".A(b),",
           "expect": "reset_check_failed"}
# What the stub answers for `RESET_X` when the control behaves: every cell
# proven, then the reset check fails on a mismatch.
RESET_X_FAILS = {"status": "inconclusive", "unproven": 0, "reset": "failed",
                 "diagnostics": "fsm_reset_mismatch"}


def _text_sha(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


class Fixture:
    """One throwaway request directory, fake PDK and stub `klt`."""

    def __init__(self, root: Path, *, liberty: str = "pdk-fakelib__tt.lib",
                 gate_text: str = GATE, pdk_has_liberty: bool = True) -> None:
        self.root = root
        self.libs_ref = root / "pdk" / "libs.ref"
        lib_dir = self.libs_ref / "fakelib" / "lib"
        lib_dir.mkdir(parents=True)
        if pdk_has_liberty:
            (lib_dir / "fakelib__tt.lib").write_bytes(LIBERTY_BYTES)
        self.req_dir = root / "equiv"
        self.req_dir.mkdir()
        self.gold = self.req_dir / "gold.v"
        self.gate = self.req_dir / "gate.v"
        self.gold.write_text(GOLD, encoding="utf-8")
        self.gate.write_text(gate_text, encoding="utf-8")
        self.request = self.req_dir / "request-fixture.json"
        self.request.write_text(
            json.dumps(
                {
                    "engine": "yosys-sequential",
                    "induction_depth": 4,
                    "timeout_s": 5,
                    "gold": {"top": "t", "sources": ["gold.v"], "liberty": liberty},
                    "gate": {"top": "t", "sources": ["gate.v"], "liberty": liberty},
                }
            ),
            encoding="utf-8",
        )
        self.out = root / "out"
        self.log = root / "stub.log"
        self.log.write_text("", encoding="utf-8")
        # The `$TMPDIR` of each stub call, one JSON string per line (`null`: unset), in call order.
        self.tmpdir_log = root / "stub.log.tmpdir"
        self.tmpdir_log.write_text("", encoding="utf-8")
        # What each stub `synthesize` ran and read, one JSON object per line.
        self.synth_log = root / "stub.log.synth"
        self.synth_log.write_text("", encoding="utf-8")
        self.stub = write_executable(root / "bin" / "klt", STUB_KLT)
        # Beside klt, as `setup-env.sh` links it.
        write_executable(root / "bin" / "yosys", "#!/bin/sh\necho 'Yosys beside-klt'\n")
        # Written by the runner, from what the stub's `synthesize` answers.
        self.map = self.req_dir / "synth-t_fsm.enc"
        self.checks = self.req_dir / "checks-fixture.json"
        self.synthesis = self.req_dir / "synthesize.json"

    def make_mapped(self, controls: list | None = None, *, synthesis: bool = True,
                    **checks: object) -> None:
        """Turn the request into one with an FSM map: RTL against a netlist,
        with the liberty read as a fallback on the gate side only."""
        document = json.loads(self.request.read_text(encoding="utf-8"))
        liberty = document["gold"].pop("liberty")
        document["gate"]["liberty_fallback"] = document["gate"].pop("liberty", liberty)
        document["fsm_encoding"] = self.map.name
        self.request.write_text(json.dumps(document), encoding="utf-8")
        self.synthesis.write_text(
            json.dumps({"sources": ["gold.v"], "hdl_toplevel": "t", "pdk": SYNTH_PDK}),
            encoding="utf-8")
        if synthesis:
            checks = {"fsm_encoding_from": "synthesize.json", **checks}
        if controls is not None:
            checks = {**checks, "controls": controls}
        self.checks.write_text(json.dumps(checks), encoding="utf-8")

    def run(self, *flags: str, request: Path | None = None,
            klt: str | None = None, **stub_env: str) -> tuple[int, str, str]:
        """Drive `run_equiv.main()` in-process; return (exit code, stdout, stderr).

        The stub's three logs are emptied first, so what a case reads after a
        run is that run's calls and no earlier one's. They are truncated in
        place: creating or unlinking one here would move the root's timestamp,
        which `_tree()` compares.
        """
        for log in (self.log, self.tmpdir_log, self.synth_log):
            os.truncate(log, 0)
        stub_overrides = {
            "KLT": klt or str(self.stub),
            "KLT_YOSYS_BINARY": "",
            "STUB_LOG": str(self.log),
            "STUB_PDK": "sky130A",
            "STUB_LIBS_REF": str(self.libs_ref),
            "STUB_PDK_FIND_STDERR": "",
            "STUB_PDK_FIND_EXIT": "0",
            "STUB_FSM_MAP": MAP,
            "STUB_SYNTH": "",
            "STUB_SYNTH_VERSION": "",
            "STUB_STATUS": "equivalent",
            "STUB_EXIT": "",
            "STUB_DIAGNOSTICS": "",
            "STUB_CHECK": "match",
            "STUB_RESET": "proven",
            "STUB_RESET_ARTIFACTS": "yes",
            "STUB_RESET_ASSERTS": "2",
            # A requested control ends `inconclusive`. The case's own value comes
            # before this one, and a control's reply in `STUB_CONTROLS` before both.
            "STUB_MUTANT_STATUS":
                "inconclusive" if "--negative-control" in flags else "equivalent",
            "STUB_MUTANT_EXIT": "",
            "STUB_MUTANT_DIAGNOSTICS": "",
            "STUB_MUTANT_TALLY": "",
            "STUB_CONTROLS": "{}",
            **stub_env,
        }
        argv = ["--request", str(request or self.request), "--out", str(self.out), *flags]
        with mock.patch.dict(os.environ, stub_overrides), mock.patch.multiple(
            run_equiv, HERE=self.req_dir, INPUT_ROOT=self.root
        ):
            return capture_main(run_equiv.main, argv)


    def synthesized(self) -> list[dict]:
        """What each `klt synthesize` of the last run ran and read, in call order."""
        return [json.loads(line)
                for line in self.synth_log.read_text(encoding="utf-8").splitlines()]


def equiv_runs(calls: list[list[str]]) -> list[list[str]]:
    """The proof runs among `calls`: every `klt equiv` that is not a `--check`."""
    return [c for c in calls if c[:1] == ["equiv"] and "--check" not in c]


def case_crlf_klt_pin() -> None:
    with tempfile.TemporaryDirectory(prefix="run-equiv-pin-test-") as tmp:
        pin = Path(tmp) / run_equiv.KLT_PIN_REL
        pin.parent.mkdir(parents=True)
        pin.write_bytes(b'KLT_VERSION="9.9"\r\n')
        with mock.patch.object(run_equiv, "REPO_ROOT", Path(tmp)):
            entry = run_equiv.compare_pins("9.9", {"wasm_sha256": None}, "")["klt"]
    check("26 CRLF klt pin: rejected and off-pin",
          entry["pinned"] is None and entry["match"] is False, repr(entry))


def case(name: str, body, **fixture_kwargs) -> None:
    with tempfile.TemporaryDirectory(prefix="run-equiv-test-") as tmp:
        try:
            # Resolved: the runner resolves its paths, and $TMPDIR may be a symlink.
            body(Fixture(Path(tmp).resolve(), **fixture_kwargs))
        except Exception:
            check(f"{name}: no exception", False, traceback.format_exc(limit=3))


def case_equivalent(fx: Fixture) -> None:
    rc, out, err = fx.run()
    check("1 equivalent: exit 0", rc == 0, f"rc={rc} err={err!r}")
    check("1 equivalent: RESULT: PASS", "RESULT: PASS" in out, out)
    staged = fx.req_dir / "pdk-fakelib__tt.lib"
    check("1 equivalent: liberty staged as a regular file with the PDK's bytes",
          staged.is_file() and not staged.is_symlink() and staged.read_bytes() == LIBERTY_BYTES)
    calls = read_stub_calls(fx.log)
    runs = equiv_runs(calls)
    check("1 equivalent: one `klt equiv <request> --format json` call",
          runs == [["equiv", str(fx.request), "--format", "json"]], repr(runs))
    envelope = fx.out / "fixture" / "envelope.json"
    check("1 equivalent: envelope written", envelope.is_file())
    check("1 equivalent: envelope re-checked against the request",
          ["equiv", str(fx.request), "--check", str(envelope), "--format", "json"] in calls,
          repr(calls))
    summary = read_run_summary(fx.out)
    check("13 without --require-pins: passes and records off-pin",
          rc == 0 and summary["on_pins"] is False
          and summary["pins"]["klt"]["observed"] == "9.9-stub", f"rc={rc} {summary.get('pins')}")
    run = summary["runs"][0]
    check("1 equivalent: summary status and engine",
          (run["status"], run["engine"], run["exit_code"]) == ("equivalent", "yosys-sequential", 0),
          repr(run))
    check("1 equivalent: summary carries both netlist hashes",
          [g["sha256"] for g in run["gold"]] == [_sha(fx.gold)]
          and [g["sha256"] for g in run["gate"]] == [_sha(fx.gate)], repr(run))
    check("1 equivalent: summary carries the liberty hash",
          [lib["sha256"] for lib in run["liberty"]] == [_sha(staged)], repr(run["liberty"]))
    check("1 equivalent: summary carries the proof tally",
          run["equiv_cells"] == {"total": 7, "proven": 7, "unproven": 0}, repr(run))
    check("1 equivalent: the proof log is kept beside the envelope",
          run["logs"] == ["fixture/equiv_seq_stage1.log"]
          and "Of those cells 7 are proven" in
          (fx.out / "fixture" / "equiv_seq_stage1.log").read_text(encoding="utf-8"), repr(run))
    check("1 equivalent: summary carries the envelope's input hash and check",
          (run["input_content_hash"], run["check"]) == ("sha256:stub", "match"), repr(run))


def case_inconclusive(fx: Fixture) -> None:
    rc, out, _ = fx.run(STUB_STATUS="inconclusive", STUB_DIAGNOSTICS="unproven_by_induction")
    check("2 inconclusive request: exit 1", rc == 1, f"rc={rc}")
    check("2 inconclusive request: RESULT: FAIL", "RESULT: FAIL" in out, out)
    check("2 inconclusive request: status recorded",
          read_run_summary(fx.out)["runs"][0]["status"] == "inconclusive")


def case_check_drifted(fx: Fixture) -> None:
    rc, out, err = fx.run(STUB_CHECK="drifted")
    check("3 drifted --check: exit 1", rc == 1, f"rc={rc}")
    check("3 drifted --check: says so", "drifted" in err and "RESULT: FAIL" in out, err)


def case_klt_error(fx: Fixture) -> None:
    rc, out, err = fx.run(STUB_STATUS="error")
    check("4 no verdict: exit 1", rc == 1, f"rc={rc}")
    check("4 no verdict: klt's message surfaces", "stub: yosys exploded" in err, err)
    check("4 no verdict: RESULT: FAIL", "RESULT: FAIL" in out, out)


def case_control_inconclusive(fx: Fixture) -> None:
    gate_before = fx.gate.read_bytes()
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_DIAGNOSTICS="unproven_by_induction")
    check("5 control inconclusive: exit 0", rc == 0, f"rc={rc} err={err!r}")
    check("5 control inconclusive: gate netlist untouched", fx.gate.read_bytes() == gate_before)
    control_path = (fx.req_dir / ".klt" / "negative-control" / fx.request.stem
                    / "cell-swap" / "request.json")
    runs = equiv_runs(read_stub_calls(fx.log))
    check("5 control inconclusive: two equiv runs, the second on a mutant request",
          [Path(r[1]) for r in runs] == [fx.request, control_path], repr(runs))
    control = read_run_summary(fx.out)["runs"][0]["negative_controls"][0]
    check("5 control inconclusive: status, exit code and diagnostics recorded",
          (control["status"], control["exit_code"], control["diagnostics"])
          == ("inconclusive", 4, ["unproven_by_induction"]), repr(control))
    mutant_request = json.loads(control_path.read_text(encoding="utf-8"))
    mutant = Path(mutant_request["gate"]["sources"][0])
    check("5 control inconclusive: mutant staged under the request dir's .klt/",
          fx.req_dir / ".klt" in mutant.parents, str(mutant))
    want = GATE.replace("sky130_fd_sc_hd__nand2_1 _1_", "sky130_fd_sc_hd__nor2_1 _1_")
    check("5 control inconclusive: mutant is the gate netlist with one cell type changed",
          mutant.read_text(encoding="utf-8") == want)
    check("5 control inconclusive: mutation and mutant hash recorded",
          control["mutation"] == {"instance": "_1_", "line": 7,
                                  "from": "sky130_fd_sc_hd__nand2_1",
                                  "to": "sky130_fd_sc_hd__nor2_1"}
          and control["mutant_sha256"] == _sha(mutant), repr(control))
    check("5 control inconclusive: mutant request keeps gold, engine and depth",
          Path(mutant_request["gold"]["sources"][0]) == fx.gold
          and mutant_request["engine"] == "yosys-sequential"
          and mutant_request["induction_depth"] == 4, repr(mutant_request))
    check("5 control inconclusive: control envelope and its own proof log written",
          (fx.out / "fixture/controls/cell-swap/envelope.json").is_file()
          and control["logs"] == ["fixture/controls/cell-swap/equiv_seq_stage1.log"]
          and "are proven and 2 are unproven" in
          (fx.out / "fixture/controls/cell-swap/equiv_seq_stage1.log").read_text(encoding="utf-8"),
          repr(control))


def case_control_counterexample(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="counterexample")
    check("6 control counterexample: exit 0", rc == 0, f"rc={rc} err={err!r}")
    check("6 control counterexample: status recorded",
          read_run_summary(fx.out)["runs"][0]["negative_controls"][0]["status"] == "counterexample")


def case_control_missed(fx: Fixture) -> None:
    rc, out, err = fx.run("--negative-control", STUB_MUTANT_STATUS="equivalent")
    check("7 control missed: exit 1", rc == 1, f"rc={rc}")
    check("7 control missed: says the mutant was reported equivalent",
          "negative control" in err and "equivalent" in err and "RESULT: FAIL" in out, err)


def case_control_timeout(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_DIAGNOSTICS="process_timeout")
    check("8 control timeout: exit 1", rc == 1, f"rc={rc}")
    check("8 control timeout: names the timeout", "timeout" in err, err)


def case_control_unexamined(fx: Fixture) -> None:
    # `log-only`: the Yosys log shows a tally and klt reports none, as it does
    # for a stage 1 that did not complete. The tally is klt's to report.
    for tally, says in (("none", "no `$equiv` tally"), ("proven", "0 cells unproven"),
                        ("log-only", "no `$equiv` tally")):
        rc, out, err = fx.run("--negative-control", STUB_MUTANT_TALLY=tally)
        check(f"8 control tally {tally}: exit 1, says why",
              rc == 1 and says in err and "RESULT: FAIL" in out, f"rc={rc} {err!r}")


def case_control_no_verdict(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="error")
    check("9 control no verdict: exit 1", rc == 1, f"rc={rc}")
    check("9 control no verdict: klt's message surfaces", "stub: yosys exploded" in err, err)


def case_control_nothing_to_mutate(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control")
    check("10 nothing to mutate: exit 1", rc == 1, f"rc={rc}")
    check("10 nothing to mutate: names the missing cell",
          "sky130_fd_sc_hd__nand2_1" in err, err)
    runs = equiv_runs(read_stub_calls(fx.log))
    check("10 nothing to mutate: no mutant run", len(runs) == 1, repr(runs))


def case_bad_liberty_name(fx: Fixture) -> None:
    rc, _, err = fx.run()
    check("11 unusable liberty: exit 1", rc == 1, f"rc={rc}")
    check("11 unusable liberty: FATAL names the liberty, no traceback",
          "FATAL" in err and "liberty" in err and "Traceback" not in err, err)
    runs = equiv_runs(read_stub_calls(fx.log))
    check("11 unusable liberty: no klt equiv call",
          runs == [], repr(runs))


def _caller_request(fx: Fixture, gate: str = "../netlists/gate.v") -> Path:
    """A request in a caller's own directory, naming inputs elsewhere."""
    netlists, lib_dir, req_dir = (fx.root / n for n in ("netlists", "lib", "caller"))
    for path in (netlists, lib_dir, req_dir):
        path.mkdir()
    (netlists / "gold.v").write_text(GOLD, encoding="utf-8")
    (netlists / "gate.v").write_text(GATE, encoding="utf-8")
    (lib_dir / "mine.lib").write_bytes(LIBERTY_BYTES)
    liberty = "../lib/mine.lib"
    request = req_dir / "request-mine.json"
    request.write_text(json.dumps({
        "engine": "yosys-sequential",
        "gold": {"top": "t", "sources": [str(netlists / "gold.v")], "liberty": liberty},
        "gate": {"top": "t", "sources": [gate], "liberty": liberty},
    }), encoding="utf-8")
    return request


def case_caller_inputs(fx: Fixture) -> None:
    request = _caller_request(fx)
    rc, _, err = fx.run("--negative-control", request=request, STUB_LIBS_REF="")
    check("17 caller inputs, no PDK: exit 0", rc == 0, f"rc={rc} err={err!r}")
    calls = read_stub_calls(fx.log)
    check("17 caller inputs, no PDK: PDK resolution not called",
          not any(c[:2] == ["pdk", "find"] for c in calls), repr(calls))
    runs = equiv_runs(calls)
    staged_root = fx.req_dir / ".klt" / "staged"
    check("17 caller inputs: the run and the mutant use requests under .klt/staged/",
          len(runs) == 2 and all(staged_root in Path(r[1]).parents for r in runs), repr(runs))
    staged = json.loads(Path(runs[0][1]).read_text(encoding="utf-8"))
    stage_dir = Path(runs[0][1]).parent
    named = [staged[s]["sources"][0] for s in ("gold", "gate")] + [
        staged[s]["liberty"] for s in ("gold", "gate")]
    check("17 caller inputs: the staged request names only regular copies beside it",
          all(Path(n).name == n and (stage_dir / n).is_file()
              and not (stage_dir / n).is_symlink() for n in named), repr(named))
    check("17 caller inputs: the caller's directory is not written",
          sorted(p.name for p in request.parent.iterdir()) == [request.name])
    summary = read_run_summary(fx.out)
    run = summary["runs"][0]
    netlists, lib = fx.root / "netlists", fx.root / "lib" / "mine.lib"
    check("17 caller inputs: summary names the caller's request and netlists",
          run["request"] == str(request) and run["gold"] == [
              {"path": str(netlists / "gold.v"), "sha256": _sha(netlists / "gold.v")}]
          and run["gate"] == [
              {"path": str(netlists / "gate.v"), "sha256": _sha(netlists / "gate.v")}],
          repr(run))
    check("17 caller inputs: summary carries the liberty's path and sha256",
          run["liberty"] == [{"path": str(request.parent / "../lib/mine.lib"),
                              "sha256": _sha(lib)}], repr(run["liberty"]))
    check("17 caller inputs: no PDK reported, and off-pin for it",
          summary["toolchain"]["pdk"] is None and summary["on_pins"] is False
          and summary["pins"]["pdk"]["match"] is False
          and summary["pins"]["pdk"]["observed"] is None, repr(summary["pins"]))
    check("17 caller inputs: negative control ran on the caller's gate netlist",
          run["negative_controls"][0]["mutation"]["instance"] == "_1_",
          repr(run["negative_controls"][0]))
    rc, _, err = fx.run("--require-pins", request=request, STUB_LIBS_REF="")
    check("17 caller liberty under --require-pins: exit 1, says why",
          rc == 1 and "a liberty was supplied by path" in err, err)


def case_symlinked_netlist(fx: Fixture) -> None:
    real = fx.root / "real-gate.v"
    real.write_text(GATE, encoding="utf-8")
    fx.gate.unlink()
    fx.gate.symlink_to(real)
    rc, _, err = fx.run()
    staged = Path(equiv_runs(read_stub_calls(fx.log))[0][1])
    check("18 symlinked netlist: exit 0, staged as a regular file",
          rc == 0 and fx.req_dir / ".klt" / "staged" in staged.parents
          and (staged.parent / "gate-0.v").is_file()
          and not (staged.parent / "gate-0.v").is_symlink(), f"rc={rc} {err}")


def case_unreadable_inputs(fx: Fixture) -> None:
    request = _caller_request(fx, gate="../netlists/absent.v")
    rc, _, err = fx.run(request=request)
    check("19 missing netlist: exit 1, FATAL names the file",
          rc == 1 and "FATAL" in err and "absent.v" in err and "Traceback" not in err, err)
    runs = equiv_runs(read_stub_calls(fx.log))
    document = json.loads(request.read_text(encoding="utf-8"))
    document["gate"]["sources"] = ["../netlists/gate.v"]
    document["gate"]["liberty"] = "../lib/absent.lib"
    request.write_text(json.dumps(document), encoding="utf-8")
    rc, _, err = fx.run(request=request)
    check("19 missing liberty: exit 1, FATAL names the file",
          rc == 1 and "FATAL" in err and "absent.lib" in err and "Traceback" not in err, err)
    runs += equiv_runs(read_stub_calls(fx.log))
    check("19 missing inputs: no klt equiv call", runs == [], repr(runs))


def case_pdk_option(fx: Fixture) -> None:
    rc, _, err = fx.run("--pdk", "otherpdk", STUB_PDK="otherpdk")
    summary = read_run_summary(fx.out)
    check("20 --pdk: exit 0, resolves and reports that PDK",
          rc == 0 and summary["toolchain"]["pdk"] == {"name": "otherpdk",
                                                      "version": "stub-pdk 1"},
          f"rc={rc} {err}")
    check("20 --pdk: off-pin for the PDK",
          summary["pins"]["pdk"]["match"] is False and "otherpdk" in
          summary["pins"]["pdk"]["reason"] and summary["on_pins"] is False,
          repr(summary["pins"]))


def case_mutate_cells(fx: Fixture) -> None:
    pair = ("sky130_fd_sc_hd__and2_1", "other__or2")
    rc, _, err = fx.run("--negative-control", "--mutate-cells", *pair)
    control = read_run_summary(fx.out)["runs"][0]["negative_controls"][0]
    check("21 --mutate-cells: swaps the given pair",
          rc == 0 and (control["mutation"]["from"], control["mutation"]["to"]) == pair,
          f"rc={rc} {err} {control}")
    rc, _, err = fx.run("--negative-control", "--mutate-cells", "other__absent", "other__or2")
    check("21 --mutate-cells on an absent cell: the run fails and names it",
          rc == 1 and "other__absent" in err, err)
    for flags in (("--mutate-cells", *pair),
                  ("--negative-control", "--mutate-cells", pair[0], pair[0])):
        rc, _, err = fx.run(*flags)
        check(f"21 {' '.join(flags)}: refused", rc != 0 and "--mutate-cells" in err, err)


def case_missing_pdk_liberty(fx: Fixture) -> None:
    rc, _, err = fx.run()
    check("12 PDK lacks the liberty: exit 1", rc == 1, f"rc={rc}")
    check("12 PDK lacks the liberty: FATAL names the file",
          "FATAL" in err and "fakelib__tt.lib" in err, err)
    runs = equiv_runs(read_stub_calls(fx.log))
    check("12 PDK lacks the liberty: no klt equiv call",
          runs == [], repr(runs))


def case_require_pins(fx: Fixture) -> None:
    rc, out, err = fx.run("--require-pins")
    check("13 --require-pins off-pin: exit 1", rc == 1, f"rc={rc}")
    check("13 --require-pins off-pin: names the klt pin",
          "9.9-stub" in err and "RESULT: FAIL" in out, err)


def case_klt_not_executable(fx: Fixture) -> None:
    rc, _, err = fx.run(klt=str(fx.root / "no-such-klt"))
    check("14 $KLT not executable: exit 1", rc == 1, f"rc={rc}")
    check("14 $KLT not executable: FATAL, no traceback",
          "FATAL" in err and "Traceback" not in err, err)


NO_PDK_MESSAGE = (
    "no supported-layout PDK install providing variant 'sky130A' was found. "
    "Searched, in order: PDK_ROOT environment variable (/nowhere)."
)


def case_no_pdk(fx: Fixture) -> None:
    # Indented, as klt prints it: the document spans several lines. The stub
    # exits with it, which adds the newline klt ends it with.
    document = json.dumps(
        {"schema_version": 1, "error": {"command": "pdk find", "message": NO_PDK_MESSAGE}},
        indent=2,
    )
    rc, _, err = fx.run(STUB_LIBS_REF="", STUB_PDK_FIND_STDERR=document)
    check("15 no PDK: exit 1", rc == 1, f"rc={rc}")
    check("15 no PDK: one FATAL line carries klt's message and the setup-env hint",
          err == "FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK "
                 f"({NO_PDK_MESSAGE}) -- run ./scripts/setup-env.sh\n", err)
    runs = equiv_runs(read_stub_calls(fx.log))
    check("15 no PDK: no klt equiv call", runs == [], repr(runs))


def case_pdk_find_exit_beside_a_report(fx: Fixture) -> None:
    rc, _, err = fx.run(STUB_PDK_FIND_EXIT="6",
                        STUB_PDK_FIND_STDERR="klt: PDK version expectation mismatch\n")
    check("16 pdk find exits non-zero beside a report: exit 1", rc == 1, f"rc={rc}")
    check("16 pdk find exits non-zero beside a report: FATAL names klt's stderr, no traceback",
          err == "FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK "
                 "(klt: PDK version expectation mismatch) -- run ./scripts/setup-env.sh\n", err)
    runs = equiv_runs(read_stub_calls(fx.log))
    check("16 pdk find exits non-zero beside a report: no liberty staged, no klt equiv call",
          not (fx.req_dir / "pdk-fakelib__tt.lib").exists() and runs == [],
          repr(runs))


def case_two_requests(fx: Fixture) -> None:
    second = fx.req_dir / "request-second.json"
    second.write_bytes(fx.request.read_bytes())
    with mock.patch.object(run_equiv, "load_request", wraps=run_equiv.load_request) as load:
        rc, _, err = fx.run("--request", str(second), "--negative-control")
    check("22 two requests: each request is loaded once",
          [c.args[0] for c in load.call_args_list] == [fx.request, second],
          repr(load.call_args_list))
    runs = read_run_summary(fx.out)["runs"]
    check("22 two requests: exit 0, each with its own control",
          rc == 0 and len(runs) == 2
          and all(r["negative_controls"][0]["status"] == "inconclusive" for r in runs),
          f"rc={rc} {err}")


def _tree(fx: Fixture) -> dict:
    """Every entry of the fixture tree but the stub's three logs, with what a
    write would change."""
    root = fx.root
    return {
        str(p.relative_to(root)): (p.lstat().st_mtime_ns,
                                   p.read_bytes() if p.is_file() else None)
        for p in [root, *root.rglob("*")]
        if p not in (fx.log, fx.tmpdir_log, fx.synth_log)
    }


def case_work_dir(fx: Fixture) -> None:
    request = _caller_request(fx)
    with tempfile.TemporaryDirectory(prefix="run-equiv-work-") as tmp:
        outside = Path(tmp).resolve()
        # Named like the control's staging directory: the stub must not take an
        # ordinary request under it for a mutant (issue #1847).
        work, fx.out = outside / "negative-control", outside / "out"
        for label, source in (("committed", fx.request), ("caller", request)):
            before = _tree(fx)
            rc, _, err = fx.run("--work-dir", str(work), "--negative-control", request=source)
            check(f"23 --work-dir, {label} request: exit 0", rc == 0, f"rc={rc} {err}")
            after = _tree(fx)
            changed = sorted(k for k in before.keys() | after.keys()
                             if before.get(k) != after.get(k))
            check(f"23 --work-dir, {label} request: the tree is untouched",
                  changed == [], repr(changed))
            runs = equiv_runs(read_stub_calls(fx.log))
            check(f"23 --work-dir, {label} request: request and mutant run under it",
                  len(runs) == 2 and all(work / "staged" in Path(r[1]).parents for r in runs),
                  repr(runs))
            run = read_run_summary(fx.out)["runs"][0]
            named = [run["request"], run["gold"][0]["path"], run["gate"][0]["path"],
                     run["negative_controls"][0]["mutated_source"],
                     *(lib["path"] for lib in run["liberty"])]
            check(f"23 --work-dir, {label} request: summary names no staged copy",
                  not any(str(work) in n for n in named), repr(named))
            if label == "committed":
                check("23 --work-dir, committed request: summary names the sources",
                      named == [str(fx.request), str(fx.gold), str(fx.gate), str(fx.gate),
                                "pdk-fakelib__tt.lib"], repr(named))


def case_work_dir_shared_stem(fx: Fixture) -> None:
    other = fx.root / "other"
    other.mkdir()
    for name in ("gold.v", "gate.v", fx.request.name):
        (other / name).write_bytes((fx.req_dir / name).read_bytes())
    work = fx.root / "work"
    rc, _, err = fx.run("--work-dir", str(work), "--request", str(other / fx.request.name),
                        "--negative-control")
    runs = [Path(r[1]) for r in equiv_runs(read_stub_calls(fx.log))]
    check("24 shared stem: exit 0, two requests and two mutants in distinct directories",
          rc == 0 and len(runs) == 4 and len({r.parent for r in runs}) == 4,
          f"rc={rc} {err} {runs}")


def case_liberty_trailing_newline(fx: Fixture) -> None:
    """A PDK name followed by a newline is not the bare name: it is a path."""
    named = fx.req_dir / "pdk-fakelib__tt.lib\n"
    named.write_bytes(b"library (caller) { }\n")
    rc, _, err = fx.run()
    check("25 newline liberty: exit 0", rc == 0, f"rc={rc} {err}")
    recorded = read_run_summary(fx.out)["runs"][0]["liberty"]
    check("25 newline liberty: the file the request names is the one hashed, once",
          recorded == [{"path": str(named), "sha256": _sha(named)}], repr(recorded))
    check("25 newline liberty: no PDK copy staged",
          not (fx.req_dir / "pdk-fakelib__tt.lib").exists())


def synth_runs(calls: list[list[str]]) -> list[list[str]]:
    """The `klt synthesize` runs among `calls`."""
    return [c for c in calls if c[:1] == ["synthesize"]]


def case_mapped(fx: Fixture) -> None:
    fx.make_mapped()
    rc, out, err = fx.run()
    check("27 mapped request: exit 0", rc == 0, f"rc={rc} err={err!r}")
    staged = fx.req_dir / "pdk-fakelib__tt.lib"
    check("27 mapped request: the fallback liberty is staged from the PDK as a regular file",
          staged.is_file() and not staged.is_symlink() and staged.read_bytes() == LIBERTY_BYTES)
    calls = read_stub_calls(fx.log)
    synth = synth_runs(calls)
    scratch = Path(synth[0][1]) if synth else fx.root
    check("27 mapped request: one `klt synthesize`, of a scratch request reading the gold file",
          len(synth) == 1 and fx.req_dir / ".klt" in scratch.parents
          and json.loads(scratch.read_text(encoding="utf-8"))
          == {"sources": [str(fx.gold)], "hdl_toplevel": "t", "pdk": SYNTH_PDK}, repr(synth))
    check("27 mapped request: the map klt wrote is beside the request, as a regular file",
          fx.map.is_file() and not fx.map.is_symlink()
          and fx.map.read_text(encoding="utf-8") == MAP)
    run = read_run_summary(fx.out)["runs"][0]
    check("27 mapped request: summary carries the map's hash and where it came from",
          run["fsm_encoding"] == {
              "path": "synth-t_fsm.enc", "sha256": _text_sha(MAP),
              "synthesis_request": str(fx.synthesis),
              "synthesis_request_sha256": _sha(fx.synthesis),
              "engine_version": "beside-klt",
              "kept": "fixture/synth-t_fsm.enc"}
          and (fx.out / "fixture/synth-t_fsm.enc").read_text(encoding="utf-8") == MAP,
          repr(run))
    check("27 mapped request: summary carries the reset check and its assert coverage",
          run["reset_check"]["status"] == "proven" and run["reset_asserts"] == {
              "paired_signals": 3, "input_ports": ["clk"], "to_assert": 2,
              "imported_asserts": 2}, repr(run))
    check("27 mapped request: the reset script and log are kept beside the envelope",
          run["logs"] == ["fixture/equiv_seq_stage1.log", "fixture/equiv_seq_reset.ys",
                          "fixture/equiv_seq_reset.log"]
          and "Import proof for assert" in
          (fx.out / "fixture" / "equiv_seq_reset.log").read_text(encoding="utf-8"), repr(run))
    check("27 mapped request: the staged liberty is the one hashed",
          run["liberty"] == [{"path": str(staged), "sha256": _sha(staged)}], repr(run["liberty"]))
    check("27 mapped request: the reset check is reported",
          "reset check: proven, 2 distinct assert(s) for 2 paired signal(s)" in out, out)
    temp = fx.req_dir / ".klt" / "tmp"
    seen = set(map(json.loads, fx.tmpdir_log.read_text(encoding="utf-8").splitlines()))
    check("27 mapped request: every klt call, --check included, gets the runner's temp directory",
          temp.is_dir() and seen == {str(temp)}
          and any("--check" in c for c in calls), repr(seen))


def case_synthesis_request_replaced(fx: Fixture) -> None:
    fx.make_mapped()
    # A CRLF ending: the digest is of the file's bytes, not of its decoded text.
    with fx.synthesis.open("ab") as handle:
        handle.write(b"\r\n")
    synthesized = fx.synthesis.read_bytes()
    expected = {
        "path": "synth-t_fsm.enc", "sha256": _text_sha(MAP),
        "synthesis_request": str(fx.synthesis),
        "synthesis_request_sha256": _sha(fx.synthesis),
        "engine_version": "beside-klt",
        "kept": "fixture/synth-t_fsm.enc"}
    run_klt = run_equiv.run_klt

    def replaced_by(replace):
        def run(klt: str, args: list[str], env: dict):
            done = run_klt(klt, args, env)
            if args[:1] == ["synthesize"]:
                replace()
            return done
        return run

    for label, replace, replaced in (
        ("rewritten", lambda: fx.synthesis.write_bytes(b"{}"),
         lambda: fx.synthesis.read_bytes() == b"{}"),
        ("deleted", fx.synthesis.unlink, lambda: not fx.synthesis.exists()),
    ):
        fx.synthesis.write_bytes(synthesized)
        with mock.patch.object(run_equiv, "run_klt", replaced_by(replace)):
            rc, _, err = fx.run()
        check(f"27 synthesis request {label} while `klt synthesize` runs: exit 0, and the "
              "summary carries the digest of the bytes the map was generated from",
              rc == 0 and replaced()
              and read_run_summary(fx.out)["runs"][0]["fsm_encoding"] == expected,
              f"rc={rc} {err!r}")


def case_map_regenerated(fx: Fixture) -> None:
    fx.make_mapped()
    fx.map.write_text("a map left by an earlier run\n", encoding="utf-8")
    rc, _, err = fx.run()
    check("28 a map already beside the request: exit 0, and it is replaced, not read",
          rc == 0 and fx.map.read_text(encoding="utf-8") == MAP, f"rc={rc} {err!r}")
    rc, _, err = fx.run(STUB_FSM_MAP=MAP_SWAPPED)
    check("28 synthesis writes another map: that one is proved with and recorded",
          rc == 0 and fx.map.read_text(encoding="utf-8") == MAP_SWAPPED
          and read_run_summary(fx.out)["runs"][0]["fsm_encoding"]["sha256"]
          == _text_sha(MAP_SWAPPED), f"rc={rc} {err!r}")
    rc, out, err = fx.run(STUB_SYNTH="error")
    check("28 synthesis fails: exit 1, klt's message surfaces, and nothing is proved",
          rc == 1 and "RESULT: FAIL" in out and "wrote no FSM map" in err
          and "stub: synth exploded" in err
          and equiv_runs(read_stub_calls(fx.log)) == [], f"rc={rc} {err!r}")
    for label, document in (
        ("another source", {"sources": ["gate.v"], "hdl_toplevel": "t"}),
        ("another top", {"sources": ["gold.v"], "hdl_toplevel": "other"}),
        ("other parameters", {"sources": ["gold.v"], "hdl_toplevel": "t",
                              "parameters": {"WIDTH": 8}}),
    ):
        fx.synthesis.write_text(json.dumps({**document, "pdk": SYNTH_PDK}), encoding="utf-8")
        rc, _, err = fx.run()
        calls = read_stub_calls(fx.log)
        check(f"28 synthesis request of {label}: exit 1, and neither it nor the proof is run",
              rc == 1 and "does not synthesize the request's gold side" in err
              and synth_runs(calls) == [] and equiv_runs(calls) == [],
              f"rc={rc} {err!r}")
    fx.synthesis.unlink()
    rc, _, err = fx.run()
    check("28 no synthesis request at the path named: exit 1, names it, no traceback",
          rc == 1 and "cannot read the synthesis request" in err and "Traceback" not in err,
          f"rc={rc} {err!r}")


def case_map_without_source(fx: Fixture) -> None:
    fx.make_mapped(synthesis=False)
    for label in ("checks name none", "no checks file"):
        rc, _, err = fx.run()
        check(f"28 map with no synthesis request to generate it from ({label}): one FATAL "
              "line, before any klt equiv or synthesize",
              rc == 1 and err.startswith("FATAL: ") and err.count("\n") == 1
              and "fsm_encoding_from" in err and equiv_runs(read_stub_calls(fx.log)) == []
              and synth_runs(read_stub_calls(fx.log)) == [], f"rc={rc} {err!r}")
        fx.checks.unlink(missing_ok=True)
    fx.checks.write_text(json.dumps({"fsm_encoding_from": "synthesize.json"}), encoding="utf-8")
    document = json.loads(fx.request.read_text(encoding="utf-8"))
    for name in ("fsm.enc", "../maps/synth-t_fsm.enc", "synth-t_fsm.enc\n"):
        document["fsm_encoding"] = name
        fx.request.write_text(json.dumps(document), encoding="utf-8")
        rc, _, err = fx.run()
        check(f"28 map named {name!r}, not a bare `synth-<name>.enc`: FATAL before any klt "
              "equiv or synthesize",
              rc == 1 and err.startswith("FATAL: ") and "synth-<name>.enc" in err
              and equiv_runs(read_stub_calls(fx.log)) == []
              and synth_runs(read_stub_calls(fx.log)) == [], f"rc={rc} {err!r}")


def case_reset_asserts(fx: Fixture) -> None:
    fx.make_mapped()
    for asserts in ("1", "3", "0"):
        rc, out, err = fx.run(STUB_RESET_ASSERTS=asserts)
        check(f"29 {asserts} asserts imported for 2 paired signals: exit 1, says the counts",
              rc == 1 and "RESULT: FAIL" in out and
              f"imported {asserts} distinct assert(s) for 2 paired signal(s)" in err,
              f"rc={rc} {err!r}")
    rc, _, err = fx.run(STUB_RESET_ARTIFACTS="no")
    check("29 no reset log or design: exit 1, says the coverage is not shown",
          rc == 1 and "do not show which paired signals" in err, f"rc={rc} {err!r}")
    for reset, says in (("inconclusive", "is inconclusive"), ("", "is not reported")):
        rc, _, err = fx.run(STUB_RESET=reset)
        check(f"29 `equivalent` with the reset check {reset or 'absent'}: exit 1",
              rc == 1 and f"the reset check {says}, not 'proven'" in err, f"rc={rc} {err!r}")


def case_named_controls(fx: Fixture) -> None:
    fx.make_mapped([GOLD_EDIT, MAP_EDIT, RESET_X])
    before = {p: p.read_bytes() for p in (fx.gold, fx.gate)}
    answers = json.dumps({"reset-x": RESET_X_FAILS})
    rc, out, err = fx.run("--negative-control", "--mutate-cells", "other__absent", "other__or2",
                          STUB_CONTROLS=answers)
    check("30 named controls: exit 0, --mutate-cells not consulted", rc == 0,
          f"rc={rc} err={err!r}")
    check("30 named controls: the inputs and the generated map are untouched",
          all(p.read_bytes() == data for p, data in before.items())
          and fx.map.read_text(encoding="utf-8") == MAP)
    runs = [Path(r[1]) for r in equiv_runs(read_stub_calls(fx.log))]
    stage = fx.req_dir / ".klt" / "negative-control" / "request-fixture"
    check("30 named controls: one run per control, each from its own scratch directory",
          runs == [fx.request, *(stage / name / "request.json"
                                 for name in ("gold-edit", "map-edit", "reset-x"))], repr(runs))
    controls = read_run_summary(fx.out)["runs"][0]["negative_controls"]
    check("30 named controls: name, expectation and verdict recorded, and no cell swap",
          [(c["name"], c["expect"], c["status"]) for c in controls] == [
              ("gold-edit", "unproven", "inconclusive"),
              ("map-edit", "unproven", "inconclusive"),
              ("reset-x", "reset_check_failed", "inconclusive")], repr(controls))
    gold_request = json.loads(runs[1].read_text(encoding="utf-8"))
    mutant = Path(gold_request["gold"]["sources"][0])
    check("30 gold control: the mutant is the gold source with the one edit; gate and map are "
          "the originals",
          mutant.read_text(encoding="utf-8") == GOLD.replace(".Y(y));", ".Y(n1));")
          and gold_request["gate"]["sources"] == [str(fx.gate)]
          and gold_request["fsm_encoding"] == str(fx.map)
          and controls[0]["mutation"] == {"find": ".Y(y));", "replace": ".Y(n1));", "line": 11}
          and controls[0]["mutated_source"] == str(fx.gold)
          and controls[0]["mutant_sha256"] == _sha(mutant), repr(controls[0]))
    map_request = json.loads(runs[2].read_text(encoding="utf-8"))
    check("30 map control: the mutant map has the edit; gold and gate are the originals",
          Path(map_request["fsm_encoding"]).read_text(encoding="utf-8") == MAP_SWAPPED
          and map_request["gold"]["sources"] == [str(fx.gold)]
          and map_request["gate"]["sources"] == [str(fx.gate)]
          and (controls[1]["edit"], controls[1]["mutation"]["line"],
               controls[1]["mutated_source"]) == ("fsm_encoding", 2, fx.map.name),
          repr(controls[1]))
    check("30 reset control: every cell proven, reset check failed on a mismatch",
          controls[2]["equiv_cells"] == {"total": 7, "proven": 7, "unproven": 0}
          and controls[2]["reset_check"]["status"] == "failed"
          and controls[2]["diagnostics"] == ["fsm_reset_mismatch"], repr(controls[2]))
    check("30 named controls: each envelope and log is named for its control",
          all((fx.out / f"fixture/controls/{c['name']}/envelope.json").is_file()
              and c["logs"][0] == f"fixture/controls/{c['name']}/equiv_seq_stage1.log"
              for c in controls)
          and "negative control reset-x (gold line 6): inconclusive, 0 of 7 unproven, "
              "reset check failed [fsm_reset_mismatch]" in out, out)
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="equivalent",
                        STUB_CONTROLS=answers)
    check("30 a named control reported equivalent: exit 1, names it",
          rc == 1 and "negative control gold-edit: the mutant was reported equivalent" in err,
          err)


def case_reset_control_outcomes(fx: Fixture) -> None:
    fx.make_mapped([RESET_X])
    proven = {"status": "inconclusive", "unproven": 0}
    for label, answer, says in (
        ("cells unproven, so the reset check did not run", {"status": "inconclusive"},
         "with 5 of 7 `$equiv` cells proven"),
        ("reported equivalent", {"status": "equivalent"}, "reported equivalent"),
        ("every cell proven, reset check not run", proven, "the reset check did not run"),
        ("reset check proven", {**proven, "reset": "proven"}, "the reset check is proven"),
        ("reset check inconclusive",
         {**proven, "reset": "inconclusive", "diagnostics": "fsm_reset_inconclusive"},
         "the reset check is inconclusive"),
        ("reset check failed for another reason",
         {**RESET_X_FAILS, "diagnostics": "fsm_map_unfaithful"},
         "must fail it with `fsm_reset_mismatch`"),
        ("a timeout", {**RESET_X_FAILS, "diagnostics": "solver_timeout"}, "on a timeout"),
    ):
        rc, out, err = fx.run("--negative-control", STUB_CONTROLS=json.dumps({"reset-x": answer}))
        check(f"31 reset control, {label}: exit 1, says why",
              rc == 1 and "RESULT: FAIL" in out and "negative control reset-x: " in err
              and says in err, f"rc={rc} {err!r}")
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_TALLY="none",
                        STUB_CONTROLS=json.dumps({"reset-x": RESET_X_FAILS}))
    check("31 reset control, no `$equiv` tally: exit 1",
          rc == 1 and "with no tally of `$equiv` cells proven" in err, f"rc={rc} {err!r}")
    rc, _, err = fx.run("--negative-control",
                        STUB_CONTROLS=json.dumps({"reset-x": RESET_X_FAILS}))
    check("31 reset control, every cell proven and the reset check failed on a mismatch: exit 0",
          rc == 0, f"rc={rc} {err!r}")


def case_control_site(fx: Fixture) -> None:
    twice = {**GOLD_EDIT, "name": "twice", "find": "sky130_fd_sc_hd__nand2_1"}
    absent = {**GOLD_EDIT, "name": "absent", "find": "no such text"}
    fx.make_mapped([twice, absent, GOLD_EDIT])
    rc, out, err = fx.run("--negative-control")
    check("32 control text found twice or never: exit 1, each named with its count",
          rc == 1 and "negative control twice: expected exactly one" in err and "found 2" in err
          and "negative control absent: expected exactly one" in err and "found 0" in err, err)
    check("32 control text found twice or never: only the buildable control is run",
          len(equiv_runs(read_stub_calls(fx.log))) == 2
          and "negative control twice: not built" in out
          and [c["status"] for c in read_run_summary(fx.out)["runs"][0]["negative_controls"]]
          == [None, None, "inconclusive"], out)


def case_bad_checks(fx: Fixture) -> None:
    for label, checks in (
        ("a misspelt key in a control", {"controls": [{**GOLD_EDIT, "expects": "unproven"}]}),
        ("an unknown expectation", {"controls": [{**GOLD_EDIT, "expect": "detected"}]}),
        ("a repeated name", {"controls": [GOLD_EDIT, GOLD_EDIT]}),
        ("a name that is not a file name", {"controls": [{**GOLD_EDIT, "name": "../x"}]}),
        ("a name with a trailing newline", {"controls": [{**GOLD_EDIT, "name": "x\n"}]}),
        ("an unknown input", {"controls": [{**GOLD_EDIT, "edit": "liberty"}]}),
        ("an edit that changes nothing",
         {"controls": [{**GOLD_EDIT, "replace": GOLD_EDIT["find"]}]}),
        ("a field that is not a string", {"controls": [{**GOLD_EDIT, "replace": 7}]}),
        ("an empty control list", {"controls": []}),
        ("an unknown top-level key", {"control": [GOLD_EDIT]}),
        ("a list", [GOLD_EDIT]),
        ("a map edit on a request with no map", {"controls": [MAP_EDIT]}),
        ("a map source on a request with no map", {"fsm_encoding_from": "synthesize.json"}),
    ):
        fx.checks.write_text(json.dumps(checks), encoding="utf-8")
        rc, _, err = fx.run("--negative-control")
        calls = read_stub_calls(fx.log)
        check(f"33 checks file with {label}: one FATAL line naming it, before any klt equiv",
              rc == 1 and err.startswith("FATAL: ") and err.count("\n") == 1
              and "checks-fixture.json" in err and equiv_runs(calls) == []
              and synth_runs(calls) == [], f"rc={rc} {err!r}")
    fx.checks.write_text("{not json", encoding="utf-8")
    rc, _, err = fx.run()
    check("33 checks file that is not JSON: FATAL, no traceback",
          rc == 1 and err.startswith("FATAL: cannot read") and "Traceback" not in err
          and synth_runs(read_stub_calls(fx.log)) == [], err)
    fx.checks.write_text(json.dumps({"controls": [
        {"name": "gate-edit", "edit": "gate", "find": "wire unused;", "replace": "wire other;"}
    ]}), encoding="utf-8")
    rc, _, err = fx.run("--negative-control")
    control = read_run_summary(fx.out)["runs"][0]["negative_controls"][0]
    check("34 a named control on a request with no map: exit 0, the gate netlist is edited",
          rc == 0 and (control["name"], control["edit"], control["status"])
          == ("gate-edit", "gate", "inconclusive")
          and synth_runs(read_stub_calls(fx.log)) == [], f"rc={rc} {err!r} {control}")


def case_mapped_caller(fx: Fixture) -> None:
    request = _caller_request(fx)
    document = json.loads(request.read_text(encoding="utf-8"))
    del document["gold"]["liberty"]
    document["gate"]["liberty_fallback"] = document["gate"].pop("liberty")
    document["fsm_encoding"] = "synth-mine.enc"
    request.write_text(json.dumps(document), encoding="utf-8")
    (request.parent / "synthesize.json").write_text(
        json.dumps({"sources": ["../netlists/gold.v"], "hdl_toplevel": "t", "pdk": SYNTH_PDK}),
        encoding="utf-8")
    # Not the PDK's bytes, so that the liberty synthesis reads can be told apart.
    (fx.root / "lib" / "mine.lib").write_text("library (mine) { }\n", encoding="utf-8")
    (request.parent / "checks-mine.json").write_text(json.dumps(
        {"fsm_encoding_from": "synthesize.json", "controls": [MAP_EDIT]}), encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="run-equiv-work-") as tmp:
        work, fx.out = Path(tmp).resolve() / "work", Path(tmp).resolve() / "out"
        before = _tree(fx)
        rc, _, err = fx.run("--work-dir", str(work), "--negative-control", request=request,
                            STUB_LIBS_REF="", PDK="gf180mcuA")
        check("35 caller's mapped request under --work-dir: exit 0", rc == 0, f"rc={rc} {err}")
        check("35 caller's mapped request, no PDK installed: synthesis reads the caller's liberty "
              "and no PDK is looked up",
              [s["liberty"] for s in fx.synthesized()] == ["library (mine) { }\n"]
              and not any(c[0] == "pdk" for c in read_stub_calls(fx.log)), repr(fx.synthesized()))
        after = _tree(fx)
        changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        check("35 caller's mapped request under --work-dir: the tree is untouched",
              changed == [], repr(changed))
        calls = read_stub_calls(fx.log)
        ran = [Path(c[1]) for c in calls if c[0] in ("equiv", "synthesize") and "--check" not in c]
        check("35 caller's mapped request: the proof, the map regeneration and the control all "
              "run under the work directory",
              len(ran) == 3 and all(work in p.parents for p in ran), repr(ran))
        stage_dir = ran[1].parent
        staged = json.loads(ran[1].read_text(encoding="utf-8"))
        named = [staged["fsm_encoding"], staged["gate"]["liberty_fallback"]]
        check("35 caller's mapped request: the generated map and the fallback liberty are "
              "regular files beside the staged request",
              named == ["synth-mine.enc", "gate-liberty-fallback.lib"]
              and all((stage_dir / n).is_file() and not (stage_dir / n).is_symlink()
                      for n in named), repr(named))
        run = read_run_summary(fx.out)["runs"][0]
        lib = fx.root / "lib" / "mine.lib"
        check("35 caller's mapped request: the summary carries the map's hash and names the "
              "caller's liberty",
              (run["fsm_encoding"]["path"], run["fsm_encoding"]["sha256"])
              == ("synth-mine.enc", _text_sha(MAP))
              and run["liberty"] == [{"path": str(request.parent / "../lib/mine.lib"),
                                      "sha256": _sha(lib)}]
              and run["negative_controls"][0]["mutated_source"] == "synth-mine.enc", repr(run))
        seen = set(map(json.loads, fx.tmpdir_log.read_text(encoding="utf-8").splitlines()))
        check("35 caller's mapped request: klt's temp directory is under the work directory",
              seen == {str(work / "tmp")}, repr(seen))


def _yowasp(root: Path, version: str) -> tuple[Path, str]:
    """A Yosys laid out as the YoWASP wheel installs it, and its wasm digest."""
    wasm = root / "lib" / "python3" / "site-packages" / "yowasp_yosys" / "yosys.wasm"
    wasm.parent.mkdir(parents=True)
    wasm.write_text(version, encoding="utf-8")
    launcher = write_executable(
        root / "bin" / "yowasp-yosys", f"#!/bin/sh\necho 'Yosys {version}'\n")
    return launcher, hashlib.sha256(wasm.read_bytes()).hexdigest()


def case_one_yosys(fx: Fixture) -> None:
    fx.make_mapped([MAP_EDIT])
    # A space in the path: the launcher the runner writes has to quote it.
    named, digest = _yowasp(fx.root / "named build", "named")
    flags = ("--require-pins", "--negative-control")
    env = {"KLT_YOSYS_BINARY": str(named)}
    pins = {"klt": "9.9-stub", "yowasp_yosys_wasm_sha256": digest, "pdk": "stub-pdk 1"}
    with mock.patch.object(run_equiv, "read_pins", return_value=pins):
        rc, _, err = fx.run(*flags, **env)
        summary = read_run_summary(fx.out)
        run = summary["runs"][0]
        ran = [*(s["yosys"] for s in fx.synthesized()), run["engine_version"],
               run["negative_controls"][0]["engine_version"]]
        check("36 $KLT_YOSYS_BINARY and $PATH disagree: the map, the proof and the control all "
              "run the named Yosys", ran == ["named"] * 3, repr(ran))
        check("36 the named Yosys is the pinned one: --require-pins passes",
              rc == 0 and summary["on_pins"] is True
              and run["fsm_encoding"]["engine_version"] == "named", f"rc={rc} {err!r}")
        rc, _, err = fx.run(*flags, **env, STUB_SYNTH_VERSION="other")
        check("36 klt reports another Yosys for the map than for the proof: exit 1, names both",
              rc == 1 and "map was generated by Yosys other and proved with Yosys named" in err,
              f"rc={rc} {err!r}")
        rc, _, err = fx.run(*flags)
        ran = [*(s["yosys"] for s in fx.synthesized()),
               read_run_summary(fx.out)["runs"][0]["engine_version"]]
        check("36 no $KLT_YOSYS_BINARY, and the Yosys beside klt is not the pinned one: both run "
              "it, and --require-pins fails",
              rc == 1 and ran == ["beside-klt"] * 2
              and "off-pin toolchain: yowasp_yosys_wasm_sha256" in err, f"rc={rc} {ran} {err!r}")
    rc, _, err = fx.run(KLT_YOSYS_BINARY=str(fx.root / "no-such-yosys"))
    check("36 $KLT_YOSYS_BINARY names nothing runnable: one FATAL line, no klt call",
          rc == 1 and err.startswith("FATAL: $KLT_YOSYS_BINARY") and err.count("\n") == 1
          and read_stub_calls(fx.log) == [], f"rc={rc} {err!r}")
    document = json.loads(fx.request.read_text(encoding="utf-8"))
    fx.request.write_text(json.dumps({**document, "yosys_binary": str(named)}), encoding="utf-8")
    rc, _, err = fx.run()
    check("36 a request with its own yosys_binary: one FATAL line, before any proof",
          rc == 1 and err.startswith("FATAL: ") and "yosys_binary" in err
          and err.count("\n") == 1 and equiv_runs(read_stub_calls(fx.log)) == [],
          f"rc={rc} {err!r}")


def case_synthesis_liberty(fx: Fixture) -> None:
    fx.make_mapped()
    rc, _, err = fx.run("--pdk", "otherpdk", STUB_PDK="otherpdk", PDK="gf180mcuA")
    read = [s["liberty"] for s in fx.synthesized()]
    check("37 --pdk and $PDK disagree: exit 0, and synthesis reads the liberty the proof reads",
          rc == 0 and read == [LIBERTY_BYTES.decode()]
          and read_run_summary(fx.out)["runs"][0]["liberty"][0]["sha256"] == _text_sha(read[0]),
          f"rc={rc} {err!r} {read}")
    fx.synthesis.write_text(json.dumps(
        {"sources": ["gold.v"], "hdl_toplevel": "t", "pdk": {"cell_library": "fakelib"}}),
        encoding="utf-8")
    rc, _, err = fx.run()
    check("37 a synthesis request with no corner: exit 0, same liberty",
          rc == 0 and [s["liberty"] for s in fx.synthesized()] == [LIBERTY_BYTES.decode()],
          f"rc={rc} {err!r}")
    document = json.loads(fx.request.read_text(encoding="utf-8"))
    del document["gate"]["liberty_fallback"]
    fx.request.write_text(json.dumps(document), encoding="utf-8")
    rc, _, err = fx.run()
    check("37 a gate side with no liberty: exit 1, says so, and nothing is proved",
          rc == 1 and "gate side names no liberty" in err
          and equiv_runs(read_stub_calls(fx.log)) == [], f"rc={rc} {err!r}")


def case_distinct_evidence(fx: Fixture) -> None:
    fx.checks.write_text(json.dumps({"controls": [GOLD_EDIT]}), encoding="utf-8")
    # Named as the first request's control would be if the two were joined by `-`.
    lookalike = fx.req_dir / "request-fixture-gold-edit.json"
    lookalike.write_bytes(fx.request.read_bytes())
    other = fx.root / "other"
    other.mkdir()
    for path in (fx.gold, fx.gate, fx.request, fx.checks):
        (other / path.name).write_bytes(path.read_bytes())
    same_name = other / fx.request.name
    # One run each: a shared name changes the labels a look-alike could collide with.
    for label, second in (("a request named like the first one's control", lookalike),
                          ("a request of the same name in another directory", same_name)):
        rc, _, err = fx.run("--request", str(second), "--request", str(fx.request),
                            "--negative-control")
        runs = read_run_summary(fx.out)["runs"]
        check(f"38 {label}: exit 0, and the request given twice is run once",
              rc == 0 and [r["request"] for r in runs] == [str(fx.request), str(second)],
              f"rc={rc} {err!r}")
        blocks = [block for run in runs for block in (run, *run["negative_controls"])]
        kept = [name for block in blocks for name in (block["envelope"], *block["logs"])]
        check(f"38 {label}: no two runs share a file",
              len(blocks) == 4 and len(set(kept)) == len(kept) == 8, repr(kept))
        check(f"38 {label}: each saved envelope and log is the run's the summary describes",
              all(json.loads((fx.out / block["envelope"]).read_text(encoding="utf-8"))["status"]
                  == block["status"]
                  and f"{block['equiv_cells']['unproven']} are unproven"
                  in (fx.out / block["logs"][0]).read_text(encoding="utf-8")
                  for block in blocks)
              and [b["status"] for b in blocks] == ["equivalent", "inconclusive"] * 2,
              repr(blocks))


def case_undefined_verdict(fx: Fixture) -> None:
    for label, env in (
        ("an unknown status", {"STUB_MUTANT_STATUS": "unexpected_status"}),
        ("`inconclusive` with exit 0", {"STUB_MUTANT_STATUS": "inconclusive",
                                        "STUB_MUTANT_EXIT": "0"}),
        ("`counterexample` with exit 4", {"STUB_MUTANT_STATUS": "counterexample",
                                          "STUB_MUTANT_EXIT": "4"}),
    ):
        rc, out, err = fx.run("--negative-control", **env)
        check(f"39 control ends with {label}: exit 1, no verdict recorded",
              rc == 1 and "RESULT: FAIL" in out and "is not a verdict klt defines" in err
              and "negative control cell-swap: " in err
              and read_run_summary(fx.out)["runs"][0]["negative_controls"][0]["status"] is None,
              f"rc={rc} {err!r}")
    for label, env in (("an unknown status", {"STUB_STATUS": "unexpected_status"}),
                       ("`equivalent` with exit 4", {"STUB_EXIT": "4"})):
        rc, out, err = fx.run(**env)
        check(f"39 request ends with {label}: exit 1",
              rc == 1 and "RESULT: FAIL" in out and "is not a verdict klt defines" in err,
              f"rc={rc} {err!r}")


def main() -> int:
    case("1 equivalent", case_equivalent)
    case("2 inconclusive request", case_inconclusive)
    case("3 drifted --check", case_check_drifted)
    case("4 no verdict", case_klt_error)
    case("5 control inconclusive", case_control_inconclusive)
    case("6 control counterexample", case_control_counterexample)
    case("7 control missed", case_control_missed)
    case("8 control timeout", case_control_timeout)
    case("8 control unexamined", case_control_unexamined)
    case("9 control no verdict", case_control_no_verdict)
    case("10 nothing to mutate", case_control_nothing_to_mutate, gate_text=GATE_NO_NAND)
    case("11 liberty not a string", case_bad_liberty_name, liberty=7)
    case("11 liberty path names no file", case_bad_liberty_name, liberty="../absent.lib")
    case("12 missing PDK liberty", case_missing_pdk_liberty, pdk_has_liberty=False)
    case("13 --require-pins", case_require_pins)
    case("14 $KLT not executable", case_klt_not_executable)
    case("15 no PDK", case_no_pdk)
    case("16 pdk find exits non-zero beside a report", case_pdk_find_exit_beside_a_report)
    case("17 caller inputs", case_caller_inputs, gate_text=GATE)
    case("18 symlinked netlist", case_symlinked_netlist)
    case("19 unreadable inputs", case_unreadable_inputs)
    case("20 --pdk", case_pdk_option)
    case("21 --mutate-cells", case_mutate_cells, gate_text=GATE + GATE_NO_NAND)
    case("22 two requests", case_two_requests)
    case("23 --work-dir", case_work_dir)
    case("24 --work-dir shared stem", case_work_dir_shared_stem)
    case("25 liberty name with a trailing newline", case_liberty_trailing_newline,
         liberty="pdk-fakelib__tt.lib\n")
    case_crlf_klt_pin()
    case("27 mapped request", case_mapped)
    case("27 synthesis request replaced mid-run", case_synthesis_request_replaced)
    case("28 map regenerated", case_map_regenerated)
    case("28 map with no synthesis request", case_map_without_source)
    case("29 reset asserts", case_reset_asserts)
    case("30 named controls", case_named_controls)
    case("31 reset control outcomes", case_reset_control_outcomes)
    case("32 control site", case_control_site)
    case("33 bad checks file", case_bad_checks)
    case("35 caller's mapped request", case_mapped_caller)
    case("36 one Yosys", case_one_yosys)
    case("37 synthesis liberty", case_synthesis_liberty)
    case("38 distinct evidence", case_distinct_evidence)
    case("39 undefined verdict", case_undefined_verdict)

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED:")
        for label in failures:
            print(f"  - {label}")
        return 1
    print("all run_equiv self-test checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
