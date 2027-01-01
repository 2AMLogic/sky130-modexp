#!/usr/bin/env python3
"""Evidence-record linter for `verification/records/`.

This is the enforcement half of the convention documented in
`verification/README.md` -- **that document is authoritative**; if this
script and the README ever disagree, fix the script.

Zero dependencies beyond the Python 3 standard library and `git`. Reads
tracked files only (`git ls-files`), so untracked scratch runs are never
linted. A tracked record that cannot be read (missing from the working tree,
a directory at its path, not valid UTF-8) is one finding under its own path,
and the run goes on to the remaining records and the append-only check.

Checks, per record `verification/records/<experiment>/records/<record-id>.md`:

1. **Filename / Record ID grammar** -- the filename stem and the metadata
   block's `record_id` must both match `YYYYMMDD-HHMMSS-<7-40 hex chars>`
   and must agree with each other.
2. **Required fields present** -- the `<!-- record-meta ... -->` JSON block
   must be a JSON object with the required keys (see `REQUIRED_META_KEYS`), and
   every field in `REQUIRED_PROSE_FIELDS` must appear as a non-empty
   top-level markdown bullet (`- **Field**: <non-empty value>`).
   `provenance.inputs` must be a non-empty list of objects, each with a
   non-empty string `path` and `content_hash`.
3. **Supersedes integrity** -- `supersedes` is `null`/`"none"`, a single
   record id (legacy scalar spelling), or a list of record ids (one fresh
   record clearing several live ancestors). Every id must name a record
   that exists in the same experiment directory, must not repeat within
   the list, and must not be the record itself. The **Supersedes** prose
   bullet must name the same set of ids as the metadata (free prose around
   the ids is fine; an id the bullet explicitly says it does *not*
   supersede is commentary, not a claim). Bullet ids are read from the
   first line plus continuation lines only while the list visibly wraps
   (previous line ends in `,` `;` `&` `and` `or`); ids on an unseparated
   continuation line are treated as explanatory prose and are not
   cross-checked. The append-only rule requires this: the frozen records
   `drc-lvs/20260817-002327-4dd3bfa` and `drc-lvs/20260817-002415-4dd3bfa`
   name other record ids in continuation prose.
4. **Provenance hash freshness** -- for every record that is *not*
   superseded by another record (a "live" record), every
   `provenance.inputs[].content_hash` is compared with the file's current
   SHA-256, recomputed from the working tree once per run for each cited
   path and shared by every record citing it, and must match. A live
   record whose cited source has since changed is a stale record -- exactly
   the case this check exists to catch. A cited file that is missing or cannot
   be read (a directory at its path, no read permission) fails each live record
   citing it too, and the run goes on. Superseded records are exempt (they
   are frozen history, not a claim about current sources). Superseded
   means named in the `supersedes` of a record in the *same* experiment
   directory: record ids are unique per experiment, not repo-wide, so a
   successor in another experiment exempts nothing here. Only a complete
   entry is compared: one that check 2 rejects (not an object, or without
   a non-empty string `path` and `content_hash`) is reported there and
   skipped here, and the complete entries beside it are still compared.
5. **Append-only** -- every path under `verification/records/` must be
   either untracked-before (a pure addition) or unchanged, relative to the
   merge-base with `origin/main` (or `--base-ref`). Any modification,
   rename, or deletion fails. If the base ref cannot be resolved, this
   check prints SKIP unless `--require-append-only` is given.

Usage:
    python3 verification/check_records.py
    python3 verification/check_records.py --require-append-only
    python3 verification/check_records.py --base-ref origin/main

Exit codes: 0 pass, 1 a check failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from _repo_utils import REPO_ROOT, run_git, sha256_of

RECORDS_ROOT = REPO_ROOT / "verification" / "records"

def normalize_supersedes(value) -> list[str]:
    """Return the ids a record supersedes as a list.

    `None`/`"none"` -> `[]`, `str` -> `[str]`, `list` -> itself (an empty list
    means none). Anything else, or a non-string/empty element, raises
    `ValueError` so callers report a lint error rather than crash.
    """
    if value is None or value == "none":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"list elements must be non-empty strings, got {item!r}")
            if item == "none":
                raise ValueError("`none` is not valid inside a supersedes list")
        return list(value)
    raise ValueError(
        f"must be null, \"none\", a record id, or a list of record ids, "
        f"got {type(value).__name__}"
    )


# The record-id syntax, shared by both matchers: a filename stem must match
# it in full and in ASCII digits, prose mentions bound it on word boundaries.
_RECORD_ID_PATTERN = r"\d{8}-\d{6}-[0-9a-f]{7,40}"

# Record ids mentioned anywhere in a **Supersedes** bullet's value, and the
# phrasing ("does **not** supersede", "not superseded by", ...) that marks a
# mention as commentary about a record this record explicitly does NOT
# retire. Committed records do name non-targets this way (frozen history,
# append-only), so the bullet-vs-meta check exempts ids that appear after
# such a cue instead of failing on them.
_SUPERSEDES_BULLET_ID_RE = re.compile(r"\b" + _RECORD_ID_PATTERN + r"\b")
_NEGATED_SUPERSEDE_RE = re.compile(r"not\*{0,2}\s*supersede", re.IGNORECASE)
_LIST_WRAP_RE = re.compile(r"(?:[,;&]|\b(?:and|or))\s*$", re.IGNORECASE)
_SENTENCE_BREAK_RE = re.compile(r"[.;]\s|[.;]$")

REQUIRED_META_KEYS = (
    "record_id",
    "experiment",
    "supersedes",
    "git_revision",
    "provenance",
)
REQUIRED_PROVENANCE_KEYS = ("klt_version", "pdk", "deck", "inputs")

REQUIRED_PROSE_FIELDS = (
    "Record ID",
    "Claim",
    "Design provenance",
    "Run configuration",
    "Statistical convention",
    "Result",
    "klt provenance",
    "Links",
    "Timestamp / author",
    "Supersedes",
)

_PLACEHOLDER_VALUES = {"", "tbd", "todo", "fixme", "(fill in)", "(fill me in)"}


def _printable(text: str) -> str:
    """`text` as one line of ASCII, distinct for distinct texts: control and
    non-ASCII characters and backslashes become Python escapes.

    Filenames and metadata values reach the report verbatim. Printed raw, one
    that stdout cannot encode would end the run before the append-only check."""
    return text.encode("unicode_escape").decode("ascii")


def _tracked_record_files() -> list[Path]:
    # `-z`: each name verbatim and NUL-terminated. Without it git prints a
    # name holding a quote, a backslash, a control character or a non-ASCII
    # byte as a quoted C string, which names no file.
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "verification/records/**/records/*.md"],
        cwd=REPO_ROOT,
    )
    # An unmerged path is listed once per index stage; keep one of each.
    return sorted({REPO_ROOT / os.fsdecode(p) for p in raw.split(b"\0") if p})


def _extract_meta_block(text: str, path: Path) -> tuple[dict | None, str | None]:
    """`(meta, None)` when the block holds a JSON object (`{}` included),
    else `(None, diagnostic)` -- the block is missing, is not valid JSON, or
    is JSON of any other type."""
    match = re.search(r"<!--\s*record-meta\s*(.*?)-->", text, re.DOTALL)
    if not match:
        return None, f"{path}: missing `<!-- record-meta ... -->` block"
    try:
        meta = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        return None, f"{path}: record-meta block is not valid JSON: {exc}"
    if not isinstance(meta, dict):
        return None, f"{path}: record-meta block must be a JSON object"
    return meta, None


class _LoadedRecord(NamedTuple):
    """One tracked record, read and parsed once. Loading stops at its first
    failure and keeps that one diagnostic (`error`), leaving unset the
    fields it had not reached: all of them when the file cannot be read or
    its record-meta block is missing or malformed, `supersedes` alone when
    that field is malformed. A record that loads in full has the parsed
    record-meta (`meta`), the prose bullet fields (`prose`) and the
    normalized `supersedes` ids (`supersedes`), and no `error`. Every later
    pass reuses these results rather than reading, parsing and normalizing
    the file again. The file's text is not kept."""

    path: Path
    error: str | None = None
    prose: dict[str, str] | None = None
    meta: dict | None = None
    supersedes: list[str] | None = None

    @property
    def experiment(self) -> str:
        """The experiment directory name (`<experiment>/records/<id>.md`),
        which scopes supersedes targets and the freshness exemption. Taken
        from the path, whatever the metadata says."""
        return self.path.parent.parent.name


