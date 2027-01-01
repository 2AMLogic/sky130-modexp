#!/usr/bin/env python3
"""Self-test for `verification/check_records.py`.

The record linter is the only thing standing between "append-only evidence"
as a documented intention and append-only evidence as an enforced property.
A linter that silently stops catching a violation class is worse than no
linter, so each violation class the convention names in
`verification/README.md` gets an executable negative test here.

Method: build a throwaway git repo in a temp dir, copy the *real*
`check_records.py` into its `verification/` directory (the linter resolves
its repo root from `__file__`, so the copy lints the fixture repo), and run
it as a subprocess exactly the way `npm run lint` and CI do -- minus the
caller's `$REPO_ROOT`, which would override that lookup and aim the copy at
the caller's checkout. Nothing is monkeypatched, so this exercises the
shipped entry point rather than a stand-in. That repo is built once and
every case and every check below gets a private copy of it (`.git`
included), since each starts from the same seed commit and base ref.

Two checks look inside that black box: to prove each record is read, its
metadata parsed and -- whenever it is a JSON object -- its `supersedes`
field normalized exactly once per invocation, a small driver imports the
copied linter, wraps its file read, metadata parser and `supersedes`
normalizer in pass-through counters (they count and delegate, nothing else)
and runs the shipped `main()` with the flags CI uses. A second driver wraps
the content hash the same way: an input several live records cite is hashed
once per invocation, every record is still compared against its own recorded
hash, and a later `main()` call in the same process hashes the file again.
A third deletes an input as soon as it has been hashed: the digest is reused,
but the next record citing that file still finds it gone.

Merge-queue cases (issue #390): a `merge_group` event supplies the
append-only base as an explicit full sha
(`github.event.merge_group.base_sha`), which `ci.yml` passes to
`--base-ref`. Those cases pin that contract: an explicit-sha base must
resolve and diff exactly like the ref name does, and an empty or
unresolvable base must FAIL under `--require-append-only` (never SKIP,
never silently pass).

Zero dependencies beyond the Python 3 standard library, `git` and the
sibling `_check.py`, which builds the nested-copy directory. Every `git add`
here takes its arguments from that module's `FIXTURE_ADD`, so a rule in the
caller's Git excludes file cannot leave a fixture file out of a commit
(issue #1938).

Usage:
    python3 verification/test_check_records.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from _check import FIXTURE_ADD, vendor_nested_copies

SCRIPT_DIR = Path(__file__).resolve().parent
LINTER = SCRIPT_DIR / "check_records.py"
REPO_UTILS = SCRIPT_DIR / "_repo_utils.py"

BASE_REF = "refs/heads/fixture-base"

DUMMY_RTL = "module dut(input wire clk); endmodule\n"
V2_RTL = DUMMY_RTL + "// v2\n"
V3_RTL = V2_RTL + "// v3\n"


# A record id sorting after the fixture's seed record, for the cases that
# prove the run goes on past a malformed record.
LATER_RECORD = "20260122-000000-abc1234"
LATER_RECORD_OK = f"OK:   verification/records/demo/records/{LATER_RECORD}.md"
SEED_RECORD_EDITED = (
    "append-only violation: `M` on "
    "verification/records/demo/records/20260101-000000-abc1234.md relative to"
)
MALFORMED_INPUT = (
    "record-meta.provenance.inputs entries must be objects "
    "with non-empty `path` and `content_hash` strings"
)
MALFORMED_INPUTS = "record-meta.provenance.inputs must be a non-empty list"


def _sha256_text(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        [
            "git",
            "-c",
            "user.name=record-linter-selftest",
            "-c",
            "user.email=selftest@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=repo,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"git {' '.join(args)} failed in {repo}: {result.stderr.strip()}"
        )
    return result.stdout


def _commit_all(repo: Path, msg: str) -> None:
    """Stage the whole working tree with `FIXTURE_ADD` and commit it."""
    _git(repo, *FIXTURE_ADD)
    _git(repo, "commit", "--quiet", "-m", msg)


def build_fixture_repo(tmp: Path) -> Path:
    """A minimal repo with one valid record committed, and `BASE_REF`
    pointing at that commit so the append-only check has a base to diff.
    Built once per run; `copy_fixture_repo` hands each case and check its own."""
    repo = tmp / "fixture"
    (repo / "rtl").mkdir(parents=True)
    (repo / "verification").mkdir()

    (repo / "rtl" / "dut.v").write_text(DUMMY_RTL, encoding="utf-8")
    shutil.copyfile(LINTER, repo / "verification" / "check_records.py")
    shutil.copyfile(REPO_UTILS, repo / "verification" / "_repo_utils.py")

    _git(repo, "init", "--quiet", "--template=")
    _add_record(repo, "20260101-000000-abc1234", None, "fixture: initial record")
    _git(repo, "update-ref", BASE_REF, "HEAD")
    return repo


def copy_fixture_repo(base: Path, tmp: Path) -> Path:
    """A private copy of `base` at the path `build_fixture_repo` would have
    created under `tmp`, `.git` included: the caller gets its own worktree,
    index, `HEAD` and `BASE_REF`, so its mutation, commit and append-only
    diff against the base never touch the shared seed."""
    repo = tmp / "fixture"
    shutil.copytree(base, repo, symlinks=True)
    return repo


def run_linter(
    cwd: Path,
    base_ref: str = BASE_REF,
    script: Path | None = None,
    root: Path | None = None,
) -> tuple[int, str]:
    """Run the linter from `cwd` with the flags CI uses; returns its exit code
    and combined output. The linter is the copy in the fixture repo at `cwd`
    unless `script` names another one (a nested copy, or a driver placed
    beside it). The child never inherits the caller's `$REPO_ROOT`: that
    beats the git lookup, so it would point the copy -- and a driver's edits
    -- at the caller's checkout instead of the fixture. `root`, if given, is
    exported as the child's `$REPO_ROOT` instead. Either way stdout takes
    only ASCII, so a report that is not ASCII raises."""
    env = {k: v for k, v in os.environ.items() if k != "REPO_ROOT"}
    env["PYTHONIOENCODING"] = "ascii"
    if root is not None:
        env["REPO_ROOT"] = str(root)
    result = subprocess.run(
        [
            sys.executable,
            str(script or cwd / "verification" / "check_records.py"),
            "--base-ref",
            base_ref,
            "--require-append-only",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )
    return result.returncode, result.stdout + result.stderr


def record_path(repo: Path, experiment: str, record_id: str) -> Path:
    return (
        repo / "verification" / "records" / experiment / "records" / f"{record_id}.md"
    )


def stale_diagnostic(
    record_id: str, recorded: str, current: str, experiment: str | None = None
) -> str:
    """The freshness diagnostic for `record_id` citing `rtl/dut.v`, as the
    linter prints it. Record paths are printed absolute (the fixture's temp
    dir), so the match starts at the file name -- or, with `experiment`, at
    the experiment directory, which tells same-id records apart."""
    where = f"{record_id}.md"
    if experiment is not None:
        where = f"records/{experiment}/records/{where}"
    return (
        f"{where}: provenance hash for `rtl/dut.v` is stale -- "
        f"recorded {_sha256_text(recorded)}, current {_sha256_text(current)}"
    )


# What the linter says of an input, or of a record, with a directory at its
# path. The reason is the platform's own text for that failed read.
DIRECTORY_UNREADABLE = (
    f"cannot be read from the working tree ({os.strerror(errno.EISDIR)})"
)


# --- cases -----------------------------------------------------------------
# Each case gets a fresh fixture repo and may mutate it (a mutation returns
# nothing; None leaves the fixture untouched); the harness
# asserts the expected exit code and a substring of the linter's output.


def case_missing_required_field(repo: Path) -> None:
    _add_record(
        repo, "20260102-000000-abc1234", None, "fixture: record missing Claim",
        omit_field="Claim",
    )


def case_missing_required_meta_key(repo: Path) -> None:
    _add_record(
        repo, "20260102-000000-abc1234", None, "fixture: record missing klt_version",
        omit_provenance_key="klt_version",
    )


def case_edited_existing_record(repo: Path) -> None:
    _edit_committed_record(
        repo, "fixture: edit an existing record", corrupt=_edit_claim,
    )


def _edit_claim(text: str) -> str:
    return text.replace("fixture claim", "edited claim")


def _edit_seed_record(repo: Path, **kwargs) -> Path:
    """Write the seed record again in the working tree, changed as `kwargs`
    ask of `_write_record`, and return its path. An edit that keeps the
    record's own input keeps `_dut_input()`, the digest the seed was
    committed with, whatever `rtl/dut.v` holds by then. The edit is left
    uncommitted: the linter diffs the base against `HEAD` and runs once,
    after the case's last commit, so a case that also adds records lets
    `_add_record` commit the edit along with them."""
    return _write_record(repo, "20260101-000000-abc1234", None, **kwargs)


def _edit_committed_record(repo: Path, msg: str, **kwargs) -> None:
    """`_edit_seed_record`, then commit that one path: for a case whose only
    change is the edit."""
    path = _edit_seed_record(repo, **kwargs)
    _git(repo, "commit", "--quiet", "-m", msg, "--", str(path))


def case_committed_edit_drops_meta_block(repo: Path) -> None:
    """Malformed metadata must not end the run before the append-only diff:
    the committed record reports both the parser diagnostic and the edit."""
    _edit_committed_record(
        repo, "fixture: edit a record's metadata away", corrupt=_strip_meta_block,
    )


def case_committed_edit_breaks_meta_json(repo: Path) -> None:
    _edit_committed_record(
        repo, "fixture: commit malformed metadata JSON", corrupt=_break_meta_json,
    )


def case_committed_edit_makes_meta_an_array(repo: Path) -> None:
    """Metadata that is valid JSON but not an object is one more malformed
    block, not a crash: the committed record reports it, the record after
    it is still linted and the append-only diff still names the edit
    (issue #1875)."""
    _edit_seed_record(repo, corrupt=_set_meta([]))
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: edit a record's metadata into an array, add a later record",
    )


