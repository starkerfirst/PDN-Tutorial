# ============================================================================
# Cadence Innovus Full-Chip Place & Route Script (`innovus_pnr.tcl`)
# VLSI_Shan 28nm HPC+ (1P9M_6X1Z1U_UT-AlRDL) 2.0 x 2.0 mm QFN-64 AI SoC + IVR
#
# Usage:
#   tcsh -c 'source $INNOVUS_CSHRC && innovus -no_gui -init innovus_pnr.tcl < /dev/null'
#
# Required environment variables:
#   TSMC28_PDK_ROOT  : Root of TSMC 28nm HPC+ PDK tree
#   TAPEOUT_WORK     : Local tapeout workspace (synth/, sram/, ivr_oa/, pnr/)
# Optional environment variables:
#   PNR_MAX_CORES    : Multi-CPU core count (default: 8)
# ============================================================================

if {![info exists ::env(TSMC28_PDK_ROOT)] || ![info exists ::env(TAPEOUT_WORK)]} {
    puts "ERROR: TSMC28_PDK_ROOT and TAPEOUT_WORK environment variables are required."
    exit 2
}

set PDK  $::env(TSMC28_PDK_ROOT)
set WORK $::env(TAPEOUT_WORK)
set PNR  "${WORK}/pnr"
set OUT  "${PNR}/out"
set CKPT "${PNR}/ckpt"
set RPT  "${PNR}/rpt"
file mkdir $OUT $CKPT $RPT

set MAX_CORES 8
if {[info exists ::env(PNR_MAX_CORES)] && $::env(PNR_MAX_CORES) ne ""} {
    set MAX_CORES $::env(PNR_MAX_CORES)
}
setMultiCpuUsage -localCpu $MAX_CORES

# ----------------------------------------------------------------------------
# 1. Design Import (Tech LEF VHV p140, Stdcell, IO, CUP Bondpads, 6 SRAMs, IVR)
# ----------------------------------------------------------------------------
set init_top_cell        shan_chip_top
set init_verilog         [list "${WORK}/synth/shan_soc_core_mapped.v" "${PNR}/shan_chip_top.v"]
set init_mmmc_file       "${PNR}/mmmc.view"
set init_pwr_net         {VDD_CORE VDDIO_18 PVDD18 AVDD18 AVDD09 TAVDD_ANA POC_DIG}
set init_gnd_net         {VSS_CORE VSSIO TAVSS_ANA}

# Site-specific 28nm LEF paths (supplied via local environment variables)
set TECH_LEF "${PNR}/tech/metal_9lm6X1Z1UUTRDL_vhv.tlef"
set SC_LEF   $::env(STDCELL_LEF)
set IO_LEF   $::env(IO_9LM_LEF)
set BPAD_LEF $::env(BONDPAD_9LM_LEF)
set IVR_LEF  "${WORK}/ivr_oa/shan_ivr_macro.lef"
set SRAM_LEFS [lsort [glob "${WORK}/sram/*/LEF/*.lef"]]

set init_lef_file [concat [list $TECH_LEF $SC_LEF $IO_LEF $BPAD_LEF $IVR_LEF] $SRAM_LEFS]
init_design

setDesignMode -process 28

# ----------------------------------------------------------------------------
# 2. 2000 x 2000 um Die Floorplan (25 um Sealring Reserve + 64 QFN-64 CUP IOs)
# ----------------------------------------------------------------------------
floorPlan -site core -b 0.0 0.0 2000.0 2000.0 150.0 150.0 1850.0 1850.0 182.0 910.8 1817.9 1818.0
loadIoFile "${PNR}/shan_chip_top.io"
defIn "${PNR}/die_2000.def"

# Padring fillers: digital domain (North/West/upper-East) vs analog domain (South/lower-East)
set IO_FILL_DIG $::env(IO_FILLER_DIG_CELLS)
set IO_FILL_ANA $::env(IO_FILLER_ANA_CELLS)
addIoFiller -cell $IO_FILL_DIG -prefix IOFILL_DIG -side top
addIoFiller -cell $IO_FILL_DIG -prefix IOFILL_DIG -side left
addIoFiller -cell $IO_FILL_ANA -prefix IOFILL_ANA -side bottom
addIoFiller -cell $IO_FILL_ANA -prefix IOFILL_ANA -side right -from 150.0 -to 1218.0
addIoFiller -cell $IO_FILL_DIG -prefix IOFILL_DIG -side right -from 1228.0 -to 1850.0

# 64 CUP wirebond pads (60 um pitch) aligned over IO cells (outer extent 28.3..1971.7 um)
set BONDPAD_CELL $::env(CUP_BONDPAD_CELL)
foreach p [dbGet top.insts.name u_pad_* -p] {
    set pname [dbGet $p.name]
    set ori   [dbGet $p.orient]
    set pt    [lindex [dbGet $p.pt] 0]
    regsub {^u_pad_} $pname {u_bpad_} bname
    addInst -physical -cell $BONDPAD_CELL -inst $bname -loc $pt -ori $ori -status fixed
}

