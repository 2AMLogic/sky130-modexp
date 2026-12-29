#!/usr/bin/env python3
"""Print the trial-route tables of record 20261229-195724-aaee0aa (issue #927).

Reads the `klt sta` envelopes `<stage>/<route>/sta{,-openrcx}-results.json`
and the P&R envelopes `<stage>/<route>.par.json`. Usage, repository root:
make-table.py [stage-dir]
"""

import json
import sys
from pathlib import Path

STAGE = Path(sys.argv[1] if len(sys.argv) > 1 else ".artifact-staging/20261229-195724-aaee0aa")
ROUTES = ("control", "t1-ss-p40", "t2-ss-p20", "t3-tt-p2", "t4-ss-p20-fanout8", "t5-ss-p20-util55")
READINGS = ("lumped-nom", "rcx-min", "rcx-nom", "rcx-max")


def load(route):
    out = {}
    lumped = json.loads((STAGE / route / "sta-results.json").read_text())
    rcx = json.loads((STAGE / route / "sta-openrcx-results.json").read_text())
    for env, rows in ((lumped, lumped["corners"]), (rcx, rcx["corners"])):
        assert env["status"] == "ok", (route, env["status"])
        for c in rows:
            reading = f"rcx-{c['interconnect_corner']}" if c.get("interconnect_corner") else "lumped-nom"
            a = c["spef_annotation"]
            assert a["nets_annotated"] == a["nets_total"] and not a["reader_warning_count"], (route, reading)
            # OpenRCX writes no special nets, so VDD and VSS are the only allowed gap
            missing = set(a["design_nets_missing_sample"])
            assert missing <= ({"VDD", "VSS"} if reading != "lumped-nom" else set()), (route, reading, missing)
            assert a["design_nets_total"] - a["design_nets_annotated"] == len(missing), (route, reading)
            assert c["timing_status"] == "constrained", (route, reading, c["corner"])
            out[reading, c["corner"]] = c
    assert len(out) == 4 * 18, (route, len(out))
    return out


data = {r: load(r) for r in ROUTES}
corners = [c["corner"] for c in json.loads((STAGE / "control" / "sta-results.json").read_text())["corners"]]
period = {c: data["control"]["lumped-nom", c]["clock_targets"]["clocks"][0]["period_ns"] for c in corners}

for reading in READINGS:
    for kind, key, count in (("setup", "worst_slack_ns", "setup_violation_count"),
                             ("hold", "worst_hold_slack_ns", "hold_violation_count")):
        print(f"\n### {kind} slack (ns), {reading}\n")
        print("| corner | period (ns) | " + " | ".join(ROUTES) + " |")
        print("| --- " * (len(ROUTES) + 2) + "|")
        for c in corners:
            cells = []
            for r in ROUTES:
                row = data[r][reading, c]
                text = f"{row[key]:+.5f}"
                # a violator count can be non-zero while the worst slack rounds to >= 0
                if row[count] or row[key] < 0:
                    text = f"**{text}** ({row[count]})"
                cells.append(text)
            print(f"| {c} | {period[c]:.2f} | " + " | ".join(cells) + " |")


def closes(route, reading, c, kind):
    row = data[route][reading, c]
    if kind == "setup":
        return row["worst_slack_ns"] >= 0 and row["setup_violation_count"] == 0
    return row["worst_hold_slack_ns"] >= 0 and row["hold_violation_count"] == 0


print("\n### corners that do not close\n")
print("| route | reading | setup: closed | setup: open corners | hold: closed |")
print("| --- | --- | --- | --- | --- |")
for r in ROUTES:
    for reading in READINGS:
        miss = [c for c in corners if not closes(r, reading, c, "setup")]
        hold = sum(closes(r, reading, c, "hold") for c in corners)
        print(f"| {r} | {reading} | {18 - len(miss)}/18 | {', '.join(miss) or 'none'} | {hold}/18 |")

print("\n### ranking\n")
print("| route | corners closing setup and hold on all four readings | worst setup slack, any corner or reading (ns) |")
print("| --- | --- | --- |")
for r in ROUTES:
    n = sum(all(closes(r, rd, c, k) for rd in READINGS for k in ("setup", "hold")) for c in corners)
    worst = min(row["worst_slack_ns"] for row in data[r].values())
    print(f"| {r} | {n} | {worst:+.5f} |")

print("\n### place-and-route envelopes (P&R's own numbers, at its request corner and period)\n")
keys = ("die_area_um2", "utilization_pct", "wirelength_um", "route_drc_violation_count",
        "antenna_violation_count", "estimated_power_mw", "clock_skew_ns")
print("| route | " + " | ".join(keys) + " |")
print("| --- " * (len(keys) + 1) + "|")
for r in ROUTES:
    env = json.loads((STAGE / f"{r}.par.json").read_text())
    print(f"| {r} | " + " | ".join(str(env.get(k)) for k in keys) + " |")
