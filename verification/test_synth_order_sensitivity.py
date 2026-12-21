#!/usr/bin/env python3
"""Self-test for `verification/synth_order_sensitivity.py`.

The script measures how far a declaration-order shuffle of one RTL file
moves `klt synthesize`'s `instance_count` / `area_um2`. Its result is only a
statement about measurement noise if every variant it synthesizes *is* the
same design, so the self-test is mostly about the two refusals that carry
that claim:

- `find_movable()` names exactly the lines a shuffle may move: single-line
  `reg` declarations with no initializer, in the `hdl_toplevel` module's own
  body, outside block comments, preprocessor conditionals, `begin`/`task`/
  `generate` blocks and any other module. Each excluded kind is one case on
  a fixture, and the real `rtl/modexp.v` is pinned to its ten.
- `check_variant()` refuses a variant that is not the same multiset of
  lines with only those declarations moved: a changed non-declaration line
  (the case issue #698 asks for by name), an edited, dropped, duplicated or
  replaced declaration, swapped statements, an appended line, and a
  declaration swapped with a line that is not movable.
- `shuffle_lines()` is deterministic in its seed and every shuffle it
  produces passes `check_variant()`.

The CLI is then driven end to end against a fixture tree and stub `git`,
`iverilog` and `klt` executables, the only three programs it runs: the
staged sources, the per-variant report, the summary, same-seed
reproducibility, and one refusal per failure class (variant that does not
elaborate, `klt` failure, work dir that exists / is outside the repository /
is under `rtl/` / is not git-ignored, RTL missing from the request, nothing
to shuffle, no `klt`, no `iverilog`). The off-pin note's pin is read by the
pin lint's own parser (`check_pins.parse_pin_file`, issue #734): in-process
against canonical, missing, duplicate, non-canonical and CRLF pin files, and
through the CLI with a canonical pin (the note names the release), a
duplicate one (the note reports the pin unreadable, in the parser's words)
and none (no note), the three reports equal but for timestamp and paths.
`prepare_work_dir()` is exercised
in-process against a real git repository for the ignore check. A live Icarus
elaboration of the real RTL and two of its shuffles runs when `iverilog` is
on `$PATH` and is reported as SKIP otherwise (the CI `records` job installs
none).

Usage: python3 verification/test_synth_order_sensitivity.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import synth_order_sensitivity as sos  # noqa: E402
from check_pins import ParseError, parse_pin_file  # noqa: E402

SCRIPT = SCRIPT_DIR / "synth_order_sensitivity.py"
REAL_RTL = SCRIPT_DIR.parent / "rtl" / "modexp.v"
failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


def refused(label: str, call, needle: str) -> None:
    """`call()` must raise `SensitivityError` whose message carries `needle`."""
    try:
        call()
    except sos.SensitivityError as exc:
        check(label, needle in str(exc), f"message {str(exc)!r} lacks {needle!r}")
    else:
        check(label, False, "no SensitivityError raised")


# A top module with seven movable declarations and one of each excluded kind.
FIXTURE_RTL = """module tiny #(
    parameter W = 4
) (
    input  wire         clk,
    output reg  [W-1:0] q
  );

  localparam CW = 2;

  // Movable: single-line `reg` declarations of the top module's body.
  reg [W-1:0]  ra;          // line comment rides along
  reg [W-1:0]  rb;
  reg [CW-1:0] rc;
  reg          rd;
  reg [W-1:0]  re;
  reg [W-1:0]  rf;
  reg [W-1:0]  rg; /* a trailing block comment rides along too */

  /* A block comment that spans lines holds, alone on its own line,
  reg [W-1:0] commented;
  */ reg [W-1:0] tail_of_comment;
  reg [W-1:0] opens_comment; /* this comment continues
  onto a second line */
