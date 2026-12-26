#!/usr/bin/env python3
"""Self-test for `flow/spef-net-compare.py` (issue #796).

The comparison this module computes is the only per-net RC evidence of the
OpenRCX cross-check that lives in git, so a parser that mis-reads units, a
name map or an escaped bus name would put wrong numbers into an append-only
record. Method: two small hand-written SPEFs with values that are exact
decimal fractions -- A shaped like the `klt extract` writer's output (fF and
ohm, backslash-escaped bus names, one capacitance node per net, resistor
stubs to nodes nothing else touches, zero-ohm legs to the pins) and B shaped
like OpenROAD's `write_spef` (pF and kohm, a `*NAME_MAP`, capacitance and
resistance between the pins) -- compared through the real functions, with
every aggregate checked against a hand-computed value. Each refusal the
module claims gets an executable negative case, and the CLI is driven as a
subprocess for the text, JSON and refusal paths. An input is read once, as
bytes (issue #857): the `sha256` and `size` a report cites are checked to
describe the bytes its nets were parsed from, with the input armed to be
replaced should it be reopened, and CRLF and CR line endings and an invalid
UTF-8 byte are checked to parse as LF does.

Usage: python3 verification/test_spef_net_compare.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "flow" / "spef-net-compare.py"

spec = importlib.util.spec_from_file_location("spef_net_compare", SCRIPT)
scc = importlib.util.module_from_spec(spec)
sys.modules["spef_net_compare"] = scc
spec.loader.exec_module(scc)

SPEF_A = """*SPEF "IEEE 1481-1999"
*DESIGN "tiny"
*DATE "Thu Jan 01 00:00:00 1970"
*VENDOR "2AM Logic"
*PROGRAM "klt extract"
*VERSION "0.8.0"
*DIVIDER /
*DELIMITER :
*BUS_DELIMITER [ ]
*T_UNIT 1 PS
*C_UNIT 1 FF
*R_UNIT 1 OHM

*D_NET net_a 3.5
*CONN
*I u1:A B
*I u2:Y B
*CAP
1 net_a:1 3.0
2 net_a:1 net_b:1 0.5
*RES
1 net_a:1 net_a:2 100.0
2 net_a:1 u1:A 0.000000
3 net_a:1 u2:Y 0.000000
*END

*D_NET bus\\[0\\] 2.0
*CONN
*P bus\\[0\\] B
*I u3:A0 B
*CAP
1 bus[0] 2.0
*RES
1 bus[0] bus[0]:2 250.0
2 bus[0] u3:A0 0.0
*END

*D_NET only_a 1.0
*CONN
*I u9:Y B
*CAP
1 only_a:1 1.0
*RES
1 only_a:1 u9:Y 0.0
*END
"""

SPEF_B = """*SPEF "ieee 1481-1999"
*DESIGN "tiny"
*PROGRAM "OpenROAD"
*VERSION "1.0"
*DIVIDER /
*DELIMITER :
*BUS_DELIMITER []
*T_UNIT 1 NS
*C_UNIT 1 PF
*R_UNIT 1 KOHM

*NAME_MAP
*1 net_a
*2 bus[0]
*10 u1
*11 u2
*PORTS
*2 I

*D_NET *1 0.004
*CONN
*I *10:A I *D cell
*I *11:Y O *D cell
*CAP
1 *10:A 0.001
2 *11:Y 0.001
3 *1:5 0.002
4 *10:A *2:3 0.0
*RES
1 *11:Y *1:5 0.2
2 *1:5 *10:A 0.1
*END

*D_NET *2 0.002
*CONN
*P *2 B
*I u3:A0 I *D cell
*CAP
1 *2 0.002
*RES
1 *2 u3:A0 0.01
*END

