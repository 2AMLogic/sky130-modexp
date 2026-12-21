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
subprocess with `--repo-root` pointing at the fixture -- exactly the entry
point `npm run lint` uses. Starting from the real files means the baseline
positive control is also a check of the committed repo.

Usage:
    python3 verification/test_check_pins.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
CHECKER = SCRIPT_DIR / "check_pins.py"
REPO_UTILS = SCRIPT_DIR / "_repo_utils.py"
KLT_PIN_REL = Path("scripts/klt-pin.sh")
COCOTB_PIN_REL = Path("scripts/cocotb-pin.sh")
SCRIPT_REL = Path("scripts/setup-env.sh")
DOC_REL = Path("docs/environment.md")
CI_REL = Path(".github/workflows/ci.yml")
FIXTURE_FILES = (KLT_PIN_REL, COCOTB_PIN_REL, SCRIPT_REL, DOC_REL, CI_REL)


def _pin(name: str, rel: Path = SCRIPT_REL) -> str:
    path = REPO_ROOT / rel
    if not path.is_file():
        raise RuntimeError(f"missing {rel}; self-test fixture cannot be built")
    text = path.read_text(encoding="utf-8")
    m = re.search(rf'^{name}="([^"]*)"', text, re.MULTILINE)
    if not m:
        raise RuntimeError(f"{rel} has no {name}=; self-test fixture cannot be built")
    return m.group(1)


KLT_VER = _pin("KLT_VERSION", KLT_PIN_REL)
FAKE_VER = "0.9.9"
COCOTB_VER = _pin("COCOTB_VERSION", COCOTB_PIN_REL)
# Mutation values derive from the active pin so a legitimate re-pin (pin file +
# docs table) can never make a negative fixture equal the current version.
COCOTB_OLDER = f"0.{COCOTB_VER}"
COCOTB_NEWER = f"99.{COCOTB_VER}"
# The shared CI cocotb install each job invokes; a job that swaps this call
# for a literal spec is the "second copy of the version" drift.
CI_COCOTB_INSTALL = "./scripts/install-cocotb.sh"
CIEL_REV = _pin("CIEL_SKY130_VERSION")
YW_VER = _pin("YOWASP_YOSYS_VERSION")
YW_SHA = _pin("YOWASP_YOSYS_WASM_SHA256")
FAKE_REV = "0123456789abcdef0123456789abcdef01234567"
FAKE_SHA = "f" * 64


def _table_span(doc: str) -> tuple[int, int]:
    start = doc.index("## Pinned versions")
    table = doc.index("\n|", start)
    end = doc.index("\n\n", table)
    return start, end


def _edit_table(doc: str, fn: Callable[[str], str]) -> str:
    s, e = _table_span(doc)
    return doc[:s] + fn(doc[s:e]) + doc[e:]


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


def _mut_script(fn: Callable[[str], str]) -> Mutation:
    def apply(root: Path) -> None:
        p = root / SCRIPT_REL
        p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

    return apply


def _mut_doc(fn: Callable[[str], str]) -> Mutation:
    def apply(root: Path) -> None:
        p = root / DOC_REL
        p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

    return apply


def _both(*muts: Mutation) -> Mutation:
    def apply(root: Path) -> None:
        for m in muts:
            m(root)

    return apply


def _append(s: str, text: str) -> str:
    """Append *text* on a fresh line (the file may end inside a comment, without a newline)."""
    return s if not text else (s if s.endswith("\n") or not s else s + "\n") + text


def _eof_commented(s: str) -> str:
    """Inline-commented pin assignment as the last line, no trailing newline."""
    return s.replace(f'KLT_VERSION="{KLT_VER}"', f'KLT_VERSION="{KLT_VER}" # shared release').rstrip("\n")


