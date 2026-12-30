# shellcheck shell=bash
#
# scripts/klt-pin.sh -- single source of truth for this repo's pinned
# `klayout-tools` (`klt`) PyPI release.
#
# SOURCED, NEVER EXECUTED (no shebang, mode 644, side-effect-free), so
# tool-light callers (`scripts/install-klt.sh`, the CI klt install both
# jobs in .github/workflows/ci.yml invoke, and
# verification/signoff/run-signoff.sh) can read `KLT_VERSION` without
# running `scripts/setup-env.sh` or requiring a PDK or simulator.
# `flow/stage-par-corners-fleet.py` reads the same assignment directly.
#
# Keep in sync with `docs/environment.md` ("## Pinned versions"), enforced by
# `verification/check_pins.py`. Keep the assignment in plain NAME="value"
# form naming an exact PyPI release (not a git revision or dev build).

# shellcheck disable=SC2034
KLT_VERSION="0.10.15"
