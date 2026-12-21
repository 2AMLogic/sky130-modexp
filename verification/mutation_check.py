#!/usr/bin/env python3
"""Measure whether the bit-exact gate can fail: a seeded-mutant check of
rtl/modexp.v (issue #671).

`MUTANTS` is a short, hand-written table of single-edit faults. Each one is
applied to a temporary copy of the design -- never to `rtl/` -- and that copy
is run through the cross-check driver (`cross_check.run_width()`) on the
gate's own pinned randomized vector streams (`npm run test`), then, when no
randomized leg recorded a wrong result, on every in-domain vector at
`WIDTH=4` (the exhaustive sweep of `cross_check.py --exhaustive`;
`--exhaustive-every-mutant` runs it for every mutant). A mutant is KILLED
when a leg records at least one wrong result. Exit 0 only when every mutant
is killed or survives with a recorded equivalence argument. See
verification/README.md -> "Seeded-mutant check" for the procedure and how to
resolve a survivor.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

import cross_check  # noqa: E402
from _repo_utils import (  # noqa: E402
    DEFAULT_CASES,
    PINNED_BASE_SEED,
    REPO_ROOT,
    read_transcript,
    reexec_into_venv_if_needed,
    resolve_klt,
    sha256_of,
    width_seed,
)

RTL_SOURCE = cross_check.RTL_SOURCE

# The two smallest gate WIDTHs: the cheapest to simulate, and the ones whose
# vector streams reach the boundary cases (a result of 0, a sum of exactly m
# or 2m) most often per case.
DEFAULT_WIDTHS = (4, 6)

# The WIDTHs each copy is also run at exhaustively: every in-domain vector
# (base < mod, mod > 1, every exp) through the testbench the CI exhaustive
# sweep uses. WIDTH=4 is the smallest domain, 1,904 vectors, and the one the
# 500-case sample reaches least: 26% of it.
DEFAULT_EXHAUSTIVE_WIDTHS = (4,)

# A leg is one `WIDTH` of one copy in one vector mode. The randomized mode is
# the gate's own (`cross_check_tb.py`, a seeded sample); the exhaustive mode
# enumerates the input domain (`cross_check_exhaustive_tb.py`).
RANDOMIZED, EXHAUSTIVE = "randomized", "exhaustive"

# Sub-directory of a copy's work dir holding one mode's build root. The
# driver names its run dir and transcript by `WIDTH` alone, so the randomized
# and the exhaustive run at the same `WIDTH` need separate build roots, or
# the second would overwrite the first's transcript.
LEG_DIR = {RANDOMIZED: "randomized", EXHAUSTIVE: "exhaustive"}

# Name of the work-dir entry holding the copy of the unmodified design.
BASELINE = "baseline"

# The variables that name a temp dir. Python's `tempfile` reads them in this
# order and Icarus reads the same three in another (`TMP` first), so a run
# can write under any one of them.
TEMP_DIR_VARS = ("TMPDIR", "TEMP", "TMP")


@dataclass(frozen=True)
class Mutant:
    """One seeded fault: replace `old` with `new` in the design's text.

    `old` must occur exactly once in `rtl/modexp.v`, so a rewrite of the
    lines a mutant sits on fails the check (the table is stale) instead of
    silently dropping the mutant. `rationale` is the bug class the edit
    stands for, in one line. `equivalent` is set only for an edit that
    cannot change any result: it is the argument why, and the mutant is then
    required to *survive*.
    """

    name: str
    rationale: str
    old: str
    new: str
    equivalent: str | None = None


MUTANTS: tuple[Mutant, ...] = (
    Mutant(
        "drop-second-subtract",
        "reduction subtracts the modulus once where the sum needs it twice",
        old="(mm_sum >= mm_m2) ? (mm_sum - mm_m2)",
        new="(mm_sum >= mm_m2) ? (mm_sum - mm_m1)",
    ),
    Mutant(
        "narrow-mm-sum",
        "pre-reduction sum one bit too narrow (2p + b < 3m needs WIDTH+2 bits)",
        old="wire [WIDTH+1:0] mm_sum = mm_p2 + mm_add;",
        new="wire [WIDTH:0]   mm_sum = mm_p2 + mm_add;",
    ),
    # Survives every vector the gate draws at random (WIDTH 4, 6, 8 and 16)
    # and is killed by the exhaustive WIDTH=4 leg alone: modexp(6, 2, 9)
    # returns 9 instead of 0 under it. Not equivalent, so no argument.
    Mutant(
        "gt-for-ge-2m",
        "boundary comparison off by one: a sum of exactly 2m is under-reduced",
        old="(mm_sum >= mm_m2)",
        new="(mm_sum >  mm_m2)",
    ),
    Mutant(
        "gt-for-ge-m",
        "boundary comparison off by one: a sum of exactly m is left unreduced",
        old="(mm_sum >= mm_m1)",
        new="(mm_sum >  mm_m1)",
    ),
    Mutant(
        "multiply-on-clear-bit",
        "schedule runs the multiply phase even when the exponent bit is clear",
        old="if (exp_r[WIDTH-1]) begin",
        new="if (1'b1) begin",
    ),
    Mutant(
        "skip-multiply-on-set-bit",
        "schedule skips the multiply phase even when the exponent bit is set",
        old="if (exp_r[WIDTH-1]) begin",
        new="if (1'b0) begin",
    ),
    Mutant(
        "outer-one-short",
        "exponent counter ends one iteration early: the last exponent bit is dropped",
        old="outer    <= WIDTH[CW-1:0];",
        new="outer    <= WIDTH[CW-1:0] - 1'b1;",
    ),
    Mutant(
        "inner-one-short",
        "multiply counter ends one iteration early: the multiplier's last bit is dropped",
        old="j    <= WIDTH[CW-1:0];",
        new="j    <= WIDTH[CW-1:0] - 1'b1;",
    ),
    Mutant(
        "swap-square-mul-operands",
        "operand select swapped: SQUARE multiplies by the base, MUL squares",
        old="(mm_phase == MM_SQUARE) ? result : base_r;",
        new="(mm_phase == MM_SQUARE) ? base_r : result;",
    ),
    Mutant(
        "result-init-zero",
        "accumulator starts at 0 instead of 1",
        old="result   <= {{(WIDTH-1){1'b0}}, 1'b1};",
        new="result   <= {WIDTH{1'b0}};",
    ),
    Mutant(
        "narrow-mm-red",
        "reduced value declared WIDTH bits wide instead of WIDTH+2",
        old="wire [WIDTH+1:0] mm_red = (mm_sum >= mm_m2)",
        new="wire [WIDTH-1:0] mm_red = (mm_sum >= mm_m2)",
        equivalent=(
            "mm_red is read only as mm_red[WIDTH-1:0] (S_MM_RUN). The two "
            "comparisons that select the branch are self-determined and do "
            "not involve mm_red's width, and the low WIDTH bits of a "
            "subtraction depend only on the low WIDTH bits of its operands, "
            "so the narrower net drops bits nothing reads."
        ),
    ),
)


def table_problems(source: str, mutants: tuple[Mutant, ...], where: str = "the design") -> list[str]:
    """Why `mutants` cannot be run against `source`, one line per problem.

    Empty when every mutant has a usable, unique name, a rationale, an anchor
    that occurs exactly once and an edit that changes the text. Checked
    before anything simulates: a mutant that does not apply is not a
    survivor and not a kill, it is a stale table.
    """
    problems: list[str] = []
    seen: set[str] = set()
    for mutant in mutants:
        if mutant.name in seen:
            problems.append(f"duplicate mutant name {mutant.name!r}")
            continue
        seen.add(mutant.name)
        label = f"mutant {mutant.name!r}"
        if mutant.name == BASELINE:
            problems.append(f"{label}: name is reserved for the unmodified copy")
        elif not re.fullmatch(r"[a-z0-9][a-z0-9-]*", mutant.name):
            problems.append(f"{label}: name must match [a-z0-9][a-z0-9-]* (it names a work dir)")
        if not mutant.rationale.strip() or "\n" in mutant.rationale:
            problems.append(f"{label}: rationale must be one non-blank line")
        if mutant.equivalent is not None and not mutant.equivalent.strip():
            problems.append(f"{label}: equivalence argument is blank")
        count = source.count(mutant.old) if mutant.old else 0
        if count != 1:
            problems.append(
                f"{label}: anchor found {count} times in {where} (must occur "
                f"exactly once) -- re-seat it on the rewritten line: "
                f"{mutant.old.strip()[:80]!r}"
            )
        elif mutant.new == mutant.old:
            problems.append(f"{label}: the edit changes nothing (old == new)")
    return problems


def _inside(path: Path, directory: Path) -> bool:
    """Whether `path` is `directory` or lies below it. Both are resolved."""
    return path == directory or directory in path.parents


def write_location_problem(
    work_dir: Path | None, rtl_dir: Path, entries: list[str]
) -> str | None:
    """What would put this run's files inside `rtl_dir`, or None.

    `entries` are the names the run writes under its work dir, one per copy
    of the design. Checked before the run creates anything:

    - the directory `$TMPDIR`, `$TEMP` or `$TMP` names. `tempfile` tests a
      candidate by creating a file in it, and Icarus puts its scratch files
      there on every compile, whatever `--work-dir` says. The two read the
      variables in different orders, so one that points into the design's
      directory is refused whichever tool would have picked it;
    - an explicit `--work-dir`, and each entry under it. A work dir that
      contains the design is allowed, but an entry that is the design's
      directory -- by name, or as a symlink left in a reused work dir --
      would have its `modexp.v` replaced by a mutant. An entry that already
      exists is refused too: files inside it could be links to the design;
    - without `--work-dir`, the directory `tempfile` resolves to. That need
      not come from the environment: `tempfile.tempdir` may be set, and the
      current directory is its last resort. Asking is itself the probe
      above, which is why the variables are checked first. The work dir
      made there is new, so its entries cannot already point anywhere.
    """
    for var in TEMP_DIR_VARS:
        named = os.environ.get(var)
        if named and _inside(Path(named).resolve(), rtl_dir):
            return f"${var} ({named})"
    if work_dir is None:
        temp_parent = Path(tempfile.gettempdir()).resolve()
        return f"the default temp dir {temp_parent}" if _inside(temp_parent, rtl_dir) else None
    work_root = work_dir.resolve()
    if _inside(work_root, rtl_dir):
        return f"--work-dir {work_root}"
    for entry in entries:
        path = work_root / entry
        if _inside(path.resolve(), rtl_dir):
            return f"--work-dir {work_root}: its entry {entry!r}"
        if os.path.lexists(path):
            # Files inside it may be links to the design; writing through
            # them would truncate the design. Never reuse a copy directory.
            return f"--work-dir {work_root}: its entry {entry!r} already exists"
    return None


def _case_count(text: str) -> int:
    """`--cases`: at least one vector. With none, every transcript is
    complete and holds no wrong result, so the unmodified copy would read
    clean and every mutant a survivor, on no evidence."""
    try:
        count = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid int value: {text!r}") from None
    if count < 1:
        raise argparse.ArgumentTypeError(
            f"must be at least 1, got {count}: a mutant that ran no vector is "
            "neither killed nor shown to survive"
        )
    return count


WRONG, CLEAN, INCONCLUSIVE, SKIPPED = "wrong", "clean", "inconclusive", "skipped"

SKIPPED_AFTER_KILL = "not run: an earlier leg already recorded a wrong result"


def _leg_cases(mode: str, width: int, cases: int) -> int:
    """Vectors one leg must run: `cases` for a randomized leg, the whole
    input domain (`cross_check.exhaustive_case_count`) for an exhaustive one."""
    return cross_check.exhaustive_case_count(width) if mode == EXHAUSTIVE else cases


def _run_copy(
    name: str,
    text: bytes,
    *,
    legs: list[tuple[str, int]],
    cases: int,
    base_seed: int,
    work_root: Path,
    klt: str,
    skip_exhaustive_once_killed: bool = False,
) -> list[dict]:
    """Write `text` to `<work_root>/<name>/modexp.v` and run it through the
    cross-check driver once per `leg`, a `(mode, WIDTH)` pair, in the order
    given. A randomized leg runs the gate's own testbench on `cases` seeded
    vectors; an exhaustive leg runs `cross_check_exhaustive_tb.py` on the
    whole input domain at that `WIDTH`, as the CI exhaustive sweep does. Each
    mode builds under the copy in its own directory (`LEG_DIR`). Returns one
    result per leg:

    - `wrong`: the transcript records at least one result that differs from
      Python's `pow` -- the only state that counts as a kill.
    - `clean`: klt passed, the transcript is complete, no result differs.
    - `inconclusive`: anything else -- klt printed no verdict (the copy does
      not compile, a tool is missing), the testbench stopped without
      recording a wrong result, or the transcript does not show the requested
      `WIDTH` (whether or not its results match). Not evidence about the
      arithmetic check.
    - `skipped`: an exhaustive leg that did not run. With
      `skip_exhaustive_once_killed` an exhaustive leg is skipped once an
      earlier leg recorded a wrong result: a kill is a kill, and the
      exhaustive legs are the expensive ones, there to decide a copy the
      randomized legs leave undecided. The randomized legs always run. Never
      set for the unmodified copy, which must be clean on every leg.
    """
    copy_dir = work_root / name
    # Exclusive: an existing directory may hold links into the design.
    copy_dir.mkdir(parents=True, exist_ok=False)
    copy = copy_dir / "modexp.v"
    copy.write_bytes(text)
    results: list[dict] = []
    for mode, width in legs:
        if mode == EXHAUSTIVE and skip_exhaustive_once_killed and any(
            r["state"] == WRONG for r in results
        ):
            results.append(
                {"mode": mode, "width": width, "state": SKIPPED, "detail": [SKIPPED_AFTER_KILL]}
            )
            continue
        exhaustive = mode == EXHAUSTIVE
        expected = _leg_cases(mode, width, cases)
        try:
            summary = cross_check.run_width(
                width,
                expected,
                width_seed(base_seed, width),
                copy_dir / LEG_DIR[mode],
                klt,
                cross_check.EXHAUSTIVE_TESTBENCH_SOURCE.stem if exhaustive else None,
                rtl_source=copy,
            )
        except cross_check.CrossCheckError as exc:
            results.append(
                {"mode": mode, "width": width, "state": INCONCLUSIVE, "detail": [str(exc)]}
            )
            continue
        result: dict = {"mode": mode, "width": width, "expected": expected}
        # Checked first: a run elaborated at another width says nothing about
        # this one, whether its results match or differ (issue #676).
        if summary["width_error"] is not None:
            result.update(state=INCONCLUSIVE, detail=[f"WRONG WIDTH: {summary['width_error']}"])
        elif summary["mismatches"] > 0:
            first = read_transcript(summary["transcript_path"], example_limit=1)["examples"][0]
            result.update(
                state=WRONG,
                mismatches=summary["mismatches"],
                observed=summary["observed"],
                first=first,
            )
        elif summary["klt_pass"] and summary["transcript_error"] is None:
            result.update(state=CLEAN, observed=summary["observed"])
        else:
            detail = [f"klt status={summary['klt_status']!r}, no wrong result recorded"]
            if summary["transcript_error"] is not None:
                detail.append(f"incomplete: {summary['transcript_error']}")
            block = cross_check._failing_tests_block(summary["klt_failing_tests"])
            if block:
                detail.extend(block.splitlines())
            if summary["klt_stderr_tail"]:
                detail.extend(summary["klt_stderr_tail"].splitlines())
            result.update(state=INCONCLUSIVE, detail=detail)
        results.append(result)
    return results


def _describe(result: dict) -> list[str]:
    """Printable lines for one leg result."""
    head = f"WIDTH={result['width']} {result['mode']}: "
    if result["state"] == CLEAN:
        return [head + f"{result['observed']}/{result['expected']} match"]
    if result["state"] == WRONG:
        first = result["first"]
        return [
            head
            + f"{result['mismatches']}/{result['observed']} wrong, first at case "
            f"{first.get('case')}: modexp(base={first.get('base')}, "
            f"exp={first.get('exp')}, mod={first.get('mod')}) got "
            f"{first.get('got')}, want {first.get('want')}"
        ]
    if result["state"] == SKIPPED:
        return [head + result["detail"][0]]
    return [head + "no usable verdict", *("  " + line for line in result["detail"])]


def _states(results: list[dict]) -> str:
    """`killed` if any leg recorded a wrong result, `survived` if every leg
    is clean, else `no-evidence`. A leg that did not run is neither clean
    nor wrong, so a skip that did not follow a kill reads `no-evidence`."""
    if any(r["state"] == WRONG for r in results):
        return "killed"
    if all(r["state"] == CLEAN for r in results):
        return "survived"
    return "no-evidence"


def _print_table(mutants: tuple[Mutant, ...]) -> None:
    for mutant in mutants:
        print(f"{mutant.name}")
        print(f"    bug class: {mutant.rationale}")
        for line in mutant.old.splitlines():
            print(f"    - {line.strip()}")
        for line in mutant.new.splitlines():
            print(f"    + {line.strip()}")
        if mutant.equivalent is not None:
            print(f"    equivalence argument: {mutant.equivalent}")


def main(
    argv: list[str] | None = None,
    *,
    mutants: tuple[Mutant, ...] = MUTANTS,
    rtl_source: Path | None = None,
) -> int:
    rtl_source = RTL_SOURCE if rtl_source is None else rtl_source
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--widths",
        type=int,
        nargs="+",
        default=list(DEFAULT_WIDTHS),
        help=(
            "WIDTH values to run each copy's randomized legs at "
            f"(default: {list(DEFAULT_WIDTHS)})"
        ),
    )
    parser.add_argument(
        "--cases",
        type=_case_count,
        default=DEFAULT_CASES,
        help=(
            f"vectors per randomized leg, at least 1 (default: {DEFAULT_CASES}, the "
            "gate's own count; a smaller count runs a prefix of the gate's stream). "
            "An exhaustive leg runs the whole domain and takes no count"
        ),
    )
    parser.add_argument(
        "--exhaustive-widths",
        type=int,
        nargs="*",
        default=list(DEFAULT_EXHAUSTIVE_WIDTHS),
        metavar="WIDTH",
        help=(
            "also run every in-domain vector at these WIDTHs, after the randomized "
            f"legs (default: {list(DEFAULT_EXHAUSTIVE_WIDTHS)}; give the flag with no "
            f"WIDTH to run no exhaustive leg). Only {list(cross_check.EXHAUSTIVE_WIDTHS)} "
            "have an exhaustive testbench"
        ),
    )
    parser.add_argument(
        "--exhaustive-every-mutant",
        action="store_true",
        help=(
            "run the exhaustive legs for every mutant, even one a randomized leg "
            "already killed (skipped by default: a kill is a kill), to report "
            "each mutant's exhaustive kill count"
        ),
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=PINNED_BASE_SEED,
        help=(
            f"base seed (default: the gate's pinned {PINNED_BASE_SEED}; any other "
            "value is exploratory and says nothing about the gate's own vectors)"
        ),
    )
    parser.add_argument(
        "--only",
        nargs="+",
        default=None,
        metavar="NAME",
        help="run only the named mutants (the whole table is still validated)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="print the mutant table and validate it against the design; simulate nothing",
    )
    parser.add_argument(
        "--ignore-equivalence-arguments",
        action="store_true",
        help=(
            "count a survivor as a failure even when it carries an equivalence "
            "argument -- shows the check going red on a real survivor"
        ),
    )
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=None,
        help=(
            "write the mutated copies, transcripts and sim build dirs here and "
            "keep them, instead of a temp dir that keeps failing runs only"
        ),
    )
    args = parser.parse_args(argv)

    # The legs, in the order every copy runs them: all randomized, then all
    # exhaustive. Refused before anything simulates: a WIDTH no exhaustive
    # testbench exists for would stop without a verdict, and the same leg
    # twice is the same run twice into the same build root.
    unsupported = [w for w in args.exhaustive_widths if w not in cross_check.EXHAUSTIVE_WIDTHS]
    if unsupported:
        parser.error(
            f"--exhaustive-widths supports only WIDTH {list(cross_check.EXHAUSTIVE_WIDTHS)}, "
            f"got {unsupported}"
        )
    legs = [(RANDOMIZED, w) for w in args.widths] + [
        (EXHAUSTIVE, w) for w in args.exhaustive_widths
    ]
    if len(set(legs)) != len(legs):
        parser.error(
            "--widths / --exhaustive-widths name the same leg twice: each (mode, WIDTH) "
            "is one run, whose transcript path derives from the WIDTH alone"
        )

    if not rtl_source.is_file():
        print(f"FATAL: {rtl_source} not found", file=sys.stderr)
        return 1
    try:
        shown = rtl_source.resolve().relative_to(Path(REPO_ROOT).resolve())
    except ValueError:
        shown = rtl_source
    pristine = rtl_source.read_bytes()
    source = pristine.decode("utf-8")
    sha_before = sha256_of(rtl_source)

    problems = table_problems(source, mutants, where=str(shown))
    selected = mutants
    if args.only is not None:
        known = {m.name for m in mutants}
        unknown = [name for name in args.only if name not in known]
        if unknown:
            parser.error(f"--only: no such mutant: {', '.join(unknown)} (see --list)")
        selected = tuple(m for m in mutants if m.name in args.only)

    if args.list:
        _print_table(selected)
    if problems:
        print("FATAL: the mutant table does not apply to the design:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        return 1
    if args.list:
        return 0

    klt = resolve_klt()
    if klt is None:
        print(
            "FATAL: no `klt` executable beside "
            f"{sys.executable} or on $PATH -- the mutant runs go through `klt "
            "functional-verification`, like the cross-check.\n"
            "  -> ./scripts/setup-env.sh provisions the pinned environment "
            "(docs/environment.md).",
            file=sys.stderr,
        )
        return 1
    if shutil.which("iverilog") is None:
        print(
            "FATAL: `iverilog` is not on $PATH -- the mutant runs drive Icarus. "
            "See docs/environment.md.",
            file=sys.stderr,
        )
        return 1

    # Nothing may land beside the design: `rtl/` is read, not written. Every
    # place this run would write is checked before the first file is made.
    rtl_dir = rtl_source.resolve().parent
    problem = write_location_problem(
        args.work_dir, rtl_dir, [BASELINE, *(m.name for m in selected)]
    )
    if problem is not None:
        print(
            f"FATAL: {problem} is inside {rtl_dir} -- the check never writes "
            "into the design's directory. Point it somewhere else.",
            file=sys.stderr,
        )
        return 1
    if args.work_dir is not None:
        work_root = args.work_dir.resolve()
        work_root.mkdir(parents=True, exist_ok=True)
    else:
        # In the directory `write_location_problem()` just checked.
        work_root = Path(tempfile.mkdtemp(prefix="modexp-mutation-check-"))

    gate_vectors = (
        args.seed == PINNED_BASE_SEED
        and args.cases <= DEFAULT_CASES
        and set(args.widths) <= set(cross_check.DEFAULT_WIDTHS)
    )
    started = time.monotonic()
    print("== seeded-mutant check ==", flush=True)
    print(f"design: {shown} ({sha_before})", flush=True)
    print(f"tool versions: {cross_check._tool_versions(klt)}", flush=True)
    print(
        f"randomized legs: widths {args.widths}  cases/width: {args.cases}  "
        f"base seed: {args.seed}",
        flush=True,
    )
    print(
        "    vectors: "
        + (
            f"the first {args.cases} of the gate's {DEFAULT_CASES} per WIDTH -- a "
            "kill here is a kill by `npm run test`"
            if gate_vectors
            else "EXPLORATORY (not a prefix of the gate's own streams) -- a kill "
            "here says nothing about `npm run test`"
        ),
        flush=True,
    )
    if args.exhaustive_widths:
        print(
            "exhaustive legs: widths "
            + str(args.exhaustive_widths)
            + "  vectors: "
            + ", ".join(
                f"{cross_check.exhaustive_case_count(w)} at WIDTH={w}"
                for w in args.exhaustive_widths
            ),
            flush=True,
        )
        print(
            "    mode: every in-domain vector (base < mod, mod > 1, every exp), no "
            "seed -- a kill here is a kill by the exhaustive CI sweep "
            "(`cross_check.py --exhaustive`)",
            flush=True,
        )
    else:
        print("exhaustive legs: none (no exhaustive sweep is run)", flush=True)
    print(flush=True)

    run = dict(legs=legs, cases=args.cases, base_seed=args.seed, work_root=work_root, klt=klt)
    keep: list[Path] = []
    counts = {"killed": 0, "equivalent": 0, "survived": 0, "no-evidence": 0, "refuted": 0}
    ok = True
    try:
        # The unmodified design through the very same copy-and-run path. If
        # this is not clean, a wrong result under a mutant could not be
        # attributed to the mutant's edit, so nothing else runs.
        baseline = _run_copy(BASELINE, pristine, **run)
        baseline_clean = _states(baseline) == "survived"
        print(
            f"{BASELINE} (unmodified copy): {'CLEAN' if baseline_clean else 'NOT CLEAN'}",
            flush=True,
        )
        for result in baseline:
            for line in _describe(result):
                print(f"    {line}", flush=True)
        if not baseline_clean:
            ok = False
            keep.append(work_root / BASELINE)
            print(
                "\nFATAL: the unmodified copy does not pass -- no mutant was run, "
                "since a wrong result could not be attributed to an edit.",
                flush=True,
            )
        else:
            print(flush=True)
            for index, mutant in enumerate(selected, 1):
                results = _run_copy(
                    mutant.name,
                    source.replace(mutant.old, mutant.new, 1).encode("utf-8"),
                    skip_exhaustive_once_killed=not args.exhaustive_every_mutant,
                    **run,
                )
                state = _states(results)
                waived = mutant.equivalent is not None and not args.ignore_equivalence_arguments
                if state == "killed" and mutant.equivalent is not None:
                    verdict, key, good = "REFUTED", "refuted", False
                elif state == "killed":
                    verdict, key, good = "KILLED", "killed", True
                elif state == "survived" and waived:
                    verdict, key, good = "EQUIVALENT", "equivalent", True
                elif state == "survived":
                    verdict, key, good = "SURVIVED", "survived", False
                else:
                    verdict, key, good = "NO EVIDENCE", "no-evidence", False
                counts[key] += 1
                print(f"[{index}/{len(selected)}] {mutant.name}: {verdict}", flush=True)
                print(f"    bug class: {mutant.rationale}", flush=True)
                for result in results:
                    for line in _describe(result):
                        print(f"    {line}", flush=True)
                if verdict == "EQUIVALENT":
                    print(f"    equivalence argument: {mutant.equivalent}", flush=True)
                elif verdict == "REFUTED":
                    print(
                        "    it carries an equivalence argument, yet a wrong result was "
                        "recorded: the argument is false -- delete it",
                        flush=True,
                    )
                elif verdict == "SURVIVED":
                    hint = (
                        "no wrong result on any leg run here. Add a directed vector "
                        "that kills it, or record why the edit is equivalent "
                        "(verification/README.md -> 'Seeded-mutant check')"
                    )
                    if not args.exhaustive_widths:
                        hint += " No exhaustive leg ran: --exhaustive-widths names none."
                    print(f"    {hint}", flush=True)
                elif verdict == "NO EVIDENCE":
                    print(
                        "    neither a recorded wrong result nor a clean pass: a leg "
                        "run at another WIDTH, or a tool or compilation failure, says "
                        "nothing about the arithmetic check",
                        flush=True,
                    )
                if not good:
                    ok = False
                    keep.append(work_root / mutant.name)

            print(flush=True)
            summary = (
                f"SUMMARY: {len(selected)} mutants -- {counts['killed']} killed, "
                f"{counts['equivalent']} documented equivalent, "
                f"{counts['survived']} survived, {counts['no-evidence']} without evidence"
            )
            if counts["refuted"]:
                summary += f", {counts['refuted']} with a refuted equivalence argument"
            print(summary, flush=True)

        sha_after = sha256_of(rtl_source)
        if sha_after != sha_before:
            ok = False
            print(
                f"FATAL: {shown} changed during the run ({sha_before} -> {sha_after}) "
                "-- the check must never write the design",
                flush=True,
            )
        print(
            f"RESULT: {'PASS' if ok else 'FAIL'} (elapsed {time.monotonic() - started:.1f} s)",
            flush=True,
        )
    finally:
        if args.work_dir is not None:
            print(f"\n(work dir kept at {work_root})")
        elif keep:
            # Like the cross-check's red gate (issue #361): keep the failing
            # runs' own evidence -- the mutated copy, its transcripts and
            # klt's run dirs -- and delete the rest.
            for entry in work_root.iterdir():
                if entry not in keep:
                    shutil.rmtree(entry, ignore_errors=True)
            print("\n(failing-run artifacts kept -- diagnose before deleting):")
            for path in keep:
                print(f"  {path}")
        else:
            shutil.rmtree(work_root, ignore_errors=True)

    return 0 if ok else 1


if __name__ == "__main__":
    reexec_into_venv_if_needed(Path(__file__), "MUTATION_CHECK_NO_REEXEC")
    raise SystemExit(main())