def case_unreadable_records_reported_run_goes_on(repo: Path) -> None:
    """A record that cannot be read is a finding under its own path, not the
    end of the run, whichever way the read fails: the committed seed gains a
    byte that is not UTF-8, and a directory replaces a second committed
    record in the working tree. The record after both is still linted and
    the append-only diff still names the edit (issue #1957)."""
    _append_non_utf8_byte(_edit_seed_record(repo))
    second = _write_record(repo, "20260102-000000-abc1234", None)
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: append a non-UTF-8 byte to a record, add two later records",
    )
    second.unlink()
    second.mkdir()


def _append_non_utf8_byte(path: Path) -> None:
    """Leave the record at `path` unreadable as text: `0xff` is part of no
    UTF-8 sequence."""
    with path.open("ab") as record:
        record.write(b"\xff")


def case_empty_meta_object_reports_missing_keys(repo: Path) -> None:
    """`{}` is falsy, but it is an object: the record earns the schema
    findings of its missing keys, not the not-an-object diagnostic."""
    _add_record(
        repo, LATER_RECORD, None, "fixture: record with an empty metadata object",
        corrupt=_set_meta({}),
    )


def case_committed_edit_nulls_provenance(repo: Path) -> None:
    """Malformed provenance must not end the run either: the committed
    record reports its schema findings, the record after it is still linted
    and the append-only diff still names the edit (issue #1830)."""
    _edit_seed_record(repo, meta_overrides={"provenance": None})
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: edit a record's provenance to null, add a later record",
    )


def case_committed_edit_adds_null_and_directory_inputs_beside_stale(repo: Path) -> None:
    """An input the linter cannot compare costs that input its digest
    comparison and nothing else. A null entry is a schema finding (issue
    #1830); an entry that is complete, but whose path is a directory, is a
    read failure and a finding of its own (issue #1898). The complete input
    after both still goes stale, and the run still reaches the next record
    and the append-only diff."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    directory = {"path": "rtl", "content_hash": _sha256_text(DUMMY_RTL)}
    _edit_seed_record(repo, inputs=[None, directory, _dut_input()])
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: edit a null entry and a directory into a record's inputs, "
        "add a later record",
        inputs=[_dut_input(V2_RTL)],
    )


def case_superseded_record_keeps_input_schema_check(repo: Path) -> None:
    """Frozen history is exempt from the freshness re-check, not from the
    schema: a superseded record with a null entry beside an input that has
    since changed reports the entry and no stale digest."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    _write_record(repo, LATER_RECORD, None, inputs=[None, _dut_input()])
    _add_record(
        repo, "20260123-000000-abc1234",
        ["20260101-000000-abc1234", LATER_RECORD],
        "fixture: supersede a record with a malformed input",
        inputs=[_dut_input(V2_RTL)],
    )


def case_stale_digest_follows_schema_findings(repo: Path) -> None:
    """A record's freshness finding is its last diagnostic, after every
    schema finding -- the one the malformed entry earns (a bare path where
    an entry object belongs) and the one a missing prose field earns later
    in the schema check alike."""
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: malformed input, stale input and missing Claim",
        inputs=["rtl/dut.v", _dut_input(V2_RTL)], omit_field="Claim",
    )


def case_empty_input_hash_fails(repo: Path) -> None:
    """An input whose `content_hash` is empty pins nothing, so it is a
    schema finding -- not an input quietly excused from the freshness check
    (issue #1890). The run reaches the append-only diff, which is clean."""
    _add_record(
        repo, LATER_RECORD, None, "fixture: record with an empty input hash",
        inputs=[{"path": "rtl/dut.v", "content_hash": ""}],
    )


def case_blank_input_hash_fails(repo: Path) -> None:
    """Whitespace is an empty value here, as it is for a `supersedes` id."""
    _add_record(
        repo, LATER_RECORD, None, "fixture: record with a blank input hash",
        inputs=[{"path": "rtl/dut.v", "content_hash": "  "}],
    )


def case_non_list_inputs_fail(repo: Path) -> None:
    """A `provenance.inputs` that is not a list is one schema finding, in
    place of the crash a loop over it would raise (issue #1890)."""
    _add_record(
        repo, LATER_RECORD, None, "fixture: record whose inputs are a number",
        inputs=1,
    )


def case_list_valued_input_path_beside_stale(repo: Path) -> None:
    """A list-valued `path` is a malformed entry like any other: it earns the
    entry finding in place of the crash the digest lookup would raise, the
    complete input beside it still goes stale, and the run still reaches the
    next record and the append-only diff (issue #1890)."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    listed = {"path": ["rtl/dut.v"], "content_hash": _sha256_text(DUMMY_RTL)}
    _edit_seed_record(repo, inputs=[listed, _dut_input()])
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: edit a list-valued path into a record's inputs, "
        "add a later record",
        inputs=[_dut_input(V2_RTL)],
    )


def case_superseded_record_keeps_input_value_check(repo: Path) -> None:
    """The value check is part of the schema, so frozen history keeps it: a
    superseded record with an empty hash beside an input that has since
    changed reports the entry and no stale digest."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    _write_record(
        repo, LATER_RECORD, None,
        inputs=[{"path": "rtl/dut.v", "content_hash": ""}, _dut_input()],
    )
    _add_record(
        repo, "20260123-000000-abc1234",
        ["20260101-000000-abc1234", LATER_RECORD],
        "fixture: supersede a record with an empty input hash",
        inputs=[_dut_input(V2_RTL)],
    )


def case_deleted_existing_record(repo: Path) -> None:
    _git(
        repo,
        "rm",
        "--quiet",
        "verification/records/demo/records/20260101-000000-abc1234.md",
    )
    _git(repo, "commit", "--quiet", "-m", "fixture: delete an existing record")


def case_superseded_record_exempt_from_freshness(repo: Path) -> None:
    """A superseded record is frozen history: it may legitimately cite a
    source that has since changed. Only the live record must be fresh."""
    new_rtl = DUMMY_RTL + "// v2\n"
    (repo / "rtl" / "dut.v").write_text(new_rtl, encoding="utf-8")
    _add_record(
        repo, "20260103-000000-abc1234", "20260101-000000-abc1234",
        "fixture: supersede the first record", inputs=[_dut_input(new_rtl)],
    )


def case_missing_input_reported_per_record(repo: Path) -> None:
    """An input deleted from the working tree is reported by every live
    record citing it, each under its own record path."""
    _add_record(
        repo, "20260120-000000-abc1234", None, "fixture: second record citing the RTL",
    )
    (repo / "rtl" / "dut.v").unlink()


def case_unreadable_input_reported_per_record(repo: Path) -> None:
    """A directory where a cited file was is reported the same way: by
    every live record citing it, each under its own record path, and the
    run goes on to the append-only diff (issue #1898)."""
    case_missing_input_reported_per_record(repo)
    (repo / "rtl" / "dut.v").mkdir()


