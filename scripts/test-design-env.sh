#!/usr/bin/env bash
#
# scripts/test-design-env.sh -- regression suite for scripts/design-env.sh and
# for the shell runners that source it.
#
# Why this exists (issue #337): the `$DESIGN` and `$KLT` contracts used to have
# three implementations between them, and they had already drifted -- one
# runner answered an unresolvable design with `exit 1` where the other two said
# `exit 2`, and two of the three ignored `$KLT` entirely, so pointing `$KLT` at
# a throwaway `klayout-tools` pin silently ran a different klt than the caller
# asked for. Consolidating onto one sourced helper makes that drift
# structurally impossible; this suite makes a *regression* of it loud, by
# asserting the resolution matrix and asserting the runners agree on the
# design-failure exit code.
#
# Tool-light by construction: no PDK, no simulator, no real klt. The `klt`
# executables it resolves are one-line stubs in a per-test sandbox, so this
# runs anywhere `bash` does.
#
# Usage: ./scripts/test-design-env.sh      (exit 0 all passed, 1 otherwise)
# The repo root is $REPO_ROOT, else `git rev-parse --show-toplevel`, so the
# same bytes work from any directory depth.

set -uo pipefail

REPO_ROOT="${REPO_ROOT:-$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)}"
HELPER="${REPO_ROOT}/scripts/design-env.sh"

PASS=0
FAIL=0

ok() { PASS=$((PASS + 1)); printf 'ok   %s\n' "$1"; }
no() { FAIL=$((FAIL + 1)); printf 'FAIL %s\n       %s\n' "$1" "$2" >&2; }

# Assert the helper, sourced in a clean shell with the given environment,
# resolves to the expected "DESIGN=<d> KLT=<k>" and exit status.
# usage: expect_helper <name> <want_rc> <want_stdout> <fn> [env assignments...]
expect_helper() {
  local name="$1" want_rc="$2" want_out="$3" fn="$4"; shift 4
  local out rc
  out="$(env -u DESIGN -u KLT "$@" bash -c '
    set -uo pipefail
    . "${HELPER}"
    '"${fn}"'
    printf "DESIGN=%s KLT=%s" "${DESIGN:-}" "${KLT:-}"
  ' 2>/dev/null)"
  rc=$?
  if [ "${rc}" -ne "${want_rc}" ]; then
    no "${name}" "exit ${rc}, wanted ${want_rc}"
  elif [ "${out}" != "${want_out}" ]; then
    no "${name}" "got '${out}', wanted '${want_out}'"
  else
    ok "${name}"
  fi
}

# Physical path: the runners report `pwd -P` paths, and $TMPDIR may be a symlink.
# No errexit here, and `cd ""` succeeds where it stands: an unchecked failure
# would hand the caller's directory to the EXIT trap's `rm -rf`.
SANDBOX="$(mktemp -d)" || exit 1
SANDBOX="$(cd "${SANDBOX}" && pwd -P)" || exit 1
trap 'rm -rf "${SANDBOX}"' EXIT
R="${SANDBOX}/repo"

# A sandbox repo: one rtl/widget.v, a .venv klt and a PATH klt that each
# announce which one they are, and an explicit klt that returns its request.
mkdir -p "${R}/scripts" "${R}/rtl" "${R}/layout" "${R}/flow" \
         "${R}/.venv/bin" "${R}/bin"
cp "${HELPER}" "${R}/scripts/design-env.sh"
: > "${R}/rtl/widget.v"
: > "${R}/layout/widget.def"
printf '#!/bin/sh\necho "STUB-venv"\nexit 0\n' > "${R}/.venv/bin/klt"
printf '#!/bin/sh\necho "STUB-path"\nexit 0\n' > "${R}/bin/klt"
cat > "${R}/bin/klt-pinned" <<'STUB'
#!/bin/sh
[ "$1" = place-and-route ] && [ "$3" = --format ] && [ "$4" = json ] || exit 1
cat "$2"
STUB
chmod +x "${R}/.venv/bin/klt" "${R}/bin/klt" "${R}/bin/klt-pinned"

export HELPER

echo "-- design_env_require_design --"

expect_helper "explicit \$DESIGN wins over the rtl/ stem" \
  0 "DESIGN=override KLT=" design_env_require_design \
  REPO_ROOT="${R}" DESIGN=override

expect_helper "one rtl/*.v resolves DESIGN to its stem" \
  0 "DESIGN=widget KLT=" design_env_require_design \
  REPO_ROOT="${R}"

mkdir -p "${SANDBOX}/empty/rtl"
expect_helper "zero rtl/*.v is fatal with exit 2" \
  2 "" design_env_require_design \
  REPO_ROOT="${SANDBOX}/empty"

mkdir -p "${SANDBOX}/several/rtl"
: > "${SANDBOX}/several/rtl/a.v"; : > "${SANDBOX}/several/rtl/b.v"
expect_helper "several rtl/*.v is fatal with exit 2" \
  2 "" design_env_require_design \
  REPO_ROOT="${SANDBOX}/several"

expect_helper "missing \$REPO_ROOT is fatal with exit 2" \
  2 "" design_env_require_design \
  REPO_ROOT=

echo "-- design_env_require_klt --"

expect_helper "\$KLT wins over .venv/bin/klt and PATH" \
  0 "DESIGN= KLT=${R}/bin/klt-pinned" design_env_require_klt \
  REPO_ROOT="${R}" KLT="${R}/bin/klt-pinned" PATH="${R}/bin:/usr/bin:/bin"

expect_helper ".venv/bin/klt wins over PATH when \$KLT is unset" \
  0 "DESIGN= KLT=${R}/.venv/bin/klt" design_env_require_klt \
  REPO_ROOT="${R}" PATH="${R}/bin:/usr/bin:/bin"

mv "${R}/.venv/bin/klt" "${R}/.venv/bin/klt.disabled"
expect_helper "PATH klt is the last resort" \
  0 "DESIGN= KLT=${R}/bin/klt" design_env_require_klt \
  REPO_ROOT="${R}" PATH="${R}/bin:/usr/bin:/bin"

expect_helper "no klt anywhere is fatal with exit 1" \
  1 "" design_env_require_klt \
  REPO_ROOT="${R}" PATH="/usr/bin:/bin"
mv "${R}/.venv/bin/klt.disabled" "${R}/.venv/bin/klt"

echo "-- the runners agree (the drift issue #337 found) --"

# All runners answer an unresolvable design with the SAME exit code. Before the
# consolidation, run-gate-level-sim.sh said 1 while the other two said 2.
mkdir -p "${SANDBOX}/nodesign/rtl" "${SANDBOX}/nodesign/scripts"
cp "${HELPER}" "${SANDBOX}/nodesign/scripts/design-env.sh"
for runner in flow/run-par.sh flow/run-corner-sweep.sh \
              verification/gate-level/run-gate-level-sim.sh; do
  env -u DESIGN -u KLT REPO_ROOT="${SANDBOX}/nodesign" PATH="/usr/bin:/bin" \
    "${REPO_ROOT}/${runner}" scratch >/dev/null 2>&1
  rc=$?
  if [ "${rc}" -eq 2 ]; then
    ok "${runner}: unresolvable design -> exit 2"
  else
    no "${runner}: unresolvable design -> exit 2" "got exit ${rc}"
  fi
done

# Each runner refuses clearly when the helper does not travel with it, rather
# than failing with a bare bash "No such file or directory".
mkdir -p "${SANDBOX}/nohelper/rtl"
: > "${SANDBOX}/nohelper/rtl/widget.v"
for runner in flow/run-par.sh flow/run-corner-sweep.sh \
              verification/gate-level/run-gate-level-sim.sh; do
  out="$(env -u DESIGN -u KLT REPO_ROOT="${SANDBOX}/nohelper" PATH="/usr/bin:/bin" \
    "${REPO_ROOT}/${runner}" scratch 2>&1)"
  rc=$?
  if [ "${rc}" -eq 2 ] && printf '%s' "${out}" | grep -q 'must travel with this script'; then
    ok "${runner}: missing helper -> exit 2 and says why"
  else
    no "${runner}: missing helper -> exit 2 and says why" "exit ${rc}: ${out}"
  fi
done

# Run a byte-identical vendored copy from outside its repository. The explicit
# klt stub returns the request it actually received in the results envelope.
git -C "${R}" init -q
mkdir -p "${R}/flow/common" "${R}/flow/.klt/synthesize"
cp "${REPO_ROOT}/flow/run-corner-sweep.sh" "${R}/flow/common/"
: > "${R}/flow/.klt/synthesize/widget_synth_tied.v"
corner=tt_025C_1v80
if (cd "${SANDBOX}" && env -u REPO_ROOT -u DESIGN KLT="${R}/bin/klt-pinned" \
    "${R}/flow/common/run-corner-sweep.sh" "${corner}") &&
  python3 - "${R}/flow" "${corner}" <<'PY'
import json
import sys
from pathlib import Path

