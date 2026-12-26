"""Convert the flat modexp Icarus dump (fst2vcd, 1 ps) to klt sta pin activity."""

import re
from collections import defaultdict


def instance_pins(layout):
    """Enumerate connected pins from the routed DEF, excluding top-level ports."""
    nets = re.search(
        r"^NETS\s+(\d+)\s*;(.*?)^END NETS", layout, re.MULTILINE | re.DOTALL
    )
    if not nets:
        raise ValueError("missing DEF NETS section")
    *rows, tail = nets[2].split(";")
    if tail.strip() or len(rows) != int(nets[1]):
        raise ValueError("incomplete DEF NETS section")
    signals, clocks = set(), set()
    for row in rows:
        connections, _, use = row.partition("+ USE ")
        kind = use.split()[0] if use else ""
        if kind not in ("SIGNAL", "CLOCK"):
            raise ValueError(f"unexpected net type in {row[:80]}")
        pins = signals if kind == "SIGNAL" else clocks
        pairs = re.findall(r"\(\s*(\S+)\s+(\S+)\s*\)", connections)
        if not pairs or len(pairs) != connections.count("("):
            raise ValueError(f"unsupported DEF pin list in {connections[:80]}")
        for instance, pin in pairs:
            if instance != "PIN":
                pins.add(f"{instance}/{pin}")
    if not signals or signals & clocks:
        raise ValueError("missing or ambiguous DEF signal pins")
    return signals, clocks


def _codes(vcd, names):
    """Match by full scope. Several pins can share one VCD identifier."""
    scope = []
    codes = {}
    timescale = None
    for line in vcd:
        words = line.split()
        if not words:
            continue
        if words[0] == "$timescale":
            timescale = words[1] if len(words) > 1 else next(vcd).strip()
        elif words[0] == "$scope":
            scope.append(words[2])
        elif words[0] == "$upscope":
            scope.pop()
        elif words[0] == "$var" and scope[:1] == ["modexp"]:
            name = "/".join(scope[1:] + [words[4]])
            if name in names:
                if words[2] != "1" or name in codes:
                    raise ValueError(f"expected one scalar for {name}")
                codes[name] = words[3]
        elif words[0] == "$enddefinitions":
            break
    if timescale != "1ps":
        raise ValueError("expected a 1ps trace")
    missing = names - codes.keys()
    if missing:
        raise ValueError(f"{len(missing)} missing VCD pins including {min(missing)}")
    return codes


def measure(vcd, names, start, stop):
    """Return (transitions, high ps) per pin in [start, stop), including quiet pins."""
    if not 0 < start < stop:
        raise ValueError("need a pre-window sample and a nonempty window")
    codes = _codes(vcd, names)
    values = dict.fromkeys(codes.values())
    last = dict.fromkeys(values, start)
    toggles = dict.fromkeys(values, 0)
    high = dict.fromkeys(values, 0)
    now = 0
    for line in vcd:
        if line.startswith("#"):
            time = int(line[1:])
            if time < now:
                raise ValueError("VCD timestamps out of order")
            now = time
            if now >= stop:
                break
        elif line[0] in "01xzXZ":
            code = line[1:].strip()
            if code not in values:
                continue
            old, new = values[code], line[0]
            if now >= start:
                if old not in ("0", "1") or new not in ("0", "1"):
                    raise ValueError(f"unknown value at {now} ps on VCD code {code}")
                if old == "1":
                    high[code] += now - last[code]
                last[code] = now
                toggles[code] += old != new
            values[code] = new
    if now < stop:
        raise ValueError(f"trace ends before {stop} ps")
    for code, value in values.items():
        if value not in ("0", "1"):
            raise ValueError(f"missing or unknown value on VCD code {code}")
        if value == "1":
            high[code] += stop - last[code]
    return {name: (toggles[code], high[code]) for name, code in codes.items()}


def pin_overrides(counts, duration_ps, period_ps):
    """Group pins with identical activity and duty without averaging different nets."""
    groups = defaultdict(list)
    for name in sorted(counts):
        groups[counts[name]].append(name)
    return [
        {
            "pins": pins,
            "activity": edges * period_ps / duration_ps,
            "duty": high / duration_ps,
        }
        for (edges, high), pins in groups.items()
    ]
