#!/usr/bin/env bash
#
# scripts/install-klt.sh -- install this repo's pinned `klayout-tools` (`klt`)
# PyPI release with pip, then print the installed `klt --version`.
#
# The one executable form of the CI klt install (issue #596): the
# `cross-check` and `signoff` jobs in .github/workflows/ci.yml both invoke
# this script instead of each carrying its own copy of the "clear the
# ambient version, read the pin, pip install, print the version" shell body.
# The release is whatever scripts/klt-pin.sh declares (`KLT_VERSION`); an
# inherited KLT_VERSION is ignored, so an ambient value cannot pick the
# release.
#
# CI only. `scripts/setup-env.sh` does not call this script: it passes the
# same pin to its own .venv's pip, which stays the local install path.
# `verification/signoff/run-signoff.sh` installs nothing either -- it refuses
# any `klt` whose `--version` is not `klt <KLT_VERSION>`.
#
# Tool-light by construction: no PDK, no simulator. `python3 -m pip` installs
# into whatever interpreter `python3` resolves to; `klt --version` must then
# resolve on $PATH, which is what the cross-check's `klt
# functional-verification` and the signoff job's `klt signoff` rely on.
#
# Exit codes:
#   0  klayout-tools==KLT_VERSION installed and `klt --version` printed.
#   1  scripts/klt-pin.sh is missing or declares no KLT_VERSION; nothing is
#      passed to pip.
#   *  pip's own exit status when the install fails; klt's when
#      `klt --version` cannot run.
#
# Usage:
#   ./scripts/install-klt.sh

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

KLT_PIN_FILE="${REPO_ROOT}/scripts/klt-pin.sh"
if [ ! -r "${KLT_PIN_FILE}" ]; then
  echo "FATAL: missing shared klt pin file ${KLT_PIN_FILE}" >&2
  exit 1
fi
unset KLT_VERSION
# shellcheck source=scripts/klt-pin.sh
. "${KLT_PIN_FILE}"
if [ -z "${KLT_VERSION:-}" ]; then
  echo "FATAL: ${KLT_PIN_FILE} did not define KLT_VERSION" >&2
  exit 1
fi

python3 -m pip install --disable-pip-version-check "klayout-tools==${KLT_VERSION}"
klt --version