def case_input_path_no_file_can_have(repo: Path) -> None:
    """A path holding a NUL names no file, and opening it raises
    `ValueError` rather than `OSError`. It is one more input that cannot be
    read: a finding, beside a complete input that is still compared."""
    entry = {"path": "rtl/\0dut.v", "content_hash": _sha256_text(DUMMY_RTL)}
    _add_record(
        repo, LATER_RECORD, None, "fixture: input path holding a NUL",
        inputs=[entry, _dut_input(V2_RTL)],
    )


def case_bad_record_id_grammar(repo: Path) -> None:
    _add_record(repo, "not-a-record-id", None, "fixture: malformed record id")


def case_bad_record_id_without_metadata(repo: Path) -> None:
    """A record whose metadata block is missing still gets its filename
    checked: both diagnostics are reported, not just the metadata one."""
    _add_record(
        repo, "not-a-record-id", None, "fixture: bad record id without metadata",
        corrupt=_strip_meta_block,
    )


# (malformed record id, the same id as the report shows it)
UNUSUAL_BAD_RECORD_IDS = (
    # git prints this path quoted unless asked for `-z`; the quoted text names
    # no file
    ('20260102-000000-abc"1234', '20260102-000000-abc"1234'),
    # `$` also matches just before a final newline
    ("20260102-000000-abc1234\n", r"20260102-000000-abc1234\n"),
    # shown apart from the newline above, as is a literal backslash and `n`
    ("20260102-000000-abc1234\r", r"20260102-000000-abc1234\r"),
    (r"20260102-000000-abc1234\n", r"20260102-000000-abc1234\\n"),
    # `\d` also matches a decimal digit outside ASCII
    (
        "2026010\N{FULLWIDTH DIGIT TWO}-000000-abc1234",
        r"2026010\uff12-000000-abc1234",
    ),
)


def case_bad_record_ids_in_unusual_filenames(repo: Path) -> None:
    """One record per `UNUSUAL_BAD_RECORD_IDS` row, each with metadata that
    agrees with its filename, so the filename is its only finding. The
    committed edit and the later valid record show the run going on past all
    of them (issue #1870)."""
    for rid, _ in UNUSUAL_BAD_RECORD_IDS:
        _write_record(repo, rid, None)
    _edit_seed_record(repo, corrupt=_edit_claim)
    _add_record(
        repo, LATER_RECORD, None,
        "fixture: unusual record filenames, an edited record and a later record",
    )


def case_non_ascii_metadata_id(repo: Path) -> None:
    """A metadata value reaches the report as verbatim as a filename does."""
    _add_record(
        repo, "20260102-000000-abc1234", None, "fixture: non-ASCII metadata id",
        meta_overrides={
            "record_id": "2026010\N{FULLWIDTH DIGIT TWO}-000000-abc1234"
        },
    )


# (record id, invalid `supersedes` value, the diagnostic that record must get)
INVALID_SUPERSEDES = (
    (
        "20260104-000000-abc1234",
        "20250101-000000-deadbee",
        "supersedes `20250101-000000-deadbee`, which has no record",
    ),
    (
        "20260107-000000-abc1234",
        ["20260101-000000-abc1234", "20250101-000000-deadbee"],
        "supersedes `20250101-000000-deadbee`, which has no record",
    ),
    (
        "20260108-000000-abc1234",
        ["20260101-000000-abc1234", "20260101-000000-abc1234"],
        "supersedes lists `20260101-000000-abc1234` more than once",
    ),
    (
        "20260109-000000-abc1234",
        [42],
        "invalid `supersedes`: list elements must be non-empty strings, got 42",
    ),
    (
        "20260110-000000-abc1234",
        ["none"],
        "invalid `supersedes`: `none` is not valid inside a supersedes list",
    ),
    (
        "20260111-000000-abc1234",
        7,
        'invalid `supersedes`: must be null, "none", a record id, '
        "or a list of record ids, got int",
    ),
    (
        "20260112-000000-abc1234",
        ["20260112-000000-abc1234"],
        "supersedes itself (`20260112-000000-abc1234`)",
    ),
)


def case_invalid_supersedes(repo: Path) -> None:
    """One record per `INVALID_SUPERSEDES` row, committed together and linted
    in one run; each diagnostic is matched against its record's filename."""
    for rid, supersedes, _ in INVALID_SUPERSEDES:
        _write_record(repo, rid, supersedes)
    _commit_all(repo, "fixture: invalid supersedes values")


def _dut_input(rtl: str = DUMMY_RTL) -> dict:
    """A complete `provenance.inputs` entry: `rtl/dut.v` at the digest of
    `rtl` -- the source the fixture commits, unless a case names a later
    revision."""
    return {"path": "rtl/dut.v", "content_hash": _sha256_text(rtl)}


# `_write_record`'s `inputs` when a case names none. No JSON value can mean
# "omitted": each one, `None` included, is something a case may want written.
_ONE_VALID_INPUT = object()


def _write_record(
    repo: Path,
    rid: str,
    supersedes,
    inputs=_ONE_VALID_INPUT,
    corrupt=None,
    experiment: str = "demo",
    *,
    supersedes_bullet: str | None = None,
    omit_field: str | None = None,
    omit_provenance_key: str | None = None,
    meta_overrides: dict | None = None,
) -> Path:
    """Write a fresh record under `experiment` (its records directory is
    created if needed) without staging it, and return its path. The record
    satisfies the convention in `verification/README.md` unless a negative
    case asks otherwise: `inputs` is written as `provenance.inputs` just as
    given, malformed or not (left out, the record cites `_dut_input()`
    alone), `omit_field` drops one required prose field,
    `omit_provenance_key` drops one provenance key, and `meta_overrides`
    sets top-level metadata keys, the filename and prose staying as they
    were. `corrupt` rewrites the final text, for what no metadata value
    says: a missing block, broken JSON, a block that is not an object,
    edited prose. `supersedes_bullet` overrides the **Supersedes** bullet's
    text so the bullet-vs-meta cross-check can be driven with divergent
    halves (by default the bullet is rendered from `supersedes` and agrees
    with it)."""
    meta = {
        "record_id": rid,
        "experiment": experiment,
        "supersedes": supersedes,
        "git_revision": "0" * 40,
        "provenance": {
            "klt_version": "0.0.0-selftest",
            "pdk": {"name": "n/a", "version": "n/a"},
            "deck": {"content_hash": "n/a"},
            "inputs": [_dut_input()] if inputs is _ONE_VALID_INPUT else inputs,
        },
    }
    if omit_provenance_key is not None:
        meta["provenance"].pop(omit_provenance_key)
    if meta_overrides is not None:
        meta.update(meta_overrides)
    fields = [
        ("Record ID", rid),
        ("Claim", "`docs/baseline.md#the-measurement` -- fixture claim"),
        ("Design provenance", "rtl (`rtl/dut.v` @ `" + "0" * 40 + "`)"),
        ("Run configuration", "fixture run, no real simulator invoked"),
        ("Statistical convention", "N/A (fixture)"),
        ("Result", "**Overall: PASS** (fixture)"),
        ("klt provenance", "klt 0.0.0-selftest; PDK: n/a; deck content_hash: n/a"),
        ("Links", "Design under test: `rtl/dut.v`"),
        ("Timestamp / author", "2026-01-01T00:00:00Z, selftest"),
        (
            "Supersedes",
            supersedes_bullet
            if supersedes_bullet is not None
            else (
                ", ".join(str(x) for x in supersedes)
                if isinstance(supersedes, list) and supersedes
                else (supersedes or "none")
            ),
        ),
    ]
    bullets = "\n".join(
        f"- **{name}**: {value}" for name, value in fields if name != omit_field
    )
    text = (
        "<!-- record-meta\n"
        + json.dumps(meta, indent=2)
        + "\n-->\n\n"
        + f"# Record {rid}\n\n"
        + bullets
        + "\n"
    )
    path = record_path(repo, experiment, rid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        corrupt(text) if corrupt is not None else text, encoding="utf-8"
    )
    return path


def _add_record(repo: Path, rid: str, supersedes, msg: str, **kwargs) -> None:
    """`_write_record`, then commit the fresh record immediately."""
    _write_record(repo, rid, supersedes, **kwargs)
    _commit_all(repo, msg)


def _strip_meta_block(text: str) -> str:
    """Remove the `<!-- record-meta ... -->` block, leaving the prose."""
    start = text.index("<!-- record-meta")
    end = text.index("-->", start) + len("-->")
    return text[:start] + text[end:]


def _break_meta_json(text: str) -> str:
    """Keep the block but make its JSON invalid (a trailing comma)."""
    return text.replace('"supersedes": null', '"supersedes": null,', 1)


