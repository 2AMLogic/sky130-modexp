"""The executable-stub writer the offline self-tests share.

`write_executable()` is what `test_cross_check_mint.py`,
`test_cross_check_fail.py`, `test_artifact_store.py` and
`test_repo_utils.py` each used to carry a private copy of (twice, in the
last): write a stub `klt` / `iverilog` script to its path and set its
owner execute bit. A change to how the fixtures handle executable
permissions took five edits across four files and could drift between them;
`test_cross_check_exhaustive.py` borrowed the failure suite's copy to avoid
a sixth (issue #885).
`test_mutation_check.py` installs its stub `klt` / `iverilog` through it too
(issue #1135), as do `test_docs_post_stage.py`, `test_extract_openrcx.py`,
`test_gate_level_klt_resolution.py`, `test_run_equiv.py`,
`test_run_rtl_equiv.py` and `test_synth_order_sensitivity.py` (issue #904).

The execute bit is OR-ed into the mode the written file already has, never
assigned over it, so the other permission bits stay as the process's umask
left them -- and `test_repo_utils.py` can clear the bit again for
`resolve_klt()`'s non-executable fallback case.

Each suite keeps its own stub scripts, call logs, environment overrides and
invocation arguments; only the installation is shared.

This module is a plain sibling import (`from _exec_stub import
write_executable`), not a self-test itself: its name is outside the
`test_*.py` glob `scripts/run-self-tests.py` discovers.
"""

from __future__ import annotations

import stat
from pathlib import Path


def write_executable(path: Path, text: str) -> Path:
    """Write `text` to `path`, creating its parent directory if needed, set
    its owner execute bit on top of the mode it already has, and return
    `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path
