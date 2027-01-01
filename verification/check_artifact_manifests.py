#!/usr/bin/env python3
"""Validate `manifests/artifacts/*.manifest.json` (fleet artifact store).

Checks, per manifest:
  - encoding: the file's bytes are UTF-8;
  - schema: `klt artifact` manifest v1 (`schema_version`, `entries[]` with
    exactly `sha256`, `size`, `kind`, `producer`, `uri`, optional `name` /
    `media_type`);
  - every `uri` starts with `artifact:`;
  - no storage location leaks: no `s3://`, `arn:aws:` or `http(s)://` string
    anywhere in the file (the broker URL must never be committed);
  - no entry's bytes are *newly* committed: a tracked file whose sha256
    equals an entry's `sha256` fails the check when that file was added,
    modified or changed in type relative to the merge-base with `--base-ref`.

Why the collision check is scoped to the diff, not to every tracked file
-----------------------------------------------------------------------
The rule exists to stop a *new* run's raw bytes being committed beside the
manifest that is supposed to replace them. Scoping it to the merge-base diff
keeps exactly that: anything this branch adds, modifies or changes in type
(a symlink replaced by a regular file) is still checked, and a copy or
rename of legacy bytes to a new path still fails (the diff is taken with
`--no-renames`, so the new path counts as an addition). Only deletions are
left out: a deleted path is no longer committed, and a tool may since have
recreated it untracked on disk.

What it deliberately stops catching is evidence that already existed,
unchanged, at the merge-base. `verification/records/*/artifacts/` holds
transcripts committed before the artifact-store convention landed, and they
are frozen, append-only evidence (`verification/README.md`, "Artifact store":
manifest-forward only). A deterministic re-run reproduces those bytes exactly
-- that is what the pinned seed is for -- so under the unscoped rule every
new manifest collided with them and no superseding record could ever pass
lint. Un-scoped, the rule did not protect the repo from a new duplicate; it
made correct new evidence unmintable.

Limit of the rule: this is a PR-time gate. On `main` itself the merge-base
with `origin/main` is `HEAD`, so the diff is empty and nothing is reported --
the same property `check_records.py`'s append-only check already has. The
gate is the pull request, not the branch it has already merged into.

Usage:
    python3 verification/check_artifact_manifests.py [--repo-root DIR]
                                                     [--base-ref REF]
`--repo-root` defaults to `_repo_utils.find_repo_root(strict=False)` --
$REPO_ROOT, else `git rev-parse --show-toplevel` run from that module's
directory -- so the same bytes work from any depth, and the flag becomes
required only when neither resolves.
Exit codes: 0 clean (or no manifests), 1 at least one violation.
"""

from __future__ import annotations

import json
import re
import stat
import subprocess
import sys
from pathlib import Path

from _repo_utils import parse_repo_root_args, repo_root_parser, sha256_of

MANIFEST_GLOB = "manifests/artifacts/*.manifest.json"
REQUIRED = {"sha256", "size", "kind", "producer", "uri"}
OPTIONAL = {"name", "media_type"}
PRODUCER_KEYS = {"tool", "version", "loom.repo", "commit"}
LEAK = re.compile(r"s3://|arn:aws:|https?://", re.IGNORECASE)


def check_manifest(data: bytes) -> tuple[list[str], list[dict]]:
    """Check one manifest's bytes, as read from the file: `(diagnostics, entries)`.

    `diagnostics` lists every violation, empty for a valid manifest.
    `entries` is the manifest's entries as decoded, for callers that need
    them (the CLI's collision check, the writer's name filter) so that only
    this check knows where they live in the document. A manifest with any
    diagnostic yields no entries: none of them is accepted.

    The bytes are decoded here and nowhere else (issue #1871), so bytes that
    are not UTF-8 are a diagnostic like any other instead of an exception
    in each caller, and that diagnostic is then the only one: nothing else
    can be checked. The decode is strict, and CRLF and CR are read as line
    feeds, which is what reading the file in text mode gave: a JSON error is
    located by the same line and column either way.
    """
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [f"not valid UTF-8 at byte {exc.start}"], []
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    errors: list[str] = []
    if LEAK.search(text):
        errors.append("contains a storage/broker location (s3://, arn:aws:, http(s)://)")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as exc:
        return errors + [f"not valid JSON: {exc}"], []
    if not isinstance(doc, dict) or set(doc) != {"schema_version", "entries"}:
        return errors + ["top level must be exactly {schema_version, entries}"], []
    if doc["schema_version"] != 1:
        errors.append("schema_version must be 1")
    entries = doc["entries"]
    if not isinstance(entries, list) or not entries:
        return errors + ["entries must be a non-empty list"], []
    for i, e in enumerate(entries):
        where = f"entries[{i}]"
        if not isinstance(e, dict):
            errors.append(f"{where}: not an object")
            continue
        keys = set(e)
        if not REQUIRED <= keys or keys - REQUIRED - OPTIONAL:
            errors.append(f"{where}: keys {sorted(keys)} do not match the v1 schema")
            continue
        # `fullmatch`, not `$`: `$` also matches before a final line feed.
        if not (isinstance(e["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", e["sha256"])):
            errors.append(f"{where}: sha256 is not 64 lowercase hex digits")
        if not (isinstance(e["size"], int) and not isinstance(e["size"], bool) and e["size"] >= 0):
            errors.append(f"{where}: size must be a non-negative integer")
        if e["kind"] != "evidence":
            errors.append(f"{where}: kind must be 'evidence'")
        if not (isinstance(e["uri"], str) and e["uri"].startswith("artifact:")):
            errors.append(f"{where}: uri must start with 'artifact:'")
        prod = e["producer"]
        if not isinstance(prod, dict) or set(prod) != PRODUCER_KEYS:
            errors.append(f"{where}: producer keys must be {sorted(PRODUCER_KEYS)}")
    if errors:
        return errors, []
    return errors, entries


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=False
    )


