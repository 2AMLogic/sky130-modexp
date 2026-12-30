#!/usr/bin/env python3
"""Per-net total capacitance and total resistance of two SPEFs of one design,
side by side (issue #796).

Record `20261221-170000-977d117` timed the committed layout with one SPEF,
written by `klt extract`; the record of issue #796 cross-checks that reading
against OpenROAD's OpenRCX (`flow/extract-openrcx.sh`). The full RC networks
differ in topology (segment counts, coupling splits), so the two are compared
on the two quantities every SPEF states per net, whatever its topology:

* total capacitance -- the sum of every `*CAP` entry of the net's `*D_NET`
  block, grounded and coupling alike, the quantity the `*D_NET` header
  carries. A coupling capacitor is counted in full in each net that
  declares it;
* total resistance -- the sum of every `*RES` entry of the block, including
  zero-ohm legs.

Values are read in each file's own `*C_UNIT` / `*R_UNIT` and reported in fF
and ohm. Net names are resolved through `*NAME_MAP` when the file has one
(OpenROAD's `write_spef`) and their backslash escapes are removed (the
`klt extract` writer escapes bus brackets), so `base_in\\[0\\]` and
`base_in[0]` compare equal.

This script is the one committed definition of how the record's per-net
comparison is computed. It reads two files and writes a report; it runs no
tool and changes nothing.

Usage:
    python3 flow/spef-net-compare.py A.spef B.spef                   # text to stdout
    python3 flow/spef-net-compare.py A.spef B.spef --format json     # full report
    python3 flow/spef-net-compare.py A.spef B.spef --top 15

`B - A` is the sign convention: a positive difference means B is larger.
`--format json` also carries the per-net table for every common net, which is
what the record's artifact store keeps. A file that declares a `*D_NET`
total that differs from the sum of its `*CAP` entries by more than 1e-6 (in
the file's unit) is refused with exit 1: the parser is not reading what the
writer meant, and a comparison built on it is worse than none.

Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

CAP_TO_FF = {"F": 1e15, "MF": 1e21, "UF": 1e12, "NF": 1e6, "PF": 1e3, "FF": 1.0}
RES_TO_OHM = {"OHM": 1.0, "KOHM": 1e3}
HEADER_MISMATCH_TOL = 1e-6
EPS = 1e-12

_INDEX_RE = re.compile(r"^\*(\d+)$")
_QUOTED_RE = re.compile(r'^\*(\w+) "([^"]*)"$')
_UNIT_RE = re.compile(r"^\*(C_UNIT|R_UNIT|T_UNIT) (\S+) (\S+)$")


class SpefError(Exception):
    pass


def _unit(line: str, table: dict[str, float], what: str) -> float:
    match = _UNIT_RE.match(line)
    if not match or match.group(1) != f"{what[0].upper()}_UNIT" or match.group(3).upper() not in table:
        raise SpefError(f"unsupported {what} unit line: {line!r}")
    try:
        scale = float(match.group(2).replace("_", ""))
    except ValueError as exc:
        raise SpefError(f"unsupported {what} unit scale in {line!r}") from exc
    return scale * table[match.group(3).upper()]


def _unescape(name: str) -> str:
    return re.sub(r"\\(.)", r"\1", name)


def parse_spef(path: Path) -> dict:
    """Read one SPEF: header, units and a per-net table of `*D_NET` blocks.

    Each net carries `cap_total`, `cap_ground`, `cap_coupling` (fF),
    `res_total` (ohm), `res_segments`, `res_nonzero`, the header total
    `cap_header` (fF), the `*CONN` pins, and the raw `caps` and `resistors`
    with design-side node names (map resolved, escapes removed), which
    `topology()` counts.

    The file is read once, as bytes: `sha256` and `size` describe the bytes
    the table was parsed from, so a report cannot pair one file's nets with
    a replacement's digest (issue #857)."""
    path = Path(path)
    data = path.read_bytes()
    sha256 = hashlib.sha256(data).hexdigest()
    size = len(data)
    text = data.decode("utf-8", errors="replace")
    del data
    c_scale = r_scale = None
    header: dict[str, str] = {}
    name_map: dict[str, str] = {}
    nets: dict[str, dict] = {}
    section = None
    sub = None
    current = None
    current_name = None

    def resolve(token: str) -> str:
        """Design-side spelling of a net name or a node name: a `*N` index
        (alone, or as the `*N:k` / `*N:PIN` prefix of a node) is replaced
        through the name map, then escapes are removed."""
        if token.startswith("*"):
            base, sep, rest = token.partition(":")
            if base in name_map:
                token = name_map[base] + sep + rest
        return _unescape(token)

    for raw in text.splitlines():
        line = raw.split("//", 1)[0].strip()
        if not line:
            continue
        if current is not None:
            keyword = line.split()[0]
            if keyword in ("*CONN", "*CAP", "*RES"):
                sub = keyword[1:].lower()
                continue
            if line.startswith("*END"):
                if abs(current["cap_total"] - current["cap_header"]) > HEADER_MISMATCH_TOL * c_scale:
                    raise SpefError(
                        f"{path}: net {current_name}: *D_NET total "
                        f"{current['cap_header'] / c_scale:g} differs from the sum of its *CAP entries "
                        f"{current['cap_total'] / c_scale:g}"
                    )
                current, current_name, sub = None, None, None
                continue
            parts = line.split()
            if sub == "conn":
                if parts[0] not in ("*I", "*P") or len(parts) < 2:
                    raise SpefError(f"{path}: malformed *CONN entry: {raw!r}")
                current["pins"].add(resolve(parts[1]))
                continue
            if line.startswith("*"):
                raise SpefError(f"{path}: unexpected {parts[0]} inside the *D_NET block of {current_name}")
            if sub == "cap":
                if len(parts) == 3:
                    value = float(parts[2]) * c_scale
                    current["cap_total"] += value
                    current["cap_ground"] += value
                elif len(parts) == 4:
                    value = float(parts[3]) * c_scale
                    current["cap_total"] += value
                    current["cap_coupling"] += value
                else:
                    raise SpefError(f"{path}: malformed *CAP entry: {raw!r}")
                current["caps"].append(([resolve(n) for n in parts[1:-1]], value))
            elif sub == "res":
                if len(parts) != 4:
                    raise SpefError(f"{path}: malformed *RES entry: {raw!r}")
                value = float(parts[3]) * r_scale
                current["res_total"] += value
                current["res_segments"] += 1
                current["res_nonzero"] += value > 0
                current["resistors"].append((resolve(parts[1]), resolve(parts[2]), value))
            else:
                raise SpefError(f"{path}: entry outside *CONN/*CAP/*RES in the *D_NET block of {current_name}: {raw!r}")
            continue
        if section == "name_map":
            parts = line.split(None, 1)
            if len(parts) == 2 and _INDEX_RE.match(parts[0]):
                name_map[parts[0]] = _unescape(parts[1].strip())
                continue
            section = None
        keyword = line.split(None, 1)[0]
        if keyword == "*D_NET":
            if c_scale is None or r_scale is None:
                raise SpefError(f"{path}: *D_NET before *C_UNIT / *R_UNIT")
            parts = line.split()
            if len(parts) != 3:
                raise SpefError(f"{path}: *D_NET without a name and a total capacitance: {line!r}")
            current_name = resolve(parts[1])
            if current_name in nets:
                raise SpefError(f"{path}: net {current_name} declared twice")
            current = {"cap_total": 0.0, "cap_ground": 0.0, "cap_coupling": 0.0, "res_total": 0.0,
                       "res_segments": 0, "res_nonzero": 0, "cap_header": float(parts[2]) * c_scale,
                       "pins": set(), "caps": [], "resistors": []}
            nets[current_name] = current
            continue
        if keyword == "*NAME_MAP":
            section = "name_map"
            continue
        match = _UNIT_RE.match(line)
        if match:
            if match.group(1) == "C_UNIT":
                c_scale = _unit(line, CAP_TO_FF, "capacitance")
            elif match.group(1) == "R_UNIT":
                r_scale = _unit(line, RES_TO_OHM, "resistance")
            section = None
            continue
        match = _QUOTED_RE.match(line)
        if match:
            header[match.group(1)] = match.group(2)
        section = None
    if current is not None:
        raise SpefError(f"{path}: unterminated *D_NET block of {current_name}")
    if c_scale is None or r_scale is None:
        raise SpefError(f"{path}: no *C_UNIT / *R_UNIT")
    return {
        "path": path.as_posix(),
        "sha256": sha256,
        "size": size,
        "program": header.get("PROGRAM"),
        "version": header.get("VERSION"),
        "date": header.get("DATE"),
        "design": header.get("DESIGN"),
        "name_mapped": bool(name_map),
        "nets": nets,
    }


