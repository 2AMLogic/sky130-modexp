#!/usr/bin/env python3
"""Self-test for `verification/_repo_utils.py`.

`_repo_utils.py` is the single home for the repo-root resolution and content
hashing every `verification/` entry point uses (issue #329). That makes it
the one place those contracts are worth testing: once a checker is a bare
`from _repo_utils import REPO_ROOT`, a per-checker nested-copy harness would
be re-testing `find_repo_root()` through a subprocess wrapper rather than
testing anything checker-specific. So the contracts live here, once:

1. `$REPO_ROOT` wins over git, and is returned resolved.
2. With `$REPO_ROOT` unset, the root is `git rev-parse --show-toplevel` run
   from *this module's own directory* -- not the caller's cwd, and not the
   importing script's depth. Proved by copying `_repo_utils.py` one
   directory deeper into a fixture repo and importing it from outside that
   repo entirely.
3. `strict=True` (the default) exits when neither resolves; `strict=False`
   returns `None` instead. The two CLIs that offer `--repo-root`
   (`check_pins.py`, `check_artifact_manifests.py`) depend on the second:
   importing `find_repo_root` must not kill the process before argparse has
   seen the flag.
4. `REPO_ROOT` resolves lazily, so importing only `find_repo_root` from
   outside a git work tree succeeds.
5. `sha256_of()` hashes file bytes, `sha256:`-prefixed by default and bare
   hex under `prefix=False` -- the two forms the committed pins files and
   artifact manifests compare against, from one implementation -- reading
   the file in fixed-size chunks (issue #587): an empty file and a file
   several chunks long with a partial tail each hash, in both forms, to an
   independent whole-buffer hash, and hashing the long one never holds half
   of it in memory.
6. The fleet stager (`flow/stage-par-corners-fleet.py`) takes `sha256_of`
   from here and carries no hash loop of its own (issue #587), checked
   statically (AST) the way the cross-check drivers' imports are in 10.
7. The lazily resolved `REPO_ROOT` stays patchable: assigning it redirects
   `run_git()` -- the fixture-isolation contract `test_cross_check_mint.py`
   depends on, and exactly what a cache-only read silently deadened (PR #333
   review).
8. `resolve_klt()` implements the documented `klt` precedence (issue #382,
   consolidating the two drivers' private copies, issues #350/#376): `$KLT`
   verbatim when set and non-empty -- even when the path does not exist, so
   a typo'd pin fails loudly at the `klt` invocation it drives instead of
   silently falling back -- then the `klt` beside the running interpreter
   (or the caller's `preferred=` executable, item 12), then `klt` on
   `$PATH`, then `None` (each caller owns its own FATAL
   wording for the `None` case, pinned in the callers' own self-tests).
9. `klt_error_message()` unwraps klt's `--format json` stderr error
   envelope to the bare message and passes anything else (a traceback, a
   crash before the envelope) through tail-truncated via `tail()`, which
   keeps the *end* -- where simulator diagnostics put the actual failure.
10. `PINNED_BASE_SEED` / `DEFAULT_CASES` / `width_seed()` (issue #491,
   consolidating the pinned cross-check constants each driver kept a
   private copy of, held equal only by a comment): the values are the
   recorded evidence's, the per-`WIDTH` seed is `base * 1000 + width` and
   distinct per width, and both cross-check drivers take all three from
   here -- checked statically (AST), so a re-added private copy in either
   driver file fails this test without a simulation run.
11. `run_klt_cross_check()` (same issue, the last duplicated block): writes
    the request, removes a stale transcript, forwards `CROSS_CHECK_*` over
    an inherited value, returns klt's decoded envelope / raw stderr /
    transcript verdict, treats klt's exit 3 (a *failing* verdict, envelope
    on stdout) as a result rather than an error, and raises
    `KltInvocationError` -- carrying the exit code and the unwrapped stderr
    -- when stdout is not the envelope. Its transcript verdict is never
    clean for a transcript with no rows, even at 0 of 0 (issue #693): a
    run that observed nothing compared nothing, however klt voted.
    12. The fleet stager also resolves `klt` through `resolve_klt()`
    (issue #574), checked statically like 6, so its private candidate
    loop -- which passed over a missing `$KLT` to the checkout venv --
    cannot return. `resolve_klt(preferred=...)` stands in for the
    interpreter-adjacent leg with the caller's own executable (the
    stager's checkout `.venv/bin/klt`): still behind `$KLT`, skipping a
    candidate that cannot execute, and never falling back to the
    interpreter-adjacent `klt` it replaced.
13. `read_transcript()`'s `widths` summary and `transcript_width_error()`
    (issue #676): the reader groups the rows by the `width` each reports,
    and the judge accepts a transcript only when every row carries the
    requested width as an integer -- naming the first offending row, what
    it reports and how many rows report the same when one does not. A row
    with no `width`, or the right digits in another JSON type, is not that
    evidence; a missing transcript stays the completeness check's finding.
    14. `run_klt_functional_verification()` (issue #753): the one
    `klt functional-verification` invocation and stdout decode, which
    `run_klt_cross_check()` and `interface_check.run_klt()` both call so
    the cross-check drivers and the interface regression judge "a response
    envelope" by one rule. `extra` arguments follow the request path ahead
    of `--format json -o` (the mutant leg's `--mutations <proposals.json>`);
    a given `env` replaces the child's environment, an absent one inherits
    it. A JSON object comes back as `(envelope, raw stderr)` whatever klt's
    exit (3 is a failing *verdict*); invalid JSON raises
    `KltInvocationError` carrying the exit code and the unwrapped stderr;
    and valid JSON that is not an object (`[]`, `null`) raises it too,
    naming the type printed -- where the cross-check runners used to crash
    on `envelope.get` and only the interface runner refused it.
15. `run_klt_pdk_find()` (issue #764): the one `klt pdk find --pdk
    <variant> --format json` query and decode, which the gate-level
    cross-check, the equivalence runner and the fleet stager each carried
    a copy of -- and which had drifted on a PDK that does not resolve into
    a traceback, a one-line FATAL and klt's raw JSON error document. The
    report comes back decoded with `assets.libs_ref` a non-empty string;
    `version` passes through as klt reports it, `null` included, because
    an unknown or off-pin version is each caller's own check. A non-zero
    exit raises `KltPdkFindError` carrying the exit code and klt's
    unwrapped stderr -- with a report on stdout too -- and so does an
    exit-0 stdout that is not JSON, is JSON of another type, has no
    `version` key or names no `libs_ref`. A `klt` that cannot be started
    stays an `OSError`: each caller words that itself. The three callers
    are held to the helper statically (AST), like 6 and 12, so a private
    query cannot return.
 16. `reexec_into_venv_if_needed()` (issue #834, which retired the separate
    `VENV_PYTHON` attribute that spelled the venv interpreter path a second
    time): the four callers take the helper from here, name no such
    attribute, and pass four distinct guard names -- read from the calls
    themselves, so the names exercised are the ones in use. With cocotb
    made unavailable to the probe and `os.execv` replaced by a recorder,
    the helper launches `<root>/.venv/bin/python3` under a fixture root
    once, with the caller's arguments, though another script's guard is
    already set; the first call sets its own guard, so the second launches
    nothing. The fixture `python3` is a symlink to the very interpreter
    running the probe, so a comparison by resolved binary would wrongly
    read as already inside the venv. cocotb importable, or the interpreter
    already the venv's by directory, launches nothing and leaves the guard
    unset; outside a git tree nothing resolves the root until cocotb has
    failed, and the path then follows the root to the same FATAL.

Usage: python3 verification/test_repo_utils.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

MODULE = Path(__file__).resolve().parent / "_repo_utils.py"

failures: list[str] = []


def record(label: str, ok: bool, detail: str = "") -> None:
    print(f"{'PASS' if ok else 'FAIL'}: {label}")
    if not ok:
        failures.append(label)
        if detail:
            print("  " + detail.strip().replace("\n", "\n  "))


@contextlib.contextmanager
def _env(**overrides: str) -> Iterator[None]:
    """Overlay `overrides` onto `os.environ` for the duration of the block.

    Restores the whole mapping on exit (the same clear + reload the
    precedence case does by hand), so a `CROSS_CHECK_*` value planted here
    to prove the runner overrides it cannot leak into a later case.
    """
    saved = dict(os.environ)
    os.environ.update(overrides)
    try:
        yield
    finally:
        os.environ.clear()
        os.environ.update(saved)


def _write_exec(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def run_probe(module_dir: Path, code: str, *, cwd: Path, repo_root: str | None) -> tuple[int, str]:
    """Run `code` in a fresh interpreter with `module_dir` on `sys.path`.

    A subprocess is the only honest way to test import-time behaviour: the
    strict branch calls `sys.exit()`, and the lazy resolution is memoized
    per process.
    """
    env = {k: v for k, v in os.environ.items() if k not in ("REPO_ROOT", "PYTHONPATH")}
    if repo_root is not None:
        env["REPO_ROOT"] = repo_root
    prog = f"import sys; sys.path.insert(0, {str(module_dir)!r})\n" + code
    res = subprocess.run(
        [sys.executable, "-c", prog], cwd=cwd, env=env, capture_output=True, text=True
    )
    return res.returncode, res.stdout + res.stderr


def case_env_wins_and_is_resolved() -> None:
    """$REPO_ROOT beats the git lookup, and comes back resolved."""
    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        target = Path(tmp) / "elsewhere"
        (target / "sub").mkdir(parents=True)
        # Deliberately unresolved: a trailing `sub/..` must collapse.
        rc, out = run_probe(
            MODULE.parent,
            "from _repo_utils import REPO_ROOT; print(REPO_ROOT)",
            cwd=Path(tmp),
            repo_root=str(target / "sub" / ".."),
        )
        ok = rc == 0 and out.strip() == str(target.resolve())
        record("$REPO_ROOT wins over git and is returned resolved", ok, f"exit {rc}: {out}")


def case_nested_copy_uses_its_own_git_toplevel() -> None:
    """The module copied one directory deeper, imported from outside the
    fixture repo, still resolves that repo's toplevel."""
    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        repo = Path(tmp) / "fixture"
        (repo / "common").mkdir(parents=True)
        subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
        shutil.copyfile(MODULE, repo / "common" / "_repo_utils.py")
        rc, out = run_probe(
            repo / "common",
            "from _repo_utils import REPO_ROOT; print(REPO_ROOT)",
            cwd=Path(tmp),  # outside the fixture repo on purpose
            repo_root=None,
        )
        want = str(Path(subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()))
        ok = rc == 0 and out.strip() == want
        record(
            "nested copy resolves the enclosing repo, not its parent dir or the cwd",
            ok,
            f"exit {rc}, want {want}: {out}",
        )
        # The copy's own parent directory is NOT the answer: if it were, the
        # assertion above would be vacuous.
        record(
            "fixture is shaped so the parent-dir answer would differ",
            want != str(repo / "common") and want != str(Path(tmp)),
            f"toplevel {want}",
        )