def _set_meta(value):
    """A record-text edit that replaces the whole record-meta with `value`,
    written as JSON: the block stays valid JSON, so what reaches the linter
    is a value of that type rather than a parse failure."""

    def corrupt(text: str) -> str:
        start = text.index("<!-- record-meta") + len("<!-- record-meta")
        end = text.index("-->", start)
        return text[:start] + "\n" + json.dumps(value) + "\n" + text[end:]

    return corrupt


def case_empty_list_supersedes(repo: Path) -> None:
    _add_record(repo, "20260113-000000-abc1234", [], "fixture: empty list")


def case_list_supersedes_exempts_freshness(repo: Path) -> None:
    """A record named only inside a list is frozen history, so a changed
    cited source does not fail it."""
    new_rtl = DUMMY_RTL + "// v3\n"
    (repo / "rtl" / "dut.v").write_text(new_rtl, encoding="utf-8")
    _add_record(
        repo, "20260114-000000-abc1234", ["20260101-000000-abc1234"],
        "fixture: list supersedes with changed source",
        inputs=[_dut_input(new_rtl)],
    )


def case_malformed_supersedes_exempts_nothing(repo: Path) -> None:
    """The negative counterpart of the list exemption: a malformed
    `supersedes` (`none` inside the list) names a record that has gone
    stale, but an invalid field is a diagnostic, not an exemption -- the
    stale record must still fail freshness."""
    new_rtl = DUMMY_RTL + "// v3\n"
    (repo / "rtl" / "dut.v").write_text(new_rtl, encoding="utf-8")
    _add_record(
        repo, "20260121-000000-abc1234",
        ["20260101-000000-abc1234", "none"],
        "fixture: malformed supersedes naming a stale record",
        inputs=[_dut_input(new_rtl)],
    )


def case_unreadable_successor_exempts_nothing(repo: Path) -> None:
    """Nor does a successor that cannot be read: its `supersedes` names the
    seed record, which has gone stale, but nothing is taken from a file that
    is not UTF-8 -- the stale record must still fail freshness (issue
    #1957)."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    _append_non_utf8_byte(
        _write_record(
            repo, LATER_RECORD, "20260101-000000-abc1234",
            inputs=[_dut_input(V2_RTL)],
        )
    )
    _commit_all(repo, "fixture: unreadable successor naming a stale record")


def case_same_id_superseded_only_in_another_experiment(repo: Path) -> None:
    """Record ids are unique per experiment, not repo-wide (`drc-lvs` and
    `gate-level-sim` both hold a `20260816-174310-5e656e5`). `demo`'s copy of
    the fixture id gains a valid successor while `other`'s copy of the same
    id is live and cites a source that has since changed. A successor in one
    experiment must not freeze the other experiment's record: it goes stale
    under its own experiment's path, and only `demo`'s copy is exempt."""
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    _add_record(
        repo, "20260103-000000-abc1234", "20260101-000000-abc1234",
        "fixture: supersede demo's copy of the id", inputs=[_dut_input(V2_RTL)],
    )
    _add_record(
        repo, "20260101-000000-abc1234", None,
        "fixture: live same-id record in another experiment",
        experiment="other",
    )


def case_same_id_superseded_in_each_experiment(repo: Path) -> None:
    """The collision fixture once `other`'s copy has a successor of its own:
    both same-id records are frozen history and the run passes."""
    case_same_id_superseded_only_in_another_experiment(repo)
    _add_record(
        repo, "20260104-000000-abc1234", "20260101-000000-abc1234",
        "fixture: supersede other's copy of the id too",
        inputs=[_dut_input(V2_RTL)], experiment="other",
    )


def case_supersedes_bullet_matches_meta(repo: Path) -> None:
    """Control for the bullet-vs-meta cross-check: a two-id list in the
    metadata with a bullet that names both (plus free trailing prose, the
    shape committed records actually carry) must pass."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        ["20260101-000000-abc1234", "20260115-000000-abc1234"],
        "fixture: bullet names both meta ids",
        supersedes_bullet=(
            "`20260101-000000-abc1234`, `20260115-000000-abc1234` "
            "(freshness rerun)"
        ),
    )


def case_supersedes_bullet_understates(repo: Path) -> None:
    """The bullet names only one of the two ids the metadata lists -- the
    prose understates what the record retires, which nothing else catches."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        ["20260101-000000-abc1234", "20260115-000000-abc1234"],
        "fixture: bullet names only one meta id",
        supersedes_bullet="20260101-000000-abc1234 (freshness rerun)",
    )


def case_supersedes_bullet_overstates(repo: Path) -> None:
    """The metadata says the record supersedes nothing, but the bullet names
    an id -- the prose claims a retirement the machine-readable half does
    not make (and the freshness exemption therefore does not see)."""
    _add_record(
        repo,
        "20260117-000000-abc1234",
        None,
        "fixture: bullet names an id the meta does not",
        supersedes_bullet="20260101-000000-abc1234",
    )


def case_supersedes_bullet_negation_exempt(repo: Path) -> None:
    """Committed records legitimately name records they explicitly do NOT
    retire (frozen history; see sta-corner-sweep/20260923-093000-28a7c96).
    An id after a `does **not** supersede` cue is commentary, not a claim,
    and must not fail the cross-check."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        ["20260101-000000-abc1234"],
        "fixture: bullet negates a non-target id",
        supersedes_bullet=(
            "20260101-000000-abc1234 -- deliberately does **not** supersede "
            "`20260115-000000-abc1234`"
        ),
    )


def case_supersedes_bullet_negates_meta_id(repo: Path) -> None:
    """An id after a `does **not** supersede` cue is commentary, not a
    claim, so it cannot satisfy a metadata `supersedes` entry."""
    _add_record(
        repo,
        "20260118-000000-abc1234",
        "20260101-000000-abc1234",
        "fixture: bullet negates the id the meta claims to supersede",
        supersedes_bullet=(
            "none -- deliberately does **not** supersede "
            "`20260101-000000-abc1234`"
        ),
    )


def case_supersedes_bullet_wrapped_continuation(repo: Path) -> None:
    """A bullet whose first line has ids and whose ids continue on an
    indented line must be read whole: metadata naming both passes."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        ["20260101-000000-abc1234", "20260115-000000-abc1234"],
        "fixture: wrapped bullet names both",
        supersedes_bullet="20260101-000000-abc1234,\n  20260115-000000-abc1234",
    )


def case_supersedes_bullet_wrapped_understates(repo: Path) -> None:
    """Metadata lists only the first id of a wrapped two-id bullet."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        "20260101-000000-abc1234",
        "fixture: wrapped bullet continuation id missing from meta",
        supersedes_bullet="20260101-000000-abc1234,\n  20260115-000000-abc1234",
    )


def case_supersedes_bullet_affirms_after_negation(repo: Path) -> None:
    """`Does not supersede A. Supersedes B.` claims B; null metadata fails."""
    _write_record(repo, "20260115-000000-abc1234", None)
    _add_record(
        repo,
        "20260116-000000-abc1234",
        None,
        "fixture: affirmative claim after a negated sentence",
        supersedes_bullet=(
            "Does not supersede `20260101-000000-abc1234`. "
            "Supersedes `20260115-000000-abc1234`."
        ),
    )


def case_supersedes_bullet_affirm_then_later_negated(repo: Path) -> None:
    """The negation exemption is per occurrence: an id affirmed first and
    mentioned after a negation cue later still counts as claimed."""
    _add_record(
        repo,
        "20260116-000000-abc1234",
        "20260101-000000-abc1234",
        "fixture: affirmed id also appears in a later negated mention",
        supersedes_bullet=(
            "`20260101-000000-abc1234` -- though it does not supersede "
            "`20260101-000000-abc1234`'s sibling"
        ),
    )


def case_supersedes_bullet_affirm_and_negate_null_meta(repo: Path) -> None:
    """`Supersedes A. This does not supersede A.` with null meta must fail:
    the prose affirmatively retires A and the metadata does not."""
    _add_record(
        repo,
        "20260116-000000-abc1234",
        None,
        "fixture: affirmed and negated same id, meta null",
        supersedes_bullet=(
            "Supersedes `20260101-000000-abc1234`. "
            "This does not supersede `20260101-000000-abc1234`."
        ),
    )


def case_new_record_is_a_pure_addition(repo: Path) -> None:
    """Adding a record must NOT trip the append-only check -- otherwise the
    convention would forbid the very thing it exists to allow."""
    _add_record(repo, "20260105-000000-abc1234", None, "fixture: add a new record")


