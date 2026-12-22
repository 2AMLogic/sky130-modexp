#!/usr/bin/env python3
"""Self-test for the pin reads in `flow/stage-par-corners-fleet.py` (issue #585).

The stager gates the host deck on `CIEL_SKY130_VERSION` (the pinned-versions
block of `scripts/setup-env.sh`) and builds the worker's `--pip` argument
from `KLT_VERSION` (`scripts/klt-pin.sh`). It used to read both with a
private, column-zero regex while CI's pin lint (`verification/check_pins.py`)
matches the setup block after stripping indentation, so indenting the PDK pin
by two spaces passed lint and stopped staging with `no CIEL_SKY130_VERSION pin
in scripts/setup-env.sh`, before the tarball was written. The stager now reads
both through the checker's own parsers: a pin the lint accepts is one staging
reads.

Method: lay out a throwaway checkout -- the real stager, runner, checker and
`_repo_utils.py`, the committed corner request with the frozen netlist it
names, the pin files, the doc table and the CI workflow -- and a stub `klt`
that answers exactly `pdk find --pdk sky130A --format json` and hard-errors on
anything else, so no real `klt` is ever invoked. The synthetic `sky130A`
install is laid out once for the whole run and every case stages from it: the
stager only reads it, into its `--out`. Each case mutates the checkout, says
how the stager is given the stub, runs the real stager CLI there as a
subprocess, and asserts the exit status, the diagnostic, and whether an
archive was written. The real
pin lint runs there with `--repo-root` only in the cases that ask for it:
the baseline, the indented setup pin and the malformed or missing pin
fixtures, where the checker and the stager are compared on the changed pin
inputs. The host deck and `klt` layout cases carry the baseline's pin,
documentation and CI files, so they do not launch the checker again:

1. the committed pin files stage the request: the payload carries the
   request, the runner, the netlist and the pruned deck byte-for-byte, and
   the submit command carries `--pip "klayout-tools==<KLT_VERSION>"`;
2. an indented `CIEL_SKY130_VERSION` passes the lint and stages a payload
   whose paths and bytes, and whose submit command, equal case 1's;
3. a missing `CIEL_SKY130_VERSION` fails naming the pin, before an archive;
4. an empty `CIEL_SKY130_VERSION` fails naming the pin, before an archive;
5. a `scripts/setup-env.sh` with no pinned-versions marker fails naming the
   file, without a traceback, before an archive;
6. an indented `KLT_VERSION` fails naming the non-canonical line, without a
   traceback, before an archive;
7. a missing `scripts/klt-pin.sh` fails naming the file, without a
   traceback, before an archive;
8. a host deck at another open_pdks revision fails naming both revisions,
   before an archive;
9. a bumped `KLT_VERSION` moves the worker's `--pip` argument.

How the stager finds `klt` is part of every case (issue #574): it resolves
through `_repo_utils.resolve_klt()`, where a nonempty `$KLT` is
authoritative. Most cases pin the stub through it; three say otherwise:

10. a `$KLT` naming a missing file stops staging naming that override, before
    an archive, even beside a working checkout `.venv/bin/klt` -- the
    fallback the stager's private candidate loop used to take silently;
11. an unset `$KLT` stages through the checkout's `.venv/bin/klt`;
12. an unset `$KLT` stages through the `klt` on `$PATH` when the checkout's
    `.venv/bin/klt` exists without its execute bit.

Cases 11 and 12 stage the payload and the submit command of case 1, whose
`$KLT` names a valid override.

The stager child inherits nothing (issue #600): it runs with the two
variables the stub reads, a `$PATH` that is empty or holds only the case's
own directories, and `$KLT` when the case gives one. Before, the child kept
this test's `$PATH`, so a checkout stub that could not run -- on a `noexec`
temporary filesystem -- sent the resolver to the host's `klt`, which began
staging the installed PDK. A sentinel `klt` now sits first on the parent
`$PATH`, where a host's own install would; it only records that it was
launched, and no case may launch it. It is a stand-in of
`_path_standins.py`, the fixture the runner's self-test shares for the
tools it guards (issue #615):

13. an unset `$KLT` beside a checkout `.venv/bin/klt` without its execute
    bit and no `klt` on `$PATH` fails before an archive, without reaching
    the sentinel.

The host deck query itself is `_repo_utils.run_klt_pdk_find()` (issue #764),
the one `klt pdk find` decode the gate-level cross-check and the equivalence
runner share:

14. a `klt pdk find` that resolves no PDK -- exit 1, klt's JSON error
    document on stderr -- fails naming klt's own message, before an
    archive. The stager's private decode printed the whole multi-line
    document after `failed:`; the message now arrives unwrapped.

Beyond the cases, the staging log's two digests are held to the files they
name (issue #587): the netlist line to a hash of the committed netlist, and
the tarball line's size and checksum to the archive the stager just wrote,
each computed here through none of the stager's code. Its deck byte count
is held to the sum of the fixture's deck file lengths (issue #608), in a
fixture that reaches `tech.lyt` through a symlink and a hardlink as well:
the stager copies both as regular files, so the count covers them.

And the submit command is held to the shell an operator pastes it into,
as printed (issue #560). Every numbered case stages into a directory of
its own under a shell-safe root, so the committed-pin case's own command
is the one held to printing both paths unquoted. The committed checkout
is then staged once more into each of five directories whose names need
quoting (a space; a single quote and a `$`; a newline; a backslash before
a newline; a carriage return), and each `--tarball` and `--out` value of
the command the CLI printed must come back as ONE word, read both as
shlex reads it and as bash itself tokenizes it (they disagree on a `$`
inside double quotes). Only the printed command is parsed; nothing is
executed.

Usage: python3 verification/test_stage_par_corners_fleet.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from _path_standins import launches, standins_on_parent_path
from check_pins import ParseError, parse_pin_block, parse_pin_file

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
STAGER = Path("flow/stage-par-corners-fleet.py")
RUNNER = Path("flow/run-par-corners-fleet.py")
REQUEST = Path("flow/par-modexp-corners.json")
CHECKER = Path("verification/check_pins.py")
SETUP_REL = Path("scripts/setup-env.sh")
KLT_PIN_REL = Path("scripts/klt-pin.sh")
VARIANT = "sky130A"
ARCHIVE = Path("source.tar.gz")
SUBMITTER = "infra/aws/repo-script-submit.py"

REQUEST_DOC: dict = json.loads((REPO_ROOT / REQUEST).read_text(encoding="utf-8"))
NETLIST_REL = (REPO_ROOT / REQUEST).parent.joinpath(REQUEST_DOC["netlist"]).resolve().relative_to(REPO_ROOT)
NETLIST_SHA = hashlib.sha256((REPO_ROOT / NETLIST_REL).read_bytes()).hexdigest()
CELL_LIBRARY: str = REQUEST_DOC["pdk"]["cell_library"]
CORNERS: list[str] = REQUEST_DOC["pdk"]["rebuild_corners"]

# What the stager copies into its payload or reads a pin from, plus what the
# pin lint reads: a checkout carrying these is one both can run in.
CHECKOUT_FILES = (
    STAGER,
    RUNNER,
    REQUEST,
    NETLIST_REL,
    CHECKER,
    Path("verification/_repo_utils.py"),
    SETUP_REL,
    KLT_PIN_REL,
    Path("scripts/cocotb-pin.sh"),
    Path("docs/environment.md"),
    Path(".github/workflows/ci.yml"),
)

STUB_KLT = """\
import json
import os
import sys

