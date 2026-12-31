#!/usr/bin/env python3
"""Check that the repo's pin declarations match `docs/environment.md`.

`scripts/klt-pin.sh` is the single executable source of truth for the active
`klayout-tools` PyPI release (`KLT_VERSION`), sourced by `scripts/setup-env.sh`,
`verification/signoff/run-signoff.sh`, and `scripts/install-klt.sh` (the klt
install both jobs of `.github/workflows/ci.yml` invoke), and read by
`flow/stage-par-corners-fleet.py`. `scripts/cocotb-pin.sh` is the same for
the `cocotb` PyPI release (`COCOTB_VERSION`), sourced by `scripts/setup-env.sh`
and by `scripts/install-cocotb.sh`, the cocotb install both jobs of
`.github/workflows/ci.yml` invoke.
`scripts/setup-env.sh` provisions the remaining pinned components
(`CIEL_VERSION`, `CIEL_SKY130_VERSION`, `YOWASP_YOSYS_VERSION`,
`YOWASP_YOSYS_WASM_SHA256`, ...).
`docs/environment.md`'s "## Pinned versions" table restates those values for
readers. The table is part of the pin's mechanism, not a description of it: a
reader who trusts the table while the scripts provision something else is
running an unidentified tool while believing the environment is pinned
(issue #141). This checker keeps the declarations and the table in sync
(issues #148, #551, #558).

Checks, all pure text -- no network, no PDK, no tools:

1. `scripts/klt-pin.sh` and `scripts/cocotb-pin.sh` exist, are side-effect-free
   (comments, blank lines, and a single plain `NAME="<release>"` assignment
   only), and declare `KLT_VERSION` / `COCOTB_VERSION`; `KLT_VERSION` must be
   an exact PyPI release (not a git revision or `.dev` build), because the
   signoff leg refuses anything else. Neither name may be duplicated in
   `scripts/setup-env.sh`'s pin block.
2. The pin block in `scripts/setup-env.sh` (between the
   `# --- pinned versions` marker and the next `# ----` rule) exists and
   defines every name in `REQUIRED_SETUP_PINS`. Renaming or deleting one fails
   rather than silently shrinking what is checked.
3. Every pin constant (`KLT_VERSION` and `COCOTB_VERSION` from their pin
   files plus the block in `scripts/setup-env.sh`) appears, as a whole token,
   in the "## Pinned versions" table. A pin bumped in a pin file but not the
   doc fails here.
4. Every git-revision / sha256-shaped hex token, and every
   `yowasp-yosys==<version>` / `klayout-tools==<version>` /
   `cocotb==<version>` spec, in that table equals some pin constant.
   A pin bumped in the doc but not the pin file -- or bumped in one table row
   but left stale in another -- fails here. Rows whose component is pinned
   somewhere other than the shell pin files (`EXTERNALLY_PINNED_ROWS`)
   are exempt from this direction only.
5. In `.github/workflows/ci.yml`, a leftover `klayout-tools @ git+` install
   fails (it reports a dev version that cannot satisfy the release gate,
   klayout-tools#2823), and so does a `cocotb==<version>` install that
   hard-codes a version: CI reads `COCOTB_VERSION` from
   `scripts/cocotb-pin.sh`, and a second copy of the value in the workflow
   is exactly the drift issue #365 was filed for.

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
COCOTB_PIN_REL = Path("scripts/cocotb-pin.sh")
SCRIPT_REL = Path("scripts/setup-env.sh")
DOC_REL = Path("docs/environment.md")
CI_REL = Path(".github/workflows/ci.yml")
CI_KLT_GIT_INSTALL = re.compile(r"klayout-tools\s*@\s*git\+")
# A cocotb install in CI that names a version literally instead of reading
# scripts/cocotb-pin.sh.
CI_COCOTB_INSTALL = re.compile(r"cocotb==([0-9][0-9A-Za-z.+_-]*)")

REQUIRED_SETUP_PINS = (
    "CIEL_VERSION",
    "CIEL_SKY130_VERSION",
    "YOWASP_YOSYS_VERSION",
    "YOWASP_YOSYS_WASM_SHA256",
)

# Pin files that each hold the one executable declaration of their value,
# shared by the consumers that install or gate on it: path -> variable.
SHARED_PINS = {
    KLT_PIN_REL: "KLT_VERSION",
    COCOTB_PIN_REL: "COCOTB_VERSION",
}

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
# Canonical shell form for a shared pin file (scripts/klt-pin.sh,
# scripts/cocotb-pin.sh): column 0, no whitespace around `=`, and a trailing
# comment only after whitespace. Anything looser is read differently by Bash
# (`"0.8.0"#x` -> `0.8.0#x`). `parse_pin_file()` is the one reader of this
# form and `parse_pin_block()` of setup-env.sh's pin block: CI's pin lint and
# `flow/stage-par-corners-fleet.py` both go through them (issue #585), so a
# pin the lint accepts is one fleet staging can read.
PIN_ASSIGNMENT = r'({name})="([^"$`\\\s]*)"[ \t]*(?:[ \t]#.*)?$'
SHARED_NAME_ANY = re.compile(
    r"^(?:(?:export|readonly|declare(?:\s+-\w+)*|typeset)\s+)?"
    r"(" + "|".join(SHARED_PINS.values()) + r")\+?="
)
KLT_RELEASE = re.compile(r"^[0-9]+(?:\.[0-9]+)+(?:(?:a|b|rc)[0-9]+)?(?:\.post[0-9]+)?$")
TABLE_HEADING = re.compile(r"^##\s+Pinned versions\s*$")
HEX_TOKEN = re.compile(r"(?<![0-9A-Za-z])(?:[0-9a-f]{64}|[0-9a-f]{40})(?![0-9A-Za-z])")
KLT_SPEC = re.compile(r"klayout-tools==([0-9][0-9A-Za-z.+_-]*[0-9A-Za-z])")
YOWASP_SPEC = re.compile(r"yowasp-yosys==([0-9A-Za-z.+_-]*[0-9A-Za-z])")
COCOTB_SPEC = re.compile(r"cocotb==([0-9][0-9A-Za-z.+_-]*[0-9A-Za-z])")


class ParseError(Exception):
    pass


def parse_pin_file(text: str, rel: Path, name: str) -> str | None:
    assignment = re.compile(PIN_ASSIGNMENT.format(name=name))
    found: str | None = None
    if "\r" in text:
        # Bash would keep the CR in the value; text-mode reads hide it.
        raise ParseError(
            f"{rel}: carriage return found (pin file must use LF line endings)"
        )
    for ln in text.splitlines():
        if not ln.strip() or ln.lstrip().startswith("#"):
            continue
        m = assignment.match(ln)
        if not m:
            raise ParseError(
                f"{rel}: unexpected or non-canonical line {ln!r} "
                f"(pin file must stay side-effect-free and declare only "
                f'{name}="x.y.z" at column 0, with any trailing comment '
                f"preceded by whitespace)"
            )
        if found is not None:
            raise ParseError(f"{rel}: duplicate {name} assignment")
        found = m.group(2)
    return found


def read_pin_file(root: Path, rel: Path, name: str) -> str | None:
    """Read `name` from the pin file at `root / rel`."""
    # Decode from bytes: a text-mode read would hide carriage returns from the parser.
    return parse_pin_file((root / rel).read_bytes().decode("utf-8"), rel, name)


def read_pin(root: Path, rel: Path, name: str) -> str | None:
    """The raw `name` value at `root / rel`, by the reader `rel`'s format takes.

    A file in `SHARED_PINS` goes to `read_pin_file()`; any other is read for
    its pinned-versions block. Errors propagate: the caller words them."""
    if rel in SHARED_PINS:
        return read_pin_file(root, rel, name)
    return parse_pin_block((root / rel).read_bytes().decode("utf-8")).get(name)


def parse_pin_block(text: str) -> dict[str, str]:
    lines = iter(text.splitlines())
    if not any(PIN_BLOCK_START.match(ln) for ln in lines):
        raise ParseError(f"{SCRIPT_REL}: no '# --- pinned versions' marker")
    pins: dict[str, str] = {}
    for ln in lines:
        if PIN_BLOCK_END.match(ln):
            return pins
        s = ln.strip()
        m = SHARED_NAME_ANY.match(s)
        if m:
            # Any spelling (quoted, single-quoted, bare, export'd) is an assignment Bash executes.
            pins[m.group(1)] = ""
            continue
        m = ASSIGNMENT.match(s)
        if m:
            pins[m.group(1)] = m.group(2)
    raise ParseError(f"{SCRIPT_REL}: pinned-versions block has no closing '# ----' rule")


def parse_pinned_table(text: str) -> list[str]:
    lines = iter(text.splitlines())
    if not any(TABLE_HEADING.match(ln) for ln in lines):
        raise ParseError(f"{DOC_REL}: no '## Pinned versions' section")
    # The first pipe row is the header; a heading before it ends the section.
    header = next((ln for ln in lines if ln.startswith(("|", "#"))), "")
    body: list[str] = []
    if header.startswith("|"):
        for ln in lines:
            if not ln.startswith("|"):
                break
            if not re.match(r"^\|\s*:?-{3,}", ln):
                body.append(ln)
    if not body:
        raise ParseError(f"{DOC_REL}: '## Pinned versions' has no table rows")
    return body


def _contains_token(haystack: str, value: str) -> bool:
    pattern = (
        r"(?<![0-9A-Za-z_.-])"
        + re.escape(value)
        + r"(?![0-9A-Za-z_-])(?!\.[0-9A-Za-z])"
    )
    return re.search(pattern, haystack) is not None


def check(repo_root: Path) -> tuple[list[str], list[str]]:
    """Return (errors, notes). Raises ParseError on structural problems."""
    script_path = repo_root / SCRIPT_REL
    doc_path = repo_root / DOC_REL
    ci_path = repo_root / CI_REL
    for p in (script_path, doc_path, ci_path, *(repo_root / rel for rel in SHARED_PINS)):
        if not p.is_file():
            raise ParseError(f"missing file: {p.relative_to(repo_root)}")

    setup_pins = parse_pin_block(script_path.read_text(encoding="utf-8"))
    rows = parse_pinned_table(doc_path.read_text(encoding="utf-8"))
    table = "\n".join(rows)
    errors: list[str] = []
    notes: list[str] = []

    def check_table_pin(source: Path, name: str, value: str) -> None:
        if not value:
            errors.append(f"{source}: pin {name} is empty")
        elif not _contains_token(table, value):
            errors.append(
                f"{name}={value!r} (from {source}) does not appear in "
                f"{DOC_REL}'s '## Pinned versions' table"
            )
        else:
            notes.append(f"ok: {name} = {value}")

    shared: dict[str, str | None] = {}
    for rel, name in SHARED_PINS.items():
        value = read_pin_file(repo_root, rel, name)
        shared[name] = value
        if value is None:
            errors.append(f"{rel}: required pin {name} is not defined")
        # Only klt must be an exact PyPI release: a cocotb pre-release pin is
        # a deliberate choice, not a refusal.
        elif rel == KLT_PIN_REL and not KLT_RELEASE.match(value):
            errors.append(f"{rel}: {name}={value!r} is not an exact PyPI release version")
        else:
            check_table_pin(rel, name, value)
        if name in setup_pins:
            errors.append(
                f"{SCRIPT_REL}: {name} must be declared only in {rel}, "
                f"not duplicated in {SCRIPT_REL}"
            )
            del setup_pins[name]

    klt_version = shared["KLT_VERSION"]
    cocotb_version = shared["COCOTB_VERSION"]

    for name in REQUIRED_SETUP_PINS:
        if name not in setup_pins:
            errors.append(
                f"{SCRIPT_REL}: required pin {name} is not defined in the pinned-versions block"
            )

    for name, value in setup_pins.items():
        check_table_pin(SCRIPT_REL, name, value)

    ci_text = ci_path.read_text(encoding="utf-8")
    if CI_KLT_GIT_INSTALL.search(ci_text):
        errors.append(
            f"{CI_REL}: klayout-tools git install found; install the PyPI release via {KLT_PIN_REL}"
        )
    for ver in sorted(set(CI_COCOTB_INSTALL.findall(ci_text))):
        errors.append(
            f"{CI_REL}: cocotb=={ver} install hard-codes a version; CI installs "
            f"cocotb==${{COCOTB_VERSION:?}} from {COCOTB_PIN_REL}"
        )

    pin_values = set(setup_pins.values())
    if klt_version:
        pin_values.add(klt_version)
    # (spec regex, package, pin source, constant, pinned value), in report order.
    package_specs = (
        (KLT_SPEC, "klayout-tools", KLT_PIN_REL, "KLT_VERSION", klt_version),
        (
            YOWASP_SPEC,
            "yowasp-yosys",
            SCRIPT_REL,
            "YOWASP_YOSYS_VERSION",
            setup_pins.get("YOWASP_YOSYS_VERSION"),
        ),
        (COCOTB_SPEC, "cocotb", COCOTB_PIN_REL, "COCOTB_VERSION", cocotb_version),
    )
    for row in rows:
        component = row.strip().strip("|").split("|", 1)[0].strip().strip("`")
        if component.startswith(EXTERNALLY_PINNED_ROWS):
            continue
        for tok in sorted(set(HEX_TOKEN.findall(row))):
            if tok not in pin_values:
                errors.append(
                    f"{DOC_REL}: row '{component}' names {tok}, which matches no "
                    f"pin constant in {SCRIPT_REL} (stale or unsynced pin)"
                )
        for spec, package, source, name, pinned in package_specs:
            for ver in sorted(set(spec.findall(row))):
                if ver != pinned:
                    errors.append(
                        f"{DOC_REL}: row '{component}' names {package}=={ver}, but "
                        f"{source} pins {name}={pinned!r}"
                    )
    return errors, notes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--repo-root",
        type=Path,
        help="default: $REPO_ROOT, else `git rev-parse --show-toplevel`",
    )
    args = ap.parse_args()
    root = args.repo_root
    if root is None:
        root = find_repo_root(strict=False)
    if root is None:
        ap.error("the following arguments are required: --repo-root")
    try:
        errors, notes = check(root.resolve())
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
        f"check_pins: PASS ({len(notes)} pins consistent across "
        + ", ".join(str(rel) for rel in SHARED_PINS)
        + f", {SCRIPT_REL}, and {DOC_REL})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
