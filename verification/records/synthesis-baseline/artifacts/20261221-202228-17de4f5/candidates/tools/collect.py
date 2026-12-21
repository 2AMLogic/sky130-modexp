#!/usr/bin/env python3
"""Collect the issue #709 candidate measurements into `results.json` and
print the record's tables from it.

Reads an evidence directory laid out the way the objects are named in the
record's artifact manifest:

    <evidence>/synthesize/<variant>-synthesize-output.json
    <evidence>/gate/<variant>/summary.json
    <evidence>/par/<variant>-par-output.json          (candidates only)
    <evidence>/sta/sta-dr0021-<variant>-results.json  (control, c1, c2, c3)
    <evidence>/sta/sta-dr0021-record-results.json     (record 20261214-060400-cf4ab83's own envelope)

The control's place-and-route row is the committed layout's own record
(`20261027-013900-98bf55d`, read from the repository), not a re-run.

    python3 collect.py --evidence <dir> --out results.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / "verification" / "cross_check.py").is_file()
)
VARIANTS = ("control", "c1-fixed-latency", "c2-held-result", "c3-fixed-latency-held-result")
CONTROL_PAR = REPO_ROOT / "verification/records/place-and-route/artifacts/20261027-013900-98bf55d/par-run1-output.json"
GATE_WIDTHS = (4, 6, 8, 16)
GATE_CASES = 500
DR0021_PERIODS = {
    "ff_100C_1v65": 10.0, "ff_100C_1v95": 10.0, "ff_n40C_1v56": 10.0, "ff_n40C_1v65": 10.0,
    "ff_n40C_1v76": 10.0, "ff_n40C_1v95": 10.0, "ff_n40C_1v95_ccsnoise": 10.0, "tt_025C_1v80": 10.0,
    "tt_100C_1v80": 10.0, "ss_100C_1v40": 14.87, "ss_100C_1v60": 10.22, "ss_n40C_1v28": 40.34,
    "ss_n40C_1v35": 27.32, "ss_n40C_1v40": 22.05, "ss_n40C_1v44": 18.98, "ss_n40C_1v60": 11.95,
    "ss_n40C_1v60_ccsnoise": 11.95, "ss_n40C_1v76": 10.0,
}


def _flops(counts: dict) -> int:
    return sum(n for t, n in (counts or {}).items() if t.startswith("sky130_fd_sc_hd__df"))


def _synth(evidence: Path) -> dict:
    out = {}
    for v in VARIANTS:
        env = json.loads((evidence / "synthesize" / f"{v}-synthesize-output.json").read_text())
        out[v] = {
            "status": env["status"],
            "cells": env["instance_count"],
            "area_um2": env["area_um2"],
            "sequential_area_um2": env["sequential_area_um2"],
            "flops": _flops(env.get("instance_counts_by_type")),
            "netlist_sha256": env.get("netlist_sha256"),
            "input_content_hash": env["provenance"]["input"]["content_hash"],
            "deck_content_hash": env["provenance"]["deck"]["content_hash"],
            "klt_version": env["provenance"]["klt_version"],
            "engine_version": env.get("engine_version"),
        }
    return out


def _require_gate(variant: str, summary: dict) -> None:
    """Refuse to report a price for a variant that did not pass issue #709's gate."""
    passed = (
        summary["ok"] is True
        and tuple(g["width"] for g in summary["gate"]) == GATE_WIDTHS
        and all(
            g["cases"] == g["observed"] == GATE_CASES
            and g["mismatches"] == 0
            and g["klt_pass"]
            and g["transcript_error"] is None
            and g.get("width_error") is None
            for g in summary["gate"]
        )
    )
    if not passed:
        raise SystemExit(f"{variant}: did not pass the gate; no result is reported")


