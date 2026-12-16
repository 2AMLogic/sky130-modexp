"""Parent-`$PATH` stand-ins shared by the two fleet self-tests.

`standins_on_parent_path()` and `launches()` are what
`test_stage_par_corners_fleet.py` and `test_run_par_corners_fleet.py` each
used to carry a private copy of: a recording stand-in for each host tool a
child of the test must never reach, first on the test process's `$PATH` for
the run, and the log the stand-ins write. Both suites run their real CLI in
a child with a fixture-only environment (issues #600 and #604); before
that, a child that kept the test's `$PATH` ran whatever the host had
installed -- the host's `klt` began staging the PDK, and the runner's
environment report ran the host's `openroad` and `yosys` -- once per tool
per case, outside every assertion. A stand-in only records that it was
launched and fails, so a child that reaches the parent `$PATH` is caught
whatever the host has there.

Centralizing the stand-ins here means a change to how they are installed,
or to how `$PATH` is restored, happens once instead of being replayed --
and drifting -- across two files (issue #615). Each suite keeps its own
tool set, its own child environment and its own diagnostic: the stager
reports any `klt` launch, the runner reports which tools launched. Both
clear the log between cases through `launches()`.

This module is a plain sibling import (`from _path_standins import ...`),
not a self-test itself. It lives with the verification code, not under
`flow/`: the fleet stager archives the runner beside no test fixture, so
the staged payload takes no dependency on it.
"""

from __future__ import annotations

import contextlib
import os
import sys
from collections.abc import Iterator
from pathlib import Path


@contextlib.contextmanager
def standins_on_parent_path(directory: Path, tools: tuple[str, ...]) -> Iterator[Path]:
    """Put a stand-in for each tool in `tools` first on this process's `$PATH` -- the
    parent environment a child of the test would inherit, where a host's own install
    sits -- for the block, and yield the log the stand-ins write when launched.

    `$PATH` is restored on exit: to what it was, or unset if it was unset."""
    directory.mkdir(parents=True, exist_ok=True)
    log = directory / "launched.log"
    for name in tools:
        path = directory / name
        path.write_text(
            f"#!{sys.executable}\n"
            "import sys\n"
            f"\nwith open({str(log)!r}, 'a', encoding='utf-8') as handle:\n"
            f"    handle.write({name!r} + '\\n')\n"
            f"sys.exit('sentinel {name}: launched from the parent $PATH')\n",
            encoding="utf-8",
        )
        path.chmod(0o755)
    parent = os.environ.get("PATH")
    os.environ["PATH"] = str(directory) + (os.pathsep + parent if parent is not None else "")
    try:
        yield log
    finally:
        if parent is None:
            del os.environ["PATH"]
        else:
            os.environ["PATH"] = parent


def launches(log: Path) -> list[str]:
    """The stand-ins launched since `log` was last read, by name, in launch order;
    the log is cleared for the next case either way."""
    if not log.exists():
        return []
    launched = log.read_text(encoding="utf-8").splitlines()
    log.unlink()
    return launched
