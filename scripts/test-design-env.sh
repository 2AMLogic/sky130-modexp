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
    . "$1"
    "$2"
    printf "DESIGN=%s KLT=%s" "${DESIGN:-}" "${KLT:-}"
  ' bash "${HELPER}" "${fn}" 2>/dev/null)"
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
mkdir -p "${R}/scripts" "${R}/rtl" "${R}/.venv/bin" "${R}/bin"
cp "${HELPER}" "${R}/scripts/design-env.sh"
: > "${R}/rtl/widget.v"
printf '#!/bin/sh\necho "STUB-venv"\nexit 0\n' > "${R}/.venv/bin/klt"
printf '#!/bin/sh\necho "STUB-path"\nexit 0\n' > "${R}/bin/klt"
cat > "${R}/bin/klt-pinned" <<'STUB'
#!/bin/sh
[ "$1" = place-and-route ] && [ "$3" = --format ] && [ "$4" = json ] || exit 1
cat "$2"
STUB
chmod +x "${R}/.venv/bin/klt" "${R}/bin/klt" "${R}/bin/klt-pinned"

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

echo "-- the runners agree (the drift issue #337 found) --"

# All runners answer an unresolvable design with the SAME exit code. Before the
# consolidation, run-gate-level-sim.sh said 1 while the other two said 2.
# The missing-design and missing-helper checks below both walk this list.
runners=(
  flow/run-par.sh
  flow/run-corner-sweep.sh
  verification/gate-level/run-gate-level-sim.sh
)
mkdir -p "${SANDBOX}/nodesign/rtl" "${SANDBOX}/nodesign/scripts"
cp "${HELPER}" "${SANDBOX}/nodesign/scripts/design-env.sh"
for runner in "${runners[@]}"; do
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
for runner in "${runners[@]}"; do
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
mkdir -p "${GL}/scripts" "${GL}/rtl" "${GL}/.venv/bin" "${GL}/bin" "${GLV}"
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
  exit 7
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
# The two installed PDK trees the replies name: a path with a space, and one with a space and a
# newline. Built once; the runner only reads them.
GL_LIBS_SPACE="${GL}/pdk libs"
GL_LIBS_NEWLINE="${GL}/pdk libs"$'\n'"ref"
make_pdk "${GL_LIBS_SPACE}"
make_pdk "${GL_LIBS_NEWLINE}"
# run_gate_level <reply file> <klt pdk find exit> [runner options...]: the
# sandbox's run-gate-level-sim.sh against the stubs, on a fresh scratch directory holding its
# stdout and stderr and the stubs' logs. TMPDIR is a subdirectory of it, so a record file the
# runner forgot to remove would show up there.
run_gate_level() {
  local reply="$1" pdk_rc="$2"; shift 2
  rm -rf "${GL}/scratch"
  mkdir -p "${GL}/scratch/tmp"
  rm -f "${GLV}/pdk-primitives.v" "${GLV}/pdk-sky130_fd_sc_hd.v" "${GLV}/gadget_post_route.v"
  env -u REPO_ROOT -u DESIGN -u KLT PATH="/usr/bin:/bin" KLT="${GL}/bin/klt" TMPDIR="${GL}/scratch/tmp" \
    STUB_LOG="${GL}/scratch" STUB_REPLY="${reply}" STUB_PDK_RC="${pdk_rc}" \
    "${GLV}/run-gate-level-sim.sh" "$@" > "${GL}/scratch/stdout" 2> "${GL}/scratch/stderr"
}
# gl_diff <what> <got> <wanted>: adds "what is <got>, wanted <wanted>" to the caller's why
# unless the two are equal
gl_diff() {
  [ "$2" = "$3" ] || why="${why:+${why}; }$1 is $(printf '%q' "$2"), wanted $(printf '%q' "$3")"
}
# expect_gate_level_runs <label> <reply file> <libs.ref> <format> [runner options...]: a usable
# reply carries the runner through to the simulator -- exit 7, the simulator stub's own status
# -- with the path intact, after exactly one decode, with the netlist regenerated
expect_gate_level_runs() {
  local label="$1" reply="$2" libs_ref="$3" format="$4" rc why
  shift 4
  run_gate_level "${reply}" 0 "$@"; rc=$?
  why=""
  [ "${rc}" -eq 7 ] || why="exit ${rc}, wanted 7"
  gl_diff "stdout" "$(cat "${GL}/scratch/stdout")" "== resolving sky130A PDK ==
  libs.ref: ${libs_ref}
  version:  stub v1
  linked pdk-primitives.v, pdk-sky130_fd_sc_hd.v

== regenerating gadget_post_route.v from the layout extraction ==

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
  run_gate_level "${reply}" "${pdk_rc}"; rc=$?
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

# The generated `klt pdk find` reports, written in one interpreter run: the two
# usable ones (reply-space.json, reply-newline.json), the one with no version,
# and one per field and character Bash cannot be handed intact. The text ahead
# of each bad character names the installed PDK tree, so a truncated path would
# be linked.
python3 - "${GL}" "${GL_LIBS_SPACE}" "${GL_LIBS_NEWLINE}" <<'PY'
import json
import sys
from pathlib import Path

out, space, newline = Path(sys.argv[1]), sys.argv[2], sys.argv[3]


def write(name, libs_ref, version="stub v1"):
    report = {"assets": {"libs_ref": libs_ref}}
    if version is not None:
        report["version"] = version
    (out / name).write_text(json.dumps(report))


write("reply-space.json", space)
write("reply-newline.json", newline)
write("reply-no-version.json", space, version=None)
for kind, char in (("NUL", "\0"), ("surrogate", "\ud800")):
    write(f"reply-libs_ref-{kind}.json", space + char + "suffix")
    write(f"reply-version-{kind}.json", space, "stub v1" + char + "suffix")
PY

# The reply the issue found: a usable library path and no version. The PDK
# tree exists, so only the reply can be what stops the runner.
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
# A field Bash cannot be handed intact.
for bad in 'libs_ref NUL' 'version NUL' 'libs_ref surrogate' 'version surrogate'; do
  read -r field kind <<< "${bad}"
  name="${field}"
  [ "${field}" = version ] || name="assets.${field}"
  expect_gate_level_stops "run-gate-level-sim.sh: a reply with a ${kind} in ${name}" \
    "${GL}/reply-${field}-${kind}.json" 0 \
    'FATAL: `klt pdk find --pdk sky130A` did not resolve a PDK: the report has a `'"${name}"'` the shell cannot be handed intact -- run ./scripts/setup-env.sh.'
done
# A failed lookup keeps its own message, with klt's diagnosis passing through.
# The reply is the usable one, so only the exit status can be what stops the
# runner.
expect_gate_level_stops "run-gate-level-sim.sh: a failed klt pdk find" \
  "${GL}/reply-space.json" 1 "stub klt: no install provides sky130A
FATAL: 'klt pdk find --pdk sky130A' failed -- run ./scripts/setup-env.sh."

# A usable reply: the decoded path, spaces and newlines included, is what the
# file checks, the links and the regeneration use, and the run ends with the
# simulator's own exit status.
expect_gate_level_runs "run-gate-level-sim.sh: a reply whose libs.ref has a space" \
  "${GL}/reply-space.json" "${GL_LIBS_SPACE}" json
expect_gate_level_runs "run-gate-level-sim.sh --format=text: a reply whose libs.ref has a space and a newline" \
  "${GL}/reply-newline.json" "${GL_LIBS_NEWLINE}" text --format=text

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

run_signoff_check() { # run-signoff.sh --check on the pin sandbox; $1 = the version the klt stub reports, $2... = words `env` gets ahead of the script, e.g. `-u KLT_VERSION`
  local stub_ver="$1"
  shift
  env "$@" PATH="/usr/bin:/bin" KLT="${STUB_KLT}" \
    STUB_KLT_VER="${stub_ver}" STUB_REPORT="${PIN_SB}/verification/signoff/tier-report.json" \
    "${PIN_SB}/verification/signoff/run-signoff.sh" --check 2>&1
}

out="$(run_signoff_check "${CHECK_VER}" -u KLT_VERSION)"
rc=$?
if [ "${rc}" -eq 0 ] && printf '%s' "${out}" | grep -q 'OK: committed tier-report.json matches'; then
  ok "run-signoff.sh --check passes for pinned release ${CHECK_VER} without PDK/simulator"
else
  no "run-signoff.sh --check passes for pinned release ${CHECK_VER} without PDK/simulator" "exit ${rc}: ${out}"
fi

out="$(run_signoff_check "${CHECK_VER}.dev1+gdeadbeef" -u KLT_VERSION)"
rc=$?
if [ "${rc}" -eq 1 ] && printf '%s' "${out}" | grep -q "pinned to klayout-tools==${CHECK_VER}"; then
  ok "run-signoff.sh --check rejects a dev build"
else
  no "run-signoff.sh --check rejects a dev build" "exit ${rc}: ${out}"
fi

echo "-- shared cocotb pin (scripts/cocotb-pin.sh) --"

COCOTB_PIN_FILE="${REPO_ROOT}/scripts/cocotb-pin.sh"
expect_pin "${COCOTB_PIN_FILE}" COCOTB_VERSION PINNED_COCOTB_VER

# Pin-bump proof for every executable cocotb and klt install (issues #558,
# #582, #596): setup-env.sh and the two shared CI installers,
# scripts/install-cocotb.sh and scripts/install-klt.sh, run against a sandbox
# copy of the pin files and of the one pin helper they source,
# scripts/pin-env.sh, with stubbed python3/klt that install nothing and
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
  -c) exit 0 ;;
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
# do not matter. The required jobs (the arguments, in that order) are tallied in the
# same pass and reported from the END block. awk exits non-zero without running
# END when it cannot open the workflow, so that is reported too rather than
# read as "no failures".
wiring_failures() { # $1 = workflow file, $2 = installer, $3... = required jobs; prints each required job whose installer call is not exactly one plain command
  local out rc
  out="$(awk -v inst="$2" -v jobs="${*:3}" '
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
run_setup_env() { # setup-env.sh up to its first package install (the stub pip refuses it), under the same conflicting ambient pin variables; $1 = sandbox repo, $2... = words `env` gets ahead of the script, e.g. `bash -O <option>` to run it with a shell option set (default: none, the script's own shebang)
  local sb="$1"
  shift
  ( cd "${sb}" && env -i PATH="${sb}/stub-bin:/usr/bin:/bin" HOME="${sb}" \
    COCOTB_VERSION="0.0.0-ambient" KLT_VERSION="0.0.0-ambient" \
    "$@" "${sb}/scripts/setup-env.sh" 2>&1 )
}
pip_args() { # $1 = a package, $2 = a stub transcript; the pip argument(s) naming that package the stubs recorded in it, one per line
  printf '%s\n' "$2" | awk -v package="$1" '
    /^(python3|venv-python3) / { n = split($0, arg, "[ ]"); for (i = 1; i <= n; i++) if (index(arg[i], package)) print arg[i] }'
}

CI_YML="${REPO_ROOT}/.github/workflows/ci.yml"
for installer in "${CI_INSTALLERS[@]}"; do
  bad="$(wiring_failures "${CI_YML}" "${installer}" "${CI_JOBS[@]}")"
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
# Cases rejected for both installers; `none` is apart because of the swap.
WIRING_REJECTED=(echo twice twosteps envblock envinline comment)
WIRING_JOBS=(plain spaced quoted bare block "${WIRING_REJECTED[@]}" none)
WIRING_FIXTURE="${SANDBOX}/ci-fixture.yml"
{ printf 'name: ci\non: [push]\njobs:\n'
  for v in "${WIRING_JOBS[@]}"; do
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
  expected=("${WIRING_REJECTED[@]}" none)
  # The swapped KLT steps: job `plain` is rejected and job `none` is accepted.
  if [ "${installer}" = "${KLT_INSTALLER}" ]; then
    expected=(plain "${WIRING_REJECTED[@]}")
  fi
  w="$(wiring_failures "${WIRING_FIXTURE}" "${installer}" "${WIRING_JOBS[@]}")"
  if [ "$(printf '%s\n' "${w}" | cut -d' ' -f1)" = "$(printf '%s\n' "${expected[@]}")" ]; then
    ok "wiring check of ${installer} rejects exactly the fixture jobs ${expected[*]}"
  else
    no "wiring check of ${installer} rejects exactly the fixture jobs ${expected[*]}" "got: ${w:-<pass>}"
  fi
done

# One bump case (issue #849). With every other sandbox pin file still the
# repo's copy after the bump -- checked, not assumed -- it is the one
# rewritten pin that the installer and setup-env.sh see moved, so the "only
# scripts/<pin>-pin.sh edited" the case reports is a verified finding. The
# klt case also runs the signoff check against the same bumped file, with its
# stub still reporting $CHECK_VER, and requires that release to be rejected.
# The pin file is put back as soon as the runs return, pass or fail, so no
# later case starts from a leftover bump and neither bump case depends on
# the other having run first.
pin_bump_case() { # $1 = shared CI installer, $2 = pin (klt|cocotb), $3 = pip package, $4 = variable, $5 = pinned release, $6 = bumped release
  local installer="$1" pin="$2" package="$3" var="$4" pinned="$5" bumped="$6"
  local other stale="" install_out install_rc setup_out setup_rc signoff_out signoff_rc signoff_name
  printf '%s="%s"\n' "${var}" "${bumped}" > "${PIN_SB}/scripts/${pin}-pin.sh"
  for other in "${PIN_SB}/scripts/"*-pin.sh; do
    [ "${other}" = "${PIN_SB}/scripts/${pin}-pin.sh" ] || cmp -s "${other}" "${REPO_ROOT}/scripts/${other##*/}" || stale="${stale} scripts/${other##*/}"
  done
  install_out="$(run_installer "${installer}")"; install_rc=$?
  setup_out="$(run_setup_env "${PIN_SB}")"; setup_rc=$?
  if [ "${pin}" = klt ]; then
    signoff_out="$(run_signoff_check "${CHECK_VER}" -u KLT_VERSION)"; signoff_rc=$?
  fi
  cp "${REPO_ROOT}/scripts/${pin}-pin.sh" "${PIN_SB}/scripts/"
  if [ -z "${stale}" ] && [ "${install_rc}" -eq 0 ] && [ "$(pip_args "${package}" "${install_out}")" = "${package}==${bumped}" ] \
    && [ "${setup_rc}" -eq 1 ] && [ "$(pip_args "${package}" "${setup_out}")" = "${package}==${bumped}" ]; then
    ok "setup-env.sh and ${installer} track a ${var} bump (${pinned} -> ${bumped}, only scripts/${pin}-pin.sh edited)"
  else
    no "setup-env.sh and ${installer} track a ${var} bump" \
      "installer exit ${install_rc}, setup exit ${setup_rc}, other pin files not at baseline:${stale:- none}: $(printf '%s\n%s' "${install_out}" "${setup_out}" | tail -3 | tr '\n' '|')"
  fi
  [ "${pin}" = klt ] || return 0
  signoff_name="run-signoff.sh --check tracks scripts/klt-pin.sh (rejects ${CHECK_VER} after pin bump to ${bumped})"
  if [ "${signoff_rc}" -eq 1 ] && printf '%s' "${signoff_out}" | grep -q "pinned to klayout-tools==${bumped}"; then
    ok "${signoff_name}"
  else
    no "${signoff_name}" "exit ${signoff_rc}: ${signoff_out}"
  fi
}

BUMPED_COCOTB_VER="99.${PINNED_COCOTB_VER}"
pin_bump_case "${COCOTB_INSTALLER}" cocotb cocotb COCOTB_VERSION "${PINNED_COCOTB_VER}" "${BUMPED_COCOTB_VER}"

echo "-- shared klt CI installer (scripts/install-klt.sh) --"

BUMPED_KLT_VER="99.${PINNED_KLT_VER}"
pin_bump_case "${KLT_INSTALLER}" klt klayout-tools KLT_VERSION "${PINNED_KLT_VER}" "${BUMPED_KLT_VER}"

# Both installers install through pin_env_ci_install, the one CI pip step in
# scripts/pin-env.sh (issue #856). On success each runs that one pip command,
# followed for klt alone by its version probe; the ambient pin variables
# run_installer sets are ignored. pip's failure is the installer's: when pip
# refuses the install, each exits with pip's status -- 3 here, not the FATAL 1
# of a broken pin -- after that one command and before anything else, klt's
# version probe included, runs.
for entry in "${COCOTB_INSTALLER} cocotb==${PINNED_COCOTB_VER}" \
             "${KLT_INSTALLER} klayout-tools==${PINNED_KLT_VER}"; do
  read -r installer requirement <<< "${entry}"
  pip_line="python3 -m pip install --disable-pip-version-check ${requirement}"
  transcript="${pip_line}"
  [ "${installer}" != "${KLT_INSTALLER}" ] || transcript+=$'\nklt 0.0.0-stub'
  out="$(run_installer "${installer}")"; rc=$?
  name="${installer} (both CI jobs' install) exits 0 and its whole stub transcript is ${transcript//$'\n'/, then } (pin from scripts/, ambient value ignored)"
  if [ "${rc}" -eq 0 ] && [ "${out}" = "${transcript}" ]; then
    ok "${name}"
  else
    no "${name}" "exit ${rc}: $(printf '%s' "${out}" | tr '\n' '|')"
  fi
  # 3 is a status no FATAL path uses
  out="$(run_installer "${installer}" 3)"; rc=$?
  name="${installer}: pip refuses the install -> exit 3 with only that one command recorded, nothing run after it"
  if [ "${rc}" -eq 3 ] && [ "${out}" = "${pip_line}" ]; then
    ok "${name}"
  else
    no "${name}" "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
  fi
done

# Every entry point that reads a shared pin goes through one sourced helper,
# scripts/pin-env.sh (issue #636), so a broken pin file stops each of them the
# same way: exit 1, that one FATAL line and nothing else -- no stubbed tool
# runs -- even under a conflicting inherited version, which must be cleared
# rather than stand in for the pin. The signoff driver, the installers and
# setup-env.sh share the pin sandbox and keep their own stubs. Each broken state
# of a pin is prepared once and every entry point that reads that pin is run
# against it; the pin is restored after its last fault.
run_entry_point() { # $1 = a pin consumer, run through its own stubs under conflicting ambient pin variables
  case "$1" in
    "${SIGNOFF_ENTRY_POINT}") run_signoff_check "${CHECK_VER}" KLT_VERSION="0.0.0-ambient" ;;
    scripts/setup-env.sh)    run_setup_env "${PIN_SB}" ;;
    *)                       run_installer "$1" ;;
  esac
}
broken_pin_cases() { # $1 = pin (klt|cocotb), $2 = variable, $3... = every entry point that reads that pin
  local pin="$1" var="$2" fault file what want entry_point out rc
  shift 2
  file="${PIN_SB}/scripts/${pin}-pin.sh"
  for fault in missing unset empty; do
    # break the sandbox copy that way; want is the one line an entry point
    # prints, and nothing else, for that broken pin
    want="FATAL: ${file} did not define ${var}"
    case "${fault}" in
      missing)
        rm -f "${file}"
        what="is missing"
        want="FATAL: missing shared ${pin} pin file ${file}" ;;
      unset)
        grep -v "^${var}=" "${REPO_ROOT}/scripts/${pin}-pin.sh" > "${file}"
        what="declares no ${var}" ;;
      empty)
        printf '%s=""\n' "${var}" > "${file}"
        what="declares an empty ${var}" ;;
    esac
    for entry_point in "$@"; do
      out="$(run_entry_point "${entry_point}")"; rc=$?
      if [ "${rc}" -eq 1 ] && [ "${out}" = "${want}" ]; then
        ok "${entry_point}: scripts/${pin}-pin.sh ${what} -> exit 1 before any tool with only its FATAL line (ambient ${var} ignored)"
      else
        no "${entry_point}: scripts/${pin}-pin.sh ${what} -> exit 1 before any tool with only its FATAL line" "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
      fi
    done
  done
  cp "${REPO_ROOT}/scripts/${pin}-pin.sh" "${PIN_SB}/scripts/"
}
KLT_PIN_CONSUMERS=("${SIGNOFF_ENTRY_POINT}" "${KLT_INSTALLER}" scripts/setup-env.sh)
COCOTB_PIN_CONSUMERS=("${COCOTB_INSTALLER}" scripts/setup-env.sh)
broken_pin_cases klt KLT_VERSION "${KLT_PIN_CONSUMERS[@]}"
broken_pin_cases cocotb COCOTB_VERSION "${COCOTB_PIN_CONSUMERS[@]}"