def _load_record(path: Path) -> _LoadedRecord:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        # Missing from the working tree, a directory, no read permission
        # or -- the decode error, which has no `strerror` -- not UTF-8.
        reason = getattr(exc, "strerror", None) or exc
        return _LoadedRecord(
            path, f"{path}: record cannot be read from the working tree ({reason})"
        )
    meta, error = _extract_meta_block(text, path)
    if error is not None:
        return _LoadedRecord(path, error)
    prose = _extract_prose_fields(text)
    try:
        supersedes = normalize_supersedes(meta.get("supersedes"))
    except ValueError as exc:
        return _LoadedRecord(path, f"{path}: invalid `supersedes`: {exc}", prose, meta)
    return _LoadedRecord(path, None, prose, meta, supersedes)


def _extract_prose_fields(text: str) -> dict:
    """Map required-field name -> value of its top-level bullet
    (`- **Field**: value`). A field is "present" if either the bullet line
    itself has content after the colon, or -- for fields whose detail lives
    in an indented sub-list (e.g. `Result`, `Links`) -- at least one
    indented, non-blank line follows before the next top-level bullet or a
    blank line breaks the block."""
    lines = text.splitlines()
    fields: dict[str, str] = {}
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m = re.match(r"^-\s+\*\*(.+?)\*\*:\s*(.*)$", stripped)
        if not m:
            i += 1
            continue
        name = m.group(1).strip()
        value = m.group(2).strip()
        inline = bool(value)
        parts = [value] if inline else []
        wrapping = True
        j = i + 1
        while j < len(lines):
            nxt = lines[j]
            continuation = nxt.strip()
            # A blank or non-indented line ends this field's block.
            if not continuation or not nxt.startswith((" ", "\t")):
                break
            # An empty bullet takes its whole block. When the bullet line
            # has text, continuation lines still belong to the value while a
            # list is visibly wrapping (the previous line ends in a list
            # separator, e.g. a wrapped `Supersedes` id list). Once a line
            # ends without one, what follows is explanatory prose and stays
            # out of the value. The first miss is final (`parts` stops
            # growing), so the separator is not searched for again.
            if inline and wrapping:
                wrapping = _LIST_WRAP_RE.search(parts[-1]) is not None
            if wrapping:
                parts.append(continuation)
            j += 1
        value = " ".join(parts)
        fields[name] = value
        i = j
    return fields


