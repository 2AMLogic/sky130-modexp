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
   `AttributeError` traceback from `envelope.get`. That evidence is
   whatever the attempt wrote (issue #1868): the run dir, and the
   transcript too when klt wrote one before answering -- kept and listed,
   where a run that wrote none lists the run dir alone.
6. `run_width()`'s `first_mismatch` is opt-in (issue #840), checked
   in-process because the CLI never asks for the key: with
   `include_first_mismatch=True` the summary names the earliest wrong row,
   off the scan that counted the mismatches (`None` with nothing wrong or no
   transcript), and is otherwise the default summary; without it the
   summary carries no such key, so the gate, a mint and the archived
   candidate runner serialize the keys they always did.
7. A transcript whose last row is cut off fails its WIDTH even under a
   passing klt verdict, and keeps it (issue #1921). Reading the row raises
   before the WIDTH has a summary; the `JSONDecodeError` still propagates
   and the run exits 1, but the cleanup no longer takes the run for green:
   that WIDTH's run dir and the transcript, partial row included, are kept
   and listed, while a WIDTH that passed before it is still removed.
   `--transcript-dir` keeps everything, as it always did.
8. A WIDTH that passes beside one with no verdict is a red gate in either
   order (issue #1921): success is every requested WIDTH passing, and the
   no-verdict WIDTH has no summary to be counted among the ones that ran.

`--mint-record` is intentionally not exercised here: it runs only on an
all-pass gate (`overall_ok`), so the keep-failing-artifacts cleanup path can
never race it -- the transcripts it stores are copied before `finally`, and
its staging dir lives under REPO_ROOT, never inside the build root.

Usage: python3 verification/test_cross_check_fail.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cross_check  # noqa: E402
from _check import check, failures  # noqa: E402
from _exec_stub import write_executable  # noqa: E402

# A `klt` that answers `--version`, then for `functional-verification` reads
# the request's WIDTH from the `-o` run dir, writes the transcript the real
# testbench would (`CROSS_CHECK_TRANSCRIPT`), prints the response envelope on
# stdout and exits 0/3 per $STUB_VERDICT. The failing envelope carries the
# fields `parse_results_xml` produces for a failed testcase (name, status,
# error_type, error_message) -- exactly what the fix must surface. A
# $STUB_VERDICT of `list` / `null` prints valid JSON that is not an object
# and exits 3 instead (issue #753) -- after the transcript $STUB_TRANSCRIPT
# asks for is written, as a klt that simulated and then lost its verdict
# would (issue #1868). $STUB_MISMATCH_AT is a comma-separated list of the
# case indices whose rows differ; empty for none. A $STUB_TRANSCRIPT of
# `partial` writes every row and then cuts the last one off before its
# closing brace and newline (issue #1921). $STUB_VERDICT and
# $STUB_TRANSCRIPT both take a `:<WIDTH>` suffix that gives the value to
# that WIDTH alone and a plain passing run's to the rest.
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

def scoped(spec, plain):
    """`<value>:<WIDTH>` is <value> at that WIDTH and `plain` at any other."""
    value, _, only = spec.partition(":")
    return value if not only or width == int(only) else plain

verdict = scoped(os.environ["STUB_VERDICT"], "pass")  # pass|fail|list|null
wrong_at = {int(x) for x in os.environ["STUB_MISMATCH_AT"].split(",") if x}

tmode = scoped(os.environ["STUB_TRANSCRIPT"], "full")  # full|none|short|long|partial
rows = {"full": cases, "none": -1, "short": max(cases - 2, 0), "long": cases + 2,
        "partial": cases}[tmode]
if tmode == "none":
    rows = 0
f = open(transcript, "w") if tmode != "none" else None
if f is not None:
    for i in range(rows):
        got = f"mismatch-{i}" if (verdict == "fail" and i in wrong_at) else "ok"
        f.write(json.dumps({"width": width, "case": i, "got": got, "want": "ok"}) + "\n")
    f.close()
if tmode == "partial":
    os.truncate(transcript, os.path.getsize(transcript) - len("}\n"))

if verdict in ("list", "null"):
    print("[]" if verdict == "list" else "null")
    sys.exit(3)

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
sys.stderr.write(os.environ["STUB_STDERR"])
sys.exit(3)
'''

# Every input `STUB_KLT` reads, at the value of a plain passing run. Both
# launch paths -- `_cli` and the in-process `run_width` case -- lay all five
# over the inherited environment and the stub reads each one directly, so the
# ambient shell cannot steer a run; a case overrides only what it is about.
STUB_DEFAULTS = {
    "STUB_VERDICT": "pass",
    "STUB_FAIL_MESSAGE": "unreached",
    "STUB_STDERR": "",
    "STUB_MISMATCH_AT": "",
    "STUB_TRANSCRIPT": "full",
}

# `_tool_versions` runs `iverilog -V` with check=True before anything else.
STUB_IVERILOG = '''#!/usr/bin/env python3
import sys
if sys.argv[1:2] == ["-V"]:
    print("Icarus Verilog 0.0-stub")
sys.exit(0)
'''


def _stub_bin(tmp: Path, klt: str = STUB_KLT) -> Path:
    stub_bin = tmp / "stub-bin"
    write_executable(stub_bin / "klt", klt)
    write_executable(stub_bin / "iverilog", STUB_IVERILOG)
    return stub_bin


def _scratch(tmp: Path, name: str) -> Path:
    scratch = tmp / name
    scratch.mkdir()
    return scratch


def _cli(
    args: list[str], stub_bin: Path, scratch: Path, extra_env: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
    # `$KLT` pins the stub: `resolve_klt()` prefers the `klt` beside the
    # running interpreter (an in-checkout `.venv`) over `$PATH`, which would
    # drive the real klt instead of this stub (issue #580).
    env = {
        **os.environ,
        **STUB_DEFAULTS,
        "PATH": f"{stub_bin}{os.pathsep}{os.environ['PATH']}",
        "KLT": str(stub_bin / "klt"),
        "CROSS_CHECK_NO_REEXEC": "1",
        "TMPDIR": str(scratch),  # `mkdtemp` build root lands where the test can inspect it
    }
    env.update(extra_env or {})
    return subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "cross_check.py"), *args],
        capture_output=True, text=True, env=env,
    )


def _check_incomplete_transcripts_fail(
    args: list[str], expected: int, stub_bin: Path, tmp: Path
) -> None:
    """A WIDTH=4 run whose transcript is missing, short or overlong fails,
    and reports the rows it observed (issue #418).

    The randomized and the exhaustive suite both call this (issue #2013).
    `args` is the caller's command line for WIDTH=4 alone. `expected` is the
    vector count that command line requires: the caller states it, and it is
    never read back from the driver. The stub writes no file, two rows fewer
    or two rows more. Each of the three is its own run, in its own scratch
    directory under `tmp`.

    Every run must exit 1, name its gap and print both failure verdicts. The
    WIDTH line sets the observed rows against `expected`; TOTAL counts the
    observed rows alone. No line may report `expected` of `expected`.
    """
    for mode, observed, gap in (
        ("none", 0, f"no transcript written (expected {expected} vectors)"),
        ("short", expected - 2, f"transcript has {expected - 2} vectors, expected {expected}"),
        ("long", expected + 2, f"transcript has {expected + 2} vectors, expected {expected}"),
    ):
        proc = _cli(args, stub_bin, _scratch(tmp, f"scratch-{mode}"),
                    extra_env={"STUB_TRANSCRIPT": mode})
        out = proc.stdout
        check(f"{mode} transcript exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check(f"{mode} transcript names the gap", f"INCOMPLETE: {gap})\n" in out, out[-600:])
        check(f"{mode} transcript fails WIDTH=4 on {observed}/{expected}",
              f"WIDTH=4: FAIL -- {observed}/{expected} match, 0 mismatches (" in out,
              out[-600:])
        check(f"{mode} transcript totals the {observed} vectors observed",
              f"TOTAL: {observed}/{observed} match, 0 mismatches across WIDTH=[4]\n" in out,
              out[-600:])
        check(f"{mode} transcript reports RESULT: FAIL, never PASS",
              "RESULT: FAIL\n" in out and "RESULT: PASS" not in out, out[-600:])
        check(f"{mode} transcript is not reported as {expected}/{expected}",
              f"{expected}/{expected} match" not in out, out[-600:])


def _build_root(scratch: Path) -> Path | None:
    return min(scratch.glob("modexp-cross-check-*"), default=None)


KEEP_HEADING = "\n(failing-run artifacts kept -- diagnose before deleting):\n"


def _check_kept(label: str, out: str, root: Path, names: list[str]) -> None:
    """`names`, in sorted order, are all that is left in `root` and all that
    the run's closing keep note lists.

    The directory and the report are each compared with `names`, never with
    each other. The report is the heading, then one indented path per name
    and nothing after it, with no path under `root` listed above the
    heading. It is compared as text, not line by line, so a line break
    inside `root` cannot hide a path.
    """
    kept = sorted(path.name for path in root.iterdir())
    check(f"{label}: the build root holds exactly {', '.join(names)}",
          kept == names, repr(kept))
    before, heading, listing = out.partition(KEEP_HEADING)
    check(f"{label}: the keep note lists exactly {', '.join(names)}, after its heading",
          bool(heading)
          and listing == "".join(f"  {root / name}\n" for name in names)
          and f"  {root}" not in before, out)


def test_failing_width_keeps_evidence_and_prints_detail() -> None:
    """WIDTH=4 passes, WIDTH=8 fails: exit 1, counts unchanged, detail
    printed, failing run's evidence kept, passing run's evidence deleted."""
    with tempfile.TemporaryDirectory() as tmp:
        # The scratch dir is named after the failing run dir, so a listing
        # check that matched `klt-width8` anywhere in a path would count the
        # transcript's line too (issue #1964). Its name also breaks the line,
        # so every listed path spans two (issue #1990).
        scratch = _scratch(Path(tmp), "klt-width8\nscratch")
        stub_bin = _stub_bin(Path(tmp))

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
            check("failing run dir kept", (root / "klt-width8").is_dir())
            check("failing transcript kept", (root / "width-8.jsonl").is_file())
            _check_kept("mixed run", out, root, ["klt-width8", "width-8.jsonl"])


def test_all_pass_cleans_up_unchanged() -> None:
    """All-pass run: exit 0, no diagnosability output, build root removed."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch = _scratch(Path(tmp), "scratch")
        stub_bin = _stub_bin(Path(tmp))

        proc = _cli(["--widths", "4", "--cases", "3"], stub_bin, scratch)
        check("all-pass run exits 0", proc.returncode == 0, f"rc={proc.returncode}")
        check("all-pass run reports PASS",
              "WIDTH=4: PASS -- 3/3 match, 0 mismatches" in proc.stdout
              and "RESULT: PASS" in proc.stdout, proc.stdout[-300:])
        check("no failing-testcase output on a green run",
              "failing testcase(s)" not in proc.stdout, proc.stdout[-300:])
        check("no keep note on a green run",
              "(failing-run artifacts kept" not in proc.stdout, proc.stdout[-300:])
        check("build root fully removed on a green run", _build_root(scratch) is None)


def test_incomplete_transcripts_fail() -> None:
    """Missing / short / overlong transcripts fail the RTL driver (issue #418)."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))
        _check_incomplete_transcripts_fail(
            ["--widths", "4", "--cases", "3"], 3, stub_bin, Path(tmp))
        # Reused dir: a prior run's transcript must not satisfy a run that writes none.
        reuse = Path(tmp) / "reuse"
        reuse.mkdir()
        scratch = _scratch(Path(tmp), "scratch-reuse")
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
        stub_bin = _stub_bin(Path(tmp))

        scratch = _scratch(Path(tmp), "scratch-zero")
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
        root = _build_root(scratch)
        check("--cases 0 keeps the run's evidence for diagnosis",
              root is not None and (root / "width-4.jsonl").is_file())
        check("--cases 0: no traceback", "Traceback" not in proc.stderr, proc.stderr[-300:])

        scratch = _scratch(Path(tmp), "scratch-negative")
        proc = _cli(["--widths", "4", "--cases", "-1"], stub_bin, scratch)
        check("--cases -1 still exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("--cases -1 prints no 'RESULT: PASS'", "RESULT: PASS" not in proc.stdout,
              proc.stdout[-200:])
        check("--cases -1 names the cause",
              "INCOMPLETE: no vectors observed (expected -1)" in proc.stdout, proc.stdout[-400:])

        scratch = _scratch(Path(tmp), "scratch-one")
        proc = _cli(["--widths", "4", "--cases", "1"], stub_bin, scratch)
        check("--cases 1 exits 0", proc.returncode == 0, f"rc={proc.returncode}")
        check("--cases 1 reports WIDTH=4: PASS on 1/1",
              "WIDTH=4: PASS -- 1/1 match, 0 mismatches" in proc.stdout, proc.stdout[-400:])
        check("--cases 1 reports RESULT: PASS", "RESULT: PASS" in proc.stdout, proc.stdout[-200:])


def test_non_object_stdout_is_a_handled_failure() -> None:
    """klt exits 3 with valid JSON that is not an object: no verdict, so the
    WIDTH fails by name through the shared runner's `KltInvocationError`
    (issue #753) -- never an `AttributeError` traceback from `envelope.get`
    -- and the run's evidence is kept like any other no-verdict run.

    The evidence is what the attempt wrote before it answered (issue #1868):
    `list` answers with no transcript on disk, and keeps and lists the run
    dir alone; `null` answers after a one-row transcript, which is kept and
    listed beside the run dir."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))
        for mode, printed, transcript_mode in (
            ("list", "list", "none"),
            ("null", "NoneType", "short"),
        ):
            scratch = _scratch(Path(tmp), f"scratch-{mode}")
            proc = _cli(["--widths", "4", "--cases", "3"], stub_bin, scratch,
                        extra_env={"STUB_VERDICT": mode,
                                   "STUB_TRANSCRIPT": transcript_mode})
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
            root = _build_root(scratch)
            check(f"{mode} stdout keeps the run's evidence for diagnosis",
                  root is not None and (root / "klt-width4" / "request.json").is_file())
            if root is None:
                continue
            transcript = root / "width-4.jsonl"
            if transcript_mode == "none":
                _check_kept(f"{mode} stdout, no transcript written", out, root,
                            ["klt-width4"])
            else:
                rows = transcript.read_text().splitlines() if transcript.is_file() else None
                check(f"{mode} stdout, transcript written first: its one row is kept",
                      rows is not None and len(rows) == 1, repr(rows))
                _check_kept(f"{mode} stdout, transcript written first", out, root,
                            ["klt-width4", "width-4.jsonl"])


def test_partial_last_row_keeps_its_width() -> None:
    """WIDTH=4 passes. WIDTH=8 gets a passing klt reply too, but the last
    row of its transcript is cut off, so reading it raises before the WIDTH
    has a summary (issue #1921). The error still propagates and the run
    exits 1; what changes is the cleanup, which used to take a run that
    never reached a failing branch for a green one and delete all of it."""
    args = ["--widths", "4", "8", "--cases", "3"]
    cut = {"STUB_TRANSCRIPT": "partial:8"}

    # WIDTH=8's three rows as the stub writes them, short of the last one's
    # closing brace and newline.
    partial = "".join(
        json.dumps({"width": 8, "case": i, "got": "ok", "want": "ok"}) + "\n"
        for i in range(3)
    )[: -len("}\n")]

    def check_partial(label: str, transcript: Path) -> None:
        text = transcript.read_text() if transcript.is_file() else None
        check(f"{label}: the transcript is kept byte for byte, its last row still cut off",
              text == partial, repr(text))

    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))

        scratch = _scratch(Path(tmp), "scratch")
        proc = _cli(args, stub_bin, scratch, extra_env=cut)
        out = proc.stdout
        check("partial row exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("partial row: the JSONDecodeError propagates",
              "json.decoder.JSONDecodeError" in proc.stderr, proc.stderr[-300:])
        check("partial row: the WIDTH before it is reported as the pass it was",
              "WIDTH=4: PASS -- 3/3 match, 0 mismatches" in out, out[-400:])
        check("partial row: no verdict line for its own WIDTH and no RESULT",
              "WIDTH=8:" not in out and "RESULT:" not in out, out[-400:])
        root = _build_root(scratch)
        check("partial row: build root kept for diagnosis", root is not None)
        if root is not None:
            check("partial row: its run dir is kept",
                  (root / "klt-width8" / "request.json").is_file())
            check_partial("partial row", root / "width-8.jsonl")
            _check_kept("partial row", out, root, ["klt-width8", "width-8.jsonl"])

        # An explicit --transcript-dir keeps every WIDTH's files, pass or
        # not, and builds nothing in a temp dir -- unchanged.
        kept = Path(tmp) / "kept"
        scratch = _scratch(Path(tmp), "scratch-kept")
        proc = _cli([*args, "--transcript-dir", str(kept)], stub_bin, scratch,
                    extra_env=cut)
        out = proc.stdout
        check("partial row, --transcript-dir: exits 1 on the same error",
              proc.returncode == 1 and "json.decoder.JSONDecodeError" in proc.stderr,
              f"rc={proc.returncode} {proc.stderr[-300:]}")
        check("partial row, --transcript-dir: both WIDTHs' run dirs and transcripts are kept",
              all((kept / name).exists() for name in
                  ("klt-width4", "width-4.jsonl", "klt-width8", "width-8.jsonl")),
              repr(sorted(p.name for p in kept.iterdir()) if kept.is_dir() else None))
        check_partial("partial row, --transcript-dir", kept / "width-8.jsonl")
        check("partial row, --transcript-dir: the directory is named, not a keep list",
              f"(build artifacts kept at {kept.resolve()})" in out
              and "(failing-run artifacts kept" not in out, out[-400:])
        check("partial row, --transcript-dir: no temp build root is made",
              _build_root(scratch) is None)


def test_pass_beside_no_verdict_is_red_in_either_order() -> None:
    """One WIDTH passes and the other gets no verdict (klt answers `null`
    after writing its transcript). The no-verdict WIDTH has no summary, so a
    gate that compared the passes against the WIDTHs with one would read
    green (issue #1921): the run must report `RESULT: FAIL` and exit 1
    whichever WIDTH runs first, and keep the no-verdict WIDTH's evidence."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin = _stub_bin(Path(tmp))
        for order in (["4", "8"], ["8", "4"]):
            label = f"pass beside no verdict, --widths {' '.join(order)}"
            scratch = _scratch(Path(tmp), f"scratch-{'-'.join(order)}")
            proc = _cli(["--widths", *order, "--cases", "3"], stub_bin, scratch,
                        extra_env={"STUB_VERDICT": "null:8"})
            out = proc.stdout
            check(f"{label}: exits 1", proc.returncode == 1, f"rc={proc.returncode}")
            check(f"{label}: the passing WIDTH is reported",
                  "WIDTH=4: PASS -- 3/3 match, 0 mismatches" in out, out[-500:])
            check(f"{label}: the no-verdict WIDTH fails by name",
                  "WIDTH=8: FAIL -- `klt functional-verification` (WIDTH=8) exited 3 "
                  "without a response envelope on stdout" in out, out[-500:])
            check(f"{label}: RESULT is FAIL, never PASS",
                  "RESULT: FAIL" in out and "RESULT: PASS" not in out, out[-200:])
            check(f"{label}: no traceback", "Traceback" not in proc.stderr,
                  proc.stderr[-300:])
            root = _build_root(scratch)
            check(f"{label}: build root kept for diagnosis", root is not None)
            if root is not None:
                _check_kept(label, out, root, ["klt-width8", "width-8.jsonl"])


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
        klt = str(write_executable(stub_bin / "klt", STUB_KLT))
        build_root = Path(tmp) / "build"

        def run(options: dict | None = None, **env: str) -> dict:
            with patch.dict(os.environ, STUB_DEFAULTS, **env):
                return cross_check.run_width(8, 10, 11, build_root, klt, **(options or {}))

        opt_in = {"include_first_mismatch": True}

        plain = run(STUB_VERDICT="fail", STUB_MISMATCH_AT="3,5,7")
        named = run(opt_in, STUB_VERDICT="fail", STUB_MISMATCH_AT="3,5,7")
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
        clean = run(opt_in)
        check("opted in, nothing wrong: first_mismatch is None",
              clean["klt_pass"] and clean["mismatches"] == 0
              and clean["first_mismatch"] is None and clean["transcript_error"] is None,
              repr(clean))
        missing = run(opt_in, STUB_VERDICT="fail", STUB_TRANSCRIPT="none")
        check("opted in, no transcript: first_mismatch is None and the run is incomplete",
              missing["first_mismatch"] is None and missing["observed"] == 0
              and missing["transcript_error"] is not None, repr(missing))


def main() -> int:
    test_failing_width_keeps_evidence_and_prints_detail()
    test_all_pass_cleans_up_unchanged()
    test_incomplete_transcripts_fail()
    test_zero_cases_is_not_a_pass()
    test_non_object_stdout_is_a_handled_failure()
    test_partial_last_row_keeps_its_width()
    test_pass_beside_no_verdict_is_red_in_either_order()
    test_failing_tests_block_is_bounded()
    test_first_mismatch_is_opt_in()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
