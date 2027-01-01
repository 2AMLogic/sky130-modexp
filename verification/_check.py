"""The per-check line, failure list, in-process CLI capture, expected file
digest, output readers, nested-copy directory and fixture `git init` and
staging arguments the offline self-tests share.

`failures` and `check()` are what thirteen suites under `verification/` each
used to carry a byte-identical copy of: print one `PASS <label>` line per
check, or `FAIL <label> -- <detail>` when it fails and a detail is given,
and record a failing check's label in the suite's `failures` list. A change
to that line's format took thirteen edits and could drift between them
(issue #895).

`summarize_checks()` is the stock footer (issue #1429): a blank line, then
`all checks passed` and status 0, or `N check(s) FAILED` and status 1. Only
suites whose wording and exit codes are exactly these call it; a suite with a
bespoke footer keeps its own. It returns the status and leaves exiting to the
caller.

The shared list is only ever read through `len(failures)`,
`if failures:` and iteration over its labels, and nothing rebinds it:
`check()` appends in place, so the name a suite imports and the name this
module appends to are one list.

`scripts/run-self-tests.py` runs every suite in its own Python process, so a
module-level list is still private to one suite. Where a suite imports a
fixture from another, the imported names are constants or helpers that
never call `check()`: `test_cross_check_exhaustive.py` takes `_build_root`,
`_cli`, `_scratch` and `_stub_bin` from `test_cross_check_fail.py`,
`test_mutation_check.py` takes `_stub_bin` from it too, and
`test_cross_check_mint.py` takes `REJECTED`, `STUB` and `klt_stub` from
`test_artifact_store.py`. A fixture that did call `check()` would be
recorded in the importing suite's tally, not the defining suite's.

`test_stage_par_corners_fleet.py` also reports the number of checks run, so
its own `check()` is a counting wrapper: it increments that suite's
`checks_run` and hands the line and the failure record to this module's
`check()`. No counter lives here.

One suite keeps a private copy, and this module does not serve it:
`test_interface_check.py`, whose content hash is attested in the T1 item 9
signoff evidence (`signoff/inventory-item9.json`), so editing it would force
a re-attestation.

`capture_main()` is what two of the thirteen, `test_run_equiv.py` and the
self-test of the RTL equivalence runner that issue #1844 retired, each used
to carry a byte-identical copy of (issue #910), and what
`test_gate_level_klt_resolution.py` uses too (issue #1190). Each drives a
script's `main(argv)` in process and needs the same answer to "what would
this invocation have printed, and what would it have exited with?", so one
helper redirects `sys.stdout` and `sys.stderr` into
two separate strings, calls `main(argv)` and returns `(status, stdout,
stderr)`:

- a normal return -> its own value, as the status;
- `SystemExit` carrying an `int` -> that code;
- `SystemExit` carrying `None` or anything but an `int` -> 1, and a code
  that is not `None` is written to stderr as `str(code)` and a newline,
  which is what the interpreter would have printed for it;
- any other `Exception` -> 1, with the traceback on stderr.

That traceback names this module's `capture_main` frame, between the
fixture's function and the script under test.

`expected_sha256()` is what the same two suites each used to define as a
private `_sha` (issue #943): the `sha256:`-prefixed hex digest of a file's
bytes, which they compare against what a runner recorded. It deliberately
does not call the production `sha256_of`: the runner under test uses that to
produce the values it records, so a regression in it would also move the
expectation and go unnoticed. `test_cross_check_mint.py` uses it for the
same reason when comparing the file digests in a minted record.

`read_stub_calls()` and `read_run_summary()` are the two output readers the
same two suites each used to define as identical `Fixture` methods (issue
#1427): the stub log, one JSON argument list per line in call order, and the
runner's `run-summary.json` under its output directory. Both read the file
afresh on every call and, by default, let a missing or malformed file raise.
The one exception is opt-in: `read_stub_calls(log, missing_ok=True)` returns
an empty list for a log that does not exist, for a caller whose stub may never
have launched (`test_extract_openrcx.py` and `test_stage_par_corners_fleet.py`,
issue #1549; `test_cross_check_mint.py`, whose stubs put the seed they were
handed ahead of their arguments, issue #1891). A malformed line raises in
either mode. The summary's filename is spelled out here rather than taken
from a runner, so a runner that stopped writing that file is still caught.

`vendor_nested_copies()` is the directory three suites each used to build by
hand for their nested-copy case (issue #1940). `test_repo_utils.py`,
`test_check_pins.py` and `test_check_records.py` copy `_repo_utils.py`, alone
or beside a checker, into a fixture repository and require the copy to
resolve that repository's root. Each put the copy in `<root>/common/`,
exactly as deep as this repo's own `verification/`, so a lookup hard-coded
to the parent of the module's directory
(`Path(__file__).resolve().parent.parent`) found the fixture root in both
layouts and passed all three. The helper puts the copies in
`<root>/verification/common/`, one directory deeper than this repo's layout,
where that lookup answers `<root>/verification` instead. It creates the
directory, copies the files it is handed under their own names and returns
the directory; the repository, working directory, subprocesses and
assertions stay in each suite. It lives here, not in `_repo_utils.py` or a
checker, because those are the files a consumer vendors and only the
self-tests need it. None of the three takes `check()` or `failures` from
this module: each prints and tallies its results in a format of its own,
which those do not serve.

Of the CLI fixtures, nothing else moves in here. `argv`, the environment, the
script's module-level path overrides and their restoration in a `finally` stay
in each fixture, since those differ per script, and the `finally` runs whether
or not `main()` raised. The helper reads neither `check()` nor `failures`:
a suite decides for itself what a captured status or stream means.

`FIXTURE_INIT` holds the `git` arguments six suites create their throwaway
repositories with (issue #1969): `init -q --template= -b main`. Left to
itself, `git init` takes two things from the caller. The initial branch is
the caller's `init.defaultBranch`: `test_check_records.py` keeps its
append-only base in `refs/heads/fixture-base`, and where that was also the
default, the base was the checked-out branch, so each commit moved it along
with `HEAD` and the linter compared an edit with itself. The template is
`$GIT_TEMPLATE_DIR`, else `init.templateDir`, else the installation's own:
one holding an `info/exclude` gave the new repository ignore rules no
fixture wrote, so the real `git check-ignore` that
`test_synth_order_sensitivity.py` relies on called its visible directory
ignored. An empty `--template=` copies nothing, and `-b main` names the
branch whatever the default is. The tuple begins with the subcommand and
stops short of the directory, so a caller appends the path to create
(`git *FIXTURE_INIT <root>`), or nothing to initialize its working
directory. `test_check_artifact_manifests.py`, `test_check_pins.py`,
`test_check_records.py`, `test_cross_check_mint.py`, `test_repo_utils.py`
and `test_synth_order_sensitivity.py` use it for every repository they
create with a work tree; each keeps its own launcher and error handling.
The bare repository in `test_repo_utils.py` keeps its own arguments: having
no work tree is what that case tests.

`FIXTURE_ADD` holds the `git` arguments three suites stage their throwaway
repositories with (issue #1938): `add -A --` with `core.excludesFile` set to
the null device for that one command. Git consults the caller's excludes
file while staging (the configured one, or `git/ignore` under
`$XDG_CONFIG_HOME` or `~/.config` when none is configured), so a rule there
that matched a fixture file left it out of the index with no error, and the
case went on to test a repository it had not described. The tuple begins
with the `-c` option, so it goes where the subcommand would
(`git -C <repo> *FIXTURE_ADD`), and ends with `--`, so a caller appends the
paths to stage, or nothing for the whole working tree.
`test_check_artifact_manifests.py`, `test_check_records.py` and
`test_cross_check_mint.py` use it for every `git add` they run; each keeps
its own launcher, committer identity and commits. Nothing else about staging
is pinned here: a fixture's own `.gitignore` or `info/exclude` would still
apply, and no fixture in those suites has either (`FIXTURE_INIT`'s empty
template; issue #1900).

This module is a plain sibling import (`from _check import capture_main,
check, failures`), not a self-test itself: its name is outside the
`test_*.py` glob `scripts/run-self-tests.py` discovers.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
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


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def summarize_checks() -> int:
    """Print the stock result footer for `failures`; return the exit status."""
    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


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


def expected_sha256(path: Path) -> str:
    """The `sha256:<hex>` digest of `path`, computed independently of the code under test."""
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
    """The parsed `run-summary.json` a runner wrote under `out_dir`."""
    return json.loads((out_dir / "run-summary.json").read_text(encoding="utf-8"))


def vendor_nested_copies(root: Path, *sources: Path) -> Path:
    """Copy `sources` into a new `root/verification/common/`; return that directory.

    Each file keeps its own name. Missing parents are created; the directory
    itself must not exist yet. It is one level deeper than this repo keeps
    the same files, so its parent is not `root`.
    """
    nested = root / "verification" / "common"
    nested.mkdir(parents=True)
    for source in sources:
        shutil.copyfile(source, nested / source.name)
    return nested
