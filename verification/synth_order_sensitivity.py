#!/usr/bin/env python3
"""Measure how far a declaration-order shuffle of one RTL file moves `klt
synthesize`'s cell count: the noise floor of a cell-count comparison.

`docs/baseline.md` calls the synthesis cell count "the number every later
optimization claim is measured against". It is one run of a flow whose
result depends on the order of the declarations in its source: permuting
the module-body `reg` declarations of a file, which leaves the elaborated
design identical, moves the mapped instance count. A difference of a few
tens of cells between two versions of an RTL file is therefore not, on
single runs, a result.

This script measures that band beside the as-written figure instead of
replacing it (issue #698). Given an RTL file, a seed and a variant count
it:

1. names the **movable declarations**: the lines that are one single-line
   `reg` declaration and nothing else, with no initializer, in the
   `hdl_toplevel` module's own body -- outside block comments (a line that
   begins or ends inside one carries a comment boundary and stays put),
   preprocessor conditionals, `begin` / `task` / `function` / `generate`
   blocks, and every other module in the file. Only those lines are ever
   permuted, and only among their own positions;
2. writes the as-written file and `--variants` seeded shuffles of those
   lines into a work dir inside the repository -- never under `rtl/`, never
   into a path that is not git-ignored -- each staged with a verbatim copy
   of the request at its own repo-relative path, so the request's `sources`
   resolve exactly as they do in the repository;
3. refuses any variant that is not the same multiset of lines with only
   movable lines moved (`check_variant`), or that does not elaborate in
   Icarus under the flag set `klt functional-verification` itself uses;
4. runs `klt synthesize --format json` on each, one at a time in the
   foreground, and prints the as-written figure, the min / median / max of
   `instance_count` and `area_um2` over all variants, and the per-variant
   list. `--json` also writes the whole run as one document.

The work dir must be inside the repository: klt reports the mapped
netlist's path relative to the git root and omits it outside one, and the
pinned Yosys is a WASI build whose sandbox mounts a private directory over
`/tmp`, so a run staged in the host temp directory cannot read its own
script (`docs/environment.md`, "Yosys and the embedded ABC build"). The
default, `.klt/synth-order-sensitivity/`, is git-ignored.

`klt` resolves as `$KLT` -> beside the interpreter -> `$PATH`
(`_repo_utils.resolve_klt()`, as the cross-check drivers resolve it). The
record this repository keeps is taken on the pinned release in a throwaway
environment (`docs/environment.md`); the script says so when the `klt` it
drove is not the pin in `scripts/klt-pin.sh`, read by the pin lint's own
parser (`check_pins.parse_pin_file`), or when that pin is present but cannot
be read; either note is advisory. `PDK` / `PDK_ROOT` pass through to klt
unchanged.

Usage (from the repository root, with the pinned environment active):

    python3 verification/synth_order_sensitivity.py \\
        --seed 20261221 --variants 32 --json <report.json>

Exit codes: 0 the run completed; 1 a variant or an argument was refused, a
tool is missing, or `klt synthesize` failed. Nothing is synthesized past
the first refusal; the rows measured before it stay in the report, marked
`refused`.
"""

from __future__ import annotations

import argparse
import json
import platform
import random
import re
import shutil
import statistics
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from _repo_utils import REPO_ROOT, klt_error_message, resolve_klt, sha256_of, tail
from check_pins import KLT_PIN_REL, ParseError, parse_pin_file

DEFAULT_RTL = "rtl/modexp.v"
DEFAULT_REQUEST = "flow/synthesize-modexp.json"
DEFAULT_WORK_DIR = ".klt/synth-order-sensitivity"
SCRIPT_PATH = Path(__file__).resolve()
REPORT_NAME = "report.json"
REPORT_SCHEMA = "sky130-modexp.synth-order-sensitivity/1"
METRICS = ("instance_count", "area_um2")

