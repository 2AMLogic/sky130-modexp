#!/usr/bin/env python3
"""Self-test for `verification/check_pins.py`.

A checker that silently stops catching a violation is worse than no checker
(`verification/test_check_records.py`'s own words), so each drift class
`check_pins.py` claims to catch gets an executable negative case here, plus
positive controls that a consistent re-pin passes and that the deliberately
out-of-scope copies (frozen artifacts, rationale prose, externally pinned
rows) do not trip it.

Method: copy the *real* `scripts/klt-pin.sh`, `scripts/cocotb-pin.sh`,
`scripts/setup-env.sh`, `docs/environment.md`, and `.github/workflows/ci.yml`
into a temp fixture root, apply one mutation, and run the real checker as a
subprocess with `--repo-root` pointing at the fixture, so the checker reads
only the fixture (`npm run lint` passes no `--repo-root` and uses the default
root). The positive check of unchanged pins is the nested-copy run: the
checker, copied into a fixture that is its own git repo and run with no
`--repo-root`, must PASS on the unmutated copies of the committed files.

Usage:
    python3 verification/test_check_pins.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable, Iterator, Mapping

from check_pins import (
    CI_REL,
    COCOTB_PIN_REL,
    DOC_REL,
    KLT_PIN_REL,
    SCRIPT_REL,
    parse_pin_block,
    parse_pin_file,
)

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
CHECKER = SCRIPT_DIR / "check_pins.py"
REPO_UTILS = SCRIPT_DIR / "_repo_utils.py"
FIXTURE_FILES = (KLT_PIN_REL, COCOTB_PIN_REL, SCRIPT_REL, DOC_REL, CI_REL)


def _source(rel: Path) -> Path:
    path = REPO_ROOT / rel
    if not path.is_file():
        raise RuntimeError(f"missing {rel}; self-test fixture cannot be built")
    return path


# Read once: the mutation values below and every fixture root in this run come
# from the same bytes.
INPUTS = {rel: _source(rel).read_bytes() for rel in FIXTURE_FILES}


def _pin(name: str, rel: Path) -> str:
    """Read one assignment from a standalone version file."""
    # Decoded from bytes, so the parser still sees (and rejects) carriage returns.
    value = parse_pin_file(INPUTS[rel].decode("utf-8"), rel, name)
    if value is None:
        raise RuntimeError(f"{rel} has no {name}=; self-test fixture cannot be built")
    return value


KLT_VER = _pin("KLT_VERSION", KLT_PIN_REL)
COCOTB_VER = _pin("COCOTB_VERSION", COCOTB_PIN_REL)
# Mutation values derive from the active pin so a legitimate re-pin (pin file +
# docs table) can never make a negative fixture equal the current version.
KLT_OLDER = f"0.{KLT_VER}"
KLT_NEWER = f"99.{KLT_VER}"
COCOTB_OLDER = f"0.{COCOTB_VER}"
COCOTB_NEWER = f"99.{COCOTB_VER}"
# A development release that differs from the active pin, so re-pinning to it
# is always a real edit.
COCOTB_DEV = "2.2.0.dev4" if COCOTB_VER != "2.2.0.dev4" else "2.2.0.dev5"
# The shared CI cocotb install each job invokes; a job that swaps this call
# for a literal spec is the "second copy of the version" drift.
CI_COCOTB_INSTALL = "./scripts/install-cocotb.sh"
SETUP_PINS = parse_pin_block(INPUTS[SCRIPT_REL].decode("utf-8"))


def _setup_pin(name: str) -> str:
    if name not in SETUP_PINS:
        raise RuntimeError(f"{SCRIPT_REL} has no {name}=; self-test fixture cannot be built")
    return SETUP_PINS[name]


CIEL_REV = _setup_pin("CIEL_SKY130_VERSION")
YW_VER = _setup_pin("YOWASP_YOSYS_VERSION")
YW_SHA = _setup_pin("YOWASP_YOSYS_WASM_SHA256")
# Never equal to the active pin, so editing one doc cell to it is never a no-op.
YW_OTHER_SPEC = f"yowasp-yosys==99.{YW_VER}"
FAKE_REV = "0123456789abcdef0123456789abcdef01234567"
FAKE_SHA = "f" * 64


def _edit_table(doc: str, fn: Callable[[str], str]) -> str:
    start = doc.index("## Pinned versions")
    table = doc.index("\n|", start)
    end = doc.index("\n\n", table)
    return doc[:start] + fn(doc[start:end]) + doc[end:]


def _edit_row(doc: str, row_prefix: str, fn: Callable[[str], str]) -> str:
    def per_table(table: str) -> str:
        out = []
        for ln in table.split("\n"):
            out.append(fn(ln) if ln.startswith(row_prefix) else ln)
        return "\n".join(out)

    return _edit_table(doc, per_table)


def _set_script(script: str, name: str, value: str) -> str:
    return re.sub(rf'^{name}="[^"]*"', f'{name}="{value}"', script, count=1, flags=re.MULTILINE)


Mutation = Callable[[Path], None]


def _mut_file(rel: Path, fn: Callable[[str], str]) -> Mutation:
    def apply(root: Path) -> None:
        p = root / rel
        p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

    return apply


def _remove_assignment(rel: Path, name: str) -> Mutation:
    """Remove *name*'s whole assignment line: any trailing comment, and its newline or EOF."""
    return _mut_file(rel, lambda s: re.sub(rf'^{name}="[^"]*"[^\n]*(?:\n|\Z)', "", s, flags=re.MULTILINE))


