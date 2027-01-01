#!/usr/bin/env python3
"""Self-test for `flow/extract-openrcx.sh` and the `--print-image-reference`
query of `scripts/openroad-docker.sh` (issue #837).

`openrcx-extract.json` is the provenance record of an OpenRCX cross-check:
its `openroad.image` and `openroad.digest` say which container ran. It used
to read the wrapper's two default assignments out of the wrapper's *source*,
so an extraction run with `OPENROAD_DOCKER_IMAGE` or `OPENROAD_DOCKER_DIGEST`
set recorded the default image while Docker was given another. The wrapper
now resolves one reference, passes it to Docker and prints it for a caller
that asks (`--print-image-reference`, alone); the extractor records what the
wrapper printed.

This suite drives the real extractor and the real wrapper in a scratch
checkout -- one synthetic design, a synthetic PDK tree at the pin the scratch
`setup-env.sh` declares -- against a stub `docker` that logs every argv it is
given and writes a synthetic SPEF where the generated script says, and a stub
`klt` that answers `pdk find`. No real Docker, PDK or OpenROAD is invoked.
It also covers the wrapper's PDK revision check with the default pin file,
by how the wrapper is started (issue #1937).
The reference with no override is read from the wrapper itself, so a re-pin
does not touch this file; the override values are hand-written.

Cases:

 1. five environments -- neither override set, both set empty, the image
    overridden, the digest overridden, both overridden -- each run the
    extractor: exit 0; the summary's `openroad.image@digest` is the
    hand-written reference for that environment and is the reference in
    every `docker run` argv (the version call and one per corner); the
    query alone prints the same and calls no Docker; the schema, summary
    keys, version, hashes and per-corner results are otherwise as before,
    and each summary rule path is the one that corner's generated script
    reads;
 2. the version call's `docker run` argv, taken from the first extraction
    and pinned whole (platform, both mounts, working directory, forwarded
    env allowlist, reference, script, arguments), and one `docker info` before
    each of that extraction's `docker run` calls;
 3. the query alone, from a directory of its own, against tripwire `docker`
    and `klt` executables that are never called (this is also case 1's query
    with neither override set);
 4. the query and the version call through the `openroad` symlink
    `scripts/setup-env.sh` installs, with an override; the version call
    prints no notice that the PDK revision check was skipped;
 5. `--print-image-reference` with another argument is forwarded to OpenROAD
    unchanged;
 6. a wrapper whose query answers with no `@`, with no image before it, no
    digest after it, a second `@`, a space or a banner line ahead of the
    reference -> exit 1 with `FATAL:` naming the reply, and the files of
    case 1's extraction with neither override set unchanged byte for byte;
 7. a SPEF with CRLF and lone-CR line ends and invalid UTF-8 keeps the digest
    and size of its raw bytes, while the net count and the replacement-decoded
    version are read as from translated lines; the same extraction runs with
    `OPENROAD_DOCKER_MOUNT` set, which is the mount and working directory of
    both its `docker run` calls, the version call and the corner;
 9. an <out-dir> that is a symlink in the repository to a directory outside
    it -> exit 2 with `FATAL:` naming the resolved directory, no `docker`
    call and nothing written there;
11. repeated, reordered `--corner` flags run each corner once, in
    first-occurrence order, which the `corners:` line, the `docker run`
    calls and the summary all follow;
12. a missing rule file for the last selected corner -> exit 1 with `FATAL:`
    naming it, no corner run, and case 11's artifacts unchanged;
13. a PDK tree at another revision than the pin, with `OPENROAD_PIN_FILE`
    unset: the wrapper run directly, through the setup symlink, through that
    symlink with a `readlink` that takes no options, and by a relative path
    to an absolute link to that symlink -> each exit 1 with the mismatch
    against the scratch `setup-env.sh` pin and no `docker run`; a copy of
    the wrapper with no `setup-env.sh` beside it -> the notice, then Docker.

Usage: python3 verification/test_extract_openrcx.py
Exit codes: 0 all cases behave as specified, 1 at least one did not.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from _check import check, failures, read_stub_calls
from _exec_stub import write_executable
from _repo_utils import sha256_of

REPO_ROOT = Path(__file__).resolve().parents[1]
# Relative to the checkout: each is copied to the same path in the scratch one.
WRAPPER = Path("scripts/openroad-docker.sh")
EXTRACTOR = Path("flow/extract-openrcx.sh")
INPUTS = (
    WRAPPER,
    EXTRACTOR,
    Path("scripts/design-env.sh"),
    Path("flow/extract-openrcx.tcl"),
    Path("verification/_repo_utils.py"),
)
SUMMARY_NAME = "openrcx-extract.json"

VERSION = "STUB-26Q3-1260-g06a5a02279"
PIN_REV = "0123456789abcdef"
IMAGE_OVERRIDE = "openroad/orfs:stub-tag"
DIGEST_OVERRIDE = "sha256:" + "ab" * 32
CORNERS = ("min", "nom", "max")
RCX = {"nets": 12, "rsegs": 34, "caps": 56, "ccs": 78}
KLT_FIND = ["pdk", "find", "--pdk", "sky130A", "--format", "json"]
OPENROAD_SCRIPT = 'source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 && exec openroad "$@"'
INHERITED = ("PDK_ROOT", "PDK", "DESIGN", "REPO_ROOT", "KLT")

# Every argv is logged before anything is answered, so a refused call is
# still visible to the suite. `docker run ... REF bash -lc SCRIPT bash ARGS`
# is the one shape the wrapper issues; ARGS are OpenROAD's own arguments.
STUB_DOCKER = r'''#!/usr/bin/env python3
import json, os, re, shutil, sys
from pathlib import Path

argv = sys.argv[1:]
with open(os.environ["STUB_DOCKER_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\n")

if argv == ["info"]:
    sys.exit(0)
if argv[:1] != ["run"] or "bash" not in argv[1:]:
    sys.exit(f"stub docker: unexpected argv {argv}")
i = argv.index("bash")
if argv[i + 1] != "-lc" or argv[i + 3] != "bash":
    sys.exit(f"stub docker: unexpected command {argv[i:]}")
args = argv[i + 4:]
if args == ["-version"]:
    print("OpenROAD-Stub banner: this line is not the version")
    print("STUB-26Q3-1260-g06a5a02279")
    sys.exit(0)
if len(args) == 3 and args[:2] == ["-no_init", "-exit"]:
    script = Path(args[2]).read_text(encoding="utf-8")
    spef = re.search(r'^set spef "(.*)"$', script, re.M)
    if not spef:
        sys.exit(f"stub docker: no `set spef` in {args[2]}")
    shutil.copyfile(os.environ["STUB_SPEF"], re.sub(r"\\(.)", r"\1", spef.group(1)))
    print("Extract 12 nets, 34 rsegs, 56 caps, 78 ccs")
    sys.exit(0)
sys.exit(f"stub docker: unexpected openroad argv {args}")
'''

STUB_KLT = r'''#!/usr/bin/env python3
import json, os, sys

argv = sys.argv[1:]
with open(os.environ["STUB_KLT_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(argv) + "\n")
if argv == ["pdk", "find", "--pdk", "sky130A", "--format", "json"]:
    print(json.dumps({"root": os.environ["STUB_PDK_ROOT"]}))
    sys.exit(0)
sys.exit(f"stub klt: unexpected argv {argv}")
'''

TRIPWIRE = r'''#!/usr/bin/env python3
import os, sys

with open(os.environ["STUB_TRIPWIRE_LOG"], "a", encoding="utf-8") as log:
    log.write(sys.argv[0] + " " + " ".join(sys.argv[1:]) + "\n")
sys.exit("tripwire: this executable must not be called")
'''

# A `readlink` that takes one operand and no options, as on a macOS release
# without `readlink -f`: the wrapper must follow its links without one.
STUB_READLINK = r'''#!/usr/bin/env python3
import os, sys

argv = sys.argv[1:]
if len(argv) != 1 or argv[0].startswith("-"):
    sys.exit(f"stub readlink: illegal option or operand count {argv}")
print(os.readlink(argv[0]))
'''

# Answers the standalone query with whatever $STUB_IMAGE_REF holds, so the
# extractor's handling of a malformed reference can be driven; every other
# call goes to the real wrapper, moved aside in the same directory.
STUB_WRAPPER = r'''#!/usr/bin/env bash
if [ "$#" -eq 1 ] && [ "$1" = "--print-image-reference" ]; then
  printf '%s\n' "${STUB_IMAGE_REF}"
  exit 0
fi
exec "$(dirname "${BASH_SOURCE[0]}")/openroad-docker-real.sh" "$@"
'''

SPEF = """*SPEF "IEEE 1481-1999"
*DESIGN "widget"
*DATE "Thu Jan 01 00:00:00 1970"
*VENDOR "stub"
*PROGRAM "OpenROAD"
*VERSION "STUB-26Q3-1260-g06a5a02279"
*DIVIDER /
*DELIMITER :
*T_UNIT 1 PS
*C_UNIT 1 PF
*R_UNIT 1 KOHM

