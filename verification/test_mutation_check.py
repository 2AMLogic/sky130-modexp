#!/usr/bin/env python3
"""Self-test for `mutation_check.py`, the seeded-mutant check (issue #671).

`mutation_check.py` measures whether the bit-exact gate can fail, so its own
verdict logic is held to the standard `test_check_pins.py` states: a checker
that silently stops catching a violation is worse than no checker. Every
verdict it can print gets an executable case here.

Method: `mutation_check.main()` is called in-process with a fixture mutant
table and a fixture design, against a stubbed `klt` (plus a stub `iverilog`),
so nothing simulates and this runs in the tool-less CI `records` job. The
stub decides its answer from **the text of the source file the request
names** -- a `STUB:<behaviour>:<widths>` marker a fixture mutant plants -- so
a run only comes back "killed" if the harness really pointed the driver at
the mutated copy, never at the original.

1. The seam: `cross_check.build_request()` names `rtl/modexp.v` by default
   and the given copy when `rtl_source` is passed.
2. The committed table applies to the committed `rtl/modexp.v`: every anchor
   occurs exactly once, every edit changes the text, names are unique, and a
   listed equivalence argument is not blank.
3. Every mutant killed -> exit 0; the original design's bytes are unchanged,
   every simulated source sits outside its directory, the copy of the
   unmodified design is byte-identical, and the work dir is removed.
4. A survivor -> exit 1, named, its mutated copy and transcripts kept.
5. A survivor carrying an equivalence argument -> exit 0; the same run with
   `--ignore-equivalence-arguments` -> exit 1.
6. A mutant that is killed although it carries an equivalence argument ->
   exit 1 (the argument is refuted, the table is wrong).
7. A run with no recorded wrong result that is not a clean pass either (klt
   printed no envelope, or the testbench stopped early) is NO EVIDENCE ->
   exit 1, and is never counted as killed.
8. A stale table (an anchor found zero or two times, a no-op edit, a
   duplicate name) -> exit 1 before anything simulates.
9. A copy of the unmodified design that is not clean -> exit 1 and no mutant
   is run: a kill could not be attributed to the edit.
10. `--only` runs the named subset; `--list` prints the table and simulates
    nothing; a `--work-dir` inside the design's directory is refused.
11. A run on the gate's own vectors says so; another seed, more cases than
    the gate draws, or a `WIDTH` the gate does not run is labelled
    exploratory.

Usage: python3 verification/test_mutation_check.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cross_check  # noqa: E402
import mutation_check  # noqa: E402
from mutation_check import Mutant  # noqa: E402

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok and detail else ""))
    if not ok:
        failures.append(label)


# A `klt` that answers `--version`, then for `functional-verification` reads
# the request from the `-o` run dir, logs which source it was handed, and
# answers per the `STUB:<behaviour>:<widths>` marker in that source:
#
#   kill       complete transcript with wrong results, failing envelope, exit 3
#   stop       one clean row then stop (a testbench that raised early, e.g. a
#              `done` timeout): failing envelope, exit 3, no wrong result
#   noverdict  nothing on stdout, klt's error envelope on stderr, exit 2 (a
#              design that does not compile)
#   (none)     complete clean transcript, passing envelope, exit 0
STUB_KLT = r'''#!/usr/bin/env python3
import json, os, re, sys

argv = sys.argv[1:]
if argv[:1] == ["--version"]:
    print("klt 0.0-stub")
    sys.exit(0)

out_dir = argv[argv.index("-o") + 1]
request = json.load(open(os.path.join(out_dir, "request.json")))
width = request["parameters"]["WIDTH"]
source = request["sources"][0]
text = open(source).read()
with open(os.environ["STUB_REQUEST_LOG"], "a") as log:
    log.write(json.dumps({"width": width, "source": source}) + "\n")

behaviour = "pass"
for name, widths in re.findall(r"STUB:(\w+):([\d,]+)", text):
    if str(width) in widths.split(","):
        behaviour = name

if behaviour == "noverdict":
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": "functional-verification",
        "message": "STUB-COMPILE-ERROR: syntax error"}}))
    sys.exit(2)

cases = int(os.environ["CROSS_CHECK_CASES"])
rows = 1 if behaviour == "stop" else cases
with open(os.environ["CROSS_CHECK_TRANSCRIPT"], "w") as f:
    for i in range(rows):
        wrong = behaviour == "kill" and i >= 2
        f.write(json.dumps({"width": width, "case": i, "base": 3, "exp": 5,
                            "mod": 7, "got": 0 if wrong else 5, "want": 5}) + "\n")

envelope = {
    "schema_version": 1, "engine": "icarus", "hdl_toplevel": "modexp",
    "testbench": "cross_check_tb", "coverage": None, "trace": None,
    "environment": {}, "test_count": 1, "skipped_count": 0,
}
if behaviour == "pass":
    envelope.update({"status": "pass", "passed_count": 1, "failed_count": 0,
                     "tests": [{"name": "cross_check_tb.test_cross_check",
                                "status": "passed"}]})
    print(json.dumps(envelope))
    sys.exit(0)
envelope.update({"status": "fail", "passed_count": 0, "failed_count": 1,
                 "tests": [{"name": "cross_check_tb.test_cross_check",
                            "status": "failed",
                            "error_type": "AssertionError" if behaviour == "kill" else "RuntimeError",
                            "error_message": "STUB-" + behaviour.upper() + "-MESSAGE"}]})
print(json.dumps(envelope))
sys.exit(3)
'''

STUB_IVERILOG = '''#!/usr/bin/env python3
import sys
if sys.argv[1:2] == ["-V"]:
    print("Icarus Verilog 0.0-stub")
sys.exit(0)
'''

# Never compiled: the stub klt only reads it for markers. `ANCHOR-TWICE`
# occurs twice on purpose (a stale-table case).
FIXTURE_RTL = """\
module modexp;
  wire a = 1'b0;  // ANCHOR-A
  wire b = 1'b0;  // ANCHOR-B
  wire c = 1'b0;  // ANCHOR-TWICE
  wire d = 1'b0;  // ANCHOR-TWICE
