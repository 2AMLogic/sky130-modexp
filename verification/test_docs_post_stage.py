#!/usr/bin/env python3
"""Self-test for `.loom/docs-post-stage.sh`, the Guide docs tick's post-stage
hook (issue #740).

Why the hook exists: Loom's Guide docs-maintenance tick stages `README.md`
whenever it detects architectural changes, and `README.md` is one of the five
paths T1 item 10 attests by content hash
(`verification/signoff/inventory-item10.json`). Nothing on that path
re-attested item 10, so every such PR failed CI's `Re-attest T1 item 10`
step on the stale committed envelope while the hygiene checks themselves
still passed. The hook is the tick's one arbitration surface for exactly
this (`.loom/roles/guide-documents.md`, "Post-stage hook"): Loom runs it in
the docs worktree after the tick has staged its fixed set, and stages the
worktree-relative paths it prints into the same PR.

The hook's contract, each part held to here:

- the trigger is read from the index's inventory, never mirrored in the
  hook: a staged path in item 10's `hygiene` list re-attests, anything else does
  nothing -- exit 0, no output, no `klt` launched;
- stdout carries only the paths to stage; `klt`'s own report goes to stderr;
- `klt` runs at `KLT_VERSION` (`scripts/klt-pin.sh`), never the host's:
  `$KLT` when it is set, refused unless `--version` answers the pin, else the
  pinned release through `uvx --from`;
- a failing attestation exits non-zero and prints no path, so the tick opens
  no PR it could not make green;
- `klt` attests worktree bytes while the PR commits the index: once the
  trigger fires, the inventory or any inventoried path that differs from the
  index is refused first.

Method: lay out a throwaway checkout -- the real hook, the real
`scripts/pin-env.sh`, `scripts/klt-pin.sh` and `inventory-item10.json`, a
stand-in for every path the inventory attests, and a placeholder envelope --
as a git repository with one commit. That seed is built once, as are one
directory of symlinks to the allowlisted host commands (`TOOLS`) and one of
stub `klt` and `uvx`; every case copies the seed, `.git` included, and runs
the real hook in its own copy as a child with a fixture-only environment: a
`$PATH` of the tool directory, preceded by the stub directory except in the
no-`uvx` case, so no host `klt` or `uvx` can be reached. The stub `klt` answers
`--version` and the one `signoff --attest` argv and hard-errors on anything
else; like the pinned klt it prints its report to stdout and writes the
envelope only on a pass (exit 3 on a failing check). The expected release is
the one `check_pins.parse_pin_file` reads from `scripts/klt-pin.sh`, the
parser pin lint uses, so a pin lint would reject (a duplicate assignment, a
carriage return, a non-canonical line) fails this self-test's setup rather
than handing the stub a release the hook would not run. Each case stages a
mutation and asserts the exit status, stdout, stderr, what the stubs were
asked and what became of the envelope:

1. nothing staged -> exit 0, nothing printed, no `klt`;
2. `WORK_LOG.md` staged (the tick's usual change) -> the same;
3. `README.md` staged -> exit 0, stdout exactly the envelope path; the stub
   answered `--version`, then got the one re-attestation argv, run from the
   checkout root, and its report landed on stderr;
4. the attestation fails (klt exits 3) -> exit 3, no path printed, the
   committed envelope untouched;
5. another inventoried path staged -> covered by case 13;
6. `README.md` beside `WORK_LOG.md` -> one attestation, one printed path;
7. a staged `README.md` with a further unstaged edit -> exit 1 before any
   `klt`, naming the path;
8. `$KLT` at another release -> exit 1 before any attestation, naming both
   releases;
9. no `$KLT` and a writable `$HOME` -> `uvx --from
   klayout-tools==<KLT_VERSION> klt signoff ...`, an ambient `KLT_VERSION`
   does not pick the release, the default cache is kept and the tool directory
   is still scratch;
10. no `$KLT` and no `uvx` on `$PATH` -> exit 1, naming `uvx`, no
    attestation;
11. an unreadable inventory staged beside `README.md` -> exit 1, no
    attestation;
12. no `$KLT` and a read-only `$HOME` -> the stub `uvx`, which like the real
    one needs a writable tool directory and cache, gets scratch ones under
    `$TMPDIR`, removed on exit;
13. another inventoried path staged, no `$KLT`, `UV_TOOL_DIR` and
    `UV_CACHE_DIR` set -> re-attested through `uvx` (the trigger is the
    inventory's, not a `README.md` constant), both directories left as given;
14. a staged `README.md` with a second inventoried path edited, deleted or
    untracked but not staged -> exit 1 before any `klt`, naming that path;
15. a staged `README.md` with a worktree-only inventory change (a blank line
    appended, `README.md` dropped from `hygiene`, or unparsable) -> exit 1
    before any `klt`, naming the inventory;
16. `UV_TOOL_DIR` set, `UV_CACHE_DIR` unset, a writable default cache and a
    missing `$TMPDIR` -> attests: no scratch directory is needed.

Usage: python3 verification/test_docs_post_stage.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import traceback
from pathlib import Path

from _check import check, failures
from check_pins import KLT_PIN_REL, parse_pin_file

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
HOOK_REL = Path(".loom/docs-post-stage.sh")
INVENTORY_REL = Path("verification/signoff/inventory-item10.json")
ENVELOPE_REL = Path("verification/signoff/evidence/item-10-repo-hygiene.json")
# Copied byte-for-byte, mode included, into every fixture checkout.
FIXTURE_FILES = (HOOK_REL, Path("scripts/pin-env.sh"), KLT_PIN_REL, INVENTORY_REL)
# The only host tools the hook may reach: its `$PATH` holds symlinks to these.
TOOLS = ("bash", "env", "git", "python3", "dirname", "mkdir", "mktemp", "rm")
# The envelope as the fixture commits it; a passing stub rewrites it.
ENVELOPE_BYTES = b'{"fixture": "the committed envelope"}\n'

STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

argv = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({"argv": argv, "cwd": os.getcwd()}) + "\n")

if argv == ["--version"]:
    print(os.environ["STUB_VERSION"])
    sys.exit(0)

if (len(argv) == 7 and argv[:4] == ["signoff", "--attest", "10", "--inventory"]
        and argv[5] == "-o"):
    # The pinned klt's shape: the report on stdout, the envelope only on a pass.
    failing = os.environ["STUB_ATTEST_RC"] != "0"
    print(f"attest: T1 item 10  status: {'fail' if failing else 'pass'}\n")
    if failing:
        print("[FAIL] hygiene README.md present")
        sys.exit(int(os.environ["STUB_ATTEST_RC"]))
    Path(argv[6]).write_text(json.dumps({"stub": "klt", "argv": argv}) + "\n", encoding="utf-8")
    print("stub klt: a line for stderr", file=sys.stderr)
    print("[PASS] hygiene README.md present")
    sys.exit(0)

sys.exit(f"stub klt: unexpected argv {argv}")
'''

STUB_UVX = r'''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

# Like uvx, open the tool directory and the cache before running anything, and
# exit 2 when either cannot be written.
home = Path(os.environ["HOME"])
dirs = {
    "tool": os.environ.get("UV_TOOL_DIR") or str(home / ".local/share/uv/tools"),
    "cache": os.environ.get("UV_CACHE_DIR") or str(home / ".cache/uv"),
}
for path in dirs.values():
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        (Path(path) / ".stub-uvx-probe").touch()
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
argv = sys.argv[1:]
with open(os.environ["STUB_UVX_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps({"argv": argv, "dirs": dirs}) + "\n")
# `uvx --from <spec> klt <rest...>`: hand <rest> to the stub klt, as uvx would.
stub = os.environ["STUB_KLT"]
os.execv(stub, [stub, *argv[3:]])
'''

def _read_json(rel: Path) -> dict:
    path = REPO_ROOT / rel
    if not path.is_file():
        raise RuntimeError(f"missing {rel}; self-test fixture cannot be built")
    return json.loads(path.read_text(encoding="utf-8"))


def _git(repo: Path, home: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        env={
            "PATH": os.environ.get("PATH", ""), "HOME": str(home),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C",
            "GIT_AUTHOR_NAME": "self-test", "GIT_AUTHOR_EMAIL": "self-test@example.invalid",
            "GIT_COMMITTER_NAME": "self-test",
            "GIT_COMMITTER_EMAIL": "self-test@example.invalid",
        },
    )


def build_seed(root: Path, hygiene: list[str]) -> Path:
    """The committed checkout of the hook and its inputs that every case copies."""
    repo = root / "seed"
    for rel in FIXTURE_FILES:
        dst = repo / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel, dst)
    envelope = repo / ENVELOPE_REL
    envelope.parent.mkdir(parents=True, exist_ok=True)
    envelope.write_bytes(ENVELOPE_BYTES)
    for rel in hygiene:
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"stand-in {rel}\n", encoding="utf-8")
    (repo / "WORK_LOG.md").write_text("# Work Log\n", encoding="utf-8")
    _git(repo, root, "init", "-q")
    _git(repo, root, "add", "-A")
    _git(repo, root, "commit", "-q", "-m", "fixture")
    return repo


def build_tools(root: Path) -> Path:
    """The directory of allowlisted host-tool symlinks that every case's `$PATH` shares."""
    tools = root / "tools"
    tools.mkdir()
    for name in TOOLS:
        found = shutil.which(name)
        if found is None:
            raise RuntimeError(f"{name} is not on $PATH; the hook's $PATH cannot be built")
        (tools / name).symlink_to(found)
    return tools