def check_supersedes_bullet(path: Path, bullet: str | None, meta_ids: list[str]) -> list[str]:
    """The **Supersedes** bullet vs the record-meta `supersedes`.

    The bullet is the human-readable half of the supersedes chain and the
    meta is the machine-readable half (and the half the freshness exemption
    reads), so the two must name the same records. Ids are compared as a
    *set*: the minter writes `A, B` but hand-written bullets may carry free
    prose around the ids (`` `A` (freshness -- rerun) ...``), and the ids
    may sit on the indented continuation lines `_extract_prose_fields`
    joins. An id mentioned *after* a negation cue in the same sentence ("... does **not**
    supersede `<id>`") names a record this record explicitly does not
    retire and is exempt from the comparison; the exemption is scoped per occurrence, so
    an id affirmed elsewhere in the bullet is still claimed. Returns a list of lint
    errors, empty when the halves agree.
    """
    if bullet is None or bullet.strip().lower() in _PLACEHOLDER_VALUES:
        return []  # presence/placeholder already reported by the required-field check
    cues = list(_NEGATED_SUPERSEDE_RE.finditer(bullet))

    def negated(id_start: int) -> bool:
        # An id is negated only if a cue precedes it within the same
        # sentence; a sentence break re-opens affirmative claims.
        for cue in reversed(cues):
            if cue.end() <= id_start:
                return _SENTENCE_BREAK_RE.search(bullet, cue.end(), id_start) is None
        return False

    # Exemption is per occurrence: an id affirmed in one sentence stays
    # claimed even if a later sentence negates (or merely mentions) it, and
    # an affirmed id is not retracted by a separate negated mention.
    claimed = {
        m.group(0)
        for m in _SUPERSEDES_BULLET_ID_RE.finditer(bullet)
        if not negated(m.start())
    }
    meta_set = set(meta_ids)
    errors = []
    missing = sorted(meta_set - claimed)
    if missing:
        errors.append(
            f"{path}: **Supersedes** bullet does not name meta supersedes "
            f"id(s) {', '.join(missing)} -- bullet and record-meta must "
            f"list the same records"
        )
    extra = sorted(claimed - meta_set)
    if extra:
        errors.append(
            f"{path}: **Supersedes** bullet names {', '.join(extra)}, which "
            f"the record-meta `supersedes` does not -- bullet and "
            f"record-meta must list the same records"
        )
    return errors


