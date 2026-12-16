#!/usr/bin/env python3
"""Run one shard of `flow/par-modexp-corners.json` on a batch-fleet instance.

Usage (cwd = source root of the staged tarball):

    flow/run-par-corners-fleet.py CORNER [CORNER ...]

Each argument names one corner of the committed request's
`pdk.rebuild_corners`. The shard request is the committed request with that
list replaced by the shard's corners, in the committed order, and nothing
else changed, so the whole sweep is N slices of one `klt` multi-corner
`place-and-route` request (`pdk.rebuild_corners`), one slice per fleet job.

Everything the shard learns lands under `build/par-corners` (the job's
declared output): the shard request, the `klt` report, the per-corner stage
metrics, an index of the per-corner DEF/GDS/Verilog by sha256, and the
environment the fleet image actually provided. Exit status is 0 only when
the report says `status: ok` and every shard corner reached `route`.

`PDK_ROOT_SHIPPED` (default `pdk`) names the pruned open_pdks install the
tarball carries relative to the source root; it is passed as `--pdk-root`,
because the heavy batch image resolves no deck of its own.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REQUEST = Path("flow/par-modexp-corners.json")
SHARD_REQUEST = Path("flow/par-modexp-corners.shard.json")
OUT = Path("build/par-corners")
STAGE_ROOT = Path("flow/.klt/place-and-route")
KEEP_SUFFIXES = (".json", ".rpt", ".log", ".tcl")
HASHED_SUFFIXES = (".def", ".gds", ".v")
LOG = OUT / "run.log"
PDK_VARIANT = "sky130A"


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def emit(text: str) -> None:
    line = text if text.endswith("\n") else text + "\n"
    sys.stdout.write(line)
    sys.stdout.flush()
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(line)


def say(message: str) -> None:
    emit(f"[par-corners {now()}] {message}")


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def klt_argv(*args: str) -> list[str]:
    return [sys.executable, "-m", "klayout_tools.cli", *args]


def first_line(argv: list[str]) -> str:
    try:
        done = subprocess.run(argv, capture_output=True, text=True)
    except OSError as exc:
        return f"ERROR: {exc}"
    text = (done.stdout + done.stderr).strip().splitlines()
    return f"{text[0]} (rc={done.returncode})" if text else f"(no output, rc={done.returncode})"


def run(argv: list[str], stdout_path: Path, stderr_path: Path | None = None) -> int:
    with stdout_path.open("wb") as out:
        if stderr_path is None:
            done = subprocess.run(argv, stdout=out, stderr=subprocess.STDOUT)
        else:
            with stderr_path.open("wb") as err:
                done = subprocess.run(argv, stdout=out, stderr=err)
    return done.returncode


def environment(pdk_root: Path) -> str:
    try:
        nproc = len(os.sched_getaffinity(0))
    except AttributeError:  # pragma: no cover - non-Linux
        nproc = os.cpu_count() or 0
    image_conf = ""
    try:
        image_conf = Path("/etc/eda-batch-runner/image.conf").read_text().replace("\n", ";")
    except OSError:
        pass
    lines = [
        f"host_uname={os.uname().sysname} {os.uname().release} {os.uname().machine}",
        f"nproc={nproc}",
        f"python={sys.version.split()[0]} ({sys.executable})",
        f"klt={first_line(klt_argv('--version'))}",
        f"klt_on_path={shutil.which('klt') or 'MISSING'}",
        f"openroad_path={shutil.which('openroad') or 'MISSING'}",
        f"openroad_version={first_line(['openroad', '-version'])}",
        f"yosys_version={first_line(['yosys', '-V'])}",
        f"docker_path={shutil.which('docker') or 'ABSENT'}",
        f"env_PDK_ROOT={os.environ.get('PDK_ROOT', '<unset>')}",
        f"env_PDK={os.environ.get('PDK', '<unset>')}",
        f"env_KLT_SIM_BACKEND={os.environ.get('KLT_SIM_BACKEND', '<unset>')}",
        f"RS_COMMIT={os.environ.get('RS_COMMIT', '<unset>')}",
        f"RS_SOURCE_COMMIT={os.environ.get('RS_SOURCE_COMMIT', '<unset>')}",
        f"RS_SRC_SHA256={os.environ.get('RS_SRC_SHA256', '<unset>')}",
        f"image_conf={image_conf}",
        f"shipped_pdk_root={pdk_root}",
    ]
    return "\n".join(lines) + "\n"


def shard_request(committed: dict, corners: list[str]) -> dict:
    rebuild = committed["pdk"]["rebuild_corners"]
    unknown = [corner for corner in corners if corner not in rebuild]
    if unknown:
        raise SystemExit(f"corner(s) not in {REQUEST}: {', '.join(unknown)}")
    if len(set(corners)) != len(corners):
        raise SystemExit("a corner was named more than once")
    shard = json.loads(json.dumps(committed))
    shard["pdk"]["rebuild_corners"] = [corner for corner in rebuild if corner in corners]
    return shard


def hashed_outputs(corner_dir: Path, paths: list[Path]) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for path in paths:
        if path.suffix in HASHED_SUFFIXES and path.is_file():
            index[str(path.relative_to(corner_dir))] = {
                "bytes": path.stat().st_size,
                "sha256": sha256_of(path),
            }
    return index


def collect(shard_corners: list[str]) -> None:
    index: dict[str, dict] = {}
    for corner in shard_corners:
        corner_dir = STAGE_ROOT / corner
        if not corner_dir.is_dir():
            say(f"no output directory for {corner}")
            continue
        try:
            paths = sorted(corner_dir.rglob("*"))
            index[corner] = hashed_outputs(corner_dir, paths)
            target = OUT / "stage-metrics" / corner
            target.mkdir(parents=True, exist_ok=True)
            for path in paths:
                if path.suffix in KEEP_SUFFIXES and path.is_file():
                    relative = path.relative_to(corner_dir)
                    (target / relative).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, target / relative)
        except OSError as exc:
            say(f"could not collect every output of {corner}: {exc}")
    try:
        (OUT / "routed-artifacts-index.json").write_text(
            json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    except OSError as exc:
        say(f"could not write routed-artifacts-index.json: {exc}")


def main(argv: list[str]) -> int:
    corners = argv[1:]
    if not corners:
        raise SystemExit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    committed = json.loads(REQUEST.read_text(encoding="utf-8"))
    shard = shard_request(committed, corners)
    SHARD_REQUEST.write_text(json.dumps(shard, indent=2) + "\n", encoding="utf-8")
    shutil.copy2(SHARD_REQUEST, OUT / SHARD_REQUEST.name)
    shutil.copy2(REQUEST, OUT / REQUEST.name)

    pdk_root = Path(os.environ.get("PDK_ROOT_SHIPPED", "pdk")).resolve()
    (OUT / "environment.txt").write_text(environment(pdk_root), encoding="utf-8")
    emit((OUT / "environment.txt").read_text(encoding="utf-8").rstrip("\n"))

    find = klt_argv("pdk", "find", "--pdk", PDK_VARIANT, "--format", "json")
    image_rc = run(find, OUT / "pdk-find-image.json", OUT / "pdk-find-image.err")
    say(f"image find_pdk rc={image_rc} (no --pdk-root)")
    shipped_rc = run(
        [*find, "--pdk-root", str(pdk_root)],
        OUT / "pdk-find-shipped.json",
        OUT / "pdk-find-shipped.err",
    )
    say(f"shipped deck find_pdk rc={shipped_rc} ({pdk_root})")
    if shipped_rc != 0:
        say("FATAL: the shipped deck does not resolve")
        return 1

    say(f"klt place-and-route pdk.rebuild_corners={','.join(corners)} (target_stage=route)")
    started = time.monotonic()
    rc = run(
        [
            *klt_argv("place-and-route", str(SHARD_REQUEST)),
            "--pdk", PDK_VARIANT,
            "--pdk-root", str(pdk_root),
            "--backend", "local",
            "--format", "json",
        ],
        OUT / "corner-rebuild-output.json",
        OUT / "klt-stderr.log",
    )
    elapsed = time.monotonic() - started
    say(f"place-and-route rc={rc} elapsed_s={elapsed:.0f}")

    collect(shard["pdk"]["rebuild_corners"])

    try:
        report = json.loads((OUT / "corner-rebuild-output.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        say(f"FATAL: no klt report was written ({exc})")
        return rc or 1
    runs = report.get("corner_runs") or []
    reached = {run_.get("corner"): run_.get("stage_reached") for run_ in runs}
    expected = {corner: "route" for corner in shard["pdk"]["rebuild_corners"]}
    say(f"status={report.get('status')} stage_reached={reached}")
    ok = report.get("status") == "ok" and len(runs) == len(corners) and reached == expected
    say("SHARD OK: every corner reached route" if ok else "SHARD FAILED")
    return 0 if ok else (rc or 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