`ifdef UNUSED
  reg [W-1:0] conditioned;
`endif
  wire [W-1:0] w = ra & rb;
  reg [W-1:0]  initialised = {W{1'b0}};
  reg [W-1:0]  multi_a,
               multi_b;

  always @(posedge clk) begin
    q <= ra + rb + rc + rd + re + rf + rg + w + initialised + multi_a + multi_b;
  end

  task automatic t;
    reg [W-1:0] inside_task;
    begin
      q = inside_task;
    end
  endtask
endmodule

module other(input wire clk);
  reg [3:0] elsewhere;
endmodule
"""
MOVABLE_NAMES = ["ra", "rb", "rc", "rd", "re", "rf", "rg"]
REQUEST = {
    "schema": "klt.synthesize.request/1",
    "engine": "yosys",
    "sources": ["../rtl/tiny.v"],
    "hdl_toplevel": "tiny",
    "pdk": {"cell_library": "stub_lib", "corner": "tt"},
}

STUB_KLT = """#!@@PY@@
import hashlib
import json
import os
import sys
from pathlib import Path

argv = sys.argv[1:]
if argv == ["--version"]:
    print("klt 0.0-stub")
    sys.exit(0)
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"tool": "klt", "argv": argv, "cwd": os.getcwd()}) + "\\n")
fail_on = os.environ.get("STUB_KLT_FAIL_ON")
if fail_on and fail_on in os.getcwd():
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": "klt synthesize", "message": "stub klt refused"}}))
    sys.exit(2)
assert argv[0] == "synthesize" and argv[2:] == ["--format", "json"], argv
request = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
source = (Path(argv[1]).parent / request["sources"][0]).resolve()
digest = hashlib.sha256(source.read_bytes()).hexdigest()
cells = 700 + int(digest[:4], 16) % 40
switch = os.environ.get("STUB_KLT_VERSION_ON")
version = "0.0-other" if switch and switch in os.getcwd() else "0.0-stub"
netlist = Path(argv[1]).parent / ".klt" / "synthesize" / "run-stub" / (
    request["hdl_toplevel"] + "_synth.v")
netlist.parent.mkdir(parents=True, exist_ok=True)
netlist.write_text("module stub; endmodule // " + digest + "\\n", encoding="utf-8")
print(json.dumps({
    "schema_version": 2, "engine": "yosys", "engine_version": "0-stub",
    "hdl_toplevel": request["hdl_toplevel"], "run_id": "run-stub", "status": "ok",
    "instance_count": cells, "area_um2": round(cells * 9.97, 3),
    "sequential_area_um2": 1.5,
    "netlist_path": {"path": os.path.relpath(netlist, os.environ["REPO_ROOT"]),
                     "scope": "repo"},
    "provenance": {
        "klt_version": version, "klayout_version": "0",
        "pdk": {"name": "stubA", "version": "stub v1"},
        "deck": {"name": "stub_deck", "content_hash": "sha256:" + "0" * 64},
        "input": {"content_hash": "sha256:" + digest, "role": "source"},
    },
}))
"""

STUB_IVERILOG = """#!@@PY@@
import json
import os
import sys

argv = sys.argv[1:]
if argv == ["-V"]:
    print("Icarus Verilog version 0-stub")
    sys.exit(0)
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"tool": "iverilog", "argv": argv}) + "\\n")
fail_on = os.environ.get("STUB_IVERILOG_FAIL_ON")
if fail_on and fail_on in " ".join(argv):
    sys.stderr.write("stub iverilog: error: declaration conflict\\n")
    sys.exit(1)
sys.exit(0)
"""

STUB_GIT = """#!@@PY@@
import json
import os
import sys

argv = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"tool": "git", "argv": argv}) + "\\n")
sys.exit(1 if os.environ.get("STUB_GIT_NOT_IGNORED") else 0)
"""


def write_executable(path: Path, text: str) -> None:
    path.write_text(text.replace("@@PY@@", sys.executable), encoding="utf-8")
    path.chmod(0o755)


def stub_cells(content_hash_hex: str) -> int:
    """The stub `klt`'s instance count for a source with this sha256."""
    return 700 + int(content_hash_hex[:4], 16) % 40


def load(path: Path) -> dict:
    """A JSON report, or `{}` when a refused run left none, so that a failed
    earlier check is reported as FAIL instead of crashing the suite."""
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


