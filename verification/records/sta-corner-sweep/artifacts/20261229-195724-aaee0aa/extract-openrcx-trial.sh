#!/usr/bin/env bash
# OpenRCX extraction of one route's DEF at min/nom/max, with the tcl of
# flow/extract-openrcx.tcl (flow/extract-openrcx.sh reads layout/ only).
# Usage, from the repository root: $0 <route-dir-under-.artifact-staging>
set -euo pipefail
dir="$(realpath "$1")"
pdk="${PDK_ROOT:-$HOME/.ciel}/sky130A"
rm -f "$dir"/modexp_openrcx_{min,nom,max}.spef
for c in min nom max; do
  tcl="$dir/modexp_openrcx_$c.tcl"
  {
    printf 'set pdk "%s"\nset def "%s"\n' "$pdk" "$dir/modexp.def"
    printf 'set rules "%s"\n' "$pdk/libs.tech/librelane/rules.openrcx.sky130A.$c.calibre"
    printf 'set spef "%s"\n' "$dir/modexp_openrcx_$c.spef"
    cat flow/extract-openrcx.tcl
  } > "$tcl"
  PDK_ROOT="${pdk%/sky130A}" PDK=sky130A ./scripts/openroad-docker.sh -no_init -exit "$tcl" > "$dir/modexp_openrcx_$c.log" 2>&1
  cat "$dir/modexp_openrcx_$c.spef" > "$dir/tmp.spef"
  mv -f "$dir/tmp.spef" "$dir/modexp_openrcx_$c.spef"
done