def _gate(evidence: Path) -> dict:
    out = {}
    for v in VARIANTS:
        s = json.loads((evidence / "gate" / v / "summary.json").read_text())[v]
        _require_gate(v, s)
        out[v] = {
            "ok": s["ok"],
            "gate": [
                {k: g.get(k) for k in ("width", "cases", "seed", "mismatches", "observed", "klt_pass", "klt_status", "transcript_error", "width_error")}
                for g in s["gate"]
            ],
            "measure": [
                {"mode": m["mode"], "width": m["width"], "seed": m["seed"], "klt_status": m["klt_status"], "klt_pass": m["klt_pass"], **(m["summary"] or {})}
                for m in s["measure"]
            ],
        }
    return out


def _par(evidence: Path) -> dict:
    keys = ("status", "stage_reached", "timing_status", "die_area_um2", "core_area_um2", "utilization_pct",
            "wirelength_um", "fmax_mhz", "worst_hold_slack_ns", "setup_violation_count", "hold_violation_count",
            "antenna_violation_count", "route_drc_violation_count", "max_transition_violation_count",
            "max_capacitance_violation_count", "estimated_power_mw", "engine_version")
    out = {}
    for v in VARIANTS:
        path = CONTROL_PAR if v == "control" else evidence / "par" / f"{v}-par-output.json"
        env = json.loads(path.read_text())
        out[v] = {k: env.get(k) for k in keys} | {
            "source": "record 20261027-013900-98bf55d (committed layout, not re-run)" if v == "control" else f"par/{v}-par-output.json",
            "klt_version": env["provenance"]["klt_version"],
            "netlist_sha256": env["provenance"]["input"]["content_hash"],
        }
    return out


def _sta(evidence: Path) -> dict:
    out = {}
    for v in VARIANTS:
        env = json.loads((evidence / "sta" / f"sta-dr0021-{v}-results.json").read_text())
        corners = {c["corner"]: c for c in env["corners"]}
        out[v] = {
            "clock_mode": env.get("clock_mode"),
            "klt_version": env["provenance"]["klt_version"],
            "openroad_version": env.get("engine_version"),
            "def_sha256": env["provenance"]["input"]["content_hash"],
            "spef_path": env.get("spef_path"),
            "timing_derate": env.get("timing_derate"),
            "clock_uncertainty": env.get("clock_uncertainty"),
            "corners": {
                name: {
                    "period_ns": DR0021_PERIODS[name],
                    "setup_slack_ns": c["worst_slack_ns"],
                    "hold_slack_ns": c["worst_hold_slack_ns"],
                    "tns_ns": c["total_negative_slack_ns"],
                    "setup_violation_count": c["setup_violation_count"],
                    "hold_violation_count": c["hold_violation_count"],
                    "fmax_mhz": c["fmax_mhz"],
                    "clock_propagation": c.get("clock_propagation"),
                    "timing_status": c.get("timing_status"),
                    "worst_setup_path": c.get("worst_setup_path"),
                }
                for name, c in corners.items()
            },
        }
        out[v]["meets_period"] = sum(
            1 for c in corners.values() if c["worst_slack_ns"] >= 0 and c["setup_violation_count"] == 0
        )
    rec = json.loads((evidence / "sta" / "sta-dr0021-record-results.json").read_text())
    out["record"] = {
        "source": "verification/records/sta-corner-sweep/artifacts/20261214-060400-cf4ab83/sta-dr0021-results.json",
        "def_sha256": rec["provenance"]["input"]["content_hash"],
        "corners": {c["corner"]: {"setup_slack_ns": c["worst_slack_ns"], "hold_slack_ns": c["worst_hold_slack_ns"], "fmax_mhz": c["fmax_mhz"], "setup_violation_count": c["setup_violation_count"]} for c in rec["corners"]},
    }
    return out


def synth_table(s: dict) -> str:
    c = s["control"]
    lines = ["| variant | cells | area (um^2) | flops |", "| --- | --- | --- | --- |"]
    for v in VARIANTS:
        d = s[v]
        lines.append(
            f"| `{v}` | {d['cells']} ({d['cells'] - c['cells']:+d}) | {d['area_um2']:.3f} ({(d['area_um2'] / c['area_um2'] - 1) * 100:+.2f}%) | {d['flops']} ({d['flops'] - c['flops']:+d}) |"
        )
    return "\n".join(lines)