class Fixture:
    """A repository-shaped tree (`REPO_ROOT` for the child) with the three
    stub executables the script runs, first and alone on the child's `$PATH`."""

    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "repo"
        (self.root / "rtl").mkdir(parents=True)
        (self.root / "flow").mkdir()
        (self.root / "rtl" / "tiny.v").write_text(FIXTURE_RTL, encoding="utf-8")
        (self.root / "flow" / "synthesize-tiny.json").write_text(
            json.dumps(REQUEST, indent=2) + "\n", encoding="utf-8")
        (self.root / "rtl" / "bare.v").write_text(
            "module bare(input wire a, output wire y);\n  assign y = a;\nendmodule\n",
            encoding="utf-8")
        (self.root / "flow" / "synthesize-bare.json").write_text(json.dumps(
            {**REQUEST, "sources": ["../rtl/bare.v"], "hdl_toplevel": "bare"}), encoding="utf-8")
        (self.root / "flow" / "synthesize-other.json").write_text(json.dumps(
            {**REQUEST, "sources": ["../rtl/bare.v"]}), encoding="utf-8")
        self.bin = tmp / "bin"
        self.bin.mkdir()
        write_executable(self.bin / "klt", STUB_KLT)
        write_executable(self.bin / "iverilog", STUB_IVERILOG)
        write_executable(self.bin / "git", STUB_GIT)
        self.log = tmp / "stub.log"

    def env(self, **flags: str) -> dict[str, str]:
        env = {
            "PATH": str(self.bin),
            "REPO_ROOT": str(self.root),
            "STUB_LOG": str(self.log),
            "HOME": os.environ.get("HOME", "/nonexistent"),
            **flags,
        }
        return env

    def launches(self) -> list[dict]:
        rows = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()] \
            if self.log.exists() else []
        self.log.unlink(missing_ok=True)
        return rows


FIXTURE_ARGS = ("--rtl", "rtl/tiny.v", "--request", "flow/synthesize-tiny.json")
PIN_FILE = Path("scripts/klt-pin.sh")


def run_cli(fx: Fixture, cwd: Path, *args: str, **env_extra: str) -> tuple[int, str, list[dict]]:
    """Run the real script against the fixture from `cwd` (never the fixture
    root): `(exit code, combined output, stub launches)`. `FIXTURE_ARGS` come
    first, so a case's own `--rtl` / `--request` wins argparse's last word."""
    env = fx.env(**env_extra)
    completed = subprocess.run(
        [sys.executable, str(SCRIPT), *FIXTURE_ARGS, *args], capture_output=True, text=True,
        env=env, cwd=cwd)
    return completed.returncode, completed.stdout + completed.stderr, fx.launches()


def unit_cases() -> None:
    original = FIXTURE_RTL.splitlines(keepends=True)
    movable = sos.find_movable(original, "tiny")
    names = [sos.declaration_names(original[i])[0] for i in movable]
    check("find_movable: exactly the seven body declarations are movable",
          names == MOVABLE_NAMES, f"got {names}")
    boundary = [i for i, line in enumerate(original)
                if "tail_of_comment" in line or "opens_comment" in line]
    check("find_movable: a declaration line that closes or opens a spanning block comment stays put",
          len(boundary) == 2 and all(i not in movable for i in boundary))
    elsewhere = next(i for i, line in enumerate(original) if "elsewhere" in line)
    check("find_movable: a module other than the top contributes nothing (its reg is not in the seven)",
          elsewhere not in movable)
    check("find_movable: named as top, that module's own declaration is its only movable line",
          sos.find_movable(original, "other") == [elsewhere])
    refused("find_movable: an unknown hdl_toplevel is refused",
            lambda: sos.find_movable(original, "missing"), "`missing`")

    real = REAL_RTL.read_bytes().decode("utf-8").splitlines(keepends=True)
    real_names = [n for i in sos.find_movable(real, "modexp")
                  for n in sos.declaration_names(real[i])]
    check("find_movable: rtl/modexp.v yields its ten module-body registers",
          real_names == ["state", "mm_phase", "base_r", "exp_r", "mod_r",
                         "outer", "mm_a", "mm_b", "mm_p", "j"],
          f"got {real_names}")

    sos.check_variant(original, original, movable)
    check("check_variant: the as-written file passes", True)

    shuffles = sos.shuffle_lines(original, movable, seed=7, count=12)
    ok = True
    for variant in shuffles:
        sos.check_variant(original, variant, movable)
        ok = ok and len(variant) == len(original) and all(
            variant[i] == original[i] for i in range(len(original)) if i not in movable)
    check("shuffle_lines: every shuffle passes check_variant and moves only movable lines", ok)
    check("shuffle_lines: returns the requested count", len(shuffles) == 12)
    check("shuffle_lines: the same seed reproduces the same shuffles",
          shuffles == sos.shuffle_lines(original, movable, seed=7, count=12))
    check("shuffle_lines: another seed gives other shuffles",
          shuffles != sos.shuffle_lines(original, movable, seed=8, count=12))
    check("shuffle_lines: a zero count is an empty list",
          sos.shuffle_lines(original, movable, seed=7, count=0) == [])

    variant = shuffles[0]

    def line_of(needle: str) -> int:
        return next(i for i, line in enumerate(original) if needle in line)

    def with_lines(*replacements: tuple[int, str]) -> list[str]:
        out = list(variant)
        for index, text in replacements:
            out[index] = text
        return out

    always, task_end = line_of("always @"), line_of("endtask")
    ra, rb = line_of("reg [W-1:0]  ra;"), line_of("reg [W-1:0]  rb;")
    refused("check_variant: a changed non-declaration line is refused, naming it",
            lambda: sos.check_variant(
                original, with_lines((always, variant[always].replace("posedge", "negedge"))), movable),
            f"non-declaration line {always + 1}")
    refused("check_variant: an edited declaration is refused",
            lambda: sos.check_variant(
                original, with_lines((ra, variant[ra].replace("[W-1:0]", "[W-2:0]"))), movable),
            "multiset")
    refused("check_variant: a dropped declaration, its neighbour duplicated, is refused",
            lambda: sos.check_variant(original, with_lines((rb, variant[ra])), movable),
            "multiset")
    refused("check_variant: a declaration replaced by a new one is refused",
            lambda: sos.check_variant(original, with_lines((ra, "  reg [W-1:0]  rz;\n")), movable),
            "multiset")
    refused("check_variant: two non-declaration lines swapped are refused",
            lambda: sos.check_variant(
                original, with_lines((always, variant[task_end]), (task_end, variant[always])), movable),
            f"non-declaration line {always + 1}")
    refused("check_variant: an appended line is refused",
            lambda: sos.check_variant(original, [*variant, "  reg extra;\n"], movable),
            "multiset")
    conditioned = line_of("reg [W-1:0] conditioned;")
    refused("check_variant: a declaration swapped with a line inside `ifdef` is refused",
            lambda: sos.check_variant(
                original, with_lines((conditioned, variant[ra]), (ra, variant[conditioned])), movable),
            f"non-declaration line {conditioned + 1}")

    summary = sos.summarize([746.0, 696.0, 717.0, 717.0])
    check("summarize: min / even-count median / max",
          summary == {"min": 696.0, "median": 717.0, "max": 746.0}, f"got {summary}")
    summary = sos.summarize([3, 1, 2])
    check("summarize: odd-count median",
          summary == {"min": 1, "median": 2, "max": 3}, f"got {summary}")