def _complete_input(item) -> bool:
    """Whether a `provenance.inputs` entry is complete: an object whose
    `path` and `content_hash` are non-empty strings (whitespace alone is
    empty, as `normalize_supersedes` reads it)."""
    if not isinstance(item, dict):
        return False
    return all(
        isinstance(item.get(key), str) and item[key].strip()
        for key in ("path", "content_hash")
    )


def lint_record(
    record: _LoadedRecord,
    all_record_ids_by_experiment: dict,
    superseded_ids_by_experiment: dict[str, set[str]],
    current_hashes: dict[Path, str],
) -> list[str]:
    """Every finding for one record: its schema findings, then -- for a live
    record -- the freshness findings of its complete inputs.

    A `provenance.inputs` that is not a non-empty list is one finding and is
    not walked. The loop that validates it is the only walk over those
    entries: it hands each complete entry (`_complete_input`) of a live
    record straight to `check_input_freshness`, so the digest comparison
    never sees a value the schema check rejected: a malformed entry is a
    finding, its complete siblings are still compared, and the run goes on
    to the next record and the append-only check.

    `superseded_ids_by_experiment` maps an experiment directory name to the
    ids records *in that experiment* supersede; the directory is identified
    exactly as the supersedes reference check below identifies it. Record
    ids are unique only within an experiment (`drc-lvs` and `gate-level-sim`
    both hold a `20260816-174310-5e656e5`), so only a successor in the
    record's own experiment freezes it -- one elsewhere exempts nothing. A
    frozen record keeps every schema check; only the comparison is skipped.

    `current_hashes` is the digest lookup the invocation owns; see
    `check_input_freshness`."""
    errors = []
    path = record.path
    experiment = record.experiment
    stem = path.stem

    # `re.ASCII`: `\d` would otherwise take any Unicode decimal digit.
    if not re.fullmatch(_RECORD_ID_PATTERN, stem, re.ASCII):
        errors.append(f"{path}: filename `{path.name}` is not a valid record-id")

    meta = record.meta
    # `is None`: an empty object is metadata, and earns the schema findings.
    if meta is None:
        errors.append(record.error)
        return errors  # nothing further to check without metadata

    for key in REQUIRED_META_KEYS:
        if key not in meta:
            errors.append(f"{path}: record-meta missing required key `{key}`")

    if meta.get("record_id") != stem:
        errors.append(
            f"{path}: record-meta record_id `{meta.get('record_id')}` "
            f"disagrees with filename `{stem}`"
        )

    provenance = meta.get("provenance", {})
    if not isinstance(provenance, dict):
        errors.append(f"{path}: record-meta `provenance` must be an object")
        provenance = {}
    for key in REQUIRED_PROVENANCE_KEYS:
        if key not in provenance:
            errors.append(f"{path}: record-meta.provenance missing required key `{key}`")

    inputs = provenance.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        errors.append(f"{path}: record-meta.provenance.inputs must be a non-empty list")
        inputs = []
    # A superseded record is frozen history, exempt from freshness.
    live = meta.get("record_id") not in superseded_ids_by_experiment.get(
        experiment, set()
    )
    # Kept apart so they are reported after every schema finding below.
    freshness_errors = []
    for item in inputs:
        if not _complete_input(item):
            errors.append(
                f"{path}: record-meta.provenance.inputs entries must be objects "
                f"with non-empty `path` and `content_hash` strings"
            )
        elif live:
            freshness_errors.extend(check_input_freshness(path, item, current_hashes))

    prose = record.prose
    for field in REQUIRED_PROSE_FIELDS:
        value = prose.get(field)
        if value is None:
            errors.append(f"{path}: missing required field bullet `- **{field}**:`")
        elif value.strip().lower() in _PLACEHOLDER_VALUES:
            errors.append(f"{path}: required field `{field}` is empty/placeholder")

    # The metadata loaded, so the only load error left is a malformed
    # `supersedes`.
    if record.error is not None:
        errors.append(record.error)
    else:
        supersedes = record.supersedes
        known_ids = all_record_ids_by_experiment.get(experiment, set())
        seen: set[str] = set()
        for target in supersedes:
            if target in seen:
                errors.append(f"{path}: supersedes lists `{target}` more than once")
            seen.add(target)
            if target == path.stem:
                errors.append(f"{path}: supersedes itself (`{target}`)")
            elif target not in known_ids:
                errors.append(
                    f"{path}: supersedes `{target}`, which has no record "
                    f"in `{experiment}/records/`"
                )
        errors.extend(check_supersedes_bullet(path, prose.get("Supersedes"), supersedes))

    errors.extend(freshness_errors)
    return errors