def _nongit_dir(tmp: Path) -> Path | None:
    """A directory holding a copy of the module and provably not in a repo."""
    d = tmp / "loose"
    d.mkdir()
    shutil.copyfile(MODULE, d / "_repo_utils.py")
    probe = subprocess.run(
        ["git", "-C", str(d), "rev-parse", "--show-toplevel"], capture_output=True, text=True
    )
    return d if probe.returncode != 0 else None


def case_strict_modes_outside_a_git_tree() -> None:
    """strict=True exits; strict=False returns None; and importing only
    `find_repo_root` does not resolve anything at all."""
    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        loose = _nongit_dir(Path(tmp))
        if loose is None:
            record("temp dir is outside any git work tree (precondition)", False,
                   "the system temp dir is inside a git repo; cannot test the no-git branch")
            return
        record("temp dir is outside any git work tree (precondition)", True)

        rc, out = run_probe(
            loose,
            "from _repo_utils import REPO_ROOT; print(REPO_ROOT)",
            cwd=Path(tmp), repo_root=None,
        )
        record(
            "strict REPO_ROOT access exits with a FATAL message outside a git tree",
            rc != 0 and "not inside a git work tree" in out,
            f"exit {rc}: {out}",
        )

        rc, out = run_probe(
            loose,
            "from _repo_utils import find_repo_root\n"
            "print('NONE' if find_repo_root(strict=False) is None else 'SOMETHING')",
            cwd=Path(tmp), repo_root=None,
        )
        record(
            "find_repo_root(strict=False) returns None instead of exiting",
            rc == 0 and out.strip() == "NONE",
            f"exit {rc}: {out}",
        )

        rc, out = run_probe(
            loose,
            "from _repo_utils import find_repo_root\nprint('IMPORTED')",
            cwd=Path(tmp), repo_root=None,
        )
        record(
            "importing find_repo_root alone never resolves the root (lazy attributes)",
            rc == 0 and out.strip() == "IMPORTED",
            f"exit {rc}: {out}",
        )

        rc, out = run_probe(
            loose,
            "import _repo_utils\n"
            "try:\n"
            "    _repo_utils.NOT_A_THING\n"
            "except AttributeError as exc:\n"
            "    print('ATTRIBUTEERROR')\n",
            cwd=Path(tmp), repo_root=None,
        )
        record(
            "an unknown module attribute still raises AttributeError",
            rc == 0 and out.strip() == "ATTRIBUTEERROR",
            f"exit {rc}: {out}",
        )