def work_dir_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="sos-workdir-") as td:
        root = Path(td) / "repo"
        (root / "rtl").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        (root / ".gitignore").write_text(".klt/\n", encoding="utf-8")
        rtl = root / "rtl" / "tiny.v"
        sos.prepare_work_dir(root, root / ".klt" / "run", rtl)
        check("prepare_work_dir: a git-ignored dir inside the repository is created",
              (root / ".klt" / "run").is_dir())
        refused("prepare_work_dir: an existing work dir is refused",
                lambda: sos.prepare_work_dir(root, root / ".klt" / "run", rtl), "already exists")
        refused("prepare_work_dir: a dir that is not git-ignored is refused",
                lambda: sos.prepare_work_dir(root, root / "scratch" / "run", rtl), "git-ignored")
        refused("prepare_work_dir: a dir under rtl/ is refused",
                lambda: sos.prepare_work_dir(root, root / "rtl" / "shuffles", rtl), "rtl/")
        refused("prepare_work_dir: the RTL's own directory is refused",
                lambda: sos.prepare_work_dir(root, root / "rtl", rtl), "rtl/")
        refused("prepare_work_dir: a dir outside the repository is refused",
                lambda: sos.prepare_work_dir(root, Path(td) / "elsewhere", rtl),
                "inside the repository")
        check("prepare_work_dir: no refused dir was left behind",
              not (root / "scratch").exists() and not (root / "rtl" / "shuffles").exists()
              and not (Path(td) / "elsewhere").exists())