def case_mixed_diff_keeps_pathname_whitespace(repo: Path) -> None:
    """A modification, a rename and an addition in one diff: each violation
    names its file exactly, including the trailing space on the last one the
    filtered diff lists (PR #1457 review)."""
    artifacts = repo / "verification" / "records" / "demo" / "artifacts"
    artifacts.mkdir(parents=True)
    (artifacts / "moved").write_text("moved\n", encoding="utf-8")
    for name in ("result", "result "):
        (artifacts / name).write_text("before\n", encoding="utf-8")
    _commit_all(repo, "fixture: commit artifacts")
    _git(repo, "update-ref", BASE_REF, "HEAD")
    # The linter honours this setting; pin it so the rename case is exercised
    # whatever the user's global config says.
    _git(repo, "config", "diff.renames", "true")

    (artifacts / "moved").rename(artifacts / "moved-to")
    for name in ("result", "result "):
        (artifacts / name).write_text("after\n", encoding="utf-8")
    (artifacts / "z").write_text("new\n", encoding="utf-8")
    _commit_all(repo, "fixture: edit, rename and add")


def case_edited_unusual_pathnames(repo: Path) -> None:
    """Edits to artifacts whose names could collide or split once decoded and
    printed: each gets its own one-line, ASCII diagnostic (PR #1457 reviews).

    Both commits are built through the index, never the working tree: some
    filesystems (macOS) refuse a non-UTF-8 filename."""
    prefix = b"verification/records/demo/artifacts/"
    names = (b"byte-\xff", b"byte-\\xff", b"end-\r", b"end-\n", "caf\u00e9".encode())

    def commit(content: bytes, message: str) -> None:
        blob = subprocess.run(
            ["git", "hash-object", "-w", "--stdin"],
            cwd=repo,
            input=content,
            capture_output=True,
            check=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "update-index", "-z", "--index-info"],
            cwd=repo,
            input=b"".join(b"100644 %s\t%s%s\0" % (blob, prefix, name) for name in names),
            capture_output=True,
            check=True,
        )
        _git(repo, "commit", "--quiet", "-m", message)

    commit(b"before\n", "fixture: commit artifacts")
    _git(repo, "update-ref", BASE_REF, "HEAD")
    commit(b"after\n", "fixture: edit artifacts")


