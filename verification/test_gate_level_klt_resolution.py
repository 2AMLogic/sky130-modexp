#!/usr/bin/env python3
"""Self-test for `gate_level_cross_check.py`'s `klt` usage (issues #382, #492).

The `$KLT` / interpreter-adjacent / `$PATH` precedence legs this file used
to carry now live with the one implementation they test,
`_repo_utils.resolve_klt()` (see `verification/test_repo_utils.py`; issue
#382 consolidated the two drivers' line-identical private copies). What
stays here is the part specific to this script: `resolve_pdk_verilog()`
must drive the `klt pdk find` query through whatever binary the shared
resolver returns, and derive the cell-model verilog paths from its JSON
answer.

The leg is exercised by a stub `klt` whose `pdk find` output carries a
distinguishable sentinel `version` and `libs_ref`, reached via `$KLT` --
the documented pin-check recipe (`docs/environment.md`'s `KLT` row) --
so the test also pins the exact `pdk find` subcommand shape.

Issue #492 adds the `--compare-rtl` legs. They drive the driver's `main()`
end to end against the same stub -- its `functional-verification` leg
copies `$STUB_TRANSCRIPT_SOURCE` to `$CROSS_CHECK_TRANSCRIPT` (the file
the real testbench writes) and prints a passing envelope, so nothing
simulates -- and pin the display path of the RTL reference. Before the fix
both comparison messages called `rtl_path.relative_to(REPO_ROOT)`
unconditionally, so an absolute reference outside the checkout (a scratch
`--transcript-dir`, the documented "diff two runs" workflow) crashed an
already-decided comparison with a `ValueError` instead of printing the
verdict:

1. identical bytes, absolute reference outside the checkout ->
   `transcript is BYTE-IDENTICAL to the RTL transcript <absolute path>` on
   stdout, `RESULT: PASS`, exit 0;
2. different bytes, same gate-level transcript (only the reference bytes
   change) -> `transcript DIFFERS from the RTL transcript <absolute path>`
   on stderr, `RESULT: FAIL`, exit 1;
3. control: a repo-relative reference (a recorded `width-16.jsonl`) keeps
   the repository-relative spelling in the message;
4. control: a missing external reference still prints the existing
   file-not-found diagnostic on stderr and finishes `RESULT: FAIL`, exit 1.

Issue #693 adds the zero-case leg. `--cases 0` is driven through the same
`main()` with the stub copying an *empty* file as the gate-level transcript
-- what the real testbench leaves when its loop never runs -- while klt's
envelope still says `pass`. The driver must print `INCOMPLETE: no vectors
observed` on stderr, finish `RESULT: FAIL` and exit 1, not `RESULT: PASS`.

Issue #753 adds the non-object leg. With `$STUB_FV_STDOUT` set the stub
prints that text and exits 3 instead of running anything; for `[]` and
`null` -- valid JSON that carries no verdict -- the driver must print its
`FATAL:` from the shared runner's `KltInvocationError`, naming what klt
printed, and exit 1 without reaching `RESULT:` or a traceback.

Issue #764 adds the unresolved-PDK leg. With `$STUB_PDK_FIND_STDERR` set the
stub answers `pdk find` the way klt does on a host with no PDK: nothing on
stdout, that text on stderr, exit 1. `resolve_pdk_verilog()` used to run the
query with `check=True` and drop the captured stderr, so the documented
`python3 verification/gate-level/gate_level_cross_check.py` recipe ended in
a `CalledProcessError` traceback that did not say why. The driver must print
one `FATAL:` carrying klt's own message -- unwrapped from its JSON error
document by the shared `_repo_utils.run_klt_pdk_find()` -- with the
`setup-env.sh` hint, and exit 1 before the run banner.

Any other stub invocation is a hard stub error, and no real `klt` is ever
invoked.

Usage: python3 verification/test_gate_level_klt_resolution.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
GATE_LEVEL_DIR = SCRIPT_DIR / "gate-level"
sys.path.insert(0, str(GATE_LEVEL_DIR))

import gate_level_cross_check as gl  # noqa: E402

VERSION_STUB = "9.9-pin-stub"

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


# A `klt` that answers exactly two invocations, each pinned by argv shape,
# and hard-errors on anything else:
#   * `pdk find --pdk sky130A --format json` prints a JSON doc with the
#     given sentinel `version` and `libs_ref`; with `$STUB_PDK_FIND_STDERR`
#     set it prints nothing, writes that text to stderr and exits 1 instead;
#   * `functional-verification <request> --format json -o <run_dir>` copies
#     `$STUB_TRANSCRIPT_SOURCE` to `$CROSS_CHECK_TRANSCRIPT` -- the path the
#     real testbench writes -- and prints a passing response envelope; with
#     `$STUB_FV_STDOUT` set it prints that text and exits 3 instead.
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, shutil, sys

argv = sys.argv[1:]
if argv == ["pdk", "find", "--pdk", "sky130A", "--format", "json"]:
    if os.environ.get("STUB_PDK_FIND_STDERR") is not None:
        sys.stderr.write(os.environ["STUB_PDK_FIND_STDERR"])
        sys.exit(1)
    print(json.dumps({"assets": {"libs_ref": __LIBS_REF__}, "version": __VERSION__}))
    sys.exit(0)

if (len(argv) == 6 and argv[0] == "functional-verification"
        and argv[2:4] == ["--format", "json"] and argv[4] == "-o"):
    if os.environ.get("STUB_FV_STDOUT") is not None:
        sys.stdout.write(os.environ["STUB_FV_STDOUT"])
        sys.exit(3)
    shutil.copyfile(os.environ["STUB_TRANSCRIPT_SOURCE"],
                    os.environ["CROSS_CHECK_TRANSCRIPT"])
    print(json.dumps({
        "schema_version": 1, "engine": "icarus", "hdl_toplevel": "modexp",
        "testbench": "cross_check_tb", "status": "pass",
        "test_count": 1, "passed_count": 1, "failed_count": 0,
        "skipped_count": 0, "coverage": None, "trace": None,
        "environment": {},
        "tests": [{"name": "cross_check_tb.cross_check", "status": "passed",
                   "sim_time_ns": 1.0, "real_time_s": 0.1}],
    }))
    sys.exit(0)

sys.exit(f"stub klt: unexpected argv {argv}")
'''


def _write_exec(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def _write_klt_stub(path: Path, libs_ref: Path, version: str) -> Path:
    return _write_exec(
        path,
        STUB_KLT.replace("__LIBS_REF__", repr(str(libs_ref))).replace(
            "__VERSION__", repr(version)
        ),
    )


def _drive_main(
    argv: list[str],
    stub: Path,
    stub_bin: Path,
    source: Path,
    extra_env: dict[str, str] | None = None,
) -> tuple[int, str, str]:
    """Run `gl.main()` in-process with `argv` and capture its three outputs.

    The stub is pinned through `$KLT` (the documented recipe), a stub
    `iverilog` is put first on `$PATH` (the driver only checks that it
    resolves) and `$STUB_TRANSCRIPT_SOURCE` names what the stub writes as
    this run's gate-level transcript; `extra_env` overlays further stub
    controls for one drive. An exception escaping `main()` is
    what the real CLI would print as a traceback before exiting 1, so it is
    rendered into the returned stderr with that exit code rather than
    aborting the test -- the legs assert on it."""
    saved_argv, saved_env = sys.argv, dict(os.environ)
    out, err = io.StringIO(), io.StringIO()
    sys.argv = ["gate_level_cross_check.py", *argv]
    os.environ.update(
        {
            "KLT": str(stub),
            "PATH": f"{stub_bin}{os.pathsep}{saved_env['PATH']}",
            "STUB_TRANSCRIPT_SOURCE": str(source),
            **(extra_env or {}),
        }
    )
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = gl.main()
    except Exception:
        rc = 1
        traceback.print_exc(file=err)
    finally:
        sys.argv = saved_argv
        os.environ.clear()
        os.environ.update(saved_env)
    return rc, out.getvalue(), err.getvalue()


def _row(base: int, exp: int, mod: int) -> str:
    """One transcript row in `cross_check_tb.py`'s exact shape: a passing vector."""
    want = pow(base, exp, mod)
    return (
        json.dumps(
            {
                "width": gl.NETLIST_WIDTH,
                "case": 0,
                "base": base,
                "exp": exp,
                "mod": mod,
                "got": want,
                "want": want,
            },
            sort_keys=True,
        )
        + "\n"
    )