def candidate_paths(root: Path, base_ref: str) -> list[str]:
    """Repo-relative tracked paths the collision check should consider.

    Normally every path this branch changed since its merge-base with
    `base_ref` except deletions -- see the module docstring for why the check
    is scoped that way. A type change counts (issue #1893): a symlink replaced
    by a regular file is reported by `git diff` as `T`, which an added /
    modified filter hid. A deletion is excluded because the path is no longer
    committed, even if a tool has recreated it untracked on disk. Renames are
    disabled so a legacy blob copied or moved to a new path is reported as an
    addition and still checked. Which listed paths can hold evidence -- a
    regular file, not a symlink -- is left to the caller's `lstat`.

    Falls back to *every* tracked file (the strict, pre-scoping behavior)
    when the merge-base or the diff cannot be computed -- an unresolvable
    base ref must never silently exempt anything. The fallback prints a
    notice so a skipped scoping is visible in the log.
    """
    merge_base = _git(root, "merge-base", base_ref, "HEAD")
    if merge_base.returncode != 0:
        detail = merge_base.stderr.decode("utf-8", "replace").strip() or "no detail"
        failure = f"could not resolve base ref `{base_ref}` ({detail})"
    else:
        base = merge_base.stdout.decode("utf-8", "replace").strip()
        diff = _git(
            root, "diff", "--name-only", "--no-renames", "-z", "--diff-filter=d", base
        )
        if diff.returncode == 0:
            return _split_z(diff.stdout)
        detail = diff.stderr.decode("utf-8", "replace").strip() or "no detail"
        failure = f"`git diff` against {base[:12]} failed ({detail})"

    print(f"NOTICE: {failure} -- checking every tracked file for collisions")
    tracked = _git(root, "ls-files", "-z")
    tracked.check_returncode()
    # An unmerged path is listed once per index stage; keep the first of each.
    return list(dict.fromkeys(_split_z(tracked.stdout)))


def _split_z(raw: bytes) -> list[str]:
    return [p for p in raw.decode("utf-8", "surrogateescape").split("\0") if p]


def committed_blob_collisions(
    root: Path, shas: set[str], sizes: set[int], base_ref: str
) -> list[str]:
    """Changed (not deleted) tracked files whose sha256 matches a manifest entry.

    `shas` and `sizes` are the accepted entries' digests and sizes, checked
    independently: a file is hashed when its size is in `sizes` and reported
    when its digest is in `shas`, whichever entries each came from.
    """
    hits = []
    for rel in candidate_paths(root, base_ref):
        p = root / rel
        try:
            info = p.lstat()  # not followed: a symlink is never a regular file
            if not stat.S_ISREG(info.st_mode) or info.st_size not in sizes:
                continue
            digest = sha256_of(p, prefix=False)
        except OSError:
            continue
        if digest in shas:
            hits.append(
                f"{rel} is committed but its bytes belong in the artifact store"
            )
    return hits


def main() -> int:
    ap = repo_root_parser(__doc__)
    ap.add_argument(
        "--base-ref",
        default="origin/main",
        help=(
            "ref whose merge-base with HEAD scopes the committed-blob "
            "collision check (default: origin/main). If it cannot be "
            "resolved, every tracked file is checked instead."
        ),
    )
    args = parse_repo_root_args(ap)
    root = args.repo_root

    failures = 0
    shas: set[str] = set()
    sizes: set[int] = set()
    manifests = sorted(root.glob(MANIFEST_GLOB))
    for m in manifests:
        errs, accepted = check_manifest(m.read_bytes())
        for err in errs:
            print(f"FAIL {m.relative_to(root)}: {err}")
        failures += len(errs)
        for e in accepted:
            shas.add(e["sha256"])
            sizes.add(e["size"])
    if shas:
        for hit in committed_blob_collisions(root, shas, sizes, args.base_ref):
            print(f"FAIL {hit}")
            failures += 1
    if failures:
        return 1
    print(f"check_artifact_manifests: OK ({len(manifests)} manifest(s))")
    return 0


if __name__ == "__main__":
    sys.exit(main())