flow, corner = Path(sys.argv[1]).resolve(), sys.argv[2]
entry, = json.loads((flow / "corner-sweep-results.json").read_text())
request = entry["response"]
path = flow / "corners" / corner / "par-widget.json"
assert entry["run_status"] == "ok" and entry["corner"] == corner
assert request == json.loads(path.read_text())
assert request["hdl_toplevel"] == "widget" and request["pdk"]["corner"] == corner
assert (path.parent / request["netlist"]).resolve() == flow / ".klt/synthesize/widget_synth_tied.v"
PY
then
  ok "vendored P&R sweep uses the consumer's design, netlist and klt"
else
  no "vendored P&R sweep" "wrong request, output path or tool"
fi

# The gate-level Leg 1 wrapper's --help slices its header by sentinel (up to
# `set -uo pipefail`), not by a hardcoded line range, so header edits cannot
# silently truncate it again (issue #407). Assert the slice reaches the END of
# the header, not just line 2: the Leg 2 pointer is its final block.
out="$(env -u KLT PATH="/usr/bin:/bin" \
  "${REPO_ROOT}/verification/gate-level/run-gate-level-sim.sh" --help 2>&1)"
rc=$?
if [ "${rc}" -eq 0 ] && printf '%s' "${out}" | grep -q 'run-gate-level-sim.sh' \
  && printf '%s' "${out}" | grep -q 'current evidence'; then
  ok "run-gate-level-sim.sh --help prints its full header with no klt present"
else
  no "run-gate-level-sim.sh --help prints its full header with no klt present" "exit ${rc}"
fi

# The environment bootstrap's --help slices its header by the same sentinel
# (up to `set -uo pipefail`) as the runner above, not by a hardcoded line
# range, so header edits cannot silently truncate it again (issue #526). As
# above, assert the slice reaches the END of the header: the docs/environment.md
# pointer is its final sentence.
out="$(env -u KLT PATH="/usr/bin:/bin" "${REPO_ROOT}/scripts/setup-env.sh" --help 2>&1)"
rc=$?
if [ "${rc}" -eq 0 ] && printf '%s' "${out}" | grep -q 'setup-env.sh' \
  && printf '%s' "${out}" | grep -q 'update both together if you re-pin' \
  && ! printf '%s' "${out}" | grep -q '^set -uo pipefail'; then
  ok "setup-env.sh --help prints its full header, without the set -uo line"
else
  no "setup-env.sh --help prints its full header, without the set -uo line" "exit ${rc}"
fi

echo "-- gate-level Leg 1 runner: one checked decode of the klt pdk find reply (issue #870) --"

# The actual entry point end to end, with no PDK, simulator or real klt. A
# `klt` stub answers `pdk find` from a file and records the arguments of the
# `functional-verification` call it would otherwise run; a regenerator stub
# records its arguments and writes the netlist; the venv's python3 is a
# wrapper that logs its first argument before exec'ing the real interpreter,
# so how many interpreter runs the reply costs is counted, not assumed; the
# PDK is a tree of empty files. Before issue #870 the runner decoded the
# reply twice, in two interpreter runs, and checked neither: a reply with a
# usable path and no `version` printed a traceback, then linked and simulated.
GL="${SANDBOX}/gatelevel"
GLV="${GL}/verification/gate-level"
mkdir -p "${GL}/scripts" "${GL}/rtl" "${GL}/layout/lvs" "${GL}/.venv/bin" "${GL}/bin" "${GLV}"
git -C "${GL}" init -q
cp "${HELPER}" "${GL}/scripts/design-env.sh"
cp "${REPO_ROOT}/verification/gate-level/run-gate-level-sim.sh" "${GLV}/"
: > "${GL}/rtl/gadget.v"
cat > "${GL}/.venv/bin/python3" <<STUB
#!/bin/sh
printf '%s\n' "\$1" >> "\${STUB_LOG}/python3.first-arg"
exec "$(command -v python3)" "\$@"
STUB
cat > "${GL}/bin/klt" <<'STUB'
#!/bin/sh
printf '%s\n' "$1" >> "${STUB_LOG}/klt.first-arg"
if [ "$1" = pdk ] && [ "$2" = find ] && [ "$3" = --pdk ] && [ "$4" = sky130A ] \
  && [ "$5" = --format ] && [ "$6" = json ]; then
  cat "${STUB_REPLY}"
  [ "${STUB_PDK_RC}" -eq 0 ] || echo "stub klt: no install provides sky130A" >&2
  exit "${STUB_PDK_RC}"
fi
if [ "$1" = functional-verification ] && [ "$3" = --format ]; then
  printf '%s\n' "$2" "$4" >> "${STUB_LOG}/sim.args"
  exit "${STUB_SIM_RC}"
fi
exit 98
STUB
cat > "${GLV}/spice_to_verilog.py" <<'STUB'
import os
import sys
from pathlib import Path

with open(os.path.join(os.environ["STUB_LOG"], "regen.args"), "a") as log:
    log.write("\n".join(sys.argv[1:]) + "\n")
Path(sys.argv[3]).write_text("// stub netlist\n")
STUB
chmod +x "${GL}/.venv/bin/python3" "${GL}/bin/klt" "${GLV}/run-gate-level-sim.sh"

# make_pdk <libs.ref>: the three PDK files the runner checks, as empty files
make_pdk() {
  local hd="$1/sky130_fd_sc_hd"
  mkdir -p "${hd}/verilog" "${hd}/lef"
  : > "${hd}/verilog/primitives.v"
  : > "${hd}/verilog/sky130_fd_sc_hd.v"
  : > "${hd}/lef/sky130_fd_sc_hd.lef"
}
# reply_ok <file> <libs.ref> <version>: a well-formed `klt pdk find` report
reply_ok() {
  python3 - "$1" "$2" "$3" <<'PY'
import json
import sys
from pathlib import Path

report = {"assets": {"libs_ref": sys.argv[2]}, "version": sys.argv[3]}
Path(sys.argv[1]).write_text(json.dumps(report))
PY
}
# run_gate_level <reply file> <klt pdk find exit> <simulator exit> [runner options...]: the
# sandbox's run-gate-level-sim.sh against the stubs, on a fresh scratch directory holding its
# stdout and stderr and the stubs' logs. TMPDIR is a subdirectory of it, so a record file the
# runner forgot to remove would show up there.
run_gate_level() {
  local reply="$1" pdk_rc="$2" sim_rc="$3"; shift 3
  rm -rf "${GL}/scratch"
  mkdir -p "${GL}/scratch/tmp"
  rm -f "${GLV}/pdk-primitives.v" "${GLV}/pdk-sky130_fd_sc_hd.v" "${GLV}/gadget_post_route.v"
  env -u REPO_ROOT -u DESIGN -u KLT PATH="/usr/bin:/bin" KLT="${GL}/bin/klt" TMPDIR="${GL}/scratch/tmp" \
    STUB_LOG="${GL}/scratch" STUB_REPLY="${reply}" STUB_PDK_RC="${pdk_rc}" STUB_SIM_RC="${sim_rc}" \
    "${GLV}/run-gate-level-sim.sh" "$@" > "${GL}/scratch/stdout" 2> "${GL}/scratch/stderr"
}
# gl_diff <what> <got> <wanted>: adds "what is <got>, wanted <wanted>" to the caller's why
# unless the two are equal
gl_diff() {
  [ "$2" = "$3" ] || why="${why:+${why}; }$1 is $(printf '%q' "$2"), wanted $(printf '%q' "$3")"
}
# expect_gate_level_runs <label> <libs.ref> <format> [runner options...]: a usable reply carries
# the runner through to the simulator -- exit 7, the simulator stub's own status -- with the
# path intact, after exactly one decode; the netlist is regenerated unless --no-regen is given
expect_gate_level_runs() {
  local label="$1" libs_ref="$2" format="$3" regen=1 arg rc why regen_out=""
  shift 3
  for arg in "$@"; do [ "${arg}" = --no-regen ] && regen=0; done
  make_pdk "${libs_ref}"
  reply_ok "${GL}/reply.json" "${libs_ref}" "stub v1"
  run_gate_level "${GL}/reply.json" 0 7 "$@"; rc=$?
  if [ "${regen}" -eq 1 ]; then
    regen_out="
== regenerating gadget_post_route.v from the layout extraction ==
"
  fi
  why=""
  [ "${rc}" -eq 7 ] || why="exit ${rc}, wanted 7"
  gl_diff "stdout" "$(cat "${GL}/scratch/stdout")" "== resolving sky130A PDK ==
  libs.ref: ${libs_ref}
  version:  stub v1
  linked pdk-primitives.v, pdk-sky130_fd_sc_hd.v
${regen_out}
== klt functional-verification (post-route gate-level) =="
  gl_diff "stderr" "$(cat "${GL}/scratch/stderr")" ""
  gl_diff "klt calls" "$(cat "${GL}/scratch/klt.first-arg")" "pdk
functional-verification"
  gl_diff "simulator arguments" "$(cat "${GL}/scratch/sim.args" 2>/dev/null)" "${GLV}/request-gadget-gate-level.json
${format}"
  gl_diff "pdk-primitives.v" "$(readlink "${GLV}/pdk-primitives.v" 2>/dev/null)" \
    "${libs_ref}/sky130_fd_sc_hd/verilog/primitives.v"
  gl_diff "pdk-sky130_fd_sc_hd.v" "$(readlink "${GLV}/pdk-sky130_fd_sc_hd.v" 2>/dev/null)" \
    "${libs_ref}/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v"
  if [ "${regen}" -eq 1 ]; then
    gl_diff "regenerator arguments" "$(cat "${GL}/scratch/regen.args" 2>/dev/null)" \
      "${GL}/layout/lvs/gadget_layout_abstracted.spice
${libs_ref}/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef
${GLV}/gadget_post_route.v
--report
${GL}/layout/lvs/gadget_layout_extract_report.json
--top
gadget
--check"
    gl_diff "interpreter runs" "$(cat "${GL}/scratch/python3.first-arg")" "-c
${GLV}/spice_to_verilog.py"
  else
    [ ! -e "${GL}/scratch/regen.args" ] && [ ! -e "${GLV}/gadget_post_route.v" ] \
      || why="${why:+${why}; }regenerated the netlist under --no-regen"
    gl_diff "interpreter runs" "$(cat "${GL}/scratch/python3.first-arg")" "-c"
  fi
  [ -z "$(ls -A "${GL}/scratch/tmp")" ] || why="${why:+${why}; }left a file in TMPDIR"
  if [ -z "${why}" ]; then
    ok "${label}: the path reaches the links and the simulator intact, after one decode (exit 7)"
  else
    no "${label}: the path reaches the links and the simulator intact, after one decode (exit 7)" "${why}"
  fi
}
# expect_gate_level_stops <label> <reply file> <klt pdk find exit> <stderr>: the runner stops
# after the lookup with exit 1 and exactly that stderr -- one diagnostic, klt's own line ahead of
# the FATAL for a failed query -- before the PDK file checks, the links, the regeneration and
# the simulator
expect_gate_level_stops() {
  local label="$1" reply="$2" pdk_rc="$3" want_err="$4" want_py="-c" rc why
  [ "${pdk_rc}" -eq 0 ] || want_py=""
  run_gate_level "${reply}" "${pdk_rc}" 7; rc=$?
  why=""
  [ "${rc}" -eq 1 ] || why="exit ${rc}, wanted 1"
  gl_diff "stderr" "$(cat "${GL}/scratch/stderr")" "${want_err}"
  gl_diff "stdout" "$(cat "${GL}/scratch/stdout")" "== resolving sky130A PDK =="
  gl_diff "klt calls" "$(cat "${GL}/scratch/klt.first-arg")" "pdk"
  gl_diff "interpreter runs" "$(cat "${GL}/scratch/python3.first-arg" 2>/dev/null)" "${want_py}"
  [ ! -e "${GLV}/pdk-primitives.v" ] && [ ! -e "${GLV}/pdk-sky130_fd_sc_hd.v" ] \
    || why="${why:+${why}; }linked the cell models"
  [ ! -e "${GL}/scratch/regen.args" ] && [ ! -e "${GLV}/gadget_post_route.v" ] \
    || why="${why:+${why}; }regenerated the netlist"
  [ ! -e "${GL}/scratch/sim.args" ] || why="${why:+${why}; }reached the simulator"
  [ -z "$(ls -A "${GL}/scratch/tmp")" ] || why="${why:+${why}; }left a file in TMPDIR"
  if [ -z "${why}" ]; then
    ok "${label}: exit 1 with one diagnostic, before the links, the regeneration and the simulator"
  else
    no "${label}: exit 1 with one diagnostic, before the links, the regeneration and the simulator" "${why}"
  fi
}

