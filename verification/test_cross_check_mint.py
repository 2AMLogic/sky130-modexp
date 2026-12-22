#!/usr/bin/env python3
"""Self-test for `cross_check.py`'s record minting (`--supersedes`/`--author`).

1. `mint_record()` driven directly against a throwaway git repo and the same
   stubbed `klt artifact put` `test_artifact_store.py` uses, so no real
   simulation runs and nothing is stored in the fleet artifact store. Asserts
   `supersedes` reaches both the `record-meta` JSON and the **Supersedes**
   prose bullet, that `--author` text replaces the previously hardcoded
   author line, and that omitting `supersedes` still yields `null` / `none`.
   The same fixture's record is also checked for its **Statistical
   convention** bullet (issue #678): it must give the case count and
   describe the vectors as draws with replacement from the fixed-seed
   generator -- the testbench draws each case anew, so a triple can recur
   within one run -- and must not claim "no repetition".

2. The real CLI, invoked as a subprocess, rejecting bad record arguments
   *before* it runs anything: an unknown `--supersedes` id, a repeated
   `--supersedes` id, and a `--mint-record` without `--author` must exit
   nonzero having invoked no `klt` (a recording stub is first on `$PATH`)
   and having written no record or manifest. `klt artifact put` stores
   objects permanently, so this ordering is the whole point -- validation
   must not happen after a run.

3. The same CLI carrying a *repeated* `--supersedes` (two valid ids) all
   the way to a minted record (issue #421): a `klt` stub that simulates a
   passing `functional-verification` WIDTH and stores artifacts lets the
   subprocess run to completion against a throwaway repo, proving the
   argparse append wiring end to end -- the minted metadata is a two-id
   list and the bullet names both.

4. The same CLI's seed rule (issue #674): `--mint-record` with a `--seed`
   other than the pinned base seed exits nonzero having invoked no tool and
   written no record or manifest, because the record would name a base seed
   its vectors were not drawn from. The same seed still runs (and reaches
   the simulator) without `--mint-record`, and the pinned seed mints whether
   defaulted or passed explicitly.

5. Record-id collisions (issue #677). The id is `<UTC second>-<short sha>`,
   so two mints at one revision in one second derive the same id. With the
   fixture's clock frozen: a second mint on a taken id must fail having
   uploaded nothing and leave the first record and manifest byte-identical;
   overlapping writers must resolve to exactly one winner; and one second
   later a mint gets its own id and can supersede the first. The real CLI
   must report the collision as a FATAL, not a traceback.

6. A zero-case run never mints (issue #693). `--cases 0` with
   `--mint-record` passes in klt's own verdict and leaves a transcript that
   is "complete" at 0 of 0, yet the CLI must exit nonzero, print no `PASS`,
   leave no record and no manifest, and upload nothing. `--cases 1` still
   mints one record and one manifest: the floor is one observed vector.

7. The same CLI's observed-width rule (issue #676): the testbench writes the
   width the simulator elaborated into every transcript row, so a `WIDTH=4`
   run whose rows report 4 and 16 -- or 16 throughout, what a parameter
   override that never reached the simulator leaves behind -- must exit
   nonzero naming the expected width, the reported value and the offending
   row, and mint no record or manifest, although the tool verdict is a pass
   and the row count matches. Two rows reporting 4 still pass and mint.

8. The same CLI's `--widths` uniqueness rule (issue #705). A WIDTH's seed and
   transcript path both derive from the width alone, so a repeated `--widths`
   value is the same run twice: counted twice in the TOTAL and listed twice
   under one name by a mint. With widths `4 4`, both a report-only and a mint
   run exit nonzero naming the WIDTH, having invoked no tool and written no
   record or manifest. With widths `4 6` both run once per WIDTH and report
   four matches from two separately named two-row transcripts.

9. The repeated-`--supersedes` CLI run of item 3 stores through the
   *selected* `klt` (issue #673):
   `$KLT` names one stub while a second, equally store-capable stub sits
   first on `$PATH`, and each keeps its own call log. The capability check
   and the upload must land in the selected stub's log and the `$PATH`
   stub's log must stay empty. Before the fix the writer ran the bare `klt`
   name, so the mint reached whichever installation `$PATH` offered.

10. One revision per record (issue #728). The mint claims its id, then
    stages and uploads the transcripts, then writes the metadata and the
    **Design provenance** bullet, so a HEAD that advanced during the store
    left a record whose parts named different revisions. With HEAD advancing
    by one empty commit as soon as the stub upload returns, the id, the
    metadata and the bullet must all cite the pre-store revision, from one
    lookup.

11. The shared DUT driver in the record's provenance (issue #696). The
    testbench drives every vector's inputs and reads its result through
    `verification/_dut.py`, so a minted record must pin that file beside the
    RTL and the testbench. In a throwaway checkout holding its own copy of
    all three: the recorded digest must be the helper's on disk, the real
    `check_records.py` must pass straight after the mint, and after only the
    helper's bytes change it must fail naming the helper -- and nothing
    else -- as stale.

12. A manifest the repository's check rejects (issue #755). The mint writer
    runs `check_artifact_manifests.check_manifest` before the manifest
    reaches the checkout, so the real CLI must report a manifest the `klt`
    stub wrote at `schema_version` 2, without an entry's `size`, or leaking
    an `https://` location the way it reports every other store failure:
    `FATAL: no record minted` naming the checker's finding, a nonzero exit,
    no traceback, and no record or manifest -- although the cross-check
    itself passed and the transcript was uploaded. A manifest the check
    accepts still mints, and the real checker passes over that mint.

Usage: python3 verification/test_cross_check_mint.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import ast
import contextlib
import datetime
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _repo_utils  # noqa: E402
import cross_check  # noqa: E402
from test_artifact_store import REJECTED, STUB  # noqa: E402

# A `klt` that appends its argv to $KLT_CALL_LOG and nothing else: used to
# prove the CLI's argument validation runs before any store call.
RECORDING_STUB = """#!/usr/bin/env python3
import os, sys
open(os.environ["KLT_CALL_LOG"], "a").write(" ".join(sys.argv[1:]) + "\\n")
sys.exit(0)
"""

# A `klt` that *simulates*: a passing `functional-verification` (writes
# exactly $CROSS_CHECK_CASES matching vectors to $CROSS_CHECK_TRANSCRIPT and
# prints a pass envelope) plus a version answer, so the real CLI can run to
# completion -- and to `--mint-record` -- against a throwaway repo without a
# simulator (issue #421). The simulated commands are spliced into the plain
# STUB ahead of its `artifact put` handling: one fake store command for both
# mint paths. Each row reports the WIDTH the request asked for, as an honest
# elaboration does; $STUB_ROW_WIDTHS (a JSON list, one entry per row) makes
# the rows report something else (issue #676).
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
_SHEBANG, _IMPORTS, _ARTIFACT_PUT = STUB.split("\n", 2)
SIM_KLT_STUB = f"{_SHEBANG}\n{_IMPORTS}\n{SIMULATED_COMMANDS}\n{_ARTIFACT_PUT}"

# Minimal `iverilog` stub for the offline CLI test: `cross_check.py` checks
# `shutil.which("iverilog")` and calls `iverilog -V` before running `klt`,
# and the `evidence records` CI runner does not install Icarus.
IVERILOG_STUB = """#!/usr/bin/env python3
print("Icarus Verilog version 0.0-stub")
"""

# Call-logging variants of the tool stubs: each appends its argv and the
# `$CROSS_CHECK_SEED` it was handed to $KLT_CALL_LOG before doing anything
# else. For the seed-rule test (issue #674) one log answers both "did a
# rejected run invoke any tool at all?" and "which seed reached the
# simulator?"; for the record-id collision tests (issue #677) it counts the
# uploads a mint made. `LOGGING_STUB` is the plain store-only `STUB`, logged.
_LOG_CALL = (
    'open(os.environ["KLT_CALL_LOG"], "a").write(" ".join(sys.argv[1:])'
    ' + " seed=" + os.environ.get("CROSS_CHECK_SEED", "-") + "\\n")'
)
LOGGING_SIM_KLT_STUB = (
    f"{_SHEBANG}\n{_IMPORTS}\n{_LOG_CALL}\n{SIMULATED_COMMANDS}\n{_ARTIFACT_PUT}"
)
LOGGING_IVERILOG_STUB = (
    f"{_SHEBANG}\nimport os, sys\n{_LOG_CALL}\n"
    'print("Icarus Verilog version 0.0-stub")\n'
)
LOGGING_STUB = f"{_SHEBANG}\n{_IMPORTS}\n{_LOG_CALL}\n{_ARTIFACT_PUT}"

TOOL_VERSIONS = {"klt": "0.0-stub", "cocotb": "2.0.1", "iverilog": "stub"}

# Cases per WIDTH the offline mint fixture reports; the minted record's
# **Statistical convention** bullet must state this count.
FIXTURE_CASES = 500

# The offline mint fixture's frozen clock. `mint_record()` derives the record
# id from the UTC second, so every fixture mint names the second it runs in
# (`_tick(n)`) rather than taking whatever the wall clock says: two mints
# share an id exactly when the test gives them the same tick.
CLOCK = datetime.datetime(2026, 1, 2, 3, 4, 5, tzinfo=datetime.timezone.utc)


def _tick(seconds: int) -> datetime.datetime:
    return CLOCK + datetime.timedelta(seconds=seconds)

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def _write_exec(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _with_call_log(stub: str, log: Path) -> str:
    """A STUB-derived script with a call log spliced in behind its imports:
    every invocation appends its argv to `log`. The log path is baked into
    the text rather than read from the environment (as `LOGGING_STUB` does)
    so two stubs in one run -- the selected `klt` and a decoy on `$PATH` --
    each keep their own record (issue #673)."""
    shebang, imports, rest = stub.split("\n", 2)
    line = f'open({str(log)!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")'
    return f"{shebang}\n{imports}\n{line}\n{rest}"


def _init_repo(root: Path) -> None:
    git = ["git", "-C", str(root)]
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    subprocess.run(git + ["config", "user.email", "t@example.invalid"], check=True)
    subprocess.run(git + ["config", "user.name", "test"], check=True)
    (root / "rtl").mkdir()
    (root / "rtl" / "modexp.v").write_text("// stub design\n")
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-qm", "base"], check=True)


def _run_width_keys() -> set[str]:
    """Keys `run_width()` returns, extracted statically from `cross_check.py`
    so the check costs no simulation run."""
    tree = ast.parse((SCRIPT_DIR / "cross_check.py").read_text(encoding="utf-8"))
    keys: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "run_width":
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return) and isinstance(sub.value, ast.Dict):
                    keys |= {k.value for k in sub.value.keys if isinstance(k, ast.Constant)}
    if not keys:
        raise AssertionError("no returned dict literal found in run_width()")
    return keys