# The helper itself must travel with each of them: with scripts/pin-env.sh
# gone from the sandbox, each stops with exit 1 and says why.
mv "${PIN_SB}/scripts/pin-env.sh" "${PIN_SB}/scripts/pin-env.sh.away"
for entry_point in "${PIN_ENTRY_POINTS[@]}"; do
  out="$(run_entry_point "${entry_point}")"; rc=$?
  if [ "${rc}" -eq 1 ] && printf '%s' "${out}" | grep -q 'must travel with this script'; then
    ok "${entry_point}: missing scripts/pin-env.sh -> exit 1 and says why"
  else
    no "${entry_point}: missing scripts/pin-env.sh -> exit 1 and says why" "exit ${rc}: $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
  fi
done
mv "${PIN_SB}/scripts/pin-env.sh.away" "${PIN_SB}/scripts/pin-env.sh"

echo "-- setup-env.sh launcher selection --"

# The probe's exit status picks the interpreter: Python 3.6 through 3.13
# (issue #1274). PATH holds only the case's launcher stubs and a shared directory
# containing just `dirname`, so no host interpreter can be picked up. Each stub runs the probe it is handed on
# the real python3 with sys.version_info replaced by the stub's own version, so
# the verdict is setup-env.sh's version decision, not the stub's. `-m venv` is
# the first provisioning step (pip follows it): the stub records it and fails,
# which stops the script there. The record goes to fd 3, which check_launcher
# joins to the captured output, so a call setup-env.sh silences with its own
# redirections is still counted, and opens with a newline, so output left on an
# unterminated line cannot hide it. The stub compares the call with the expected
# one itself, argument by argument, so a split path cannot pass and the record's
# first line carries the verdict even when a path holds a newline. The sandbox
# path contains a space, so an unquoted expansion of the selected interpreter
# cannot pass, and a backslash, so neither can a mismatch report that expands
# it. REAL_PY is the interpreter itself, not
# `command -v python3`: that can be a shim whose shebang needs tools the
# stripped PATH does not have.
# The checkout staged here, with setup-env.sh and the files that travel with it,
# also serves the two retry sections below. The launcher cases never create its
# venv: their stubs exit on `-m venv`.
SETUP_SB="${SANDBOX}/setup\\tests repo"
LAUNCH_TRACE="launcher-stub-provision: "
REAL_PY="$(python3 -c 'import sys; print(sys.executable)')"
mkdir -p "${SETUP_SB}/scripts"
cp "${REPO_ROOT}/scripts/setup-env.sh" "${REPO_ROOT}/scripts/pin-env.sh" \
  "${KLT_PIN_FILE}" "${COCOTB_PIN_FILE}" "${SETUP_SB}/scripts/"