def cli_cases() -> None:
    with tempfile.TemporaryDirectory(prefix="sos-cli-") as td:
        tmp = Path(td)
        fx = Fixture(tmp)
        cwd = tmp / "elsewhere"   # the child never runs from the fixture root
        cwd.mkdir()
        rtl_hash = hashlib.sha256(FIXTURE_RTL.encode("utf-8")).hexdigest()
        work = (fx.root / ".klt" / "synth-order-sensitivity").resolve()

        rc, out, launches = run_cli(fx, cwd, "--seed", "7", "--variants", "3")
        report = work / "report.json"
        check("cli: a clean run exits 0 and writes its report into the work dir",
              rc == 0 and report.is_file(), out[-600:])
        doc = load(report)
        variants = doc.get("variants", [])
        check("cli: the report holds the as-written control then one entry per shuffle",
              [v["kind"] for v in variants] == ["as-written", "shuffle", "shuffle", "shuffle"],
              f"got {doc.get('variants')}")
        control = variants[0] if variants else {}
        check("cli: the as-written control stages the RTL byte for byte",
              control.get("source_content_hash") == "sha256:" + rtl_hash, f"got {control}")
        check("cli: the control's order is the declarations in file order",
              control.get("order") == MOVABLE_NAMES, f"got {control.get('order')}")
        check("cli: the control is marked an identity permutation and the shuffles are flagged honestly",
              control.get("identity") is True
              and all(v["identity"] == (v["order"] == MOVABLE_NAMES) for v in variants[1:]),
              f"got {[(v['order'], v['identity']) for v in variants]}")
        expected = [stub_cells(rtl_hash)] + [
            stub_cells(v["source_content_hash"].removeprefix("sha256:")) for v in variants[1:]]
        check("cli: instance_count and area_um2 come from each variant's own klt envelope",
              [v["instance_count"] for v in variants] == expected
              and all(v["area_um2"] == round(c * 9.97, 3) for v, c in zip(variants, expected)),
              f"got {[v['instance_count'] for v in variants]}, want {expected}")
        netlists_ok = all(
            (fx.root / v["netlist_path"]).is_file()
            and v["netlist_sha256"] == "sha256:" + hashlib.sha256(
                (fx.root / v["netlist_path"]).read_bytes()).hexdigest()
            for v in variants)
        check("cli: netlist_sha256 is the hash of the netlist klt reported, resolved from the repo root",
              netlists_ok, f"got {[(v['netlist_path'], v['netlist_sha256']) for v in variants]}")
        check("cli: toolchain echoes the envelope's klt provenance and the Icarus version string",
              doc.get("toolchain", {}).get("klt_version") == "0.0-stub"
              and doc.get("toolchain", {}).get("engine_version") == "0-stub"
              and doc.get("toolchain", {}).get("deck", {}).get("content_hash") == "sha256:" + "0" * 64
              and doc.get("toolchain", {}).get("iverilog") == "Icarus Verilog version 0-stub",
              f"got {doc.get('toolchain')}")
        check("cli: inputs are pinned by content hash",
              doc.get("inputs", {}).get("rtl", {}).get("content_hash") == "sha256:" + rtl_hash
              and doc.get("inputs", {}).get("request", {}).get("content_hash")
              == "sha256:" + hashlib.sha256(json.dumps(REQUEST, indent=2).encode() + b"\n").hexdigest(),
              f"got {doc.get('inputs')}")
        check("cli: the report names its seed and variant count and the movable declarations",
              doc.get("parameters") == {"seed": 7, "variants": 3}
              and doc.get("movable_declarations") == MOVABLE_NAMES,
              f"got {doc.get('parameters')} {doc.get('movable_declarations')}")
        summary = doc.get("summary", {})
        check("cli: the summary is min / median / max of instance_count and area_um2 over all variants",
              summary.get("instance_count", {}).get("min") == min(expected)
              and summary.get("instance_count", {}).get("median") == statistics.median(expected)
              and summary.get("instance_count", {}).get("max") == max(expected)
              and summary.get("area_um2", {}).get("max") == round(max(expected) * 9.97, 3)
              and summary.get("variant_count") == 4 and summary.get("status") == "complete",
              f"got {summary}")
        check("cli: the histogram counts variants per distinct instance_count",
              summary.get("instance_count_histogram") == {str(c): expected.count(c) for c in sorted(set(expected))},
              f"got {summary.get('instance_count_histogram')}")
        check("cli: stdout prints the as-written figure and the band",
              "as-written" in out and "median" in out and "min" in out and "max" in out, out[-400:])

        klt_calls = [row for row in launches if row["tool"] == "klt"]
        iverilog_calls = [row for row in launches if row["tool"] == "iverilog"]
        git_calls = [row for row in launches if row["tool"] == "git"]
        check("cli: klt synthesize ran once per variant, from that variant's stage dir, on the request's repo-relative path",
              [row["argv"] for row in klt_calls] == [["synthesize", "flow/synthesize-tiny.json", "--format", "json"]] * 4
              and [Path(row["cwd"]).name for row in klt_calls]
              == ["variant-00", "variant-01", "variant-02", "variant-03"],
              f"got {klt_calls}")
        staged = [Path(row["cwd"]) / "rtl" / "tiny.v" for row in klt_calls]
        check("cli: the stage dir mirrors the request's repo-relative layout, the request byte for byte",
              all((Path(row["cwd"]) / "flow" / "synthesize-tiny.json").read_bytes()
                  == (fx.root / "flow" / "synthesize-tiny.json").read_bytes() for row in klt_calls)
              and [p.relative_to(fx.root).parts[0] for p in staged] == [".klt"] * 4, f"got {staged}")
        iverilog_ok = len(iverilog_calls) == 4 and all(
            row["argv"][0] == "-o" and "-g2012" in row["argv"]
            and row["argv"][row["argv"].index("-s") + 1] == "tiny"
            and row["argv"][-1].endswith("/rtl/tiny.v") for row in iverilog_calls)
        check("cli: each variant elaborates in Icarus with klt's own flag set before it is synthesized",
              iverilog_ok, f"got {iverilog_calls}")
        original = FIXTURE_RTL.splitlines(keepends=True)
        movable = sos.find_movable(original, "tiny")
        check("cli: every staged source is the same multiset with only declarations moved",
              bool(staged) and staged[0].read_bytes() == FIXTURE_RTL.encode("utf-8")
              and all(sos.check_variant(original, p.read_bytes().decode("utf-8").splitlines(keepends=True), movable) is None
                      for p in staged))
        check("cli: the work dir's ignore status is checked once, before anything is staged",
              [row["argv"] for row in git_calls] == [["-C", str(fx.root.resolve()), "check-ignore", "-q", "--", str(work)]],
              f"got {git_calls}")
        check("cli: nothing was written under rtl/",
              sorted(p.name for p in (fx.root / "rtl").iterdir()) == ["bare.v", "tiny.v"])

        rc2, out2, _ = run_cli(fx, cwd, "--seed", "7", "--variants", "3",
                               "--work-dir", ".klt/again", "--json", "out.json")
        doc2 = load(fx.root / "out.json")
        check("cli: --json writes the report where asked",
              rc2 == 0 and (fx.root / "out.json").is_file()
              and load(fx.root / ".klt" / "again" / "report.json") == doc2,
              out2[-400:])
        def measured(rows: list[dict]) -> list[dict]:
            return [{k: v for k, v in row.items() if k != "netlist_path"} for row in rows]

        check("cli: two runs with the same seed give identical per-variant results (the netlist path names the work dir)",
              measured(doc2.get("variants")) == measured(variants)
              and doc2.get("summary", {}).get("instance_count") == summary.get("instance_count"),
              f"got {measured(doc2.get('variants'))}")
        run_cli(fx, cwd, "--seed", "8", "--variants", "3", "--work-dir", ".klt/other-seed")
        doc3 = load(fx.root / ".klt" / "other-seed" / "report.json")
        check("cli: another seed gives another per-variant list",
              bool(variants) and len(doc3.get("variants", [])) == len(variants)
              and [v["order"] for v in doc3["variants"][1:]] != [v["order"] for v in variants[1:]])

        _, out4, _ = run_cli(fx, cwd, "--variants", "0", "--work-dir", ".klt/control-only")
        doc4 = load(fx.root / ".klt" / "control-only" / "report.json")
        check("cli: --variants 0 measures the as-written control alone",
              len(doc4["variants"]) == 1 and doc4["summary"]["variant_count"] == 1, out4[-300:])

        def refusal(label: str, needle: str, *args: str, **flags: str) -> None:
            rc, out, _ = run_cli(fx, cwd, *args, **flags)
            check(label, rc == 1 and needle in out, f"rc={rc} output tail {out[-300:]!r}")

        refusal("cli: an existing work dir is refused, nothing overwritten", "already exists",
                "--variants", "1", "--work-dir", ".klt/again")
        check("cli: the existing work dir still holds its report",
              (fx.root / ".klt" / "again" / "report.json").is_file())
        refusal("cli: a work dir under rtl/ is refused", "rtl/",
                "--variants", "1", "--work-dir", "rtl/shuffles")
        refusal("cli: a work dir outside the repository is refused", "inside the repository",
                "--variants", "1", "--work-dir", str(tmp / "outside"))
        refusal("cli: a work dir that is not git-ignored is refused", "git-ignored",
                "--variants", "1", "--work-dir", "scratch/run", STUB_GIT_NOT_IGNORED="1")
        refusal("cli: a variant that does not elaborate in Icarus is refused before it is synthesized", "Icarus",
                "--variants", "2", "--work-dir", ".klt/no-elab", STUB_IVERILOG_FAIL_ON="variant-01")
        refusal("cli: a klt failure is refused with klt's own message", "stub klt refused",
                "--variants", "2", "--work-dir", ".klt/klt-fails", STUB_KLT_FAIL_ON="variant-01")
        refusal("cli: a flow that changes between variants is refused", "changed mid-run",
                "--variants", "2", "--work-dir", ".klt/flow-changes", STUB_KLT_VERSION_ON="variant-01")
        refusal("cli: an RTL file missing from the request's sources is refused", "not among",
                "--request", "flow/synthesize-other.json", "--variants", "1", "--work-dir", ".klt/other")
        refusal("cli: an RTL file with nothing to shuffle is refused", "nothing to shuffle",
                "--rtl", "rtl/bare.v", "--request", "flow/synthesize-bare.json",
                "--variants", "1", "--work-dir", ".klt/bare")
        refusal("cli: a missing RTL file is refused", "not found",
                "--rtl", "rtl/none.v", "--variants", "1", "--work-dir", ".klt/none")
        (fx.bin / "klt").unlink()
        refusal("cli: no klt anywhere is a FATAL that points at setup-env.sh", "./scripts/setup-env.sh",
                "--variants", "1", "--work-dir", ".klt/no-klt")
        write_executable(fx.bin / "klt", STUB_KLT)
        (fx.bin / "iverilog").unlink()
        refusal("cli: no iverilog on PATH is a FATAL that names it", "iverilog",
                "--variants", "1", "--work-dir", ".klt/no-iverilog")
        write_executable(fx.bin / "iverilog", STUB_IVERILOG)
        check("cli: a pre-flight refusal creates no work dir",
              not any((fx.root / ".klt" / d).exists() for d in
                      ["other", "bare", "none", "no-klt", "no-iverilog"]))
        partial = load(fx.root / ".klt" / "no-elab" / "report.json")
        check("cli: a mid-run refusal keeps the rows measured so far, marked refused, with the reason",
              partial["summary"]["status"] == "refused" and partial["summary"]["reason"]
              and "Icarus" in partial["summary"]["reason"]
              and [v["kind"] for v in partial["variants"]] == ["as-written"],
              f"got {partial.get('summary')} {[v['kind'] for v in partial.get('variants', [])]}")