def topology(nets: dict[str, dict]) -> dict:
    """How the RC networks are built, counted over every net of one SPEF.

    Writer-neutral counts, so two extractors' networks can be described
    without assuming either one's shape. A node belongs to a net when the
    part before its `:` is the net's own name; its pins are its `*CONN`
    names. A *dangling* node is a non-pin node of the net that exactly one
    resistor and no capacitor touch, so nothing can flow through that
    resistor. A net is
    *lumped* when every one of its pins and every one of its capacitor nodes
    is joined to the others through zero-ohm resistors only, so its whole
    capacitance sits at its pins: no resistor lies between a pin and a
    capacitor."""
    out = {
        "pins": 0,
        "resistors": 0,
        "resistors_nonzero": 0,
        "resistors_zero": 0,
        "resistors_nonzero_to_dangling": 0,
        "dangling_nodes": 0,
        "cap_ground_on_pin": 0,
        "cap_ground_on_pin_fF": 0.0,
        "cap_ground_on_node": 0,
        "cap_ground_on_node_fF": 0.0,
        "cap_coupling": 0,
        "cap_coupling_fF": 0.0,
        "nets": 0,
        "nets_lumped": 0,
        "nets_with_resistance": 0,
    }

    def own(node: str, name: str) -> bool:
        return node.partition(":")[0] == name

    for name, net in nets.items():
        pins = net["pins"]
        parent: dict[str, str] = {}

        def find(node: str) -> str:
            parent.setdefault(node, node)
            while parent[node] != node:
                node = parent[node]
            return node

        degree: dict[str, int] = {}
        cap_degree: dict[str, int] = {}
        for a, b, value in net["resistors"]:
            degree[a] = degree.get(a, 0) + 1
            degree[b] = degree.get(b, 0) + 1
            out["resistors"] += 1
            out["resistors_nonzero"] += value > 0
            out["resistors_zero"] += value == 0
            if value == 0:
                parent[find(a)] = find(b)
        cap_nodes = set()
        for nodes, value in net["caps"]:
            for node in nodes:
                cap_degree[node] = cap_degree.get(node, 0) + 1
            cap_nodes.update(node for node in nodes if own(node, name))
            if len(nodes) == 1:
                if nodes[0] in pins:
                    out["cap_ground_on_pin"] += 1
                    out["cap_ground_on_pin_fF"] += value
                else:
                    out["cap_ground_on_node"] += 1
                    out["cap_ground_on_node_fF"] += value
            else:
                out["cap_coupling"] += 1
                out["cap_coupling_fF"] += value
        dangling = {node for node, count in degree.items()
                    if count == 1 and not cap_degree.get(node, 0) and node not in pins and own(node, name)}
        out["nets"] += 1
        out["pins"] += len(pins)
        out["dangling_nodes"] += len(dangling)
        out["resistors_nonzero_to_dangling"] += sum(
            1 for a, b, value in net["resistors"] if value > 0 and (a in dangling or b in dangling)
        )
        out["nets_with_resistance"] += any(value > 0 for _, _, value in net["resistors"])
        out["nets_lumped"] += len({find(node) for node in pins | cap_nodes}) <= 1
    return out