LAUNCH_TOOLS="${SETUP_SB}/tools"
mkdir "${LAUNCH_TOOLS}"
ln -s "$(command -v dirname)" "${LAUNCH_TOOLS}/dirname"
launcher_stub() { # $1 = path, $2 = version it reports (major.minor), or `broken` for a probe that always fails
  local probe
  if [ "$2" = broken ]; then
    probe='exit 1'
  else
    probe="exec \"${REAL_PY}\" -c 'import sys; sys.version_info = (${2%.*}, ${2#*.}, 0); exec(sys.argv[1])' \"\$2\""
  fi
  cat > "$1" <<EOF
#!/bin/sh
case "\${1:-}" in
  --version) echo "Python $2.0"; exit 0 ;;
  -c) ${probe} ;;
esac
if [ "\$#" -eq 3 ] && [ "\$0" = "\${LAUNCH_EXPECT_BIN}" ] && [ "\$1 \$2" = "-m venv" ] &&
  [ "\$3" = "\${LAUNCH_EXPECT_DIR}" ]; then
  printf '\\n%sexpected\\n' "${LAUNCH_TRACE}" >&3
else
  { printf '\\n%sunexpected:' "${LAUNCH_TRACE}"; printf ' [%s]' "\$0" "\$@"; printf '\\n'; } >&3
