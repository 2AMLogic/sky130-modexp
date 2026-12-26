#!/usr/bin/env python3
"""Self-test for `cross_check.py --exhaustive` and its testbench (issue #670).

The exhaustive leg enumerates the whole DR-0001 input domain (`base < mod`,
`mod > 1`, every `exp`) at WIDTH 4 and 5 instead of sampling it. Nothing
here simulates: the CLI legs drive the real `cross_check.py` as a subprocess
against the stub `klt` / `iverilog` of `test_cross_check_fail.py`, and the
testbench legs import `cross_check_exhaustive_tb.py` with cocotb stubbed out
(the `records` CI job that runs this file installs no cocotb) and drive its
test coroutine against a fake DUT.

1. The domain size is derived twice and the two agree: the driver's closed
   form (`exhaustive_case_count`) and the testbench's enumeration
   (`in_domain_vectors`) both give 1,904 at WIDTH=4 and 15,840 at WIDTH=5.
   The enumeration is the whole domain, each vector once, in the fixed
   `mod`, `base`, `exp` ascending order that makes the transcript
   deterministic by construction.
2. The testbench refuses any other WIDTH before it writes a transcript,
   writes one seven-key line per vector with `case` counting up from 0,
   reads neither `CROSS_CHECK_CASES` nor `CROSS_CHECK_SEED`, and fails on a
   single wrong result.
3. `--exhaustive` requests the exhaustive module and asks for exactly the
   closed-form count, so a transcript with fewer or more lines fails the
   run. Without `--widths` it runs WIDTH 4 and 5, never the randomized
   defaults.
4. `--exhaustive` with `--mint-record`, `--cases`, `--seed` or a WIDTH
   outside {4, 5} is a usage error raised before any `klt` is invoked
   (a recording stub proves it).
5. A run without `--exhaustive` is unchanged: same header line, same
   randomized testbench module, same per-WIDTH seed in its counts line.

Usage: python3 verification/test_cross_check_exhaustive.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import tempfile
import types
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cross_check  # noqa: E402
from _exec_stub import write_executable  # noqa: E402
from test_cross_check_fail import (  # noqa: E402
    STUB_IVERILOG,
    STUB_KLT,
    _build_root,
    _cli,
)

TB_MODULE = "cross_check_exhaustive_tb"
VECTOR_KEYS = ["base", "case", "exp", "got", "mod", "want", "width"]
# Counted by hand in the issue and re-derived three ways below.
EXPECTED_COUNTS = {4: 1904, 5: 15840}

# A `klt` that appends its argv to $KLT_CALL_LOG and nothing else: used to
# prove a usage error is raised before the CLI invokes any `klt` at all.
RECORDING_KLT = """#!/usr/bin/env python3
import os, sys
open(os.environ["KLT_CALL_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
sys.exit(0)
"""

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def _stub_bin(tmp: Path, klt: str = STUB_KLT) -> Path:
    stub_bin = tmp / "stub-bin"
    stub_bin.mkdir()
    write_executable(stub_bin / "klt", klt)
    write_executable(stub_bin / "iverilog", STUB_IVERILOG)
    return stub_bin


def _scratch(tmp: Path, name: str) -> Path:
    scratch = tmp / name
    scratch.mkdir()
    return scratch


def _brute_force_domain(width: int) -> list[tuple[int, int, int]]:
    """The DR-0001 domain at `width`, written as a filter over every
    `(mod, base, exp)` triple rather than as nested bounded loops, so it
    shares no loop bound with the testbench it is compared against."""
    top = 1 << width
    return [
        (mod, base, exp)
        for mod in range(top)
        for base in range(top)
        for exp in range(top)
        if mod > 1 and base < mod
    ]


def _load_testbench():
    """Import the exhaustive testbench with cocotb stubbed out.

    Always stubbed, also where a real cocotb is importable, so this file
    behaves the same in the `records` CI job (no cocotb) and in a
    provisioned checkout. The stub `_dut` completes each handshake at once
    and answers from `fake_dut.model`, so the test coroutine runs to
    completion on a single `send(None)`.
    """
    cocotb = types.ModuleType("cocotb")
    cocotb.test = lambda *args, **kwargs: (lambda fn: fn)
    cocotb.start_soon = lambda task: task
    clock = types.ModuleType("cocotb.clock")

    class _Clock:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def start(self) -> None:
            return None

    clock.Clock = _Clock
    dut_helpers = types.ModuleType("_dut")

    async def reset(dut) -> None:
        dut.reset_count += 1

    async def run_modexp(dut, base, exp, mod):
        return dut.model(base, exp, mod)

    dut_helpers.reset = reset
    dut_helpers.run_modexp = run_modexp

    stubs = {"cocotb": cocotb, "cocotb.clock": clock, "_dut": dut_helpers}
    saved = {name: sys.modules.get(name) for name in (*stubs, TB_MODULE)}
    try:
        sys.modules.update(stubs)
        sys.modules.pop(TB_MODULE, None)
        return importlib.import_module(TB_MODULE)
    finally:
        for name, module in saved.items():
            if module is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = module


class _FakeDut:
    def __init__(self, width: int, model=pow) -> None:
        self.result = [0] * width  # the testbench reads the WIDTH as len(dut.result)
        self.clk = object()
        self.model = model
        self.reset_count = 0


def _drive(coro):
    """Run a coroutine whose awaitables all complete at once."""
    try:
        coro.send(None)
    except StopIteration as stop:
        return stop.value
    coro.close()
    raise RuntimeError("the testbench coroutine suspended on a stubbed awaitable")


def _run_testbench(tb, dut: _FakeDut, transcript: Path, **env: str):
    """Drive the testbench's one test against `dut`; return the exception it
    raised, or `None`. `CROSS_CHECK_CASES` / `CROSS_CHECK_SEED` are removed
    unless passed in `env`."""
    saved = dict(os.environ)
    try:
        for name in ("CROSS_CHECK_CASES", "CROSS_CHECK_SEED"):
            os.environ.pop(name, None)
        os.environ["CROSS_CHECK_TRANSCRIPT"] = str(transcript)
        os.environ.update(env)
        _drive(tb.test_cross_check_exhaustive(dut))
    except Exception as exc:  # noqa: BLE001 -- the caller asserts on the type
        return exc
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return None


def test_domain_count_and_order() -> None:
    """Closed form == testbench enumeration == brute force, in fixed order."""
    try:
        tb = _load_testbench()
    except ImportError as exc:
        check("exhaustive testbench module imports", False, str(exc))
        return
    check("testbench and driver agree on the supported WIDTHs",
          tuple(tb.SUPPORTED_WIDTHS) == tuple(cross_check.EXHAUSTIVE_WIDTHS) == (4, 5),
          f"tb={tb.SUPPORTED_WIDTHS!r} driver={cross_check.EXHAUSTIVE_WIDTHS!r}")
    for width, expected in EXPECTED_COUNTS.items():
        vectors = list(tb.in_domain_vectors(width))
        closed_form = cross_check.exhaustive_case_count(width)
        check(f"WIDTH={width}: closed-form count is {expected}",
              closed_form == expected, str(closed_form))
        check(f"WIDTH={width}: testbench enumerates {expected} vectors",
              len(vectors) == expected, str(len(vectors)))
        check(f"WIDTH={width}: enumeration is the whole domain, each vector once, "
              "mod/base/exp ascending",
              vectors == _brute_force_domain(width),
              f"first={vectors[:2]} last={vectors[-1:]}")
    for width in (3, 6, 8, 16):
        try:
            tb.in_domain_vectors(width)
        except ValueError as exc:
            check(f"WIDTH={width}: enumeration refused, naming the WIDTH",
                  str(width) in str(exc), str(exc))
        else:
            check(f"WIDTH={width}: enumeration refused", False, "no ValueError")


def test_testbench_transcript_and_refusals() -> None:
    """The cocotb test itself, driven against a fake DUT."""
    try:
        tb = _load_testbench()
    except ImportError as exc:
        check("exhaustive testbench module imports", False, str(exc))
        return
    with tempfile.TemporaryDirectory() as tmp:
        for width, expected in EXPECTED_COUNTS.items():
            transcript = Path(tmp) / f"ok-{width}.jsonl"
            dut = _FakeDut(width)
            # Garbage in the two knobs the randomized testbench reads: the
            # exhaustive one must take its bounds from the WIDTH alone.
            exc = _run_testbench(tb, dut, transcript,
                                 CROSS_CHECK_CASES="3", CROSS_CHECK_SEED="not-a-seed")
            check(f"WIDTH={width}: correct DUT passes", exc is None, repr(exc))
            rows = [json.loads(line) for line in transcript.read_text().splitlines()]
            check(f"WIDTH={width}: transcript holds {expected} lines despite "
                  "CROSS_CHECK_CASES=3", len(rows) == expected, str(len(rows)))
            check(f"WIDTH={width}: `case` counts up from 0",
                  [row["case"] for row in rows] == list(range(expected)))
            check(f"WIDTH={width}: transcript vectors are the enumeration, in order",
                  [(r["mod"], r["base"], r["exp"]) for r in rows] == _brute_force_domain(width))
            check(f"WIDTH={width}: every line carries width, got == want == pow()",
                  all(r["width"] == width and r["got"] == r["want"]
                      == pow(r["base"], r["exp"], r["mod"]) for r in rows))
            check(f"WIDTH={width}: DUT reset once", dut.reset_count == 1, str(dut.reset_count))
            first = transcript.read_text().splitlines()[0]
            check(f"WIDTH={width}: line is the seven sorted keys of cross_check_tb.py",
                  list(json.loads(first)) == VECTOR_KEYS
                  and first == json.dumps(json.loads(first), sort_keys=True), first)
            # No CROSS_CHECK_CASES / CROSS_CHECK_SEED at all.
            bare = Path(tmp) / f"bare-{width}.jsonl"
            exc = _run_testbench(tb, _FakeDut(width), bare)
            check(f"WIDTH={width}: runs with neither CROSS_CHECK_CASES nor "
                  "CROSS_CHECK_SEED set", exc is None, repr(exc))
            check(f"WIDTH={width}: two runs write byte-identical transcripts",
                  exc is None and bare.read_bytes() == transcript.read_bytes())

        # One wrong result anywhere in the domain fails the test, and the
        # transcript still records every vector with that one mismatching.
        wrong = (13, 12, 7)  # (mod, base, exp): 12**7 % 13 == 12

        def off_by_one(base, exp, mod):
            good = pow(base, exp, mod)
            return (good + 1) % mod if (mod, base, exp) == wrong else good

        transcript = Path(tmp) / "mismatch.jsonl"
        exc = _run_testbench(tb, _FakeDut(4, off_by_one), transcript)
        check("one wrong result fails the test with an AssertionError",
              isinstance(exc, AssertionError), repr(exc))
        check("the assertion names the count and the WIDTH",
              "1/1904 mismatches at WIDTH=4" in str(exc), str(exc))
        rows = [json.loads(line) for line in transcript.read_text().splitlines()]
        bad = [(r["mod"], r["base"], r["exp"]) for r in rows if r["got"] != r["want"]]
        check("the transcript is complete and records exactly that mismatch",
              len(rows) == 1904 and bad == [wrong], f"rows={len(rows)} bad={bad}")

        for width in (6, 16):
            transcript = Path(tmp) / f"refused-{width}.jsonl"
            dut = _FakeDut(width)
            exc = _run_testbench(tb, dut, transcript)
            check(f"WIDTH={width}: testbench refuses the run",
                  isinstance(exc, ValueError) and str(width) in str(exc), repr(exc))
            check(f"WIDTH={width}: refused before any transcript or reset",
                  not transcript.exists() and dut.reset_count == 0)


def test_cli_exhaustive_runs() -> None:
    """`--exhaustive` against the stub klt: module, count, default WIDTHs."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))

        kept = Path(tmp) / "kept"
        proc = _cli(["--exhaustive", "--widths", "4", "--transcript-dir", str(kept)],
                    stub_bin, _scratch(Path(tmp), "scratch-w4"))
        out = proc.stdout
        check("--exhaustive --widths 4 exits 0", proc.returncode == 0,
              f"rc={proc.returncode} {proc.stderr[-300:]}")
        check("WIDTH=4 reports 1904 vectors, 0 mismatches",
              "WIDTH=4: PASS -- 1904/1904 match, 0 mismatches (exhaustive in-domain)" in out,
              out[-400:])
        check("TOTAL reports 1904", "TOTAL: 1904/1904 match, 0 mismatches" in out, out[-300:])
        check("header names the mode, not a case count or seed",
              "widths: [4]  mode: exhaustive in-domain" in out
              and "cases/width" not in out and "base seed" not in out, out[:600])
        request_path = kept / "klt-width4" / "request.json"
        request = json.loads(request_path.read_text()) if request_path.is_file() else {}
        check("request names the exhaustive testbench module",
              request.get("testbench", {}).get("module") == TB_MODULE,
              str(request.get("testbench")))
        check("request search_path holds that module",
              (Path(request.get("testbench", {}).get("search_path", "/nonexistent"))
               / f"{TB_MODULE}.py").is_file())
        check("request still elaborates WIDTH=4 with a pinned cocotb seed",
              request.get("parameters") == {"WIDTH": 4}
              and request.get("options", {}).get("random_seed") == 20260807004,
              str(request.get("options")))
        transcript = kept / "width-4.jsonl"
        check("transcript holds the closed-form 1904 lines",
              transcript.is_file() and len(transcript.read_text().splitlines()) == 1904)

        # No --widths: WIDTH 4 and 5, never the randomized 4/6/8/16.
        proc = _cli(["--exhaustive"], stub_bin, _scratch(Path(tmp), "scratch-default"))
        out = proc.stdout
        check("--exhaustive without --widths exits 0", proc.returncode == 0,
              f"rc={proc.returncode} {proc.stderr[-300:]}")
        check("--exhaustive without --widths runs WIDTH 4 and 5",
              "widths: [4, 5]" in out
              and "WIDTH=4: PASS -- 1904/1904 match" in out
              and "WIDTH=5: PASS -- 15840/15840 match" in out, out[-500:])
        check("--exhaustive without --widths runs no other WIDTH",
              not any(f"WIDTH={w}:" in out for w in (6, 8, 16)), out[-500:])
        check("TOTAL reports 17744 across both",
              "TOTAL: 17744/17744 match, 0 mismatches across WIDTH=[4, 5]" in out, out[-300:])


def test_cli_wrong_transcript_length_fails() -> None:
    """Fewer or more lines than the closed-form count fails the run."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))
        for mode, needle in (
            ("none", "no transcript written (expected 1904 vectors)"),
            ("short", "transcript has 1902 vectors, expected 1904"),
            ("long", "transcript has 1906 vectors, expected 1904"),
        ):
            proc = _cli(["--exhaustive", "--widths", "4"], stub_bin,
                        _scratch(Path(tmp), f"scratch-{mode}"),
                        extra_env={"STUB_TRANSCRIPT": mode})
            check(f"{mode} exhaustive transcript exits 1", proc.returncode == 1,
                  f"rc={proc.returncode}")
            check(f"{mode} exhaustive transcript names the gap",
                  needle in proc.stdout, proc.stdout[-300:])
            check(f"{mode} exhaustive transcript is not reported as a pass",
                  "WIDTH=4: FAIL" in proc.stdout and "RESULT: FAIL" in proc.stdout,
                  proc.stdout[-300:])


def test_cli_usage_errors_run_nothing() -> None:
    """Flag conflicts and unsupported WIDTHs stop before any `klt` call."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp), RECORDING_KLT)
        call_log = Path(tmp) / "klt-calls.log"
        for index, (label, args, needle) in enumerate((
            ("--mint-record", ["--mint-record", "--author", "a (issue #670)"], "--mint-record"),
            ("--cases", ["--cases", "10"], "--cases"),
            ("--cases at its default value", ["--cases", "500"], "--cases"),
            ("--seed", ["--seed", "1"], "--seed"),
            ("--seed at its default value", ["--seed", "20260807"], "--seed"),
            ("WIDTH=6", ["--widths", "6"], "6"),
            ("WIDTH=16 beside a supported one", ["--widths", "4", "16"], "16"),
            ("WIDTH=3", ["--widths", "3"], "3"),
        )):
            scratch = _scratch(Path(tmp), f"scratch-{index}")
            proc = _cli(["--exhaustive", *args], stub_bin, scratch,
                        extra_env={"KLT_CALL_LOG": str(call_log)})
            check(f"--exhaustive with {label} exits 2 (usage error)",
                  proc.returncode == 2, f"rc={proc.returncode} {proc.stdout[-200:]}")
            check(f"--exhaustive with {label} prints a usage message naming it",
                  proc.stderr.startswith("usage:") and "--exhaustive" in proc.stderr
                  and needle in proc.stderr.splitlines()[-1], proc.stderr[-300:])
            check(f"--exhaustive with {label} invokes no klt",
                  not call_log.exists(),
                  call_log.read_text() if call_log.exists() else "")
            check(f"--exhaustive with {label} creates no build root",
                  _build_root(scratch) is None)


def test_cli_default_run_unchanged() -> None:
    """Without `--exhaustive` the run is the randomized one, as before."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))

        proc = _cli([], stub_bin, _scratch(Path(tmp), "scratch-noflags"))
        out = proc.stdout
        check("no-flag run exits 0", proc.returncode == 0,
              f"rc={proc.returncode} {proc.stderr[-300:]}")
        check("no-flag header line unchanged",
              "widths: [4, 6, 8, 16]  cases/width: 500  base seed: 20260807\n" in out,
              out[:600])
        for width in (4, 6, 8, 16):
            line = (f"WIDTH={width}: PASS -- 500/500 match, 0 mismatches "
                    f"(seed={20260807000 + width})\n")
            check(f"no-flag WIDTH={width} counts line unchanged", line in out, out[-500:])
        check("no-flag run does not run WIDTH=5", "WIDTH=5:" not in out, out[-500:])

        kept = Path(tmp) / "kept"
        proc = _cli(["--widths", "4", "--cases", "5", "--seed", "7",
                     "--transcript-dir", str(kept)],
                    stub_bin, _scratch(Path(tmp), "scratch-explicit"))
        check("explicit --cases/--seed run exits 0", proc.returncode == 0,
              f"rc={proc.returncode} {proc.stderr[-300:]}")
        check("explicit --cases/--seed still honoured",
              "widths: [4]  cases/width: 5  base seed: 7\n" in proc.stdout
              and "WIDTH=4: PASS -- 5/5 match, 0 mismatches (seed=7004)\n" in proc.stdout,
              proc.stdout[-400:])
        request_path = kept / "klt-width4" / "request.json"
        request = json.loads(request_path.read_text()) if request_path.is_file() else {}
        check("default request still names the randomized testbench module",
              request.get("testbench", {}).get("module") == "cross_check_tb",
              str(request.get("testbench")))
    check("build_request() default module unchanged",
          cross_check.build_request(4, 1)["testbench"]["module"] == "cross_check_tb")
    check("mint_record still pins the randomized testbench",
          cross_check.TESTBENCH_SOURCE.name == "cross_check_tb.py")


def main() -> int:
    test_domain_count_and_order()
    test_testbench_transcript_and_refusals()
    test_cli_exhaustive_runs()
    test_cli_wrong_transcript_length_fails()
    test_cli_usage_errors_run_nothing()
    test_cli_default_run_unchanged()
    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
