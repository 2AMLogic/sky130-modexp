"""The per-check line, failure list and in-process CLI capture the offline
self-tests share.

`failures` and `check()` are what thirteen suites under `verification/` each
used to carry a byte-identical copy of: print one `PASS <label>` line per
check, or `FAIL <label> -- <detail>` when it fails and a detail is given,
and record a failing check's label in the suite's `failures` list. A change
to that line's format took thirteen edits and could drift between them
(issue #895).

Each suite keeps its own final summary and exit code, since those differ in
wording. The shared list is only ever read through `len(failures)`,
`if failures:` and iteration over its labels, and nothing rebinds it:
`check()` appends in place, so the name a suite imports and the name this
module appends to are one list.

`scripts/run-self-tests.py` runs every suite in its own Python process, so a
module-level list is still private to one suite. Where a suite imports a
fixture from another, the imported names are constants or helpers that
never call `check()`: `test_cross_check_exhaustive.py` takes `STUB_IVERILOG`,
`STUB_KLT`, `_build_root` and `_cli` from `test_cross_check_fail.py`, and
`test_cross_check_mint.py` takes `REJECTED` and `STUB` from
`test_artifact_store.py`. A fixture that did call `check()` would be
recorded in the importing suite's tally, not the defining suite's.

Two suites keep a private copy, and this module does not serve them:
`test_stage_par_corners_fleet.py`, whose `check()` also counts the checks
run, and `test_interface_check.py`, whose content hash is attested in the T1
item 9 signoff evidence (`signoff/inventory-item9.json`), so editing it
would force a re-attestation.

`capture_main()` is what two of the thirteen, `test_run_equiv.py` and
`test_run_rtl_equiv.py`, each used to carry a byte-identical copy of (issue
#910). Both drive their runner's `main(argv)` in process and need the same
answer to "what would this invocation have printed, and what would it have
exited with?", so one helper redirects `sys.stdout` and `sys.stderr` into
two separate strings, calls `main(argv)` and returns `(status, stdout,
stderr)`:

- a normal return -> its own value, as the status;
- `SystemExit` carrying an `int` -> that code;
- `SystemExit` carrying `None` or anything but an `int` -> 1, and a code
  that is not `None` is written to stderr as `str(code)` and a newline,
  which is what the interpreter would have printed for it;
- any other `Exception` -> 1, with the traceback on stderr.

That traceback names this module's `capture_main` frame, between the
fixture's `run()` and the runner.

Nothing else moves in here. `argv`, the environment, the runner's
module-level path overrides and their restoration in a `finally` stay in
each fixture, since those differ per runner, and the `finally` runs whether
or not `main()` raised. The helper reads neither `check()` nor `failures`:
a suite decides for itself what a captured status or stream means.

This module is a plain sibling import (`from _check import capture_main,
check, failures`), not a self-test itself: its name is outside the
`test_*.py` glob `scripts/run-self-tests.py` discovers.
"""

from __future__ import annotations

import contextlib
import io
import traceback
from typing import Callable

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def capture_main(main: Callable[[list[str]], int], argv: list[str]) -> tuple[int, str, str]:
    """Call `main(argv)` with both streams captured; return (status, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(argv)
    except SystemExit as exc:
        rc = exc.code if isinstance(exc.code, int) else 1
        if exc.code is not None and not isinstance(exc.code, int):
            err.write(str(exc.code) + "\n")
    except Exception:
        rc = 1
        traceback.print_exc(file=err)
    return rc, out.getvalue(), err.getvalue()