fi
exit 1
EOF
  chmod +x "$1"
}
check_launcher() { # $1 = case label, $2 = launcher setup must select (empty: none), $3... = name=version stubs, the only interpreters on PATH
  local label="$1" want="$2" bin spec out rc venv_calls picked_version="" good=0
  shift 2
  bin="$(mktemp -d "${SETUP_SB}/bin.XXXXXX")" || exit 1
  for spec in "$@"; do
    launcher_stub "${bin}/${spec%%=*}" "${spec#*=}"
    [ "${spec%%=*}" = "${want}" ] && picked_version="${spec#*=}"
  done
  out="$(cd "${SETUP_SB}" && env -i PATH="${bin}:${LAUNCH_TOOLS}" HOME="${SETUP_SB}" \
    LAUNCH_EXPECT_BIN="${bin}/${want}" LAUNCH_EXPECT_DIR="${SETUP_SB}/.venv" \
    "${BASH}" "${SETUP_SB}/scripts/setup-env.sh" 2>&1 3>&1)"; rc=$?
  venv_calls="$(printf '%s\n' "${out}" | sed -n "s/^${LAUNCH_TRACE}//p")"
  if [ -z "${want}" ]; then
    [ -z "${venv_calls}" ] &&
      printf '%s' "${out}" | grep -q 'FATAL: no Python <= 3.13 interpreter found' && good=1
  else
    [ "${venv_calls}" = expected ] &&
      printf '%s' "${out}" | grep -qF "python3: Python ${picked_version}.0 (${bin}/${want})" && good=1
  fi
  if [ "${rc}" -eq 1 ] && [ "${good}" -eq 1 ]; then
    ok "setup-env.sh ${label}"
  else
    no "setup-env.sh ${label}" "exit ${rc}, venv: ${venv_calls:-<none>} | $(printf '%s' "${out}" | tail -3 | tr '\n' '|')"
  fi
}
for version in 2.7 3.0 3.5 3.14 4.0; do
  check_launcher "rejects a lone Python ${version} before provisioning" "" "python3=${version}"
