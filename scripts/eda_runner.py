"""
EDA Runner & Waveform Parser for the VLSI_Shan (VLSI 2026) Tutorial.

Wraps real industry EDA tools installed on this server:
  - Cadence Spectre 24.1 (analog/power/PDN circuit + Verilog-A + ac/stb/tran)
  - Cadence Xcelium 25.03 (synthesizable Verilog RTL simulation)
  - TSMC 28nm HPC+ 1.8V BSIM4 PDK (nch_18_mac / pch_18_mac)

Organized in a clean per-chapter subfolder layout (`ch00_*` .. `ch06_*`),
automatically passing all chapter `spectre/` and `veriloga/` directories to
Spectre `-I` and deleting bulky temporary `.raw` / `xcelium.d` artifacts
immediately after parsing compact numpy waveforms.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, List, Optional, Any

import numpy as np

# ---------------------------------------------------------------------------
# Project directory layout (per-chapter subfolders) & configurable EDA paths
# ---------------------------------------------------------------------------
SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
TMP_SIM_DIR = PROJECT_ROOT / "tmp_sim"

CHAPTER_SLUGS: Dict[int, str] = {
    0: "ch00_vr_fundamentals",
    1: "ch01_buck_power_stage",
    2: "ch02_feedback_pcmc_stability",
    3: "ch03_pdn_modeling_iir",
    4: "ch04_bandwidth_matched_prediction",
    5: "ch05_adaptive_pdn_emulator",
    6: "ch06_full_system_cosim",
    7: "ch07_physical_implementation_and_verification",
}

CHAPTER_NOTEBOOKS: Dict[int, str] = {
    0: "00_vr_fundamentals_taxonomy_and_circuits.ipynb",
    1: "01_buck_basics_and_28nm_power_stage.ipynb",
    2: "02_feedback_pcmc_and_stability.ipynb",
    3: "03_pdn_modeling_and_iir_filter.ipynb",
    4: "04_bandwidth_matched_power_prediction.ipynb",
    5: "05_adaptive_pdn_emulator_calibration.ipynb",
    6: "06_full_system_cosim_and_verification.ipynb",
    7: "07_physical_implementation_and_verification.ipynb",
}

CH_DIRS: Dict[int, Path] = {k: PROJECT_ROOT / slug for k, slug in CHAPTER_SLUGS.items()}

# Configure local EDA tool environment scripts & 28nm PDK model path via env vars
# (No site-specific paths or foundry NDA filenames are hardcoded in this public repo.)
SPECTRE_CSHRC = os.environ.get("SPECTRE_CSHRC", "")
XCELIUM_CSHRC = os.environ.get("XCELIUM_CSHRC", "")
TSMC28_MODEL_FILE = os.environ.get("TSMC28_MODEL_FILE", "")


def ch_dir(ch: int) -> Path:
    p = CH_DIRS[ch]
    p.mkdir(parents=True, exist_ok=True)
    return p


def ch_nb_path(ch: int) -> Path:
    return ch_dir(ch) / CHAPTER_NOTEBOOKS[ch]


def ch_sub(ch: int, sub: str) -> Path:
    p = ch_dir(ch) / sub
    p.mkdir(parents=True, exist_ok=True)
    return p


def all_include_dirs() -> List[Path]:
    dirs: List[Path] = []
    for cdir in CH_DIRS.values():
        for sub in ("spectre", "veriloga"):
            p = cdir / sub
            if p.exists():
                dirs.append(p)
    return dirs


def _infer_ch_from_name(filename: str) -> Optional[int]:
    m = re.match(r"^ch0?(\d)_", filename)
    if m:
        return int(m.group(1))
    return None


def find_file(sub: str, filename: str, ch: Optional[int] = None) -> Path:
    """Locate an asset (spectre/veriloga/rtl/data/figures) across chapter folders."""
    if ch is not None:
        cand = CH_DIRS[ch] / sub / filename
        if cand.exists():
            return cand
    inferred = _infer_ch_from_name(filename)
    if inferred is not None:
        cand = CH_DIRS[inferred] / sub / filename
        if cand.exists():
            return cand
    for cdir in CH_DIRS.values():
        cand = cdir / sub / filename
        if cand.exists():
            return cand
    raise FileNotFoundError(f"Asset '{sub}/{filename}' not found in any chapter folder.")


# ---------------------------------------------------------------------------
# Spectre PSF ASCII parser (handles tran, ac, stb, dc, dc-sweep)
# ---------------------------------------------------------------------------
_RE_REAL = re.compile(r'^"([^"]+)"\s+([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)$')
_RE_COMPLEX = re.compile(
    r'^"([^"]+)"\s+\(([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s+'
    r'([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\)$'
)
_RE_DC_SCALAR = re.compile(
    r'^"([^"]+)"\s+"[^"]*"\s+([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)'
)


def parse_psfascii(filepath: Path | str) -> Dict[str, np.ndarray]:
    """Parse a Spectre PSF ASCII output file (.tran.tran, .ac, .stb, .dc)."""
    filepath = Path(filepath)
    if not filepath.exists():
        raise FileNotFoundError(f"PSF ASCII file not found: {filepath}")

    in_value = False
    buffers: Dict[str, List[Any]] = {}
    is_complex: Dict[str, bool] = {}

    with filepath.open("r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line:
                continue
            if not in_value:
                if line == "VALUE":
                    in_value = True
                continue
            if line == "END":
                break

            m = _RE_COMPLEX.match(line)
            if m:
                name = m.group(1)
                val = complex(float(m.group(2)), float(m.group(3)))
                buffers.setdefault(name, []).append(val)
                is_complex[name] = True
                continue

            m = _RE_REAL.match(line)
            if m:
                name = m.group(1)
                val = float(m.group(2))
                buffers.setdefault(name, []).append(val)
                continue

            m = _RE_DC_SCALAR.match(line)
            if m:
                name = m.group(1)
                val = float(m.group(2))
                buffers.setdefault(name, []).append(val)
                continue

    result: Dict[str, np.ndarray] = {}
    for k, v in buffers.items():
        dtype = np.complex128 if is_complex.get(k, False) else np.float64
        result[k] = np.asarray(v, dtype=dtype)
    return result


def parse_stb_margin(filepath: Path | str) -> Dict[str, float]:
    """Extract phaseMargin, phaseMarginFreq, gainMargin, gainMarginFreq from .margin.stb."""
    filepath = Path(filepath)
    metrics: Dict[str, float] = {}
    if not filepath.exists():
        return metrics
    text = filepath.read_text(encoding="utf-8", errors="ignore")
    for key in ("phaseMargin", "phaseMarginFreq", "gainMargin", "gainMarginFreq"):
        m = re.search(
            rf'"{key}"\s+"[^"]*"\s+([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)',
            text,
        )
        if m:
            metrics[key] = float(m.group(1))
    return metrics


# ---------------------------------------------------------------------------
# Cadence Spectre runner
# ---------------------------------------------------------------------------
def run_spectre(
    scs_path: Path | str,
    run_name: str,
    params: Optional[Dict[str, str]] = None,
    extra_include_dirs: Optional[List[Path | str]] = None,
    keep_raw: bool = False,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Execute Cadence Spectre 24.1 on `scs_path` and return parsed analysis data."""
    scs_path = Path(scs_path).resolve()
    if not scs_path.exists():
        raise FileNotFoundError(f"Spectre netlist not found: {scs_path}")

    TMP_SIM_DIR.mkdir(parents=True, exist_ok=True)
    workdir = TMP_SIM_DIR / f"spectre_{run_name}"
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    raw_text = scs_path.read_text(encoding="utf-8")
    needs_model_sub = "$TSMC28_MODEL_FILE" in raw_text
    if needs_model_sub and not TSMC28_MODEL_FILE:
        raise EnvironmentError(
            "Environment variable TSMC28_MODEL_FILE must point to your local 28nm 1.8V BSIM4 model file "
            "before executing transistor-level Spectre netlists."
        )

    if params or needs_model_sub:
        if needs_model_sub:
            raw_text = raw_text.replace("$TSMC28_MODEL_FILE", TSMC28_MODEL_FILE)
        orig_lines = raw_text.splitlines()
        wrapper = workdir / f"{run_name}.scs"
        new_lines = []
        replaced_keys = set()
        for line in orig_lines:
            stripped = line.strip()
            if params and stripped.startswith("parameters "):
                tokens = stripped.split()
                new_tokens = ["parameters"]
                for tok in tokens[1:]:
                    if "=" in tok:
                        k, _ = tok.split("=", 1)
                        if k in params:
                            new_tokens.append(f"{k}={params[k]}")
                            replaced_keys.add(k)
                            continue
                    new_tokens.append(tok)
                new_lines.append(" ".join(new_tokens))
            else:
                new_lines.append(line)
        remaining = {k: v for k, v in (params or {}).items() if k not in replaced_keys}
        if remaining:
            idx = 1 if new_lines and new_lines[0].strip().startswith("simulator lang") else 0
            new_lines.insert(idx, "parameters " + " ".join(f"{k}={v}" for k, v in remaining.items()))
        wrapper.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
        target_scs = wrapper
    else:
        target_scs = scs_path

    inc_dirs = [scs_path.parent] + all_include_dirs()
    if extra_include_dirs:
        inc_dirs.extend(Path(d).resolve() for d in extra_include_dirs)
    # Deduplicate preserving order
    seen = set()
    uniq_inc = []
    for d in inc_dirs:
        if d not in seen:
            seen.add(d)
            uniq_inc.append(d)
    inc_flags = " ".join(f"-I{shlex.quote(str(d))}" for d in uniq_inc)

    raw_dir = workdir / "sim.raw"
    log_file = workdir / "spectre.log"
    ahdl_dir = workdir / "ahdl_cache"

    src_cmd = f"source {shlex.quote(SPECTRE_CSHRC)}; " if SPECTRE_CSHRC else ""
    csh_cmd = (
        f"{src_cmd}"
        f"setenv CDS_SKIP_OS_CHECK_ON_STARTUP 1; "
        f"cd {shlex.quote(str(workdir))} && "
        f"spectre +escchars -format psfascii {inc_flags} "
        f"-ahdllibdir {shlex.quote(str(ahdl_dir))} "
        f"-raw {shlex.quote(str(raw_dir))} "
        f"=log {shlex.quote(str(log_file))} "
        f"{shlex.quote(str(target_scs))}"
    )

    t0 = time.time()
    proc = subprocess.run(
        ["csh", "-c", csh_cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    elapsed = time.time() - t0

    log_text = log_file.read_text(encoding="utf-8", errors="ignore") if log_file.exists() else proc.stdout
    if proc.returncode != 0 or "terminated prematurely" in log_text:
        err_lines = [l for l in log_text.splitlines() if "ERROR" in l or "FATAL" in l or "error" in l.lower()]
        snippet = "\n".join(err_lines[-25:]) if err_lines else log_text[-1500:]
        raise RuntimeError(
            f"Cadence Spectre failed for '{run_name}' (rc={proc.returncode}):\n{snippet}"
        )

    analyses: Dict[str, Dict[str, np.ndarray]] = {}
    stb_margins: Dict[str, Dict[str, float]] = {}

    if raw_dir.exists():
        for fpath in sorted(raw_dir.iterdir()):
            name = fpath.name
            if name == "logFile" or fpath.is_dir():
                continue
            if name.endswith(".margin.stb"):
                stem = name.replace(".margin.stb", "")
                stb_margins[stem] = parse_stb_margin(fpath)
            elif name.endswith((".tran.tran", ".ac", ".stb", ".dc")):
                stem = name.split(".")[0]
                analyses[stem] = parse_psfascii(fpath)

    if verbose:
        summary = ", ".join(
            f"{k}({len(next(iter(v.values()))) if v else 0} pts)"
            for k, v in analyses.items()
        )
        print(f"[Spectre] {run_name}: OK in {elapsed:.2f}s | {summary}")

    if not keep_raw:
        shutil.rmtree(workdir, ignore_errors=True)

    return {
        "analyses": analyses,
        "stb_margins": stb_margins,
        "elapsed_s": elapsed,
        "log_tail": "\n".join(log_text.splitlines()[-15:]),
    }


# ---------------------------------------------------------------------------
# Cadence Xcelium (xrun) runner
# ---------------------------------------------------------------------------
def run_xcelium(
    verilog_files: List[Path | str],
    run_name: str,
    plusargs: Optional[List[str]] = None,
    extra_flags: Optional[List[str]] = None,
    copy_outputs: Optional[List[str]] = None,
    out_dir: Optional[Path | str] = None,
    keep_work: bool = False,
    verbose: bool = True,
) -> Dict[str, Any]:
    """Compile and simulate Verilog/SystemVerilog with Cadence Xcelium 25.03 (xrun)."""
    TMP_SIM_DIR.mkdir(parents=True, exist_ok=True)
    workdir = TMP_SIM_DIR / f"xcelium_{run_name}"
    if workdir.exists():
        shutil.rmtree(workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    vfiles = " ".join(shlex.quote(str(Path(f).resolve())) for f in verilog_files)
    pargs = " ".join(shlex.quote(a) for a in (plusargs or []))
    eflags = " ".join(shlex.quote(a) for a in (extra_flags or []))

    src_cmd = f"source {shlex.quote(XCELIUM_CSHRC)}; " if XCELIUM_CSHRC else ""
    csh_cmd = (
        f"{src_cmd}"
        f"setenv CDS_SKIP_OS_CHECK_ON_STARTUP 1; "
        f"cd {shlex.quote(str(workdir))} && "
        f"xrun -q -64bit -timescale 1ns/1ps {eflags} {vfiles} {pargs}"
    )

    t0 = time.time()
    proc = subprocess.run(
        ["csh", "-c", csh_cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    elapsed = time.time() - t0

    if proc.returncode != 0:
        raise RuntimeError(
            f"Cadence Xcelium failed for '{run_name}' (rc={proc.returncode}):\n"
            f"{proc.stdout[-2000:]}"
        )

    saved_files: Dict[str, Path] = {}
    if copy_outputs:
        dest = Path(out_dir) if out_dir else ch_sub(4, "data")
        dest.mkdir(parents=True, exist_ok=True)
        for fname in copy_outputs:
            src = workdir / fname
            if src.exists():
                dst = dest / fname
                shutil.copy2(src, dst)
                saved_files[fname] = dst

    if verbose:
        print(f"[Xcelium] {run_name}: OK in {elapsed:.2f}s")

    if not keep_work:
        shutil.rmtree(workdir, ignore_errors=True)

    return {
        "stdout": proc.stdout,
        "elapsed_s": elapsed,
        "saved_files": saved_files,
    }


# ---------------------------------------------------------------------------
# Plotting & math helpers
# ---------------------------------------------------------------------------
def setup_plot_style() -> None:
    """Configure crisp, publication-grade Matplotlib defaults."""
    import matplotlib.pyplot as plt

    plt.rcParams.update(
        {
            "figure.figsize": (9.0, 4.5),
            "figure.dpi": 130,
            "savefig.dpi": 220,
            "savefig.bbox": "tight",
            "font.family": "DejaVu Sans",
            "font.size": 10.5,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
            "axes.grid": True,
            "grid.alpha": 0.3,
            "grid.linestyle": "--",
            "legend.fontsize": 9.2,
            "legend.framealpha": 0.9,
            "lines.linewidth": 1.8,
        }
    )


def save_fig(fig, filename: str, ch: Optional[int] = None) -> Path:
    """Save figure into the chapter's `figures/` directory and return its path."""
    target_ch = ch if ch is not None else _infer_ch_from_name(filename)
    if target_ch is None:
        target_ch = 0
    path = ch_sub(target_ch, "figures") / filename
    fig.savefig(path, dpi=220, bbox_inches="tight")
    return path


def trapz_compat(y: np.ndarray, x: np.ndarray) -> float:
    """NumPy 1.x / 2.x compatible trapezoidal integration."""
    fn = getattr(np, "trapezoid", None) or getattr(np, "trapz")
    return float(fn(y, x))