# One single-line `reg` declaration and nothing else, in the line's code
# (comments and string literals blanked). `[^;=]*` excludes an initialised
# declaration: a variable declaration assignment is a statement as well as a
# declaration, so it stays where it is.
DECLARATION_RE = re.compile(r"^\s*reg\b[^;=]*;[ \t]*$")
MODULE_RE = re.compile(r"^\s*(?:module|macromodule)\b\s+(?:automatic\s+)?([A-Za-z_]\w*)")
ENDMODULE_RE = re.compile(r"\bendmodule\b")
# Keywords that open and close a region a declaration can sit in. Only a
# line inside the module and nothing else is movable; `\bend\b` does not
# match `endcase`, `endmodule` or an identifier such as `pending`.
OPENS_RE = re.compile(r"\b(?:module|macromodule|task|function|generate|begin|fork)\b")
CLOSES_RE = re.compile(r"\b(?:endmodule|endtask|endfunction|endgenerate|end|join|join_any|join_none)\b")
PP_OPENS = ("`ifdef", "`ifndef", "`if")


class SensitivityError(Exception):
    """A refusal: the run stops with exit status 1 and synthesizes nothing
    further. `main()` prints the message after `FATAL:`."""


def _code_lines(lines: list[str]) -> tuple[list[str], list[bool]]:
    """Per line: its code with comments and string literals blanked, and
    whether the line begins or ends inside a block comment.

    A line that carries a block-comment boundary must not move even when
    its own code is a plain declaration: `*/ reg x;` and `reg a; /* more`
    both look like one once the comment is blanked, but moving either
    moves the boundary with it and comments out different lines. And a
    declaration commented out across several lines must not read as one:
    only non-movable lines hold their position, so if a commented-out `reg`
    line counted as movable, a live declaration could be moved into the
    comment and the commented one out of it -- same multiset of lines,
    different design.
    """
    codes: list[str] = []
    spans_comment: list[bool] = []
    in_block = False
    for line in lines:
        started_inside = in_block
        out: list[str] = []
        in_string = False
        i, end = 0, len(line)
        while i < end:
            two, char = line[i:i + 2], line[i]
            if in_block:
                if two == "*/":
                    in_block = False
                    out.append("  ")
                    i += 2
                else:
                    out.append(" ")
                    i += 1
            elif in_string:
                if char == "\\" and i + 1 < end:
                    out.append("  ")
                    i += 2
                elif char == '"':
                    in_string = False
                    out.append(" ")
                    i += 1
                else:
                    out.append(char if char in "\r\n" else " ")
                    i += 1
            elif two == "/*":
                in_block = True
                out.append("  ")
                i += 2
            elif two == "//":
                rest = line[i:]
                eol = rest[len(rest.rstrip("\r\n")):]
                out.append(" " * (len(rest) - len(eol)) + eol)
                i = end
            elif char == '"':
                in_string = True
                out.append(" ")
                i += 1
            else:
                out.append(char)
                i += 1
        codes.append("".join(out))
        spans_comment.append(started_inside or in_block)
    return codes, spans_comment


def find_movable(lines: list[str], top: str) -> list[int]:
    """Indices of the movable declarations in `lines` (module docstring,
    item 1). Raises `SensitivityError` when `top` is not a module of the
    file; an empty result means there is nothing to shuffle."""
    codes, spans_comment = _code_lines(lines)
    movable: list[int] = []
    depth = 0
    current: str | None = None
    seen_top = False
    conditional = 0
    for index, code in enumerate(codes):
        if (current == top and depth == 1 and conditional == 0
                and not spans_comment[index] and DECLARATION_RE.match(code)):
            movable.append(index)
        stripped = code.strip()
        if stripped.startswith("`"):
            directive = stripped.split(None, 1)[0]
            if directive in PP_OPENS:
                conditional += 1
            elif directive == "`endif":
                conditional = max(conditional - 1, 0)
            continue
        depth += len(OPENS_RE.findall(code)) - len(CLOSES_RE.findall(code))
        module = MODULE_RE.match(code)
        if module:
            current = module.group(1)
            seen_top = seen_top or current == top
        elif ENDMODULE_RE.search(code):
            current = None
    if not seen_top:
        raise SensitivityError(f"hdl_toplevel `{top}` is not a module in the file")
    return movable


def declaration_names(line: str) -> list[str]:
    """The identifiers a movable declaration line declares."""
    body = line[line.index("reg") + 3:line.rindex(";")]
    body = re.sub(r"\[[^\]]*\]", " ", body)
    return [name.strip() for name in body.split(",") if name.strip()]