def gate_table(g: dict) -> str:
    lines = ["| variant | gate (WIDTH 4/6/8/16, 500 each) | leg | vectors | cycles min | cycles max | cycles mean | distinct cycle counts | busy edges with `result` != pre-start |", "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for v in VARIANTS:
        gate = ", ".join(f"{x['observed'] - x['mismatches']}/{x['cases']}" for x in g[v]["gate"])
        rows = []
        for m in g[v]["measure"]:
            rows.append(
                f"{m['mode']} W={m['width']} | {m['vectors']} | {m['cycles_min']} | {m['cycles_max']} | {m['cycles_mean']:.1f} | {m['distinct_cycle_counts']} | {m['hold_violation_cycles']}/{m['busy_cycles']}"
            )
        first = f"| `{v}` | {gate} (klt pass {sum(1 for x in g[v]['gate'] if x['klt_pass'])}/4) | "
        lines.append(first + rows[0] + " |")
        for r in rows[1:]:
            lines.append(f"| | | {r} |")
    return "\n".join(lines)


def par_table(p: dict) -> str:
    keys = (("stage_reached", "stage"), ("die_area_um2", "die um^2"), ("core_area_um2", "core um^2"), ("utilization_pct", "util %"),
            ("wirelength_um", "wirelength um"), ("fmax_mhz", "Fmax MHz, in-flow"), ("setup_violation_count", "setup viol"), ("hold_violation_count", "hold viol"),
            ("antenna_violation_count", "antenna"), ("route_drc_violation_count", "route DRC"), ("max_transition_violation_count", "max-transition"),
            ("max_capacitance_violation_count", "max-cap"), ("estimated_power_mw", "est. power mW"))
    lines = ["| metric | " + " | ".join(f"`{v}`" for v in VARIANTS) + " |", "| --- | " + " | ".join("---" for _ in VARIANTS) + " |"]
    for key, label in keys:
        vals = []
        for v in VARIANTS:
            x = p[v][key]
            vals.append(f"{x:.4f}" if isinstance(x, float) and key == "estimated_power_mw" else (f"{x}" if x is not None else "n/a"))
        lines.append(f"| {label} | " + " | ".join(vals) + " |")
    return "\n".join(lines)


def sta_table(t: dict) -> str:
    lines = ["| corner | period (ns) | `control` | `c1-fixed-latency` | `c2-held-result` | `c3-fixed-latency-held-result` | record `20261214-060400-cf4ab83` |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name in DR0021_PERIODS:
        row = [f"{t[v]['corners'][name]['setup_slack_ns']:+.5f}" for v in VARIANTS]
        row.append(f"{t['record']['corners'][name]['setup_slack_ns']:+.5f}")
        lines.append(f"| `{name}` | {DR0021_PERIODS[name]:.2f} | " + " | ".join(row) + " |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--tables", action="store_true")
    args = parser.parse_args()
    evidence = args.evidence.resolve()
    results = {
        "synthesis": _synth(evidence),
        "gate_and_measurement": _gate(evidence),
        "place_and_route": _par(evidence),
        "sta_dr0021": _sta(evidence),
    }
    text = json.dumps(results, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    if args.tables:
        for title, table in (
            ("Synthesis", synth_table(results["synthesis"])),
            ("Gate and measurement", gate_table(results["gate_and_measurement"])),
            ("Place and route", par_table(results["place_and_route"])),
            ("STA at the DR-0021 periods", sta_table(results["sta_dr0021"])),
        ):
            print(f"\n### {title}\n\n{table}\n")
        print("meets its DR-0021 period:", {v: results["sta_dr0021"][v]["meets_period"] for v in VARIANTS})
        print("control == record at every corner:", all(
            abs(results["sta_dr0021"]["control"]["corners"][n]["setup_slack_ns"] - results["sta_dr0021"]["record"]["corners"][n]["setup_slack_ns"]) < 1e-12
            and abs(results["sta_dr0021"]["control"]["corners"][n]["hold_slack_ns"] - results["sta_dr0021"]["record"]["corners"][n]["hold_slack_ns"]) < 1e-12
            for n in DR0021_PERIODS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