def _both(*muts: Mutation) -> Mutation:
    def apply(root: Path) -> None:
        for m in muts:
            m(root)

    return apply


def _before_ciel_pin(assignment: str) -> Mutation:
    """Insert *assignment* on its own line ahead of setup-env.sh's first CIEL_VERSION pin."""
    anchor = 'CIEL_VERSION="'
    return _mut_file(SCRIPT_REL, lambda s: s.replace(anchor, f"{assignment}\n{anchor}", 1))


def _append(s: str, text: str) -> str:
    """Append nonempty line *text* on a fresh line (the file may end inside a comment, without a newline)."""
    if s and not s.endswith("\n"):
        s += "\n"
    return s + text


def _inline_commented(s: str) -> str:
    """Add an inline comment to the KLT_VERSION pin assignment."""
    return s.replace(f'KLT_VERSION="{KLT_VER}"', f'KLT_VERSION="{KLT_VER}" # shared release')


def _frozen_artifact(root: Path) -> None:
    art = root / "verification/records/x/artifacts/20260101-000000-abc1234"
    art.mkdir(parents=True)
    (art / "rerun-pinned-synthesis.sh").write_text(
        f'EXPECTED_WASM_SHA256="{YW_SHA}"\nYOWASP_YOSYS_VERSION="{YW_VER}"\n',
        encoding="utf-8",
    )


def _mint_stub(root: Path) -> None:
    """A `TOOL_VERSIONS`-shaped stub dict (as in `test_cross_check_mint.py`)
    naming an old cocotb without an `==` spec: the checker must not scan it."""
    stub = root / "verification/test_cross_check_mint.py"
    stub.parent.mkdir(parents=True, exist_ok=True)
    stub.write_text(
        'TOOL_VERSIONS = {"klt": "0.0-stub", "cocotb": "2.0.1", "iverilog": "stub"}\n',
        encoding="utf-8",
    )