argv = sys.argv[1:]
if argv == ["pdk", "find", "--pdk", "sky130A", "--format", "json"]:
    message = os.environ.get("STUB_PDK_FIND_ERROR")
    if message:
        # No PDK, as klt reports it: nothing on stdout, its error document
        # (indented, so it spans several lines) on stderr, exit 1.
        document = {"schema_version": 1, "error": {"command": "pdk find", "message": message}}
        print(json.dumps(document, indent=2), file=sys.stderr)
        sys.exit(1)
    root = os.environ["STUB_PDK_ROOT"]
    print(json.dumps({
        "version": "open_pdks " + os.environ["STUB_PDK_REVISION"],
        "assets": {
            "libs_ref": os.path.join(root, "libs.ref"),
            "klayout": os.path.join(root, "libs.tech", "klayout"),
        },
    }))
else:
    sys.exit(f"stub klt: unexpected argv {argv}")
"""

failures: list[str] = []
checks_run = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks_run
    checks_run += 1
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def _pin(name: str, rel: Path) -> str:
    """The committed pin, read with the lint's own parsers so an indented or
    commented assignment the lint accepts is a fixture this test can build."""
    text = (REPO_ROOT / rel).read_text(encoding="utf-8")
    try:
        value = parse_pin_file(text, rel, name) if rel == KLT_PIN_REL else parse_pin_block(text).get(name)
    except ParseError as exc:
        raise RuntimeError(f"{exc}; self-test fixture cannot be built") from exc
    if not value:
        raise RuntimeError(f"{rel} has no {name} value; self-test fixture cannot be built")
    return value


KLT_VER = _pin("KLT_VERSION", KLT_PIN_REL)
CIEL_REV = _pin("CIEL_SKY130_VERSION", SETUP_REL)
OTHER_REV = "0123456789abcdef0123456789abcdef01234567"
NO_PDK_MESSAGE = (
    f"no supported-layout PDK install providing variant '{VARIANT}' was found. "
    "Searched, in order: PDK_ROOT environment variable (/nowhere)."
)
BUMP_VER = f"99.{KLT_VER}"

Mutation = Callable[[Path], None]


def _edit(rel: Path, fn: Callable[[str], str]) -> Mutation:
    """Rewrite `rel` with `fn`; a rewrite that changes nothing is a broken fixture, not a pass."""

    def apply(root: Path) -> None:
        path = root / rel
        before = path.read_text(encoding="utf-8")
        after = fn(before)
        if after == before:
            raise RuntimeError(f"mutation of {rel} changed nothing; self-test fixture cannot be built")
        path.write_text(after, encoding="utf-8")

    return apply


def _line(name: str) -> str:
    """Matches `name`'s assignment line, with any existing indentation and trailing comment."""
    return rf"^[ \t]*{name}=[^\n]*\n?"


def _indent(name: str) -> Callable[[str], str]:
    """Two more leading spaces on the assignment, whatever indentation it already has."""
    return lambda s: re.sub(rf"^([ \t]*)({name}=)", r"\1  \2", s, count=1, flags=re.MULTILINE)


def _empty(name: str) -> Callable[[str], str]:
    return lambda s: re.sub(rf'^([ \t]*{name}=)"[^"]*"', r'\1""', s, count=1, flags=re.MULTILINE)


def _bump(name: str, value: str) -> Callable[[str], str]:
    return lambda s: re.sub(rf'^({name}=)"[^"]*"', rf'\g<1>"{value}"', s, count=1, flags=re.MULTILINE)


@dataclass
class Case:
    label: str
    stages: bool
    diagnostic: str = ""
    mutation: Mutation | None = None
    revision: str = CIEL_REV
    # Whether the pin lint runs in the case's checkout, and what it must
    # return: True clean, False a mismatch, None not run.
    lints: bool | None = None
    # How the stager is given `klt`: override, missing, venv or path (see `stage`).
    klt: str = "override"
    # The message of the error document the stub answers `pdk find` with
    # (exit 1, nothing on stdout); empty for a stub that resolves the deck.
    find_error: str = ""


