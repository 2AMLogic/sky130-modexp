#!/usr/bin/env python3
"""Gate and measure the side-channel candidates of issue #709.

For each candidate copy of `rtl/modexp.v` (and the unmodified control) this
runs two legs, every simulator run through `klt functional-verification`
under the pinned klt:

1. **The gate** -- the committed correctness gate itself:
   `verification/cross_check.py`'s own `build_request()` / `run_width()`,
   with the request's `sources` pointed at the candidate. One klt request
   per WIDTH in 4, 6, 8, 16 at 500 cases each, per-WIDTH seeds derived from
   the pinned base seed, exactly as `npm run test` draws them. A candidate
   that does not pass every WIDTH is reported as failed and is not a result.

2. **The measurement** -- `latency_hold_tb.py` through the same request
   shape: exhaustive over the in-domain inputs at WIDTH 4 and 5, and 2000
   seeded random in-domain vectors at WIDTH 16 and 32. Records cycles from
   `start` to `done` against record 0001's formula (control schedule) or the
   fixed-latency bound, and the busy cycles on which `result` differs from
   its pre-`start` value.

Run from the repository root with the pinned interpreter (`.venv/bin/python3`):

    .venv/bin/python3 <candidates-dir>/tools/run-candidates.py \
        --candidates-dir <candidates-dir> --out-dir <out-dir> [--variants ...]

Writes per-vector JSONL transcripts, each klt envelope and `summary.json`
under <out-dir>; prints one table; exits nonzero if any leg failed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = next(
    p for p in Path(__file__).resolve().parents if (p / "verification" / "cross_check.py").is_file()
)
sys.path.insert(0, str(REPO_ROOT / "verification"))

import cross_check  # noqa: E402
from _repo_utils import (  # noqa: E402
    DEFAULT_CASES,
    PINNED_BASE_SEED,
    KltInvocationError,
    resolve_klt,
    width_seed,
)

GATE_WIDTHS = (4, 6, 8, 16)
MEASURE_LEGS = (
    ("exhaustive", 4, 0),
    ("exhaustive", 5, 0),
    ("random", 16, 2000),
    ("random", 32, 2000),
)
VARIANTS = {
    "control": ("rtl/modexp.v", "control", False),
    "c1-fixed-latency": ("rtl/c1-fixed-latency.v", "fixed", False),
    "c2-held-result": ("rtl/c2-held-result.v", "control", True),
    "c3-fixed-latency-held-result": ("rtl/c3-fixed-latency-held-result.v", "fixed", True),
}
TOOLS_DIR = Path(__file__).resolve().parent


def gate(source: Path, build_root: Path, klt: str) -> list[dict]:
    """The committed gate's per-WIDTH summaries for `source`."""
    cross_check.RTL_SOURCE = source
    summaries = []
    for width in GATE_WIDTHS:
        summaries.append(
            cross_check.run_width(
                width, DEFAULT_CASES, width_seed(PINNED_BASE_SEED, width), build_root, klt
            )
        )
    return summaries


def measure_request(source: Path, mode: str) -> dict:
    request = cross_check.build_request(4, 0)
    request["sources"] = [str(source)]
    request["testbench"] = {
        "module": "latency_hold_tb",
        "testcase": None,
        "search_path": str(TOOLS_DIR),
    }
    request["options"]["random_seed"] = PINNED_BASE_SEED
    return request


def measure(
    source: Path,
    variant: str,
    expect: str,
    require_hold: bool,
    mode: str,
    width: int,
    cases: int,
    build_root: Path,
    klt: str,
) -> dict:
    seed = width_seed(PINNED_BASE_SEED, width)
    run_dir = build_root / f"klt-width{width}-{mode}"
    transcript_path = build_root / f"width-{width}-{mode}.jsonl"
    run_dir.mkdir(parents=True, exist_ok=True)
    transcript_path.unlink(missing_ok=True)
    request = measure_request(source, mode)
    request["parameters"] = {"WIDTH": width}
    (run_dir / "request.json").write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
    env = dict(os.environ)
    env.update(
        {
            "LH_MODE": mode,
            "LH_CASES": str(cases),
            "LH_SEED": str(seed),
            "LH_TRANSCRIPT": str(transcript_path),
            "LH_EXPECT": expect,
            "LH_HOLD": "1" if require_hold else "0",
            "LH_HELPER_DIR": str(REPO_ROOT / "verification"),
        }
    )
    completed = subprocess.run(
        [klt, "functional-verification", str(run_dir / "request.json"), "--format", "json", "-o", str(run_dir)],
        capture_output=True,
        text=True,
        env=env,
    )
    (run_dir / "stderr.txt").write_text(completed.stderr, encoding="utf-8")
    try:
        envelope = json.loads(completed.stdout)
    except json.JSONDecodeError:
        raise KltInvocationError(completed.returncode, completed.stderr[-2000:]) from None
    (run_dir / "envelope.json").write_text(json.dumps(envelope, indent=2) + "\n", encoding="utf-8")
    summary = None
    rows = 0
    if transcript_path.is_file():
        with open(transcript_path, encoding="utf-8") as handle:
            lines = [line for line in handle if line.strip()]
        rows = max(len(lines) - 1, 0)
        if lines:
            last = json.loads(lines[-1])
            if last.get("summary"):
                summary = last
    return {
        "variant": variant,
        "mode": mode,
        "width": width,
        "seed": seed,
        "klt_status": envelope.get("status"),
        "klt_pass": envelope.get("status") == "pass" and envelope.get("test_count", 0) > 0,
        "rows": rows,
        "summary": summary,
        "transcript_path": str(transcript_path),
        "run_dir": str(run_dir),
    }


