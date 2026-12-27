#!/usr/bin/env bash
# Consumer checks for the installed guard after retiring the #146 and #151
# exceptions. Commands below are hook input only, never executed.
set -euo pipefail

# The fixture has its own worktree under the default root.
unset LOOM_WORKTREE_ROOT LOOM_WORKTREE_PATH
# Go through the installed dispatcher, so that engine selection is covered too.
hooks=$(CDPATH='' cd -- "$(dirname "$0")/.." && pwd)
guard="$hooks/guard-destructive.sh"
unset LOOM_GUARD_ENGINE REPO_GUARD_ENGINE
main=$(mktemp -d)
trap 'rm -rf "$main"' EXIT
main=$(CDPATH='' cd -- "$main" && pwd -P)
git -C "$main" init -q
git -C "$main" -c user.name=test -c user.email=test@example.com commit -qm init --allow-empty
wt="$main/.loom/worktrees/issue-2"
git -C "$main" worktree add -q -b feature/issue-2 "$wt"
touch "$wt/.loom-managed"

# The fixture carries this repository's guard settings. The stand-in daemon
# reports "decided: allow" (exit 10, no output), so every deny below fails if
# those settings stop selecting the bash guard, with or without a real daemon.
cp "$hooks/../config.json" "$main/.loom/config.json"
printf '#!/bin/sh\nexit 10\n' > "$main/.loom/rust-allows"
chmod +x "$main/.loom/rust-allows"
export LOOM_PROJECT_ROOT="$main"
export LOOM_DAEMON_SELF_BIN="${SKY130_GUARD_DAEMON:-$main/.loom/rust-allows}"

total=0
failed=0
session=sky130-owner
check() {
    local cwd=$1 cmd=$2 expected=$3 reason=${4:-} out actual=allow
    out=$(jq -nc --arg cwd "$cwd" --arg cmd "$cmd" --arg sid "$session" \
        '{tool_name:"Bash", tool_input:{command:$cmd}, cwd:$cwd, session_id:$sid}' | "$guard")
    if [[ -n "$out" ]]; then
        actual=$(jq -er '.hookSpecificOutput.permissionDecision' <<<"$out")
    fi
    total=$((total + 1))
    if [[ "$actual" != "$expected" || ! "$out" =~ $reason ]]; then
        printf 'FAIL: %s in %s (expected %s %s, got %s)\n' "$cmd" "$cwd" "$expected" "$reason" "${out:-allow}"
        failed=$((failed + 1))
    fi
}

# Checkpoint writes in the primary checkout require the documented helpers.
confinement='resolves to the main repository checkout'
for cmd in \
    'mkdir -p .loom/sweep-checkpoint && ./.loom/scripts/check-main-clean.sh --snapshot .loom/sweep-checkpoint/baseline' \
    'mkdir -p .loom/sweep-checkpoint' \
    "mkdir -p \"$main/.loom/sweep-checkpoint\"" \
    'git status --porcelain > .loom/sweep-checkpoint/baseline' \
    "git status --porcelain > \"$main/.loom/sweep-checkpoint/baseline\"" \
    'echo "{}" > .loom/sweep-checkpoint/issue-146.json' \
    'git status --porcelain | tee .loom/sweep-checkpoint/baseline' \
    'cp /tmp/baseline.txt .loom/sweep-checkpoint/baseline' \
    'sed -i.bak "s/a/b/" .loom/sweep-checkpoint/issue-146.json' \
    'echo x > .loom/sweep-checkpoint/run-1/notes.txt' \
    'echo x > rtl/modexp.v' \
    'echo x >> .loom/hooks/guard-destructive-generic.sh' \
    'echo x > .loom/config.json' \
    'echo x > .loom/sweep-checkpoint2/escape.txt' \
    'mkdir -p .loom/sweep-checkpoint-evil' \
    'echo x > .loom/sweep-checkpoint/../hooks/escape.sh' \
    "mkdir -p .loom/sweep-checkpoint \"$main/other-dir\""; do
    check "$main" "$cmd" deny "$confinement"
done
check "$main" './.loom/scripts/check-main-clean.sh --snapshot .loom/sweep-checkpoint/baseline' allow
check "$main" './.loom/scripts/sweep-checkpoint.sh write 146 builder-done --task-id run-1' allow
check "$main" './.loom/scripts/sweep-checkpoint.sh delete 146' allow
check "$main" 'echo x > /tmp/loom-scratch-146.txt' allow