# The reply the issue found: a usable library path and no version. The PDK
# tree exists, so only the reply can be what stops the runner.
make_pdk "${GL}/pdk libs"
python3 -c 'import json, sys; print(json.dumps({"assets": {"libs_ref": sys.argv[1]}}))' \
  "${GL}/pdk libs" > "${GL}/reply-no-version.json"
expect_gate_level_stops "run-gate-level-sim.sh: a reply with a libs.ref and no version" \
  "${GL}/reply-no-version.json" 0 \
  'FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: the report has no `version` key -- run ./scripts/setup-env.sh.'
printf '{not json' > "${GL}/reply-not-json.json"
expect_gate_level_stops "run-gate-level-sim.sh: a reply that is not JSON" \
  "${GL}/reply-not-json.json" 0 \
  'FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: klt exited 0 without a JSON report on stdout -- run ./scripts/setup-env.sh.'
printf '{"assets": {"libs_ref": 42}, "version": "stub v1"}' > "${GL}/reply-libs-ref-not-a-path.json"
expect_gate_level_stops "run-gate-level-sim.sh: a reply whose libs.ref is not a string" \
  "${GL}/reply-libs-ref-not-a-path.json" 0 \
  'FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: the report names no `assets.libs_ref` -- run ./scripts/setup-env.sh.'
# A field Bash cannot be handed intact. The text ahead of each bad character
# names the installed PDK tree, so a truncated path would be linked.
for bad in 'libs_ref NUL 0' 'version NUL 0' 'libs_ref surrogate 55296' 'version surrogate 55296'; do
  read -r field kind code <<< "${bad}"
  python3 - "${GL}/reply-unhandable.json" "${GL}/pdk libs" "${field}" "${code}" <<'PY'
import json
import sys
from pathlib import Path

values = {"libs_ref": sys.argv[2], "version": "stub v1"}
values[sys.argv[3]] += chr(int(sys.argv[4])) + "suffix"
report = {"assets": {"libs_ref": values["libs_ref"]}, "version": values["version"]}
Path(sys.argv[1]).write_text(json.dumps(report))
PY
  name="${field}"
  [ "${field}" = version ] || name="assets.${field}"
  expect_gate_level_stops "run-gate-level-sim.sh: a reply with a ${kind} in ${name}" \
    "${GL}/reply-unhandable.json" 0 \
    'FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: the report has a `'"${name}"'` the shell cannot be handed intact -- run ./scripts/setup-env.sh.'
done
# A failed lookup keeps its own message, with klt's diagnosis passing through.
: > "${GL}/reply-failed.json"
expect_gate_level_stops "run-gate-level-sim.sh: a failed klt pdk find" \
  "${GL}/reply-failed.json" 1 "stub klt: no install provides sky130A
FATAL: 'klt pdk find --pdk sky130A' failed -- run ./scripts/setup-env.sh."

# A usable reply: the decoded path, spaces and newlines included, is what the
# file checks, the links and the regeneration use, and the run ends with the
# simulator's own exit status.
expect_gate_level_runs "run-gate-level-sim.sh: a reply whose libs.ref has a space" \
  "${GL}/pdk libs" json
expect_gate_level_runs "run-gate-level-sim.sh --no-regen --format=text: a reply whose libs.ref has a space and a newline" \
  "${GL}/pdk libs"$'\n'"ref" text --no-regen --format=text

# Assert a pin file, sourced by itself in a clean shell (empty environment and
# PATH), succeeds and sets its variable. The value lands in <result var> for the
# fixtures further down, or the empty string on failure.
# usage: expect_pin <pin file> <pin variable> <result var>
expect_pin() {
  local file="$1" var="$2" result="$3" out rc
  local name="scripts/${file##*/} is side-effect-free and sets ${var}"
  printf -v "${result}" '%s' ""
  if [ ! -r "${file}" ]; then
    no "${name}" "missing ${file}"
    return
  fi
  out="$(env -i PATH="" /bin/bash -c '
    set -euo pipefail
    . "$1"
    printf "%s" "${!2:-}"
  ' _ "${file}" "${var}" 2>&1)"
  rc=$?
  if [ "${rc}" -eq 0 ] && [ -n "${out}" ]; then
    printf -v "${result}" '%s' "${out}"
    ok "${name}=${out}"
  else
    no "${name}" "exit ${rc}: ${out}"
  fi
}

echo "-- shared klt pin (scripts/klt-pin.sh) --"

KLT_PIN_FILE="${REPO_ROOT}/scripts/klt-pin.sh"
expect_pin "${KLT_PIN_FILE}" KLT_VERSION PINNED_KLT_VER

# One sandbox copy of the repo for every consumer of the shared pins -- the
# signoff driver here, the CI installers and setup-env.sh further down -- so
# the pin files and their helper are set up once, and a case that leaves a pin
# changed is seen by the cases after it. Each consumer keeps its own stubs.
PIN_SB="${SANDBOX}/pin-repo"
mkdir -p "${PIN_SB}/scripts"
for shared in klt-pin.sh cocotb-pin.sh pin-env.sh; do
  [ -r "${REPO_ROOT}/scripts/${shared}" ] && cp "${REPO_ROOT}/scripts/${shared}" "${PIN_SB}/scripts/"
done