def _comparison_line(text: str, marker: str) -> str:
    """The whole line of `text` carrying `marker`, or `""` when absent."""
    for line in text.splitlines():
        if marker in line:
            return line
    return ""


def _test_compare_rtl_display_path(tmp: Path, stub: Path, prim: Path, cells: Path) -> None:
    # `main()` refuses to run unless both cell-model files exist under the
    # stub's `libs_ref`; their contents are never read.
    for model in (prim, cells):
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_text("// stub\n", encoding="utf-8")
    stub_bin = tmp / "stub-bin"
    _write_exec(stub_bin / "iverilog", "#!/bin/sh\nexit 0\n")

    gl_dir = tmp / "gl"
    rtl_dir = tmp / "rtl"
    rtl_dir.mkdir()
    # The gate-level transcript of legs 1-2 is always a copy of `same`; only
    # the reference bytes change between them.
    same = rtl_dir / "width-16.jsonl"
    same.write_text(_row(2, 3, 5), encoding="utf-8")
    differs = rtl_dir / "width-16-differs.jsonl"
    differs.write_text(_row(2, 4, 5), encoding="utf-8")
    missing = rtl_dir / "missing.jsonl"
    check(
        "the external references sit outside the checkout",
        not same.is_relative_to(gl.REPO_ROOT),
        f"{same} is under {gl.REPO_ROOT}",
    )

    # 1. Identical bytes, absolute reference outside the checkout.
    rc, out, err = _drive_main(
        ["--cases", "1", "--transcript-dir", str(gl_dir), "--compare-rtl", str(same)],
        stub, stub_bin, same,
    )
    check("identical / absolute: exits 0", rc == 0, f"rc={rc} stderr tail: {err[-400:]}")
    check(
        "identical / absolute: BYTE-IDENTICAL names the absolute path on stdout",
        _comparison_line(out, "BYTE-IDENTICAL")
        == f"transcript is BYTE-IDENTICAL to the RTL transcript {same}",
        out[-400:],
    )
    check("identical / absolute: stderr is empty", err == "", err[-400:])
    check(
        "identical / absolute: the comparison precedes RESULT: PASS",
        0 <= out.find("BYTE-IDENTICAL") < out.find("RESULT: PASS") and "RESULT: FAIL" not in out,
        out[-400:],
    )
    check("identical / absolute: no traceback", "Traceback" not in out + err, err[-400:])

    # 2. Different bytes: same gate-level transcript, other reference bytes.
    rc, out, err = _drive_main(
        ["--cases", "1", "--transcript-dir", str(gl_dir), "--compare-rtl", str(differs)],
        stub, stub_bin, same,
    )
    check("differs / absolute: exits 1", rc == 1, f"rc={rc}")
    check(
        "differs / absolute: DIFFERS names the absolute path on stderr",
        _comparison_line(err, "DIFFERS")
        == f"transcript DIFFERS from the RTL transcript {differs}",
        err[-400:],
    )
    check(
        "differs / absolute: nothing about the comparison on stdout",
        "DIFFERS" not in out and "BYTE-IDENTICAL" not in out,
        out[-400:],
    )
    check(
        "differs / absolute: the comparison precedes RESULT: FAIL",
        0 <= err.find("DIFFERS") and out.find("RESULT: FAIL") >= 0 and "RESULT: PASS" not in out,
        out[-400:],
    )
    check("differs / absolute: no traceback", "Traceback" not in out + err, err[-400:])

    # 3. Control: a repo-relative reference keeps its repository-relative spelling.
    records = sorted(
        (gl.REPO_ROOT / "verification" / "records" / "width-cross-check" / "artifacts")
        .glob("*/width-16.jsonl")
    )
    check("a recorded width-16 transcript exists for the repo-relative control", bool(records))
    if records:
        record = records[0]
        rel = record.relative_to(gl.REPO_ROOT)
        rows = sum(1 for line in record.read_text(encoding="utf-8").splitlines() if line.strip())
        rc, out, err = _drive_main(
            ["--cases", str(rows), "--transcript-dir", str(gl_dir), "--compare-rtl", str(rel)],
            stub, stub_bin, record,
        )
        check("repo-relative control: exits 0", rc == 0, f"rc={rc} stderr tail: {err[-400:]}")
        check(
            "repo-relative control: the message keeps the repository-relative spelling",
            _comparison_line(out, "BYTE-IDENTICAL")
            == f"transcript is BYTE-IDENTICAL to the RTL transcript {rel}",
            out[-400:],
        )
        check(
            "repo-relative control: the message does not spell out the checkout root",
            str(gl.REPO_ROOT) not in _comparison_line(out, "BYTE-IDENTICAL"),
            _comparison_line(out, "BYTE-IDENTICAL"),
        )
        check("repo-relative control: stderr is empty", err == "", err[-400:])
        check(
            "repo-relative control: RESULT: PASS, no traceback",
            "RESULT: PASS" in out and "RESULT: FAIL" not in out and "Traceback" not in out + err,
            out[-400:],
        )

    # 4. Control: a missing external reference keeps the existing diagnostic.
    rc, out, err = _drive_main(
        ["--cases", "1", "--transcript-dir", str(gl_dir), "--compare-rtl", str(missing)],
        stub, stub_bin, same,
    )
    check("missing / absolute: exits 1", rc == 1, f"rc={rc}")
    check(
        "missing / absolute: the file-not-found diagnostic on stderr",
        f"FATAL: --compare-rtl file not found: {missing}" in err,
        err[-400:],
    )
    check("missing / absolute: no DIFFERS verdict", "DIFFERS" not in err, err[-400:])
    check(
        "missing / absolute: RESULT: FAIL, no traceback",
        "RESULT: FAIL" in out and "RESULT: PASS" not in out and "Traceback" not in out + err,
        out[-400:],
    )


