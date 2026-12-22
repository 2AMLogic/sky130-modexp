#!/usr/bin/env python3
"""Stage the `flow/par-modexp-corners.json` sweep for the batch fleet.

Usage (from a checkout, with the pinned klt at $KLT, in its .venv, or on
$PATH):

    flow/stage-par-corners-fleet.py --out <dir> --expect-netlist-sha256 <hex> [--shards N]

Builds `<dir>/src/` and `<dir>/source.tar.gz`, the `repo-script-submit.py
--tarball` input that runs the committed 18-corner `klt place-and-route`
request (`pdk.rebuild_corners`) on the Spot batch fleet's heavy image, and
prints one submit command per shard. The committed request is copied
byte-for-byte, together with the frozen post-tie netlist it names (at its
repo-relative path, checked against the expected sha256), the shard runner
`flow/run-par-corners-fleet.py`, and a pruned `sky130A` install: the
`SOURCES`/`.config` metadata, `libs.tech/klayout`, and the liberty files of
exactly the request's corners plus the LEF/tech-LEF/GDS views of its cell
library. The heavy image resolves no deck of its own, so the tarball carries
one; the host install is used as the source and never modified.

The host `klt` that discovers that deck is `$KLT` when set and nonempty,
else the checkout's `.venv/bin/klt`, else `klt` on `$PATH`
(`_repo_utils.resolve_klt`, issue #574). `$KLT` is the operator's selection
and is authoritative: one that cannot be executed stops staging before the
deck probe and the tarball, naming it, rather than quietly discovering the
deck with another installation. (The `--pip` pin in the printed submit
command selects the tool on the worker; this one only discovers the host
deck.)

Shards are contiguous slices of the committed corner order, as equal in
size as possible, so every shard is one `klt` multi-corner request and the
union of the shards is the committed request.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import sys
import tarfile
from pathlib import Path, PurePosixPath

REPO_ROOT = Path(__file__).resolve().parent.parent

# The pins are read with CI's own parsers (`verification/check_pins.py`,
# issue #585), so an assignment the pin lint accepts is one this stager can
# read; the files it hashes go through the repository's one content hash,
# `_repo_utils.sha256_of` (issue #587), its host `klt` through the one
# `klt` resolver, `_repo_utils.resolve_klt` (issue #574), and its host deck
# query through the one `klt pdk find` decode, `_repo_utils.run_klt_pdk_find`
# (issue #764). `check_pins` imports that sibling module, so the directory,
# not the file, has to be importable.
sys.path.insert(0, str(REPO_ROOT / "verification"))

from _repo_utils import KltPdkFindError, resolve_klt, run_klt_pdk_find, sha256_of  # noqa: E402
from check_pins import (  # noqa: E402
    KLT_PIN_REL,
    SCRIPT_REL,
    SHARED_PINS,
    ParseError,
    parse_pin_block,
    parse_pin_file,
)

REQUEST = Path("flow/par-modexp-corners.json")
RUNNER = Path("flow/run-par-corners-fleet.py")
SETUP_ENV = SCRIPT_REL
KLT_PIN = KLT_PIN_REL
PDK_VARIANT = "sky130A"
MARKER = ".par-corners-stage"
VIEWS = ("lef", "techlef", "gds")
IMAGE_PROFILE = "heavy"


def say(message: str) -> None:
    print(f"[stage] {message}", flush=True)


def die(message: str) -> int:
    sys.exit(f"stage-par-corners-fleet.py: {message}")


def runnable(command: str) -> str | None:
    """The path `command` launches through, the way this stager launches
    `klt` (`subprocess.run([command, ...])`): a file carrying an execute
    bit, at the given path or, for a bare name, the first such file on
    `$PATH`; `None` when there is none."""
    found = shutil.which(command)
    if found is None or not Path(found).is_file():
        return None
    # Never a bare name, so the launch cannot search `$PATH` again: an empty
    # `$PATH` entry makes `which` return a bare `klt` that `subprocess.run`
    # would re-resolve against another directory. Joined, not `abspath`ed:
    # `abspath` collapses `..` before the OS follows a preceding directory
    # symlink, which names a different file than the one that was checked.
    return os.path.join(".", found)


def klt() -> str:
    """The host `klt` that discovers the deck, by the precedence every
    `klt` caller in the repo shares (`_repo_utils.resolve_klt`, issue #574):
    `$KLT` when set and nonempty, else the checkout's `.venv/bin/klt`, else
    `klt` on `$PATH`. `$KLT` is the operator's selection, so one that cannot
    be executed stops staging here -- before the deck probe and the tarball
    -- instead of discovering the deck with another installation, as the
    private candidate loop this replaced did. The two automatic legs are
    executable-checked by the resolver itself."""
    venv_klt = REPO_ROOT / ".venv" / "bin" / "klt"
    resolved = resolve_klt(preferred=venv_klt)
    if resolved is None:
        die("no klt: activate the repo .venv or set $KLT to a pinned klt")
    override = os.environ.get("KLT", "")
    if override:
        # Launch the exact file that was checked: a bare name handed to
        # `subprocess.run` is searched on `$PATH` again, and could land on
        # another installation than the one `runnable` examined.
        launch = runnable(override)
        if launch is None:
            die(
                f"$KLT names {override}, which cannot be executed; point $KLT at a pinned klt, "
                f"or unset it to stage with {venv_klt} or the klt on $PATH"
            )
        return launch
    return resolved


def pinned(name: str, pin_file: Path = SETUP_ENV) -> str:
    """`name`'s value in `pin_file`, read the way `verification/check_pins.py` reads it.

    A shared pin file (`scripts/klt-pin.sh`) is held to its canonical
    column-0 form; the guarded block of `scripts/setup-env.sh` is matched the
    way the pin lint matches it, indentation aside. Unreadable, malformed,
    missing and empty pins each die with their own message, before anything
    is staged."""
    try:
        text = (REPO_ROOT / pin_file).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        die(f"cannot read the pin file {pin_file}: {exc}")
    try:
        if any(rel == pin_file for rel, _, _ in SHARED_PINS):
            value = parse_pin_file(text, pin_file, name)
        else:
            value = parse_pin_block(text).get(name)
    except ParseError as exc:
        die(f"{exc}; python3 verification/check_pins.py reports the same defect")
    if value is None:
        die(f"no {name} pin in {pin_file}")
    if not value:
        die(f"{pin_file}: pin {name} is empty")
    return value


def resolve_pdk() -> tuple[Path, str]:
    """The host `sky130A` install's variant root and version.

    The query and its decode are `_repo_utils.run_klt_pdk_find()`'s (issue
    #764), which hands back a report that names a `libs.ref`. What stays
    here is the stager's own: an unstartable `klt`, the open_pdks pin and
    the `libs.tech/klayout` the payload carries."""
    command = klt()
    try:
        report = run_klt_pdk_find(command, PDK_VARIANT)
    except OSError as exc:
        which = "$KLT" if os.environ.get("KLT") else "the resolved klt"
        die(
            f"{which} ({command}) could not be started: {exc}; point $KLT at a working pinned klt, "
            f"or unset it to stage with the checkout .venv or the klt on $PATH"
        )
    except KltPdkFindError as exc:
        die(f"`klt pdk find --pdk {PDK_VARIANT}` failed: {exc.detail}")
    version = str(report.get("version") or "")
    expected = f"open_pdks {pinned('CIEL_SKY130_VERSION')}"
    if version != expected:
        die(f"the host's {PDK_VARIANT} is `{version}`, not the pin `{expected}`")
    if not report["assets"].get("klayout"):
        die(f"the resolved {PDK_VARIANT} ships no libs.tech/klayout")
    return Path(report["assets"]["libs_ref"]).parent, version


def shard_slices(corners: list[str], count: int) -> list[list[str]]:
    base, extra = divmod(len(corners), count)
    slices: list[list[str]] = []
    start = 0
    for index in range(count):
        size = base + (1 if index < extra else 0)
        slices.append(corners[start : start + size])
        start += size
    return [slice_ for slice_ in slices if slice_]


def submit_command(tarball: Path, out: Path, klt_version: str, slices: list[list[str]], issue: int) -> str:
    tarball_arg = shlex.quote(str(tarball))
    out_arg = shlex.quote(f"{out}/run")
    shards = " \\\n      ".join(f"--shard \"{' '.join(slice_)}\"" for slice_ in slices)
    return (
        f"infra/aws/repo-script-submit.py --tarball {tarball_arg} \\\n"
        f"      --script {RUNNER} --output build/par-corners \\\n"
        f"      --pip \"klayout-tools=={klt_version}\" \\\n"
        f"      --image-profile {IMAGE_PROFILE} {shards} \\\n"
        f"      --issue {issue} --repo 2AMLogic/sky130-modexp --out {out_arg} \\\n"
        f"      --wait-for-capacity 600"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True, help="staging directory (created or reused)")
    parser.add_argument("--expect-netlist-sha256", required=True, help="sha256 the frozen netlist must hash to")
    parser.add_argument("--shards", type=int, default=3, help="number of contiguous corner slices (default 3)")
    parser.add_argument("--issue", type=int, default=0, help="issue number recorded in the printed submit commands")
    args = parser.parse_args()

    request = json.loads((REPO_ROOT / REQUEST).read_text(encoding="utf-8"))
    cell_library = request["pdk"]["cell_library"]
    corners = request["pdk"]["rebuild_corners"]
    if not 1 <= args.shards <= len(corners):
        die(f"--shards must be between 1 and the {len(corners)} corners of {REQUEST}")
    slices = shard_slices(corners, args.shards)

    netlist = (REPO_ROOT / REQUEST).parent.joinpath(request["netlist"]).resolve()
    netlist_rel = netlist.relative_to(REPO_ROOT)
    netlist_hash = sha256_of(netlist, prefix=False)
    if netlist_hash != args.expect_netlist_sha256:
        die(f"{netlist} hashes to {netlist_hash}, expected {args.expect_netlist_sha256}")

    variant_root, version = resolve_pdk()
    klt_version = pinned("KLT_VERSION", KLT_PIN)
    out = Path(args.out).resolve()
    src, tarball, marker = out / "src", out / "source.tar.gz", out / MARKER
    if out.exists() and any(out.iterdir()) and not marker.is_file():
        die(f"--out {out} is not empty and carries no {MARKER}; refusing to replace anything in it")
    for stale in (src, tarball):
        if stale.is_dir() and not stale.is_symlink():
            shutil.rmtree(stale)
        else:
            stale.unlink(missing_ok=True)
    src.mkdir(parents=True)
    marker.write_text(f"Written by {Path(__file__).name}.\n")

    for rel in (REQUEST, RUNNER):
        (src / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, src / rel)
    (src / netlist_rel).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(netlist, src / netlist_rel)

    deck = src / "pdk" / PDK_VARIANT
    deck.mkdir(parents=True)
    for name in ("SOURCES", ".config"):
        meta = variant_root / name
        if meta.is_dir():
            shutil.copytree(meta, deck / name)
        elif meta.exists():
            shutil.copy2(meta, deck / name)
    shutil.copytree(Path(variant_root / "libs.tech" / "klayout"), deck / "libs.tech" / "klayout")
    for view in VIEWS:
        shutil.copytree(variant_root / "libs.ref" / cell_library / view, deck / "libs.ref" / cell_library / view)
    lib_dir = deck / "libs.ref" / cell_library / "lib"
    lib_dir.mkdir(parents=True)
    for corner in corners:
        lib = variant_root / "libs.ref" / cell_library / "lib" / f"{cell_library}__{corner}.lib"
        if not lib.is_file():
            die(f"no liberty for corner {corner}: {lib}")
        shutil.copy2(lib, lib_dir / lib.name)

    with tarfile.open(tarball, "w:gz") as archive:
        archive.add(src, arcname=".")
        deck_arcname = PurePosixPath(deck.relative_to(src))
        deck_bytes = sum(
            member.size for member in archive.getmembers() if member.isfile() and PurePosixPath(member.name).is_relative_to(deck_arcname)
        )
    say(f"{PDK_VARIANT} {version} from {variant_root}")
    say(f"netlist {netlist_rel} sha256:{netlist_hash}")
    say(f"deck {deck_bytes} bytes uncompressed; tarball {tarball.stat().st_size} bytes {sha256_of(tarball)}")
    for index, slice_ in enumerate(slices):
        say(f"shard {index}: {' '.join(slice_)}")
    print(
        f"\nSubmit it (one submission, {len(slices)} shard job(s) on the {IMAGE_PROFILE} image):\n\n"
        f"  {submit_command(tarball, out, klt_version, slices, args.issue)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