done
for version in 3.6 3.13; do
  check_launcher "selects a lone Python ${version}" python3 "python3=${version}"
done
check_launcher "selects the first compatible launcher after failed probes" python3.11 \
  python3.13=broken python3.12=3.14 python3.11=3.11 python3.10=3.10 python3=3.12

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
RETRY_PY="${SETUP_SB}/.venv/bin/python3"
# The five pins the fixtures below expect, read with the pin lint's own parser,
# so an assignment the lint accepts (with an inline comment, say) reads here as
# the same value. One value per line comes back, in the order named.
setup_pins="$(python3 - "${REPO_ROOT}" <<'PY'
import sys
from pathlib import Path

root = Path(sys.argv[1])
sys.path.insert(0, str(root / "verification"))
from check_pins import SCRIPT_REL, ParseError, parse_pin_block

try:
    pins = parse_pin_block((root / SCRIPT_REL).read_text(encoding="utf-8"))
except ParseError as exc:
    sys.exit(f"FATAL: {exc}")
names = (
    "CIEL_VERSION",
    "YOWASP_YOSYS_VERSION",
    "YOWASP_YOSYS_WASM_SHA256",
    "CIEL_SKY130_VERSION",
    "CIEL_PDK_FAMILY",
)
missing = [name for name in names if not pins.get(name)]
if missing:
    sys.exit(f"FATAL: {SCRIPT_REL}: no value for pin {', '.join(missing)}")
