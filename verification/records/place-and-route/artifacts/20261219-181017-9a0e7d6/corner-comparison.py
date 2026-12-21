#!/usr/bin/env python3
"""Compare a fleet corner-rebuild run against the predecessor corner sweep.

Frozen beside the artifacts it produced (record 20261219-181017-9a0e7d6):

    python3 corner-comparison.py <artifact dir> <repo root> [--deck-lib <dir>]

<artifact dir> holds this record's evidence: the per-shard `klt` reports
(`sNN-corner-rebuild-output.json`), the shard requests
(`sNN-par-modexp-corners.shard.json`) and the frozen comparison script itself.
<repo root> names the checkout whose `flow/par-modexp-corners.json` is the
committed request and whose `verification/records/place-and-route/artifacts/`
holds the predecessor `20260816-072918-d8eafca`. `--deck-lib` names the staged
deck's `sky130_fd_sc_hd/lib` directory (not committed); with it every corner's
reported `deck_content_hash` is also checked against the sha256 of the staged
Liberty file it names.

Writes into <artifact dir>:

  corner-sweep-results.json  the eighteen corner runs merged, in the
                             committed corner order, shaped like the
                             predecessor's artifact of that name
  provenance.json            the per-corner provenance checks
  comparison.json            old/new/delta per metric at the predecessor's
                             reported precision
  comparison.md              the same, as tables

Numeric metrics are compared at the precision the predecessor reported (WNS,
TNS 0.001; Fmax 0.01; utilization 0.01; power 0.0001), counts exactly. A
corner is "moved" when any metric differs at that precision; a metric either
side lacks is reported as missing, never as equal. Exit status is 1 when a
provenance check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

PRED_ID = "20260816-072918-d8eafca"
PDK_NAME = "sky130A"
PDK_VERSION = "open_pdks f6eeac7dad085ffcc829ccfd721f7b4ce39edcf7"
KLT_VERSION = "0.8.0"
NETLIST_SHA256 = "sha256:67a218e16cf51e4f3010e5f87404b829f0574d9765b2569278abd54a4fdc7486"
REQUEST_KEYS = ("schema", "engine", "netlist", "hdl_toplevel", "floorplan", "io", "constraints", "seed", "target_stage")
# metric -> (label, decimal places or "d" for an exact count)
METRICS = {
    "worst_slack_ns": ("WNS (ns)", 3),
    "total_negative_slack_ns": ("TNS (ns)", 3),
    "fmax_mhz": ("Fmax (MHz)", 2),
    "setup_violation_count": ("Setup viol.", "d"),
    "hold_violation_count": ("Hold viol.", "d"),
    "utilization_pct": ("Utilization", 2),
    "estimated_power_mw": ("Power (mW)", 4),
}


def sha256_of(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def quantize(value, places) -> Decimal:
    return Decimal(str(value)) if places == "d" else Decimal(str(value)).quantize(Decimal(1).scaleb(-places))


def show(value: Decimal, places) -> str:
    return str(int(value)) if places == "d" else f"{value:.{places}f}"


def compare(old, new, places) -> dict:
    if old is None or new is None:
        return {"old": None if old is None else show(quantize(old, places), places),
                "new": None if new is None else show(quantize(new, places), places),
                "delta": None, "changed": None, "missing": True}
    o, n = quantize(old, places), quantize(new, places)
    delta = n - o
    text = str(int(delta)) if places == "d" else f"{delta:+.{places}f}"
    return {"old": show(o, places), "new": show(n, places), "delta": text, "changed": delta != 0, "missing": False}


def load_shards(artifacts: Path) -> tuple[list[dict], list[dict], list[dict]]:
    reports, shard_requests, names = [], [], []
    for path in sorted(artifacts.glob("s[0-9][0-9]-corner-rebuild-output.json")):
        shard = path.name[:3]
        reports.append(json.loads(path.read_text(encoding="utf-8")))
        shard_requests.append(json.loads((artifacts / f"{shard}-par-modexp-corners.shard.json").read_text(encoding="utf-8")))
        names.append(shard)
    if not reports:
        sys.exit("no sNN-corner-rebuild-output.json in " + str(artifacts))
    return reports, shard_requests, names


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("repo_root", type=Path)
    parser.add_argument("--deck-lib", type=Path, help="staged sky130_fd_sc_hd/lib directory")
    args = parser.parse_args()
    artifacts, repo = args.artifacts.resolve(), args.repo_root.resolve()

    fleet = json.loads((repo / "flow" / "par-modexp-corners.json").read_text(encoding="utf-8"))
    corners = fleet["pdk"]["rebuild_corners"]
    cell_library = fleet["pdk"]["cell_library"]
    pred_dir = repo / "verification/records/place-and-route/artifacts" / PRED_ID
    predecessor = {entry["corner"]: entry["response"] for entry in json.loads((pred_dir / "corner-sweep-results.json").read_text(encoding="utf-8"))}

    problems: list[str] = []
    runs: dict[str, dict] = {}
    reports, shard_requests, names = load_shards(artifacts)
    for name, report, shard_request in zip(names, reports, shard_requests):
        if report.get("status") != "ok":
            problems.append(f"{name}: report status {report.get('status')!r}")
        for key in REQUEST_KEYS:
            if shard_request.get(key) != fleet[key]:
                problems.append(f"{name}: shard request {key} differs from the committed request")
        if shard_request["pdk"].get("cell_library") != cell_library:
            problems.append(f"{name}: shard request cell library differs")
        shard_corners = shard_request["pdk"].get("rebuild_corners")
        if [run.get("corner") for run in report.get("corner_runs") or []] != shard_corners:
            problems.append(f"{name}: corner_runs does not match the shard request")
        for run in report.get("corner_runs") or []:
            if run["corner"] in runs:
                problems.append(f"{run['corner']}: reported by more than one shard")
            runs[run["corner"]] = run
    if sorted(runs) != sorted(corners):
        problems.append(f"corner set differs: missing {sorted(set(corners) - set(runs))}, unexpected {sorted(set(runs) - set(corners))}")

    provenance: dict[str, dict] = {}
    for corner in corners:
        run = runs.get(corner)
        if run is None:
            continue
        prov = run.get("provenance") or {}
        deck = prov.get("deck") or {}
        checks = {
            "status_ok": run.get("status") == "ok",
            "stage_reached_route": run.get("stage_reached") == "route",
            "seed_is_42": run.get("seed") == fleet["seed"],
            "hdl_toplevel": run.get("hdl_toplevel") == fleet["hdl_toplevel"],
            "input_is_frozen_netlist": run.get("input_content_hash") == NETLIST_SHA256,
            "provenance_input_is_frozen_netlist": (prov.get("input") or {}).get("content_hash") == NETLIST_SHA256,
            "deck_content_hash_agrees_with_provenance": run.get("deck_content_hash") == deck.get("content_hash") and bool(deck.get("content_hash")),
            "deck_name_is_the_corner_liberty": deck.get("name") == f"{cell_library}__{corner}",
            "pdk_name": (prov.get("pdk") or {}).get("name") == PDK_NAME,
            "pdk_version": (prov.get("pdk") or {}).get("version") == PDK_VERSION,
            "klt_version": prov.get("klt_version") == KLT_VERSION,
        }
        record = {name: bool(good) for name, good in checks.items()}
        if args.deck_lib:
            liberty = args.deck_lib / f"{cell_library}__{corner}.lib"
            if not liberty.is_file():
                record["deck_content_hash_is_staged_liberty"] = False
            else:
                record["staged_liberty"] = liberty.name
                record["staged_liberty_sha256"] = sha256_of(liberty)
                record["deck_content_hash_is_staged_liberty"] = run.get("deck_content_hash") == record["staged_liberty_sha256"]
        for check, good in record.items():
            if check.endswith(("_sha256",)) or check == "staged_liberty":
                continue
            if not good:
                problems.append(f"{corner}: {check} failed")
        provenance[corner] = {
            **record,
            "deck_name": deck.get("name"),
            "deck_content_hash": run.get("deck_content_hash"),
            "input_content_hash": run.get("input_content_hash"),
            "engine_version": run.get("engine_version"),
            "klt_version": prov.get("klt_version"),
            "klayout_version": prov.get("klayout_version"),
            "pdk_version": (prov.get("pdk") or {}).get("version"),
        }

    merged = []
    for corner in corners:
        if corner in runs:
            run = runs[corner]
            merged.append({"corner": corner, "run_status": "ok" if run.get("status") == "ok" else "failed", "response": run})
    (artifacts / "corner-sweep-results.json").write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")

    rows = []
    for corner in corners:
        old, new = predecessor.get(corner) or {}, runs.get(corner) or {}
        row = {"corner": corner, "in_predecessor": corner in predecessor, "in_this_record": corner in runs,
               "metrics": {key: compare(old.get(key), new.get(key), places) for key, (_, places) in METRICS.items()}}
        row["moved"] = any(m["changed"] for m in row["metrics"].values()) or any(m["missing"] for m in row["metrics"].values())
        rows.append(row)
    closing = lambda by: [c for c in corners if by.get(c) is not None and quantize(by[c].get("worst_slack_ns"), 3) >= 0]
    summary = {
        "moved": [r["corner"] for r in rows if r["moved"]],
        "unmoved": [r["corner"] for r in rows if not r["moved"]],
        "predecessor_closes_100mhz": closing(predecessor),
        "this_record_closes_100mhz": closing(runs),
    }
    (artifacts / "provenance.json").write_text(json.dumps({"problems": problems, "per_corner": provenance}, indent=2) + "\n", encoding="utf-8")
    (artifacts / "comparison.json").write_text(json.dumps({"rows": rows, "summary": summary}, indent=2) + "\n", encoding="utf-8")

    lines = [
        f"# Corner comparison: this record against `{PRED_ID}`", "",
        "Written by `corner-comparison.py` from `corner-sweep-results.json` here and the",
        "predecessor's artifact of the same name. Numbers are compared at the precision the",
        "predecessor reported (WNS, TNS 0.001; Fmax 0.01; utilization 0.01 %; power 0.0001 mW;",
        "counts exactly). A corner is **moved** when any metric differs at that precision.",
        "No sweep-specific tolerance exists, so every difference is a disclosure trigger.", "",
    ]
    for key, (label, _) in METRICS.items():
        lines += [f"## {label}", "", "| Corner | Predecessor | This record | Delta |", "| --- | --- | --- | --- |"]
        for r in rows:
            m = r["metrics"][key]
            lines.append(f"| `{r['corner']}` | {m['old'] or 'n/a'} | {m['new'] or 'n/a'} | {m['delta'] if m['delta'] is not None else 'n/a'} |")
        lines.append("")
    lines += ["## Movement", "", "| Corner | Moved | Metrics that differ |", "| --- | --- | --- |"]
    for r in rows:
        differ = [METRICS[key][0] for key in METRICS if r["metrics"][key]["changed"]]
        lines.append(f"| `{r['corner']}` | {'yes' if r['moved'] else 'no'} | {', '.join(differ) or 'none'} |")
    lines += ["", f"Predecessor corners closing 100 MHz: {len(summary['predecessor_closes_100mhz'])} of {len(corners)}; "
              f"this record: {len(summary['this_record_closes_100mhz'])} of {len(corners)}.", ""]
    (artifacts / "comparison.md").write_text("\n".join(lines), encoding="utf-8")

    print(f"provenance problems: {len(problems)}")
    for problem in problems:
        print("  " + problem)
    print(f"moved: {len(summary['moved'])} of {len(corners)}; unmoved: {summary['unmoved'] or 'none'}")
    print(f"closes 100 MHz: predecessor {len(summary['predecessor_closes_100mhz'])}, this record {len(summary['this_record_closes_100mhz'])}")
    print(f"closes 100 MHz now but not before: {sorted(set(summary['this_record_closes_100mhz']) - set(summary['predecessor_closes_100mhz']))}")
    print(f"closes 100 MHz before but not now: {sorted(set(summary['predecessor_closes_100mhz']) - set(summary['this_record_closes_100mhz']))}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
