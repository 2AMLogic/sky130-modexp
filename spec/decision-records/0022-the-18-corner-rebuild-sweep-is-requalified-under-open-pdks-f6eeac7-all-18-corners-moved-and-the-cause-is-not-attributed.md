# 0022: The 18-corner rebuild sweep is re-qualified under `open_pdks f6eeac7` on record `20261219-181017-9a0e7d6`: all 18 corners moved, the cause is not attributed, and record `0009` Decision 3's sweep entry is superseded

- **Status**: proposed
- **Date**: 2026-12-19
- **Decided by**: Builder proposal on issue #657, executing option `a` of the
  decision on that issue (accept the verified successor and disclose the
  movement in a new decision record), auto-selected under `--yolo`
  (confidence 82%, attended `/fleet:decide` round `20261219-r44`,
  `r44-d01`). That auto-selection is **not an operator ruling**: at the time
  of this proposal no operator ruling covers this record, and it waives no
  review or ratification step. Ratification follows the same two-key step as
  the other records. No spec value is set, changed or relaxed. This record
  qualifies evidence and discloses movement. It edits no spec text and no
  decision text: `spec/modexp.md` is unchanged, and the only edit to the
  files of records `0001`-`0021` is the `**Superseded in part by**:` header
  line of `0008` and `0009`, which records this supersession as
  `spec/README.md` provides. The ratified Clock row of records `0020` and
  `0021` is untouched.

## Context

Decision record `0008` re-qualified the PDK-dependent evidence under
`open_pdks f6eeac7`, and record `0009` re-qualified the nominal
place-and-route run and the STA corner sweep. One entry is still open. `0009`
Decision 3 lists the 18-corner per-corner rebuild sweep,
`20260816-072918-d8eafca`, as "still not re-qualified" until a native
multi-corner `klt` request or the batch fleet can run it, and its
Consequences say the sweep "stays `c6d73a3`-era until a native multi-corner
request exists".

That run now exists. Issue #211 ran the sweep as the committed request
`flow/par-modexp-corners.json` (`pdk.rebuild_corners` = the eighteen corners
of record `0001` Decision 4) on the batch fleet: group `rs-20261219T174514Z`,
three shards of six corners, the heavy image, `klayout-tools==0.8.0`. Its
record is `20261219-181017-9a0e7d6`
(`verification/records/place-and-route/records/20261219-181017-9a0e7d6.md`,
artifacts under
`verification/records/place-and-route/artifacts/20261219-181017-9a0e7d6/`),
landed by PR #658 on 2026-12-19. It carries the re-qualification
requirement of issue #201, and it ran under the operator's 2026-12-02
selection on issue #211 (option `a`: re-run the eighteen-corner sweep and
mint a superseding record, as the evidence record cites it). Every corner
reached `route`.

The design inputs did not change between the two records: the netlist is the
predecessor's frozen post-tie netlist (`sha256:67a218e1…`) and each corner's
Liberty deck has the predecessor's content hash. The toolchain around them
did: `klt` 0.2.0 → 0.8.0, OpenROAD `26Q3-1260-g06a5a02279` →
`26Q4-1310-g98c6045c72`, KLayout 0.30.10 → 0.30.14. **All 18 corners moved.**

The #201 → #211 handoff makes every difference between the two sweeps in
the seven specified metrics a disclosure trigger, because no sweep-specific numeric tolerance exists in
the predecessor record or in record `0009`. Issue #657 carries that
disclosure and asks whether the sweep is accepted on this evidence or only
after the toolchain variables are separated. Round `20261219-r44` selected
the first. This record is that decision.

The rebuild sweep is not the evidence behind the spec's Clock row. The
Clock row's per-corner periods are the STA measurements of the committed
`layout/modexp.def` (records `0020` and `0021`). The rebuild sweep places and
routes a separate layout at each corner and never touches the committed one.

**What was checked for this record.** Before accepting the record, its
landed artifacts and provenance were re-checked on 2026-12-19 at `073e0a5`,
the `main` that contains PR #658:

