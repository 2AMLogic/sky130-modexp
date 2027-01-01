#!/usr/bin/env python3
"""Self-test for `cross_check.py`'s record minting (`--supersedes`/`--author`).

Each case is a `test_*` function below, described by its own docstring.
`main()` runs every `test_*` function defined in this module, in definition
order, so adding a case means adding a function and nothing else.

Usage: python3 verification/test_cross_check_mint.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import datetime
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _repo_utils  # noqa: E402
import cross_check  # noqa: E402
from _check import (  # noqa: E402
    FIXTURE_ADD,
    FIXTURE_INIT,
    check,
    expected_sha256,
    failures,
    read_stub_calls,
)
from _exec_stub import write_executable  # noqa: E402
from test_artifact_store import REJECTED, STUB, klt_stub  # noqa: E402
from test_check_artifact_manifests import run_checker  # noqa: E402

# A `klt` that *simulates*: a passing `functional-verification` (writes
# exactly $CROSS_CHECK_CASES matching vectors to $CROSS_CHECK_TRANSCRIPT and
# prints a pass envelope) plus a version answer, so the real CLI can run to
# completion -- and to `--mint-record` -- against a throwaway repo without a
# simulator (issue #421), and so the offline mint fixture can have the real
# runner produce its summaries (issue #778). The simulated commands are
# handed to the artifact fixture's `klt_stub()`, which runs them ahead of
# its `artifact put` handling: one fake store command for both mint paths.
# Each row reports the WIDTH the request asked for, as an honest elaboration
# does; $STUB_ROW_WIDTHS (a JSON list, one entry per row) makes the rows
# report something else (issue #676).
SIMULATED_COMMANDS = """a = sys.argv[1:]
if a[:1] == ["--version"]:
    print("klt 0.0-simstub")
    sys.exit(0)