# Sandbox signoff check: no PDK, no simulator; klt stub returns the committed
# report with exit 3 so the version gate and byte comparison run end to end.
mkdir -p "${PIN_SB}/spec" "${PIN_SB}/verification/signoff/evidence"
cp "${REPO_ROOT}/verification/signoff/run-signoff.sh" "${PIN_SB}/verification/signoff/run-signoff.sh"
chmod +x "${PIN_SB}/verification/signoff/run-signoff.sh"
cp "${REPO_ROOT}/verification/signoff/tier-report.json" "${PIN_SB}/verification/signoff/tier-report.json"
cp "${REPO_ROOT}/spec/modexp.md" "${PIN_SB}/spec/modexp.md"
for ev in modexp-spec-rows.json item-6-na-statement.json item-6-no-statistical-rows.md; do
  cp "${REPO_ROOT}/verification/signoff/evidence/${ev}" "${PIN_SB}/verification/signoff/evidence/${ev}"
done

STUB_KLT="${SANDBOX}/signoff-klt"
cat > "${STUB_KLT}" <<'EOF'
#!/bin/sh
if [ "${1:-}" = "--version" ]; then
  printf 'klt %s\n' "${STUB_KLT_VER}"
  exit 0
fi
cat "${STUB_REPORT}"
exit 3
EOF
chmod +x "${STUB_KLT}"

CHECK_VER="${PINNED_KLT_VER:-0.8.0}"

out="$(env -u KLT_VERSION PATH="/usr/bin:/bin" \
  KLT="${STUB_KLT}" STUB_KLT_VER="${CHECK_VER}" \
  STUB_REPORT="${PIN_SB}/verification/signoff/tier-report.json" \
  "${PIN_SB}/verification/signoff/run-signoff.sh" --check 2>&1)"
rc=$?
if [ "${rc}" -eq 0 ] && printf '%s' "${out}" | grep -q 'OK: committed tier-report.json matches'; then
  ok "run-signoff.sh --check passes for pinned release ${CHECK_VER} without PDK/simulator"
else
  no "run-signoff.sh --check passes for pinned release ${CHECK_VER} without PDK/simulator" "exit ${rc}: ${out}"
fi

out="$(env -u KLT_VERSION PATH="/usr/bin:/bin" \
  KLT="${STUB_KLT}" STUB_KLT_VER="${CHECK_VER}.dev1+gdeadbeef" \
  STUB_REPORT="${PIN_SB}/verification/signoff/tier-report.json" \
  "${PIN_SB}/verification/signoff/run-signoff.sh" --check 2>&1)"
rc=$?
if [ "${rc}" -eq 1 ] && printf '%s' "${out}" | grep -q "pinned to klayout-tools==${CHECK_VER}"; then
  ok "run-signoff.sh --check rejects a dev build"
else
  no "run-signoff.sh --check rejects a dev build" "exit ${rc}: ${out}"
fi

# Synthetic release guaranteed to differ from the active pin (never a real bump target).
BUMP_VER="99.${CHECK_VER}"
printf 'KLT_VERSION="%s"\n' "${BUMP_VER}" > "${PIN_SB}/scripts/klt-pin.sh"
out="$(env -u KLT_VERSION PATH="/usr/bin:/bin" \
  KLT="${STUB_KLT}" STUB_KLT_VER="${CHECK_VER}" \
  STUB_REPORT="${PIN_SB}/verification/signoff/tier-report.json" \
  "${PIN_SB}/verification/signoff/run-signoff.sh" --check 2>&1)"
rc=$?
# Put the repo's pin back as soon as the run returns, pass or fail, so no
# later case starts from a leftover bump.
cp "${KLT_PIN_FILE}" "${PIN_SB}/scripts/klt-pin.sh"
if [ "${rc}" -eq 1 ] && printf '%s' "${out}" | grep -q "pinned to klayout-tools==${BUMP_VER}"; then
  ok "run-signoff.sh --check tracks scripts/klt-pin.sh (rejects ${CHECK_VER} after pin bump to ${BUMP_VER})"
else
  no "run-signoff.sh --check tracks scripts/klt-pin.sh (rejects ${CHECK_VER} after pin bump to ${BUMP_VER})" "exit ${rc}: ${out}"
fi

echo "-- shared cocotb pin (scripts/cocotb-pin.sh) --"

COCOTB_PIN_FILE="${REPO_ROOT}/scripts/cocotb-pin.sh"
expect_pin "${COCOTB_PIN_FILE}" COCOTB_VERSION PINNED_COCOTB_VER

# Pin-bump proof for every executable cocotb and klt install (issues #558,
# #582, #596): setup-env.sh and the two shared CI installers,
# scripts/install-cocotb.sh and scripts/install-klt.sh, run against a sandbox
# copy of the pin files and of the one pin helper they source,
# scripts/pin-env.sh, with stubbed python3/sudo/klt that install nothing and
# only echo their arguments. Bumping the sandbox's copy of one pin file alone
# must move every recorded spec that names that package. The sandbox's fake
# .venv, which setup-env.sh reuses, holds nothing but its interpreter: pip is
# reached through that (`-m pip`), never through a launcher, and it refuses the
# klayout-tools install so the script stops right after both specs were passed.
#
# The workflow is read as text only -- never rebuilt into shell or executed:
# each required CI job must invoke each shared installer exactly once (the
# wiring), and it is the installers themselves the stubs exercise (the pin).
COCOTB_INSTALLER="scripts/install-cocotb.sh"
KLT_INSTALLER="scripts/install-klt.sh"
CI_INSTALLERS=("${COCOTB_INSTALLER}" "${KLT_INSTALLER}")
CI_JOBS=(cross-check signoff)
SIGNOFF_ENTRY_POINT="verification/signoff/run-signoff.sh"
PIN_ENTRY_POINTS=("${SIGNOFF_ENTRY_POINT}" "${CI_INSTALLERS[@]}" "scripts/setup-env.sh")
mkdir -p "${PIN_SB}/.venv/bin" "${PIN_SB}/stub-bin"
cp "${REPO_ROOT}/scripts/setup-env.sh" "${PIN_SB}/scripts/"
for installer in "${CI_INSTALLERS[@]}"; do
  [ -r "${REPO_ROOT}/${installer}" ] && cp "${REPO_ROOT}/${installer}" "${PIN_SB}/scripts/"
done
cat > "${PIN_SB}/stub-bin/python3" <<'EOF'
#!/bin/sh
# Echoes the pip arguments, then exits STUB_PIP_STATUS (default 0: the install
# succeeds); answers the two probes setup-env.sh makes while picking an
# interpreter, so no real interpreter is needed.
case "${1:-}" in
  --version) echo "Python 3.13.0"; exit 0 ;;
  -c) echo "3.13"; exit 0 ;;