*D_NET a 2.0
*CONN
*I u1:A B
*CAP
1 a:1 2.0
*RES
1 a:1 u1:A 1.0
*END

*D_NET b 3.0
*CONN
*I u1:Y B
*I u2:A B
*CAP
1 b:1 3.0
*RES
1 b:1 u1:Y 1.0
2 b:1 u2:A 1.0
*END
"""

EXPECTED_SUMMARY_KEYS = ["schema", "design", "def", "openroad", "pdk", "lef", "rules_family", "corners"]
EXPECTED_OPENROAD_KEYS = ["wrapper", "image", "digest", "version"]


def build_scratch(root: Path) -> tuple[Path, Path]:
    """A scratch checkout of the files the extractor reads, a synthetic
    design, and a PDK tree at the pin its setup-env.sh declares. Returns
    (<repo>, <pdk root>)."""
    repo, pdk = root / "repo", root / "pdk"
    for directory in ("scripts", "flow", "rtl", "layout", "verification", "venv/bin"):
        (repo / directory).mkdir(parents=True)
    for relative in INPUTS:
        shutil.copy(REPO_ROOT / relative, repo / relative)
    (repo / "scripts" / "setup-env.sh").write_text(f'CIEL_SKY130_VERSION="{PIN_REV}"\n', encoding="utf-8")
    (repo / "rtl" / "widget.v").write_text("module widget(); endmodule\n", encoding="utf-8")
    (repo / "layout" / "widget.def").write_text("DEF-STUB\n", encoding="utf-8")
    os.symlink("../../scripts/openroad-docker.sh", repo / "venv" / "bin" / "openroad")

    sky130 = pdk / "sky130A"
    rules = sky130 / "libs.tech" / "librelane"
    libs = sky130 / "libs.ref" / "sky130_fd_sc_hd"
    rules.mkdir(parents=True)
    (libs / "techlef").mkdir(parents=True)
    (libs / "lef").mkdir(parents=True)
    (sky130 / "SOURCES").write_text(f"open_pdks {PIN_REV}\n", encoding="utf-8")
    for corner in CORNERS:
        (rules / f"rules.openrcx.sky130A.{corner}.calibre").write_text(f"# {corner}\n", encoding="utf-8")
    (libs / "techlef" / "sky130_fd_sc_hd__nom.tlef").write_text("# TEF\n", encoding="utf-8")
    (libs / "lef" / "sky130_fd_sc_hd.lef").write_text("# LEF\n", encoding="utf-8")
    return repo, pdk


def tripped(path: Path) -> list[str]:
    """The tripwire log is plain text: one `executable argv...` line per call."""
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def load_summary(out_dir: Path) -> dict:
    """The extraction summary in <out-dir>; an empty mapping if there is none."""
    path = out_dir / SUMMARY_NAME
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def snapshot(out_dir: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in out_dir.iterdir()}


def docker_runs(entries: list[list[str]]) -> list[tuple[str, list[str]]]:
    """(<reference>, <OpenROAD arguments>) for each `docker run` logged."""
    found = []
    for argv in entries:
        if argv[0] != "run":
            continue
        i = argv.index("bash")
        found.append((argv[i - 1], argv[i + 4:]))
    return found


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        repo, pdk = build_scratch(root)
        stubs, tripwire = root / "stubs", root / "tripwire"
        for name, text in (("docker", STUB_DOCKER), ("klt", STUB_KLT)):
            write_executable(stubs / name, text)
        for name in ("docker", "klt"):
            write_executable(tripwire / name, TRIPWIRE)
        spef = root / "stub.spef"
        spef.write_text(SPEF, encoding="utf-8")
        docker_log, klt_log, tripwire_log = (root / name for name in ("docker.log", "klt.log", "tripwire.log"))
        wrapper = repo / WRAPPER
        extractor = repo / EXTRACTOR
        symlink = repo / "venv" / "bin" / "openroad"

        # The fixture's inputs are the same in every environment; their digests
        # are taken here, before any extraction could change one, with hashlib
        # rather than the helper the extractor uses, so a wrong helper shows.
        sky130 = pdk / "sky130A"
        def_sha256 = hashlib.sha256((repo / "layout" / "widget.def").read_bytes()).hexdigest()
        lef_sha256 = [hashlib.sha256((sky130 / "libs.ref" / "sky130_fd_sc_hd" / part).read_bytes()).hexdigest()
                      for part in ("techlef/sky130_fd_sc_hd__nom.tlef", "lef/sky130_fd_sc_hd.lef")]
        rules_sha256 = {c: hashlib.sha256((sky130 / "libs.tech" / "librelane" / f"rules.openrcx.sky130A.{c}.calibre").read_bytes()).hexdigest()
                        for c in CORNERS}

        def env(path: list[Path], **overrides: str) -> dict[str, str]:
            base = {k: v for k, v in os.environ.items()
                    if not k.startswith("OPENROAD_") and k not in INHERITED}
            base["PATH"] = os.pathsep.join(map(str, path)) + os.pathsep + base.get("PATH", os.defpath)
            base.update(STUB_DOCKER_LOG=str(docker_log), STUB_KLT_LOG=str(klt_log),
                        STUB_TRIPWIRE_LOG=str(tripwire_log), STUB_SPEF=str(spef), STUB_PDK_ROOT=str(pdk),
                        REPO_ROOT=str(repo), PDK_ROOT=str(pdk))
            base.update(overrides)
            return base

        def run(command: list[str], environment: dict[str, str], cwd: str = "/") -> tuple[int, str, str]:
            for path in (docker_log, klt_log, tripwire_log):
                path.unlink(missing_ok=True)
            done = subprocess.run(command, env=environment, cwd=cwd, capture_output=True, text=True, check=False)
            return done.returncode, done.stdout, done.stderr

        # 3. The query alone, with nothing but tripwires to call.
        rc, out, err = run([str(wrapper), "--print-image-reference"], env([tripwire]))
        default_ref = out[:-1] if out.endswith("\n") else out
        check("query: exit 0, the reference is the whole of stdout, nothing on stderr",
              rc == 0 and out.endswith("\n") and "\n" not in default_ref and not err,
              f"rc={rc} stdout={out!r} stderr={err!r}")
        trips = tripped(tripwire_log)
        check("query: neither tripwire docker nor tripwire klt was called", not trips, str(trips))
        default_image, at, default_digest = default_ref.rpartition("@")
        check("query: the default reference is <image>@<digest>", bool(default_image and at and default_digest),
              repr(default_ref))

        # 1. One extraction per environment.
        cases = [
            ("neither override set", {}, default_image, default_digest),
            ("both overrides empty", {"OPENROAD_DOCKER_IMAGE": "", "OPENROAD_DOCKER_DIGEST": ""},
             default_image, default_digest),
            ("image overridden", {"OPENROAD_DOCKER_IMAGE": IMAGE_OVERRIDE}, IMAGE_OVERRIDE, default_digest),
            ("digest overridden", {"OPENROAD_DOCKER_DIGEST": DIGEST_OVERRIDE}, default_image, DIGEST_OVERRIDE),
            ("both overridden", {"OPENROAD_DOCKER_IMAGE": IMAGE_OVERRIDE, "OPENROAD_DOCKER_DIGEST": DIGEST_OVERRIDE},
             IMAGE_OVERRIDE, DIGEST_OVERRIDE),
        ]
        for index, (label, overrides, image, digest) in enumerate(cases):
            ref = f"{image}@{digest}"
            out_dir = repo / "out" / str(index)
            rc, _, err = run([str(extractor), str(out_dir)], env([stubs], **overrides), cwd=str(repo))
            check(f"{label}: extractor exit 0", rc == 0, f"rc={rc} {err[-400:]}")

            summary = load_summary(out_dir)
            check(f"{label}: summary openroad.image@digest is {ref}",
                  [summary.get("openroad", {}).get(k) for k in ("image", "digest")] == [image, digest],
                  json.dumps(summary.get("openroad")))

            transcript = read_stub_calls(docker_log, missing_ok=True)
            calls = docker_runs(transcript)
            wanted = [["-version"]] + [["-no_init", "-exit", str(out_dir / f"widget_openrcx_{c}.tcl")]
                                       for c in CORNERS]
            check(f"{label}: every docker run named {ref} -- the version call and one per corner",
                  calls == [(ref, args) for args in wanted], json.dumps(calls))
            klt_calls = read_stub_calls(klt_log, missing_ok=True)
            check(f"{label}: the stub klt was asked only for pdk find",
                  all(argv == KLT_FIND for argv in klt_calls), json.dumps(klt_calls))

            corners = summary.get("corners", {})
            check(f"{label}: schema, keys, version, hashes, output paths and per-corner results are as before",
                  list(summary) == EXPECTED_SUMMARY_KEYS
                  and list(summary.get("openroad", {})) == EXPECTED_OPENROAD_KEYS
                  and summary.get("schema") == "flow.openrcx-extract/1"
                  and summary.get("design") == "widget"
                  and summary["openroad"].get("wrapper") == "scripts/openroad-docker.sh"
                  and summary["openroad"].get("version") == VERSION
                  and summary.get("def") == {"path": "layout/widget.def", "sha256": def_sha256}
                  and summary.get("rules_family") == "calibre"
                  and [entry["sha256"] for entry in summary.get("lef", [])] == lef_sha256
                  and list(corners) == list(CORNERS)
                  and all(
                      corners[c]["rules"]["sha256"] == rules_sha256[c]
                      and corners[c]["spef"]["sha256"] == sha256_of(out_dir / f"widget_openrcx_{c}.spef", prefix=False)
                      and corners[c]["spef"]["size"] == (out_dir / f"widget_openrcx_{c}.spef").stat().st_size
                      and corners[c]["spef"]["d_nets"] == 2
                      and corners[c]["spef"]["version"] == VERSION
                      and corners[c]["rcx"] == RCX
                      and [corners[c]["spef"]["path"], corners[c]["tcl"], corners[c]["log"]]
                      == [(out_dir / f"widget_openrcx_{c}.{kind}").relative_to(repo).as_posix()
                          for kind in ("spef", "tcl", "log")]
                      and all((repo / path).is_file()
                              for path in (corners[c]["spef"]["path"], corners[c]["tcl"], corners[c]["log"]))
                      for c in CORNERS),
                  json.dumps(summary)[:600])

            named = [corners.get(c, {}).get("rules", {}).get("path") for c in CORNERS]
            read = []
            for c in CORNERS:
                tcl = out_dir / f"widget_openrcx_{c}.tcl"
                text = tcl.read_text(encoding="utf-8") if tcl.exists() else ""
                read += re.findall(r'^set rules "(.*)"$', text, re.M)
            check(f"{label}: each summary rules path is the one its generated Tcl reads",
                  named == read, f"summary={named} tcl={read}")

            # The query with neither override set is case 3, above.
            if overrides:
                rc, out, err = run([str(wrapper), "--print-image-reference"], env([tripwire], **overrides))
                trips = tripped(tripwire_log)
                check(f"{label}: query alone prints {ref} and calls no Docker",
                      rc == 0 and out == ref + "\n" and not err and not trips,
                      f"rc={rc} stdout={out!r} stderr={err!r} tripwire={trips}")

            if index == 0:
                # 2. The version call's whole docker argv.
                first = [argv for argv in transcript if argv[0] == "run"][:1]
                check("version call: the whole docker run argv is as pinned",
                      first == [[
                          "run", "--rm", "--platform", "linux/amd64",
                          "-v", f"{repo}:{repo}", "-v", f"{pdk}:{pdk}",
                          "-w", str(repo),
                          "-e", "PLATFORM_DIR", "-e", "PDK_ROOT",
                          default_ref,
                          "bash", "-lc", OPENROAD_SCRIPT, "bash", "-version",
                      ]], json.dumps(first))
                check("docker info was asked once before each docker run",
                      transcript[0::2] == [["info"]] * len(wanted)
                      and [argv[0] for argv in transcript[1::2]] == ["run"] * len(wanted),
                      json.dumps([argv[:1] for argv in transcript]))

        # 4. Through the symlink scripts/setup-env.sh installs.
        environment = env([stubs, symlink.parent])
        check("symlink: openroad on $PATH is the setup symlink",
              shutil.which("openroad", path=environment["PATH"]) == str(symlink),
              str(shutil.which("openroad", path=environment["PATH"])))
        rc, out, err = run(["openroad", "--print-image-reference"],
                           env([tripwire, symlink.parent], OPENROAD_DOCKER_IMAGE=IMAGE_OVERRIDE))
        trips = tripped(tripwire_log)
        check("symlink: query prints the overridden reference and calls no Docker",
              rc == 0 and out == f"{IMAGE_OVERRIDE}@{default_digest}\n" and not trips,
              f"rc={rc} stdout={out!r} tripwire={trips}")
        rc, out, err = run(["openroad", "-version"], environment)
        transcript = read_stub_calls(docker_log, missing_ok=True)
        lines = out.splitlines()
        check("symlink: the version call reaches Docker with the default reference, the PDK check not skipped",
              rc == 0 and bool(lines) and lines[-1] == VERSION
              and docker_runs(transcript) == [(default_ref, ["-version"])]
              and "NOTICE" not in err,
              f"{json.dumps(transcript)} stderr={err[-300:]}")

        # 5. The query is recognised alone only.
        rc, out, err = run([str(wrapper), "--print-image-reference", "-version"], env([stubs]))
        check("narrow: with another argument --print-image-reference is forwarded to OpenROAD",
              docker_runs(read_stub_calls(docker_log, missing_ok=True))
              == [(default_ref, ["--print-image-reference", "-version"])]
              and default_ref not in out and "stub docker: unexpected openroad argv" in err,
              f"rc={rc} stdout={out!r} stderr={err!r}")

        # 9. Containment is checked on the resolved path.
        outside = root / "outside"
        outside.mkdir()
        os.symlink(outside, repo / "escape")
        rc, _, err = run([str(extractor), str(repo / "escape")], env([stubs]), cwd=str(repo))
        check("out-of-repo symlink: exit 2 with FATAL, no docker call, nothing written",
              rc == 2
              and err == f"FATAL: <out-dir> must be under the repository root {repo}: {outside}\n"
              and not read_stub_calls(docker_log, missing_ok=True) and not list(outside.iterdir()),
              f"rc={rc} stderr={err[-300:]}")

        # 10. A pin file with more matching lines than a pipe buffer holds: the
        # first one is read, and the revision check still runs (issue #1298).
        many_pins = root / "many-pins.sh"
        many_pins.write_text(f'CIEL_SKY130_VERSION="{PIN_REV}"\n' * 100_001, encoding="utf-8")
        for label, first, expected_rc in (("matching", PIN_REV, 0), ("mismatched", "0" * len(PIN_REV), 1)):
            # Both revisions are the same width: only the first line changes.
            with many_pins.open("r+", encoding="utf-8") as pins:
                pins.write(f'CIEL_SKY130_VERSION="{first}"\n')
            rc, _, err = run([str(wrapper), "-version"],
                             env([stubs], OPENROAD_PIN_FILE=str(many_pins)), cwd=str(repo))
            refs = [ref for ref, _ in docker_runs(read_stub_calls(docker_log, missing_ok=True))]
            check(f"long pin file, {label} first pin: exit {expected_rc}, Docker run only on a match",
                  rc == expected_rc and refs == ([] if expected_rc else [default_ref])
                  and ("PDK revision mismatch" in err) == bool(expected_rc),
                  f"rc={rc} refs={refs} stderr={err[-300:]}")

        # 13. The default pin file is the one beside the wrapper's own file,
        # however the wrapper was started (issue #1937). The PDK tree here is
        # at another revision than the scratch setup-env.sh pin. Run before
        # case 6, which replaces the wrapper.
        off_pin = root / "pdk-off-pin"
        (off_pin / "sky130A").mkdir(parents=True)
        (off_pin / "sky130A" / "SOURCES").write_text(f"open_pdks {'0' * len(PIN_REV)}\n", encoding="utf-8")
        off_pin_env = {"PDK_ROOT": str(off_pin), "STUB_PDK_ROOT": str(off_pin)}
        plain_readlink = root / "plain-readlink"
        write_executable(plain_readlink / "readlink", STUB_READLINK)
        # An absolute link to the setup symlink, whose own target is relative.
        (root / "hop").mkdir()
        os.symlink(symlink, root / "hop" / "openroad")
        for label, command, path, cwd in (
                ("run directly", [str(wrapper), "-version"], [stubs], "/"),
                ("through the setup symlink", ["openroad", "-version"], [stubs, symlink.parent], "/"),
                ("through the setup symlink, readlink taking no options", ["openroad", "-version"],
                 [plain_readlink, stubs, symlink.parent], "/"),
                ("by a relative path to a link to the setup symlink", ["hop/openroad", "-version"],
                 [stubs], str(root))):
            rc, _, err = run(command, env(path, **off_pin_env), cwd=cwd)
            calls = docker_runs(read_stub_calls(docker_log, missing_ok=True))
            check(f"off-pin PDK, {label}: exit 1 with the mismatch against the setup-env.sh pin, no docker run",
                  rc == 1 and "FATAL: PDK revision mismatch" in err
                  and f"is not open_pdks {PIN_REV} " in err and "NOTICE" not in err and not calls,
                  f"rc={rc} calls={calls} stderr={err[-300:]}")
        vendored = root / "vendored" / WRAPPER.name
        vendored.parent.mkdir()
        shutil.copy(wrapper, vendored)
        rc, _, err = run([str(vendored), "-version"], env([stubs], **off_pin_env))
        calls = docker_runs(read_stub_calls(docker_log, missing_ok=True))
        check("off-pin PDK, a copy with no setup-env.sh beside it: the check is skipped with a NOTICE, Docker runs",
              rc == 0 and "NOTICE: no PDK pin file" in err and "PDK revision mismatch" not in err
              and calls == [(default_ref, ["-version"])],
              f"rc={rc} calls={calls} stderr={err[-300:]}")

        # 11. A repeated corner keeps its first position. Run before case 6,
        # which replaces the wrapper.
        out_dir = repo / "out" / "reordered"
        reordered = [str(extractor), str(out_dir), "--corner", "max", "--corner", "min", "--corner", "max"]
        rc, _, err = run(reordered, env([stubs]), cwd=str(repo))
        summary = load_summary(out_dir)
        calls = [args for _, args in docker_runs(read_stub_calls(docker_log, missing_ok=True))]
        check("repeated corners: each runs once, in first-occurrence order",
              rc == 0
              and "corners:  max min" in err.splitlines()
              and calls == [["-version"]] + [["-no_init", "-exit", str(out_dir / f"widget_openrcx_{c}.tcl")]
                                             for c in ("max", "min")]
              and list(summary.get("corners", {})) == ["max", "min"],
              f"rc={rc} calls={calls} stderr={err[-300:]}")

        # 12. Every selected rule file is checked before any corner runs.
        previous = snapshot(out_dir)
        missing = sky130 / "libs.tech" / "librelane" / "rules.openrcx.sky130A.min.calibre"
        rules_text = missing.read_bytes()
        missing.unlink()
        rc, _, err = run(reordered, env([stubs]), cwd=str(repo))
        missing.write_bytes(rules_text)
        calls = [args for _, args in docker_runs(read_stub_calls(docker_log, missing_ok=True))]
        check("missing last rule file: exit 1 with FATAL, no corner run, previous artifacts unchanged",
              rc == 1
              and f"FATAL: {missing} not found" in err
              and calls == [["-version"]]
              and snapshot(out_dir) == previous,
              f"rc={rc} calls={calls} stderr={err[-300:]}")

        # 7. Raw bytes for digest and size, translated text for the fields.
        # Run before case 6, which replaces the wrapper.
        # A marker counts only at a line start and with its trailing space: the
        # first line counts, an embedded token and a tabbed one do not.
        # The mount override is the scratch root: it holds the checkout but is
        # not the run's working directory, so a fallback to `pwd` shows.
        mixed = ((b"*D_NET first\n" + SPEF.encode("utf-8") + b"// *D_NET embedded\n*D_NET\ttab\n")
                 .replace(VERSION.encode() + b'"\n', VERSION.encode() + b'\xff"\r\n')
                 .replace(b"\n*D_NET a", b"\r*D_NET a")
                 .replace(b"\n*D_NET b", b"\r\n*D_NET b"))
        mixed_spef = root / "mixed.spef"
        mixed_spef.write_bytes(mixed)
        out_dir = repo / "out" / "mixed"
        rc, _, err = run([str(extractor), str(out_dir), "--corner", "nom"],
                         env([stubs], STUB_SPEF=str(mixed_spef), OPENROAD_DOCKER_MOUNT=str(root)), cwd=str(repo))
        summary = load_summary(out_dir)
        entry = summary.get("corners", {}).get("nom", {}).get("spef", {})
        check("mixed bytes: raw digest and size, translated net count, replacement-decoded version",
              rc == 0
              and [entry.get(k) for k in ("sha256", "size", "d_nets", "version")]
              == [hashlib.sha256(mixed).hexdigest(), len(mixed), 3, VERSION + "\ufffd"],
              f"rc={rc} spef={entry} stderr={err[-300:]}")
        argv = [a for a in read_stub_calls(docker_log, missing_ok=True) if a[0] == "run"]
        check("mount: OPENROAD_DOCKER_MOUNT is the mount and the working directory",
              rc == 0 and len(argv) == 2
              and all(a[4:6] == ["-v", f"{root}:{root}"] and a[a.index("-w") + 1] == str(root) for a in argv),
              json.dumps(argv))

        # 6. A malformed reply is refused before a previous run's artifacts in
        # the same directory are touched. That previous run is case 1's with
        # neither override set.
        wrapper.rename(wrapper.with_name("openroad-docker-real.sh"))
        write_executable(wrapper, STUB_WRAPPER)
        out_dir = repo / "out" / "0"
        previous = snapshot(out_dir)
        check("malformed reference: the previous run it must preserve has a summary",
              SUMMARY_NAME in previous, str(sorted(previous)))
        newer_spef = root / "newer.spef"
        newer_spef.write_text(SPEF.replace("*DESIGN", '*DATE "later"\n*DESIGN'), encoding="utf-8")
        for bad in ("openroad/orfs:no-at-sign", "@sha256:only", "openroad/orfs:tag@",
                    "openroad/orfs:tag@sha256:a@b", "openroad/orfs:tag@sha256:a b",
                    f"Loaded EDA environment\n{default_ref}"):
            rc, _, err = run([str(extractor), str(out_dir)],
                             env([stubs], STUB_IMAGE_REF=bad, STUB_SPEF=str(newer_spef)),
                             cwd=str(repo))
            check(f"malformed reference {bad!r}: exit 1 with FATAL naming it, previous artifacts unchanged",
                  rc == 1 and "FATAL:" in err and bad in err
                  and snapshot(out_dir) == previous,
                  f"rc={rc} stderr={err[-300:]}")

    print()
    if failures:
        print(f"FAIL: {len(failures)} case(s) failed: " + "; ".join(failures))
        return 1
    print("PASS: all cases behaved as specified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