def _test_zero_cases_is_not_a_pass(tmp: Path, stub: Path, prim: Path, cells: Path) -> None:
    """`--cases 0` (issue #693): klt passes vacuously and the transcript is
    "complete" at 0 of 0, yet the driver must not report a pass."""
    for model in (prim, cells):
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_text("// stub\n", encoding="utf-8")
    stub_bin = tmp / "stub-bin"
    _write_exec(stub_bin / "iverilog", "#!/bin/sh\nexit 0\n")
    empty = tmp / "zero" / "empty.jsonl"
    empty.parent.mkdir(exist_ok=True)
    empty.write_text("", encoding="utf-8")
    gl_dir = tmp / "gl-zero"

    rc, out, err = _drive_main(
        ["--cases", "0", "--transcript-dir", str(gl_dir)], stub, stub_bin, empty,
    )
    check("zero cases: exits 1", rc == 1, f"rc={rc}")
    check("zero cases: the transcript the stub wrote is empty",
          (gl_dir / "gate-level-width-16.jsonl").is_file()
          and (gl_dir / "gate-level-width-16.jsonl").read_text() == "")
    check("zero cases: klt's own verdict was a pass (the judge, not klt, refuses)",
          "status='pass'" in out, out[-400:])
    check("zero cases: INCOMPLETE names the cause on stderr",
          "INCOMPLETE: no vectors observed (expected 0)" in err, err[-400:])
    check("zero cases: RESULT: FAIL on stdout", "RESULT: FAIL" in out, out[-200:])
    check("zero cases: no RESULT: PASS", "RESULT: PASS" not in out, out[-200:])
    check("zero cases: no traceback", "Traceback" not in out + err, err[-400:])


