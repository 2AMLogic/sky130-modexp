#!/usr/bin/env bash
#
# scripts/install-cocotb.sh -- install this repo's pinned `cocotb` PyPI
# release with pip.
#
# The one executable form of the CI cocotb install (issues #558, #582): the
# `cross-check` and `signoff` jobs in .github/workflows/ci.yml both invoke
# this script instead of each carrying its own copy of the "clear the
# ambient version, read the pin, pip install" shell body. The release is
# whatever scripts/cocotb-pin.sh declares (`COCOTB_VERSION`); an inherited
# COCOTB_VERSION is ignored, so an ambient value cannot pick the release.
#
# CI only. `scripts/setup-env.sh` does not call this script: it passes the
# same pin to its own .venv's pip, which stays the local install path.
#
# Tool-light by construction: no PDK, no simulator. `python3 -m pip` installs
# into whatever interpreter `python3` resolves to.
#
# Exit codes:
#   0  cocotb==COCOTB_VERSION installed.
#   1  scripts/cocotb-pin.sh is missing or declares no COCOTB_VERSION.
#   *  pip's own exit status when the install fails.
#
# Usage:
#   ./scripts/install-cocotb.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

COCOTB_PIN_FILE="${REPO_ROOT}/scripts/cocotb-pin.sh"
if [ ! -r "${COCOTB_PIN_FILE}" ]; then
  echo "FATAL: missing shared cocotb pin file ${COCOTB_PIN_FILE}" >&2
  exit 1
fi
unset COCOTB_VERSION
# shellcheck source=scripts/cocotb-pin.sh
. "${COCOTB_PIN_FILE}"
if [ -z "${COCOTB_VERSION:-}" ]; then
  echo "FATAL: ${COCOTB_PIN_FILE} did not define COCOTB_VERSION" >&2
  exit 1
fi

python3 -m pip install --disable-pip-version-check "cocotb==${COCOTB_VERSION}"
