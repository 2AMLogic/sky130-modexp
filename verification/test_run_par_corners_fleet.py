#!/usr/bin/env python3
"""Self-test for the shard verdict in `flow/run-par-corners-fleet.py` (issue #569),
for its output collection (issue #601), for the requests it writes
(issue #612), for the environment snapshot it logs (issue #614) and for
the stderr it keeps out of the `klt` JSON (issue #606).

The runner documents success as an `ok` report in which every shard corner
reached `route`, and the rebuild collector trusts its exit status when it
mints the successor evidence record. The verdict used to scan only the
report's stage values: a report that substituted an unrequested corner for a
requested one, or that repeated one corner twice, still exited 0.

Method: stage the *real* runner and the *committed* corner request into a
throwaway source root, put a stub `klayout_tools` package first on
`$PYTHONPATH` (the runner invokes `klt` as `python -m klayout_tools.cli`),
and run the real CLI there as a subprocess -- the entry point a fleet job
runs. The stub answers exactly the four invocations the runner makes and
hard-errors on anything else, so no real `klt` is ever invoked: `--version`
prints a fixed answer, both `pdk find` probes print a fixed answer with a
diagnostic on stderr, and `place-and-route` prints the report the case
prescribes (`$STUB_STATUS`, `$STUB_CORNER_RUNS`) with a diagnostic on
stderr too. The shard is the first two committed corners; the third stands
in for "a corner the shard did not request". Each case asserts
a nonzero exit, a failure verdict line (`SHARD FAILED`, or `FATAL` when no
report is written) rather than `SHARD OK`, and that the run raised no
traceback:

1. a substituted corner (the second replaced by the third) -> nonzero,
   `SHARD FAILED`;
2. a duplicate corner (two rows for the first) -> nonzero, `SHARD FAILED`;
3. a missing corner (one row) -> nonzero, `SHARD FAILED`;
4. a non-route stage -> nonzero, `SHARD FAILED`;
5. a failed report (`status` not `ok`) -> nonzero, `SHARD FAILED`;
6. a complete map plus one extra duplicate row -> nonzero, `SHARD FAILED`
   (the row count is load-bearing here: the map alone equals the expected one);
7. no report written (the stub fails before printing one) -> nonzero, `FATAL`.

Success is not a row of its own: each report order is checked by a case
that runs the real CLI for more than the verdict. The reversed-subset
request case (12) names the corners in reverse on the command line, gets
a report whose rows are in the committed order, and asserts exit 0,
`SHARD OK` and no traceback (issue #624); the successful collection case
(8) names them in the committed order and gets a report whose rows are
reversed (issue #633). So success is required with report rows in either
order, each under a command line that named them in the other order.

Collection: with `$STUB_STAGE_FILES` set, the stub's `place-and-route` also
leaves the stage directory a routed corner leaves behind, under
`flow/.klt/place-and-route/<corner>/`: a DEF, a GDS and a Verilog netlist
for the index; a JSON metric, a report, a Tcl script and a nested OpenROAD
log to copy; a database file that belongs to neither list; and a directory
whose name ends in `.log`, which the suffix admits and the file-type check
rejects. A probe
(`sitecustomize.py`, read off the same `$PYTHONPATH`) records every recursive
walk of the runner (`Path.rglob`), every file-type check (`Path.is_file`) and
every `Path.open`, and makes `Path.rglob` / `Path.open` / `shutil.copy2` /
`Path.is_file` fail one named directory or file with `EIO` (`$STUB_FAIL_WALK`,
`$STUB_FAIL_READ` on a read-mode open, `$STUB_FAIL_WRITE` on a write-mode
open, `$STUB_FAIL_COPY`, `$STUB_FAIL_STAT`); in every other process, the stub
`klt` included, it does nothing. Every collection case arms
`$STUB_FAIL_STAT` on the first corner's database (issue #609): the
collector checks an entry's suffix before its file type, so that check is
never made on the database and nothing fails. Each case asserts the exit
status, the verdict line, no traceback, the index
(`routed-artifacts-index.json`) down to relative paths, byte counts and
SHA-256 against hashes computed here, the files under `stage-metrics/`
byte for byte, the walks, and that no entry neither suffix list names
gets a file-type check:

8. a routed corner is walked once, and every output is collected, over a
   report whose rows are in reverse order -- the failure cases keep the
   committed order;
9. a listing failure (the first corner's directory) and
10. a hash failure (its GDS) each skip that corner's metrics and index
    entry, and still collect the other corner;
11. a copy failure (its nested log) keeps that corner's completed index
    entry, and still collects the other corner.

Requests (issue #612): the runner derives the shard request from the
committed one by replacing only `pdk.rebuild_corners` -- with the requested
corners in the committed order, whatever order they were named in -- and
copies the committed request to the output untouched. The shard request the
runner owes is serialized here, from the repository's committed request with
that one list replaced, and compared byte for byte with what it wrote, in
`flow/` and in the output copy; the output copy of the committed request is
compared byte for byte with the repository's:

12. a reversed subset (`second first`) -> the shard request carries the
    committed order, exit 0, `SHARD OK` over a report whose rows are in
    the committed order -- the run the snapshot read probe and the stream
    check below ride on;
13. an unknown corner and
14. a corner named twice -> nonzero, the refusal on stderr, no traceback,
    and no shard request written anywhere.

Environment (issue #614): the runner writes the environment snapshot to
`build/par-corners/environment.txt` and logs the string it still holds in
memory, where it used to reopen the file it had just written to read the
text back -- so a read failure on that file could abort a shard whose
artifact was written. The file keeps its bytes; stdout and `run.log` keep
what a universal newline read of the file gives: CRLF and a lone CR as LF,
the trailing newlines collapsed to one. The runner writes its requests
before it takes the snapshot, so the read probe rides on the
reversed-subset run (12), whose requests and snapshot are both checked,
with `$PDK_ROOT` carrying CRLF, a lone CR and a non-ASCII character and
`$PDK_ROOT_SHIPPED`, the snapshot's last line, ending in CRLF; the write
probe has a case of its own (issue #638):

12. a read failure armed on the snapshot -> exit 0, `SHARD OK`, no
    traceback: the shard is not stopped, because the snapshot is never
    opened to read, so the armed error is never raised; the snapshot holds
    both values raw and is opened once, to write; stdout and `run.log`
    carry the file as a universal newline read gives it, ended by one
    newline;
15. a write failure on the snapshot -> nonzero, the failure on stderr,
    before either PDK probe: no probe line, no probe output, no report, no
    verdict.

Streams (issue #606): the stub prints a diagnostic on stderr in each of
the three commands whose stdout the runner keeps as JSON -- the image
probe, the shipped-deck probe and the routing request -- beside what it
prints on stdout. The runner's `run` helper takes the stderr file as a
required argument and opens it for the command; it used to let a call
leave it out and then merged the two streams into the JSON file. The
reversed-subset run (12) is checked on each of the six files alone:

12. a run that reaches routing -> each JSON file holds exactly what the
    stub printed on stdout (`{}` for a PDK probe, the report for the
    routing request) and each stderr file exactly the diagnostic of its
    own command, so a runner that merges the streams of any of the three
    commands, gives one another's stderr file or writes no stderr file
    for one fails that case.

The shard child inherits nothing (issue #604): it runs with the module
path, the PDK path, the stub's controls and a `$PATH` that holds only an
empty fixture directory. Before, the child kept this test's `$PATH`, so
the real runner's environment report ran whatever `openroad` and `yosys`
the host had installed -- once per tool per case, outside every assertion.
Recording stand-ins for both now sit first on the parent `$PATH`, where a
host's own install would; no case may launch them. They are stand-ins of
`_path_standins.py`, the fixture the stager's self-test shares for the
tool it guards (issue #615).

Usage: python3 verification/test_run_par_corners_fleet.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _path_standins import launches, standins_on_parent_path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
RUNNER = Path("flow/run-par-corners-fleet.py")
REQUEST = Path("flow/par-modexp-corners.json")
STAGE_ROOT = Path("flow/.klt/place-and-route")
OUT = Path("build/par-corners")
HASHED_SUFFIXES = (".def", ".gds", ".v")
KEPT_SUFFIXES = (".json", ".rpt", ".log", ".tcl")
OK_LINE = "SHARD OK: every corner reached route"
FAIL_LINE = "SHARD FAILED"
NO_REPORT_LINE = "FATAL: no klt report was written"
COLLECT_LINE = "could not collect every output of {}"
INJECTED_LINE = "[Errno 5] injected {} failure"
SENTINEL_TOOLS = ("openroad", "yosys")
EMPTY_BIN = Path("empty-bin")
SHARD_REQUEST = Path("flow/par-modexp-corners.shard.json")
UNKNOWN_LINE = f"corner(s) not in {REQUEST}: no-such-corner"
TWICE_LINE = "a corner was named more than once"
ENVIRONMENT = OUT / "environment.txt"
LOG = OUT / "run.log"
RAW_PDK_ROOT = "/opt\r\npdk\rcorners é"
RAW_SHIPPED_ROOT = "pdk\r\n"
EMITTED_AFTER_SNAPSHOT = ("image find_pdk", "shipped deck find_pdk", "place-and-route rc=", OK_LINE, FAIL_LINE)
WRITTEN_AFTER_SNAPSHOT = ("pdk-find-image.json", "pdk-find-shipped.json", "corner-rebuild-output.json")

STUB_KLT = r'''import json
import os
import sys

argv = sys.argv[1:]
pdk_root = os.environ["STUB_PDK_ROOT"]
find = ["pdk", "find", "--pdk", "sky130A", "--format", "json"]
place_and_route = [
    "place-and-route", "flow/par-modexp-corners.shard.json",
    "--pdk", "sky130A", "--pdk-root", pdk_root,
    "--backend", "local", "--format", "json",
]


def diagnostic(message):
    print(f"stub klt: {message}", file=sys.stderr)


if argv == ["--version"]:
    print("klt 0.0.0-stub")
elif argv == find:
    diagnostic("image find_pdk")
    print("{}")
elif argv == [*find, "--pdk-root", pdk_root]:
    diagnostic("shipped deck find_pdk")
    print("{}")
elif argv == place_and_route:
    diagnostic("place-and-route")
    for corner, files in json.loads(os.environ.get("STUB_STAGE_FILES", "{}")).items():
        for relative, text in files.items():
            target = os.path.join("flow/.klt/place-and-route", corner, relative)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(text.encode("utf-8"))
    if "STUB_CORNER_RUNS" not in os.environ:
        sys.exit("stub klt: place-and-route failed before writing a report")
    print(json.dumps({
        "status": os.environ["STUB_STATUS"],
        "corner_runs": [
            {"corner": corner, "stage_reached": stage}
            for corner, stage in json.loads(os.environ["STUB_CORNER_RUNS"])
        ],
    }))
else:
    sys.exit(f"stub klt: unexpected argv {argv}")
'''

PROBE = r'''import atexit
import errno
import os
import shutil
import sys
from pathlib import Path

if sys.argv[0].endswith("run-par-corners-fleet.py"):
    calls = []
    rglob, path_open, copy2, is_file = Path.rglob, Path.open, shutil.copy2, Path.is_file

    def counted_rglob(self, pattern, *args, **kwargs):
        calls.append(f"rglob {self}")
        if str(self) == os.environ.get("STUB_FAIL_WALK"):
            raise OSError(errno.EIO, "injected walk failure")
        return rglob(self, pattern, *args, **kwargs)

    def failing_is_file(self, *args, **kwargs):
        calls.append(f"is_file {self}")
        if str(self) == os.environ.get("STUB_FAIL_STAT"):
            raise OSError(errno.EIO, "injected stat failure")
        return is_file(self, *args, **kwargs)

    def failing_open(self, *args, **kwargs):
        mode = args[0] if args else kwargs.get("mode", "r")
        calls.append(f"open {mode} {self}")
        kind = "write" if any(flag in mode for flag in "wax+") else "read"
        if str(self) == os.environ.get(f"STUB_FAIL_{kind.upper()}"):
            raise OSError(errno.EIO, f"injected {kind} failure")
        return path_open(self, *args, **kwargs)

    def failing_copy2(source, *args, **kwargs):
        if str(source) == os.environ.get("STUB_FAIL_COPY"):
            raise OSError(errno.EIO, "injected copy failure")
        return copy2(source, *args, **kwargs)

    Path.rglob, Path.open, shutil.copy2, Path.is_file = counted_rglob, failing_open, failing_copy2, failing_is_file

    def report():
        with open(os.environ["STUB_PROBE_LOG"], "w", encoding="utf-8") as log:
            log.write("\n".join(calls) + "\n")

    atexit.register(report)
'''

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def stage(source_root: Path, probe: bool = False) -> Path:
    """Make `source_root` the source root a fleet job runs in: the real runner, the committed request, the stub `klt` ahead of any installed one, and an empty directory for the child's `$PATH`; with `probe`, the walk-counting probe too."""
    for relative in (RUNNER, REQUEST):
        target = source_root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / relative, target)
    stub = source_root / "klayout_tools"
    stub.mkdir()
    (source_root / EMPTY_BIN).mkdir()
    (stub / "__init__.py").write_text("", encoding="utf-8")
    (stub / "cli.py").write_text(STUB_KLT, encoding="utf-8")
    if probe:
        (source_root / "sitecustomize.py").write_text(PROBE, encoding="utf-8")
    return source_root


