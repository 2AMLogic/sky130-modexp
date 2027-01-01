#!/usr/bin/env python3
"""Self-test for `verification/equiv/run_equiv.py`, the `klt equiv` runner.

The runner decides whether a formal-equivalence run counts as evidence, so
each way it could report a pass it has not earned gets an executable
negative case here. Nothing is proven in this file: a stub `klt`, reached
through `$KLT` (the documented pin-check recipe, `docs/environment.md`'s
`KLT` row), answers `--version`, `pdk find`, `equiv <request>` and
`equiv <request> --check <envelope>` with the status each case asks for,
and hard-errors on any other argv. No real `klt` or Yosys is invoked.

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
    tally, or one with 0 cells unproven (the engine is not known to have
    examined the mutant);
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
    staged copies and mutants.

Usage: python3 verification/test_run_equiv.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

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
# report. `Fixture.run()` sets all of them, and `STUB_PDK`, on every call.
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

argv = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\n")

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
    status = os.environ.get("STUB_CHECK", "match")
    print(json.dumps({"schema_version": 1, "mode": "check", "status": status, "checks": []}))
    sys.exit(0 if status == "match" else 3)

if len(argv) == 4 and argv[0] == "equiv" and argv[2:] == ["--format", "json"]:
    request_path = Path(argv[1])
    request = json.loads(request_path.read_text(encoding="utf-8"))
    # Where the runner writes a control's request; a directory further up
    # that happens to carry the name says nothing.
    mutant = request_path.match(".klt/negative-control/*/request.json")
    status = os.environ.get("STUB_MUTANT_STATUS" if mutant else "STUB_STATUS", "equivalent")
    if status == "error":
        print(json.dumps({"schema_version": 1,
                          "error": {"command": "equiv", "message": "stub: yosys exploded"}}),
              file=sys.stderr)
        sys.exit(1)
    for side in ("gold", "gate"):
        liberty = request_path.parent / request[side]["liberty"]
        if liberty.is_symlink() or not liberty.is_file():
            sys.exit(f"stub klt: liberty {liberty} is not a regular file")
    out = request_path.parent / ".klt" / "equiv"
    out.mkdir(parents=True, exist_ok=True)
    unproven = 0 if status == "equivalent" else 2
    tally = os.environ.get("STUB_MUTANT_TALLY") if mutant else None
    if tally == "proven":
        unproven = 0
    log_path = out / "equiv_seq_stage1.log"
    log_path.write_text(
        "stub: stopped early\n" if tally == "none" else
        "Found 7 $equiv cells in equiv:\n"
        f"  Of those cells {7 - unproven} are proven and {unproven} are unproven.\n",
        encoding="utf-8",
    )
    (out / "stage1.commit.json").write_text(
        json.dumps({"blacklist": ["w"] * unproven, "refinements": unproven, "stage": 1}),
        encoding="utf-8",
    )
    codes = os.environ.get("STUB_MUTANT_DIAGNOSTICS" if mutant else "STUB_DIAGNOSTICS", "")
    print(json.dumps({
        "schema_version": 1, "engine": request.get("engine"), "engine_version": "0.0-stub",
        "yosys_binary": None, "status": status,
        "induction_depth": request.get("induction_depth"), "elapsed_s": 0.1,
        "diagnostics": [{"severity": "warning", "code": c, "message": c}
                        for c in codes.split(",") if c],
        "artifacts": {"log_path": str(log_path)},
        "provenance": {"klt_version": "9.9-stub",
                       "input": {"content_hash": "sha256:stub", "role": "source"}},
    }))
    sys.exit({"equivalent": 0, "counterexample": 3, "inconclusive": 4}[status])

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
        self.stub = write_executable(root / "bin" / "klt", STUB_KLT)

    def run(self, *flags: str, request: Path | None = None,
            klt: str | None = None, **stub_env: str) -> tuple[int, str, str]:
        """Drive `run_equiv.main()` in-process; return (exit code, stdout, stderr)."""
        stub_overrides = {
            "KLT": klt or str(self.stub),
            "STUB_LOG": str(self.log),
            "STUB_PDK": "sky130A",
            "STUB_LIBS_REF": str(self.libs_ref),
            "STUB_PDK_FIND_STDERR": "",
            "STUB_PDK_FIND_EXIT": "0",
            **stub_env,
        }
        argv = ["--request", str(request or self.request), "--out", str(self.out), *flags]
        with mock.patch.dict(os.environ, stub_overrides), mock.patch.multiple(
            run_equiv, HERE=self.req_dir, INPUT_ROOT=self.root
        ):
            return capture_main(run_equiv.main, argv)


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
    envelope = fx.out / "fixture-envelope.json"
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
          run["logs"] == ["fixture-equiv_seq_stage1.log"]
          and "Of those cells 7 are proven" in
          (fx.out / "fixture-equiv_seq_stage1.log").read_text(encoding="utf-8"), repr(run))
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
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="inconclusive",
                        STUB_MUTANT_DIAGNOSTICS="unproven_by_induction")
    check("5 control inconclusive: exit 0", rc == 0, f"rc={rc} err={err!r}")
    check("5 control inconclusive: gate netlist untouched", fx.gate.read_bytes() == gate_before)
    control_path = fx.req_dir / ".klt" / "negative-control" / fx.request.stem / "request.json"
    runs = equiv_runs(read_stub_calls(fx.log))
    check("5 control inconclusive: two equiv runs, the second on a mutant request",
          [Path(r[1]) for r in runs] == [fx.request, control_path], repr(runs))
    control = read_run_summary(fx.out)["runs"][0]["negative_control"]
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
          (fx.out / "fixture-negative-control-envelope.json").is_file()
          and control["logs"] == ["fixture-negative-control-equiv_seq_stage1.log"]
          and "are proven and 2 are unproven" in
          (fx.out / "fixture-negative-control-equiv_seq_stage1.log").read_text(encoding="utf-8"),
          repr(control))


def case_control_counterexample(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="counterexample")
    check("6 control counterexample: exit 0", rc == 0, f"rc={rc} err={err!r}")
    check("6 control counterexample: status recorded",
          read_run_summary(fx.out)["runs"][0]["negative_control"]["status"] == "counterexample")


def case_control_missed(fx: Fixture) -> None:
    rc, out, err = fx.run("--negative-control", STUB_MUTANT_STATUS="equivalent")
    check("7 control missed: exit 1", rc == 1, f"rc={rc}")
    check("7 control missed: says the mutant was reported equivalent",
          "negative control" in err and "equivalent" in err and "RESULT: FAIL" in out, err)


def case_control_timeout(fx: Fixture) -> None:
    rc, _, err = fx.run("--negative-control", STUB_MUTANT_STATUS="inconclusive",
                        STUB_MUTANT_DIAGNOSTICS="process_timeout")
    check("8 control timeout: exit 1", rc == 1, f"rc={rc}")
    check("8 control timeout: names the timeout", "timeout" in err, err)


def case_control_unexamined(fx: Fixture) -> None:
    for tally, says in (("none", "no `$equiv` tally"), ("proven", "0 cells unproven")):
        rc, out, err = fx.run("--negative-control", STUB_MUTANT_STATUS="inconclusive",
                              STUB_MUTANT_TALLY=tally)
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
    rc, _, err = fx.run("--negative-control", request=request,
                          STUB_LIBS_REF="", STUB_MUTANT_STATUS="inconclusive")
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
          run["negative_control"]["mutation"]["instance"] == "_1_",
          repr(run["negative_control"]))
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
    document = json.loads(request.read_text(encoding="utf-8"))
    document["gate"]["sources"] = ["../netlists/gate.v"]
    document["gate"]["liberty"] = "../lib/absent.lib"
    request.write_text(json.dumps(document), encoding="utf-8")
    rc, _, err = fx.run(request=request)
    check("19 missing liberty: exit 1, FATAL names the file",
          rc == 1 and "FATAL" in err and "absent.lib" in err and "Traceback" not in err, err)
    runs = equiv_runs(read_stub_calls(fx.log))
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
    rc, _, err = fx.run("--negative-control", "--mutate-cells", *pair,
                        STUB_MUTANT_STATUS="inconclusive")
    control = read_run_summary(fx.out)["runs"][0]["negative_control"]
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
        rc, _, err = fx.run("--request", str(second), "--negative-control",
                            STUB_MUTANT_STATUS="inconclusive")
    check("22 two requests: each request is loaded once",
          [c.args[0] for c in load.call_args_list] == [fx.request, second],
          repr(load.call_args_list))
    runs = read_run_summary(fx.out)["runs"]
    check("22 two requests: exit 0, each with its own control",
          rc == 0 and len(runs) == 2
          and all(r["negative_control"]["status"] == "inconclusive" for r in runs),
          f"rc={rc} {err}")


def _tree(root: Path, skip: Path) -> dict:
    """Every entry under `root` but `skip`, with what a write would change."""
    return {
        str(p.relative_to(root)): (p.lstat().st_mtime_ns,
                                   p.read_bytes() if p.is_file() else None)
        for p in [root, *root.rglob("*")] if p != skip
    }


def case_work_dir(fx: Fixture) -> None:
    request = _caller_request(fx)
    with tempfile.TemporaryDirectory(prefix="run-equiv-work-") as tmp:
        outside = Path(tmp).resolve()
        # Named like the control's staging directory: the stub must not take an
        # ordinary request under it for a mutant (issue #1847).
        work, fx.out = outside / "negative-control", outside / "out"
        for label, source in (("committed", fx.request), ("caller", request)):
            before = _tree(fx.root, fx.log)
            rc, _, err = fx.run("--work-dir", str(work), "--negative-control",
                                request=source, STUB_MUTANT_STATUS="inconclusive")
            check(f"23 --work-dir, {label} request: exit 0", rc == 0, f"rc={rc} {err}")
            after = _tree(fx.root, fx.log)
            changed = sorted(k for k in before.keys() | after.keys()
                             if before.get(k) != after.get(k))
            check(f"23 --work-dir, {label} request: the tree is untouched",
                  changed == [], repr(changed))
            runs = equiv_runs(read_stub_calls(fx.log))[-2:]
            check(f"23 --work-dir, {label} request: request and mutant run under it",
                  all(work / "staged" in Path(r[1]).parents for r in runs), repr(runs))
            run = read_run_summary(fx.out)["runs"][0]
            named = [run["request"], run["gold"][0]["path"], run["gate"][0]["path"],
                     run["negative_control"]["mutated_source"],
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
                        "--negative-control", STUB_MUTANT_STATUS="inconclusive")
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