# ----------------------------------------------------------------------------
# 3. Global Power/Ground Connections & Macro Placement (IVR + 15 MC2 SRAMs)
# ----------------------------------------------------------------------------
clearGlobalNets
globalNetConnect VDD_CORE  -type pgpin -pin VDD          -all -override
globalNetConnect VSS_CORE  -type pgpin -pin VSS          -all -override
globalNetConnect VDD_CORE  -type tiehi -all
globalNetConnect VSS_CORE  -type tielo -all
globalNetConnect VDDIO_18  -type pgpin -pin VDDPST       -all -override
globalNetConnect VSSIO     -type pgpin -pin VSSPST       -all -override
globalNetConnect POC_DIG   -type pgpin -pin POC          -all -override
globalNetConnect TAVDD_ANA -type pgpin -pin TAVDD        -all -override
globalNetConnect TAVSS_ANA -type pgpin -pin TAVSS        -all -override
globalNetConnect PVDD18    -type pgpin -pin PVDD18       -inst u_ivr_macro -override
globalNetConnect VSS_CORE  -type pgpin -pin VSS          -inst u_ivr_macro -override
globalNetConnect AVDD18    -type pgpin -pin AVDD18       -inst u_ivr_macro -override
globalNetConnect AVDD09    -type pgpin -pin AVDD09       -inst u_ivr_macro -override
globalNetConnect VDD_CORE  -type pgpin -pin VDD_CORE_SNS -inst u_ivr_macro -override
applyGlobalNets

# Custom IVR Hard Macro (1380 x 700 um) in South core + 12 um placement halo
placeInstance u_ivr_macro 310.10 185.40 R0 -fixed
addHaloToBlock {12.0 12.0 12.0 12.0} u_ivr_macro
createPlaceBlockage -name blk_ivr_south_corridor -type hard -box {180.0 180.0 1820.0 910.8}

# 15 Compiled MC2 Hard SRAMs in North/East Core (8 um halos, signal pins facing inward)
source "${PNR}/place_srams.tcl"

# Stdcell rows restricted exclusively to Digital Core (182.0, 910.8)..(1817.9, 1818.0)
deleteRow -all
createRow -site core -area {182.0 910.8 1817.9 1818.0}
cutRow

# ----------------------------------------------------------------------------
# 4. Power Distribution Network (M7/M8/M9 Core Ring + Mesh + South IVR Trunks)
# ----------------------------------------------------------------------------
addRing -nets {VDD_CORE VSS_CORE} -type block_rings -around user_defined \
    -user_defined_region {176.0 908.0 1824.0 908.0 1824.0 1824.0 176.0 1824.0} \
    -layer {top M8 bottom M8 left M9 right M9} \
    -width {top 6.0 bottom 6.0 left 6.0 right 6.0} \
    -spacing {top 3.0 bottom 3.0 left 3.0 right 3.0} \
    -offset {top 2.0 bottom 2.0 left 2.0 right 2.0} -use_wire_group 0

addStripe -nets {VDD_CORE VSS_CORE} -layer M7 -direction vertical \
    -width 1.2 -spacing 1.2 -set_to_set_distance 20.0 \
    -start_from left -start_offset 6.0 -area {180.0 890.0 1820.0 1842.0} -create_pins 0
addStripe -nets {VDD_CORE VSS_CORE} -layer M8 -direction horizontal \
    -width 3.0 -spacing 2.0 -set_to_set_distance 45.0 \
    -start_from bottom -start_offset 15.0 -area {158.0 910.0 1842.0 1822.0} -create_pins 0
addStripe -nets {VDD_CORE VSS_CORE} -layer M9 -direction vertical \
    -width 4.0 -spacing 2.0 -set_to_set_distance 60.0 \
    -start_from left -start_offset 20.0 -area {178.0 890.0 1822.0 1842.0} -create_pins 0

# Dedicated South IVR collector buses (PVDD18, PGND/VSS_CORE, VDD_CORE_EXT, AVDD18, AVDD09)
editPowerVia -add_vias 1 -nets {VDD_CORE VSS_CORE PVDD18 AVDD18 AVDD09}
sroute -connect { blockPin padPin } -layerChangeRange { M1(1) M9(9) } \
    -blockPinTarget { nearestTarget } -padPinTarget { nearestTarget } \
    -allowJogging 1 -crossoverViaLayerRange { M1(1) M9(9) } \
    -nets { VDD_CORE VSS_CORE PVDD18 AVDD18 AVDD09 } -allowLayerChange 1