def build_stubs(root: Path) -> Path:
    """The directory of stub `klt` and `uvx` that every case shares."""
    stubs = root / "stubs"
    stubs.mkdir()
    for name, text in (("klt", STUB_KLT), ("uvx", STUB_UVX)):
        path = stubs / name
        path.write_text(text, encoding="utf-8")
        path.chmod(0o755)
    return stubs


class Fixture:
    """One case's private copy of the seed checkout, home, scratch and logs."""

    def __init__(self, root: Path, seed: Path, tools: Path, stubs: Path, klt_ver: str) -> None:
        self.klt_ver = klt_ver
        self.repo = root / "checkout"
        self.home = root / "home"
        self.home.mkdir(parents=True)
        shutil.copytree(seed, self.repo, symlinks=True)
        self.hook = self.repo / HOOK_REL
        self.envelope = self.repo / ENVELOPE_REL
        self.tools = tools
        self.stubs = stubs
        self.stub_klt = stubs / "klt"
        self.tmp = root / "tmp"
        self.tmp.mkdir()
        self.klt_log = root / "klt.log"
        self.uvx_log = root / "uvx.log"

    def git(self, *args: str) -> None:
        _git(self.repo, self.home, *args)

    def stage(self, rel: str, text: str) -> None:
        (self.repo / rel).write_text(text, encoding="utf-8")
        self.git("add", "--", rel)

    def run(self, *, use_stub_klt: bool = False, uvx: bool = True, attest_rc: str = "0",
            version: str | None = None, ambient: dict[str, str] | None = None,
            ) -> tuple[int | None, str, str]:
        """Run the real hook in the checkout; return (exit status, stdout, stderr).

        The child's whole environment is the fixture's: a `$PATH` holding
        only the shared tool directory and, when `uvx` is set, the shared stub
        directory, what the stubs read, and, when `use_stub_klt` is set, `$KLT`
        naming the stub. Nothing is inherited, so a host `klt` or `uvx` is
        unreachable whatever is installed."""
        env = {
            "PATH": os.pathsep.join(([str(self.stubs)] if uvx else []) + [str(self.tools)]),
            "HOME": str(self.home), "TMPDIR": str(self.tmp),
            "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "LC_ALL": "C",
            "DOCS_WT": str(self.repo),
            "STUB_LOG": str(self.klt_log), "STUB_UVX_LOG": str(self.uvx_log),
            "STUB_KLT": str(self.stub_klt), "STUB_ATTEST_RC": attest_rc,
            "STUB_VERSION": version or f"klt {self.klt_ver}",
        }
        if use_stub_klt:
            env["KLT"] = str(self.stub_klt)
        env.update(ambient or {})
        try:
            proc = subprocess.run([str(self.hook)], cwd=self.repo, env=env,
                                  capture_output=True, text=True, timeout=120)
        except OSError as exc:
            return None, "", f"{type(exc).__name__}: {exc}"
        return proc.returncode, proc.stdout, proc.stderr

    def _log(self, log: Path) -> list:
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]

    def klt_rows(self) -> list[dict]:
        return self._log(self.klt_log)

    def klt_calls(self) -> list[list[str]]:
        return [row["argv"] for row in self.klt_rows()]

    def uvx_rows(self) -> list[dict]:
        return self._log(self.uvx_log)