endmodule
"""

KILL_BOTH = Mutant("kill-both", "fixture: wrong at every width", "ANCHOR-A", "STUB:kill:4,6")
KILL_SIX = Mutant("kill-six", "fixture: wrong at WIDTH=6 only", "ANCHOR-B", "STUB:kill:6")
SURVIVOR = Mutant("survivor", "fixture: an edit the gate cannot see", "ANCHOR-A", "RENAMED-A")
EQUIVALENT = Mutant("equivalent", "fixture: an edit the gate cannot see", "ANCHOR-A",
                    "RENAMED-A", equivalent="fixture argument: the comment is never read")
REFUTED = Mutant("refuted", "fixture: claimed equivalent, in fact wrong", "ANCHOR-A",
                 "STUB:kill:4,6", equivalent="fixture argument that is false")
NO_VERDICT = Mutant("no-verdict", "fixture: does not compile", "ANCHOR-A", "STUB:noverdict:4,6")
STOPPED = Mutant("stopped", "fixture: testbench stops early", "ANCHOR-B", "STUB:stop:4,6")


class Fixture:
    """One temp dir holding a fixture design, the stub tools and a scratch
    dir the harness's own temp work dir lands in; `run()` calls
    `mutation_check.main()` in-process against it and captures stdout."""

    def __init__(self, tmp: Path, rtl_text: str = FIXTURE_RTL) -> None:
        self.rtl_dir = tmp / "design" / "rtl"
        self.rtl_dir.mkdir(parents=True)
        self.rtl = self.rtl_dir / "modexp.v"
        self.rtl.write_bytes(rtl_text.encode("utf-8"))
        self.rtl_bytes = self.rtl.read_bytes()
        self.scratch = tmp / "scratch"
        self.scratch.mkdir()
        self.stub_bin = tmp / "stub-bin"
        self.stub_bin.mkdir()
        for name, text in (("klt", STUB_KLT), ("iverilog", STUB_IVERILOG)):
            path = self.stub_bin / name
            path.write_text(text)
            path.chmod(path.stat().st_mode | stat.S_IXUSR)
        self.log = tmp / "requests.jsonl"

    def run(self, argv: list[str], mutants: tuple[Mutant, ...]) -> tuple[int, str]:
        self.log.write_text("")
        saved_env = dict(os.environ)
        saved_tempdir = tempfile.tempdir
        os.environ.update({
            # `$KLT` pins the stub: `resolve_klt()` otherwise prefers a klt
            # beside the running interpreter (an in-checkout `.venv`).
            "KLT": str(self.stub_bin / "klt"),
            "PATH": f"{self.stub_bin}{os.pathsep}{saved_env.get('PATH', '')}",
            "STUB_REQUEST_LOG": str(self.log),
        })
        tempfile.tempdir = str(self.scratch)  # the default work dir lands here
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    rc = mutation_check.main(argv, mutants=mutants, rtl_source=self.rtl)
                except SystemExit as exc:  # argparse / FATAL exits
                    rc = exc.code if isinstance(exc.code, int) else 1
        finally:
            tempfile.tempdir = saved_tempdir
            os.environ.clear()
            os.environ.update(saved_env)
        return rc, out.getvalue()

    def requests(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines() if line]

    def work_roots(self) -> list[Path]:
        return sorted(self.scratch.glob("modexp-mutation-check-*"))


@contextlib.contextmanager
def fixture(rtl_text: str = FIXTURE_RTL):
    with tempfile.TemporaryDirectory() as tmp:
        yield Fixture(Path(tmp), rtl_text)


ARGS = ["--widths", "4", "6", "--cases", "5"]


def test_seam_points_the_request_at_an_alternate_source() -> None:
    default = cross_check.build_request(4, 7)
    check("build_request names rtl/modexp.v by default",
          default["sources"] == [str(cross_check.RTL_SOURCE)], str(default["sources"]))
    other = Path("/somewhere/else/modexp.v")
    alternate = cross_check.build_request(4, 7, rtl_source=other)
    check("build_request names the given copy", alternate["sources"] == [str(other)],
          str(alternate["sources"]))
    alternate["sources"] = default["sources"]
    check("the source list is the only thing the seam changes", alternate == default)


def test_committed_table_applies_to_committed_rtl() -> None:
    source = mutation_check.RTL_SOURCE.read_bytes().decode("utf-8")
    problems = mutation_check.table_problems(source, mutation_check.MUTANTS)
    check("committed table has no problems against rtl/modexp.v", not problems,
          "; ".join(problems))
    check("committed table lists mutants", len(mutation_check.MUTANTS) >= 8,
          str(len(mutation_check.MUTANTS)))
    for mutant in mutation_check.MUTANTS:
        edited = source.replace(mutant.old, mutant.new, 1)
        changed = sum(1 for a, b in zip(source.splitlines(), edited.splitlines()) if a != b)
        check(f"{mutant.name}: one rationale line",
              bool(mutant.rationale.strip()) and "\n" not in mutant.rationale)
        check(f"{mutant.name}: a single edit (same line count or one statement dropped)",
              changed >= 1 and abs(len(source.splitlines()) - len(edited.splitlines())) <= 1,
              f"{changed} lines differ")
    equivalents = [m for m in mutation_check.MUTANTS if m.equivalent is not None]
    check("a listed equivalence argument is not blank",
          all(m.equivalent.strip() for m in equivalents))


def test_all_killed_exits_0() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH, KILL_SIX))
        check("all killed: exit 0", rc == 0, out[-600:])
        check("all killed: RESULT: PASS", "RESULT: PASS" in out, out[-300:])
        check("all killed: both mutants reported KILLED",
              "kill-both: KILLED" in out and "kill-six: KILLED" in out, out[-600:])
        check("all killed: per-WIDTH counts printed",
              "WIDTH=4: 3/5 wrong" in out and "WIDTH=6: 3/5 wrong" in out
              and "WIDTH=4: 5/5 match" in out, out[-900:])
        check("all killed: first wrong vector printed",
              "first at case 2: modexp(base=3, exp=5, mod=7) got 0, want 5" in out, out[-900:])
        check("all killed: the unmodified copy is run first and is clean",
              "baseline (unmodified copy): CLEAN" in out, out[:600])
        check("all killed: summary counts",
              "2 mutants -- 2 killed, 0 documented equivalent, 0 survived" in out, out[-300:])
        check("the original design is byte-unchanged", fx.rtl.read_bytes() == fx.rtl_bytes)
        check("the design's directory gained no file",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"])
        reqs = fx.requests()
        check("baseline + 2 mutants ran at 2 widths each", len(reqs) == 6, str(len(reqs)))
        check("every simulated source is outside the design's directory",
              all(fx.rtl_dir not in Path(r["source"]).parents for r in reqs), str(reqs))
        check("the first source simulated is the unmodified copy",
              "/baseline/" in reqs[0]["source"], reqs[0]["source"])
        check("green run removes its work dir", fx.work_roots() == [], str(fx.work_roots()))
        check("pinned seed, gate widths, <= 500 cases: labelled as the gate's own vectors",
              "a kill here is a kill by `npm run test`" in out and "EXPLORATORY" not in out,
              out[:700])
        for label, extra in (("another seed", ["--seed", "1"]),
                             ("more cases than the gate draws", ["--cases", "501"]),
                             ("a WIDTH the gate does not run", ["--widths", "5"])):
            rc, out = fx.run([*ARGS, *extra], (KILL_BOTH,))
            check(f"{label}: labelled EXPLORATORY",
                  "EXPLORATORY" in out and "a kill here is a kill by" not in out, out[:700])


def test_survivor_exits_1_and_keeps_evidence() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH, SURVIVOR))
        check("survivor: exit 1", rc == 1, out[-600:])
        check("survivor: RESULT: FAIL", "RESULT: FAIL" in out, out[-300:])
        check("survivor: named SURVIVED", "survivor: SURVIVED" in out, out[-600:])
        check("survivor: the killed mutant still reads KILLED", "kill-both: KILLED" in out)
        check("survivor: summary counts",
              "2 mutants -- 1 killed, 0 documented equivalent, 1 survived" in out, out[-300:])
        roots = fx.work_roots()
        check("survivor: work dir kept", len(roots) == 1, str(roots))
        if len(roots) == 1:
            kept = roots[0] / "survivor"
            check("survivor: mutated copy kept",
                  (kept / "modexp.v").is_file()
                  and "RENAMED-A" in (kept / "modexp.v").read_text())
            check("survivor: transcripts kept", (kept / "width-4.jsonl").is_file())
            check("survivor: kept path printed", str(kept) in out, out[-400:])
            check("survivor: killed mutant's artifacts deleted",
                  not (roots[0] / "kill-both").exists())
            check("survivor: baseline artifacts deleted", not (roots[0] / "baseline").exists())


def test_documented_equivalent_exits_0() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH, EQUIVALENT))
        check("documented equivalent: exit 0", rc == 0, out[-600:])
        check("documented equivalent: reported EQUIVALENT",
              "equivalent: EQUIVALENT" in out, out[-600:])
        check("documented equivalent: argument printed",
              "fixture argument: the comment is never read" in out, out[-600:])
        check("documented equivalent: summary counts",
              "2 mutants -- 1 killed, 1 documented equivalent, 0 survived" in out, out[-300:])
        rc, out = fx.run([*ARGS, "--ignore-equivalence-arguments"], (KILL_BOTH, EQUIVALENT))
        check("--ignore-equivalence-arguments: the same survivor exits 1", rc == 1, out[-600:])
        check("--ignore-equivalence-arguments: reported SURVIVED",
              "equivalent: SURVIVED" in out, out[-600:])


def test_refuted_equivalence_exits_1() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (REFUTED,))
        check("refuted equivalence: exit 1", rc == 1, out[-600:])
        check("refuted equivalence: reported REFUTED", "refuted: REFUTED" in out, out[-600:])
        check("refuted equivalence: not counted as killed",
              "1 mutants -- 0 killed" in out, out[-300:])


def test_no_evidence_is_not_a_kill() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (NO_VERDICT, STOPPED))
        check("no evidence: exit 1", rc == 1, out[-600:])
        check("no evidence: a design klt gave no verdict on is NO EVIDENCE",
              "no-verdict: NO EVIDENCE" in out, out[-900:])
        check("no evidence: klt's own diagnostic is printed",
              "STUB-COMPILE-ERROR" in out, out[-900:])
        check("no evidence: a testbench that stopped early is NO EVIDENCE",
              "stopped: NO EVIDENCE" in out, out[-900:])
        check("no evidence: the failing testcase is printed",
              "STUB-STOP-MESSAGE" in out, out[-900:])
        check("no evidence: neither is counted as killed",
              "2 mutants -- 0 killed, 0 documented equivalent, 0 survived, 2 without evidence"
              in out, out[-300:])
        roots = fx.work_roots()
        check("no evidence: both runs' artifacts kept",
              len(roots) == 1 and (roots[0] / "no-verdict").is_dir()
              and (roots[0] / "stopped").is_dir(), str(roots))


def test_stale_table_fails_before_simulating() -> None:
    cases = (
        ("anchor absent", Mutant("gone", "fixture", "NO-SUCH-TEXT", "x"), "found 0 times"),
        ("anchor ambiguous", Mutant("twice", "fixture", "ANCHOR-TWICE", "x"), "found 2 times"),
        ("no-op edit", Mutant("noop", "fixture", "ANCHOR-A", "ANCHOR-A"), "changes nothing"),
        ("blank equivalence argument",
         Mutant("blank", "fixture", "ANCHOR-A", "x", equivalent="  "), "blank"),
        ("reserved name", Mutant("baseline", "fixture", "ANCHOR-A", "x"), "name"),
    )
    for label, mutant, needle in cases:
        with fixture() as fx:
            rc, out = fx.run(ARGS, (KILL_BOTH, mutant))
            check(f"stale table ({label}): exit 1", rc == 1, out[-400:])
            check(f"stale table ({label}): names the mutant and the problem",
                  mutant.name in out and needle in out, out[-400:])
            check(f"stale table ({label}): nothing simulated", fx.requests() == [],
                  str(fx.requests()))
    with fixture() as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH, KILL_BOTH))
        check("stale table (duplicate name): exit 1", rc == 1 and "duplicate" in out, out[-400:])
        check("stale table (duplicate name): nothing simulated", fx.requests() == [])


def test_dirty_baseline_runs_no_mutant() -> None:
    with fixture(FIXTURE_RTL + "// STUB:kill:6\n") as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH,))
        check("dirty baseline: exit 1", rc == 1, out[-600:])
        check("dirty baseline: says the unmodified copy is not clean",
              "baseline (unmodified copy): NOT CLEAN" in out, out[-600:])
        check("dirty baseline: no mutant reported killed", "KILLED" not in out, out[-600:])
        check("dirty baseline: only the baseline simulated",
              all("/baseline/" in r["source"] for r in fx.requests()), str(fx.requests()))
        roots = fx.work_roots()
        check("dirty baseline: its artifacts are kept",
              len(roots) == 1 and (roots[0] / "baseline").is_dir(), str(roots))


def test_only_list_and_work_dir() -> None:
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--only", "kill-six"], (KILL_BOTH, SURVIVOR, KILL_SIX))
        check("--only: runs the named subset (the survivor is skipped) -> exit 0",
              rc == 0 and "kill-six: KILLED" in out and "survivor" not in out, out[-600:])
        check("--only: baseline + 1 mutant simulated", len(fx.requests()) == 4,
              str(len(fx.requests())))
        rc, out = fx.run([*ARGS, "--only", "nope"], (KILL_BOTH,))
        check("--only: an unknown name is refused", rc != 0 and "nope" in out, out[-300:])
        check("--only: an unknown name simulates nothing", fx.requests() == [])

        rc, out = fx.run(["--list"], (KILL_BOTH, EQUIVALENT))
        check("--list: exit 0", rc == 0, out[-400:])
        check("--list: prints names, rationale, the edit and the argument",
              "kill-both" in out and "fixture: wrong at every width" in out
              and "- ANCHOR-A" in out and "+ STUB:kill:4,6" in out
              and "fixture argument: the comment is never read" in out, out)
        check("--list: simulates nothing", fx.requests() == [])
        rc, out = fx.run(["--list"], (Mutant("gone", "fixture", "NO-SUCH-TEXT", "x"),))
        check("--list: a stale table still exits 1", rc == 1 and "found 0 times" in out, out)

        kept = fx.scratch / "kept"
        rc, out = fx.run([*ARGS, "--work-dir", str(kept)], (KILL_BOTH,))
        check("--work-dir: green run keeps every artifact",
              rc == 0 and (kept / "kill-both" / "modexp.v").is_file()
              and (kept / "baseline" / "width-4.jsonl").is_file(), out[-400:])
        check("--work-dir: the kept unmodified copy is byte-identical to the design",
              (kept / "baseline" / "modexp.v").read_bytes() == fx.rtl_bytes)
        rc, out = fx.run([*ARGS, "--work-dir", str(fx.rtl_dir / "scratch")], (KILL_BOTH,))
        check("--work-dir inside the design's directory is refused",
              rc == 1 and "FATAL" in out and fx.requests() == [], out[-400:])
        check("--work-dir inside the design's directory writes nothing there",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"])


def main() -> int:
    test_seam_points_the_request_at_an_alternate_source()
    test_committed_table_applies_to_committed_rtl()
    test_all_killed_exits_0()
    test_survivor_exits_1_and_keeps_evidence()
    test_documented_equivalent_exits_0()
    test_refuted_equivalence_exits_1()
    test_no_evidence_is_not_a_kill()
    test_stale_table_fails_before_simulating()
    test_dirty_baseline_runs_no_mutant()
    test_only_list_and_work_dir()
    if failures:
        print(f"\n{len(failures)} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