# A read-write redirect opens its target for writing even when used by cat.
check "$wt" "cat <> \"$main/file\"" deny "$confinement"
check "$wt" "exec 3<> \"$main/file\"; printf x >&3" deny "$confinement"
check "$wt" "cat < \"$main/file\"" allow
check "$wt" "echo x > \"$main/rtl/modexp.v\"" deny "$confinement"
check "$wt" "echo x >> \"$main/.loom/hooks/guard-destructive-generic.sh\"" deny "$confinement"
check "$wt" "cp rtl/modexp.v \"$main/rtl/modexp.v\"" deny "$confinement"
check "$wt" 'echo x > rtl/modexp.v' allow
check "$wt" 'echo x > .loom/sweep-checkpoint/issue-146.json' allow

# The guard can resolve a literal assignment directly, but cannot follow
# another variable through it. Even a /tmp prefix can hide a traversal.
check "$main" "rm -rf '$wt/lit'" allow
# Leave the shell variables literal for the guard to parse.
# shellcheck disable=SC2016
check "$main" 'W="'"$wt"'"; rm -rf "$W/lit"' allow
# shellcheck disable=SC2016
for cmd in \
    'R="'"$wt"'"; W="$R/lit"; rm -rf "$W"' \
    "R=$wt"$'\nW="$R/lit"\nrm -rf ${W}' \
    'R=/etc; W="$R/nginx"; rm -rf "$W"' \
    'R=/etc/nginx/conf.d; W="$R/../../sites-enabled"; rm -rf "$W"' \
    'A="'"$wt"'"; B="$A/x"; C="$B/y"; rm -rf "$C"' \
    'R="'"$wt"'"; R=/etc; W="$R/x"; rm -rf "$W"' \
    "R=\"$wt\"; W='\$R/x'; rm -rf \"\$W\"" \
    'W="$W/.scratch"; rm -rf "$W"' \
    'R=$(cat /tmp/where); W="$R/x"; rm -rf "$W"' \
    'cd "'"$wt"'" && W=$PWD && D=$W/.scratch/verify && rm -rf "$D"' \
    'for C in 5b7f282 9118550; do D=/tmp/gbisect-$C; rm -rf $D; done' \
    'C=../../etc; D=/tmp/gbisect-$C; rm -rf $D'; do
    check "$main" "$cmd" deny 'rm target .* is an unexpanded shell variable'
done

# The identity cases need a fixture that only session ownership can admit. The
# guard allows ordinary temporary paths before it consults ownership, so a
# fixture there would test that rule instead. Dispatched workers whose home is
# read-only need TMPDIR on a private scratch volume.
scratch_parent=
for candidate in "${HOME:-}" "${TMPDIR:-}"; do
    [[ -n "$candidate" && -d "$candidate" && -w "$candidate" ]] || continue
    candidate=$(CDPATH='' cd -- "$candidate" && pwd -P)
    case "$candidate/" in
        /tmp/*|/private/tmp/*|/var/tmp/*|/private/var/tmp/*) ;;
        /var/folders/*|/private/var/folders/*|*/claude-*/*/scratchpad/*) ;;
        *) scratch_parent=$candidate; break ;;
    esac
done
if [[ -z "$scratch_parent" ]]; then
    echo 'ERROR: the session-identity checks need a writable HOME or TMPDIR outside the temporary paths the guard always allows' >&2
    exit 1
fi
scratch=$(mktemp -d "$scratch_parent/.sky130-guard.XXXXXXXX")
trap 'rm -rf "$main" "$scratch"' EXIT
export LOOM_GUARD_SCRATCH_ROOT="$scratch"
mkdir -p "$scratch/$session/probe"
printf 'session=%s\n' "$session" > "$scratch/$session/.loom-session-scratch"
cleanup="rm -rf '$scratch/$session/probe'"
check "$wt" "$cleanup" allow
session=sky130-peer
check "$wt" "$cleanup" deny 'session-scratch root'
session=''
check "$wt" "$cleanup" deny 'session-scratch root'

echo "$((total - failed))/$total guard scope checks passed"
[[ "$failed" == 0 ]]