sroute -connect { corePin } -layerChangeRange { M1(1) M7(7) } \
    -corePinTarget { firstAfterRowEnd } -allowJogging 0 \
    -crossoverViaLayerRange { M1(1) M7(7) } -nets { VDD_CORE VSS_CORE } \
    -area { 180.0 908.0 1820.0 1824.0 } -allowLayerChange 1

# Endcaps & Well-Taps (site-specific 28nm physical cell names via env vars)
setEndCapMode -leftEdge $::env(ENDCAP_LEFT_CELL) -rightEdge $::env(ENDCAP_RIGHT_CELL) -boundary_tap false
addEndCap -prefix ENDCAP
addWellTap -cell $::env(WELLTAP_CELL) -cellInterval 30 -inRowOffset 10 -checkerBoard -prefix WELLTAP

# ----------------------------------------------------------------------------
# 5. Placement, Clock Tree Synthesis (Target Skew < 80 ps), & NanoRoute
# ----------------------------------------------------------------------------
# Preserve all 8 stressor banks (2,048+ LFSR toggling cells) across optimization
set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*] true
set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*/*] true

setPlaceMode -place_global_max_density 0.72 -place_detail_legalization_inst_gap 2
place_opt_design -out_dir "${RPT}/03_place_opt"

# CTS with balanced clock inverter/buffer tree & target skew 60 ps
set_ccopt_property buffer_cells   $::env(CTS_BUF_CELLS)
set_ccopt_property inverter_cells $::env(CTS_INV_CELLS)
set_ccopt_property target_skew 0.060
set_ccopt_property target_max_trans 0.120
create_ccopt_clock_tree_spec -file "${RPT}/ccopt.spec"
source "${RPT}/ccopt.spec"
ccopt_design -outDir "${RPT}/04_ccopt"

# Detailed Routing with Multi-Cut Via & Antenna Diode Repair
setNanoRouteMode -routeWithTimingDriven true -routeWithSiDriven true \
    -droutePostRouteSwapVia multiCut -drouteUseMultiCutViaEffort medium \
    -drouteFixAntenna true -routeInsertAntennaDiode true -routeAntennaCellName $::env(ANTENNA_DIODE_CELL)
routeDesign

# ----------------------------------------------------------------------------
# 6. Post-Route Setup + Hold Closure, DCAP/FILLER Insertion, & Signoff Exports
# ----------------------------------------------------------------------------
setExtractRCMode -engine postRoute -effortLevel medium -coupled true
setDelayCalMode -engine aae -SIAware true
setAnalysisMode -analysisType onChipVariation -cppr both

setOptMode -fixCap true -fixTran true -fixFanoutLoad true \
    -setupTargetSlack 0.220 -holdTargetSlack 0.045 -fixHoldAllowSetupTnsDegrade false
optDesign -postRoute -setup -outDir "${RPT}/05_postroute_setup"

set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*] false
set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*/*] false
optDesign -postRoute -hold  -outDir "${RPT}/05_postroute_hold"
set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*] true
set_dont_touch [get_cells -quiet u_soc_core/u_stressor/u_bank_*/*] true

# Maximize on-die VDD_CORE decoupling capacitance to suppress 1st droop
setFillerMode -corePrefix DCAP_FILL -diffCellViol true -core $::env(DCAP_CELL_LIST)
addFiller
setFillerMode -corePrefix STD_FILL -diffCellViol true -core $::env(FILLER_CELL_LIST)
addFiller
applyGlobalNets
ecoRoute -fix_drc
extractRC

verifyConnectivity -type all -noAntenna -report "${RPT}/06_final_conn.rpt"
verifyProcessAntenna -report "${RPT}/06_final_antenna.rpt"
verify_drc -limit 1000 -report "${RPT}/06_final_drc.rpt"
saveDesign "${CKPT}/06_signoff.enc"

# Export Tapeout Deliverables
saveNetlist "${OUT}/shan_chip_top_pnr.v" -excludeLeafCell
saveNetlist "${OUT}/shan_chip_top_pnr_pg.v" -includePowerGround -includePhysicalInst -excludeLeafCell -excludeCellInst [list $BONDPAD_CELL]
defOut -floorplan -netlist -routing "${OUT}/shan_chip_top.def"
rcOut -rc_corner rc_typ    -spef "${OUT}/shan_chip_top.spef.gz"
rcOut -rc_corner rc_cworst -spef "${OUT}/shan_chip_top_cworst.spef.gz"
rcOut -rc_corner rc_cbest  -spef "${OUT}/shan_chip_top_cbest.spef.gz"
write_sdf -view view_tt -edges check_edge -recrem split -setuphold merge_when_paired "${OUT}/shan_chip_top.sdf"
streamOut "${OUT}/shan_chip_top_dig.gds" \
    -mapFile "${PNR}/gdsout_6X1Z1U.map" \
    -libName DesignLib -structureName shan_chip_top -units 1000 -mode ALL
exit