print(*(pins[name] for name in names), sep="\n")
PY
)" || exit 1
{
  IFS= read -r PINNED_CIEL_VER
  IFS= read -r PINNED_YOWASP_VER
  IFS= read -r PINNED_WASM_SHA
  IFS= read -r PINNED_PDK_REV
  IFS= read -r PINNED_PDK_FAMILY
} <<< "${setup_pins}"
mkdir -p "${SETUP_SB}/.venv/bin" "${SETUP_SB}/stub-bin"
cp "${PIN_SB}/stub-bin/python3" "${SETUP_SB}/stub-bin/"
# The venv's interpreter: every invocation is transcribed and succeeds, except
# a pip install naming the package in STUB_PIP_REFUSE, which exits 1. Each
# setup run and each replay of its printed retry selects that package itself.
cat > "${RETRY_PY}" <<'EOF'
#!/bin/sh
printf 'python3[%s] %d args:' "$0" "$#"
printf ' %s' "$@"
printf '\n'
case " $* " in *" ${STUB_PIP_REFUSE}=="*) exit 1 ;; esac
exit 0
EOF
chmod +x "${RETRY_PY}"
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
capture_retry_run() { # $... = as for run_setup_env after the sandbox; runs setup-env.sh once in the shared sandbox, leaving its output in RETRY_OUT and its exit status in RETRY_RC
  RETRY_OUT="$(run_setup_env "${SETUP_SB}" "$@")"; RETRY_RC=$?
}
printed_retry() { # $1 = literal text of the pointer line; prints the line RETRY_OUT shows right after its first occurrence
  awk -v marker="$1" 'hint { print; exit } index($0, marker) { hint = 1 }' <<< "${RETRY_OUT}"
}
capture_pip_run() { # $1 = the package whose install the sandbox stub refuses (the install under test), $2... = as for capture_retry_run; also leaves that package in RETRY_REFUSED and the run's venv interpreter lines in RETRY_CALLS
  RETRY_REFUSED="$1"; shift
  capture_retry_run "STUB_PIP_REFUSE=${RETRY_REFUSED}" "$@"
  RETRY_CALLS="$(venv_python_calls "${RETRY_OUT}")"
}
check_venv_python_calls() { # $1 = case label, $2... = the invocations of the venv's interpreter the captured run must show, in order and no others, each as the stub transcribes it
  local label="$1" want; shift
  want="$(printf '%s\n' "$@")"
  if [ "${RETRY_CALLS}" = "${want}" ]; then
    ok "setup-env.sh (${label}) reaches pip only as the venv's Python -m pip, launcher or no launcher"
  else
    no "setup-env.sh (${label}) reaches pip only as the venv's Python -m pip, launcher or no launcher" \
      "got: $(printf '%s' "${RETRY_CALLS}" | tr '\n' '|') | want: $(printf '%s' "${want}" | tr '\n' '|')"
  fi
}
check_retry_hint() { # $1 = case label, $2... = the refused install's exact requirements, one per argument; checks the captured run and replays its printed retry with the same refusal
  local label="$1" reqs quiet_line retry_line install_line retry_cmd retry_out retry_rc
  shift
  reqs="$*"
  # What the stub transcribes when setup-env.sh runs the install (--quiet, so
  # pip's diagnostics are hidden) and when the printed retry re-runs it.
  quiet_line="$(venv_python_call -m pip install --quiet "$@")"
  retry_line="$(venv_python_call -m pip install "$@")"
  install_line="$(printf '%s\n' "${RETRY_CALLS}" | grep -F -- "${RETRY_REFUSED}==")"
  if [ "${RETRY_RC}" -eq 1 ] && [ "${install_line}" = "${quiet_line}" ]; then
    ok "setup-env.sh (${label}) quietly installs exactly ${reqs} with the venv's Python -m pip and exits 1 when that fails"
  else
    no "setup-env.sh (${label}) quietly installs exactly ${reqs} with the venv's Python -m pip and exits 1 when that fails" \
      "exit ${RETRY_RC}, install: ${install_line:-<none>}"
  fi
  # The command is the line the script prints right after its "re-run" pointer.
  retry_cmd="$(printed_retry 're-run with the venv')"
  retry_out="$(cd "${SANDBOX}" && env -i PATH="/usr/bin:/bin" STUB_PIP_REFUSE="${RETRY_REFUSED}" bash -c "${retry_cmd}" 2>&1)"; retry_rc=$?
  if [ -n "${retry_cmd}" ] && [ "${retry_rc}" -eq 1 ] && [ "${retry_out}" = "${retry_line}" ]; then
    ok "setup-env.sh (${label}) prints a retry command that re-runs that install with the venv's Python and the same requirements, minus --quiet"
  else
    no "setup-env.sh (${label}) prints a retry command that re-runs that install with the venv's Python and the same requirements, minus --quiet" \
      "printed: ${retry_cmd:-<none>} | ran as (exit ${retry_rc}): ${retry_out:-<no output>}"
  fi
}
klt_reqs=("klayout-tools==${PINNED_KLT_VER}" "cocotb==${PINNED_COCOTB_VER}" "ciel==${PINNED_CIEL_VER}")
capture_pip_run klayout-tools
check_venv_python_calls "pinned releases" \
  "$(venv_python_call -m pip install --quiet --upgrade pip)" \
  "$(venv_python_call -m pip install --quiet "${klt_reqs[@]}")"
