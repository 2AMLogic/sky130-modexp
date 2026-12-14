#!/usr/bin/env bash
# Render this block's T1 tier-verdict report from the committed block
# manifest, via `klt signoff --manifest` (issue #130).
#
# Usage:
#   ./verification/signoff/run-signoff.sh           # regenerate tier-report.json
#   ./verification/signoff/run-signoff.sh --check   # regenerate to a temp file and
#                                                   # byte-compare against the committed
#                                                   # tier-report.json; exit 1 on drift
#
# `--check` is what CI runs (the `signoff` job in .github/workflows/ci.yml):
# if a cited evidence envelope changes -- e.g. a re-run DRC report whose new
# input content_hash no longer matches the manifest's pin -- the fresh report
# renders that item `stale_evidence`, differs from the committed report, and
# CI fails instead of letting the committed verdict rot.
#
# Toolchain: this is a tool-light, read-only report leg -- it re-runs no PDK
# job, it only reads committed JSON envelopes. It runs on the shared klt pin
# (`KLT_VERSION` in scripts/klt-pin.sh; see docs/environment.md -> "Pinned
# versions"); how this script resolves and gates it is stated below.
#
# Exit codes: `klt signoff --manifest` exits 3 when the report rendered fine
# but at least one T1 item is unmet -- which is this block's honest current
# state and exactly what the committed report records -- so 0 and 3 are both
# "ran clean" here; only exit 1/2 (unreadable manifest, unparseable tier
# doc, usage error) fail this script.
#
# The report embeds its producing klt's build block (`build.git_commit`,
# `grading_ruleset_id`) and the bundled checklist's content hash. When the
# klt pin changes, regenerate tier-report.json with this script. CI uses
# `--check` to compare the result byte-for-byte.
#
# Paths inside block-manifest.json are relative to the repository root, so
# this script always runs `klt signoff` from the root (never from this
# directory). The tier checklist is the copy bundled inside the pinned klt
# wheel -- the same bytes as upstream `docs/design-evidence-tiers.md` at the
# pinned tag -- so no `--tiers-doc` is passed; the runner also clears an
# inherited `KLT_TIERS_DOC` for the graded invocation (see run_report) so an
# unrelated environment override cannot point it at another checklist. klt
# echoes the bundled copy's canonical `source_doc`
# (`docs/design-evidence-tiers.md`) and its content hash, so the `--check`
# byte comparison stays stable across machines.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT"

MANIFEST="verification/signoff/block-manifest.json"
REPORT="verification/signoff/tier-report.json"

# The signoff-report leg runs on the same klt release as the evidence legs
# (issues #165, #218, #246): the PyPI release pinned in scripts/klt-pin.sh
# (`KLT_VERSION`), which contains the grader for T1 items 1/2/9/10
# (klayout-tools#2718) and the item 6 `not_applicable` outcome
# (klayout-tools#2865). This script sources only that side-effect-free pin
# file (never scripts/setup-env.sh), so it stays tool-light with no PDK or
# simulator. It does NOT silently fall back to any other klt: set KLT to a
# klt of exactly this version (e.g. `. scripts/klt-pin.sh && uv venv /tmp/v &&
# uv pip install --python /tmp/v/bin/python "klayout-tools==${KLT_VERSION}"`,
# then `KLT=/tmp/v/bin/klt`), or have one on PATH. A release build reports
# bare `klt <version>` (klayout-tools#2823); a git build reports a
# `.devN+g<sha>` version and is refused.
KLT_PIN_FILE="$REPO_ROOT/scripts/klt-pin.sh"
if [[ ! -r "$KLT_PIN_FILE" ]]; then
  echo "FATAL: missing shared klt pin file $KLT_PIN_FILE" >&2
  exit 1
fi
unset KLT_VERSION
# shellcheck source=scripts/klt-pin.sh
. "$KLT_PIN_FILE"
if [[ -z "${KLT_VERSION:-}" ]]; then
  echo "FATAL: $KLT_PIN_FILE did not define KLT_VERSION" >&2
  exit 1
fi

if [[ -z "${KLT:-}" ]]; then
  KLT="$(command -v klt)" || { echo "FATAL: no klt on PATH and KLT unset (need klayout-tools==${KLT_VERSION})" >&2; exit 1; }
