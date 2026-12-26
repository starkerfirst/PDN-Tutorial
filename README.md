# Zero-to-One Integrated Voltage Regulator (IVR) & Digital Co-Design Tutorial

**Author**: Bohan Yang (ECE, HKUST) — `bohan.yang@connect.ust.hk`  
*Assisted by Gemini 4 Neon.*

A beginner-friendly, progressively deep (**零基础、由浅入深**) interactive Jupyter & PDF tutorial designed for **digital IC design and computer architecture researchers** transitioning into **AI Processor + Power Delivery Network (PDN) / Voltage Regulator (VR)** co-design.

Using **VLSI 2026** (*"A 10-MHz Integrated Voltage Regulator with Cycle-Accurate and Lightweight Predictive Control Achieving 5-mV Off-Chip Droop"*, Zhi, Shan, Qu et al.) as the hands-on backbone, Chapters 00–06 introduce analog/power circuit fundamentals from first principles and reproduce the paper's key behavioral/transistor experiments, while **Chapter 07** takes the complete design all the way to a **real, tapeout-ready 28nm HPC+ `2.0 × 2.0 mm` QFN-64 AI SoC + Full-Custom Transistor-Level Proactive IVR GDSII**, full **post-layout Calibre xRC / PrimeTime / Voltus signoff**, and a **manufacturable 6-layer JSSC-grade test PCB + Artix-7 FPGA + Python Host Bench System**.

---

## Repository Structure

The **complete merged 8-chapter book PDF** sits in the root folder, while each chapter's Jupyter notebook, standalone chapter PDF, Spectre netlists, Verilog-A models, Verilog RTL, KiCad 8 PCB project, FPGA/Host bench code, waveforms, and figures live inside its own self-contained subfolder:

```text
PDN-Tutorial/
├── VLSI_Shan_Zero_to_One_VR_Tutorial.pdf          # Complete 8-chapter tutorial book (Ch00-Ch07, start here!)
├── README.md
├── .gitignore
├── ch00_vr_fundamentals/                          # Ch00: Multi-stage PDN, LDO/SCVR/Buck/2LSCBC unboxing & dynamics
│   ├── 00_vr_fundamentals_taxonomy_and_circuits.ipynb
│   ├── ch00_vr_fundamentals.pdf
│   └── figures/
├── ch01_buck_power_stage/                         # Ch01: Sync Buck physics, 28nm FET sizing, dead-time & Fig. 10
├── ch02_feedback_pcmc_stability/                  # Ch02: Feedback, Bode/PM (Spectre stb), PCMC, slope comp & 48-mV wall
├── ch03_pdn_modeling_iir/                         # Ch03: 4th-order RLC PDN (Spectre ac), 1st/2nd droop & Q14 IIR (Fig. 5)
├── ch04_bandwidth_matched_prediction/             # Ch04: Xcelium xPU RTL, bandwidth-matched Lasso & 78-TD xPP (Fig. 2–4)
├── ch05_adaptive_pdn_emulator/                    # Ch05: In-situ APE calibration, 20× mismatch & RTL FSM (Fig. 6)
├── ch06_full_system_cosim/                        # Ch06: Full 28nm closed-loop + Xcelium co-sim (Fig. 7–9) & audit
├── ch07_physical_implementation_and_verification/ # Ch07: Real 28nm Tapeout GDSII, Post-Layout Signoff, 6L PCB & FPGA Bench
│   ├── 07_physical_implementation_and_verification.ipynb
│   ├── ch07_physical_implementation_and_verification.pdf
│   ├── rtl/                                       # Chipyard config, SoC wrapper, xPP, APE, 8-bank stressor, Nexys Video FPGA RTL
│   ├── flow_scripts/                              # NDA-clean DC, Innovus, PrimeTime, Voltus, Virtuoso, Calibre & Spectre templates
│   ├── pcb_kicad8/                                # Manufacturable 6-layer QFN-64 eval PCB (KiCad 8 + BOM/CPL + DRC/LVS verifier)
│   ├── host_software/                             # Python JSSC-grade automated test bench (SPI/UART/droop/Bode/efficiency)
│   ├── data/                                      # NDA-clean JSON signoff summaries & post-layout waveforms
│   └── figures/                                   # High-resolution silicon floorplan, GDSII die-shot renders, PEX signoff, PCB & bench visuals
└── scripts/                                       # Reproducible build, diagram, EDA runner & PDF export scripts
```

---

## Key Reproduction & Physical Implementation Highlights (vs. VLSI_Shan 2026)

