#!/usr/bin/env python3
"""Print the trial-route tables of record 20261229-195724-aaee0aa (issue #927).

Reads the `klt sta` envelopes `<stage>/<route>/sta{,-openrcx}-results.json`
and the P&R envelopes `<stage>/<route>/par-results.json`, and refuses a result
that does not match the ratified request or the route's own DEF and SPEF, or an
envelope that does not hold each of its reading/corner pairs exactly once.
Usage, repository root: make-table.py [stage-dir]

To replay from the artifact store:
  klt artifact get --all manifests/artifacts/sta-corner-sweep-20261229-195724-aaee0aa.manifest.json -o <dir>
  make-table.py <dir>/sta-corner-sweep/20261229-195724-aaee0aa
"""

import hashlib
import json
import sys
from pathlib import Path

STAGE = Path(sys.argv[1] if len(sys.argv) > 1 else ".artifact-staging/20261229-195724-aaee0aa")
ROUTES = ("control", "t1-ss-p40", "t2-ss-p20", "t3-tt-p2", "t4-ss-p20-fanout8", "t5-ss-p20-util55")
READINGS = ("lumped-nom", "rcx-min", "rcx-nom", "rcx-max")
REQUEST = json.loads(Path(
    "verification/records/sta-corner-sweep/artifacts/20261221-170000-977d117/sta-dr0021-spef-request.json"
).read_text())
CORNERS = REQUEST["pdk"]["corners"]
(CLOCK,) = REQUEST["constraints"]["clocks"]


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, *context):
    """Refuse the input. Not an `assert`, which `python -O` strips."""
    if not condition:
        sys.exit(f"make-table: rejected {context}")


def load(route):
    out = {}
    lumped = json.loads((STAGE / route / "sta-results.json").read_text())
    rcx = json.loads((STAGE / route / "sta-openrcx-results.json").read_text())
    for env, readings in ((lumped, READINGS[:1]), (rcx, READINGS[1:])):
        seen = []
        require(env["status"] == "ok", route, env["status"])
        require(env["clock_mode"] == "propagated", route, env["clock_mode"])
        require(env["clock_targets"]["clocks"] == REQUEST["constraints"]["clocks"], route, "clock targets")
        require(env["def_path"]["path"].endswith(f"/{route}/modexp.def"), route, env["def_path"])
        require(env["provenance"]["input"]["content_hash"] == sha(STAGE / route / "modexp.def"), route, "DEF")
        for c in env["corners"]:
            reading = f"rcx-{c['interconnect_corner']}" if c.get("interconnect_corner") else "lumped-nom"
            (clock,) = c["clock_targets"]["clocks"]
            wanted = (CLOCK["port"], CLOCK["period_ns"][c["corner"]])
            require((clock["port"], clock["period_ns"]) == wanted, route, reading, c["corner"], clock)
            # the lumped envelope names its one SPEF at the top, the OpenRCX one per corner row
            if reading == "lumped-nom":
                source, spef = env, "modexp_route.spef"
            else:
                source, spef = c, f"modexp_openrcx_{c['interconnect_corner']}.spef"
            require(source["spef_path"]["path"].endswith(f"/{route}/{spef}"), route, reading, source["spef_path"])
            require(source["spef_content_hash"] == sha(STAGE / route / spef), route, reading, "SPEF")
            a = c["spef_annotation"]
            require(a["nets_annotated"] == a["nets_total"] and not a["reader_warning_count"], route, reading)
            # OpenRCX writes no special nets, so VDD and VSS are the only allowed gap
            missing = set(a["design_nets_missing_sample"])
            require(missing <= ({"VDD", "VSS"} if reading != "lumped-nom" else set()), route, reading, missing)
            require(a["design_nets_total"] - a["design_nets_annotated"] == len(missing), route, reading)
            require(c["timing_status"] == "constrained", route, reading, c["corner"])
            seen.append((reading, c["corner"]))
            out[reading, c["corner"]] = c
        wanted_pairs = sorted((rd, c) for rd in readings for c in CORNERS)
        require(sorted(seen) == wanted_pairs, route, readings, "rows are not each pair once", len(seen))
    return out


data = {r: load(r) for r in ROUTES}
period = CLOCK["period_ns"]

for reading in READINGS:
    for kind, key, count in (("setup", "worst_slack_ns", "setup_violation_count"),
                             ("hold", "worst_hold_slack_ns", "hold_violation_count")):
        print(f"\n### {kind} slack (ns), {reading}\n")
        print("| corner | period (ns) | " + " | ".join(ROUTES) + " |")
        print("| --- " * (len(ROUTES) + 2) + "|")
        for c in CORNERS:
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
        miss = [c for c in CORNERS if not closes(r, reading, c, "setup")]
        hold = sum(closes(r, reading, c, "hold") for c in CORNERS)
        print(f"| {r} | {reading} | {len(CORNERS) - len(miss)}/{len(CORNERS)} | {', '.join(miss) or 'none'} | {hold}/{len(CORNERS)} |")

print("\n### ranking\n")
print("| route | corners closing setup and hold on all four readings | worst setup slack, any corner or reading (ns) |")
print("| --- | --- | --- |")
for r in ROUTES:
    n = sum(all(closes(r, rd, c, k) for rd in READINGS for k in ("setup", "hold")) for c in CORNERS)
    worst = min(row["worst_slack_ns"] for row in data[r].values())
    print(f"| {r} | {n} | {worst:+.5f} |")

print("\n### place-and-route envelopes (P&R's own numbers, at its request corner and period)\n")
keys = ("die_area_um2", "utilization_pct", "wirelength_um", "route_drc_violation_count",
        "antenna_violation_count", "estimated_power_mw", "clock_skew_ns")
print("| route | " + " | ".join(keys) + " |")
print("| --- " * (len(keys) + 1) + "|")
for r in ROUTES:
    env = json.loads((STAGE / r / "par-results.json").read_text())
    print(f"| {r} | " + " | ".join(str(env.get(k)) for k in keys) + " |")
