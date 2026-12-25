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
as printed (issue #560): Bash reads it (issue #781). Every numbered case
stages into a directory of its own under a shell-safe root, so the
committed-pin case's own command is the one held to printing both paths
unquoted. The committed checkout is then staged once more into each of
five directories under the same root whose names need quoting (a space;
a single quote and a `$`; a newline; a backslash before a newline; a
carriage return). Each printed command is run by `bash --noprofile
--norc -c` from a fresh, sealed directory holding one executable, a
stand-in at the submitter's relative path (the real
`repo-script-submit.py` is 2AMLogic/2am's), with a `$PATH` naming no
existing directory, so nothing in the text can start another program by
name. The command is right when Bash exits 0 with nothing of its own on
stdout or stderr and the stand-in, launched exactly once, records the
arguments the stager owes the submitter -- every flag and value, built
here from the committed request, the `KLT_VERSION` pin and the staging
directory through none of the stager's code. Bash does execute the
printed text, builtins and redirections included; that is the trade
issue #781 made for a check that holds every argument, and the text is
the stager's own constants and a path whose only shell characters are
the fixture's own names. Hand-written commands built from the same
arguments show the check able to fail.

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
# What every case asks the stager for, and the printed command must carry.
SHARDS = 2
ISSUE = "211"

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

# The stand-in for the submitter the printed command invokes. The real
# `infra/aws/repo-script-submit.py` belongs to 2AMLogic/2am and is not in
# this repository (flow/README.md). It records the arguments Bash handed
# it, one JSON list per launch, and prints nothing, so whatever appears
# on stdout or stderr is the printed text's own doing.
STUB_SUBMITTER = """\
import json
import os
import sys

with open(os.environ["STUB_SUBMITTER_RECORD"], "a", encoding="utf-8") as record:
    record.write(json.dumps(sys.argv[1:]) + "\\n")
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
    # The sealed directory the printed command runs in (`seal`), for a
    # case that staged.
    shell_dir: Path | None = None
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
    `$PATH`, so nothing resolves. A case that stages also gets `shell_dir`
    under `case_dir`: the sealed directory its printed command runs in
    (`seal`)."""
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
            str(SHARDS),
            "--issue",
            ISSUE,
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
        staged.shell_dir = seal(case_dir / "shell")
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
# runbook), so it is held to the shell that reads it: Bash (issue #560).
# The test used to carry its own reader for the two path words; five
# regressions in other arguments passed it (issue #781). Now Bash reads
# and runs the command, from a sealed directory and against a stand-in
# for the submitter, and the arguments the stand-in is handed are compared
# to the ones the stager owes it.

# Directories the command must quote its two paths for, by what they carry.
QUOTED_DIRS = {
    "a space": "corner run",
    "a single quote and a $": "corner 'run' $HOME",
    "a newline": "corner\nrun",
    "a backslash before a newline": "corner\\\nrun",
    "a carriage return": "corner\rrun",
}

# What the sealed directory holds besides the stand-in: a `$PATH` that
# names no existing directory, a `$HOME` inside the directory, and the
# record the stand-in appends to. Bash itself is launched by the path this
# test's `$PATH` resolves it to: a bare name would be searched on the
# sealed `$PATH` the run gets (`os.get_exec_path`), where nothing is.
SEALED_PATH = Path("no-bin")
SEALED_HOME = Path("home")
LAUNCHES = Path("launches.jsonl")
BASH = shutil.which("bash")
if BASH is None:
    raise RuntimeError("no bash on $PATH; self-test fixture cannot be built")


def seal(directory: Path) -> Path:
    """Make `directory`, which must not exist, the sealed home of one printed command, and return it.

    It holds one executable, the stand-in submitter at its relative path, written the way `install_klt` writes the stub `klt`. The run's environment (`submitter_problems`) names a `$PATH` that does not exist, so Bash can start nothing but its builtins, the stand-in, and a program the text spells out by path."""
    directory.mkdir()
    submitter = directory / SUBMITTER
    submitter.parent.mkdir(parents=True)
    submitter.write_text(f"#!{sys.executable}\n" + STUB_SUBMITTER, encoding="utf-8")
    submitter.chmod(0o755)
    return directory


def recorded_launches(shell_dir: Path) -> list[list[str]]:
    """What the stand-in in `shell_dir` was handed: one argument list per launch."""
    record = shell_dir / LAUNCHES
    if not record.exists():
        return []
    return [json.loads(line) for line in record.read_text(encoding="utf-8").splitlines()]


def expected_argv(stage_dir: Path) -> list[str]:
    """The arguments the stager owes the submitter for `stage_dir`, assembled through none of the stager's code from the committed request, the `KLT_VERSION` pin and the staging directory: the staged tarball, the runner the fleet job runs, the worker's `--pip`, the heavy image, the committed corners as `SHARDS` contiguous slices as equal as possible, and the issue, repository, run directory and capacity wait of the runbook (flow/README.md)."""
    size, extra = divmod(len(CORNERS), SHARDS)
    argv = [
        "--tarball",
        str(stage_dir / ARCHIVE),
        "--script",
        RUNNER.as_posix(),
        "--output",
        "build/par-corners",
        "--pip",
        f"klayout-tools=={KLT_VER}",
        "--image-profile",
        "heavy",
    ]
    start = 0
    for index in range(SHARDS):
        end = start + size + (1 if index < extra else 0)
        argv += ["--shard", " ".join(CORNERS[start:end])]
        start = end
    return argv + [
        "--issue",
        ISSUE,
        "--repo",
        "2AMLogic/sky130-modexp",
        "--out",
        str(stage_dir / "run"),
        "--wait-for-capacity",
        "600",
    ]


def argument_difference(got: list[str], want: list[str]) -> str:
    """How the arguments the submitter received differ from the ones it is owed."""
    for index, (received, owed) in enumerate(zip(got, want), 1):
        if received != owed:
            return f"{len(got)} arguments, wanted {len(want)}: argument {index} is {received!r}, wanted {owed!r}"
    return f"{len(got)} arguments, wanted {len(want)}"


def submitter_problems(command: str, stage_dir: Path, shell_dir: Path) -> list[str]:
    """What is wrong with a printed submit command once Bash has read and run it (empty if nothing).

    `command` is the command as the shell would receive it and `stage_dir` the stager's `--out`, whose tarball and run directory its two paths must name; a hand-written command may name a directory that was never staged. `shell_dir` is a directory `seal` made. Bash runs the text from there as an operator's shell reads a pasted line, and nothing is parsed here: the command is right when Bash exits 0 having printed nothing of its own, and the stand-in was launched exactly once with the arguments `expected_argv` builds. Bash executes the text -- its builtins and redirections included, with this test's permissions -- the trade issue #781 made for a check that holds every argument; the text is the stager's own constants and a path whose only shell characters are the fixture's own names."""
    done = subprocess.run(
        [BASH, "--noprofile", "--norc", "-c", command],
        cwd=shell_dir,
        env={
            "PATH": str(shell_dir / SEALED_PATH),
            "HOME": str(shell_dir / SEALED_HOME),
            "STUB_SUBMITTER_RECORD": str(shell_dir / LAUNCHES),
        },
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=300,
    )
    problems: list[str] = []
    if done.returncode:
        problems.append(f"bash exits {done.returncode}")
    for stream, text in (("stdout", done.stdout), ("stderr", done.stderr)):
        if text:
            problems.append(f"{stream} carries {decode(text).strip()[-300:]!r}")
    launches = recorded_launches(shell_dir)
    want = expected_argv(stage_dir)
    if len(launches) != 1:
        problems.append(f"the submitter is launched {len(launches)} times, wanted once")
    elif launches[0] != want:
        problems.append("the submitter receives " + argument_difference(launches[0], want))
    return problems


def bare_path_problems(command: str, stage_dir: Path) -> list[str]:
    """Where a command spells a shell-safe path other than bare (empty if nowhere).

    A staging directory that needs no quoting has its two paths printed unquoted (issue #560): the one rule held to the printed text rather than to what Bash hands over. The flag's own spelling is Bash's to read."""
    problems: list[str] = []
    for flag, path in (("--tarball", stage_dir / ARCHIVE), ("--out", stage_dir / "run")):
        if re.search(rf"{flag}'?\s+{re.escape(str(path))}(?=\s|$)", command) is None:
            problems.append(f"{flag} does not print its shell-safe path bare")
    return problems


def check_submit_command(label: str, staged: Staged, plain: bool = False) -> None:
    """The command the stager printed, run by Bash in the directory `stage` sealed, hands the stand-in submitter the arguments the stager owes it; `plain` also holds each shell-safe path to printing bare."""
    if not staged.printed_command or staged.shell_dir is None:
        check(label, False, "no submit command on the stager's stdout | output: " + staged.out.strip()[-300:])
        return
    problems = submitter_problems(staged.printed_command, staged.stage_dir, staged.shell_dir)
    if plain:
        problems += bare_path_problems(staged.printed_command, staged.stage_dir)
    check(label, not problems, " / ".join(problems) + f" | printed: {staged.printed_command}")


def hand_built(stage_dir: Path, spell: Callable[[str], str] = shlex.quote) -> str:
    """The arguments owed for `stage_dir` as one command line, the submitter first and each word spelled by `spell`."""
    return " ".join(spell(word) for word in [SUBMITTER, *expected_argv(stage_dir)])


@contextmanager
def plain_base() -> Iterator[Path]:
    """A directory whose path needs no shell quoting, whatever `TMPDIR` is, for the staging output.

    The committed-pin case's printed command is asserted to print its two
    paths unquoted, so every case stages into a directory of its own here,
    and the root must be genuinely shell-safe; the caller's temporary
    directory may not be (a `TMPDIR` with a space). The five quoted
    directories and the hand-written commands' directory are named under
    it for the same reason: the text Bash runs then carries no shell
    character the fixture did not put there itself. A directory per case
    keeps `--out was created` meaningful for the cases that must fail
    before creating one. Only the staging output goes here, never the
    executable fixture (stub `klt`, the sealed directory, checkout copy),
    which stays on the caller's temporary filesystem. The writable
    checkout comes first because it can hold the archive; `/dev/shm` may
    be small."""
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

        check_submit_command(
            "the submit command for a plain staging directory hands the submitter its arguments, both paths bare",
            base,
            plain=True,
        )
        # The quoted directories sit under the shell-safe root as well, so
        # the text Bash runs carries no shell character the fixture did not
        # put there itself, whatever `TMPDIR` is named.
        for number, (carries, name) in enumerate(QUOTED_DIRS.items(), 1):
            case_dir = Path(tmp) / f"quoted-{number}"
            check_submit_command(
                f"the submit command for a staging directory with {carries} hands the submitter its arguments",
                stage(case_dir, unlinted, pdk, plain_root / f"quoted-{number}" / name),
            )
        # The check is shown able to fail, on hand-written commands built
        # from the arguments owed for a directory that is only named, never
        # created: no stager runs for it. Spelled another way, on one line,
        # the same arguments pass; each defect after it has to be flagged,
        # and the first is one the reader this replaced passed.
        control_dir = plain_root / "hand-written" / "corner\nrun"

        def smuggle(word: str) -> str:
            return shlex.quote(word).replace("/corner", "/corner\\\n", 1)

        controls = [
            ("spells the same arguments on one line", hand_built(control_dir), ""),
            ("drops --wait-for-capacity", hand_built(control_dir).replace(" --wait-for-capacity 600", ""), "the submitter receives"),
            ("smuggles a backslash-newline into each single-quoted path", hand_built(control_dir, smuggle), "the submitter receives"),
            ("launches the submitter a second time", "\n".join([hand_built(control_dir)] * 2), "launched 2 times"),
        ]
        for number, (defect, command, problem) in enumerate(controls, 1):
            found = submitter_problems(command, control_dir, seal(Path(tmp) / f"control-{number}"))
            if problem:
                check(
                    f"a hand-written command that {defect} is flagged",
                    any(problem in p for p in found),
                    f"no problem naming {problem!r}: {found}",
                )
            else:
                check(f"a hand-written command that {defect} is accepted", not found, " / ".join(found))
    total = checks_run
    print(f"test_stage_par_corners_fleet: {total - len(failures)}/{total} checks behave as specified")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
