# flow/extract-openrcx.tcl -- OpenROAD OpenRCX extraction of ONE routed DEF at
# ONE interconnect rule file (issue #796). Run only through
# flow/extract-openrcx.sh, which prepends the four `set` lines this file reads
# and runs the result through scripts/openroad-docker.sh (the pinned OpenROAD):
#
#   set pdk   <PDK_ROOT>/sky130A          libs.ref / libs.tech root
#   set def   <repo>/layout/modexp.def    the committed routed DEF
#   set rules <rule file>                 rules.openrcx.sky130A.<corner>.<family>
#   set spef  <output file>               where write_spef lands
#
# Deck: the same two LEFs `klt sta` links for this PDK (the nominal tech LEF
# and the sky130_fd_sc_hd cell LEF), then the DEF. No liberty and no timing
# constraints are loaded: OpenRCX needs geometry and the rule file only.
# `set_extraction_rules_file` + `extract_parasitics` with every option at its
# default (max_merge_res 50 ohm, the default coupling model and context depth),
# so the rule file is the only input that differs between the three corners.

read_lef "$pdk/libs.ref/sky130_fd_sc_hd/techlef/sky130_fd_sc_hd__nom.tlef"
read_lef "$pdk/libs.ref/sky130_fd_sc_hd/lef/sky130_fd_sc_hd.lef"
read_def "$def"
set_extraction_rules_file "$rules"
extract_parasitics
write_spef "$spef"
puts "OPENRCX_EXTRACT_DONE rules=$rules spef=$spef"