def check_input_freshness(
    path: Path, item: dict, current_hashes: dict[Path, str]
) -> list[str]:
    """Freshness of one complete input of the live record at `path` against
    the working tree: no finding, or the one it earns.

    `item` is an entry `lint_record` has validated: an object whose `path`
    and `content_hash` are non-empty strings.

    `current_hashes` is the digest lookup the invocation owns, keyed by
    working-tree path (issue #591). Live records routinely cite the same
    inputs -- the RTL, the routed layout -- so the first record to cite a
    file hashes it and every later record citing that file reuses the
    digest instead of reading the bytes again. Only the digest is shared:
    each record's own recorded hash is compared against it and keeps its own
    diagnostic, so two live records minted against different revisions of
    one file go stale independently.

    Hashing a file is also the check that it is there (issue #1898): the
    first record to cite a file reads it without asking first whether it
    exists, and only a digest that was computed enters the lookup. A path
    that is missing or cannot be read therefore never does; it is tried
    again, and reported, for each record citing it. A record that reuses a
    digest still checks that the file is there, so one deleted since it was
    hashed is reported rather than passed on the digest alone."""
    rel_path = item["path"]
    recorded_hash = item["content_hash"]
    src = REPO_ROOT / rel_path
    current_hash = current_hashes.get(src)
    try:
        if current_hash is None:
            current_hash = current_hashes[src] = sha256_of(src)
        else:
            src.stat()  # hashed for an earlier record: is it still there?
    except (FileNotFoundError, NotADirectoryError):
        return [f"{path}: input `{rel_path}` no longer exists in the working tree"]
    except (OSError, ValueError) as exc:
        # Anything else that stops the read: a directory at the path, no
        # read permission, or -- the `ValueError`, which has no `strerror`
        # -- a path no file can have (one holding a NUL).
        reason = getattr(exc, "strerror", None) or exc
        return [
            f"{path}: input `{rel_path}` cannot be read from the working tree "
            f"({reason})"
        ]
    if current_hash != recorded_hash:
        return [
            f"{path}: provenance hash for `{rel_path}` is stale -- "
            f"recorded {recorded_hash}, current {current_hash} "
            f"(source changed since this record; mint a new record)"
        ]
    return []


