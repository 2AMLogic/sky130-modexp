"""Replay the nominal modexp workload and power controls. See the power record.

The record pins every repository file this script runs, so the script keeps
its own copies of the few helpers it needs and does not import
`verification/_repo_utils.py`: an edit to that shared module would otherwise
make the power record stale and force a re-run that measures nothing new
(issue #1897).
"""

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

from power_activity import instance_pins, measure, pin_overrides

REPO_ROOT = Path(__file__).resolve().parents[2]
LAYOUT = REPO_ROOT / "layout/modexp.def"
SOURCE = "20261221-170000-977d117"
MANIFEST = REPO_ROOT / f"manifests/artifacts/sta-corner-sweep-{SOURCE}.manifest.json"
# First random start assertion through the edge sampling the final done.
START_PS, STOP_PS, PERIOD_PS = 23_830_001, 204_260_001, 10_000


def sha256_of(path, prefix=True):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"sha256:{digest}" if prefix else digest


def run(klt, verb, directory, request):
    directory.mkdir()
    path = directory / "request.json"
    path.write_text(json.dumps(request, indent=2) + "\n")
    result = directory / "result.json"
    with result.open("w") as out:
        subprocess.run([klt, verb, path, "--format", "json"], stdout=out, check=True)
    return json.loads(result.read_text())


def workload(klt, work):
    find = [klt, "pdk", "find", "--pdk", "sky130A", "--format", "json"]
    pdk = json.loads(subprocess.run(find, stdout=subprocess.PIPE, check=True).stdout)
    hd = Path(pdk["assets"]["libs_ref"]) / "sky130_fd_sc_hd/verilog"
    verification = REPO_ROOT / "verification"
    request = json.loads(
        (verification / "gate-level/request-modexp-gate-level.json").read_text()
    )
    request["sources"] = [
        str(hd / "primitives.v"),
        str(hd / "sky130_fd_sc_hd.v"),
        str(LAYOUT.with_suffix(".v")),
    ]
    request["testbench"]["search_path"] = str(verification)
    request["options"]["trace"] = True
    sim = run(klt, "functional-verification", work / "sim", request)
    passed = {t["name"] for t in sim["tests"] if t["status"] == "passed"}
    if sim["status"] != "pass" or passed != {
        "test_modexp_known_vectors",
        "test_modexp_random",
    }:
        raise ValueError("both bit-exact tests must pass in the traced run")

    dump = work / "activity.vcd"
    with dump.open("w") as out:
        subprocess.run(["fst2vcd", sim["trace"]["path"]], stdout=out, check=True)
    signals, clocks = instance_pins(LAYOUT.read_text())
    duration = STOP_PS - START_PS
    # 40 starts, 40 completions. The final done is still high at the end.
    expected = {
        "clk": (2 * (duration // PERIOD_PS), duration // 2),
        "rst_n": (0, duration),
        "start": (80, 40 * PERIOD_PS),
        "done": (79, 399_000),
    }
    with dump.open() as vcd:
        counts = measure(vcd, signals | expected.keys(), START_PS, STOP_PS)
    observed = {name: counts.pop(name) for name in expected}
    if observed != expected:
        raise ValueError(f"unexpected workload window: {observed}")
    quiet = sum(edges == 0 for edges, _ in counts.values())
    print(f"{len(signals)} signal pins ({quiet} quiet), {len(clocks)} clock pins")
    return pin_overrides(counts, duration, PERIOD_PS)


def estimate(klt, directory, pins, spef, propagated=True):
    constraints = {
        "clock_port": "clk",
        "clock_period_ns": PERIOD_PS / 1000,
        "propagated_clock": propagated,
    }
    request = {
        "schema": "klt.sta.request/1",
        "def": str(LAYOUT),
        "hdl_toplevel": "modexp",
        "pdk": {"cell_library": "sky130_fd_sc_hd", "corner": "tt_025C_1v80"},
        "constraints": constraints,
    }
    basis = {"parasitics": "spef_annotated" if spef else "estimate_only"}
    if spef:
        request["spef"] = str(spef)
    if pins is not None:
        constraints["power_activity_pins"] = pins
        names = [pin for group in pins for pin in group["pins"]]
        basis.update(
            activity_source="pins",
            activity=None,
            duty=None,
            pin_overrides={"count": len(names), "pins": names},
        )
    else:
        constraints["power_activity"] = {"activity": 0.1, "duty": 0.5}
        basis.update(activity_source="global", **constraints["power_activity"])

    result = run(klt, "sta", directory, request)
    if (
        result["status"] != "ok"
        or result["power_basis"] != basis
        or result["clock_mode"] != ("propagated" if propagated else "ideal")
        or result["clock_targets"]["clocks"]
        != [{"port": "clk", "period_ns": PERIOD_PS / 1000}]
        or result["provenance"]["deck"]["name"] != "sky130_fd_sc_hd__tt_025C_1v80"
        or result["provenance"]["input"]["content_hash"] != sha256_of(LAYOUT)
    ):
        raise ValueError(f"unexpected power analysis in {directory}")
    if spef and (
        result["spef_content_hash"] != sha256_of(spef)
        or not result["spef_annotation"]["annotation_complete"]
    ):
        raise ValueError(f"incomplete SPEF annotation in {directory}")

    # klt returns only the rounded total. Read report_power_metric's split
    # from this same invocation, isolated in a fresh directory per case.
    metrics = json.loads((directory / ".klt/sta/modexp_metrics.json").read_text())
    watts = {
        key: metrics[f"power__{key}__total"]
        for key in ("internal", "switching", "leakage")
    }
    total = result["estimated_power_mw"]
    # The response rounds to 0.0001 mW and metrics to six significant digits.
    if abs(sum(watts.values()) * 1000 - total) > 0.00006:
        raise ValueError(f"power split disagrees with STA total in {directory}")
    print(directory.name, watts, total, "mW")
    return {
        "components_W": watts,
        "estimated_power_mw": total,
        "power_basis": result["power_basis"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spef", type=Path, help=f"modexp_route.spef from {SOURCE}")
    args = parser.parse_args()
    spef = args.spef.resolve()
    name = f"sta-corner-sweep/{SOURCE}/modexp_route.spef"
    entries = json.loads(MANIFEST.read_text())["entries"]
    expected = [e["sha256"] for e in entries if e["name"] == name]
    if expected != [sha256_of(spef, prefix=False)]:
        parser.error(f"SPEF does not match {MANIFEST}")
    klt = os.environ.get("KLT")
    if not klt:
        parser.error("set KLT to klt 0.10.10 with cocotb 2.1.0")
    staging = REPO_ROOT / ".artifact-staging"
    staging.mkdir(exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="power-", dir=staging))
    print(f"Run directory: {work}", flush=True)
    pins = workload(klt, work)
    summary = {"activity": pins}
    for label, overrides in (("global", None), ("workload", pins)):
        for suffix, parasitics in (("bare", None), ("spef", spef)):
            case = f"{label}-{suffix}"
            summary[case] = estimate(klt, work / case, overrides, parasitics)
    summary["ideal"] = estimate(klt, work / "ideal", None, None, propagated=False)
    path = work / "summary.json"
    path.write_text(json.dumps(summary, sort_keys=True, indent=2) + "\n")
    print("summary.json", sha256_of(path))


if __name__ == "__main__":
    main()
