# 0000: <short title>

<!--
Copy this file to spec/decision-records/NNNN-<slug>.md and fill it in.
Use the next unused NNNN (zero-padded 4 digits). One decision per record;
keep it to one page. A decision record is required for every post-
ratification change to `spec/modexp.md` (see CLAUDE.md and
`spec/modexp.md` Decision 3: "update this document with a new decision
record entry rather than editing this one"). Never edit the ratified text
of `spec/modexp.md` itself — a decision record extends and cites it, it
does not rewrite it.

Numbering rule: before picking NNNN, check every filename already in this
directory on `main` (including superseded records) and use one greater than
the highest number found — never guess or reuse a number, and re-check if
another record may have landed concurrently, to avoid a collision.
-->

- **Status**: proposed | ratified | superseded by NNNN
- **Date**: YYYY-MM-DD
- **Decided by**: <name / role>
- **Superseded in part by**: [NNNN](NNNN-<slug>.md) (<affected decision, clause, or corners>) *(optional — omit unless partially superseded; use a relative link and name the scope without editing the decision text)*

## Context

What forced this decision? One short paragraph: the constraint, the
measurement, or the conflict that made the current spec inadequate. Link to
the issue, the reproducible measurement in `verification/`, or the prior
record it extends.

## Decision

The decision, stated as an addition to the spec — the parameter and its new
value, or the contract now ratified. Be specific enough that design work can
lock to it without further interpretation.

## Alternatives considered

- **<alternative>** — why it was not chosen.
- **<alternative>** — why it was not chosen.

## Consequences

What follows from this: what becomes possible, what becomes harder, which
testbenches or corner sets change, what work is invalidated or must be
re-run. Include the bad consequences, not just the good ones.
