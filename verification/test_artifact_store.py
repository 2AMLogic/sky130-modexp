#!/usr/bin/env python3
"""Self-test for `verification/artifact_store.py` using a stubbed `klt`.

Fail-closed cases: unset broker, `klt` without `artifact put`, broker
refusal, `klt` missing. Each must raise `ArtifactStoreError` and leave no
manifest behind. Positive cases: a store writes `artifact:` URIs, and a
second file merges into the same manifest.

Rejected-manifest cases: before the manifest is copied into the checkout
the writer runs the repository's own manifest check
(`check_artifact_manifests.check_manifest`, the one `npm run lint` runs),
so a `klt` whose manifest is not JSON, is at `schema_version` 2, drops an
entry's `size`, points an entry at `file:///`, or leaks an `https://`
location is refused like any other store failure: `ArtifactStoreError`
naming the checker's finding, a fresh destination left absent and an
existing one byte-identical. The check covers the whole merged document,
so a valid store into a manifest that was already invalid is refused too.
A manifest the check accepts is stored and merged as before, and the
entries it returns with that verdict are the stored manifest's own; a
manifest it rejects yields none.

Usage: python3 verification/test_artifact_store.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from artifact_store import ArtifactStoreError, store_files  # noqa: E402
from check_artifact_manifests import check_manifest  # noqa: E402

STUB = '''#!/usr/bin/env python3
import hashlib, json, os, sys
mode = os.environ.get("STUB_MODE", "ok")
a = sys.argv[1:]
if a[:3] != ["artifact", "put", "--help"] and a[:2] != ["artifact", "put"]:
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
elif mode == "fileuri":
    entry["uri"] = "file:///dummy"
elif mode == "brokerurl":
    entry["producer"]["commit"] = "https://broker.example.invalid/evidence"
doc["entries"].append(entry)
json.dump(doc, open(manifest, "w"))
'''

REJECTED = {
    "notjson": "not valid JSON",
    "schema2": "schema_version must be 1",
    "nosize": "do not match the v1 schema",
    "fileuri": "uri must start with 'artifact:'",
    "brokerurl": "contains a storage/broker location",
}

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def _stub_klt(tmp_p: Path) -> Path:
    """The stubbed `klt` executable, written into `tmp_p`."""
    klt = tmp_p / "klt"
    klt.write_text(STUB)
    klt.chmod(klt.stat().st_mode | stat.S_IXUSR)
    return klt


def expect_error(label: str, manifest: Path, files, klt: str, env: dict) -> None:
    try:
        store_files(files, manifest, klt=klt, env=env)
    except ArtifactStoreError:
        check(f"{label}: raises", True)
    else:
        check(f"{label}: raises", False)
    check(f"{label}: no manifest written", not manifest.exists())


def expect_rejected(
    label: str,
    manifest: Path,
    files,
    klt: str,
    env: dict,
    finding: str,
    before: bytes | None = None,
) -> None:
    """A store whose manifest the repository's check rejects: it must raise
    `ArtifactStoreError` carrying the checker's `finding`, leaving a fresh
    destination absent (`before` is None) or an existing one byte-identical
    (`before` is its content)."""
    try:
        store_files(files, manifest, klt=klt, env=env)
    except ArtifactStoreError as exc:
        check(f"{label}: raises ArtifactStoreError", True)
        check(f"{label}: names the checker's finding", finding in str(exc), str(exc))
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


def test_rejected_manifest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        klt = _stub_klt(tmp_p)
        f1, f2 = tmp_p / "a.jsonl", tmp_p / "b.jsonl"
        f1.write_bytes(b"one\n")
        f2.write_bytes(b"two\n")
        base = {"PATH": os.environ["PATH"], "KLT_ARTIFACT_BROKER": "stub-broker"}
        first, second = [(f1, "x/a.jsonl")], [(f2, "x/b.jsonl")]

        seed = tmp_p / "seed" / "x.manifest.json"
        store_files(first, seed, klt=str(klt), env=base)
        valid = seed.read_bytes()

        for mode, finding in REJECTED.items():
            refused = {**base, "STUB_MODE": mode}
            fresh = tmp_p / mode / "fresh" / "x.manifest.json"
            expect_rejected(f"{mode}: fresh destination", fresh, first, str(klt), refused, finding)

            merged = tmp_p / mode / "merged" / "x.manifest.json"
            merged.parent.mkdir(parents=True)
            merged.write_bytes(valid)
            expect_rejected(
                f"{mode}: merge into a valid manifest", merged, second, str(klt),
                refused, finding, before=valid,
            )

        stale = tmp_p / "stale" / "x.manifest.json"
        stale.parent.mkdir()
        stale.write_text('{"schema_version": 2, "entries": []}\n')
        expect_rejected(
            "valid store into an invalid manifest", stale, first, str(klt), base,
            "schema_version must be 1", before=stale.read_bytes(),
        )

        for label, text in (
            ("document", '{"schema_version": 2, "entries": []}'),
            ("entry", '{"schema_version": 1, "entries": [5]}'),
        ):
            errors, accepted = check_manifest(text)
            check(
                f"checker rejects a bad {label} and yields no entries",
                bool(errors) and not accepted,
                repr((errors, accepted)),
            )


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        klt = _stub_klt(tmp_p)
        f1, f2 = tmp_p / "a.jsonl", tmp_p / "b.jsonl"
        f1.write_bytes(b"one\n")
        f2.write_bytes(b"two\n")
        base = {"PATH": os.environ["PATH"], "KLT_ARTIFACT_BROKER": "stub-broker"}
        files = [(f1, "x/a.jsonl")]

        m = tmp_p / "m1" / "x.manifest.json"
        expect_error("unset broker", m, files, str(klt), {"PATH": base["PATH"]})
        expect_error("klt without artifact put", m, files, str(klt), {**base, "STUB_MODE": "noput"})
        expect_error("broker refusal", m, files, str(klt), {**base, "STUB_MODE": "refuse"})
        expect_error("klt missing", m, files, str(tmp_p / "nope"), base)

        entries = store_files(files, m, klt=str(klt), env=base)
        check("store returns one entry", len(entries) == 1)
        check("uri is artifact:", entries[0]["uri"].startswith("artifact:"))
        check("sha256 matches bytes", entries[0]["sha256"] == hashlib.sha256(b"one\n").hexdigest())
        errors, accepted = check_manifest(m.read_text())
        check("stored manifest passes the checker", not errors, "; ".join(errors))
        check("checker returns the stored entries", accepted == entries, repr(accepted))

        merged = store_files([(f2, "x/b.jsonl")], m, klt=str(klt), env=base)
        doc = json.loads(m.read_text())
        check("second file merges into manifest", len(doc["entries"]) == 2)
        check("merge returns only the new file's entry", [e["name"] for e in merged] == ["x/b.jsonl"])
        errors, accepted = check_manifest(m.read_text())
        check("merged manifest passes the checker", not errors, "; ".join(errors))
        check("checker returns the merged entries", accepted == doc["entries"], repr(accepted))

        before = m.read_text()
        try:
            store_files([(f1, "x/c.jsonl")], m, klt=str(klt), env={**base, "STUB_MODE": "refuse"})
        except ArtifactStoreError:
            pass
        check("failed store leaves existing manifest untouched", m.read_text() == before)

    test_rejected_manifest()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
