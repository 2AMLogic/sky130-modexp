#!/usr/bin/env bash
#
# flow/extract-openrcx.sh -- a second, independent parasitic extraction of the
# committed routed layout/<design>.def: OpenROAD's OpenRCX, through
# scripts/openroad-docker.sh (the repository's pinned OpenROAD), at the pinned
# PDK's own OpenRCX rule files for the min, nom and max interconnect corners
# (issue #796). It exists to cross-check the `klt extract` SPEF that record
# 20261221-170000-977d117 timed: a different extractor, at three RC corners
# instead of one.
#
# Usage:
#   ./flow/extract-openrcx.sh <out-dir> [--corner min|nom|max]...
#                              [--family calibre|magic|spef_extractor]
#   ./flow/extract-openrcx.sh -h | --help
#
# Options:
#   --corner  interconnect corner; repeatable. Default: all three.
#   --family  OpenRCX rule-file family. Default `calibre`: the pinned PDK's
#             libs.tech/librelane/config.tcl sets RCX_RULESETS to the
#             `.spef_extractor` set and then replaces all three with the
#             `.calibre` set whenever rules.openrcx.sky130A.nom.calibre exists
#             -- it does at the pin -- so `.calibre` is the set the PDK's own
#             flow configuration resolves to. `.magic` is never selected there.
#   -h, --help   print this help and exit 0; needs no tool
#
# Writes into <out-dir> (created; it must be under the repository root, the
# tree the pinned wrapper bind-mounts):
#   <design>_openrcx_<corner>.spef   the extraction
#   <design>_openrcx_<corner>.tcl    the exact script OpenROAD ran
#   <design>_openrcx_<corner>.log    OpenROAD's stdout and stderr
#   openrcx-extract.json             versions, input hashes, per-corner result
#
# The summary's `openroad.image` and `openroad.digest` are the reference the
# wrapper passed to Docker for every run above, overrides included: the
# wrapper resolves it and prints it for `--print-image-reference` (alone),
# which needs no Docker. The runtime version is still `openroad -version`.
#
# <design> is $DESIGN, else the stem of the repo's single rtl/*.v file; the
# repo root is $REPO_ROOT, else `git rev-parse --show-toplevel`. Both come
# through scripts/design-env.sh, which must travel with this script. The PDK
# variant is $PDK (default sky130A); its root is $PDK_ROOT, else what
# `klt pdk find` resolves ($KLT, else <repo>/.venv/bin/klt, else $PATH). The
# root is exported as $PDK_ROOT for the wrapper, which mounts it and checks
# its SOURCES file against the open_pdks pin in scripts/setup-env.sh.
#
# The container runs as root, so the SPEF OpenROAD writes is root-owned. This
# script replaces it with a byte-identical copy owned by the caller and
# removes the original, so no root-owned file is left in the checkout.
#
# Method and limits:
#   * one fresh OpenROAD session per corner; the DEF is never modified;
#   * `extract_parasitics` at its defaults, so only the rule file differs
#     between corners;
#   * the deck is the two LEFs `klt sta` links for this PDK, plus the DEF. No
#     liberty and no timing constraint is loaded;
#   * `write_spef` names nets through a *NAME_MAP (resolved by `klt sta`) and
#     stamps the wall-clock time in *DATE, so two runs differ in that line and
#     therefore in sha256;
#   * OpenRCX does not write the special nets (power, ground), nor a net with
#     no routing.

set -euo pipefail

REPO_ROOT="${REPO_ROOT:-$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)}"
# shellcheck source=../scripts/design-env.sh
. "${REPO_ROOT}/scripts/design-env.sh" || {
  echo "FATAL: cannot source ${REPO_ROOT}/scripts/design-env.sh -- it must travel with this script." >&2
  exit 2
}
design_env_require_design

usage() {
  echo "usage: $0 <out-dir> [--corner min|nom|max]... [--family calibre|magic|spef_extractor]" >&2
}

FAMILY="calibre"
CORNERS=()
OUT_DIR=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --corner)
      [ "$#" -ge 2 ] || { echo "FATAL: --corner needs a value (min, nom or max)" >&2; exit 2; }
      case "$2" in
        min|nom|max) ;;
        *) echo "FATAL: --corner must be min, nom or max, not '$2'" >&2; exit 2 ;;
      esac
      CORNERS+=("$2"); shift 2 ;;
    --family)
      [ "$#" -ge 2 ] || { echo "FATAL: --family needs a value" >&2; exit 2; }
      case "$2" in
        calibre|magic|spef_extractor) ;;
        *) echo "FATAL: --family must be calibre, magic or spef_extractor, not '$2'" >&2; exit 2 ;;
      esac
      FAMILY="$2"; shift 2 ;;
    -h|--help) sed -n '2,/^set -euo/{/^set -euo/d;p;}' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) echo "FATAL: unknown option '$1' (see --help)" >&2; usage; exit 2 ;;
    *)
      if [ -n "${OUT_DIR}" ]; then
        echo "FATAL: unexpected argument '$1' (see --help)" >&2; usage; exit 2
      fi
      OUT_DIR="$1"; shift ;;
  esac