def _percentile(sorted_values: list[float], q: float) -> float | None:
    if not sorted_values:
        return None
    position = (len(sorted_values) - 1) * q
    low = math.floor(position)
    high = math.ceil(position)
    if low == high:
        return sorted_values[low]
    return sorted_values[low] + (sorted_values[high] - sorted_values[low]) * (position - low)


def _distribution(ratios: list[float]) -> dict:
    ordered = sorted(ratios)
    return {
        "count": len(ordered),
        "min": ordered[0] if ordered else None,
        "p10": _percentile(ordered, 0.10),
        "median": _percentile(ordered, 0.50),
        "p90": _percentile(ordered, 0.90),
        "max": ordered[-1] if ordered else None,
    }


def compare(a: dict, b: dict, top: int = 10, pct_floor_fF: float = 1.0) -> dict:
    """Compare parsed SPEF `b` against `a` over the nets both declare."""
    rows = {}
    for name in a["nets"].keys() & b["nets"].keys():
        na, nb = a["nets"][name], b["nets"][name]
        d_cap = nb["cap_total"] - na["cap_total"]
        d_res = nb["res_total"] - na["res_total"]
        rows[name] = {
            "cap_a_fF": na["cap_total"],
            "cap_b_fF": nb["cap_total"],
            "d_cap_fF": d_cap,
            "d_cap_pct": 100.0 * d_cap / na["cap_total"] if na["cap_total"] > EPS else None,
            "cap_ground_a_fF": na["cap_ground"],
            "cap_ground_b_fF": nb["cap_ground"],
            "cap_coupling_a_fF": na["cap_coupling"],
            "cap_coupling_b_fF": nb["cap_coupling"],
            "res_a_ohm": na["res_total"],
            "res_b_ohm": nb["res_total"],
            "d_res_ohm": d_res,
            "d_res_pct": 100.0 * d_res / na["res_total"] if na["res_total"] > EPS else None,
            "res_segments_a": na["res_segments"],
            "res_segments_b": nb["res_segments"],
            "res_nonzero_a": na["res_nonzero"],
            "res_nonzero_b": nb["res_nonzero"],
            "conn_a": len(na["pins"]),
            "conn_b": len(nb["pins"]),
        }
    common = sorted(rows)
    only_a = sorted(a["nets"].keys() - b["nets"].keys())
    only_b = sorted(b["nets"].keys() - a["nets"].keys())

    def total(key):
        return math.fsum(rows[n][key] for n in common)

    def ranked(key, members):
        return sorted(members, key=lambda n: (-abs(rows[n][key]), n))

    cap_all = ranked("d_cap_fF", common)
    res_all = ranked("d_res_ohm", common)
    cap_pct = ranked("d_cap_pct", [n for n in common if rows[n]["cap_a_fF"] >= pct_floor_fF])
    res_pct = ranked("d_res_pct", [n for n in common if rows[n]["res_a_ohm"] > EPS])

    def side_higher(key):
        return sum(1 for n in common if rows[n][key] > EPS), sum(1 for n in common if rows[n][key] < -EPS), \
            sum(1 for n in common if abs(rows[n][key]) <= EPS)

    def summarize(side: dict) -> dict:
        nets = side["nets"]
        return {
            "path": side["path"],
            "sha256": side["sha256"],
            "size": side["size"],
            "program": side["program"],
            "version": side["version"],
            "date": side["date"],
            "design": side["design"],
            "name_mapped": side["name_mapped"],
            "d_nets": len(nets),
            "cap_total_fF": math.fsum(n["cap_total"] for n in nets.values()),
            "cap_ground_fF": math.fsum(n["cap_ground"] for n in nets.values()),
            "cap_coupling_fF": math.fsum(n["cap_coupling"] for n in nets.values()),
            "res_total_ohm": math.fsum(n["res_total"] for n in nets.values()),
            "res_segments": sum(n["res_segments"] for n in nets.values()),
            "res_nonzero": sum(n["res_nonzero"] for n in nets.values()),
            "max_net_res_ohm": max((n["res_total"] for n in nets.values()), default=0.0),
            "topology": topology(nets),
        }

    cap_ratio = [rows[n]["cap_b_fF"] / rows[n]["cap_a_fF"] for n in common if rows[n]["cap_a_fF"] > EPS]
    res_ratio = [rows[n]["res_b_ohm"] / rows[n]["res_a_ohm"] for n in common if rows[n]["res_a_ohm"] > EPS]
    cap_a, cap_b = total("cap_a_fF"), total("cap_b_fF")
    res_a, res_b = total("res_a_ohm"), total("res_b_ohm")
    return {
        "a": summarize(a),
        "b": summarize(b),
        "common_nets": len(common),
        "only_a": only_a,
        "only_b": only_b,
        "totals_common": {
            "cap_a_fF": cap_a,
            "cap_b_fF": cap_b,
            "d_cap_fF": cap_b - cap_a,
            "d_cap_pct": 100.0 * (cap_b - cap_a) / cap_a if cap_a > EPS else None,
            "cap_ground_a_fF": total("cap_ground_a_fF"),
            "cap_ground_b_fF": total("cap_ground_b_fF"),
            "cap_coupling_a_fF": total("cap_coupling_a_fF"),
            "cap_coupling_b_fF": total("cap_coupling_b_fF"),
            "res_a_ohm": res_a,
            "res_b_ohm": res_b,
            "d_res_ohm": res_b - res_a,
            "d_res_pct": 100.0 * (res_b - res_a) / res_a if res_a > EPS else None,
            "res_segments_a": total("res_segments_a"),
            "res_segments_b": total("res_segments_b"),
            "res_nonzero_a": total("res_nonzero_a"),
            "res_nonzero_b": total("res_nonzero_b"),
        },
        "cap": {
            "b_higher": side_higher("d_cap_fF")[0],
            "b_lower": side_higher("d_cap_fF")[1],
            "equal": side_higher("d_cap_fF")[2],
            "ratio_b_over_a": _distribution(cap_ratio),
            "max_abs_diff_fF": abs(rows[cap_all[0]]["d_cap_fF"]) if cap_all else 0.0,
        },
        "res": {
            "b_higher": side_higher("d_res_ohm")[0],
            "b_lower": side_higher("d_res_ohm")[1],
            "equal": side_higher("d_res_ohm")[2],
            "ratio_b_over_a": _distribution(res_ratio),
            "max_abs_diff_ohm": abs(rows[res_all[0]]["d_res_ohm"]) if res_all else 0.0,
        },
        "top_cap_abs": cap_all[:top],
        "top_res_abs": res_all[:top],
        "top_cap_pct": cap_pct[:top],
        "top_res_pct": res_pct[:top],
        "pct_floor_fF": pct_floor_fF,
        "nets": rows,
    }