CASES = [
    Case("the committed pin files stage the request", True, f'--pip "klayout-tools=={KLT_VER}"', lints=True),
    Case(
        "an indented CIEL_SKY130_VERSION passes the lint and stages",
        True,
        f'--pip "klayout-tools=={KLT_VER}"',
        _edit(SETUP_REL, _indent("CIEL_SKY130_VERSION")),
        lints=True,
    ),
    Case(
        "a missing CIEL_SKY130_VERSION fails before an archive",
        False,
        f"no CIEL_SKY130_VERSION pin in {SETUP_REL}",
        _edit(SETUP_REL, lambda s: re.sub(_line("CIEL_SKY130_VERSION"), "", s, count=1, flags=re.MULTILINE)),
        lints=False,
    ),
    Case(
        "an empty CIEL_SKY130_VERSION fails before an archive",
        False,
        f"{SETUP_REL}: pin CIEL_SKY130_VERSION is empty",
        _edit(SETUP_REL, _empty("CIEL_SKY130_VERSION")),
        lints=False,
    ),
    Case(
        "a setup-env.sh with no pinned-versions marker fails without a traceback",
        False,
        f"{SETUP_REL}: no '# --- pinned versions' marker",
        _edit(SETUP_REL, lambda s: re.sub(r"^#\s*---\s*pinned versions\b", "# --- versions", s, count=1, flags=re.MULTILINE | re.IGNORECASE)),
        lints=False,
    ),
    Case(
        "an indented KLT_VERSION fails without a traceback",
        False,
        f"{KLT_PIN_REL}: unexpected or non-canonical line",
        _edit(KLT_PIN_REL, _indent("KLT_VERSION")),
        lints=False,
    ),
    Case(
        "a missing scripts/klt-pin.sh fails without a traceback",
        False,
        f"cannot read the pin file {KLT_PIN_REL}",
        lambda root: (root / KLT_PIN_REL).unlink(),
        lints=False,
    ),
    Case(
        "a host deck at another open_pdks revision fails before an archive",
        False,
        f"is `open_pdks {OTHER_REV}`, not the pin `open_pdks {CIEL_REV}`",
        revision=OTHER_REV,
    ),
    Case(
        "a bumped KLT_VERSION moves the worker's --pip argument",
        True,
        f'--pip "klayout-tools=={BUMP_VER}"',
        _edit(KLT_PIN_REL, _bump("KLT_VERSION", BUMP_VER)),
    ),
    Case(
        "a $KLT naming a missing file fails before an archive, beside a working checkout .venv klt",
        False,
        ", which cannot be executed; point $KLT at a pinned klt, or unset it",
        klt="missing",
    ),
    Case(
        "a $KLT naming a launcher with a missing interpreter (absolute path) fails before an archive",
        False,
        "could not be started",
        klt="stale-abs",
    ),
    Case(
        "a bare $KLT whose first $PATH match is a stale launcher fails, the second candidate never runs",
        False,
        "could not be started",
        klt="stale-bare",
    ),
    Case(
        "a bare $KLT whose first $PATH entry is empty (the working directory) fails, the second candidate never runs",
        False,
        "could not be started",
        klt="stale-empty",
    ),
    Case(
        "a $KLT path through a directory symlink and `..` launches the file the OS resolves, not the lexical one",
        True,
        f'--pip "klayout-tools=={KLT_VER}"',
        klt="symlink-abs",
    ),
    Case(
        "a bare $KLT found through a $PATH entry with a symlink and `..` launches the file the OS resolves",
        True,
        f'--pip "klayout-tools=={KLT_VER}"',
        klt="symlink-bare",
    ),
    Case(
        "an unset $KLT stages through the checkout .venv's klt",
        True,
        f'--pip "klayout-tools=={KLT_VER}"',
        klt="venv",
    ),
    Case(
        "an unset $KLT stages through the klt on $PATH when the checkout .venv's lacks its execute bit",
        True,
        f'--pip "klayout-tools=={KLT_VER}"',
        klt="path",
    ),
    Case(
        "an unset $KLT beside a checkout .venv klt without its execute bit and no klt on $PATH fails before an archive",
        False,
        "no klt: activate the repo .venv or set $KLT to a pinned klt",
        klt="none",
    ),
    Case(
        "a klt pdk find that resolves no PDK fails naming klt's own message, before an archive",
        False,
        f"`klt pdk find --pdk {VARIANT}` failed: {NO_PDK_MESSAGE}",
        find_error=NO_PDK_MESSAGE,
    ),
]


@dataclass
class Staged:
    rc: int
    out: str
    lint_rc: int | None
    # The stager's --out: the directory the printed command's two paths name.
    stage_dir: Path
    # The submit command as the CLI printed it, read before the staging
    # directory is replaced for the pin-to-pin comparison (`command`).
    printed_command: str = ""
    command: str = ""
    archive_path: Path | None = None
    # The `$KLT` the stager was given, when it was given one.
    override: str = ""
    # Whether a second, working `klt` candidate was started, and whether `--out` was created.
    second_ran: bool = False
    out_created: bool = False
    selected_ran: bool = False
    # Whether the sentinel `klt` on the parent `$PATH` was launched.
    sentinel_ran: bool = False


def decode(data: bytes) -> str:
    """Child output as the characters it wrote: no newline translation, so a
    carriage return stays one."""
    return data.decode("utf-8", errors="replace")


def make_pdk(root: Path) -> dict[str, bytes]:
    """A synthetic `sky130A` install holding exactly the views the stager copies.

    Returns it as variant-relative path -> bytes, the form the payload is
    compared in. `tech.lyt` is also reached through a symlink and a hardlink,
    which the stager's copy turns into regular files carrying its bytes."""
    lib = f"libs.ref/{CELL_LIBRARY}"
    tech = "libs.tech/klayout/tech.lyt"
    links = [f"libs.tech/klayout/tech-{kind}.lyt" for kind in ("symlink", "hardlink")]
    files = ["SOURCES", ".config/options.json", tech]
    files += [f"{lib}/{view}/{CELL_LIBRARY}.{view}" for view in ("lef", "techlef", "gds")]
    files += [f"{lib}/lib/{CELL_LIBRARY}__{corner}.lib" for corner in CORNERS]
    for rel in files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"stub {rel}\n", encoding="utf-8")
    (root / links[0]).symlink_to(Path(tech).name)
    os.link(root / tech, root / links[1])
    return {rel: f"stub {rel}\n".encode() for rel in files} | {rel: f"stub {tech}\n".encode() for rel in links}