def _test_non_object_stdout_is_a_handled_failure(tmp: Path, stub: Path, prim: Path, cells: Path) -> None:
    """klt exits 3 with `[]` / `null` on stdout (issue #753): no verdict, so
    the driver must print its FATAL from the shared runner's
    `KltInvocationError`, naming what klt printed, and exit 1 -- not crash
    on `envelope.get`."""
    for model in (prim, cells):
        model.parent.mkdir(parents=True, exist_ok=True)
        model.write_text("// stub\n", encoding="utf-8")
    stub_bin = tmp / "stub-bin"
    _write_exec(stub_bin / "iverilog", "#!/bin/sh\nexit 0\n")
    gl_dir = tmp / "gl-non-object"

    for text, printed in (("[]", "list"), ("null", "NoneType")):
        rc, out, err = _drive_main(
            ["--cases", "1", "--transcript-dir", str(gl_dir)], stub, stub_bin, gl_dir,
            extra_env={"STUB_FV_STDOUT": text},
        )
        check(f"{printed} stdout: exits 1", rc == 1, f"rc={rc}")
        check(f"{printed} stdout: the FATAL on stderr names what klt printed",
              "FATAL: `klt functional-verification` exited 3 without a response "
              f"envelope on stdout: klt printed {printed}, not a response envelope" in err,
              err[-400:])
        check(f"{printed} stdout: no RESULT verdict is printed", "RESULT:" not in out, out[-200:])
        check(f"{printed} stdout: no traceback", "Traceback" not in out + err, err[-400:])


