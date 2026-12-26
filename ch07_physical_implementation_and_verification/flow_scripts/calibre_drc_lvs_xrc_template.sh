#!/usr/bin/env bash
# =============================================================================
# calibre_drc_lvs_xrc_template.sh
# End-to-End Signoff Script for Custom IVR Macro (`shan_ivr_macro`)
#
# Required environment variables (set privately outside Git):
#   TAPEOUT_WORK       - Local foundry tapeout workspace (outside Git repo!)
#   PDK_ROOT           - Foundry 28nm 1P9M_6X1Z1U_UT-AlRDL PDK root
#   IC_CSHRC           - Cadence Virtuoso IC23.1 environment script
#   CALIBRE_CSHRC      - Siemens Calibre environment script
#   SPECTRE_CSHRC      - Cadence Spectre APS environment script
# =============================================================================
set -euo pipefail

: "${TAPEOUT_WORK:?Set TAPEOUT_WORK to your local tapeout directory}"
: "${PDK_ROOT:?Set PDK_ROOT to your foundry 28nm PDK directory}"
: "${IC_CSHRC:?Set IC_CSHRC to your Virtuoso setup script}"
: "${CALIBRE_CSHRC:?Set CALIBRE_CSHRC to your Calibre setup script}"

OA_DIR="${TAPEOUT_WORK}/ivr_oa"
PEX_DIR="${TAPEOUT_WORK}/ivr_pex"
mkdir -p "${OA_DIR}" "${PEX_DIR}"

echo "[1/4] Generating OA layout & streaming GDSII via Virtuoso IC23.1..."
cd "${OA_DIR}"
tcsh -c "source ${IC_CSHRC} && \
  xvfb-run -a -s '-screen 0 1280x1024x24' virtuoso -nograph -replay gen_shan_ivr_macro.il -log build_ivr.log && \
  strmout -library shan_ivr_lib -topCell shan_ivr_macro -view layout -strmFile shan_ivr_macro.gds -logFile strmout.log"

echo "[2/4] Running Hierarchical Calibre LVS..."
tcsh -c "source ${CALIBRE_CSHRC} && calibre -lvs -hier -turbo 8 calibre_ivr.lvs >& calibre_ivr_lvs.log"
grep -E "OVERALL|CORRECT|INCORRECT|Ports:|Nets:|Total Inst:" shan_ivr_macro.lvs.rep | head -n 15

echo "[3/4] Running Block-Level Calibre DRC..."
tcsh -c "source ${CALIBRE_CSHRC} && calibre -drc -hier -turbo 8 calibre_ivr.drc >& calibre_ivr_drc.log"

echo "[4/4] Running Calibre xRC Hierarchical Parasitic Extraction (R + C + CC + LDE)..."
cd "${PEX_DIR}"
tcsh -c "source ${CALIBRE_CSHRC} && \
  calibre -64 -xrc -phdb -turbo 8 calibre_ivr_pex.rcx >& xrc_phdb.log && \
  calibre -64 -xrc -pdb -rcc -turbo 8 calibre_ivr_pex.rcx >& xrc_pdb.log && \
  calibre -64 -xrc -fmt -rcc calibre_ivr_pex.rcx >& xrc_fmt.log"

echo "Done! Extracted post-layout netlist: ${PEX_DIR}/shan_ivr_macro_pex.spi"