def case_patching_repo_root_redirects_run_git() -> None:
    """`_repo_utils.REPO_ROOT = fixture` must redirect `run_git()`.

    `run_git` reads the module attribute before the memoized resolver, so
    assigning the attribute stays the fixture-isolation mechanism
    `test_cross_check_mint.py` uses. A read that only consults
    `_repo_root()` keeps running git against the real repo while the patch
    looks effective -- the regression PR #333's review caught, invisible
    to a test that never asserts on the value.
    """
    real = subprocess.run(
        ["git", "-C", str(MODULE.parent), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        repo = Path(tmp) / "fixture"
        repo.mkdir()
        subprocess.run(["git", "init", "--quiet", str(repo)], check=True)
        want = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        record("fixture root differs from this checkout's root (precondition)",
               want != real, f"fixture {want}, real {real}")
        rc, out = run_probe(
            MODULE.parent,
            "import _repo_utils\n"
            f"_repo_utils.REPO_ROOT = {str(repo)!r}\n"
            "print(_repo_utils.run_git('rev-parse', '--show-toplevel'))\n",
            cwd=Path(tmp),  # outside the fixture repo, like the real callers
            repo_root=None,
        )
        record("patching _repo_utils.REPO_ROOT redirects run_git()",
               rc == 0 and out.strip() == want, f"exit {rc}, want {want}: {out}")
        # Control, the direction the regression was measured in: without the
        # patch the same probe resolves this checkout, not the fixture.
        rc2, out2 = run_probe(
            MODULE.parent,
            "import _repo_utils\n"
            "print(_repo_utils.run_git('rev-parse', '--show-toplevel'))\n",
            cwd=Path(tmp),
            repo_root=None,
        )
        record("unpatched run_git() resolves the real repo, not the fixture",
               rc2 == 0 and out2.strip() == real, f"exit {rc2}, want {real}: {out2}")


def case_sha256_prefix_contract() -> None:
    """One algorithm, two serializations: prefixed and bare hex."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import sha256_of

    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        f = Path(tmp) / "payload.bin"
        payload = b"the bytes that get hashed\n\x00\xff"
        f.write_bytes(payload)
        want = hashlib.sha256(payload).hexdigest()
        record("sha256_of() returns sha256:<hex> by default",
               sha256_of(f) == f"sha256:{want}", sha256_of(f))
        record("sha256_of(prefix=False) returns bare hex",
               sha256_of(f, prefix=False) == want, sha256_of(f, prefix=False))
        record("both forms are the same digest",
               sha256_of(f) == "sha256:" + sha256_of(f, prefix=False))
        record("prefix is keyword-only (a positional second arg is rejected)",
               _rejects_positional(sha256_of, f))


def _rejects_positional(fn, arg) -> bool:
    try:
        fn(arg, False)
    except TypeError:
        return True
    return False


# A file several chunks long, with a partial tail: about 8 MiB. Long enough
# that a whole-file read and a chunked one peak at clearly different
# allocations whatever the chunk size, small enough to write in a self-test.
STREAMED_PAYLOAD = bytes(range(256)) * (8 * 1024 * 1024 // 256) + b"\x00\xffpartial tail"


def case_sha256_streams_large_files() -> None:
    """`sha256_of()` reads its file in chunks (issue #587), so hashing a
    staged tarball or a routed layout never needs the file to fit in memory.

    The digest first, in both forms, against an independent whole-buffer
    hash: the empty file (whose only read is the loop's end-of-file one) and
    the multi-chunk file. Then the property a whole-file read cannot meet,
    which the digest alone would not detect because both read every byte:
    tracing the Python allocations of one call over the multi-chunk file,
    the peak stays under half the file."""
    sys.path.insert(0, str(MODULE.parent))
    import tracemalloc

    from _repo_utils import sha256_of

    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        want: dict[Path, str] = {}
        for name, content in (("empty.bin", b""), ("multi-chunk.bin", STREAMED_PAYLOAD)):
            f = Path(tmp) / name
            f.write_bytes(content)
            want[f] = hashlib.sha256(content).hexdigest()
        for f, hexdigest in want.items():
            record(f"{f.name}: sha256_of() returns sha256:<hex>",
                   sha256_of(f) == f"sha256:{hexdigest}", sha256_of(f))
            record(f"{f.name}: sha256_of(prefix=False) returns bare hex",
                   sha256_of(f, prefix=False) == hexdigest, sha256_of(f, prefix=False))

        big = Path(tmp) / "multi-chunk.bin"
        # Measure only this hash's own allocations, and leave a caller's
        # tracing session (`python -X tracemalloc`) running afterwards.
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            live = tracemalloc.is_tracing()
            tracemalloc.reset_peak()
            before, _ = tracemalloc.get_traced_memory()
            got = sha256_of(big, prefix=False)
            _, peak_abs = tracemalloc.get_traced_memory()
            peak = peak_abs - before
        finally:
            if not was_tracing:
                tracemalloc.stop()
        bound = len(STREAMED_PAYLOAD) // 2
        record("hashing the multi-chunk file holds under half of it in memory (read in chunks)",
               live and got == want[big] and peak < bound,
               f"peak {peak} bytes traced of {len(STREAMED_PAYLOAD)}, tracing live: {live}")


def case_stager_takes_sha256_of_from_here() -> None:
    """The fleet stager hashes through `sha256_of()` (issue #587), not a
    private copy.

    Read statically, the way the cross-check drivers' imports are read in
    `case_pinned_constants_and_width_seed`, so a re-added helper fails here
    without a staging run: a second implementation is a second place for the
    netlist pin check and the tarball log to drift from the hash every
    checker computes. `flow/run-par-corners-fleet.py` keeps its own loop on
    purpose and is not read here -- it is archived into the fleet payload as
    a single file, beside no `_repo_utils.py` to import."""
    stager = MODULE.parent.parent / "flow" / "stage-par-corners-fleet.py"
    tree = ast.parse(stager.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
        for alias in node.names
    }
    record("stage-par-corners-fleet.py imports sha256_of from _repo_utils",
           "sha256_of" in imported, f"imported {sorted(imported)}")
    defined = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    record("stage-par-corners-fleet.py defines no sha256_of of its own",
           "sha256_of" not in defined, f"defines {sorted(defined & {'sha256_of'})}")
    imported_modules = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    record("stage-par-corners-fleet.py imports no hashlib (no hash loop of its own)",
           "hashlib" not in imported_modules, f"imports {sorted(imported_modules & {'hashlib'})}")


def case_stager_resolves_klt_through_here() -> None:
    """The fleet stager resolves `klt` through `resolve_klt()` (issue #574),
    not a private candidate loop.

    Read statically like the hash above. The stager's own loop tried `$KLT`,
    the checkout `.venv` and `$PATH` and passed over a missing `$KLT`, so a
    mistyped pin staged with whatever else was installed -- the silent
    fallback issues #376/#382 took out of the cross-check drivers. The legs
    themselves run through the real CLI in
    `verification/test_stage_par_corners_fleet.py`."""
    stager = MODULE.parent.parent / "flow" / "stage-par-corners-fleet.py"
    tree = ast.parse(stager.read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
        for alias in node.names
    }
    record("stage-par-corners-fleet.py imports resolve_klt from _repo_utils",
           "resolve_klt" in imported, f"imported {sorted(imported)}")
    called = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
    }
    record("stage-par-corners-fleet.py calls resolve_klt",
           "resolve_klt" in called, f"calls {sorted(name for name in called if 'klt' in name)}")
    defined = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    record("stage-par-corners-fleet.py defines no resolve_klt of its own",
           not defined & {"resolve_klt", "_resolve_klt"},
           f"defines {sorted(defined & {'resolve_klt', '_resolve_klt'})}")


def case_resolve_klt_precedence() -> None:
    """`resolve_klt()` precedence: `$KLT` verbatim (even nonexistent) ->
    beside-interpreter -> `$PATH` -> `None`, and with `preferred=` given,
    that executable in the beside-interpreter leg's place (issue #574).

    These are the legs both cross-check drivers used to carry as private
    `_resolve_klt()` copies kept in sync by prose (issues #350/#376); one
    implementation means one place to test them (issue #382). Exercised
    against stub binaries -- the resolver only ever checks existence,
    never executes -- with `sys.executable` redirected into a throwaway
    directory so the interpreter-beside leg is under the test's control.
    """
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import resolve_klt

    def _write_exec_stub(path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 111  # stub klt; never meant to run\n")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return path

    def _resolve(
        klt: str | None, fake_root: Path, path_env: str, preferred: Path | None = None
    ) -> str | None:
        saved_env = dict(os.environ)
        saved_executable = sys.executable
        try:
            os.environ["PATH"] = path_env
            if klt is None:
                os.environ.pop("KLT", None)
            else:
                os.environ["KLT"] = klt
            sys.executable = str(fake_root / ".venv" / "bin" / "python")
            return resolve_klt(preferred=preferred)
        finally:
            os.environ.clear()
            os.environ.update(saved_env)
            sys.executable = saved_executable

    with tempfile.TemporaryDirectory(prefix="repo-utils-resolve-klt-") as td:
        tmp = Path(td)
        fake_root = tmp / "repo"
        env_klt = _write_exec_stub(tmp / "env-bin" / "klt")
        venv_klt = _write_exec_stub(fake_root / ".venv" / "bin" / "klt")
        path_klt = _write_exec_stub(tmp / "path-bin" / "klt")
        stub_path = f"{tmp / 'path-bin'}{os.pathsep}{os.environ['PATH']}"

        # $KLT wins over both an interpreter-adjacent klt and one on $PATH.
        resolved = _resolve(str(env_klt), fake_root, stub_path)
        record("$KLT is returned verbatim, ahead of the venv and $PATH",
               resolved == str(env_klt), f"got {resolved!r}")

        # A nonexistent $KLT is still returned verbatim: no existence
        # check, no silent fallback. The failure belongs to the klt
        # invocation it drives, so a typo'd pin fails loudly instead of
        # quietly running whatever else happens to be installed.
        resolved = _resolve(str(tmp / "no-such" / "klt"), fake_root, stub_path)
        record("nonexistent $KLT is returned verbatim (no fallback)",
               resolved == str(tmp / "no-such" / "klt"), f"got {resolved!r}")

        # Empty $KLT is treated as unset: interpreter-adjacent leg wins.
        resolved = _resolve("", fake_root, stub_path)
        record('KLT="" is treated as unset (interpreter-adjacent leg used)',
               resolved == str(venv_klt), f"got {resolved!r}")

        # $KLT unset, interpreter-adjacent present: it wins over $PATH.
        resolved = _resolve(None, fake_root, stub_path)
        record("unset KLT prefers the interpreter-adjacent klt over $PATH",
               resolved == str(venv_klt), f"got {resolved!r}")

        # $KLT unset, no interpreter-adjacent klt: `klt` on $PATH.
        resolved = _resolve(None, tmp / "repo-no-venv", stub_path)
        record("unset KLT with no interpreter-adjacent klt falls to $PATH",
               resolved == str(path_klt), f"got {resolved!r}")

        # Nothing anywhere: the helper contract is `None`; each caller
        # turns that into its own actionable FATAL (kept pinned by the
        # callers' own self-tests).
        (tmp / "empty-bin").mkdir()
        resolved = _resolve(None, tmp / "repo-no-venv", str(tmp / "empty-bin"))
        record("nothing anywhere resolves to None (callers own the FATAL)",
               resolved is None, f"got {resolved!r}")

        # A caller's `preferred=` executable stands in for the
        # interpreter-adjacent leg (the fleet stager names its checkout's
        # .venv/bin/klt, issue #574): it beats $PATH and loses to $KLT.
        preferred_klt = _write_exec_stub(tmp / "checkout" / ".venv" / "bin" / "klt")
        resolved = _resolve(None, fake_root, stub_path, preferred=preferred_klt)
        record("an unset KLT prefers the caller's preferred executable to $PATH",
               resolved == str(preferred_klt), f"got {resolved!r}")
        resolved = _resolve(str(env_klt), fake_root, stub_path, preferred=preferred_klt)
        record("$KLT beats the caller's preferred executable",
               resolved == str(env_klt), f"got {resolved!r}")

        # A preferred executable that cannot run is skipped for $PATH --
        # not for the interpreter-adjacent klt it replaced, which is
        # runnable here (fake_root/.venv/bin/klt) and must be ignored.
        preferred_klt.chmod(preferred_klt.stat().st_mode & ~stat.S_IXUSR)
        resolved = _resolve(None, fake_root, stub_path, preferred=preferred_klt)
        record("a preferred executable without its execute bit falls to $PATH",
               resolved == str(path_klt), f"got {resolved!r}")
        resolved = _resolve(None, fake_root, stub_path, preferred=tmp / "no-such" / "klt")
        record("a nonexistent preferred executable falls to $PATH",
               resolved == str(path_klt), f"got {resolved!r}")
        resolved = _resolve(None, fake_root, str(tmp / "empty-bin"), preferred=tmp / "no-such" / "klt")
        record("with a preferred executable given, the interpreter-adjacent klt is never the fallback",
               resolved is None, f"got {resolved!r}")


def case_klt_error_message_unwrap_and_tail() -> None:
    """`klt_error_message()` unwraps klt's stderr error envelope to the
    bare message; anything else passes through tail-truncated via
    `tail()`, which keeps the end where the failure text is."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import klt_error_message, tail

    envelope = json.dumps({
        "schema_version": 1,
        "error": {"command": "functional-verification",
                  "message": "boom: no simulator"},
    })
    record("klt stderr error envelope unwraps to the bare message",
           klt_error_message(envelope) == "boom: no simulator",
           klt_error_message(envelope))

    not_json = "traceback " + "x" * 2000 + "the-actual-failure"
    got = klt_error_message(not_json)
    record("non-envelope stderr passes through tail-truncated",
           got == tail(not_json, 600) and got.endswith("the-actual-failure"),
           got[-60:])

    record("empty stderr yields an empty diagnostic",
           klt_error_message("") == "", repr(klt_error_message("")))

    no_error = json.dumps({"schema_version": 1, "status": "pass"})
    record("valid JSON without an error envelope passes through",
           klt_error_message(no_error) == no_error, klt_error_message(no_error))

    record("tail bounds the length and keeps the end",
           tail("a" * 5000 + "end", 600) == "a" * 597 + "end"
           and tail("short", 600) == "short",
           tail("a" * 5000 + "end", 600)[-60:])


def case_read_transcript_counts_and_completeness() -> None:
    """`read_transcript()` / `transcript_completeness_error()` (issue #418):
    a missing file is None (never zero mismatches); rows are counted once;
    only an exact expected count is complete -- and a transcript with no
    rows is never complete, not even at 0 of 0 (issue #693)."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import read_transcript, transcript_completeness_error

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "t.jsonl"
        record("missing transcript reads as None", read_transcript(t) is None)
        record("missing transcript is incomplete",
               transcript_completeness_error(None, 3) is not None)
        rows = [{"got": "a", "want": "a"}, {"got": "b", "want": "a"},
                {"got": "a", "want": "a"}]
        t.write_text("\n".join(json.dumps(r) for r in rows) + "\n\n")
        got = read_transcript(t)
        record("counts rows and mismatches, skips blank lines",
               got is not None and got["total"] == 3 and got["mismatches"] == 1
               and got["examples"] == [rows[1]], repr(got))
        record("exact count is complete", transcript_completeness_error(got, 3) is None)
        record("short is incomplete", transcript_completeness_error(got, 4) is not None)
        record("overlong is incomplete", transcript_completeness_error(got, 2) is not None)

        # A run that drew no vectors compared nothing, so `0 == 0` must not
        # read as complete (issue #693): the finding names the cause rather
        # than counting a short transcript.
        zero_rows = {"total": 0, "mismatches": 0, "examples": [], "widths": []}
        zero_finding = (
            "no vectors observed (expected 0); a run that compared nothing proves nothing"
        )
        record("zero rows at expected 0 is incomplete, naming the cause",
               transcript_completeness_error(zero_rows, 0) == zero_finding,
               repr(transcript_completeness_error(zero_rows, 0)))
        record("zero rows against a nonzero count names the cause too",
               transcript_completeness_error(zero_rows, 5)
               == "no vectors observed (expected 5); a run that compared nothing proves nothing",
               repr(transcript_completeness_error(zero_rows, 5)))
        record("zero rows against a negative count names the cause too",
               transcript_completeness_error(zero_rows, -1)
               == "no vectors observed (expected -1); a run that compared nothing proves nothing",
               repr(transcript_completeness_error(zero_rows, -1)))
        for label, content in (("an empty file", ""), ("a blank-lines-only file", "\n\n   \n")):
            t.write_text(content)
            empty = read_transcript(t)
            record(f"{label} reads as zero rows, not None",
                   empty == zero_rows, repr(empty))
            record(f"{label} is judged like a zero-row transcript",
                   transcript_completeness_error(empty, 0) == zero_finding,
                   repr(transcript_completeness_error(empty, 0)))


def case_transcript_width_error() -> None:
    """`read_transcript()`'s `widths` summary / `transcript_width_error()`
    (issue #676): the rows are grouped by the `width` they report, and only
    a transcript whose every row carries the requested integer width is
    accepted -- anything else names the first offending row."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import read_transcript, transcript_width_error

    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "t.jsonl"

        def observed(rows: list[dict]) -> dict:
            t.write_text("".join(json.dumps(r) + "\n" for r in rows))
            return read_transcript(t)

        def row(case: int, **fields) -> dict:
            return {"case": case, "got": 1, "want": 1, **fields}

        mixed = [row(0, width=4), row(1, width=16), row(2, width=16)]
        got = observed(mixed)
        record("reader groups rows by reported width, first-seen order",
               got["widths"] == [{"row": 1, "count": 1, "vector": mixed[0]},
                                 {"row": 2, "count": 2, "vector": mixed[1]}],
               repr(got["widths"]))

        record("every row at the requested width is accepted",
               transcript_width_error(observed([row(i, width=4) for i in range(3)]), 4) is None)
        record("a missing transcript is the completeness check's finding",
               transcript_width_error(None, 4) is None)

        err = transcript_width_error(got, 4)
        record("mixed widths: names the first offending row, its value and the expectation",
               err is not None and err.startswith(
                   "transcript row 2 reports width 16, expected width 4 "
                   "(2 of 3 rows report width 16): "), repr(err))
        record("mixed widths: shows the offending row itself",
               err is not None and err.endswith(json.dumps(mixed[1], sort_keys=True)),
               repr(err))
        # The same transcript is not evidence for the width its tail reports
        # either: the first row is the offender then.
        err = transcript_width_error(got, 16)
        record("mixed widths: rejected for the other width too",
               err is not None and err.startswith(
                   "transcript row 1 reports width 4, expected width 16 "
                   "(1 of 3 rows report width 4): "), repr(err))

        err = transcript_width_error(observed([row(0, width=16), row(1, width=16)]), 4)
        record("another width throughout: every row is counted",
               err is not None and err.startswith(
                   "transcript row 1 reports width 16, expected width 4 "
                   "(2 of 2 rows report width 16): "), repr(err))

        err = transcript_width_error(observed([row(0, width=4), row(1)]), 4)
        record("a row with no width is not evidence",
               err is not None and err.startswith(
                   "transcript row 2 reports no width, expected width 4 "
                   "(1 of 2 rows report no width): "), repr(err))

        # The right digits in another JSON type are not the integer the
        # testbench writes (`True == 1` and `4.0 == 4` in Python).
        for label, value, expected, shown in (
            ("string", "4", 4, '"4"'),
            ("float", 4.0, 4, "4.0"),
            ("boolean", True, 1, "true"),
            ("null", None, 4, "null"),
        ):
            err = transcript_width_error(observed([row(0, width=value)]), expected)
            record(f"a {label} width is not the integer width",
                   err is not None and err.startswith(
                       f"transcript row 1 reports width {shown}, expected width {expected} "),
                   repr(err))

        # Bounded like every other diagnostic the drivers print: a row
        # carrying something huge cannot flood the gate's output, and the
        # row number and expectation survive at the front.
        err = transcript_width_error(observed([row(0, width="9" * 5000)]), 4)
        record("the diagnostic stays bounded",
               err is not None and len(err) < 700
               and err.startswith("transcript row 1 reports width ")
               and "expected width 4 (1 of 1 rows" in err,
               f"len={len(err or '')}")


def case_pinned_constants_and_width_seed() -> None:
    """`PINNED_BASE_SEED` / `DEFAULT_CASES` / `width_seed()` (issue #491):
    the recorded values, the per-`WIDTH` formula, and -- statically -- that
    both cross-check drivers take them from here rather than from a private
    copy held equal by a comment."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import DEFAULT_CASES, PINNED_BASE_SEED, width_seed

    record("PINNED_BASE_SEED is the recorded evidence's base seed",
           PINNED_BASE_SEED == 20260807, str(PINNED_BASE_SEED))
    record("DEFAULT_CASES is the recorded 500 cases per WIDTH",
           DEFAULT_CASES == 500, str(DEFAULT_CASES))
    # The exact values the recorded width-cross-check lines report as
    # `(seed=...)`: base * 1000 + WIDTH, e.g. 20260807016 for WIDTH=16.
    record("width_seed is base * 1000 + width (WIDTH=16, the gate-level width)",
           width_seed(PINNED_BASE_SEED, 16) == 20260807016,
           str(width_seed(PINNED_BASE_SEED, 16)))
    record("width_seed is base * 1000 + width (WIDTH=4)",
           width_seed(PINNED_BASE_SEED, 4) == 20260807004,
           str(width_seed(PINNED_BASE_SEED, 4)))
    record("different widths draw different seeds",
           len({width_seed(PINNED_BASE_SEED, w) for w in (4, 6, 8, 16)}) == 4)
    record("width_seed is deterministic", width_seed(7, 16) == 7016 == width_seed(7, 16))

    # A private `PINNED_BASE_SEED = ...`, `DEFAULT_CASES = ...` or `* 1000 +`
    # in either driver is exactly the silent drift the consolidation exists
    # to prevent: `gate_level_cross_check.py --compare-rtl` only means
    # "byte-identical transcript" while both drivers derive the seed from
    # this one definition. Read statically, so the check costs no import
    # of either driver and no simulation run.
    shared = {"PINNED_BASE_SEED", "DEFAULT_CASES", "width_seed"}
    for driver in (MODULE.parent / "cross_check.py",
                   MODULE.parent / "gate-level" / "gate_level_cross_check.py"):
        tree = ast.parse(driver.read_text(encoding="utf-8"))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
            for alias in node.names
        }
        record(f"{driver.name} imports the pinned constants and width_seed from _repo_utils",
               shared <= imported, f"imported {sorted(imported)}")
        own_constants = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        }
        record(f"{driver.name} carries no private copy of the pinned constants",
               not own_constants & {"PINNED_BASE_SEED", "DEFAULT_CASES"},
               f"module-level {sorted(own_constants & {'PINNED_BASE_SEED', 'DEFAULT_CASES'})}")
        own_formula = any(
            isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult)
            and isinstance(node.right, ast.Constant) and node.right.value == 1000
            for node in ast.walk(tree)
        )
        record(f"{driver.name} carries no private seed formula", not own_formula)


# A `klt` standing in for `functional-verification`: asserts the exact argv
# the shared runner must pass, reads the request it wrote, and -- per
# $STUB_MODE -- writes the transcript the real testbench would (one row per
# case, each echoing the `CROSS_CHECK_*` values it saw) before printing a
# response envelope on stdout. Like the real testbench it opens the
# transcript before its loop, so a zero-case run leaves an empty file rather
# than none. `no-verdict` / `crash` leave stdout empty, the way klt does for
# a request that never produced a verdict; `list` / `null` put valid JSON
# that is not an object on stdout and exit 3 (issue #753).
RUN_STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys

argv = sys.argv[1:]
if argv[0] != "functional-verification" or argv[2:5] != ["--format", "json", "-o"]:
    sys.stderr.write("STUB: unexpected argv " + repr(argv))
    sys.exit(99)
request_path, run_dir = argv[1], argv[5]
width = json.load(open(request_path))["parameters"]["WIDTH"]
mode = os.environ["STUB_MODE"]  # pass|fail|short|no-transcript|no-verdict|crash|list|null
cases = int(os.environ["CROSS_CHECK_CASES"])
seed = os.environ["CROSS_CHECK_SEED"]
transcript = os.environ["CROSS_CHECK_TRANSCRIPT"]

if mode in ("list", "null"):
    print("[]" if mode == "list" else "null")
    sys.exit(3)
if mode == "no-verdict":
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": "functional-verification", "message": "boom: no simulator"}}))
    sys.exit(2)
if mode == "crash":
    sys.stderr.write("Traceback (most recent call last): " + "x" * 2000 + " the-actual-failure")
    sys.exit(1)

rows = {"pass": cases, "fail": cases, "short": cases - 1, "no-transcript": 0}[mode]
if mode != "no-transcript":
    with open(transcript, "w") as f:
        for i in range(rows):
            got = "mismatch" if (mode == "fail" and i == 2) else "ok"
            f.write(json.dumps({
                "case": i, "width": width, "seed": seed,
                "cases": os.environ["CROSS_CHECK_CASES"],
                "transcript": transcript, "got": got, "want": "ok",
            }) + "\n")
status = "fail" if mode == "fail" else "pass"
print(json.dumps({"schema_version": 1, "status": status, "test_count": 1}))
sys.stderr.write("STUB-STDERR-MARKER\n")
sys.exit(3 if status == "fail" else 0)
'''


def case_run_klt_cross_check() -> None:
    """`run_klt_cross_check()` (issue #491) against a stub `klt`: request
    write, stale-transcript removal, `CROSS_CHECK_*` forwarding over an
    inherited value, envelope / raw stderr / transcript verdict returned,
    exit 3 (a *failing* verdict) as a result, and `KltInvocationError` with
    the exit code and unwrapped stderr when stdout is not the envelope. A
    zero-case run (issue #693) passes in klt's own verdict and leaves an
    empty transcript, yet comes back incomplete."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import KltInvocationError, run_klt_cross_check, tail

    with tempfile.TemporaryDirectory(prefix="repo-utils-run-klt-") as td:
        tmp = Path(td)
        stub = _write_exec(tmp / "stub-bin" / "klt", RUN_STUB_KLT)
        request = {
            "schema": "klt.functional_verification.request/1",
            "engine": "icarus",
            "parameters": {"WIDTH": 16},
        }
        seed, cases = 20260807016, 7

        def run(mode: str, *, stale: bool = False, cases: int = cases):
            """One runner call into a fresh run dir. Returns `(outcome,
            run_dir, transcript)`, where `outcome` is the runner's result
            tuple or the `KltInvocationError` it raised."""
            run_dir = tmp / f"{mode}-{cases}-{'stale' if stale else 'fresh'}" / "klt-run"
            transcript = run_dir.parent / "width-16.jsonl"
            if stale:
                run_dir.parent.mkdir(parents=True)
                transcript.write_text('{"got": "stale", "want": "stale"}\n')
            # An inherited CROSS_CHECK_* value must lose to what the runner
            # sets for this run; the stub echoes what it actually saw.
            with _env(STUB_MODE=mode, CROSS_CHECK_SEED="inherited",
                      CROSS_CHECK_CASES="inherited", CROSS_CHECK_TRANSCRIPT="inherited"):
                try:
                    outcome = run_klt_cross_check(
                        str(stub), request, run_dir=run_dir,
                        transcript_path=transcript, seed=seed, cases=cases,
                    )
                except KltInvocationError as exc:
                    outcome = exc
            return outcome, run_dir, transcript

        # Happy path. The stub exits 99 (stdout empty) on an unexpected argv,
        # so a returned result also proves the argv shape it accepted:
        # functional-verification <request.json> --format json -o <run_dir>.
        outcome, run_dir, transcript = run("pass")
        record("[pass] returns a result (stub accepted the argv shape)",
               isinstance(outcome, tuple), repr(outcome))
        if isinstance(outcome, tuple):
            envelope, stderr, observed, incomplete = outcome
            record("[pass] envelope is klt's decoded stdout",
                   envelope == {"schema_version": 1, "status": "pass", "test_count": 1},
                   repr(envelope))
            record("[pass] raw stderr is handed back for the caller's own diagnostic",
                   stderr == "STUB-STDERR-MARKER\n", repr(stderr))
            record("[pass] complete transcript counted, no completeness error",
                   observed is not None and observed["total"] == cases
                   and observed["mismatches"] == 0 and incomplete is None, repr(outcome))
        record("[pass] request.json written to the run dir as indented JSON + newline",
               (run_dir / "request.json").is_file()
               and (run_dir / "request.json").read_bytes()
               == (json.dumps(request, indent=2) + "\n").encode())
        rows = [json.loads(line) for line in transcript.read_text().splitlines()] \
            if transcript.is_file() else []
        record("[pass] CROSS_CHECK_SEED forwarded (overrides an inherited value)",
               len(rows) == cases and all(r["seed"] == str(seed) for r in rows),
               repr(rows[:1]))
        record("[pass] CROSS_CHECK_CASES forwarded (overrides an inherited value)",
               all(r["cases"] == str(cases) for r in rows), repr(rows[:1]))
        record("[pass] CROSS_CHECK_TRANSCRIPT forwarded (stub wrote where the runner said)",
               transcript.is_file() and all(r["transcript"] == str(transcript) for r in rows),
               repr(rows[:1]))
        record("[pass] the stub read the request the runner wrote (WIDTH travelled)",
               all(r["width"] == 16 for r in rows), repr(rows[:1]))

        # klt exits 3 on a *failing* regression with the envelope on stdout:
        # a verdict, so it comes back as a result -- never as an error.
        outcome, _, _ = run("fail")
        record("[fail] exit 3 with an envelope is a result, not KltInvocationError",
               isinstance(outcome, tuple), repr(outcome))
        if isinstance(outcome, tuple):
            envelope, _, observed, incomplete = outcome
            record("[fail] failing envelope and the mismatch example travel out",
                   envelope.get("status") == "fail" and observed is not None
                   and observed["mismatches"] == 1 and len(observed["examples"]) == 1
                   and incomplete is None, repr(outcome))

        outcome, _, _ = run("short")
        record("[short] a short transcript is reported incomplete",
               isinstance(outcome, tuple)
               and outcome[3] == f"transcript has {cases - 1} vectors, expected {cases}",
               repr(outcome))

        # A prior run's transcript at the path must not survive to be
        # counted by a run that writes none (issue #418).
        outcome, _, transcript = run("no-transcript", stale=True)
        record("[no-transcript] a prior run's transcript is removed before klt runs",
               not transcript.exists())
        record("[no-transcript] no transcript reads as None + 'no transcript written'",
               isinstance(outcome, tuple) and outcome[2] is None
               and outcome[3] == f"no transcript written (expected {cases} vectors)",
               repr(outcome))

        # No verdict: stdout is not the envelope.
        outcome, run_dir, _ = run("no-verdict")
        record("[no-verdict] non-JSON stdout raises KltInvocationError",
               isinstance(outcome, KltInvocationError), repr(outcome))
        if isinstance(outcome, KltInvocationError):
            record("[no-verdict] carries klt's exit code", outcome.returncode == 2,
                   str(outcome.returncode))
            record("[no-verdict] detail is klt's stderr error envelope, unwrapped",
                   outcome.detail == "boom: no simulator", repr(outcome.detail))
            record("[no-verdict] str() names the command, exit and diagnostic",
                   str(outcome) == "`klt functional-verification` exited 2 "
                                   "without a response envelope on stdout: boom: no simulator",
                   str(outcome))
        record("[no-verdict] the request was still written (kept for diagnosis)",
               (run_dir / "request.json").is_file())

        # A crash before any envelope: the traceback passes through
        # tail-truncated, keeping the end where the failure text is.
        outcome, _, _ = run("crash")
        traceback = "Traceback (most recent call last): " + "x" * 2000 + " the-actual-failure"
        record("[crash] non-envelope stderr is tail-truncated via klt_error_message",
               isinstance(outcome, KltInvocationError) and outcome.returncode == 1
               and outcome.detail == tail(traceback, 600)
               and outcome.detail.endswith("the-actual-failure"),
               repr(getattr(outcome, "detail", outcome)))

        # Valid JSON that is not an object carries no verdict either, and
        # klt exits 3 on it: the shared runner must refuse it by name here,
        # where both cross-check drivers come through, rather than hand it
        # back for a caller to crash on `envelope.get` (issue #753).
        for mode, printed in (("list", "list"), ("null", "NoneType")):
            outcome, run_dir, _ = run(mode)
            record(f"[{mode}] a JSON {printed} on stdout raises KltInvocationError",
                   isinstance(outcome, KltInvocationError), repr(outcome))
            if isinstance(outcome, KltInvocationError):
                record(f"[{mode}] carries klt's exit code 3", outcome.returncode == 3,
                       str(outcome.returncode))
                record(f"[{mode}] names what klt printed",
                       outcome.detail == f"klt printed {printed}, not a response envelope",
                       repr(outcome.detail))
            record(f"[{mode}] the request was still written (kept for diagnosis)",
                    (run_dir / "request.json").is_file())

        # A zero-case run is the one shape klt's own verdict cannot catch:
        # the testbench's loop never runs, so it passes and the transcript
        # it opened is empty. Both drivers take `incomplete` from here, so
        # the refusal belongs in the shared judge (issue #693).
        outcome, _, transcript = run("pass", cases=0)
        record("[zero] klt's own verdict is a pass",
               isinstance(outcome, tuple) and outcome[0].get("status") == "pass",
               repr(outcome))
        record("[zero] the stub left an empty transcript, as the real testbench does",
               transcript.is_file() and transcript.read_text() == "")
        record("[zero] an empty transcript is counted, not None",
               isinstance(outcome, tuple)
               and outcome[2] == {"total": 0, "mismatches": 0, "examples": [], "widths": []},
               repr(outcome))
        record("[zero] 0 of 0 is incomplete, naming the cause",
               isinstance(outcome, tuple)
               and outcome[3] == (
                   "no vectors observed (expected 0); "
                   "a run that compared nothing proves nothing"
               ),
               repr(outcome))


# A `klt` for the shared invocation itself (issue #753): logs the argv it
# was given and one variable of the environment it ran under, then writes
# $STUB_STDOUT / $STUB_STDERR and exits $STUB_EXIT. It reads no request and
# writes no transcript: the helper under test is only the invocation and the
# stdout decode.
INVOKE_STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys

with open(os.environ["STUB_LOG"], "a") as log:
    log.write(json.dumps({"argv": sys.argv[1:], "marker": os.environ.get("STUB_MARKER")}) + "\n")
sys.stdout.write(os.environ["STUB_STDOUT"])
sys.stderr.write(os.environ["STUB_STDERR"])
sys.exit(int(os.environ["STUB_EXIT"]))
'''


def case_run_klt_functional_verification() -> None:
    """`run_klt_functional_verification()` (issue #753) against a stub `klt`:
    the argv shape with and without `extra` arguments, the optional `env`
    overlay, the decoded object and raw stderr returned for a passing and a
    failing verdict alike, and `KltInvocationError` -- the exit code with
    the unwrapped stderr, or with the type klt printed -- for every stdout
    that is not a JSON object."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import KltInvocationError, run_klt_functional_verification, tail

    with tempfile.TemporaryDirectory(prefix="repo-utils-invoke-klt-") as td:
        tmp = Path(td)
        stub = _write_exec(tmp / "stub-bin" / "klt", INVOKE_STUB_KLT)
        log = tmp / "stub.log"
        run_dir = tmp / "run" / "out"
        run_dir.parent.mkdir()
        request_path = run_dir.parent / "request.json"
        request_path.write_text("{}")
        proposals_path = run_dir.parent / "proposals.json"
        proposals_path.write_text("{}")
        passing = '{"schema_version": 1, "status": "pass", "test_count": 1}'
        failing = '{"schema_version": 1, "status": "fail", "test_count": 1}'
        traceback = "Traceback (most recent call last): " + "x" * 2000 + " the-actual-failure"

        def invoke(
            *extra: str,
            stdout: str = passing,
            exit: int = 0,
            stderr: str = "STUB-STDERR-MARKER\n",
            env: dict[str, str] | None = None,
        ):
            """One helper call. Returns `(outcome, call)`: the helper's
            `(envelope, stderr)` or the `KltInvocationError` it raised, and
            what the stub logged for that invocation. `env` is given as an
            overlay on the test's own environment, the way the cross-check
            runner passes its `CROSS_CHECK_*` additions."""
            with _env(STUB_LOG=str(log), STUB_STDOUT=stdout, STUB_EXIT=str(exit),
                      STUB_STDERR=stderr, STUB_MARKER="inherited"):
                try:
                    outcome = run_klt_functional_verification(
                        str(stub), request_path, run_dir, *extra,
                        env=None if env is None else {**os.environ, **env},
                    )
                except KltInvocationError as exc:
                    outcome = exc
            return outcome, json.loads(log.read_text().splitlines()[-1])

        # A passing verdict: the argv shape, an inherited environment, and
        # the result as the decoded object plus the raw stderr.
        outcome, call = invoke()
        record("[pass] returns a result", isinstance(outcome, tuple), repr(outcome))
        if isinstance(outcome, tuple):
            envelope, raw = outcome
            record("[pass] the envelope is klt's decoded stdout object",
                   envelope == json.loads(passing), repr(envelope))
            record("[pass] raw stderr is handed back untouched for the caller's own diagnostic",
                   raw == "STUB-STDERR-MARKER\n", repr(raw))
        record("[pass] argv is functional-verification <request> --format json -o <run_dir>",
               call["argv"] == ["functional-verification", str(request_path),
                                "--format", "json", "-o", str(run_dir)],
               repr(call["argv"]))
        record("[pass] without env= the child inherits the environment",
               call["marker"] == "inherited", repr(call))

        # klt exits 3 on a *failing* regression with the envelope on stdout:
        # a verdict, so it comes back as a result -- never as an error.
        outcome, _ = invoke(stdout=failing, exit=3)
        record("[fail] exit 3 with an envelope is a result, not KltInvocationError",
               isinstance(outcome, tuple) and outcome[0]["status"] == "fail",
               repr(outcome))

        # The mutant leg's extra arguments follow the request, ahead of the
        # output flags the helper itself appends; a given env is what the
        # child runs under.
        outcome, call = invoke("--mutations", str(proposals_path), stdout=failing, exit=3)
        record("[extra] extra arguments follow the request path, ahead of --format json -o",
               call["argv"] == ["functional-verification", str(request_path),
                                "--mutations", str(proposals_path),
                                "--format", "json", "-o", str(run_dir)],
               repr(call["argv"]))
        record("[extra] the envelope still comes back decoded",
               isinstance(outcome, tuple) and outcome[0]["status"] == "fail",
               repr(outcome))
        outcome, call = invoke(env={"STUB_MARKER": "overlaid"})
        record("[env] a given env is what the child runs under",
               call["marker"] == "overlaid", repr(call))
        record("[env] a given env still returns the result",
               isinstance(outcome, tuple), repr(outcome))

        # No verdict, invalid JSON: stdout is not JSON at all.
        klt_error = json.dumps({"schema_version": 1, "error": {
            "command": "functional-verification", "message": "boom: no simulator"}})
        outcome, _ = invoke(stdout="", exit=2, stderr=klt_error)
        record("[invalid-json] non-JSON stdout raises KltInvocationError",
               isinstance(outcome, KltInvocationError), repr(outcome))
        if isinstance(outcome, KltInvocationError):
            record("[invalid-json] carries klt's exit code", outcome.returncode == 2,
                   str(outcome.returncode))
            record("[invalid-json] detail is klt's stderr error envelope, unwrapped",
                   outcome.detail == "boom: no simulator", repr(outcome.detail))
            record("[invalid-json] str() names the command, exit and diagnostic",
                   str(outcome) == "`klt functional-verification` exited 2 "
                                   "without a response envelope on stdout: boom: no simulator",
                   str(outcome))
        outcome, _ = invoke(stdout="", exit=3, stderr=traceback)
        record("[empty] empty stdout on exit 3 is no verdict, stderr tail-truncated",
               isinstance(outcome, KltInvocationError) and outcome.returncode == 3
               and outcome.detail == tail(traceback, 600),
               repr(getattr(outcome, "detail", outcome)))

        # No verdict, valid JSON that is not an object: whatever klt's exit,
        # the type it printed is the diagnostic.
        for printed, text in (("list", "[]"), ("NoneType", "null"), ('str', '"klt 0.8.0"')):
            outcome, _ = invoke(stdout=text, exit=3)
            record(f"[{printed}] a JSON {printed} on stdout raises KltInvocationError",
                   isinstance(outcome, KltInvocationError), repr(outcome))
            if isinstance(outcome, KltInvocationError):
                record(f"[{printed}] carries klt's exit code", outcome.returncode == 3,
                       str(outcome.returncode))
                record(f"[{printed}] names what klt printed",
                       outcome.detail == f"klt printed {printed}, not a response envelope",
                       repr(outcome.detail))
        outcome, _ = invoke(stdout="null", exit=0)
        record("[null] a non-object is no verdict on exit 0 either",
               isinstance(outcome, KltInvocationError) and outcome.returncode == 0,
               repr(outcome))


def case_run_klt_pdk_find() -> None:
    """`run_klt_pdk_find()` (issue #764) against a stub `klt`: the argv
    shape, the optional `env`, the decoded report for a PDK that resolves
    -- its `version` passed through, `null` included -- and
    `KltPdkFindError` for every answer that resolves none: a non-zero exit
    (klt's stderr unwrapped, or the exit status when stderr is empty), and
    an exit-0 stdout that is not JSON, not an object, has no `version` key
    or names no `assets.libs_ref`. A `klt` that cannot start is left an
    `OSError`."""
    sys.path.insert(0, str(MODULE.parent))
    from _repo_utils import KltPdkFindError, run_klt_pdk_find, tail

    with tempfile.TemporaryDirectory(prefix="repo-utils-pdk-find-") as td:
        tmp = Path(td)
        stub = _write_exec(tmp / "stub-bin" / "klt", INVOKE_STUB_KLT)
        log = tmp / "stub.log"
        report = {
            "schema_version": 1,
            "variant": "sky130A",
            "version": "open_pdks 0123abc",
            "assets": {
                "libs_ref": str(tmp / "pdk" / "sky130A" / "libs.ref"),
                "klayout": str(tmp / "pdk" / "sky130A" / "libs.tech" / "klayout"),
            },
        }
        # klt's own answer for a host with no PDK: nothing on stdout, exit 1,
        # and this document -- indented, as klt prints it -- on stderr.
        no_pdk_message = (
            "no supported-layout PDK install providing variant 'sky130A' was found. "
            "Searched, in order: PDK_ROOT environment variable (/nowhere)."
        )
        no_pdk = json.dumps(
            {"schema_version": 1, "error": {"command": "pdk find", "message": no_pdk_message}},
            indent=2,
        ) + "\n"

        def find(
            *,
            stdout: str | None = None,
            exit: int = 0,
            stderr: str = "",
            variant: str = "sky130A",
            env: dict[str, str] | None = None,
        ):
            """One helper call. Returns `(outcome, call)`: the report or the
            `KltPdkFindError` raised, and what the stub logged for it."""
            with _env(STUB_LOG=str(log), STUB_EXIT=str(exit), STUB_STDERR=stderr,
                      STUB_STDOUT=json.dumps(report) if stdout is None else stdout,
                      STUB_MARKER="inherited"):
                try:
                    outcome = run_klt_pdk_find(
                        str(stub), variant,
                        env=None if env is None else {**os.environ, **env},
                    )
                except KltPdkFindError as exc:
                    outcome = exc
            return outcome, json.loads(log.read_text().splitlines()[-1])

        def refused(label: str, outcome, returncode: int, detail: str) -> None:
            record(f"{label} raises KltPdkFindError",
                   isinstance(outcome, KltPdkFindError), repr(outcome))
            if isinstance(outcome, KltPdkFindError):
                record(f"{label} carries klt's exit code",
                       outcome.returncode == returncode, str(outcome.returncode))
                record(f"{label} names the cause", outcome.detail == detail,
                       repr(outcome.detail))

        # A PDK that resolves: the argv shape, the environment, the report.
        outcome, call = find()
        record("[found] returns klt's decoded report", outcome == report, repr(outcome))
        record("[found] argv is pdk find --pdk <variant> --format json",
               call["argv"] == ["pdk", "find", "--pdk", "sky130A", "--format", "json"],
               repr(call["argv"]))
        record("[found] without env= the child inherits the environment",
               call["marker"] == "inherited", repr(call))
        outcome, call = find(variant="sky130B", env={"STUB_MARKER": "overlaid"})
        record("[found] the variant asked for is the one queried",
               call["argv"] == ["pdk", "find", "--pdk", "sky130B", "--format", "json"],
               repr(call["argv"]))
        record("[found] a given env is what the child runs under",
               call["marker"] == "overlaid" and outcome == report, repr(call))
        outcome, _ = find(stderr="klt: note: 1 alternative variant\n")
        record("[found] a note on stderr beside an exit-0 report is still a result",
               outcome == report, repr(outcome))

        # An install whose revision klt cannot read still resolves: klt
        # reports `"version": null`, and whether that is acceptable is the
        # caller's check (the stager's pin, the equivalence runner's
        # --require-pins), not a reason to call the PDK missing.
        outcome, _ = find(stdout=json.dumps({**report, "version": None}))
        record("[version] a null version is passed through, not refused",
               isinstance(outcome, dict) and outcome["version"] is None
               and outcome["assets"] == report["assets"], repr(outcome))
        # An object without the key at all is not klt's report.
        outcome, _ = find(stdout=json.dumps({k: v for k, v in report.items() if k != "version"}))
        refused("[version] a report with no version key", outcome, 0,
                "the report has no `version` key")

        # No PDK: the leg the three copies reported three ways.
        outcome, _ = find(stdout="", exit=1, stderr=no_pdk)
        refused("[no-pdk] exit 1 with klt's error document on stderr", outcome, 1, no_pdk_message)
        if isinstance(outcome, KltPdkFindError):
            record("[no-pdk] the variant travels with the error",
                   outcome.variant == "sky130A", repr(outcome.variant))
            record("[no-pdk] str() is the finding on one line, klt's message unwrapped",
                   str(outcome) == "`klt pdk find --pdk sky130A` did not resolve a PDK: "
                   + no_pdk_message, str(outcome))

        # A non-zero exit is a failure whatever is on stdout: an exit status
        # that says the query failed is never read as a resolved PDK.
        mismatch = "klt: PDK version expectation mismatch: expected 'a', installed 'b'\n"
        outcome, _ = find(exit=6, stderr=mismatch)
        refused("[exit] a non-zero exit beside a report on stdout", outcome, 6, mismatch.strip())
        outcome, _ = find(stdout="", exit=2, stderr="")
        refused("[exit] a non-zero exit with nothing on stderr", outcome, 2,
                "klt exited 2 with nothing on stderr")
        traceback = "Traceback (most recent call last): " + "x" * 2000 + " the-actual-failure"
        outcome, _ = find(stdout="", exit=1, stderr=traceback)
        refused("[exit] a crash before the error document, stderr tail-truncated",
                outcome, 1, tail(traceback, 600))

        # Exit 0 without klt's report on stdout.
        for label, text in (("[not-json] text on stdout", "sky130A  /pdks/sky130A\n"),
                            ("[not-json] an empty stdout", "")):
            outcome, _ = find(stdout=text)
            refused(label, outcome, 0, "klt exited 0 without a JSON report on stdout")
        outcome, _ = find(stdout="", stderr="klt: warning: partial install\n")
        refused("[not-json] klt's stderr is appended when there is any", outcome, 0,
                "klt exited 0 without a JSON report on stdout: klt: warning: partial install")
        for printed, text in (("list", "[]"), ("NoneType", "null"), ("str", '"sky130A"')):
            outcome, _ = find(stdout=text)
            refused(f"[{printed}] a JSON {printed} on stdout", outcome, 0,
                    f"klt printed {printed}, not a report")

        # A report that names no `libs.ref`: klt reports `null` for an
        # install without the directory, and every caller builds its paths
        # under it.
        without_assets = {k: v for k, v in report.items() if k != "assets"}
        for label, doc in (
            ("no assets", without_assets),
            ("null assets", {**report, "assets": None}),
            ("assets that are not an object", {**report, "assets": ["libs.ref"]}),
            ("no libs_ref", {**report, "assets": {"klayout": report["assets"]["klayout"]}}),
            ("a null libs_ref", {**report, "assets": {**report["assets"], "libs_ref": None}}),
            ("an empty libs_ref", {**report, "assets": {**report["assets"], "libs_ref": ""}}),
            ("a libs_ref that is not a string", {**report, "assets": {**report["assets"], "libs_ref": 7}}),
        ):
            outcome, _ = find(stdout=json.dumps(doc))
            refused(f"[libs_ref] a report with {label}", outcome, 0,
                    "the report names no `assets.libs_ref`")

        # A `klt` that cannot be started is not this error: the OSError
        # reaches the caller, which words an unstartable `klt` itself.
        try:
            run_klt_pdk_find(str(tmp / "no-such-bin" / "klt"), "sky130A")
        except KltPdkFindError as exc:
            record("[unstartable] the OSError reaches the caller", False, repr(exc))
        except OSError as exc:
            record("[unstartable] the OSError reaches the caller",
                   isinstance(exc, FileNotFoundError), repr(exc))
        else:
            record("[unstartable] the OSError reaches the caller", False, "no exception")


def case_pdk_find_callers_query_through_here() -> None:
    """The three Python scripts that ask klt where the PDK is take the query
    from `run_klt_pdk_find()` (issue #764), not a copy of their own.

    Read statically like the stager's hash and `klt` resolution above, so a
    re-added private query fails here without a PDK or a simulator: each
    script imports and calls the helper, and carries no list or tuple that
    spells `"pdk", "find"` itself. `flow/run-par-corners-fleet.py` keeps its
    own probe on purpose and is not read here -- it is archived into the
    fleet payload as a single file, beside no `_repo_utils.py` to import."""
    root = MODULE.parent.parent
    for rel in ("verification/gate-level/gate_level_cross_check.py",
                "verification/equiv/run_equiv.py",
                "flow/stage-par-corners-fleet.py"):
        name = Path(rel).name
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
            for alias in node.names
        }
        record(f"{name} imports run_klt_pdk_find from _repo_utils",
               "run_klt_pdk_find" in imported, f"imported {sorted(imported)}")
        called = {
            node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
        }
        record(f"{name} calls run_klt_pdk_find", "run_klt_pdk_find" in called,
               f"calls {sorted(n for n in called if 'pdk' in n)}")
        private = []
        for node in ast.walk(tree):
            if not isinstance(node, (ast.List, ast.Tuple)):
                continue
            words = [e.value if isinstance(e, ast.Constant) else None for e in node.elts]
            if any(pair == ("pdk", "find") for pair in zip(words, words[1:])):
                private.append(node.lineno)
        record(f"{name} spells no `pdk find` argv of its own", not private,
               f"at line(s) {private}")


REEXEC_CALLERS = (
    "verification/cross_check.py",
    "verification/gate-level/gate_level_cross_check.py",
    "verification/interface_check.py",
    "verification/mutation_check.py",
)

REEXEC_RECORDER = (
    "import os\n"
    "from pathlib import Path\n"
    "import _repo_utils\n"
    "calls = []\n"
    "os.execv = lambda path, argv: calls.append((path, list(argv)))\n"
)


def _reexec_guards() -> list[tuple[str, str | None]]:
    """`(caller, guard)` for every `reexec_into_venv_if_needed(...)` call in
    the re-exec callers, the guard read from the call itself -- positional or
    by keyword -- so the names exercised below are the ones in use."""
    found: list[tuple[str, str | None]] = []
    for rel in REEXEC_CALLERS:
        tree = ast.parse((MODULE.parent.parent / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id == "reexec_into_venv_if_needed"):
                continue
            arg = node.args[1] if len(node.args) > 1 else next(
                (kw.value for kw in node.keywords if kw.arg == "no_reexec_env"), None)
            guard = None
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                guard = arg.value
            found.append((rel, guard))
    return found


def _cocotb_stand_in(base: Path, importable: bool) -> Path:
    """A directory whose `cocotb_tools` package either imports or refuses
    to, to put first on a probe's `sys.path` over whatever cocotb this
    interpreter really has."""
    d = base / ("cocotb-importable" if importable else "cocotb-unavailable")
    pkg = d / "cocotb_tools"
    pkg.mkdir(parents=True)
    if importable:
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "runner.py").write_text("", encoding="utf-8")
    else:
        (pkg / "__init__.py").write_text(
            "raise ImportError('fixture: cocotb is not importable here')\n", encoding="utf-8")
    return d


def _probe_field(out: str, key: str) -> str | None:
    """What a probe printed as `key <repr>`, or `None` when it printed no
    such line (a probe that died before reaching it)."""
    for line in out.splitlines():
        if line.startswith(key + " "):
            return line[len(key) + 1:]
    return None


def case_reexec_into_venv() -> None:
    """`reexec_into_venv_if_needed()` builds the venv interpreter path from
    the memoized root, which is the path's one definition (issue #834).

    cocotb is made unavailable to a probe by a `cocotb_tools` package that
    raises on import, and `os.execv` is replaced by a recorder, so nothing
    is launched. The fixture `.venv/bin/python3` is a symlink to the
    interpreter running the probe: compared by resolved binary it would read
    as already inside the venv and skip the re-exec, which is the bug the
    helper's directory comparison prevents."""
    root = MODULE.parent.parent
    for rel in REEXEC_CALLERS:
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        imported = {
            alias.name
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
            for alias in node.names
        }
        record(f"{Path(rel).name} imports reexec_into_venv_if_needed from _repo_utils",
               "reexec_into_venv_if_needed" in imported, f"imported {sorted(imported)}")
    guards = _reexec_guards()
    names = [guard for _, guard in guards]
    record("the four re-exec callers pass four distinct guard names",
           len(guards) == 4 and None not in names and len(set(names)) == 4,
           f"calls {guards}")
    record("_repo_utils.py spells no VENV_PYTHON: the venv interpreter path has one definition",
           "VENV_PYTHON" not in MODULE.read_text(encoding="utf-8"))
    spellers = [rel for rel in REEXEC_CALLERS
                if "VENV_PYTHON" in (root / rel).read_text(encoding="utf-8")]
    record("no re-exec caller names VENV_PYTHON", not spellers, f"in {spellers}")
    if None in names or len(set(names)) != len(names):
        return

    with tempfile.TemporaryDirectory(prefix="repo-utils-selftest-") as tmp:
        base = Path(tmp)
        repo = base / "fixture"
        script = repo / "verification" / "entry.py"
        script_arg = repr(str(script))
        (repo / ".venv" / "bin").mkdir(parents=True)
        (repo / ".venv" / "bin" / "python3").symlink_to(sys.executable)
        want_python = str(repo.resolve() / ".venv" / "bin" / "python3")
        unavailable = _cocotb_stand_in(base, importable=False)
        importable = _cocotb_stand_in(base, importable=True)

        rc, out = run_probe(
            MODULE.parent,
            "from pathlib import Path\n"
            "print('SAME_BINARY', "
            f"Path(sys.executable).resolve() == Path({want_python!r}).resolve())\n",
            cwd=base, repo_root=str(repo),
        )
        record("fixture .venv/bin/python3 resolves to the running interpreter (precondition)",
               rc == 0 and _probe_field(out, "SAME_BINARY") == "True", f"exit {rc}: {out}")

        for index, (rel, guard) in enumerate(guards):
            other = names[(index + 1) % len(names)]
            launch = f"_repo_utils.reexec_into_venv_if_needed(Path({script_arg}), {guard!r})"
            rc, out = run_probe(
                MODULE.parent,
                f"sys.path.insert(0, {str(unavailable)!r})\n"
                + REEXEC_RECORDER
                + "sys.argv = ['-c', '--cases', '3']\n"
                + f"os.environ[{other!r}] = '1'\n"
                + launch + "\n"
                + "print('FIRST', repr(calls))\n"
                + launch + "\n"
                + "print('SECOND', len(calls))\n"
                + f"print('GUARD', repr(os.environ.get({guard!r})))\n",
                cwd=base, repo_root=str(repo),
            )
            want = repr([(want_python, [want_python, str(script.resolve()), "--cases", "3"])])
            record(
                f"{Path(rel).name}: {guard} re-execs under the fixture root's "
                f".venv/bin/python3 with the caller's arguments, though {other}=1 is set",
                rc == 0 and _probe_field(out, "FIRST") == want,
                f"exit {rc}, want {want}: {out}",
            )
            record(
                f"{guard}: the first call sets its own guard, so the second launches nothing",
                rc == 0 and _probe_field(out, "SECOND") == "1"
                and _probe_field(out, "GUARD") == "'1'",
                f"exit {rc}: {out}",
            )

        guard = names[0]
        rc, out = run_probe(
            MODULE.parent,
            f"sys.path.insert(0, {str(importable)!r})\n"
            + REEXEC_RECORDER
            + "import cocotb_tools.runner\n"
            + f"_repo_utils.reexec_into_venv_if_needed(Path({script_arg}), {guard!r})\n"
            + "print('CALLS', repr(calls))\n"
            + f"print('GUARD', repr(os.environ.get({guard!r})))\n",
            cwd=base, repo_root=str(repo),
        )
        record("cocotb importable: no re-exec though the venv exists and the guard is unset",
               rc == 0 and _probe_field(out, "CALLS") == "[]"
               and _probe_field(out, "GUARD") == "None",
               f"exit {rc}: {out}")

        rc, out = run_probe(
            MODULE.parent,
            f"sys.path.insert(0, {str(unavailable)!r})\n"
            + REEXEC_RECORDER
            + f"sys.executable = {want_python!r}\n"
            + f"_repo_utils.reexec_into_venv_if_needed(Path({script_arg}), {guard!r})\n"
            + "print('CALLS', repr(calls))\n"
            + f"print('GUARD', repr(os.environ.get({guard!r})))\n",
            cwd=base, repo_root=str(repo),
        )
        record("already the venv's interpreter by directory: no re-exec, guard untouched",
               rc == 0 and _probe_field(out, "CALLS") == "[]"
               and _probe_field(out, "GUARD") == "None",
               f"exit {rc}: {out}")

        loose = _nongit_dir(base)
        if loose is None:
            record("fixture dir for the lazy-root probes is outside any git work tree (precondition)",
                   False, "the system temp dir is inside a git repo; cannot test the lazy root")
            return
        record("fixture dir for the lazy-root probes is outside any git work tree (precondition)",
               True)
        for stand_in, label, fatal in (
            (importable, "cocotb importable: nothing resolves the root, and nothing launches",
             False),
            (unavailable, "cocotb unavailable: the path follows the root, which reports its FATAL",
             True),
        ):
            rc, out = run_probe(
                loose,
                f"sys.path.insert(0, {str(stand_in)!r})\n"
                + REEXEC_RECORDER
                + f"_repo_utils.reexec_into_venv_if_needed(Path({script_arg}), {guard!r})\n"
                + "print('CALLS', repr(calls))\n",
                cwd=base, repo_root=None,
            )
            if fatal:
                record(f"outside a git tree, {label}",
                       rc != 0 and "not inside a git work tree" in out, f"exit {rc}: {out}")
            else:
                record(f"outside a git tree, {label}",
                       rc == 0 and _probe_field(out, "CALLS") == "[]", f"exit {rc}: {out}")


def main() -> int:
    if not MODULE.exists():
        print(f"FATAL: {MODULE} not found", file=sys.stderr)
        return 1
    case_env_wins_and_is_resolved()
    case_nested_copy_uses_its_own_git_toplevel()
    case_strict_modes_outside_a_git_tree()
    case_patching_repo_root_redirects_run_git()
    case_sha256_prefix_contract()
    case_sha256_streams_large_files()
    case_stager_takes_sha256_of_from_here()
    case_stager_resolves_klt_through_here()
    case_resolve_klt_precedence()
    case_klt_error_message_unwrap_and_tail()
    case_read_transcript_counts_and_completeness()
    case_transcript_width_error()
    case_pinned_constants_and_width_seed()
    case_run_klt_functional_verification()
    case_run_klt_cross_check()
    case_run_klt_pdk_find()
    case_pdk_find_callers_query_through_here()
    case_reexec_into_venv()
    print(f"test_repo_utils: {len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
