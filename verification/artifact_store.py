"""Fail-closed writer for the fleet artifact store (`klt artifact put`).

New run evidence keeps its raw bytes out of git: this module stores them via
`klt artifact put` and leaves only a manifest (name, size, sha256, `artifact:`
URI per object) to commit. See `verification/README.md` ("Artifact store").

Before the completed manifest is copied into the checkout it must pass
`check_artifact_manifests.check_manifest` -- the validation `npm run lint`
runs on every committed manifest -- so a mint cannot leave behind a record
beside a manifest the repository then rejects. The JSON, v1 schema,
`artifact:` URI and storage-location rules live in that one check, at this
boundary and at CI's, and so does the knowledge of where the entries sit in
the document: the entries `store_files()` returns are the ones that check
accepted. This module does not decode the manifest itself.

Fail closed: if `$KLT_ARTIFACT_BROKER` is unset, `klt` lacks `artifact put`,
the broker refuses / is unreachable, or the stored manifest fails that
check or lacks an entry under a requested name, `store_files()` raises
`ArtifactStoreError` and the manifest on disk is left exactly as it was.
There is no fallback to committing bytes. The broker URL is read from the
environment by `klt` itself and is never written anywhere by this module.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from check_artifact_manifests import check_manifest

BROKER_ENV = "KLT_ARTIFACT_BROKER"
PUT_TIMEOUT_S = 600


class ArtifactStoreError(RuntimeError):
    """Storing evidence failed; nothing may be committed in its place."""


def _artifact_put(klt: str, args: list[str], env: dict) -> subprocess.CompletedProcess:
    """Run `klt artifact put` with `args`."""
    try:
        return subprocess.run(
            [klt, "artifact", "put", *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=PUT_TIMEOUT_S,
        )
    except FileNotFoundError:
        raise ArtifactStoreError(f"`{klt}` is not on $PATH") from None
    except subprocess.TimeoutExpired:
        raise ArtifactStoreError(f"`{klt} artifact put` timed out") from None


def store_files(
    files: list[tuple[Path, str]],
    manifest_path: Path,
    *,
    klt: str,
    env: dict | None = None,
) -> list[dict]:
    """Store each `(path, name)` and merge its entry into `manifest_path`.

    Returns the manifest entries for exactly these files. The manifest is
    replaced only after every file stored, the completed manifest passed
    the repository's manifest check and it holds an entry under every
    `name`; on any error it is untouched.
    """
    env = dict(os.environ if env is None else env)
    if not env.get(BROKER_ENV):
        raise ArtifactStoreError(
            f"${BROKER_ENV} is not set -- evidence bytes are not committed "
            "to git as a fallback; run on a fleet worker"
        )
    if _artifact_put(klt, ["--help"], env).returncode != 0:
        raise ArtifactStoreError(
            f"`{klt} artifact put` is unavailable (klt too old?); evidence "
            "bytes are not committed to git as a fallback"
        )

    with tempfile.TemporaryDirectory(prefix="artifact-manifest-") as tmp:
        work = Path(tmp) / "manifest.json"
        if manifest_path.exists():
            shutil.copyfile(manifest_path, work)
        for path, name in files:
            proc = _artifact_put(
                klt, ["--manifest", str(work), "--name", name, str(path)], env
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["no output"]
                raise ArtifactStoreError(
                    f"`klt artifact put` failed for {name} (exit {proc.returncode}): {detail[0]}"
                )
        # One read: the bytes checked are the bytes published. The checker
        # gets them as text mode would read them (universal newlines).
        payload = work.read_bytes()
        text = payload.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        errors, stored = check_manifest(text)
        if errors:
            raise ArtifactStoreError(
                "`klt artifact put` wrote a manifest that `check_artifact_manifests.py` "
                f"rejects; nothing was written to the checkout: {'; '.join(errors)}"
            )
        # Every requested name must have an entry. Compared by name, not by
        # count: two entries under one name are not entries for two names
        # (issue #1857).
        wanted = {name for _, name in files}
        entries = [e for e in stored if e.get("name") in wanted]
        if {e["name"] for e in entries} != wanted:
            raise ArtifactStoreError("manifest is missing entries for stored files")
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_bytes(payload)
    return entries