def _mut_file(rel: Path, fn: Callable[[str], str]) -> Mutation:
    def apply(root: Path) -> None:
        p = root / rel
        p.write_text(fn(p.read_text(encoding="utf-8")), encoding="utf-8")

    return apply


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
    ("baseline: committed files are consistent", lambda r: None, 0, None),
    (
        "KLT_VERSION bumped in klt-pin.sh only",
        _mut_file(KLT_PIN_REL, lambda s: _set_script(s, "KLT_VERSION", FAKE_VER)),
        1,
        "KLT_VERSION=",
    ),
    (
        "CIEL_SKY130_VERSION bumped in doc table only",
        _mut_doc(lambda d: _edit_table(d, lambda t: t.replace(CIEL_REV, FAKE_REV))),
        1,
        "CIEL_SKY130_VERSION=",
    ),
    (
        "klt install spec stale in the doc table row",
        _mut_doc(lambda d: _edit_row(d, "| `klayout-tools` (`klt`) |", lambda ln: ln.replace(f"klayout-tools=={KLT_VER}", "klayout-tools==0.7.0"))),
        1,
        "klayout-tools==0.7.0",
    ),
    (
        "KLT_VERSION removed from klt-pin.sh",
        _mut_file(KLT_PIN_REL, lambda s: re.sub(r'^KLT_VERSION="[^"]*"[^\n]*(?:\n|\Z)', "", s, flags=re.MULTILINE)),
        1,
        "required pin KLT_VERSION",
    ),
    (
        "KLT_VERSION removed from klt-pin.sh (assignment carries an inline comment)",
        _mut_file(KLT_PIN_REL, lambda s: re.sub(r'^KLT_VERSION="[^"]*"[^\n]*(?:\n|\Z)', "", s.replace(f'KLT_VERSION="{KLT_VER}"', f'KLT_VERSION="{KLT_VER}" # shared release'), flags=re.MULTILINE)),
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
        "klt-pin.sh declares KLT_VERSION twice",
        _mut_file(KLT_PIN_REL, lambda s: _append(s, f'KLT_VERSION="{FAKE_VER}"\n')),
        2,
        "duplicate",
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
        "positive: inline comment after the closing quote is accepted",
        _mut_file(KLT_PIN_REL, lambda s: s.replace(f'KLT_VERSION="{KLT_VER}"', f'KLT_VERSION="{KLT_VER}" # shared release')),
        0,
        None,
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
        "KLT_VERSION removed from klt-pin.sh (inline comment, no trailing newline)",
        _mut_file(KLT_PIN_REL, lambda s: re.sub(r'^KLT_VERSION="[^"]*"[^\n]*(?:\n|\Z)', "", _eof_commented(s), flags=re.MULTILINE)),
        1,
        "required pin KLT_VERSION",
    ),
    (
        "klt-pin.sh declares KLT_VERSION twice (first ends inside a comment at EOF)",
        _mut_file(KLT_PIN_REL, lambda s: _append(_eof_commented(s), f'KLT_VERSION="{FAKE_VER}"\n')),
        2,
        "duplicate",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block (single-quoted)",
        _mut_script(lambda s: s.replace('CIEL_VERSION="', f"KLT_VERSION='{KLT_VER}'\nCIEL_VERSION=\"", 1)),
        1,
        "KLT_VERSION must be declared only",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block (unquoted)",
        _mut_script(lambda s: s.replace('CIEL_VERSION="', f'KLT_VERSION={KLT_VER}\nCIEL_VERSION="', 1)),
        1,
        "KLT_VERSION must be declared only",
    ),
    (
        "KLT_VERSION duplicated in setup-env.sh pin block",
        _mut_script(lambda s: s.replace('CIEL_VERSION="', f'KLT_VERSION="{KLT_VER}"\nCIEL_VERSION="', 1)),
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
        _mut_doc(lambda d: _edit_row(d, "| `cocotb` |", lambda ln: ln.replace(f"cocotb=={COCOTB_VER}", f"cocotb=={COCOTB_OLDER}"))),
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
        _mut_file(COCOTB_PIN_REL, lambda s: re.sub(r'^COCOTB_VERSION="[^"]*"[^\n]*(?:\n|\Z)', "", s, flags=re.MULTILINE)),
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
        _mut_script(lambda s: s.replace('CIEL_VERSION="', f'COCOTB_VERSION="{COCOTB_VER}"\nCIEL_VERSION="', 1)),
        1,
        "COCOTB_VERSION must be declared only",
    ),
    (
        "positive: consistent re-pin of cocotb updates only cocotb-pin.sh and docs/environment.md",
        _both(
            _mut_file(COCOTB_PIN_REL, lambda s: _set_script(s, "COCOTB_VERSION", COCOTB_NEWER)),
            _mut_doc(lambda d: _edit_row(d, "| `cocotb` |", lambda ln: ln.replace(COCOTB_VER, COCOTB_NEWER))),
        ),
        0,
        None,
    ),
    (
        "positive: pre-release-shaped cocotb pin passes (cocotb is not release-gated)",
        _both(
            _mut_file(COCOTB_PIN_REL, lambda s: _set_script(s, "COCOTB_VERSION", "2.2.0.dev4")),
            _mut_doc(lambda d: _edit_row(d, "| `cocotb` |", lambda ln: ln.replace(f"cocotb=={COCOTB_VER}", "cocotb==2.2.0.dev4"))),
        ),
        0,
        None,
    ),
    (
        "positive: ci.yml prose naming an old cocotb without '==' is not matched",
        _mut_file(CI_REL, lambda s: s + f"\n# cocotb {COCOTB_OLDER} was the previous pin; the spec floor cocotb>={COCOTB_VER},<2.2 is a doc concern\n"),
        0,
        None,
    ),
    (
        "positive: a TOOL_VERSIONS-shaped stub naming cocotb without '==' is not scanned",
        _mint_stub,
        0,
        None,
    ),
    (
        "positive: consistent re-pin of klt updates only klt-pin.sh and docs/environment.md",
        _both(
            _mut_file(KLT_PIN_REL, lambda s: _set_script(s, "KLT_VERSION", FAKE_VER)),
            _mut_doc(lambda d: _edit_table(d, lambda t: t.replace(KLT_VER, FAKE_VER))),
        ),
        0,
        None,
    ),
    (
        "YOWASP_YOSYS_VERSION bumped in script only",
        _mut_script(lambda s: _set_script(s, "YOWASP_YOSYS_VERSION", "0.69.0.0.post1")),
        1,
        "YOWASP_YOSYS_VERSION=",
    ),
    (
        "yowasp-yosys spec stale in one table cell only",
        _mut_doc(
            lambda d: _edit_table(
                d,
                lambda t: t.replace(f'pip install "yowasp-yosys=={YW_VER}"', 'pip install "yowasp-yosys==0.67.0.0.post9"'),
            )
        ),
        1,
        "yowasp-yosys==0.67.0.0.post9",
    ),
    (
        "YOWASP_YOSYS_WASM_SHA256 changed in script only",
        _mut_script(lambda s: _set_script(s, "YOWASP_YOSYS_WASM_SHA256", FAKE_SHA)),
        1,
        "YOWASP_YOSYS_WASM_SHA256=",
    ),
    (
        "YOWASP_YOSYS_WASM_SHA256 changed in doc only",
        _mut_doc(lambda d: _edit_table(d, lambda t: t.replace(YW_SHA, FAKE_SHA))),
        1,
        "stale or unsynced pin",
    ),
    (
        "script value is a prefix of the doc value (token boundary)",
        _mut_script(lambda s: _set_script(s, "YOWASP_YOSYS_VERSION", YW_VER[:-1])),
        1,
        "YOWASP_YOSYS_VERSION=",
    ),
    (
        "required pin removed from the script's pin block",
        _mut_script(lambda s: re.sub(r'^CIEL_VERSION="[^"]*"\n', "", s, flags=re.MULTILINE)),
        1,
        "required pin CIEL_VERSION",
    ),
    (
        "pin block marker missing from script",
        _mut_script(lambda s: s.replace("# --- pinned versions", "# --- versions")),
        2,
        "pinned versions",
    ),
    (
        "'## Pinned versions' section missing from doc",
        _mut_doc(lambda d: d.replace("## Pinned versions", "## Versions")),
        2,
        "Pinned versions",
    ),
    (
        "positive: consistent re-pin of every hash pin passes",
        _both(
            _mut_script(lambda s: _set_script(s, "YOWASP_YOSYS_WASM_SHA256", FAKE_SHA)),
            _mut_doc(lambda d: _edit_table(d, lambda t: t.replace(YW_SHA, FAKE_SHA))),
        ),
        0,
        None,
    ),
    (
        "positive: externally pinned row (T1 tier checklist) is exempt from the reverse check",
        _mut_doc(
            lambda d: _edit_row(
                d, "| T1 tier checklist", lambda ln: re.sub(r"[0-9a-f]{40}", "a" * 40, ln)
            )
        ),
        0,
        None,
    ),
    (
        "positive: rationale prose naming an old pin is out of scope",
        _mut_doc(lambda d: d.replace("**Pin rationale", f"Old pin `{'b' * 40}`.\n\n**Pin rationale", 1)),
        0,
        None,
    ),
    (
        "positive: frozen artifact restating a pin may diverge after a re-pin",
        _both(
            _frozen_artifact,
            _mut_script(lambda s: _set_script(s, "YOWASP_YOSYS_WASM_SHA256", FAKE_SHA)),
            _mut_doc(lambda d: _edit_table(d, lambda t: t.replace(YW_SHA, FAKE_SHA))),
        ),
        0,
        None,
    ),
]


