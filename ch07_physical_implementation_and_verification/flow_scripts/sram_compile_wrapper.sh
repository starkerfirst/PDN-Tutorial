#!/usr/bin/env bash
# ============================================================================
# TSMC 28nm HPC+ Hard SRAM Macro Compiler & Library Compiler Wrapper
# VLSI_Shan 28nm AI SoC + Proactive IVR Tutorial (Chapter 07)
#
# Required environment variables (supplied by local site setup):
#   TSMC28_PDK_ROOT     : Root of TSMC 28nm HPC+ PDK / SRAM compiler tree
#   TAPEOUT_WORK        : Local NDA tapeout workspace (never committed to Git)
#   MC2_INSTALL_DIR     : Path to MC2 compiler installation (bin/ on PATH)
#   LM_LICENSE_FILE     : Site FLEXlm license specification for MC2
#   LC_SHELL            : Path to working Synopsys Library Compiler (e.g., X-2025.06-SP3)
#   SNPSLMD_LICENSE_FILE: Site Synopsys license specification for lc_shell
#
# Usage:
#   ./sram_compile_wrapper.sh                       # compile full ShanAISoC macro set
#   ./sram_compile_wrapper.sh uhdspsram 1024x64m4s sp_1024x64
# ============================================================================
set -euo pipefail

: "${TSMC28_PDK_ROOT:?Set TSMC28_PDK_ROOT to your local TSMC 28nm HPC+ PDK root}"
: "${TAPEOUT_WORK:?Set TAPEOUT_WORK to your local NDA tapeout workspace}"
: "${MC2_INSTALL_DIR:?Set MC2_INSTALL_DIR to your MC2 installation directory}"
: "${LC_SHELL:=lc_shell}"

SRAM_COMP_ROOT="${TSMC28_SRAM_COMPILER:-${TSMC28_PDK_ROOT}/SRAM/Compiler}"
SRAM_WORK="${TAPEOUT_WORK}/sram"
CORNERS="${SRAM_LIB_CORNERS:-tt0p9v25c ssg0p81v0c ssg0p9v0c ffg0p99v125c ffg1p05v125c}"

export PATH="${MC2_INSTALL_DIR}/bin:${PATH}"
mkdir -p "${SRAM_WORK}"

compile_one_macro() {
  local family="$1"
  local cfg="$2"
  local subdir="$3"
  local mc_home script
  local extra_flags=()

  case "${family}" in
    uhdspsram)
      mc_home="${SRAM_COMP_ROOT}/tsn28hpcpuhdspsram_20120200_170a"
      script="tsn28hpcpuhdspsram_170a.pl"
      extra_flags=(-NonBIST -NonSLP -NonSD)
      ;;
    uhddpsram)
      mc_home="${SRAM_COMP_ROOT}/tsn28hpcpuhddpsram_20120200_170a"
      script="tsn28hpcpuhddpsram_170a.pl"
      extra_flags=(-NonAWT)
      ;;
    1prf)
      mc_home="${SRAM_COMP_ROOT}/tsn28hpcp1prf_20120200_130a"
      script="tsn28hpcp1prf_130a.pl"
      extra_flags=(-NonBIST -NonSLP -NonSD)
      ;;
    *)
      echo "[sram_compile] ERROR: unsupported family '${family}'" >&2
      exit 1
      ;;
  esac

  export MC_HOME="${mc_home}"
  local out="${SRAM_WORK}/${subdir}"
  mkdir -p "${out}"
  printf '%s\n' "${cfg}" > "${out}/config.txt"

  echo "[sram_compile] Compiling ${family} ${cfg} -> ${out}"
  (
    cd "${out}"
    perl "${mc_home}/${script}" -file config.txt "${extra_flags[@]}" \
      -VERILOG -LEF -NLDM -GDSII -SPICE -DATASHEET
  ) > "${out}/compile.log" 2>&1

  local mdir
  mdir="$(find "${out}" -maxdepth 1 -mindepth 1 -type d -name 'ts*' | head -n 1)"
  if [[ -z "${mdir}" ]]; then
    echo "[sram_compile] ERROR: MC2 produced no macro directory in ${out}" >&2
    tail -n 30 "${out}/compile.log" >&2
    exit 1
  fi

  # Convert selected NLDM .lib corners to Synopsys .db using Library Compiler
  mkdir -p "${mdir}/DB"
  for corner in ${CORNERS}; do
    local lib
    lib="$(find "${mdir}/NLDM" -maxdepth 1 -name "*_${corner}.lib" | head -n 1 || true)"
    [[ -n "${lib}" ]] || continue
    local base db tcl log
    base="$(basename "${lib}" .lib)"
    db="${mdir}/DB/${base}.db"
    tcl="${mdir}/DB/${base}.lc.tcl"
    log="${mdir}/DB/${base}.lc.log"
    cat > "${tcl}" <<EOF
read_lib ${lib}
write_lib [get_object_name [get_libs *]] -format db -output ${db}
exit
EOF
    env -i HOME="${HOME}" PATH="/usr/bin:/bin:$(dirname "${LC_SHELL}")" \
      SNPSLMD_LICENSE_FILE="${SNPSLMD_LICENSE_FILE:-}" \
      "${LC_SHELL}" -f "${tcl}" > "${log}" 2>&1
    test -s "${db}" || {
      echo "[sram_compile] ERROR: failed to generate ${db}" >&2
      tail -n 20 "${log}" >&2
      exit 1
    }
    echo "[sram_compile]   DB OK: $(basename "${db}")"
  done

  # Verify all required tapeout collateral views exist and are non-empty
  for glob in "GDSII/*.gds" "LEF/*.lef" "SPICE/*.spi" "VERILOG/*tt0p9v25c.v" \
              "NLDM/*tt0p9v25c.lib" "DB/*tt0p9v25c.db" "DATASHEET/*tt0p9v25c.ds"; do
    local hit
    hit="$(compgen -G "${mdir}/${glob}" | head -n 1 || true)"
    if [[ -z "${hit}" || ! -s "${hit}" ]]; then
      echo "[sram_compile] ERROR: missing collateral ${mdir}/${glob}" >&2
      exit 1
    fi
  done
  echo "[sram_compile] VERIFIED $(basename "${mdir}")"
}

if [[ $# -eq 3 ]]; then
  compile_one_macro "$1" "$2" "$3"
else
  # Default ShanAISoC 2.0x2.0 mm macro suite (15 instances, ~0.212 mm^2 total SRAM area)
  compile_one_macro uhdspsram 2048x64m4s sp_2048x64   # 32 KiB System SRAM (2x)
  compile_one_macro uhdspsram 1024x64m4s sp_1024x64   # 32 KiB Gemmini Scratchpad (4x)
  compile_one_macro uhdspsram 512x64m4s  sp_512x64    # Rocket 4 KiB L1 D$ data (1x)
  compile_one_macro uhdspsram 512x32m4s  sp_512x32    # Rocket 4 KiB L1 I$ data (2x)
  compile_one_macro uhdspsram 64x32m4s   sp_64x32     # Rocket L1 I$/D$ tag arrays (2x)
  compile_one_macro uhddpsram 256x128m4m dp_256x128   # 16 KiB Gemmini DP Accumulator (4x)
fi
