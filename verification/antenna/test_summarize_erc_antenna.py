#!/usr/bin/env python3
"""Self-test for `verification/antenna/summarize_erc_antenna.py`.

The summary is the only antenna evidence that lives in git (the full report is
in the artifact store), so a summarizer that mis-aggregates, or that accepts a
report it cannot read consistently, would put wrong numbers into an
append-only record. The positive case is checked against a hand-written
expected summary, each refusal the module claims gets an executable negative
case, and the stdout / `--output` / `--check` paths are driven through the real
CLI as a subprocess.

Method: small synthetic reports built in memory (three gates, four levels),
with areas and steps that are exact binary fractions so the expected ratios
carry no rounding. No layout, PDK or `klt` is needed.

Usage: python3 verification/antenna/test_summarize_erc_antenna.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import summarize_erc_antenna as s  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "summarize_erc_antenna.py"
LAYERS = ["poly", "li1", "met1", "met2"]
LIMITS = {"li1": 75.0, "met1": 400.0, "met2": 400.0}
SOURCE = "rules table rule '.{0}.1', 'Max EA/A w/o diode' column"
SHA = "sha256:" + "ab" * 32
REMEDY = {"type": "layer_jumping", "net": "N", "layer": "met2", "target_layer": "met1"}

failures: list[str] = []


def record(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok else ""))
    if not ok:
        failures.append(label)


def make_gate(gid: str, area: float, steps: list[float], net: str | None = None) -> dict:
    """One gate whose `levels[]` is self-consistent: cumulative area is the
    running sum of the steps and each ratio is cumulative / gate area."""
    levels, cumulative = [], 0.0
    for layer, step in zip(LAYERS, steps):
        cumulative += step
        limit = LIMITS.get(layer)
        levels.append(
            {
                "layer": layer,
                "step_area_um2": step,
                "cumulative_area_um2": cumulative,
                "antenna_ratio": cumulative / area,
                "antenna_ratio_max": limit,
                "antenna_ratio_source": SOURCE.format(layer) if limit else None,
                "verdict": "pass" if limit else "unchecked",
                "remedy": None,
            }
        )
    return {
        "gate_id": gid,
        "net": net,
        "gate_area_um2": area,
        "antenna_verdict": "pass_partial",
        "levels": levels,
    }


def make_report() -> dict:
    gates = [
        make_gate("gate0", 0.5, [0.5, 1.0, 0.0, 2.0], net="A,Y"),   # ratios 1, 3, 3, 7
        make_gate("gate1", 0.25, [0.5, 0.5, 0.5, 0.0], net="B"),    # ratios 2, 4, 6, 6
        make_gate("gate2", 0.125, [0.25, 0.25, 0.0, 0.25]),         # ratios 2, 4, 4, 6
    ]
    coverage = {"checked": [], "skipped": [], "inapplicable": []}
    for gate in gates:
        for level in gate["levels"]:
            if level["verdict"] == "pass":
                coverage["checked"].append(f'antenna:["{gate["gate_id"]}","{level["layer"]}"]')
            else:
                coverage["inapplicable"].append(
                    {"id": f'antenna:["{gate["gate_id"]}","{level["layer"]}"]',
                     "reason": "gate_reference_level"}
                )
    return {
        "schema_version": 2,
        "file": {"path": "layout/top.gds", "scope": "repo"},
        "spec": "spec.json",
        "pdk": "sky130",
        "findings_only": False,
        "gate_role": "poly",
        "gate_count": len(gates),
        "gates": gates,
        "erc_findings": [],
        "erc_finding_count": 0,
        "erc_status": "clean",
        "status": "clean_partial",
        "coverage": coverage,
        "provenance": {"klt_version": "0.8.0", "pdk": {"name": "sky130", "source": "built-in"}},
    }


def level_summary(layer, **overrides) -> dict:
    base = {
        "layer": layer,
        "graded": layer in LIMITS,
        "verdicts": {"pass": 3} if layer in LIMITS else {"unchecked": 3},
        "antenna_ratio_max": LIMITS.get(layer),
        "antenna_ratio_source": SOURCE.format(layer) if layer in LIMITS else None,
        "coverage": (
            {"checked": 3, "skipped": 0, "inapplicable": 0}
            if layer in LIMITS
            else {"checked": 0, "skipped": 0, "inapplicable": 3}
        ),
        "coverage_reasons": {} if layer in LIMITS else {"gate_reference_level": 3},
    }
    base.update(overrides)
    return base


EXPECTED = {
    "schema_version": 1,
    "kind": "erc-antenna-summary",
    "summarizer": "verification/antenna/summarize_erc_antenna.py",
    "source_report": {"sha256": SHA, "size": 1234},
    "run": {
        "file": {"path": "layout/top.gds", "scope": "repo"},
        "spec": "spec.json",
        "pdk": "sky130",
        "findings_only": False,
    },
    "provenance": {"klt_version": "0.8.0", "pdk": {"name": "sky130", "source": "built-in"}},
    "status": "clean_partial",
    "erc_status": "clean",
    "erc_finding_count": 0,
    "gate_role": "poly",
    "gate_count": 3,
    "gate_verdicts": {"pass_partial": 3},
    "violating_gates": [],
    "levels": [
        level_summary(
            "poly", worst_antenna_ratio=2.0, worst_fraction_of_limit=None,
            gates_with_conductor=3,
            worst_gate={"gate_id": "gate1", "net": "B", "gate_area_um2": 0.25,
                        "cumulative_area_um2": 0.5},
        ),
        level_summary(
            "li1", worst_antenna_ratio=4.0, worst_fraction_of_limit=0.0533,
            gates_with_conductor=3,
            worst_gate={"gate_id": "gate1", "net": "B", "gate_area_um2": 0.25,
                        "cumulative_area_um2": 1.0},
        ),
        level_summary(
            "met1", worst_antenna_ratio=6.0, worst_fraction_of_limit=0.015,
            gates_with_conductor=1,
            worst_gate={"gate_id": "gate1", "net": "B", "gate_area_um2": 0.25,
                        "cumulative_area_um2": 1.5},
        ),
        level_summary(
            "met2", worst_antenna_ratio=7.0, worst_fraction_of_limit=0.0175,
            gates_with_conductor=2,
            worst_gate={"gate_id": "gate0", "net": "A,Y", "gate_area_um2": 0.5,
                        "cumulative_area_um2": 3.5},
        ),
    ],
}


def run(report: dict) -> dict:
    return s.summarize(report, source_sha256=SHA, source_size=1234)


def refuses(label: str, report: dict, marker: str) -> None:
    try:
        run(report)
    except s.SummaryError as exc:
        record(label, marker in str(exc), f"message {str(exc)!r} lacks {marker!r}")
    else:
        record(label, False, "summarized a report it must refuse")


def main() -> int:
    summary = run(make_report())
    record("positive: the synthetic report summarizes to the hand-written expected summary",
           summary == EXPECTED,
           "" if summary == EXPECTED else next(
               (f"{k}: {summary.get(k)!r} != {EXPECTED.get(k)!r}" for k in EXPECTED
                if summary.get(k) != EXPECTED.get(k)), "key sets differ"))

    report = copy.deepcopy(make_report())
    report["findings_only"] = True
    refuses("refuses a --findings-only report", report, "--findings-only")

    report = copy.deepcopy(make_report())
    report["pdk"] = None
    refuses("refuses a report from a run without --pdk", report, "without --pdk")

    report = copy.deepcopy(make_report())
    report["gate_count"] = 4
    refuses("refuses gate_count disagreeing with len(gates[])", report, "gate_count")

    report = copy.deepcopy(make_report())
    report["gates"][1]["levels"].reverse()
    refuses("refuses a gate whose levels[] order differs", report, "levels[] lists")

    report = copy.deepcopy(make_report())
    report["coverage"]["checked"].remove('antenna:["gate1","met1"]')
    refuses("refuses a coverage block that under-counts a level's graded verdicts",
            report, "coverage lists 2 checked")

    report = copy.deepcopy(make_report())
    report["coverage"]["skipped"].append(
        {"id": 'antenna:["levels"]', "reason": "missing_antenna_limit", "count": 3})
    refuses("refuses an aggregate {id, reason, count} coverage record", report, "aggregate record")

    report = copy.deepcopy(make_report())
    report["coverage"]["checked"].append('antenna:["gate1","met1"]')
    refuses("refuses a duplicated coverage id", report, "listed twice")

    report = copy.deepcopy(make_report())
    report["gates"][2]["levels"][2]["antenna_ratio_max"] = None
    report["gates"][2]["levels"][2]["antenna_ratio_source"] = None
    refuses("refuses a limit present for some gates only", report, "differs between gates")

    report = copy.deepcopy(make_report())
    report["coverage"]["checked"].remove('antenna:["gate0","met2"]')
    report["coverage"]["skipped"].append(
        {"id": 'antenna:["gate0","met2"]', "reason": "missing_antenna_limit"})
    report["gates"][0]["levels"][3]["verdict"] = "unchecked"
    refuses("refuses an unchecked verdict on a graded level", report, "on a graded level")

    report = copy.deepcopy(make_report())
    violating = report["gates"][2]
    violating["antenna_verdict"] = "violate"
    violating["levels"][3].update(
        antenna_ratio=500.0, verdict="violate", remedy=REMEDY)
    summary = run(report)
    want = [{
        "gate_id": "gate2", "net": None, "gate_area_um2": 0.125, "antenna_verdict": "violate",
        "levels": [{"layer": "met2", "antenna_ratio": 500.0, "antenna_ratio_max": 400.0,
                    "remedy": REMEDY}],
    }]
    record("a violating gate is listed with its violating level and remedy, and counted",
           summary["violating_gates"] == want
           and summary["gate_verdicts"] == {"pass_partial": 2, "violate": 1}
           and summary["levels"][3]["verdicts"] == {"pass": 2, "violate": 1}
           and summary["levels"][3]["worst_antenna_ratio"] == 500.0,
           f"got {summary['violating_gates']!r}")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        good, bad = root / "good.json", root / "findings-only.json"
        out, out2, drifted = root / "summary.json", root / "summary2.json", root / "drifted.json"
        good.write_text(json.dumps(make_report()))
        only = make_report()
        only["findings_only"] = True
        bad.write_text(json.dumps(only))

        def cli(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True)

        a, b = cli(str(good)), cli(str(good))
        # Through the CLI the source hash and size are the fixture file's own.
        from_file = dict(
            EXPECTED,
            source_report={"sha256": s.sha256_of(good), "size": good.stat().st_size},
        )
        record("CLI: stdout is the summary, byte-identical across runs",
               a.returncode == 0 and a.stdout == b.stdout
               and json.loads(a.stdout) == from_file,
               f"rc={a.returncode} stderr={a.stderr[:200]!r} same-bytes={a.stdout == b.stdout}"
               f" equal={json.loads(a.stdout) == from_file}")
        w = cli(str(good), "--output", str(out))
        c = cli(str(good), "--check", str(out))
        record("CLI: --output then --check passes",
               w.returncode == 0 and out.read_bytes() == a.stdout
               and c.returncode == 0 and c.stdout.startswith(b"OK:"))
        out2.write_bytes(out.read_bytes())
        w2 = cli(str(good), "--output", str(out2))
        record("CLI: --output writes the same bytes as stdout",
               w2.returncode == 0 and out2.read_bytes() == a.stdout)
        drifted.write_bytes(out.read_bytes().replace(b"0.0533", b"0.0534"))
        d = cli(str(good), "--check", str(drifted))
        record("CLI: --check fails on an edited summary",
               d.returncode == 1 and d.stdout == b"" and d.stderr.startswith(b"FAIL:"))
        e = cli(str(bad))
        record("CLI: a refused report exits 1 on stderr with no summary on stdout",
               e.returncode == 1 and e.stdout == b"" and e.stderr.startswith(b"FAIL:"))
        misshapen = root / "misshapen.json"
        misshapen.write_text(json.dumps(
            {"findings_only": False, "pdk": "sky130", "gate_count": 1, "gates": [1]}))
        g = cli(str(misshapen))
        record("CLI: a report of the wrong shape exits 1 with a FAIL line, not a traceback",
               g.returncode == 1 and g.stdout == b"" and g.stderr.startswith(b"FAIL:")
               and b"Traceback" not in g.stderr)
        f = cli(str(good), "--check", str(root / "missing.json"))
        record("CLI: --check with no committed summary exits 1",
               f.returncode == 1 and f.stderr.startswith(b"FAIL:"))

    print()
    if failures:
        print(f"FAIL: {len(failures)} case(s) failed:", *failures, sep="\n  ")
        return 1
    print("PASS: all cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
