#!/usr/bin/env bash
#
# scripts/openroad-docker.sh -- invoke the pinned openroad/orfs Docker
# image's `openroad` binary as if it were a native `openroad` on $PATH.
#
# Why a container, not a native install: `openroad` has no Homebrew formula
# and no common Linux-distro package as of this writing (see
# docs/environment.md's "OpenROAD" section). OpenROAD-flow-scripts (ORFS)
# publishes an official Docker image with a matched, pinned OpenROAD +
# Yosys + KLayout toolchain -- the route
# `2AMLogic/klayout-tools`'s `docs/design/openroad-invocation-survey.md`
# (issue #397 there) already investigated from this same class of host
# (macOS/arm64 via Docker Desktop's `linux/amd64` emulation) and confirmed
# works; this script reuses that finding rather than re-deriving it.
#
# `scripts/setup-env.sh` symlinks `.venv/bin/openroad` to this script
# whenever a native `openroad` is not already on $PATH and `docker` is
# available, so `source .venv/bin/activate` makes `openroad` resolve the
# same way it does for `iverilog`/`yosys`. It can also be run directly.
#
# Usage (identical to a native `openroad` binary):
#   ./scripts/openroad-docker.sh -version
#   ./scripts/openroad-docker.sh -no_init -exit script.tcl
#
# One query of the wrapper's own, which needs no Docker:
#   ./scripts/openroad-docker.sh --print-image-reference
#     prints the <image>@<digest> reference the commands above give Docker,
#     overrides included. flow/extract-openrcx.sh records it in its summary.
#     Recognised only as the sole argument; with any other it is forwarded
#     to OpenROAD like every other argument.
#
# The current working directory is bind-mounted into the container at the
# *same absolute path* it has on the host (not at a fixed /workspace) --
# both the mount source and target are ${MOUNT_DIR}, and the container's
# working directory is set to that same path. This matters beyond relative
# paths: `klt place-and-route` (klayout-tools) generates its per-stage Tcl
# scripts with **absolute host paths** baked in throughout -- the netlist,
# LEF/liberty deck, and every `-metrics`/`write_db`/`write_def` output path
# are all `os.path.abspath()`-resolved before being written into the script
# or passed as an `openroad` CLI argument. An earlier revision of this
# script bind-mounted the host directory at a container-internal
# `/workspace` instead, which works for a caller that uses only relative
# paths but silently fails any real `klt place-and-route` run: every
# absolute host path a stage script references (e.g.
# `/Users/you/.volare/sky130A/...` for the liberty/LEF deck, which lives
# *outside* the repo entirely) resolves to nothing inside a container whose
# filesystem was never given that path. Mounting
# source==target for both the repo tree and the resolved PDK root (below)
# is what makes those absolute paths resolve identically on both sides of
# the container boundary. Set OPENROAD_DOCKER_MOUNT to bind-mount a
# different host directory instead of $(pwd).
#
# -- pinned version -- keep in sync with docs/environment.md -----------------
# `openroad -version` inside this image reports 26Q3-1260-g06a5a02279.
OPENROAD_DOCKER_IMAGE="${OPENROAD_DOCKER_IMAGE:-openroad/orfs:26Q3-296-gda37dce1c}"
OPENROAD_DOCKER_DIGEST="${OPENROAD_DOCKER_DIGEST:-sha256:ebc8142da6d65d1a1e9a528aa2cedcde356243465dd859af8d3ade51075f8cb2}"
# ------------------------------------------------------------------------------

set -euo pipefail

# The one reference every `docker run` below names, resolved once from the
# two assignments above (and their overrides), so a caller that records which
# image ran reads what Docker was given instead of re-deriving it from this
# file's source.
IMAGE_REF="${OPENROAD_DOCKER_IMAGE}@${OPENROAD_DOCKER_DIGEST}"

