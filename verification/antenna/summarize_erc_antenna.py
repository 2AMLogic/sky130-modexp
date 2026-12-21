#!/usr/bin/env python3
"""Per-level summary of a graded `klt erc --pdk <table> --format json` report.

`--pdk` is the only `klt erc` form that grades antenna ratios, and it is the
one form that cannot be made small: `--omit-antenna-tables` is refused for a
run that graded any level (klayout-tools#3011, #4385), so a graded report
carries a full `levels[]` row for every gate (5.9 MB for the 1842-gate layout
this was written for). `verification/README.md` ("Artifact store") keeps bytes
of that size in the artifact store, so an antenna record cites a small summary
instead. This script is that derivation: the one committed definition of how
the record's per-level numbers are computed from the stored report.

The summary is a projection, never a reinterpretation. Every count and ratio is
read from the report, and the report must be internally consistent before
anything is emitted: `gate_count` equals `len(gates[])`, every gate lists the
same layers in the same order, a level is graded exactly when it carries a
limit, and the coverage block's per-level `checked` count equals the number of
graded verdicts. A report that fails any of these is refused with exit 1 rather
than summarized -- a summary of a malformed report is worse than none.

Usage:
    python3 verification/antenna/summarize_erc_antenna.py REPORT                # to stdout
    python3 verification/antenna/summarize_erc_antenna.py REPORT --output FILE
    python3 verification/antenna/summarize_erc_antenna.py REPORT --check FILE

`--check` writes nothing and exits 1 when FILE is not byte-for-byte what REPORT
summarizes to. A byte comparison is meaningful because the output depends on
REPORT's bytes alone (no path, no timestamp): two `klt erc` runs that produced
the same report summarize to the same bytes.

Defined for the per-gate coverage block klt 0.8.0 emits (one `checked` id and
one `{id, reason}` skipped / inapplicable record per gate and level). A later
klt compacts the skipped and inapplicable records into `{id, reason, count}`
aggregates that no longer name a level; such a report is refused, and this
script must be extended before it summarizes one.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

# Locating the sibling helper module is the one thing that must be relative
# to this file; the repo root itself then comes from `_repo_utils`, so the
# path depth of this file is irrelevant.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _repo_utils import sha256_of  # noqa: E402

GRADED_VERDICTS = ("pass", "violate")
PASSING_GATE_VERDICTS = ("pass", "pass_partial")
COVERAGE_LISTS = ("checked", "skipped", "inapplicable")

# `antenna:["<gate>","<layer>"]`, the per-gate work id of both the `checked`
# strings and the `{id, reason}` records.
_WORK_ID = re.compile(r'^antenna:\["([^"]+)","([^"]+)"\]$')


class SummaryError(ValueError):
    """The report cannot be summarized; the message names the inconsistency."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SummaryError(message)


def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _coverage_by_layer(
    coverage: object, layers: list[str], gate_ids: set[str]
) -> tuple[dict[str, dict[str, int]], dict[str, dict[str, int]]]:
    """Per-level counts of the antenna coverage block, and the reasons of its
    skipped and inapplicable work per level."""
    _require(
        isinstance(coverage, dict)
        and all(isinstance(coverage.get(k), list) for k in COVERAGE_LISTS),
        "antenna coverage block lacks a checked/skipped/inapplicable list",
    )
    counts = {layer: dict.fromkeys(COVERAGE_LISTS, 0) for layer in layers}
    reasons: dict[str, dict[str, int]] = {layer: {} for layer in layers}
    seen: set[tuple[str, str, str]] = set()
    for bucket in COVERAGE_LISTS:
        for entry in coverage[bucket]:
            if bucket == "checked":
                work_id = entry
            else:
                _require(
                    isinstance(entry, dict) and set(entry) == {"id", "reason"},
                    f"coverage.{bucket}: {entry!r} is not a per-gate {{id, reason}}"
                    " record; an aggregate record with a `count` needs this"
                    " script extended",
                )
                work_id = entry["id"]
                reason = entry["reason"]
            match = _WORK_ID.match(work_id) if isinstance(work_id, str) else None
            _require(
                match is not None,
                f"coverage.{bucket}: {work_id!r} is not a per-gate"
                ' `antenna:["<gate>","<layer>"]` id',
            )
            gate, layer = match.group(1), match.group(2)
            _require(layer in counts, f"coverage.{bucket}: unknown layer {layer!r}")
            _require(gate in gate_ids, f"coverage.{bucket}: unknown gate {gate!r}")
            _require(
                (bucket, gate, layer) not in seen,
                f"coverage.{bucket}: {gate} at {layer} is listed twice",
            )
            seen.add((bucket, gate, layer))
            counts[layer][bucket] += 1
            if bucket != "checked":
                _require(
                    isinstance(reason, str) and reason,
                    f"coverage.{bucket}: {gate} at {layer} has no reason",
                )
                reasons[layer][reason] = reasons[layer].get(reason, 0) + 1
    return counts, reasons


