#!/usr/bin/env python3
"""Write one `klt sta` request per route (issue #927).

Each request is the DR-0021 SPEF request of record 20261221-170000-977d117
with only `def` and `spef` changed: the route's own DEF and SPEF, copied into
the artifact-staging directory. Run from the repository root.
"""

import json
import shutil
import sys
from pathlib import Path

RECORD = "20261229-195724-aaee0aa"
ART = Path("verification/records/sta-corner-sweep/artifacts") / RECORD
BASE = Path("verification/records/sta-corner-sweep/artifacts/20261221-170000-977d117/sta-dr0021-spef-request.json")
STAGE = Path(".artifact-staging") / RECORD
ROUTES = ("control", "t1-ss-p40", "t2-ss-p20", "t3-tt-p2", "t4-ss-p20-fanout8", "t5-ss-p20-util55")

for name in (sys.argv[1:] or ROUTES):
    build = ART / name / ".klt" / "place-and-route"
    out = STAGE / name
    out.mkdir(parents=True, exist_ok=True)
    for src in ("modexp.def", "modexp.gds", "modexp.v", "modexp_route.spef"):
        shutil.copyfile(build / src, out / src)
    base = json.loads(BASE.read_text())
    up = "../../../../../../"
    base["def"] = f"{up}{out.as_posix()}/modexp.def"
    base["spef"] = f"{up}{out.as_posix()}/modexp_route.spef"
    (ART / name / "sta-request.json").write_text(json.dumps(base, indent=2) + "\n")
    rcx = dict(base)
    rcx["spef"] = {c: f"{up}{out.as_posix()}/modexp_openrcx_{c}.spef" for c in ("min", "nom", "max")}
    (ART / name / "sta-openrcx-request.json").write_text(json.dumps(rcx, indent=2) + "\n")