def _fmt(value, digits=6):
    return "n/a" if value is None else f"{value:.{digits}f}"


def _table(title: str, rows: dict, names: list[str], kind: str) -> str:
    out = [title, ""]
    if kind == "cap":
        out.append("| net | A total C (fF) | B total C (fF) | B - A (fF) | B - A (%) | A ground / coupling (fF) | B ground / coupling (fF) |")
        for name in names:
            r = rows[name]
            out.append(
                f"| `{name}` | {_fmt(r['cap_a_fF'])} | {_fmt(r['cap_b_fF'])} | {_fmt(r['d_cap_fF'])} | {_fmt(r['d_cap_pct'], 2)} | "
                f"{_fmt(r['cap_ground_a_fF'])} / {_fmt(r['cap_coupling_a_fF'])} | {_fmt(r['cap_ground_b_fF'])} / {_fmt(r['cap_coupling_b_fF'])} |"
            )
    else:
        out.append("| net | A total R (ohm) | B total R (ohm) | B - A (ohm) | B - A (%) | A segments (non-zero) | B segments (non-zero) |")
        for name in names:
            r = rows[name]
            out.append(
                f"| `{name}` | {_fmt(r['res_a_ohm'], 3)} | {_fmt(r['res_b_ohm'], 3)} | {_fmt(r['d_res_ohm'], 3)} | {_fmt(r['d_res_pct'], 2)} | "
                f"{r['res_segments_a']} ({r['res_nonzero_a']}) | {r['res_segments_b']} ({r['res_nonzero_b']}) |"
            )
    out.append("")
    return "\n".join(out)