*D_NET only_b 0.003
*CONN
*I u8:Y O
*CAP
1 only_b:1 0.003
*RES
1 only_b:1 u8:Y 0.05
*END
"""

failures: list[str] = []


def record(label: str, ok: bool, detail: str = "") -> None:
    print(("PASS " if ok else "FAIL ") + label + (f" -- {detail}" if not ok else ""))
    if not ok:
        failures.append(label)


def approx(got, want, tol=1e-9) -> bool:
    return got is not None and abs(got - want) <= tol


def write(directory: Path, name: str, text: str) -> Path:
    path = directory / name
    path.write_text(text, encoding="utf-8")
    return path


def replace_on_reopen(path: Path, replacement: bytes) -> list[int]:
    """Arm `path` (issue #857): its first open reads it as it is, and the next
    one finds `replacement` in its place -- a writer's atomic replacement
    landing between two reads of one comparison, made deterministic. Every
    way of opening a file raises the `open` audit event, so the fixture holds
    however the module reads. Returns a one-element list that counts the
    opens of `path` so far."""
    target = str(path)
    opens = [0]

    def hook(event, args):
        if event == "open" and args[0] == target:
            opens[0] += 1
            if opens[0] == 2:
                staging = path.with_name(path.name + ".staging")
                staging.write_bytes(replacement)
                os.replace(staging, path)

    sys.addaudithook(hook)
    return opens


def refuses(label: str, path: Path, needle: str) -> None:
    try:
        scc.parse_spef(path)
    except scc.SpefError as exc:
        record(label, needle in str(exc), f"message was {exc!r}")
    else:
        record(label, False, "parsed without error")


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        a = scc.parse_spef(write(directory, "a.spef", SPEF_A))
        b = scc.parse_spef(write(directory, "b.spef", SPEF_B))

        record("A: header read", (a["program"], a["version"], a["design"], a["name_mapped"]) == ("klt extract", "0.8.0", "tiny", False))
        record("B: header read", (b["program"], b["version"], b["design"], b["name_mapped"]) == ("OpenROAD", "1.0", "tiny", True))
        record("A: escaped bus name unescaped", set(a["nets"]) == {"net_a", "bus[0]", "only_a"}, str(set(a["nets"])))
        record("B: name map resolved", set(b["nets"]) == {"net_a", "bus[0]", "only_b"}, str(set(b["nets"])))
        record("B: mapped instance pins resolved", b["nets"]["net_a"]["pins"] == {"u1:A", "u2:Y"}, str(b["nets"]["net_a"]["pins"]))
        record("A: pins read", a["nets"]["net_a"]["pins"] == {"u1:A", "u2:Y"}, str(a["nets"]["net_a"]["pins"]))

        swapped = directory / "swapped.spef"
        swapped.write_bytes(SPEF_B.encode())
        opens = replace_on_reopen(swapped, SPEF_A.encode())
        once = scc.parse_spef(swapped)
        record("sha256 and size describe the bytes the nets were parsed from, read once (issue #857)",
               opens[0] == 1 and once["sha256"] == b["sha256"] and once["size"] == b["size"] and once["nets"] == b["nets"],
               f"{opens[0]} opens, sha256 {once['sha256'][:12]} (B is {b['sha256'][:12]}, A is {a['sha256'][:12]}), "
               f"size {once['size']} (B is {b['size']}, A is {a['size']})")
        reopened = swapped.read_bytes()
        record("fixture: a reopen of the armed path finds the replacement", reopened == SPEF_A.encode(), f"the reopen read {len(reopened)} B")

        for label, eol in (("CRLF", "\r\n"), ("CR", "\r")):
            raw = SPEF_A.replace("\n", eol).encode()
            path = directory / f"a_{label.lower()}.spef"
            path.write_bytes(raw)
            variant = scc.parse_spef(path)
            record(f"{label} line endings parse like LF, digest of the raw bytes",
                   variant["nets"] == a["nets"] and variant["sha256"] == hashlib.sha256(raw).hexdigest() and variant["size"] == len(raw),
                   f"sha256 {variant['sha256'][:12]}, size {variant['size']}")
        raw = SPEF_A.encode().replace(b'*PROGRAM "klt extract"', b'*PROGRAM "klt\xff extract"')
        path = directory / "a_bad_utf8.spef"
        path.write_bytes(raw)
        variant = scc.parse_spef(path)
        record("an invalid UTF-8 byte is replaced, and the digest is still of the raw bytes",
               variant["program"] == "klt\ufffd extract" and variant["sha256"] == hashlib.sha256(raw).hexdigest()
               and variant["size"] == len(raw), f"program {variant['program']!r}, sha256 {variant['sha256'][:12]}")

        na = a["nets"]["net_a"]
        record("A: capacitance split", approx(na["cap_total"], 3.5) and approx(na["cap_ground"], 3.0) and approx(na["cap_coupling"], 0.5))
        record("A: resistance sum with zero-ohm legs", approx(na["res_total"], 100.0) and na["res_segments"] == 3 and na["res_nonzero"] == 1)
        nb = b["nets"]["net_a"]
        record("B: pF read as fF", approx(nb["cap_total"], 4.0) and approx(nb["cap_ground"], 4.0) and approx(nb["cap_coupling"], 0.0))
        record("B: kohm read as ohm", approx(nb["res_total"], 300.0) and nb["res_segments"] == 2 and nb["res_nonzero"] == 2)

        result = scc.compare(a, b, top=5, pct_floor_fF=1.0)
        record("common and one-sided nets", result["common_nets"] == 2 and result["only_a"] == ["only_a"] and result["only_b"] == ["only_b"],
               json.dumps([result["common_nets"], result["only_a"], result["only_b"]]))
        row = result["nets"]["net_a"]
        record("per-net differences (net_a)", approx(row["d_cap_fF"], 0.5) and approx(row["d_cap_pct"], 100 / 7)
               and approx(row["d_res_ohm"], 200.0) and approx(row["d_res_pct"], 200.0))
        row = result["nets"]["bus[0]"]
        record("per-net differences (bus[0])", approx(row["d_cap_fF"], 0.0) and approx(row["d_cap_pct"], 0.0)
               and approx(row["d_res_ohm"], -240.0) and approx(row["d_res_pct"], -96.0))
        totals = result["totals_common"]
        record("totals over the common nets", approx(totals["cap_a_fF"], 5.5) and approx(totals["cap_b_fF"], 6.0)
               and approx(totals["d_cap_fF"], 0.5) and approx(totals["d_cap_pct"], 100 / 11)
               and approx(totals["res_a_ohm"], 350.0) and approx(totals["res_b_ohm"], 310.0)
               and approx(totals["d_res_ohm"], -40.0))
        record("capacitance direction counts", (result["cap"]["b_higher"], result["cap"]["b_lower"], result["cap"]["equal"]) == (1, 0, 1))
        record("resistance direction counts", (result["res"]["b_higher"], result["res"]["b_lower"], result["res"]["equal"]) == (1, 1, 0))
        record("largest-difference order (absolute value, then name)",
               result["top_cap_abs"] == ["net_a", "bus[0]"] and result["top_res_abs"] == ["bus[0]", "net_a"],
               json.dumps([result["top_cap_abs"], result["top_res_abs"]]))
        record("largest-difference order in percent", result["top_cap_pct"] == ["net_a", "bus[0]"] and result["top_res_pct"] == ["net_a", "bus[0]"],
               json.dumps([result["top_cap_pct"], result["top_res_pct"]]))
        ratios = result["cap"]["ratio_b_over_a"]
        record("per-net ratio distribution", approx(ratios["min"], 1.0) and approx(ratios["p10"], 1.0 + 0.1 / 7)
               and approx(ratios["median"], 1.0 + 0.5 / 7) and approx(ratios["p90"], 1.0 + 0.9 / 7) and approx(ratios["max"], 8 / 7)
               and ratios["count"] == 2, json.dumps(ratios))

        ta, tb = scc.topology(a["nets"]), scc.topology(b["nets"])
        record("A: resistor counts", (ta["nets"], ta["pins"], ta["resistors"], ta["resistors_nonzero"], ta["resistors_zero"]) == (3, 5, 6, 2, 4),
               json.dumps(ta))
        record("A: every non-zero resistor touches a dangling node", (ta["resistors_nonzero_to_dangling"], ta["dangling_nodes"]) == (2, 2), json.dumps(ta))
        record("A: every net lumped", (ta["nets_lumped"], ta["nets_with_resistance"]) == (3, 2), json.dumps(ta))
        record("A: capacitor placement", (ta["cap_ground_on_pin"], ta["cap_ground_on_node"], ta["cap_coupling"]) == (1, 2, 1), json.dumps(ta))
        record("B: resistor counts", (tb["nets"], tb["pins"], tb["resistors"], tb["resistors_nonzero"], tb["resistors_zero"]) == (3, 5, 4, 4, 0),
               json.dumps(tb))
        record("B: no dangling node, no lumped net", (tb["resistors_nonzero_to_dangling"], tb["dangling_nodes"], tb["nets_lumped"]) == (0, 0, 0), json.dumps(tb))
        record("B: capacitor placement", (tb["cap_ground_on_pin"], tb["cap_ground_on_node"], tb["cap_coupling"]) == (3, 2, 1), json.dumps(tb))

        text = scc.render_text(result)
        record("text: names both files and the totals", "klt extract 0.8.0" in text and "OpenROAD 1.0" in text
               and "A 5.500000 fF   B 6.000000 fF   +0.500000 fF" in text and "only in A: only_a" in text)
        record("text: lists the largest differences", "| `net_a` | 3.500000 | 4.000000 | 0.500000 | 14.29 |" in text
               and "| `bus[0]` | 250.000 | 10.000 | -240.000 | -96.00 |" in text)

        refuses("refuses a *D_NET total that differs from its capacitors",
                write(directory, "bad_total.spef", SPEF_A.replace("*D_NET net_a 3.5", "*D_NET net_a 9.0")),
                "net_a: *D_NET total 9 differs from the sum of its *CAP entries 3.5")
        refuses("refuses a *D_NET before the units",
                write(directory, "bad_units.spef", "*SPEF \"x\"\n*D_NET n 1.0\n*CONN\n*CAP\n1 n:1 1.0\n*END\n"),
                "*D_NET before *C_UNIT / *R_UNIT")
        refuses("refuses a malformed *RES entry",
                write(directory, "bad_res.spef", SPEF_A.replace("1 net_a:1 net_a:2 100.0", "1 net_a:1 net_a:2")),
                "malformed *RES entry")
        refuses("refuses an unknown keyword inside a *D_NET block",
                write(directory, "bad_keyword.spef", SPEF_A.replace("*RES\n1 net_a:1 net_a:2 100.0", "*IND\n1 net_a:1 net_a:2 100.0")),
                "unexpected *IND inside the *D_NET block of net_a")
        refuses("refuses an unterminated *D_NET block",
                write(directory, "bad_open.spef", SPEF_A.split("*D_NET bus")[0] + "*D_NET bus\\[0\\] 2.0\n*CONN\n*P bus\\[0\\] B\n*CAP\n1 bus[0] 2.0\n"),
                "unterminated *D_NET block of bus[0]")
        refuses("refuses a net declared twice",
                write(directory, "bad_twice.spef", SPEF_A + SPEF_A[SPEF_A.index("*D_NET only_a"):]),
                "net only_a declared twice")

        path_a, path_b = directory / "a.spef", directory / "b.spef"
        run = subprocess.run([sys.executable, str(SCRIPT), str(path_a), str(path_b), "--format", "json"],
                             capture_output=True, text=True, check=False)
        try:
            document = json.loads(run.stdout)
        except json.JSONDecodeError:
            document = None
        record("cli: json output parses and carries the per-net table",
               run.returncode == 0 and isinstance(document, dict) and set(document["nets"]) == {"net_a", "bus[0]"}
               and approx(document["totals_common"]["d_cap_fF"], 0.5) and document["a"]["sha256"] == a["sha256"]
               and document["b"]["topology"]["nets_lumped"] == 0,
               f"rc={run.returncode} stderr={run.stderr.strip()[:200]}")
        record("cli: json output is valid without the raw network lists", "resistors" not in json.dumps(document.get("nets", {})))
        run = subprocess.run([sys.executable, str(SCRIPT), str(path_a), str(path_b), "--top", "1"],
                             capture_output=True, text=True, check=False)
        record("cli: text output and --top", run.returncode == 0 and "| `net_a` |" in run.stdout
               and "| `bus[0]` | 2.000000 |" not in run.stdout.split("largest capacitance differences, by |B - A| (top 1)")[1].split("\n\n")[0])
        run = subprocess.run([sys.executable, str(SCRIPT), str(directory / "missing.spef"), str(path_b)],
                             capture_output=True, text=True, check=False)
        record("cli: a missing file exits 1 with FATAL", run.returncode == 1 and run.stderr.startswith("FATAL:"), f"rc={run.returncode}")
        run = subprocess.run([sys.executable, str(SCRIPT), str(directory / "bad_total.spef"), str(path_b)],
                             capture_output=True, text=True, check=False)
        record("cli: an inconsistent file exits 1 with FATAL", run.returncode == 1 and "differs from the sum" in run.stderr, f"rc={run.returncode}")

    print()
    if failures:
        print(f"FAIL: {len(failures)} case(s) failed: " + "; ".join(failures))
        return 1
    print("PASS: all cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