def pin_note_cases() -> None:
    """The off-pin note compares against the pin CI's pin lint reads
    (issue #734). `pinned_klt_version()` is the parser's consumer, so each
    malformed shape is checked against `parse_pin_file`'s own message, and
    the CLI is driven with the three shapes the issue names: canonical,
    missing and duplicate. None of them refuses the experiment or moves a
    measurement."""
    with tempfile.TemporaryDirectory(prefix="sos-pin-") as td:
        tmp = Path(td)
        fx = Fixture(tmp)
        cwd = tmp / "elsewhere"
        cwd.mkdir()
        pin = fx.root / PIN_FILE
        canonical = '# scripts/klt-pin.sh\nKLT_VERSION="0.8.0"\n'
        duplicate = canonical + 'KLT_VERSION="0.9.0"\n'

        def write_pin(text: str | None) -> None:
            if text is None:
                pin.unlink(missing_ok=True)
            else:
                pin.parent.mkdir(parents=True, exist_ok=True)
                pin.write_bytes(text.encode("utf-8"))

        def lint_diagnostic(text: str) -> str:
            """The pin lint's parser on `text`: its message, or `''` if it
            accepts the file."""
            try:
                parse_pin_file(text, PIN_FILE, "KLT_VERSION")
            except ParseError as exc:
                return str(exc)
            return ""

        def reading(label: str, text: str | None, want: tuple[str | None, str | None]) -> None:
            write_pin(text)
            got = sos.pinned_klt_version(fx.root)
            check(label, got == want, f"got {got}, want {want}")

        reading("pinned_klt_version: no pin file is nothing to compare against, silently",
                None, (None, None))
        reading("pinned_klt_version: a canonical pin is its release",
                canonical, ("0.8.0", None))
        reading("pinned_klt_version: a duplicate assignment is no pin, and the pin lint's "
                "diagnostic says so",
                duplicate, (None, f"{PIN_FILE}: duplicate KLT_VERSION assignment"))
        indented = canonical.replace("KLT_VERSION=", "  KLT_VERSION=")
        reading("pinned_klt_version: a non-canonical line is no pin, reported in the pin "
                "lint's words",
                indented, (None, lint_diagnostic(indented)))
        crlf = canonical.replace("\n", "\r\n")
        reading("pinned_klt_version: a CRLF pin is no pin, reported in the pin lint's words "
                "(the carriage return is not hidden by a text-mode read)",
                crlf, (None, lint_diagnostic(crlf)))
        reading("pinned_klt_version: a well-formed file with no assignment is nothing to "
                "compare against, silently",
                "# comments only\n\n", (None, None))

        def run_with_pin(text: str | None, work_dir: str) -> tuple[int, str, dict]:
            write_pin(text)
            rc, out, _ = run_cli(fx, cwd, "--variants", "0", "--work-dir", work_dir)
            return rc, out, load(fx.root / work_dir / "report.json")

        canonical_note = (f"NOTE: klt 0.0-stub is not the release pinned in {PIN_FILE} "
                          "(0.8.0); a record is minted on the pin")
        rc, out, canonical_doc = run_with_pin(canonical, ".klt/pin-canonical")
        check("cli: a canonical off-pin release is noted, naming the pinned release",
              rc == 0 and canonical_note in out, f"rc={rc} output tail {out[-300:]!r}")

        rc, out, duplicate_doc = run_with_pin(duplicate, ".klt/pin-duplicate")
        check("cli: a duplicate pin assignment is reported as no valid pin, in the pin lint's "
              "words, naming neither assignment, and the experiment completes",
              rc == 0 and "no valid KLT_VERSION could be read" in out
              and f"{PIN_FILE}: duplicate KLT_VERSION assignment" in out
              and canonical_note not in out and "0.9.0" not in out,
              f"rc={rc} output tail {out[-300:]!r}")

        rc, out, missing_doc = run_with_pin(None, ".klt/pin-missing")
        check("cli: no pin file is no note, and the experiment completes",
              rc == 0 and "NOTE" not in out
              and missing_doc.get("summary", {}).get("status") == "complete",
              f"rc={rc} output tail {out[-300:]!r}")

        def stable(doc: dict) -> dict:
            """The report without its timestamp and the netlist paths that
            name the work dir."""
            return {**doc, "generated_at": None,
                    "variants": [{k: v for k, v in row.items() if k != "netlist_path"}
                                 for row in doc.get("variants", [])]}

        docs = [stable(d) for d in (canonical_doc, duplicate_doc, missing_doc)]
        check("cli: the pin shape leaves the report unchanged but for timestamp and paths",
              bool(docs[0].get("variants")) and docs[0] == docs[1] == docs[2],
              f"got {docs}")


