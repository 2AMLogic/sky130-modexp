"""Shared repo-root git/hash helpers for `verification/` scripts.

`run_git()` and `sha256_of()` are the subprocess-wrapper and content-hashing
logic shared, near-identically, by `check_records.py` and `cross_check.py`.
Both scripts resolve the same `REPO_ROOT` (the parent of `verification/`) and
shell out to `git` against it; centralizing that here means a future change
(e.g. how a git failure is surfaced, or the hash algorithm) only needs to
happen once instead of being replayed -- and silently drifting -- across
multiple files.

Every `verification/` entry point that needs the repo root or a content hash
imports it from here (issue #329): `check_records.py`, `cross_check.py`,
`check_pins.py`, `check_artifact_manifests.py`,
`repro_out_of_domain_mismatch.py`, `gate-level/gate_level_cross_check.py`,
`signoff/check_netlist_freshness.py` and
`signoff/gen_characterization_envelope.py`. Scripts in a subdirectory of
`verification/` reach this module with the two-line `sys.path.insert` +
`# noqa: E402` preamble `gate-level/gate_level_cross_check.py` uses. That
preamble locates the *sibling module* by relative path, which is
unavoidable; the *repo root* still comes from `find_repo_root()` below, so
`$REPO_ROOT` is honoured no matter how deep the importing script sits.

The deliberate exception, named so the next duplication pass does not
re-file it (issue #349): `gate-level/spice_to_verilog.py` keeps its own
`find_repo_root()` because it is built to be vendored *outside* the repo as
a single file -- it is self-contained (standard library only, zero local
imports; issue #487 inlined its SPICE/LEF parser for exactly this), and
importing this module would reintroduce the `../` sibling dependency that
vendoring breaks.
(`layout/lvs/build_reference_netlist.py`, outside `verification/`, used to
carry the same vendorable-single-file rationale; #310 removed it.) That
exception is the complete `def find_repo_root` census beyond this file;
every other consumer imports from here.

`sha256_of()` is the one content hash the fleet stager uses, too:
`flow/stage-par-corners-fleet.py` imports it from here (issue #587) through
the `verification/` directory it already puts on `sys.path` for
`check_pins` (issue #585) -- bare hex for the netlist pin it checks, the
`sha256:`-prefixed form for the archive digest it logs. Its companion
`flow/run-par-corners-fleet.py` keeps a private chunked loop and is the
second deliberate exception, named for the same reason: it is archived into
the fleet payload as a single file, beside no `_repo_utils.py` to import.
`verification/test_repo_utils.py` reads the stager statically (AST) to hold
it to the shared function.

`VENV_PYTHON` and `reexec_into_venv_if_needed()` are the analogous shared
home for the "re-exec under `.venv/bin/python3` when the ambient interpreter
can't import cocotb" handshake used by both `cross_check.py` and
`verification/gate-level/gate_level_cross_check.py` -- see issue #25 for the
real bug this handshake had (a `.resolve()`-based interpreter comparison that
made "already in the venv" always true) and issue #39 for why the two
near-identical copies were consolidated here. The guard env-var name is a
required parameter so each caller keeps its own distinct opt-out
(`CROSS_CHECK_NO_REEXEC` / `GATE_LEVEL_NO_REEXEC`).

`resolve_klt()`, `klt_error_message()` and `tail()` are the same
consolidation for the two cross-check drivers' `klt` plumbing (issue #382):
the binary-resolution precedence (`$KLT` -> beside-interpreter -> `$PATH`,
revised once per driver already, issues #350/#376, and until now kept in
sync across the two files by prose) and the stderr error-envelope unwrap
both drivers report a no-verdict failure through. Each caller keeps its
own "nothing resolved" FATAL wording -- the resolver returns `None`
instead of owning the message -- and `cross_check.py` imports `tail()`
for its red-gate diagnostics, which bound exactly like
`klt_error_message()`. The precedence and unwrap contracts are tested in
`verification/test_repo_utils.py`; the callers' own self-tests pin their
script-specific legs.

The fleet stager resolves through `resolve_klt()` too (issue #574). Its
private loop tried `$KLT`, the checkout `.venv` and `$PATH` and passed over
a missing `$KLT`, so a mistyped pin staged with whatever else was installed
-- the silent fallback #376 took out of the drivers. `preferred=` lets a
caller name that second candidate itself: the stager's is its checkout's
`.venv/bin/klt`, where the drivers keep the `klt` beside their running
interpreter (the default). The `$KLT`-first contract is unchanged, so it is
the stager, not the resolver, that refuses a `$KLT` which cannot be
executed -- in its own words, before any probe or tarball.

`PINNED_BASE_SEED`, `DEFAULT_CASES`, `width_seed()` and `run_klt_cross_check()`
extend the same consolidation to the last duplicated block (issue #491): the
pinned cross-check constants each driver kept a private copy of -- held equal
only by a prose comment -- and the `klt functional-verification` invocation
itself (request write, stale-transcript removal, `CROSS_CHECK_*` env
plumbing, envelope decode, transcript completeness check) that both drivers
replayed line for line inside `run_width()` / `main()`. One `width_seed()` is
what makes `gate_level_cross_check.py --compare-rtl` draw the exact stream
`cross_check.py` recorded at the same `WIDTH`, so its byte-identical
transcript check rests on a shared definition instead of a comment; one
`run_klt_cross_check()` is what puts the gate-level driver's copy of the
invocation under a self-test at all. The helper raises `KltInvocationError`
carrying klt's exit code and unwrapped stderr rather than owning a message,
so each driver still renders its own (`cross_check.py` wraps it in
`CrossCheckError` naming the `WIDTH`; the gate-level driver prefixes its
`FATAL:`), and hands back the envelope, raw stderr and transcript verdict for
the caller's own red-gate diagnostics.

This module is a plain sibling import (`from _repo_utils import REPO_ROOT,
run_git, sha256_of`), not a cocotb test module or a standalone entry point.

`verification/test_check_records.py` has its own `_git`/`_sha256_text` and is
deliberately NOT migrated to this module: those operate against an arbitrary
fixture repo path with a pinned test committer identity and hash text rather
than file bytes, not `REPO_ROOT` -- a legitimately different helper, not a
duplicate. The self-tests' fixture-building helpers generally are outside
this module's remit for the same reason.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

# Pinned cross-check constants, shared by both cross-check drivers (issue
# #491) so the two draw the same vector stream from one definition rather
# than from two copies held equal by a comment. Do not change the base seed
# without minting a fresh record -- it is what makes reruns reproduce the
# same vectors documented in docs/baseline.md.
PINNED_BASE_SEED = 20260807
DEFAULT_CASES = 500


def width_seed(base_seed: int, width: int) -> int:
    """The per-`WIDTH` seed both cross-check drivers derive from the base
    seed: `base_seed * 1000 + width`.

    Distinct, deterministic per width so different widths never draw
    identical vector streams -- and, because it is this one definition and
    not a per-driver copy, `gate_level_cross_check.py --compare-rtl` draws
    the exact stream `cross_check.py` recorded at the same `WIDTH`, which is
    what lets a byte-identical transcript stand as an equivalence claim.
    """
    return base_seed * 1000 + width


def find_repo_root(*, strict: bool = True) -> Path | None:
    """`$REPO_ROOT` if set, else `git rev-parse --show-toplevel` run from this
    file's directory. Independent of how deep this file sits in the tree, so
    a byte-identical copy vendored under e.g. `common/` resolves the
    consuming repo's root, not its own parent directory.

    `strict=True` (the default) exits the process when neither resolves --
    the right answer for a script whose every path is relative to the root.
    `strict=False` returns `None` instead, for a CLI that offers an explicit
    `--repo-root` the caller can supply as the fallback (`check_pins.py`,
    `check_artifact_manifests.py`); those must not die at import time when
    the answer is about to arrive on the command line."""
    if os.environ.get("REPO_ROOT"):
        return Path(os.environ["REPO_ROOT"]).resolve()
    git = subprocess.run(
        ["git", "-C", str(Path(__file__).resolve().parent), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True,
    )
    if git.returncode != 0:
        if not strict:
            return None
        sys.exit("FATAL: not inside a git work tree and REPO_ROOT is not set")
    return Path(git.stdout.strip())


_REPO_ROOT_CACHE: Path | None = None


def _repo_root() -> Path:
    """Memoized `find_repo_root()`, for this module's own use and to back the
    lazily resolved `REPO_ROOT` / `VENV_PYTHON` module attributes."""
    global _REPO_ROOT_CACHE
    if _REPO_ROOT_CACHE is None:
        _REPO_ROOT_CACHE = find_repo_root()
    return _REPO_ROOT_CACHE


def __getattr__(name: str):
    """Resolve `REPO_ROOT` / `VENV_PYTHON` on first access (PEP 562).

    `from _repo_utils import REPO_ROOT` behaves exactly as an eager
    module-level constant would, including the `strict` exit above. Deferring
    it matters for the importers that do NOT want the root this way: a CLI
    taking `--repo-root` imports only `find_repo_root` and so never triggers
    a resolution that would exit before argparse has seen the flag."""
    if name == "REPO_ROOT":
        return _repo_root()
    if name == "VENV_PYTHON":
        return _repo_root() / ".venv" / "bin" / "python3"
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def run_git(*args: str) -> str:
    """Run `git <args>` with cwd=REPO_ROOT; raise `CalledProcessError` on
    non-zero exit (`check=True`). Returns stdout with trailing whitespace
    stripped.

    The cwd is read from the module attribute *before* falling back to the
    memoized resolver: PEP 562 `__getattr__` is consulted only when normal
    lookup fails, so a read of `_repo_root()` alone made an assignment like
    `test_cross_check_mint.py`'s fixture isolation
    (`_repo_utils.REPO_ROOT = root`) silently inert -- the module dict got
    the patch while `run_git` kept running against the real repo
    (PR #333 review). `globals().get(...)` is an in-dict lookup and never
    triggers the lazy resolution."""
    return subprocess.run(
        ["git", *args], cwd=globals().get("REPO_ROOT") or _repo_root(),
        capture_output=True, text=True, check=True
    ).stdout.strip()


def sha256_of(path: Path, *, prefix: bool = True) -> str:
    """Return the sha256 of `path`'s bytes, as `sha256:<hex>` by default.

    `prefix=False` returns the bare hex digest, for the callers that compare
    against pinned bare-hex values (`signoff/netlist-derivations.json`, the
    `entries[].sha256` of an artifact manifest). The algorithm lives here
    once either way -- the prefix is a serialization detail of the data being
    compared, not a reason for a second implementation.

    The file is read in 1 MiB chunks (issue #587, the loop the fleet stager
    already used), so what is held in memory is bounded by the chunk, not
    the file: a staged tarball or a routed layout costs the same few MiB as
    a netlist. The digest is the whole file's, as `hashlib.sha256` over
    `path.read_bytes()` computed it before."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    hexdigest = digest.hexdigest()
    return f"sha256:{hexdigest}" if prefix else hexdigest


def reexec_into_venv_if_needed(script_path: Path, no_reexec_env: str) -> None:
    """Re-exec `script_path` under `.venv/bin/python3` when the current
    interpreter cannot import cocotb but the provisioned venv can.

    `scripts/setup-env.sh` installs cocotb/klt into `<repo>/.venv`, and the
    host's default `python3` is frequently a newer interpreter than cocotb
    supports. Without this, an entry point invoked via a bare `python3`
    fails on a correctly-provisioned checkout with an ImportError that tells
    the reader nothing useful. Re-exec is skipped when cocotb already
    imports, when no venv exists, or when we are already the venv's python
    (so this can never loop).

    `script_path` should be the caller's own `Path(__file__)` -- the process
    is re-exec'd running that exact file. `no_reexec_env` is the name of the
    environment variable this call uses as its own re-exec guard; callers
    must pass a name distinct from any other script sharing this helper
    (e.g. `"CROSS_CHECK_NO_REEXEC"`) so each script's guard is independent.

    Like `run_git()`, the venv path reads the module attribute first so a
    patched `_repo_utils.VENV_PYTHON` override is honoured, falling back to
    the memoized resolver only when the attribute is unset.
    """
    try:
        import cocotb_tools.runner  # noqa: F401

        return
    except ImportError:
        pass

    venv_python = globals().get("VENV_PYTHON") or _repo_root() / ".venv" / "bin" / "python3"
    if not venv_python.exists():
        return
    # Compare the interpreter *directory*, not the resolved binary: a venv's
    # `bin/python3` is a symlink chain that ends at the same system
    # interpreter `sys.executable` resolves to from *outside* the venv too
    # (`.venv/bin/python3` -> `python3.12` -> `/usr/bin/python3.12`), so
    # comparing *resolved* paths (on either or both sides) falsely reports
    # "already in the venv" and skips the re-exec even when running under
    # the ambient interpreter. Compare the unresolved parent directories
    # instead -- when actually invoked as `.venv/bin/python3`,
    # `sys.executable` is that literal (unresolved) path.
    if Path(sys.executable).parent == venv_python.parent:
        return
    if os.environ.get(no_reexec_env) == "1":
        return

    os.environ[no_reexec_env] = "1"
    print(
        f"note: cocotb is not importable under {sys.executable}; "
        f"re-executing under {venv_python}",
        file=sys.stderr,
        flush=True,
    )
    os.execv(str(venv_python), [str(venv_python), str(script_path.resolve()), *sys.argv[1:]])


def resolve_klt(*, preferred: Path | str | None = None) -> str | None:
    """Path to the `klt` executable this run drives its simulations
    through, or `None` when nothing resolves.

    `$KLT` wins when set and non-empty -- even when the path does not
    exist, so a typo'd pin fails loudly at the `klt` invocation it drives
    instead of silently falling back to another binary (issue #376; the
    same precedence the shell runners document, `docs/environment.md`'s
    `KLT` row -- the documented pin-check recipe). Then the one *beside
    the running interpreter* (the venv `scripts/setup-env.sh` provisions
    holds the pinned klt **and** the cocotb it imports, and
    `reexec_into_venv_if_needed` has already put us inside it; picking
    `$PATH`'s klt instead could reach a different release whose own
    interpreter cannot import that cocotb at all), then `$PATH`.

    `preferred` puts another executable in that middle leg's place
    (issue #574): the fleet stager names its checkout's `.venv/bin/klt`,
    which it locates by its own repo root rather than by where the
    interpreter running it lives. The leg keeps its terms either way -- a
    file carrying an execute bit, else straight on to `$PATH` -- and the
    interpreter-adjacent `klt` is not tried behind a `preferred` that
    cannot run.

    Returns `None` rather than exiting so each caller owns its own
    actionable "nothing found" FATAL (`cross_check.py` raises
    `SystemExit(1)` with its provisioning recipe,
    `gate_level_cross_check.py` returns 1 from `main()`) -- the wording
    differs deliberately, so the message is not flattened into a shared
    lowest common denominator (issue #382). The precedence legs are
    tested in `verification/test_repo_utils.py`.
    """
    override = os.environ.get("KLT")
    if override:
        return override
    candidate = Path(preferred) if preferred is not None else Path(sys.executable).parent / "klt"
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate)
    return shutil.which("klt")