esac
printf 'python3'
printf ' %s' "$@"
printf '\n'
exit "${STUB_PIP_STATUS:-0}"
EOF
cat > "${PIN_SB}/.venv/bin/python3" <<'EOF'
#!/bin/sh
# The sandbox venv's interpreter, and the only executable in its bin/: there
# is no pip launcher for setup-env.sh to reach for instead of `-m pip`.
printf 'venv-python3'
printf ' %s' "$@"
printf '\n'
case " $* " in *" klayout-tools=="*) exit 1 ;; esac
exit 0
EOF
printf '#!/bin/sh\nexit 0\n' > "${PIN_SB}/stub-bin/sudo"
printf '#!/bin/sh\necho "klt 0.0.0-stub"\n' > "${PIN_SB}/stub-bin/klt"
chmod +x "${PIN_SB}/stub-bin/"* "${PIN_SB}/.venv/bin/python3"
# Wiring: every required CI job invokes each shared installer exactly once,
# as a command of its own inside a step's `run` value (inline or block scalar).
# Only `run` values are scanned: block scalars under any other key (an `env`
# value that spells the path, say) are skipped, as are comments and `name:`
# prose. A `run` command line that names the installer counts as one call only
# when, after dropping a trailing comment, quotes and a leading `./`, it is the
# installer path and nothing else; any other line naming it (`echo <path>`,
# `<path> && <path>`, ...) is reported as unsupported, so it can neither hide a
# missing call nor pass as one. Quoting, `run:` spacing and block reindentation
# do not matter. The required jobs ($CI_JOBS, in that order) are tallied in the
# same pass and reported from the END block. awk exits non-zero without running
# END when it cannot open the workflow, so that is reported too rather than
# read as "no failures".
wiring_failures() { # $1 = workflow file, $2 = installer; prints each required job whose installer call is not exactly one plain command
  local out rc
  out="$(awk -v inst="$2" -v jobs="${CI_JOBS[*]}" '
    function indent(s) { match(s, /^[[:space:]]*/); return RLENGTH }
    function emit(line) {
      sub(/[[:space:]]#.*$/, "", line)
      if (!index(line, inst)) return
      gsub(/["\x27]/, "", line)
      sub(/^[[:space:]]+/, "", line)
      sub(/[[:space:]]+$/, "", line)
      if (line == inst || line == "./" inst) plain[job]++; else bad[job]++
    }
    /^[^ #]/ { injobs = ($0 ~ /^jobs:/); job = ""; blk = 0; next }
    !injobs { next }
    /^  [A-Za-z0-9_-]+:[[:space:]]*$/ { job = $0; sub(/^  /, "", job); sub(/:.*/, "", job); blk = 0; next }
    job == "" { next }
    {
      if (blk) {
        if ($0 ~ /^[[:space:]]*$/) next
        if (indent($0) > blkcol) { if (blkrun && $0 !~ /^[[:space:]]*#/) emit($0); next }
        blk = 0
      }
      if ($0 ~ /^[[:space:]]*#/) next
      line = $0
      sub(/[[:space:]]#.*$/, "", line)
      rest = line; kc = indent(line)
      if (rest ~ /^[[:space:]]*-[[:space:]]+/) { sub(/^[[:space:]]*-[[:space:]]+/, "", rest); kc = length(line) - length(rest) }
      else sub(/^[[:space:]]*/, "", rest)
      isrun = (rest ~ /^run:([[:space:]]|$)/)
      if (rest ~ /:[[:space:]]*[|>][-+0-9]*$/) { blk = 1; blkcol = kc; blkrun = isrun; next }
      if (isrun) { v = rest; sub(/^run:[[:space:]]*/, "", v); emit(v) }
    }
    END {
      n = split(jobs, required, " ")
      for (i = 1; i <= n; i++) {
        j = required[i]
        if (bad[j]) printf "%s has %d line(s) naming %s that are not a plain invocation\n", j, bad[j], inst
        else if (plain[j] != 1) printf "%s invokes %s %d times (want exactly 1)\n", j, inst, plain[j]
      }
    }
  ' "$1")"; rc=$?
  if [ "${rc}" -ne 0 ]; then
    printf 'cannot read workflow %s (awk exit %s)\n' "$1" "${rc}"
  elif [ -n "${out}" ]; then
    printf '%s\n' "${out}"
  fi
}
run_installer() { # $1 = a shared CI installer, run against the stubs under conflicting ambient pin variables; $2 = the status the stub python3 exits with after recording a pip command (default: 0)
  ( cd "${PIN_SB}" && env -i PATH="${PIN_SB}/stub-bin:/usr/bin:/bin" STUB_PIP_STATUS="${2:-0}" \
    COCOTB_VERSION="0.0.0-ambient" KLT_VERSION="0.0.0-ambient" \
    "${PIN_SB}/$1" 2>&1 )
}
run_setup_env() { # setup-env.sh up to its first package install (the stub pip refuses it), under the same conflicting ambient pin variables; $1 = sandbox repo (default: the pin sandbox), $2... = words `env` gets ahead of the script, e.g. `bash -O <option>` to run it with a shell option set (default: none, the script's own shebang)
  local sb="${1:-${PIN_SB}}"
  [ "$#" -gt 0 ] && shift
  ( cd "${sb}" && env -i PATH="${sb}/stub-bin:/usr/bin:/bin" HOME="${sb}" \
    COCOTB_VERSION="0.0.0-ambient" KLT_VERSION="0.0.0-ambient" \
    "$@" "${sb}/scripts/setup-env.sh" 2>&1 )
}
run_signoff_check() { # run-signoff.sh --check on the pin sandbox, under a conflicting ambient KLT_VERSION
  env PATH="/usr/bin:/bin" KLT_VERSION="0.0.0-ambient" KLT="${STUB_KLT}" \
    STUB_KLT_VER="${CHECK_VER}" STUB_REPORT="${PIN_SB}/verification/signoff/tier-report.json" \
    "${PIN_SB}/verification/signoff/run-signoff.sh" --check 2>&1
}
pip_args() { # $1 = a package, $2 = a stub transcript; the pip argument(s) naming that package the stubs recorded in it, one per line
  printf '%s\n' "$2" | grep -E '^(python3|venv-python3) ' | grep -o -- "[^ ]*$1[^ ]*" | sort
}
ci_pip_cmd() { # $1 = requirement; the one command pin_env_ci_install (scripts/pin-env.sh) hands to python3, as the stub records it, each argument a token of its own
  printf 'python3 -m pip install --disable-pip-version-check %s' "$1"
}

CI_YML="${REPO_ROOT}/.github/workflows/ci.yml"
for installer in "${CI_INSTALLERS[@]}"; do
  bad="$(wiring_failures "${CI_YML}" "${installer}")"
  if [ -z "${bad}" ]; then
    ok "each of ci.yml jobs ${CI_JOBS[*]} invokes ${installer} exactly once"
  else
    no "each required ci.yml job invokes ${installer} exactly once" "${bad}"
  fi
done

# Regression: one fixed workflow fixture (never an edit of the real workflow,
# so a formatting change to ci.yml cannot make a control a no-op), with one job
# per command variant and, in each job, that variant's step for each installer.
# Read once per installer, the rejected jobs must be exactly the rejected
# variants: an accepted form that is flagged and a rejected form that passes
# both change the list. The KLT installer's steps in the `plain` and `none`
# jobs are swapped, so the two installers expect different lists and a parser
# that reads the wrong installer's lines fails.
fixture_step() { # $1 = installer, $2 = variant; that variant's step lines
  local inst="$1"
  case "$2" in
    plain)    printf '      - run: ./%s\n' "${inst}" ;;
    spaced)   printf '      - run:  ./%s\n' "${inst}" ;;
    quoted)   printf '      - run: "./%s"\n' "${inst}" ;;
    bare)     printf '      - run: %s\n' "${inst}" ;;
    block)    printf '      - name: Install (%s)\n        run: |\n            ./%s\n' "${inst}" "${inst}" ;;
    echo)     printf '      - run: echo ./%s\n' "${inst}" ;;
    twice)    printf '      - run: ./%s && ./%s\n' "${inst}" "${inst}" ;;
    twosteps) printf '      - run: ./%s\n      - run: ./%s\n' "${inst}" "${inst}" ;;
    envblock) printf '      - env:\n          INSTALLER: |\n            ./%s\n        run: echo "$INSTALLER"\n' "${inst}" ;;
    envinline) printf '      - env:\n          INSTALLER: ./%s\n        run: echo "$INSTALLER"\n' "${inst}" ;;
    comment)  printf '      # - run: ./%s\n      - run: true # ./%s\n' "${inst}" "${inst}" ;;
    none)     printf '      - run: echo hi\n' ;;
  esac
}
WIRING_ACCEPTED=(plain spaced quoted bare block)
WIRING_REJECTED=(echo twice twosteps envblock envinline comment none)
WIRING_FIXTURE="${SANDBOX}/ci-fixture.yml"
{ printf 'name: ci\non: [push]\njobs:\n'
  for v in "${WIRING_ACCEPTED[@]}" "${WIRING_REJECTED[@]}"; do
    printf '  %s:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n' "${v}"
    for installer in "${CI_INSTALLERS[@]}"; do
      form="${v}"
      if [ "${installer}" = "${KLT_INSTALLER}" ]; then
        case "${v}" in plain) form=none ;; none) form=plain ;; esac
      fi
      fixture_step "${installer}" "${form}"
    done
  done
} > "${WIRING_FIXTURE}"
for installer in "${CI_INSTALLERS[@]}"; do
  expected=("${WIRING_REJECTED[@]}")
  # The swapped KLT steps: job `plain` is rejected and job `none` is accepted.
  if [ "${installer}" = "${KLT_INSTALLER}" ]; then
    expected=(plain "${WIRING_REJECTED[@]:0:${#WIRING_REJECTED[@]}-1}")
  fi
  # The subshell swaps the required jobs for the fixture's variant jobs.
  w="$(CI_JOBS=("${WIRING_ACCEPTED[@]}" "${WIRING_REJECTED[@]}"); wiring_failures "${WIRING_FIXTURE}" "${installer}")"
  if [ "$(printf '%s\n' "${w}" | cut -d' ' -f1)" = "$(printf '%s\n' "${expected[@]}")" ]; then
    ok "wiring check accepts the ${WIRING_ACCEPTED[*]} forms of ${installer} and rejects the ${WIRING_REJECTED[*]} forms"
  else
    no "wiring check accepts the ${WIRING_ACCEPTED[*]} forms of ${installer} and rejects the ${WIRING_REJECTED[*]} forms" "got: ${w:-<pass>}"
  fi
done

out="$(run_installer "${COCOTB_INSTALLER}")"; rc=$?
if [ "${rc}" -eq 0 ] && [ "${out}" = "$(ci_pip_cmd "cocotb==${PINNED_COCOTB_VER}")" ]; then
  ok "${COCOTB_INSTALLER} (both CI jobs' install) exits 0 and its whole stub transcript is python3 -m pip install --disable-pip-version-check cocotb==${PINNED_COCOTB_VER} (COCOTB_VERSION from scripts/cocotb-pin.sh, ambient COCOTB_VERSION ignored)"