if a[:1] == ["functional-verification"]:
    cases = int(os.environ["CROSS_CHECK_CASES"])
    requested = json.load(open(a[1]))["parameters"]["WIDTH"]
    widths = json.loads(os.environ.get("STUB_ROW_WIDTHS", "null")) or [requested] * cases
    with open(os.environ["CROSS_CHECK_TRANSCRIPT"], "w") as f:
        for i in range(cases):
            f.write(json.dumps({"width": widths[i], "got": i, "want": i}) + "\\n")
    print(json.dumps({"status": "pass", "test_count": 1}))
    sys.exit(0)"""
SIM_KLT_STUB = klt_stub(SIMULATED_COMMANDS)

# Call-logging variants of the tool stubs: before doing anything else, each
# appends one JSON line to `calls.log` in its own directory -- the
# `$CROSS_CHECK_SEED` it was handed, then its argv. Stubs installed together
# share a log and a stub installed elsewhere keeps its own, so the selected
# `klt` and a decoy on `$PATH` each leave their own record (issue #673)
# without being told where to write. The arguments are logged whole: a
# reader never has to find an option inside a line of joined paths (issue
# #1891). For the seed-rule test (issue #674) one log answers both "did a
# rejected run invoke any tool at all?" and "which seed reached the
# simulator?"; for the record-id collision tests (issue #677) it counts the
# uploads a mint made. `LOGGING_STUB` is the plain store-only `STUB`, logged.
# The `iverilog` one is there because `cross_check.py` checks
# `shutil.which("iverilog")` and calls `iverilog -V` before running `klt`,
# and the `evidence records` CI runner does not install Icarus.
_LOG_CALL = (
    'open(os.path.join(os.path.dirname(__file__), "calls.log"), "a").write('
    'json.dumps([os.environ.get("CROSS_CHECK_SEED", "-"), *sys.argv[1:]]) + "\\n")'
)
LOGGING_SIM_KLT_STUB = klt_stub(_LOG_CALL, SIMULATED_COMMANDS)
LOGGING_IVERILOG_STUB = (
    f"#!/usr/bin/env python3\nimport json, os, sys\n{_LOG_CALL}\n"
    'print("Icarus Verilog version 0.0-stub")\n'
)
LOGGING_STUB = klt_stub(_LOG_CALL)

TOOL_VERSIONS = {"klt": "0.0-stub", "cocotb": "2.0.1", "iverilog": "stub"}

# Cases per WIDTH the offline mint fixture draws; the minted record's
# **Statistical convention** bullet must state this count.
FIXTURE_CASES = 500

# The WIDTHs the fixture draws them at, each with the seed the CLI derives
# for that WIDTH from the pinned base seed (issue #1862). The record names
# that base seed, so these are the seeds its result rows must report; a seed
# shared by both WIDTHs would leave a row that reports another WIDTH's seed
# indistinguishable from a correct one.
FIXTURE_SEEDS = {
    width: _repo_utils.width_seed(_repo_utils.PINNED_BASE_SEED, width)
    for width in (4, 16)
}

# The offline mint fixture's frozen clock. `mint_record()` derives the record
# id from the UTC second, so every fixture mint names the second it runs in
# (`_tick(n)`) rather than taking whatever the wall clock says: two mints
# share an id exactly when the test gives them the same tick.
CLOCK = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)


def _tick(seconds: int) -> datetime.datetime:
    return CLOCK + datetime.timedelta(seconds=seconds)


def _init_unborn_repo(root: Path, *, head_file: bool = False) -> None:
    """Create `root` as a new repository holding the stub design and no
    commit. With `head_file`, a file named `HEAD` sits in its root: the one
    case in which plain `git rev-parse HEAD` exits 0 there, printing `HEAD`
    (issue #1895). `root` must not already exist."""
    subprocess.run(["git", *FIXTURE_INIT, str(root)], check=True)
    (root / "rtl").mkdir()
    (root / "rtl" / "modexp.v").write_text("// stub design\n")
    if head_file:
        (root / "HEAD").write_text("a file, not a revision\n")


def _build_seed(root: Path) -> None:
    """The committed base checkout every case copies."""
    _init_unborn_repo(root)
    git = ["git", "-C", str(root)]
    subprocess.run(git + ["config", "user.email", "t@example.invalid"], check=True)
    subprocess.run(git + ["config", "user.name", "test"], check=True)
    subprocess.run(git + [*FIXTURE_ADD], check=True)
    subprocess.run(git + ["commit", "-qm", "base"], check=True)


# Set by `main()`, which owns the temporary directory holding it.
_seed: Path


def _init_repo(root: Path) -> None:
    """Create `root` as a private copy of the seed, `.git` included: its own
    worktree, index and `HEAD`, so nothing a case does reaches another.
    `root` must not already exist."""
    shutil.copytree(_seed, root, symlinks=True)


def _summaries(root: Path) -> list[dict]:
    """Two passing `run_width()` summaries with transcripts under `root`.

    The real runner produces them (issue #778): `run_width()` is driven
    through the offline simulator stub at each `FIXTURE_SEEDS` WIDTH with
    that WIDTH's seed, so each summary is what it returns for the complete
    bit-exact transcript beside it. Nothing here restates the runner's
    summary, so there is no second copy to repair when the runner changes,
    and `run_width()`'s return statement is not this test's to keep
    parseable.

    The simulator is an executable of its own, outside the directory the
    mint's `klt` writes its call log to: the collision tests (issue #677)
    count a mint's store calls, and a fixture run must not land among them.
    """
    transcripts = root / "transcripts"
    transcripts.mkdir(exist_ok=True)
    sim_bin = root / "simulator-bin"
    simulator = write_executable(sim_bin / "klt", SIM_KLT_STUB)
    summaries = [
        cross_check.run_width(
            width, FIXTURE_CASES, seed, transcripts, klt=str(simulator),
        )
        for width, seed in FIXTURE_SEEDS.items()
    ]
    for s in summaries:
        check(
            f"mint fixture WIDTH={s['width']}: a clean pass at the requested "
            f"row count and width",
            s["klt_pass"] and s["mismatches"] == 0
            and s["observed"] == FIXTURE_CASES and s["transcript_error"] is None
            and s["width_error"] is None,
            repr(s),
        )
    return summaries


@contextlib.contextmanager
def _store_checkout(stub: str):
    """Yield `(root, klt)`: a fresh temporary copy of the seed with `stub`
    installed as its store-only `klt`, removed on exit."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        _init_repo(root)
        yield root, write_executable(root / "stub-bin" / "klt", stub)


@contextlib.contextmanager
def _offline_checkout(root: Path, now: datetime.datetime):
    """Point the module's repo-root globals at `root` and freeze the mint
    clock at `now`; restore the real ones on exit. Callers hand `klt` to
    `mint_record()` explicitly."""
    with (
        mock.patch.multiple(
            cross_check,
            REPO_ROOT=root,
            RTL_SOURCE=root / "rtl" / "modexp.v",
            _utc_now=lambda: now,
        ),
        mock.patch.object(_repo_utils, "REPO_ROOT", root),
        mock.patch.dict(os.environ, {"KLT_ARTIFACT_BROKER": "stub-broker"}),
    ):
        yield


def _mint(
    root: Path, klt: Path, summaries: list[dict], *, now: datetime.datetime, **kwargs
) -> Path:
    """Run `mint_record` over `summaries` against the throwaway checkout at
    `root`, with the clock frozen at `now`."""
    with _offline_checkout(root, now):
        return cross_check.mint_record(
            summaries, TOOL_VERSIONS, klt=str(klt), **kwargs
        )


def _calls(log: Path) -> list[list[str]]:
    """The argv of every invocation the logging stubs recorded in `log`, in
    call order and without the seed each entry opens with; none when no
    stub has written `log`."""
    return [call[1:] for call in read_stub_calls(log, missing_ok=True)]


def _uploads(calls: list[list[str]]) -> list[list[str]]:
    """The `klt artifact put` calls that store a file. `store_files()` opens
    every upload with `--manifest`, and its `artifact put --help` capability
    probe, which uploads nothing, does not. Matching those leading arguments
    rather than searching the call for `--help` keeps the count independent
    of the paths an upload names: a temporary directory may itself contain
    `--help` (issue #1846)."""
    return [c for c in calls if c[:3] == ["artifact", "put", "--manifest"]]


def _head_revision(root: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def _read_record(record: Path) -> tuple[dict, str]:
    """One read of a minted record: its `record-meta` JSON and the text that
    JSON was cut from, so a check of the metadata and a check of the prose
    describe the same file contents. Every call reads the file afresh."""
    text = record.read_text(encoding="utf-8")
    block = text.split("<!-- record-meta", 1)[1].split("-->", 1)[0]
    return json.loads(block), text


def _bullet(text: str, name: str) -> str:
    """Body of the prose bullet `- **<name>**: ...`, through its last
    indented continuation line; '' when the bullet is absent."""
    match = re.search(
        rf"^- \*\*{re.escape(name)}\*\*:(.*?)(?=^- \*\*|\Z)", text, re.S | re.M
    )
    return match.group(1).strip() if match else ""


def test_mint_statistical_convention() -> None:
    """The **Statistical convention** bullet describes the sampling the
    testbench actually uses (issue #678): every case is drawn anew from the
    WIDTH's fixed-seed `random.Random`, so the N cases are N draws with
    replacement -- reproducible across runs, but a triple can recur within
    one run. The bullet must give the case count and must not claim the
    draws have "no repetition"."""
    with _store_checkout(STUB) as (root, klt):
        record = _mint(
            root, klt, _summaries(root), now=_tick(0),
            author="convention-test (issue #678)",
        )
        text = record.read_text(encoding="utf-8")
        convention = _bullet(text, "Statistical convention")
        check("statistical convention bullet is present", bool(convention))
        check("statistical convention gives the case count",
              f"N = {FIXTURE_CASES} random cases per WIDTH" in convention,
              convention)
        check("statistical convention describes draws with replacement",
              "draws with replacement" in convention, convention)
        check("statistical convention no longer claims no repetition",
              "no repetition" not in convention, convention)


def test_mint_with_supersedes() -> None:
    """`mint_record()` driven directly against a throwaway git repo and the
    same stubbed `klt artifact put` `test_artifact_store.py` uses, so no real
    simulation runs and nothing is stored in the fleet artifact store.
    Asserts `supersedes` reaches both the `record-meta` JSON and the
    **Supersedes** prose bullet, that `--author` text replaces the previously
    hardcoded author line, and that omitting `supersedes` still yields
    `null` / `none`."""
    with _store_checkout(STUB) as (root, klt):
        summaries = _summaries(root)

        record = _mint(
            root, klt, summaries, now=_tick(0), author="test-author (issue #315)"
        )
        meta, text = _read_record(record)
        check("plain mint: supersedes is null in metadata", meta["supersedes"] is None,
              repr(meta["supersedes"]))
        check("plain mint: Supersedes bullet is 'none'", "- **Supersedes**: none" in text)
        check("plain mint: --author text is the author line",
              "test-author (issue #315)" in text)
        check("plain mint: hardcoded author line is gone",
              "loom-builder (issue #5)" not in text)
        check("plain mint: manifest written",
              len(_minted(root)[1]) == 1)
        # One row per WIDTH, each carrying the seed that WIDTH was drawn at
        # (issue #1862): the fixture's seeds differ per WIDTH, so a row that
        # reports another WIDTH's seed fails here.
        result = _bullet(text, "Result")
        rows = re.findall(r"WIDTH=(\d+):.*\(seed=(\d+)\)", result)
        check(
            "plain mint: each result row reports its own WIDTH's seed",
            [(int(width), int(seed)) for width, seed in rows]
            == list(FIXTURE_SEEDS.items()),
            result,
        )

        # The record just minted is a valid --supersedes target for the next.
        prior_id = meta["record_id"]
        prior_bytes = record.read_bytes()
        superseding = _mint(
            root, klt, summaries, now=_tick(1), author="other (issue #315)",
            supersedes=prior_id,
        )
        meta2, text2 = _read_record(superseding)
        check("superseding mint: metadata carries the id",
              meta2["supersedes"] == prior_id, repr(meta2["supersedes"]))
        check("superseding mint: Supersedes bullet carries the id",
              f"- **Supersedes**: {prior_id}" in text2)
        check("superseding mint: author line carries --author",
              "other (issue #315)" in text2)
        check("superseding mint: prior record untouched",
              superseding != record and record.read_bytes() == prior_bytes)

        # Several live ancestors at once -> list form; one id stays scalar.
        id2 = meta2["record_id"]
        multi = _mint(
            root, klt, summaries, now=_tick(2), author="third (issue #336)",
            supersedes=[prior_id, id2],
        )
        meta3, text3 = _read_record(multi)
        check("multi-supersede mint: metadata carries a list",
              meta3["supersedes"] == [prior_id, id2], repr(meta3["supersedes"]))
        check("multi-supersede mint: bullet lists both ids",
              f"- **Supersedes**: {prior_id}, {id2}" in text3)
        single, _ = _read_record(_mint(
            root, klt, summaries, now=_tick(3), author="fourth (issue #336)",
            supersedes=[prior_id],
        ))
        check("one-element list mints the legacy scalar",
              single["supersedes"] == prior_id, repr(single["supersedes"]))


def _refused(
    label: str, root: Path, klt: Path, summaries: list[dict], *,
    expected_id: str, **mint_kwargs
) -> None:
    """A mint on a taken id must raise `RecordIdCollisionError` naming the
    id, having asked `klt` for nothing -- no upload, not even the probe."""
    log = klt.parent / "calls.log"
    calls_before = _calls(log)
    try:
        _mint(root, klt, summaries, **mint_kwargs)
    except cross_check.RecordIdCollisionError as exc:
        check(f"{label}: refused as a record-id collision", True)
        check(f"{label}: the error names the id", expected_id in str(exc), str(exc))
    else:
        check(f"{label}: refused as a record-id collision", False,
              "the mint went ahead")
    calls_after = _calls(log)
    check(f"{label}: zero uploads, no klt call at all", calls_after == calls_before,
          repr(calls_after[len(calls_before):]))


def test_mint_refuses_taken_record_id() -> None:
    """Two mints at one revision in one UTC second derive the same record id
    (issue #677). The second must fail before staging or uploading anything
    and leave the first's record and manifest exactly as they were; a mint
    one second later gets its own id."""
    with _store_checkout(LOGGING_STUB) as (root, klt):
        log = klt.parent / "calls.log"
        sha = _head_revision(root)[:7]
        records = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        manifests = root / "manifests" / "artifacts"
        staging = root / cross_check.ARTIFACT_STAGING_DIR

        summaries = _summaries(root)

        first = _mint(
            root, klt, summaries, now=_tick(0), author="first (issue #677)"
        )
        first_id = first.stem
        expected_first_id = f"20260102-030405-{sha}"
        check("record id keeps the <YYYYMMDD>-<HHMMSS>-<short-sha> format",
              first_id == expected_first_id, first_id)
        manifest = manifests / f"{cross_check.EXPERIMENT_SLUG}-{first_id}.manifest.json"
        first_calls = _calls(log)
        check("first mint: one upload per transcript", len(_uploads(first_calls)) == 2,
              repr(first_calls))
        record_bytes, manifest_bytes = first.read_bytes(), manifest.read_bytes()

        # Same second, same revision: the id is taken by a record + manifest.
        _refused("same-second mint", root, klt, summaries,
                 expected_id=expected_first_id, now=_tick(0),
                 author="second (issue #677)", supersedes=first_id)
        check("same-second mint: first record is byte-identical",
              first.read_bytes() == record_bytes)
        check("same-second mint: first manifest is byte-identical",
              manifest.read_bytes() == manifest_bytes)
        minted, stored = _minted(root)
        check("same-second mint: still one record and one manifest",
              len(minted) == 1 and len(stored) == 1)
        check("same-second mint: no staging left behind",
              not (staging / first_id).exists())

        # A manifest alone takes the id too (a mint that stored its
        # transcripts and died before the record, or a hand-run `artifact put`).
        lone_id = f"{_tick(5):%Y%m%d-%H%M%S}-{sha}"
        lone = manifests / f"{cross_check.EXPERIMENT_SLUG}-{lone_id}.manifest.json"
        lone.write_text('{"schema_version": 1, "entries": []}\n')
        _refused("manifest-only id", root, klt, summaries,
                 expected_id=lone_id, now=_tick(5),
                 author="x (issue #677)")
        check("manifest-only id: manifest is byte-identical",
              lone.read_text() == '{"schema_version": 1, "entries": []}\n')
        check("manifest-only id: no record written",
              not (records / f"{lone_id}.md").exists())

        # Another writer holds the id: its staging directory is the claim, and
        # the refused mint must not sweep the holder's staged bytes away.
        held_id = f"{_tick(6):%Y%m%d-%H%M%S}-{sha}"
        held = staging / held_id
        held.mkdir(parents=True)
        (held / "width-4.jsonl").write_text("the holder's staged transcript\n")
        _refused("id held by another writer", root, klt, summaries,
                 expected_id=held_id, now=_tick(6), author="x (issue #677)")
        check("id held by another writer: its staged bytes survive",
              (held / "width-4.jsonl").is_file()
              and (held / "width-4.jsonl").read_text() == "the holder's staged transcript\n")
        check("id held by another writer: no record or manifest written",
              not (records / f"{held_id}.md").exists()
              and not (manifests / f"{cross_check.EXPERIMENT_SLUG}-{held_id}.manifest.json").exists())

        # One second later the retry derives its own id, so both records
        # exist and the second can supersede the first.
        retry = _mint(root, klt, summaries, now=_tick(1), author="second (issue #677)",
                      supersedes=first_id)
        check("later-second retry: mints its own record",
              retry.stem == f"20260102-030406-{sha}" and retry != first, retry.stem)
        retry_meta, _ = _read_record(retry)
        retry_supersedes = retry_meta["supersedes"]
        check("later-second retry: supersedes the first",
              retry_supersedes == first_id, repr(retry_supersedes))
        check("later-second retry: both records exist, the first byte-identical",
              retry.is_file() and first.read_bytes() == record_bytes)
        check("later-second retry: first manifest is byte-identical",
              manifest.read_bytes() == manifest_bytes)


def test_overlapping_mints_claim_one_id() -> None:
    """Writers that overlap on one id (issue #677): exactly one claims it,
    the rest are refused having uploaded nothing.

    The overlap is by construction, not by timing: whichever writer reaches
    the artifact store is held there until every other writer has finished
    its attempt, so the losers all run while the winner still holds the id.
    """
    writers = 4
    with _store_checkout(LOGGING_STUB) as (root, klt):
        summaries = _summaries(root)

        start = threading.Barrier(writers)
        others_done = threading.Event()
        lock = threading.Lock()
        outcomes: dict[int, Path | Exception] = {}
        real_store = cross_check.store_files

        def held_store(*args, **kwargs):
            # Bounded: if no writer is ever refused the wait times out and
            # the checks below report it, rather than the test hanging.
            others_done.wait(timeout=10)
            return real_store(*args, **kwargs)

        def writer(n: int) -> None:
            start.wait()
            try:
                outcome = cross_check.mint_record(
                    summaries, TOOL_VERSIONS, klt=str(klt),
                    author=f"writer-{n} (issue #677)",
                )
            except Exception as exc:  # any failure is an outcome, checked below
                outcome = exc
            with lock:
                outcomes[n] = outcome
                if len(outcomes) >= writers - 1:
                    others_done.set()

        with (
            _offline_checkout(root, _tick(0)),
            mock.patch.object(cross_check, "store_files", held_store),
        ):
            threads = [threading.Thread(target=writer, args=(n,)) for n in range(writers)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=60)

        won = {n: o for n, o in outcomes.items() if isinstance(o, Path)}
        lost = [o for o in outcomes.values() if isinstance(o, Exception)]
        check("overlapping mints: every writer finished", len(outcomes) == writers,
              f"{len(outcomes)}/{writers}")
        check("overlapping mints: exactly one writer mints", len(won) == 1,
              f"{len(won)} writers returned a record")
        check(
            "overlapping mints: every other writer is refused as a collision",
            len(lost) == writers - 1
            and all(isinstance(e, cross_check.RecordIdCollisionError) for e in lost),
            repr(lost),
        )
        calls = _calls(klt.parent / "calls.log")
        check("overlapping mints: only the winner uploads (one per transcript)",
              len(_uploads(calls)) == len(summaries), repr(calls))
        minted, stored = _minted(root)
        check("overlapping mints: one record and one manifest",
              len(minted) == 1 and len(stored) == 1,
              f"{len(minted)} record(s), {len(stored)} manifest(s)")
        if len(won) == 1 and len(minted) == 1 and len(stored) == 1:
            (winner, path), = won.items()
            check("overlapping mints: the record is the winner's",
                  path == minted[0]
                  and f"writer-{winner} (issue #677)" in path.read_text(encoding="utf-8"))
            entries = json.loads(stored[0].read_text())["entries"]
            check("overlapping mints: the manifest holds only the winner's uploads",
                  len(entries) == len(summaries), f"{len(entries)} entries")
        check("overlapping mints: the claim is released",
              not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))


def test_mint_cites_one_revision() -> None:
    """The record id, the metadata and the **Design provenance** bullet
    cite one revision (issue #728). `mint_record()` claims the id, stages
    and uploads the transcripts between deriving the id and writing the
    other two, so a HEAD that advanced during the store left a record whose
    parts named different revisions. Here HEAD advances by one empty commit
    as soon as the stub upload returns: all three must still cite the
    pre-store revision, from one lookup."""
    with _store_checkout(STUB) as (root, klt):
        before = _head_revision(root)
        real_store = cross_check.store_files

        def advancing_store(*args, **kwargs):
            entries = real_store(*args, **kwargs)
            subprocess.run(
                ["git", "-C", str(root), "commit", "--allow-empty", "-qm",
                 "advance HEAD during the store"],
                check=True,
            )
            return entries

        with (
            _offline_checkout(root, _tick(0)),
            mock.patch.object(cross_check, "store_files", advancing_store),
            mock.patch.object(
                cross_check, "_git_revision", wraps=cross_check._git_revision
            ) as revision_lookup,
        ):
            record = cross_check.mint_record(
                _summaries(root), TOOL_VERSIONS, klt=str(klt),
                author="one-revision (issue #728)",
            )

        meta, text = _read_record(record)
        cited = re.search(r"@ `([0-9a-f]+)`", _bullet(text, "Design provenance"))
        provenance = cited.group(1) if cited else ""
        check("one revision: HEAD advanced during the store",
              _head_revision(root) != before)
        check("one revision: the record id cites the pre-store revision",
              record.stem == f"{_tick(0):%Y%m%d-%H%M%S}-{before[:7]}", record.stem)
        check("one revision: the metadata cites the pre-store revision",
              meta["git_revision"] == before, repr(meta["git_revision"]))
        check("one revision: the Design provenance bullet cites the pre-store revision",
              provenance == before, provenance)
        check("one revision: the mint looked the revision up once",
              revision_lookup.call_count == 1,
              f"{revision_lookup.call_count} lookups")


def test_mint_refuses_a_head_without_a_commit() -> None:
    """`mint_record()` looks the revision up itself and refuses a `HEAD`
    that names no commit (issue #1895). This calls it directly, so no
    banner lookup is involved: the checkout has a commit, and `HEAD` is
    pointed at a branch with none before the mint -- the state a mint
    finds when `HEAD` moves there after the run has started. The lookup
    used to answer `unknown` and the mint went on to upload under an id
    ending in `-unknown`, which the record linter rejects. It must now
    raise before it claims an id or asks `klt` for anything."""
    with _store_checkout(LOGGING_STUB) as (root, klt):
        summaries = _summaries(root)
        subprocess.run(
            ["git", "-C", str(root), "symbolic-ref", "HEAD", "refs/heads/unborn"],
            check=True,
        )
        try:
            _mint(root, klt, summaries, now=_tick(0),
                  author="no-commit (issue #1895)")
        except cross_check.RecordRevisionError as exc:
            check("unborn HEAD at the mint: refused for its revision", True)
            check("unborn HEAD at the mint: the error names HEAD and the checkout",
                  "HEAD does not name a commit" in str(exc) and str(root) in str(exc),
                  str(exc))
        else:
            check("unborn HEAD at the mint: refused for its revision", False,
                  "the mint went ahead")
        calls = _calls(klt.parent / "calls.log")
        check("unborn HEAD at the mint: no klt call at all", not calls, repr(calls))
        check("unborn HEAD at the mint: no staging directory, so no id was claimed",
              not os.path.lexists(root / cross_check.ARTIFACT_STAGING_DIR))
        _check_no_mint("unborn HEAD at the mint:", root)


RECORD_LINTER = SCRIPT_DIR / "check_records.py"
RTL_REL = "rtl/modexp.v"
TESTBENCH_REL = "verification/cross_check_tb.py"
DUT_DRIVER_REL = "verification/_dut.py"


def _lint_records(root: Path, base: str) -> subprocess.CompletedProcess:
    """The real record linter over the checkout at `root`, with the flags CI
    passes. `$REPO_ROOT` is what points the shipped script at the fixture."""
    return subprocess.run(
        [
            sys.executable, str(RECORD_LINTER),
            "--base-ref", base, "--require-append-only",
        ],
        capture_output=True, text=True, cwd=root,
        env={**os.environ, "REPO_ROOT": str(root)},
    )


def _stale_inputs(lint_output: str) -> list[str]:
    """The input paths a linter run reported as stale, in output order."""
    marker = "provenance hash for `"
    return [
        line.split(marker, 1)[1].split("`", 1)[0]
        for line in lint_output.splitlines()
        if marker in line and " is stale" in line
    ]


def test_mint_pins_shared_dut_driver() -> None:
    """A minted record pins the shared DUT driver beside the RTL and the
    testbench (issue #696): `cross_check_tb.py` drives every vector's inputs
    and reads its result through `_dut.py`, so a record that leaves the
    helper out stays "valid" after the code that produced its observations
    has changed.

    The checkout under test carries its own copy of all three inputs, with
    stand-in bytes distinct from each other and from the real files (a mint
    hashes its inputs, it does not run them), so each recorded digest can
    only have come from that checkout's file at that path.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        _init_repo(root)
        git = ["git", "-C", str(root)]
        (root / "verification").mkdir()
        (root / TESTBENCH_REL).write_text("# stand-in testbench\n")
        helper = root / DUT_DRIVER_REL
        helper.write_text("# stand-in DUT driver\n")
        subprocess.run(git + [*FIXTURE_ADD, "verification"], check=True)
        subprocess.run(git + ["commit", "-qm", "testbench and its driver"], check=True)
        base = _head_revision(root)

        bin_dir = root / "stub-bin"
        klt = write_executable(bin_dir / "klt", STUB)
        summaries = _summaries(root)
        # This checkout's own testbench and driver, not the real ones.
        with _offline_checkout(root, _tick(0)), mock.patch.multiple(
            cross_check,
            TESTBENCH_SOURCE=root / TESTBENCH_REL,
            DUT_DRIVER_SOURCE=helper,
        ):
            record = cross_check.mint_record(
                summaries, TOOL_VERSIONS, klt=str(klt),
                author="driver (issue #696)",
            )

        meta, text = _read_record(record)
        inputs = meta["provenance"]["inputs"]
        recorded = {item["path"]: item["content_hash"] for item in inputs}
        check("DUT driver mint: the record's inputs name the shared DUT driver",
              DUT_DRIVER_REL in recorded, repr(sorted(recorded)))
        check("DUT driver mint: the recorded digest is the helper's on disk",
              recorded.get(DUT_DRIVER_REL) == expected_sha256(helper),
              repr(recorded.get(DUT_DRIVER_REL)))
        check(
            "DUT driver mint: the RTL and the testbench are still pinned, each to its own file",
            all(
                recorded.get(rel) == expected_sha256(root / rel)
                for rel in (RTL_REL, TESTBENCH_REL)
            ),
            repr(recorded),
        )
        check("DUT driver mint: no input is listed twice",
              len(recorded) == len(inputs),
              repr([item["path"] for item in inputs]))
        check("DUT driver mint: the record's Links name the helper",
              f"`{DUT_DRIVER_REL}`" in text)

        # Commit the evidence the way a mint PR does (record + manifest), then
        # lint against the pre-mint commit: the record is a pure addition.
        subprocess.run(git + [*FIXTURE_ADD, "verification", "manifests"], check=True)
        subprocess.run(git + ["commit", "-qm", "mint a record"], check=True)
        fresh = _lint_records(root, base)
        fresh_out = fresh.stdout + fresh.stderr
        check("DUT driver mint: the record linter passes straight after the mint",
              fresh.returncode == 0 and "PASS: all records valid" in fresh.stdout,
              fresh_out[-600:])
        check("DUT driver mint: nothing is stale straight after the mint",
              not _stale_inputs(fresh_out), repr(_stale_inputs(fresh_out)))

        # Only the helper's bytes change; the RTL, the testbench and the
        # record are untouched.
        before = {
            rel: (root / rel).read_bytes() for rel in (RTL_REL, TESTBENCH_REL)
        }
        record_bytes = record.read_bytes()
        helper.write_text("# stand-in DUT driver, edited after the mint\n")
        stale = _lint_records(root, base)
        stale_out = stale.stdout + stale.stderr
        check("DUT driver edit: the record linter fails", stale.returncode == 1,
              f"rc={stale.returncode}: {stale_out[-600:]}")
        check("DUT driver edit: the helper, and only the helper, is reported stale",
              _stale_inputs(stale_out) == [DUT_DRIVER_REL],
              repr(_stale_inputs(stale_out)) + " -- " + stale_out[-600:])
        check(
            "DUT driver edit: the diagnostic names the recorded and the current digest",
            f"recorded {recorded.get(DUT_DRIVER_REL)}, "
            f"current {expected_sha256(helper)}" in stale_out,
            stale_out[-600:],
        )
        check("DUT driver edit: the RTL, the testbench and the record are byte-identical",
              all((root / rel).read_bytes() == data for rel, data in before.items())
              and record.read_bytes() == record_bytes)


def test_cli_rejects_bad_record_args() -> None:
    """The real CLI, invoked as a subprocess, rejecting bad record arguments
    *before* it runs anything: an unknown `--supersedes` id, a repeated
    `--supersedes` id, a `--supersedes` without `--mint-record`, and a
    `--mint-record` without `--author` must each exit nonzero naming the rule,
    having invoked neither `klt` nor `iverilog` and having written no record
    or manifest. `klt artifact put` stores objects permanently, so this
    ordering is the whole point -- validation must not happen after a run.

    Each case gets its own throwaway repo, so a validation regression runs
    against that and never against the live evidence directories."""
    missing = "20991231-235959-0000000"
    mint = ["--mint-record", "--author", "x"]
    cases = (
        ("unknown --supersedes", [*mint, "--supersedes", missing],
         (f"FATAL: --supersedes '{missing}': no such record in verification/"
          f"records/{cross_check.EXPERIMENT_SLUG}/records (known: none)")),
        ("--mint-record without --author", ["--mint-record"],
         "--mint-record requires --author"),
        ("--supersedes without --mint-record", ["--supersedes", missing],
         "--author/--supersedes are only meaningful with --mint-record"),
        ("repeated --supersedes",
         [*mint, "--supersedes", missing, "--supersedes", missing],
         "FATAL: --supersedes given the same record id twice"),
    )
    with tempfile.TemporaryDirectory() as tmp:
        for i, (label, args, diagnostic) in enumerate(cases):
            proc, root, log = _fresh_repo_cli(Path(tmp), f"bad-args-{i}", args)
            check(f"{label} exits nonzero", proc.returncode != 0,
                  f"rc={proc.returncode}")
            check(f"{label} names the rule", diagnostic in proc.stderr,
                  proc.stderr[-300:])
            check(f"{label} invokes no tool", not log.exists(),
                  log.read_text() if log.exists() else "")
            _check_no_mint(label, root)


def test_cli_mints_repeated_supersedes() -> None:
    """`--supersedes` twice, end to end through the real CLI (issue #421):
    the argparse `append` wiring must reach `mint_record` as a two-element
    list, landing in the metadata as a list and naming both ids in the
    **Supersedes** bullet.

    The same run is the two-stub check of issue #673: the `klt` `$KLT`
    selects must be the one the mint stores through, not whichever `klt`
    `$PATH` offers first.

    Before it, the same two predecessors with the second id spelled
    `./<id>` (issue #1861): that names the record's file but is not its id,
    and the mint writes the argument into the record as given, so it must be
    refused like any unknown id -- before a tool runs, with both
    predecessors byte-identical and no record or manifest written."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        _init_repo(root)
        prior_a = "20260101-000000-aaa1111"
        prior_b = "20260101-000000-bbb2222"
        recs = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        recs.mkdir(parents=True)
        for rid in (prior_a, prior_b):
            (recs / f"{rid}.md").write_text(f"<!-- record-meta -->\n# {rid}\n")

        # The decoy: store-capable but with no simulation behind it, first
        # on `$PATH` ahead of the launcher's `klt` and `iverilog`. Capable on
        # purpose -- a mint that reached it would still "succeed", leaving a
        # record whose provenance names a klt that never stored its bytes.
        path_dir = root / "path-bin"
        path_log = path_dir / "calls.log"
        write_executable(path_dir / "klt", LOGGING_STUB)
        search_path = [str(path_dir), str(root / "stub-bin"), os.environ["PATH"]]
        env = {"PATH": os.pathsep.join(search_path)}
        mint = [
            "--mint-record", "--author", "cli-test (issue #421)",
            "--supersedes", prior_a, "--supersedes",
        ]

        # Issue #1861. Its own `TMPDIR`: `_launch_cli` creates the default
        # one, and the accepted run below launches against this same repo.
        inexact = f"./{prior_b}"
        before = {p.name: p.read_bytes() for p in recs.iterdir()}
        rejected_tmp = Path(tmp) / "rejected-tmp"
        rejected_tmp.mkdir()
        proc, selected_log = _launch_cli(
            root, [*mint, inexact], {**env, "TMPDIR": str(rejected_tmp)}
        )
        check("inexact --supersedes exits 1", proc.returncode == 1,
              f"rc={proc.returncode}")
        check("inexact --supersedes names the argument as an unknown id",
              f"FATAL: --supersedes {inexact!r}: no such record" in proc.stderr,
              proc.stderr[-300:])
        check("inexact --supersedes lists the known ids",
              f"(known: {prior_a}, {prior_b})" in proc.stderr, proc.stderr[-300:])
        logged = [*_calls(selected_log), *_calls(path_log)]
        check("inexact --supersedes invokes no tool", not logged, repr(logged))
        check("inexact --supersedes leaves records/ as it was: both "
              "predecessors byte-identical, no new record",
              {p.name: p.read_bytes() for p in recs.iterdir()} == before)
        check("inexact --supersedes writes no manifest", not _minted(root)[1])

        proc, selected_log = _launch_cli(root, [*mint, prior_b], env)
        out = proc.stdout + proc.stderr
        check("repeated --supersedes CLI run passes", proc.returncode == 0, out[-400:])
        check("repeated --supersedes CLI mints a record", "Minted record:" in out, out[-200:])

        records, manifests = _minted(root)
        minted = [p for p in records if p.stem not in (prior_a, prior_b)]
        check("exactly one new record file", len(minted) == 1,
              ", ".join(p.name for p in minted))
        if len(minted) == 1:
            meta, text = _read_record(minted[0])
            check(
                "minted meta supersedes is the two-id list",
                meta["supersedes"] == [prior_a, prior_b],
                repr(meta["supersedes"]),
            )
            check(
                "minted bullet names both ids",
                f"- **Supersedes**: {prior_a}, {prior_b}" in text,
            )
        check(
            "manifest written for the minted record",
            len(manifests) == 1,
        )

        # Issue #673: every klt call the CLI made went to the selected stub
        # -- the version probe, the WIDTH, the store's capability check and
        # the upload -- and none reached the decoy on `$PATH`.
        selected_calls = _calls(selected_log)
        path_calls = _calls(path_log)
        check("selected klt answers --version", ["--version"] in selected_calls,
              repr(selected_calls))
        check(
            "selected klt runs the functional-verification WIDTH",
            any(c[:1] == ["functional-verification"] for c in selected_calls),
            repr(selected_calls),
        )
        check("selected klt answers artifact put --help",
              ["artifact", "put", "--help"] in selected_calls, repr(selected_calls))
        check(
            "selected klt uploads the transcript",
            bool(_uploads(selected_calls)),
            repr(selected_calls),
        )
        check("$PATH klt is never invoked", not path_calls, repr(path_calls))


FRESH_REPO_WIDTH = 4


def _launch_cli(
    root: Path,
    args: list[str],
    extra_env: dict[str, str] | None = None,
    *,
    cases: int = 2,
    widths: list[int] | None = None,
) -> tuple[subprocess.CompletedProcess, Path]:
    """Run the real CLI (`widths` -- the one `FRESH_REPO_WIDTH` unless given -- at `cases` cases each, 2 unless given) against
    the initialized throwaway repo `root`, whose `klt` and `iverilog` are the
    call-logging stubs. Returns the completed process and the call log the
    two share, beside them.
    `extra_env` is laid over the child's environment, last, so a case's own
    `STUB_MODE` or `STUB_ROW_WIDTHS` reaches the stubs; without one they run
    on their defaults, since `main()` drops both from the inherited
    environment.

    The child's `TMPDIR` is `<root>-tmp`, beside the repo, unless `extra_env`
    replaces it: the runner keeps a red run's build root under it (issue
    #361), so it is a directory inside the owning test's own, deleted with the
    fixture rather than left behind in the caller's `TMPDIR` (issue #897).
    """
    klt_dir = root / "stub-bin"
    klt = write_executable(klt_dir / "klt", LOGGING_SIM_KLT_STUB)
    write_executable(klt_dir / "iverilog", LOGGING_IVERILOG_STUB)
    extra_env = extra_env or {}
    env = {
        **os.environ,
        "PATH": f"{klt_dir}{os.pathsep}{os.environ['PATH']}",
        "KLT": str(klt),
        "REPO_ROOT": str(root),
        "KLT_ARTIFACT_BROKER": "stub-broker",
        "CROSS_CHECK_NO_REEXEC": "1",
        **extra_env,
    }
    # Keyed on `extra_env`, not `env`: an ambient `TMPDIR` must be replaced.
    if "TMPDIR" not in extra_env:
        run_tmp = root.parent / f"{root.name}-tmp"
        run_tmp.mkdir()
        env["TMPDIR"] = str(run_tmp)
    proc = subprocess.run(
        [
            sys.executable, str(SCRIPT_DIR / "cross_check.py"),
            "--widths", *map(str, widths or [FRESH_REPO_WIDTH]),
            "--cases", str(cases), *args,
        ],
        capture_output=True, text=True, env=env, check=False,
    )
    return proc, klt_dir / "calls.log"


def _fresh_repo_cli(
    tmp: Path,
    name: str,
    args: list[str],
    extra_env: dict[str, str] | None = None,
    *,
    cases: int = 2,
    widths: list[int] | None = None,
) -> tuple[subprocess.CompletedProcess, Path, Path]:
    """`_launch_cli` against a fresh throwaway repo `tmp/name`. Returns the
    completed process, the repo root and the tools' call log.

    A fresh repo per call: a record id is second-resolution, so two mints
    into one repo inside the same second derive the same id and the second
    is refused (issue #677).
    """
    root = tmp / name
    _init_repo(root)
    proc, log = _launch_cli(root, args, extra_env, cases=cases, widths=widths)
    return proc, root, log


def _minted(root: Path) -> tuple[list[Path], list[Path]]:
    """The record and manifest files a run left under `root`."""
    records = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
    return (
        sorted(records.glob("*.md")),
        sorted((root / "manifests" / "artifacts").glob("*.manifest.json")),
    )


def _check_no_mint(label: str, root: Path) -> None:
    """Check that a run left neither a record nor a manifest under `root`."""
    records, manifests = _minted(root)
    check(f"{label} writes no record", not records,
          ", ".join(p.name for p in records))
    check(f"{label} writes no manifest", not manifests,
          ", ".join(p.name for p in manifests))


def test_seed_copies_are_isolated() -> None:
    """A commit and file changes in one case's copy leave the seed's and the
    next copy's `HEAD`, contents and status as the seed was built."""

    def state(root: Path) -> tuple[str, str, str]:
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain"],
            capture_output=True, text=True, check=True,
        ).stdout
        return _head_revision(root), (root / "rtl" / "modexp.v").read_text(), status

    with tempfile.TemporaryDirectory() as tmp:
        base = state(_seed)
        first = Path(tmp) / "first"
        _init_repo(first)
        (first / "rtl" / "modexp.v").write_text("// changed\n")
        subprocess.run(["git", "-C", str(first), "commit", "-qam", "change"], check=True)
        (first / "untracked").write_text("x\n")
        second = Path(tmp) / "second"
        _init_repo(second)

        check("a case's commit advances its own HEAD", _head_revision(first) != base[0])
        check("the seed is untouched by a case's commit and files", state(_seed) == base)
        check("the next copy starts from the seed", state(second) == base)


def test_cli_seed_rule() -> None:
    """A minted record always names `PINNED_BASE_SEED` as its base seed, so
    `--mint-record` must refuse any other `--seed` before a tool runs (issue
    #674): a record minted from a custom seed would describe a vector stream
    its own run configuration cannot reproduce. The same seed stays usable on
    an exploratory run, and the pinned seed mints whether it is defaulted or
    spelled out."""
    pinned = _repo_utils.PINNED_BASE_SEED
    custom = 7
    pinned_row = _repo_utils.width_seed(pinned, FRESH_REPO_WIDTH)
    custom_row = _repo_utils.width_seed(custom, FRESH_REPO_WIDTH)
    mint = ["--mint-record", "--author", "cli-test (issue #674)"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)

        proc, root, log = _fresh_repo_cli(tmp_p, "rejected", ["--seed", str(custom), *mint])
        calls = log.read_text() if log.exists() else ""
        check("custom --seed with --mint-record exits nonzero", proc.returncode != 0,
              f"rc={proc.returncode}")
        check(
            "custom --seed with --mint-record names the rule",
            all(s in proc.stderr for s in ("--seed", str(pinned), "exploratory")),
            proc.stderr[-300:],
        )
        check("custom --seed with --mint-record invokes no tool", not calls, calls)
        _check_no_mint("custom --seed with --mint-record", root)

        proc, root, log = _fresh_repo_cli(tmp_p, "exploratory", ["--seed", str(custom)])
        # Read whole: each entry opens with the seed, which `_calls()` drops.
        seeded = read_stub_calls(log, missing_ok=True)
        records, manifests = _minted(root)
        check("custom --seed exploratory run passes", proc.returncode == 0,
              (proc.stdout + proc.stderr)[-400:])
        check("custom --seed exploratory run reports the requested base seed",
              f"base seed: {custom}" in proc.stdout, proc.stdout[-400:])
        check("custom --seed exploratory run reports the derived WIDTH seed",
              f"(seed={custom_row})" in proc.stdout, proc.stdout[-400:])
        check(
            "custom --seed exploratory run hands the simulator the derived seed",
            any(
                call[:2] == [str(custom_row), "functional-verification"]
                for call in seeded
            ),
            repr(seeded),
        )
        check("custom --seed exploratory run mints nothing", not records and not manifests)

        for label, name, seed_args in (
            ("default seed", "mint-default", []),
            ("explicit pinned --seed", "mint-pinned", ["--seed", str(pinned)]),
        ):
            proc, root, _ = _fresh_repo_cli(tmp_p, name, [*seed_args, *mint])
            records, manifests = _minted(root)
            check(f"{label} with --mint-record passes", proc.returncode == 0,
                  (proc.stdout + proc.stderr)[-400:])
            check(f"{label} mints one record and one manifest",
                  len(records) == 1 and len(manifests) == 1,
                  f"{len(records)} record(s), {len(manifests)} manifest(s)")
            if len(records) == 1:
                text = records[0].read_text(encoding="utf-8")
                check(
                    f"{label}: record's base seed and result-row seed agree",
                    f"(base {pinned})" in text and f"(seed={pinned_row})" in text,
                    text[-600:],
                )


def test_cli_requires_the_observed_width() -> None:
    """A `WIDTH` is credited only when every transcript row reports it (issue
    #676). The testbench writes `len(dut.result)` -- the width the simulator
    actually elaborated -- into each row, so rows reporting another width
    mean the requested `WIDTH` was not what ran: a parameter override that
    stops reaching the simulator leaves the default width's rows under the
    requested width's name. Such a run must fail and mint nothing even
    though the tool verdict is a pass, every `got` equals its `want` and the
    row count is the requested one -- the stub varies nothing but the width
    its two rows report."""
    width, other = FRESH_REPO_WIDTH, 16
    mint = ["--mint-record", "--author", "cli-test (issue #676)"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)

        def run(name: str, row_widths: list[int]):
            # A red run keeps its build root for diagnosis: land it where the
            # test can inspect it and where it is deleted with the fixture.
            scratch = tmp_p / f"{name}-scratch"
            scratch.mkdir()
            proc, root, _ = _fresh_repo_cli(
                tmp_p, name, mint,
                extra_env={"STUB_ROW_WIDTHS": json.dumps(row_widths), "TMPDIR": str(scratch)},
            )
            return proc, proc.stdout + proc.stderr, _minted(root), scratch

        for label, name, row_widths, row, rows_at_other in (
            (f"rows reporting {width} and {other}", "mixed", [width, other], 2, 1),
            (f"rows all reporting {other}", "default-width", [other, other], 1, 2),
        ):
            proc, out, (records, manifests), scratch = run(name, row_widths)
            check(f"{label}: exits nonzero", proc.returncode != 0, f"rc={proc.returncode}")
            check(f"{label}: WIDTH={width} is reported FAIL",
                  f"WIDTH={width}: FAIL" in proc.stdout, out[-500:])
            check(f"{label}: nothing is reported as a pass",
                  f"WIDTH={width}: PASS" not in out and "RESULT: PASS" not in out
                  and "RESULT: FAIL" in proc.stdout, out[-500:])
            check(
                f"{label}: names the expected width, the reported value and the row",
                f"transcript row {row} reports width {other}, expected width {width} "
                f"({rows_at_other} of 2 rows report width {other})" in proc.stdout,
                out[-500:],
            )
            check(f"{label}: prints the offending row itself",
                  json.dumps({"got": row - 1, "want": row - 1, "width": other}, sort_keys=True)
                  in proc.stdout, out[-500:])
            check(f"{label}: mints no record",
                  not records and "Minted record:" not in out,
                  ", ".join(p.name for p in records))
            check(f"{label}: writes no manifest", not manifests,
                  ", ".join(p.name for p in manifests))
            check(f"{label}: keeps the offending transcript for diagnosis",
                  len(list(scratch.glob(f"modexp-cross-check-*/width-{width}.jsonl"))) == 1,
                  out[-300:])

        # Control: the same stub, verdict and row count with matching rows.
        label = f"rows all reporting {width}"
        proc, out, (records, manifests), _ = run("matching", [width, width])
        check(f"{label}: exits 0", proc.returncode == 0, out[-500:])
        check(f"{label}: WIDTH={width} is reported PASS",
              f"WIDTH={width}: PASS -- 2/2 match, 0 mismatches" in proc.stdout
              and "RESULT: PASS" in proc.stdout, out[-500:])
        check(f"{label}: mints one record and one manifest",
              len(records) == 1 and len(manifests) == 1,
              f"{len(records)} record(s), {len(manifests)} manifest(s)")


def test_cli_zero_cases_never_mint() -> None:
    """A record is evidence that the simulator compared the DUT against the
    reference at a `WIDTH` (issue #693). `--cases 0` compares nothing: klt
    still reports a passing test and the transcript still holds exactly the
    requested 0 rows, so only the shared transcript judge can refuse. With
    `--mint-record` the run must exit nonzero having printed no `PASS`,
    written no record or manifest, and uploaded nothing; `--cases 1` mints
    as usual."""
    mint = ["--mint-record", "--author", "cli-test (issue #693)"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)

        proc, root, log = _fresh_repo_cli(tmp_p, "zero-mint", mint, cases=0)
        calls = _calls(log)
        check("--cases 0 with --mint-record: the cross-check itself ran",
              any(c[:1] == ["functional-verification"] for c in calls), calls)
        check("--cases 0 with --mint-record exits nonzero", proc.returncode != 0,
              f"rc={proc.returncode}")
        check("--cases 0 with --mint-record prints no 'WIDTH=4: PASS'",
              f"WIDTH={FRESH_REPO_WIDTH}: PASS" not in proc.stdout, proc.stdout[-400:])
        check("--cases 0 with --mint-record prints no 'RESULT: PASS'",
              "RESULT: PASS" not in proc.stdout, proc.stdout[-200:])
        check("--cases 0 with --mint-record reports RESULT: FAIL",
              "RESULT: FAIL" in proc.stdout, proc.stdout[-200:])
        check("--cases 0 with --mint-record names the cause",
              "INCOMPLETE: no vectors observed" in proc.stdout, proc.stdout[-400:])
        check("--cases 0 with --mint-record: no traceback",
              "Traceback" not in proc.stderr, proc.stderr[-300:])
        _check_no_mint("--cases 0 with --mint-record", root)
        uploads = _uploads(calls)
        check("--cases 0 with --mint-record: zero uploads",
              not uploads, repr(uploads))
        check("--cases 0 with --mint-record: no staging left behind",
              not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))

        proc, root, _ = _fresh_repo_cli(tmp_p, "one-mint", mint, cases=1)
        records, manifests = _minted(root)
        check("--cases 1 with --mint-record passes", proc.returncode == 0,
              (proc.stdout + proc.stderr)[-400:])
        check("--cases 1 with --mint-record mints one record and one manifest",
              len(records) == 1 and len(manifests) == 1,
              f"{len(records)} record(s), {len(manifests)} manifest(s)")
        check("--cases 1 with --mint-record reports 1/1",
              f"WIDTH={FRESH_REPO_WIDTH}: PASS -- 1/1 match, 0 mismatches" in proc.stdout,
              proc.stdout[-400:])


def test_cli_reports_taken_record_id() -> None:
    """The real CLI on a taken record id (issue #677): a FATAL naming the
    collision and a nonzero exit, not a traceback; nothing uploaded; the
    holder's records untouched.

    The subprocess reads the wall clock, which this test cannot freeze, so
    it instead takes every id this revision can derive for the next few
    minutes: whichever second the mint lands in, its id is already in use.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        _init_repo(root)
        sha = _head_revision(root)[:7]
        recs = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        recs.mkdir(parents=True)
        t0 = datetime.datetime.now(datetime.timezone.utc)
        for offset in range(-5, 300):
            when = t0 + datetime.timedelta(seconds=offset)
            (recs / f"{when:%Y%m%d-%H%M%S}-{sha}.md").write_text(f"held {offset}\n")
        before = {p.name: p.read_bytes() for p in recs.iterdir()}

        proc, log = _launch_cli(
            root, ["--mint-record", "--author", "cli-test (issue #677)"]
        )
        calls = _calls(log)
        check("taken-id CLI run: the cross-check itself ran and passed",
              "RESULT: PASS" in proc.stdout
              and any(c[:1] == ["functional-verification"] for c in calls),
              proc.stdout[-300:])
        check("taken-id CLI run exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("taken-id CLI run: FATAL names the collision",
              "FATAL: no record minted -- record id " in proc.stderr
              and "already" in proc.stderr, proc.stderr[-400:])
        check("taken-id CLI run: no traceback", "Traceback" not in proc.stderr,
              proc.stderr[-400:])
        uploads = _uploads(calls)
        check("taken-id CLI run: zero uploads", not uploads, repr(uploads))
        check("taken-id CLI run: every held record is byte-identical",
              {p.name: p.read_bytes() for p in recs.iterdir()} == before)
        check("taken-id CLI run: no manifest written",
              not any((root / "manifests").rglob("*.manifest.json")))
        check("taken-id CLI run: no staging left behind",
              not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))
        # Every WIDTH passed, so the failed mint leaves no failing evidence
        # behind (issue #1868): the temp build root under `_launch_cli`'s
        # `TMPDIR` goes whole, and no empty keep list is printed for it.
        left = sorted(p.name for p in (root.parent / f"{root.name}-tmp").iterdir())
        check("taken-id CLI run: the temp build root is removed whole",
              not left, repr(left))
        check("taken-id CLI run: no kept-artifacts note",
              "artifacts kept" not in proc.stdout, proc.stdout[-300:])


def test_cli_mint_requires_a_head_commit() -> None:
    """The real CLI in a repository with no commit (issue #1895). A mint
    there used to exit 0 having uploaded a transcript and written a record
    and manifest whose id ended in `-unknown`, or in `-HEAD` when a file of
    that name sat in the root; the record linter rejects both ids. It must
    now report `FATAL: no record minted` naming HEAD and exit 1 with nothing
    asked of the artifact store, nothing staged and nothing written.

    The same repository without `--mint-record` is the control: a run that
    mints nothing needs no commit, so it still passes, and its banner says
    `unknown` -- with a file named `HEAD` too, where it used to say `HEAD`."""
    mint = ["--mint-record", "--author", "cli-test (issue #1895)"]
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        for label, slug, head_file in (
            ("no commit", "unborn", False),
            ("no commit, a file named HEAD", "unborn-head-file", True),
        ):
            control = tmp_p / f"{slug}-control"
            _init_unborn_repo(control, head_file=head_file)
            proc, _ = _launch_cli(control, [])
            check(f"{label}: without --mint-record the run passes",
                  proc.returncode == 0 and "RESULT: PASS" in proc.stdout,
                  (proc.stdout + proc.stderr)[-400:])
            check(f"{label}: without --mint-record the banner says `unknown`",
                  "git revision: unknown\n" in proc.stdout, proc.stdout[:200])
            _check_no_mint(f"{label}: without --mint-record", control)

            root = tmp_p / f"{slug}-mint"
            _init_unborn_repo(root, head_file=head_file)
            proc, log = _launch_cli(root, mint)
            calls = _calls(log)
            check(f"{label}: the cross-check itself ran and passed",
                  "RESULT: PASS" in proc.stdout
                  and any(c[:1] == ["functional-verification"] for c in calls),
                  (proc.stdout + proc.stderr)[-400:])
            check(f"{label}: the mint exits 1", proc.returncode == 1,
                  f"rc={proc.returncode}")
            check(f"{label}: FATAL names HEAD as the reason no record was minted",
                  "FATAL: no record minted -- HEAD does not name a commit"
                  in proc.stderr, proc.stderr[-400:])
            check(f"{label}: no traceback", "Traceback" not in proc.stderr,
                  proc.stderr[-400:])
            artifact_calls = [c for c in calls if c[:1] == ["artifact"]]
            check(f"{label}: no artifact call, not even the capability probe",
                  not artifact_calls, repr(artifact_calls))
            check(f"{label}: no staging directory, so no id was claimed",
                  not os.path.lexists(root / cross_check.ARTIFACT_STAGING_DIR))
            _check_no_mint(f"{label}:", root)


def test_cli_rejects_repeated_widths() -> None:
    """A WIDTH's seed and transcript path both derive from the width alone,
    so a repeated `--widths` value is the same run twice: the TOTAL counts
    one transcript twice and a mint lists it under one name twice (issue
    #705). Both modes must refuse the repeat before any tool runs; distinct
    widths still run once each, each under its own two-row transcript, and
    the mint's manifest lists each transcript's own bytes once, under the
    minted record's id (issue #1866), while the record's Links print each
    transcript's full object name in the order the WIDTHs ran (issue
    #1903). The distinct run asks for the wider WIDTH first, so that Links
    sorted by file name rather than run order fail; the manifest's entries
    may come in any order."""
    dup, distinct = 4, 6
    order = [distinct, dup]
    expected = [f"width-{w}.jsonl" for w in order]
    modes = (
        ("report-only", []),
        ("mint", ["--mint-record", "--author", "cli-test (issue #705)"]),
    )
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)

        for label, extra in modes:
            proc, root, log = _fresh_repo_cli(
                tmp_p, f"repeated-{label}", extra, widths=[dup, dup]
            )
            calls = log.read_text() if log.exists() else ""
            check(f"repeated --widths ({label}) exits nonzero", proc.returncode != 0,
                  f"rc={proc.returncode}")
            check(f"repeated --widths ({label}) names the WIDTH",
                  f"--widths given the same WIDTH twice: {dup}" in proc.stderr,
                  proc.stderr[-300:])
            check(f"repeated --widths ({label}) invokes no tool", not calls, calls)
            _check_no_mint(f"repeated --widths ({label})", root)

        for label, extra in modes:
            build = tmp_p / f"distinct-{label}-build"
            proc, root, log = _fresh_repo_cli(
                tmp_p, f"distinct-{label}",
                ["--transcript-dir", str(build), *extra],
                widths=order,
            )
            out = proc.stdout + proc.stderr
            calls = _calls(log)
            transcripts = sorted(build.glob("width-*.jsonl")) if build.exists() else []
            rows = {t.name: len(t.read_text().splitlines()) for t in transcripts}
            check(f"distinct --widths ({label}) passes", proc.returncode == 0, out[-400:])
            check(f"distinct --widths ({label}) reports four matches",
                  "TOTAL: 4/4 match" in proc.stdout, proc.stdout[-300:])
            check(f"distinct --widths ({label}) runs each WIDTH once",
                  sum(c[:1] == ["functional-verification"] for c in calls) == 2,
                  repr(calls))
            check(f"distinct --widths ({label}) writes two separately named transcripts",
                  len(transcripts) == len(expected)
                  and sorted(t.name for t in transcripts) == sorted(expected), repr(rows))
            check(f"distinct --widths ({label}) writes a two-row transcript per WIDTH",
                  len(transcripts) == 2 and set(rows.values()) == {2}, repr(rows))
            if extra:
                records, manifests = _minted(root)
                once = len(records) == 1 and len(manifests) == 1
                check(f"distinct --widths ({label}) mints one record and one manifest",
                      once, f"{len(records)} record(s), {len(manifests)} manifest(s)")
                # Each entry's full object name and digest, in lists so that
                # a repeated entry still counts, and never an empty list
                # against an empty one. The stub stores a bare hex digest;
                # `expected_sha256()` hashes the transcript the run left in
                # `build`, independently of what the mint staged. `wanted`
                # stays in request order, which is the run order.
                listed = sorted(
                    (e["name"], "sha256:" + e["sha256"])
                    for e in json.loads(manifests[0].read_text())["entries"]
                ) if once else []
                on_disk = {t.name: t for t in transcripts}
                wanted = [
                    (f"width-cross-check/{records[0].stem}/{name}", expected_sha256(on_disk[name]))
                    for name in expected if name in on_disk
                ] if once else []
                check(f"distinct --widths ({label}): manifest lists each transcript once, under its own name",
                      len(listed) == len(expected) and listed == sorted(wanted),
                      f"listed {listed}, wanted {wanted}")
                # Names only: a row whose size or digest text is off is still
                # a printed link, and must count here.
                linked = re.findall(
                    r"^    - `([^`]+)`: ", _bullet(records[0].read_text(), "Links"), re.M
                ) if once else []
                check(f"distinct --widths ({label}): the record links each transcript once, in run order, under the minted record's id",
                      len(linked) == len(expected) and linked == [name for name, _ in wanted],
                      f"linked {linked}, wanted {[name for name, _ in wanted]}")


def test_cli_refuses_a_rejected_manifest() -> None:
    """The mint writer runs the repository's manifest check before the
    manifest reaches the checkout (issue #755). Before it did, a manifest
    the `klt` stub wrote at `schema_version` 2 or leaking an `https://`
    location minted an append-only record beside a manifest `npm run lint`
    then rejected, and one without an entry's `size` died on a `KeyError`
    after the manifest had already been copied into the checkout. Each must
    now be reported like every other store failure, and a manifest the check
    accepts must still mint and pass the real checker.

    An entry whose `sha256` ends in a line feed is refused the same way
    (issue #1874): the check used to accept it, and the mint copied the line
    feed into the record's links.

    So is a manifest that is not UTF-8 (issue #1871): the writer decoded it
    ahead of the check, so the mint died on a `UnicodeDecodeError` traceback
    instead of reporting a store failure."""
    mint = ["--mint-record", "--author", "cli-test (issue #755)"]
    cases = {
        mode: REJECTED[mode]
        for mode in ("notutf8", "schema2", "nosize", "shalf", "brokerurl")
    }
    # Every path these runs hand to `klt` sits under a directory whose name
    # contains `--help`, so the upload checks below also show that a path
    # cannot make an upload look like the capability probe (issue #1846).
    with tempfile.TemporaryDirectory(prefix="mint--help-") as tmp:
        tmp_p = Path(tmp)

        for mode, finding in cases.items():
            proc, root, log = _fresh_repo_cli(
                tmp_p, f"rejected-{mode}", mint, extra_env={"STUB_MODE": mode}
            )
            out = proc.stdout + proc.stderr
            calls = _calls(log)
            check(f"{mode} manifest: the cross-check itself ran and passed",
                  "RESULT: PASS" in proc.stdout
                  and any(c[:1] == ["functional-verification"] for c in calls),
                  out[-400:])
            check(f"{mode} manifest: exits 1", proc.returncode == 1,
                  f"rc={proc.returncode}")
            check(f"{mode} manifest: FATAL reports no record minted",
                  "FATAL: no record minted -- " in proc.stderr, proc.stderr[-400:])
            check(f"{mode} manifest: the FATAL names the checker's finding",
                  finding in proc.stderr, proc.stderr[-400:])
            check(f"{mode} manifest: no traceback", "Traceback" not in proc.stderr,
                  proc.stderr[-400:])
            check(f"{mode} manifest: the transcript was uploaded before the check",
                  len(_uploads(calls)) == 1, repr(calls))
            _check_no_mint(f"{mode} manifest:", root)
            check(f"{mode} manifest: no staging left behind",
                  not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))

        proc, root, _ = _fresh_repo_cli(tmp_p, "accepted", mint)
        records, manifests = _minted(root)
        check("accepted manifest: passes and mints one record and one manifest",
              proc.returncode == 0 and len(records) == 1 and len(manifests) == 1,
              (proc.stdout + proc.stderr)[-400:])
        # The real CLI with nothing patched (issue #696): the helper it pins is
        # the real one, the file beside the testbench it hands to the simulator.
        if len(records) == 1:
            meta, _ = _read_record(records[0])
            cli_recorded = {
                item["path"]: item["content_hash"]
                for item in meta["provenance"]["inputs"]
            }
            check(
                "DUT driver CLI mint: the recorded digest is the real helper's on disk",
                cli_recorded.get(DUT_DRIVER_REL)
                == expected_sha256(SCRIPT_DIR / "_dut.py"),
                repr(cli_recorded),
            )
        verified = run_checker(root)
        check("accepted manifest: the real checker passes over the mint",
              verified.returncode == 0 and "check_artifact_manifests: OK" in verified.stdout,
              (verified.stdout + verified.stderr)[-400:])


def test_cli_refuses_a_reused_transcript_name() -> None:
    """The store must return an entry under every transcript name the mint
    asked it to store (issue #1857). Before the writer compared the names, a
    `klt` that answered the second WIDTH's upload under the first WIDTH's
    name minted a record linking `width-4.jsonl` twice and `width-6.jsonl`
    never, beside a manifest the repository's check accepts: the count of
    entries matched the count of names. That reply must now be reported like
    every other store failure. The record a mint writes when the names come
    back as asked is checked by `test_cli_rejects_repeated_widths` (issue
    #1903)."""
    mint = ["--mint-record", "--author", "cli-test (issue #1857)"]
    widths = [4, 6]
    expected = [f"width-{w}.jsonl" for w in widths]
    # The manifest path each upload names ahead of its `--name` sits under a
    # directory whose own name contains ` --name `, so the names read back
    # below are the option's values and not a piece of that path (issue
    # #1891).
    with tempfile.TemporaryDirectory(prefix="mint --name trap-") as tmp:
        tmp_p = Path(tmp)

        proc, root, log = _fresh_repo_cli(
            tmp_p, "reused-name", mint, extra_env={"STUB_MODE": "reusename"},
            widths=widths,
        )
        out = proc.stdout + proc.stderr
        calls = _calls(log)
        asked = [
            c[c.index("--name") + 1].rsplit("/", 1)[-1] for c in _uploads(calls)
        ]
        check("reused name: the cross-check itself ran and passed",
              "RESULT: PASS" in proc.stdout
              and sum(c[:1] == ["functional-verification"] for c in calls) == 2,
              out[-400:])
        check("reused name: each transcript was uploaded under its own name",
              asked == expected, repr(calls))
        check("reused name: exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("reused name: FATAL reports the missing entry",
              "FATAL: no record minted -- manifest is missing entries for stored files"
              in proc.stderr, proc.stderr[-400:])
        check("reused name: no traceback", "Traceback" not in proc.stderr,
              proc.stderr[-400:])
        _check_no_mint("reused name:", root)
        check("reused name: no staging left behind",
              not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))


def _own_tests() -> list:
    """This module's `test_*` functions, in definition order. Being defined
    here is what makes a function a case: no list names them. A `test_*`
    name imported from another module is not one of this module's cases and
    is left out."""
    return [
        obj for name, obj in globals().items()
        if name.startswith("test_")
        and inspect.isfunction(obj)
        and obj.__module__ == __name__
    ]


def main() -> int:
    global _seed
    # The stubs' two settings are dropped for the whole run and the caller's
    # environment is restored on exit (issue #1845): an inherited `STUB_MODE`
    # or `STUB_ROW_WIDTHS` would otherwise steer the store and simulator
    # stubs of both mint paths, the in-process one included, whose fixture
    # runs the simulator before any per-case patch is in place. Each stub
    # then falls back to its own default, and a case that wants another
    # value passes it through `extra_env`.
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ):
        os.environ.pop("STUB_MODE", None)
        os.environ.pop("STUB_ROW_WIDTHS", None)
        _seed = Path(tmp) / "seed"
        _build_seed(_seed)
        for test in _own_tests():
            test()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