def run_case(mutation: Mutation) -> tuple[int, str]:
    with tempfile.TemporaryDirectory(prefix="check-pins-selftest-") as tmp:
        root = Path(tmp)
        for rel in FIXTURE_FILES:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / rel, root / rel)
        mutation(root)
        res = subprocess.run(
            [sys.executable, str(CHECKER), "--repo-root", str(root)],
            capture_output=True,
            text=True,
        )
        return res.returncode, res.stdout + res.stderr


def run_nested_copy_case() -> tuple[bool, str]:
    """The checker copied one directory deeper (a vendored `common/` copy),
    run with no `--repo-root`, must check the enclosing git repo; and
    `$REPO_ROOT` must override that.

    `_repo_utils.py` is copied beside it because that is where the checker's
    repo-root resolution now lives (issue #329) -- the vendoring contract is
    "the pair travels together". The resolver's own branches are covered
    directly, once, in `test_repo_utils.py`; what this case adds is that
    `check_pins.py` wires its `--repo-root` default to it, end to end."""
    with tempfile.TemporaryDirectory(prefix="check-pins-selftest-") as tmp:
        root = Path(tmp)
        for rel in FIXTURE_FILES:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO_ROOT / rel, root / rel)
        (root / "common").mkdir()
        nested = root / "common" / "check_pins.py"
        shutil.copyfile(CHECKER, nested)
        shutil.copyfile(REPO_UTILS, root / "common" / "_repo_utils.py")
        subprocess.run(["git", "init", "--quiet", str(root)], check=True)
        env = {k: v for k, v in os.environ.items() if k != "REPO_ROOT"}
        res = subprocess.run([sys.executable, str(nested)], capture_output=True, text=True, env=env, cwd=tmp)
        out = res.stdout + res.stderr
        if res.returncode != 0 or "PASS" not in out:
            return False, f"nested copy did not check the enclosing repo (exit {res.returncode}): {out.strip()}"
        # Override beats git: an empty root has no setup-env.sh -> exit 2.
        empty = root / "empty"
        empty.mkdir()
        env["REPO_ROOT"] = str(empty)
        res = subprocess.run([sys.executable, str(nested)], capture_output=True, text=True, env=env, cwd=tmp)
        if res.returncode != 2:
            return False, f"REPO_ROOT override ignored (exit {res.returncode}, want 2)"
    return True, ""


def main() -> int:
    failures = 0
    for name, mutation, want_rc, want_text in CASES:
        rc, out = run_case(mutation)
        ok = rc == want_rc and (want_text is None or want_text in out)
        print(f"{'PASS' if ok else 'FAIL'}: {name} (exit {rc}, want {want_rc})")
        if not ok:
            failures += 1
            print("  checker output:\n    " + out.strip().replace("\n", "\n    "))
    ok, why = run_nested_copy_case()
    print(f"{'PASS' if ok else 'FAIL'}: nested copy resolves the repo root via git; REPO_ROOT overrides")
    if not ok:
        failures += 1
        print("  " + why)
    total = len(CASES) + 1
    print(f"test_check_pins: {total - failures}/{total} cases behave as specified")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