def shuffle_lines(lines: list[str], movable: list[int], *, seed: int, count: int) -> list[list[str]]:
    """`count` variants of `lines`, each with the declarations at `movable`
    permuted among their own positions by one `random.Random(seed)` stream,
    so the same seed and script give the same shuffles in the same order
    whatever `count` is: a shorter run is a prefix of a longer one."""
    rng = random.Random(seed)
    seats = [lines[index] for index in movable]
    shuffles: list[list[str]] = []
    for _ in range(count):
        permuted = list(seats)
        rng.shuffle(permuted)
        variant = list(lines)
        for index, text in zip(movable, permuted):
            variant[index] = text
        shuffles.append(variant)
    return shuffles


def check_variant(original: list[str], variant: list[str], movable: list[int]) -> None:
    """Refuse `variant` unless it is the same multiset of lines as
    `original` with only the lines at `movable` moved.

    A changed line is diagnosed by where it sits before the multiset is
    consulted, so a changed non-declaration line is named. With the
    multiset equal and every other line unchanged in place, the movable
    positions necessarily hold a permutation of the declarations that were
    there: nothing else is left for them to hold."""
    if len(variant) != len(original):
        raise SensitivityError(
            f"variant is not the same multiset of lines as the original: "
            f"{len(variant)} lines against {len(original)}"
        )
    moved = set(movable)
    for index, (was, now) in enumerate(zip(original, variant)):
        if index not in moved and was != now:
            raise SensitivityError(
                f"variant changes non-declaration line {index + 1}: "
                f"{was.strip()!r} -> {now.strip()!r}"
            )
    if sorted(variant) != sorted(original):
        raise SensitivityError("variant is not the same multiset of lines as the original")


def summarize(values: list[float]) -> dict[str, float]:
    """min / median / max over `values`; the median of an even count is the
    mean of the two middle values."""
    return {"min": min(values), "median": statistics.median(values), "max": max(values)}


def _in_repo(repo_root: Path, path: Path | str, what: str) -> Path:
    """`path` resolved to an absolute path inside `repo_root`; a relative
    `path` is repository-root-relative, as the report cites it."""
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = repo_root / candidate
    candidate = candidate.resolve()
    root = repo_root.resolve()
    if candidate == root or not candidate.is_relative_to(root):
        raise SensitivityError(
            f"{what} `{path}` is outside the repository `{root}`: it must be inside the repository"
        )
    return candidate


def prepare_work_dir(repo_root: Path, work_dir: Path | str, rtl: Path) -> Path:
    """Create and return an empty `work_dir` inside `repo_root`, or refuse
    it: one that exists (an earlier run's evidence is never overwritten),
    one under `rtl/` or the RTL's own directory, or one `git check-ignore`
    does not confirm as ignored, so a shuffled source can never be committed
    by accident. Nothing is created unless every check passes."""
    work = _in_repo(repo_root, work_dir, "work dir")
    rtl = _in_repo(repo_root, rtl, "RTL file")
    for forbidden in ((repo_root / "rtl").resolve(), rtl.parent):
        if work == forbidden or work.is_relative_to(forbidden):
            raise SensitivityError(
                f"work dir `{work}` is under `{forbidden}`: shuffled sources are "
                f"never written under rtl/; the default is `{DEFAULT_WORK_DIR}`"
            )
    if work.exists():
        raise SensitivityError(
            f"work dir `{work}` already exists; pass a fresh --work-dir or remove it"
        )
    ignored = subprocess.run(
        ["git", "-C", str(repo_root), "check-ignore", "-q", "--", str(work)],
        capture_output=True, text=True,
    )
    if ignored.returncode != 0:
        raise SensitivityError(
            f"work dir `{work}` is not git-ignored (`git check-ignore` exited "
            f"{ignored.returncode}): a shuffled source could be committed by accident; "
            f"use a path under .klt/"
        )
    work.mkdir(parents=True)
    return work