CASES = [
    # (name, mutation, expected_exit, expected_substring(s), [base ref])
    # A tuple of substrings must all appear; the optional 5th element is the
    # `--base-ref` value the case runs with (default: `BASE_REF`).
    # Positive control (an untouched fixture must pass, or every negative case
    # below would pass for the wrong reason): the nested-copy run in
    # `check_nested_copy_resolves_toplevel` lints the unchanged seed with the
    # same flags and requires exit 0 plus the PASS footer.
    (
        "record missing a required prose field fails",
        case_missing_required_field,
        1,
        "missing required field bullet `- **Claim**:`",
    ),
    (
        "record missing a required provenance key fails",
        case_missing_required_meta_key,
        1,
        "provenance missing required key `klt_version`",
    ),
    (
        "edited existing record fails (append-only)",
        case_edited_existing_record,
        1,
        "append-only violation",
    ),
    (
        "committed edit that drops the metadata block reports it and the edit",
        case_committed_edit_drops_meta_block,
        1,
        ("missing `<!-- record-meta ... -->` block", "append-only violation"),
    ),
    (
        "committed edit that breaks the metadata JSON reports it and the edit",
        case_committed_edit_breaks_meta_json,
        1,
        ("record-meta block is not valid JSON", "append-only violation"),
    ),
    (
        "committed edit that makes the metadata an array reports it, the next record and the edit",
        case_committed_edit_makes_meta_an_array,
        1,
        (
            "20260101-000000-abc1234.md: record-meta block must be a JSON object",
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            # the one schema finding, plus the edit
            "FAIL: 2 record-lint error(s)",
        ),
    ),
    (
        "records that cannot be read are each reported, then the next record and the edit",
        case_unreadable_records_reported_run_goes_on,
        1,
        (
            "20260101-000000-abc1234.md: record cannot be read from the working tree "
            "('utf-8' codec can't decode byte 0xff in position ",
            f"20260102-000000-abc1234.md: record {DIRECTORY_UNREADABLE}",
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            # the two failed reads, plus the edit
            "FAIL: 3 record-lint error(s)",
        ),
    ),
    (
        "an empty metadata object is an object: its missing keys are reported",
        case_empty_meta_object_reports_missing_keys,
        1,
        (
            f"{LATER_RECORD}.md: record-meta missing required key `record_id`",
            "OK: no append-only violations",
            # five missing keys, a `record_id` that disagrees with the
            # filename, four missing provenance keys and no `inputs`
            "FAIL: 11 record-lint error(s)",
        ),
    ),
    (
        "committed edit that nulls provenance reports it, the next record and the edit",
        case_committed_edit_nulls_provenance,
        1,
        (
            "20260101-000000-abc1234.md: record-meta `provenance` must be an object",
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            # `provenance` is not an object, its four keys are missing and so
            # is `inputs`: six schema findings, plus the edit.
            "FAIL: 7 record-lint error(s)",
        ),
    ),
    (
        "a null input and a directory beside a stale one report all three, "
        "the next record and the edit",
        case_committed_edit_adds_null_and_directory_inputs_beside_stale,
        1,
        (
            f"20260101-000000-abc1234.md: {MALFORMED_INPUT}",
            f"20260101-000000-abc1234.md: input `rtl` {DIRECTORY_UNREADABLE}",
            stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, V2_RTL),
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            # the null entry, the directory, the stale digest and the edit
            "FAIL: 4 record-lint error(s)",
        ),
    ),
    (
        "a superseded record's malformed input is reported, its stale sibling exempt",
        case_superseded_record_keeps_input_schema_check,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUT}",
            "OK: no append-only violations",
            # the one error is the malformed entry: nothing went stale
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "a record's stale digest is reported after all of its schema findings",
        case_stale_digest_follows_schema_findings,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUT}",
            f"{LATER_RECORD}.md: missing required field bullet `- **Claim**:`",
            # the stale digest closes the record's block: the append-only
            # section starts right after it
            stale_diagnostic(LATER_RECORD, V2_RTL, DUMMY_RTL)
            + " (source changed since this record; mint a new record)\n"
            "\n== append-only check ==",
            "FAIL: 3 record-lint error(s)",
        ),
    ),
    (
        "an input with an empty content_hash is a schema finding, not skipped",
        case_empty_input_hash_fails,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUT}",
            "OK: no append-only violations",
            # the one error is the entry: it was not compared, nothing went stale
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "an input with a whitespace-only content_hash is a schema finding",
        case_blank_input_hash_fails,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUT}",
            "OK: no append-only violations",
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "provenance.inputs that is not a list is one schema finding, not a crash",
        case_non_list_inputs_fail,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUTS}",
            "OK: no append-only violations",
            # the one error is the container: it has no entries to report
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "a list-valued input path beside a stale one reports both, the next record and the edit",
        case_list_valued_input_path_beside_stale,
        1,
        (
            f"20260101-000000-abc1234.md: {MALFORMED_INPUT}",
            stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, V2_RTL),
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            "FAIL: 3 record-lint error(s)",
        ),
    ),
    (
        "a superseded record's empty input hash is reported, its stale sibling exempt",
        case_superseded_record_keeps_input_value_check,
        1,
        (
            f"{LATER_RECORD}.md: {MALFORMED_INPUT}",
            "OK: no append-only violations",
            # the one error is the entry: nothing went stale
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "deleted existing record fails (append-only)",
        case_deleted_existing_record,
        1,
        "append-only violation",
    ),
    (
        "mixed diff reports each violated path exactly (append-only)",
        case_mixed_diff_keeps_pathname_whitespace,
        1,
        (
            "`R100` on verification/records/demo/artifacts/moved, "
            "verification/records/demo/artifacts/moved-to relative to",
            "`M` on verification/records/demo/artifacts/result relative to",
            "`M` on verification/records/demo/artifacts/result  relative to",
            "FAIL: 3 record-lint error(s)",
        ),
    ),
    (
        "unusual pathnames are reported distinctly, one line each (append-only)",
        case_edited_unusual_pathnames,
        1,
        (
            *(
                f'`M` on "verification/records/demo/artifacts/{quoted}" relative to'
                for quoted in (
                    r"byte-\377",
                    r"byte-\\xff",
                    r"end-\r",
                    r"end-\n",
                    r"caf\303\251",
                )
            ),
            "FAIL: 5 record-lint error(s)",
        ),
    ),
    (
        "superseded record is exempt from hash freshness",
        case_superseded_record_exempt_from_freshness,
        0,
        "PASS: all records valid",
    ),
    (
        "a cited input missing from the working tree is reported by each record citing it",
        case_missing_input_reported_per_record,
        1,
        (
            "20260101-000000-abc1234.md: input `rtl/dut.v` no longer exists in the working tree",
            "20260120-000000-abc1234.md: input `rtl/dut.v` no longer exists in the working tree",
        ),
    ),
    (
        "a directory at a cited input's path is reported by each record citing it",
        case_unreadable_input_reported_per_record,
        1,
        (
            f"20260101-000000-abc1234.md: input `rtl/dut.v` {DIRECTORY_UNREADABLE}",
            f"20260120-000000-abc1234.md: input `rtl/dut.v` {DIRECTORY_UNREADABLE}",
            "OK: no append-only violations",
            "FAIL: 2 record-lint error(s)",
        ),
    ),
    (
        "an input path no file can have is reported, its stale sibling too",
        case_input_path_no_file_can_have,
        1,
        (
            # the reason after it is the interpreter's own wording
            f"{LATER_RECORD}.md: input `rtl/\\x00dut.v` cannot be read from the working tree (",
            stale_diagnostic(LATER_RECORD, V2_RTL, DUMMY_RTL),
            "OK: no append-only violations",
            "FAIL: 2 record-lint error(s)",
        ),
    ),
    (
        "malformed record id fails",
        case_bad_record_id_grammar,
        1,
        "is not a valid record-id",
    ),
    (
        "malformed record id without metadata reports both",
        case_bad_record_id_without_metadata,
        1,
        ("is not a valid record-id", "missing `<!-- record-meta ... -->` block"),
    ),
    (
        "malformed record ids in unusual filenames each fail, then the next record and the edit",
        case_bad_record_ids_in_unusual_filenames,
        1,
        (
            *(
                f"FAIL: verification/records/demo/records/{shown}.md\n"
                for _, shown in UNUSUAL_BAD_RECORD_IDS
            ),
            *(
                f"filename `{shown}.md` is not a valid record-id\n"
                for _, shown in UNUSUAL_BAD_RECORD_IDS
            ),
            LATER_RECORD_OK,
            SEED_RECORD_EDITED,
            # One finding per filename plus the edit. Only a run that reached
            # its end prints the footer, so no name raised.
            "FAIL: 6 record-lint error(s)",
        ),
    ),
    (
        "a non-ASCII metadata record id is reported escaped",
        case_non_ascii_metadata_id,
        1,
        (
            r"record_id `2026010\uff12-000000-abc1234` disagrees with filename",
            "FAIL: 1 record-lint error(s)",
        ),
    ),
    (
        "seven invalid supersedes values each fail with their own diagnostic",
        case_invalid_supersedes,
        1,
        (
            *(f"{rid}.md: {reason}" for rid, _, reason in INVALID_SUPERSEDES),
            # the append-only check is clean, so all seven errors are the records'
            "OK: no append-only violations",
            "FAIL: 7 record-lint error(s)",
        ),
    ),
    (
        "empty list supersedes passes (treated as none)",
        case_empty_list_supersedes,
        0,
        "PASS: all records valid",
    ),
    (
        "record named only inside a list is exempt from freshness",
        case_list_supersedes_exempts_freshness,
        0,
        "PASS: all records valid",
    ),
    (
        "a malformed supersedes names no exemption: the stale record still fails",
        case_malformed_supersedes_exempts_nothing,
        1,
        (
            "`none` is not valid inside a supersedes list",
            stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, DUMMY_RTL + "// v3\n"),
        ),
    ),
    (
        "a successor that cannot be read names no exemption: the stale record still fails",
        case_unreadable_successor_exempts_nothing,
        1,
        (
            stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, V2_RTL),
            f"{LATER_RECORD}.md: record cannot be read from the working tree (",
            "OK: no append-only violations",
            # the stale digest and the failed read
            "FAIL: 2 record-lint error(s)",
        ),
    ),
    (
        "a successor in another experiment does not exempt a same-id record",
        case_same_id_superseded_only_in_another_experiment,
        1,
        (
            stale_diagnostic(
                "20260101-000000-abc1234", DUMMY_RTL, V2_RTL, experiment="other"
            ),
            "OK:   verification/records/demo/records/20260101-000000-abc1234.md",
        ),
    ),
    (
        "a same-id record is exempt once its own experiment supersedes it",
        case_same_id_superseded_in_each_experiment,
        0,
        "PASS: all records valid",
    ),
    (
        "supersedes bullet naming both meta ids with trailing prose passes",
        case_supersedes_bullet_matches_meta,
        0,
        "PASS: all records valid",
    ),
    (
        "supersedes bullet missing a meta id fails",
        case_supersedes_bullet_understates,
        1,
        "does not name meta supersedes id(s) 20260115-000000-abc1234",
    ),
    (
        "supersedes bullet naming an id the meta does not fails",
        case_supersedes_bullet_overstates,
        1,
        "which the record-meta `supersedes` does not",
    ),
    (
        "supersedes bullet id after a negation cue is exempt",
        case_supersedes_bullet_negation_exempt,
        0,
        "PASS: all records valid",
    ),
    (
        "supersedes bullet negating a meta id fails",
        case_supersedes_bullet_negates_meta_id,
        1,
        "does not name meta supersedes id(s) 20260101-000000-abc1234",
    ),
    (
        "wrapped supersedes bullet naming both meta ids passes",
        case_supersedes_bullet_wrapped_continuation,
        0,
        "PASS: all records valid",
    ),
    (
        "wrapped supersedes bullet continuation id missing from meta fails",
        case_supersedes_bullet_wrapped_understates,
        1,
        "names 20260115-000000-abc1234, which the record-meta `supersedes` does not",
    ),
    (
        "supersedes bullet affirming an id after a negated sentence fails",
        case_supersedes_bullet_affirms_after_negation,
        1,
        "names 20260115-000000-abc1234, which the record-meta `supersedes` does not",
    ),
    (
        "supersedes bullet affirming an id then negating it later still claims it",
        case_supersedes_bullet_affirm_then_later_negated,
        0,
        "PASS: all records valid",
    ),
    (
        "supersedes bullet affirming and negating an id with null meta fails",
        case_supersedes_bullet_affirm_and_negate_null_meta,
        1,
        "names 20260101-000000-abc1234, which the record-meta `supersedes` does not",
    ),
    (
        "adding a new record is allowed",
        case_new_record_is_a_pure_addition,
        0,
        "no append-only violations",
    ),
]


def merge_queue_cases(seed_sha: str) -> list[tuple]:
    """Merge-queue cases (issue #390), in the shape of `CASES` rows: the 5th
    element is the `--base-ref` value the case runs with, standing in for the
    base-selection `if` in ci.yml's records job. `seed_sha` is the fixture
    base as an explicit full sha."""
    return [
        (
            "explicit-sha base (merge_group shape) passes a clean repo",
            None,
            0,
            "no append-only violations",
            seed_sha,
        ),
        (
            "explicit-sha base (merge_group shape) still catches an edit",
            case_edited_existing_record,
            1,
            "append-only violation",
            seed_sha,
        ),
        (
            "empty merge-group base fails closed",
            None,
            1,
            "could not resolve base ref",
            "",
        ),
        (
            "unresolvable merge-group base sha fails closed",
            None,
            1,
            "could not resolve base ref",
            "0" * 40,
        ),
    ]


def check_nested_copy_resolves_toplevel(repo: Path) -> list[str]:
    """The linter and `_repo_utils.py`, copied into the repo's
    `verification/common/` (a vendored copy, one directory deeper than the
    pair sits here), must still lint the enclosing repo -- not a directory
    a fixed number of levels above the copy -- and `$REPO_ROOT` must
    override."""
    problems = []
    nested = vendor_nested_copies(repo, LINTER, REPO_UTILS)
    # A root with no records dir: linting it fails, so each probe below
    # shows which root its child resolved.
    empty = repo.parent / "empty"
    empty.mkdir()

    # Run from outside the repo: git toplevel comes from the script's own
    # directory, not the caller's cwd, and the enclosing repo is linted.
    # The caller's own $REPO_ROOT names the empty root meanwhile, so a pass
    # also shows `run_linter` kept an inherited root from the child.
    with mock.patch.dict(os.environ, {"REPO_ROOT": str(empty)}):
        rc, out = run_linter(repo.parent, script=nested / "check_records.py")
    if (
        rc != 0
        or "verification/records/demo/records/20260101-000000-abc1234.md" not in out
        or "PASS: all records valid" not in out
    ):
        problems.append(f"nested copy run from outside the repo failed (exit {rc}): {out.strip()}")
    # $REPO_ROOT beats the git lookup: handing the child that root
    # explicitly must fail, proving the override is honoured.
    rc, out = run_linter(repo, script=nested / "check_records.py", root=empty)
    if rc == 0:
        problems.append("REPO_ROOT override was ignored (lint passed against an empty root)")
    return problems


