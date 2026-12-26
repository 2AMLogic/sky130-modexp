# shellcheck shell=bash
#
# scripts/pin-env.sh -- the one implementation of how a shell entry point
# reads a shared version pin (`scripts/klt-pin.sh`, `scripts/cocotb-pin.sh`).
#
# The pin files stay side-effect-free and directly sourceable. What their
# shell consumers need around that is the same four steps, which the two CI
# installers, `scripts/setup-env.sh` (once per pin) and
# `verification/signoff/run-signoff.sh` used to carry as five copies (issue
# #636): the pin file must be readable, an inherited value of the variable is
# cleared so an ambient version cannot pick the release, the file is sourced,
# and an unset or empty value is fatal. A change to the rule or to its
# diagnostics happens here once.
#
# The two CI installers share one step more, `pin_env_ci_install` (issue
# #856): the validated release goes to `python3 -m pip install` as one exact
# requirement naming a PyPI distribution, the function's own argument
# because it need not be the diagnostic package name (`klt` installs
# `klayout-tools`). The interpreter flags and the requirement quoting are
# written here once; pip's exit status is the function's, and a broken pin
# exits 1 before anything reaches pip.
#
# SOURCED, NEVER EXECUTED (no shebang, mode 644), like `scripts/design-env.sh`.
# Each caller resolves `$REPO_ROOT` itself and sources this file from it:
#
#   . "${REPO_ROOT}/scripts/pin-env.sh"
#   pin_env_require_version klt "${REPO_ROOT}/scripts/klt-pin.sh" KLT_VERSION
#   pin_env_ci_install klt "${REPO_ROOT}/scripts/klt-pin.sh" KLT_VERSION klayout-tools
#
# so it must TRAVEL WITH its callers: a copy of any of the four needs this
# file at `${REPO_ROOT}/scripts/pin-env.sh`.

# Set the variable named by `$3` to the release the pin file `$2` declares,
# clearing any inherited value first (`$1` names the package, for the
# diagnostics). Exits 1 when the file is missing or defines no non-empty value.
pin_env_require_version() { # $1 = package, $2 = pin file, $3 = variable
  local package="$1" pin_file="$2" name="$3"
  if [ ! -r "${pin_file}" ]; then
    echo "FATAL: missing shared ${package} pin file ${pin_file}" >&2
    exit 1
  fi
  unset "${name}"
  # shellcheck source=/dev/null
  . "${pin_file}"
  if [ -z "${!name:-}" ]; then
    echo "FATAL: ${pin_file} did not define ${name}" >&2
    exit 1
  fi
}

# Install, the way CI does, the release the pin file `$2` declares: read it
# exactly as `pin_env_require_version` does (`$1` names the package, for the
# diagnostics), then hand the PyPI distribution `$4` and that release to
# `python3 -m pip install` as one quoted requirement. Exits 1 on a broken
# pin with nothing passed to pip; otherwise returns pip's own exit status.
pin_env_ci_install() { # $1 = package, $2 = pin file, $3 = variable, $4 = PyPI distribution
  local package="$1" pin_file="$2" name="$3" distribution="$4"
  pin_env_require_version "${package}" "${pin_file}" "${name}"
  python3 -m pip install --disable-pip-version-check "${distribution}==${!name}"
}
