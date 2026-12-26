#!/usr/bin/env bash
# ============================================================================
# Chipyard ShanAISoCConfig (Rocket + 8x8 INT8 Gemmini) Elaboration Wrapper
# VLSI_Shan 28nm AI SoC + Proactive IVR Tutorial (Chapter 07)
#
# Required environment variables (supplied by local site setup):
#   CHIPYARD_ROOT       : Local Chipyard repository checkout
#   TAPEOUT_WORK        : Local NDA tapeout workspace (output RTL staging)
# Optional environment variables:
#   CHIPYARD_CONDA_ENV  : Conda environment with Java/sbt/verilator/firtool
#   CONDA_SH            : Path to conda.sh profile script
#   ESPRESSO_BIN_DIR    : Directory containing espresso binary (avoids QMC OOM)
#   CONFIG              : Chipyard Scala config class (default: ShanAISoCConfig)
# ============================================================================
set -euo pipefail

: "${CHIPYARD_ROOT:?Set CHIPYARD_ROOT to your local Chipyard checkout}"
: "${TAPEOUT_WORK:?Set TAPEOUT_WORK to your local NDA tapeout workspace}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TUTORIAL_RTL_DIR="$(cd "${SCRIPT_DIR}/../rtl" && pwd)"
CONFIG="${CONFIG:-ShanAISoCConfig}"
CFG_SRC="${TUTORIAL_RTL_DIR}/chipyard_config/ShanAISoCConfigs.scala"
CFG_LINK="${CHIPYARD_ROOT}/generators/chipyard/src/main/scala/config/ShanAISoCConfigs.scala"
OUT_DIR="${TAPEOUT_WORK}/rtl/chipyard_gen"
LOG="${TAPEOUT_WORK}/rtl/chipyard_elaborate_${CONFIG}.log"

mkdir -p "$(dirname "${LOG}")"

# Always keep CHIPYARD_ROOT clean of untracked tutorial symlinks
cleanup() {
  rm -f "${CFG_LINK}"
}
trap cleanup EXIT

ln -sfn "${CFG_SRC}" "${CFG_LINK}"

if [[ -n "${CONDA_SH:-}" && -f "${CONDA_SH}" && -n "${CHIPYARD_CONDA_ENV:-}" ]]; then
  # shellcheck disable=SC1090
  source "${CONDA_SH}"
  set +u
  conda activate "${CHIPYARD_CONDA_ENV}"
  set -u
fi

export JAVA_HEAP_SIZE="${JAVA_HEAP_SIZE:-32G}"
export JAVA_TMP_DIR="${TAPEOUT_WORK}/rtl/.java_tmp"
mkdir -p "${JAVA_TMP_DIR}"
export JAVA_TOOL_OPTIONS="-Xmx${JAVA_HEAP_SIZE} -Xss16M -XX:-UseGCOverheadLimit -Djava.io.tmpdir=${JAVA_TMP_DIR}"

if [[ -n "${ESPRESSO_BIN_DIR:-}" && -d "${ESPRESSO_BIN_DIR}" ]]; then
  export PATH="${ESPRESSO_BIN_DIR}:${PATH}"
fi
if [[ -f "${CHIPYARD_ROOT}/scripts/fix-open-files.sh" ]]; then
  set +u
  # shellcheck disable=SC1091
  source "${CHIPYARD_ROOT}/scripts/fix-open-files.sh"
  set -u
fi

echo "[chipyard_elab] Elaborating CONFIG=${CONFIG} from ${CHIPYARD_ROOT}"
cd "${CHIPYARD_ROOT}/sims/verilator"
make verilog CONFIG="${CONFIG}" -j1 2>&1 | tee "${LOG}"

GEN="${CHIPYARD_ROOT}/sims/verilator/generated-src/chipyard.harness.TestHarness.${CONFIG}"
if [[ ! -d "${GEN}" ]]; then
  echo "[chipyard_elab] ERROR: missing generated directory ${GEN}" >&2
  exit 1
fi

rm -rf "${OUT_DIR}"
mkdir -p "${OUT_DIR}"
cp -a "${GEN}"/. "${OUT_DIR}"/
rm -rf "${GEN}"

echo "[chipyard_elab] PASS: staged elaborated RTL to ${OUT_DIR}"
find "${OUT_DIR}" -maxdepth 2 -name "*.mems.conf" -print
