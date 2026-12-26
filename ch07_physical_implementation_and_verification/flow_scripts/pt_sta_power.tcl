# ============================================================================
# Synopsys PrimeTime 3-Corner STA & PrimePower (PTPX) Script (`pt_sta_power.tcl`)
# VLSI_Shan 28nm HPC+ AI SoC + Proactive IVR Signoff (Chapter 07)
#
# Usage:
#   # 3-corner STA (ss, tt, ff @ 200 MHz):
#   env STA_CORNER=ss tcsh -c 'source $PT_CSHRC && pt_shell -f pt_sta_power.tcl'
#   # Time-based PTPX power & cycle-accurate I_core(t) trace:
#   env STA_CORNER=tt RUN_PTPX=1 tcsh -c 'source $PT_CSHRC && pt_shell -f pt_sta_power.tcl'
#
# Required environment variables:
#   TSMC28_PDK_ROOT  : Root of TSMC 28nm HPC+ PDK tree
#   TAPEOUT_WORK     : Local tapeout workspace (pnr/out/, signoff_dig/, sram/)
# Optional environment variables:
#   STA_CORNER       : ss | tt | ff (default: ss)
#   RUN_PTPX         : 0 | 1 (default: 0; enables time-based VCD power waveform)
#   VCD_T_IDLE_START / VCD_T_IDLE_END / VCD_T_START / VCD_T_STRESS_ON /
#   VCD_T_STRESS_OFF / VCD_T_END : Post-PnR gate-level VCD window bounds (ns)
# ============================================================================

if {![info exists ::env(TSMC28_PDK_ROOT)] || ![info exists ::env(TAPEOUT_WORK)]} {
    puts "ERROR: TSMC28_PDK_ROOT and TAPEOUT_WORK environment variables are required."
    exit 2
}

set PDK  $::env(TSMC28_PDK_ROOT)
set WORK $::env(TAPEOUT_WORK)
set PNR  "${WORK}/pnr/out"
set OUT  "${WORK}/signoff_dig/sta"
set POUT "${WORK}/signoff_dig/power"
file mkdir $OUT $POUT

set CORNER   "ss"
set RUN_PTPX 0
if {[info exists ::env(STA_CORNER)] && $::env(STA_CORNER) ne ""} { set CORNER   $::env(STA_CORNER) }
if {[info exists ::env(RUN_PTPX)]   && $::env(RUN_PTPX)   ne ""} { set RUN_PTPX $::env(RUN_PTPX) }

# Site-specific 28nm CCS/NLDM .db paths (supplied via local environment variables)
set SC_CCS $::env(STDCELL_CCS_DIR)
set IO_DB  $::env(IO_DB_DIR)
set SC_PFX $::env(STDCELL_DB_PREFIX)
set IO_PFX $::env(IO_DB_PREFIX)

if {$CORNER eq "ss"} {
    set sc_db    "${SC_CCS}/${SC_PFX}ssg0p81v0c_ccs.db"
    set io_db    "${IO_DB}/${IO_PFX}ssg0p81v1p62v0c.db"
    set ivr_db   "${WORK}/signoff_dig/db/shan_ivr_macro_ssg0p81v125c_fullpins.db"
    set spef     "${PNR}/shan_chip_top_cworst.spef.gz"
    set sram_dbs [lsort [glob "${WORK}/sram/*/DB/*_ssg0p81v0c.db"]]
} elseif {$CORNER eq "tt"} {
    set sc_db    "${SC_CCS}/${SC_PFX}tt0p9v25c_ccs.db"
    set io_db    "${IO_DB}/${IO_PFX}tt0p9v1p8v25c.db"
    set ivr_db   "${WORK}/signoff_dig/db/shan_ivr_macro_tt0p9v25c_fullpins.db"
    set spef     "${PNR}/shan_chip_top.spef.gz"
    set sram_dbs [lsort [glob "${WORK}/sram/*/DB/*_tt0p9v25c.db"]]
} elseif {$CORNER eq "ff"} {
    set sc_db    "${SC_CCS}/${SC_PFX}ffg0p99v0c_ccs.db"
    set io_db    "${IO_DB}/${IO_PFX}ffg0p99v1p98v0c.db"
    set ivr_db   "${WORK}/signoff_dig/db/shan_ivr_macro_ffg0p99v0c_fullpins.db"
    set spef     "${PNR}/shan_chip_top_cbest.spef.gz"
    set sram_dbs [lsort [glob "${WORK}/signoff_dig/db/*_ffg0p99v0c.db"]]
} else {
    puts "ERROR: Unknown STA_CORNER=$CORNER (expected ss, tt, or ff)"
    exit 2
}

set_host_options -max_cores 8
if {$RUN_PTPX} {
    set_app_var power_enable_analysis true
    set_app_var power_analysis_mode time_based
}
set_app_var target_library [list $sc_db]
set_app_var link_library   [concat [list * $sc_db $io_db $ivr_db] $sram_dbs]
set_app_var report_default_significant_digits 4
set_app_var timing_remove_clock_reconvergence_pessimism true

# ----------------------------------------------------------------------------
# 1. Read Post-Route Netlist, Coupled SPEF, & Propagated Clock Constraints
# ----------------------------------------------------------------------------
read_verilog "${PNR}/shan_chip_top_pnr.v"
current_design shan_chip_top
link_design