if [ "$#" -eq 1 ] && [ "$1" = "--print-image-reference" ]; then
  printf '%s\n' "${IMAGE_REF}"
  exit 0
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "FATAL: docker not found on \$PATH." >&2
  echo "  openroad is provisioned on this host only via the pinned" >&2
  echo "  ${OPENROAD_DOCKER_IMAGE} Docker image -- install Docker (or Docker" >&2
  echo "  Desktop) and re-run. See docs/environment.md's 'OpenROAD' section." >&2
  exit 1
fi

if ! docker info >/dev/null 2>&1; then
  echo "FATAL: docker daemon is not reachable (is Docker Desktop running?)." >&2
  exit 1
fi

MOUNT_DIR="${OPENROAD_DOCKER_MOUNT:-$(pwd)}"

# Resolve the PDK root by *asking* klayout-tools rather than re-deriving its
# answer (CLAUDE.md: drive the engines through `klt`) -- `klt pdk find` is
# variant-aware, picking the root that actually *contains* the requested
# variant, whereas an existence-only ladder can stop at an unrelated PDK
# family (e.g. a `~/.ciel` install of some other variant) before ever
# reaching the `~/.volare` root that holds sky130A (#90). That resolved root
# gets bind-mounted too -- `klt place-and-route`/`klt synthesize` resolve
# liberty/LEF paths under there, and those absolute host paths need to exist
# inside the container at the identical path (see comment block above).
#
# `klt pdk find` (invoked here with no `--pdk-root` override) honours an
# explicit `$PDK_ROOT` first, same as this script's caller-set `PDK_ROOT`
# always took precedence -- so an explicit `PDK_ROOT` continues to win over
# both this resolution and the fallback ladder below without any extra
# handling here.
#
# Falls back to the previous existence-only ladder (docs/environment.md /
# klayout_tools/pdk.py resolution order: $PDK_ROOT env var, then ~/.ciel,
# then ~/.volare) only when `klt`/`python3` are not invocable from this
# shell -- this script is documented above as runnable standalone. Best
# effort throughout: if nothing resolves, no extra mount is added and a
# downstream `openroad` "cannot read file" error will point at the same gap
# this comment describes.
pdk_variant="${PDK:-sky130A}"
PDK_MOUNT_DIR="$(klt pdk find --pdk "${pdk_variant}" --format json 2>/dev/null \
  | python3 -c 'import json,sys; print(json.load(sys.stdin)["root"])' 2>/dev/null || true)"
if [ -z "${PDK_MOUNT_DIR}" ]; then
  if [ -n "${PDK_ROOT:-}" ] && [ -d "${PDK_ROOT}" ]; then
    PDK_MOUNT_DIR="${PDK_ROOT}"
  elif [ -d "${HOME}/.ciel" ]; then
    PDK_MOUNT_DIR="${HOME}/.ciel"
  elif [ -d "${HOME}/.volare" ]; then
    PDK_MOUNT_DIR="${HOME}/.volare"
  fi
fi

# Check the resolved PDK tree is the pinned open_pdks revision (its
# sky130A/SOURCES file names the revision it was built from) before mounting
# it, so a stray tree -- e.g. a leftover ~/.volare at a previous pin -- cannot
# be used silently. The pin is read from the file named by $OPENROAD_PIN_FILE
# (a shell file with a CIEL_SKY130_VERSION="<rev>" line), defaulting to
# scripts/setup-env.sh next to this script, its one home in this repo. An
# explicit $OPENROAD_PIN_FILE that is unreadable is fatal; with no pin file
# at all (e.g. a vendored copy whose directory has no setup-env.sh) the check
# is skipped with an explicit notice, never silently.
#
# "Next to this script" means next to the file itself, not next to a link it
# was started through: scripts/setup-env.sh installs .venv/bin/openroad as a
# symlink to it, and .venv/bin holds no pin file (issue #1937). Each link is
# followed with plain `readlink`, since older macOS releases have no
# `readlink -f`; a relative target is relative to the directory of its link.
PIN_FILE="${OPENROAD_PIN_FILE:-}"
if [ -n "${PIN_FILE}" ]; then
  if [ ! -r "${PIN_FILE}" ]; then
    echo "FATAL: OPENROAD_PIN_FILE=${PIN_FILE} is not a readable file." >&2
    exit 1
  fi