def case_nothing_staged(fx: Fixture) -> None:
    rc, out, _ = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check("1 nothing staged: exit 0", rc == 0, f"rc={rc!r}")
    check("1 nothing staged: prints nothing", out == "", repr(out))
    check("1 nothing staged: no klt launched", calls == [], repr(calls))


def case_work_log_staged(fx: Fixture) -> None:
    fx.stage("WORK_LOG.md", "# Work Log\n\n- a newer entry\n")
    rc, out, _ = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check("2 WORK_LOG.md staged: exit 0", rc == 0, f"rc={rc!r}")
    check("2 WORK_LOG.md staged: prints nothing", out == "", repr(out))
    check("2 WORK_LOG.md staged: no klt launched", calls == [], repr(calls))


def case_readme_staged(fx: Fixture, attest: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(use_stub_klt=True)
    rows = fx.klt_rows()
    calls, cwds = [row["argv"] for row in rows], {row["cwd"] for row in rows}
    check("3 README.md staged: exit 0", rc == 0, f"rc={rc!r} err={err!r}")
    check("3 README.md staged: stdout is exactly the envelope path",
          out == f"{ENVELOPE_REL}\n", repr(out))
    check("3 README.md staged: --version, then the one re-attestation argv, from the checkout root",
          calls == [["--version"], attest] and cwds == {str(fx.repo)},
          repr(calls) + " " + repr(cwds))
    check("3 README.md staged: klt's report is on stderr", "attest: T1 item 10" in err, repr(err))
    envelope = fx.envelope.read_text(encoding="utf-8")
    check("3 README.md staged: the envelope klt wrote is the one the tick stages",
          json.loads(envelope) == {"stub": "klt", "argv": attest}, repr(envelope))


def case_attest_fails(fx: Fixture, attest: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(use_stub_klt=True, attest_rc="3")
    calls = fx.klt_calls()
    check("4 failing attestation: klt's exit status is the hook's", rc == 3, f"rc={rc!r}")
    check("4 failing attestation: no path printed", out == "", repr(out))
    check("4 failing attestation: klt's failing report is on stderr",
          "[FAIL]" in err and "no PR" in err, repr(err))
    check("4 failing attestation: the attestation was attempted exactly once",
          calls == [["--version"], attest], repr(calls))
    envelope = fx.envelope.read_bytes()
    check("4 failing attestation: the committed envelope is left as it was",
          envelope == ENVELOPE_BYTES, repr(envelope))


def case_readme_beside_work_log(fx: Fixture, attest: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    fx.stage("WORK_LOG.md", "# Work Log\n\n- a newer entry\n")
    rc, out, _ = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check("6 README.md beside WORK_LOG.md: one attestation",
          rc == 0 and calls == [["--version"], attest],
          f"rc={rc!r} calls={calls!r}")
    check("6 README.md beside WORK_LOG.md: the envelope path, once",
          out == f"{ENVELOPE_REL}\n", repr(out))


def case_unstaged_edit(fx: Fixture) -> None:
    fx.stage("README.md", "stand-in README.md, staged\n")
    (fx.repo / "README.md").write_text("stand-in README.md, edited again, unstaged\n",
                                       encoding="utf-8")
    rc, out, err = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check("7 unstaged edit: exit 1 before any klt", rc == 1 and calls == [],
          f"rc={rc!r} calls={calls!r}")
    check("7 unstaged edit: names the path", "README.md" in err, repr(err))
    check("7 unstaged edit: no path printed", out == "", repr(out))
    envelope = fx.envelope.read_bytes()
    check("7 unstaged edit: the committed envelope is left as it was",
          envelope == ENVELOPE_BYTES, repr(envelope))


def case_other_path_dirty(fx: Fixture, other: str, how: str) -> None:
    fx.stage("README.md", "stand-in README.md, staged\n")
    if how == "edited":
        (fx.repo / other).write_text(f"stand-in {other}, unstaged\n", encoding="utf-8")
    elif how == "deleted":
        (fx.repo / other).unlink()
    else:
        fx.git("rm", "-q", "--cached", "--", other)
    rc, out, err = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check(f"14 README.md staged, {other} {how}: exit 1 before any klt",
          rc == 1 and calls == [], f"rc={rc!r} calls={calls!r}")
    check(f"14 README.md staged, {other} {how}: names the path", other in err, repr(err))
    check(f"14 README.md staged, {other} {how}: no path printed, envelope untouched",
          out == "" and fx.envelope.read_bytes() == ENVELOPE_BYTES, repr(out))


def case_inventory_dirty(fx: Fixture, how: str) -> None:
    fx.stage("README.md", "stand-in README.md, staged\n")
    inventory = fx.repo / INVENTORY_REL
    text = inventory.read_text(encoding="utf-8")
    if how == "blank line":
        text += "\n"
    elif how == "README.md dropped":
        data = json.loads(text)
        data["hygiene"].remove("README.md")
        text = json.dumps(data)
    else:
        text = "{\n"
    inventory.write_text(text, encoding="utf-8")
    rc, out, err = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check(f"15 inventory {how}, unstaged: exit 1 before any klt",
          rc == 1 and calls == [], f"rc={rc!r} calls={calls!r}")
    check(f"15 inventory {how}, unstaged: names the inventory",
          str(INVENTORY_REL) in err, repr(err))
    check(f"15 inventory {how}, unstaged: no path printed, envelope untouched",
          out == "" and fx.envelope.read_bytes() == ENVELOPE_BYTES, repr(out))


def case_klt_off_pin(fx: Fixture) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(use_stub_klt=True, version="klt 9.9-stub")
    calls = fx.klt_calls()
    check("8 off-pin $KLT: exit 1, no attestation",
          rc == 1 and calls == [["--version"]], f"rc={rc!r} calls={calls!r}")
    check("8 off-pin $KLT: names both releases",
          f"klayout-tools=={fx.klt_ver}" in err and "9.9-stub" in err, repr(err))
    check("8 off-pin $KLT: no path printed", out == "", repr(out))
    envelope = fx.envelope.read_bytes()
    check("8 off-pin $KLT: the committed envelope is left as it was",
          envelope == ENVELOPE_BYTES, repr(envelope))


def case_uvx_default(fx: Fixture, attest: list[str], uvx_argv: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(ambient={"KLT_VERSION": "9.9.9"})
    rows = fx.klt_rows()
    calls, cwds = [row["argv"] for row in rows], {row["cwd"] for row in rows}
    uvx_rows = fx.uvx_rows()
    uvx = [row["argv"] for row in uvx_rows]
    check("9 no $KLT: the pinned release runs through uvx, despite an ambient KLT_VERSION",
          rc == 0 and uvx == [uvx_argv] and calls == [attest]
          and cwds == {str(fx.repo)},
          f"rc={rc!r} uvx={uvx!r} klt={calls!r} err={err!r}")
    check("9 no $KLT: stdout is exactly the envelope path", out == f"{ENVELOPE_REL}\n", repr(out))
    check("9 no $KLT: klt's report is on stderr", "attest: T1 item 10" in err, repr(err))
    envelope = fx.envelope.read_text(encoding="utf-8")
    check("9 no $KLT: the envelope klt wrote is the one the tick stages",
          json.loads(envelope) == {"stub": "klt", "argv": attest}, repr(envelope))
    dirs = [row["dirs"] for row in uvx_rows]
    check("9 no $KLT, writable home: the default cache is kept, the tool directory is scratch",
          len(dirs) == 1 and dirs[0]["cache"] == str(fx.home / ".cache/uv")
          and fx.tmp in Path(dirs[0]["tool"]).parents,
          repr(dirs))


def case_no_uvx(fx: Fixture) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(uvx=False)
    calls, uvx = fx.klt_calls(), fx.uvx_rows()
    check("10 no $KLT, no uvx: exit 1, nothing launched",
          rc == 1 and calls == [] and uvx == [],
          f"rc={rc!r} klt={calls!r} uvx={uvx!r}")
    check("10 no $KLT, no uvx: names uvx and the release",
          "uvx" in err and fx.klt_ver in err, repr(err))
    check("10 no $KLT, no uvx: no path printed", out == "", repr(out))


def case_inventory_unreadable(fx: Fixture) -> None:
    fx.stage(str(INVENTORY_REL), "{\n")
    fx.stage("README.md", "stand-in README.md, edited\n")
    rc, out, err = fx.run(use_stub_klt=True)
    calls = fx.klt_calls()
    check("11 unreadable inventory: exit 1, no klt launched",
          rc == 1 and calls == [], f"rc={rc!r} calls={calls!r}")
    check("11 unreadable inventory: names the inventory", str(INVENTORY_REL) in err, repr(err))
    check("11 unreadable inventory: no path printed", out == "", repr(out))


def case_uvx_read_only_home(fx: Fixture, uvx_argv: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    fx.home.chmod(0o555)
    try:
        rc, out, err = fx.run()
    finally:
        fx.home.chmod(0o755)
    rows = fx.uvx_rows()
    check("12 read-only home: the default uvx run attests",
          rc == 0 and out == f"{ENVELOPE_REL}\n" and [row["argv"] for row in rows] == [uvx_argv],
          f"rc={rc!r} out={out!r} err={err!r}")
    used = [Path(p) for row in rows for p in row["dirs"].values()]
    check("12 read-only home: tool directory and cache are scratch under $TMPDIR",
          len(used) == 2 and all(fx.tmp in p.parents for p in used), repr(used))
    check("12 read-only home: the scratch is removed on exit",
          list(fx.tmp.iterdir()) == [], repr(list(fx.tmp.iterdir())))


def case_uvx_overrides(fx: Fixture, attest: list[str], uvx_argv: list[str], other: str) -> None:
    fx.stage(other, f"stand-in {other}, edited\n")
    given = {"tool": str(fx.repo.parent / "my-tools"), "cache": str(fx.repo.parent / "my-cache")}
    rc, out, err = fx.run(ambient={"UV_TOOL_DIR": given["tool"], "UV_CACHE_DIR": given["cache"]})
    calls, uvx_rows = fx.klt_calls(), fx.uvx_rows()
    uvx = [row["argv"] for row in uvx_rows]
    check(f"13 {other} staged: re-attested -- the trigger is the inventory's",
          rc == 0 and out == f"{ENVELOPE_REL}\n" and uvx == [uvx_argv] and calls == [attest],
          f"rc={rc!r} out={out!r} uvx={uvx!r} klt={calls!r} err={err!r}")
    dirs = [row["dirs"] for row in uvx_rows]
    check("13 explicit UV_TOOL_DIR and UV_CACHE_DIR are preserved",
          dirs == [given] and all(Path(p).is_dir() for p in given.values()),
          f"dirs={dirs!r} err={err!r}")


def case_uvx_no_scratch_needed(fx: Fixture, uvx_argv: list[str]) -> None:
    fx.stage("README.md", "stand-in README.md, edited\n")
    tool = str(fx.repo.parent / "my-tools")
    rc, out, err = fx.run(ambient={"UV_TOOL_DIR": tool, "TMPDIR": str(fx.tmp / "missing")})
    rows = fx.uvx_rows()
    check("16 given tool directory, writable default cache: an unusable $TMPDIR is not needed",
          rc == 0 and out == f"{ENVELOPE_REL}\n" and [row["argv"] for row in rows] == [uvx_argv]
          and [row["dirs"] for row in rows] == [{"tool": tool, "cache": str(fx.home / ".cache/uv")}],
          f"rc={rc!r} out={out!r} rows={rows!r} err={err!r}")


def main() -> int:
    hook = REPO_ROOT / HOOK_REL
    executable = hook.is_file() and os.access(hook, os.X_OK)
    check("the hook is an executable file (Loom fails a docs tick closed on one that is not)",
          executable, str(hook))
    if not executable:
        print()
        print(f"{len(failures)} check(s) FAILED")
        return 1
    try:
        hygiene = list(_read_json(INVENTORY_REL)["hygiene"])
        klt_ver = parse_pin_file(
            (REPO_ROOT / KLT_PIN_REL).read_bytes().decode("utf-8"), KLT_PIN_REL, "KLT_VERSION"
        )
        if not klt_ver:
            raise RuntimeError(
                f"{KLT_PIN_REL} does not define KLT_VERSION; self-test fixture cannot be built"
            )
    except Exception:
        check("the real inventory and pin file can be read", False, traceback.format_exc(limit=3))
        print()
        print(f"{len(failures)} check(s) FAILED")
        return 1
    if "README.md" not in hygiene:
        check("README.md is in item 10's inventory; without it the Guide tick's "
              "README.md edit drifts the envelope with nothing to re-attest it", False,
              repr(hygiene))
    attest = ["signoff", "--attest", "10", "--inventory", str(INVENTORY_REL),
              "-o", str(ENVELOPE_REL)]
    uvx_argv = ["--from", f"klayout-tools=={klt_ver}", "klt", *attest]
    other = next((p for p in hygiene if p != "README.md"), "LICENSE")

    with tempfile.TemporaryDirectory(prefix="docs-post-stage-seed-") as seed_dir:
        try:
            seed = build_seed(Path(seed_dir).resolve(), hygiene)
            tools = build_tools(Path(seed_dir).resolve())
            stubs = build_stubs(Path(seed_dir).resolve())
        except Exception:
            check("the seed checkout, tool and stub directories can be built", False, traceback.format_exc(limit=3))
            print()
            print(f"{len(failures)} check(s) FAILED")
            return 1

        def run(name: str, body, *extra) -> None:
            with tempfile.TemporaryDirectory(prefix="docs-post-stage-") as td:
                try:
                    body(Fixture(Path(td).resolve(), seed, tools, stubs, klt_ver), *extra)
                except Exception:
                    check(f"{name}: no exception", False, traceback.format_exc(limit=3))

        run("nothing staged", case_nothing_staged)
        run("WORK_LOG.md staged", case_work_log_staged)
        run("README.md staged", case_readme_staged, attest)
        run("attestation fails", case_attest_fails, attest)
        run("README.md beside WORK_LOG.md", case_readme_beside_work_log, attest)
        run("unstaged edit", case_unstaged_edit)
        for how in ("edited", "deleted", "untracked"):
            run(f"{other} {how}", case_other_path_dirty, other, how)
        for how in ("blank line", "README.md dropped", "unparsable"):
            run(f"inventory {how}", case_inventory_dirty, how)
        run("$KLT off the pin", case_klt_off_pin)
        run("uvx default", case_uvx_default, attest, uvx_argv)
        run("no uvx", case_no_uvx)
        run("inventory unreadable", case_inventory_unreadable)
        run("read-only home", case_uvx_read_only_home, uvx_argv)
        run(f"{other} staged, uv overrides", case_uvx_overrides, attest, uvx_argv, other)
        run("no scratch needed", case_uvx_no_scratch_needed, uvx_argv)

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
