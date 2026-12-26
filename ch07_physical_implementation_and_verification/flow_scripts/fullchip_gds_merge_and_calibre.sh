#!/usr/bin/env bash
# ==============================================================================
# Full-Chip Hierarchical GDSII Merge, Sealring, Official Dummy Fill, and
# Calibre Physical Signoff Flow (Antenna DRC, Hierarchical LVS, Full-Chip DRC)
# ==============================================================================
# Parameterized reference script for a 28nm 1P9M (6X1Z1U + UT-AlRDL) 2.0x2.0 mm
# mixed-signal SoC tapeout. Set all environment variables below to match your
# local foundry PDK, library, and EDA tool installation before running.
# ==============================================================================
set -euo pipefail

# --- Required Environment Variables (override via shell or config file) -------
: "${TAPEOUT_WORK:?Set TAPEOUT_WORK to your tapeout root working directory}"
: "${PDK_ROOT:?Set PDK_ROOT to your 28nm foundry PDK root directory}"
: "${CALIBRE_CSHRC:?Set CALIBRE_CSHRC to your Calibre environment setup script}"

# Upstream signed-off design inputs (read-only)
TOP_CELL="${TOP_CELL:-shan_chip_top}"
DIE_W_UM="${DIE_W_UM:-2000.0}"
DIE_H_UM="${DIE_H_UM:-2000.0}"
THREADS="${THREADS:-16}"

DIG_GDS="${DIG_GDS:-${TAPEOUT_WORK}/pnr/out/${TOP_CELL}_dig.gds}"
PNR_PG_V="${PNR_PG_V:-${TAPEOUT_WORK}/pnr/out/${TOP_CELL}_pnr_pg.v}"
IVR_GDS="${IVR_GDS:-${TAPEOUT_WORK}/ivr_oa/shan_ivr_macro.gds}"
IVR_CDL="${IVR_CDL:-${TAPEOUT_WORK}/ivr_oa/shan_ivr_macro_lvs.cdl}"
SRAM_ROOT="${SRAM_ROOT:-${TAPEOUT_WORK}/sram}"

# Foundry library paths (set according to your local PDK layout)
: "${STDCELL_GDS:?Set STDCELL_GDS to the 28nm standard-cell GDSII library}"
: "${STDCELL_SPI:?Set STDCELL_SPI to the 28nm standard-cell SPICE/CDL netlist}"
: "${IO_GDS:?Set IO_GDS to the 28nm 1.8V 9M IO pad library GDSII}"
: "${IO_SPI:?Set IO_SPI to the 28nm 1.8V 9M IO pad library SPICE/CDL}"
: "${BONDPAD_GDS:?Set BONDPAD_GDS to the 28nm 9M CUP wirebond pad GDSII}"
: "${SEALRING_BKM_GDS:?Set SEALRING_BKM_GDS to the foundry Sealring BKM GDSII}"

# Official Calibre signoff decks
: "${ANTENNA_DECK:?Set ANTENNA_DECK to the 9M Calibre Antenna DRC deck}"
: "${DRC_DECK:?Set DRC_DECK to the 1P9M Calibre Full-Chip DRC deck}"
: "${LVS_DECK:?Set LVS_DECK to the 1P9M Calibre LVS deck}"
: "${LVS_SOURCE_ADDED:?Set LVS_SOURCE_ADDED to the PDK Calibre LVS source.added}"
: "${DUMMY_OD_PO_DECK:?Set DUMMY_OD_PO_DECK to the Calibre Dummy OD/PO fill deck}"
: "${DUMMY_METAL_VIA_DECK:?Set DUMMY_METAL_VIA_DECK to the Calibre Dummy Metal/Via fill deck}"

FULL_DIR="${TAPEOUT_WORK}/fullchip"
mkdir -p "${FULL_DIR}"/{scripts,sealring,dummy,ant,lvs,drc,reports}

run_calibre() {
  tcsh -c "source \"${CALIBRE_CSHRC}\" && $*"
}

echo "[1/7] Hierarchical GDSII Merge (Digital PnR + IVR Macro + 6 SRAM Types + Stdcell + IO + CUP Pads)"
SRAM_GDS_ARGS=()
while IFS= read -r gds_f; do
  SRAM_GDS_ARGS+=(-in "${gds_f}")
done < <(find "${SRAM_ROOT}" -type f -path "*/GDSII/*.gds" | sort)

run_calibre "calibredrv -a layout filemerge \
  -in \"${DIG_GDS}\" \
  -in \"${IVR_GDS}\" \
  ${SRAM_GDS_ARGS[*]} \
  -in \"${STDCELL_GDS}\" \
  -in \"${IO_GDS}\" \
  -in \"${BONDPAD_GDS}\" \
  -out \"${FULL_DIR}/${TOP_CELL}_merged_raw.gds\" \
  -topcell \"${TOP_CELL}\" \
  -mode overwrite -smartdiff"

# Post-merge physical hygiene:
#   (a) Replace any PnR -useOverlap IO fillers with exact non-overlapping tiles
#   (b) Apply any verified routing ECOs in ${FULL_DIR}/scripts/ (never editing upstream PnR)
if [[ -f "${FULL_DIR}/scripts/fix_io_fillers.tcl" ]]; then
  run_calibre "calibredrv \"${FULL_DIR}/scripts/fix_io_fillers.tcl\""