check_retry_hint "pinned releases" "${klt_reqs[@]}"
# The same install with the script's `echo` expanding backslash escapes
# (bash's `xpg_echo`: on by an exported BASHOPTS, or in a bash built with it as
# the default). %q's escaping has to reach the terminal as %q produced it; an
# `echo` that halves the path's doubled backslash prints a command naming an
# interpreter that does not exist.
capture_pip_run klayout-tools bash -O xpg_echo
check_retry_hint "pinned releases, xpg_echo on" "${klt_reqs[@]}"
# The second install, the pinned Yosys wheel, prints its retry the same way.
# One run, with xpg_echo on, supplies both the transcript and the retry.
yowasp_reqs=("yowasp-yosys==${PINNED_YOWASP_VER}")
capture_pip_run yowasp-yosys bash -O xpg_echo
check_venv_python_calls "pinned Yosys wheel" \
  "$(venv_python_call -m pip install --quiet --upgrade pip)" \
  "$(venv_python_call -m pip install --quiet "${klt_reqs[@]}")" \
  "$(venv_python_call -m pip install --quiet "${yowasp_reqs[@]}")"
check_retry_hint "pinned Yosys wheel, xpg_echo on" "${yowasp_reqs[@]}"
printf 'KLT_VERSION="%s"\n' "${BUMPED_KLT_VER}" > "${SETUP_SB}/scripts/klt-pin.sh"
printf 'COCOTB_VERSION="%s"\n' "${BUMPED_COCOTB_VER}" > "${SETUP_SB}/scripts/cocotb-pin.sh"
capture_pip_run klayout-tools
check_retry_hint "both pin files bumped" \
  "klayout-tools==${BUMPED_KLT_VER}" "cocotb==${BUMPED_COCOTB_VER}" "ciel==${PINNED_CIEL_VER}"

echo "-- setup-env.sh PDK fetch and its retry hint --"

# The PDK stage's manual retry has to be the fetch that failed: the same
# executable and the same arguments, word for word (issue #1017). The same
# checkout is reused, so the venv and the default PDK root (under HOME) both
# carry its space and backslash. Every install now succeeds, and the stub
# answers the Yosys identity probe with the pinned digest, so setup-env.sh
# reaches the fetch. The ciel stub records its argv, one word per line.
CIEL_LOG="${SANDBOX}/ciel-argv"
cat > "${RETRY_PY}" <<EOF
#!/bin/sh
if [ "\${1:-}" = "-" ]; then
  cat >/dev/null
  printf '%s stub.wasm\n' '${PINNED_WASM_SHA}'
fi
exit 0
EOF
printf '#!/bin/sh\necho "Yosys stub"\n' > "${SETUP_SB}/.venv/bin/yowasp-yosys"
chmod +x "${RETRY_PY}" "${SETUP_SB}/.venv/bin/yowasp-yosys"
ciel_stub() { # $1 = exit status, $2... = shell commands run before exiting
  local rc="$1"; shift
  {
    printf '#!/bin/sh\n'
    printf '{ printf "%%s\\n" "$0" "$@"; } > "%s"\n' "${CIEL_LOG}"
    printf '%s\n' "$@"
    printf 'exit %s\n' "${rc}"
  } > "${SETUP_SB}/.venv/bin/ciel"
  chmod +x "${SETUP_SB}/.venv/bin/ciel"
}
want_ciel_argv="$(printf '%s\n' "${SETUP_SB}/.venv/bin/ciel" enable \
  --pdk-root "${SETUP_SB}/.ciel" --pdk-family "${PINNED_PDK_FAMILY}" \
  -l sky130_fd_pr -l sky130_fd_sc_hd "${PINNED_PDK_REV}")"

ciel_stub 23
for xpg in off on; do
  : > "${CIEL_LOG}"
  if [ "${xpg}" = on ]; then capture_retry_run bash -O xpg_echo; else capture_retry_run; fi
  first_argv="$(cat "${CIEL_LOG}")"
  retry_cmd="$(printed_retry 'or run manually:')"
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

echo "-- setup-env.sh Yosys identity probe --"

# Every case below must stop the script, or reach its digest comparison, before
# the yosys link; the link the runs above made is removed so that shows.
rm -f "${SETUP_SB}/.venv/bin/yosys"