COUNTING_DRIVER = """\
import sys
from pathlib import Path

import check_records as linter

reads, parses = [], []
normalizes = 0
read_text, extract_meta_block = Path.read_text, linter._extract_meta_block
normalize_supersedes = linter.normalize_supersedes


def counting_read_text(self, *args, **kwargs):
    if self.suffix == ".md" and self.parent.name == "records":
        reads.append(self.name)
    return read_text(self, *args, **kwargs)


def counting_extract_meta_block(text, path):
    parses.append(path.name)
    return extract_meta_block(text, path)


def counting_normalize_supersedes(value):
    global normalizes
    normalizes += 1
    return normalize_supersedes(value)


Path.read_text = counting_read_text
linter._extract_meta_block = counting_extract_meta_block
linter.normalize_supersedes = counting_normalize_supersedes
status = linter.main()
print("RECORD_READS=" + ",".join(reads))
print("META_PARSES=" + ",".join(parses))
print("SUPERSEDES_NORMALIZES=" + str(normalizes))
sys.exit(status)
"""

# Valid JSON that is not an object, one of each kind a block could hold in
# an object's place -- falsy and truthy alike (issue #1875).
NON_OBJECT_META = ([], [{}], "", "none", 0, 1.5, True, False, None)


def _non_object_meta_records():
    """One `MALFORMED_RECORDS` row per `NON_OBJECT_META` value. The rows
    share a message, so each names its own record."""
    for day, value in enumerate(NON_OBJECT_META, start=6):
        rid = f"202601{day:02d}-000000-abc1234"
        yield rid, _set_meta(value), f"{rid}.md: record-meta block must be a JSON object"


# (record id, how its metadata is malformed, the diagnostic the linter reports)
MALFORMED_RECORDS = (
    ("20260103-000000-abc1234", _strip_meta_block, "missing `<!-- record-meta ... -->` block"),
    ("20260104-000000-abc1234", _break_meta_json, "record-meta block is not valid JSON"),
    *_non_object_meta_records(),
)

# (record id, its malformed `supersedes` value, the diagnostic the linter reports)
MALFORMED_SUPERSEDES = (
    (
        "20260105-000000-abc1234",
        ["20260101-000000-abc1234", "none"],
        "`none` is not valid inside a supersedes list",
    ),
)


def check_each_record_read_parsed_normalized_once(repo: Path) -> list[str]:
    """Every tracked record is read and its metadata parsed exactly once per
    invocation -- including a record whose metadata is malformed: its
    diagnostic is kept from that one attempt and reused, not re-derived by
    each later pass reading and parsing the file again -- and `supersedes`
    is normalized exactly once per record with a metadata object, the
    record with a malformed field included: its diagnostic is kept from that
    one attempt and reused by the schema check and the freshness-exemption
    index alike. `COUNTING_DRIVER` is written beside the copied linter so
    its `import check_records` resolves to that copy, then run with the
    linter's own flags."""
    problems = []
    _write_record(repo, "20260102-000000-abc1234", "20260101-000000-abc1234")
    for rid, corrupt, _ in MALFORMED_RECORDS:
        _write_record(repo, rid, None, corrupt=corrupt)
    for rid, value, _ in MALFORMED_SUPERSEDES:
        _write_record(repo, rid, value)
    _commit_all(repo, "fixture: read/parse counter records")

    driver = repo / "verification" / "count_record_reads.py"
    driver.write_text(COUNTING_DRIVER, encoding="utf-8")
    exit_code, output = run_linter(repo, script=driver)
    if exit_code != 1:
        problems.append(
            f"instrumented run exited {exit_code}, expected 1 "
            f"({len(MALFORMED_RECORDS) + len(MALFORMED_SUPERSEDES)} malformed "
            f"records): {output.strip()}"
        )
    for _, _, diagnostic in MALFORMED_RECORDS + MALFORMED_SUPERSEDES:
        if diagnostic not in output:
            problems.append(f"output missing {diagnostic!r}")

    counted = dict(
        line.split("=", 1)
        for line in output.splitlines()
        if line.startswith(("RECORD_READS=", "META_PARSES=", "SUPERSEDES_NORMALIZES="))
    )
    records_dir = repo / "verification" / "records" / "demo" / "records"
    expected = sorted(path.name for path in records_dir.glob("*.md"))
    for key in ("RECORD_READS", "META_PARSES"):
        seen = sorted(name for name in counted.get(key, "").split(",") if name)
        if seen != expected:
            problems.append(
                f"{key.replace('_', ' ').lower()}: {seen}; "
                f"expected each of {expected} exactly once"
            )
    # A record without a metadata object has no `supersedes` to normalize;
    # every record with one is normalized exactly once.
    readable = len(expected) - len(MALFORMED_RECORDS)
    if counted.get("SUPERSEDES_NORMALIZES") != str(readable):
        problems.append(
            f"supersedes normalizations: {counted.get('SUPERSEDES_NORMALIZES')}; "
            f"expected exactly one for each of the {readable} record(s) "
            f"with readable metadata"
        )
    return problems


HASH_COUNTING_DRIVER = """\
import sys

import check_records as linter

hashes = []
sha256_of = linter.sha256_of


def counting_sha256_of(path, *args, **kwargs):
    hashes.append(path.name)
    return sha256_of(path, *args, **kwargs)


linter.sha256_of = counting_sha256_of
linter.main()
print("FIRST_RUN_HASHES=" + ",".join(hashes))

source = linter.REPO_ROOT / "rtl" / "dut.v"
source.write_text(source.read_text(encoding="utf-8") + "// v3\\n", encoding="utf-8")
hashes.clear()
status = linter.main()
print("SECOND_RUN_HASHES=" + ",".join(hashes))
sys.exit(status)
"""


def check_shared_input_hashed_once_per_run(repo: Path) -> list[str]:
    """A provenance input several live records cite is hashed once per
    invocation, and only the digest is shared: each record is still compared
    against its own recorded hash and keeps its own diagnostic. The fixture's
    record was minted against the committed RTL and a second live record
    against a later revision (the semantic-merge shape
    `verification/README.md` describes), so with that revision checked out the
    first is stale and the second fresh; once the driver edits the source
    again, both are stale. `HASH_COUNTING_DRIVER` calls the shipped `main()`
    twice in one process to prove the lookup is per invocation: the second
    call must hash the edited file again, not reuse the first call's digest.
    That edit is then committed and the stock CLI run on it: it must pass the
    append-only check and fail with exactly the two records' diagnostics."""
    problems = []
    (repo / "rtl" / "dut.v").write_text(V2_RTL, encoding="utf-8")
    _add_record(
        repo, "20260119-000000-abc1234", None,
        "fixture: record minted against v2", inputs=[_dut_input(V2_RTL)],
    )

    driver = repo / "verification" / "count_input_hashes.py"
    driver.write_text(HASH_COUNTING_DRIVER, encoding="utf-8")
    exit_code, output = run_linter(repo, script=driver)
    if exit_code != 1:
        problems.append(
            f"instrumented run exited {exit_code}, expected 1 "
            f"(two stale records after the edit): {output.strip()}"
        )

    counted = dict(
        line.split("=", 1)
        for line in output.splitlines()
        if line.startswith(("FIRST_RUN_HASHES=", "SECOND_RUN_HASHES="))
    )
    for key in ("FIRST_RUN_HASHES", "SECOND_RUN_HASHES"):
        seen = [name for name in counted.get(key, "").split(",") if name]
        if seen != ["dut.v"]:
            problems.append(
                f"{key.replace('_', ' ').lower()}: {seen}; "
                f"expected rtl/dut.v hashed exactly once"
            )

    minted_later = record_path(repo, "demo", "20260119-000000-abc1234")
    both_stale = (
        stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, V3_RTL),
        stale_diagnostic("20260119-000000-abc1234", V2_RTL, V3_RTL),
    )
    for substring in (
        # first invocation: the early record is stale, the later one fresh
        "FAIL: 1 record-lint error(s)",
        stale_diagnostic("20260101-000000-abc1234", DUMMY_RTL, V2_RTL),
        f"OK:   {minted_later.relative_to(repo)}",
        # second invocation: both stale against the edited file
        "FAIL: 2 record-lint error(s)",
        *both_stale,
    ):
        if substring not in output:
            problems.append(f"output missing {substring!r}")

    # Commit the edited source alone: the driver stays out of the index.
    _git(
        repo, "commit", "--quiet", "-m", "fixture: change the shared source again",
        "--", "rtl/dut.v",
    )
    exit_code, output = run_linter(repo)
    if exit_code != 1:
        problems.append(
            f"committed-v3 run exited {exit_code}, expected 1: {output.strip()}"
        )
    for substring in (
        "OK: no append-only violations",
        "FAIL: 2 record-lint error(s)",
        *both_stale,
    ):
        if substring not in output:
            problems.append(f"committed-v3 output missing {substring!r}")
    return problems


