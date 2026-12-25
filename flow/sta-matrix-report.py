#!/usr/bin/env python3
"""Reduce the `klt sta` envelopes of the OpenRCX cross-check (issue #796) to
the numbers its record states.

Three envelopes, all `klt sta --format json` over one DEF and the DR-0021
per-corner period map with a propagated clock:

* `--reference` -- the stored SPEF-annotated envelope of record
  `20261221-170000-977d117` (the string form of `spef`, the `klt extract`
  SPEF);
* `--control` -- that same request re-run in the session of the cross-check
  (string-form `spef`, same stored SPEF bytes);
* `--matrix` -- the map form of `spef`: one entry per liberty corner and
  interconnect corner (`min`, `nom`, `max`), the OpenRCX extractions of
  `flow/extract-openrcx.sh`.

What it checks before reporting anything (each failure is listed in
`problems` and makes the exit status 1):

* every envelope is `status: "ok"`, `clock_mode: "propagated"`, and carries
  the same per-corner period map as the reference, under the same clock port;
* the control and the reference hold the same `spef_content_hash`;
* the matrix has exactly one entry per reference corner and interconnect
  corner, each with its engine run exited 0, `timing_status:
  "constrained"`, no liberty warning, a non-null `spef_annotation` that names
  at least one net (`nets_annotated` > 0) and an equal `nets_annotated` /
  `nets_total`, and one `spef_content_hash` per interconnect corner shared by
  every liberty corner of that corner;
* the control and the matrix were produced by the same `klt` and OpenROAD
  builds.

What it reports:

* control against reference, per corner: setup and hold slack, the absolute
  differences, and whether violator counts, worst-path endpoints and the
  `spef_annotation` block are equal;
* per corner and per SPEF (control, OpenRCX min, nom, max): setup and hold
  slack, setup and hold violator counts, whether the period is met (setup
  slack >= 0), and `nets_annotated` / `nets_total`;
* per corner: whether the control and each OpenRCX corner agree on the sign
  of the setup slack, and the unannotated design nets each entry names;
* for every entry that misses its period, the period at which its slack
  would reach zero by arithmetic alone (`period - slack`); **no STA was run
  at those periods**.

Usage:
    python3 flow/sta-matrix-report.py --reference R.json --control C.json --matrix M.json
    python3 flow/sta-matrix-report.py ... --format json

Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

INTERCONNECT = ("min", "nom", "max")
CONTROL = "control"
EPS = 1e-9


def load(path: Path) -> dict:
    data = Path(path).read_bytes()
    envelope = json.loads(data)
    if not isinstance(envelope, dict):
        raise ValueError(f"{path}: not a JSON object")
    envelope["_path"] = Path(path).as_posix()
    envelope["_sha256"] = hashlib.sha256(data).hexdigest()
    return envelope


def identity(envelope: dict) -> dict:
    provenance = envelope.get("provenance") or {}
    pdk = provenance.get("pdk") or {}
    return {
        "path": envelope["_path"],
        "sha256": envelope["_sha256"],
        "status": envelope.get("status"),
        "engine": envelope.get("engine"),
        "engine_version": envelope.get("engine_version"),
        "klt_version": provenance.get("klt_version"),
        "klt_git_commit": provenance.get("klt_git_commit"),
        "klayout_version": provenance.get("klayout_version"),
        "pdk_name": pdk.get("name"),
        "pdk_version": pdk.get("version"),
        "input_content_hash": (provenance.get("input") or {}).get("content_hash"),
        "clock_mode": envelope.get("clock_mode"),
        "spef_content_hash": envelope.get("spef_content_hash"),
    }


def period_map(envelope: dict) -> tuple[str, dict[str, float]]:
    clocks = (envelope.get("clock_targets") or {}).get("clocks") or []
    if len(clocks) != 1 or not isinstance(clocks[0].get("period_ns"), dict):
        raise ValueError(f"{envelope['_path']}: expected one clock with a per-corner period map")
    return clocks[0]["port"], clocks[0]["period_ns"]


def entries(envelope: dict) -> dict[tuple[str, str | None], dict]:
    out = {}
    for entry in envelope.get("corners") or []:
        key = (entry.get("corner"), entry.get("interconnect_corner"))
        if key in out:
            raise ValueError(f"{envelope['_path']}: corner {key} appears twice")
        out[key] = entry
    return out


def annotation(entry: dict) -> dict:
    block = entry.get("spef_annotation")
    if not isinstance(block, dict):
        return {"present": False}
    return {
        "present": True,
        "nets_annotated": block.get("nets_annotated"),
        "nets_total": block.get("nets_total"),
        "design_nets_annotated": block.get("design_nets_annotated"),
        "design_nets_total": block.get("design_nets_total"),
        "design_nets_missing": list(block.get("design_nets_missing_sample") or []),
        "reader_warning_count": block.get("reader_warning_count"),
        "unannotated_driver_count": block.get("unannotated_driver_count"),
        "floating_driver_count": block.get("floating_driver_count"),
        "delay_changed": block.get("delay_changed"),
        "annotation_complete": block.get("annotation_complete"),
    }


def sign(value) -> str:
    if value is None:
        return "n/a"
    return "zero" if abs(value) <= EPS else ("positive" if value > 0 else "negative")


def slack(entry: dict, key: str):
    value = entry.get(key)
    return None if value is None else float(value)


def check_common(label: str, envelope: dict, reference: dict, problems: list[str]) -> None:
    if envelope.get("status") != "ok":
        problems.append(f"{label}: status is {envelope.get('status')!r}, not 'ok'")
    if envelope.get("clock_mode") != "propagated":
        problems.append(f"{label}: clock_mode is {envelope.get('clock_mode')!r}, not 'propagated'")
    try:
        port, periods = period_map(envelope)
    except ValueError as exc:
        problems.append(f"{label}: {exc}")
        return
    ref_port, ref_periods = period_map(reference)
    if port != ref_port or periods != ref_periods:
        problems.append(f"{label}: the per-corner period map or clock port differs from the reference's")
    for field in ("engine_version", "klt_version", "klt_git_commit", "klayout_version", "pdk_version"):
        if identity(envelope)[field] != identity(reference)[field]:
            problems.append(f"{label}: {field} {identity(envelope)[field]!r} differs from the reference's {identity(reference)[field]!r}")
    if identity(envelope)["input_content_hash"] != identity(reference)["input_content_hash"]:
        problems.append(f"{label}: the analysed DEF's content hash differs from the reference's")


def check_entry(label: str, entry: dict, problems: list[str], entry_spef_hash: bool) -> None:
    if (entry.get("engine_log") or {}).get("returncode") != 0:
        problems.append(f"{label}: the engine run did not exit 0")
    if entry.get("timing_status") != "constrained":
        problems.append(f"{label}: timing_status is {entry.get('timing_status')!r}")
    if (entry.get("liberty_warnings") or {}).get("count") != 0:
        problems.append(f"{label}: liberty warnings {(entry.get('liberty_warnings') or {}).get('count')}")
    for key in ("worst_slack_ns", "worst_hold_slack_ns", "setup_violation_count", "hold_violation_count"):
        if entry.get(key) is None:
            problems.append(f"{label}: {key} is null")
    info = annotation(entry)
    if not info["present"]:
        problems.append(f"{label}: spef_annotation is null")
    elif not info["nets_annotated"]:
        problems.append(f"{label}: spef_annotation names no net")
    elif info["nets_annotated"] != info["nets_total"]:
        problems.append(f"{label}: nets_annotated {info['nets_annotated']} of nets_total {info['nets_total']}")
    if entry_spef_hash and not entry.get("spef_content_hash"):
        problems.append(f"{label}: no spef_content_hash")


def control_vs_reference(reference: dict, control: dict) -> dict:
    ref, ctl = entries(reference), entries(control)
    rows = []
    for corner in period_map(reference)[1]:
        a, b = ref.get((corner, None)), ctl.get((corner, None))
        if a is None or b is None:
            rows.append({"corner": corner, "missing": True})
            continue
        d_setup = abs(slack(a, "worst_slack_ns") - slack(b, "worst_slack_ns"))
        d_hold = abs(slack(a, "worst_hold_slack_ns") - slack(b, "worst_hold_slack_ns"))
        same_endpoints = (
            (a.get("worst_setup_path") or {}).get("startpoint"), (a.get("worst_setup_path") or {}).get("endpoint")
        ) == (
            (b.get("worst_setup_path") or {}).get("startpoint"), (b.get("worst_setup_path") or {}).get("endpoint")
        )
        rows.append({
            "corner": corner,
            "reference_setup_ns": slack(a, "worst_slack_ns"),
            "control_setup_ns": slack(b, "worst_slack_ns"),
            "abs_setup_diff_ns": d_setup,
            "reference_hold_ns": slack(a, "worst_hold_slack_ns"),
            "control_hold_ns": slack(b, "worst_hold_slack_ns"),
            "abs_hold_diff_ns": d_hold,
            "violators_equal": (a.get("setup_violation_count"), a.get("hold_violation_count"))
            == (b.get("setup_violation_count"), b.get("hold_violation_count")),
            "worst_setup_endpoints_equal": same_endpoints,
            "annotation_equal": a.get("spef_annotation") == b.get("spef_annotation"),
            "setup_sign_equal": sign(slack(a, "worst_slack_ns")) == sign(slack(b, "worst_slack_ns")),
        })
    complete = [r for r in rows if not r.get("missing")]
    return {
        "spef_hash_equal": control.get("spef_content_hash") == reference.get("spef_content_hash"),
        "corners": rows,
        "max_abs_setup_diff_ns": max((r["abs_setup_diff_ns"] for r in complete), default=None),
        "max_abs_hold_diff_ns": max((r["abs_hold_diff_ns"] for r in complete), default=None),
        "all_reproduced": not any(
            r.get("missing") or r["abs_setup_diff_ns"] > EPS or r["abs_hold_diff_ns"] > EPS
            or not r["violators_equal"] or not r["annotation_equal"] or not r["setup_sign_equal"]
            for r in rows
        ),
    }


def build(reference: dict, control: dict, matrix: dict) -> dict:
    """The whole report; `problems` is empty when every check passed."""
    problems: list[str] = []
    check_common("reference", reference, reference, problems)
    check_common("control", control, reference, problems)
    check_common("matrix", matrix, reference, problems)
    if control.get("spef_content_hash") != reference.get("spef_content_hash"):
        problems.append("control: spef_content_hash differs from the reference's")
    if control.get("spef_path") is None:
        problems.append("control: no top-level spef_path (expected from the string form of `spef`)")
    if matrix.get("spef_path") is not None:
        problems.append("matrix: a top-level spef_path (the map form carries one per entry)")
    if matrix.get("spef_content_hash") is not None:
        problems.append("matrix: a top-level spef_content_hash (the map form carries one per entry)")

    liberty_corners = list(period_map(reference)[1])
    ref, ctl, mat = entries(reference), entries(control), entries(matrix)
    for corner in liberty_corners:
        wanted = [(f"reference {corner}", ref.get((corner, None)), False),
                  (f"control {corner}", ctl.get((corner, None)), False)]
        wanted += [(f"matrix {corner} {ic}", mat.get((corner, ic)), True) for ic in INTERCONNECT]
        for label, entry, entry_spef_hash in wanted:
            if entry is None:
                problems.append(f"{label}: no entry")
                continue
            check_entry(label, entry, problems, entry_spef_hash)
    for key in sorted(set(mat) - {(c, ic) for c in liberty_corners for ic in INTERCONNECT}):
        problems.append(f"matrix: unexpected entry {key}")

    per_corner_hash = {
        ic: sorted({mat.get((c, ic), {}).get("spef_content_hash") for c in liberty_corners}, key=lambda h: h or "")
        for ic in INTERCONNECT
    }
    for ic, hashes in per_corner_hash.items():
        if len(hashes) != 1:
            problems.append(f"matrix: interconnect corner {ic} carries {len(hashes)} different spef_content_hash values")
    stored = reference.get("spef_content_hash")
    for ic, hashes in per_corner_hash.items():
        if hashes == [stored]:
            problems.append(f"matrix: interconnect corner {ic} reads the stored SPEF, not an OpenRCX one")
    if len({hashes[0] for hashes in per_corner_hash.values() if len(hashes) == 1}) != len(INTERCONNECT):
        problems.append("matrix: the three interconnect corners do not each read their own SPEF")

    reproduction = control_vs_reference(reference, control)
    if not reproduction["all_reproduced"]:
        worst = max((r for r in reproduction["corners"] if not r.get("missing")),
                    key=lambda r: max(r["abs_setup_diff_ns"], r["abs_hold_diff_ns"]), default=None)
        problems.append(
            "control: does not reproduce the reference"
            + (f" (largest setup difference {worst['abs_setup_diff_ns']:.5f} ns at {worst['corner']})" if worst else "")
        )

    names = (CONTROL, *INTERCONNECT)
    corners = []
    for corner in liberty_corners:
        period = period_map(reference)[1][corner]
        series = {CONTROL: ctl.get((corner, None), {})}
        series.update({ic: mat.get((corner, ic), {}) for ic in INTERCONNECT})
        row = {"corner": corner, "period_ns": period, "series": {}, "same_setup_sign_as_control": {},
               "implied_period_ns": {}}
        for name, entry in series.items():
            setup = slack(entry, "worst_slack_ns")
            path = entry.get("worst_setup_path") or {}
            row["series"][name] = {
                "setup_ns": setup,
                "hold_ns": slack(entry, "worst_hold_slack_ns"),
                "setup_sign": sign(setup),
                "meets_period": None if setup is None else setup >= 0,
                "setup_violators": entry.get("setup_violation_count"),
                "hold_violators": entry.get("hold_violation_count"),
                "worst_setup_path": [path.get("startpoint"), path.get("endpoint")],
                "spef_content_hash": entry.get("spef_content_hash"),
                "annotation": annotation(entry),
            }
            if setup is not None and setup < 0:
                row["implied_period_ns"][name] = period - setup
        control_sign = row["series"][CONTROL]["setup_sign"]
        for ic in INTERCONNECT:
            row["same_setup_sign_as_control"][ic] = control_sign == row["series"][ic]["setup_sign"]
        row["all_four_agree_on_setup_sign"] = len({row["series"][n]["setup_sign"] for n in names}) == 1
        corners.append(row)

    def per_series(fn):
        return {name: fn(name) for name in names}

    def values(name, key):
        return [row["series"][name][key] for row in corners if row["series"][name][key] is not None]

    summary = {
        "liberty_corners": len(corners),
        "matrix_entries": len([1 for row in corners for ic in INTERCONNECT if row["series"][ic]["setup_ns"] is not None]),
        "meets_period": per_series(lambda n: sum(1 for v in values(n, "meets_period") if v)),
        "misses_period": per_series(lambda n: sum(1 for v in values(n, "meets_period") if v is False)),
        "hold_violators_total": per_series(lambda n: sum(row["series"][n]["hold_violators"] or 0 for row in corners)),
        "min_setup_ns": per_series(lambda n: min(values(n, "setup_ns"), default=None)),
        "min_hold_ns": per_series(lambda n: min(values(n, "hold_ns"), default=None)),
        "corners_where_not_all_four_agree_on_setup_sign": [r["corner"] for r in corners if not r["all_four_agree_on_setup_sign"]],
        "unannotated_design_nets": per_series(lambda n: sorted({m for r in corners for m in r["series"][n]["annotation"].get("design_nets_missing", [])})),
        "annotation_complete": per_series(lambda n: sorted({str(r["series"][n]["annotation"].get("annotation_complete")) for r in corners})),
        "nets_annotated_over_total": per_series(lambda n: sorted({
            f"{r['series'][n]['annotation'].get('nets_annotated')}/{r['series'][n]['annotation'].get('nets_total')}" for r in corners})),
        "spef_content_hash": {**{ic: per_corner_hash[ic][0] for ic in INTERCONNECT}, CONTROL: stored},
    }
    return {
        "reference": identity(reference),
        "control": identity(control),
        "matrix": identity(matrix),
        "problems": problems,
        "control_vs_reference": reproduction,
        "corners": corners,
        "summary": summary,
    }


def _fmt(value, digits=5):
    return "n/a" if value is None else f"{value:+.{digits}f}"


def render_markdown(report: dict) -> str:
    s = report["summary"]
    out = [
        f"problems: {len(report['problems'])}",
        *[f"  - {p}" for p in report["problems"]],
        "",
        f"control reproduces the reference: {report['control_vs_reference']['all_reproduced']} "
        f"(largest setup difference {_fmt(report['control_vs_reference']['max_abs_setup_diff_ns'])} ns, "
        f"largest hold difference {_fmt(report['control_vs_reference']['max_abs_hold_diff_ns'])} ns, "
        f"same SPEF hash: {report['control_vs_reference']['spef_hash_equal']})",
        "",
        f"meets its period: control {s['meets_period'][CONTROL]} of {s['liberty_corners']}, "
        + ", ".join(f"OpenRCX {ic} {s['meets_period'][ic]}" for ic in INTERCONNECT),
        f"corners where the four readings do not all agree on the setup-slack sign: "
        f"{', '.join(s['corners_where_not_all_four_agree_on_setup_sign']) or 'none'}",
        "hold violators: " + ", ".join(f"{n} {v}" for n, v in s["hold_violators_total"].items()),
        "",
        "| corner | period (ns) | " + " | ".join(f"{n} setup (ns)" for n in (CONTROL, *INTERCONNECT))
        + " | " + " | ".join(f"{n} hold (ns)" for n in (CONTROL, *INTERCONNECT))
        + " | setup violators " + "/".join((CONTROL, *INTERCONNECT)) + " | hold violators "
        + "/".join((CONTROL, *INTERCONNECT)) + " | meets " + "/".join((CONTROL, *INTERCONNECT))
        + " | same setup sign as control " + "/".join(INTERCONNECT) + " |",
        "| --- | --- | " + " | ".join("---" for _ in range(10)) + " |",
    ]
    for row in report["corners"]:
        series = row["series"]
        names = (CONTROL, *INTERCONNECT)
        out.append(
            f"| {row['corner']} | {row['period_ns']:.2f} | "
            + " | ".join(_fmt(series[n]["setup_ns"]) for n in names) + " | "
            + " | ".join(_fmt(series[n]["hold_ns"]) for n in names) + " | "
            + "/".join(str(series[n]["setup_violators"]) for n in names) + " | "
            + "/".join(str(series[n]["hold_violators"]) for n in names) + " | "
            + "/".join("yes" if series[n]["meets_period"] else "no" for n in names) + " | "
            + "/".join("yes" if row["same_setup_sign_as_control"][ic] else "no" for ic in INTERCONNECT) + " |"
        )
    out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        report = build(load(args.reference), load(args.control), load(args.matrix))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        json.dump(report, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_markdown(report))
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