read_parasitics -format spef -keep_capacitive_coupling $spef
source "${WORK}/pnr/shan_chip_top.sdc"
set_propagated_clock [all_clocks]
update_timing -full

# ----------------------------------------------------------------------------
# 2. Signoff STA Reports (Setup, Hold, Reg2Reg, Clock Skew, DRV, Parasitics)
# ----------------------------------------------------------------------------
redirect -file "${OUT}/qor_${CORNER}.rpt"                 { report_qor }
redirect -file "${OUT}/timing_setup_${CORNER}.rpt"        { report_timing -delay_type max -max_paths 25 -path_type full_clock_expanded -input_pins -nets -transition_time -capacitance -nosplit }
redirect -file "${OUT}/timing_hold_${CORNER}.rpt"         { report_timing -delay_type min -max_paths 25 -path_type full_clock_expanded -input_pins -nets -transition_time -capacitance -nosplit }
redirect -file "${OUT}/clock_timing_${CORNER}.rpt"        { report_clock_timing -type skew -verbose; report_clock_timing -type latency -verbose }
redirect -file "${OUT}/constraints_${CORNER}.rpt"         { report_constraint -all_violators -nosplit }
redirect -file "${OUT}/annotated_parasitics_${CORNER}.rpt" { report_annotated_parasitics }

# ----------------------------------------------------------------------------
# 3. Optional Time-Based PrimePower (PTPX) Dynamic Power & I_core(t) Waveform
# ----------------------------------------------------------------------------
if {$RUN_PTPX} {
    set vcd_file "${WORK}/signoff_dig/post_pnr_activity.vcd"
    set t_idle_start 0; set t_idle_end 0
    set t_start 0; set t_stress_on 0; set t_stress_off 0; set t_end 0
    if {[info exists ::env(VCD_T_IDLE_START)]} { set t_idle_start $::env(VCD_T_IDLE_START) }
    if {[info exists ::env(VCD_T_IDLE_END)]}   { set t_idle_end   $::env(VCD_T_IDLE_END) }
    if {[info exists ::env(VCD_T_START)]}      { set t_start      $::env(VCD_T_START) }
    if {[info exists ::env(VCD_T_STRESS_ON)]}  { set t_stress_on  $::env(VCD_T_STRESS_ON) }
    if {[info exists ::env(VCD_T_STRESS_OFF)]} { set t_stress_off $::env(VCD_T_STRESS_OFF) }
    if {[info exists ::env(VCD_T_END)]}        { set t_end        $::env(VCD_T_END) }

    if {$t_idle_end > $t_idle_start} {
        set_power_analysis_options -waveform_format out -waveform_interval 5.0 \
            -waveform_output "${POUT}/ptpx_wave_idle_top" -include top
        read_vcd -strip_path tb_shan_chip_top_gate/dut -time [list $t_idle_start $t_idle_end] $vcd_file
        update_power
        redirect -file "${POUT}/power_win_idle.rpt" { report_power -hierarchy -levels 3 -nosplit }
        set_power_analysis_options -waveform_format out -waveform_interval 5.0 \
            -waveform_output "${POUT}/ptpx_wave_idle_core" -include top -cells [get_cells u_soc_core]
        update_power
        reset_switching_activity
    }

    set_power_analysis_options -waveform_format out -waveform_interval 5.0 \
        -waveform_output "${POUT}/ptpx_wave_active_top" -include top -cells [get_cells *]
    read_vcd -strip_path tb_shan_chip_top_gate/dut -time [list $t_start $t_end] $vcd_file
    check_power
    update_power
    redirect -file "${POUT}/power_full_hier.rpt" { report_power -hierarchy -levels 4 -nosplit }
    redirect -file "${POUT}/power_full_summary.rpt" { report_power -verbose -nosplit }

    set_power_analysis_options -waveform_format out -waveform_interval 5.0 \
        -waveform_output "${POUT}/ptpx_wave_active_core" -include top -cells [get_cells u_soc_core]
    update_power
    set_power_analysis_options -waveform_format out -waveform_interval 5.0 \
        -waveform_output "${POUT}/ptpx_wave_active_stressor" -include top -cells [get_cells u_soc_core/u_stressor]
    update_power

    if {$t_stress_on > $t_start && $t_stress_off > $t_stress_on} {
        set_power_analysis_options -waveform_format none -include top -cells [get_cells *]
        reset_switching_activity
        read_vcd -strip_path tb_shan_chip_top_gate/dut -time [list $t_start $t_stress_on] $vcd_file
        update_power
        redirect -file "${POUT}/power_win_gemmini.rpt" { report_power -hierarchy -levels 3 -nosplit }

        reset_switching_activity
        read_vcd -strip_path tb_shan_chip_top_gate/dut -time [list $t_stress_on $t_stress_off] $vcd_file
        update_power
        redirect -file "${POUT}/power_win_stressor_peak.rpt" { report_power -hierarchy -levels 3 -nosplit }

        if {$t_end > $t_stress_off} {
            reset_switching_activity
            read_vcd -strip_path tb_shan_chip_top_gate/dut -time [list $t_stress_off $t_end] $vcd_file
            update_power
            redirect -file "${POUT}/power_win_recovery.rpt" { report_power -hierarchy -levels 3 -nosplit }
        }
    }
}
quit