def sentinel_problems(log: Path) -> list[str]:
    """Whether a stand-in on the parent `$PATH` was launched, as the problem it is, naming the tools; the log is cleared for the next case either way."""
    launched = launches(log)
    return [f"launched the stand-ins on the parent $PATH: {launched}"] if launched else []


def run_shard(
    source_root: Path,
    corners: list[str],
    runs: list[list[str]] | None,
    status: str,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = {
        "PYTHONPATH": str(source_root),
        "PDK_ROOT_SHIPPED": "pdk",
        "STUB_PDK_ROOT": str((source_root / "pdk").resolve()),
        "STUB_STATUS": status,
        "PATH": str(source_root / EMPTY_BIN),
    }
    if runs is not None:
        env["STUB_CORNER_RUNS"] = json.dumps(runs)
    env.update(extra_env or {})
    return subprocess.run(
        [sys.executable, str(RUNNER), *corners],
        cwd=source_root,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )


def snapshot_env(source_root: Path, probe_log: Path, failed: str) -> dict[str, str]:
    """The environment of a run whose snapshot the probe fails to `read` or `write`: `$PDK_ROOT` carries CRLF, a lone CR and a non-ASCII character, `$PDK_ROOT_SHIPPED` ends in CRLF (the stub `klt` is told the root it resolves to, so it still answers the routing request), and the probe is armed on the snapshot."""
    return {
        "STUB_PROBE_LOG": str(probe_log),
        "PDK_ROOT": RAW_PDK_ROOT,
        "PDK_ROOT_SHIPPED": RAW_SHIPPED_ROOT,
        "STUB_PDK_ROOT": str((source_root / RAW_SHIPPED_ROOT).resolve()),
        f"STUB_FAIL_{failed.upper()}": str(ENVIRONMENT),
    }


def stage_files(corner: str) -> dict[str, str]:
    """The stage directory the stub leaves for `corner`: three routed artifacts for the index, four metrics and logs to copy (one of them nested), a database in neither list, and a directory named like a log."""
    return {
        "modexp.def": f"DEF {corner}\n" + "".join(f"+ ROUTED seg{n}\n" for n in range(64)),
        "modexp.gds": f"GDS {corner}\n" + "records" * 200 + "\n",
        "modexp.v": f"// Verilog netlist routed for {corner}\nmodule modexp (); endmodule\n",
        "metrics.json": json.dumps({"corner": corner, "stage": "route", "wirelength_um": 4321}, indent=2) + "\n",
        "summary.rpt": f"route summary for {corner}\n",
        "route.tcl": f"source -echo route.tcl ({corner})\n",
        "nested/openroad.log": f"[INFO PRT-0019]     worst slack {corner}\n" * 12,
        "logs.log/notes.txt": f"notes on {corner}\n",
        "modexp.odb": "OpenROAD database\n",
    }


def expected_index(corner: str) -> dict[str, dict]:
    """The index entry the fixture promises for `corner`, hashed here rather than through any of the runner's code."""
    index: dict[str, dict] = {}
    for relative, text in stage_files(corner).items():
        if Path(relative).suffix in HASHED_SUFFIXES:
            data = text.encode("utf-8")
            index[relative] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return index


def copied(source_root: Path, corner: str) -> dict[str, bytes] | None:
    """The files under `stage-metrics/<corner>` by relative path, or None when the runner left no such directory."""
    target = source_root / OUT / "stage-metrics" / corner
    if not target.is_dir():
        return None
    return {
        str(path.relative_to(target)): path.read_bytes()
        for path in target.rglob("*")
        if path.is_file()
    }


def check_collection(
    source_root: Path,
    probe_log: Path,
    done: subprocess.CompletedProcess[str],
    shard: list[str],
    failure: tuple[str, str] | None,
) -> list[str]:
    """Problems in a collected run. `failure` is the probe's kind of failure (`walk`, `read`, `copy`) and the path, relative to the first shard corner's directory, it was aimed at (the directory itself for `walk`)."""
    problems: list[str] = []
    if done.returncode != 0 or OK_LINE not in done.stdout:
        problems.append(f"exit {done.returncode}, wanted 0 with {OK_LINE!r}")
    if "Traceback" in done.stderr:
        problems.append("traceback on stderr")
    first, second = shard
    wanted_index: dict[str, dict] = {}
    wanted_metrics: dict[str, list[str]] = {}
    for corner in shard:
        kept = sorted(rel for rel in stage_files(corner) if Path(rel).suffix in KEPT_SUFFIXES)
        if corner == first and failure:
            kind, relative = failure
            line = f"{COLLECT_LINE.format(first)}: {INJECTED_LINE.format(kind)}"
            if line not in done.stdout:
                problems.append(f"missing {line!r}")
            if kind != "copy":
                continue
            kept = kept[: kept.index(relative)]
        wanted_index[corner] = expected_index(corner)
        wanted_metrics[corner] = kept
    if COLLECT_LINE.format(second) in done.stdout:
        problems.append(f"unexpected {COLLECT_LINE.format(second)!r}")
    try:
        index = json.loads((source_root / OUT / "routed-artifacts-index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        index = f"unreadable ({exc})"
    if index != wanted_index:
        problems.append(f"index {index}, wanted {wanted_index}")
    for corner in shard:
        found = copied(source_root, corner)
        if found is None:
            if corner in wanted_metrics:
                problems.append(f"no stage-metrics directory for {corner}")
            continue
        if corner not in wanted_metrics:
            problems.append(f"stage-metrics directory for {corner}, wanted none")
        elif set(found) != set(wanted_metrics[corner]):
            problems.append(f"copied {sorted(found)} for {corner}, wanted {wanted_metrics[corner]}")
        elif any(found[rel] != stage_files(corner)[rel].encode("utf-8") for rel in found):
            problems.append(f"copied bytes differ from the stage files for {corner}")
    calls = probe_log.read_text(encoding="utf-8").splitlines() if probe_log.exists() else []
    walks = [call for call in calls if call.startswith("rglob ")]
    wanted_walks = [f"rglob {STAGE_ROOT / corner}" for corner in shard]
    if walks != wanted_walks:
        counts = {corner: walks.count(f"rglob {STAGE_ROOT / corner}") for corner in shard}
        problems.append(f"recursive walks per corner {counts}, wanted 1 each and nothing else: {walks}")
    checked = [call.removeprefix("is_file ") for call in calls if call.startswith("is_file ")]
    ignored = [path for path in checked if Path(path).suffix not in HASHED_SUFFIXES + KEPT_SUFFIXES]
    if ignored:
        problems.append(f"file-type checks on entries neither suffix list names: {ignored}")
    return problems


def request_problems(source_root: Path, done: subprocess.CompletedProcess[str], wanted: list[str]) -> list[str]:
    """Problems in the requests a valid run leaves behind. `wanted` is the shard's corners, in the committed order: the shard request, in `flow/` and in its output copy, must be the committed request serialized here with only `pdk.rebuild_corners` replaced by them, byte for byte; the output copy of the committed request must equal the repository's; and the run must exit 0 with the verdict."""
    problems: list[str] = []
    if done.returncode != 0 or OK_LINE not in done.stdout:
        problems.append(f"exit {done.returncode}, wanted 0 with {OK_LINE!r}")
    if "Traceback" in done.stderr:
        problems.append("traceback on stderr")
    committed = json.loads((REPO_ROOT / REQUEST).read_text(encoding="utf-8"))
    committed["pdk"]["rebuild_corners"] = wanted
    expected = (json.dumps(committed, indent=2) + "\n").encode("utf-8")
    for path in (source_root / SHARD_REQUEST, source_root / OUT / SHARD_REQUEST.name):
        found = path.read_bytes() if path.is_file() else None
        if found != expected:
            problems.append(f"{path} is not the committed request with only pdk.rebuild_corners={wanted}: {found!r}")
    copied = source_root / OUT / REQUEST.name
    if not copied.is_file() or copied.read_bytes() != (REPO_ROOT / REQUEST).read_bytes():
        problems.append(f"the output copy of {REQUEST} is not the source byte for byte")
    return problems


def refusal_problems(source_root: Path, done: subprocess.CompletedProcess[str], line: str) -> list[str]:
    """Problems in a run whose corner names the runner refuses: it must exit nonzero with `line` on stderr, raise no traceback, and leave no shard request behind, in `flow/` or in the output."""
    problems: list[str] = []
    if done.returncode == 0:
        problems.append("exit 0, wanted nonzero")
    if line not in done.stderr:
        problems.append(f"missing {line!r} on stderr")
    if "Traceback" in done.stderr:
        problems.append("traceback on stderr")
    written = [str(path) for path in (source_root / SHARD_REQUEST, source_root / OUT / SHARD_REQUEST.name) if path.exists()]
    if written:
        problems.append(f"wrote a shard request it had refused: {written}")
    return problems


def environment_problems(source_root: Path, probe_log: Path, done: subprocess.CompletedProcess[str]) -> list[str]:
    """Problems in a run that reached routing with `$PDK_ROOT` holding CRLF, a lone CR and a non-ASCII character and `$PDK_ROOT_SHIPPED` ending in CRLF: it must exit 0 with the verdict and no traceback; the snapshot must hold both raw, so that it ends in CRLF plus LF; stdout and `run.log` must carry the file as a universal newline read gives it (what the runner owes is derived here from the file it wrote, never from the runner's code), ended by exactly one newline; and the runner must have opened the snapshot exactly once, to write."""
    problems: list[str] = []
    if done.returncode != 0 or OK_LINE not in done.stdout:
        problems.append(f"exit {done.returncode}, wanted 0 with {OK_LINE!r}")
    if "Traceback" in done.stderr:
        problems.append("traceback on stderr")
    snapshot = source_root / ENVIRONMENT
    try:
        raw = snapshot.read_bytes()
        log = (source_root / LOG).read_bytes()
    except OSError as exc:
        return problems + [f"unreadable output ({exc})"]
    wanted_raw = (
        (f"env_PDK_ROOT={RAW_PDK_ROOT}\n", "$PDK_ROOT"),
        (f"{(source_root / RAW_SHIPPED_ROOT).resolve()}\n", "the shipped PDK root, CRLF included"),
    )
    for wanted, label in wanted_raw:
        if wanted.encode("utf-8") not in raw:
            problems.append(f"the snapshot does not hold {label} raw: {raw[-200:]!r}")
    logged = snapshot.read_text(encoding="utf-8").rstrip("\n") + "\n"
    for name, text in (("stdout", done.stdout), ("run.log", log.decode("utf-8"))):
        _, found, after = text.partition(logged)
        if not found or after.startswith("\n"):
            problems.append(f"{name} does not carry the snapshot as a universal newline read gives it, ended by one newline")
    calls = probe_log.read_text(encoding="utf-8").splitlines() if probe_log.exists() else []
    opens = [call for call in calls if call.endswith(f" {ENVIRONMENT}")]
    wanted = [f"open w {ENVIRONMENT}"]
    if opens != wanted:
        problems.append(f"opens of {ENVIRONMENT}: {opens}, wanted {wanted}")
    return problems


def stopped_problems(source_root: Path, done: subprocess.CompletedProcess[str]) -> list[str]:
    """Problems in a run whose snapshot write the probe failed: the runner must stop on that failure, before either PDK probe -- nonzero exit with the injected failure on stderr, and nothing the probes or the routing would leave: no line the runner emits only later, no file it writes only later."""
    problems: list[str] = []
    if done.returncode == 0:
        problems.append("exit 0, wanted nonzero")
    if INJECTED_LINE.format("write") not in done.stderr:
        problems.append(f"missing {INJECTED_LINE.format('write')!r} on stderr")
    for line in EMITTED_AFTER_SNAPSHOT:
        if line in done.stdout:
            problems.append(f"emitted {line!r} after the snapshot write failed")
    for name in WRITTEN_AFTER_SNAPSHOT:
        if (source_root / OUT / name).exists():
            problems.append(f"wrote {name} after the snapshot write failed")
    return problems


def diagnostic(message: str) -> bytes:
    """The line the stub `klt` prints on stderr for the command `message` names."""
    line = f"stub klt: {message}\n"
    return line.encode("utf-8")


def routing_stdout(status: str, runs: list[list[str]]) -> bytes:
    """What the stub `klt` prints on stdout for a routing request: the report it builds from `status` and `runs`, serialized here rather than read off the stub's own code."""
    report = {
        "status": status,
        "corner_runs": [{"corner": corner, "stage_reached": stage} for corner, stage in runs],
    }
    return (json.dumps(report) + "\n").encode("utf-8")


def stream_problems(source_root: Path, report: bytes) -> list[str]:
    """Problems in the six files the three `klt` commands leave in a run that reached routing, each judged alone and in the runner's invocation order: a JSON file must hold exactly what the stub printed on stdout (`{}` for a PDK probe, `report` for the routing request) and the stderr file beside it exactly the diagnostic the stub printed with it, so no message printed on one stream may reach the other file."""
    problems: list[str] = []
    for path, wanted in (
        (OUT / "pdk-find-image.json", b"{}\n"),
        (OUT / "pdk-find-image.err", diagnostic("image find_pdk")),
        (OUT / "pdk-find-shipped.json", b"{}\n"),
        (OUT / "pdk-find-shipped.err", diagnostic("shipped deck find_pdk")),
        (OUT / "corner-rebuild-output.json", report),
        (OUT / "klt-stderr.log", diagnostic("place-and-route")),
    ):
        try:
            found = (source_root / path).read_bytes()
        except OSError as exc:
            found = f"unreadable ({exc})"
        if found != wanted:
            problems.append(f"{path} holds {found!r}, wanted {wanted!r}")
    return problems


def main() -> int:
    committed = json.loads((REPO_ROOT / REQUEST).read_text(encoding="utf-8"))["pdk"][
        "rebuild_corners"
    ]
    if len(committed) < 3:
        raise RuntimeError(f"{REQUEST} names fewer than three corners; this self-test needs three")
    first, second, third = committed[:3]
    shard = [first, second]
    cases = [
        ("a substituted corner exits nonzero", shard, [[first, "route"], [third, "route"]], "ok"),
        ("a duplicate corner exits nonzero", shard, [[first, "route"], [first, "route"]], "ok"),
        ("a missing corner exits nonzero", shard, [[first, "route"]], "ok"),
        ("a non-route stage exits nonzero", shard, [[first, "route"], [second, "place"]], "ok"),
        ("a failed report exits nonzero", shard, [[first, "route"], [second, "route"]], "error"),
        ("a complete map plus an extra duplicate row exits nonzero", shard, [[first, "route"], [second, "route"], [first, "route"]], "ok"),
        ("no report exits nonzero", shard, None, "ok"),
    ]
    with tempfile.TemporaryDirectory(prefix="par-corners-verdict-") as tmp, standins_on_parent_path(Path(tmp) / "sentinels", SENTINEL_TOOLS) as sentinel_log:
        for number, (label, corners, runs, status) in enumerate(cases, 1):
            done = run_shard(stage(Path(tmp) / f"case-{number}"), corners, runs, status)
            problems = sentinel_problems(sentinel_log)
            if done.returncode == 0:
                problems.append("exit 0, wanted nonzero")
            if OK_LINE in done.stdout:
                problems.append(f"unexpected {OK_LINE!r}")
            if runs is not None and FAIL_LINE not in done.stdout:
                problems.append(f"missing {FAIL_LINE!r}")
            if runs is None and NO_REPORT_LINE not in done.stdout:
                problems.append(f"missing {NO_REPORT_LINE!r}")
            if "Traceback" in done.stderr:
                problems.append("traceback on stderr")
            detail = "; ".join(problems)
            if problems:
                detail += " | stdout tail: " + " / ".join(done.stdout.strip().splitlines()[-3:])
            check(f"case {number}: {label}", not problems, detail)
        routed = [[first, "route"], [second, "route"]]
        routed_reversed = [[second, "route"], [first, "route"]]
        tree = json.dumps({corner: stage_files(corner) for corner in shard})
        collection_cases = [
            ("a routed corner is walked once and collected whole over a report whose rows are in reverse order", None, routed_reversed),
            ("a listing failure skips that corner's metrics and index entry", ("walk", ""), routed),
            ("a hash failure skips that corner's metrics and index entry", ("read", "modexp.gds"), routed),
            ("a copy failure keeps that corner's completed index entry", ("copy", "nested/openroad.log"), routed),
        ]
        for number, (label, failure, runs) in enumerate(collection_cases, len(cases) + 1):
            source_root = stage(Path(tmp) / f"case-{number}", probe=True)
            probe_log = Path(tmp) / f"case-{number}.probe"
            env = {
                "STUB_STAGE_FILES": tree,
                "STUB_PROBE_LOG": str(probe_log),
                "STUB_FAIL_STAT": str(STAGE_ROOT / first / "modexp.odb"),
            }
            if failure:
                kind, relative = failure
                env[f"STUB_FAIL_{kind.upper()}"] = str(STAGE_ROOT / first / relative)
            done = run_shard(source_root, shard, runs, "ok", env)
            problems = check_collection(source_root, probe_log, done, shard, failure) + sentinel_problems(sentinel_log)
            check(f"case {number}: {label}", not problems, "; ".join(problems))
        request_cases = [
            ("a reversed subset is the committed request with its corners in the committed order, a read failure on the snapshot does not stop the shard, which writes it once, raw, and logs it with CRLF and CR as LF, and each klt command's JSON and stderr land in separate files", [second, first], [first, second], None),
            ("an unknown corner is refused", [first, "no-such-corner"], None, UNKNOWN_LINE),
            ("a corner named twice is refused", [first, second, first], None, TWICE_LINE),
        ]
        for number, (label, corners, wanted, refusal) in enumerate(request_cases, len(cases) + len(collection_cases) + 1):
            source_root = stage(Path(tmp) / f"case-{number}", probe=wanted is not None)
            probe_log = Path(tmp) / f"case-{number}.probe"
            env = snapshot_env(source_root, probe_log, "read") if wanted else None
            done = run_shard(source_root, corners, routed, "ok", env)
            if wanted:
                problems = request_problems(source_root, done, wanted) + environment_problems(source_root, probe_log, done) + stream_problems(source_root, routing_stdout("ok", routed))
            else:
                problems = refusal_problems(source_root, done, refusal)
            problems += sentinel_problems(sentinel_log)
            check(f"case {number}: {label}", not problems, "; ".join(problems))
        environment_cases = [
            ("a write failure on the snapshot stops the shard before the probes", "write"),
        ]
        for number, (label, failed) in enumerate(environment_cases, len(cases) + len(collection_cases) + len(request_cases) + 1):
            source_root = stage(Path(tmp) / f"case-{number}", probe=True)
            probe_log = Path(tmp) / f"case-{number}.probe"
            done = run_shard(source_root, shard, routed, "ok", snapshot_env(source_root, probe_log, failed))
            problems = stopped_problems(source_root, done) + sentinel_problems(sentinel_log)
            check(f"case {number}: {label}", not problems, "; ".join(problems))
    total = len(cases) + len(collection_cases) + len(request_cases) + len(environment_cases)
    print(f"{total - len(failures)}/{total} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