def summarize(report: object, *, source_sha256: str, source_size: int) -> dict:
    """The per-level summary of one graded `klt erc` report.

    Raises `SummaryError` when the report is not a `--pdk` run or is not
    internally consistent (see the module docstring).
    """
    _require(isinstance(report, dict), "report is not a JSON object")
    _require(
        report.get("findings_only") is False,
        "report is from a --findings-only run: no level is graded",
    )
    _require(report.get("pdk"), "report is from a run without --pdk: no level is graded")
    gates = report.get("gates")
    _require(isinstance(gates, list) and gates, "report carries no gates[]")
    _require(
        report.get("gate_count") == len(gates),
        f"gate_count is {report.get('gate_count')} but gates[] holds {len(gates)}",
    )
    gate_ids = [g.get("gate_id") for g in gates]
    _require(all(isinstance(g, str) and g for g in gate_ids), "a gate has no gate_id")
    _require(len(set(gate_ids)) == len(gate_ids), "gate_id is not unique")
    layers = [lvl.get("layer") for lvl in gates[0].get("levels", [])]
    _require(bool(layers), "gates[0] carries no levels[]")
    _require(
        layers[0] == report.get("gate_role"),
        f"levels[0] is {layers[0]!r}, not the gate role {report.get('gate_role')!r}",
    )
    _require(len(set(layers)) == len(layers), "a layer is listed twice in levels[]")
    for gate in gates:
        listed = [lvl.get("layer") for lvl in gate.get("levels", [])]
        _require(
            listed == layers,
            f"{gate.get('gate_id')}: levels[] lists {listed}, not {layers}",
        )
    coverage_counts, coverage_reasons = _coverage_by_layer(
        report.get("coverage"), layers, set(gate_ids)
    )

    levels = []
    for index, layer in enumerate(layers):
        rows = [g["levels"][index] for g in gates]
        _require(
            all(_number(r.get("antenna_ratio")) and _number(r.get("step_area_um2")) for r in rows),
            f"{layer}: a gate has a null or non-numeric antenna_ratio or step_area_um2",
        )
        limits = {r.get("antenna_ratio_max") for r in rows}
        sources = {r.get("antenna_ratio_source") for r in rows}
        _require(
            len(limits) == 1 and len(sources) == 1,
            f"{layer}: antenna_ratio_max or antenna_ratio_source differs between gates",
        )
        limit, source = limits.pop(), sources.pop()
        _require(
            (limit is None) == (source is None),
            f"{layer}: antenna_ratio_max and antenna_ratio_source disagree",
        )
        graded = limit is not None
        verdicts = Counter(r["verdict"] for r in rows)
        for verdict in verdicts:
            _require(
                (verdict in GRADED_VERDICTS) == graded,
                f"{layer}: verdict {verdict!r} on a {'graded' if graded else 'limit-less'} level",
            )
        graded_count = sum(n for v, n in verdicts.items() if v in GRADED_VERDICTS)
        _require(
            coverage_counts[layer]["checked"] == graded_count,
            f"{layer}: coverage lists {coverage_counts[layer]['checked']} checked,"
            f" gates[] carries {graded_count} graded verdicts",
        )
        _require(
            sum(coverage_counts[layer].values()) == len(gates),
            f"{layer}: coverage accounts for {sum(coverage_counts[layer].values())}"
            f" of {len(gates)} gates",
        )
        worst_gate = max(gates, key=lambda g: g["levels"][index]["antenna_ratio"])
        worst = worst_gate["levels"][index]
        levels.append(
            {
                "layer": layer,
                "graded": graded,
                "verdicts": dict(sorted(verdicts.items())),
                "antenna_ratio_max": limit,
                "antenna_ratio_source": source,
                "worst_antenna_ratio": worst["antenna_ratio"],
                "worst_fraction_of_limit": (
                    round(worst["antenna_ratio"] / limit, 4) if graded else None
                ),
                "gates_with_conductor": sum(1 for r in rows if r["step_area_um2"] > 0),
                "coverage": coverage_counts[layer],
                "coverage_reasons": dict(sorted(coverage_reasons[layer].items())),
                "worst_gate": {
                    "gate_id": worst_gate["gate_id"],
                    "net": worst_gate.get("net"),
                    "gate_area_um2": worst_gate.get("gate_area_um2"),
                    "cumulative_area_um2": worst["cumulative_area_um2"],
                },
            }
        )

    violating = []
    for gate in gates:
        if gate.get("antenna_verdict") in PASSING_GATE_VERDICTS:
            continue
        violating.append(
            {
                "gate_id": gate["gate_id"],
                "net": gate.get("net"),
                "gate_area_um2": gate.get("gate_area_um2"),
                "antenna_verdict": gate.get("antenna_verdict"),
                "levels": [
                    {
                        "layer": r["layer"],
                        "antenna_ratio": r["antenna_ratio"],
                        "antenna_ratio_max": r["antenna_ratio_max"],
                        "remedy": r.get("remedy"),
                    }
                    for r in gate["levels"]
                    if r["verdict"] == "violate"
                ],
            }
        )

    return {
        "schema_version": 1,
        "kind": "erc-antenna-summary",
        "summarizer": "verification/antenna/summarize_erc_antenna.py",
        "source_report": {"sha256": source_sha256, "size": source_size},
        "run": {k: report.get(k) for k in ("file", "spec", "pdk", "findings_only")},
        "provenance": report.get("provenance"),
        "status": report.get("status"),
        "erc_status": report.get("erc_status"),
        "erc_finding_count": report.get("erc_finding_count"),
        "gate_role": report.get("gate_role"),
        "gate_count": report.get("gate_count"),
        "gate_verdicts": dict(sorted(Counter(g.get("antenna_verdict") for g in gates).items())),
        "violating_gates": violating,
        "levels": levels,
    }


