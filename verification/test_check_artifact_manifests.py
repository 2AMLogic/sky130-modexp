#!/usr/bin/env python3
"""Self-test for `verification/check_artifact_manifests.py`.

Builds a throwaway directory per case, runs the real checker against it with
`--repo-root`, and asserts the exit code: a clean manifest and an empty root
pass; bad schema, non-`artifact:` uri, bucket / URL strings, and a committed
blob matching an entry's sha256 all fail. The directory is made a git repo only
for cases that exercise the collision scan; the empty-root and invalid-manifest
cases never reach git. A failing `run_case` must also print its expected
diagnostic: outside git a wrongly accepted manifest crashes the collision scan,
which exits 1 too.

The 64-digit rule covers the whole decoded `sha256` value (issue #1874): a
digest followed by a line feed is 65 characters, which no file's digest can
equal, so an entry carrying it would hide its own committed bytes from the
collision scan. That case runs with the blob tracked beside the manifest, so
accepting the value reports OK and exits 0 instead.

Decoding belongs to the check (issue #1871): the CLI hands it each file's
bytes, so a manifest that is not UTF-8 is a `FAIL` line naming the first bad
byte, and the manifests after it are still checked. `run_undecodable_case`
puts such a file ahead of one that is not JSON and expects both findings;
reading the file outside the check used to end the run at the first with a
traceback and no `FAIL` line. Two controls pin what text mode used to give:
UTF-8 beyond ASCII is accepted, and CR line endings still count as lines when
a syntax error is located.

`run_base_case` covers the merge-base scoping of the collision check: a base
commit, then a branch commit on top, with `--base-ref` pointing at the base.
A blob already present *unchanged* at the base does not collide; one
modified to match after the base does. A newly added file is covered by
`run_symlink_case` with `HEAD^` as the base: it has the same bytes as a file in
the base commit, so this also rejects a copy of legacy bytes to a new path. Its
fallback run shows that an unresolvable base ref checks every tracked file,
including a blob unchanged since the base. The fallback run also leaves the
added file unmerged in the index: each path is still reported once. The same
case replaces a symlink of the base with a matching regular file (issue #1893:
a type change, which an added / modified filter hid) and recreates a deleted
path untracked: the replacement is reported, the recreated file is not.

Usage: python3 verification/test_check_artifact_manifests.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from _check import FIXTURE_ADD, check, failures

CHECKER = Path(__file__).resolve().parent / "check_artifact_manifests.py"
BLOB = b"raw evidence bytes\n"
SHA = hashlib.sha256(BLOB).hexdigest()
GOOD = {
    "schema_version": 1,
    "entries": [{
        "sha256": SHA, "size": len(BLOB), "kind": "evidence",
        "producer": {"tool": "klt", "version": "0", "loom.repo": "o/r", "commit": None},
        "uri": f"artifact:evidence/o__r/{SHA[:2]}/{SHA}", "name": "r/a.jsonl",
    }],
}
IDENTITY = ["-c", "user.email=t@example.invalid", "-c", "user.name=test"]


def run_checker(root: Path, *, base_ref: str | None = None) -> subprocess.CompletedProcess[str]:
    """Run the checker CLI against `root`, capturing both streams as text."""
    argv = [sys.executable, str(CHECKER), "--repo-root", str(root)]
    if base_ref is not None:
        argv += ["--base-ref", base_ref]
    return subprocess.run(argv, capture_output=True, text=True)


def write_manifest(root: Path, data: str | bytes, name: str = "t.manifest.json") -> None:
    """Write `data` as the manifest file `name` the checker discovers under
    `root`. Text is written as UTF-8; bytes are written as given, so a case
    can hold a sequence no text encodes to."""
    d = root / "manifests" / "artifacts"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_bytes(data.encode("utf-8") if isinstance(data, str) else data)


def run_case(
    label: str,
    want_rc: int,
    manifest=None,
    raw=None,
    tracked: dict | None = None,
    want_fail: str | None = None,
    base_ref: str | None = None,
) -> None:
    """Run one case in its own directory. `tracked=None` leaves it a plain
    directory; a mapping (possibly empty) makes it a git repo with those files
    and the manifest staged, for cases that reach the collision scan.
    `want_fail` must appear in one of the checker's `FAIL` lines; `base_ref`,
    when given, is passed as `--base-ref`."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        if manifest is not None or raw is not None:
            write_manifest(root, raw if raw is not None else json.dumps(manifest))
        if tracked is not None:
            subprocess.run(["git", "init", "-q", "--template=", str(root)], check=True)
            for rel, data in tracked.items():
                (root / rel).write_bytes(data)
            subprocess.run(["git", "-C", str(root), *FIXTURE_ADD], check=True)
        proc = run_checker(root, base_ref=base_ref)
    rc = proc.returncode
    ok = rc == want_rc and (
        want_fail is None
        or any(line.startswith("FAIL ") and want_fail in line for line in proc.stdout.splitlines())
    )
    check(f"{label} (rc={rc}, want {want_rc})", ok)
    if not ok:
        print(proc.stdout + proc.stderr)