- Re-running the record's own `corner-comparison.py` on a copy of the
  artifact directory, with `--deck-lib` pointed at an `open_pdks f6eeac7`
  deck, reproduced `corner-sweep-results.json`, `provenance.json`,
  `comparison.json` and `comparison.md` byte for byte from the three shard
  reports, with 0 provenance problems. Every old/new/delta figure below (18
  corners × 7 metrics = 126 comparisons) comes from that output.
- All 48 `provenance.inputs` content hashes in the record's `record-meta`
  match the files in the tree.
- At all 18 corners `input_content_hash` is the frozen netlist's, and
  `deck.content_hash` equals both the predecessor's hash for that corner and
  the sha256 of that corner's `sky130_fd_sc_hd__<corner>.lib` in the
  `f6eeac7` deck. `klt_version`, KLayout, OpenROAD and PDK versions read
  `0.8.0`, `0.30.14`, `26Q4-1310-g98c6045c72` and `open_pdks f6eeac7…`.
- The three shard requests equal `flow/par-modexp-corners.json` on every key
  but `pdk.rebuild_corners`; their six-corner slices are contiguous and
  concatenate to the committed list, which is also the predecessor's corner
  order. On engine, floorplan, IO layers, clock, seed and target stage the
  committed request equals the predecessor's own resolved request snapshots.
- The three fleet jobs exited 0 with 0 retries on `m6i.4xlarge` Spot
  instances from `ami-0acb2e711dd62cf72`; each shard's `RS_SRC_SHA256` is
  the staged tarball's, and the image pin digest equals the expected one.
- CI on PR #658 (head `96bbee2f`), including the multi-WIDTH bit-exact
  cross-check, passed. `rtl/modexp.v` (`sha256:109db840…`) is unchanged
  since the predecessor.

## Decision

This record extends the evidence index of records `0008` and `0009`; no spec
text is edited.

### 1. Supersession map

| Kind | New record | Supersedes | Outcome |
|---|---|---|---|
| `place-and-route` (18-corner per-corner rebuild sweep) | `20261219-181017-9a0e7d6` | `20260816-072918-d8eafca` | **Re-qualified under `f6eeac7`**: runs to `route` at 18 of 18 corners from the committed request on the batch fleet, with verified provenance. **Moved**: all 18 corners, disclosed in 2. Cause not attributed, 4. |

Record `20261219-181017-9a0e7d6` is accepted as the `f6eeac7`
re-qualification of the 18-corner rebuild sweep and is the live evidence for
that kind. The first entry of `0009` Decision 3 is closed by this record.

The acceptance is of the run, not of a reproduction. The sweep qualifies
under the new PDK pin and the current toolchain, and it does not reproduce
the predecessor's per-corner figures. Every difference in the seven
specified metrics is disclosed in 2 and is part of this decision, not a
caveat on it. Other reported fields differ too (for example
`response.wirelength_um` differs at all 18 corners, 18,401 → 17,697 µm at
`tt_025C_1v80`) and are outside that table.

### 2. What moved: all 18 corners

Predecessor → this record, delta in parentheses, at the precision the
predecessor reported (WNS and TNS 0.001 ns; Fmax 0.01 MHz; counts exactly;
utilization 0.01 %; power 0.0001 mW). A corner is **moved** when any of the
seven metrics differs at that precision.

