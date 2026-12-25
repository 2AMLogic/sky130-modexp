# 0027: The OpenRCX cross-check confirms the eight slow-corner misses, reads them larger, and finds a ninth corner short at max RC; the choice in record 0024 stays the operator's

- **Status**: proposed
- **Date**: 2026-12-25
- **Decided by**: Builder proposal on issue #796. This record states a
  measurement and adds it to the choices record `0024` sets out. It picks
  none, and no operator ruling covers it. Ratification follows the same
  two-key step as the other records. No spec value is set, changed or
  relaxed: `spec/modexp.md` is unchanged, the Clock row of records `0020`
  and `0021` is untouched, and no earlier record is edited, `0024` included.

## Context

Record `0024` states that the committed layout misses its record `0021`
periods at eight corners when timed with its extracted SPEF, and names two
limits on that reading: one SPEF, extracted at interconnect corner `nom`, and
an extractor that "was not cross-checked". Its option **D** is to measure
further before choosing: a second extraction at `min` and `max` RC.

Issue #796 ran that measurement; it is record
`20261225-200326-693dcae`. The same `layout/modexp.def` (`sha256:9cfbe9ee…`)
is extracted a second time by OpenROAD's OpenRCX at the pinned PDK's own
`min`, `nom` and `max` rule files, and timed with `klt sta` over the 18
corners and the three RC corners at the unchanged periods with a propagated
clock. The stored SPEF re-timed in the same session reproduces record
`20261221-170000-977d117` at every corner (largest difference 0.0 ns). What
is new is below.

**Measured setup slack** (ns). "Stored" is the `klt extract` SPEF of record
`0024`; the other three are the OpenRCX extractions.

| corner | DR-0021 period | stored | OpenRCX min | OpenRCX nom | OpenRCX max |
| --- | --- | --- | --- | --- | --- |
| ss_100C_1v40 | 14.87 | -2.11231 | -2.10149 | -2.35339 | -2.59783 |
| ss_100C_1v60 | 10.22 | -1.44350 | -1.42072 | -1.59733 | -1.77039 |
| ss_n40C_1v28 (binding) | 40.34 | -6.06777 | -6.31277 | -7.20188 | -8.05185 |
| ss_n40C_1v35 | 27.32 | -4.07510 | -4.16591 | -4.74479 | -5.31009 |
| ss_n40C_1v40 | 22.05 | -3.25914 | -3.35474 | -3.81647 | -4.26594 |
| ss_n40C_1v44 | 18.98 | -2.79387 | -2.82837 | -3.21860 | -3.60314 |
| ss_n40C_1v60 | 11.95 | -1.70644 | -1.72819 | -1.97548 | -2.20097 |
| ss_n40C_1v60_ccsnoise | 11.95 | -1.70644 | -1.72819 | -1.97548 | -2.20097 |
| ss_n40C_1v76 | 10.00 | +0.20954 | +0.18685 | +0.02678 | **-0.12928** |
| the nine other 10.0 ns `ff` / `tt` corners | 10.00 | +3.98877 to +6.35464 | +4.00369 to +6.36226 | +3.89550 to +6.30524 | +3.78279 to +6.24892 |

Hold slack is non-negative at all 54 OpenRCX entries (smallest +0.24034 ns).

- **The two extractors agree at `nom`.** Both put the same sign on the setup
  slack at all 18 corners: the eight slow-silicon corners miss with 16 setup
  violators each, the ten 100 MHz corners meet. Record `0024`'s Decision 1
  stands under a second extractor.
- **The misses are larger with OpenRCX at `nom` and `max`.** At the binding
  corner the shortfall grows from 6.06777 ns to 7.20188 ns (`nom`) and
  8.05185 ns (`max`); over the eight corners by 0.15383 to 1.13411 ns at
  `nom` and 0.32689 to 1.98408 ns at `max`. At `min` six of the eight are
  larger (by up to 0.24500 ns) and two are smaller (by up to 0.02278 ns).