def stage_variant(
    stage_dir: Path,
    repo_root: Path,
    rtl: Path,
    request: Path,
    request_doc: dict,
    lines: list[str],
) -> tuple[list[Path], Path]:
    """Write one variant under `stage_dir` as a mirror of the repository's
    layout: every request source at its repo-relative path (the RTL under
    test as `lines`, byte for byte as joined; the rest verbatim) and the
    request itself verbatim. Returns the staged sources in request order
    and the staged request."""
    staged: list[Path] = []
    for entry in request_doc.get("sources") or []:
        source = _in_repo(repo_root, request.parent / entry, f"request source `{entry}`")
        data = "".join(lines).encode("utf-8") if source == rtl else source.read_bytes()
        dest = stage_dir / source.relative_to(repo_root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        staged.append(dest)
    staged_request = stage_dir / request.relative_to(repo_root)
    staged_request.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(request, staged_request)
    return staged, staged_request


def elaborate(iverilog: str, sources: list[Path], top: str, output: Path) -> None:
    """Elaborate `sources` for `top` with the flag set `klt
    functional-verification` builds Icarus with (`-o`, `-s`, `-g2012`), or
    refuse the variant: a shuffle that does not elaborate is not the same
    design."""
    completed = subprocess.run(
        [iverilog, "-o", str(output), "-s", top, "-g2012", *(str(s) for s in sources)],
        capture_output=True, text=True,
    )
    if completed.returncode != 0:
        detail = tail(completed.stderr.strip() or completed.stdout.strip(), 400)
        raise SensitivityError(f"variant does not elaborate in Icarus: {detail}")


def run_synthesis(klt: str, request: str, cwd: Path) -> dict:
    """One `klt synthesize --format json` on `request` (repository-relative)
    from `cwd`: the decoded envelope, or a refusal carrying klt's own
    diagnostic when stdout is not one."""
    completed = subprocess.run(
        [klt, "synthesize", request, "--format", "json"],
        capture_output=True, text=True, cwd=cwd,
    )
    try:
        envelope = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise SensitivityError(
            f"`klt synthesize` exited {completed.returncode} without a response "
            f"envelope on stdout: {klt_error_message(completed.stderr)}"
        ) from None
    if envelope.get("status") != "ok":
        raise SensitivityError(f"`klt synthesize` reported status {envelope.get('status')!r}")
    return envelope


def _require(mapping: object, key: str, where: str):
    """`mapping[key]`, or a refusal when a measurement the report needs is
    absent from klt's envelope."""
    if not isinstance(mapping, dict) or mapping.get(key) is None:
        raise SensitivityError(f"the klt envelope is missing `{where}.{key}`")
    return mapping[key]


def flow_identity(envelope: dict) -> dict:
    """What identifies the flow a variant was mapped by: the three fields
    that must not change between variants of one run."""
    provenance = _require(envelope, "provenance", "the klt envelope")
    return {
        "klt_version": _require(provenance, "klt_version", "provenance"),
        "engine_version": _require(envelope, "engine_version", "the klt envelope"),
        "deck_content_hash": _require(
            _require(provenance, "deck", "provenance"), "content_hash", "provenance.deck"
        ),
    }


def measure_variant(
    number: int,
    lines: list[str],
    *,
    original: list[str],
    movable: list[int],
    repo_root: Path,
    work_dir: Path,
    rtl: Path,
    request: Path,
    request_doc: dict,
    klt: str,
    iverilog: str,
) -> tuple[dict, dict]:
    """Stage, check, elaborate and synthesize variant `number`; its row of
    the per-variant list and klt's envelope. Raises `SensitivityError` at
    the first refusal."""
    check_variant(original, lines, movable)
    stage_dir = work_dir / f"variant-{number:02d}"
    stage_dir.mkdir()
    sources, _ = stage_variant(stage_dir, repo_root, rtl, request, request_doc, lines)
    staged_rtl = stage_dir / rtl.relative_to(repo_root)
    source_hash = sha256_of(staged_rtl)
    if number == 0 and source_hash != sha256_of(rtl):
        raise SensitivityError("staging altered the as-written RTL's bytes")
    elaborate(iverilog, sources, request_doc["hdl_toplevel"], stage_dir / "elaborate.vvp")
    envelope = run_synthesis(klt, str(request.relative_to(repo_root)), stage_dir)
    reported = envelope.get("netlist_path") or {}
    if reported.get("scope") != "repo" or not reported.get("path"):
        raise SensitivityError(
            f"klt reported its netlist with scope {reported.get('scope')!r}, not "
            f"`repo`: stage the run inside the repository (the default work dir "
            f"is `{DEFAULT_WORK_DIR}`)"
        )
    netlist = repo_root / reported["path"]
    if not netlist.is_file():
        raise SensitivityError(f"klt reported a netlist that is not there: `{netlist}`")
    row = {
        "order": [name for index in movable for name in declaration_names(lines[index])],
        "source_content_hash": source_hash,
        "instance_count": _require(envelope, "instance_count", "the klt envelope"),
        "area_um2": _require(envelope, "area_um2", "the klt envelope"),
        "sequential_area_um2": envelope.get("sequential_area_um2"),
        "netlist_path": reported["path"],
        "netlist_sha256": sha256_of(netlist),
    }
    return row, envelope


def build_report(
    *,
    inputs: dict,
    script: dict,
    seed: int,
    variants: int,
    movable_names: list[str],
    control_envelope: dict | None,
    iverilog_banner: str,
    rows: list[dict],
    status: str,
    reason: str | None,
) -> dict:
    """The run as one JSON document. `inputs` (the RTL and the request) and
    `script` are `{path, content_hash}` pairs as `run()` resolved them, so
    no path here is re-derived. `toolchain` is the as-written control's own
    klt provenance, echoed verbatim; `summary` is computed only over a
    completed run."""
    document: dict = {
        "schema": REPORT_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "script": script,
        "inputs": inputs,
        "parameters": {"seed": seed, "variants": variants},
        "movable_declarations": movable_names,
        "toolchain": {
            "klt_version": None, "klayout_version": None, "engine": None,
            "engine_version": None, "pdk": None, "deck": None,
            "iverilog": iverilog_banner, "python": platform.python_version(),
        },
        "variants": rows,
        "summary": {"status": status, "reason": reason, "variant_count": len(rows)},
    }
    if control_envelope is not None:
        provenance = control_envelope["provenance"]
        document["toolchain"].update({
            "klt_version": provenance["klt_version"],
            "klayout_version": provenance.get("klayout_version"),
            "engine": control_envelope.get("engine"),
            "engine_version": control_envelope["engine_version"],
            "pdk": provenance.get("pdk"),
            "deck": provenance.get("deck"),
        })
    if status == "complete":
        as_written = rows[0]
        summary = document["summary"]
        summary["as_written"] = {metric: as_written[metric] for metric in METRICS}
        for metric in METRICS:
            values = [row[metric] for row in rows]
            band = summarize(values)
            band["band"] = round(band["max"] - band["min"], 6)
            written = as_written[metric]
            band["band_pct_of_as_written"] = round(100.0 * band["band"] / written, 2) if written else None
            summary[metric] = band
        counts = [row["instance_count"] for row in rows]
        summary["instance_count_histogram"] = {
            str(count): counts.count(count) for count in sorted(set(counts))
        }
    return document


def write_report(document: dict, *paths: Path) -> None:
    """Write `document` to each path, replacing any earlier report whole."""
    text = json.dumps(document, indent=2) + "\n"
    for path in paths:
        path.parent.mkdir(parents=True, exist_ok=True)
        scratch = path.with_name(path.name + ".tmp")
        scratch.write_text(text, encoding="utf-8")
        scratch.replace(path)


def toolchain_banner(argv: list[str]) -> str:
    """First line of a tool's version banner, or `unknown`."""
    try:
        completed = subprocess.run(argv, capture_output=True, text=True)
    except OSError:
        return "unknown"
    for line in (completed.stdout + completed.stderr).splitlines():
        if line.strip():
            return line.strip()
    return "unknown"


def pinned_klt_version(repo_root: Path) -> tuple[str | None, str | None]:
    """`KLT_VERSION` as `scripts/klt-pin.sh` declares it, or `None` with
    the reason there is no pin to compare against.

    The file goes through `check_pins.parse_pin_file`, the one reader of
    the canonical assignment grammar that CI's pin lint and the fleet stager
    use (issue #585), so the off-pin note cannot disagree with the lint
    about which release a local experiment is compared against (issue #734):
    a first match of this runner's own would take the first of two
    assignments the lint rejects as a duplicate. Read as bytes and decoded
    as UTF-8, as the lint reads it: a text-mode read would translate away
    the carriage return the parser refuses.

    `(None, None)`: no pin file, or a well-formed one that declares no
    `KLT_VERSION` -- nothing to compare against, and nothing to say.
    `(None, reason)`: the file is there but is not a readable pin; `reason`
    is the pin lint's own diagnostic. The caller reports it and the
    experiment runs on, since the comparison is advisory."""
    pin = repo_root / KLT_PIN_REL
    if not pin.is_file():
        return None, None
    try:
        text = pin.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"cannot read {KLT_PIN_REL}: {exc}"
    try:
        return parse_pin_file(text, KLT_PIN_REL, "KLT_VERSION"), None
    except ParseError as exc:
        return None, str(exc)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Measure how far a declaration-order shuffle of one RTL file "
                    "moves `klt synthesize`'s instance count and area.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--rtl", default=DEFAULT_RTL,
                        help="RTL file to shuffle, repository-root-relative")
    parser.add_argument("--request", default=DEFAULT_REQUEST,
                        help="klt synthesize request naming it, repository-root-relative")
    parser.add_argument("--seed", type=int, default=1,
                        help="seed of the shuffle stream; the same seed reproduces the same shuffles")
    parser.add_argument("--variants", type=int, default=16,
                        help="number of shuffles; the as-written file is always measured too")
    parser.add_argument("--work-dir", default=DEFAULT_WORK_DIR,
                        help="where variants are staged: inside the repository, git-ignored, "
                             "and not under rtl/")
    parser.add_argument("--json", dest="json_path",
                        help="also write the full report here (default: only <work-dir>/report.json)")
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    repo_root = REPO_ROOT
    klt = resolve_klt()
    if klt is None:
        raise SensitivityError(
            "no `klt` executable: set $KLT, or provision the repository's pinned one "
            "with ./scripts/setup-env.sh and activate it"
        )
    iverilog = shutil.which("iverilog")
    if iverilog is None:
        raise SensitivityError(
            "no `iverilog` executable on $PATH: it is what proves each shuffle still "
            "elaborates (apt-get install iverilog, or brew install icarus-verilog)"
        )
    if args.variants < 0:
        raise SensitivityError(f"--variants must not be negative, got {args.variants}")
    rtl = _in_repo(repo_root, args.rtl, "RTL file")
    if not rtl.is_file():
        raise SensitivityError(f"RTL file `{args.rtl}` not found")
    request = _in_repo(repo_root, args.request, "request")
    if not request.is_file():
        raise SensitivityError(f"request `{args.request}` not found")
    try:
        request_doc = json.loads(request.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SensitivityError(f"request `{args.request}` is not valid JSON: {exc}") from None
    if not isinstance(request_doc, dict):
        raise SensitivityError(f"request `{args.request}` is not a JSON object")
    top = request_doc.get("hdl_toplevel")
    if not top:
        raise SensitivityError(f"request `{args.request}` declares no `hdl_toplevel`")
    try:
        original = rtl.read_bytes().decode("utf-8").splitlines(keepends=True)
    except UnicodeDecodeError as exc:
        raise SensitivityError(f"RTL file `{args.rtl}` is not UTF-8 text: {exc}") from None
    movable = find_movable(original, top)
    if not movable:
        raise SensitivityError(
            f"nothing to shuffle: module `{top}` in `{args.rtl}` has no single-line "
            f"`reg` declaration in its own body"
        )
    movable_names = [name for index in movable for name in declaration_names(original[index])]
    if not any(
        _in_repo(repo_root, request.parent / entry, f"request source `{entry}`") == rtl
        for entry in request_doc.get("sources") or []
    ):
        raise SensitivityError(
            f"RTL file `{args.rtl}` is not among the sources of request `{args.request}`"
        )
    work_dir = prepare_work_dir(repo_root, args.work_dir, rtl)
    report_paths = [work_dir / REPORT_NAME]
    if args.json_path:
        report_paths.append(Path(args.json_path) if Path(args.json_path).is_absolute()
                            else repo_root / args.json_path)

    rtl_rel = rtl.relative_to(repo_root).as_posix()
    request_rel = request.relative_to(repo_root).as_posix()
    try:
        script_rel: str = SCRIPT_PATH.relative_to(repo_root).as_posix()
    except ValueError:
        # Only reachable when $REPO_ROOT names a tree the script is not in.
        script_rel = SCRIPT_PATH.name
    inputs = {
        "rtl": {"path": rtl_rel, "content_hash": sha256_of(rtl)},
        "request": {"path": request_rel, "content_hash": sha256_of(request)},
    }
    script = {"path": script_rel, "content_hash": sha256_of(SCRIPT_PATH)}
    banner = toolchain_banner([iverilog, "-V"])
    print(f"{rtl_rel} ({inputs['rtl']['content_hash']}), request "
          f"{request_rel} ({inputs['request']['content_hash']})")
    print(f"module `{top}`: {len(movable)} movable declarations: {' '.join(movable_names)}")
    shuffles = f"{args.variants} shuffle{'s' if args.variants != 1 else ''}"
    print(f"seed {args.seed}, {shuffles} + the as-written file; "
          f"work dir {work_dir.relative_to(repo_root).as_posix()}")
    print()

    def report(rows: list[dict], control_envelope: dict | None, status: str, reason: str | None) -> dict:
        return build_report(
            inputs=inputs, script=script, seed=args.seed,
            variants=args.variants, movable_names=movable_names,
            control_envelope=control_envelope, iverilog_banner=banner, rows=rows,
            status=status, reason=reason,
        )

    rows: list[dict] = []
    control_envelope: dict | None = None
    identity: dict | None = None
    plan = [("as-written", original), *(("shuffle", lines) for lines in shuffle_lines(
        original, movable, seed=args.seed, count=args.variants))]
    try:
        for number, (kind, lines) in enumerate(plan):
            row, envelope = measure_variant(
                number, lines, original=original, movable=movable, repo_root=repo_root,
                work_dir=work_dir, rtl=rtl, request=request, request_doc=request_doc,
                klt=klt, iverilog=iverilog,
            )
            if control_envelope is None:
                control_envelope = envelope
                identity = flow_identity(envelope)
                pin, pin_unreadable = pinned_klt_version(repo_root)
                if pin is not None and identity["klt_version"] != pin:
                    print(f"NOTE: klt {identity['klt_version']} is not the release pinned in "
                          f"{KLT_PIN_REL} ({pin}); a record is minted on the pin", file=sys.stderr)
                elif pin_unreadable is not None:
                    print(f"NOTE: klt {identity['klt_version']} was not compared with the pin: "
                          f"no valid KLT_VERSION could be read ({pin_unreadable}); "
                          f"a record is minted on the pin", file=sys.stderr)
            else:
                for key, was in identity.items():
                    now = flow_identity(envelope)[key]
                    if now != was:
                        raise SensitivityError(
                            f"variant {number}: `{key}` changed mid-run ({was} -> {now}); "
                            f"the band would mix two flows"
                        )
            is_identity = kind == "as-written" or row["order"] == movable_names
            row = {"id": number, "kind": kind, "identity": is_identity, **row}
            rows.append(row)
            tag = f"{kind} (identity permutation)" if is_identity and kind != "as-written" else kind
            print(f"{number:3d}  {tag:<29} {row['instance_count']:>6} cells  "
                  f"{row['area_um2']:>10.3f} um2  {' '.join(row['order'])}", flush=True)
            write_report(report(rows, control_envelope, "running", None), *report_paths)
    except SensitivityError as exc:
        write_report(report(rows, control_envelope, "refused", str(exc)), *report_paths)
        raise

    document = report(rows, control_envelope, "complete", None)
    write_report(document, *report_paths)
    print()
    summary = document["summary"]
    written = summary["as_written"]
    print(f"as-written: {written['instance_count']} cells / {written['area_um2']} um2 "
          f"(netlist {rows[0]['netlist_sha256']})")
    print(f"band over {len(rows)} variants (the as-written file + {shuffles}, seed {args.seed}):")
    for metric in METRICS:
        band = summary[metric]
        print(f"  {metric:<15} min {band['min']}  median {band['median']}  max {band['max']}"
              f"  (band {band['band']} = {band['band_pct_of_as_written']}% of as-written)")
    print("distinct instance counts: " + ", ".join(
        f"{count} x{times}" for count, times in summary["instance_count_histogram"].items()))
    for path in report_paths:
        print(f"report: {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except SensitivityError as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