else
  cp -f "${FULL_DIR}/${TOP_CELL}_merged_raw.gds" "${FULL_DIR}/${TOP_CELL}_merged.gds"
fi
if [[ -f "${FULL_DIR}/scripts/fix_tie_shorts.tcl" ]]; then
  run_calibre "calibredrv \"${FULL_DIR}/scripts/fix_tie_shorts.tcl\""
fi

# Verify 0 undefined SREF cells and exact 2000x2000 um die boundary
run_calibre "calibredrv -a layout peek \"${FULL_DIR}/${TOP_CELL}_merged.gds\" -topcells -undefcells -precision"

echo "[2/7] Full-Chip Calibre Antenna DRC (Pre-Dummy-Fill)"
sed \
  -e "s|LAYOUT PATH .*|LAYOUT PATH \"${FULL_DIR}/${TOP_CELL}_merged.gds\"|" \
  -e "s|LAYOUT PRIMARY .*|LAYOUT PRIMARY \"${TOP_CELL}\"|" \
  -e "s|DRC SUMMARY REPORT .*|DRC SUMMARY REPORT \"${FULL_DIR}/ant/${TOP_CELL}_ant.rep\"|" \
  -e "s|DRC RESULTS DATABASE .*|DRC RESULTS DATABASE \"${FULL_DIR}/ant/${TOP_CELL}_ant.db\" ASCII|" \
  "${ANTENNA_DECK}" > "${FULL_DIR}/ant/calibre_ant.drc"
(cd "${FULL_DIR}/ant" && run_calibre "calibre -drc -hier -turbo ${THREADS} calibre_ant.drc >& calibre_ant.log")

echo "[3/7] Build 1P9M ${DIE_W_UM}x${DIE_H_UM} um Guard/Sealring Frame (0..24 um perimeter, clear of CUP bondpads)"
if [[ -f "${FULL_DIR}/scripts/build_sealring_1p9m_2x2mm.tcl" ]]; then
  run_calibre "calibredrv \"${FULL_DIR}/scripts/build_sealring_1p9m_2x2mm.tcl\""
fi

echo "[4/7] Official Calibre Dummy OD/PO (FEOL) & Dummy Metal/Via (BEOL) Insertion"
# Stage A: Merge core + sealring -> run FEOL Dummy OD/PO deck (ChipWindowUsed 0..2000 um, WithSealring)
(cd "${FULL_DIR}/dummy" && run_calibre "calibre -drc -hier -turbo ${THREADS} run_dummy_od_po.drc >& dummy_od_po.log")
# Stage B: Merge core + sealring + dummy_od_po -> run BEOL 1P9M Dummy Metal/Via deck (respects FEOL TCDDMY)
(cd "${FULL_DIR}/dummy" && run_calibre "calibre -drc -hier -turbo ${THREADS} run_dummy_metal_via.drc >& dummy_metal_via.log")

echo "[5/7] Assemble Final Tapeout GDSII (${TOP_CELL}_tapeout.gds)"
run_calibre "calibredrv \"${FULL_DIR}/scripts/build_tapeout_gds.tcl\""
run_calibre "calibredrv -a layout peek \"${FULL_DIR}/${TOP_CELL}_tapeout.gds\" -topcells -undefcells -precision"

echo "[6/7] Full-Chip Hierarchical Transistor-Level Calibre LVS (v2lvs + calibre -lvs -hier)"
SRAM_SPI_ARGS=()
while IFS= read -r spi_f; do
  SRAM_SPI_ARGS+=(-s "${spi_f}")
done < <(find "${SRAM_ROOT}" -type f -path "*/SPICE/*.spi" | sort)

# Use explicit MSB:LSB Verilog shell declarations for SRAM macros so v2lvs preserves bus bit order
run_calibre "v2lvs \
  -v \"${PNR_PG_V}\" \
  -l \"${FULL_DIR}/lvs/sram_shells.v\" \
  -s \"${LVS_SOURCE_ADDED}\" \
  -s \"${STDCELL_SPI}\" \
  -s \"${IO_SPI}\" \
  -s \"${IVR_CDL}\" \
  -s \"${FULL_DIR}/lvs/io_fill_stubs.cdl\" \
  ${SRAM_SPI_ARGS[*]} \
  -o \"${FULL_DIR}/lvs/${TOP_CELL}_lvs.cdl\" \
  -s0 VSS_CORE -s1 VDD_CORE -addpin VDD_CORE -addpin VSS_CORE"

(cd "${FULL_DIR}/lvs" && run_calibre "calibre -lvs -hier -hcell hcells.list -turbo ${THREADS} calibre_fullchip.lvs >& calibre_fullchip_lvs.log")

echo "[7/7] Full-Chip Calibre Physical DRC on Final Tapeout GDSII (WITH_SEALRING, WIRE_BOND, WITH_APRDL, CHECK_LOW_DENSITY)"
# Run sequentially after LVS so floating hierarchical DRC/LVS licenses do not contend
(cd "${FULL_DIR}/drc" && run_calibre "calibre -drc -hier -turbo ${THREADS} calibre_fullchip.drc >& calibre_fullchip_drc.log")

echo "=== Full-Chip GDSII Merge & Calibre Signoff Flow Complete ==="
