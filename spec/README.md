# spec

Ratified specification and decision records.

- [`modexp.md`](modexp.md) — the ratified `modexp` block specification,
  including the decision record for the open questions closed by issue #1.
- [`decision-records/`](decision-records/) — post-ratification decisions
  that extend `modexp.md` without editing its ratified text (per
  `modexp.md` Decision 3). Each record cites the spec text it extends.
  Each record's own `**Status**:` and `**Decided by**:` header fields are
  authoritative for ratification status. When a record is ratified (via the
  two-key step or an operator merge where the record makes that merge the
  ratifying event), update `**Status**:` from `proposed` to `ratified` in the
  record's header (in the ratifying PR, or in a follow-up metadata PR when
  the merge itself is the ratifying event). Partial supersessions are
  recorded in the superseded record's header via `**Superseded in part by**:`
  without editing its decision text. The directory is its own index: each
  file name carries the record's number and title.
  - [`TEMPLATE.md`](decision-records/TEMPLATE.md) — copy this to start a
    new decision record.

Each record's status is in its header; this lists it for every record:

```bash
grep -m1 '^- \*\*Status\*\*' spec/decision-records/[0-9]*.md
```