# The venv's interpreter now runs setup-env.sh's real probe, against the fake
# yowasp_yosys package under $FAKE_PKG. The alarm survives the exec and kills a
# probe that blocks opening a FIFO, so that regression fails instead of hanging.
REAL_PY="$(python3 -c 'import sys; print(sys.executable)')"
cat > "${RETRY_PY}" <<EOF
#!/bin/sh
[ "\${1:-}" = "-" ] || exit 0
PYTHONPATH="\${FAKE_PKG}" PYTHONDONTWRITEBYTECODE=1 exec "${REAL_PY}" -c 'import os, signal, sys
signal.alarm(30)
os.execv(sys.executable, [sys.executable, "-"])'
EOF
fake_pkg() { # $1 = directory to hold a fake yowasp_yosys package, $2 = its __init__.py source
  mkdir -p "$1/yowasp_yosys"
  printf '%s\n' "$2" > "$1/yowasp_yosys/__init__.py"
}
check_probe_rejects() { # $1 = case label, $2 = text the detail line must contain; judges the captured run
  local label="$1" detail
  detail="$(printf '%s\n' "${RETRY_OUT}" | grep '^  detail: .')"
  if [ "${RETRY_RC}" -eq 1 ] &&
     printf '%s' "${RETRY_OUT}" | grep -qF 'FATAL: could not locate the installed YoWASP Yosys' &&
     printf '%s' "${detail}" | grep -qF -- "$2" &&
     printf '%s' "${RETRY_OUT}" | grep -qF -- "-> remove ${SETUP_SB}/.venv and re-run" &&
     ! printf '%s' "${RETRY_OUT}" | grep -qE 'Traceback|\(matches pin\)' &&
     [ ! -e "${SETUP_SB}/.venv/bin/yosys" ] && [ ! -L "${SETUP_SB}/.venv/bin/yosys" ]; then
    ok "setup-env.sh (${label}) rejects the probe and exits 1"
  else
    no "setup-env.sh (${label}) rejects the probe and exits 1" \
      "exit ${RETRY_RC}: $(printf '%s' "${RETRY_OUT}" | tail -6 | tr '\n' '|')"
  fi
}

fake_pkg "${SANDBOX}/pkg-broken" 'raise ImportError("broken-fake-package")'
capture_retry_run "FAKE_PKG=${SANDBOX}/pkg-broken"
check_probe_rejects "failing import" 'broken-fake-package'

for kind in absent directory fifo; do
  fake_pkg "${SANDBOX}/pkg-${kind}" ''
  case "${kind}" in
    directory) mkdir "${SANDBOX}/pkg-${kind}/yowasp_yosys/yosys.wasm" ;;
    fifo) mkfifo "${SANDBOX}/pkg-${kind}/yowasp_yosys/yosys.wasm" ;;
  esac
  capture_retry_run "FAKE_PKG=${SANDBOX}/pkg-${kind}"
  check_probe_rejects "${kind} module" "no yosys.wasm at ${SANDBOX}/pkg-${kind}/yowasp_yosys/yosys.wasm"
done

# A real (empty) module under a path holding a space, a tab and a newline: the
# digest mismatch names it intact, with the empty input's sha256.
odd_pkg="${SANDBOX}/pkg odd"$'\t'"tab"$'\n'"line"
fake_pkg "${odd_pkg}" ''
: > "${odd_pkg}/yowasp_yosys/yosys.wasm"
capture_retry_run "FAKE_PKG=${odd_pkg}"
if [ "${RETRY_RC}" -eq 1 ] &&
   [[ "${RETRY_OUT}" == *"  module:   ${odd_pkg}/yowasp_yosys/yosys.wasm"$'\n'* ]] &&
   [[ "${RETRY_OUT}" == *"actual:   sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"$'\n'* ]]; then
  ok "setup-env.sh reports an unpinned module's digest and whitespace path intact"
else
  no "setup-env.sh reports an unpinned module's digest and whitespace path intact" \
    "exit ${RETRY_RC}: $(printf '%s' "${RETRY_OUT}" | tail -14 | tr '\n' '|')"
fi

# A path need not be valid UTF-8. C.UTF-8 is where a regex over it would fail;
# the strict handler is what stdout gets in locales such as en_US.UTF-8.
raw_pkg="${SANDBOX}/pkg-raw-"$'\xff'
fake_pkg "${raw_pkg}" ''
: > "${raw_pkg}/yowasp_yosys/yosys.wasm"
for io in utf-8:surrogateescape utf-8:strict; do
  capture_retry_run "FAKE_PKG=${raw_pkg}" LC_ALL=C.UTF-8 "PYTHONIOENCODING=${io}"
  if [ "${RETRY_RC}" -eq 1 ] &&
     printf '%s' "${RETRY_OUT}" | LC_ALL=C grep -qxF "  module:   ${raw_pkg}/yowasp_yosys/yosys.wasm" &&
     printf '%s' "${RETRY_OUT}" | LC_ALL=C grep -qF "actual:   sha256:e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"; then
    ok "setup-env.sh (${io}) reports a non-UTF-8 module path intact"
  else
    no "setup-env.sh (${io}) reports a non-UTF-8 module path intact" \
      "exit ${RETRY_RC}: $(printf '%s' "${RETRY_OUT}" | tail -14 | tr '\n' '|')"
  fi
done

# The same holds for the two failure diagnostics, which also name the path.
for kind in absent broken; do
  bad_pkg="${SANDBOX}/pkg-raw-${kind}-"$'\xff'
  case "${kind}" in
    absent)
      fake_pkg "${bad_pkg}" ''
      want="no yosys.wasm at ${bad_pkg}/yowasp_yosys/yosys.wasm"
      ;;
    broken)
      fake_pkg "${bad_pkg}" 'raise ImportError(__file__)'
      want="${bad_pkg}/yowasp_yosys/__init__.py"
      ;;
  esac
  capture_retry_run "FAKE_PKG=${bad_pkg}" LC_ALL=C.UTF-8 PYTHONIOENCODING=utf-8:strict
  LC_ALL=C check_probe_rejects "${kind} module, non-UTF-8 path" "${want}"
done

# A probe that exits 0 without both fields is not a module identity.
for output in '' "${PINNED_WASM_SHA}" "${PINNED_WASM_SHA} " 'not-a-digest stub.wasm'; do
  cat > "${RETRY_PY}" <<EOF
#!/bin/sh
[ "\${1:-}" = "-" ] || exit 0
cat >/dev/null
printf '%s\n' '${output}'
EOF
  capture_retry_run
  check_probe_rejects "exit-0 probe printing '${output}'" "${output:-printed nothing}"
done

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
