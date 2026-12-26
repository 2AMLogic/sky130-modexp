"""The per-check line and failure list the offline self-tests share.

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

This module is a plain sibling import (`from _check import check,
failures`), not a self-test itself: its name is outside the `test_*.py` glob
`scripts/run-self-tests.py` discovers.
"""

from __future__ import annotations

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)