else
  no "${COCOTB_INSTALLER} exits 0 and its whole stub transcript is python3 -m pip install --disable-pip-version-check cocotb==${PINNED_COCOTB_VER}" \
    "exit ${rc}: $(printf '%s' "${out}" | tr '\n' '|')"
fi

# One run on the unmodified sandbox is the setup-env.sh baseline for both
# pins, so each of the two assertions on it -- the cocotb one here and the
# klt one after the cocotb bump case -- is made against the repo's pin files
# rather than against whatever a bump case left behind.
baseline_setup_out="$(run_setup_env)"; baseline_setup_rc=$?
if [ "${baseline_setup_rc}" -eq 1 ] && [ "$(pip_args cocotb "${baseline_setup_out}")" = "cocotb==${PINNED_COCOTB_VER}" ]; then
  ok "setup-env.sh installs cocotb at COCOTB_VERSION=${PINNED_COCOTB_VER} from scripts/cocotb-pin.sh"
else
  no "setup-env.sh installs cocotb at COCOTB_VERSION from scripts/cocotb-pin.sh" "exit ${baseline_setup_rc}: $(printf '%s' "${baseline_setup_out}" | tail -3 | tr '\n' '|')"
fi

# One bump case (issue #849). With every other sandbox pin file still the
# repo's copy after the bump -- checked, not assumed -- it is the one
# rewritten pin that the installer and setup-env.sh see moved, so the "only
# scripts/<pin>-pin.sh edited" the case reports is a verified finding. The
# pin file is put back as soon as both runs return, pass or fail, so no
# later case starts from a leftover bump and neither bump case depends on
# the other having run first.
pin_bump_case() { # $1 = shared CI installer, $2 = pin (klt|cocotb), $3 = pip package, $4 = variable, $5 = pinned release, $6 = bumped release
  local installer="$1" pin="$2" package="$3" var="$4" pinned="$5" bumped="$6"
  local other stale="" install_out install_rc setup_out setup_rc
  printf '%s="%s"\n' "${var}" "${bumped}" > "${PIN_SB}/scripts/${pin}-pin.sh"
  for other in "${PIN_SB}/scripts/"*-pin.sh; do
    [ "${other}" = "${PIN_SB}/scripts/${pin}-pin.sh" ] || cmp -s "${other}" "${REPO_ROOT}/scripts/${other##*/}" || stale="${stale} scripts/${other##*/}"
  done
  install_out="$(run_installer "${installer}")"; install_rc=$?
  setup_out="$(run_setup_env)"; setup_rc=$?
  cp "${REPO_ROOT}/scripts/${pin}-pin.sh" "${PIN_SB}/scripts/"
  if [ -z "${stale}" ] && [ "${install_rc}" -eq 0 ] && [ "$(pip_args "${package}" "${install_out}")" = "${package}==${bumped}" ] \
    && [ "${setup_rc}" -eq 1 ] && [ "$(pip_args "${package}" "${setup_out}")" = "${package}==${bumped}" ]; then
    ok "setup-env.sh and ${installer} track a ${var} bump (${pinned} -> ${bumped}, only scripts/${pin}-pin.sh edited)"
  else
    no "setup-env.sh and ${installer} track a ${var} bump" \
      "installer exit ${install_rc}, setup exit ${setup_rc}, other pin files not at baseline:${stale:- none}: $(printf '%s\n%s' "${install_out}" "${setup_out}" | tail -3 | tr '\n' '|')"
  fi
}

BUMPED_COCOTB_VER="99.${PINNED_COCOTB_VER}"
pin_bump_case "${COCOTB_INSTALLER}" cocotb cocotb COCOTB_VERSION "${PINNED_COCOTB_VER}" "${BUMPED_COCOTB_VER}"

echo "-- shared klt CI installer (scripts/install-klt.sh) --"

out="$(run_installer "${KLT_INSTALLER}")"; rc=$?
if [ "${rc}" -eq 0 ] && [ "${out}" = "$(printf '%s\nklt 0.0.0-stub' "$(ci_pip_cmd "klayout-tools==${PINNED_KLT_VER}")")" ]; then
  ok "${KLT_INSTALLER} (both CI jobs' install) exits 0 and its whole stub transcript is python3 -m pip install --disable-pip-version-check klayout-tools==${PINNED_KLT_VER}, then klt 0.0.0-stub (KLT_VERSION from scripts/klt-pin.sh, ambient KLT_VERSION ignored)"
else
  no "${KLT_INSTALLER} exits 0 and its whole stub transcript is python3 -m pip install --disable-pip-version-check klayout-tools==${PINNED_KLT_VER}, then klt 0.0.0-stub" \
    "exit ${rc}: $(printf '%s' "${out}" | tr '\n' '|')"
fi

if [ "${baseline_setup_rc}" -eq 1 ] && [ "$(pip_args klayout-tools "${baseline_setup_out}")" = "klayout-tools==${PINNED_KLT_VER}" ]; then
  ok "setup-env.sh installs klt at KLT_VERSION=${PINNED_KLT_VER} from scripts/klt-pin.sh"
else
  no "setup-env.sh installs klt at KLT_VERSION from scripts/klt-pin.sh" "exit ${baseline_setup_rc}: $(printf '%s' "${baseline_setup_out}" | tail -3 | tr '\n' '|')"
fi

BUMPED_KLT_VER="99.${PINNED_KLT_VER}"
pin_bump_case "${KLT_INSTALLER}" klt klayout-tools KLT_VERSION "${PINNED_KLT_VER}" "${BUMPED_KLT_VER}"

# Both installers install through pin_env_ci_install, the one CI pip step in
# scripts/pin-env.sh (issue #856), so pip's failure is the installer's: when
# pip refuses the install, each exits with pip's status -- 3 here, not the
# FATAL 1 of a broken pin -- after that one command and before anything else,
# klt's version probe included, runs.
for entry in "scripts/install-cocotb.sh cocotb==${PINNED_COCOTB_VER}" \
             "scripts/install-klt.sh klayout-tools==${PINNED_KLT_VER}"; do
  read -r installer requirement <<< "${entry}"
  # 3 is a status no FATAL path uses
  out="$(run_installer "${installer}" 3)"; rc=$?
  if [ "${rc}" -eq 3 ] && [ "${out}" = "$(ci_pip_cmd "${requirement}")" ]; then
    ok "${installer}: pip refuses the install -> exit 3 with only that one command recorded, nothing run after it"
  else
    no "${installer}: pip refuses the install -> exit 3 with only that one command recorded, nothing run after it" \
      "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
  fi
done

# Every entry point that reads a shared pin goes through one sourced helper,
# scripts/pin-env.sh (issue #636), so a broken pin file stops each of them the
# same way: exit 1, that one FATAL line and nothing else -- no stubbed tool
# runs -- even under a conflicting inherited version, which must be cleared
# rather than stand in for the pin. The signoff driver, the installers and
# setup-env.sh share the pin sandbox and keep their own stubs; the break, the
# expected line and the restoration are written here once for all of them. Each entry
# names "<entry point> <pin> <variable>" for every pin that entry point reads.
# break_pin <scripts dir> <klt|cocotb> <variable> <missing|unset|empty>: break
# the sandbox copy of that pin file that way, and print how to describe it
break_pin() {
  local file="$1/$2-pin.sh"
  case "$4" in
    missing)
      rm -f "${file}"
      printf 'is missing' ;;
    unset)
      grep -v "^$3=" "${REPO_ROOT}/scripts/$2-pin.sh" > "${file}"
      printf 'declares no %s' "$3" ;;
    empty)
      printf '%s=""\n' "$3" > "${file}"
      printf 'declares an empty %s' "$3" ;;
  esac
}
# pin_fatal <scripts dir> <klt|cocotb> <variable> <missing|unset|empty>: the one
# line an entry point prints, and nothing else, for that broken pin
pin_fatal() {
  case "$4" in
    missing) printf 'FATAL: missing shared %s pin file %s' "$2" "$1/$2-pin.sh" ;;
    *)       printf 'FATAL: %s did not define %s' "$1/$2-pin.sh" "$3" ;;
  esac
}
run_entry_point() { # $1 = a pin consumer, run through its own stubs under conflicting ambient pin variables
  case "$1" in
    "${SIGNOFF_ENTRY_POINT}") run_signoff_check ;;
    scripts/setup-env.sh)    run_setup_env ;;
    *)                       run_installer "$1" ;;
  esac
}
for entry in "${SIGNOFF_ENTRY_POINT} klt KLT_VERSION" \
             "scripts/install-klt.sh klt KLT_VERSION" \
             "scripts/install-cocotb.sh cocotb COCOTB_VERSION" \
             "scripts/setup-env.sh klt KLT_VERSION" \
             "scripts/setup-env.sh cocotb COCOTB_VERSION"; do
  read -r entry_point pin var <<< "${entry}"
  for fault in missing unset empty; do
    what="$(break_pin "${PIN_SB}/scripts" "${pin}" "${var}" "${fault}")"
    out="$(run_entry_point "${entry_point}")"; rc=$?
    if [ "${rc}" -eq 1 ] && [ "${out}" = "$(pin_fatal "${PIN_SB}/scripts" "${pin}" "${var}" "${fault}")" ]; then
      ok "${entry_point}: scripts/${pin}-pin.sh ${what} -> exit 1 before any tool with only its FATAL line (ambient ${var} ignored)"
    else
      no "${entry_point}: scripts/${pin}-pin.sh ${what} -> exit 1 before any tool with only its FATAL line" "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
    fi
    cp "${REPO_ROOT}/scripts/${pin}-pin.sh" "${PIN_SB}/scripts/"
  done
