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
   exit 1, and is never counted as killed. So is a run whose transcript
   reports another `WIDTH`, for the baseline and for matching and
   mismatching mutants alike.
8. A stale table (an anchor found zero or two times, a no-op edit, a
   duplicate name) -> exit 1 before anything simulates.
9. A copy of the unmodified design that is not clean -> exit 1 and no mutant
   is run: a kill could not be attributed to the edit.
10. `--only` runs the named subset; `--list` prints the table and simulates
    nothing; a `--work-dir` inside the design's directory is refused.
11. A run on the gate's own vectors says so; another seed, more cases than
    the gate draws, or a `WIDTH` the gate does not run is labelled
    exploratory. The exhaustive leg's vectors are the exhaustive CI sweep's
    own, whatever the seed and the count, and say so.
12. A temp dir inside the design's directory is refused before anything is
    created there: `$TMPDIR`, `$TEMP` or `$TMP` naming it (directly, through
    a symlink, or with `--work-dir` given too), and a `tempfile` default
    that resolves to it. A temp dir that merely *contains* the design is
    accepted. So is such a `--work-dir`, unless one of the entries the run
    would write under it is the design's directory, by name or by symlink, or
    already exists (it could hold a link to the design).
13. `--cases` below 1 is a usage error and simulates nothing: a mutant that
    ran no vector is neither killed nor shown to survive.
