#!/usr/bin/env python3
"""Self-test for `interface_check.py` and the files it reads.

No simulation runs here: the driver is exercised against a stub `klt`, and
the committed mutant list is checked against the RTL and the test module it
names. Asserts:

1. Width runs: an all-pass run exits 0, runs the committed request as it
   stands and then one request per `WIDTH` carrying the `parameters`
   override, and deletes its temp root. A failing `WIDTH` exits 1, prints the
   failing test and its assertion text, and keeps the run artifacts. A run
   with no response envelope (invalid JSON, or `[]` / `null` on stdout), with
   no tests, with a skipped test, or with a different set of tests than the
   first run is a failure, not a pass.
2. Mutant runs: only a mutant killed by the test it names counts. A
   survivor, a kill credited to another test, a kill by klt's timeout, a
   rejected anchor and a baseline that does not pass all fail the run. The
   tracked `rtl/modexp.v` is never the file handed to `klt --mutations`.
3. `interface-mutants.json`: ids are unique, every anchor occurs exactly once
   on its line of `rtl/modexp.v`, every `killed_by` is a `@cocotb.test()` of
   `test_modexp_interface.py`, and clauses a-e each have a mutant.
4. `test_modexp_interface.py`'s docstring table names exactly its tests.
5. `run_klt()` is the shared `_repo_utils.run_klt_functional_verification()`
   invocation behind a `NoVerdict` translation (issue #753), with no private
   subprocess or stdout decode left in this file: an object comes back
   whatever klt's exit, `--mutations` travels after the request, and every
   stdout that is not a JSON object is `NoVerdict`.

Usage: python3 verification/test_interface_check.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import ast
import contextlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import interface_check  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


# A `klt` that logs each `functional-verification` call to $STUB_LOG and
# answers with the response envelope the real one would print.
#
# Width runs ($STUB_WIDTHS): "pass", "garbage" (no envelope), "list" / "null"
# (valid JSON that is not an object, exit 3), "empty" (no tests), "skipped",
# or "fail:<WIDTH>" / "fewer:<WIDTH>" for one width.
# Mutation runs: the outcome is the proposal's own `detectability_argument`
# ("killed", "survived", "other-test", "timeout", "rejected", "baseline",
# "list", "null").
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys

argv = sys.argv[1:]
if argv[:1] == ["--version"]:
    print("klt 0.0-stub")
    sys.exit(0)

request_path = argv[1]
request = json.load(open(request_path))
proposals = json.load(open(argv[argv.index("--mutations") + 1])) if "--mutations" in argv else None
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps({"argv": argv, "request_path": request_path, "request": request,
                          "proposals": proposals, "out": argv[argv.index("-o") + 1]}) + "\n")

names = ["test_alpha", "test_beta", "test_gamma"]
width = (request.get("parameters") or {}).get("WIDTH")


def envelope(failed=(), skipped=(), drop=0):
    kept = names[: len(names) - drop]
    tests = []
    for n in kept:
        if n in failed:
            tests.append({"name": n, "status": "failed", "error_type": "AssertionError",
                          "error_message": "STUB-ASSERTION-TEXT for " + n})
        elif n in skipped:
            tests.append({"name": n, "status": "skipped"})
        else:
            tests.append({"name": n, "status": "passed"})
    return {
        "schema_version": 1, "status": "fail" if failed else "pass",
        "test_count": len(tests), "failed_count": len(failed),
        "skipped_count": len(skipped),
        "passed_count": len(tests) - len(failed) - len(skipped), "tests": tests,
    }


def no_envelope():
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": "functional-verification", "message": "STUB-NO-VERDICT"}}))
    sys.exit(1)


def not_an_object(kind):
    print("[]" if kind == "list" else "null")
    sys.exit(3)


if proposals is None:
    mode = os.environ.get("STUB_WIDTHS", "pass")
    kind, _, which = mode.partition(":")
    hit = which != "" and width == int(which)
    if kind == "garbage":
        no_envelope()
    if kind in ("list", "null"):
        not_an_object(kind)
    if kind == "empty":
        out = {"schema_version": 1, "status": "pass", "test_count": 0, "failed_count": 0,
               "skipped_count": 0, "passed_count": 0, "tests": []}
    elif kind == "skipped":
        out = envelope(skipped=["test_beta"])
    elif kind == "fail" and hit:
        out = envelope(failed=["test_beta"])
    elif kind == "fewer" and hit:
        out = envelope(drop=1)
    else:
        out = envelope()
    print(json.dumps(out))
    sys.exit(0 if out["status"] == "pass" else 3)

proposal = proposals["proposals"][0]
outcome = proposal["detectability_argument"]
target = request["testbench"]["testcase"]
if outcome == "baseline":
    no_envelope()
if outcome in ("list", "null"):
    not_an_object(outcome)
result = {"index": 1, "category": proposal["category"], "file": proposal["file"],
          "line": proposal["line"], "log_path": None}
if outcome == "killed":
    result.update(status="killed", first_killing_test=target)
elif outcome == "other-test":
    result.update(status="killed", first_killing_test="test_something_else")
elif outcome == "timeout":
    result.update(status="killed", first_killing_test=None)
elif outcome == "rejected":
    result.update(status="rejected", first_killing_test=None, reason="STUB-NOT-FOUND")
else:
    result.update(status="survived", first_killing_test=None)
out = {"schema_version": 1, "status": "pass", "test_count": 3, "failed_count": 0,
       "skipped_count": 2, "passed_count": 1,
       "tests": [{"name": target, "status": "passed"}],
       "mutation_testing": {"schema_version": 1, "results": [result]}}
print(json.dumps(out))
sys.exit(0 if result["status"] == "killed" else 3)
'''

STUB_IVERILOG = "#!/usr/bin/env python3\n"


def _stubs(tmp: Path) -> tuple[Path, Path]:
    stub_bin = tmp / "stub-bin"
    stub_bin.mkdir()
    for name, text in (("klt", STUB_KLT), ("iverilog", STUB_IVERILOG)):
        path = stub_bin / name
        path.write_text(text)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return stub_bin, tmp / "stub.log"


def _log(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()]


def _cli(args: list[str], tmp: Path, widths_mode: str) -> tuple[subprocess.CompletedProcess, list[dict], Path]:
    stub_bin, log = _stubs(tmp)
    scratch = tmp / "scratch"
    scratch.mkdir()
    env = {
        **os.environ,
        "PATH": f"{stub_bin}{os.pathsep}{os.environ['PATH']}",
        # `$KLT` pins the stub ahead of a `klt` beside the interpreter.
        "KLT": str(stub_bin / "klt"),
        "INTERFACE_CHECK_NO_REEXEC": "1",
        "STUB_LOG": str(log),
        "STUB_WIDTHS": widths_mode,
        "TMPDIR": str(scratch),
    }
    proc = subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "interface_check.py"), *args],
        capture_output=True, text=True, env=env,
    )
    return proc, _log(log), scratch


def test_width_runs_pass() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        proc, calls, scratch = _cli(["--widths", "4", "8"], Path(tmp), "pass")
        out = proc.stdout
        check("all-pass width run exits 0", proc.returncode == 0, out + proc.stderr)
        check("default run uses the committed request file itself",
              bool(calls) and calls[0]["request_path"] == str(interface_check.REQUEST_PATH),
              str([c["request_path"] for c in calls]))
        check("default run carries no parameters override",
              bool(calls) and "parameters" not in calls[0]["request"])
        check("one run per width, with the WIDTH parameter",
              [c["request"].get("parameters") for c in calls[1:]] == [{"WIDTH": 4}, {"WIDTH": 8}],
              str([c["request"].get("parameters") for c in calls]))
        committed = json.loads(interface_check.REQUEST_PATH.read_text())
        same = all(
            c["request"]["testbench"]["module"] == committed["testbench"]["module"]
            and c["request"]["options"] == committed["options"]
            and c["request"]["engine"] == committed["engine"]
            and c["request"]["testbench"]["testcase"] is None
            and c["request"]["sources"] == [str(interface_check.RTL_SOURCE)]
            for c in calls[1:]
        )
        check("width requests are the committed request plus absolute paths", same)
        for label in ("default WIDTH: PASS -- 3 tests", "WIDTH=4: PASS -- 3 tests",
                      "WIDTH=8: PASS -- 3 tests", "RESULT: PASS"):
            check(f"prints `{label}`", label in out, out)
        check("temp root deleted after a green run",
              not list(scratch.glob("modexp-interface-*")))


def test_width_run_failures() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        proc, _, scratch = _cli(["--widths", "4", "8"], Path(tmp), "fail:8")
        out = proc.stdout
        check("failing width exits 1", proc.returncode == 1, out)
        check("passing width still reported", "WIDTH=4: PASS -- 3 tests" in out, out)
        check("failing width reported", "WIDTH=8: FAIL" in out, out)
        check("failing test and assertion text printed",
              "test_beta: STUB-ASSERTION-TEXT for test_beta" in out, out)
        roots = list(scratch.glob("modexp-interface-*"))
        check("temp root kept after a red run", len(roots) == 1 and (roots[0] / "width-8").is_dir())
        check("kept path printed", bool(roots) and str(roots[0] / "width-8") in out, out)

    for mode, label, needle in (
        ("garbage", "no response envelope", "STUB-NO-VERDICT"),
        ("list", "a JSON list for the envelope", "klt printed list, not a response envelope"),
        ("null", "JSON null for the envelope", "klt printed NoneType, not a response envelope"),
        ("empty", "zero tests", "no tests ran"),
        ("skipped", "a skipped test", "1 test(s) skipped"),
        ("fewer:8", "a shrunken test set", "ran a different set of tests than default WIDTH"),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            proc, _, _ = _cli(["--widths", "4", "8"], Path(tmp), mode)
            check(f"{label} exits 1", proc.returncode == 1, proc.stdout)
            check(f"{label} says why", needle in proc.stdout, proc.stdout)
            check(f"{label} leaves no traceback", "Traceback" not in proc.stderr, proc.stderr[-300:])

    with tempfile.TemporaryDirectory() as tmp:
        proc, calls, _ = _cli(["--skip-default", "--widths"], Path(tmp), "pass")
        check("nothing to run is refused", proc.returncode == 1 and not calls, proc.stderr)


def _mutant(mid: str, outcome: str) -> dict:
    return {"id": mid, "clause": "a", "killed_by": "test_alpha", "line": 94,
            "original_code": "done <= 1'b0;", "mutated_code": "done <= done;", "why": outcome}


def _run_mutants(mutants: list[dict]) -> tuple[bool, str, list[dict]]:
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin, log = _stubs(Path(tmp))
        root = Path(tmp) / "root"
        root.mkdir()
        os.environ["STUB_LOG"] = str(log)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                ok = interface_check.run_mutants(str(stub_bin / "klt"), 8, root, mutants)
        finally:
            del os.environ["STUB_LOG"]
        return ok, buf.getvalue(), _log(log)


def test_mutant_runs() -> None:
    ok, out, calls = _run_mutants([_mutant("m1", "killed"), _mutant("m2", "killed")])
    check("mutants killed by their own test pass", ok, out)
    check("one klt run per mutant", len(calls) == 2, str(len(calls)))
    tracked = str(interface_check.RTL_SOURCE)
    check("mutated source is a copy, never the tracked RTL",
          all(c["request"]["sources"] != [tracked]
              and c["proposals"]["scope"] == c["request"]["sources"]
              and c["proposals"]["proposals"][0]["file"] == c["request"]["sources"][0]
              for c in calls), str([c["request"]["sources"] for c in calls]))
    check("each run is restricted to the named test at the mutant width",
          all(c["request"]["testbench"]["testcase"] == "test_alpha"
              and c["request"]["parameters"] == {"WIDTH": 8} for c in calls))
    check("anchor and replacement are passed through byte for byte",
          all(c["proposals"]["proposals"][0]["original_code"] == "done <= 1'b0;"
              and c["proposals"]["proposals"][0]["mutated_code"] == "done <= done;"
              and c["proposals"]["proposals"][0]["line"] == 94 for c in calls))
    check("`--mutations <proposals.json>` follows the request, ahead of --format json -o",
          all(c["argv"][2] == "--mutations" and c["argv"][3].endswith("/proposals.json")
              and c["argv"][4:7] == ["--format", "json", "-o"] and c["argv"][7] == c["out"]
              for c in calls), str([c["argv"] for c in calls]))

    for outcome, needle in (
        ("survived", "survived: `test_alpha` still passes on it"),
        ("other-test", "killed by `test_something_else`, not by `test_alpha`"),
        ("timeout", "killed by klt's run timeout, not by an assertion"),
        ("rejected", "rejected by klt: STUB-NOT-FOUND"),
        ("baseline", "STUB-NO-VERDICT"),
        ("list", "klt printed list, not a response envelope"),
        ("null", "klt printed NoneType, not a response envelope"),
    ):
        ok, out, _ = _run_mutants([_mutant("good", "killed"), _mutant("bad", outcome)])
        check(f"a `{outcome}` mutant fails the run", not ok, out)
        check(f"a `{outcome}` mutant says why", needle in out, out)
        check(f"the good mutant beside a `{outcome}` one still passes",
              "mutant good (clause a): PASS" in out, out)

    ok, out, calls = _run_mutants([])
    check("an empty mutant list is a failure, not a pass", not ok and not calls, out)


def test_run_klt() -> None:
    """`run_klt()` in-process against the stub (issue #753): an object comes
    back decoded whatever klt's exit, `--mutations` travels after the
    request, and every stdout that is not a JSON object is `NoVerdict`."""
    with tempfile.TemporaryDirectory() as tmp:
        stub_bin, log = _stubs(Path(tmp))
        klt = str(stub_bin / "klt")
        run_dir = Path(tmp) / "run"
        run_dir.mkdir()
        request_path = run_dir / "request.json"
        request_path.write_text(json.dumps(
            interface_check.build_request(width=8, testcase="test_alpha")))
        proposals_path = run_dir / "proposals.json"
        proposals_path.write_text(json.dumps({
            "schema": interface_check.PROPOSALS_SCHEMA, "scope": ["x.v"],
            "proposals": [{"index": 1, "category": "clause-a", "file": "x.v", "line": 1,
                           "original_code": "a", "mutated_code": "b",
                           "detectability_argument": "killed"}]}))

        def run(mode: str, *extra: str) -> tuple[dict | None, str | None, dict]:
            """`(envelope, NoVerdict message, stub call)` for one `run_klt()`."""
            os.environ.update({"STUB_LOG": str(log), "STUB_WIDTHS": mode})
            try:
                try:
                    outcome = (interface_check.run_klt(klt, request_path, run_dir, *extra), None)
                except interface_check.NoVerdict as exc:
                    outcome = (None, str(exc))
            finally:
                del os.environ["STUB_LOG"]
                del os.environ["STUB_WIDTHS"]
            return (*outcome, _log(log)[-1])

        envelope, no_verdict, call = run("pass")
        check("a passing envelope comes back decoded",
              envelope is not None and envelope["status"] == "pass" and no_verdict is None,
              repr((envelope, no_verdict)))
        check("argv is functional-verification <request> --format json -o <run_dir>",
              call["argv"] == ["functional-verification", str(request_path),
                               "--format", "json", "-o", str(run_dir)],
              str(call["argv"]))

        envelope, no_verdict, _ = run("fail:8")
        check("a failing envelope on exit 3 comes back decoded: the envelope's status is the verdict",
              envelope is not None and envelope["status"] == "fail" and no_verdict is None,
              repr((envelope, no_verdict)))

        envelope, no_verdict, call = run("pass", "--mutations", str(proposals_path))
        check("`--mutations <proposals.json>` is passed through after the request",
              call["argv"][2:4] == ["--mutations", str(proposals_path)]
              and call["argv"][4:7] == ["--format", "json", "-o"]
              and call["proposals"] is not None, str(call["argv"]))
        check("the mutation envelope comes back decoded",
              envelope is not None and "mutation_testing" in envelope and no_verdict is None,
              repr((envelope, no_verdict)))

        for mode, needle in (
            ("garbage", "exited 1 without a response envelope on stdout: STUB-NO-VERDICT"),
            ("list", "klt printed list, not a response envelope"),
            ("null", "klt printed NoneType, not a response envelope"),
        ):
            envelope, no_verdict, _ = run(mode)
            check(f"`{mode}` stdout is NoVerdict naming the cause",
                  envelope is None and no_verdict is not None and needle in no_verdict,
                  repr((envelope, no_verdict)))


def test_shared_invocation() -> None:
    """`interface_check.py` carries no `klt` invocation or stdout decode of
    its own (issue #753): `run_klt()` calls the shared
    `_repo_utils.run_klt_functional_verification()` and translates its
    `KltInvocationError`, so this regression and the cross-check drivers
    judge "a response envelope" by one rule. Checked statically (AST), so a
    re-added private `subprocess.run` fails this test without a simulation."""
    tree = ast.parse((SCRIPT_DIR / "interface_check.py").read_text(encoding="utf-8"))
    from_repo_utils = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
        for alias in node.names
    }
    check("interface_check takes the invocation and its error from _repo_utils",
          {"run_klt_functional_verification", "KltInvocationError"} <= from_repo_utils,
          str(sorted(from_repo_utils)))
    imported = {alias.name for node in tree.body if isinstance(node, ast.Import) for alias in node.names}
    check("interface_check imports no subprocess", "subprocess" not in imported, str(sorted(imported)))
    run_klt = next(node for node in tree.body
                   if isinstance(node, ast.FunctionDef) and node.name == "run_klt")
    calls = [node.func.id for node in ast.walk(run_klt)
             if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)]
    check("run_klt() calls the shared invocation",
          "run_klt_functional_verification" in calls, str(calls))
    handled = [handler.type.id for node in ast.walk(run_klt) if isinstance(node, ast.Try)
               for handler in node.handlers if isinstance(handler.type, ast.Name)]
    check("run_klt() translates KltInvocationError into NoVerdict",
          handled == ["KltInvocationError"] and "NoVerdict" in calls, str((handled, calls)))


def test_committed_mutants() -> None:
    mutants = interface_check.load_mutants()
    rtl = interface_check.RTL_SOURCE.read_text(encoding="utf-8").splitlines()
    module = (SCRIPT_DIR / "test_modexp_interface.py").read_text(encoding="utf-8")
    tests = re.findall(r"^@cocotb\.test\(\)\nasync def (\w+)\(dut\):", module, flags=re.M)

    ids = [m["id"] for m in mutants]
    check("mutant ids are unique", len(ids) == len(set(ids)), str(ids))
    for m in mutants:
        line = rtl[m["line"] - 1] if 0 < m["line"] <= len(rtl) else ""
        check(f"mutant {m['id']}: anchor occurs exactly once on rtl/modexp.v:{m['line']}",
              line.count(m["original_code"]) == 1, repr(line))
        check(f"mutant {m['id']}: replacement differs from the anchor",
              bool(m["mutated_code"]) and m["mutated_code"] != m["original_code"])
        check(f"mutant {m['id']}: `{m['killed_by']}` is a test of the module",
              m["killed_by"] in tests)
    covered = {m["clause"] for m in mutants}
    check("clauses a-e each have a mutant", set("abcde") <= covered, str(sorted(covered)))

    table = re.findall(r"^\| .* \| `(test_\w+)` \|$", module, flags=re.M)
    check("the module has tests", len(tests) >= 5, str(tests))
    check("docstring table names exactly the module's tests",
          sorted(table) == sorted(tests), f"table={sorted(table)} tests={sorted(tests)}")


def test_verdict_helpers() -> None:
    ok, problems = interface_check.run_verdict(
        {"status": "pass", "test_count": 2, "failed_count": 0, "skipped_count": 0,
         "tests": [{"name": "a", "status": "passed"}, {"name": "b", "status": "passed"}]})
    check("run_verdict accepts a clean pass", ok and not problems, str(problems))
    ok, problems = interface_check.run_verdict(
        {"status": "fail", "test_count": 1, "failed_count": 1, "skipped_count": 0,
         "tests": [{"name": "a", "status": "failed", "error_message": "x" * 5000 + "END"}]})
    check("run_verdict rejects a failure", not ok)
    check("failure text is bounded and keeps its end",
          all(len(p) < 500 for p in problems) and any(p.endswith("END") for p in problems))
    request = interface_check.build_request(width=6, testcase="test_x")
    check("build_request sets the parameter, the filter and absolute paths",
          request["parameters"] == {"WIDTH": 6}
          and request["testbench"]["testcase"] == "test_x"
          and Path(request["sources"][0]).is_absolute()
          and Path(request["testbench"]["search_path"]).is_absolute())
    check("build_request without a width adds no parameters",
          "parameters" not in interface_check.build_request(width=None))


def main() -> int:
    test_width_runs_pass()
    test_width_run_failures()
    test_mutant_runs()
    test_run_klt()
    test_shared_invocation()
    test_committed_mutants()
    test_verdict_helpers()
    print()
    if failures:
        print(f"{len(failures)} FAILED: " + "; ".join(failures))
        return 1
    print("all interface_check self-tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