def _summaries(root: Path) -> list[dict]:
    """Two passing `run_width()` summaries with transcripts under `root`."""
    transcripts = root / "transcripts"
    transcripts.mkdir(exist_ok=True)
    summaries = []
    for width in (4, 16):
        t = transcripts / f"width-{width}.jsonl"
        t.write_text(json.dumps({"width": width, "got": 1, "want": 1}) + "\n")
        summaries.append(
            {"width": width, "cases": FIXTURE_CASES, "seed": 1, "mismatches": 0,
             "observed": 500, "transcript_error": None, "width_error": None,
             "klt_pass": True, "klt_status": "pass", "transcript_path": t,
             "klt_run_dir": t.parent / f"klt-width{width}",
             "klt_failing_tests": [], "klt_stderr_tail": ""}
        )
    missing = _run_width_keys() - set(summaries[0])
    check("mint fixture keys cover run_width() keys", not missing,
          f"fixture is missing {sorted(missing)}")
    return summaries


@contextlib.contextmanager
def _offline_checkout(root: Path, klt: Path, now: datetime.datetime):
    """Point the module's repo-root globals at `root`, log `klt`'s calls to
    `calls.log` beside it and freeze the mint clock at `now`; restore the
    real ones on exit. Callers hand `klt` to `mint_record()` explicitly."""
    saved_globals = (
        cross_check.REPO_ROOT,
        cross_check.RTL_SOURCE,
        cross_check.TESTBENCH_SOURCE,
        cross_check.DUT_DRIVER_SOURCE,
        cross_check._utc_now,
        _repo_utils.REPO_ROOT,
    )
    saved_env = {
        k: os.environ.get(k) for k in ("KLT_ARTIFACT_BROKER", "KLT_CALL_LOG")
    }
    try:
        cross_check.REPO_ROOT = root
        cross_check.RTL_SOURCE = root / "rtl" / "modexp.v"
        cross_check.TESTBENCH_SOURCE = SCRIPT_DIR / "cross_check_tb.py"
        cross_check.DUT_DRIVER_SOURCE = SCRIPT_DIR / "_dut.py"
        cross_check._utc_now = lambda: now
        _repo_utils.REPO_ROOT = root
        os.environ["KLT_ARTIFACT_BROKER"] = "stub-broker"
        os.environ["KLT_CALL_LOG"] = str(klt.parent / "calls.log")
        yield
    finally:
        (
            cross_check.REPO_ROOT,
            cross_check.RTL_SOURCE,
            cross_check.TESTBENCH_SOURCE,
            cross_check.DUT_DRIVER_SOURCE,
            cross_check._utc_now,
            _repo_utils.REPO_ROOT,
        ) = saved_globals
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _mint(root: Path, klt: Path, *, now: datetime.datetime, **kwargs) -> Path:
    """Run `mint_record` against the throwaway checkout at `root`, with the
    clock frozen at `now`."""
    summaries = _summaries(root)
    with _offline_checkout(root, klt, now):
        return cross_check.mint_record(
            summaries, TOOL_VERSIONS, klt=str(klt), **kwargs
        )