done

# The helper itself must travel with each of them: with scripts/pin-env.sh
# gone from the sandbox, each stops with exit 1 and says why.
for entry_point in "${PIN_ENTRY_POINTS[@]}"; do
  mv "${PIN_SB}/scripts/pin-env.sh" "${PIN_SB}/scripts/pin-env.sh.away"
  out="$(run_entry_point "${entry_point}")"; rc=$?
  mv "${PIN_SB}/scripts/pin-env.sh.away" "${PIN_SB}/scripts/pin-env.sh"
  if [ "${rc}" -eq 1 ] && printf '%s' "${out}" | grep -q 'must travel with this script'; then
    ok "${entry_point}: missing scripts/pin-env.sh -> exit 1 and says why"
  else
    no "${entry_point}: missing scripts/pin-env.sh -> exit 1 and says why" "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
  fi
done

echo "-- setup-env.sh pip retry hint --"

# When one of setup-env.sh's package installs fails it prints a command to
# re-run for pip's own diagnostics (issue #692). That command has to reproduce
# the failed install: the venv's own interpreter (`VENV_PY -m pip`), the same
# exact requirements, only `--quiet` dropped (issue #884). The hint is executed
# here rather than pattern-matched, so what is compared is what an operator
# pasting it would actually run. The sandbox path contains a space, so an
# unescaped interpreter path cannot pass, and a backslash, so neither can an
# escaped one that is printed through something that expands backslashes again
# (the xpg_echo case below). The sandbox venv's interpreter is the only
# executable in its bin: a setup-env.sh that reached for a pip launcher would
# stop on a missing file instead. The stub reports its own path, so some other
# interpreter cannot stand in for the venv's, and its argument count, so the
# requirements cannot arrive joined into one argument: the space-joined line it
# prints would read the same either way.
RETRY_SB="${SANDBOX}/retry\\path repo"
RETRY_PY="${RETRY_SB}/.venv/bin/python3"
PINNED_CIEL_VER="$(sed -n 's/^CIEL_VERSION="\(.*\)"$/\1/p' "${REPO_ROOT}/scripts/setup-env.sh")"
PINNED_YOWASP_VER="$(sed -n 's/^YOWASP_YOSYS_VERSION="\(.*\)"$/\1/p' "${REPO_ROOT}/scripts/setup-env.sh")"
mkdir -p "${RETRY_SB}/scripts" "${RETRY_SB}/.venv/bin"
cp "${REPO_ROOT}/scripts/setup-env.sh" "${REPO_ROOT}/scripts/pin-env.sh" "${RETRY_SB}/scripts/"
cp -R "${PIN_SB}/stub-bin" "${RETRY_SB}/"
retry_python_stub() { # $1 = the package whose pip install the stub refuses (exit 1); every other invocation is transcribed and succeeds
  sed "s/@REFUSED@/$1/" <<'EOF' > "${RETRY_PY}"
#!/bin/sh
printf 'python3[%s] %d args:' "$0" "$#"
printf ' %s' "$@"
printf '\n'
case " $* " in *" @REFUSED@=="*) exit 1 ;; esac
exit 0
EOF
  chmod +x "${RETRY_PY}"
}
venv_python_call() { # $... = one invocation of the venv's interpreter; the line the stub prints for it
  printf 'python3[%s] %d args:' "${RETRY_PY}" "$#"
  printf ' %s' "$@"
  printf '\n'
}
venv_python_calls() { # $1 = a setup-env.sh run's output; every invocation of the venv's interpreter it shows, in order -- the lines that are the stub's transcript, not a message quoting one
  local line
  while IFS= read -r line; do
    case "${line}" in "python3[${RETRY_PY}] "*) printf '%s\n' "${line}" ;; esac
  done <<< "$1"
}
capture_retry_run() { # $... = as for run_setup_env after the sandbox; runs setup-env.sh once in the retry sandbox, leaving its output in RETRY_OUT and its exit status in RETRY_RC
  RETRY_OUT="$(run_setup_env "${RETRY_SB}" "$@")"; RETRY_RC=$?
}
check_venv_python_calls() { # $1 = case label, $2 = a setup-env.sh run's output, $3... = the invocations of the venv's interpreter that run must show, in order and no others, each as the stub transcribes it
  local label="$1" out="$2" got want; shift 2
  want="$(printf '%s\n' "$@")"
  got="$(venv_python_calls "${out}")"
  if [ "${got}" = "${want}" ]; then
    ok "setup-env.sh (${label}) reaches pip only as the venv's Python -m pip, launcher or no launcher"
  else
    no "setup-env.sh (${label}) reaches pip only as the venv's Python -m pip, launcher or no launcher" \
      "got: $(printf '%s' "${got}" | tr '\n' '|') | want: $(printf '%s' "${want}" | tr '\n' '|')"
  fi
}
check_retry_hint() { # $1 = case label, $2 = the package whose install the sandbox stub refuses (the install under test), $3 = that setup-env.sh run's output, $4 = its exit status, $5... = that install's exact requirements, one per argument
  local label="$1" refused="$2" out="$3" rc="$4" reqs quiet_line retry_line install_line retry_cmd retry_out retry_rc
  shift 4
  reqs="$*"
  # What the stub transcribes when setup-env.sh runs the install (--quiet, so
  # pip's diagnostics are hidden) and when the printed retry re-runs it.
  quiet_line="$(venv_python_call -m pip install --quiet "$@")"
  retry_line="$(venv_python_call -m pip install "$@")"
  install_line="$(venv_python_calls "${out}" | grep -F -- "${refused}==")"
  if [ "${rc}" -eq 1 ] && [ "${install_line}" = "${quiet_line}" ]; then
    ok "setup-env.sh (${label}) quietly installs exactly ${reqs} with the venv's Python -m pip and exits 1 when that fails"
  else
    no "setup-env.sh (${label}) quietly installs exactly ${reqs} with the venv's Python -m pip and exits 1 when that fails" \
      "exit ${rc}, install: ${install_line:-<none>}"
  fi
  # The command is the line the script prints right after its "re-run" pointer.
  retry_cmd="$(printf '%s\n' "${out}" | awk 'hint { print; exit } /re-run with the venv/ { hint = 1 }')"
  retry_out="$(cd "${SANDBOX}" && env -i PATH="/usr/bin:/bin" bash -c "${retry_cmd}" 2>&1)"; retry_rc=$?
  if [ -n "${retry_cmd}" ] && [ "${retry_rc}" -eq 1 ] && [ "${retry_out}" = "${retry_line}" ]; then
    ok "setup-env.sh (${label}) prints a retry command that re-runs that install with the venv's Python and the same requirements, minus --quiet"
  else
    no "setup-env.sh (${label}) prints a retry command that re-runs that install with the venv's Python and the same requirements, minus --quiet" \
      "printed: ${retry_cmd:-<none>} | ran as (exit ${retry_rc}): ${retry_out:-<no output>}"
  fi
}
cp "${KLT_PIN_FILE}" "${COCOTB_PIN_FILE}" "${RETRY_SB}/scripts/"
retry_python_stub klayout-tools
klt_reqs=("klayout-tools==${PINNED_KLT_VER}" "cocotb==${PINNED_COCOTB_VER}" "ciel==${PINNED_CIEL_VER}")
capture_retry_run
check_venv_python_calls "pinned releases" "${RETRY_OUT}" \
  "$(venv_python_call -m pip install --quiet --upgrade pip)" \
  "$(venv_python_call -m pip install --quiet "${klt_reqs[@]}")"
check_retry_hint "pinned releases" klayout-tools "${RETRY_OUT}" "${RETRY_RC}" "${klt_reqs[@]}"
# The same install with the script's `echo` expanding backslash escapes
# (bash's `xpg_echo`: on by an exported BASHOPTS, or in a bash built with it as
# the default). %q's escaping has to reach the terminal as %q produced it; an
# `echo` that halves the path's doubled backslash prints a command naming an
# interpreter that does not exist.
capture_retry_run bash -O xpg_echo
check_retry_hint "pinned releases, xpg_echo on" klayout-tools "${RETRY_OUT}" "${RETRY_RC}" "${klt_reqs[@]}"
# The second install, the pinned Yosys wheel, prints its retry the same way.
retry_python_stub yowasp-yosys
yowasp_reqs=("yowasp-yosys==${PINNED_YOWASP_VER}")
capture_retry_run
check_venv_python_calls "pinned Yosys wheel" "${RETRY_OUT}" \
  "$(venv_python_call -m pip install --quiet --upgrade pip)" \
  "$(venv_python_call -m pip install --quiet "${klt_reqs[@]}")" \
  "$(venv_python_call -m pip install --quiet "${yowasp_reqs[@]}")"
