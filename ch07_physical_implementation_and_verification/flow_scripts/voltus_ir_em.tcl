# ============================================================================
# Cadence Voltus Static & Dynamic IR-Drop + IRCX EM Signoff (`voltus_ir_em.tcl`)
# VLSI_Shan 28nm HPC+ AI SoC + Proactive IVR Signoff (Chapter 07)
#
# Usage:
#   tcsh -c 'source $VOLTUS_CSHRC && voltus -no_gui -init voltus_ir_em.tcl < /dev/null'
#
# Required environment variables:
#   TSMC28_PDK_ROOT  : Root of TSMC 28nm HPC+ PDK tree
#   TAPEOUT_WORK     : Local tapeout workspace (pnr/out/, pnr/qrc_corners/, signoff_dig/, sram/, ivr_oa/)
# Optional environment variables:
#   VOLTUS_MAX_CORES : Multi-CPU core count (default: 8)
#   VCD_T_STRESS_ON  : Peak stressor VCD window start (default: 315800ns)
#   VCD_T_STRESS_OFF : Peak stressor VCD window end   (default: 317440ns)
# ============================================================================

if {![info exists ::env(TSMC28_PDK_ROOT)] || ![info exists ::env(TAPEOUT_WORK)]} {
    puts "ERROR: TSMC28_PDK_ROOT and TAPEOUT_WORK environment variables are required."
    exit 2
}

set PDK  $::env(TSMC28_PDK_ROOT)
set WORK $::env(TAPEOUT_WORK)
set PNR  "${WORK}/pnr/out"
set OUT  "${WORK}/signoff_dig/voltus"
file mkdir $OUT "${OUT}/pgv_tech" "${OUT}/power_static" "${OUT}/power_dynamic" "${OUT}/rail_static" "${OUT}/rail_dynamic"

set MAX_CORES 8
if {[info exists ::env(VOLTUS_MAX_CORES)] && $::env(VOLTUS_MAX_CORES) ne ""} {
    set MAX_CORES $::env(VOLTUS_MAX_CORES)
}
set_multi_cpu_usage -localCpu $MAX_CORES

set T_START "315800ns"
set T_END   "317440ns"
if {[info exists ::env(VCD_T_STRESS_ON)]  && $::env(VCD_T_STRESS_ON)  ne ""} { set T_START $::env(VCD_T_STRESS_ON) }
if {[info exists ::env(VCD_T_STRESS_OFF)] && $::env(VCD_T_STRESS_OFF) ne ""} { set T_END   $::env(VCD_T_STRESS_OFF) }

set QRC_TECH "${WORK}/pnr/qrc_corners/typical/qrcTechFile"
set IRCX_EM  [lindex [glob "${WORK}/signoff_dig/em_tech/*.ircx"] 0]
set VCD_FILE "${WORK}/signoff_dig/post_pnr_activity.vcd"

# Site-specific 28nm LEF/Liberty paths (supplied via local environment variables)
set TECH_LEF "${WORK}/pnr/tech/metal_9lm6X1Z1UUTRDL_vhv.tlef"
set SC_LEF   $::env(STDCELL_LEF)
set IO_LEF   $::env(IO_9LM_LEF)
set BPAD_LEF $::env(BONDPAD_9LM_LEF)
set IVR_LEF  "${WORK}/ivr_oa/shan_ivr_macro.lef"

set SRAM_LEFS [lsort [glob "${WORK}/sram/*/LEF/*.lef"]]
set SRAM_LIBS [lsort [glob "${WORK}/sram/*/NLDM/*_tt0p9v25c.lib"]]

set SC_LIB  $::env(STDCELL_LIB_TT)
set IO_LIB  $::env(IO_LIB_TT)
set IVR_LIB "${WORK}/signoff_dig/db/shan_ivr_macro_tt0p9v25c_fullpins.lib"

# ----------------------------------------------------------------------------
# 1. Standalone Post-Route Design Load (LEF + Liberty + Verilog + DEF + SPEF + SDC)
# ----------------------------------------------------------------------------
read_lib -lef [concat [list $TECH_LEF $SC_LEF $IO_LEF $BPAD_LEF $IVR_LEF] $SRAM_LEFS]
read_lib [concat [list $SC_LIB $IO_LIB $IVR_LIB] $SRAM_LIBS]
read_verilog "${PNR}/shan_chip_top_pnr.v"
set_top_module shan_chip_top -ignore_undefined_cell
read_def "${PNR}/shan_chip_top.def"
read_spef "${PNR}/shan_chip_top.spef.gz"
read_sdc "${WORK}/pnr/shan_chip_top.sdc"
set_propagated_clock [all_clocks]

# ----------------------------------------------------------------------------
# 2. Generate Tech-Only PGV Library from 28nm QRC Techfile
# ----------------------------------------------------------------------------
set_pg_library_mode \
    -celltype techonly \
    -extraction_tech_file $QRC_TECH \
    -power_pins {VDD_CORE 0.9} \
    -ground_pins {VSS_CORE} \
    -temperature 25
generate_pg_library -output "${OUT}/pgv_tech"
set tech_cl [lindex [glob "${OUT}/pgv_tech/*.cl"] 0]

# ----------------------------------------------------------------------------
# 3. M8/M9 Power-Pad Voltage Source Coordinates (from floorplan_geometry.json)
# ----------------------------------------------------------------------------
set vdd_pp "${OUT}/vdd_core.pp"
set vss_pp "${OUT}/vss_core.pp"

