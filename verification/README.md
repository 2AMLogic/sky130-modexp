# verification/ — evidence record format

**This file is the authoritative convention.** The scripts under
`verification/` (`cross_check.py`, `cross_check_tb.py`, `check_records.py`)
implement it; if a script and this document ever disagree, this document
wins and the script is the thing that gets fixed. This adapts the record
convention used by the analog canaries (`2AMLogic/gf180-bandgap`'s
`sim/README.md`) for a digital RTL→GDS flow — a reader who knows one
convention should recognize the other. The parts that differ are the parts
where a digital flow genuinely differs: no ngspice, no PVT corner sweep; the
klt `provenance` block (klt version, resolved PDK, deck/input content
hashes) takes the place of a swept-corner matrix.

This directory holds the cocotb testbenches, the multi-`WIDTH` cross-check
driver, and their results. Results are **append-only evidence**: once a
record is written, it is never edited or deleted. A re-run — even one that
corrects a mistake — mints a new record with a new ID; a correction
references the prior record it supersedes rather than overwriting it.

This convention exists because `CLAUDE.md` commits this repo to rules that
need a concrete schema to be checkable rather than aspirational:

- **Correctness gates everything.** No optimization result counts unless
  the bit-exact cocotb suite passes at every verified `WIDTH` on the same
  commit.
- **Verification is the product.** No claim without a testbench.
- **`verification/` is append-only evidence.** Re-runs get new records;
  records are never edited or deleted.

## Contents

- `test_modexp.py` — width-adaptive cocotb testbench for `rtl/modexp.v`,
  bit-exact against Python `pow(base, exp, mod)`. Driven by
  `klt functional-verification` (see `request-modexp.json`). Migrated from
  `2AMLogic/klayout-tools` (PR #488) and relicensed Apache-2.0 by the
  copyright holder; see issue #2.
- `_dut.py` — the shared `reset(dut)` / `run_modexp(dut, ...)` DUT-driving
  coroutines: one sibling module, so the drive logic lives in one place.
- `request-modexp.json` — `klt functional-verification` request driving
  `test_modexp.py` against `modexp.v` (default `WIDTH=16`) via Icarus.
- `cross_check.py` / `cross_check_tb.py` — the deterministic multi-`WIDTH`
  cross-check (see "Why a separate cross-check driver" below).
- `test_modexp_interface.py` / `request-modexp-interface.json` /
  `interface_check.py` — the interface-contract regression: a cocotb module
  that samples the ports every cycle, its `klt functional-verification`
  request (default `WIDTH=16`), and the driver that runs that request and
  then `WIDTH` = 4, 6, 8, 16 (see "Interface-contract regression" below).
- `interface-mutants.json` — one-line mutations of `rtl/modexp.v`, each
  paired with the one interface test that must fail on it;
  `interface_check.py --mutants` applies them to a temporary copy of the RTL.
- `test_interface_check.py` — `interface_check.py`'s self-test (width and
  mutant verdicts against a stub `klt`, no simulation), plus the checks that
  keep `interface-mutants.json` anchored to the RTL and the test module.
- `cross_check_exhaustive_tb.py` — the enumerating testbench
  `cross_check.py --exhaustive` runs instead of `cross_check_tb.py` (see
  "Exhaustive in-domain sweep" below).
- `gate-level/` — post-route **gate-level** simulation: the derived netlist
  of the routed layout, the `klt functional-verification` request that runs
  `test_modexp.py` (unmodified — this very file, reached through the
  request's `testbench.search_path`) against it, and the converter
  that produces the netlist. See "Gate-level simulation (`gate-level-sim`)"
  below and `verification/gate-level/README.md`.
- `equiv/` — the **formal-equivalence** legs: the committed `klt equiv`
  requests, netlist to netlist and RTL to netlist, with their runner
  `run_equiv.py`. See "Formal equivalence (`formal-equivalence`)" below.
- `check_records.py` / `test_check_records.py` — the evidence-record linter
  and its self-test (see "Enforcement").
- `check_pins.py` / `test_check_pins.py` — the pin-sync checker and its
  self-test (see "Enforcement").
- `_repo_utils.py` / `test_repo_utils.py` — the helpers the scripts here
  share, and their self-test. The module's docstrings carry the contracts.
- `artifact_store.py` / `test_artifact_store.py` — the fail-closed
  `klt artifact put` writer (see "Artifact store") and its self-test.
- `check_artifact_manifests.py` / `test_check_artifact_manifests.py` — the
  manifest validator `npm run lint` runs, and its self-test.
- `repro_out_of_domain_mismatch.py` — reproduction harness for decision
  record 0001's out-of-domain mismatch; violates `base_in < mod_in` on
  purpose, so it is never part of the correctness gate.
- `test_cross_check_mint.py` / `test_cross_check_fail.py` /
  `test_cross_check_exhaustive.py` / `test_cross_check_klt_resolution.py` —
  `cross_check.py`'s self-tests (record minting, failing-`WIDTH`
  diagnosability, the exhaustive leg and its testbench, the no-`klt` FATAL).