# (name, mutation, expected exit code, substring expected in output or None)
CASES: list[tuple[str, Mutation, int, str | None]] = [
    (
        "KLT_VERSION bumped in klt-pin.sh only",
        _mut_file(KLT_PIN_REL, lambda s: _set_script(s, "KLT_VERSION", KLT_NEWER)),
        1,
        "KLT_VERSION=",
    ),
    (
        "CIEL_SKY130_VERSION bumped in doc table only",
        _mut_file(DOC_REL, lambda d: _edit_table(d, lambda t: t.replace(CIEL_REV, FAKE_REV))),
        1,
        "CIEL_SKY130_VERSION=",
    ),
    (
        "klt install spec stale in the doc table row",
        _mut_file(DOC_REL, lambda d: _edit_row(d, "| `klayout-tools` (`klt`) |", lambda ln: ln.replace(f"klayout-tools=={KLT_VER}", f"klayout-tools=={KLT_OLDER}"))),
        1,
        f"klayout-tools=={KLT_OLDER}",
    ),
    (
        "KLT_VERSION removed from klt-pin.sh",
        _remove_assignment(KLT_PIN_REL, "KLT_VERSION"),
        1,
        "required pin KLT_VERSION",
    ),
    (
        "klt-pin.sh pins a dev build instead of a PyPI release",
        _mut_file(KLT_PIN_REL, lambda s: _set_script(s, "KLT_VERSION", f"{KLT_VER}.dev1+g1234567")),
        1,
        "PyPI release",
    ),
    (
        "klt-pin.sh pins a git SHA instead of a PyPI release",
        _mut_file(KLT_PIN_REL, lambda s: _set_script(s, "KLT_VERSION", FAKE_REV)),
        1,
        "PyPI release",
    ),
    (
        "klt-pin.sh contains executable side effects",
        _mut_file(KLT_PIN_REL, lambda s: _append(s, "echo side-effect\n")),
        2,
        "side-effect-free",
    ),
    (
        "klt-pin.sh trailing comment glued to the closing quote",
        _mut_file(KLT_PIN_REL, lambda s: s.replace(f'KLT_VERSION="{KLT_VER}"', f'KLT_VERSION="{KLT_VER}"#release')),
        2,
        "non-canonical",
    ),
    (
        "klt-pin.sh uses CRLF line endings",
        lambda root: (root / KLT_PIN_REL).write_bytes(
            (root / KLT_PIN_REL).read_bytes().replace(b"\n", b"\r\n")
        ),
        2,
        "carriage return",
    ),
    (
        "klt-pin.sh assignment is indented",
        _mut_file(KLT_PIN_REL, lambda s: s.replace(f'KLT_VERSION="{KLT_VER}"', f'  KLT_VERSION="{KLT_VER}"')),
        2,
        "non-canonical",
    ),
    (
        "klt-pin.sh is missing",
        lambda root: (root / KLT_PIN_REL).unlink(),
        2,
        "scripts/klt-pin.sh",
    ),
    (
        "klt-pin.sh declares KLT_VERSION twice (first ends inside a comment at EOF)",
        _mut_file(KLT_PIN_REL, lambda s: _append(_inline_commented(s).rstrip("\n"), f'KLT_VERSION="{KLT_NEWER}"\n')),
        2,
        "duplicate",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block (single-quoted)",
        _before_ciel_pin(f"KLT_VERSION='{KLT_VER}'"),
        1,
        "KLT_VERSION must be declared only",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block (unquoted)",
        _before_ciel_pin(f'KLT_VERSION={KLT_VER}'),
        1,
        "KLT_VERSION must be declared only",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block",
        _before_ciel_pin(f'KLT_VERSION="{KLT_VER}"'),
        1,
        "scripts/klt-pin.sh",
    ),
    (
        "ci.yml reverts to a git-SHA klt install",
        _mut_file(CI_REL, lambda s: s + f'\n      - run: pip install "klayout-tools @ git+https://example.invalid/klt@{FAKE_REV}"\n'),
        1,
        "git install found",
    ),
    (
        "ci.yml cocotb install hard-codes a version in one of the two jobs (in sync today, a second copy tomorrow)",
        _mut_file(CI_REL, lambda s: s.replace(CI_COCOTB_INSTALL, f'python3 -m pip install "cocotb=={COCOTB_VER}"', 1)),
        1,
        f"{CI_REL}: cocotb=={COCOTB_VER} install hard-codes",
    ),
    (
        "ci.yml cocotb install hard-codes a stale version in one of the two jobs",
        _mut_file(CI_REL, lambda s: s.replace(CI_COCOTB_INSTALL, f'python3 -m pip install "cocotb=={COCOTB_OLDER}"', 1)),
        1,
        f"cocotb=={COCOTB_OLDER} install hard-codes",
    ),
    (
        "cocotb spec stale in the doc table row",
        _mut_file(DOC_REL, lambda d: _edit_row(d, "| `cocotb` |", lambda ln: ln.replace(f"cocotb=={COCOTB_VER}", f"cocotb=={COCOTB_OLDER}"))),
        1,
        f"cocotb=={COCOTB_OLDER}",
    ),
    (
        "COCOTB_VERSION bumped in cocotb-pin.sh only",
        _mut_file(COCOTB_PIN_REL, lambda s: _set_script(s, "COCOTB_VERSION", COCOTB_NEWER)),
        1,
        "COCOTB_VERSION=",
    ),
    (
        "COCOTB_VERSION removed from cocotb-pin.sh",
        _remove_assignment(COCOTB_PIN_REL, "COCOTB_VERSION"),
        1,
        "required pin COCOTB_VERSION",
    ),
    (
        "cocotb-pin.sh pins an empty version",
        _mut_file(COCOTB_PIN_REL, lambda s: _set_script(s, "COCOTB_VERSION", "")),
        1,
        "COCOTB_VERSION is empty",
    ),
    (
        "cocotb-pin.sh is missing",
        lambda root: (root / COCOTB_PIN_REL).unlink(),
        2,
        "scripts/cocotb-pin.sh",
    ),
    (
        "cocotb-pin.sh contains executable side effects",
        _mut_file(COCOTB_PIN_REL, lambda s: _append(s, "echo side-effect\n")),
        2,
        "side-effect-free",
    ),
    (
        "cocotb-pin.sh declares COCOTB_VERSION twice",
        _mut_file(COCOTB_PIN_REL, lambda s: _append(s, f'COCOTB_VERSION="{COCOTB_NEWER}"\n')),
        2,
        "duplicate",
    ),
    (
        "COCOTB_VERSION duplicated in setup-env.sh pin block",
        _before_ciel_pin(f'COCOTB_VERSION="{COCOTB_VER}"'),
        1,
        "COCOTB_VERSION must be declared only",
    ),
    (
        "positive: consistent re-pin of cocotb to a development release updates only cocotb-pin.sh and docs/environment.md",
        _both(
            _mut_file(COCOTB_PIN_REL, lambda s: _set_script(s, "COCOTB_VERSION", COCOTB_DEV)),
            _mut_file(DOC_REL, lambda d: _edit_row(d, "| `cocotb` |", lambda ln: ln.replace(COCOTB_VER, COCOTB_DEV))),
        ),
        0,
        f"ok: COCOTB_VERSION = {COCOTB_DEV}",
    ),
    (
        "positive: old cocotb named without '==' in ci.yml prose and in a TOOL_VERSIONS-shaped stub is not flagged",
        _both(
            _mut_file(CI_REL, lambda s: s + f"\n# cocotb {COCOTB_OLDER} was the previous pin; the spec floor cocotb>={COCOTB_VER},<2.2 is a doc concern\n"),
            _mint_stub,
        ),
        0,
        None,
    ),
    (
        "positive: consistent re-pin of klt (with an inline comment) updates only klt-pin.sh and docs/environment.md",
        _both(
            _mut_file(KLT_PIN_REL, lambda s: _set_script(_inline_commented(s), "KLT_VERSION", KLT_NEWER)),
            _mut_file(DOC_REL, lambda d: _edit_table(d, lambda t: t.replace(KLT_VER, KLT_NEWER))),
        ),
        0,
        f"ok: KLT_VERSION = {KLT_NEWER}",
    ),
    (
        "yowasp-yosys spec stale in one table cell only",
        _mut_file(
            DOC_REL,
            lambda d: _edit_table(
                d,
                lambda t: t.replace(f'pip install "yowasp-yosys=={YW_VER}"', f'pip install "{YW_OTHER_SPEC}"'),
            )
        ),
        1,
        f"names {YW_OTHER_SPEC}, but",
    ),
    (
        "YOWASP_YOSYS_WASM_SHA256 changed in script only",
        _mut_file(SCRIPT_REL, lambda s: _set_script(s, "YOWASP_YOSYS_WASM_SHA256", FAKE_SHA)),
        1,
        "YOWASP_YOSYS_WASM_SHA256=",
    ),
    (
        "YOWASP_YOSYS_WASM_SHA256 changed in doc only",
        _mut_file(DOC_REL, lambda d: _edit_table(d, lambda t: t.replace(YW_SHA, FAKE_SHA))),
        1,
        "stale or unsynced pin",
    ),
    (
        "script value is a prefix of the doc value (token boundary)",
        _mut_file(SCRIPT_REL, lambda s: _set_script(s, "YOWASP_YOSYS_VERSION", YW_VER[:-1])),
        1,
        f"YOWASP_YOSYS_VERSION={YW_VER[:-1]!r} (from {SCRIPT_REL}) does not appear",
    ),
    (
        "required pin removed from the script's pin block",
        _remove_assignment(SCRIPT_REL, "CIEL_VERSION"),
        1,
        "required pin CIEL_VERSION",
    ),
    (
        "pin block marker missing from script",
        _mut_file(SCRIPT_REL, lambda s: s.replace("# --- pinned versions", "# --- versions")),
        2,
        "pinned versions",
    ),
    (
        "'## Pinned versions' section missing from doc",
        _mut_file(DOC_REL, lambda d: d.replace("## Pinned versions", "## Versions")),
        2,
        "Pinned versions",
    ),
    (
        "positive: externally pinned row (T1 tier checklist) and rationale prose are exempt from the reverse check",
        _mut_file(
            DOC_REL,
            lambda d: _edit_row(
                d, "| T1 tier checklist", lambda ln: re.sub(r"[0-9a-f]{64}", "a" * 64, ln)
            ).replace("**Pin rationale", f"Old pin `{'b' * 40}`.\n\n**Pin rationale", 1),
        ),
        0,
        None,
    ),
    (
        "positive: frozen artifact restating a pin may diverge after a re-pin",
        _both(
            _frozen_artifact,
            _mut_file(SCRIPT_REL, lambda s: _set_script(s, "YOWASP_YOSYS_WASM_SHA256", FAKE_SHA)),
            _mut_file(DOC_REL, lambda d: _edit_table(d, lambda t: t.replace(YW_SHA, FAKE_SHA))),
        ),
        0,
        None,
    ),
]