done
if [ -z "${OUT_DIR}" ]; then
  echo "FATAL: <out-dir> is required (see --help)" >&2
  usage
  exit 2
fi
if [ "${#CORNERS[@]}" -eq 0 ]; then
  CORNERS=(min nom max)
fi

PDK="${PDK:-sky130A}"
DEF="${REPO_ROOT}/layout/${DESIGN}.def"
WRAPPER="${REPO_ROOT}/scripts/openroad-docker.sh"
TCL_TEMPLATE="${REPO_ROOT}/flow/extract-openrcx.tcl"
DIGEST_HELPER="${REPO_ROOT}/verification/_repo_utils.py"
for required in "${DEF}" "${WRAPPER}" "${TCL_TEMPLATE}" "${DIGEST_HELPER}"; do
  [ -f "${required}" ] || { echo "FATAL: ${required} not found." >&2; exit 1; }
done

if [ -z "${PDK_ROOT:-}" ]; then
  design_env_require_klt
  PDK_ROOT="$("${KLT}" pdk find --pdk "${PDK}" --format json \
    | python3 -c 'import json, sys; print(json.load(sys.stdin)["root"])')" || {
    echo "FATAL: could not resolve the ${PDK} root with 'klt pdk find'; set PDK_ROOT." >&2
    exit 1
  }
fi
export PDK_ROOT
PDK_DIR="${PDK_ROOT}/${PDK}"
SOURCES_FILE="${PDK_DIR}/SOURCES"
[ -f "${SOURCES_FILE}" ] || { echo "FATAL: ${SOURCES_FILE} not found under PDK_ROOT=${PDK_ROOT}" >&2; exit 1; }

# Resolve and check in one process. The trailing newlines `$(...)` would drop
# are stripped first, so the path checked is the path used.
OUT_DIR="$(python3 -c '
import os, sys
root, out = sys.argv[1], os.path.realpath(sys.argv[2]).rstrip("\n")
if not os.path.isabs(root) or os.path.commonpath([root, out]) != root:
    message = f"FATAL: <out-dir> must be under the repository root {root}: {out}\n"
    sys.stderr.buffer.write(os.fsencode(message))
    sys.exit(2)
print(out)
' "${REPO_ROOT}" "${OUT_DIR}")"
mkdir -p "${OUT_DIR}"

if ! OPENROAD_VERSION="$(cd "${REPO_ROOT}" && "${WRAPPER}" -version 2>&1)"; then
  echo "FATAL: could not run the pinned OpenROAD through ${WRAPPER}:" >&2
  printf '%s\n' "${OPENROAD_VERSION}" >&2
  exit 1
fi
OPENROAD_VERSION="$(printf '%s\n' "${OPENROAD_VERSION}" | tail -1 | tr -d '[:space:]')"
# The image reference the wrapper resolved -- the one it gives Docker for the
# version call above and every corner below, $OPENROAD_DOCKER_IMAGE and
# $OPENROAD_DOCKER_DIGEST included -- read from the wrapper itself so the
# summary cannot name an image that did not run. The summary splits it.
# Checked here, before any corner output of a previous run is replaced: it
# must be exactly <image>@<digest>, with no whitespace (so no banner line a
# shell startup file printed ahead of the reply).
if ! IMAGE_REF="$("${WRAPPER}" --print-image-reference)"; then
  echo "FATAL: could not read the image reference from ${WRAPPER} (--print-image-reference)." >&2
  exit 1
fi
if ! [[ "${IMAGE_REF}" =~ ^[^@[:space:]]+@[^@[:space:]]+$ ]]; then
  echo "FATAL: ${WRAPPER} --print-image-reference did not give <image>@<digest>:" >&2
  printf '%s\n' "${IMAGE_REF}" >&2
  exit 1
fi

RULES_DIR="${PDK_DIR}/libs.tech/librelane"
UNIQUE_CORNERS=()
# <corner> <rule file> pairs, flat: the path checked here is the one the
# generated script reads and the one the summary names and hashes.
CORNER_RULES=()
for corner in "${CORNERS[@]}"; do
  case " ${UNIQUE_CORNERS[*]:-} " in
    *" ${corner} "*) continue ;;
  esac
  UNIQUE_CORNERS+=("${corner}")
  rules="${RULES_DIR}/rules.openrcx.${PDK}.${corner}.${FAMILY}"
  [ -f "${rules}" ] || { echo "FATAL: ${rules} not found (family ${FAMILY}, corner ${corner})." >&2; exit 1; }
  CORNER_RULES+=("${corner}" "${rules}")
done

echo "openroad: ${OPENROAD_VERSION} (${WRAPPER})" >&2
echo "def:      ${DEF}" >&2
echo "pdk:      ${PDK_DIR}" >&2
echo "family:   ${FAMILY}" >&2
echo "corners:  ${UNIQUE_CORNERS[*]}" >&2

