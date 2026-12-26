#!/usr/bin/env python3
"""Self-test for `cross_check.py`'s failing-WIDTH diagnosability (issue #361).

Before the fix, a WIDTH whose klt verdict was not `pass` came back as bare
counts: the failing testcase name, cocotb's assertion text, klt's stderr and
the run dir klt wrote (`results_*.xml`, simulator logs) were all discarded by
the temp-build-root cleanup. This drives the real CLI as a subprocess against
a stubbed `klt` (+ stub `iverilog`, so nothing simulates) and asserts:

1. A run with one failing WIDTH (and one passing) exits 1 -- the counts line
   and RESULT/exit code are byte-for-byte the contract from before -- while
   the failing testcase name, its `error_type`/`error_message` and a bounded
   stderr tail are now printed, and that WIDTH's run dir + transcript survive
   the cleanup. A passing WIDTH's artifacts are still deleted: only failing
   evidence is kept.
2. An all-pass run exits 0 with no extra output and removes the whole build
   root, exactly as before.
3. `_failing_tests_block` stays bounded: a huge assertion message is
   tail-truncated to the same limit `klt_error_message` (in
   `_repo_utils`, issue #382) uses, keeping the end where the actual
   failure text is.
4. `--cases 0` is not a pass (issue #693). klt passes vacuously and the
   transcript is "complete" at 0 of 0, yet the WIDTH must not be reported
   `PASS`; the run prints `RESULT: FAIL`, exits 1 -- the gate `npm test`
   and CI read -- and names the cause (`no vectors observed`) so it cannot
   be mistaken for a short transcript. A negative `--cases` fails the same
   way.
5. klt exiting 3 with valid JSON that is not an object (`[]`, `null`) is no
   verdict (issue #753): the WIDTH fails by name through the shared
   runner's `KltInvocationError` -- its evidence kept -- never an
   `AttributeError` traceback from `envelope.get`.
6. `run_width()`'s `first_mismatch` is opt-in (issue #840), checked
   in-process because the CLI never asks for the key: with
   `include_first_mismatch=True` the summary names the earliest wrong row,
   off the scan that counted the mismatches (`None` with nothing wrong or no
   transcript), and is otherwise the default summary; without it the
   summary carries no such key, so the gate, a mint and the archived
   candidate runner serialize the keys they always did.

`--mint-record` is intentionally not exercised here: it runs only on an
all-pass gate (`overall_ok`), so the keep-failing-artifacts cleanup path can
never race it -- the transcripts it stores are copied before `finally`, and
its staging dir lives under REPO_ROOT, never inside the build root.

Usage: python3 verification/test_cross_check_fail.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cross_check  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def _write_exec(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


# A `klt` that answers `--version`, then for `functional-verification` reads
# the request's WIDTH from the `-o` run dir, writes the transcript the real
# testbench would (`CROSS_CHECK_TRANSCRIPT`), prints the response envelope on
# stdout and exits 0/3 per $STUB_VERDICT. The failing envelope carries the
# fields `parse_results_xml` produces for a failed testcase (name, status,
# error_type, error_message) -- exactly what the fix must surface. A
# $STUB_VERDICT of `list` / `null` prints valid JSON that is not an object
# and exits 3 instead, with no transcript (issue #753). $STUB_MISMATCH_AT is
# a comma-separated list of the case indices whose rows differ; empty for none.
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys

argv = sys.argv[1:]
if argv[:1] == ["--version"]:
    print("klt 0.0-stub")
    sys.exit(0)

out_dir = argv[argv.index("-o") + 1]
width = json.load(open(os.path.join(out_dir, "request.json")))["parameters"]["WIDTH"]
cases = int(os.environ["CROSS_CHECK_CASES"])
transcript = os.environ["CROSS_CHECK_TRANSCRIPT"]
verdict_spec = os.environ["STUB_VERDICT"]  # "pass" | "fail" | "fail:<WIDTH>" | "list" | "null"
if verdict_spec in ("list", "null"):
    print("[]" if verdict_spec == "list" else "null")
    sys.exit(3)
if verdict_spec.startswith("fail:"):
    verdict = "fail" if width == int(verdict_spec.split(":", 1)[1]) else "pass"
else:
    verdict = verdict_spec
wrong_at = {int(x) for x in os.environ.get("STUB_MISMATCH_AT", "").split(",") if x}

tmode = os.environ.get("STUB_TRANSCRIPT", "full")  # full|none|short|long
rows = {"full": cases, "none": -1, "short": max(cases - 2, 0), "long": cases + 2}[tmode]
if tmode == "none":
    rows = 0
f = open(transcript, "w") if tmode != "none" else None
if f is not None:
    for i in range(rows):
        got = f"mismatch-{i}" if (verdict == "fail" and i in wrong_at) else "ok"
        f.write(json.dumps({"width": width, "case": i, "got": got, "want": "ok"}) + "\n")
    f.close()

base = {
    "schema_version": 1, "engine": "icarus", "hdl_toplevel": "modexp",
    "testbench": "cross_check_tb", "coverage": None, "trace": None,
    "environment": {},
}
if verdict == "pass":
    base.update({
        "status": "pass", "test_count": 1, "passed_count": 1,
        "failed_count": 0, "skipped_count": 0,
        "tests": [{"name": "cross_check_tb.cross_check", "status": "passed",
                   "sim_time_ns": 1.0, "real_time_s": 0.1}],
    })
    print(json.dumps(base))
    sys.exit(0)

base.update({
    "status": "fail", "test_count": 1, "passed_count": 0,
    "failed_count": 1, "skipped_count": 0,
    "tests": [{"name": "cross_check_tb.cross_check", "status": "failed",
               "sim_time_ns": 1.0, "real_time_s": 0.1,
               "error_type": "AssertionError",
               "error_message": os.environ["STUB_FAIL_MESSAGE"]}],
})
print(json.dumps(base))
sys.stderr.write(os.environ.get("STUB_STDERR", ""))
sys.exit(3)
'''

# `_tool_versions` runs `iverilog -V` with check=True before anything else.
STUB_IVERILOG = '''#!/usr/bin/env python3
import sys
if sys.argv[1:2] == ["-V"]:
    print("Icarus Verilog 0.0-stub")
sys.exit(0)
'''


def _cli(
    args: list[str], stub_bin: Path, scratch: Path, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    # `$KLT` pins the stub: `resolve_klt()` prefers the `klt` beside the
    # running interpreter (an in-checkout `.venv`) over `$PATH`, which would
    # drive the real klt instead of this stub (issue #580).
    env = {
        **os.environ,
        "PATH": f"{stub_bin}{os.pathsep}{os.environ['PATH']}",
        "KLT": str(stub_bin / "klt"),
        "CROSS_CHECK_NO_REEXEC": "1",
        "STUB_VERDICT": "pass",
        "STUB_FAIL_MESSAGE": "unreached",
        "TMPDIR": str(scratch),  # `mkdtemp` build root lands where the test can inspect it
    }
    env.update(extra_env or {})
    return subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "cross_check.py"), *args],
        capture_output=True, text=True, env=env,
    )


def _build_root(scratch: Path) -> Path | None:
    roots = sorted(scratch.glob("modexp-cross-check-*"))
    return roots[0] if roots else None


STUB_ENV = ("STUB_VERDICT", "STUB_FAIL_MESSAGE", "STUB_STDERR", "STUB_MISMATCH_AT",
            "STUB_TRANSCRIPT")


@contextlib.contextmanager
def _stub_env(**values: str):
    """Export the stub `klt`'s variables for an in-process `run_width()`
    call -- the runner hands the child a copy of this process's environment
    -- with the same defaults `_cli` gives a CLI run, and put the ambient
    ones back after."""
    saved = {name: os.environ.get(name) for name in STUB_ENV}
    for name in STUB_ENV:
        os.environ.pop(name, None)
    os.environ.update({"STUB_VERDICT": "pass", "STUB_FAIL_MESSAGE": "unreached",
                       "STUB_TRANSCRIPT": "full", **values})
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def test_failing_width_keeps_evidence_and_prints_detail() -> None:
    """WIDTH=4 passes, WIDTH=8 fails: exit 1, counts unchanged, detail
    printed, failing run's evidence kept, passing run's evidence deleted."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "scratch"
        scratch.mkdir()
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        _write_exec(stub_bin / "klt", STUB_KLT)
        _write_exec(stub_bin / "iverilog", STUB_IVERILOG)

        proc = _cli(
            ["--widths", "4", "8", "--cases", "40"],
            stub_bin,
            scratch,
            extra_env={
                "STUB_VERDICT": "fail:8",  # only WIDTH=8 gets a failing verdict
                "STUB_FAIL_MESSAGE": "39/40 vectors match, 1 mismatch (seed=20260807008)",
                "STUB_STDERR": "STUB-KLT-STDERR-MARKER: cocotb assertion log tail\n",
                "STUB_MISMATCH_AT": "7",
            },
        )
        out = proc.stdout
        # 1. Gate verdict and exit code unchanged.
        check("mixed run exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("passing WIDTH counts line unchanged",
              "WIDTH=4: PASS -- 40/40 match, 0 mismatches" in out, out[-400:])
        check("failing WIDTH counts line unchanged",
              "WIDTH=8: FAIL -- 39/40 match, 1 mismatches" in out, out[-400:])
        check("failing WIDTH names klt status",
              "klt status='fail'" in out, out[-400:])
        check("RESULT: FAIL reported", "RESULT: FAIL" in out, out[-200:])

        # 2. klt's own verdict detail now surfaces (the fix's point).
        check("failing testcase name printed",
              "cross_check_tb.cross_check" in out, out[-600:])
        check("error_type printed", "AssertionError" in out, out[-600:])
        check("cocotb assertion text printed",
              "39/40 vectors match, 1 mismatch" in out, out[-600:])
        check("stderr tail printed",
              "STUB-KLT-STDERR-MARKER" in out, out[-600:])

        # 3. The failing run's evidence survives; the passing run's does not.
        root = _build_root(scratch)
        check("build root kept for diagnosis", root is not None)
        if root is not None:
            check("kept note printed",
                  "(failing-run artifacts kept -- diagnose before deleting):" in out,
                  out[-400:])
            check("failing run dir kept", (root / "klt-width8").is_dir())
            check("failing transcript kept", (root / "width-8.jsonl").is_file())
            check("passing run dir deleted", not (root / "klt-width4").exists())
            check("passing transcript deleted", not (root / "width-4.jsonl").exists())
            kept_lines = [
                line.strip()
                for line in out.splitlines()
                if line.strip().startswith(str(root)) and "klt-width8" in line
            ]
            check("kept run dir path printed", kept_lines == [str(root / "klt-width8")],
                  str(kept_lines))
            check("kept transcript path printed",
                  str(root / "width-8.jsonl") in out, out[-400:])