def tail(text: str, limit: int) -> str:
    """`text` tail-truncated to `limit` characters.

    The bound `klt_error_message()` applies to stderr; imported by
    `cross_check.py` so every diagnostic it prints on a red gate stays
    bounded the same way. The *end* is what survives because simulator
    diagnostics put the actual failure at the bottom of their output.
    """
    return text[-limit:] if len(text) > limit else text


def klt_error_message(stderr: str, limit: int = 600) -> str:
    """klt's own diagnostic for a run that produced no verdict.

    Under `--format json` klt writes `{"schema_version": 1, "error":
    {"command": ..., "message": ...}}` to **stderr**; unwrap it to the bare
    message so the failure reads as one line instead of a nested document.
    Anything else (a traceback, a crash before the envelope) is passed
    through tail-truncated rather than swallowed.
    """
    text = (stderr or "").strip()
    try:
        message = json.loads(text)["error"]["message"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return tail(text, limit)
    return str(message)


def read_transcript(path: Path, *, example_limit: int = 5) -> dict | None:
    """Count the per-vector JSONL transcript a cross-check run wrote.

    The one reader both cross-check drivers (`cross_check.py`,
    `gate-level/gate_level_cross_check.py`) use, so "how many vectors did the
    testbench actually observe" is counted once (issue #418). Returns `None`
    when `path` is not a file -- the caller must treat that as an incomplete
    run, never as zero mismatches. Otherwise returns `{"total": rows,
    "mismatches": rows whose got != want, "examples": the first
    `example_limit` mismatching rows, "widths": the rows grouped by the
    `width` each reports}`.

    `widths` is what the transcript says about the elaborated DUT (issue
    #676): one entry per distinct reported value, in first-seen order, as
    `{"row": the first row reporting it (1-based), "count": how many rows
    report it, "vector": that first row}`. Rows with no `width` key form an
    entry of their own. `transcript_width_error()` judges it against the
    width a run was asked for.
    """
    if not path.is_file():
        return None
    total = 0
    mismatches = 0
    examples: list[dict] = []
    widths: dict[str, dict] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total += 1
            vec = json.loads(line)
            if vec["got"] != vec["want"]:
                mismatches += 1
                if len(examples) < example_limit:
                    examples.append(vec)
            # Grouped on the value's JSON spelling, so 4, "4", 4.0 and true
            # stay apart; "" is no value's spelling and marks a missing key.
            spelling = json.dumps(vec["width"], sort_keys=True) if "width" in vec else ""
            seen = widths.setdefault(spelling, {"row": total, "count": 0, "vector": vec})
            seen["count"] += 1
    return {
        "total": total,
        "mismatches": mismatches,
        "examples": examples,
        "widths": list(widths.values()),
    }


def transcript_completeness_error(observed: dict | None, expected: int) -> str | None:
    """Why a transcript does not prove a complete run, or `None` if it does.

    Complete means the file exists, holds at least one vector, and holds
    exactly `expected` vectors. A transcript with no rows is never complete,
    not even at 0 of 0: a run that observed nothing compared nothing, so a
    zero-case run must not read as a vacuous pass in either cross-check
    driver (issue #693). The finding names the cause so it cannot be taken
    for a short transcript.
    """
    if observed is None:
        return f"no transcript written (expected {expected} vectors)"
    if observed["total"] == 0:
        return (
            f"no vectors observed (expected {expected}); "
            "a run that compared nothing proves nothing"
        )
    if observed["total"] != expected:
        return (
            f"transcript has {observed['total']} vectors, "
            f"expected {expected}"
        )
    return None


def transcript_width_error(observed: dict | None, expected: int) -> str | None:
    """Why a transcript does not show a DUT elaborated at `WIDTH=expected`,
    or `None` if every row shows exactly that.

    The cross-check testbench writes `len(dut.result)` -- the width the
    simulator actually elaborated -- into every row. A `WIDTH` override that
    stops reaching the simulator therefore leaves rows reporting the default
    width, bit-exact and complete, under the requested width's name (issue
    #676). Each row must carry the integer `expected`: a missing key, another
    number, or the right digits in another JSON type (`"4"`, `4.0`, `true`)
    is not that evidence.

    The message names the first offending row, what it reports, the
    expectation and how many rows report the same, then shows the row; the
    reported value and the row are each tail-bounded like the drivers' other
    red-gate diagnostics. A missing transcript (`observed is None`) has no
    offending row and returns `None`: `transcript_completeness_error()`
    already refuses it.
    """
    if observed is None:
        return None
    for seen in observed["widths"]:
        vec = seen["vector"]
        if "width" in vec and type(vec["width"]) is int and vec["width"] == expected:
            continue
        reported = (
            f"width {tail(json.dumps(vec['width'], sort_keys=True), 80)}"
            if "width" in vec
            else "no width"
        )
        return (
            f"transcript row {seen['row']} reports {reported}, expected width "
            f"{expected} ({seen['count']} of {observed['total']} rows report "
            f"{reported}): {tail(json.dumps(vec, sort_keys=True), 300)}"
        )
    return None


class KltInvocationError(RuntimeError):
    """`klt functional-verification` exited without a response envelope on
    stdout, so the request never produced a verdict (issue #491).

    klt exits 0 on a passing regression and 3 on a failing one; both print
    the envelope on stdout. Any other exit (bad schema, missing source, no
    simulator, no cocotb) is an error klt writes to *stderr* under
    `--format json`, leaving stdout empty. `returncode` and `detail` (klt's
    own diagnostic, unwrapped by `klt_error_message()`) travel as
    attributes so each driver renders its own message -- `str()` is the
    wording both share, without the driver's prefix.
    """

    def __init__(self, returncode: int, detail: str) -> None:
        super().__init__(
            f"`klt functional-verification` exited {returncode} "
            f"without a response envelope on stdout: {detail}"
        )
        self.returncode = returncode
        self.detail = detail


def run_klt_cross_check(
    klt: str,
    request: dict,
    *,
    run_dir: Path,
    transcript_path: Path,
    seed: int,
    cases: int,
) -> tuple[dict, str, dict | None, str | None]:
    """Drive one `klt functional-verification` cross-check run end to end.

    The one invocation both cross-check drivers use (`cross_check.py`'s
    `run_width()` per `WIDTH`, `gate-level/gate_level_cross_check.py`'s
    `main()`), so the request write, the stale-transcript removal, the
    `CROSS_CHECK_*` plumbing, the envelope decode and the transcript
    completeness check happen once instead of being replayed -- and silently
    drifting -- across two files (issue #491). `request` is the caller's own
    `build_request()` document, written to `run_dir / "request.json"`;
    `seed` / `cases` are what this run must draw; `transcript_path` is where
    the testbench is told to write its per-vector JSONL.

    Returns `(envelope, stderr, observed, incomplete)`: the decoded stdout
    envelope, klt's raw stderr (the caller tails it into its own red-gate
    diagnostic), `read_transcript(transcript_path)` and
    `transcript_completeness_error(observed, cases)`. Raises
    `KltInvocationError` when stdout is not the JSON envelope.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    # A reused --transcript-dir may hold a prior run's transcript; only one
    # written by *this* run may count (issue #418).
    transcript_path.unlink(missing_ok=True)
    request_path = run_dir / "request.json"
    request_path.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")

    # The case count, the seed and the transcript path have no field in the
    # request contract, so they travel as environment variables: klt sets no
    # `extra_env` of its own, and cocotb's Runner hands the simulator
    # subprocess the ambient environment this call constructs.
    env = dict(os.environ)
    env.update(
        {
            "CROSS_CHECK_SEED": str(seed),
            "CROSS_CHECK_CASES": str(cases),
            "CROSS_CHECK_TRANSCRIPT": str(transcript_path),
        }
    )

    completed = subprocess.run(
        [
            klt,
            "functional-verification",
            str(request_path),
            "--format",
            "json",
            "-o",
            str(run_dir),
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    try:
        envelope = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise KltInvocationError(
            completed.returncode, klt_error_message(completed.stderr)
        ) from None

    observed = read_transcript(transcript_path)
    incomplete = transcript_completeness_error(observed, cases)
    return envelope, completed.stderr, observed, incomplete