| Chapter | Paper Target / Scope | Reproduced / Signed-Off Result | Primary EDA / Hardware Flow |
| :---: | :--- | :--- | :--- |
| **Ch00** | Multi-stage AI PDN & VR taxonomy | LDO / SCVR / Sync & Multi-Phase Buck / 2LSCBC unboxing + DVFS envelope | Python / NumPy |
| **Ch01** | Fig. 10 peak efficiency **90.1%** @ 1.3 V | **91.3%** @ 1.3 V (**87.3%** @ 0.9 V, **84.3%** @ 0.7 V) | Spectre + 28nm BSIM4 PDK |
| **Ch02** | PCMC loop stability + **48 mV** reactive droop | $\text{PM}=72.4^\circ$ ($f_c=213.6\text{ kHz}$), reactive droop **48.9 mV** | Spectre `stb` / `tran` |
| **Ch03** | Fig. 5 4th-order PDN + digital IIR emulator | $f_{n1}=1.36\text{ MHz}$, $f_{n2}=47.6\text{ MHz}$, Q14 IIR **0.095% NRMSE** | Spectre `ac` + `scipy` |
| **Ch04** | Fig. 4 78-TD `xPP` ($I_{\text{Load}}$ error **1.5%**) | **1.50% NRMSE** across 18 workloads; **0-LSB** bit-exact RTL | Xcelium 25.03 (`xrun`) |
| **Ch05** | Fig. 6 20× $C_O$ mismatch + ±20% noise | Converges **2000% → 88.4%** in 4 events (20-run MC **91.3%**) | Spectre + Xcelium |
| **Ch06** | Fig. 8–9 **48 → 5 mV** off-chip & on-die sensor | **47.1 → 4.0 mV** off-chip; 1st droop **7 LSB (41.3 mV)**; 2nd droop **8.5 → 0.52 LSB** | Xcelium → Spectre 28nm |
| **Ch07** | **Full 28nm Tapeout GDSII + Post-Layout + Hardware Test System** | `2.0 × 2.0 mm` QFN-64 SoC (RV64 Rocket + 8×8 Gemmini + 15 hard SRAMs, **200 MHz 3-corner STA 0/0 viols**, **3.99 mV** static IR, **0 EM**) + **14,334-dev 0-DRC / LVS-CLEAN** custom IVR (`0.82 mm²` active, **83.8%** PEX eff, **23.52 → 3.15 mV** off-chip droop `-86.6%`, `APE` drift self-heal `10.0 → 3.99 mV`) + **6-layer KiCad-8 PCB** (`0 DRC / 0 LVS`) + **Artix-7 FPGA** (`8/8 PASS`) + **Python Host** (`7/7 PASS`) | DC → Innovus → PrimeTime/Voltus; Virtuoso → Calibre DRC/LVS/xRC → Spectre APS; KiCad 8 + Xcelium |

---

## Foundry NDA Isolation & How to Use

This public repository strictly adheres to a **Dual-Zone NDA Boundary**:
- **Public Repository (this repo)**: Contains all educational notebooks, public PDFs, RTL, KiCad 8 PCB CAD/BOM/CPL, FPGA controller, Python host bench, NDA-clean flow templates, and sanitized metric JSONs. **Zero** foundry PDK models, standard-cell/IO/SRAM cell names, GDSII layouts, PEX netlists, or site-specific server paths are included.
- **Local Private Tapeout Workspace (`$TAPEOUT_WORK`, strictly outside Git)**: Holds site-licensed 28nm PDK/SRAM libraries, Virtuoso OA databases, binary tapeout GDSII, Calibre xRC parasitic netlists, and raw Calibre DRC/LVS logs.

### Quick Start
- **Read Immediately (Zero Setup)**: Open [`VLSI_Shan_Zero_to_One_VR_Tutorial.pdf`](VLSI_Shan_Zero_to_One_VR_Tutorial.pdf), any per-chapter PDF (`ch0X_*/ch0X_*.pdf`), or any pre-executed `.ipynb` notebook directly—all verified simulation logs and figures are already embedded.
- **Verify PCB DRC/LVS & Host Bench (Pure Python 3.11)**:
  ```bash
  python3.11 ch07_physical_implementation_and_verification/pcb_kicad8/scripts/verify_pcb_drc_lvs.py
  python3.11 ch07_physical_implementation_and_verification/host_software/test_bench_loopback.py
  ```
- **Re-Run Transistor / RTL / Physical EDA Flows (Requires Local Licenses & 28nm PDK)**:
  Configure local paths via environment variables before running scripts in `scripts/` or `ch07_.../flow_scripts/`:
  - `SPECTRE_CSHRC`, `XCELIUM_CSHRC`, `TSMC28_MODEL_FILE` (for Ch01–Ch06 via [`scripts/eda_runner.py`](scripts/eda_runner.py))
  - `TSMC28_PDK_ROOT`, `TAPEOUT_WORK`, plus site library variables documented in each Ch07 TCL/SKILL template
  - `TECTONIC_BIN`, `TECTONIC_CACHE_DIR`, `XDG_CACHE_HOME` (for offline PDF rebuild via [`scripts/export_tutorial_pdf.py`](scripts/export_tutorial_pdf.py))

## References

- H. Zhi, S. Xu, ..., W. Shan, and W. Qu, *"A 10-MHz Integrated Voltage Regulator with Cycle-Accurate and Lightweight Predictive Control Achieving 5-mV Off-Chip Droop"*, IEEE/JSAP Symp. on VLSI Technology and Circuits, 2026.
- P. Yue, H. Zhang, R. Das, R. Harjani, and S. S. Sapatnekar, *"Toward Multi-kW Power Delivery Methodologies for Advanced 3D Heterogeneous Integration"*, IEEE TCPMT, 2026 / [arXiv:2609.24904](https://arxiv.org/abs/2609.24904).
- Texas Instruments Application Reports: SLVA072 (LDO), SLVS391C (SCVR), SLVA057 (Buck), SLYT449 (Multi-Phase Buck), SLUA101A (Current-Mode Control).