def test_all_pass_cleans_up_unchanged() -> None:
    """All-pass run: exit 0, no diagnosability output, build root removed."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch = Path(tmp) / "scratch"
        scratch.mkdir()
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        _write_exec(stub_bin / "klt", STUB_KLT)
        _write_exec(stub_bin / "iverilog", STUB_IVERILOG)

        proc = _cli(["--widths", "4", "--cases", "5"], stub_bin, scratch)
        check("all-pass run exits 0", proc.returncode == 0, f"rc={proc.returncode}")
        check("all-pass run reports PASS",
              "RESULT: PASS" in proc.stdout, proc.stdout[-200:])
        check("no failing-testcase output on a green run",
              "failing testcase(s)" not in proc.stdout, proc.stdout[-300:])
        check("no keep note on a green run",
              "(failing-run artifacts kept" not in proc.stdout, proc.stdout[-300:])
        check("build root fully removed on a green run", _build_root(scratch) is None)


def test_incomplete_transcripts_fail() -> None:
    """Missing / short / overlong transcripts fail the RTL driver (issue #418)."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        _write_exec(stub_bin / "klt", STUB_KLT)
        _write_exec(stub_bin / "iverilog", STUB_IVERILOG)
        for mode, needle in (
            ("none", "no transcript written"),
            ("short", "transcript has 1 vectors, expected 3"),
            ("long", "transcript has 5 vectors, expected 3"),
        ):
            scratch = Path(tmp) / f"scratch-{mode}"
            scratch.mkdir()
            proc = _cli(["--widths", "4", "--cases", "3"], stub_bin, scratch,
                        extra_env={"STUB_TRANSCRIPT": mode})
            check(f"{mode} transcript exits 1", proc.returncode == 1, f"rc={proc.returncode}")
            check(f"{mode} transcript names the gap", needle in proc.stdout, proc.stdout[-300:])
            check(f"{mode} transcript is not reported as 3/3",
                  "3/3 match" not in proc.stdout, proc.stdout[-300:])
        # Complete transcript still passes.
        scratch = Path(tmp) / "scratch-full"
        scratch.mkdir()
        proc = _cli(["--widths", "4", "--cases", "3"], stub_bin, scratch)
        check("complete transcript exits 0", proc.returncode == 0, proc.stdout[-300:])
        # Reused dir: a prior run's transcript must not satisfy a run that writes none.
        reuse = Path(tmp) / "reuse"
        reuse.mkdir()
        scratch = Path(tmp) / "scratch-reuse"
        scratch.mkdir()
        proc = _cli(["--widths", "4", "--cases", "3", "--transcript-dir", str(reuse)],
                    stub_bin, scratch)
        check("reuse: first run passes", proc.returncode == 0, proc.stdout[-300:])
        check("reuse: prior transcript left on disk", (reuse / "width-4.jsonl").is_file())
        proc = _cli(["--widths", "4", "--cases", "3", "--transcript-dir", str(reuse)],
                    stub_bin, scratch, extra_env={"STUB_TRANSCRIPT": "none"})
        check("reuse: stale transcript rejected", proc.returncode == 1 and
              "no transcript written" in proc.stdout, proc.stdout[-300:])


def test_zero_cases_is_not_a_pass() -> None:
    """A zero-case run observed nothing, so it is not evidence (issue #693):
    the real CLI must not print `WIDTH=4: PASS` or `RESULT: PASS` for it,
    must exit 1 with or without a failing klt verdict, and must name the
    cause. `--cases 1` is the smallest real run and still passes."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        _write_exec(stub_bin / "klt", STUB_KLT)
        _write_exec(stub_bin / "iverilog", STUB_IVERILOG)

        scratch = Path(tmp) / "scratch-zero"
        scratch.mkdir()
        proc = _cli(["--widths", "4", "--cases", "0"], stub_bin, scratch)
        out = proc.stdout
        check("--cases 0 exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("--cases 0 prints no 'WIDTH=4: PASS'", "WIDTH=4: PASS" not in out, out[-400:])
        check("--cases 0 prints no 'RESULT: PASS'", "RESULT: PASS" not in out, out[-200:])
        check("--cases 0 reports the WIDTH as FAIL on 0/0",
              "WIDTH=4: FAIL -- 0/0 match, 0 mismatches" in out, out[-400:])
        check("--cases 0 reports RESULT: FAIL", "RESULT: FAIL" in out, out[-200:])
        check("--cases 0 names the cause",
              "INCOMPLETE: no vectors observed (expected 0)" in out, out[-400:])
        check("--cases 0 is not described as a short transcript",
              "transcript has 0 vectors" not in out, out[-400:])
        check("--cases 0 keeps the run's evidence for diagnosis",
              _build_root(scratch) is not None
              and (_build_root(scratch) / "width-4.jsonl").is_file())
        check("--cases 0: no traceback", "Traceback" not in proc.stderr, proc.stderr[-300:])

        scratch = Path(tmp) / "scratch-negative"
        scratch.mkdir()
        proc = _cli(["--widths", "4", "--cases", "-1"], stub_bin, scratch)
        check("--cases -1 still exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("--cases -1 prints no 'RESULT: PASS'", "RESULT: PASS" not in proc.stdout,
              proc.stdout[-200:])
        check("--cases -1 names the cause",
              "INCOMPLETE: no vectors observed (expected -1)" in proc.stdout, proc.stdout[-400:])

        scratch = Path(tmp) / "scratch-one"
        scratch.mkdir()
        proc = _cli(["--widths", "4", "--cases", "1"], stub_bin, scratch)
        check("--cases 1 exits 0", proc.returncode == 0, f"rc={proc.returncode}")
        check("--cases 1 reports WIDTH=4: PASS on 1/1",
              "WIDTH=4: PASS -- 1/1 match, 0 mismatches" in proc.stdout, proc.stdout[-400:])
        check("--cases 1 reports RESULT: PASS", "RESULT: PASS" in proc.stdout, proc.stdout[-200:])


def test_non_object_stdout_is_a_handled_failure() -> None:
    """klt exits 3 with valid JSON that is not an object: no verdict, so the
    WIDTH fails by name through the shared runner's `KltInvocationError`
    (issue #753) -- never an `AttributeError` traceback from `envelope.get`
    -- and the run's evidence is kept like any other no-verdict run."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        _write_exec(stub_bin / "klt", STUB_KLT)
        _write_exec(stub_bin / "iverilog", STUB_IVERILOG)
        for mode, printed in (("list", "list"), ("null", "NoneType")):
            scratch = Path(tmp) / f"scratch-{mode}"
            scratch.mkdir()
            proc = _cli(["--widths", "4", "--cases", "3"], stub_bin, scratch,
                        extra_env={"STUB_VERDICT": mode})
            out = proc.stdout
            check(f"{mode} stdout exits 1", proc.returncode == 1, f"rc={proc.returncode}")
            check(f"{mode} stdout fails the WIDTH by name",
                  "WIDTH=4: FAIL -- `klt functional-verification` (WIDTH=4) exited 3 "
                  f"without a response envelope on stdout: klt printed {printed}, "
                  "not a response envelope" in out, out[-400:])
            check(f"{mode} stdout ends with FATAL: no WIDTH runs completed (the existing no-verdict contract)",
                  "FATAL: no WIDTH runs completed" in out and "RESULT:" not in out, out[-200:])
            check(f"{mode} stdout prints no WIDTH=4: PASS", "WIDTH=4: PASS" not in out, out[-400:])
            check(f"{mode} stdout: no traceback", "Traceback" not in proc.stderr, proc.stderr[-300:])
            check(f"{mode} stdout keeps the run's evidence for diagnosis",
                  _build_root(scratch) is not None
                  and (_build_root(scratch) / "klt-width4" / "request.json").is_file())


def test_failing_tests_block_is_bounded() -> None:
    """`_failing_tests_block` tail-truncates to `klt_error_message`'s limit."""
    huge = "x" * 5000 + "the-actual-failure"
    entries = [{
        "name": "cross_check_tb.cross_check",
        "error_type": "AssertionError",
        "error_message": huge,
    }]
    block = cross_check._failing_tests_block(entries)
    check("block bounded to the shared limit",
          len(block) <= 600, f"len={len(block)}")
    check("block keeps the end (where the failure text is)",
          block.endswith("the-actual-failure"), block[-60:])
    check("block carries the testcase name prefix",
          "cross_check_tb.cross_check" in block, block[:80])
    empty = cross_check._failing_tests_block([])
    check("no failing entries renders empty", empty == "", repr(empty))


def test_first_mismatch_is_opt_in() -> None:
    """`run_width()`'s `include_first_mismatch` (issue #840). Driven
    in-process against the stub `klt`: the CLI itself never asks for the
    key, the mutant check does."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = Path(tmp) / "stub-bin"
        stub_bin.mkdir()
        klt = str(_write_exec(stub_bin / "klt", STUB_KLT))
        build_root = Path(tmp) / "build"

        def run(*, include: bool = False, **env: str) -> dict:
            with _stub_env(**env):
                return cross_check.run_width(
                    8, 10, 11, build_root, klt, include_first_mismatch=include
                )

        plain = run(STUB_VERDICT="fail", STUB_MISMATCH_AT="3,5,7")
        named = run(STUB_VERDICT="fail", STUB_MISMATCH_AT="3,5,7", include=True)
        check("three wrong rows: the default summary counts them and names none",
              plain["mismatches"] == 3 and "first_mismatch" not in plain,
              repr(sorted(plain)))
        check("opting in names the earliest wrong row",
              named.get("first_mismatch") == {"width": 8, "case": 3, "got": "mismatch-3",
                                              "want": "ok"},
              repr(named.get("first_mismatch")))
        check("opting in changes nothing else in the summary",
              {k: v for k, v in named.items() if k != "first_mismatch"} == plain,
              repr(named))
        clean = run(include=True)
        check("opted in, nothing wrong: first_mismatch is None",
              clean["klt_pass"] and clean["mismatches"] == 0
              and clean["first_mismatch"] is None and clean["transcript_error"] is None,
              repr(clean))
        missing = run(STUB_VERDICT="fail", STUB_TRANSCRIPT="none", include=True)
        check("opted in, no transcript: first_mismatch is None and the run is incomplete",
              missing["first_mismatch"] is None and missing["observed"] == 0
              and missing["transcript_error"] is not None, repr(missing))


def main() -> int:
    test_failing_width_keeps_evidence_and_prints_detail()
    test_all_pass_cleans_up_unchanged()
    test_incomplete_transcripts_fail()
    test_zero_cases_is_not_a_pass()
    test_non_object_stdout_is_a_handled_failure()
    test_failing_tests_block_is_bounded()
    test_first_mismatch_is_opt_in()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
