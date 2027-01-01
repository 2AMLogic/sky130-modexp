#!/usr/bin/env python3
"""Run a deterministic multi-width cross-check of rtl/modexp.v.

At every requested WIDTH, klt must report a pass and the transcript must
show a bit-exact match with Python's pow(base, exp, mod) for every requested
case, each row reporting that WIDTH as the width the simulator elaborated.
See verification/README.md for the procedure and evidence record format.

With --exhaustive the cases are not drawn at random: every vector of the
input domain (base < mod, mod > 1, every exp) is run, at WIDTH 4 and 5 only.
That leg is a gate, not recorded evidence: it cannot be combined with
--mint-record.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _repo_utils import (
    DEFAULT_CASES,
    PINNED_BASE_SEED,
    REPO_ROOT,
    KltInvocationError,
    klt_error_message,
    reexec_into_venv_if_needed,
    resolve_klt,
    run_git,
    run_klt_cross_check,
    sha256_of,
    tail,
    transcript_width_error,
    width_seed,
)

SCRIPT_DIR = Path(__file__).resolve().parent
RTL_SOURCE = REPO_ROOT / "rtl" / "modexp.v"
TESTBENCH_SOURCE = SCRIPT_DIR / "cross_check_tb.py"
# The reset / start-done helper the testbench imports from its own directory.
# Every vector's inputs are driven, and its result read back, through it.
DUT_DRIVER_SOURCE = SCRIPT_DIR / "_dut.py"
# The enumerating testbench `--exhaustive` requests instead (issue #670). A
# separate module because live records pin TESTBENCH_SOURCE's content hash;
# `mint_record()` keeps citing TESTBENCH_SOURCE, which is why `--exhaustive`
# refuses `--mint-record`.
EXHAUSTIVE_TESTBENCH_SOURCE = SCRIPT_DIR / "cross_check_exhaustive_tb.py"

EXPERIMENT_SLUG = "width-cross-check"

DEFAULT_WIDTHS = (4, 6, 8, 16)
# The only WIDTHs `--exhaustive` accepts, and what it runs without
# `--widths`. WIDTH=6 is already 128,960 vectors. The testbench carries the
# same pair as `SUPPORTED_WIDTHS` and refuses any other WIDTH itself.
EXHAUSTIVE_WIDTHS = (4, 5)
# Git-ignored scratch dir where --mint-record stages bytes for `klt artifact put`.
# A mint's `<record-id>/` directory in it is also its exclusive claim on that id.
ARTIFACT_STAGING_DIR = ".artifact-staging"

sys.path.insert(0, str(SCRIPT_DIR))

from artifact_store import ArtifactStoreError, store_files  # noqa: E402


class CrossCheckError(RuntimeError):
    """A `klt functional-verification` run could not be carried out at all.

    Distinct from a run that completed and *failed*: that comes back in the
    klt response envelope as `status: "fail"` and is reported per-`WIDTH`
    like any other mismatch. This is "the request never produced a verdict"
    -- klt missing, the request rejected, or stdout that is not the
    documented JSON envelope. Raised by `run_width()` as the `WIDTH`-named
    wrapper around the shared runner's `KltInvocationError`.
    """


class RecordIdCollisionError(RuntimeError):
    """The record id a mint derived is already taken in this checkout.

    The id is `<UTC second>-<short sha>`, so two mints at one revision in
    one second derive the same one. Raised by `mint_record()` before it
    stages or uploads anything: the record, manifest or in-flight mint that
    holds the id is left exactly as it was. A re-run in a later second
    derives its own id.
    """


class RecordRevisionError(RuntimeError):
    """`HEAD` names no commit, so a mint has no revision to cite.

    A record's id, its `git_revision` and its **Design provenance** bullet
    all cite the commit the run was made against. Raised by `mint_record()`
    before it claims an id, stages or uploads anything (issue #1895).
    """


def _failing_test_entries(envelope: dict) -> list[dict]:
    """The response envelope's failed testcase entries, trimmed to what a
    red gate must surface: the testcase name, cocotb's `error_type` and the
    assertion `error_message`. Passing and skipped entries are dropped --
    they are not the reason the run went red.
    """
    return [
        {
            "name": test.get("name"),
            "error_type": test.get("error_type"),
            "error_message": test.get("error_message"),
        }
        for test in (envelope.get("tests") or [])
        if test.get("status") == "failed"
    ]


def _failing_tests_block(
    entries: list[dict], limit: int = 600, per_entry: int = 300
) -> str:
    """The failed testcases as printable lines, bounded to `limit`.

    Rendered here rather than printed inline in `run_width()` so the caller
    owns the output shape and a test can assert on the rendering without
    running any simulation. Each entry's message is tail-truncated to
    `per_entry` *first* so a single huge assertion cannot push earlier
    entries' names out of the block; the whole block is then tail-truncated
    to `limit` like every other diagnostic this script prints.
    """
    lines = []
    for test in entries:
        line = test.get("name") or "<unnamed testcase>"
        if test.get("error_type"):
            line += f": {test['error_type']}"
        if test.get("error_message"):
            line += f": {tail(test['error_message'], per_entry)}"
        lines.append(line)
    return tail("\n".join(lines), limit)


def records_dir() -> Path:
    """Directory holding this experiment's `<record-id>.md` records."""
    return REPO_ROOT / "verification" / "records" / EXPERIMENT_SLUG / "records"


def _git_revision() -> str:
    """The full id of the commit `HEAD` names.

    Raises `subprocess.CalledProcessError` when it names none. `--verify`
    with `^{commit}` is what makes that an error: in a repository with no
    commits, plain `git rev-parse HEAD` exits 0 and prints `HEAD` whenever
    a file of that name sits in the worktree root (issue #1895). What a
    failed lookup means is the caller's to say.
    """
    return run_git("rev-parse", "--verify", "HEAD^{commit}")


def _tool_versions(klt: str) -> dict:
    versions = {}
    try:
        out = subprocess.run(
            ["iverilog", "-V"], capture_output=True, text=True, check=True
        ).stdout
        versions["iverilog"] = out.splitlines()[0].strip() if out else "unknown"
    except (FileNotFoundError, subprocess.CalledProcessError):
        versions["iverilog"] = "not found"

    try:
        import cocotb

        versions["cocotb"] = cocotb.__version__
    except Exception:
        versions["cocotb"] = "unknown"

    try:
        out = subprocess.run(
            [klt, "--version"], capture_output=True, text=True, check=True
        ).stdout.strip()
        # `klt --version` prints "klt <version>"; keep just the version.
        versions["klt"] = out.removeprefix("klt ").strip() if out else "unknown"
    except (FileNotFoundError, subprocess.CalledProcessError):
        versions["klt"] = "not found"

    return versions


def exhaustive_case_count(width: int) -> int:
    """Size of the input domain at `width`, in closed form.

    The domain is `mod` in 2..2^width-1, `base` in 0..mod-1 and `exp` in
    0..2^width-1. With n = 2^width, the `(mod, base)` pairs number
    2 + 3 + ... + (n-1) = n(n-1)/2 - 1, each with n exponents:
    n * (n(n-1)/2 - 1). That is 1,904 at WIDTH=4 and 15,840 at WIDTH=5.

    Deliberately not shared with the testbench, which reaches the same
    number by enumerating: `run_klt_cross_check()` fails a run whose
    transcript does not hold exactly this many lines, so the two
    derivations check each other.
    """
    n = 1 << width
    return n * (n * (n - 1) // 2 - 1)


def build_request(
    width: int,
    seed: int,
    testbench_module: str | None = None,
    *,
    rtl_source: Path | None = None,
) -> dict:
    """The `klt functional-verification` request for one `WIDTH`.

    `rtl_source` names another copy of the design to elaborate instead of
    `rtl/modexp.v` (issue #671): `verification/mutation_check.py` passes a
    seeded-mutant copy in a temp dir. It is a keyword argument only --
    `main()` has no flag for it, so the gate and every record
    `mint_record()` writes are always of `rtl/modexp.v`.

    `parameters` is what retired this script's old direct-`Runner` bypass:
    klt forwards the mapping verbatim to `Runner.build(parameters=...)` and
    `Runner.test(parameters=...)`, and cocotb's Icarus backend turns it into
    `-Pmodexp.WIDTH=<n>` at elaboration. Every path is absolute so the
    request does not depend on where klt resolves request-relative paths
    from.

    `options.random_seed` pins cocotb's *own* `random` module seeding and is
    deliberately set to the same per-`WIDTH` value as `CROSS_CHECK_SEED`,
    which is a separate knob: the transcript's vectors come from the
    testbench's own `random.Random(CROSS_CHECK_SEED)` instance, never from
    cocotb's global state. Pinning both leaves nothing in the run drawing
    from OS entropy.

    `testbench_module` names the cocotb module under `verification/` to
    run; the default is the randomized `TESTBENCH_SOURCE`. `--exhaustive`
    names `EXHAUSTIVE_TESTBENCH_SOURCE` instead. That module's vectors
    depend on no seed; `random_seed` is pinned for it all the same, so
    cocotb's own `random` still draws nothing from OS entropy.
    """
    return {
        "schema": "klt.functional_verification.request/1",
        "engine": "icarus",
        "sources": [str(RTL_SOURCE if rtl_source is None else rtl_source)],
        "hdl_toplevel": "modexp",
        "parameters": {"WIDTH": width},
        "testbench": {
            "module": testbench_module or TESTBENCH_SOURCE.stem,
            "testcase": None,
            "search_path": str(SCRIPT_DIR),
        },
        "options": {
            "coverage": False,
            "timescale": ["1ns", "1ps"],
            "random_seed": seed,
        },
    }


def run_width(
    width: int,
    cases: int,
    seed: int,
    build_root: Path,
    klt: str,
    testbench_module: str | None = None,
    *,
    rtl_source: Path | None = None,
    include_first_mismatch: bool = False,
) -> dict:
    """Elaborate `rtl/modexp.v` at `WIDTH=width` through `klt
    functional-verification` and run the cross-check testbench against it.

    `cases` is how many transcript lines the run must produce: the number
    of vectors to draw for the randomized testbench, the whole domain's
    size for the exhaustive one (`testbench_module`, see `build_request`).

    Returns a summary dict. Raises `CrossCheckError` when the run produced
    no verdict at all; a run that produced a *failing* verdict comes back in
    the summary with `klt_pass` false. `rtl_source` is `build_request()`'s:
    the copy of the design to elaborate in place of `rtl/modexp.v`.

    With `include_first_mismatch` the summary also carries
    `first_mismatch`: the first transcript row whose result differs from
    Python's, taken from the scan that counted the mismatches -- never a
    second read of the file -- or `None` when the run recorded none
    (issue #840). Off by default, so a summary the gate prints, a mint
    stores or a candidate runner serializes keeps its keys.
    """
    run_dir = build_root / f"klt-width{width}"
    transcript_path = build_root / f"width-{width}.jsonl"
    try:
        envelope, stderr, observed, incomplete = run_klt_cross_check(
            klt,
            build_request(width, seed, testbench_module, rtl_source=rtl_source),
            run_dir=run_dir,
            transcript_path=transcript_path,
            seed=seed,
            cases=cases,
        )
    except KltInvocationError as exc:
        raise CrossCheckError(
            f"`klt functional-verification` (WIDTH={width}) exited "
            f"{exc.returncode} without a response envelope on stdout: "
            f"{exc.detail}"
        ) from None
    mismatches = observed["mismatches"] if observed else 0

    # Diagnosability (issue #361): a verdict that is not a pass must not
    # come back as bare counts. The failing testcases (names + cocotb's
    # assertion text) and klt's stderr tail travel out of this function so
    # `main()` can print the bounded detail. On a pass these are empty --
    # the gate's output for a green run is unchanged. The run dir and
    # transcript path travel out either way: `main()` removes a passing
    # WIDTH's from a red gate's build root and keeps everything else.
    not_pass = envelope.get("status") != "pass"
    summary: dict = {
        "width": width,
        "cases": cases,
        "seed": seed,
        "mismatches": mismatches,
        "observed": observed["total"] if observed else 0,
        "transcript_error": incomplete,
        # Measured, not requested (issue #676): the testbench writes the
        # width the simulator elaborated into every row, so this is what
        # says the `parameters` override reached the DUT -- not `width`
        # above, which is only what the request asked for.
        "width_error": transcript_width_error(observed, width),
        "klt_pass": envelope.get("status") == "pass"
        and envelope.get("test_count", 0) > 0,
        "klt_status": envelope.get("status"),
        "transcript_path": transcript_path,
        "klt_run_dir": run_dir,
        "klt_failing_tests": _failing_test_entries(envelope) if not_pass else [],
        "klt_stderr_tail": klt_error_message(stderr) if not_pass else "",
    }
    if include_first_mismatch:
        summary["first_mismatch"] = observed["examples"][0] if mismatches > 0 else None
    return summary


def _utc_now() -> datetime.datetime:
    """The clock `mint_record()` derives its record id from. A function so
    the offline mint self-test can freeze it."""
    return datetime.datetime.now(datetime.timezone.utc)


def _claim_record_id(record_id: str, record_path: Path, manifest_path: Path) -> Path:
    """Claim `record_id` for this mint, or raise `RecordIdCollisionError`.

    The claim is the id's staging directory: `mkdir` either creates it or
    fails, atomically, so of any number of overlapping writers exactly one
    gets it. Holding it, that writer still refuses an id whose record or
    manifest already exists -- checked under the claim, so no other writer
    can add either in between. Returns the staging directory; removing it
    releases the claim.
    """
    staging = REPO_ROOT / ARTIFACT_STAGING_DIR / record_id
    staging.parent.mkdir(parents=True, exist_ok=True)
    try:
        staging.mkdir()
    except FileExistsError:
        raise RecordIdCollisionError(
            f"record id {record_id} is already claimed by another mint in "
            f"this checkout ({staging.relative_to(REPO_ROOT)} exists); nothing "
            "was staged or uploaded. Re-run to mint under a later second's id."
        ) from None
    taken = [q for q in (record_path, manifest_path) if os.path.lexists(q)]
    if taken:
        staging.rmdir()
        raise RecordIdCollisionError(
            f"record id {record_id} is already in use by "
            f"{' and '.join(str(q.relative_to(REPO_ROOT)) for q in taken)}; "
            "nothing was staged or uploaded and the existing evidence is "
            "untouched. Re-run to mint under a later second's id."
        )
    return staging


def mint_record(
    run_summaries: list[dict],
    tool_versions: dict,
    *,
    author: str,
    klt: str,
    supersedes: str | list[str] | None = None,
) -> Path:
    """Store this run's transcripts in the artifact store, write a
    manifest under manifests/artifacts/, and write a new append-only .md
    record linking it. Raises `ArtifactStoreError` (writing nothing) if the
    store is unavailable -- raw bytes are never committed. Raises
    `RecordIdCollisionError` (staging and uploading nothing) if this
    second's record id is already taken, and `RecordRevisionError` (the
    same) if `HEAD` names no commit. Returns the record's path.

    `author` is written verbatim into the record's **Timestamp / author**
    bullet. `supersedes` is the `record_id` this record retires (`None` for
    a record that retires nothing), or a list of ids when it retires several
    live ancestors at once (a one-element list is emitted as the legacy
    scalar); `main()` validates it before calling here.

    `klt` is the executable this run already resolved and drove its
    simulations through, and it is the one that stores the transcripts too
    (issue #673, extending the #376 selection to the upload): required with
    no default, so the store can never fall back to whichever `klt` `$PATH`
    happens to offer and mint a record whose provenance names an
    installation that never stored its bytes.

    The record id, the metadata's `git_revision` and the **Design
    provenance** bullet all cite one revision, read once before the id is
    claimed: HEAD may advance while the transcripts are staged and stored,
    and a record whose parts name different revisions cannot say which
    design it describes (issue #728).
    """
    if isinstance(supersedes, list):
        supersedes = supersedes[0] if len(supersedes) == 1 else (supersedes or None)
    now = _utc_now()
    try:
        revision = _git_revision()
    except subprocess.CalledProcessError as exc:
        raise RecordRevisionError(
            f"HEAD does not name a commit in {REPO_ROOT} "
            f"(`{' '.join(exc.cmd)}` exited {exc.returncode}: "
            f"{(exc.stderr or '').strip() or 'no diagnostic'}); nothing was "
            "staged or uploaded. A record cites the revision it was produced "
            "against: commit the design, then re-run."
        ) from None
    short_sha = revision[:7]
    record_id = f"{now:%Y%m%d-%H%M%S}-{short_sha}"

    out_dir = records_dir()
    record_path = out_dir / f"{record_id}.md"
    manifest_rel = (
        f"manifests/artifacts/{EXPERIMENT_SLUG}-{record_id}.manifest.json"
    )

    # Claim the id before staging or storing anything (issue #677), then
    # stage in the git-ignored scratch dir, store, and only then write
    # anything tracked: a store failure leaves no manifest and no record.
    # The claim is released as soon as the store returns: from then on the
    # manifest it wrote is what marks the id as taken, and a store that
    # failed wrote nothing tracked, so the id is free again.
    staging = _claim_record_id(record_id, record_path, REPO_ROOT / manifest_rel)
    try:
        staged = []
        for summary in run_summaries:
            dest = staging / summary["transcript_path"].name
            shutil.copyfile(summary["transcript_path"], dest)
            staged.append((dest, f"{EXPERIMENT_SLUG}/{record_id}/{dest.name}"))
        entries = store_files(staged, REPO_ROOT / manifest_rel, klt=klt)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Every source the recorded observations depend on, so the record linter
    # reports the record stale when any of them changes. The DUT driver is
    # one of them (issue #696): it is the code that applies each vector to
    # the pins and reads the result the transcript records.
    input_hashes = [
        {"path": "rtl/modexp.v", "content_hash": sha256_of(RTL_SOURCE)},
        {
            "path": "verification/cross_check_tb.py",
            "content_hash": sha256_of(TESTBENCH_SOURCE),
        },
        {
            "path": "verification/_dut.py",
            "content_hash": sha256_of(DUT_DRIVER_SOURCE),
        },
    ]

    total_cases = sum(s["cases"] for s in run_summaries)
    total_mismatches = sum(s["mismatches"] for s in run_summaries)
    widths = [s["width"] for s in run_summaries]

    meta = {
        "record_id": record_id,
        "experiment": EXPERIMENT_SLUG,
        "supersedes": supersedes,
        "git_revision": revision,
        "provenance": {
            "klt_version": tool_versions["klt"],
            "pdk": {"name": "n/a", "version": "n/a"},
            "deck": {"content_hash": "n/a"},
            "inputs": input_hashes,
        },
    }

    result_lines = "\n".join(
        f"  - WIDTH={s['width']}: {s['cases'] - s['mismatches']}/{s['cases']} "
        f"PASS, {s['mismatches']} mismatches (seed={s['seed']})"
        for s in run_summaries
    )
    links_lines = "\n".join(
        f"    - `{e['name']}`: {e['size']} bytes, sha256 `{e['sha256']}`"
        for e in entries
    )

    body = f"""<!-- record-meta
{json.dumps(meta, indent=2)}
-->

# Record {record_id}

- **Record ID**: {record_id}
- **Claim**: `docs/baseline.md#the-measurement` -- `modexp.v` is bit-exact
  against Python `pow(base, exp, mod)` across WIDTH = {", ".join(str(w) for w in widths)}
  at {run_summaries[0]["cases"]} random cases each, 0 mismatches.
- **Design provenance**: rtl (`rtl/modexp.v` @ `{revision}`)
- **Run configuration**: `verification/cross_check.py`, which drives one
  `klt functional-verification` request per WIDTH (klt {tool_versions["klt"]},
  `request.parameters: {{"WIDTH": <n>}}`) over cocotb {tool_versions["cocotb"]}
  + Icarus ({tool_versions["iverilog"]}); one `random.Random` instance per
  WIDTH seeded from `--seed` (base {PINNED_BASE_SEED}).
- **Statistical convention**: N = {run_summaries[0]["cases"]} random cases per WIDTH,
  N draws with replacement from that WIDTH's fixed-seed `random.Random` (the
  seed fixes the sequence across runs; an input triple may recur within one
  run), 0-mismatch pass/fail (not a distribution claim)
- **Result**:
{result_lines}
  - **Overall: PASS** ({total_cases - total_mismatches}/{total_cases} across all WIDTHs)
- **klt provenance**: klt {tool_versions["klt"]} (the driven entry point for
  every simulator run in this record, see Run configuration); PDK: n/a (no PDK
  dependency, RTL/behavioral simulation only); deck content_hash: n/a; input
  content_hash(es): see `provenance.inputs` in the metadata block above
- **Links**:
  - Driver: `verification/cross_check.py`
  - Testbench: `verification/cross_check_tb.py`
  - DUT reset / handshake helper the testbench imports: `verification/_dut.py`
  - Design under test: `rtl/modexp.v`
  - Artifact manifest: `{manifest_rel}` (bytes in the artifact store,
    verify with `klt artifact verify`)
  - Transcripts (name, size, sha256):
{links_lines}
- **Timestamp / author**: {now.strftime("%Y-%m-%dT%H:%M:%SZ")}, {author}
- **Supersedes**: {", ".join(supersedes) if isinstance(supersedes, list) else (supersedes or "none")}
"""

    # Exclusive create: a record is append-only evidence, never replaced.
    with open(record_path, "x", encoding="utf-8") as record:
        record.write(body)
    return record_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--widths",
        type=int,
        nargs="+",
        default=None,
        help=(
            f"WIDTH values to check (default: {list(DEFAULT_WIDTHS)}; with "
            f"--exhaustive: {list(EXHAUSTIVE_WIDTHS)}, the only ones it accepts)"
        ),
    )
    # --cases and --seed default to None, resolved below, so that
    # --exhaustive can tell "not given" from "given at the default value".
    parser.add_argument(
        "--cases",
        type=int,
        default=None,
        help=f"random cases per WIDTH (default: {DEFAULT_CASES})",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=None,
        help=(
            "base seed (default: pinned constant "
            f"{PINNED_BASE_SEED}; any other value is for exploratory runs "
            "only and is rejected with --mint-record)"
        ),
    )
    parser.add_argument(
        "--exhaustive",
        action="store_true",
        help=(
            "run every in-domain vector (base < mod, mod > 1, every exp) "
            "instead of a random sample: "
            + ", ".join(
                f"{exhaustive_case_count(w)} at WIDTH={w}" for w in EXHAUSTIVE_WIDTHS
            )
            + ". A gate, not recorded evidence: cannot be combined with "
            "--mint-record, --cases or --seed"
        ),
    )
    parser.add_argument(
        "--mint-record",
        action="store_true",
        help="also write a new evidence record under verification/records/",
    )
    parser.add_argument(
        "--author",
        default=None,
        help=(
            "author credited in the minted record's `Timestamp / author` "
            "bullet (required with --mint-record)"
        ),
    )
    parser.add_argument(
        "--supersedes",
        action="append",
        default=None,
        metavar="RECORD_ID",
        help=(
            "record id this new record retires; repeat to retire several live "
            "records at once. Written to the metadata block and the "
            "**Supersedes** bullet (requires --mint-record)"
        ),
    )
    parser.add_argument(
        "--transcript-dir",
        type=Path,
        default=None,
        help=(
            "write the per-WIDTH JSONL vector transcripts (and sim build "
            "dirs) into this directory instead of a temp dir that is deleted "
            "on exit. Used to diff two runs' transcripts and prove the seed "
            "is pinned rather than defaulted."
        ),
    )
    args = parser.parse_args()

    # --exhaustive conflicts are usage errors, raised before anything runs.
    # A record minted from an exhaustive run would cite
    # verification/cross_check_tb.py as its pinned input (`mint_record()`),
    # a testbench that did not produce its transcripts; --cases and --seed
    # have no meaning for an enumeration.
    if args.exhaustive:
        conflicts = [
            flag
            for flag, given in (
                ("--mint-record", args.mint_record),
                ("--cases", args.cases is not None),
                ("--seed", args.seed is not None),
            )
            if given
        ]
        if conflicts:
            parser.error(
                f"--exhaustive cannot be combined with {', '.join(conflicts)}"
            )
        if args.widths is None:
            args.widths = list(EXHAUSTIVE_WIDTHS)
        unsupported = [w for w in args.widths if w not in EXHAUSTIVE_WIDTHS]
        if unsupported:
            parser.error(
                f"--exhaustive supports only WIDTH {list(EXHAUSTIVE_WIDTHS)}, "
                f"got {unsupported}"
            )
    if args.widths is None:
        args.widths = list(DEFAULT_WIDTHS)
    if args.cases is None:
        args.cases = DEFAULT_CASES
    if args.seed is None:
        args.seed = PINNED_BASE_SEED

    # One WIDTH, one run: `run_width()` derives both the per-WIDTH seed and
    # the transcript path from the width alone, so a repeated --widths value
    # is the same run twice -- counted twice in the TOTAL, and listed twice
    # under one name by a mint (issue #705). Refuse it before any tool runs.
    repeated = sorted({w for w in args.widths if args.widths.count(w) > 1})
    if repeated:
        parser.error(
            "--widths given the same WIDTH twice: "
            + ", ".join(str(w) for w in repeated)
            + " -- each WIDTH is one run whose seed and transcript path "
            "derive from the width alone, so a repeat would count that "
            "transcript twice"
        )

    # Validate the record arguments before anything runs: `klt artifact put`
    # stores objects permanently, so a typo'd --supersedes must fail here,
    # not after a 2000-case simulation has already published transcripts.
    if args.mint_record and not args.author:
        parser.error("--mint-record requires --author (the record's author line)")
    if not args.mint_record and (args.author or args.supersedes is not None):
        parser.error("--author/--supersedes are only meaningful with --mint-record")
    # The record's Run configuration names PINNED_BASE_SEED as the base seed,
    # so a record minted from any other seed would describe a vector stream
    # its own text cannot reproduce (issue #674).
    if args.mint_record and args.seed != PINNED_BASE_SEED:
        parser.error(
            f"--mint-record requires the pinned base seed {PINNED_BASE_SEED} "
            f"(got --seed {args.seed}): a custom seed is for exploratory runs "
            "only. Drop --seed to mint, or drop --mint-record to explore"
        )
    if args.supersedes is not None:
        if len(set(args.supersedes)) != len(args.supersedes):
            print("FATAL: --supersedes given the same record id twice", file=sys.stderr)
            return 1
        # An id is a record's filename stem and is compared as one, exactly:
        # the argument is written into the record as given, and the linter
        # matches it against the stems the same way. Testing that
        # `<id>.md` exists would also pass `./<id>`, which names the file
        # and is not its id (issue #1861).
        known = {p.stem for p in records_dir().glob("*.md") if p.is_file()}
        for rid in args.supersedes:
            if rid not in known:
                print(
                    f"FATAL: --supersedes {rid!r}: no such record in "
                    f"{records_dir().relative_to(REPO_ROOT)} "
                    f"(known: {', '.join(sorted(known)) if known else 'none'})",
                    file=sys.stderr,
                )
                return 1

    if not RTL_SOURCE.exists():
        print(f"FATAL: {RTL_SOURCE} not found", file=sys.stderr)
        return 1

    klt = resolve_klt()
    if klt is None:
        print(
            "FATAL: no `klt` executable beside "
            f"{sys.executable} or on $PATH -- the cross-check drives Icarus "
            "through `klt functional-verification`.\n"
            "  -> provision the pinned environment first:\n"
            "       ./scripts/setup-env.sh\n"
            "     then re-run. See docs/environment.md for the pinned\n"
            "     klt/cocotb/Python versions and the toolchain this needs.",
            file=sys.stderr,
        )
        raise SystemExit(1)
    if shutil.which("iverilog") is None:
        print(
            "FATAL: `iverilog` is not on $PATH -- the cross-check drives "
            "Icarus.\n"
            "  -> 'brew install icarus-verilog' (macOS) or "
            "'apt-get install iverilog' (Debian/Ubuntu);\n"
            "     ./scripts/setup-env.sh reports this too. See "
            "docs/environment.md.",
            file=sys.stderr,
        )
        return 1

    tool_versions = _tool_versions(klt)
    print("== multi-WIDTH cross-check ==", flush=True)
    # `unknown` is display text for this line alone: a run that mints
    # nothing needs no commit, and a mint looks the revision up itself.
    try:
        banner_revision = _git_revision()
    except subprocess.CalledProcessError:
        banner_revision = "unknown"
    print(f"git revision: {banner_revision}", flush=True)
    print(f"tool versions: {tool_versions}", flush=True)
    if args.exhaustive:
        print(
            f"widths: {args.widths}  mode: exhaustive in-domain "
            "(base < mod, mod > 1, every exp)",
            flush=True,
        )
    else:
        print(
            f"widths: {args.widths}  cases/width: {args.cases}  base seed: {args.seed}",
            flush=True,
        )
    print(flush=True)

    if args.transcript_dir is not None:
        build_root = args.transcript_dir.resolve()
        build_root.mkdir(parents=True, exist_ok=True)
    else:
        build_root = Path(tempfile.mkdtemp(prefix="modexp-cross-check-"))
    keep_build = args.transcript_dir is not None
    summaries = []
    # Summaries of the WIDTHs that passed the full check. On a red gate the
    # `finally` below removes only their run dirs and transcripts from the
    # temp build root, so whatever a WIDTH that did not pass wrote -- with a
    # verdict (issue #361), without one (issue #1868), or before an
    # exception ended the run (issue #1921) -- is left to diagnose instead
    # of counts only.
    passed: list[dict] = []
    # The gate is green only once every requested WIDTH is in `passed`,
    # which is decided once, after the loop. Until then it is red, so an
    # exception that leaves the loop early is cleaned up as a failure.
    overall_ok = False
    try:
        for width in args.widths:
            # Distinct, deterministic per-width seed derived from the base
            # seed so different widths never draw identical vector streams.
            per_width_seed = width_seed(args.seed, width)
            # Exhaustive: the vectors depend on no seed (it only pins
            # cocotb's own `random`), and the required transcript length is
            # the whole domain, counted in closed form.
            if args.exhaustive:
                cases = exhaustive_case_count(width)
                testbench_module = EXHAUSTIVE_TESTBENCH_SOURCE.stem
                drawn = "exhaustive in-domain"
            else:
                cases = args.cases
                testbench_module = None
                drawn = f"seed={per_width_seed}"
            try:
                summary = run_width(
                    width, cases, per_width_seed, build_root, klt, testbench_module
                )
            except CrossCheckError as exc:
                print(f"WIDTH={width}: FAIL -- {exc}")
                # No verdict at all, so no summary either: what the attempt
                # left behind (request.json, a transcript klt wrote first)
                # is kept like a failing verdict's evidence.
                continue
            summaries.append(summary)
            status = (
                "PASS"
                if summary["mismatches"] == 0
                and summary["klt_pass"]
                and summary["transcript_error"] is None
                and summary["width_error"] is None
                else "FAIL"
            )
            if status == "PASS":
                passed.append(summary)
            else:
                # klt's own verdict detail, bounded: the failing testcase
                # name(s) and cocotb's assertion text -- the two things a
                # counts-only report used to swallow -- plus any stderr klt
                # logged outside the envelope.
                block = _failing_tests_block(summary["klt_failing_tests"])
                if block:
                    print("  failing testcase(s):")
                    print("    " + block.replace("\n", "\n    "))
                if summary["klt_stderr_tail"]:
                    print("  klt stderr (bounded tail):")
                    print("    " + summary["klt_stderr_tail"].replace("\n", "\n    "))
            # A run can be 0-mismatch and still not a pass -- e.g. the
            # testbench raised before writing every vector. Naming klt's own
            # verdict keeps that case from reading as a clean result.
            verdict = (
                ""
                if summary["klt_pass"]
                else f", klt status={summary['klt_status']!r}"
            )
            if summary["transcript_error"] is not None:
                verdict += f", INCOMPLETE: {summary['transcript_error']}"
            # Likewise bit-exact, complete and still not this WIDTH's pass:
            # the rows report a DUT elaborated at another width (issue #676).
            if summary["width_error"] is not None:
                verdict += f", WRONG WIDTH: {summary['width_error']}"
            print(
                f"WIDTH={width}: {status} -- "
                f"{summary['observed'] - summary['mismatches']}/{summary['cases']} "
                f"match, {summary['mismatches']} mismatches "
                f"({drawn}{verdict})",
                flush=True,
            )

        # Each requested WIDTH ran once (repeats are refused above), so the
        # gate passed iff all of them did. Counted against the request, not
        # `summaries`: a WIDTH with no verdict has no summary to miss.
        overall_ok = len(passed) == len(args.widths)

        if not summaries:
            print("\nFATAL: no WIDTH runs completed")
            return 1

        # Measured, not requested: an incomplete transcript must not be
        # reported as the requested case count (issue #418).
        total_cases = sum(s["observed"] for s in summaries)
        total_mismatches = sum(s["mismatches"] for s in summaries)
        print()
        print(
            f"TOTAL: {total_cases - total_mismatches}/{total_cases} match, "
            f"{total_mismatches} mismatches across WIDTH={args.widths}"
        )
        print("RESULT:", "PASS" if overall_ok else "FAIL")

        if overall_ok and args.mint_record:
            try:
                record_path = mint_record(
                    summaries,
                    tool_versions,
                    author=args.author,
                    klt=klt,
                    supersedes=args.supersedes,
                )
            except (
                ArtifactStoreError, RecordIdCollisionError, RecordRevisionError
            ) as exc:
                print(f"\nFATAL: no record minted -- {exc}", file=sys.stderr)
                return 1
            print(f"\nMinted record: {record_path.relative_to(REPO_ROOT)}")
    finally:
        if keep_build:
            print(f"\n(build artifacts kept at {build_root})")
        elif overall_ok:
            # Every WIDTH passed, so nothing here is failing evidence. That
            # holds when the mint that followed failed too: it stages its
            # copies under REPO_ROOT, never inside build_root.
            shutil.rmtree(build_root, ignore_errors=True)
        else:
            # A red gate keeps its evidence (issues #361, #1868), and so
            # does a run an exception ended before the gate was decided
            # (issue #1921): only the passing WIDTHs' artifacts go, so a
            # WIDTH that did not pass keeps everything it wrote. The listing
            # is what is on disk.
            for summary in passed:
                shutil.rmtree(summary["klt_run_dir"], ignore_errors=True)
                summary["transcript_path"].unlink(missing_ok=True)
            print("\n(failing-run artifacts kept -- diagnose before deleting):")
            for path in sorted(build_root.iterdir()):
                print(f"  {path}")

    return 0 if overall_ok else 1


if __name__ == "__main__":
    reexec_into_venv_if_needed(Path(__file__), "CROSS_CHECK_NO_REEXEC")
    raise SystemExit(main())
