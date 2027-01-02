"""Helpers the offline self-tests under `verification/` share.

Each function below documents its own contract. Two things are not visible
from any one of them:

- `failures` is one module-level list, and `check()` only ever appends to it.
  `scripts/run-self-tests.py` runs each suite in its own process, so the list
  is private to one suite. If a suite imports a fixture from another suite
  and that fixture calls `check()`, the result counts for the importing one.
- `test_interface_check.py` keeps a private copy of `check()` and `failures`.
  Its content hash is attested in the T1 item 9 signoff evidence
  (`verification/signoff/inventory-item9.json`), so editing it forces a
  re-attestation.

The name is outside the `test_*.py` glob that runner discovers, so this file
is not run as a self-test.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import traceback
from pathlib import Path
from typing import Callable

failures: list[str] = []

# `git` arguments that create a fixture repository with a work tree whatever
# the caller's template directory and default branch are; the directory, if
# any, goes last.
FIXTURE_INIT = ("init", "-q", "--template=", "-b", "main")

# `git` arguments that stage a fixture repository whatever the caller's
# excludes file says; paths, if any, go after the final `--`.
FIXTURE_ADD = ("-c", f"core.excludesFile={os.devnull}", "add", "-A", "--")

# `git` arguments that commit a fixture repository whatever the caller's
# signing configuration says; `-m <message>` goes after the final `-q`.
FIXTURE_COMMIT = (
    "-c", "user.email=t@example.invalid", "-c", "user.name=test",
    "commit", "--no-gpg-sign", "-q",
)


def commit_fixture(root: Path, message: str, *paths: str) -> None:
    """Stage `paths` of the fixture repository at `root`, then commit them as `message`.

    The staging is `FIXTURE_ADD`, so a rule in the caller's excludes file
    cannot leave a fixture file out; the commit is `FIXTURE_COMMIT`, so the
    caller's signing configuration does not apply. Both run with
    `check=True`, so a Git failure raises. With no `paths` Git stages the
    whole fixture.
    """
    git = ["git", "-C", str(root)]
    subprocess.run(git + [*FIXTURE_ADD, *paths], check=True)
    subprocess.run([*git, *FIXTURE_COMMIT, "-m", message], check=True)


def unmerge_index_entry(root: Path, path: str, blob: str) -> None:
    """Leave `path` unmerged in the index of the fixture repository at `root`.

    Stages 1, 2 and 3 all name `blob`, an object ID already in the
    repository, as a regular file. Any stage-0 entry is dropped first; `path`
    need not have one. `path` is relative to `root` and may hold any character
    Git allows. The working tree is not touched. A Git failure raises.
    """
    entries = [f"0 {'0' * len(blob)}\t{path}"]  # mode 0 removes the path
    entries += [f"100644 {blob} {stage}\t{path}" for stage in (1, 2, 3)]
    subprocess.run(
        ["git", "-C", str(root), "update-index", "-z", "--index-info"],
        input=b"".join(os.fsencode(entry) + b"\0" for entry in entries),
        check=True,
    )


def check(label: str, ok: bool, detail: str = "") -> None:
    """Print one result line for a check; record a failing one's label in `failures`.

    The line is `PASS <label>` or `FAIL <label>`. A failing check that is
    given a detail prints `FAIL <label> -- <detail>`.
    """
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def summarize_checks() -> int:
    """Print the stock result footer for `failures`; return the exit status.

    The footer is a blank line, then `all checks passed` with status 0 or
    `N check(s) FAILED` with status 1. The status is returned, and exiting
    is left to the caller. A suite with other wording or exit codes keeps
    its own footer.
    """
    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


def capture_main(main: Callable[[list[str]], int], argv: list[str]) -> tuple[int, str, str]:
    """Call `main(argv)` with both streams captured; return (status, stdout, stderr).

    The status is what `main` returns, or the code of a `SystemExit` that
    carries an `int`. Any other `SystemExit` (`None` included) or `Exception`
    gives 1. Of those, a code other than `None` is also written to stderr as
    `str(code)` and a newline, and an `Exception` as its traceback.
    """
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


def expected_sha256(path: Path) -> str:
    """The `sha256:<hex>` digest of `path`, computed independently of the code under test.

    It does not call the production `sha256_of`. The code under test records
    its digests with that, so a fault there would move the recorded value
    and this expectation together and go unnoticed.
    """
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def read_stub_calls(log: Path, *, missing_ok: bool = False) -> list[list[str]]:
    """The argument lists a stub appended to `log`, one JSON line each, in order.

    A missing `log` raises `FileNotFoundError` unless `missing_ok`, which reads
    it as no calls (the stub never launched).
    """
    try:
        text = log.read_text(encoding="utf-8")
    except FileNotFoundError:
        if missing_ok:
            return []
        raise
    return [json.loads(line) for line in text.splitlines()]


def read_run_summary(out_dir: Path) -> dict:
    """The parsed `run-summary.json` a runner wrote under `out_dir`.

    The file name is spelled out here, not taken from the runner, so a runner
    that stops writing that file is caught. A missing or malformed file
    raises.
    """
    return json.loads((out_dir / "run-summary.json").read_text(encoding="utf-8"))


def vendor_nested_copies(root: Path, *sources: Path) -> Path:
    """Copy `sources` into a new `root/verification/common/`; return that directory.

    Each file keeps its own name. Missing parents are created; the directory
    itself must not exist yet. It is one level deeper than this repo keeps
    the same files, so its parent is not `root`. A lookup hard-coded to
    `Path(__file__).resolve().parent.parent` finds `root` from `root/common/`
    and so passes there; from this directory it finds `root/verification`.
    """
    nested = root / "verification" / "common"
    nested.mkdir(parents=True)
    for source in sources:
        shutil.copyfile(source, nested / source.name)
    return nested
