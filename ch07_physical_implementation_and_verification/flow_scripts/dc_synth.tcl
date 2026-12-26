# ============================================================================
# Synopsys Design Compiler Synthesis Script (`dc_synth.tcl`)
# VLSI_Shan 28nm AI SoC + Proactive IVR Tutorial (Chapter 07)
#
# Required environment variables (supplied by local site setup):
#   TSMC28_PDK_ROOT  : Root of TSMC 28nm HPC+ PDK tree
#   TAPEOUT_WORK     : Local NDA tapeout workspace (contains rtl/synth_rtl.f
#                      and sram/*/ts*/DB/*.db; writes synth/ outputs)
# Optional environment variables:
#   SYNTH_CORNER     : Library corner (default: ssg0p81v0c; e.g. tt0p9v25c)
#   CLOCK_PERIOD_NS  : Signoff clock period in ns (default: 5.000 -> 200 MHz)
#   DC_MAX_CORES     : Multicore worker count (default: 4)
# ============================================================================

set sh_continue_on_error false

if {![info exists ::env(TSMC28_PDK_ROOT)] || ![info exists ::env(TAPEOUT_WORK)]} {
  puts "ERROR: TSMC28_PDK_ROOT and TAPEOUT_WORK environment variables are required."
  exit 2
}

set PDK_ROOT $::env(TSMC28_PDK_ROOT)
set WORK     $::env(TAPEOUT_WORK)
set OUT      "${WORK}/synth"
set RPT      "${OUT}/reports"
set FILELIST "${WORK}/rtl/synth_rtl.f"
set TOP      "shan_soc_core"

set CORNER "ssg0p81v0c"
if {[info exists ::env(SYNTH_CORNER)] && $::env(SYNTH_CORNER) ne ""} {
  set CORNER $::env(SYNTH_CORNER)
}

set PERIOD 5.000
if {[info exists ::env(CLOCK_PERIOD_NS)] && $::env(CLOCK_PERIOD_NS) ne ""} {
  set PERIOD $::env(CLOCK_PERIOD_NS)
}

set MAX_CORES 4
if {[info exists ::env(DC_MAX_CORES)] && $::env(DC_MAX_CORES) ne ""} {
  set MAX_CORES $::env(DC_MAX_CORES)
}
set_host_options -max_cores $MAX_CORES

file mkdir $OUT $RPT "${OUT}/WORK"
define_design_lib WORK -path "${OUT}/WORK"

# ----------------------------------------------------------------------------
# 1. 28nm HPC+ Standard Cell + Compiled Hard SRAM .db Libraries (via env vars)
# ----------------------------------------------------------------------------
# Supply site-specific 28nm stdcell CCS .db directory via STDCELL_CCS_DIR / STDCELL_DB_PREFIX
set SC_CCS_DIR $::env(STDCELL_CCS_DIR)
set TARGET_DB  "${SC_CCS_DIR}/$::env(STDCELL_DB_PREFIX)${CORNER}_ccs.db"
if {![file exists $TARGET_DB]} {
  puts "ERROR: missing 28nm stdcell CCS DB: $TARGET_DB"
  exit 2
}

set SRAM_DBS [lsort [glob -nocomplain "${WORK}/sram/*/DB/*_${CORNER}.db"]]
if {[llength $SRAM_DBS] == 0} {
  puts "ERROR: no compiled SRAM .db files found under ${WORK}/sram/*/DB/*_${CORNER}.db"
  exit 2
}
puts "=== DC: Corner=${CORNER} Period=${PERIOD}ns Stdcell=1 SRAM_DBs=[llength $SRAM_DBS] ==="
foreach sdb $SRAM_DBS {
  puts "  SRAM DB: [file tail $sdb]"
}

set_app_var target_library [list $TARGET_DB]
set_app_var link_library   [concat [list * $TARGET_DB] $SRAM_DBS]
set_app_var search_path    [list $SC_CCS_DIR $OUT]

# Clean Verilog export settings
set_app_var verilogout_no_tri true
set_app_var verilogout_show_unconnected_pins false
set_app_var hdlin_infer_multibit default_none

# ----------------------------------------------------------------------------
# 2. Read & Elaborate Full SoC RTL (`shan_soc_core`)
# ----------------------------------------------------------------------------
if {![file exists $FILELIST]} {
  puts "ERROR: missing RTL filelist $FILELIST"
  exit 2
}
set rtl_files {}
set fh [open $FILELIST r]
while {[gets $fh line] >= 0} {
  set f [string trim $line]
  if {$f eq "" || [string match "#*" $f]} { continue }
  lappend rtl_files $f
}
close $fh

puts "=== DC: Analyzing [llength $rtl_files] RTL files with -define SYNTHESIS ==="
analyze -format sverilog -define SYNTHESIS $rtl_files
elaborate $TOP
current_design $TOP

if {![link]} {
  puts "ERROR: Design linking failed -- unresolved references exist!"
  exit 3
}
uniquify

# ----------------------------------------------------------------------------
# 3. Timing & Design Rule Constraints (200 MHz / 5.0 ns Signoff Target)
# ----------------------------------------------------------------------------
create_clock -name clk_100m -period $PERIOD [get_ports clk_100m_in]
create_clock -name clk_10m  -period 100.000 [get_ports clk_10m_in]
create_clock -name jtag_tck -period 50.000  [get_ports jtag_tck]