- **`ss_n40C_1v76` is short at `max` RC.** With +0.02678 ns at `nom` it still
  meets 100 MHz; at `max` it has -0.12928 ns and 7 setup violators. Record
  `0024` says the layout "does meet the ten 100 MHz corners"; on the worst RC
  reading it meets nine.

Limits on this reading, from the record: one OpenRCX rule-file family
(`.calibre`, the set the pinned PDK's flow configuration selects); two
OpenROAD builds (26Q3-1260 for the extraction, the repository pin;
26Q3-1510 for the STA); the power nets `VDD` and `VSS` are not written by
OpenRCX, so its `annotation_complete` is `false` while all 752 signal nets
annotate; no clock uncertainty, derate or I/O delays; neither extractor is a
signoff RC tool.

## Decision

1. **The cross-check is recorded as fact.** A second extractor at the pinned
   PDK's `min`, `nom` and `max` RC rules confirms that the committed layout
   does not meet the record `0021` periods at the eight corners of record
   `0024`, reads the shortfall larger than record `0024` states at every one
   of them at `nom` and `max`, and finds `ss_n40C_1v76` short of 100 MHz at `max` RC. This is
   evidence in `verification/records/sta-corner-sweep/` and is not an
   opinion about what the block should be held to.
2. **Nothing else changes in this record.** No period, no grade, no
   `block-manifest.json` citation and no line of `spec/modexp.md` is edited.
   T1 item 5 stays graded on `20261214-060400-cf4ab83`, a no-SPEF run.
   Record `0024` is not edited; its option D is now measured.
3. **The choice between record `0024`'s options A, B and C stays with the
   operator.** If a period is chosen on a parasitic-inclusive basis, the
   worst RC reading is the one measured here: by arithmetic on the reported
   slack (`period - slack`, **no STA was run at these periods**) the
   zero-slack period at `max` is 48.39185 ns (20.665 MHz) at the binding
   corner, 11.99039 to 32.63009 ns at the other seven slow corners, and
   10.12928 ns at `ss_n40C_1v76`.

## Alternatives considered

None of these is chosen here.

- **Take the stored-SPEF numbers of record `0024` as the parasitic reading.**
  Not possible after this measurement: that SPEF puts every pin at 0 ohm from
  its net's capacitance, so it adds wire capacitance and no wire delay, and
  each of its eight slack figures sits above the OpenRCX `nom` and `max`
  figures for that corner. Record `0024`'s figures understate the shortfall.
- **Adopt OpenRCX as the reference extractor.** Not decided here. It is a
  second reading with the PDK's rule files, not a signoff RC tool, and this
  record's scope was to cross-check, not to choose.
- **Move the periods now.** That is record `0024`'s option B and needs its
  own measurement at the new periods and a re-grade run; a zero-margin period
  set that way still leaves no allowance for clock uncertainty or I/O delays.
- **Re-extract with the PDK's other two rule-file families.** Not run. They
  would add two more readings of the same sign; they would not change which
  corners miss.

## Consequences

- The block's recorded verdict is unchanged and its disclosed gap is wider:
  item 5 `met` on a no-SPEF run, beside a measurement that nine of the
  eighteen periods do not hold with wire RC at the worst interconnect corner.
- Choosing A (record `0024`) now carries a larger known shortfall than that
  record states. Choosing B moves the Clock row at nine corners rather than
  eight if it is made on the `max` reading. Choosing C has more delay to
  recover than record `0024` estimated. Choosing D is no longer available;
  it has been done.
- The stored SPEF's inert `*RES` entries are an upstream tool gap
  (klayout-tools#11265); if a later `klt` writes its default lumped model
  with the series resistance in the path, the stored-SPEF numbers of record
  `0024` move and need a new record, not an edit.
- This record does not say which choice is right. It is the measurement
  record `0024` asked for before choosing, and it leaves the decision with
  the person who owns what the block is held to.