| Corner | WNS (ns) | TNS (ns) | Fmax (MHz) | Setup viol. | Hold viol. | Utilization | Power (mW) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ff_100C_1v65` | 4.501 → 5.273 (+0.772) | 0.000 → 0.000 (+0.000) | 181.84 → 211.57 (+29.73) | 0 → 0 (0) | 0 → 0 (0) | 58.82% → 59.51% (+0.69) | 0.7102 → 0.7414 (+0.0312) |
| `ff_100C_1v95` | 5.741 → 6.057 (+0.316) | 0.000 → 0.000 (+0.000) | 234.80 → 253.61 (+18.81) | 0 → 0 (0) | 0 → 0 (0) | 58.65% → 60.00% (+1.35) | 0.9992 → 1.1533 (+0.1541) |
| `ff_n40C_1v56` | 3.659 → 3.949 (+0.290) | 0.000 → 0.000 (+0.000) | 157.70 → 165.27 (+7.57) | 0 → 0 (0) | 0 → 0 (0) | 59.50% → 59.81% (+0.31) | 0.6510 → 0.6579 (+0.0069) |
| `ff_n40C_1v65` | 4.259 → 4.787 (+0.528) | 0.000 → 0.000 (+0.000) | 174.19 → 191.81 (+17.62) | 0 → 0 (0) | 0 → 0 (0) | 59.36% → 59.64% (+0.28) | 0.7311 → 0.7247 (-0.0064) |
| `ff_n40C_1v76` | 4.638 → 5.120 (+0.482) | 0.000 → 0.000 (+0.000) | 186.49 → 204.93 (+18.44) | 0 → 0 (0) | 0 → 0 (0) | 58.81% → 59.72% (+0.91) | 0.7822 → 0.8224 (+0.0402) |
| `ff_n40C_1v95` | 5.627 → 5.977 (+0.350) | 0.000 → 0.000 (+0.000) | 228.67 → 248.60 (+19.93) | 0 → 0 (0) | 0 → 0 (0) | 58.77% → 59.49% (+0.72) | 0.9638 → 1.0289 (+0.0651) |
| `ff_n40C_1v95_ccsnoise` | 5.627 → 5.977 (+0.350) | 0.000 → 0.000 (+0.000) | 228.67 → 248.60 (+19.93) | 0 → 0 (0) | 0 → 0 (0) | 58.77% → 59.49% (+0.72) | 0.9638 → 1.0289 (+0.0651) |
| `tt_025C_1v80` | 3.334 → 3.908 (+0.574) | 0.000 → 0.000 (+0.000) | 150.02 → 164.14 (+14.12) | 0 → 0 (0) | 0 → 0 (0) | 59.23% → 59.94% (+0.71) | 0.8630 → 0.9249 (+0.0619) |
| `tt_100C_1v80` | 3.524 → 4.276 (+0.752) | 0.000 → 0.000 (+0.000) | 154.41 → 174.70 (+20.29) | 0 → 0 (0) | 0 → 0 (0) | 58.99% → 59.74% (+0.75) | 0.8471 → 0.9242 (+0.0771) |
| `ss_100C_1v40` | -3.891 → -3.032 (+0.859) | -60.575 → -46.332 (+14.243) | 71.99 → 76.73 (+4.74) | 16 → 16 (0) | 0 → 0 (0) | 63.47% → 68.27% (+4.80) | 0.5361 → 0.5593 (+0.0232) |
| `ss_100C_1v60` | -0.340 → -0.019 (+0.321) | -4.194 → -0.073 (+4.121) | 96.72 → 99.81 (+3.09) | 16 → 5 (-11) | 0 → 0 (0) | 61.35% → 61.89% (+0.54) | 0.7022 → 0.7110 (+0.0088) |
| `ss_n40C_1v28` | -30.562 → -25.430 (+5.132) | -556.070 → -455.520 (+100.550) | 24.65 → 28.22 (+3.57) | 96 → 90 (-6) | 0 → 0 (0) | 67.21% → 75.58% (+8.37) | 0.3075 → 0.2734 (-0.0341) |
| `ss_n40C_1v35` | -17.380 → -13.609 (+3.771) | -294.760 → -214.201 (+80.559) | 36.52 → 42.36 (+5.84) | 69 → 16 (-53) | 0 → 0 (0) | 62.72% → 69.69% (+6.97) | 0.3940 → 0.3738 (-0.0202) |
| `ss_n40C_1v40` | -11.957 → -9.168 (+2.789) | -186.934 → -143.732 (+43.202) | 45.54 → 52.17 (+6.63) | 17 → 16 (-1) | 0 → 0 (0) | 63.43% → 69.26% (+5.83) | 0.4673 → 0.4730 (+0.0057) |
| `ss_n40C_1v44` | -8.839 → -6.589 (+2.250) | -138.310 → -102.030 (+36.280) | 53.08 → 60.28 (+7.20) | 16 → 16 (0) | 0 → 0 (0) | 63.07% → 68.32% (+5.25) | 0.5247 → 0.5036 (-0.0211) |
| `ss_n40C_1v60` | -2.124 → -0.493 (+1.631) | -31.673 → -5.676 (+25.997) | 82.48 → 95.30 (+12.82) | 16 → 16 (0) | 0 → 0 (0) | 62.96% → 66.98% (+4.02) | 0.6811 → 0.7294 (+0.0483) |
| `ss_n40C_1v60_ccsnoise` | -2.124 → -0.493 (+1.631) | -31.673 → -5.676 (+25.997) | 82.48 → 95.30 (+12.82) | 16 → 16 (0) | 0 → 0 (0) | 62.96% → 66.98% (+4.02) | 0.6811 → 0.7294 (+0.0483) |
| `ss_n40C_1v76` | -0.189 → 0.703 (+0.892) | -0.979 → 0.000 (+0.979) | 98.15 → 107.57 (+9.42) | 9 → 0 (-9) | 0 → 0 (0) | 59.70% → 59.71% (+0.01) | 0.8407 → 0.8056 (-0.0351) |

- WNS increased at every corner, by 0.290 ns (`ff_n40C_1v56`) to 5.132 ns
  (`ss_n40C_1v28`). Fmax increased at every corner, by 3.09 MHz
  (`ss_100C_1v60`) to 29.73 MHz (`ff_100C_1v65`).
- TNS changed at the nine `ss` corners that had negative TNS, all toward
  zero.
- Setup-violation counts changed at five corners, all downward:
  `ss_100C_1v60` 16 → 5, `ss_n40C_1v28` 96 → 90, `ss_n40C_1v35` 69 → 16,
  `ss_n40C_1v40` 17 → 16, `ss_n40C_1v76` 9 → 0. Hold violations are 0 at
  every corner in both records.
- Utilization changed at every corner, by +0.01 to +8.37 percentage points,
  most at the binding corner. Estimated power changed at every corner: down
  at five corners (`-0.0064` to `-0.0351` mW) and up at thirteen (`+0.0057`
  to `+0.1541` mW).
- At every corner at least four of the seven metrics differ.

What did not move: the request (corner ids and their order, floorplan, IO
layers, clock, seed, target stage), the netlist input hash, all eighteen
Liberty deck hashes, and die and core area at every corner (13422.4 /
12111.6 µm²).

### 3. The closure partition of this sweep is 10 of 18; the Clock row is untouched

1. **In this sweep, 100 MHz is met at 10 of the 18 corners** — both `tt`
   corners, all seven `ff` corners, and `ss_n40C_1v76` — and missed at the
   other eight `ss` corners. The predecessor met it at 9 of 18.
   `ss_n40C_1v76` is the only corner that changed side (WNS -0.189 → +0.703
   ns, Fmax 98.15 → 107.57 MHz, 9 → 0 setup violations). No corner that met
   it before misses it now.
2. **The binding corner is still `ss_n40C_1v28`**, by a wide margin: WNS
   -25.430 ns, TNS -455.520 ns, Fmax 28.22 MHz, 90 setup violations
   (predecessor: -30.562 ns, -556.070 ns, 24.65 MHz, 96). It remains about
   3.5× short of 100 MHz. The netlist is byte-identical, so the higher
   figure is not a change to the design; it belongs to the variables listed
   in 4, and this record claims no progress on that gap beyond what they
   show.
3. **This partition belongs to this sweep.** It is measured on eighteen
   separately placed and routed layouts built from the frozen netlist at
   seed 42, with `clk` constrained at 10.0 ns and no clock propagation
   requested (the evidence record calls it an ideal clock), and without a
   SPEF. The spec's Clock row is not read from it. That row's per-corner
   periods are the STA measurements of the committed `layout/modexp.def` in
   records `0020` and `0021`, which this record does not touch. The Clock
   row already holds `ss_n40C_1v76` to 10.0 ns on that STA evidence (record
   `0020` Decision 1, kept by record `0021` Decision 2), so its closing
   here adds nothing to the row, and the eight `ss` corners that miss here
   keep the periods those records gave them.
4. Per record `0002` Decision 1, a 100 MHz statement names its corner set.
   The statement made here is that **this sweep** meets 100 MHz at the ten
   corners listed above and nowhere else.

### 4. What changed together, and is not attributed

The design inputs are the same in both records. These are not:

- `klt` 0.2.0 → 0.8.0. The response contract changed with it: the new report
  adds antenna, route-DRC, hold-slack, transition and capacitance counts and
  a 16-corner timing analysis of each of the 18 rebuilds, none of which the
  predecessor has. The 18 rebuilds and the 16 analysis corners are different
  sets: `ff_n40C_1v95_ccsnoise` and `ss_n40C_1v60_ccsnoise` are rebuilt but
  are in no rebuild's analysis table.
- OpenROAD `26Q3-1260-g06a5a02279` (the Docker image, run on emulated amd64)
  → `26Q4-1310-g98c6045c72` (the fleet's heavy image on x86_64).
- KLayout 0.30.10 → 0.30.14.
- The PDK revision, `c6d73a3` → `f6eeac7`. Its eighteen Liberty decks are
  byte-identical, so the movement is not a Liberty change.
- The form of the sweep. The predecessor was eighteen separate single-corner
  `klt` runs from `flow/run-corner-sweep.sh`; this run is three `klt`
  requests that each carry six corners in `pdk.rebuild_corners`. The two are
  equal on every request input (`scripts/test-design-env.sh` asserts the
  script's defaults against the fleet request), but the repository does not
  claim the two forms place and route identically (`flow/README.md`).
- The placed instance count. DEF components minus fillers, tapcells and
  endcaps give 723 at the nominal corner and 901 at the binding corner; the
  predecessor counted 716 and 798 from its routed DEFs. The two counts are
  not established to be like-for-like.

**This record does not attribute the movement among those variables.** No
run varies one of them alone, so which of them produced the 5.132 ns at the
binding corner, the 0.892 ns that carried `ss_n40C_1v76` across the line, or
the 8.37 points of utilization at `ss_n40C_1v28` is not known from the two records. The
movement is a property of the combination that produced it, and it is
disclosed, not explained.

### 5. Reported here for the first time, and the limits of this evidence

- **Max-transition and max-capacitance violations are not zero.** 15 of the
  18 corners report transition violations (37 to 246) and capacitance
  violations (1 to 9); only `ss_n40C_1v28`, `ss_n40C_1v60` and
  `ss_n40C_1v60_ccsnoise` report 0 of both. The predecessor's report had no
  such fields, so there is no old value: whether these were present and
  unreported, or are new, is not known from the two reports. This record
  discloses them and sets no limit for them, and the re-qualification in 1
  does not assert that these layouts are free of them.
- **Zero at every corner:** antenna violations, route DRC violations and
  hold violations. Detailed routing converged with 0 unrouted nets and 0
  global-route overflow, `timing_status` is `constrained` everywhere, and
  worst hold slack is +0.21907 ns or better.
- **Not a signoff result**, as the predecessor was not. The request has no
  `power` block, so the DEFs carry row rails and fillers but no tapcells or
  PDN straps, and no SPEF was extracted. `klt` warns that the run's area,
  timing and DRC numbers are not a signoff result.
- **No per-corner wall-clock.** The aggregated `rebuild_corners` response
  does not report it, so the predecessor's `elapsed_s` has no counterpart.
  The shard-level `klt` wall times were 796 s, 891 s and 896 s for six
  corners each.
- **One run per corner**, at a pinned seed. No corner was repeated, so this
  record does not show run-to-run determinism on the fleet image.
- **The routed DEF, GDS and Verilog of each corner were hashed and not
  kept** (their digests are in `sNN-routed-artifacts-index.json`), so this
  record carries no DRC or LVS evidence for those eighteen layouts and they
  cannot be re-examined.

### 6. How the old `c6d73a3` provenance is read

As in `0008` §6 and `0009` §4. `20260816-072918-d8eafca` is not edited and
is read as true of what it ran under: `open_pdks c6d73a3`, `klt` 0.2.0, the
Docker OpenROAD `26Q3-1260`. Where the per-corner rebuild sweep is cited,
`20261219-181017-9a0e7d6` is the live evidence. `0009`'s Consequences named
this sweep as the only cited kind without an `f6eeac7d…` successor; it has
one now.

## What this record supersedes

- **Record `0009` Decision 3, its first entry only**: `place-and-route`
  `20260816-072918-d8eafca` (18-corner per-corner rebuild sweep) is no
  longer "still not re-qualified". With it, the matching clause of `0009`'s
  Consequences (the sweep "stays `c6d73a3`-era until a native multi-corner
  request exists"), whose condition is now met. The decision text of `0009`
  stays as written; the supersession is recorded in its header.
- **Record `0008` Decision 5, the rebuild-sweep half of its `place-and-route`
  row**, which `0009` Decision 3 carried forward. The nominal-run half was
  closed by `0009`.
- **Nothing else in `0008` or `0009`.** `0009`'s supersession map, its
  movement disclosure, its reading of the old provenance and the other two
  entries of its Decision 3 stand.
- **Nothing in records `0020` and `0021`.** The Clock row, its per-corner
  periods and its corner set are neither superseded nor widened nor
  narrowed, and record `0001` Decision 4's eighteen-corner matrix is
  unchanged.
- **No verification record.** `20260816-072918-d8eafca` was superseded by
  `20261219-181017-9a0e7d6` in the evidence trail when PR #658 landed; this
  record decides what that supersession means for `0008` and `0009`.

## Alternatives considered

- **Option `b`: run controlled toolchain comparisons before deciding** (for
  example the pinned `klt` against each OpenROAD build, one toolchain
  component varied per comparison against fixed inputs). Not chosen in round
  `20261219-r44`. It would answer the attribution question that 4 leaves
  open, but `0009` asked only for the sweep to be re-run as a native
  multi-corner request and the #201 → #211 handoff only for its differences
  to be disclosed; neither asked for the differences to be explained. The
  comparisons add batch spend and delay the re-qualification. The question
  stays open (Consequences).
- **Disclose only the two changes that cross a line** (`ss_n40C_1v76`
  closing, the binding corner still binding) and summarise the rest. Not
  chosen: the #201 → #211 handoff makes every reported difference in the
  seven metrics a disclosure trigger because no tolerance exists to dismiss a
  difference with, so all 126 comparisons are in 2.
- **Edit `0009` Decision 3 to say the sweep is re-qualified.** Rejected: a
  decision record is extended by a new record that cites it, not rewritten.
  The partial supersession is recorded in `0009`'s header, as
  `spec/README.md` provides.

## Consequences

- **The last open entry of `0008` and `0009` is closed**, once this record
  is ratified. `20261219-181017-9a0e7d6` is the live evidence for the
  per-corner rebuild sweep.
- **The predecessor's per-corner figures are history at `c6d73a3`** and are
  not to be quoted as current: 24.65 MHz, 9 of 18 and -30.562 ns at the
  binding corner belong to the predecessor's run. This sweep's figures are
  28.22 MHz, 10 of 18 and -25.430 ns, each of which names its sweep. Because
  the two records differ at every corner, a figure quoted from a rebuild
  sweep must name the record it comes from.
- **Nothing in the design changes.** No RTL, layout, signoff manifest or T1
  grade is touched, and no re-grade follows: no T1 item cites either sweep.
  `layout/` is not regenerated and its DRC/LVS evidence stands.
- **The cause of the movement stays open.** Until someone runs the
  single-variable comparisons of option `b`, a difference measured across
  the `klt` 0.2.0 / 0.8.0 boundary cannot be assigned to `klt`, OpenROAD,
  KLayout or the machine. Work that needs that attribution, such as deciding
  whether a `klt` pin bump moved a corner, must run it as its own issue; this
  record does not commission it.
- **Fifteen corners carry non-zero max-transition and max-capacitance counts
  on the record**, without a limit. A later sweep's values for them are a
  difference to disclose in the same way.
- **The header pointers are in this PR; no `Status` line changes.** The
  partial supersession is recorded in the headers of `0009` and `0008`
  (`**Superseded in part by**:`), without editing their decision text. This
  record reads `proposed` until it is ratified, and until then the pointers
  name a proposal.
- Run-to-run determinism on the fleet image is not shown by this evidence
  (5).