set_clock_groups -asynchronous \
  -group [get_clocks clk_100m] \
  -group [get_clocks clk_10m] \
  -group [get_clocks jtag_tck]

set_clock_uncertainty 0.15 [get_clocks clk_100m]
set_clock_uncertainty 0.50 [get_clocks clk_10m]
set_clock_uncertainty 0.50 [get_clocks jtag_tck]
set_clock_transition  0.08 [all_clocks]

set sync_inputs [remove_from_collection [all_inputs] \
  [get_ports {clk_100m_in clk_10m_in jtag_tck rst_n jtag_tms jtag_tdi}]]
set sync_outputs [remove_from_collection [all_outputs] \
  [get_ports {ivr_clk_10m sens_clk_ref jtag_tdo}]]

set_input_delay  [expr {$PERIOD * 0.16}] -clock clk_100m $sync_inputs
set_output_delay [expr {$PERIOD * 0.16}] -clock clk_100m $sync_outputs

set_input_delay  5.0 -clock jtag_tck [get_ports {jtag_tms jtag_tdi}]
set_output_delay 5.0 -clock jtag_tck [get_ports {jtag_tdo}]

set_false_path -from [get_ports rst_n]
set_load 0.05 [all_outputs]
set_driving_cell -lib_cell $::env(STDCELL_DRV_BUF) -pin Z [remove_from_collection [all_inputs] [get_ports {clk_100m_in clk_10m_in jtag_tck}]]

set_max_fanout 32 [current_design]
set_max_transition 0.35 [current_design]
set_fix_multiple_port_nets -all -buffer_constants

# ----------------------------------------------------------------------------
# 4. Preserve 8 Programmable Load Stressor Toggle Banks (Mapped to Stdcells!)
# ----------------------------------------------------------------------------
set_ungroup [get_cells -quiet u_stressor] false
set_ungroup [get_cells -quiet u_stressor/u_bank_*] false
set_compile_directives -constant_propagation false -delete_unloaded_gate false \
  [get_cells -quiet u_stressor/u_bank_*]
# Also keep major SoC blocks hierarchical for clean PnR floorplanning & PTPX reporting
set_ungroup [get_cells -quiet {u_chipyard_soc u_xpp u_ape u_spi_host u_sens_bridge}] false

# ----------------------------------------------------------------------------
# 5. Synthesis Optimization (`compile_ultra -gate_clock -no_autoungroup`)
# ----------------------------------------------------------------------------
set_clock_gating_style \
  -minimum_bitwidth 4 \
  -positive_edge_logic {integrated} \
  -control_point before

compile_ultra -gate_clock -no_autoungroup

# Lock stressor banks post-mapping so downstream PnR preserves all 8 banks
set_dont_touch [get_cells -quiet u_stressor/u_bank_*] true
set_size_only  [get_cells -quiet -hier -filter "full_name =~ u_stressor/u_bank_*/* && is_hierarchical == false"] true

change_names -rules verilog -hierarchy

# ----------------------------------------------------------------------------
# 6. Export Mapped Netlist, SDC, DDC, and Complete Signoff Reports
# ----------------------------------------------------------------------------
write -hierarchy -format verilog -output "${OUT}/${TOP}_mapped.v"
write -hierarchy -format ddc     -output "${OUT}/${TOP}.ddc"
write_sdc -nosplit                       "${OUT}/${TOP}.sdc"

redirect -file "${RPT}/qor_${CORNER}.rpt"          { report_qor }
redirect -file "${RPT}/timing_setup_${CORNER}.rpt" { report_timing -delay_type max -max_paths 25 -input_pins -nets -transition_time -capacitance }
redirect -file "${RPT}/timing_hold_${CORNER}.rpt"  { report_timing -delay_type min -max_paths 10 }
redirect -file "${RPT}/area_hier.rpt"              { report_area -hierarchy }
redirect -file "${RPT}/power_${CORNER}.rpt"        { report_power -hierarchy }
redirect -file "${RPT}/reference.rpt"              { report_reference -hierarchy }
redirect -file "${RPT}/check_design.rpt"           { check_design }
redirect -file "${RPT}/clock_gating.rpt"           { report_clock_gating }

# Report non-ICG latches explicitly
redirect -file "${RPT}/latches.rpt" {
  set all_lat [all_registers -level_sensitive]
  puts "TOTAL_LEVEL_SENSITIVE_CELLS: [sizeof_collection $all_lat]"
  foreach_in_collection c $all_lat {
    puts "  [get_attribute $c full_name]  ref=[get_attribute $c ref_name]"
  }
}

# Report every instantiated 28nm hard SRAM macro
redirect -file "${RPT}/sram_macros.rpt" {
  set srams [get_cells -hier -filter "is_memory_cell == true"]
  puts "TOTAL_HARD_SRAM_MACROS: [sizeof_collection $srams]"
  foreach_in_collection m $srams {
    puts "  [get_attribute $m full_name]  ref=[get_attribute $m ref_name]  area=[get_attribute $m area]"
  }
}

# Print concise pass banner with WNS check
set max_path [get_timing_paths -delay_type max -max_paths 1]
set wns [get_attribute $max_path slack]
set unres [get_references -quiet -filter "is_unresolved == true"]
puts "SHAN_DC_SYNTH_DONE top=${TOP} corner=${CORNER} period_ns=${PERIOD} wns_ns=${wns} unresolved=[sizeof_collection $unres]"
exit 0
