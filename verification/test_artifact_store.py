#!/usr/bin/env python3
"""Self-test for `verification/artifact_store.py` using a stubbed `klt`.

Fail-closed cases: unset broker, `klt` without `artifact put`, broker
refusal, `klt` missing. Each must raise `ArtifactStoreError` and leave no
manifest behind. Positive cases: a store writes `artifact:` URIs, and a
second file merges into the same manifest.

Rejected-manifest cases: before the manifest is copied into the checkout
the writer runs the repository's own manifest check
(`check_artifact_manifests.check_manifest`, the one `npm run lint` runs),
so a `klt` whose manifest is not JSON, is not UTF-8 (issue #1871: the check
is handed the bytes and decodes them itself), is at `schema_version` 2,
drops an entry's `size`, ends an entry's `sha256` with a line feed, points
an entry at `file:///`, or leaks an `https://` location is refused like any
other store failure: `ArtifactStoreError`
naming the checker's finding, a fresh destination left absent and an
existing one byte-identical. The check covers the whole merged document,
so a valid store into a manifest that was already invalid is refused too.
The published file is the checked manifest byte for byte, CR and CRLF line
endings included.
A manifest the check accepts is stored and merged as before, and the
entries it returns with that verdict are the stored manifest's own; a
manifest it rejects yields none.

Reused-name case (issue #1857): the check above accepts a manifest whose
second entry came back under the first file's name, so the writer itself
must notice that a requested name has no entry. Two entries under one name
must not pass for two requested names: the store is refused, a fresh
destination left absent and an existing one byte-identical. Two files whose
names come back as asked are returned in request order, and storing a name
the manifest already lists returns every entry under it.

Usage: python3 verification/test_artifact_store.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _check import check, failures  # noqa: E402
from _exec_stub import write_executable  # noqa: E402
from artifact_store import ArtifactStoreError, store_files  # noqa: E402
from check_artifact_manifests import check_manifest  # noqa: E402

# The stub `klt` in two parts: the header every variant starts with and
# the `artifact put` handler every variant ends with. `klt_stub()` is the
# only place that joins them, so nothing outside this module depends on
# how many lines the header is.
_STUB_HEADER = '''#!/usr/bin/env python3
import hashlib, json, os, sys
'''
_ARTIFACT_PUT = '''mode = os.environ.get("STUB_MODE", "ok")
a = sys.argv[1:]
if a[:2] != ["artifact", "put"]:
    sys.exit(2)
if a[2] == "--help":
    sys.exit(2 if mode == "noput" else 0)
if mode == "refuse":
    print("broker_refused: 403 not_granted", file=sys.stderr)
    sys.exit(1)
manifest, name, path = a[a.index("--manifest") + 1], a[a.index("--name") + 1], a[-1]
if mode == "notjson":
    open(manifest, "w").write("{nope")
    sys.exit(0)
if mode == "notutf8":
    open(manifest, "wb").write(b"\\xff")
    sys.exit(0)
data = open(path, "rb").read()
sha = hashlib.sha256(data).hexdigest()
try:
    doc = json.load(open(manifest))
except FileNotFoundError:
    doc = {"schema_version": 1, "entries": []}
entry = {"sha256": sha, "size": len(data), "kind": "evidence",
    "producer": {"tool": "klt", "version": "0", "loom.repo": "o/r", "commit": None},
    "uri": "artifact:evidence/o__r/" + sha[:2] + "/" + sha, "name": name}
if mode == "schema2":
    doc["schema_version"] = 2
elif mode == "nosize":
    del entry["size"]
elif mode == "shalf":
    entry["sha256"] = sha + "\\n"
elif mode == "fileuri":
    entry["uri"] = "file:///dummy"
elif mode == "brokerurl":
    entry["producer"]["commit"] = "https://broker.example.invalid/evidence"
elif mode == "reusename" and doc["entries"]:
    entry["name"] = doc["entries"][0]["name"]
doc["entries"].append(entry)
if mode in ("crlf", "cr"):
    eol = b"\\r\\n" if mode == "crlf" else b"\\r"
    text = json.dumps(doc, indent=1) + "\\n"
    open(manifest, "wb").write(text.encode().replace(b"\\n", eol))
    sys.exit(0)
json.dump(doc, open(manifest, "w"))
'''


def klt_stub(*commands: str) -> str:
    """The stub `klt` script: the header, then each of `commands` in the
    order given, then the `artifact put` handler.

    A command snippet is Python source that runs on every invocation, with
    the header's imports in scope and ahead of the handler: it must exit
    for any command it answers itself, or the handler refuses that command."""
    return _STUB_HEADER + "".join(f"{c}\n" for c in commands) + _ARTIFACT_PUT


# The plain store-only executable.
STUB = klt_stub()

REJECTED = {
    "notjson": "not valid JSON",
    "notutf8": "not valid UTF-8 at byte 0",
    "schema2": "schema_version must be 1",
    "nosize": "do not match the v1 schema",
    "shalf": "sha256 is not 64 lowercase hex digits",
    "fileuri": "uri must start with 'artifact:'",
    "brokerurl": "contains a storage/broker location",
}

def expect_rejected(
    label: str,
    manifest: Path,
    files,
    klt: str,
    env: dict,
    finding: str | None = None,
    before: bytes | None = None,
) -> None:
    """A store that must fail: it raises `ArtifactStoreError`, carrying the
    diagnostic `finding` if one is given, and leaves a fresh destination
    absent (`before` is None) or an existing one byte-identical (`before` is
    its content)."""
    try:
        store_files(files, manifest, klt=klt, env=env)
    except ArtifactStoreError as exc:
        check(f"{label}: raises ArtifactStoreError", True)
        if finding is not None:
            check(f"{label}: names the finding", finding in str(exc), str(exc))
    except Exception as exc:
        check(f"{label}: raises ArtifactStoreError", False, repr(exc))
    else:
        check(f"{label}: raises ArtifactStoreError", False, "the store went ahead")
    if before is None:
        check(f"{label}: no manifest written", not manifest.exists())
    else:
        check(
            f"{label}: existing manifest byte-identical",
            manifest.is_file() and manifest.read_bytes() == before,
        )


def test_rejected_manifest(
    tmp_p: Path, klt: str, base: dict, first: list, second: list, valid: bytes
) -> None:
    """The rejected-manifest cases, merging into copies of `valid`, a stored
    manifest holding `first`'s entry."""
    for mode, finding in REJECTED.items():
        refused = {**base, "STUB_MODE": mode}
        fresh = tmp_p / mode / "fresh" / "x.manifest.json"
        expect_rejected(f"{mode}: fresh destination", fresh, first, klt, refused, finding)

        merged = tmp_p / mode / "merged" / "x.manifest.json"
        merged.parent.mkdir(parents=True)
        merged.write_bytes(valid)
        expect_rejected(
            f"{mode}: merge into a valid manifest", merged, second, klt,
            refused, finding, before=valid,
        )

    stale = tmp_p / "stale" / "x.manifest.json"
    stale.parent.mkdir()
    stale.write_text('{"schema_version": 2, "entries": []}\n')
    expect_rejected(
        "valid store into an invalid manifest", stale, first, klt, base,
        "schema_version must be 1", before=stale.read_bytes(),
    )

    for label, data in (
        ("encoding", b"\xff"),
        ("document", b'{"schema_version": 2, "entries": []}'),
        ("entry", b'{"schema_version": 1, "entries": [5]}'),
    ):
        errors, accepted = check_manifest(data)
        check(
            f"checker rejects a bad {label} and yields no entries",
            bool(errors) and not accepted,
            repr((errors, accepted)),
        )