def live_icarus_case() -> None:
    iverilog = shutil.which("iverilog")
    if iverilog is None:
        print("SKIP live Icarus elaboration of rtl/modexp.v (no iverilog on PATH)")
        return
    with tempfile.TemporaryDirectory(prefix="sos-iverilog-") as td:
        tmp = Path(td)
        original = REAL_RTL.read_bytes().decode("utf-8").splitlines(keepends=True)
        movable = sos.find_movable(original, "modexp")
        ok = True
        for n, lines in enumerate([original, *sos.shuffle_lines(original, movable, seed=11, count=2)]):
            source = tmp / f"shuffle-{n}.v"
            source.write_bytes("".join(lines).encode("utf-8"))
            try:
                sos.elaborate(iverilog, [source], "modexp", tmp / f"shuffle-{n}.vvp")
            except sos.SensitivityError as exc:
                ok = False
                print(f"   variant {n} refused: {exc}")
        check("live Icarus: rtl/modexp.v and two shuffles of it elaborate", ok)
        broken = tmp / "broken.v"
        broken.write_text("module broken(input wire a);\n  always @(*) undeclared <= a;\nendmodule\n",
                          encoding="utf-8")
        try:
            sos.elaborate(iverilog, [broken], "broken", tmp / "broken.vvp")
        except sos.SensitivityError as exc:
            check("live Icarus: a source that does not elaborate is refused naming Icarus",
                  "Icarus" in str(exc), f"message {str(exc)!r}")
        else:
            check("live Icarus: a source that does not elaborate is refused naming Icarus", False)


def main() -> int:
    unit_cases()
    work_dir_cases()
    cli_cases()
    pin_note_cases()
    live_icarus_case()

    print()
    if failures:
        print(f"{len(failures)} check(s) FAILED")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