- `_exec_stub.py` — the executable-stub writer the offline self-tests share
  (issue #885): one place that writes a stub `klt` / `iverilog` and sets
  its owner execute bit. Its module docstring describes it.
- `_check.py` — the `check()` helper and `failures` list the offline
  self-tests share (issue #895): one place that prints each `PASS` / `FAIL`
  line and records a failing check's label, where each suite once carried
  its own copy. `summarize_checks()` prints the stock final summary and
  returns the exit status for the suites whose footer is exactly that one
  (issue #1429); the others keep their own.
  `test_stage_par_corners_fleet.py` wraps `check()` to count the checks it
  runs; `test_interface_check.py` keeps a private copy, and the module
  docstring says why. It also holds
  `capture_main()`, the in-process CLI capture that `test_run_equiv.py`
  and `test_gate_level_klt_resolution.py` share (issues #910, #1190),
  `vendor_nested_copies()`, the `verification/common/` directory the
  nested-copy cases of `test_repo_utils.py`, `test_check_pins.py` and
  `test_check_records.py` put their vendored copies in (issue #1940),
  `FIXTURE_INIT`, the `git init` arguments those three,
  `test_check_artifact_manifests.py`, `test_cross_check_mint.py` and
  `test_synth_order_sensitivity.py` create their throwaway repositories
  with, so each starts on `main` from an empty template whatever the
  caller's `init.defaultBranch` and Git template directory are
  (issue #1969), and `FIXTURE_ADD`, the `git add` arguments
  `test_check_artifact_manifests.py`, `test_check_records.py` and
  `test_cross_check_mint.py` stage those repositories with, so a rule in
  the caller's Git excludes file cannot keep a fixture file out of the
  index (issue #1938).
- `mutation_check.py` / `test_mutation_check.py` — the seeded-mutant check
  of `rtl/modexp.v` and its self-test: a hand-written table of single-edit
  faults, each run on a temporary copy through the cross-check driver on the
  gate's randomized legs and the exhaustive `WIDTH` = 4 sweep, to measure
  whether the gate can fail (see "Seeded-mutant check" below).
- `test_gate_level_klt_resolution.py` — `gate-level/gate_level_cross_check.py`'s
  self-test for resolving `klt` and the PDK's cell models.
- `test_run_equiv.py` — `equiv/run_equiv.py`'s self-test, against a stub
  `klt`. Its module docstring lists the cases.
- `_path_standins.py` — the parent-`$PATH` stand-ins the two fleet
  self-tests below share (issue #615). Its module docstring describes them.
- `test_run_par_corners_fleet.py` — the fleet corner runner's self-test
  (`flow/run-par-corners-fleet.py`), driving the real CLI against a stub
  `klt`. Its module docstring lists the cases.
- `test_stage_par_corners_fleet.py` — the fleet stager's self-test
  (`flow/stage-par-corners-fleet.py`), driving the real CLI against a stub
  `klt`. Its module docstring lists the cases.
- `test_extract_openrcx.py` — the OpenRCX extractor's self-test
  (`flow/extract-openrcx.sh` and `scripts/openroad-docker.sh`'s
  `--print-image-reference`, issue #837): the real extractor and wrapper in a
  scratch checkout against a stub `docker` that logs its argv, over the five
  override environments, checking that the summary's image and digest are the
  reference every `docker run` named; plus the whole `docker run` argv, the
  `openroad` symlink route, a query that is forwarded and a malformed
  reference refused. It also checks that the wrapper refuses a PDK tree at
  another revision than the pin when started through that symlink, as it
  does when run directly (issue #1937). Its module docstring lists the cases.
- `synth_order_sensitivity.py` — measures how far a declaration-order
  shuffle of one RTL file moves `klt synthesize`'s cell count: the noise
  floor of a cell-count comparison. Its module docstring gives the method;
  the band and the comparison rule are in `docs/baseline.md`, and the record
  for `rtl/modexp.v` is under `records/synthesis-baseline/`.
- `test_synth_order_sensitivity.py` — that script's self-test. Its module
  docstring lists the cases.
- `cycle-price/` — a throwaway, schedule-only Verilog model and testbench that
  count clock edges from `start` to `done` for candidate Montgomery schedules,
  calibrated against the shipped `rtl/modexp.v` and record `0001`'s latency
  formula (issue #280). Not RTL; run with `verification/cycle-price/run.sh`.
- `antenna/` — how the antenna-ratio record's `klt` half is reproduced: the
  verdict with its bound, retrieval and re-grade of the stored full
  `klt erc --pdk` report, and the record's negative-control recipe. The
  summarizer that reduced that report to the committed per-level summary
  served one recorded run and is held at commit `695a3dd`, not on `main`
  (issue #801). See `antenna/README.md`.
- `records/` — the append-only evidence records this convention produces.
- `signoff/` — the `klt signoff --manifest` block manifest, the committed
  tier-verdict report, and the runner that checks it in CI against the T1
  checklist bundled in the pinned klt wheel. This is the
  **machine-readable verdict of record for the block's gap to T1**
  (issue #130) — see `signoff/README.md`. Not append-only like `records/`:
  the manifest and report are living artifacts, regenerated in-step with
  the evidence they cite.

Run the single-request suite (default `WIDTH=16`, 2 directed + randomized
tests) with:

```bash
klt functional-verification verification/request-modexp.json --format json
```

Run the multi-`WIDTH` cross-check (`WIDTH` = 4, 6, 8, 16 at 500 random cases
each, pinned seed) with:

```bash
python3 verification/cross_check.py          # report only (what `npm run test` runs)

# prove the seed is pinned rather than defaulted: two runs, identical bytes
python3 verification/cross_check.py --widths 4 6 --cases 40 --transcript-dir /tmp/a
python3 verification/cross_check.py --widths 4 6 --cases 40 --transcript-dir /tmp/b
cmp /tmp/a/width-4.jsonl /tmp/b/width-4.jsonl
```

Run the interface-contract regression (default `WIDTH`, then `WIDTH` = 4, 6,
8, 16) and its mutant check with:

```bash
python3 verification/interface_check.py            # what `npm run test:interface` runs
python3 verification/interface_check.py --mutants  # what `npm run test:interface:mutants` runs
```

Run every in-domain vector at `WIDTH` = 4 and 5 instead of a sample (see
"Exhaustive in-domain sweep" below) with:

```bash
python3 verification/cross_check.py --exhaustive               # WIDTH 4 and 5
python3 verification/cross_check.py --exhaustive --widths 4    # 1,904 vectors
```

To mint an evidence record, follow the [artifact store recipe](#artifact-store-manifest-forward-evidence).

A `WIDTH` passes only on an observed vector stream: its transcript must hold
exactly `--cases` rows, and at least one. A run that observed no vectors
compared nothing, so it is not a pass even though klt's own verdict is
`pass` and the transcript is "complete" at 0 of 0 (issue #693). Both
cross-check drivers take that verdict from the one shared judge
(`_repo_utils.transcript_completeness_error`), so for `--cases 0` (or a
negative `--cases`) `cross_check.py` prints
`WIDTH=<n>: FAIL -- 0/0 match, 0 mismatches (... INCOMPLETE: no vectors observed ...)`
and `RESULT: FAIL`, and **exits 1 with or without `--mint-record`** -- the
exit code `npm test` and CI read as the gate. Nothing is minted, uploaded or
staged. `gate-level/gate_level_cross_check.py` behaves the same way
(`INCOMPLETE:` on stderr, `RESULT: FAIL`, exit 1). A zero-case invocation
still works as a plumbing smoke test -- the request is written, klt runs,
the toolchain answers -- it just never reports a pass.

`cross_check.py` re-executes itself under `.venv/bin/python3` when the
invoking interpreter cannot import cocotb but the venv provisioned by
`scripts/setup-env.sh` can — so `npm run test` works from a clean checkout
without the caller having to activate anything. If neither interpreter has
cocotb, or `iverilog` is not on `$PATH`, it says so and points at
`scripts/setup-env.sh` rather than raising an ImportError.

See `docs/baseline.md` for the full reproduction recipe, including the
synthesis cell-count measurement, and `docs/environment.md` for the pinned
tool/PDK versions.

## Why a separate cross-check driver (and the klt gap that is now closed)

`modexp.v`'s bit-exactness at `WIDTH` = 4, 6, 8, 16 (the claim in
`docs/baseline.md` and the revisit trigger in `spec/modexp.md`) needs the
design elaborated at four different parameterizations.
`request-modexp.json` pins no `parameters` object, so it only ever exercises
the default `WIDTH=16`; the remaining widths come from
`verification/cross_check.py`, which synthesizes **one `klt
functional-verification` request per `WIDTH`** — each carrying
`"parameters": {"WIDTH": <n>}`, which the pinned klt validates and forwards
to both `Runner.build(parameters=...)` and `Runner.test(parameters=...)` —
and runs `cross_check_tb.py` (a purpose-built cocotb test module, distinct
from `test_modexp.py`) against each one. Every simulator run in this repo
therefore goes through `klt`, per `CLAUDE.md`'s "drive engines through klt"
rule.

That was not always so, and the history is the point of the friction
protocol rather than a footnote. Until the pin in `docs/environment.md`
reached `klayout-tools==0.8.0`, the `klt.functional_verification.request/1`
schema had **no** field to override a Verilog `parameter`, so this driver
elaborated each `WIDTH` itself through cocotb's own `Runner` API
(`cocotb_tools.runner`), driving Icarus directly. That bypass was recorded
here as a stopgap with an explicit exit condition — retire it once `klt`
gains a parameter override — and the gap was filed, generic and
design-detail-free, at
[`2AMLogic/klayout-tools#610`](https://github.com/2AMLogic/klayout-tools/issues/610),
which is now closed as completed. The exit condition is met and the bypass
is gone: `cross_check.py` no longer imports `cocotb_tools.runner` at all.

What the script still owns is everything the request contract has no field
for, which is why "retire the driver entirely" was never the exit condition:

| Concern | Where it lives |
|---|---|
| `WIDTH` override | `request.parameters` (klt) |
| cocotb's own seeding | `request.options.random_seed` (klt) |
| per-`WIDTH` seed derivation from `--seed` | `cross_check.py` |
| case count, transcript path | `CROSS_CHECK_CASES` / `CROSS_CHECK_TRANSCRIPT` env vars the klt subprocess inherits |
| `got`-vs-`want` comparison, `--mint-record`, artifact manifests | `cross_check.py` |
| confirming the `WIDTH` override reached the simulator: every transcript row carries the elaborated width (`len(dut.result)`), and a `WIDTH` whose rows report anything else fails and mints nothing | `cross_check.py` |
| failing-run diagnosability: bounded failing-testcase detail, klt stderr tail, and keeping the failed WIDTH's run dir + transcript instead of deleting them with the build root | `cross_check.py` |

`options.random_seed` and the testbench's own `CROSS_CHECK_SEED` are
separate knobs: the recorded vectors are drawn from
`random.Random(CROSS_CHECK_SEED)` inside the testbench, never from cocotb's
global `random` state. `cross_check.py` pins both to the same per-`WIDTH`
value so nothing in a run draws from OS entropy.

## Interface-contract regression

`test_modexp.py` and `cross_check_tb.py` read `result` once per vector, on the
first cycle `done` is seen high. They establish what the core computes and
say nothing about the ports around that cycle. `test_modexp_interface.py`
covers that side: it samples `done` and `result` on every cycle and checks
the interface contract of decision record 0001 (Decision 3) as corrected by
decision record 0023. Its module docstring maps each contract clause to the
test that checks it, and states the sampling and cycle-counting convention
every number in it uses. In short:

- inputs are driven and outputs sampled at the falling `clk` edge, in the
  read-only phase, so a sample is what the next rising edge captures;
- latency is counted from the cycle `start` is high to the cycle `done` is
  high. That is the count the record 0001 formula gives. Reading `done`
  straight after the edge that launches it gives one less.

The bench uses the port list only. It asserts nothing about `result` while
the core is busy, because record 0023 leaves the port unspecified there: it
may move, hold, read zero or carry `X`/`Z` bits.

`interface_check.py` runs it through `klt functional-verification`: first
`request-modexp-interface.json` as committed, then the same request with
`"parameters": {"WIDTH": <n>}` for each of 4, 6, 8, 16. A run with no tests, a
skipped test, or a different set of tests than the first run fails.

**The mutants.** A regression that cannot fail proves nothing, so each
asserting test is paired with at least one one-line mutation of `rtl/modexp.v` in
`interface-mutants.json` (`done` held for two cycles, `start` honoured while
busy, a reset that is synchronous or leaves `result` alone, a schedule one
cycle short or long, a missing final reduction, and so on).
`interface_check.py --mutants` copies the RTL to a temporary directory and
hands each mutation to `klt functional-verification --mutations` with the
request narrowed to the named test (`testbench.testcase`), at `WIDTH=8`. A
mutant counts only if it is killed by the test it names: a survivor, a kill
credited to another test or to klt's run timeout, and an anchor klt rejects
all fail the run. The tracked RTL is never edited. Editing `rtl/modexp.v`
moves the anchors, and `test_interface_check.py` (in `npm run lint`) then
names each mutant whose `original_code` no longer sits on its `line`.

`test_result_while_busy_is_reported` has no mutant: it logs the busy window
for record 0023 and asserts nothing about it.

No evidence record is minted for this regression. It is a gate that CI runs
on every commit, not a measurement taken once.

## Exhaustive in-domain sweep (`--exhaustive`)

The cross-check above samples: 500 random vectors per `WIDTH`. At the two
smallest widths the whole DR-0001 input domain (`base < mod`, `mod > 1`,
every `exp`) is small enough to run in full, and `cross_check.py
--exhaustive` does that:

| `WIDTH` | in-domain vectors | what the 500-case sample reaches |
|---|---|---|
| 4 | 1,904 | at most 26.3% of them |
| 5 | 15,840 | none: the randomized run does not include this `WIDTH` |

`WIDTH` = 6 is already 128,960 vectors, so `--exhaustive` accepts only 4
and 5, and runs both when `--widths` is not given.

- **A separate testbench.** The vectors come from
  `cross_check_exhaustive_tb.py`, not from a mode of `cross_check_tb.py`:
  live `width-cross-check` records pin `cross_check_tb.py`'s content hash,
  so that file stays as recorded. The exhaustive module enumerates `mod`
  ascending, then `base`, then `exp`, and writes the same seven-key
  transcript line. It takes its bounds from the elaborated `WIDTH` alone and
  refuses any `WIDTH` other than 4 or 5 itself.
- **The count is derived twice.** The testbench enumerates; the driver
  computes the domain size in closed form (`2^W × (2^W(2^W − 1)/2 − 1)`) and
  fails the run unless the transcript holds exactly that many lines.
- **Deterministic by construction.** No seed selects the vectors, so two
  runs write byte-identical transcripts; CI runs the leg twice and `cmp`s
  them.
- **A gate, not recorded evidence.** `--exhaustive` is a usage error
  together with `--mint-record` (a minted record cites `cross_check_tb.py`,
  which did not produce these transcripts), `--cases` or `--seed`. No
  record rests on this leg.
- **`WIDTH` = 5 is not a verified `WIDTH`.** `spec/modexp.md` ratifies 16 as
  primary and 4/6/8 as verified bit-exact. Running 5 here adds a check; it
  does not change that row.

## Seeded-mutant check (`mutation_check.py`)

A gate is evidence only to the extent it can fail. The cross-check passing
on `rtl/modexp.v` says the design matches `pow` on the vectors drawn; it does
not say a broken design would have been caught. `mutation_check.py` measures
that second thing (issue #671):

```bash
npm run test:mutation                                   # the whole table
python3 verification/mutation_check.py --list           # the table and each edit; simulates nothing
python3 verification/mutation_check.py --only gt-for-ge-m --work-dir /tmp/m   # one mutant, artifacts kept
python3 verification/mutation_check.py --skip-exhaustive-after-kill   # quicker: no exhaustive leg after a kill
```

`MUTANTS` in that script is a short, hand-written table of single-edit
faults, each with the bug class it stands for (a dropped second subtraction,
a sum one bit too narrow, an off-by-one comparison or counter, a swapped
operand select, a wrong initial value). A run is a series of **legs**, each
one `WIDTH` of one copy in one vector mode:

1. copies the **unmodified** design to a temp dir and runs every leg on it,
   through the same path as every mutant. It must be clean on all of them,
   or nothing else runs: a wrong result under a mutant could not be
   attributed to the mutant's edit;
2. for each mutant, writes the edited copy to its own temp dir and calls
   `cross_check.run_width()` on it: once per **randomized leg** — `WIDTH` =
   4 and 6 under the gate's own testbench, `cross_check_tb.py` — then once
   per **exhaustive leg**: `WIDTH` = 4 under
   `cross_check_exhaustive_tb.py`, on every one of the 1,904 in-domain
   vectors, which is the exhaustive sweep above. `rtl_source` is the seam: a
   keyword argument of `run_width()` / `build_request()`, with no
   command-line flag, so the gate and every record are always of
   `rtl/modexp.v`. Each mode builds in its own directory under the copy,
   since the driver names its run dir and transcript by `WIDTH` alone;
3. re-hashes `rtl/modexp.v` and fails if it changed.

Every mutant runs every leg, so each one reports an exhaustive result whether
or not a randomized leg had already killed it: all ten killed mutants are also
killed by the exhaustive `WIDTH` = 4 leg. The table takes 83 to 88 s on an idle host
and has measured 122 s on a loaded shared one.
`--skip-exhaustive-after-kill` is the quicker local run (48 to 64 s): a mutant
that a leg already killed runs no later exhaustive leg, and the skipped leg is
reported as such. The unmodified copy always runs every leg.

Nothing is ever written into `rtl/`. A run is refused before it creates a
file when a place it would write resolves to a path inside the design's
directory: `--work-dir`, one of the per-copy entries under it, or the temp
dir a run without `--work-dir` would use. `$TMPDIR`, `$TEMP` and `$TMP` are
checked on every run, with `--work-dir` as well: Icarus puts its scratch
files in the directory they name, and Python's `tempfile` probes it by
creating a file there.

The randomized legs draw the gate's own vectors: the pinned base seed, the
per-`WIDTH` seed derivation, and all 500 cases. A smaller `--cases` runs a
prefix of the same stream, and it must be at least 1: a run that drew no
vector would report every mutant a survivor on no evidence, so it is a usage
error. Either way a kill on a randomized leg is a kill by `npm run test`. A
different `--seed`, more than 500 cases, or a `WIDTH` the gate does not run
labels the randomized legs exploratory in the output. The exhaustive leg
takes no seed and no count: its vectors are the exhaustive CI sweep's own,
so a kill there is a kill by `cross_check.py --exhaustive`.
`--exhaustive-widths` names its `WIDTH`s: the default `4`; the flag alone
runs none; `4 5` runs the `WIDTH` = 5 domain too (15,840 vectors).

| Verdict | Meaning | Passes |
|---|---|---|
| `KILLED` | some leg's transcript records a result that differs from `pow` | yes |
| `EQUIVALENT` | clean on every leg, and the mutant carries a recorded equivalence argument | yes |
| `SURVIVED` | clean on every leg, no argument: no vector the legs ran exposes the fault | no |
| `REFUTED` | carries an equivalence argument, yet a wrong result was recorded: the argument is false | no |
| `NO EVIDENCE` | no recorded wrong result and not a clean pass either: the copy did not compile, klt printed no verdict, or the testbench stopped early. Also any leg whose transcript does not show the requested `WIDTH`, matching or not | no |

The script exits 0 only when every mutant is `KILLED` or `EQUIVALENT`. Only a
recorded wrong result counts as a kill. A tool or compilation failure says
nothing about the arithmetic check, so it is never one. Failing mutants keep
their copy, transcripts and klt run dirs, and the paths are printed.

**Resolving a survivor.** Either add a vector to the gate that kills it, or
record why the edit cannot change any result as the mutant's `equivalent`
argument. `--ignore-equivalence-arguments` shows the second kind going red:
the table's one equivalent edit (`narrow-mm-red`) survives every leg, and the
run exits 1. A new vector cannot go into `cross_check_tb.py`,
`test_modexp.py` or `_dut.py`: live records pin those files' hashes (see
"Provenance staleness"), so it needs its own testbench module. The exhaustive
sweep is such a module: adding its `WIDTH` = 4 leg here is what resolved
`gt-for-ge-2m`, below.

**After an RTL rewrite.** Each mutant's `old` text must occur exactly once
in `rtl/modexp.v`. A rewrite of a line a mutant sits on fails the check
(and `test_mutation_check.py`, in CI) until the mutant is re-seated on the
new line, or replaced if the fault no longer has a counterpart.

**Result.** 10 of the 11 mutants are `KILLED`, 1 is `EQUIVALENT`, none
`SURVIVED`, and `npm run test:mutation` exits 0. Nine die on the randomized
legs alone. The tenth, `gt-for-ge-2m` (`>=` changed to `>` in the `mm_m2`
comparison of `mm_red`), matches `pow` on every vector the gate draws at
random at `WIDTH` = 4, 6, 8 and 16, and is killed by the exhaustive
`WIDTH` = 4 leg alone: 2 of its 1,904 vectors, `modexp(6, 2, 9)` and
`modexp(6, 3, 9)`, return 9 instead of 0. `narrow-mm-red`'s equivalence
argument held on that leg too (1,904 of 1,904 match). So the randomized
cross-check alone lets a real boundary fault through, and only the
exhaustive sweep stops it. CI re-measures this on every run; the run mints
no record (minting is held, #224).

## Gate-level simulation (`gate-level-sim`)

The `gate-level-sim` experiment re-runs `test_modexp.py` — the same file,
byte for byte, reached through the gate-level request's
`testbench.search_path` rather than a copy — against a
gate-level netlist of the **routed layout** instead of against `rtl/modexp.v`.
That netlist is derived from `layout/modexp.gds` itself: the `klt extract
--abstract-cells` abstraction the LVS flow produces is converted to
structural `sky130_fd_sc_hd` Verilog by
`verification/gate-level/spice_to_verilog.py`, which refuses to write output
disagreeing with `layout/lvs/modexp_layout_extract_report.json`. So the
simulated design's provenance runs through the drawn geometry, not through
P&R's own view of what it built — a cross-check of the committed as-built
netlist `layout/modexp.v`, deliberately kept alongside it rather than
replaced by it.

[`verification/gate-level/README.md`](gate-level/README.md) is the single
description of that experiment: what each leg runs and what it showed, the converter's
provenance guards and the counts they enforce, what the netlist does and
does not model (no parasitics, no timing, no corner dependence, no modelled
power network, cell-instance granularity), and the upstream gaps filed along
the way.

## Formal equivalence (`formal-equivalence`)

The `formal-equivalence` experiment is the one leg here that is a proof and
not a sample. It has two legs, each with its own record and limits, and one
entry point, `verification/equiv/run_equiv.py`, which runs every committed
`klt equiv` request beside it: the first leg proves place-and-route kept the
function of the netlist it was given, the second proves synthesis and
place-and-route kept the function of the RTL. Neither claims the formal-equivalence stretch of the Correctness
row in `spec/modexp.md` as met.

### Leg 1: synthesized netlist to layout, through `klt equiv`

`klt equiv` with the `yosys-sequential` engine takes two netlists whose
flip-flops correspond 1:1 by name and proves, with Yosys's
`equiv_simple` and `equiv_induct` passes, that the logic between those
flip-flops is the same. Place-and-route keeps that correspondence, so the
leg covers the step from the synthesized netlist to the layout:

| Request (`verification/equiv/`) | `gold` | `gate` |
|---|---|---|
| `request-synth-vs-as-built.json` | the post-tie synthesized netlist place-and-route consumed, `records/place-and-route/artifacts/20261027-013900-98bf55d/modexp_synth_tied.v` | the as-built netlist place-and-route wrote, `layout/modexp.v` |
| `request-synth-vs-extracted.json` | the same | the netlist derived from the layout extraction, `gate-level/modexp_post_route.v`, plus `equiv/physical_only_cells.v`, empty definitions of its portless tap and fill cells, which the liberty does not list |

Run both, with the negative control, from the provisioned environment (the
command also runs leg 2's requests):

```bash
python3 verification/equiv/run_equiv.py --negative-control --require-pins
```

**What a passing run proves.** The gate netlist computes the same function
as the synthesized netlist, under register correspondence, at induction
depth 4, with every standard cell modelled by the `function` strings of one
liberty corner (`tt_025C_1v80`, the corner the synthesis and place-and-route
requests name).

**What it does not prove.**

- **RTL to netlist.** Synthesis re-encodes the FSM: `rtl/modexp.v` declares
  a 3-bit `state`, and the synthesized netlist carries a 6-bit `state` and
  130 flip-flops against the RTL's 127 register bits. That pair has no 1:1
  register correspondence, so it is outside what these two requests ask of
  the engine
  ([klayout-tools#10177](https://github.com/2AMLogic/klayout-tools/issues/10177)).
  Leg 2 below covers that step, through an FSM encoding map and with its own
  limits. Before leg 2, the RTL-to-netlist step rested on the simulation
  legs above alone.
- **That the two netlists start out in agreement.** `equiv_induct` proves,
  in Yosys's own words, "that the two circuits will not diverge after they
  produce equal outputs (observable points via $equiv) for at least <N>
  cycles". Every obligation it closes carries that weaker definition; only
  the obligations `equiv_simple` closes are plain combinational proofs.
  Each record says how many obligations each pass closed. This leg has no
  reset base case.
- **Timing.** The liberty contributes logic functions only.

**The negative control.** For a request with no checks file, which these
two are, `--negative-control` re-runs the request against
a scratch copy of its gate netlist in which the first
`sky130_fd_sc_hd__nand2_1` instance has become a `sky130_fd_sc_hd__nor2_1`.
The run fails if that mutant is reported `equivalent`, and also if the
mutant run only timed out. An `inconclusive` mutant passes the control only
if its proof reached a `$equiv` tally with at least one cell unproven, which
shows the engine examined it. On the committed netlists both mutants end
`inconclusive`: induction cannot prove them, and the engine's bounded search
(4 cycles from an all-zero register state) finds no counterexample trace.
That shows the check does not pass a one-cell mutant. It is not a refutation
of the mutant, and the records do not call it one.

**Leaving the checkout untouched.** By default the runner writes inside
`verification/equiv/` (gitignored). `--work-dir DIR` runs every request from a
copy under `DIR`, which then also receives the staged liberty, the negative
control's mutant and klt's scratch; `--out` moves the envelopes and
`run-summary.json`. With both outside the checkout, a run writes nothing in it
(Python's `__pycache__` aside). The pinned WASI Yosys must be able to read
`DIR`, so it cannot be under the host temp directory
([`docs/environment.md`](../docs/environment.md), "one sharp edge"):

```bash
python3 verification/equiv/run_equiv.py --negative-control --require-pins \
    --work-dir "$HOME/equiv-run/work" --out "$HOME/equiv-run/out"
```

**Why a wrapper and not a bare `klt equiv`.** The wrapper was written
against klt 0.8.0, whose `klt equiv` request names its liberty by path only,
with no PDK block
([klayout-tools#10194](https://github.com/2AMLogic/klayout-tools/issues/10194)).
So that the committed requests carry no host path, each names its liberty as
a bare `pdk-<name>.lib`, and `run_equiv.py` copies that file from the
resolved PDK to beside the request (gitignored). It is a copy because the
pinned WASI Yosys cannot open a link with an absolute target
([klayout-tools#10195](https://github.com/2AMLogic/klayout-tools/issues/10195)).
klt 0.8.0's envelope hashes the two netlists and not the liberty. 0.10.15
also hashes the liberty (`provenance.input.aux_content_hash`), and
`klt equiv --check` exits 3 after a liberty edit. The runner's `run-summary.json` records the sha256 of the liberty bytes
Yosys read, next to both netlist hashes, the proof tally and whether klt,
Yosys and the PDK are the pinned builds.

### Leg 2: RTL to netlists across the FSM re-encoding, through `klt equiv`

Synthesis re-encodes the three-bit RTL `state` into six one-hot bits, so
the RTL and its netlists have no 1:1 register correspondence. klt's
`yosys-sequential` engine reaches across that step when the request names
the encoding map synthesis exports, as `fsm_encoding`. Two committed
requests do:

| Request (`verification/equiv/`) | `gold` | `gate` |
|---|---|---|
| `request-rtl-vs-synth.json` | `rtl/modexp.v` | `records/place-and-route/artifacts/20261027-013900-98bf55d/modexp_synth_tied.v` |
| `request-rtl-vs-as-built.json` | `rtl/modexp.v` | `layout/modexp.v` |

Both name the map as `synth-modexp_fsm.enc`, which the runner writes beside
them on every run (gitignored, like the staged liberty). Both read
`tie_cells.v` beside the gate netlist and name the liberty as
`gate.liberty_fallback`. They sit beside leg 1's requests, so the same
command runs all four:

```bash
python3 verification/equiv/run_equiv.py --negative-control --require-pins
```

**What klt does with a map.** `equiv_make -encfile` decodes the netlist's
one-hot `state` to the RTL's code and pairs the other registers by name.
`equiv_simple -undef` and `equiv_induct -undef -seq 4` then prove every
`$equiv` cell. A run with a map also gets a reset base case, reported as
`reset_check` in the envelope. klt pairs the same designs with
`equiv_make -make_assert -encfile` and proves the re-encoding faithful.
Then, after `clk2fflogic`, with `rst_n` held low, every register undefined
and every input a defined value, it proves every assert over 5 steps
(`sat -seq 5 ... -prove-asserts`), one more than the induction depth. Two
more queries show that a start exists with the mapped registers defined,
and none with a bit of them undefined. klt reports `equivalent` for a
mapped run only when that check is `proven`. `klt equiv`'s own
documentation, "FSM encoding map", has the recipe in full.

**What a passing run proves, per pair, at WIDTH = 16.**

1. **Reset base case.** With `rst_n` low, every paired signal that is not
   an input port is equal and defined, from any initial register state. The
   RTL's reset values are constants, so a netlist that resets `state` to a
   zero-hot or two-hot value decodes to undefined and does not correspond.
2. **Preservation.** If every pair corresponds, with defined values, in one
   cycle, it corresponds in the next, for any inputs, including inputs
   outside DR-0001. The base case covers one step more than the induction
   depth, so whichever step the induction closes at has a base case. On the
   committed inputs it closes at its first step.

Together these are an induction over time from reset: for every input
sequence the mapped registers, `done` and `result` among them, stay equal.

**What the runner requires beyond klt's verdict.** Each request has a
`checks-<name>.json` beside it, which the runner reads:

- **The map is generated on every run.** `fsm_encoding_from` names the
  synthesis request the map comes from, `flow/synthesize-modexp.json`, which
  must synthesize the request's gold side. The runner runs `klt synthesize`
  on a scratch copy of it, reading the same RTL file and the same liberty
  the proof reads (not a PDK looked up by `$PDK`), and copies the `modexp_fsm.enc` klt writes to beside the request. No map is
  committed, so an RTL edit that moves an FSM state cannot leave a stale one
  behind, and a map already beside the request is replaced, not read. The
  runner refuses a request whose map is not a bare `synth-<name>.enc`, or
  that has no `fsm_encoding_from`. The summary carries the map's sha256, and
  a copy is kept beside the envelope.
- **One Yosys does all of it.** `klt equiv` takes `$KLT_YOSYS_BINARY` over
  the `yosys` on `$PATH`; `klt synthesize` only looks on `$PATH`. The runner
  binds both to the one `klt equiv` would take, which is the one
  `--require-pins` checks, and fails the run if klt reports different Yosys
  versions for the map and the proof.
- **The reset check covers every pair.** The run fails unless
  `reset_check.status` is `proven` and klt's reset log imports one distinct
  assert per paired signal that is not an input port: 13 for the `synth`
  pair and 12 for `as-built`. The pairs are the stage-1 log's, and the
  input ports are read from klt's reset design. The reset log and its
  script are kept beside the envelope.
- **Each control ends as expected.** See "The negative controls" below.
- **A readable temp directory.** klt elaborates `--check` of a mapped run
  in the temp directory, which the WASI Yosys cannot read on the host;
  klt 0.10.15 then reports an unchanged envelope as `drifted`. The runner
  gives every `klt` call a temp directory under its own scratch.

**The tie-cell model.** Both netlists tie four nets low with `conb_1`
cells, and two of those drive only `mm_m1[17:16]`, a wire nothing else in
the netlist reads. klt runs `opt_clean` before `flatten`, which removes a
liberty-modelled cell whose output is unread and leaves those bits undriven
([klayout-tools#12421](https://github.com/2AMLogic/klayout-tools/issues/12421)).
With the liberty as `gate.liberty` and no model, the `synth` pair ends
`inconclusive`: 143 cells, all proven, and the reset check fails with
`fsm_reset_mismatch`. `tie_cells.v` is a `(* keep *)` model of that one
cell, which `opt_clean` keeps. The liberty is named as `liberty_fallback`,
which klt reads after the sources, so it supplies every other cell and the
model is the definition used. The model is not trusted silently: with its
`LO` value changed to 1, the `synth` pair proves 2 of 20 cells.

**The negative controls.** `--negative-control` runs each control named in
the request's checks file on a scratch copy; the committed inputs are only
read. A control names one input (`gold`, `gate` or `fsm_encoding`), a text
that must occur exactly once in it, its replacement, and the outcome
expected. The default, `unproven`, is leg 1's rule: the verdict is not
`equivalent`, is not a timeout, and an `inconclusive` one has at least one
cell unproven. `reset_check_failed` requires every `$equiv` cell proven,
`reset_check.status` `failed` and the diagnostic `fsm_reset_mismatch`; any
other outcome fails the run, including one where the reset check did not
run.

| control | against | edit | on the committed inputs |
|---|---|---|---|
| `rtl-ge-to-gt` | `synth` | the RTL's `mm_sum >= mm_m2` becomes `>` | `inconclusive`, 16 of 129 cells unproven |
| `rtl-exp-bit-inverted` | `synth` | the RTL's exponent-bit test is inverted | `inconclusive`, 18 of 112 unproven |
| `map-swapped` | `synth` | the first two codes of the map exchange encodings | `inconclusive`, 18 of 41 unproven |
| `gate-two-hot` | `as-built` | `_0596_` becomes an `or2_1`, which can set a second FSM bit | `inconclusive`, 3 of 127 unproven |
| `gate-reset-zero-hot` | `as-built` | state flop `_1293_` resets to 0, not 1 | `inconclusive`, 3 of 127 unproven |
| `gate-reset-two-hot` | `as-built` | state flop `_1294_` resets to 1, not 0 | `inconclusive`, 3 of 127 unproven |
| `rtl-done-reset-x` | both | the RTL resets `done` to `1'bx`, not `1'b0` | every cell proven (145 and 127); the reset check fails with `fsm_reset_mismatch` |

The cell totals of the first three differ from the pair's 145 because klt
stops pairing wires it cannot prove and re-runs (cut-point refinement).

`rtl-done-reset-x` shows the reset check can fail. An undefined gold value
constrains nothing, so the induction accepts the mutant, and only the
reset check refuses it.

**What the move onto klt lost.** Records up to `20261230-161947-78b4d5a`
came from a runner that called the pinned Yosys directly. Two things it
showed are not shown here:

- `gate-reset-zero-hot`, `gate-reset-two-hot` and `map-swapped` each used
  to fail their own reset check. klt runs the reset check only when every
  `$equiv` cell is proven, and the induction already refuses these three.
  They are still detected, with cells unproven. This opens no gap in what
  is refused: both checks compare the same pairs, and the asynchronous
  reset is part of every induction step, so a wrong but defined reset value
  leaves cells unproven. An undefined one passes the induction and is
  caught by the reset check, as `rtl-done-reset-x` shows.
- `gate-two-hot` was also proven without `-undef`, a false pass that
  showed why undef modelling matters. klt always uses `-undef` for a mapped
  proof, so that run cannot be repeated through it.

**What this leg does not prove.**

- **Correctness against `pow`.** It shows the netlists compute what the RTL
  computes; whether the RTL computes modular exponentiation is the
  simulation legs' claim.
- **Other WIDTHs, other corners, timing.** One liberty corner's functional
  cell models, as in leg 1, and nothing timed.
- **Register states reset never reaches.** The claim starts at reset, and
  its induction hypothesis is that the pairs correspond.
- **A different encoding.** The map is `fsm_recode`'s export for this RTL on
  this Yosys build; an RTL edit that moves an FSM state changes the map the
  next run generates, and needs a fresh record.

**The stopgap this replaced.** `CLAUDE.md` directs engines through `klt`.
klt 0.8.0, the pin when this leg was first built, had no field for the FSM
encoding map
([klayout-tools#10176](https://github.com/2AMLogic/klayout-tools/issues/10176)),
so the leg called the pinned Yosys directly. Champion approved that for
issue #697 as a bounded stopgap with a retirement condition: once a pinned
klt supported FSM maps and sound equivalence, with an illegal-state
negative control, rerun the leg through `klt` with a committed request,
record the replacement evidence, and retire the runner. klt 0.10.15 meets
it, and issue #1844 carried it out. The earlier records stay as history.

### Trying the method on other netlists or another library

The runner defaults to the committed requests and the sky130A PDK. It needs
no PDK when every liberty is given by path; it still needs `klt`.

Everything comes from the request. Write one anywhere, with `liberty` or
`liberty_fallback` as a path (absolute, or relative to the request) instead
of a bare `pdk-<name>.lib`; `--pdk NAME` picks another PDK for the bare
form:

```bash
python3 verification/equiv/run_equiv.py --request /path/to/request-mine.json \
    --negative-control --mutate-cells <nand cell> <nor cell>
```

Without a checks file the control is leg 1's cell swap, and
`--mutate-cells FROM TO` names its cell pair for another library. To prove
RTL against a netlist, name the map as `"fsm_encoding": "synth-mine.enc"`
(a bare name: the runner writes the file) and write `checks-mine.json`
beside `request-mine.json`:

```json
{"fsm_encoding_from": "synthesize-mine.json",
 "controls": [{"name": "gate-two-hot", "edit": "gate",
               "find": "<cell> <instance> (", "replace": "<other cell> <instance> (",
               "expect": "unproven"}]}
```

`fsm_encoding_from` is a `klt synthesize` request, relative to the checks
file, whose `sources` and `hdl_toplevel` are the request's gold side; the
runner generates the map from it. It rewrites only that request's `sources`,
so any other path in it must be absolute. The library and corner it names are
read from the liberty the request's gate side names, never from an installed
PDK, so that side needs a `liberty` or `liberty_fallback`. Each control's `find` must occur exactly once in the input it
edits, and `expect` is optional. The committed `gate-*` controls name
instances of `layout/modexp.v` and sky130 cells, so another netlist needs
its own. A control that cannot be built fails the run.

Caller-supplied files are copied to where the WASI Yosys can read them, so
they may live outside the repository; the summary names the originals with
the hashes of the bytes read. Requests in separate directories may share a
name: each then writes to its own directory under `--out`. With a liberty by path the summary reports no
PDK for it and the PDK pin unmet, so `--require-pins` fails: such a run is
an experiment, not evidence for the records below.

The records are under `verification/records/formal-equivalence/`. Each
record pins its inputs in `provenance.inputs`: leg 1 both requests and all
three netlists; leg 2 the RTL, both netlists, both requests and their
checks files, the tie-cell model and the synthesis request the map is
generated from. The map itself is not a committed file; the record states
its sha256. A change to any pinned input fails `check_records.py` until the
proof is re-run and a new record is minted.

## Directory / naming convention

Each distinct claim being verified gets its own experiment directory under
`verification/records/`:

```
verification/records/
  <experiment-slug>/                 # e.g. width-cross-check, synthesis-baseline
    records/
      <record-id>.md                 # append-only summary record
    artifacts/
      <record-id>/                   # frozen inputs/outputs for this run
        ...                          # e.g. per-WIDTH vector transcripts,
                                      # the raw klt JSON envelope, a mapped
                                      # netlist snapshot
```

- **`<experiment-slug>`** — short, descriptive, kebab-case name for the
  claim being verified. The slugs in use are `width-cross-check`,
  `synthesis-baseline`, `place-and-route`, `drc-lvs`, `gate-level-sim`,
  `cycle-price`, `sta-corner-sweep` (standalone multi-corner STA of the *committed* routed
  DEF via `klt sta`, distinct from `place-and-route`'s own per-corner
  rebuild sweeps — see that directory's records for why the two are not
  interchangeable), `power-estimate`, `antenna` (the per-gate
  antenna-ratio verdict on the committed routed GDS from `klt erc --pdk
  sky130`; its full report is in the artifact store and git holds the derived
  summary — see `antenna/README.md`), and `formal-equivalence` (equivalence
  proofs between netlists and from the RTL to its netlists, both through
  `klt equiv`; see "Formal equivalence" above). One directory
  per distinct claim, not per run.
- **`<record-id>`** — unique and traceable:
  `<YYYYMMDD>-<HHMMSS>-<short-git-sha>` (e.g. `20260808-031948-5488082`),
  identical grammar to the analog canaries' convention. Re-runs mint a new
  `<record-id>`; nothing under `records/` or `artifacts/` is ever edited in
  place. `<short-git-sha>` is the design's git revision at the time the
  record was minted (necessarily the parent commit, since the commit that
  adds the record cannot cite its own hash).
- **`artifacts/<record-id>/`** is not a "corner" directory in the analog
  sense (a digital run has no PVT sweep) — it holds whatever raw outputs
  substantiate that specific record: per-`WIDTH` JSONL vector transcripts
  for a cross-check record, the raw `klt synthesize` JSON envelope plus a
  mapped-netlist snapshot for a synthesis record, and the equivalent
  raw outputs for the `place-and-route`, `drc-lvs`, `gate-level-sim`,
  `sta-corner-sweep` and `power-estimate` records.
- **`artifacts/<record-id>/candidates/`** (introduced by issue #132) is for
  the one case where a record's evidence is *not* about the committed
  design: measurements of **candidate** builds — a "what would it take?"
  matrix produced in the gitignored `flow/build/` scratch tree against
  copies of the sources. A `candidates/` subtree must (i) live under a
  record whose main claim **is** about the committed design, so the two can
  never be confused, (ii) carry its own `README.md` saying in its first
  paragraph that nothing in it is landed and what the committed design's
  number is instead, and (iii) clear the same `CLAUDE.md` correctness gate
  as anything else reported here — a candidate whose cocotb suite does not
  pass at every verified `WIDTH` is not reported at all. It exists so a
  negative or deferred result ships with the measurement that justifies the
  deferral, rather than as an unevidenced assertion that "we looked into
  it".

## Artifact store (manifest-forward evidence)

New run evidence keeps its raw bytes out of git. Bytes go to the fleet
artifact store with `klt artifact put`; git keeps a manifest under
`manifests/artifacts/<experiment>-<record-id>.manifest.json` (name, size,
sha256, `artifact:` URI per object) plus the record `.md`. Evidence bytes are
private and manifests are public, so a manifest is safe to commit.

- `python3 verification/cross_check.py --mint-record --author "NAME (issue #N)"`
  does this itself for the `width-cross-check` transcripts: it stages them in
  the git-ignored `.artifact-staging/`, stores them, writes the manifest, and
  only then writes the record. It fails closed -- if `$KLT_ARTIFACT_BROKER` is
  unset, `klt` lacks `artifact put`, the broker is unreachable, the
  manifest `klt` wrote fails the `check_artifact_manifests.py` check below,
  or that manifest has no entry under one of the transcripts' names (issue
  #1857), it exits nonzero and writes no manifest and no record. There is no
  fallback to committing bytes. Mint records deliberately, outside routine
  CI, since each invocation that succeeds creates a new record.
  - `--author` is required with `--mint-record`: the record's
    **Timestamp / author** line is evidence provenance, not a constant.
  - `--seed` must be the pinned base seed (the default) with `--mint-record`:
    the record's **Run configuration** names that seed, so any other value
    exits nonzero before the simulation runs and before anything is stored.
    A custom `--seed` is for exploratory runs without `--mint-record`.
  - A `WIDTH` whose transcript holds no vectors is never a pass and never
    mints (issue #693): `--cases 0` with `--mint-record` runs, reports
    `RESULT: FAIL`, exits nonzero, uploads nothing and writes no record or
    manifest, because an empty transcript proves nothing about the `WIDTH`
    (see the run section above for the exact output).
  - `--supersedes RECORD_ID` retires an existing record of the same
    experiment, writing that id into both the `record-meta` `supersedes` key
    and the **Supersedes** bullet. Repeat the flag to retire several live
    records with one fresh record (one id is written as the scalar spelling,
    several as a JSON list and a comma-separated bullet). That is what exempts the retired record
    from `check_records.py`'s hash-freshness check, so it is the only way to
    replace a live record once a hashed input (`rtl/modexp.v`,
    `verification/cross_check_tb.py`, `verification/_dut.py`) has changed.
    An id with no matching record exits nonzero *before* the simulation
    runs and before anything is stored -- `klt artifact put` is permanent,
    so a typo must not get that far. The argument is compared exactly with
    the filename stems in that experiment's `records/`, the same ids
    `check_records.py` resolves `supersedes` against: a path to the record,
    such as `./RECORD_ID`, is not its id and is refused the same way.
  - The mint needs a commit to cite: the id, the metadata's `git_revision`
    and the **Design provenance** bullet all name it. It looks `HEAD` up
    itself, once, before it claims the id, with
    `git rev-parse --verify 'HEAD^{commit}'`. If `HEAD` names no commit -- a
    repository or a branch with none -- the mint exits nonzero with
    `FATAL: no record minted`, stages and uploads nothing, and writes no
    record or manifest (issue #1895). A run without `--mint-record` needs no
    commit; the `git revision:` line it prints says `unknown` there, and
    that text is never written into a record.
  - The record id is claimed exclusively before anything is staged or
    stored. The id is `<UTC second>-<short sha>`, so two mints at one
    revision in one second derive the same one. If a record or manifest
    already uses the id, or another mint in this checkout is still writing
    under it (its `.artifact-staging/<record-id>/` exists), the mint exits
    nonzero with `FATAL: no record minted`, uploads nothing, and leaves the
    existing record and manifest byte-for-byte unchanged. Re-run: a mint in a
    later second derives its own id, and can `--supersedes` the earlier one.
    The claim is per checkout; it does not coordinate separate clones.
  - The upload reuses the `klt` that ran the WIDTHs. `resolve_klt()` uses
    `$KLT` first, then the executable beside the interpreter, then `$PATH`
    (see `docs/environment.md`). A `$KLT` pin covers the upload too (issue #673).
- **Hand-run legs** (`flow/run-*.sh`, `verification/gate-level/run-gate-level-sim.sh`,
  `verification/equiv/run_equiv.py`,
  `klt drc` / `klt lvs`): do not copy raw
  outputs into `artifacts/<record-id>/`
  for a new record. Instead, from a fleet worker:
  1. keep the outputs in an ignored scratch directory
     (`.artifact-staging/<record-id>/`);
  2. `klt artifact put --manifest manifests/artifacts/<experiment>-<record-id>.manifest.json --name <experiment>/<record-id>/<file> <file>...`
     (one `--name` per single-file call);
  3. `klt artifact verify <manifest>` must exit 0;
  4. commit only the manifest and the record `.md`, and cite the manifest and
     each object's name, size and sha256 in the record's **Links**.
- `python3 verification/check_artifact_manifests.py` (part of `npm run lint`)
  validates every manifest: v1 schema, `artifact:` URIs only, no `s3://`,
  `arn:aws:` or `http(s)://` strings (the broker URL is never written into
  the repo), and no *newly* committed file whose sha256 matches a manifest
  entry. The writer (`artifact_store.py`) runs the same check before it
  copies a stored manifest into the checkout, so a mint and this lint hold
  one manifest contract. Both hand the check the file's bytes and it decodes
  them itself (strict UTF-8, CRLF and CR read as line feeds), so a manifest
  that is not UTF-8 is a finding like any other -- a `FAIL` line naming the
  first bad byte here, `FATAL: no record minted` from a mint -- and the
  manifests after it are still checked.
  - "Newly" means changed relative to the merge-base with `--base-ref`
    (default `origin/main`): added, modified, or changed in type, such as a
    symlink replaced by a regular file (issue #1893). Only deletions are
    left out -- a deleted path is no longer committed, even if a tool has
    recreated it untracked. The rule is there to stop a new
    run's raw bytes being committed beside the manifest that replaces them,
    and that is exactly what the diff covers: a copy or rename of legacy
    bytes to a new path still fails, because the diff is taken with
    `--no-renames` and the new path counts as an addition.
  - Scoping it is what makes a *correct* re-run mintable at all. The legacy
    `width-cross-check` and `gate-level-sim` transcripts under `artifacts/`
    predate this convention and are frozen (append-only, below); a pinned-seed
    re-run reproduces those bytes exactly, so the unscoped rule made every new
    manifest collide with evidence nobody is allowed to delete.
  - If the base ref cannot be resolved the checker prints a `NOTICE:` and
    falls back to checking **every** tracked file. It never silently exempts.
  - Limit: this is a PR-time gate. On `main` the merge-base with `origin/main`
    is `HEAD`, so the diff is empty -- the same property `check_records.py`'s
    append-only check already has. CI's lint job checks out full history
    (`fetch-depth: 0`) so the merge-base resolves there.
- Manifest-forward only: evidence already under `artifacts/` and the living
  signoff reports under `layout/` stay where they are (append-only).

## Record format

Each record is a markdown file, `records/<record-id>.md`, with two parts:

1. A machine-readable `<!-- record-meta ... -->` HTML-comment block
   containing JSON (invisible in a rendered preview, trivially parseable
   with the stdlib `json` module — no YAML dependency). Required keys:

   - `record_id` — must equal the filename stem.
   - `experiment` — the experiment-slug this record belongs to.
   - `supersedes` — `null`, the `record_id` of a prior record in the
     same experiment directory this one corrects/replaces (scalar spelling,
     used by every record committed before issue #336), or a list of such
     `record_id`s when one record retires several live ancestors. Ids in a
     list must be distinct, must exist in the same experiment, and must not
     name the record itself; `[]` means none.
   - `git_revision` — the full design git revision this record was
     produced against.
   - `provenance` — the klt provenance block:
     - `klt_version`
     - `pdk.name` / `pdk.version` — the resolved PDK name/version, or
       `"n/a"` when the run has no PDK dependency (e.g. the Icarus-only
       cross-check, which never touches a standard-cell library).
     - `deck.content_hash` — the liberty/PDK deck's content hash klt
       reports, or `"n/a"` when not applicable.
     - `inputs` — a non-empty list of `{"path": ..., "content_hash": ...}`
       for every source file this record's claim depends on (at minimum,
       the RTL under test). Hashes use klt's own `"sha256:<hex>"` format.

2. Human-readable prose bullets, each a **required field**:

   - **Record ID** — matches the metadata block and the filename.
   - **Claim** — which spec/doc line this record substantiates (e.g.
     `docs/baseline.md#the-measurement`, or `spec/modexp.md#<anchor>`).
   - **Design provenance** — `rtl` (`rtl/<file>.v` @ `<git-sha>`),
     `netlist` (post-synthesis) or `layout` (post-P&R, extracted), as the
     whichever the claim was measured against — analogous to the analog
     convention's schematic/extracted distinction. All three forms are in
     use: e.g. the `place-and-route` records are the `netlist` form, the
     `power-estimate` records the `layout` form.
   - **Run configuration** — the exact tool invocation and settings (engine,
     `WIDTH` set, case count, seed, PDK corner, clock constraint, ...).
   - **Statistical convention** — sample size / seed for a randomized claim,
     or `N/A` for a single deterministic run (e.g. one synthesis pass).
   - **Result** — the measured outcome(s) and an overall pass/fail against
     the claim.
   - **klt provenance** — human-readable echo of the metadata block's
     `provenance`, including the informational case where klt did not drive
     the run (see "Why a separate cross-check driver").
   - **Links** — paths to the driver/testbench script(s), the design under
     test, and the raw artifacts under `artifacts/<record-id>/`.
   - **Timestamp / author** — ISO-8601 UTC timestamp and who (human or
     agent) minted the record.
   - **Supersedes** — `none`, the prior `<record-id>` this corrects, or a
     comma-separated list of prior `<record-id>`s.

## Append-only rule

`records/*.md` and `artifacts/**` are never edited or deleted after
creation. A re-run or correction always mints a new record with a new
`<record-id>`; a correction references the record it supersedes via the
**Supersedes** field rather than overwriting it in place. This applies even
to typo fixes — the append-only guarantee is what makes `verification/`
usable as an evidence trail.

## Provenance staleness (the point of the klt hash block)

A record's `provenance.inputs[].content_hash` pins the exact source content
the claim was measured against. `check_records.py` recomputes those hashes
from the current working tree for every **live** record (a record no other
record's `supersedes` field names) and fails if they no longer match — the
RTL changed since the record was minted, so the record's claim can no longer
be trusted at `HEAD` and a fresh record is required. A cited file that is
gone, or that cannot be read (a directory now sits at its path, say), fails
each live record citing it the same way: the linter reports it and goes on
to the remaining records and the append-only check. Superseded records are
exempt from this re-check: they are frozen history describing what was true
at the commit they cite, not a live claim about the current tree.
Supersession is scoped the way `supersedes` itself is — to the same
experiment directory. Record ids are unique per experiment, not repo-wide
(`drc-lvs` and `gate-level-sim` both hold a `20260816-174310-5e656e5`, each
with its own successor), so only a successor in a record's own experiment
freezes it; a live record that merely shares an id with a superseded record
elsewhere stays live and goes stale on its own.

**Semantic-merge races and list-valued `supersedes`.** Two PRs that edit
the *same* source file in non-overlapping regions can merge cleanly (no
textual conflict) while each PR's own evidence record — minted against its
single-PR branch tip — pins a `content_hash` that matches neither the
merged file nor the other PR's record. This can leave **several independent
live records** simultaneously stale on the same shared-file hash (#69 is
the worked example). Mint **one** fresh record against the merged working
tree and name every live ancestor it clears in `supersedes` as a list
(`cross_check.py --mint-record --supersedes A --supersedes B`, or by hand:
`"supersedes": ["A", "B"]` and `- **Supersedes**: A, B`). Records already
committed keep their scalar spelling; the linter accepts both, and the
append-only rule means no existing record is rewritten. The linter also
cross-checks the two spellings against each other: the **Supersedes**
bullet must name the same set of ids as the metadata (free prose around
the ids is fine, and a record the bullet explicitly says it does *not*
supersede doesn't count; the exemption is per occurrence, so an id the bullet
also affirms elsewhere is still claimed). Bullet ids are read from the first
line plus continuation lines only while the list visibly wraps (the previous
line ends in `,` `;` `&` `and` or `or`); ids on an unseparated continuation
line are treated as explanatory prose and are **not** cross-checked. The
append-only rule requires this limit: the frozen records
`drc-lvs/20260817-002327-4dd3bfa` and `drc-lvs/20260817-002415-4dd3bfa` name
other record ids in continuation prose, so reading continuations
unconditionally would fail them.

*Legacy workaround (history, issue #336).* Before `supersedes` accepted a
list, the fix was a **pair of twin records** minted together, each naming one
stale record and cross-linking via "Links" — which left N live records again
and forced N twins on the next run. Do not mint new twins. See
`verification/records/drc-lvs/records/20260817-002327-4dd3bfa.md` and its
twin `20260817-002415-4dd3bfa.md` for the worked example of the old form.

## What CI runs vs. what stays local (explicit split)

CI (`.github/workflows/ci.yml`) runs the **tool-light legs only**, on the
same `klayout-tools==0.10.15` / `cocotb==2.1.0` pins as the local environment
(`docs/environment.md` → "Pinned versions"; one klt release for every leg
since #246, enforced by `check_pins.py`), plus the runner's distro `iverilog`:

- **`records`** — `npm run lint:checks` (`package.json`): first the Loom
  suite-runner's hermetic self-test (`scripts/tests/test-run-loom-suites.sh`,
  #338) — the runner that decides whether `guard-hooks` ran anything; then
  the pin-sync and artifact-manifest checkers, the design-env suite, and every self-test
  under "Contents" -- discovered, not listed (#712): `scripts/run-self-tests.sh`
  runs every tracked `test_*.py` under `verification/` carrying a module-level
  `if __name__ == "__main__":` guard, skips a cocotb-importing one, and fails
  on one with neither, so a new self-test is gated without an edit to
  `package.json`; then the record linter once, as `npm run lint:records
  -- --require-append-only --base-ref <base>`, where `<base>` is the merge
  queue group's own `base_sha` for `merge_group` runs (an empty or
  unresolvable one fails) and `origin/main` for every other event — one
  full record scan carries the strict append-only check against the
  event's base, not two; plus `compileall` / `bash -n` over the
  verification, `flow/` and `scripts/` scripts.
- **`cross-check`** — the multi-`WIDTH` cross-check (`npm run test`): one
  `klt functional-verification` request per `WIDTH` over Icarus/cocotb, no
  PDK, its transcripts kept with `--transcript-dir`; then a second
  500-case run at `WIDTH` = 4 and 6, asserting that its vector transcripts
  and the first run's are byte-identical at both — the pinned seed is
  verified, not just asserted. Then the exhaustive in-domain sweep at
  `WIDTH` = 4 and 5 (`--exhaustive`, above), run twice with the two runs'
  transcripts compared byte for byte; then the interface-contract regression
  (`npm run test:interface`: the committed request, then `WIDTH` = 4, 6, 8,
  16) and its mutant check (`npm run test:interface:mutants`), both through
  `klt functional-verification` on the same install; then the seeded-mutant check
  (`npm run test:mutation`, "Seeded-mutant check" above): 10 of its 11
  mutants must be killed and the 11th documented equivalent, so an edit the
  gate cannot see fails the build. It measured 83 to 88 s with every leg run
  for every mutant (locally, on the pinned klt/cocotb and Icarus 13.0; 122 s
  on a loaded shared host),
  about the two-minute budget the proposal set for making it a CI step; a
  survivor fails the step with its copy and transcripts kept.
- **`signoff`** — the verdict of record (issue #130; `signoff/README.md`):
  `run-signoff.sh --check` re-renders the T1 tier-verdict report from the
  committed block manifest and byte-compares it against the committed
  `tier-report.json`; `klt signoff --attest 1/9/10 --check` re-runs those
  inventories' mechanical checks against their committed envelopes (item
  9's includes a live 5-case cold start of the cross-check — hence the
  `iverilog` + `cocotb` install); and
  `gen_characterization_envelope.py --check` checks the item 8 envelope and
  manifest pin (#266). No PDK.
- **`guard-hooks`** — the vendored Loom guard-hook regression suites
  (`.loom/hooks/tests/*.sh`) through the repo-owned runner
  `scripts/run-loom-suites.sh` and its two skip manifests, so a `chore: resync
  installed Loom surfaces` commit that silently reverts a merged fix fails the
  build (#107, #185).
- **`curator-idempotency-suites`** — the one hermetic Curator
  heartbeat-idempotency suite
  (`.loom/scripts/tests/test-dep-recheck-prior-marker.sh`, #154), run
  directly.

The seeded-mutant check needs no PDK either; `npm run check:ci` runs it
after the lint, test and interface-contract legs, as CI's `cross-check` job
does. Its
self-test runs in `records` with the others.

CI does **not** run `klt synthesize`, `klt place-and-route`, `klt sta`,
`klt drc` / `klt lvs` / `klt erc`, the gate-level simulation legs under
`verification/gate-level/` (those need the PDK's own Verilog cell models),
or the formal-equivalence legs under `verification/equiv/` (they need the
PDK's liberty and the pinned Yosys) —
those legs need a fetched `sky130A` PDK (and, for place-and-route,
`openroad`), which are pinned and installed locally per
`scripts/setup-env.sh` / `docs/environment.md` rather than provisioned in
CI. Those legs are **run locally and recorded**: a contributor with the
pinned environment runs the `klt` entry point (`klt sta` directly;
`flow/run-par.sh`, `verification/gate-level/run-gate-level-sim.sh` and
`verification/equiv/run_equiv.py` wrap the multi-step ones),
verifies the result, and mints a record with `--mint-record` (or by hand,
following the format above), exactly as the records under
`verification/records/` were produced. This split is a stated, deliberate
design choice, not an omission — see the issue that introduced this
document (#5) for the cost rationale.

## Enforcement

This convention is checked, not merely documented.
`verification/check_records.py` runs as `npm run lint:records` (see
`package.json`; `npm run lint` composes it with the sibling checkers for
local use) and once in the `records` job in `.github/workflows/ci.yml`,
under `--require-append-only` against the event base. It needs nothing but
Python 3 and `git`, reads tracked files only, and fails on:

- a record missing a required field (metadata key or prose bullet), or with
  a placeholder/empty value;
- a filename or metadata `record_id` that is not a well-formed
  `<record-id>`, or the two disagreeing;
- a `supersedes` value (scalar or list element) naming a record that does
  not exist in the same experiment directory, a duplicate or self-reference
  within a list, or a value that is not `null`/`"none"`/a record id/a list of
  record ids;
- a live record whose `provenance.inputs[].content_hash` no longer matches
  the current working tree, or whose cited input is missing from it or
  cannot be read there (see "Provenance staleness" above);
- **append-only violations**: any file under `verification/records/`
  modified, renamed, or deleted relative to the merge base with
  `origin/main` (`--base-ref` to override, `--require-append-only` to turn
  an unresolvable base ref into a failure instead of a `SKIP` — this is how
  CI runs it). Deleting *every* record does not exempt a change from this
  check: an absent or empty records tree is itself reported as an error and
  the append-only diff still runs, so a wholesale deletion is named as the
  violation it is rather than misdiagnosed as a missing directory.

`npm run lint` (`package.json`) also runs the sibling checkers, each held
to the linter's standard — one executable negative case per drift class,
since a checker that silently stops catching a violation is worse than none:

- `verification/test_check_records.py` — the linter's own self-test: one
  negative case per bullet above, plus positive controls (a valid record
  passes, *adding* a record is allowed, a superseded record is exempt from
  the freshness re-check), driving the real linter as a subprocess against
  a throwaway fixture repo. Adding a new rule to this document means
  adding its negative case there.
- `verification/check_pins.py` (self-test `test_check_pins.py`) — validates the
  shared release declarations `KLT_VERSION` in `scripts/klt-pin.sh` (an exact
  PyPI release) and `COCOTB_VERSION` in `scripts/cocotb-pin.sh` (both
  side-effect-free, neither duplicated in `scripts/setup-env.sh`) and fails if
  either, or any pin constant in `scripts/setup-env.sh`'s pinned-versions
  block (`CIEL_VERSION`, `CIEL_SKY130_VERSION`,
  `YOWASP_YOSYS_VERSION`, `YOWASP_YOSYS_WASM_SHA256`), is missing from
  `docs/environment.md`'s "Pinned versions" table, or if that table names a
  revision, digest or pinned-package version the pin files do not pin. In
  `.github/workflows/ci.yml` it also rejects a `klayout-tools @ git+` install
  and a `cocotb==<version>` install that hard-codes a version: CI takes both
  releases from the pin files (`KLT_VERSION` since #551, `COCOTB_VERSION`
  since #558, which retires #365's three-way version comparison), each
  through its one shared installer (`scripts/install-klt.sh` since #596,
  `scripts/install-cocotb.sh` since #582), and
  `scripts/test-design-env.sh` proves the consumers honour them: it bumps
  each pin file in a sandbox and watches `scripts/setup-env.sh` and that
  pin's installer (run directly against stubbed `pip` and `klt`) move, holds
  every shell consumer of a pin -- both installers, `scripts/setup-env.sh`
  and `verification/signoff/run-signoff.sh`, which read it through the one
  sourced helper `scripts/pin-env.sh` -- to stopping with its `FATAL` line
  before any tool runs when that pin file is missing, declares no version,
  or declares an empty one, and holds each CI job (`cross-check`,
  `signoff`) to invoking each installer exactly once. It also executes the
  retry command `scripts/setup-env.sh` prints when its package install
  fails, from a checkout path containing a space and a backslash -- once
  more with the script's `echo` expanding backslash escapes (`xpg_echo`) --
  and holds it to the same venv `pip` and the same exact requirements, each
  an argument of its own, as the failed install, minus `--quiet` (issue
  #692).
  `docs/environment.md`'s table is part of the pin's mechanism: a reader
  who trusts it while the script provisions something else is running an
  unidentified tool (issue #141). Frozen evidence artifacts that restate a
  pin (e.g. `rerun-pinned-synthesis.sh` under a record's `artifacts/`) are
  deliberately **not** checked — they are frozen at the build they measured.
- `verification/gate-level/test_spice_to_verilog.py` — the post-route
  netlist converter's own self-test: a converter that silently stops
  noticing that its output disagrees with the layout extraction would
  produce a *passing* gate-level run against the wrong netlist, with no
  test failure attached to it. Its synthetic fixtures need no PDK and no
  simulator; its committed-artifact case is what catches a *stale*
  `modexp_post_route.v`.

## Worked example

The records under `verification/records/` illustrate the format; the two
minted when this convention was introduced are the `rtl` form:

- `verification/records/synthesis-baseline/records/<record-id>.md` —
  reproduces the 682-cell `WIDTH=16` synthesis measurement
  `docs/baseline.md` describes, driven through `klt synthesize` unmodified;
  `provenance.pdk` and `provenance.deck.content_hash` are populated from
  klt's own JSON envelope.
- `verification/records/width-cross-check/records/<record-id>.md` —
  reproduces the `WIDTH` = 4/6/8/16 x 500-case bit-exact cross-check,
  driven by `cross_check.py`; `provenance.inputs` covers both
  `rtl/modexp.v` and `cross_check_tb.py`, since the testbench's own content
  is part of what makes the recorded vectors reproducible. A record minted
  from issue #696 on also pins `_dut.py`, the helper the testbench drives
  the inputs and reads the result through; the two records committed before
  that list only the first two files and are frozen as minted.

The later experiment directories (`place-and-route`, `drc-lvs`,
`gate-level-sim`, `sta-corner-sweep`, `power-estimate`,
`formal-equivalence`) carry the same format at the `netlist` / `layout`
forms. The earliest `width-cross-check`
records predate the closed klt parameter-override gap (see above) and are
frozen as minted.