def _calls(log: Path) -> list[str]:
    """Every `klt` invocation a logging stub recorded, one argv per entry."""
    return log.read_text().splitlines() if log.exists() else []


def _uploads(calls: list[str]) -> list[str]:
    """The `klt artifact put` calls that store a file (`store_files()`'s
    `artifact put --help` capability probe uploads nothing)."""
    return [c for c in calls if c.startswith("artifact put ") and "--help" not in c]


def _head_revision(root: Path) -> str:
    return subprocess.run(
        ["git", "-C", str(root), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()


def _short_sha(root: Path) -> str:
    return _head_revision(root)[:7]


def _meta(record: Path) -> dict:
    text = record.read_text(encoding="utf-8")
    block = text.split("<!-- record-meta", 1)[1].split("-->", 1)[0]
    return json.loads(block)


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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", STUB)

        record = _mint(root, klt, now=_tick(0), author="convention-test (issue #678)")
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", STUB)

        record = _mint(root, klt, now=_tick(0), author="test-author (issue #315)")
        meta = _meta(record)
        text = record.read_text(encoding="utf-8")
        check("plain mint: supersedes is null in metadata", meta["supersedes"] is None,
              repr(meta["supersedes"]))
        check("plain mint: Supersedes bullet is 'none'", "- **Supersedes**: none" in text)
        check("plain mint: --author text is the author line",
              "test-author (issue #315)" in text)
        check("plain mint: hardcoded author line is gone",
              "loom-builder (issue #5)" not in text)
        check("plain mint: manifest written",
              len(list((root / "manifests" / "artifacts").glob("*.manifest.json"))) == 1)

        # The record just minted is a valid --supersedes target for the next.
        prior_id = meta["record_id"]
        prior_bytes = record.read_bytes()
        superseding = _mint(
            root, klt, now=_tick(1), author="other (issue #315)", supersedes=prior_id
        )
        meta2 = _meta(superseding)
        text2 = superseding.read_text(encoding="utf-8")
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
            root, klt, now=_tick(2), author="third (issue #336)",
            supersedes=[prior_id, id2],
        )
        meta3 = _meta(multi)
        text3 = multi.read_text(encoding="utf-8")
        check("multi-supersede mint: metadata carries a list",
              meta3["supersedes"] == [prior_id, id2], repr(meta3["supersedes"]))
        check("multi-supersede mint: bullet lists both ids",
              f"- **Supersedes**: {prior_id}, {id2}" in text3)
        single = _meta(_mint(
            root, klt, now=_tick(3), author="fourth (issue #336)", supersedes=[prior_id]
        ))
        check("one-element list mints the legacy scalar",
              single["supersedes"] == prior_id, repr(single["supersedes"]))

        # resolve_supersedes is what main() calls; exercise both answers.
        saved = (cross_check.REPO_ROOT, _repo_utils.REPO_ROOT)
        try:
            cross_check.REPO_ROOT = root
            _repo_utils.REPO_ROOT = root
            ok = cross_check.resolve_supersedes(prior_id) == record
            check("resolve_supersedes returns the record path", ok)
            try:
                cross_check.resolve_supersedes("20991231-235959-0000000")
            except ValueError:
                check("resolve_supersedes rejects an unknown id", True)
            else:
                check("resolve_supersedes rejects an unknown id", False)
        finally:
            cross_check.REPO_ROOT, _repo_utils.REPO_ROOT = saved


def _refused(label: str, root: Path, klt: Path, **mint_kwargs) -> None:
    """A mint on a taken id must raise `RecordIdCollisionError` naming the
    id, having asked `klt` for nothing -- no upload, not even the probe."""
    log = klt.parent / "calls.log"
    calls_before = _calls(log)
    rid = f"{mint_kwargs['now']:%Y%m%d-%H%M%S}-{_short_sha(root)}"
    try:
        _mint(root, klt, **mint_kwargs)
    except cross_check.RecordIdCollisionError as exc:
        check(f"{label}: refused as a record-id collision", True)
        check(f"{label}: the error names the id", rid in str(exc), str(exc))
    else:
        check(f"{label}: refused as a record-id collision", False,
              "the mint went ahead")
    check(f"{label}: zero uploads, no klt call at all", _calls(log) == calls_before,
          repr(_calls(log)[len(calls_before):]))


def test_mint_refuses_taken_record_id() -> None:
    """Two mints at one revision in one UTC second derive the same record id
    (issue #677). The second must fail before staging or uploading anything
    and leave the first's record and manifest exactly as they were; a mint
    one second later gets its own id."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", LOGGING_STUB)
        log = bin_dir / "calls.log"
        sha = _short_sha(root)
        records = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        manifests = root / "manifests" / "artifacts"
        staging = root / cross_check.ARTIFACT_STAGING_DIR

        first = _mint(root, klt, now=_tick(0), author="first (issue #677)")
        first_id = first.stem
        check("record id keeps the <YYYYMMDD>-<HHMMSS>-<short-sha> format",
              first_id == f"20260102-030405-{sha}", first_id)
        manifest = manifests / f"{cross_check.EXPERIMENT_SLUG}-{first_id}.manifest.json"
        check("first mint: one upload per transcript", len(_uploads(_calls(log))) == 2,
              repr(_calls(log)))
        record_bytes, manifest_bytes = first.read_bytes(), manifest.read_bytes()

        # Same second, same revision: the id is taken by a record + manifest.
        _refused("same-second mint", root, klt, now=_tick(0),
                 author="second (issue #677)", supersedes=first_id)
        check("same-second mint: first record is byte-identical",
              first.read_bytes() == record_bytes)
        check("same-second mint: first manifest is byte-identical",
              manifest.read_bytes() == manifest_bytes)
        check("same-second mint: still one record and one manifest",
              len(list(records.glob("*.md"))) == 1
              and len(list(manifests.glob("*.manifest.json"))) == 1)
        check("same-second mint: no staging left behind",
              not (staging / first_id).exists())

        # A manifest alone takes the id too (a mint that stored its
        # transcripts and died before the record, or a hand-run `artifact put`).
        lone_id = f"{_tick(5):%Y%m%d-%H%M%S}-{sha}"
        lone = manifests / f"{cross_check.EXPERIMENT_SLUG}-{lone_id}.manifest.json"
        lone.write_text('{"schema_version": 1, "entries": []}\n')
        _refused("manifest-only id", root, klt, now=_tick(5), author="x (issue #677)")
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
        _refused("id held by another writer", root, klt, now=_tick(6),
                 author="x (issue #677)")
        check("id held by another writer: its staged bytes survive",
              (held / "width-4.jsonl").is_file()
              and (held / "width-4.jsonl").read_text() == "the holder's staged transcript\n")
        check("id held by another writer: no record or manifest written",
              not (records / f"{held_id}.md").exists()
              and not (manifests / f"{cross_check.EXPERIMENT_SLUG}-{held_id}.manifest.json").exists())

        # One second later the retry derives its own id, so both records
        # exist and the second can supersede the first.
        retry = _mint(root, klt, now=_tick(1), author="second (issue #677)",
                      supersedes=first_id)
        check("later-second retry: mints its own record",
              retry.stem == f"20260102-030406-{sha}" and retry != first, retry.stem)
        check("later-second retry: supersedes the first",
              _meta(retry)["supersedes"] == first_id, repr(_meta(retry)["supersedes"]))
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", LOGGING_STUB)
        records = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        manifests = root / "manifests" / "artifacts"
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

        with _offline_checkout(root, klt, _tick(0)):
            cross_check.store_files = held_store
            try:
                threads = [threading.Thread(target=writer, args=(n,)) for n in range(writers)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=60)
            finally:
                cross_check.store_files = real_store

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
        calls = _calls(bin_dir / "calls.log")
        check("overlapping mints: only the winner uploads (one per transcript)",
              len(_uploads(calls)) == len(summaries), repr(calls))
        minted = list(records.glob("*.md"))
        stored = list(manifests.glob("*.manifest.json"))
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
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        _init_repo(root)
        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", STUB)

        before = _head_revision(root)
        real_store, real_revision = cross_check.store_files, cross_check._git_revision
        lookups = []

        def advancing_store(*args, **kwargs):
            entries = real_store(*args, **kwargs)
            subprocess.run(
                ["git", "-C", str(root), "commit", "--allow-empty", "-qm",
                 "advance HEAD during the store"],
                check=True,
            )
            return entries

        def counting_revision() -> str:
            lookups.append(1)
            return real_revision()

        with _offline_checkout(root, klt, _tick(0)):
            cross_check.store_files = advancing_store
            cross_check._git_revision = counting_revision
            try:
                record = cross_check.mint_record(
                    _summaries(root), TOOL_VERSIONS, klt=str(klt),
                    author="one-revision (issue #728)",
                )
            finally:
                cross_check.store_files, cross_check._git_revision = (
                    real_store, real_revision,
                )

        meta = _meta(record)
        text = record.read_text(encoding="utf-8")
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
              len(lookups) == 1, f"{len(lookups)} lookups")


RECORD_LINTER = SCRIPT_DIR / "check_records.py"
RTL_REL = "rtl/modexp.v"
TESTBENCH_REL = "verification/cross_check_tb.py"
DUT_DRIVER_REL = "verification/_dut.py"


def _sha256_bytes(data: bytes) -> str:
    """A content hash in the record's own spelling, computed here rather than
    through `sha256_of()` so the digest checks do not rest on the function
    the mint itself uses."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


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
        root = Path(tmp)
        _init_repo(root)
        git = ["git", "-C", str(root)]
        (root / "verification").mkdir()
        (root / TESTBENCH_REL).write_text("# stand-in testbench\n")
        helper = root / DUT_DRIVER_REL
        helper.write_text("# stand-in DUT driver\n")
        subprocess.run(git + ["add", "verification"], check=True)
        subprocess.run(git + ["commit", "-qm", "testbench and its driver"], check=True)
        base = subprocess.run(
            git + ["rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()

        bin_dir = root / "stub-bin"
        bin_dir.mkdir()
        klt = _write_exec(bin_dir / "klt", STUB)
        summaries = _summaries(root)
        with _offline_checkout(root, klt, _tick(0)):
            # This checkout's own testbench and driver, not the real ones.
            cross_check.TESTBENCH_SOURCE = root / TESTBENCH_REL
            cross_check.DUT_DRIVER_SOURCE = helper
            record = cross_check.mint_record(
                summaries, TOOL_VERSIONS, klt=str(klt),
                author="driver (issue #696)",
            )

        inputs = _meta(record)["provenance"]["inputs"]
        recorded = {item["path"]: item["content_hash"] for item in inputs}
        check("DUT driver mint: the record's inputs name the shared DUT driver",
              DUT_DRIVER_REL in recorded, repr(sorted(recorded)))
        check("DUT driver mint: the recorded digest is the helper's on disk",
              recorded.get(DUT_DRIVER_REL) == _sha256_bytes(helper.read_bytes()),
              repr(recorded.get(DUT_DRIVER_REL)))
        check(
            "DUT driver mint: the RTL and the testbench are still pinned, each to its own file",
            all(
                recorded.get(rel) == _sha256_bytes((root / rel).read_bytes())
                for rel in (RTL_REL, TESTBENCH_REL)
            ),
            repr(recorded),
        )
        check("DUT driver mint: no input is listed twice",
              len(recorded) == len(inputs),
              repr([item["path"] for item in inputs]))
        check("DUT driver mint: the record's Links name the helper",
              f"`{DUT_DRIVER_REL}`" in record.read_text(encoding="utf-8"))

        # Commit the evidence the way a mint PR does (record + manifest), then
        # lint against the pre-mint commit: the record is a pure addition.
        subprocess.run(git + ["add", "verification", "manifests"], check=True)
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
            f"current {_sha256_bytes(helper.read_bytes())}" in stale_out,
            stale_out[-600:],
        )
        check("DUT driver edit: the RTL, the testbench and the record are byte-identical",
              all((root / rel).read_bytes() == data for rel, data in before.items())
              and record.read_bytes() == record_bytes)

    # The real CLI with nothing patched: the helper it pins is the real one,
    # the file beside the testbench it hands to the simulator.
    with tempfile.TemporaryDirectory() as tmp:
        proc, cli_root, _ = _fresh_repo_cli(
            Path(tmp), "driver", ["--mint-record", "--author", "cli-test (issue #696)"]
        )
        records, _ = _minted(cli_root)
        check("DUT driver CLI mint: passes and mints one record",
              proc.returncode == 0 and len(records) == 1,
              (proc.stdout + proc.stderr)[-400:])
        if len(records) == 1:
            cli_recorded = {
                item["path"]: item["content_hash"]
                for item in _meta(records[0])["provenance"]["inputs"]
            }
            check(
                "DUT driver CLI mint: the recorded digest is the real helper's on disk",
                cli_recorded.get(DUT_DRIVER_REL)
                == _sha256_bytes((SCRIPT_DIR / "_dut.py").read_bytes()),
                repr(cli_recorded),
            )


def _cli(args: list[str], klt_dir: Path, log: Path) -> subprocess.CompletedProcess:
    # `$KLT` pins the stub: `resolve_klt()` prefers the `klt` beside the
    # running interpreter (an in-checkout `.venv`) over `$PATH`, which would
    # silently drive the real klt and leave the call log unwritten (issue #580).
    env = {
        **os.environ,
        "PATH": f"{klt_dir}{os.pathsep}{os.environ['PATH']}",
        "KLT": str(klt_dir / "klt"),
        "KLT_CALL_LOG": str(log),
        "KLT_ARTIFACT_BROKER": "stub-broker",
        "CROSS_CHECK_NO_REEXEC": "1",
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT_DIR / "cross_check.py"), *args],
        capture_output=True, text=True, env=env,
    )