14. The exhaustive leg: each copy is also run through
    `cross_check_exhaustive_tb` at WIDTH=4 on the domain's 1,904 vectors, on
    the same `rtl_source` copy, in a build root separate from the randomized
    run at that WIDTH. The stub is asked for the exhaustive module with that
    count, and for the gate's module with `--cases`. A mutant the randomized
    legs leave clean is KILLED by a wrong result there; one they already
    killed runs the leg too and its kill count is reported. The unmodified copy that is wrong, at another WIDTH
    or incomplete on that leg alone is not clean, and no mutant runs. A
    mutant whose exhaustive leg is at another WIDTH or incomplete, matching
    or not, with an argument or without, is NO EVIDENCE. An argument that
    leg refutes is REFUTED. `--exhaustive-widths` names the WIDTHs (none: no
    exhaustive leg, and a survivor's hint says so); a WIDTH without an
    exhaustive testbench, or the same leg twice, is a usage error.
    `--skip-exhaustive-after-kill` opts in to leaving the exhaustive legs out
    for a killed mutant, and the output says they did not run.
15. Each leg's transcript is read once (issue #840): the first wrong vector a
    kill report names is the one the counting scan kept
    (`run_width(..., include_first_mismatch=True)`), not a second pass over
    the file. The reader is counted during case 3's first run, which has
    copies wrong on every leg and on one leg only, and the runner is read
    statically: it imports no reader and calls none.

Usage: python3 verification/test_mutation_check.py
Exit codes: 0 all pass, 1 otherwise.
"""

from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from unittest import mock

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import _repo_utils  # noqa: E402
import cross_check  # noqa: E402
import mutation_check  # noqa: E402
from _check import check, failures  # noqa: E402
from _exec_stub import write_executable  # noqa: E402
from mutation_check import Mutant  # noqa: E402

# A `klt` that answers `--version`, then for `functional-verification` reads
# the request from the `-o` run dir, logs which source, testbench module and
# vector count it was handed, and answers per the marker in that source at
# the request's WIDTH -- `STUB:<behaviour>:<widths>` under any module,
# `STUBX:<behaviour>:<widths>` under the exhaustive module only:
#
#   kill       complete transcript with wrong results, failing envelope, exit 3
#   stop       one clean row then stop (a testbench that raised early, e.g. a
#              `done` timeout): failing envelope, exit 3, no wrong result
#   shortpass  every row clean but the last one missing, passing envelope,
#              exit 0 (an incomplete transcript under a passing klt)
#   noverdict  nothing on stdout, klt's error envelope on stderr, exit 2 (a
#              design that does not compile)
#   width      as (none), but every row reports WIDTH=16
#   widthkill  as `kill`, but every row reports WIDTH=16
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
module = request["testbench"]["module"]
source = request["sources"][0]
text = open(source).read()
cases = int(os.environ["CROSS_CHECK_CASES"])
with open(os.environ["STUB_REQUEST_LOG"], "a") as log:
    log.write(json.dumps({"width": width, "source": source, "module": module,
                          "cases": cases, "run_dir": out_dir}) + "\n")

behaviour = "pass"
for tag, name, widths in re.findall(r"(STUBX?):(\w+):([\d,]+)", text):
    if str(width) in widths.split(",") and (
            tag == "STUB" or module == "cross_check_exhaustive_tb"):
        behaviour = name

if behaviour == "noverdict":
    sys.stderr.write(json.dumps({"schema_version": 1, "error": {
        "command": "functional-verification",
        "message": "STUB-COMPILE-ERROR: syntax error"}}))
    sys.exit(2)

rows = {"stop": 1, "shortpass": cases - 1}.get(behaviour, cases)
reported = 16 if behaviour in ("width", "widthkill") else width
with open(os.environ["CROSS_CHECK_TRANSCRIPT"], "w") as f:
    for i in range(rows):
        wrong = behaviour in ("kill", "widthkill") and i >= 2
        f.write(json.dumps({"width": reported, "case": i, "base": 3, "exp": 5,
                            "mod": 7, "got": 0 if wrong else 5, "want": 5}) + "\n")

envelope = {
    "schema_version": 1, "engine": "icarus", "hdl_toplevel": "modexp",
    "testbench": module, "coverage": None, "trace": None,
    "environment": {}, "test_count": 1, "skipped_count": 0,
}
test = {"name": module + ".test_cross_check"}
if behaviour in ("pass", "width", "shortpass"):
    envelope.update({"status": "pass", "passed_count": 1, "failed_count": 0,
                     "tests": [dict(test, status="passed")]})
    print(json.dumps(envelope))
    sys.exit(0)
envelope.update({"status": "fail", "passed_count": 0, "failed_count": 1,
                 "tests": [dict(test, status="failed",
                                error_type="AssertionError" if behaviour == "kill" else "RuntimeError",
                                error_message="STUB-" + behaviour.upper() + "-MESSAGE")]})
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
# Wrong under the exhaustive testbench only: the randomized legs see nothing.
XKILL = Mutant("xkill", "fixture: wrong under the exhaustive testbench only", "ANCHOR-A",
               "STUBX:kill:4")
XREFUTED = Mutant("xrefuted",
                  "fixture: claimed equivalent, wrong under the exhaustive testbench only",
                  "ANCHOR-A", "STUBX:kill:4",
                  equivalent="fixture argument the exhaustive leg refutes")

# The two testbench modules a request can name, and the exhaustive domain's
# size at WIDTH=4 and 5, as the harness must ask for them.
GATE_TB = cross_check.TESTBENCH_SOURCE.stem
EXHAUSTIVE_TB = cross_check.EXHAUSTIVE_TESTBENCH_SOURCE.stem
DOMAIN_4 = cross_check.exhaustive_case_count(4)
DOMAIN_5 = cross_check.exhaustive_case_count(5)
# What a copy runs under `ARGS` and the default --exhaustive-widths: the two
# randomized legs, then the exhaustive WIDTH=4 leg.
DEFAULT_LEGS = [(GATE_TB, 4, 5), (GATE_TB, 6, 5), (EXHAUSTIVE_TB, 4, DOMAIN_4)]
RANDOMIZED_LEGS = [(GATE_TB, 4, 5), (GATE_TB, 6, 5)]


class Fixture:
    """One temp dir holding a fixture design, the stub tools and a scratch
    dir the harness's own temp work dir lands in; `run()` calls
    `mutation_check.main()` in-process against it and captures stdout."""

    def __init__(self, tmp: Path, rtl_text: str = FIXTURE_RTL) -> None:
        self.tmp = tmp
        self.rtl_dir = tmp / "design" / "rtl"
        self.rtl_dir.mkdir(parents=True)
        self.rtl = self.rtl_dir / "modexp.v"
        self.rtl.write_bytes(rtl_text.encode("utf-8"))
        self.rtl_bytes = self.rtl.read_bytes()
        self.scratch = tmp / "scratch"
        self.scratch.mkdir()
        self.stub_bin = tmp / "stub-bin"
        for name, text in (("klt", STUB_KLT), ("iverilog", STUB_IVERILOG)):
            write_executable(self.stub_bin / name, text)
        self.log = tmp / "requests.jsonl"
        self.tempfile_asked = False

    def run(
        self,
        argv: list[str],
        mutants: tuple[Mutant, ...],
        *,
        tempdir: Path | None = None,
        temp_env: dict[str, str] | None = None,
    ) -> tuple[int, str]:
        """Call `mutation_check.main()` and return its exit code and output.

        The default work dir lands in `self.scratch`: `tempfile.tempdir` is
        pointed there, or at `tempdir` when given. `temp_env` instead leaves
        `tempfile` unresolved, as it is in a fresh process, with exactly the
        given `$TMPDIR` / `$TEMP` / `$TMP` in the environment;
        `self.tempfile_asked` then says whether the run made `tempfile`
        pick a directory (which it does by creating a file in a candidate).
        """
        self.log.write_text("")
        overrides = {
            # `$KLT` pins the stub: `resolve_klt()` otherwise prefers a klt
            # beside the running interpreter (an in-checkout `.venv`).
            "KLT": str(self.stub_bin / "klt"),
            "PATH": f"{self.stub_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "STUB_REQUEST_LOG": str(self.log),
        }
        out = io.StringIO()
        with mock.patch.object(tempfile, "tempdir", None), \
                mock.patch.dict(os.environ, overrides):
            try:
                if temp_env is None:
                    tempfile.tempdir = str(self.scratch if tempdir is None else tempdir)
                else:
                    for var in mutation_check.TEMP_DIR_VARS:
                        os.environ.pop(var, None)
                    # Applied inside the active patch: `patch.dict` does not
                    # unwind a mapping that fails while it is being entered.
                    os.environ.update(temp_env)
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    try:
                        rc = mutation_check.main(argv, mutants=mutants, rtl_source=self.rtl)
                    except SystemExit as exc:  # argparse / FATAL exits
                        rc = exc.code if isinstance(exc.code, int) else 1
            finally:
                self.tempfile_asked = temp_env is not None and tempfile.tempdir is not None
        return rc, out.getvalue()

    def requests(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines() if line]

    def work_roots(self) -> list[Path]:
        return sorted(self.scratch.glob("modexp-mutation-check-*"))


def legs_of(reqs: list[dict], name: str) -> list[tuple[str, int, int]]:
    """`(testbench module, WIDTH, vectors)` of each run of the copy `name`
    in `reqs`, in order, as the stub was handed it."""
    return [
        (r["module"], r["width"], r["cases"])
        for r in reqs
        if f"/{name}/" in r["source"]
    ]


@contextlib.contextmanager
def fixture(rtl_text: str = FIXTURE_RTL):
    with tempfile.TemporaryDirectory() as tmp:
        yield Fixture(Path(tmp), rtl_text)


def _lines(path: Path) -> int:
    """How many transcript rows `path` holds."""
    with open(path, encoding="utf-8") as f:
        return sum(1 for line in f if line.strip())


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
        check(f"{mutant.name}: a single edit (same line count or one statement dropped)",
              changed >= 1 and abs(len(source.splitlines()) - len(edited.splitlines())) <= 1,
              f"{changed} lines differ")


def test_all_killed_exits_0() -> None:
    real_reader = _repo_utils.read_transcript
    reads: list[Path] = []

    def counting_reader(path, **kwargs):
        reads.append(Path(path))
        return real_reader(path, **kwargs)

    with fixture() as fx:
        _repo_utils.read_transcript = counting_reader
        try:
            rc, out = fx.run(ARGS, (KILL_BOTH, KILL_SIX))
        finally:
            _repo_utils.read_transcript = real_reader
        check("all killed: exit 0", rc == 0, out[-600:])
        check("all killed: RESULT: PASS", "RESULT: PASS" in out, out[-300:])
        check("all killed: both mutants reported KILLED",
              "kill-both: KILLED" in out and "kill-six: KILLED" in out, out[-600:])
        check("all killed: per-leg counts printed",
              "WIDTH=4 randomized: 3/5 wrong" in out and "WIDTH=6 randomized: 3/5 wrong" in out
              and "WIDTH=4 randomized: 5/5 match" in out, out[-1200:])
        first_wrong = "first at case 2: modexp(base=3, exp=5, mod=7) got 0, want 5"
        both, _, six = out.partition("] kill-both: ")[2].partition("] kill-six: ")
        check("one read: every killed leg of kill-both names its first wrong vector",
              both.count(first_wrong) == 3, out[-1500:])
        check("one read: the one killed leg of kill-six names its first wrong vector",
              six.count(first_wrong) == 1, out[-1500:])
        check("all killed: the unmodified copy is run first and is clean",
              "baseline (unmodified copy): CLEAN" in out, out[:1200])
        check("all killed: the unmodified copy is clean on the exhaustive leg too",
              "WIDTH=4 randomized: 5/5 match" in out[:1200]
              and f"WIDTH=4 exhaustive: {DOMAIN_4}/{DOMAIN_4} match" in out[:1200], out[:1200])
        check("all killed: summary counts",
              "2 mutants -- 2 killed, 0 documented equivalent, 0 survived" in out, out[-300:])
        check("the original design is byte-unchanged", fx.rtl.read_bytes() == fx.rtl_bytes)
        check("the design's directory gained no file",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"])
        reqs = fx.requests()
        check("baseline and both mutants simulated, 3 legs each",
              len(reqs) == 9, str(len(reqs)))
        transcripts = [Path(r["run_dir"]).parent / f"width-{r['width']}.jsonl" for r in reqs]
        check("one read: the reader ran exactly once per transcript",
              Counter(reads) == Counter(transcripts), str(Counter(reads)))
        check("every simulated source is outside the design's directory",
              all(fx.rtl_dir not in Path(r["source"]).parents for r in reqs), str(reqs))
        check("the first source simulated is the unmodified copy",
              "/baseline/" in reqs[0]["source"], reqs[0]["source"])
        check("the unmodified copy runs the gate's legs, then the exhaustive WIDTH=4 leg",
              legs_of(reqs, "baseline") == DEFAULT_LEGS, str(legs_of(reqs, "baseline")))
        check("a mutant a randomized leg killed runs the exhaustive leg too",
              legs_of(reqs, "kill-both") == DEFAULT_LEGS
              and legs_of(reqs, "kill-six") == DEFAULT_LEGS,
              str(legs_of(reqs, "kill-both") + legs_of(reqs, "kill-six")))
        check("its exhaustive kill count is reported, no leg skipped",
              f"WIDTH=4 exhaustive: {DOMAIN_4 - 2}/{DOMAIN_4} wrong" in out
              and "not run" not in out, out[-1500:])
        roots = fx.work_roots()
        check("green run removes its work dir", roots == [], str(roots))
        check("pinned seed, gate widths, <= 500 cases: randomized legs are the gate's own vectors",
              "a kill here is a kill by `npm run test`" in out and "EXPLORATORY" not in out,
              out[:1200])
        sweep_kill = ("a kill here is a kill by the exhaustive CI sweep "
                      "(`cross_check.py --exhaustive`)")
        check("the exhaustive leg is labelled as the exhaustive CI sweep's own vectors",
              sweep_kill in out and f"{DOMAIN_4} at WIDTH=4" in out, out[:1200])
        for label, extra in (("another seed", ["--seed", "1"]),
                             ("more cases than the gate draws", ["--cases", "501"]),
                             ("a WIDTH the gate does not run", ["--widths", "5"])):
            rc, out = fx.run([*ARGS, *extra], (KILL_BOTH,))
            check(f"{label}: the randomized legs are labelled EXPLORATORY",
                  "EXPLORATORY" in out and "a kill here is a kill by `npm run test`" not in out,
                  out[:1200])
            check(f"{label}: the exhaustive leg keeps its own label",
                  sweep_kill in out, out[:1200])


def test_edit_after_the_opening_read_is_detected() -> None:
    """The starting digest names the bytes the run was built from, so an edit
    landing right after they are read fails the final disk check."""
    real_read_bytes = Path.read_bytes
    with fixture() as fx:
        edited = []

        def read_then_edit(path):
            data = real_read_bytes(path)
            if path == fx.rtl and not edited:
                edited.append(path)
                path.write_bytes(data + b"\n")
            return data

        with mock.patch.object(Path, "read_bytes", read_then_edit):
            rc, out = fx.run(ARGS, (KILL_BOTH,))
        started = f"sha256:{hashlib.sha256(fx.rtl_bytes).hexdigest()}"
        ended = f"sha256:{hashlib.sha256(real_read_bytes(fx.rtl)).hexdigest()}"
        check("edit after read: the temporary RTL was edited", edited == [fx.rtl], str(edited))
        check("edit after read: exit 1", rc == 1, out[-600:])
        check("edit after read: the banner identifies the bytes that were read",
              f"({started})" in out, out[:1200])
        check("edit after read: the change is reported with both digests",
              f"changed during the run ({started} -> {ended})" in out, out[-600:])
        check("edit after read: RESULT: FAIL", "RESULT: FAIL" in out, out[-300:])


def test_survivor_exits_1_and_keeps_evidence() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (KILL_BOTH, SURVIVOR))
        check("survivor: exit 1", rc == 1, out[-600:])
        check("survivor: RESULT: FAIL", "RESULT: FAIL" in out, out[-300:])
        check("survivor: named SURVIVED", "survivor: SURVIVED" in out, out[-600:])
        check("survivor: the killed mutant still reads KILLED", "kill-both: KILLED" in out)
        check("survivor: it ran the exhaustive leg, which saw nothing either",
              "WIDTH=4 randomized: 5/5 match" in out and "WIDTH=6 randomized: 5/5 match" in out
              and f"WIDTH=4 exhaustive: {DOMAIN_4}/{DOMAIN_4} match" in out, out[-1500:])
        check("survivor: summary counts",
              "2 mutants -- 1 killed, 0 documented equivalent, 1 survived" in out, out[-300:])
        roots = fx.work_roots()
        check("survivor: work dir kept", len(roots) == 1, str(roots))
        if len(roots) == 1:
            kept = roots[0] / "survivor"
            check("survivor: mutated copy kept",
                  (kept / "modexp.v").is_file()
                  and "RENAMED-A" in (kept / "modexp.v").read_text())
            check("survivor: both WIDTH=4 transcripts kept, in separate build roots",
                  (kept / "randomized" / "width-4.jsonl").is_file()
                  and (kept / "exhaustive" / "width-4.jsonl").is_file(),
                  str(sorted(p.name for p in kept.iterdir())))
            check("survivor: the exhaustive transcript is the whole domain, "
                  "the randomized one the sample",
                  _lines(kept / "exhaustive" / "width-4.jsonl") == DOMAIN_4
                  and _lines(kept / "randomized" / "width-4.jsonl") == 5)
            check("survivor: both klt run dirs kept",
                  (kept / "randomized" / "klt-width4" / "request.json").is_file()
                  and (kept / "exhaustive" / "klt-width4" / "request.json").is_file())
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
        reqs = fx.requests()
        check("documented equivalent: the argument held on the exhaustive leg as well",
              f"WIDTH=4 exhaustive: {DOMAIN_4}/{DOMAIN_4} match" in out
              and legs_of(reqs, "equivalent") == DEFAULT_LEGS,
              str(legs_of(reqs, "equivalent")))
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


def test_wrong_width_is_no_evidence() -> None:
    args = ["--widths", "4", "--cases", "5"]
    for behaviour in ("width", "widthkill"):
        with fixture(FIXTURE_RTL + f"// STUB:{behaviour}:4\n") as fx:
            rc, out = fx.run(args, (EQUIVALENT,))
            check(f"baseline {behaviour}: not clean, exit 1",
                  rc == 1 and "baseline (unmodified copy): NOT CLEAN" in out, out[-900:])
            check(f"baseline {behaviour}: width diagnostic printed",
                  "WRONG WIDTH" in out and "reports width 16, expected width 4" in out,
                  out[-900:])
            reqs = fx.requests()
            check(f"baseline {behaviour}: no mutant run (the baseline's 2 WIDTH=4 legs only)",
                  len(reqs) == 2
                  and all("/baseline/" in r["source"] for r in reqs),
                  str(reqs))
        for equivalent in (None, "fixture argument"):
            mutant = Mutant("off-width", "fixture: elaborated at another width",
                            "ANCHOR-A", f"STUB:{behaviour}:4", equivalent=equivalent)
            label = f"mutant {behaviour}, equivalent={equivalent is not None}"
            with fixture() as fx:
                rc, out = fx.run(args, (mutant,))
                check(f"{label}: NO EVIDENCE, exit 1",
                      rc == 1 and "off-width: NO EVIDENCE" in out, out[-900:])
                check(f"{label}: counted as neither killed nor equivalent",
                      "0 killed, 0 documented equivalent, 0 survived, 1 without evidence" in out,
                      out[-900:])
                check(f"{label}: width diagnostic printed",
                      "reports width 16, expected width 4" in out, out[-900:])


def test_exhaustive_legs() -> None:
    with fixture() as fx:
        rc, out = fx.run(ARGS, (XKILL,))
        check("exhaustive-only kill: exit 0", rc == 0, out[-900:])
        check("exhaustive-only kill: KILLED, with the first wrong vector named",
              "xkill: KILLED" in out
              and f"WIDTH=4 exhaustive: {DOMAIN_4 - 2}/{DOMAIN_4} wrong, first at case 2" in out,
              out[-900:])
        check("exhaustive-only kill: the randomized legs saw nothing",
              "WIDTH=4 randomized: 5/5 match" in out and "WIDTH=6 randomized: 5/5 match" in out,
              out[-900:])
        check("exhaustive-only kill: summary counts",
              "1 mutants -- 1 killed, 0 documented equivalent, 0 survived" in out, out[-300:])
        reqs = fx.requests()
        check("exhaustive module selection: the gate's testbench for --cases vectors, "
              "then the exhaustive one for the whole domain, for each copy",
              legs_of(reqs, "baseline") == DEFAULT_LEGS and legs_of(reqs, "xkill") == DEFAULT_LEGS,
              str(legs_of(reqs, "baseline") + legs_of(reqs, "xkill")))
        sources = [r["source"] for r in reqs if "/xkill/" in r["source"]]
        check("alternate source: every leg of a mutant elaborates its own copy, "
              "the exhaustive leg included",
              len(sources) == 3 and len(set(sources)) == 1 and "/xkill/" in sources[0],
              str(sources))
        roots = fx.work_roots()
        check("a green run leaves no work dir", roots == [], str(roots))

    # Separate artifacts: the two WIDTH=4 legs of one copy each write their own
    # request, run dir and transcript under that copy.
    with fixture() as fx:
        kept = (fx.scratch / "kept").resolve()
        rc, out = fx.run([*ARGS, "--work-dir", str(kept)], (XKILL,))
        check("separate artifacts: exit 0", rc == 0, out[-600:])
        for name in ("baseline", "xkill"):
            copy = kept / name
            ran = {}
            for mode in ("randomized", "exhaustive"):
                request = json.loads((copy / mode / "klt-width4" / "request.json").read_text())
                rows = (copy / mode / "width-4.jsonl").read_text().splitlines()
                ran[mode] = (request["testbench"]["module"], request["sources"][0], len(rows))
            check(f"separate artifacts: {name}'s randomized WIDTH=4 run asked for the gate's "
                  "testbench on the copy, with --cases vectors",
                  ran["randomized"] == (GATE_TB, str(copy / "modexp.v"), 5), str(ran))
            check(f"separate artifacts: {name}'s exhaustive WIDTH=4 run asked for the exhaustive "
                  "testbench on the same copy, with the whole domain",
                  ran["exhaustive"] == (EXHAUSTIVE_TB, str(copy / "modexp.v"), DOMAIN_4), str(ran))

    # The unmodified copy must be clean on every leg. A fault only the
    # exhaustive leg can see makes it NOT CLEAN, and no mutant runs.
    for label, marker, needle in (
        ("wrong", "STUBX:kill:4",
         f"WIDTH=4 exhaustive: {DOMAIN_4 - 2}/{DOMAIN_4} wrong"),
        ("elaborated at another WIDTH", "STUBX:width:4",
         "WIDTH=4 exhaustive: no usable verdict"),
        ("incomplete under a passing klt", "STUBX:shortpass:4",
         "WIDTH=4 exhaustive: no usable verdict"),
    ):
        with fixture(FIXTURE_RTL + f"// {marker}\n") as fx:
            rc, out = fx.run(ARGS, (KILL_BOTH,))
            check(f"baseline {label} on the exhaustive leg only: NOT CLEAN, exit 1",
                  rc == 1 and "baseline (unmodified copy): NOT CLEAN" in out, out[-900:])
            check(f"baseline {label} on the exhaustive leg only: "
                  "its randomized legs still read clean",
                  "WIDTH=4 randomized: 5/5 match" in out and "WIDTH=6 randomized: 5/5 match" in out,
                  out[:1500])
            check(f"baseline {label} on the exhaustive leg only: "
                  "the exhaustive leg names the cause",
                  needle in out and f"WIDTH=4 exhaustive: {DOMAIN_4}/{DOMAIN_4} match" not in out,
                  out[:1500])
            reqs = fx.requests()
            check(f"baseline {label} on the exhaustive leg only: no mutant run",
                  len(reqs) == 3
                  and all("/baseline/" in r["source"] for r in reqs),
                  str(reqs))

    # A mutant whose exhaustive leg is at another WIDTH or incomplete is NO
    # EVIDENCE -- never a survivor, never a documented equivalent -- with an
    # argument or without.
    for label, marker, needle in (
        ("at another WIDTH", "STUBX:width:4", "reports width 16, expected width 4"),
        ("incomplete", "STUBX:shortpass:4",
         f"transcript has {DOMAIN_4 - 1} vectors, expected {DOMAIN_4}"),
    ):
        for equivalent in (None, "fixture argument"):
            mutant = Mutant("x-inconclusive", f"fixture: exhaustive leg {label}", "ANCHOR-A",
                            marker, equivalent=equivalent)
            with fixture() as fx:
                rc, out = fx.run(ARGS, (mutant,))
                check(f"mutant whose exhaustive leg is {label}, argument={equivalent is not None}: "
                      "NO EVIDENCE, exit 1",
                      rc == 1 and "x-inconclusive: NO EVIDENCE" in out, out[-900:])
                check(f"mutant whose exhaustive leg is {label}, argument={equivalent is not None}: "
                      "the diagnostic is printed",
                      needle in out, out[-900:])
                check(f"mutant whose exhaustive leg is {label}, argument={equivalent is not None}: "
                      "counted as neither killed, survived nor equivalent",
                      "0 killed, 0 documented equivalent, 0 survived, 1 without evidence" in out,
                      out[-300:])
                roots = fx.work_roots()
                check(f"mutant whose exhaustive leg is {label}, argument={equivalent is not None}: "
                      "its artifacts kept",
                      len(roots) == 1
                      and (roots[0] / "x-inconclusive" / "exhaustive" / "width-4.jsonl").is_file(),
                      str(roots))

    with fixture() as fx:
        rc, out = fx.run(ARGS, (XREFUTED,))
        check("an argument the exhaustive leg alone refutes: REFUTED, exit 1",
              rc == 1 and "xrefuted: REFUTED" in out, out[-900:])
        check("an argument the exhaustive leg alone refutes: counted as neither",
              "1 mutants -- 0 killed, 0 documented equivalent, 0 survived, 0 without evidence, "
              "1 with a refuted equivalence argument" in out, out[-300:])

    # By default a kill on one exhaustive leg does not stop the next.
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--exhaustive-widths", "4", "5"], (XKILL,))
        check("a kill on an exhaustive leg still runs the next exhaustive leg",
              rc == 0 and len(legs_of(fx.requests(), "xkill")) == len(DEFAULT_LEGS) + 1
              and "not run" not in out, out[-900:])

    # --skip-exhaustive-after-kill opts in to the skip, after a kill on a
    # randomized or an earlier exhaustive leg, and says so.
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--skip-exhaustive-after-kill"], (KILL_BOTH, KILL_SIX))
        reqs = fx.requests()
        check("--skip-exhaustive-after-kill: a killed mutant runs no exhaustive leg",
              rc == 0 and legs_of(reqs, "kill-both") == RANDOMIZED_LEGS
              and legs_of(reqs, "kill-six") == RANDOMIZED_LEGS
              and legs_of(reqs, "baseline") == DEFAULT_LEGS,
              str(reqs))
        check("--skip-exhaustive-after-kill: each skipped leg is reported, once per mutant",
              out.count("WIDTH=4 exhaustive: not run: an earlier leg already recorded "
                        "a wrong result") == 2, out[-1500:])
    with fixture() as fx:
        rc, out = fx.run(
            [*ARGS, "--exhaustive-widths", "4", "5", "--skip-exhaustive-after-kill"], (XKILL,))
        check("--skip-exhaustive-after-kill: an exhaustive kill skips the next exhaustive leg",
              rc == 0 and legs_of(fx.requests(), "xkill") == DEFAULT_LEGS
              and "WIDTH=5 exhaustive: not run: an earlier leg already recorded "
              "a wrong result" in out,
              out[-900:])

    # --exhaustive-widths selects the exhaustive legs; none means none.
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--exhaustive-widths"], (SURVIVOR,))
        reqs = fx.requests()
        check("--exhaustive-widths with no WIDTH: no exhaustive leg runs",
              rc == 1 and legs_of(reqs, "baseline") == RANDOMIZED_LEGS
              and legs_of(reqs, "survivor") == RANDOMIZED_LEGS,
              str(reqs))
        check("--exhaustive-widths with no WIDTH: the header says so",
              "exhaustive legs: none" in out, out[:900])
        check("--exhaustive-widths with no WIDTH: a survivor's hint says no exhaustive leg ran",
              "survivor: SURVIVED" in out
              and "No exhaustive leg ran: --exhaustive-widths names none." in out, out[-900:])
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--exhaustive-widths", "5", "4"], (EQUIVALENT,))
        reqs = fx.requests()
        check("--exhaustive-widths 5 4: each WIDTH runs the exhaustive testbench for its own "
              "domain size, in the order given",
              rc == 0 and legs_of(reqs, "equivalent") == [
                  *RANDOMIZED_LEGS, (EXHAUSTIVE_TB, 5, DOMAIN_5), (EXHAUSTIVE_TB, 4, DOMAIN_4)],
              str(legs_of(reqs, "equivalent")))
    for label, extra in (
        ("a WIDTH without an exhaustive testbench", ["--exhaustive-widths", "6"]),
        ("the same exhaustive leg twice", ["--exhaustive-widths", "4", "4"]),
        ("the same randomized leg twice", ["--widths", "4", "6", "4"]),
    ):
        with fixture() as fx:
            rc, out = fx.run([*ARGS, *extra], (KILL_BOTH,))
            check(f"{label}: a usage error", rc == 2 and "usage:" in out, out[-400:])
            reqs = fx.requests()
            check(f"{label}: nothing simulated", reqs == [], str(reqs))
            roots = fx.work_roots()
            check(f"{label}: no work dir created", roots == [], str(roots))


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
            reqs = fx.requests()
            check(f"stale table ({label}): nothing simulated", reqs == [],
                  str(reqs))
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
        reqs = fx.requests()
        check("dirty baseline: only the baseline simulated",
              all("/baseline/" in r["source"] for r in reqs), str(reqs))
        check("dirty baseline: the unmodified copy still ran every leg, "
              "the exhaustive one after the kill",
              legs_of(reqs, "baseline") == DEFAULT_LEGS, str(legs_of(reqs, "baseline")))
        roots = fx.work_roots()
        check("dirty baseline: its artifacts are kept",
              len(roots) == 1 and (roots[0] / "baseline").is_dir(), str(roots))


def test_only_list_and_work_dir() -> None:
    with fixture() as fx:
        rc, out = fx.run([*ARGS, "--only", "kill-six"], (KILL_BOTH, SURVIVOR, KILL_SIX))
        check("--only: runs the named subset (the survivor is skipped) -> exit 0",
              rc == 0 and "kill-six: KILLED" in out and "survivor" not in out, out[-600:])
        reqs = fx.requests()
        check("--only: baseline (3 legs) + 1 mutant, 3 legs each",
              len(reqs) == 6, str(len(reqs)))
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
              and (kept / "baseline" / "randomized" / "width-4.jsonl").is_file()
              and (kept / "baseline" / "exhaustive" / "width-4.jsonl").is_file(), out[-400:])
        check("--work-dir: the kept unmodified copy is byte-identical to the design",
              (kept / "baseline" / "modexp.v").read_bytes() == fx.rtl_bytes)
        rc, out = fx.run([*ARGS, "--work-dir", str(fx.rtl_dir / "scratch")], (KILL_BOTH,))
        check("--work-dir inside the design's directory is refused",
              rc == 1 and "FATAL" in out and fx.requests() == [], out[-400:])
        check("--work-dir inside the design's directory writes nothing there",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"])


def test_write_locations_inside_the_design_are_refused() -> None:
    # The table holds a survivor, so a run that went ahead would keep its
    # work dir, and the listing of the design's directory would show it.
    table = (KILL_BOTH, SURVIVOR)

    def refused(label: str, fx: Fixture, rc: int, out: str, named: str) -> None:
        check(f"{label}: exit 1, FATAL names {named}",
              rc == 1 and "FATAL" in out and named in out, out[-400:])
        reqs = fx.requests()
        check(f"{label}: nothing simulated", reqs == [], str(reqs))
        listing = sorted(p.name for p in fx.rtl_dir.iterdir())
        check(f"{label}: the design's directory gained no file",
              listing == ["modexp.v"], str(listing))
        check(f"{label}: the design is byte-unchanged", fx.rtl.read_bytes() == fx.rtl_bytes)

    # Python's tempfile and Icarus each read all three variables, in
    # different orders, so each is refused on its own.
    for var in mutation_check.TEMP_DIR_VARS:
        with fixture() as fx:
            rc, out = fx.run(ARGS, table, temp_env={var: str(fx.rtl_dir)})
            refused(f"${var} is the design's directory", fx, rc, out, f"${var} (")
            check(f"${var} is the design's directory: refused before tempfile probes it",
                  not fx.tempfile_asked)
    with fixture() as fx:
        link = fx.scratch / "tmp-link"
        link.symlink_to(fx.rtl_dir, target_is_directory=True)
        rc, out = fx.run(ARGS, table, temp_env={"TMPDIR": str(link)})
        refused("$TMPDIR is a symlink to the design's directory", fx, rc, out, "$TMPDIR (")
    with fixture() as fx:
        # The simulator's scratch files follow the environment, not --work-dir.
        kept = fx.scratch / "kept"
        rc, out = fx.run([*ARGS, "--work-dir", str(kept)], table,
                         temp_env={"TMP": str(fx.rtl_dir / "sub")})
        refused("--work-dir outside, $TMP below the design's directory", fx, rc, out, "$TMP (")
        check("--work-dir outside, $TMP below the design's directory: work dir not created",
              not kept.exists())
    with fixture() as fx:
        # No variable names it: tempfile itself resolves to the directory.
        rc, out = fx.run(ARGS, table, tempdir=fx.rtl_dir)
        refused("tempfile's default is the design's directory", fx, rc, out, "temp dir")

    with fixture() as fx:
        # Only *inside* is refused. The fixture's root holds design/rtl.
        rc, out = fx.run(ARGS, (KILL_BOTH,), temp_env={"TMPDIR": str(fx.tmp)})
        check("$TMPDIR is a directory that contains the design: accepted, exit 0",
              rc == 0 and "kill-both: KILLED" in out, out[-600:])
        reqs = fx.requests()
        check("$TMPDIR contains the design: the work dir is made under $TMPDIR",
              len(reqs) == 6 and all(fx.tmp in Path(r["source"]).parents for r in reqs),
              str(reqs))
        check("$TMPDIR contains the design: no simulated source is inside the design's directory",
              all(fx.rtl_dir not in Path(r["source"]).parents for r in reqs), str(reqs))
        check("$TMPDIR contains the design: the design's directory gained no file",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"])
        check("fixture run under $TMPDIR: tempfile was asked", fx.tempfile_asked)
        try:
            fx.run(ARGS, (KILL_BOTH,), temp_env={"TEMP": "a\0b"})
            raised = False
        except ValueError:
            raised = True
        check("fixture run with a NUL in $TEMP: setup raises ValueError", raised)
        check("fixture run that failed in setup: the previous probe is not reported",
              not fx.tempfile_asked)

    # Each copy is written to `<work dir>/<name>/modexp.v`. A work dir that
    # contains the design is fine until one of those entries *is* the
    # design's directory: the mutant would then replace the design itself.
    with fixture() as fx:
        design = fx.rtl_dir.parent
        named = Mutant(fx.rtl_dir.name, "fixture: named like the design's directory",
                       "ANCHOR-A", "STUB:kill:4,6")
        rc, out = fx.run([*ARGS, "--work-dir", str(design)], (KILL_BOTH, named))
        refused("--work-dir entry named like the design's directory", fx, rc, out,
                repr(fx.rtl_dir.name))
        check("--work-dir entry named like the design's directory: no other entry written",
              sorted(p.name for p in design.iterdir()) == [fx.rtl_dir.name],
              str(sorted(p.name for p in design.iterdir())))
        rc, out = fx.run([*ARGS, "--work-dir", str(design), "--only", "kill-both"],
                         (KILL_BOTH, named))
        check("--work-dir contains the design, no entry collides: accepted, exit 0",
              rc == 0 and (design / "kill-both" / "modexp.v").is_file(), out[-600:])
        check("--work-dir contains the design: the design's directory gained no file",
              sorted(p.name for p in fx.rtl_dir.iterdir()) == ["modexp.v"]
              and fx.rtl.read_bytes() == fx.rtl_bytes)
    with fixture() as fx:
        reused = fx.scratch / "reused"
        reused.mkdir()
        (reused / "kill-both").symlink_to(fx.rtl_dir, target_is_directory=True)
        rc, out = fx.run([*ARGS, "--work-dir", str(reused)], (KILL_BOTH,))
        refused("--work-dir entry that is a symlink to the design's directory", fx, rc, out,
                "'kill-both'")

    # A reused work dir: an existing copy directory may hold a file linked to
    # the design. The run is refused and the design and old artifacts stay.
    with fixture() as fx:
        reused = fx.scratch / "reused-links"
        (reused / "kill-both").mkdir(parents=True)
        (reused / "kill-both" / "modexp.v").hardlink_to(fx.rtl)
        (reused / "kill-both" / "old.txt").write_text("prior")
        rc, out = fx.run([*ARGS, "--work-dir", str(reused)], (KILL_BOTH,))
        refused("--work-dir entry that already exists", fx, rc, out, "'kill-both'")
        check("--work-dir reuse: prior artifacts preserved",
              (reused / "kill-both" / "old.txt").read_text() == "prior")


def test_nonpositive_case_count_is_refused() -> None:
    # On an empty vector stream the unmodified copy reads "clean" and every
    # mutant "survives": a documented-equivalent mutant would then pass.
    with fixture() as fx:
        for count in ("0", "-1"):
            rc, out = fx.run(["--widths", "4", "6", "--cases", count], (EQUIVALENT,))
            check(f"--cases {count}: a usage error naming --cases",
                  rc == 2 and "--cases" in out and "at least 1" in out, out[-400:])
            reqs = fx.requests()
            check(f"--cases {count}: nothing simulated", reqs == [],
                  str(reqs))
            check(f"--cases {count}: no verdict printed",
                  "RESULT" not in out and "EQUIVALENT" not in out and "CLEAN" not in out,
                  out[-400:])
            roots = fx.work_roots()
            check(f"--cases {count}: no work dir created", roots == [], str(roots))
        rc, out = fx.run(["--widths", "4", "6", "--cases", "1"], (EQUIVALENT,))
        check("--cases 1: the smallest count runs and reports what it observed",
              rc == 0 and "WIDTH=4 randomized: 1/1 match" in out and len(fx.requests()) == 6,
              out[-900:])
        check("--cases 1: the exhaustive leg still runs the whole domain",
              f"WIDTH=4 exhaustive: {DOMAIN_4}/{DOMAIN_4} match" in out, out[-900:])


def test_runner_has_no_transcript_reader() -> None:
    tree = ast.parse(Path(mutation_check.__file__).read_text(encoding="utf-8"))
    from_repo_utils = {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "_repo_utils"
        for alias in node.names
    }
    check("one read: the runner takes no transcript reader from _repo_utils",
          "read_transcript" not in from_repo_utils, str(sorted(from_repo_utils)))
    called = {
        node.func.id if isinstance(node.func, ast.Name) else node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute))
    }
    check("one read: the runner calls no transcript reader",
          "read_transcript" not in called,
          str(sorted(name for name in called if "transcript" in name)))


def main() -> int:
    test_seam_points_the_request_at_an_alternate_source()
    test_committed_table_applies_to_committed_rtl()
    test_all_killed_exits_0()
    test_edit_after_the_opening_read_is_detected()
    test_survivor_exits_1_and_keeps_evidence()
    test_documented_equivalent_exits_0()
    test_refuted_equivalence_exits_1()
    test_no_evidence_is_not_a_kill()
    test_wrong_width_is_no_evidence()
    test_exhaustive_legs()
    test_stale_table_fails_before_simulating()
    test_dirty_baseline_runs_no_mutant()
    test_only_list_and_work_dir()
    test_write_locations_inside_the_design_are_refused()
    test_nonpositive_case_count_is_refused()
    test_runner_has_no_transcript_reader()
    if failures:
        print(f"\n{len(failures)} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
