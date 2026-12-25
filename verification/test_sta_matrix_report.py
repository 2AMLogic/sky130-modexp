#!/usr/bin/env python3
"""Self-test for `flow/sta-matrix-report.py` (issue #796).

The report is the committed derivation of every timing number the OpenRCX
cross-check record states, and the record's acceptance criteria are checks
this module is supposed to make (the control reproduces the stored run, 54
annotated entries, one SPEF per interconnect corner, same tool builds). A
report that passed an envelope it should refuse would put an unverified
claim into an append-only record. Method: three small synthetic `klt sta`
envelopes -- a reference and a control in the string form of `spef`, a
matrix in the map form -- built in memory with exact decimal slacks. The
baseline is checked against hand-computed values, then each check the module
claims gets one negative case that must be named in `problems`, and the CLI
is driven as a subprocess for the exit statuses and both output formats.

Usage: python3 verification/test_sta_matrix_report.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "flow" / "sta-matrix-report.py"

spec = importlib.util.spec_from_file_location("sta_matrix_report", SCRIPT)
smr = importlib.util.module_from_spec(spec)
sys.modules["sta_matrix_report"] = smr
spec.loader.exec_module(smr)

PERIODS = {"c_fast": 10.0, "c_mid": 10.0, "c_slow": 20.0}
STORED = "sha256:" + "ab" * 32
HASHES = {"min": "sha256:" + "01" * 32, "nom": "sha256:" + "02" * 32, "max": "sha256:" + "03" * 32}
SLACKS = {
    "c_fast": {"control": 5.0, "min": 5.1, "nom": 5.0, "max": 4.9},
    "c_mid": {"control": 0.2, "min": 0.1, "nom": 0.02, "max": -0.1},
    "c_slow": {"control": -1.0, "min": -0.9, "nom": -1.5, "max": -2.0},
}
PROVENANCE = {
    "klt_version": "0.10.0",
    "klt_git_commit": "commit",
    "klayout_version": "0.30.14",
    "pdk": {"name": "sky130A", "version": "open_pdks f"},
    "input": {"content_hash": "sha256:" + "cd" * 32},
}


def annotation(nets=(752, 752), missing=("VDD", "VSS"), complete=False):
    return {
        "nets_annotated": nets[0],
        "nets_total": nets[1],
        "design_nets_annotated": 752,
        "design_nets_total": 754,
        "design_nets_missing_sample": list(missing),
        "reader_warning_count": 0,
        "unannotated_driver_count": 23,
        "floating_driver_count": 23,
        "delay_changed": True,
        "annotation_complete": complete,
    }


def entry(corner, series, interconnect=None, spef_hash=STORED):
    setup = SLACKS[corner][series]
    return {
        "corner": corner,
        "interconnect_corner": interconnect,
        "engine_log": {"returncode": 0},
        "worst_slack_ns": setup,
        "worst_hold_slack_ns": 0.3,
        "timing_status": "constrained",
        "liberty_warnings": {"count": 0},
        "setup_violation_count": 0 if setup >= 0 else 16,
        "hold_violation_count": 0,
        "worst_setup_path": {"startpoint": "_1_/Q", "endpoint": "_2_/D"},
        "spef_content_hash": spef_hash,
        "spef_annotation": annotation(complete=interconnect is None),
    }


def envelope(form, mutate=None):
    corners = []
    for corner in PERIODS:
        if form == "string":
            corners.append(entry(corner, "control"))
        else:
            corners.extend(entry(corner, ic, interconnect=ic, spef_hash=HASHES[ic]) for ic in smr.INTERCONNECT)
    document = {
        "status": "ok",
        "engine": "openroad",
        "engine_version": "1.0",
        "clock_mode": "propagated",
        "clock_targets": {"clocks": [{"port": "clk", "period_ns": dict(PERIODS)}]},
        "provenance": copy.deepcopy(PROVENANCE),
        "corners": corners,
    }
    if form == "string":
        document["spef_path"] = {"path": "x.spef", "scope": "repo"}
        document["spef_content_hash"] = STORED
    if mutate:
        mutate(document)
    document["_path"] = f"<{form}>"
    document["_sha256"] = "0" * 64
    return document


def trio(control_mutate=None, matrix_mutate=None, reference_mutate=None):
    return (
        envelope("string", reference_mutate),
        envelope("string", control_mutate),
        envelope("map", matrix_mutate),
    )


def find_entry(document, corner, interconnect=None):
    for item in document["corners"]:
        if item["corner"] == corner and item.get("interconnect_corner") == interconnect:
            return item
    raise KeyError((corner, interconnect))


def has(problems, needle):
    return any(needle in problem for problem in problems)


failures: list[str] = []


def record(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok else ""))
    if not ok:
        failures.append(label)


def main() -> int:
    report = smr.build(*trio())
    record("baseline: no problem", report["problems"] == [], json.dumps(report["problems"]))
    record("baseline: control reproduces the reference",
           report["control_vs_reference"]["all_reproduced"] and report["control_vs_reference"]["spef_hash_equal"]
           and report["control_vs_reference"]["max_abs_setup_diff_ns"] == 0.0
           and report["control_vs_reference"]["max_abs_hold_diff_ns"] == 0.0)
    summary = report["summary"]
    record("baseline: 3 corners, 9 matrix entries", (summary["liberty_corners"], summary["matrix_entries"]) == (3, 9))
    record("baseline: meets the period", summary["meets_period"] == {"control": 2, "min": 2, "nom": 2, "max": 1}
           and summary["misses_period"] == {"control": 1, "min": 1, "nom": 1, "max": 2}, json.dumps(summary["meets_period"]))
    record("baseline: one corner where the sign is not unanimous",
           summary["corners_where_not_all_four_agree_on_setup_sign"] == ["c_mid"], json.dumps(summary["corners_where_not_all_four_agree_on_setup_sign"]))
    mid = next(row for row in report["corners"] if row["corner"] == "c_mid")
    record("baseline: per-corner sign agreement", mid["same_setup_sign_as_control"] == {"min": True, "nom": True, "max": False}
           and mid["series"]["max"]["meets_period"] is False and mid["series"]["max"]["setup_violators"] == 16)
    record("baseline: unannotated nets and completeness are carried",
           summary["unannotated_design_nets"] == {name: ["VDD", "VSS"] for name in ("control", "min", "nom", "max")}
           and summary["annotation_complete"]["control"] == ["True"] and summary["annotation_complete"]["max"] == ["False"]
           and summary["nets_annotated_over_total"]["min"] == ["752/752"], json.dumps(summary["annotation_complete"]))
    slow = next(row for row in report["corners"] if row["corner"] == "c_slow")
    record("baseline: implied period is period minus slack, for misses only",
           slow["implied_period_ns"] == {"control": 21.0, "min": 20.9, "nom": 21.5, "max": 22.0}
           and mid["implied_period_ns"] == {"max": 10.1}
           and next(row for row in report["corners"] if row["corner"] == "c_fast")["implied_period_ns"] == {},
           json.dumps(slow["implied_period_ns"]))
    record("baseline: one SPEF hash per interconnect corner plus the stored one",
           summary["spef_content_hash"] == {"min": HASHES["min"], "nom": HASHES["nom"], "max": HASHES["max"], "control": STORED})
    record("baseline: minimum setup and hold", summary["min_setup_ns"]["max"] == -2.0 and summary["min_hold_ns"]["control"] == 0.3)

    text = smr.render_markdown(report)
    record("markdown: the per-corner table", "| c_slow | 20.00 | -1.00000 | -0.90000 | -1.50000 | -2.00000 |" in text
           and "no/no/no/no | yes/yes/yes |" in text and "yes/yes/yes/no | yes/yes/no |" in text)

    report = smr.build(*trio(control_mutate=lambda d: find_entry(d, "c_fast").__setitem__("worst_slack_ns", 5.1)))
    record("a drifted control is not a reproduction",
           not report["control_vs_reference"]["all_reproduced"]
           and abs(report["control_vs_reference"]["max_abs_setup_diff_ns"] - 0.1) < 1e-9
           and has(report["problems"], "c_fast"), json.dumps(report["control_vs_reference"]["corners"][0]))

    def expect_problem(label, needle, **mutate):
        report = smr.build(*trio(**mutate))
        record(label, has(report["problems"], needle), json.dumps(report["problems"]))

    expect_problem("matrix: a missing entry is named", "matrix c_mid max: no entry",
                   matrix_mutate=lambda d: d["corners"].remove(find_entry(d, "c_mid", "max")))
    expect_problem("matrix: a null spef_annotation is named", "matrix c_fast min: spef_annotation is null",
                   matrix_mutate=lambda d: find_entry(d, "c_fast", "min").__setitem__("spef_annotation", None))
    expect_problem("matrix: an entry that annotated nothing is named", "matrix c_fast min: spef_annotation names no net",
                   matrix_mutate=lambda d: find_entry(d, "c_fast", "min").__setitem__("spef_annotation", annotation(nets=(0, 752))))
    expect_problem("matrix: nets_annotated below nets_total is named", "nets_annotated 3 of nets_total 752",
                   matrix_mutate=lambda d: find_entry(d, "c_fast", "min").__setitem__("spef_annotation", annotation(nets=(3, 752))))
    expect_problem("matrix: a failed engine run is named", "matrix c_fast min: the engine run did not exit 0",
                   matrix_mutate=lambda d: find_entry(d, "c_fast", "min")["engine_log"].__setitem__("returncode", 1))
    expect_problem("matrix: two interconnect corners reading one SPEF is named", "do not each read their own SPEF",
                   matrix_mutate=lambda d: find_entry(d, "c_fast", "max").__setitem__("spef_content_hash", HASHES["nom"]))
    expect_problem("matrix: an interconnect corner reading the stored SPEF is named", "reads the stored SPEF",
                   matrix_mutate=lambda d: [find_entry(d, c, "max").__setitem__("spef_content_hash", STORED) for c in PERIODS])
    expect_problem("matrix: a different OpenROAD build is named", "engine_version '2.0' differs",
                   matrix_mutate=lambda d: d.__setitem__("engine_version", "2.0"))
    expect_problem("matrix: another period map is named", "period map or clock port differs",
                   matrix_mutate=lambda d: d["clock_targets"]["clocks"][0]["period_ns"].__setitem__("c_slow", 25.0))
    expect_problem("matrix: an ideal clock is named", "clock_mode is 'ideal'",
                   matrix_mutate=lambda d: d.__setitem__("clock_mode", "ideal"))
    expect_problem("control: another SPEF than the reference's is named", "spef_content_hash differs",
                   control_mutate=lambda d: d.__setitem__("spef_content_hash", "sha256:" + "ee" * 32))
    expect_problem("control: handed the map form is named", "no top-level spef_path",
                   control_mutate=lambda d: d.__setitem__("spef_path", None))

    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        paths = {}
        for name, document in zip(("reference", "control", "matrix"), trio()):
            paths[name] = directory / f"{name}.json"
            paths[name].write_text(json.dumps({k: v for k, v in document.items() if not k.startswith("_")}), encoding="utf-8")
        command = [sys.executable, str(SCRIPT)]
        for name in ("reference", "control", "matrix"):
            command += [f"--{name}", str(paths[name])]
        run = subprocess.run(command + ["--format", "json"], capture_output=True, text=True, check=False)
        try:
            document = json.loads(run.stdout)
        except json.JSONDecodeError:
            document = None
        record("cli: a clean set exits 0 and its JSON parses",
               run.returncode == 0 and isinstance(document, dict) and document["problems"] == []
               and document["summary"]["meets_period"]["max"] == 1 and len(document["corners"]) == 3,
               f"rc={run.returncode} stderr={run.stderr.strip()[:200]}")
        run = subprocess.run(command, capture_output=True, text=True, check=False)
        record("cli: text output is the markdown table", run.returncode == 0 and run.stdout.startswith("problems: 0")
               and "| c_fast | 10.00 | +5.00000 |" in run.stdout, f"rc={run.returncode}")
        broken = json.loads(paths["matrix"].read_text(encoding="utf-8"))
        broken["corners"][0]["spef_annotation"] = None
        paths["matrix"].write_text(json.dumps(broken), encoding="utf-8")
        run = subprocess.run(command, capture_output=True, text=True, check=False)
        record("cli: a set with a problem exits 1 and names it",
               run.returncode == 1 and "spef_annotation is null" in run.stdout, f"rc={run.returncode}")
        run = subprocess.run(command[:2] + ["--reference", str(directory / "nope.json"), "--control", str(paths["control"]),
                                             "--matrix", str(paths["matrix"])], capture_output=True, text=True, check=False)
        record("cli: a missing file exits 1 with FATAL", run.returncode == 1 and run.stderr.startswith("FATAL:"), f"rc={run.returncode}")

    print()
    if failures:
        print(f"FAIL: {len(failures)} case(s) failed: " + "; ".join(failures))
        return 1
    print("PASS: all cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