def test_cli_rejects_bad_record_args() -> None:
    """Against the real repo -- these must bail out before touching it."""
    repo_root = _repo_utils.REPO_ROOT
    real_records = repo_root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
    manifests = repo_root / "manifests" / "artifacts"
    with tempfile.TemporaryDirectory() as tmp:
        klt_dir = Path(tmp)
        _write_exec(klt_dir / "klt", RECORDING_STUB)
        log = klt_dir / "calls.log"

        before_records = {p.name for p in real_records.glob("*.md")} if real_records.exists() else set()
        before_manifests = {p.name for p in manifests.glob("*")} if manifests.exists() else set()

        unknown = _cli(
            ["--mint-record", "--author", "x", "--supersedes", "20991231-235959-0000000"],
            klt_dir, log,
        )
        check("unknown --supersedes exits nonzero", unknown.returncode != 0,
              f"rc={unknown.returncode}")
        check("unknown --supersedes names the id in stderr",
              "20991231-235959-0000000" in unknown.stderr, unknown.stderr[-300:])

        no_author = _cli(["--mint-record"], klt_dir, log)
        check("--mint-record without --author exits nonzero", no_author.returncode != 0,
              f"rc={no_author.returncode}")
        check("--mint-record without --author names --author",
              "--author" in (no_author.stderr + no_author.stdout))

        orphan = _cli(["--supersedes", "whatever"], klt_dir, log)
        check("--supersedes without --mint-record exits nonzero", orphan.returncode != 0,
              f"rc={orphan.returncode}")

        dup = _cli(
            [
                "--mint-record", "--author", "x",
                "--supersedes", "20991231-235959-0000000",
                "--supersedes", "20991231-235959-0000000",
            ],
            klt_dir, log,
        )
        check("repeated --supersedes id exits nonzero", dup.returncode != 0,
              f"rc={dup.returncode}")
        check(
            "repeated --supersedes FATAL names the rule",
            "FATAL: --supersedes given the same record id twice" in dup.stderr,
            dup.stderr[-200:],
        )

        check("no klt invocation", not log.exists(),
              log.read_text() if log.exists() else "")
        after_records = {p.name for p in real_records.glob("*.md")} if real_records.exists() else set()
        after_manifests = {p.name for p in manifests.glob("*")} if manifests.exists() else set()
        check("no record written", after_records == before_records)
        check("no manifest written", after_manifests == before_manifests)