check_retry_hint "pinned Yosys wheel" yowasp-yosys "${RETRY_OUT}" "${RETRY_RC}" "${yowasp_reqs[@]}"
capture_retry_run bash -O xpg_echo
check_retry_hint "pinned Yosys wheel, xpg_echo on" yowasp-yosys "${RETRY_OUT}" "${RETRY_RC}" "${yowasp_reqs[@]}"
retry_python_stub klayout-tools
printf 'KLT_VERSION="%s"\n' "${BUMPED_KLT_VER}" > "${RETRY_SB}/scripts/klt-pin.sh"
printf 'COCOTB_VERSION="%s"\n' "${BUMPED_COCOTB_VER}" > "${RETRY_SB}/scripts/cocotb-pin.sh"
capture_retry_run
check_retry_hint "both pin files bumped" klayout-tools "${RETRY_OUT}" "${RETRY_RC}" \
  "klayout-tools==${BUMPED_KLT_VER}" "cocotb==${BUMPED_COCOTB_VER}" "ciel==${PINNED_CIEL_VER}"

echo "-- setup-env.sh PDK fetch and its retry hint --"

# The PDK stage's manual retry has to be the fetch that failed: the same
# executable and the same arguments, word for word (issue #1017). The retry
# sandbox is reused, so the venv and the default PDK root (under HOME) both
# carry its space and backslash. Every install now succeeds, and the stub
# answers the Yosys identity probe with the pinned digest, so setup-env.sh
# reaches the fetch. The ciel stub records its argv, one word per line.
PINNED_WASM_SHA="$(sed -n 's/^YOWASP_YOSYS_WASM_SHA256="\(.*\)"$/\1/p' "${REPO_ROOT}/scripts/setup-env.sh")"
PINNED_PDK_REV="$(sed -n 's/^CIEL_SKY130_VERSION="\(.*\)"$/\1/p' "${REPO_ROOT}/scripts/setup-env.sh")"
PINNED_PDK_FAMILY="$(sed -n 's/^CIEL_PDK_FAMILY="\(.*\)"$/\1/p' "${REPO_ROOT}/scripts/setup-env.sh")"
CIEL_LOG="${SANDBOX}/ciel-argv"
cat > "${RETRY_PY}" <<EOF
#!/bin/sh
if [ "\${1:-}" = "-" ]; then
  cat >/dev/null
  printf 'OK\tstub.wasm\t%s\n' '${PINNED_WASM_SHA}'
fi
exit 0
EOF
printf '#!/bin/sh\necho "Yosys stub"\n' > "${RETRY_SB}/.venv/bin/yowasp-yosys"
chmod +x "${RETRY_PY}" "${RETRY_SB}/.venv/bin/yowasp-yosys"
ciel_stub() { # $1 = exit status, $2... = shell commands run before exiting
  local rc="$1"; shift
  {
    printf '#!/bin/sh\n'
    printf '{ printf "%%s\\n" "$0" "$@"; } > "%s"\n' "${CIEL_LOG}"
    printf '%s\n' "$@"
    printf 'exit %s\n' "${rc}"
  } > "${RETRY_SB}/.venv/bin/ciel"
  chmod +x "${RETRY_SB}/.venv/bin/ciel"
}
want_ciel_argv="$(printf '%s\n' "${RETRY_SB}/.venv/bin/ciel" enable \
  --pdk-root "${RETRY_SB}/.ciel" --pdk-family "${PINNED_PDK_FAMILY}" \
  -l sky130_fd_pr -l sky130_fd_sc_hd "${PINNED_PDK_REV}")"

ciel_stub 23
for xpg in off on; do
  : > "${CIEL_LOG}"
  if [ "${xpg}" = on ]; then capture_retry_run bash -O xpg_echo; else capture_retry_run; fi
  first_argv="$(cat "${CIEL_LOG}")"
  retry_cmd="$(printf '%s\n' "${RETRY_OUT}" | awk 'hint { print; exit } /or run manually:/ { hint = 1 }')"
  : > "${CIEL_LOG}"
  ( cd "${SANDBOX}" && env -i PATH="/usr/bin:/bin" bash -c "${retry_cmd}" ) >/dev/null 2>&1; retry_rc=$?
  retry_argv="$(cat "${CIEL_LOG}")"
  if [ "${RETRY_RC}" -eq 1 ] && [ "${first_argv}" = "${want_ciel_argv}" ] &&
     [ "${retry_rc}" -eq 23 ] && [ "${retry_argv}" = "${first_argv}" ]; then
    ok "setup-env.sh (xpg_echo ${xpg}) exits 1 on a failed PDK fetch and prints a retry that re-runs it word for word"
  else
    no "setup-env.sh (xpg_echo ${xpg}) exits 1 on a failed PDK fetch and prints a retry that re-runs it word for word" \
      "exit ${RETRY_RC}, retry exit ${retry_rc}, printed: ${retry_cmd:-<none>} | fetched with: $(printf '%s' "${first_argv}" | tr '\n' '|') | retried with: $(printf '%s' "${retry_argv}" | tr '\n' '|')"
  fi
done

# A fetch that succeeds is still checked against the pin. Each case gets its own
# PDK root, and its stub builds the tree under the --pdk-root it was handed ($3).
check_pdk_tree() { # $1 = case label, $2 = PDK root name, $3 = text the output must contain, $4... = shell commands the succeeding ciel stub runs
  local label="$1" root="${SANDBOX}/$2" want_text="$3"; shift 3
  ciel_stub 0 "$@"
  capture_retry_run "PDK_ROOT=${root}"
  # The exit status also reflects the later tool probes, so a good tree is
  # judged by its message alone.
  if printf '%s' "${RETRY_OUT}" | grep -qF -- "${want_text}" &&
     { [ "${want_text#sky130A ready}" != "${want_text}" ] || [ "${RETRY_RC}" -eq 1 ]; }; then
    ok "setup-env.sh (${label}) is reported after a successful fetch"
  else
    no "setup-env.sh (${label}) is reported after a successful fetch" \
      "exit ${RETRY_RC}: $(printf '%s' "${RETRY_OUT}" | tail -8 | tr '\n' '|')"
  fi
}
make_cells='mkdir -p "$3/sky130A/libs.ref/sky130_fd_sc_hd"'
write_pin="echo 'open_pdks ${PINNED_PDK_REV}' > \"\$3/sky130A/SOURCES\""
check_pdk_tree "no SOURCES" pdk-no-sources 'SOURCES not found' "${make_cells}"
check_pdk_tree "wrong PDK revision" pdk-wrong-rev 'PDK revision mismatch' "${make_cells}" \
  'echo "open_pdks 0000000" > "$3/sky130A/SOURCES"'
check_pdk_tree "no standard cells" pdk-no-cells 'standard-cell library is required' \
  'mkdir -p "$3/sky130A"' "${write_pin}"
check_pdk_tree "pinned tree" pdk-good 'sky130A ready under' "${make_cells}" "${write_pin}"

echo "-- this suite's own sandbox --"

# Re-run this suite with a failing mktemp, from a disposable directory: it must
# stop with that directory intact. The child skips this check, so a lost guard
# cannot recurse.
if [ -z "${DESIGN_ENV_SUITE_CHILD:-}" ]; then
  mkdir -p "${SANDBOX}/no-mktemp/bin" "${SANDBOX}/no-mktemp/cwd"
  printf '#!/bin/sh\nexit 1\n' > "${SANDBOX}/no-mktemp/bin/mktemp"
  chmod +x "${SANDBOX}/no-mktemp/bin/mktemp"
  : > "${SANDBOX}/no-mktemp/cwd/sentinel"
  child="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/$(basename "${BASH_SOURCE[0]}")"
  ( cd "${SANDBOX}/no-mktemp/cwd" &&
      DESIGN_ENV_SUITE_CHILD=1 REPO_ROOT="${REPO_ROOT}" \
      PATH="${SANDBOX}/no-mktemp/bin:${PATH}" bash "${child}" ) >/dev/null 2>&1
  rc=$?
  if [ "${rc}" -ne 0 ] && [ -f "${SANDBOX}/no-mktemp/cwd/sentinel" ]; then
    ok "a failed mktemp exits nonzero and leaves the caller's directory alone"
  else
    no "a failed mktemp exits nonzero and leaves the caller's directory alone" \
      "exit ${rc}; sentinel $([ -f "${SANDBOX}/no-mktemp/cwd/sentinel" ] && echo kept || echo DELETED)"
  fi
fi

echo
printf '%d passed, %d failed\n' "${PASS}" "${FAIL}"
[ "${FAIL}" -eq 0 ]