else
  SCRIPT_PATH="${BASH_SOURCE[0]}"
  while [ -L "${SCRIPT_PATH}" ]; do
    LINK_TARGET="$(readlink "${SCRIPT_PATH}")"
    case "${LINK_TARGET}" in
      /*) SCRIPT_PATH="${LINK_TARGET}" ;;
      *) SCRIPT_PATH="$(dirname "${SCRIPT_PATH}")/${LINK_TARGET}" ;;
    esac
  done
  DEFAULT_PIN_FILE="$(dirname "${SCRIPT_PATH}")/setup-env.sh"
  if [ -r "${DEFAULT_PIN_FILE}" ]; then
    PIN_FILE="${DEFAULT_PIN_FILE}"
  else
    echo "NOTICE: no PDK pin file (set OPENROAD_PIN_FILE; no setup-env.sh next to" \
         "this script); skipping the PDK revision check." >&2
  fi
fi
PIN_REV=""
if [ -n "${PIN_FILE}" ]; then
  PIN_REV="$(sed -n '/^CIEL_SKY130_VERSION="\([0-9a-f]*\)".*/{s//\1/p;q;}' "${PIN_FILE}")"
  if [ -z "${PIN_REV}" ]; then
    echo "FATAL: no CIEL_SKY130_VERSION=\"<rev>\" line in ${PIN_FILE}." >&2
    exit 1
  fi
fi
if [ -n "${PDK_MOUNT_DIR}" ] && [ -n "${PIN_REV}" ]; then
  SOURCES_FILE="${PDK_MOUNT_DIR}/${pdk_variant}/SOURCES"
  if [ ! -f "${SOURCES_FILE}" ]; then
    echo "WARNING: ${SOURCES_FILE} not found; cannot verify the PDK revision" \
         "against the pin ${PIN_REV}." >&2
  elif ! grep -q "${PIN_REV}" "${SOURCES_FILE}"; then
    echo "FATAL: PDK revision mismatch: the resolved PDK root ${PDK_MOUNT_DIR}" >&2
    echo "  is not open_pdks ${PIN_REV} (the pin in ${PIN_FILE})." >&2
    echo "  Its SOURCES says:" >&2
    sed 's/^/    /' "${SOURCES_FILE}" >&2
    echo "  Set PDK_ROOT to a ciel tree at the pinned revision (~/.ciel)." >&2
    exit 1
  fi
fi

VOLUME_ARGS=(-v "${MOUNT_DIR}:${MOUNT_DIR}")
if [ -n "${PDK_MOUNT_DIR}" ] && [ "${PDK_MOUNT_DIR}" != "${MOUNT_DIR}" ]; then
  VOLUME_ARGS+=(-v "${PDK_MOUNT_DIR}:${PDK_MOUNT_DIR}")
fi

# Forward a small allowlist of ORFS/OpenROAD-relevant env vars from the host
# shell into the container, if set there -- e.g. PLATFORM_DIR, which a caller
# can set to point at the image's bundled sky130hd platform data. `docker
# run -e VAR` with VAR unset in the calling shell is a harmless no-op, not
# an error.
exec docker run --rm --platform linux/amd64 \
  "${VOLUME_ARGS[@]}" \
  -w "${MOUNT_DIR}" \
  -e PLATFORM_DIR -e PDK_ROOT \
  "${IMAGE_REF}" \
  bash -lc 'source /OpenROAD-flow-scripts/env.sh >/dev/null 2>&1 && exec openroad "$@"' bash "$@"