def test_cli_mints_repeated_supersedes() -> None:
    """`--supersedes` twice, end to end through the real CLI (issue #421):
    the argparse `append` wiring must reach `mint_record` as a two-element
    list, landing in the metadata as a list and naming both ids in the
    **Supersedes** bullet.

    The same run is the two-stub check of issue #673: the `klt` `$KLT`
    selects must be the one the mint stores through, not whichever `klt`
    `$PATH` offers first."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        _init_repo(root)
        prior_a = "20260101-000000-aaa1111"
        prior_b = "20260101-000000-bbb2222"
        recs = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        recs.mkdir(parents=True)
        for rid in (prior_a, prior_b):
            (recs / f"{rid}.md").write_text(f"<!-- record-meta -->\n# {rid}\n")

        selected_dir = root / "selected-bin"
        selected_dir.mkdir()
        selected_log = selected_dir / "calls.log"
        selected = _write_exec(
            selected_dir / "klt", _with_call_log(SIM_KLT_STUB, selected_log)
        )
        # The decoy: store-capable but with no simulation behind it, first
        # on `$PATH` beside the `iverilog` the CLI needs. Capable on purpose
        # -- a mint that reached it would still "succeed", leaving a record
        # whose provenance names a klt that never stored its bytes.
        path_dir = root / "path-bin"
        path_dir.mkdir()
        path_log = path_dir / "calls.log"
        _write_exec(path_dir / "klt", _with_call_log(STUB, path_log))
        _write_exec(path_dir / "iverilog", IVERILOG_STUB)
        env = {
            **os.environ,
            "PATH": f"{path_dir}{os.pathsep}{os.environ['PATH']}",
            "KLT": str(selected),
            "REPO_ROOT": str(root),
            "KLT_ARTIFACT_BROKER": "stub-broker",
            # The store half is now the shared STUB, which reads $STUB_MODE:
            # pin its success mode so an ambient value cannot make it refuse.
            "STUB_MODE": "ok",
            "CROSS_CHECK_NO_REEXEC": "1",
        }
        proc = subprocess.run(
            [
                sys.executable, str(SCRIPT_DIR / "cross_check.py"),
                "--widths", "4", "--cases", "2",
                "--mint-record", "--author", "cli-test (issue #421)",
                "--supersedes", prior_a, "--supersedes", prior_b,
            ],
            capture_output=True, text=True, env=env,
        )
        out = proc.stdout + proc.stderr
        check("repeated --supersedes CLI run passes", proc.returncode == 0, out[-400:])
        check("repeated --supersedes CLI mints a record", "Minted record:" in out, out[-200:])

        minted = [p for p in recs.glob("*.md") if p.stem not in (prior_a, prior_b)]
        check("exactly one new record file", len(minted) == 1,
              ", ".join(p.name for p in minted))
        if len(minted) == 1:
            meta = _meta(minted[0])
            text = minted[0].read_text(encoding="utf-8")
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
            len(list((root / "manifests" / "artifacts").glob("*.manifest.json"))) == 1,
        )

        # Issue #673: every klt call the CLI made went to the selected stub
        # -- the version probe, the WIDTH, the store's capability check and
        # the upload -- and none reached the decoy on `$PATH`.
        selected_calls = _calls(selected_log)
        path_calls = _calls(path_log)
        check("selected klt answers --version", "--version" in selected_calls,
              repr(selected_calls))
        check(
            "selected klt runs the functional-verification WIDTH",
            any(c.startswith("functional-verification ") for c in selected_calls),
            repr(selected_calls),
        )
        check("selected klt answers artifact put --help",
              "artifact put --help" in selected_calls, repr(selected_calls))
        check(
            "selected klt uploads the transcript",
            any(c.startswith("artifact put --manifest ") for c in selected_calls),
            repr(selected_calls),
        )
        check("$PATH klt is never invoked", not path_calls, repr(path_calls))


FRESH_REPO_WIDTH = 4


def _fresh_repo_cli(
    tmp: Path,
    name: str,
    args: list[str],
    extra_env: dict[str, str] | None = None,
    *,
    cases: int = 2,
    widths: list[int] | None = None,
) -> tuple[subprocess.CompletedProcess, Path, Path]:
    """Run the real CLI (`widths` -- the one `FRESH_REPO_WIDTH` unless given -- at `cases` cases each, 2 unless given) against
    a fresh throwaway repo `tmp/name` whose `klt` and `iverilog` are the
    call-logging stubs. Returns the completed process, the repo root and the
    tools' call log. `extra_env` is laid over the child's environment.

    A fresh repo per call: a record id is second-resolution, so two mints
    into one repo inside the same second derive the same id and the second
    is refused (issue #677).
    """
    root = tmp / name
    root.mkdir()
    _init_repo(root)
    klt_dir = root / "stub-bin"
    klt_dir.mkdir()
    klt = _write_exec(klt_dir / "klt", LOGGING_SIM_KLT_STUB)
    _write_exec(klt_dir / "iverilog", LOGGING_IVERILOG_STUB)
    log = root / "calls.log"
    env = {
        **os.environ,
        "PATH": f"{klt_dir}{os.pathsep}{os.environ['PATH']}",
        "KLT": str(klt),
        "KLT_CALL_LOG": str(log),
        "REPO_ROOT": str(root),
        "KLT_ARTIFACT_BROKER": "stub-broker",
        "STUB_MODE": "ok",
        "CROSS_CHECK_NO_REEXEC": "1",
        **(extra_env or {}),
    }
    proc = subprocess.run(
        [
            sys.executable, str(SCRIPT_DIR / "cross_check.py"),
            "--widths", *map(str, widths or [FRESH_REPO_WIDTH]),
            "--cases", str(cases), *args,
        ],
        capture_output=True, text=True, env=env, check=False,
    )
    return proc, root, log


def _minted(root: Path) -> tuple[list[Path], list[Path]]:
    """The record and manifest files a run left under `root`."""
    records = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
    return (
        sorted(records.glob("*.md")),
        sorted((root / "manifests" / "artifacts").glob("*.manifest.json")),
    )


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
        records, manifests = _minted(root)
        check("custom --seed with --mint-record exits nonzero", proc.returncode != 0,
              f"rc={proc.returncode}")
        check(
            "custom --seed with --mint-record names the rule",
            all(s in proc.stderr for s in ("--seed", str(pinned), "exploratory")),
            proc.stderr[-300:],
        )
        check("custom --seed with --mint-record invokes no tool", not calls, calls)
        check("custom --seed with --mint-record writes no record", not records,
              ", ".join(p.name for p in records))
        check("custom --seed with --mint-record writes no manifest", not manifests,
              ", ".join(p.name for p in manifests))

        proc, root, log = _fresh_repo_cli(tmp_p, "exploratory", ["--seed", str(custom)])
        calls = log.read_text() if log.exists() else ""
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
                line.startswith("functional-verification")
                and line.endswith(f" seed={custom_row}")
                for line in calls.splitlines()
            ),
            calls,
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
        records, manifests = _minted(root)
        check("--cases 0 with --mint-record: the cross-check itself ran",
              any(c.startswith("functional-verification") for c in calls), calls)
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
        check("--cases 0 with --mint-record writes no record", not records,
              ", ".join(p.name for p in records))
        check("--cases 0 with --mint-record writes no manifest", not manifests,
              ", ".join(p.name for p in manifests))
        check("--cases 0 with --mint-record: zero uploads",
              not _uploads(calls), repr(_uploads(calls)))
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
        root.mkdir()
        _init_repo(root)
        sha = _short_sha(root)
        recs = root / "verification" / "records" / cross_check.EXPERIMENT_SLUG / "records"
        recs.mkdir(parents=True)
        t0 = datetime.datetime.now(datetime.timezone.utc)
        for offset in range(-5, 300):
            when = t0 + datetime.timedelta(seconds=offset)
            (recs / f"{when:%Y%m%d-%H%M%S}-{sha}.md").write_text(f"held {offset}\n")
        before = {p.name: p.read_bytes() for p in recs.iterdir()}

        klt_dir = root / "stub-bin"
        klt_dir.mkdir()
        klt = _write_exec(klt_dir / "klt", LOGGING_SIM_KLT_STUB)
        _write_exec(klt_dir / "iverilog", IVERILOG_STUB)
        log = klt_dir / "calls.log"
        env = {
            **os.environ,
            "PATH": f"{klt_dir}{os.pathsep}{os.environ['PATH']}",
            "KLT": str(klt),
            "KLT_CALL_LOG": str(log),
            "REPO_ROOT": str(root),
            "KLT_ARTIFACT_BROKER": "stub-broker",
            "STUB_MODE": "ok",
            "CROSS_CHECK_NO_REEXEC": "1",
        }
        proc = subprocess.run(
            [
                sys.executable, str(SCRIPT_DIR / "cross_check.py"),
                "--widths", "4", "--cases", "2",
                "--mint-record", "--author", "cli-test (issue #677)",
            ],
            capture_output=True, text=True, env=env,
        )
        calls = _calls(log)
        check("taken-id CLI run: the cross-check itself ran and passed",
              "RESULT: PASS" in proc.stdout
              and any(c.startswith("functional-verification") for c in calls),
              proc.stdout[-300:])
        check("taken-id CLI run exits 1", proc.returncode == 1, f"rc={proc.returncode}")
        check("taken-id CLI run: FATAL names the collision",
              "FATAL: no record minted -- record id " in proc.stderr
              and "already" in proc.stderr, proc.stderr[-400:])
        check("taken-id CLI run: no traceback", "Traceback" not in proc.stderr,
              proc.stderr[-400:])
        check("taken-id CLI run: zero uploads", not _uploads(calls), repr(_uploads(calls)))
        check("taken-id CLI run: every held record is byte-identical",
              {p.name: p.read_bytes() for p in recs.iterdir()} == before)
        check("taken-id CLI run: no manifest written",
              not any((root / "manifests").rglob("*.manifest.json")))
        check("taken-id CLI run: no staging left behind",
              not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))


def test_cli_rejects_repeated_widths() -> None:
    """A WIDTH's seed and transcript path both derive from the width alone,
    so a repeated `--widths` value is the same run twice: the TOTAL counts
    one transcript twice and a mint lists it under one name twice (issue
    #705). Both modes must refuse the repeat before any tool runs; distinct
    widths still run once each, each under its own two-row transcript."""
    dup, distinct = 4, 6
    expected = [f"width-{dup}.jsonl", f"width-{distinct}.jsonl"]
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
            records, manifests = _minted(root)
            check(f"repeated --widths ({label}) exits nonzero", proc.returncode != 0,
                  f"rc={proc.returncode}")
            check(f"repeated --widths ({label}) names the WIDTH",
                  f"--widths given the same WIDTH twice: {dup}" in proc.stderr,
                  proc.stderr[-300:])
            check(f"repeated --widths ({label}) invokes no tool", not calls, calls)
            check(f"repeated --widths ({label}) writes no record", not records,
                  ", ".join(p.name for p in records))
            check(f"repeated --widths ({label}) writes no manifest", not manifests,
                  ", ".join(p.name for p in manifests))

        for label, extra in modes:
            build = tmp_p / f"distinct-{label}-build"
            proc, root, log = _fresh_repo_cli(
                tmp_p, f"distinct-{label}",
                ["--transcript-dir", str(build), *extra],
                widths=[dup, distinct],
            )
            out = proc.stdout + proc.stderr
            calls = _calls(log)
            transcripts = sorted(build.glob("width-*.jsonl")) if build.exists() else []
            rows = {t.name: len(t.read_text().splitlines()) for t in transcripts}
            check(f"distinct --widths ({label}) passes", proc.returncode == 0, out[-400:])
            check(f"distinct --widths ({label}) reports four matches",
                  "TOTAL: 4/4 match" in proc.stdout, proc.stdout[-300:])
            check(f"distinct --widths ({label}) runs each WIDTH once",
                  sum(c.startswith("functional-verification") for c in calls) == 2,
                  repr(calls))
            check(f"distinct --widths ({label}) writes two separately named transcripts",
                  [t.name for t in transcripts] == expected, repr(rows))
            check(f"distinct --widths ({label}) writes a two-row transcript per WIDTH",
                  len(transcripts) == 2 and set(rows.values()) == {2}, repr(rows))
            if extra:
                records, manifests = _minted(root)
                check(f"distinct --widths ({label}) mints one record and one manifest",
                      len(records) == 1 and len(manifests) == 1,
                      f"{len(records)} record(s), {len(manifests)} manifest(s)")

        stored = sorted((tmp_p / "distinct-mint" / "manifests" / "artifacts").glob("*.manifest.json"))
        names = (
            sorted(e["name"].rsplit("/", 1)[-1] for e in json.loads(stored[0].read_text())["entries"])
            if len(stored) == 1 else []
        )
        check("distinct --widths (mint): manifest lists each transcript once, under its own name",
              names == expected, f"{len(stored)} manifest(s), names {names}")


MANIFEST_CHECKER = SCRIPT_DIR / "check_artifact_manifests.py"


def _check_manifests(root: Path) -> subprocess.CompletedProcess:
    """The real manifest checker (`npm run lint:checks` runs it) over the
    checkout at `root`."""
    return subprocess.run(
        [sys.executable, str(MANIFEST_CHECKER), "--repo-root", str(root)],
        capture_output=True, text=True,
    )


def test_cli_refuses_a_rejected_manifest() -> None:
    """The mint writer runs the repository's manifest check before the
    manifest reaches the checkout (issue #755). Before it did, a manifest
    the `klt` stub wrote at `schema_version` 2 or leaking an `https://`
    location minted an append-only record beside a manifest `npm run lint`
    then rejected, and one without an entry's `size` died on a `KeyError`
    after the manifest had already been copied into the checkout. Each must
    now be reported like every other store failure, and a manifest the check
    accepts must still mint and pass the real checker."""
    mint = ["--mint-record", "--author", "cli-test (issue #755)"]
    cases = {mode: REJECTED[mode] for mode in ("schema2", "nosize", "brokerurl")}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)

        for mode, finding in cases.items():
            proc, root, log = _fresh_repo_cli(
                tmp_p, f"rejected-{mode}", mint, extra_env={"STUB_MODE": mode}
            )
            out = proc.stdout + proc.stderr
            calls = _calls(log)
            records, manifests = _minted(root)
            check(f"{mode} manifest: the cross-check itself ran and passed",
                  "RESULT: PASS" in proc.stdout
                  and any(c.startswith("functional-verification") for c in calls),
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
            check(f"{mode} manifest: writes no record", not records,
                  ", ".join(p.name for p in records))
            check(f"{mode} manifest: writes no manifest", not manifests,
                  ", ".join(p.name for p in manifests))
            check(f"{mode} manifest: no staging left behind",
                  not any((root / cross_check.ARTIFACT_STAGING_DIR).glob("*")))

        proc, root, _ = _fresh_repo_cli(tmp_p, "accepted", mint)
        records, manifests = _minted(root)
        check("accepted manifest: passes and mints one record and one manifest",
              proc.returncode == 0 and len(records) == 1 and len(manifests) == 1,
              (proc.stdout + proc.stderr)[-400:])
        verified = _check_manifests(root)
        check("accepted manifest: the real checker passes over the mint",
              verified.returncode == 0 and "check_artifact_manifests: OK" in verified.stdout,
              (verified.stdout + verified.stderr)[-400:])


def main() -> int:
    test_mint_with_supersedes()
    test_mint_statistical_convention()
    test_mint_refuses_taken_record_id()
    test_overlapping_mints_claim_one_id()
    test_mint_cites_one_revision()
    test_mint_pins_shared_dut_driver()
    test_cli_rejects_bad_record_args()
    test_cli_mints_repeated_supersedes()
    test_cli_seed_rule()
    test_cli_requires_the_observed_width()
    test_cli_zero_cases_never_mint()
    test_cli_reports_taken_record_id()
    test_cli_rejects_repeated_widths()
    test_cli_refuses_a_rejected_manifest()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