def leg_ok(gate_summaries: list[dict], measures: list[dict]) -> bool:
    ok = all(
        s["mismatches"] == 0
        and s["klt_pass"]
        and s["observed"] == s["cases"]
        and s["transcript_error"] is None
        and s.get("width_error") is None
        for s in gate_summaries
    )
    for m in measures:
        s = m["summary"]
        ok = ok and m["klt_pass"] and s is not None and s["result_mismatches"] == 0
        ok = ok and s["cycle_mismatches"] == 0 and s["hold_failures"] == 0
        # The testbench sizes itself from the elaborated DUT, so check that the
        # width it measured is the width this leg asked for.
        ok = ok and s.get("width") == m["width"]
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidates-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--variants", nargs="+", default=list(VARIANTS), choices=list(VARIANTS))
    parser.add_argument("--measure-only", action="store_true", help="skip the gate leg")
    selectors = [f"{m}:{w}" for m, w, _ in MEASURE_LEGS]
    # An unsupported selector is a usage error: dropping it would let a run that
    # measured nothing report PASS.
    parser.add_argument("--measure-legs", nargs="+", choices=selectors, default=selectors)
    args = parser.parse_args()

    klt = resolve_klt()
    if klt is None:
        print("FATAL: no `klt` executable beside the interpreter or on $PATH", file=sys.stderr)
        return 1
    print(f"klt: {klt}", flush=True)
    out_dir: Path = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    legs = []
    for m, w, c in MEASURE_LEGS:
        if f"{m}:{w}" in args.measure_legs:
            legs.append((m, w, c))

    results = {}
    overall = True
    for variant in args.variants:
        rel, expect, require_hold = VARIANTS[variant]
        # The control is the committed design, never a staged copy of it.
        base = REPO_ROOT if variant == "control" else args.candidates_dir
        source = (base / rel).resolve()
        if not source.is_file():
            print(f"FATAL: {source} not found", file=sys.stderr)
            return 1
        build_root = out_dir / variant
        build_root.mkdir(parents=True, exist_ok=True)
        try:
            gate_summaries = [] if args.measure_only else gate(source, build_root / "gate", klt)
            measures = [
                measure(source, variant, expect, require_hold, m, w, c, build_root / "latency", klt)
                for m, w, c in legs
            ]
        except (cross_check.CrossCheckError, KltInvocationError) as exc:
            print(f"{variant}: FAIL -- {exc}", flush=True)
            results[variant] = {"ok": False, "error": str(exc)}
            overall = False
            continue
        ok = leg_ok(gate_summaries, measures) and (
            args.measure_only or len(gate_summaries) == len(GATE_WIDTHS)
        )
        overall = overall and ok
        results[variant] = {
            "ok": ok,
            "source": str(source),
            "expect": expect,
            "hold_required": require_hold,
            "gate": gate_summaries,
            "measure": measures,
        }
        gate_text = ", ".join(f"W{s['width']}:{s['observed'] - s['mismatches']}/{s['cases']}" for s in gate_summaries)
        print(f"{variant:<32} {'PASS' if ok else 'FAIL'}  gate[{gate_text}]", flush=True)
        for m in measures:
            s = m["summary"] or {}
            print(
                f"    {m['mode']:<10} W={m['width']:<2} vectors={s.get('vectors')} "
                f"cycles[min={s.get('cycles_min')} max={s.get('cycles_max')} mean={s.get('cycles_mean', 0):.1f} "
                f"distinct={s.get('distinct_cycle_counts')}] hold_viol={s.get('hold_violation_cycles')}/{s.get('busy_cycles')} "
                f"klt={m['klt_status']}",
                flush=True,
            )
    (out_dir / "summary.json").write_text(json.dumps(results, indent=2, default=str) + "\n", encoding="utf-8")
    print("OVERALL:", "PASS" if overall else "FAIL")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