def render_text(result: dict) -> str:
    a, b, t = result["a"], result["b"], result["totals_common"]
    out = [
        "A: {path}  sha256:{sha256}  {size} B  {program} {version}  {d_nets} nets".format(**a),
        "B: {path}  sha256:{sha256}  {size} B  {program} {version}  {d_nets} nets".format(**b),
        "",
        f"nets: {result['common_nets']} common, {len(result['only_a'])} only in A, {len(result['only_b'])} only in B",
        f"only in A: {', '.join(result['only_a']) or '-'}",
        f"only in B: {', '.join(result['only_b']) or '-'}",
        "",
        "totals over the common nets (B - A):",
        f"  total capacitance   A {t['cap_a_fF']:.6f} fF   B {t['cap_b_fF']:.6f} fF   {t['d_cap_fF']:+.6f} fF ({_fmt(t['d_cap_pct'], 2)} %)",
        f"    grounded          A {t['cap_ground_a_fF']:.6f} fF   B {t['cap_ground_b_fF']:.6f} fF",
        f"    coupling          A {t['cap_coupling_a_fF']:.6f} fF   B {t['cap_coupling_b_fF']:.6f} fF",
        f"  total resistance    A {t['res_a_ohm']:.3f} ohm   B {t['res_b_ohm']:.3f} ohm   {t['d_res_ohm']:+.3f} ohm ({_fmt(t['d_res_pct'], 2)} %)",
        f"    segments          A {t['res_segments_a']} ({t['res_nonzero_a']} non-zero)   B {t['res_segments_b']} ({t['res_nonzero_b']} non-zero)",
        "",
        "network shape (A / B):",
        *[f"  {label:<62} {a['topology'][key]} / {b['topology'][key]}" for key, label in (
            ("nets", "nets"),
            ("pins", "pins (*CONN)"),
            ("resistors", "resistors"),
            ("resistors_nonzero", "  non-zero"),
            ("resistors_zero", "  zero-ohm"),
            ("resistors_nonzero_to_dangling", "non-zero resistors touching a dangling node"),
            ("dangling_nodes", "dangling nodes"),
            ("cap_ground_on_pin", "grounded capacitors on a pin"),
            ("cap_ground_on_node", "grounded capacitors on another node of the net"),
            ("cap_coupling", "coupling capacitors"),
            ("nets_with_resistance", "nets with a non-zero resistor"),
            ("nets_lumped", "nets lumped (no resistor between a pin and a capacitor)"),
        )],
        "",
        f"per-net capacitance: B higher on {result['cap']['b_higher']}, lower on {result['cap']['b_lower']}, equal on {result['cap']['equal']}; "
        f"largest |B - A| {result['cap']['max_abs_diff_fF']:.6f} fF",
        "  B/A ratio: " + ", ".join(f"{k} {_fmt(v, 4)}" for k, v in result["cap"]["ratio_b_over_a"].items()),
        f"per-net resistance:  B higher on {result['res']['b_higher']}, lower on {result['res']['b_lower']}, equal on {result['res']['equal']}; "
        f"largest |B - A| {result['res']['max_abs_diff_ohm']:.3f} ohm",
        "  B/A ratio: " + ", ".join(f"{k} {_fmt(v, 4)}" for k, v in result["res"]["ratio_b_over_a"].items()),
        "",
    ]
    rows = result["nets"]
    out.append(_table(f"largest capacitance differences, by |B - A| (top {len(result['top_cap_abs'])})", rows, result["top_cap_abs"], "cap"))
    out.append(_table(f"largest capacitance differences, by |B - A| in percent, nets with A >= {result['pct_floor_fF']} fF (top {len(result['top_cap_pct'])})",
                      rows, result["top_cap_pct"], "cap"))
    out.append(_table(f"largest resistance differences, by |B - A| (top {len(result['top_res_abs'])})", rows, result["top_res_abs"], "res"))
    out.append(_table(f"largest resistance differences, by |B - A| in percent, nets with A > 0 ohm (top {len(result['top_res_pct'])})",
                      rows, result["top_res_pct"], "res"))
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("a", type=Path, help="the reference SPEF (A)")
    parser.add_argument("b", type=Path, help="the SPEF compared against it (B)")
    parser.add_argument("--top", type=int, default=10, help="nets per largest-difference list (default 10)")
    parser.add_argument("--pct-floor-ff", type=float, default=1.0,
                        help="nets below this A capacitance are left out of the percent list (default 1.0)")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        result = compare(parse_spef(args.a), parse_spef(args.b), top=args.top, pct_floor_fF=args.pct_floor_ff)
    except (SpefError, OSError) as exc:
        print(f"FATAL: {exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        json.dump(result, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