def install_klt(path: Path, *, executable: bool = True) -> Path:
    """Write the stub `klt` at `path`: mode 755, or 644 without its execute bit."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\n" + STUB_KLT, encoding="utf-8")
    path.chmod(0o755 if executable else 0o644)
    return path


# The sentence that introduces the command, at the start of its own line.
SUBMIT_HEADING = re.compile(r"^Submit it", re.MULTILINE)


def printed_command_of(stdout: str) -> str:
    """The command after the "Submit it" sentence, as a shell would receive it.

    The rest of the "Submit it" line, any blank lines around the command and
    its leading indentation are dropped, whatever the CLI puts between them,
    as are the LF characters that end the output: any other trailing byte, a
    carriage return included, belongs to the final argument as Bash reads it.
    Empty when stdout carries no command."""
    # The heading starts its line: the same words inside a path the CLI prints
    # earlier (a `TMPDIR` named "Submit it") are not the heading.
    heading = SUBMIT_HEADING.search(stdout)
    if heading is None:
        return ""
    _, newline, rest = stdout[heading.end() :].partition("\n")
    # Only shell indentation and blank lines go: a carriage return before the
    # executable belongs to the executable's word, as Bash reads it.
    return rest.lstrip(" \t\n").rstrip("\n") if newline else ""


def stage(case_dir: Path, case: Case, pdk: Path, stage_dir: Path) -> Staged:
    """Run the real stager CLI, and the real lint where `case.lints` is set, in a throwaway checkout carrying `case`'s mutation.

    The checkout and the executable fixtures live in `case_dir`, on the
    caller's temporary filesystem; `stage_dir` is the stager's `--out`, the
    directory the printed command's two paths name. `pdk` is the synthetic
    `sky130A` install (`make_pdk`) the case stages from; the stager only
    reads it, into `--out`, so one build serves every case. `case.klt` says
    how the stager is given the stub. `override` pins it through `$KLT`;
    `missing` points `$KLT` at a nonexistent path beside a working checkout
    `.venv/bin/klt`; `venv` leaves `$KLT` unset with the stub at the
    checkout's `.venv/bin/klt`; `path` leaves `$KLT` unset with the stub the
    only `klt` on `$PATH` and a copy without its execute bit at the
    checkout's `.venv/bin/klt`; `none` is the same without the stub on
    `$PATH`, so nothing resolves."""
    checkout = case_dir / "checkout"
    for rel in CHECKOUT_FILES:
        (checkout / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, checkout / rel)
    if case.mutation:
        case.mutation(checkout)
    stub = install_klt(case_dir / "klt")
    venv_klt = checkout / ".venv" / "bin" / "klt"
    override = ""
    # The stager child's whole environment (issue #600): what the stub reads,
    # a `$PATH` with no directory at all, and `$KLT` when the case gives one.
    # Nothing is inherited -- this test's `$PATH` carries a sentinel where a
    # host's own `klt` sits, which the resolver reached whenever the
    # checkout's stub could not run. A case that needs a `$PATH` says which
    # fixture directories it holds.
    env = {"STUB_PDK_ROOT": str(pdk), "STUB_PDK_REVISION": case.revision, "PATH": ""}
    if case.find_error:
        env["STUB_PDK_FIND_ERROR"] = case.find_error
    if case.klt == "override":
        override = str(stub)
    elif case.klt == "missing":
        install_klt(venv_klt)
        override = str(case_dir / "no-such" / "klt")
    elif case.klt == "venv":
        install_klt(venv_klt)
    elif case.klt == "path":
        install_klt(venv_klt, executable=False)
        env["PATH"] = str(stub.parent)
    elif case.klt == "none":
        install_klt(venv_klt, executable=False)
    elif case.klt in ("stale-abs", "stale-bare", "stale-empty"):
        stale = case_dir / "stale" / "klt"
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_text("#!/no/such/interpreter\n", encoding="utf-8")
        stale.chmod(0o755)
        good = install_klt(case_dir / "good" / "klt")
        marker = case_dir / "second-candidate-ran"
        good.write_text(good.read_text(encoding="utf-8") + f"\nopen({str(marker)!r}, 'w').close()\n", encoding="utf-8")
        if case.klt == "stale-abs":
            override = str(stale)
        else:
            override = "klt"
            if case.klt == "stale-bare":
                env["PATH"] = f"{stale.parent}{os.pathsep}{good.parent}"
            else:
                # `.` selects the working directory (the checkout), where the stale launcher sits.
                shutil.copy2(stale, checkout / "klt")
                env["PATH"] = f"{os.pathsep}{good.parent}"
    elif case.klt in ("symlink-abs", "symlink-bare"):
        # `tools/current` -> `../versions/selected/bin`, so `tools/current/..` is
        # `versions/selected` to the OS but `tools` once `..` is collapsed
        # lexically. Each stub records that it ran; only `selected` may.
        tree = case_dir / "sym"
        for rel, marker in (("versions/selected/klt", "selected-ran"), ("tools/klt", "second-candidate-ran")):
            stub_path = install_klt(tree / rel)
            stub_path.write_text(
                stub_path.read_text(encoding="utf-8") + f"\nopen({str(case_dir / marker)!r}, 'w').close()\n",
                encoding="utf-8",
            )
        (tree / "versions" / "selected" / "bin").mkdir()
        (tree / "tools" / "current").symlink_to("../versions/selected/bin")
        if case.klt == "symlink-abs":
            override = f"{tree}/tools/current/../klt"
        else:
            override = "klt"
            env["PATH"] = f"{tree}/tools/current/.."
    else:
        raise ValueError(f"unknown klt source {case.klt!r} in case {case.label!r}")
    if override:
        env["KLT"] = override
    done = subprocess.run(
        [
            sys.executable,
            str(checkout / STAGER),
            "--out",
            str(stage_dir),
            "--expect-netlist-sha256",
            NETLIST_SHA,
            "--shards",
            "2",
            "--issue",
            "211",
        ],
        cwd=checkout,
        env=env,
        capture_output=True,
        timeout=300,
    )
    # Captured as bytes and decoded without newline translation: a CRLF the
    # stager prints is two characters to Bash, and text mode would fold it
    # into the LF a continuation needs.
    stdout, stderr = decode(done.stdout), decode(done.stderr)
    lint_rc = None
    if case.lints is not None:
        lint_rc = subprocess.run(
            [sys.executable, str(checkout / CHECKER), "--repo-root", str(checkout)],
            capture_output=True,
            text=True,
            timeout=300,
        ).returncode
    out_text = stdout + stderr
    staged = Staged(done.returncode, out_text, lint_rc, stage_dir=stage_dir.resolve(), override=override)
    staged.second_ran = (case_dir / "second-candidate-ran").exists()
    staged.out_created = stage_dir.exists()
    staged.selected_ran = (case_dir / "selected-ran").exists()
    archive = stage_dir / ARCHIVE
    if archive.is_file():
        staged.archive_path = archive
        # The command alone, without the "Submit it" sentence above it: what
        # the runbook has an operator paste, and what a shell can parse.
        # Taken from stdout alone: the runbook pastes what the CLI prints
        # there, and a diagnostic on stderr must not reach a shell. A command
        # that is missing from stdout is left empty, which fails the checks.
        staged.printed_command = printed_command_of(stdout)
        staged.command = staged.printed_command.replace(str(staged.stage_dir), "<stage>")
    return staged


def payload_of(archive: Path | None) -> dict[str, bytes]:
    """The archive's regular members as path -> bytes, the form the payload is
    compared in; empty when no archive was written. Only the payload assertions
    read an archive: the other cases hold the stager to its exit, its output
    and the archive's existence, not to the archive's members."""
    if archive is None:
        return {}
    with tarfile.open(archive, "r:gz") as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.isfile()}


# The submit command is pasted into a shell as printed (the flow/README.md
# runbook), so a staging directory with a space must reach
# repo-script-submit.py as ONE argument per path instead of being split by
# shell tokenization (issue #560). Each path word is read as shlex
# reads it AND as bash itself tokenizes it -- they disagree on a `$` inside
# double quotes. Bash only ever sees one path word at a time, and only after
# the word is checked to be plain quoting (single-quoted runs, escaped
# quotes, shell-safe characters): `eval "set -- <word>"` then only assigns a
# positional parameter and nothing the printed text carries can be executed.
BASH_WORD = ["bash", "-c", 'eval "set -- $1" && [ "$#" -eq 1 ] && printf "%s" "$1"', "bash"]
SAFE_WORD = re.compile(r"(?:'[^']*'|\"'\"|\"[^\"$`\\!]*\"|\\[ '\"$`]|[A-Za-z0-9_@%+=:,./-])+")

# Directories the command must quote its two paths for, by what they carry.
QUOTED_DIRS = {
    "a space": "corner run",
    "a single quote and a $": "corner 'run' $HOME",
    "a newline": "corner\nrun",
    "a backslash before a newline": "corner\\\nrun",
    "a carriage return": "corner\rrun",
}


def raw_words(text: str) -> list[str]:
    """Split one logical command line into its shell words, each kept as the
    raw text it was written as (quotes and escapes intact). Parse-only: a word
    that starts with an unquoted `#` begins a comment, which ends the line. An
    unquoted command separator, redirection, grouping or backtick raises."""
    words: list[str] = []
    cur = ""
    quote = ""
    i = 0
    while i < len(text):
        c = text[i]
        if quote == "'":
            cur += c
            quote = "" if c == "'" else quote
        elif quote == '"':
            cur += c
            if c == "\\" and i + 1 < len(text):
                i += 1
                cur += text[i]
            elif c == '"':
                quote = ""
        elif c == "\\":
            if i + 1 >= len(text):
                raise ValueError("a backslash ends the command")
            cur += c + text[i + 1]
            i += 1
        elif c in "'\"":
            quote = c
            cur += c
        elif c in "|&;<>()`\n":
            # An unquoted separator, redirection, grouping or substitution
            # would hand the flags to another command (`| tee --out ...`) or
            # change where they go, so the words after it prove nothing.
            raise ValueError(f"unquoted {c!r} in the command (flags could reach another command)")
        elif c in " \t":
            # Only a space or tab separates words in Bash; a carriage return
            # stays in its word, where the word check rejects it.
            if cur:
                words.append(cur)
            cur = ""
        elif c == "#" and not cur:
            break
        else:
            cur += c
        i += 1
    if quote:
        raise ValueError(f"unterminated {quote} quote")
    if cur:
        words.append(cur)
    return words


def join_continuations(text: str) -> tuple[str, list[int]]:
    """Join `text` the way Bash reads its lines. Returns the joined text and the
    numbers of the lines that end the command without continuing.

    A backslash-newline outside single quotes is a continuation: Bash removes
    both characters (the next line's indentation separates the arguments). Inside
    single quotes a backslash and a newline are both literal and stay. A newline
    outside quotes that no backslash continues ends the command and is kept, so
    the word splitter rejects it."""
    out: list[str] = []
    ends: list[int] = []
    quote = ""
    line = 1
    i = 0
    while i < len(text):
        c = text[i]
        if quote == "'":
            out.append(c)
            quote = "" if c == "'" else quote
            line += c == "\n"
        elif c == "\\" and i + 1 < len(text):
            if text[i + 1] == "\n":
                line += 1
            else:
                out.append(c + text[i + 1])
            i += 1
        else:
            if c in "'\"" and not (quote == '"' and c == "'"):
                quote = "" if quote == c else (quote or c)
            if c == "\n":
                line += 1
                if not quote:
                    ends.append(line - 1)
            out.append(c)
        i += 1
    return "".join(out), ends


def check_path_arguments(label: str, staged: Staged, plain: bool = False) -> None:
    """The printed command carries the staged tarball and the run directory to
    `--tarball` and `--out` as one shell word each."""
    if not staged.printed_command:
        check(label, False, "no submit command on the stager's stdout | output: " + staged.out.strip()[-300:])
        return
    problems = path_problems(staged.printed_command, staged.stage_dir, plain)
    check(label, not problems, " / ".join(problems) + f" | printed: {staged.printed_command}")


def read_word(word: str) -> str | None:
    """One raw shell word as the shell reads it, or None when it is not one word.

    Only space, tab and newline separate words, as in Bash: `shlex.split`
    would treat a carriage return as a separator and drop it from the name, so
    `--out\\r` would read as `--out` and the submitter would still be handed
    an option it does not recognise."""
    lexer = shlex.shlex(word, posix=True)
    lexer.whitespace_split = True
    lexer.whitespace = " \t\n"
    lexer.commenters = ""
    try:
        got = list(lexer)
    except ValueError:
        return None
    return got[0] if len(got) == 1 else None


def is_submitter(name: str | None) -> bool:
    """Whether `name` is the documented submitter, with or without a leading `./`.

    Run from the checkout (flow/README.md), `./infra/aws/repo-script-submit.py`
    and `infra/aws/repo-script-submit.py` are the same file."""
    return name in (SUBMITTER, "./" + SUBMITTER)


def path_problems(command: str, stage_dir: Path, plain: bool = False) -> list[str]:
    """What is wrong with a printed command's two path arguments (empty if none).

    `command` is the command as the shell would receive it and `stage_dir` the
    stager's `--out`, whose tarball and run directory its two paths must name;
    a hand-written command may name a directory that was never staged."""
    wants = {"--tarball": str(stage_dir / ARCHIVE), "--out": str(stage_dir / "run")}
    problems: list[str] = []
    # The whole logical command, parsed and never executed: every line but the
    # last must continue onto the next (else the shell ends the command early),
    # and each path must be the value of its own flag, exactly once and with no
    # further copy of it anywhere in the command.
    joined, ends = join_continuations(command)
    for number in ends:
        problems.append(f"line {number} does not continue onto the next, so the shell ends the command there")
    syntax = subprocess.run(["bash", "-n"], input=command.encode(), capture_output=True, check=False, timeout=300)
    if syntax.returncode:
        problems.append(f"bash -n rejects the command: {decode(syntax.stderr).strip()}")
    try:
        raw = raw_words(joined)
    except ValueError as exc:
        raw = []
        problems.append(f"the command's shell words cannot be split: {exc}")
    # One word list carries every argument rule, each word read as the shell
    # reads it. A `#` begins a comment only where a word begins, as in Bash,
    # so a hash inside a word (`--issue 211#2`) hides none of the flags after
    # it. Executable and flags are matched by what the shell reads them as, so
    # `'infra/aws/repo-script-submit.py'` or `'--tarball'` are the same words;
    # only the path values keep their raw spelling for the checks below.
    decoded = [read_word(word) for word in raw]
    # The documented submitter invocation (flow/README.md: "run the command the
    # stager printed ... it invokes infra/aws/repo-script-submit.py") must be
    # the command word itself: a stdout that starts at a flag would have bash
    # launch a program named `--tarball`, so no path would reach the submitter.
    if not decoded or not is_submitter(decoded[0]):
        problems.append(f"the first shell word is {raw[0] if raw else None!r}, not the submitter {SUBMITTER!r}")
    for flag, want in wants.items():
        # Required even when the shell would read no words at all (a command
        # commented out whole): the path must be an argument once, and no more.
        if decoded.count(want) != 1:
            problems.append(f"{want!r} appears {decoded.count(want)} times as an argument")
        # One raw shell word after the flag, cut at shell word boundaries, so
        # an option placed after the path never joins the path's word.
        at = [i for i, name in enumerate(decoded) if name == flag]
        if len(at) != 1 or at[0] + 1 >= len(raw):
            problems.append(f"{flag} appears {len(at)} times as a shell word with a value after it")
            continue
        word = raw[at[0] + 1]
        got = decoded[at[0] + 1]
        if got != want:
            problems.append(f"shlex reads the {flag} word as {got!r}, not {want!r}")
        if not SAFE_WORD.fullmatch(word):
            problems.append(f"the {flag} word {word!r} is not plain shell quoting, so bash is not asked to read it")
            continue
        bash = subprocess.run(BASH_WORD + [word], capture_output=True, check=False, timeout=300)
        got_word = decode(bash.stdout)
        if bash.returncode:
            problems.append(f"bash cannot read the {flag} word as one argument: {decode(bash.stderr).strip()}")
        elif got_word != want:
            problems.append(f"bash reads {flag} as {got_word!r}")
        if plain and word != want:
            problems.append(f"{flag} prints its plain path quoted")
    return problems


@contextmanager
def plain_base() -> Iterator[Path]:
    """A directory whose path needs no shell quoting, whatever `TMPDIR` is, for the numbered cases' staging output.

    The committed-pin case's printed command is asserted to print its two
    paths unquoted, so every numbered case stages into a directory of its
    own here, and the root must be genuinely shell-safe; the caller's
    temporary directory may not be (a `TMPDIR` with a space). A directory
    per case keeps `--out was created` meaningful for the cases that must
    fail before creating one. Only the staging output goes here, never the
    executable fixture (stub `klt`, checkout copy), which stays on the
    caller's temporary filesystem. The writable checkout comes first
    because it can hold the archive; `/dev/shm` may be small."""
    for candidate in (str(REPO_ROOT), tempfile.gettempdir(), "/var/tmp", "/dev/shm"):
        try:
            base = Path(tempfile.mkdtemp(prefix="par-corners-plain-", dir=candidate)).resolve()
        except OSError:
            continue
        if shlex.quote(str(base)) == str(base):
            try:
                yield base
            finally:
                shutil.rmtree(base, ignore_errors=True)
            return
        shutil.rmtree(base, ignore_errors=True)
    raise RuntimeError("no shell-safe directory for the plain-path case; self-test fixture cannot be built")


def main() -> int:
    committed, indented = CASES[0], CASES[1]
    # The quoted-directory fixtures stage the baseline pin files for the
    # stager's printed command only; the numbered cases already ran the pin lint.
    unlinted = replace(committed, lints=None)
    klt_labels = {case.klt: case.label for case in CASES}
    results: dict[str, Staged] = {}
    with (
        tempfile.TemporaryDirectory(prefix="par-corners-stage-") as tmp,
        standins_on_parent_path(Path(tmp) / "sentinel", ("klt",)) as sentinel_log,
        plain_base() as plain_root,
    ):
        pdk = Path(tmp) / "pdk" / VARIANT
        deck = make_pdk(pdk)
        for number, case in enumerate(CASES, 1):
            staged = stage(Path(tmp) / f"case-{number}", case, pdk, plain_root / f"case-{number}")
            staged.sentinel_ran = bool(launches(sentinel_log))
            results[case.label] = staged
            problems = []
            if staged.sentinel_ran:
                problems.append("the sentinel klt on the parent $PATH was launched")
            if (staged.rc == 0) != case.stages:
                problems.append(f"exit {staged.rc}, wanted {'0' if case.stages else 'nonzero'}")
            if case.diagnostic and case.diagnostic not in staged.out:
                problems.append(f"missing {case.diagnostic!r}")
            if case.klt == "missing" and staged.override not in staged.out:
                problems.append(f"does not name the override {staged.override!r}")
            if case.klt in ("symlink-abs", "symlink-bare"):
                if staged.second_ran:
                    problems.append("the lexically collapsed klt was started")
                if not staged.selected_ran:
                    problems.append("the klt the OS resolves was not started")
            if case.klt in ("stale-abs", "stale-bare", "stale-empty", "none"):
                if staged.out_created:
                    problems.append("--out was created")
            if case.klt in ("stale-abs", "stale-bare", "stale-empty"):
                if staged.second_ran:
                    problems.append("the second candidate was started")
                if "$KLT" not in staged.out:
                    problems.append("does not name $KLT")
            if case.lints is not None and (staged.lint_rc is None or (staged.lint_rc == 0) != case.lints):
                problems.append(f"pin lint exit {staged.lint_rc}, wanted {'0' if case.lints else 'nonzero'}")
            if (staged.archive_path is not None) != case.stages:
                wanted = "written" if case.stages else "not written"
                problems.append(f"archive {'written' if staged.archive_path else 'not written'}, wanted {wanted}")
            if "Traceback" in staged.out:
                problems.append("traceback")
            if case.find_error and '"schema_version"' in staged.out:
                problems.append("klt's JSON error document was printed raw")
            detail = "; ".join(problems)
            if problems:
                detail += " | stager output tail: " + " / ".join(staged.out.strip().splitlines()[-3:])
            check(f"case {number}: {case.label}", not problems, detail)

        base = results[committed.label]
        base_payload = payload_of(base.archive_path)
        for label, other in (
            ("the indented pin", results[indented.label]),
            ("the checkout .venv's klt", results[klt_labels["venv"]]),
            ("the klt on $PATH", results[klt_labels["path"]]),
        ):
            other_payload = payload_of(other.archive_path)
            differing = sorted(
                name
                for name in base_payload.keys() | other_payload.keys()
                if base_payload.get(name) != other_payload.get(name)
            )
            check(
                f"{label} stages the same payload paths and bytes",
                bool(base_payload) and not differing,
                f"differing entries: {differing}",
            )
            check(
                f"{label} prints the same submit command",
                bool(base.command) and base.command == other.command,
                f"committed: {base.command.strip()!r} / {label}: {other.command.strip()!r}",
            )

        want = {f"./{rel.as_posix()}": (REPO_ROOT / rel).read_bytes() for rel in (REQUEST, RUNNER, NETLIST_REL)}
        want.update({f"./pdk/{VARIANT}/{rel}": content for rel, content in deck.items()})
        wrong = sorted(name for name, content in want.items() if base_payload.get(name) != content)
        check(
            "the committed payload carries the request, runner, netlist and deck byte-for-byte",
            not wrong,
            f"missing or different: {wrong}",
        )

        # The staging log names a digest for each artifact an operator acts
        # on (issue #587): the netlist it just checked against the pin, and
        # the archive that is then uploaded. Each is compared to the file's
        # own bytes hashed here, through none of the stager's code, so a
        # helper that drifted from what a verifier computes cannot print a
        # checksum that looks right. The archive's size is read the same way.
        check(
            "the printed netlist digest is the committed netlist's",
            re.search(rf"netlist {re.escape(NETLIST_REL.as_posix())} sha256:{NETLIST_SHA}[ \t]*$", base.out, re.M)
            is not None,
            " / ".join(line for line in base.out.splitlines() if "netlist" in line),
        )
        tarball_bytes = base.archive_path.read_bytes() if base.archive_path else b""
        tarball_sha = hashlib.sha256(tarball_bytes).hexdigest()
        printed = re.search(rf"tarball {len(tarball_bytes)} bytes sha256:([0-9a-f]+)[ \t]*$", base.out, re.M)
        check(
            "the printed archive size and checksum are the staged tarball's",
            bool(tarball_bytes) and printed is not None and printed.group(1) == tarball_sha,
            f"printed {printed.group(0) if printed else 'no tarball digest'}, "
            f"staged {len(tarball_bytes)} bytes sha256:{tarball_sha}",
        )
        deck_bytes = sum(len(content) for content in deck.values())
        check(
            "the printed deck byte count is the sum of the fixture's deck file lengths",
            re.search(rf"\[stage\] deck {deck_bytes} bytes uncompressed;", base.out) is not None,
            " / ".join(line for line in base.out.splitlines() if "deck" in line),
        )

        check_path_arguments(
            "the submit command for a plain staging directory prints both paths unquoted",
            base,
            plain=True,
        )
        for number, (carries, name) in enumerate(QUOTED_DIRS.items(), 1):
            case_dir = Path(tmp) / f"quoted-{number}"
            check_path_arguments(
                f"the submit command for a staging directory with {carries} carries one shell word per path",
                stage(case_dir, unlinted, pdk, case_dir / name),
            )
        # A command printed with CRLF line endings reads to Bash as ending
        # after the first line (the backslash escapes the carriage return and
        # the newline ends the command). The stdout is a fixed multiline sample
        # fed through the same extraction and validation as the real CLI's
        # output, so it does not depend on how the stager lays its command out.
        # Its staging directory is only named, never created: no stager runs.
        crlf_dir = Path(tmp) / "crlf" / "stage"
        flags = {"--tarball": str(crlf_dir / ARCHIVE), "--out": str(crlf_dir / "run")}
        sample = (
            "[stage] done\r\n\r\nSubmit it with:\r\n\r\n"
            f"klt submit \\\r\n  --tarball {shlex.quote(flags['--tarball'])} \\\r\n  --out {shlex.quote(flags['--out'])}\r\n"
        )
        crlf = printed_command_of(sample)
        crlf_problems = path_problems(crlf, crlf_dir)
        check(
            "a command the stager prints with CRLF line endings is flagged, not read as continued",
            "\r\n" in crlf and any("does not continue" in p for p in crlf_problems),
            f"{crlf_problems}",
        )
        # The final argument keeps a carriage return the stager prints before
        # its closing LF: Bash reads it as part of the path.
        tail = printed_command_of("Submit it with:\n\nklt submit --out /stage/run\r\n")
        check(
            "extraction drops only the final LF, keeping a carriage return on the last argument",
            tail == "klt submit --out /stage/run\r",
            f"{tail!r}",
        )
        # A backslash-newline inside single quotes is part of the path, not a
        # continuation: dropping it names another file. The same text, with the
        # characters moved out of the quotes, is an ordinary continuation.
        # The words are built here, not cut out of the CLI's output, so the
        # fixture does not depend on how the stager chooses to quote or space
        # its arguments, and its staging directory is only named, never
        # created: no stager runs for it.
        newline_dir = Path(tmp) / "malformed" / "corner\nrun"
        wants = {"--tarball": str(newline_dir / ARCHIVE), "--out": str(newline_dir / "run")}

        def hand_built(smuggle: str = "") -> str:
            words = {}
            for flag, want in wants.items():
                word = shlex.quote(want)
                if flag == smuggle:
                    cut = word.index("corner") + len("corner")
                    word = word[:cut] + "\\\n" + word[cut:]
                words[flag] = word
            return f"{SUBMITTER} \\\n  --tarball {words['--tarball']} \\\n  --out {words['--out']}"

        problems = path_problems(hand_built(), newline_dir)
        check(
            "a hand-built single-quoted command for a newline-bearing directory passes",
            not problems,
            f"{problems}",
        )
        for flag in ("--tarball", "--out"):
            broken = hand_built(flag)
            problems = path_problems(broken, newline_dir)
            check(
                f"a backslash-newline smuggled inside the single-quoted {flag} path is flagged",
                any(flag in p for p in problems),
                f"no problem named {flag}: {problems}",
            )
        # The printed command must begin at the submitter: a stdout that starts
        # at `--tarball` (first word dropped) or at another program is flagged.
        full = hand_built()
        for label, command in (
            ("starts at --tarball (submitter word dropped)", full.split(" ", 1)[1]),
            ("starts with another program", full.replace(SUBMITTER, "klt submit", 1)),
        ):
            problems = path_problems(command, newline_dir)
            check(
                f"a command that {label} is flagged",
                any("submitter" in p for p in problems),
                f"no submitter problem: {problems}",
            )
        # A carriage return is not a word separator in Bash: on the executable
        # or either flag it makes a different word, which the submitter would
        # not recognise, so the command must be flagged.
        for label, command in (
            ("the submitter", full.replace(SUBMITTER, SUBMITTER + "\r", 1)),
            ("--tarball", full.replace("--tarball ", "--tarball\r ", 1)),
            ("--out", full.replace("--out ", "--out\r ", 1)),
        ):
            check(
                f"a carriage return after {label} is flagged",
                command != full and bool(path_problems(command, newline_dir)),
                f"no problem for {command!r}",
            )
        lead = printed_command_of("Submit it:\n\n  \r" + full + "\n")
        check(
            "a carriage return before the executable survives the extraction and is flagged",
            lead.startswith("\r" + SUBMITTER) and bool(path_problems(lead, newline_dir)),
            repr(lead[:60]),
        )
        # Run from the checkout, `./infra/...` names the same submitter.
        dotted = full.replace(SUBMITTER, "./" + SUBMITTER, 1)
        problems = path_problems(dotted, newline_dir)
        check(
            "the submitter with a leading ./ is accepted",
            not problems,
            f"{problems}",
        )
        # The arguments are read from one word list, split as Bash splits a
        # line: a `#` begins a comment only at the start of a word. Inside a
        # word it is an ordinary character, so the flags after it are still
        # seen; a whole-line `shlex.split` with comments would end the line
        # at that hash and report every later flag missing. The staging
        # directory is only named, never created: no stager runs for it.
        argument_dir = Path(tmp) / "arguments"
        tarball = shlex.quote(str(argument_dir / ARCHIVE))
        run_dir = shlex.quote(str(argument_dir / "run"))
        flags = f"--tarball {tarball} --out {run_dir}"
        problems = path_problems(f"{SUBMITTER} --issue 211#2 {flags}", argument_dir)
        check(
            "a hash inside an unrelated word does not hide the flags after it",
            not problems,
            f"{problems}",
        )
        problems = path_problems(f"{SUBMITTER} # {flags}", argument_dir)
        check(
            "a hash that begins a word comments out the flags after it",
            any("--tarball appears 0 times" in p for p in problems) and any("--out appears 0 times" in p for p in problems),
            f"{problems}",
        )
        # A second copy of a path is a second argument, flagged, though its
        # flag is still followed by the right word.
        doubled = f"{SUBMITTER} --tarball {tarball} {tarball} --out {run_dir}"
        problems = path_problems(doubled, argument_dir)
        check(
            "a second copy of a path is flagged as appearing twice",
            any("appears 2 times" in p for p in problems),
            f"{problems}",
        )
        # Each flag once: a second --tarball is flagged, whatever follows it.
        repeated = f"{SUBMITTER} --tarball {tarball} --tarball /elsewhere/source.tar.gz --out {run_dir}"
        problems = path_problems(repeated, argument_dir)
        check(
            "a repeated flag is flagged as appearing twice",
            any("--tarball appears 2 times" in p for p in problems),
            f"{problems}",
        )
        check(
            "a continuation outside quotes joins and one inside single quotes stays",
            join_continuations("a \\\n b '\\\n' c") == ("a  b '\\\n' c", [])
            and join_continuations("a\nb") == ("a\nb", [1]),
            repr((join_continuations("a \\\n b '\\\n' c"), join_continuations("a\nb"))),
        )
    total = checks_run
    print(f"test_stage_par_corners_fleet: {total - len(failures)}/{total} checks behave as specified")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