def run_undecodable_case(label: str) -> None:
    """Two bad manifests in one run (issue #1871): the first in the checker's
    sorted order is not UTF-8, the second is not JSON. Each must be reported
    under its own name with its own finding, and nothing may escape as a
    traceback. The exit code cannot tell the two outcomes apart: an uncaught
    exception exits 1 as well."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        write_manifest(root, b"\xff", "a.manifest.json")
        write_manifest(root, "{nope", "b.manifest.json")
        proc = run_checker(root)
    hits = [line for line in proc.stdout.splitlines() if line.startswith("FAIL ")]
    ok = (
        proc.returncode == 1
        and len(hits) == 2
        and hits[0] == "FAIL manifests/artifacts/a.manifest.json: not valid UTF-8 at byte 0"
        and hits[1].startswith("FAIL manifests/artifacts/b.manifest.json: not valid JSON: ")
        and "Traceback" not in proc.stderr
    )
    check(f"{label} (rc={proc.returncode}, want 1)", ok)
    if not ok:
        print(proc.stdout + proc.stderr)


def commit_all(git: list[str], message: str) -> None:
    """Stage everything with `FIXTURE_ADD` and commit it under `IDENTITY`."""
    subprocess.run(git + [*FIXTURE_ADD], check=True)
    subprocess.run(git + IDENTITY + ["commit", "-qm", message], check=True)


def run_base_case(
    label: str,
    want_rc: int,
    rel: str,
    base: bytes,
    replacement: bytes | None = None,
) -> None:
    """Commit `base` at `rel`, then commit the `GOOD` manifest on top (so `HEAD^`
    is the base), with `rel` overwritten by `replacement` if given, and run the
    checker with `--base-ref HEAD^`."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git = ["git", "-C", str(root)]
        subprocess.run(["git", "init", "-q", "--template=", "-b", "main", str(root)], check=True)
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base)
        commit_all(git, "base")

        if replacement is not None:
            path.write_bytes(replacement)
        write_manifest(root, json.dumps(GOOD))
        commit_all(git, "branch work")

        proc = run_checker(root, base_ref="HEAD^")
        rc = proc.returncode
    ok = rc == want_rc
    check(f"{label} (rc={rc}, want {want_rc})", ok)
    if not ok:
        print(proc.stdout + proc.stderr)