set fh [open $vdd_pp w]
puts $fh "*vsrc_name x y layer_name"
puts $fh "vsrc_vdd_n    1760.000 1829.000 M8"
puts $fh "vsrc_vdd_w     171.000 1780.000 M9"
puts $fh "vsrc_vdd_se0  1448.000  176.000 M8"
puts $fh "vsrc_vdd_se1  1552.000  176.000 M8"
puts $fh "vsrc_vdd_e    1730.000  788.000 M9"
close $fh

set fh [open $vss_pp w]
puts $fh "*vsrc_name x y layer_name"
puts $fh "vsrc_vss_n    1656.000 1838.000 M8"
puts $fh "vsrc_vss_w     162.000 1680.000 M9"
puts $fh "vsrc_vss_s0   1032.000  163.000 M8"
puts $fh "vsrc_vss_s1   1136.000  163.000 M8"
puts $fh "vsrc_vss_s2   1240.000  163.000 M8"
puts $fh "vsrc_vss_s3   1344.000  163.000 M8"
puts $fh "vsrc_vss_sk   1760.000  163.000 M8"
puts $fh "vsrc_vss_e0   1762.000  298.000 M9"
puts $fh "vsrc_vss_e1   1762.000  494.000 M9"
puts $fh "vsrc_vss_e2   1762.000  886.000 M9"
close $fh

# ----------------------------------------------------------------------------
# 4. Static Power (Peak VCD Window), Static IR-Drop, & IRCX EM Signoff
# ----------------------------------------------------------------------------
set_power_analysis_mode -reset
set_power_analysis_mode \
    -method static \
    -corner max \
    -create_binary_db true \
    -write_static_currents true \
    -honor_negative_energy true \
    -ignore_control_signals true

if {[file exists $VCD_FILE]} {
    read_activity_file -format VCD -scope tb_shan_chip_top_gate/dut \
        -start $T_START -end $T_END $VCD_FILE
} else {
    set_default_switching_activity -input_activity 0.2 -seq_activity 0.2
}
set_power_output_dir "${OUT}/power_static"
report_power -outfile "${OUT}/power_static/voltus_static_power.rpt"

set_pg_nets -net VDD_CORE -voltage 0.9 -threshold 0.855
set_pg_nets -net VSS_CORE -voltage 0.0 -threshold 0.045

set_rail_analysis_mode -reset
set_rail_analysis_mode \
    -method static \
    -accuracy xd \
    -power_grid_library [list $tech_cl] \
    -extraction_tech_file $QRC_TECH \
    -ircx_models $IRCX_EM \
    -em_temperature 85 \
    -em_threshold 100 \
    -temperature 25 \
    -report_via_current_direction true \
    -ignore_shorts true \
    -enable_rlrp_analysis true \
    -work_directory_name "${OUT}/rail_static"

set_rail_analysis_domain -name CORE_PDN -pwrnets VDD_CORE -gndnets VSS_CORE
set_power_pads -reset
set_power_pads -net VDD_CORE -format xy -file $vdd_pp
set_power_pads -net VSS_CORE -format xy -file $vss_pp
set_power_data -reset
set_power_data -format current [list \
    "${OUT}/power_static/static_VDD_CORE.ptiavg" \
    "${OUT}/power_static/static_VSS_CORE.ptiavg" \
]
analyze_rail -type domain -results_directory "${OUT}/rail_static" CORE_PDN

# ----------------------------------------------------------------------------
# 5. Dynamic Power & Dynamic IR-Drop Analysis (with On-Die DCAP Modeling)
# ----------------------------------------------------------------------------
set_power_analysis_mode -reset
set_power_analysis_mode \
    -method dynamic_vectorless \
    -corner max \
    -create_binary_db true \
    -write_static_currents true
set_dynamic_power_simulation -reset
set_dynamic_power_simulation -resolution 100ps -period 10ns
set_power_output_dir "${OUT}/power_dynamic"
report_power -outfile "${OUT}/power_dynamic/voltus_dynamic_power.rpt"

set_rail_analysis_mode -reset
set_rail_analysis_mode \
    -method dynamic \
    -accuracy xd \
    -power_grid_library [list $tech_cl] \
    -extraction_tech_file $QRC_TECH \
    -ircx_models $IRCX_EM \
    -em_temperature 85 \
    -temperature 25 \
    -decap_cell_list $::env(DCAP_CELL_LIST) \
    -filler_cell_list $::env(FILLER_CELL_LIST) \
    -ignore_shorts true \
    -work_directory_name "${OUT}/rail_dynamic"

set_rail_analysis_domain -name CORE_PDN_DYN -pwrnets VDD_CORE -gndnets VSS_CORE
set_power_pads -reset
set_power_pads -net VDD_CORE -format xy -file $vdd_pp
set_power_pads -net VSS_CORE -format xy -file $vss_pp
set_power_data -reset
set_power_data -format current [list \
    "${OUT}/power_dynamic/dynamic_VDD_CORE.ptiavg" \
    "${OUT}/power_dynamic/dynamic_VSS_CORE.ptiavg" \
]
analyze_rail -type domain -results_directory "${OUT}/rail_dynamic" CORE_PDN_DYN
exit