def dump(summary: dict) -> str:
    return json.dumps(summary, indent=2) + "\n"


def _read(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise SummaryError(f"cannot read {path}: {exc}") from None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report", type=Path, help="a `klt erc --pdk ... --format json` report")
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path, help="write the summary here (default: stdout)")
    group.add_argument("--check", type=Path, metavar="SUMMARY", help="byte-compare against SUMMARY, write nothing")
    args = ap.parse_args(argv)

    try:
        raw = _read(args.report)
        try:
            report = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SummaryError(f"{args.report} is not valid JSON: {exc}") from None
        summary = summarize(
            report, source_sha256=sha256_of(args.report), source_size=len(raw)
        )
        if args.check is not None:
            committed = _read(args.check)
    except SummaryError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    except (AttributeError, IndexError, KeyError, TypeError) as exc:
        print(
            f"FAIL: {args.report} is not shaped like a klt erc report ({exc!r})",
            file=sys.stderr,
        )
        return 1

    if args.check is not None:
        if committed != dump(summary).encode("utf-8"):
            print(
                f"FAIL: {args.check} is not the summary of {args.report}. Re-derive with:"
                f" python3 verification/antenna/summarize_erc_antenna.py {args.report}"
                f" --output {args.check}",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {args.check} is the summary of {args.report}")
        return 0
    if args.output is not None:
        args.output.write_text(dump(summary), encoding="utf-8")
        print(f"wrote {args.output}")
    else:
        sys.stdout.write(dump(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