def _test_unresolved_pdk_is_a_handled_failure(tmp: Path, stub: Path) -> None:
    """`klt pdk find` exits 1 with its error document on stderr (issue
    #764): no PDK, so the driver must print one FATAL carrying klt's
    message and the provisioning hint, and exit 1 -- not die in a
    `CalledProcessError` traceback that drops the reason."""
    stub_bin = tmp / "stub-bin"
    _write_exec(stub_bin / "iverilog", "#!/bin/sh\nexit 0\n")
    message = (
        "no supported-layout PDK install providing variant 'sky130A' was found. "
        "Searched, in order: PDK_ROOT environment variable (/nowhere)."
    )
    # Indented, as klt prints it: the document spans several lines.
    document = json.dumps(
        {"schema_version": 1, "error": {"command": "pdk find", "message": message}}, indent=2
    ) + "\n"

    rc, out, err = _drive_main(
        ["--cases", "1", "--transcript-dir", str(tmp / "gl-no-pdk")], stub, stub_bin, tmp,
        extra_env={"STUB_PDK_FIND_STDERR": document},
    )
    check("no PDK: exits 1", rc == 1, f"rc={rc}")
    check("no PDK: one FATAL on stderr carries klt's own message",
          err.count("FATAL:") == 1
          and f"FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: {message}" in err,
          err[-600:])
    check("no PDK: the FATAL points at the provisioning script",
          "./scripts/setup-env.sh" in err, err[-600:])
    check("no PDK: klt's JSON error document is unwrapped, not printed raw",
          '"schema_version"' not in err and '"error"' not in err, err[-600:])
    check("no PDK: no traceback", "Traceback" not in out + err, err[-600:])
    check("no PDK: the run banner and RESULT are never reached",
          "post-route gate-level cross-check" not in out and "RESULT:" not in out, out[-200:])


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="klt-resolution-") as td:
        tmp = Path(td)
        libs_stub = tmp / "libs_stub"
        stub = _write_klt_stub(tmp / "pin-bin" / "klt", libs_stub, VERSION_STUB)

        saved_env = dict(os.environ)
        try:
            # The documented pin-check recipe: `$KLT` names the binary.
            os.environ["KLT"] = str(stub)
            resolved = gl.resolve_klt()
            check(
                "the shared resolver returns the $KLT pin verbatim",
                resolved == str(stub),
                f"got {resolved!r}",
            )
            prim, cells, ver = gl.resolve_pdk_verilog(resolved)
        finally:
            os.environ.clear()
            os.environ.update(saved_env)

        check(
            "resolve_pdk_verilog drives the pinned stub (sentinel version)",
            ver == VERSION_STUB,
            f"got {ver!r}",
        )
        check(
            "the stub's libs_ref supplies the verilog paths",
            prim == libs_stub / "sky130_fd_sc_hd" / "verilog" / "primitives.v"
            and cells == libs_stub / "sky130_fd_sc_hd" / "verilog" / "sky130_fd_sc_hd.v",
            f"got {prim}, {cells}",
        )

        _test_compare_rtl_display_path(tmp, stub, prim, cells)
        _test_zero_cases_is_not_a_pass(tmp, stub, prim, cells)
        _test_non_object_stdout_is_a_handled_failure(tmp, stub, prim, cells)
        _test_unresolved_pdk_is_a_handled_failure(tmp, stub)

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