for ((i = 0; i < ${#CORNER_RULES[@]}; i += 2)); do
  corner="${CORNER_RULES[i]}"
  rules="${CORNER_RULES[i + 1]}"
  stem="${OUT_DIR}/${DESIGN}_openrcx_${corner}"
  spef="${stem}.spef"
  tcl="${stem}.tcl"
  log="${stem}.log"
  rm -f "${spef}" "${spef}.tmp"
  python3 - "${tcl}" "${TCL_TEMPLATE}" "${PDK_DIR}" "${DEF}" "${rules}" "${spef}" <<'PYEOF'
import sys

out, template, *values = sys.argv[1:]
def tcl_quote(value):
    specials = '\\"$[]'
    return '"' + "".join("\\" + ch if ch in specials else ch for ch in value) + '"'

names = ("pdk", "def", "rules", "spef")
with open(out, "w", encoding="utf-8") as handle:
    for name, value in zip(names, values):
        handle.write(f"set {name} {tcl_quote(value)}\n")
    with open(template, encoding="utf-8") as source:
        handle.write(source.read())
PYEOF
  echo "== ${corner}: ${rules}" >&2
  status=0
  (cd "${REPO_ROOT}" && "${WRAPPER}" -no_init -exit "${tcl}") > "${log}" 2>&1 || status=$?
  if [ "${status}" -ne 0 ] || [ ! -s "${spef}" ]; then
    echo "FATAL: OpenRCX ${corner} extraction failed (exit ${status}); last lines of ${log}:" >&2
    tail -20 "${log}" >&2
    exit 1
  fi
  cat "${spef}" > "${spef}.tmp" && mv -f "${spef}.tmp" "${spef}"
done

python3 - "${OUT_DIR}" "${DESIGN}" "${REPO_ROOT}" "${PDK}" "${PDK_DIR}" "${FAMILY}" \
    "${OPENROAD_VERSION}" "${IMAGE_REF}" "${WRAPPER}" "${CORNER_RULES[@]}" <<'PYEOF'
import hashlib
import json
import re
import sys
from pathlib import Path

# argv[3] is the repository root; the streaming digest helper lives under it.
sys.path.insert(0, str(Path(sys.argv[3]) / "verification"))
from _repo_utils import sha256_of  # noqa: E402

out_dir, design, repo_root, pdk, pdk_dir, family, openroad_version, image_ref, wrapper, *corner_rules = sys.argv[1:]
out_dir = Path(out_dir)
repo_root = Path(repo_root)
pdk_dir = Path(pdk_dir)


def rel(path):
    path = Path(path)
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()


image, digest = image_ref.split("@")

libs_ref = pdk_dir / "libs.ref" / "sky130_fd_sc_hd"
summary = {
    "schema": "flow.openrcx-extract/1",
    "design": design,
    "def": {"path": rel(Path(repo_root) / "layout" / f"{design}.def"),
            "sha256": sha256_of(Path(repo_root) / "layout" / f"{design}.def", prefix=False)},
    "openroad": {
        "wrapper": rel(wrapper),
        "image": image,
        "digest": digest,
        "version": openroad_version,
    },
    "pdk": {
        "name": pdk,
        "root": pdk_dir.parent.as_posix(),
        "sources": (pdk_dir / "SOURCES").read_text(encoding="utf-8").strip(),
    },
    "lef": [
        {"path": rel(path), "sha256": sha256_of(path, prefix=False)}
        for path in (
            libs_ref / "techlef" / "sky130_fd_sc_hd__nom.tlef",
            libs_ref / "lef" / "sky130_fd_sc_hd.lef",
        )
    ],
    "rules_family": family,
    "corners": {},
}
for corner, rules_path in zip(corner_rules[::2], corner_rules[1::2]):
    rules = Path(rules_path)
    spef = out_dir / f"{design}_openrcx_{corner}.spef"
    log = out_dir / f"{design}_openrcx_{corner}.log"
    # One read, so every SPEF field describes the same bytes. The newline
    # translation is the one a text-mode read applies.
    data = spef.read_bytes()
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    rcx = re.search(r"Extract (\d+) nets, (\d+) rsegs, (\d+) caps, (\d+) ccs", log.read_text(encoding="utf-8"))
    summary["corners"][corner] = {
        "rules": {"path": rules.as_posix(), "sha256": sha256_of(rules, prefix=False)},
        "spef": {
            "path": rel(spef),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
            "d_nets": len(re.findall(r"^\*D_NET ", text, re.M)),
            "version": (re.search(r'^\*VERSION "([^"]+)"$', text, re.M) or [None, None])[1],
        },
        "rcx": dict(zip(("nets", "rsegs", "caps", "ccs"), map(int, rcx.groups()))) if rcx else None,
        "tcl": rel(out_dir / f"{design}_openrcx_{corner}.tcl"),
        "log": rel(log),
    }
(out_dir / "openrcx-extract.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

for corner, entry in summary["corners"].items():
    spef = entry["spef"]
    print(f"  {corner:<4} d_nets={spef['d_nets']:<5} {spef['size']:>9} B  sha256:{spef['sha256']}  {spef['path']}")
print(f"wrote {rel(out_dir / 'openrcx-extract.json')}")
PYEOF