def test_reused_name(
    tmp_p: Path, klt: str, base: dict, first: list, second: list, valid: bytes
) -> None:
    """Every requested name needs its own entry (issue #1857). Each case
    stores `first` and `second` in one call, into a fresh destination and
    into a copy of `valid`, a stored manifest holding `first`'s entry."""
    both = first + second
    names = [name for _, name in both]

    def destinations(case: str) -> tuple[Path, Path]:
        fresh = tmp_p / case / "fresh" / "x.manifest.json"
        merged = tmp_p / case / "merged" / "x.manifest.json"
        merged.parent.mkdir(parents=True)
        merged.write_bytes(valid)
        return fresh, merged

    # The controls: each name comes back as asked.
    fresh, merged = destinations("names-as-asked")
    got = [e["name"] for e in store_files(both, fresh, klt=klt, env=base)]
    check("two files in one store: both entries, in request order", got == names, repr(got))
    got = [e["name"] for e in store_files(both, merged, klt=klt, env=base)]
    check(
        "a name the manifest already lists: every entry under it is returned",
        got == names[:1] + names, repr(got),
    )

    # The second file comes back under the first file's name.
    reused = {**base, "STUB_MODE": "reusename"}
    finding = "manifest is missing entries for stored files"
    fresh, merged = destinations("reusename")
    expect_rejected("reused name: fresh destination", fresh, both, klt, reused, finding)
    expect_rejected(
        "reused name: merge into a valid manifest", merged, both, klt,
        reused, finding, before=valid,
    )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        klt = str(write_executable(tmp_p / "klt", STUB))
        f1, f2 = tmp_p / "a.jsonl", tmp_p / "b.jsonl"
        f1.write_bytes(b"one\n")
        f2.write_bytes(b"two\n")
        base = {"PATH": os.environ["PATH"], "KLT_ARTIFACT_BROKER": "stub-broker"}
        files, second = [(f1, "x/a.jsonl")], [(f2, "x/b.jsonl")]

        m = tmp_p / "m1" / "x.manifest.json"
        expect_rejected("unset broker", m, files, klt, {"PATH": base["PATH"]})
        expect_rejected("klt without artifact put", m, files, klt, {**base, "STUB_MODE": "noput"})
        expect_rejected("broker refusal", m, files, klt, {**base, "STUB_MODE": "refuse"})
        expect_rejected("klt missing", m, files, str(tmp_p / "nope"), base)

        entries = store_files(files, m, klt=klt, env=base)
        check("store returns one entry", len(entries) == 1)
        check("uri is artifact:", entries[0]["uri"].startswith("artifact:"))
        check("sha256 matches bytes", entries[0]["sha256"] == hashlib.sha256(b"one\n").hexdigest())
        valid = m.read_bytes()
        errors, accepted = check_manifest(valid)
        check("stored manifest passes the checker", not errors, "; ".join(errors))
        check("checker returns the stored entries", accepted == entries, repr(accepted))

        merged = store_files(second, m, klt=klt, env={**base, "STUB_MODE": "crlf"})
        merged_bytes = m.read_bytes()
        want = {"schema_version": 1, "entries": entries + merged}
        want_bytes = (json.dumps(want, indent=1) + "\n").encode().replace(b"\n", b"\r\n")
        check("crlf: merged bytes published unchanged", merged_bytes == want_bytes)
        doc = json.loads(merged_bytes.decode())
        check("second file merges into manifest", len(doc["entries"]) == 2)
        check("merge returns only the new file's entry", [e["name"] for e in merged] == ["x/b.jsonl"])
        errors, accepted = check_manifest(merged_bytes)
        check("merged manifest passes the checker", not errors, "; ".join(errors))
        check("checker returns the merged entries", accepted == doc["entries"], repr(accepted))

        expect_rejected(
            "broker refusal: existing destination", m, [(f1, "x/c.jsonl")], klt,
            {**base, "STUB_MODE": "refuse"}, "broker_refused", before=merged_bytes,
        )

        out = tmp_p / "cr" / "x.manifest.json"
        got = store_files(files, out, klt=klt, env={**base, "STUB_MODE": "cr"})
        doc = {"schema_version": 1, "entries": got}
        want = (json.dumps(doc, indent=1) + "\n").encode().replace(b"\n", b"\r")
        check("cr: stored bytes published unchanged", out.read_bytes() == want)

        test_rejected_manifest(tmp_p, klt, base, files, second, valid)
        test_reused_name(tmp_p, klt, base, files, second, valid)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
