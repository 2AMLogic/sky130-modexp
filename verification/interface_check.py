#!/usr/bin/env python3
"""Run the interface-contract regression (`test_modexp_interface.py`).

Two modes, both through `klt functional-verification`:

- default: the committed `request-modexp-interface.json` as it stands (the
  default `WIDTH`), then one run per `--widths` entry with
  `"parameters": {"WIDTH": <n>}` added to that same request. Exits 0 only if
  every run passes and every run executed the same tests.
- `--mutants`: for each mutant in `interface-mutants.json`, apply it to a
  temporary copy of `rtl/modexp.v` (`klt functional-verification
  --mutations`) and require the test the mutant names to fail on it. Exits 0
  only if every mutant is killed by its own test. The tracked RTL is never
  edited.

See verification/README.md ("Interface-contract regression").
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

from _repo_utils import (
    REPO_ROOT,
    KltInvocationError,
    reexec_into_venv_if_needed,
    resolve_klt,
    run_klt_functional_verification,
    tail,
)

SCRIPT_DIR = Path(__file__).resolve().parent
REQUEST_PATH = SCRIPT_DIR / "request-modexp-interface.json"
MUTANTS_PATH = SCRIPT_DIR / "interface-mutants.json"
RTL_SOURCE = REPO_ROOT / "rtl" / "modexp.v"

DEFAULT_WIDTHS = (4, 6, 8, 16)
# The mutant runs repeat one test per mutant; 8 keeps the busy-window sweep
# short while leaving every state of the schedule reachable.
DEFAULT_MUTANT_WIDTH = 8
PROPOSALS_SCHEMA = "klt.functional_verification.mutation_proposals/1"


class NoVerdict(RuntimeError):
    """`klt` left no response envelope on stdout: it exited before printing
    one, or printed something that is not a JSON object."""


def run_klt(klt: str, request_path: Path, run_dir: Path, *extra: str) -> dict:
    """One `klt functional-verification` run; the decoded response envelope.

    The invocation and the stdout decode are the shared
    `_repo_utils.run_klt_functional_verification()` (issue #753), the one
    the cross-check drivers go through too, so this regression refuses the
    same non-responses they do. Exit status is not consulted: 0 and 3 both
    carry an envelope, and the envelope's own `status` is the verdict.
    A response that is not an envelope raises `NoVerdict` carrying the
    shared diagnostic -- klt's exit and stderr, or the type it printed --
    which `run_widths()` / `run_mutants()` report as that run's failure.
    """
    try:
        envelope, _ = run_klt_functional_verification(klt, request_path, run_dir, *extra)
    except KltInvocationError as exc:
        raise NoVerdict(str(exc)) from None
    return envelope


def build_request(
    *, width: int | None, source: Path = RTL_SOURCE, testcase: str | None = None
) -> dict:
    """The committed request, made location-independent.

    Engine, toplevel, testbench module and options come from the committed
    file, so a run here cannot drift from it. `sources` and the testbench
    `search_path` become absolute; `width` adds the `parameters` override
    `cross_check.py` uses; `testcase` restricts the run to one test.
    """
    request = json.loads(REQUEST_PATH.read_text(encoding="utf-8"))
    request["sources"] = [str(source)]
    request["testbench"]["search_path"] = str(SCRIPT_DIR)
    request["testbench"]["testcase"] = testcase
    if width is not None:
        request["parameters"] = {"WIDTH": width}
    return request


def run_verdict(envelope: dict) -> tuple[bool, list[str]]:
    """`(passed, problems)` for one response envelope.

    A pass needs `status: "pass"`, at least one test, and none failed or
    skipped: an empty or wholly skipped run must not read as green.
    """
    problems = []
    if envelope.get("status") != "pass":
        problems.append(f"klt status={envelope.get('status')!r}")
    if not envelope.get("test_count"):
        problems.append("no tests ran")
    if envelope.get("failed_count"):
        problems.append(f"{envelope['failed_count']} test(s) failed")
    if envelope.get("skipped_count"):
        problems.append(f"{envelope['skipped_count']} test(s) skipped")
    for test in envelope.get("tests") or []:
        if test.get("status") == "failed":
            message = tail(test.get("error_message") or "", 400)
            problems.append(f"{test.get('name')}: {message}")
    return not problems, problems


def test_names(envelope: dict) -> list[str]:
    return sorted(str(t.get("name")) for t in envelope.get("tests") or [])


def run_widths(klt: str, widths: list[int], include_default: bool, root: Path) -> bool:
    """Run the default request and each width; print one line per run."""
    runs: list[tuple[str, int | None]] = [("default WIDTH", None)] if include_default else []
    runs += [(f"WIDTH={w}", w) for w in widths]
    ok = True
    reference: tuple[str, list[str]] | None = None
    for label, width in runs:
        run_dir = root / ("default" if width is None else f"width-{width}")
        run_dir.mkdir(parents=True, exist_ok=True)
        if width is None:
            # The committed file itself, relative paths and all.
            request_path = REQUEST_PATH
        else:
            request_path = run_dir / "request.json"
            request_path.write_text(
                json.dumps(build_request(width=width), indent=2) + "\n", encoding="utf-8"
            )
        try:
            envelope = run_klt(klt, request_path, run_dir)
        except NoVerdict as exc:
            print(f"{label}: FAIL -- {exc}", flush=True)
            ok = False
            continue
        passed, problems = run_verdict(envelope)
        names = test_names(envelope)
        if passed and reference is not None and names != reference[1]:
            passed = False
            problems.append(f"ran a different set of tests than {reference[0]}")
        if passed and reference is None:
            reference = (label, names)
        if passed:
            print(f"{label}: PASS -- {len(names)} tests", flush=True)
        else:
            ok = False
            print(f"{label}: FAIL -- {len(names)} tests", flush=True)
            for problem in problems:
                print("    " + problem.replace("\n", "\n    "), flush=True)
            print(f"    run artifacts: {run_dir}", flush=True)
    return ok


def load_mutants(path: Path = MUTANTS_PATH) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["mutants"]


def mutant_verdict(mutant: dict, result: dict | None) -> tuple[bool, str]:
    """`(ok, detail)` for one mutant against klt's `mutation_testing` entry.

    Only a mutant *killed by the test it names* counts. A survivor, a
    rejected anchor, and a kill credited to nothing (klt's timeout) all fail.
    """
    if result is None:
        return False, "klt reported no result for it"
    status = result.get("status")
    if status == "rejected":
        return False, f"rejected by klt: {result.get('reason')}"
    if status != "killed":
        return False, f"{status}: `{mutant['killed_by']}` still passes on it"
    killer = result.get("first_killing_test")
    if not killer:
        return False, "killed by klt's run timeout, not by an assertion"
    if str(killer).rsplit(".", 1)[-1] != mutant["killed_by"]:
        return False, f"killed by `{killer}`, not by `{mutant['killed_by']}`"
    return True, f"killed by `{mutant['killed_by']}`"


def run_mutants(klt: str, width: int, root: Path, mutants: list[dict]) -> bool:
    """Run every mutant against the one test it names; print one line each."""
    if not mutants:
        print("FAIL -- interface-mutants.json lists no mutants", flush=True)
        return False
    scratch = root / "mutant-rtl"
    scratch.mkdir(parents=True, exist_ok=True)
    source = scratch / RTL_SOURCE.name
    ok = True
    for mutant in mutants:
        label = f"mutant {mutant['id']} (clause {mutant['clause']})"
        # klt edits the source in place for the run; give every mutant a
        # fresh copy so nothing here depends on klt restoring it.
        shutil.copyfile(RTL_SOURCE, source)
        run_dir = root / f"mutant-{mutant['id']}"
        run_dir.mkdir(parents=True, exist_ok=True)
        request_path = run_dir / "request.json"
        request_path.write_text(
            json.dumps(
                build_request(width=width, source=source, testcase=mutant["killed_by"]),
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        proposals_path = run_dir / "proposals.json"
        proposals_path.write_text(
            json.dumps(
                {
                    "schema": PROPOSALS_SCHEMA,
                    "scope": [str(source)],
                    "proposals": [
                        {
                            "index": 1,
                            "category": f"clause-{mutant['clause']}",
                            "file": str(source),
                            "line": mutant["line"],
                            "original_code": mutant["original_code"],
                            "mutated_code": mutant["mutated_code"],
                            "detectability_argument": mutant["why"],
                        }
                    ],
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        try:
            envelope = run_klt(klt, request_path, run_dir, "--mutations", str(proposals_path))
        except NoVerdict as exc:
            # Includes klt's own refusal to score mutants against a failing
            # baseline: the unmutated copy must pass the named test first.
            print(f"{label}: FAIL -- {exc}", flush=True)
            ok = False
            continue
        results = (envelope.get("mutation_testing") or {}).get("results") or []
        good, detail = mutant_verdict(mutant, results[0] if results else None)
        baseline_ok, problems = run_verdict({**envelope, "skipped_count": 0})
        if not baseline_ok:
            good, detail = False, "baseline did not pass: " + "; ".join(problems)
        print(f"{label}: {'PASS' if good else 'FAIL'} -- {detail}", flush=True)
        if not good:
            ok = False
            print(f"    run artifacts: {run_dir}", flush=True)
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--widths",
        type=int,
        nargs="*",
        default=list(DEFAULT_WIDTHS),
        help=f"WIDTH values to elaborate (default: {list(DEFAULT_WIDTHS)})",
    )
    parser.add_argument(
        "--skip-default",
        action="store_true",
        help="do not run the committed request as it stands (default WIDTH)",
    )
    parser.add_argument(
        "--mutants",
        action="store_true",
        help="run the mutant check instead of the width runs",
    )
    parser.add_argument(
        "--mutant-width",
        type=int,
        default=DEFAULT_MUTANT_WIDTH,
        help=f"WIDTH the mutant check elaborates (default: {DEFAULT_MUTANT_WIDTH})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="keep every run's klt artifacts here instead of a temp dir",
    )
    args = parser.parse_args()

    klt = resolve_klt()
    if klt is None:
        print(
            "FATAL: no `klt` executable beside "
            f"{sys.executable} or on $PATH -- this regression runs through "
            "`klt functional-verification`.\n"
            "  -> provision the pinned environment first: ./scripts/setup-env.sh\n"
            "     (see docs/environment.md).",
            file=sys.stderr,
        )
        return 1
    if shutil.which("iverilog") is None:
        print(
            "FATAL: `iverilog` is not on $PATH -- this regression drives Icarus.\n"
            "  -> see docs/environment.md; ./scripts/setup-env.sh reports this too.",
            file=sys.stderr,
        )
        return 1
    if not args.mutants and args.skip_default and not args.widths:
        print("FATAL: --skip-default with no --widths runs nothing", file=sys.stderr)
        return 1

    keep = args.out_dir is not None
    root = args.out_dir.resolve() if keep else Path(tempfile.mkdtemp(prefix="modexp-interface-"))
    root.mkdir(parents=True, exist_ok=True)
    print("== interface-contract regression ==", flush=True)
    ok = False
    try:
        if args.mutants:
            print(f"mutants at WIDTH={args.mutant_width}", flush=True)
            ok = run_mutants(klt, args.mutant_width, root, load_mutants())
        else:
            ok = run_widths(klt, args.widths, not args.skip_default, root)
        print("RESULT:", "PASS" if ok else "FAIL", flush=True)
    finally:
        # A temp root is deleted only after a green run: a red one keeps the
        # logs its FAIL lines point at.
        if keep or not ok:
            print(f"(run artifacts kept at {root})", flush=True)
        else:
            shutil.rmtree(root, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    reexec_into_venv_if_needed(Path(__file__), "INTERFACE_CHECK_NO_REEXEC")
    raise SystemExit(main())
