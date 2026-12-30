#!/usr/bin/env bash
#
# .loom/docs-post-stage.sh -- Loom Guide docs tick's post-stage hook: keep T1
# item 10's attestation in step with the README.md the tick stages (#740).
#
# The Guide's docs-maintenance PR stages README.md whenever it detects
# architectural changes, and README.md is one of the five paths T1 item 10
# attests by content hash (verification/signoff/inventory-item10.json,
# `hygiene`). Nothing on that path re-attested item 10, so the committed
# envelope's README hash went stale and CI's `Re-attest T1 item 10` step
# failed every such PR while the hygiene checks themselves still passed.
#
# Loom runs this hook after the tick has staged its fixed set, with the docs
# worktree as cwd, and stages the worktree-relative paths it prints
# (2AMLogic/loom#13892; `.loom/roles/guide-documents.md`, "Post-stage hook").
# The contract, and what this hook does with it:
#
#   - stdout carries ONLY the paths to stage; klt's own report goes to stderr.
#   - Exit 0 is success. Any non-zero exit fails the tick closed: the staged
#     diff is discarded and no PR is opened. The next tick retries.
#   - The trigger is read from the inventory as the index holds it, never
#     mirrored here: a staged path in item 10's `hygiene` list re-attests; with none staged the hook
#     prints nothing and exits 0. A path added to the inventory is therefore
#     covered without an edit here. Of the tick's staging set only README.md
#     is in that list today.
#
# klt runs at the shared pin (KLT_VERSION in scripts/klt-pin.sh), never the
# host's `klt`: a fleet host's is a dev build, whose envelope would not verify
# under CI's pinned `--check`. `$KLT` is honoured as
# `verification/signoff/run-signoff.sh` honours it -- authoritative, refused
# unless `--version` answers the pin -- and with it unset the pinned release
# runs through `uvx`. Deliberately not `scripts/design-env.sh`'s
# `design_env_require_klt`: its `.venv` and `$PATH` legs could select a klt of
# another release.
#
# `klt signoff --attest` hashes the WORKTREE bytes of the inventory and of
# every inventoried path while the PR commits the index, so once the trigger
# fires, the inventory or ANY `hygiene` path that differs from the index --
# staged by this tick or not, edited, deleted or untracked -- is refused first:
# the envelope would pin bytes the PR does not carry. klt writes the envelope
# only on a pass (exit 3 on a failing check), so a failed re-attestation leaves
# the committed one untouched.
#
# The regenerated envelope changes no manifest pin: block-manifest.json pins
# the inventory's hash, not the envelope's.
#
# Self-test: verification/test_docs_post_stage.py (stub klt and uvx, no
# network). The root is taken from this file's own location, so the hook also
# runs by hand from any directory after staging a README.md edit.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

INVENTORY="verification/signoff/inventory-item10.json"
ENVELOPE="verification/signoff/evidence/item-10-repo-hygiene.json"

die() { # $1 = message; the tick opens no PR
  echo "FATAL: docs-post-stage: $1" >&2
  exit 1
}

# Every path item 10 attests by content hash, as the index's inventory lists
# them, printed only when one of them is staged. An inventory this cannot read
# is fatal: the hook would then be unable to tell what drifts.
if ! attested="$(python3 - "$INVENTORY" <<'PY'
import json, subprocess, sys

staged = subprocess.run(
    ["git", "diff", "--cached", "--name-only", "--no-renames", "-z"],
    check=True, capture_output=True,
).stdout.split(b"\0")
inventory = subprocess.run(
    ["git", "show", f":{sys.argv[1]}"], check=True, capture_output=True,
).stdout
hygiene = set(json.loads(inventory)["hygiene"])
if hygiene & {p.decode("utf-8", "surrogateescape") for p in staged if p}:
    print("\n".join(sorted(hygiene)))
PY
)"; then
  die "cannot tell which staged paths T1 item 10 attests -- is $INVENTORY readable?"
fi
[[ -n "$attested" ]] || exit 0

mapfile -t attested <<< "$attested"
inputs=("$INVENTORY" "${attested[@]}")
dirty="$(git --literal-pathspecs diff --name-only -- "${inputs[@]}" \
  && git --literal-pathspecs ls-files --others -- "${inputs[@]}")"
[[ -z "$dirty" ]] || die "item-10 path(s) differ from the index, and klt would attest the worktree bytes: ${dirty//$'\n'/, }"

# The shared klt pin, read the one way every shell entry point reads it.
# shellcheck source-path=SCRIPTDIR source=../scripts/pin-env.sh
. "${REPO_ROOT}/scripts/pin-env.sh" || die "cannot source scripts/pin-env.sh -- it must travel with this hook"
pin_env_require_version klt "${REPO_ROOT}/scripts/klt-pin.sh" KLT_VERSION

if [[ -n "${KLT:-}" ]]; then
  version="$("$KLT" --version 2>/dev/null || echo 'version unknown')"
  [[ "$version" == "klt ${KLT_VERSION}" ]] \
    || die "T1 item 10 is attested on klayout-tools==${KLT_VERSION}, but \$KLT reports '${version}'"
  klt=("$KLT")
else
  command -v uvx >/dev/null 2>&1 \
    || die "no uvx on PATH to run klayout-tools==${KLT_VERSION} -- set \$KLT to a klt of that release"
  klt=(uvx --from "klayout-tools==${KLT_VERSION}" klt)
  # A Loom runner's home can be read-only, where uvx exits 2 before klt starts:
  # it needs a writable tool directory and a writable cache. An unset
  # UV_TOOL_DIR gets a scratch directory removed on exit. So does an unset
  # UV_CACHE_DIR, but only when uv's default cache cannot be written, so a
  # writable one is kept and klt is not downloaded again on every tick. Either
  # variable, when set, is left as given. $TMPDIR is needed only when one of
  # them takes a scratch directory.
  scratch_cache=""
  if [[ -z "${UV_CACHE_DIR:-}" ]]; then
    cache="${XDG_CACHE_HOME:-${HOME:-}/.cache}/uv"
    { mkdir -p -- "$cache" 2>/dev/null && [[ -w "$cache" ]]; } || scratch_cache=1
  fi
  if [[ -z "${UV_TOOL_DIR:-}" || -n "$scratch_cache" ]]; then
    scratch="$(mktemp -d "${TMPDIR:-/tmp}/docs-post-stage-uv.XXXXXX")" \
      || die "cannot create a scratch directory for uvx"
    trap 'rm -rf -- "$scratch"' EXIT
    [[ -n "${UV_TOOL_DIR:-}" ]] || export UV_TOOL_DIR="${scratch}/tools"
    [[ -z "$scratch_cache" ]] || export UV_CACHE_DIR="${scratch}/cache"
  fi
fi

# Re-attest. klt prints its report on stdout: send it to stderr so stdout
# keeps to the path contract.
rc=0
"${klt[@]}" signoff --attest 10 --inventory "$INVENTORY" -o "$ENVELOPE" >&2 || rc=$?
if (( rc != 0 )); then
  echo "FATAL: docs-post-stage: T1 item 10 re-attestation failed (klt exited ${rc}); no PR is opened" >&2
  exit "$rc"
fi
[[ -f "$ENVELOPE" ]] || die "klt exited 0 but wrote no ${ENVELOPE}"

echo "$ENVELOPE"
