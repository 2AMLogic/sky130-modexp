# Environment

This document records the pinned tool/PDK versions this repo's evidence
records are produced against, and how to reproduce that environment from a
clean checkout. `verification/records/**/*.md` cite these versions (in each
record's `klt provenance` field); if you re-pin anything here, mint fresh
records rather than editing old ones (see `verification/README.md`'s
append-only rule).

## Provisioning: `scripts/setup-env.sh`

```bash
./scripts/setup-env.sh
```

This creates a local `.venv`, installs `klayout-tools` (`klt`) into it at
the pinned revision below, installs the pinned **Yosys/ABC build** into it
and verifies that build by content, fetches the pinned `sky130A` PDK version
via `ciel` (into `~/.ciel`), checks `iverilog` / `openroad`, and reports what's still
missing with an actionable install pointer, never a traceback. For
`openroad` specifically: if it's not already on `$PATH` and `docker` is
available, it wires up `.venv/bin/openroad` as a symlink to the pinned
Docker route automatically (see "OpenROAD" below) rather than reporting it
missing. It is safe to re-run; it reuses an existing `.venv` and an
already-fetched PDK version.

`yosys` is deliberately **not** taken from `$PATH`: the script installs it
into `.venv` and exposes it as `.venv/bin/yosys`, so activating the venv is
what makes `klt synthesize` run the pinned mapper. A host `yosys` on `$PATH`
is reported as a note, not accepted as the tool — see "Yosys and the
embedded ABC build" below for why that distinction is load-bearing.

Activate the venv for interactive use with:

```bash
source .venv/bin/activate
```

**Stub-driven self-tests and the in-checkout `.venv` (issue #580).** The
Python drivers resolve `klt` as `$KLT` → the `klt` **beside the running
interpreter** (`.venv/bin/klt`, once the venv above exists) → `$PATH`
(`resolve_klt()` in `verification/_repo_utils.py`). The fleet stager
(`flow/stage-par-corners-fleet.py`) resolves through the same helper with the
checkout's `.venv/bin/klt` in place of the beside-interpreter leg, and
refuses a `$KLT` that cannot be executed instead of staging with another
installation (issue #574). The cross-check
self-tests that drive a stub `klt` (`verification/test_cross_check_fail.py`,
`verification/test_cross_check_mint.py`) therefore pin it through `$KLT`
rather than relying on `$PATH` alone; without that pin a provisioned
in-checkout `.venv` makes the real `klt` shadow the stubs, and `npm run lint`
is red locally while CI -- which has no in-repo venv -- stays green. If a
stub-driven test fails only on your machine, check for a `klt` beside the
interpreter running it, and set `$KLT` to the binary you intend to drive.

## Pinned versions

| Component | Pinned to | Resolved via |
|---|---|---|
| `klayout-tools` (`klt`) | PyPI release `0.8.0` (tag [`v0.8.0`](https://github.com/2AMLogic/klayout-tools/releases/tag/v0.8.0), commit `c572046be644`); `klt --version` prints `klt 0.8.0` | Declared once in `scripts/klt-pin.sh` (`KLT_VERSION`), which `scripts/setup-env.sh`, `verification/signoff/run-signoff.sh`, and `flow/stage-par-corners-fleet.py` read directly and both CI installs (`cross-check` and `signoff`) read through `scripts/install-klt.sh`, the one shared CI installer (`pip install "klayout-tools==0.8.0"`, then `klt --version`). `verification/signoff/run-signoff.sh` refuses any other version (issues #165, #218, #246). All legs share this one pin; a git build reports a `.devN+g<sha>` version and does not satisfy `==0.8.0` (klayout-tools#2823) |
| T1 tier checklist | upstream doc at tag [`v0.8.0`](https://github.com/2AMLogic/klayout-tools/blob/v0.8.0/docs/design-evidence-tiers.md) (sha256 `a26b90262320d0fbd32b3f549a02b6300832706041797a559d8bf6bdb62efdc7`), the tag the signoff klt is pinned to | the byte-identical copy bundled inside the pinned `klayout-tools==0.8.0` wheel: `klt signoff` resolves it from the installed package by default, and `verification/signoff/run-signoff.sh` clears an inherited `KLT_TIERS_DOC` override so nothing else can point the graded invocation elsewhere |
| Yosys + its embedded ABC | PyPI `yowasp-yosys==0.68.0.0.post1208`, verified by content: `yowasp_yosys/yosys.wasm` = `sha256:e37a7e65e3fa4efbbd64a9c1b0e906be16cdc6c4d5273109d17537f78449f38c` | `pip install "yowasp-yosys==0.68.0.0.post1208"` into `.venv`, then `.venv/bin/yosys -> yowasp-yosys` (what `scripts/setup-env.sh` step 3 runs; it **fails the whole provision** if the digest does not match) |
| `sky130A` PDK | `open_pdks` commit `f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7` | `pip install ciel==2.6.1`, then `ciel enable --pdk-root ~/.ciel --pdk-family sky130 -l sky130_fd_pr -l sky130_fd_sc_hd f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7`; `ciel` itself is pinned `2.6.1` (what `scripts/setup-env.sh` step 4 runs, and it fails if the tree's `SOURCES` names another revision or `libs.ref/sky130_fd_sc_hd` is absent) |
| `cocotb` | `2.1.0` (the floor `klayout-tools==0.8.0`'s own `functional-verification` extra declares: `cocotb>=2.1.0,<2.2`) | `pip install "cocotb==2.1.0"` alongside `klt` by `scripts/setup-env.sh`, and the same pin by both CI installs (`cross-check` and `signoff`), which run `scripts/install-cocotb.sh`: all three read the release declared once in `scripts/cocotb-pin.sh` (`COCOTB_VERSION`). 2.1.0 is also what makes `request.options.defines` usable: it passes define values raw (`-DNAME=value`), whereas 2.0.1 quoted every value as an SV literal, which turned `` `UNIT_DELAY #1 `` into a quoted macro body that breaks the sky130 cell models |
| Python | <= 3.13 (the pinned cocotb refuses to build on 3.14+) | `scripts/setup-env.sh` auto-selects `python3.13` > `3.12` > `3.11` > `3.10` > `python3`, whichever is the newest compatible interpreter found on `$PATH` |

`scripts/klt-pin.sh` (`KLT_VERSION`), `scripts/cocotb-pin.sh`
(`COCOTB_VERSION`), `scripts/setup-env.sh`'s remaining pin constants, and
this table are kept in sync by `verification/check_pins.py`
(run by `npm run lint` and the CI `records` job): a re-pin must update the pin
file and this table in the same change, or lint fails. The rationale paragraphs
below name *previous* pins on purpose and are not checked; neither are frozen
evidence artifacts under `verification/records/` that restate the pin they ran
against.

**`klayout` engine skew (issue #193, 2026-10-15)**: `klayout` is not pinned
here. A fresh venv resolved `klayout==0.30.12`, while the pinned `klt`
(`0.6.0+gdac2b5daceb6`) warns it was tested against `0.30.10`. Decision: keep
`klayout` unpinned. The committed records were produced with whatever resolved
at the time and that is not re-derivable; pinning would change the engine
behind `klt drc` and could invalidate comparison with recorded DRC results
without a re-run. No verdict was observed to change. If pinning is wanted it is
a separate reproducibility decision, to be filed as its own issue.

**Pin rationale (history)**: until #246 (next paragraph) the `klt` pin was a
`2AMLogic/klayout-tools` `main` git SHA, moved forward once per issue as the
upstream fixes this repo's evidence depended on landed: #55 (2026-08-16,
`a482d393`), #78 (2026-09-09, `f77036bf`), #133 (2026-09-23, `dac2b5da`),
#206 (2026-10-17, `36956c68`) and #217 (2026-10-23, `d1dc0fc0`). #141
(2026-09-24) deliberately did not move the pin: its re-spin needed
`constraints.dont_use`, which `dac2b5da` lacked, so it ran in a throwaway venv
at `c66f18fd` and is recorded in
`verification/records/sta-corner-sweep/records/20260924-134500-1a8313b.md`
(reproduction recipe: the sibling artifact
`artifacts/20260924-182806-3193e11/rerun-pinned-synthesis.sh`). Which upstream
PRs each bump picked up, and each bump's verification, are in
`git log -- docs/environment.md` and the append-only records.

**One klt pin for both legs (issue #246, 2026-10-27).** Before #246 the
signoff-report leg (`verification/signoff/`, the CI `signoff` job) carried its
own, newer klt pin from the PDK-heavy evidence legs: first a release
(`0.7.0`, issue #165), then a git SHA (issue #218) because the item 6
`not_applicable` grader (klayout-tools#2865) was in no release yet. Release
`0.8.0` contains it, so both legs now install `klayout-tools==0.8.0` from PyPI
and the SHA-form pins (`KLT_REV`, `SIGNOFF_KLT_SHA`) are collapsed into the one
`KLT_VERSION` constant. Since issue #551 `KLT_VERSION` lives in a single
side-effect-free shell file (`scripts/klt-pin.sh`) read directly by
`scripts/setup-env.sh`, `scripts/install-klt.sh` (the CI klt install both
jobs of `.github/workflows/ci.yml` invoke, since issue #596),
`verification/signoff/run-signoff.sh`, and `flow/stage-par-corners-fleet.py`;
`verification/check_pins.py` validates `scripts/klt-pin.sh` and keeps it in
sync with the table above. Committed DRC/LVS/ERC/P&R records keep citing the
`0.7.1.dev1127+gd1dc0fc090d4` build that produced them; they are append-only
evidence and were not regenerated.

**Yosys/ABC build identity is pinned as of issue #143, and by content, not
by version string.** `yosys -V` does not identify the `abc` build compiled
into the binary, and issue #141 measured that this matters: the same mapping
script at the same nominal version on two hosts produced netlists of
**1204** and **1105** instances, moving the binding corner's `klt sta` setup
slack by **1.06 ns** — across the 100 MHz closure threshold. The pin, its
rationale, and the verdict on whether the 1204-instance netlist is
reproducible are in "Yosys and the embedded ABC build" below.

`klt` in turn resolves `iverilog`/`openroad` and the PDK itself from the
host — it does not vendor them (`yosys` is the exception: `scripts/setup-env.sh`
now provisions it into `.venv` at the pin above). Those are:

| Tool | Used for | Resolved version on the environment these records were produced on |
|---|---|---|
| Icarus Verilog (`iverilog`) | `klt functional-verification`, `verification/cross_check.py` | 13.0 (stable) (`iverilog -V`) |
| Yosys (`yosys`) | `klt synthesize` | 0.68+post (`yosys -V`) — **a description of pre-#143 records' hosts, not a pin, and not a build identity**. From issue #143 forward the binding statement is the `yowasp-yosys` row in "Pinned versions" above; see "Yosys and the embedded ABC build" below |
| OpenROAD (`openroad`) | `klt place-and-route` | `26Q3-1260-g06a5a02279` (`openroad -version`), via the pinned `openroad/orfs` Docker image — see "OpenROAD" below |

Package-manager install for `iverilog` (`yosys` comes from the pin, not from
a host package — see below; `openroad` has its own section):

```bash
# macOS (Homebrew)
brew install icarus-verilog

# Debian/Ubuntu
apt-get install iverilog
```

**Icarus >= 13 is a hard requirement for SDF-annotated runs** (`klt
functional-verification` with `options.sdf` refuses an older Icarus with a
request error: `-ginterconnect`, which a post-route SDF's `INTERCONNECT`
delays require, does not exist before 13.0 —
[klayout-tools#1004](https://github.com/2AMLogic/klayout-tools/issues/1004)).
Ubuntu 24.04's `apt` still ships 12.0, so on such a host 13.0 must be built
from source (issue #133's run host did exactly this):

```bash
git clone --depth 1 --branch v13_0 https://github.com/steveicarus/iverilog.git
cd iverilog && ./autoconf.sh && ./configure --prefix="$PREFIX" \
  && make -j"$(nproc)" && make install
# -> $PREFIX/bin/iverilog reports "Icarus Verilog version 13.0 (stable)"
```

Zero-delay (RTL and Leg 1 gate-level) runs work on 12.0; only `options.sdf`
needs 13.

## Yosys and the embedded ABC build

`yosys` is the one engine this repo pins itself rather than resolving from
the host, and it is pinned **by content**: `yowasp-yosys==0.68.0.0.post1208`,
whose `yowasp_yosys/yosys.wasm` must hash to
`sha256:e37a7e65e3fa4efbbd64a9c1b0e906be16cdc6c4d5273109d17537f78449f38c`.

### Pin rationale (issue #143, 2026-09-24)

Until this pin the Yosys/ABC build identity was not pinned at all, and issue
#141 measured what that costs. Running the same mapping script at the same
nominal `yosys -V` version on two hosts produced netlists of **1204** and
**1105** instances, moving the binding corner's `klt sta` setup slack by
**1.06 ns** — across the 100 MHz closure threshold, flipping an 18-of-18
verdict to 17-of-18.
`spec/decision-records/0005-the-priced-exit-was-run-and-does-not-reproduce.md`
Decision 3 put closing that gap on the critical path for any
cell-exclusion-dependent timing claim, not on the housekeeping list.

**The pin is by content because the version string is exactly what failed.**
`yosys -V` names the Yosys version and says nothing about the `abc` build
compiled into the binary — and `klt`'s own synthesis response carries the
same blind spot: it reports `engine_version: "0.68"` for two builds that map
the same design differently. So the pinned unit is the **artifact**. YoWASP
publishes Yosys as a single `py3-none-any` PyPI wheel containing one
WebAssembly module, `yowasp_yosys/yosys.wasm`, with `abc` compiled into it:
there is no per-host rebuild step for a per-host `abc` to come from, every
host that installs that version executes a byte-identical mapper, and the
module's sha256 is a check anyone can run. `scripts/setup-env.sh` computes
that digest after install and **aborts the whole provision** if it does not
match, rather than warning and continuing — an environment whose mapper is
unidentified must not mint evidence records.

The two alternatives were rejected for concrete reasons rather than by
preference. A **source build** reintroduces exactly the problem: pinning a
Yosys git revision still yields a locally compiled binary, with a locally
compiled `abc` inside it. A **container image** — the route
`scripts/openroad-docker.sh` takes — is the right answer for `openroad`
only because `openroad` has no package at all; Yosys does, and paying a
~1.6 GB image plus a Docker dependency for reproducibility already available
from a ~40 MB wheel is a worse trade. The wheel also drops straight into the
`.venv` `scripts/setup-env.sh` already builds, so the pin adds no new
provisioning mechanism.

**Pinning the version series alone would not have been enough**, which is
worth stating because it is the obvious cheaper alternative. Across the
publicly installable wheels, `0.65`/`0.66` map this repo's frozen bit-serial
request to **1139** instances and `0.67`/`0.68`/`0.69` to **1105**, each
faithfully reporting its own `engine_version`. The instance count tracks the
build, so the build is what gets pinned.

### Is the frozen 1204-instance netlist reproducible? No.

**The 1204-instance netlist is NOT reproducible at this pin, and is not
reachable from any publicly installable Yosys build tried.** Record
`verification/records/sta-corner-sweep/records/20260924-182806-3193e11.md`
re-ran record `20260924-134500-1a8313b`'s committed `klt synthesize` request
under five distinct mapper builds (five distinct `yosys.wasm` digests) on one
host with everything else held fixed — same `klt`, same PDK, same frozen RTL,
same request bytes:

| Mapper build | instances |
|---|---|
| `yowasp-yosys==0.65.0.0.post1154` | 1139 |
| `yowasp-yosys==0.66.0.0.post1165` | 1139 |
| `yowasp-yosys==0.67.0.0.post1190` | 1105 |
| **`yowasp-yosys==0.68.0.0.post1208` (the pin)** | **1105** |
| `yowasp-yosys==0.69.0.0.post1233` | 1105 |

At the pin the answer is **1105 instances / 10158.4928 µm²**, reproduced
across four runs with a byte-identical netlist
(`sha256:d0785125…`, committed with that record so future comparisons are
diffs rather than digest mismatches).

It follows — and this is the part to carry forward — that record
`verification/records/sta-corner-sweep/records/20260923-093000-28a7c96.md`'s
**candidate rows 2, 5 and 6 cell counts are host-specific**. They were
produced by a mapper build that nothing in that record identifies, that no
publicly installable build reproduces, and that therefore cannot be
re-obtained; any timing verdict derived from them — including row 6's
18-of-18 closure at +0.489 ns / 105.14 MHz — inherits that property. Nobody
should spend further effort trying to reproduce the 1204 figure.

### How it's wired up, and one sharp edge

`scripts/setup-env.sh` step 3 installs the pinned wheel into `.venv`,
verifies the wasm digest, and links `.venv/bin/yosys -> yowasp-yosys`. `klt`
shells out to `yosys` **by name**, so `source .venv/bin/activate` is what
makes `klt synthesize` run the pinned mapper; the script prints a note if a
host `yosys` is also on `$PATH`, because without activation that one wins and
the mapper behind your numbers is unidentified again.

The sharp edge: the pinned build is a WASI binary, and its sandbox mounts a
private directory over `/tmp`. A `klt synthesize` run staged under the host
temp directory therefore cannot read back its own generated script, and fails
with a "could not read script file" error. Stage such runs under the repo
(the gitignored `.klt/` is a good home) — record
`20260924-182806-3193e11`'s `rerun-pinned-synthesis.sh` does exactly that and
is the worked example.

Re-pinning is a deliberate act: update `YOWASP_YOSYS_VERSION` **and**
`YOWASP_YOSYS_WASM_SHA256` in `scripts/setup-env.sh` together with the
"Pinned versions" row above, and mint fresh records — the same
"re-pin ⇒ mint fresh records" rule the `klt` pin carries, and with more force
here, since the instance-count table above shows a bump can move the mapping.

## OpenROAD

`openroad` has **no Homebrew formula** (`brew search openroad` returns
nothing) and no common-distro package as of this writing, so it is
provisioned differently from the two tools above: via a **pinned Docker
image**, not a host package. This was a real provisioning gap (issue #13) —
before choosing a route, `2AMLogic/klayout-tools`'s own
[`docs/design/openroad-invocation-survey.md`](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design/openroad-invocation-survey.md)
(its issue #397) was read first, since it already investigated this exact
question from the same class of host (macOS/arm64, Docker Desktop). It
confirmed the `openroad/orfs` image runs real x86_64 OpenROAD/Yosys/KLayout
binaries under Docker Desktop's `linux/amd64` emulation, and flagged that
routing/CTS can crash mid-run under that emulation (an emulation gap, not an
OpenROAD defect — see that survey's "Environment limitation" section). This
repo reuses that route rather than re-deriving it; a from-source
`OpenROAD-flow-scripts` build was rejected as the default path since it is a
multi-hour, multi-dependency build with no reproducibility advantage over a
digest-pinned image.

### Pinned version

| What | Pinned to |
|---|---|
| Image | `openroad/orfs:26Q3-296-gda37dce1c` |
| Image digest | `sha256:ebc8142da6d65d1a1e9a528aa2cedcde356243465dd859af8d3ade51075f8cb2` |
| `openroad -version` (inside the image) | `26Q3-1260-g06a5a02279` |
| `yosys -V` (bundled, unused here — this repo's own `klt synthesize` uses the pinned `yowasp-yosys` in `.venv` above) | `0.67` (`sha1 2d1509d1b`) |
| `klayout -v` (bundled, unused here — `klt drc`'s in-process `klayout` pip package is the tool this repo actually drives) | `0.30.7` |

`scripts/openroad-docker.sh` pins both the image tag and its digest (image
tags on Docker Hub can move; the digest cannot), so a re-run months from now
resolves the exact same binary. Re-pin both together if this is ever
updated, and record the new `openroad -version` string alongside them — P&R
numbers from issues #7/#8/#9 are only comparable across runs against the
same pinned version.

### How it's wired up

`scripts/setup-env.sh` prefers a native `openroad` already on `$PATH`; if
none is found and `docker` is available, it symlinks
`.venv/bin/openroad -> scripts/openroad-docker.sh`, so after
`source .venv/bin/activate`, `openroad` resolves exactly like `iverilog` and
`yosys` do — `klt place-and-route` (or any other caller that shells out to
`openroad` by name) does not need to know it is backed by a container. The
first invocation pulls the ~1.6 GB image; `scripts/setup-env.sh` itself does
not pull it eagerly, only wires up the symlink (no network required for
that step).

`scripts/openroad-docker.sh` can also be run directly (`./scripts/openroad-docker.sh -no_init -exit script.tcl`).
It bind-mounts `${MOUNT_DIR}` (default `$(pwd)`, override `OPENROAD_DOCKER_MOUNT`)
and the resolved PDK root into the container at their identical host paths
(`-v "${MOUNT_DIR}:${MOUNT_DIR}" -w "${MOUNT_DIR}"`, plus
`-v "${PDK_MOUNT_DIR}:${PDK_MOUNT_DIR}"` when the PDK root lies outside the
mount), because `klt place-and-route` bakes absolute host paths into its stage
Tcl scripts — an earlier revision mounted at a fixed container `/workspace`,
which broke those. It also forwards a small allowlist of ORFS-relevant env
vars (`PLATFORM_DIR`, `PDK_ROOT`) if set on the host.

The image and digest it runs are the pin above unless `OPENROAD_DOCKER_IMAGE`
or `OPENROAD_DOCKER_DIGEST` is set. The wrapper resolves the two once into the
one `<image>@<digest>` reference it passes to Docker, and
`./scripts/openroad-docker.sh --print-image-reference` — alone; no Docker
needed — prints that reference. `flow/extract-openrcx.sh` records it in
`openrcx-extract.json`, so a summary names the image that ran even when an
override was set.

### Smoke test

`scripts/openroad-smoke-test.sh` proves the toolchain actually executes,
not merely that it answers `-version`: it drives OpenROAD's Tcl engine
through a real LEF read, `link_design`, `initialize_floorplan`, and
`write_def` sequence against a trivial hand-written one-cell netlist
(`scripts/openroad-smoke/smoke_top.v`) and the sky130hd platform LEF the
image ships. This is toolchain verification only — it is not a P&R
measurement of `rtl/modexp.v` (that is issue #7's job) and writes nothing
under `verification/` or `layout/`. Run it with:

```bash
./scripts/openroad-smoke-test.sh
```

### Reusing the scripts from another depth (`common/` copies)

The flow and verification scripts (`flow/run-par.sh`, `flow/run-corner-sweep.sh`,
`flow/run-sta-corner-sweep.sh`, `verification/gate-level/run-gate-level-sim.sh`,
`verification/gate-level/spice_to_verilog.py`,
`verification/_repo_utils.py`,
`verification/check_pins.py`, `verification/check_records.py`,
`verification/cross_check.py`, `verification/check_artifact_manifests.py`,
`verification/repro_out_of_domain_mismatch.py`,
`verification/gate-level/gate_level_cross_check.py`,
`verification/signoff/check_netlist_freshness.py`,
`verification/signoff/gen_characterization_envelope.py`,
`scripts/design-env.sh`, `scripts/openroad-*.sh`) are written so a
byte-identical copy works from any directory depth. The Python entry points
among them take that depth-independence from `verification/_repo_utils.py`,
so a vendored copy of any of them must carry `_repo_utils.py` beside it, or
one directory up as the in-repo layout has it -- the pair travels together
(`verification/test_check_pins.py`'s nested-copy case asserts exactly this).
The one deliberate exception, `verification/gate-level/spice_to_verilog.py`,
keeps its own `find_repo_root()` precisely so a single-file copy vendors
cleanly. It takes these inputs, all optional here:

| Variable | Meaning | Default |
|---|---|---|
| `REPO_ROOT` | Root of the repository the script operates on | `git rev-parse --show-toplevel`, run from the script's own directory -- for the Python entry points, from `_repo_utils.py`'s directory (`find_repo_root()` is `$REPO_ROOT` if set, else the git lookup from the module's own dir); `check_pins.py --repo-root` and `check_artifact_manifests.py --repo-root` beat it |
| `DESIGN` | Design name used for file names and the top cell/module | The stem of the repo's single `rtl/*.v`; with zero or several RTL files there is no default and the script fails |
| `KLT` | The `klt` executable the shell runners invoke, and the fleet stager (`flow/stage-par-corners-fleet.py`, through `_repo_utils.resolve_klt()`). Set it to run a leg against a specific `klayout-tools` pin (e.g. `. scripts/klt-pin.sh && uv venv /tmp/v && uv pip install --python /tmp/v/bin/python "klayout-tools==${KLT_VERSION}"`, then `KLT=/tmp/v/bin/klt`). A `KLT` that cannot be executed stops the fleet stager before it probes the deck or writes the tarball (issue #574) | `<repo root>/.venv/bin/klt`, else `klt` on `$PATH`, else the script fails. `verification/signoff/run-signoff.sh` honours `KLT` but deliberately skips the `.venv` leg -- its `KLT_VERSION` assertion (from `scripts/klt-pin.sh`) must refuse a `.venv/bin/klt` of any other version rather than silently prefer it |
| `OPENROAD_PIN_FILE` | File holding the `CIEL_SKY130_VERSION="<rev>"` PDK pin that `openroad-docker.sh` checks | `setup-env.sh` next to the script; if that is absent too, the check is skipped with a notice. An explicit but unreadable file is fatal |
| `OPENROAD_SMOKE_DIR` | Directory holding `smoke.tcl` and `smoke_top.v` | `openroad-smoke/` next to `openroad-smoke-test.sh` |

`DESIGN` and `KLT` have exactly one implementation between them:
`scripts/design-env.sh`, which the shell runners source after the
one-line `REPO_ROOT` resolution each still has to do itself (a sourced file
cannot resolve the root by which it is being located). It is the shell
counterpart of `verification/_repo_utils.py` and carries the same constraint
-- the pair travels together, so a vendored `common/` copy of any of those
runners needs `scripts/design-env.sh` alongside it (issue #337).

In this repo the single RTL source is `rtl/modexp.v`, so all four runners
default to `DESIGN=modexp`.

### Alternative: build from source

For a host where Docker isn't viable, `OpenROAD-flow-scripts` also supports
a from-source build —
[`The-OpenROAD-Project/OpenROAD-flow-scripts`](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts),
`./build_openroad.sh --local` — with its own toolchain prerequisites (see
that repo's docs). This repo does not script or pin that route: it is a
multi-hour build with its own maintenance burden, and the Docker route above
already gives a pinned, reproducible `openroad -version`. Revisit if a build
host without Docker ever needs to run this flow.

## Why local, not CI, for the PDK-heavy legs

CI (`.github/workflows/ci.yml`) does not fetch `sky130A` or provision
`openroad` — provisioning a real PDK (or a Docker-backed `openroad`, now
pinned per the "OpenROAD" section above) in a hosted CI runner on every PR
is a real, recurring cost this repo has chosen not to pay per-PR. Instead:

- CI runs the tool-light legs only: the multi-`WIDTH` cross-check and the
  interface-contract regression (both Icarus/cocotb, no PDK) and the
  evidence-record linter. CI installs
  `iverilog` from the runner's distro packages, and `cocotb` plus `klt` at
  the versions pinned above -- `verification/cross_check.py` and
  `verification/interface_check.py` drive each
  `WIDTH` through `klt functional-verification`, so that leg needs `klt` on
  `$PATH` even though it touches no PDK. The `iverilog` version there is
  whatever the runner image ships, not the version in the table above. That is
  deliberate — the cross-check is a bit-exactness claim about the RTL, and
  a *second* simulator build agreeing is corroboration, not drift. Records
  are only ever minted locally against the pinned versions above.
- `klt synthesize` / `klt place-and-route` / `klt drc` are run locally by a
  contributor with `scripts/setup-env.sh`'s environment provisioned, and the
  result is committed as an append-only record under `verification/records/`
  (see `verification/README.md`).

This split is stated explicitly, not left implicit — see
`verification/README.md`'s "What CI runs vs. what stays local" section,
which this document is cross-referenced from.