fi
KLT_VERSION_LINE="$("$KLT" --version 2>/dev/null || echo 'version unknown')"
echo "klt: $KLT ($KLT_VERSION_LINE)" >&2
if [[ "$KLT_VERSION_LINE" != "klt ${KLT_VERSION}" ]]; then
  echo "FATAL: signoff leg is pinned to klayout-tools==${KLT_VERSION}; got '${KLT_VERSION_LINE}'." >&2
  echo "  Point KLT at an install of klayout-tools==${KLT_VERSION} (see the comment above)." >&2
  exit 1
fi

# Item 6 `not_applicable` evidence guard (issue #204). The graded spec index
# is JSON, the spec is Markdown, so the index carries `source_hash` of
# spec/modexp.md; editing the spec without re-deriving the index must fail
# here. Likewise every row id must appear in the human statement. This runs
# on the pinned klt too: it does not depend on the grader.
check_item6_evidence() {
  python3 - <<'PY'
import hashlib, json, sys
ev = "verification/signoff/evidence/"
idx = json.load(open(ev + "modexp-spec-rows.json"))
st = json.load(open(ev + "item-6-na-statement.json"))
md = open(ev + "item-6-no-statistical-rows.md").read()
want = "sha256:" + hashlib.sha256(open(idx["spec"], "rb").read()).hexdigest()
bad = []
if idx["source_hash"] != want:
    bad.append(f"{idx['spec']} changed: index source_hash {idx['source_hash']} != {want}")
ids = [r["id"] for r in idx["rows"]]
if sorted(ids) != sorted(r["id"] for r in st["rows"]):
    bad.append("spec row ids and statement row ids differ")
bad += [f"row `{i}` missing from item-6-no-statistical-rows.md" for i in ids if f"`{i}`" not in md]
if bad:
    print("FAIL: item 6 not_applicable evidence is inconsistent:", *bad, sep="\n  ", file=sys.stderr)
    sys.exit(1)
PY
}
check_item6_evidence

run_report() { # $1 = output file
  set +e
  # Grade against the checklist bundled inside the pinned klt wheel (klt's
  # own default resolution). `env -u` clears an inherited `KLT_TIERS_DOC`
  # first: that variable is klt's documented override, so letting it through
  # would let an unrelated environment silently change the rulebook the
  # verdict is graded against. klt still echoes the resolved doc's canonical
  # label and content hash, so the committed report remains reproducible.
  env -u KLT_TIERS_DOC "$KLT" signoff --manifest "$MANIFEST" --format json > "$1"
  rc=$?
  set -e
  # 0 = every T1 item met; 3 = rendered fine but >=1 item unmet (the normal
  # state for a block still climbing the ladder). Anything else is a real
  # failure and must abort -- the report on disk is then an error envelope.
  if [[ "$rc" != 0 && "$rc" != 3 ]]; then
    echo "FATAL: klt signoff exited $rc (see its stderr above)" >&2
    exit "$rc"
  fi
}

summarize() { # $1 = report file
  python3 - "$1" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
print(f"tier={d.get('tier')!r}  T1 items met: {d.get('t1_met_count')}/{d.get('t1_item_count')}")
for i in d.get("items", []):
    if i.get("tier") == "T1":
        print(f"  item {i['id']:>2}  {i['status']:<5}  {i.get('reason') or ''}")
PY
}

if [[ "${1:-}" == "--check" ]]; then
  TMP="$(mktemp)"
  trap 'rm -f "$TMP"' EXIT
  run_report "$TMP"
  if cmp -s "$TMP" "$REPORT"; then
    echo "OK: committed tier-report.json matches a fresh klt signoff run" >&2
    summarize "$TMP" >&2
  else
    echo "FAIL: committed tier-report.json does not match a fresh klt signoff run." >&2
    echo "  The manifest or a cited evidence envelope changed without regenerating" >&2
    echo "  the report, or the pinned klt (hence its bundled tier checklist)" >&2
    echo "  changed (or an evidence pin went stale). Re-run" >&2
    echo "  ./verification/signoff/run-signoff.sh and commit the refreshed report." >&2
    diff <(python3 -m json.tool "$REPORT") <(python3 -m json.tool "$TMP") >&2 || true
    exit 1
  fi
else
  run_report "$REPORT"
  echo "wrote $REPORT" >&2
  summarize "$REPORT"
fi