@contextlib.contextmanager
def _fixture_root(inputs: Mapping[Path, bytes]) -> Iterator[Path]:
    """A fresh temp root holding *inputs* (relative path -> raw bytes), removed on exit."""
    with tempfile.TemporaryDirectory(prefix="check-pins-selftest-") as tmp:
        root = Path(tmp)
        for rel, data in inputs.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_bytes(data)
        yield root


def _run_checker(
    script: Path, *args: str, cwd: Path | None = None, env: dict[str, str] | None = None
) -> tuple[int, str]:
    """Run a checker script in a fresh interpreter; return (rc, stdout + stderr)."""
    res = subprocess.run(
        [sys.executable, str(script), *args],
        capture_output=True,
        text=True,
        cwd=cwd,
        env=env,
    )
    return res.returncode, res.stdout + res.stderr


def run_case(mutation: Mutation, inputs: Mapping[Path, bytes]) -> tuple[int, str]:
    with _fixture_root(inputs) as root:
        mutation(root)
        return _run_checker(CHECKER, "--repo-root", str(root))


def run_nested_copy_case(inputs: Mapping[Path, bytes]) -> tuple[bool, str]:
    """The checker copied one directory deeper (a vendored `common/` copy),
    run with no `--repo-root`, must check the enclosing git repo; and
    `$REPO_ROOT` must override that.

    `_repo_utils.py` is copied beside it because that is where the checker's
    repo-root resolution now lives (issue #329) -- the vendoring contract is
    "the pair travels together". The resolver's own branches are covered
    directly, once, in `test_repo_utils.py`; what this case adds is that
    `check_pins.py` wires its `--repo-root` default to it, end to end."""
    with _fixture_root(inputs) as root:
        (root / "common").mkdir()
        nested = root / "common" / "check_pins.py"
        shutil.copyfile(CHECKER, nested)
        shutil.copyfile(REPO_UTILS, root / "common" / "_repo_utils.py")
        subprocess.run(["git", "init", "--quiet", str(root)], check=True)
        env = {k: v for k, v in os.environ.items() if k != "REPO_ROOT"}
        rc, out = _run_checker(nested, cwd=root, env=env)
        if rc != 0 or "PASS" not in out:
            return False, f"nested copy did not check the enclosing repo (exit {rc}): {out.strip()}"
        # Override beats git: an empty root has no setup-env.sh -> exit 2.
        empty = root / "empty"
        empty.mkdir()
        env["REPO_ROOT"] = str(empty)
        rc, _ = _run_checker(nested, cwd=root, env=env)
        if rc != 2:
            return False, f"REPO_ROOT override ignored (exit {rc}, want 2)"
    return True, ""


def main() -> int:
    failures = 0
    for name, mutation, want_rc, want_text in CASES:
        rc, out = run_case(mutation, INPUTS)
        ok = rc == want_rc and (want_text is None or want_text in out)
        print(f"{'PASS' if ok else 'FAIL'}: {name} (exit {rc}, want {want_rc})")
        if not ok:
            failures += 1
            print("  checker output:\n    " + out.strip().replace("\n", "\n    "))
    ok, why = run_nested_copy_case(INPUTS)
    print(f"{'PASS' if ok else 'FAIL'}: nested copy resolves the repo root via git; REPO_ROOT overrides")
    if not ok:
        failures += 1
        print("  " + why)
    total = len(CASES) + 1
    print(f"test_check_pins: {total - failures}/{total} cases behave as specified")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
