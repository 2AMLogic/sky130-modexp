# shellcheck shell=bash
#
# scripts/cocotb-pin.sh -- single source of truth for this repo's pinned
# `cocotb` PyPI release.
#
# SOURCED, NEVER EXECUTED (no shebang, mode 644, side-effect-free), so
# tool-light callers (`scripts/install-cocotb.sh`, the CI cocotb install both
# jobs in .github/workflows/ci.yml invoke) can read `COCOTB_VERSION` without
# running `scripts/setup-env.sh` or requiring a PDK or simulator.
# `scripts/setup-env.sh` sources the same file for the local install.
#
# Keep in sync with `docs/environment.md` ("## Pinned versions"), enforced by
# `verification/check_pins.py`. Keep the assignment in plain NAME="value"
# form naming an exact PyPI release (not a git revision).

# shellcheck disable=SC2034
COCOTB_VERSION="2.1.0"