UNLINK_AFTER_HASH_DRIVER = """\
import sys

import check_records as linter

sha256_of = linter.sha256_of


def sha256_of_then_unlink(path, *args, **kwargs):
    digest = sha256_of(path, *args, **kwargs)
    path.unlink()
    return digest


linter.sha256_of = sha256_of_then_unlink
sys.exit(linter.main())
"""


def check_input_deleted_after_hashing_is_reported(repo: Path) -> list[str]:
    """Sharing a digest does not share the verdict that the file is there.
    Two live records cite the committed RTL and both recorded its hash.
    `UNLINK_AFTER_HASH_DRIVER` deletes the file as soon as the first record
    has hashed it: that record read the bytes it recorded and passes, while
    the second, which reuses the digest, must still report the file gone
    rather than pass on a digest alone (issue #1898)."""
    _add_record(
        repo, "20260120-000000-abc1234", None, "fixture: second record citing the RTL",
    )
    driver = repo / "verification" / "unlink_after_hash.py"
    driver.write_text(UNLINK_AFTER_HASH_DRIVER, encoding="utf-8")
    exit_code, output = run_linter(repo, script=driver)

    problems = []
    if exit_code != 1:
        problems.append(f"exit {exit_code}, expected 1: {output.strip()}")
    if (repo / "rtl" / "dut.v").exists():
        problems.append("fixture did not delete rtl/dut.v: the driver never hashed it")
    for substring in (
        "OK:   verification/records/demo/records/20260101-000000-abc1234.md",
        "20260120-000000-abc1234.md: input `rtl/dut.v` no longer exists in the working tree",
        "OK: no append-only violations",
        "FAIL: 1 record-lint error(s)",
    ):
        if substring not in output:
            problems.append(f"output missing {substring!r}")
    return problems


SEARCH_COUNTING_DRIVER = """\
import check_records as linter

searched = []
list_wrap_re = linter._LIST_WRAP_RE


class CountingPattern:
    def search(self, value):
        searched.append(value)
        return list_wrap_re.search(value)


linter._LIST_WRAP_RE = CountingPattern()
fields = linter._extract_prose_fields(
    "- **Inline**: first,\\n  second\\n  prose one\\n  prose, and\\n"
    "- **Empty**:\\n  alpha\\n  beta\\n"
)
print("FIELDS=" + repr(fields))
print("SEARCHED=" + repr(searched))
"""


def check_list_separator_search_stops_at_first_miss(repo: Path) -> list[str]:
    """Once a line of an inline field ends without a list separator, the prose
    after it is skipped without searching again, even if it ends in one. A
    bullet with no inline text takes its whole block and searches nothing."""
    driver = repo / "verification" / "count_separator_searches.py"
    driver.write_text(SEARCH_COUNTING_DRIVER, encoding="utf-8")
    exit_code, output = run_linter(repo, script=driver)
    fields = {"Inline": "first, second", "Empty": "alpha beta"}
    problems = []
    if exit_code != 0:
        problems.append(f"instrumented run exited {exit_code}: {output.strip()}")
    for substring in (f"FIELDS={fields!r}", f"SEARCHED={['first,', 'second']!r}"):
        if substring not in output:
            problems.append(f"output missing {substring!r}: {output.strip()}")
    return problems


def check_unmerged_record_linted_once(repo: Path) -> list[str]:
    """A record left unmerged in the index is listed by git once per stage;
    it must still be counted and diagnosed once, and the append-only check
    must still run."""
    rid = "20260102-000000-abc1234"
    _write_record(repo, rid, None, omit_field="Claim")
    path = record_path(repo, "demo", rid).relative_to(repo).as_posix()
    blob = _git(repo, "hash-object", "-w", path).strip()
    subprocess.run(
        ["git", "update-index", "--index-info"],
        cwd=repo,
        input="".join(f"100644 {blob} {stage}\t{path}\n" for stage in (1, 2, 3)),
        text=True,
        check=True,
    )

    problems = []
    staged = _git(repo, "ls-files", "--", path).splitlines()
    if staged != [path] * 3:
        problems.append(f"fixture is not unmerged: ls-files gave {staged}")
    exit_code, output = run_linter(repo)
    if exit_code != 1:
        problems.append(f"exit {exit_code}, expected 1: {output.strip()}")
    for substring in (
        "== linting 2 record(s) ==",
        "== append-only check ==",
        "FAIL: 1 record-lint error(s)",
    ):
        if substring not in output:
            problems.append(f"output missing {substring!r}")
    for substring in (f"FAIL: {path}", "missing required field bullet `- **Claim**:`"):
        if output.count(substring) != 1:
            problems.append(f"{substring!r} appears {output.count(substring)} times")
    return problems


EXTRA_CHECKS = [
    (
        "a record unmerged in the index is linted once",
        check_unmerged_record_linted_once,
    ),
    (
        "the list-separator search stops at a field's first miss",
        check_list_separator_search_stops_at_first_miss,
    ),
    (
        "nested copy resolves the repo root via git; REPO_ROOT overrides",
        check_nested_copy_resolves_toplevel,
    ),
    (
        "each record is read, parsed and its supersedes normalized once per run",
        check_each_record_read_parsed_normalized_once,
    ),
    (
        "an input shared by several live records is hashed once per run",
        check_shared_input_hashed_once_per_run,
    ),
    (
        "an input deleted after it was hashed is reported by the next record citing it",
        check_input_deleted_after_hashing_is_reported,
    ),
]


def main() -> int:
    if not LINTER.exists():
        print(f"FATAL: {LINTER} not found", file=sys.stderr)
        return 1
    if not REPO_UTILS.exists():
        print(f"FATAL: {REPO_UTILS} not found", file=sys.stderr)
        return 1

    failures = 0
    with tempfile.TemporaryDirectory(prefix="record-linter-selftest-") as basedir:
        base_repo = build_fixture_repo(Path(basedir))
        seed_sha = _git(base_repo, "rev-parse", BASE_REF).strip()
        cases = CASES + merge_queue_cases(seed_sha)
        print(f"== check_records.py self-test ({len(cases)} cases) ==")
        for name, mutate, expected_exit, expected_substring, *override in cases:
            with tempfile.TemporaryDirectory(prefix="record-linter-selftest-") as tmpdir:
                repo = copy_fixture_repo(base_repo, Path(tmpdir))
                if mutate is not None:
                    mutate(repo)
                base_ref = override[0] if override else BASE_REF
                exit_code, output = run_linter(repo, base_ref)

                problems = []
                if exit_code != expected_exit:
                    problems.append(f"exit {exit_code}, expected {expected_exit}")
                substrings = (
                    (expected_substring,) if isinstance(expected_substring, str) else expected_substring
                )
                for substring in substrings:
                    if substring not in output:
                        problems.append(f"output missing {substring!r}")

                if problems:
                    failures += 1
                    print(f"FAIL: {name}")
                    for problem in problems:
                        print(f"  - {problem}")
                    print("  --- linter output ---")
                    for line in output.splitlines():
                        print(f"  | {line}")
                else:
                    print(f"OK:   {name}")

        for name, check in EXTRA_CHECKS:
            with tempfile.TemporaryDirectory(prefix="record-linter-selftest-") as tmpdir:
                problems = check(copy_fixture_repo(base_repo, Path(tmpdir)))
            if problems:
                failures += 1
                print(f"FAIL: {name}")
                for problem in problems:
                    print(f"  - {problem}")
            else:
                print(f"OK:   {name}")

    print()
    total = len(cases) + len(EXTRA_CHECKS)
    if failures:
        print(f"FAIL: {failures}/{total} self-test case(s) did not behave as specified")
        return 1
    print(f"PASS: all {total} self-test cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