def run_symlink_case(label: str, *, base_ref: str) -> None:
    """A tracked symlink to matching but untracked bytes, beside three tracked
    regular matches: one unchanged since the base, a copy of its bytes added
    after it, and a symlink of the base replaced by a regular file (issue
    #1893: `git diff` reports that as a type change, `T`, which an added /
    modified filter left out). A path deleted after the base is recreated
    untracked. A `HEAD^` base reports the added copy and the replacement; any
    other ref must fall back and also report the unchanged file. The symlink
    and the recreated file are never reported.

    For the fallback run the added copy is also unmerged, in the index once per
    stage (1, 2, 3); it must still be reported once, in Git's order."""
    scoped = base_ref == "HEAD^"
    added = "a added.jsonl"
    replaced = "replaced.jsonl"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        git = ["git", "-C", str(root)]
        subprocess.run(["git", "init", "-q", "--template=", "-b", "main", str(root)], check=True)
        (root / "legacy.jsonl").write_bytes(BLOB)
        (root / "gone.jsonl").write_bytes(BLOB)
        (root / replaced).symlink_to("untracked.jsonl")
        commit_all(git, "base")

        write_manifest(root, json.dumps(GOOD))
        (root / added).write_bytes(BLOB)
        (root / "link.jsonl").symlink_to("untracked.jsonl")
        (root / replaced).unlink()
        (root / replaced).write_bytes(BLOB)
        (root / "gone.jsonl").unlink()
        commit_all(git, "branch work")
        (root / "untracked.jsonl").write_bytes(BLOB)
        (root / "gone.jsonl").write_bytes(BLOB)
        if not scoped:
            oid = subprocess.run(
                git + ["rev-parse", f"HEAD:{added}"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            entries = f"0 {'0' * len(oid)}\t{added}\n"  # drop stage 0
            entries += "".join(f"100644 {oid} {stage}\t{added}\n" for stage in (1, 2, 3))
            subprocess.run(git + ["update-index", "--index-info"], input=entries, text=True, check=True)

        proc = run_checker(root, base_ref=base_ref)
    hits = [line for line in proc.stdout.splitlines() if line.startswith("FAIL ")]
    names = [added, replaced] if scoped else [added, "legacy.jsonl", replaced]
    want = [f"FAIL {name} is committed but its bytes belong in the artifact store" for name in names]
    fell_back = "NOTICE: could not resolve base ref" in proc.stdout
    ok = proc.returncode == 1 and hits == want and fell_back != scoped
    check(f"{label} (rc={proc.returncode}, want 1)", ok)
    if not ok:
        print(proc.stdout + proc.stderr)


def mutated(fn) -> dict:
    m = copy.deepcopy(GOOD)
    fn(m)
    return m


def split_size_from_digest(m: dict) -> None:
    """Entry 0 keeps the blob's digest but under a wrong size; a second entry
    carries the blob's real size under a different digest."""
    other = "0" * 64
    m["entries"][0]["size"] = len(BLOB) + 1
    m["entries"].append({
        "sha256": other, "size": len(BLOB), "kind": "evidence",
        "producer": {"tool": "klt", "version": "0", "loom.repo": "o/r", "commit": None},
        "uri": f"artifact:evidence/o__r/{other[:2]}/{other}",
    })


def main() -> int:
    run_case("no manifests", 0)
    run_case("good manifest", 0, GOOD, tracked={})
    leak = "contains a storage/broker location"
    schema = "do not match the v1 schema"
    collision = "leak.jsonl is committed"
    invalid = [
        ("non-artifact uri", "uri must start with 'artifact:'", lambda m: m["entries"][0].update(uri="file:///x")),
        ("s3 uri", leak, lambda m: m["entries"][0].update(uri="s3://b/k")),
        ("broker url in name", leak, lambda m: m["entries"][0].update(name="https://broker/x")),
        ("arn in name", leak, lambda m: m["entries"][0].update(name="arn:aws:s3:::b")),
        ("unknown field", schema, lambda m: m["entries"][0].update(extra=1)),
        ("missing field", schema, lambda m: m["entries"][0].pop("size")),
        ("bad sha256", "sha256 is not 64 lowercase hex digits", lambda m: m["entries"][0].update(sha256="zz")),
        ("bad schema_version", "schema_version must be 1", lambda m: m.update(schema_version=2)),
    ]
    for label, want_fail, mutate in invalid:
        run_case(label, 1, mutated(mutate), want_fail=want_fail)
    run_case("not json", 1, raw="{nope", want_fail="not valid JSON")

    # Decoding is part of the check (issue #1871).
    run_undecodable_case("undecodable manifest ahead of a non-JSON one: both reported")
    good = json.dumps(GOOD)
    cut = good.index('"name"')  # `good` is ASCII: a character offset is a byte offset
    run_case(
        "invalid byte inside an otherwise valid manifest",
        1,
        raw=good[:cut].encode() + b"\xff" + good[cut:].encode(),
        want_fail=f"not valid UTF-8 at byte {cut}",
    )
    run_case(
        "non-ASCII name stored as UTF-8",
        0,
        raw=json.dumps(
            mutated(lambda m: m["entries"][0].update(name="r/\u00e9\u4e2d.jsonl")),
            ensure_ascii=False,
        ),
        tracked={},
    )
    # CR-only line endings count as lines, as they did when the file was
    # read in text mode: the position is reported on line 3, not line 1.
    run_case(
        "CR line endings: a syntax error is located by line",
        1,
        raw=b'{\r"schema_version": 1,\rnope',
        want_fail=": line 3 column 1 (char 23)",
    )
    run_case(
        "sha256 followed by a line feed, its blob tracked beside it",
        1,
        mutated(lambda m: m["entries"][0].update(sha256=SHA + "\n")),
        tracked={"leak.jsonl": BLOB},
        want_fail="entries[0]: sha256 is not 64 lowercase hex digits",
    )
    run_case(
        "size from one entry admits another entry's digest",
        1,
        mutated(split_size_from_digest),
        tracked={"leak.jsonl": BLOB},
        want_fail=collision,
    )

    # Merge-base scoping of the collision check (issue #315).
    legacy = "verification/records/x/artifacts/20260101-aaaaaaa/width-4.jsonl"
    run_base_case(
        "legacy blob unchanged at base, manifest added after",
        0,
        legacy,
        BLOB,
    )
    run_base_case(
        "tracked file modified after the base to match an entry",
        1,
        "drifts.jsonl",
        b"something else entirely\n",
        BLOB,
    )
    run_case(
        "unresolvable base ref, no colliding file",
        0,
        GOOD,
        tracked={"other.txt": b"x" * len(BLOB)},  # same size: only the digest differs
        base_ref="no/such/ref",
    )
    run_symlink_case("tracked symlink to matching bytes is skipped", base_ref="HEAD^")
    run_symlink_case(
        "whole-tree scan skips a symlink and reports an unmerged path once",
        base_ref="no/such/ref",
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
