#!/usr/bin/env python3
"""Self-test for the shard verdict in `flow/run-par-corners-fleet.py` (issue #569).

The runner documents success as an `ok` report in which every shard corner
reached `route`, and the rebuild collector trusts its exit status when it
mints the successor evidence record. The verdict used to scan only the
report's stage values: a report that substituted an unrequested corner for a
requested one, or that repeated one corner twice, still exited 0.

Method: stage the *real* runner and the *committed* corner request into a
throwaway source root, put a stub `klayout_tools` package first on
`$PYTHONPATH` (the runner invokes `klt` as `python -m klayout_tools.cli`),
and run the real CLI there as a subprocess -- the entry point a fleet job
runs. The stub answers exactly the four invocations the runner makes and
hard-errors on anything else, so nothing simulates and no real `klt` is ever
invoked: `--version` and both `pdk find` probes print a fixed answer, and
`place-and-route` prints the report the case prescribes (`$STUB_STATUS`,
`$STUB_CORNER_RUNS`). The shard is the first two committed corners; the
third stands in for "a corner the shard did not request". Each case asserts
the exit status, the `SHARD OK` / `SHARD FAILED` verdict line, and that the
run raised no traceback:

1. the requested corners, committed order -> exit 0, `SHARD OK`;
2. the requested corners, reversed -> exit 0, `SHARD OK`;
3. a substituted corner (the second replaced by the third) -> nonzero,
   `SHARD FAILED`;
4. a duplicate corner (two rows for the first) -> nonzero, `SHARD FAILED`;
5. a missing corner (one row) -> nonzero, `SHARD FAILED`;
6. a non-route stage -> nonzero, `SHARD FAILED`;
7. a failed report (`status` not `ok`) -> nonzero, `SHARD FAILED`;
8. a complete map plus one extra duplicate row -> nonzero, `SHARD FAILED`
   (the row count is load-bearing here: the map alone equals the expected one);
9. no report written (the stub fails before printing one) -> nonzero, `FATAL`.

Usage: python3 verification/test_run_par_corners_fleet.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
RUNNER = Path("flow/run-par-corners-fleet.py")
REQUEST = Path("flow/par-modexp-corners.json")
OK_LINE = "SHARD OK: every corner reached route"
FAIL_LINE = "SHARD FAILED"
NO_REPORT_LINE = "FATAL: no klt report was written"

STUB_KLT = r'''import json
import os
import sys

argv = sys.argv[1:]
pdk_root = os.environ["STUB_PDK_ROOT"]
find = ["pdk", "find", "--pdk", "sky130A", "--format", "json"]
place_and_route = [
    "place-and-route", "flow/par-modexp-corners.shard.json",
    "--pdk", "sky130A", "--pdk-root", pdk_root,
    "--backend", "local", "--format", "json",
]

if argv == ["--version"]:
    print("klt 0.0.0-stub")
elif argv in (find, [*find, "--pdk-root", pdk_root]):
    print("{}")
elif argv == place_and_route:
    if "STUB_CORNER_RUNS" not in os.environ:
        sys.exit("stub klt: place-and-route failed before writing a report")
    print(json.dumps({
        "status": os.environ["STUB_STATUS"],
        "corner_runs": [
            {"corner": corner, "stage_reached": stage}
            for corner, stage in json.loads(os.environ["STUB_CORNER_RUNS"])
        ],
    }))
else:
    sys.exit(f"stub klt: unexpected argv {argv}")
'''

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def stage(source_root: Path) -> Path:
    """Make `source_root` the source root a fleet job runs in: the real runner, the committed request, and the stub `klt` ahead of any installed one."""
    for relative in (RUNNER, REQUEST):
        target = source_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / relative, target)
    stub = source_root / "klayout_tools"
    stub.mkdir()
    (stub / "__init__.py").write_text("", encoding="utf-8")
    (stub / "cli.py").write_text(STUB_KLT, encoding="utf-8")
    return source_root


def run_shard(
    source_root: Path, corners: list[str], runs: list[list[str]] | None, status: str
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(source_root)
    env["PDK_ROOT_SHIPPED"] = "pdk"
    env["STUB_PDK_ROOT"] = str((source_root / "pdk").resolve())
    env["STUB_STATUS"] = status
    env.pop("STUB_CORNER_RUNS", None)
    if runs is not None:
        env["STUB_CORNER_RUNS"] = json.dumps(runs)
    return subprocess.run(
        [sys.executable, str(RUNNER), *corners],
        cwd=source_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )


def main() -> int:
    committed = json.loads((REPO_ROOT / REQUEST).read_text(encoding="utf-8"))["pdk"][
        "rebuild_corners"
    ]
    if len(committed) < 3:
        raise RuntimeError(f"{REQUEST} names fewer than three corners; this self-test needs three")
    first, second, third = committed[:3]
    shard = [first, second]
    cases = [
        ("requested corners in committed order exit 0", shard, [[first, "route"], [second, "route"]], "ok", True),
        ("requested corners in reverse order exit 0", shard, [[second, "route"], [first, "route"]], "ok", True),
        ("a substituted corner exits nonzero", shard, [[first, "route"], [third, "route"]], "ok", False),
        ("a duplicate corner exits nonzero", shard, [[first, "route"], [first, "route"]], "ok", False),
        ("a missing corner exits nonzero", shard, [[first, "route"]], "ok", False),
        ("a non-route stage exits nonzero", shard, [[first, "route"], [second, "place"]], "ok", False),
        ("a failed report exits nonzero", shard, [[first, "route"], [second, "route"]], "error", False),
        ("a complete map plus an extra duplicate row exits nonzero", shard, [[first, "route"], [second, "route"], [first, "route"]], "ok", False),
        ("no report exits nonzero", shard, None, "ok", False),
    ]
    with tempfile.TemporaryDirectory(prefix="par-corners-verdict-") as tmp:
        for number, (label, corners, runs, status, expect_ok) in enumerate(cases, 1):
            done = run_shard(stage(Path(tmp) / f"case-{number}"), corners, runs, status)
            problems = []
            if (done.returncode == 0) != expect_ok:
                problems.append(f"exit {done.returncode}, wanted {'0' if expect_ok else 'nonzero'}")
            if (OK_LINE in done.stdout) != expect_ok:
                problems.append(f"{'missing' if expect_ok else 'unexpected'} {OK_LINE!r}")
            if runs is not None and not expect_ok and FAIL_LINE not in done.stdout:
                problems.append(f"missing {FAIL_LINE!r}")
            if runs is None and NO_REPORT_LINE not in done.stdout:
                problems.append(f"missing {NO_REPORT_LINE!r}")
            if "Traceback" in done.stderr:
                problems.append("traceback on stderr")
            detail = "; ".join(problems)
            if problems:
                detail += " | stdout tail: " + " / ".join(done.stdout.strip().splitlines()[-3:])
            check(f"case {number}: {label}", not problems, detail)
    print(f"{len(cases) - len(failures)}/{len(cases)} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