def check_append_only(base_ref: str, require: bool) -> list[str]:
    try:
        failure = f"could not resolve base ref `{base_ref}`"
        merge_base = run_git("merge-base", base_ref, "HEAD")
        failure = "`git diff` failed"
        # Not `run_git`: its `strip()` would eat a last pathname's trailing
        # spaces. Git's own quoting keeps each path on one ASCII line and
        # distinct names distinct (newlines, non-UTF-8 bytes, ...).
        diff = subprocess.run(
            [
                "git",
                "-c",
                "core.quotePath=true",
                "diff",
                "--name-status",
                "--diff-filter=a",  # lowercase excludes pure additions -- allowed
                merge_base,
                "HEAD",
                "--",
                "verification/records/",
            ],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or str(exc)).strip()
        msg = f"append-only check: {failure} ({detail})"
        if require:
            return [msg]
        print(f"SKIP: {msg}")
        return []

    errors = []
    for line in diff.splitlines():
        status, *paths = line.split("\t")
        errors.append(
            f"append-only violation: `{status}` on {', '.join(paths)} "
            f"relative to {base_ref} -- records/artifacts must only be added"
        )
    if not errors:
        print(f"OK: no append-only violations relative to {base_ref} ({merge_base[:12]})")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-ref",
        default="origin/main",
        help="ref to diff against for the append-only check (default: origin/main)",
    )
    parser.add_argument(
        "--require-append-only",
        action="store_true",
        help="fail (instead of SKIP) if the append-only base ref cannot be resolved",
    )
    args = parser.parse_args()

    error_count = 0
    tree_error: str | None = None

    # NOTE: an empty/absent records tree must NOT short-circuit -- deleting
    # every record is itself the most severe append-only violation there is,
    # and reporting only "the directory is gone" would let it through with a
    # misleading diagnosis. Record it as an error and keep going so the
    # append-only check below still runs and names the deleted paths.
    record_files: list[Path] = []
    if not RECORDS_ROOT.exists():
        tree_error = f"{RECORDS_ROOT.relative_to(REPO_ROOT)} does not exist"
    else:
        record_files = _tracked_record_files()
        if not record_files:
            tree_error = "no tracked records under verification/records/**/records/*.md"

    print(f"== linting {len(record_files)} record(s) ==")
    if tree_error is not None:
        print(f"  - {tree_error}")
        error_count += 1

    records = [_load_record(path) for path in record_files]

    # Both indexes in one traversal, each keyed by the record's own
    # experiment directory (the same identity `lint_record` resolves its
    # targets against): an id a record supersedes freezes that record there,
    # not a same-id record in another experiment. A record that failed to
    # load -- unreadable, or with malformed metadata or `supersedes` -- has
    # `supersedes` unset and its diagnostic is reported by lint_record, so
    # it freezes nothing.
    all_ids_by_experiment: defaultdict[str, set[str]] = defaultdict(set)
    superseded_ids_by_experiment: defaultdict[str, set[str]] = defaultdict(set)
    for record in records:
        experiment = record.experiment
        all_ids_by_experiment[experiment].add(record.path.stem)
        if record.supersedes:
            superseded_ids_by_experiment[experiment].update(record.supersedes)

    # Created inside main() so every invocation -- including a second call
    # in one process -- hashes the tree it actually sees (issue #591).
    current_hashes: dict[Path, str] = {}
    for record in records:
        errors = lint_record(
            record, all_ids_by_experiment, superseded_ids_by_experiment, current_hashes
        )
        shown = _printable(str(record.path.relative_to(REPO_ROOT)))
        if errors:
            print(f"FAIL: {shown}")
            for e in errors:
                print(f"  - {_printable(e)}")
        else:
            print(f"OK:   {shown}")
        error_count += len(errors)

    print()
    print("== append-only check ==")
    append_errors = check_append_only(args.base_ref, args.require_append_only)
    for e in append_errors:
        print(f"  - {e}")
    error_count += len(append_errors)

    print()
    if error_count:
        print(f"FAIL: {error_count} record-lint error(s)")
        return 1
    print("PASS: all records valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
