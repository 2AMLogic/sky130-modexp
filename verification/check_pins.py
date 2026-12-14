#!/usr/bin/env python3
"""Check that the repo's pin declarations match `docs/environment.md`.

`scripts/klt-pin.sh` is the single executable source of truth for the active
`klayout-tools` PyPI release (`KLT_VERSION`), sourced by `scripts/setup-env.sh`,
`.github/workflows/ci.yml`, and `verification/signoff/run-signoff.sh` and read
by `flow/stage-par-corners-fleet.py`. `scripts/setup-env.sh` provisions the
remaining pinned components (`CIEL_VERSION`, `COCOTB_VERSION`,
`CIEL_SKY130_VERSION`, `YOWASP_YOSYS_VERSION`, `YOWASP_YOSYS_WASM_SHA256`, ...).
`docs/environment.md`'s "## Pinned versions" table restates those values for
readers. The table is part of the pin's mechanism, not a description of it: a
reader who trusts the table while the scripts provision something else is
running an unidentified tool while believing the environment is pinned
(issue #141). This checker keeps the declarations and the table in sync
(issues #148, #551).

Checks, all pure text -- no network, no PDK, no tools:

1. `scripts/klt-pin.sh` exists, is side-effect-free (comments, blank lines, and
   a single plain `KLT_VERSION="<release>"` assignment only), and declares an
   exact PyPI release (not a git revision or `.dev` build). `scripts/setup-env.sh`
   must not duplicate `KLT_VERSION` in its pin block.
2. The pin block in `scripts/setup-env.sh` (between the
   `# --- pinned versions` marker and the next `# ----` rule) exists and
   defines every name in `REQUIRED_SETUP_PINS`. Renaming or deleting one fails
   rather than silently shrinking what is checked.
3. Every pin constant (`KLT_VERSION` from `scripts/klt-pin.sh` plus the block
   in `scripts/setup-env.sh`) appears, as a whole token, in the
   "## Pinned versions" table. A pin bumped in a pin file but not the doc
   fails here.
4. Every git-revision / sha256-shaped hex token, and every
   `yowasp-yosys==<version>` / `klayout-tools==<version>` /
   `cocotb==<version>` spec, in that table equals some pin constant.
   A pin bumped in the doc but not the pin file -- or bumped in one table row
   but left stale in another -- fails here. Rows whose component is pinned
   somewhere other than the shell pin files (`EXTERNALLY_PINNED_ROWS`)
   are exempt from this direction only.
5. In `.github/workflows/ci.yml`, a leftover `klayout-tools @ git+` install
   fails (it reports a dev version that cannot satisfy the release gate,
   klayout-tools#2823), and every `cocotb==<version>` install must name
   `COCOTB_VERSION`, with at least one present (issue #365).

Deliberately OUT of scope: frozen evidence artifacts that restate a pin,
e.g. the `rerun-pinned-synthesis.sh` scripts under
`verification/records/*/artifacts/`. An artifact is frozen at the build it
measured; after a re-pin it SHOULD diverge from the live pin, and the
append-only record convention forbids editing it anyway. Do not extend this
checker to force those copies equal to the live pin -- that would make every
legitimate re-pin a lint failure. The rationale prose under the table
(which names previous pins on purpose) is out of scope for the same reason.

Usage:
    python3 verification/check_pins.py [--repo-root DIR]
`--repo-root` defaults to `_repo_utils.find_repo_root(strict=False)` --
$REPO_ROOT, else `git rev-parse --show-toplevel` run from that module's
directory -- so the same bytes work from any depth, and the flag becomes
required only when neither resolves. A vendored copy of this checker must
carry `_repo_utils.py` beside it.
Exit codes: 0 consistent, 1 at least one mismatch, 2 a file or section is
missing / unparseable.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from _repo_utils import find_repo_root

KLT_PIN_REL = Path("scripts/klt-pin.sh")
SCRIPT_REL = Path("scripts/setup-env.sh")
DOC_REL = Path("docs/environment.md")
CI_REL = Path(".github/workflows/ci.yml")
CI_KLT_GIT_INSTALL = re.compile(r"klayout-tools\s*@\s*git\+")
CI_COCOTB_INSTALL = re.compile(r"cocotb==([0-9][0-9A-Za-z.+_-]*)")

REQUIRED_SETUP_PINS = (
    "CIEL_VERSION",
    "COCOTB_VERSION",
    "CIEL_SKY130_VERSION",
    "YOWASP_YOSYS_VERSION",
    "YOWASP_YOSYS_WASM_SHA256",
)

# Table rows (matched by a prefix of the first cell) whose hex tokens are
# pinned outside the shell pin files, so check 4 does not apply to them.
EXTERNALLY_PINNED_ROWS = (
    # The tier checklist's digest is pinned upstream, not here: the graded
    # copy is the one bundled inside the pinned klayout-tools wheel, so it
    # moves with KLT_VERSION; see verification/signoff/README.md.
    "T1 tier checklist",
)

PIN_BLOCK_START = re.compile(r"^#\s*---\s*pinned versions\b", re.IGNORECASE)
PIN_BLOCK_END = re.compile(r"^#\s*-{4,}\s*$")
ASSIGNMENT = re.compile(r'^([A-Z][A-Z0-9_]*)="([^"$`\\]*)"\s*(?:#.*)?$')
# Canonical shell form for scripts/klt-pin.sh: column 0, no whitespace around
# `=`, and a trailing comment only after whitespace. Anything looser is read
# differently by Bash (`"0.8.0"#x` -> `0.8.0#x`) and by the line-anchored
# readers (`^KLT_VERSION="..."` in flow/stage-par-corners-fleet.py).
KLT_PIN_ASSIGNMENT = re.compile(r'^(KLT_VERSION)="([^"$`\\\s]*)"[ \t]*(?:[ \t]#.*)?$')
KLT_NAME_ANY = re.compile(r"^(?:(?:export|readonly|declare(?:\s+-\w+)*|typeset)\s+)?KLT_VERSION\+?=")
KLT_RELEASE = re.compile(r"^[0-9]+(?:\.[0-9]+)+(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?$")
TABLE_HEADING = re.compile(r"^##\s+Pinned versions\s*$")
HEX_TOKEN = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-f]{64}|[0-9a-f]{40})(?![0-9A-Za-z])")
KLT_SPEC = re.compile(r"klayout-tools==([0-9][0-9A-Za-z.+_-]*[0-9A-Za-z])")
YOWASP_SPEC = re.compile(r"yowasp-yosys==([0-9A-Za-z.+_-]*[0-9A-Za-z])")
COCOTB_SPEC = re.compile(r"cocotb==([0-9][0-9A-Za-z.+_-]*[0-9A-Za-z])")


class ParseError(Exception):
    pass


def parse_klt_pin(text: str) -> str | None:
    found: str | None = None
    if "\r" in text:
        # Bash would keep the CR in the value; text-mode reads hide it.
        raise ParseError(
            f"{KLT_PIN_REL}: carriage return found (pin file must use LF line endings)"
        )
    for ln in text.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = KLT_PIN_ASSIGNMENT.match(ln)
        if not m:
            raise ParseError(
                f"{KLT_PIN_REL}: unexpected or non-canonical line {ln!r} "
                f"(pin file must stay side-effect-free and declare only "
                f'KLT_VERSION="x.y.z" at column 0, with any trailing comment '
                f"preceded by whitespace)"
            )
        if found is not None:
            raise ParseError(f"{KLT_PIN_REL}: duplicate KLT_VERSION assignment")
        found = m.group(2)
    return found


def parse_pin_block(text: str) -> dict[str, str]:
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if PIN_BLOCK_START.match(ln)), None)
    if start is None:
        raise ParseError(f"{SCRIPT_REL}: no '# --- pinned versions' marker")
    end = next(
        (i for i in range(start + 1, len(lines)) if PIN_BLOCK_END.match(lines[i])),
        None,
    )
    if end is None:
        raise ParseError(f"{SCRIPT_REL}: pinned-versions block has no closing '# ----' rule")
    pins: dict[str, str] = {}
    for ln in lines[start + 1 : end]:
        s = ln.strip()
        if KLT_NAME_ANY.match(s):
            # Any spelling (quoted, single-quoted, bare, export'd) is an assignment Bash executes.
            pins["KLT_VERSION"] = ""
            continue
        m = ASSIGNMENT.match(s)
        if m:
            pins[m.group(1)] = m.group(2)
    return pins


def parse_pinned_table(text: str) -> list[str]:
    lines = text.splitlines()
    heading = next((i for i, ln in enumerate(lines) if TABLE_HEADING.match(ln)), None)
    if heading is None:
        raise ParseError(f"{DOC_REL}: no '## Pinned versions' section")
    rows: list[str] = []
    for ln in lines[heading + 1 :]:
        if ln.startswith("|"):
            rows.append(ln)
        elif rows or ln.startswith("#"):
            break
    # Drop the header row and the |---| separator.
    body = [r for r in rows[1:] if not re.match(r"^\|\s*:?-{3,}", r)]
    if not body:
        raise ParseError(f"{DOC_REL}: '## Pinned versions' has no table rows")
    return body


def _first_cell(row: str) -> str:
    return row.strip().strip("|").split("|", 1)[0].strip().strip("`")


def _contains_token(haystack: str, value: str) -> bool:
    pattern = (
        r"(?<![0-9A-Za-z_.-])"
        + re.escape(value)
        + r"(?![0-9A-Za-z_-])(?!\.[0-9A-Za-z])"
    )
    return re.search(pattern, haystack) is not None


def check(repo_root: Path) -> tuple[list[str], list[str]]:
    """Return (errors, notes). Raises ParseError on structural problems."""
    klt_pin_path = repo_root / KLT_PIN_REL
    script_path = repo_root / SCRIPT_REL
    doc_path = repo_root / DOC_REL
    ci_path = repo_root / CI_REL
    for p in (klt_pin_path, script_path, doc_path, ci_path):
        if not p.is_file():
            raise ParseError(f"missing file: {p.relative_to(repo_root)}")

    klt_version = parse_klt_pin(klt_pin_path.read_bytes().decode("utf-8"))
    setup_pins = parse_pin_block(script_path.read_text(encoding="utf-8"))
    rows = parse_pinned_table(doc_path.read_text(encoding="utf-8"))
    table = "\n".join(rows)
    errors: list[str] = []
    notes: list[str] = []

    if klt_version is None:
        errors.append(f"{KLT_PIN_REL}: required pin KLT_VERSION is not defined")
    elif not KLT_RELEASE.match(klt_version):
        errors.append(
            f"{KLT_PIN_REL}: KLT_VERSION={klt_version!r} is not an exact PyPI release version"
        )
    elif not _contains_token(table, klt_version):
        errors.append(
            f"KLT_VERSION={klt_version!r} (from {KLT_PIN_REL}) does not appear in "
            f"{DOC_REL}'s '## Pinned versions' table"
        )
    else:
        notes.append(f"ok: KLT_VERSION = {klt_version}")

    if "KLT_VERSION" in setup_pins:
        errors.append(
            f"{SCRIPT_REL}: KLT_VERSION must be declared only in {KLT_PIN_REL}, "
            f"not duplicated in {SCRIPT_REL}"
        )

    for name in REQUIRED_SETUP_PINS:
        if name not in setup_pins:
            errors.append(
                f"{SCRIPT_REL}: required pin {name} is not defined in the pinned-versions block"
            )

    for name, value in setup_pins.items():
        if name == "KLT_VERSION":
            continue
        if not value:
            errors.append(f"{SCRIPT_REL}: pin {name} is empty")
        elif not _contains_token(table, value):
            errors.append(
                f"{name}={value!r} (from {SCRIPT_REL}) does not appear in "
                f"{DOC_REL}'s '## Pinned versions' table"
            )
        else:
            notes.append(f"ok: {name} = {value}")

    ci_text = ci_path.read_text(encoding="utf-8")
    if CI_KLT_GIT_INSTALL.search(ci_text):
        errors.append(
            f"{CI_REL}: klayout-tools git install found; install the PyPI release via {KLT_PIN_REL}"
        )

    cocotb_version = setup_pins.get("COCOTB_VERSION")
    ci_cocotb_versions = CI_COCOTB_INSTALL.findall(ci_text)
    if not ci_cocotb_versions:
        errors.append(f"{CI_REL}: no cocotb=={cocotb_version} install")
    for ver in sorted(set(ci_cocotb_versions)):
        if ver != cocotb_version:
            errors.append(
                f"{CI_REL}: cocotb=={ver} install does not match COCOTB_VERSION={cocotb_version} (stale or unsynced pin)"
            )

    pin_values = {v for k, v in setup_pins.items() if k != "KLT_VERSION"}
    if klt_version:
        pin_values.add(klt_version)
    for row in rows:
        component = _first_cell(row)
        if component.startswith(EXTERNALLY_PINNED_ROWS):
            continue
        for tok in sorted(set(HEX_TOKEN.findall(row))):
            if tok not in pin_values:
                errors.append(
                    f"{DOC_REL}: row '{component}' names {tok}, which matches no "
                    f"pin constant in {SCRIPT_REL} (stale or unsynced pin)"
                )
        for ver in sorted(set(KLT_SPEC.findall(row))):
            if ver != klt_version:
                errors.append(
                    f"{DOC_REL}: row '{component}' names klayout-tools=={ver}, but "
                    f"{KLT_PIN_REL} pins KLT_VERSION={klt_version!r}"
                )
        for ver in sorted(set(YOWASP_SPEC.findall(row))):
            if ver != setup_pins.get("YOWASP_YOSYS_VERSION"):
                errors.append(
                    f"{DOC_REL}: row '{component}' names yowasp-yosys=={ver}, but "
                    f"{SCRIPT_REL} pins YOWASP_YOSYS_VERSION="
                    f"{setup_pins.get('YOWASP_YOSYS_VERSION')!r}"
                )
        for ver in sorted(set(COCOTB_SPEC.findall(row))):
            if ver != setup_pins.get("COCOTB_VERSION"):
                errors.append(
                    f"{DOC_REL}: row '{component}' names cocotb=={ver}, but "
                    f"{SCRIPT_REL} pins COCOTB_VERSION="
                    f"{setup_pins.get('COCOTB_VERSION')!r}"
                )
    return errors, notes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_root = find_repo_root(strict=False)
    ap.add_argument(
        "--repo-root",
        type=Path,
        default=default_root,
        required=default_root is None,
        help="default: $REPO_ROOT, else `git rev-parse --show-toplevel`",
    )
    args = ap.parse_args(argv)
    try:
        errors, notes = check(args.repo_root.resolve())
    except ParseError as exc:
        print(f"check_pins: ERROR: {exc}", file=sys.stderr)
        return 2
    for n in notes:
        print(f"check_pins: {n}")
    if errors:
        for e in errors:
            print(f"check_pins: FAIL: {e}", file=sys.stderr)
        return 1
    print(
        f"check_pins: PASS ({len(notes)} pins consistent across {KLT_PIN_REL}, {SCRIPT_REL}, and {DOC_REL})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
