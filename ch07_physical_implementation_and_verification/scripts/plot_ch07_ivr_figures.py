#!/usr/bin/env python3.11
"""
Generate NDA-Safe High-Resolution Chapter 07 Figures for Custom IVR Layout,
Calibre xRC Power-Mesh Closure, and 3-Corner Post-Layout Spectre APS Signoff.

Reads ONLY public NDA-clean JSON files from ../data/:
  - ivr_floorplan_boxes.json
  - ivr_postlayout_pex_metrics.json
Outputs:
  - ../figures/ch07_ivr_layout_architecture.png
  - ../figures/ch07_ivr_postlayout_pex_signoff.png
"""

from __future__ import annotations

import json
import pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE.parent / "data"
FIGS = HERE.parent / "figures"
FIGS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8.2,
    "figure.dpi": 220,
})


def plot_ivr_layout_and_pex_closure():
    fp = json.loads((DATA / "ivr_floorplan_boxes.json").read_text())
    pex = json.loads((DATA / "ivr_postlayout_pex_metrics.json").read_text())

    fig = plt.figure(figsize=(15.2, 6.4))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.65, 1.0], wspace=0.20)

    # Panel A: Exact Custom IVR Macro Floorplan (1380 x 700 um, 11 sub-blocks + M9/AP power mesh)
    ax = fig.add_subplot(gs[0, 0])
    W, H = fp["macro_w_um"], fp["macro_h_um"]
    ax.add_patch(patches.Rectangle((0, 0), W, H, facecolor="#f8fafc", edgecolor="#0f172a", lw=2.0))

    # Draw South M9 || AP high-current collector buses
    for yb, col, lbl, tx in [
        (16.25, "#dc2626", "PVDD18 (AP||M9)", 350),
        (26.75, "#d97706", "SW_DIE (AP||M9)", 760),
        (37.25, "#334155", "PGND/VSS (AP||M9)", 1160),
    ]:
        ax.add_patch(patches.Rectangle((60, yb - 4.25), 1275, 8.5, facecolor=col, alpha=0.28, edgecolor=col, lw=0.8))
        ax.text(tx, yb, lbl, fontsize=6.0, va="center", ha="center", color=col, fontweight="bold",
                bbox=dict(boxstyle="round,pad=0.1", facecolor="white", edgecolor="none", alpha=0.80))

    # Draw P-sub isolation guard rings between Power / Analog / Digital tiers
    for y_gr in [204, 405]:
        ax.plot([70, 1340], [y_gr, y_gr], linestyle="--", color="#0d9488", lw=1.1)
    ax.text(700, 204, "P-Sub Guard Ring Isolation (Power -> Quiet Analog)", fontsize=6.5, color="#0f766e",
            ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.14", facecolor="#f0fdfa", edgecolor="#5eead4", lw=0.6))
    ax.text(700, 405, "P-Sub Guard Ring + M8/M9 Analog Supply Grid (AVDD18 / AVDD09 / VSS)", fontsize=6.5, color="#0f766e",
            ha="center", va="center", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.14", facecolor="#f0fdfa", edgecolor="#5eead4", lw=0.6))

    # Color palette by analog/power function
    color_map = {
        "ivr_power_stage": ("#fee2e2", "#b91c1c", "Power Stage (876 × 137 µm)\nMP_HS 16 mm / MN_LS 8 mm + 1:800 SenseFET\n18× 10 µm M9 Trunks + 50k Vias"),
        "ivr_deadtime_drv": ("#ffedd5", "#c2410c", "Adaptive\nDead-Time\nDrivers"),
        "ivr_bias_mirror": ("#e0e7ff", "#3730a3", "Bias"),
        "ivr_slope_ramp": ("#fef3c7", "#b45309", "Slope\nRamp"),
        "ivr_type2_ota": ("#dbeafe", "#1d4ed8", "Folded-Cascode Type-II OTA\n60 pF MOM Cz + 42.1 kΩ Rz"),
        "ivr_ff_dac": ("#dcfce7", "#15803d", "8-Bit Current-\nSteering FF-DAC\n(xPP / APE)"),
        "ivr_pcmc_comp_latch": ("#f3e8ff", "#7e22ce", "PCMC Comp +\n6ns LEB Latch"),
        "ivr_win_comp_slope": ("#fce7f3", "#be185d", "Window Comp\n(±10.5 mV) +\nFast-Slope"),
        "ivr_lvl_shift": ("#e2e8f0", "#475569", ""),
        "ivr_vsensor_2gs": ("#cffafe", "#0e7490", "2-GS/s 15-Stage Ring-Osc\nTDC Voltage Sensor\n(2.18 GHz, 6.13 mV/LSB)"),
        "ivr_top_aux": ("#f1f5f9", "#334155", "On-Die\nMOSCAP\nDecap/Aux"),
    }

    ls_x0, ls_x1, ls_y0, ls_y1 = 1e9, -1e9, 1e9, -1e9
    for b in fp["subblocks"]:
        cell = b["cell"]
        fc, ec, lbl = color_map.get(cell, ("#e5e7eb", "#373751", b["name"]))
        ax.add_patch(patches.Rectangle((b["x0"], b["y0"]), b["w"], b["h"], facecolor=fc, edgecolor=ec, lw=1.2))
        if cell == "ivr_lvl_shift":
            ls_x0 = min(ls_x0, b["x0"]); ls_x1 = max(ls_x1, b["x0"] + b["w"])
            ls_y0 = min(ls_y0, b["y0"]); ls_y1 = max(ls_y1, b["y0"] + b["h"])
        elif lbl:
            cx, cy = b["x0"] + b["w"] / 2, b["y0"] + b["h"] / 2
            fs = 7.4 if b["w"] > 380 else (6.5 if b["w"] > 180 else 6.0)
            ax.text(cx, cy, lbl, ha="center", va="center", fontsize=fs, color="#0f172a", fontweight="bold")
        if cell == "ivr_power_stage":
            for k in range(18):
                tx = b["x0"] + 58 + k * 44
                if tx < b["x0"] + b["w"] - 20:
                    c_tr = ["#dc2626", "#d97706", "#334155"][k % 3]
                    ax.add_patch(patches.Rectangle((tx - 4, b["y0"]), 8, b["h"], facecolor=c_tr, alpha=0.22, edgecolor="none"))

    # Group label for 11x 0.9V->1.8V Level Shifters cleanly centered over x=73..593!
    ax.text((ls_x0 + ls_x1) / 2, ls_y1 + 22, "11× 0.9V → 1.8V Cross-Coupled Level Shifters\n(CLK_10M, IVR_EN, FF_EN, FF[7:0])",
            ha="center", va="bottom", fontsize=6.8, color="#334155", fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.2", facecolor="#f8fafc", edgecolor="#94a3b8", lw=0.7))

    # Left spine corridor indicator
    ax.add_patch(patches.Rectangle((5, 50), 58, 600, facecolor="#e2e8f0", edgecolor="#64748b", lw=0.8, alpha=0.6))
    ax.text(34, 350, "Top-Level M5 Spine", rotation=90, ha="center", va="center", fontsize=6.8, color="#334155", fontweight="bold")

    # Perimeter port markers
    for pname, pinfo in fp["ports"].items():
        px, py = pinfo["x"], pinfo["y"]
        if py < 20:
            ax.plot(px, py, "s", color="#b91c1c", ms=4.5)
            ax.text(px, -18, pname, ha="center", va="top", fontsize=6.8, fontweight="bold", color="#991b1b")
        elif px > W - 20:
            ax.plot(px, py, "o", color="#1d4ed8", ms=3.8)
        else:
            ax.plot(px, py, "^", color="#0f766e", ms=3.5)
    ax.text(W / 2, H + 12, "North 0.9V Digital Core Interface (27 pins on M5 -> Shan AI SoC: xPP / APE / Telemetry)",
            ha="center", va="bottom", fontsize=7.4, color="#0f766e", fontweight="bold")
    ax.text(W + 16, 165, "East Analog\nBias/Probe\n(7 pins M7)", ha="left", va="center", fontsize=6.8, color="#1d4ed8", fontweight="bold")

    ax.set_xlim(-25, W + 165)
    ax.set_ylim(-55, H + 48)
    ax.set_xlabel("X Coordinate (µm)")
    ax.set_ylabel("Y Coordinate (µm)")
    ax.set_title("A. Custom 28nm IVR Macro Floorplan (1380 × 700 µm, 0 DRC, LVS CORRECT)", fontsize=10.2)
    ax.set_aspect("equal", adjustable="box")

    # Panel B: Real Calibre xRC Pass-1 vs Pass-4 Metal Resistance Closure (Log Scale!)
    ax2 = fig.add_subplot(gs[0, 1])
    m = pex["calibre_xrc_parasitics"]["pass1_vs_pass4_metal_fix"]
    rails = ["PVDD18\n(1.8V In)", "SW_DIE\n(Switch)", "PGND/VSS\n(Return)"]
    r_p1 = [m["pass1_pvdd18_ohm"], m["pass1_sw_die_ohm"], m["pass1_vss_ohm"]]
    r_p4_1pt = [m["pass4_pvdd18_1pt_mohm"] / 1e3, m["pass4_sw_die_1pt_mohm"] / 1e3, m["pass4_vss_1pt_mohm"] / 1e3]
    r_p4_4pad = [m["pass4_pvdd18_4pad_mohm"] / 1e3, m["pass4_sw_die_4pad_mohm"] / 1e3, m["pass4_vss_4pad_mohm"] / 1e3]

    x = np.arange(len(rails))
    w = 0.26
    b1 = ax2.bar(x - w, r_p1, width=w, color="#ef4444", edgecolor="#7f1d1d", label="Pass-1: Naive M2/M3 Spine (LVS/DRC Clean, Dead in PEX!)")
    b2 = ax2.bar(x, r_p4_1pt, width=w, color="#f59e0b", edgecolor="#78350f", label="Pass-4: AP||M9 + M1–M8 Pillars (Single-Point Probe)")
    b3 = ax2.bar(x + w, r_p4_4pad, width=w, color="#10b981", edgecolor="#064e3b", label="Pass-4: AP||M9 + M1–M8 Pillars (4× QFN-64 Bondpads)")

    ax2.set_yscale("log")
    ax2.set_ylim(8e-3, 3e4)
    ax2.axhline(0.10, color="#0f766e", ls=":", lw=1.2, label="100 mΩ Power-IC Target")
    for bars, fmt in [(b1, "{:.0f} Ω"), (b2, "{:.0f} mΩ"), (b3, "{:.1f} mΩ")]:
        for bar in bars:
            h = bar.get_height()
            txt = fmt.format(h if "Ω" in fmt and "mΩ" not in fmt else h * 1e3)
            ax2.text(bar.get_x() + bar.get_width() / 2, h * 1.25, txt, ha="center", va="bottom", fontsize=7.0, fontweight="bold")

    ax2.set_xticks(x)
    ax2.set_xticklabels(rails, fontweight="bold")
    ax2.set_ylabel("Calibre xRC Extracted $R_{\\mathrm{eff}}$ (Ω, log scale)")
    ax2.set_title("B. Real Calibre xRC Catch: 19,000× Metal $R$ Closure", fontsize=10.2)
    ax2.grid(True, which="both", axis="y", alpha=0.28)
    ax2.legend(loc="upper right", fontsize=6.9, framealpha=0.95)

    ax2.text(0.5, 0.015,
             f"Calibre xRC: {pex['calibre_xrc_parasitics']['extracted_devices']:,} devs | "
             f"{pex['calibre_xrc_parasitics']['extracted_r_parasitics']:,} R_par | "
             f"{pex['calibre_xrc_parasitics']['extracted_c_parasitics']:,} C_par",
             transform=ax2.transAxes, ha="center", va="bottom", fontsize=6.9,
             bbox=dict(boxstyle="round,pad=0.25", facecolor="#f1f5f9", edgecolor="#94a3b8"))

    fig.subplots_adjust(left=0.05, right=0.98, top=0.91, bottom=0.11, wspace=0.18)
    out = FIGS / "ch07_ivr_layout_architecture.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out}")


def plot_ivr_postlayout_signoff():
    pex = json.loads((DATA / "ivr_postlayout_pex_metrics.json").read_text())

    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.2))

    # Panel A: 3-Corner Post-Layout PEX Bode Plot (Magnitude & Phase)
    ax = axes[0, 0]
    ax_p = ax.twinx()
    styles = {"TT": ("#1d4ed8", "-"), "SS": ("#dc2626", "--"), "FF": ("#059669", "-.")}
    for c, (col, ls) in styles.items():
        st = pex["stb_corners_postlayout"][c]
        f = np.array(st["freq_hz"]) / 1e3
        mag = np.array(st["mag_db"])
        ph = np.array(st["phase_deg"])
        # Map phase into clean [-180, 180] continuous display
        ph_disp = np.where(ph < 0, ph + 180.0, ph)
        ax.semilogx(f, mag, color=col, ls=ls, lw=1.9,
                    label=f"{c}: $f_c$={st['fc_khz']:.0f} kHz, PM={st['pm_deg']:.1f}°, GM={st['gm_db']:.1f} dB")
        ax_p.semilogx(f, ph_disp, color=col, ls=":", lw=1.2, alpha=0.75)
    ax.axhline(0, color="#334155", lw=0.9, ls="--")
    ax.set_xlim(1, 5e4)
    ax.set_ylim(-40, 65)
    ax_p.set_ylim(0, 160)
    ax.set_xlabel("Frequency (kHz)")
    ax.set_ylabel("Open-Loop Gain |T(jω)| (dB)", color="#0f172a")
    ax_p.set_ylabel("Phase Margin Trajectory (deg, dotted)", color="#475569")
    ax.set_title("A. Post-Layout PEX Loop Stability (stb, TT/SS/FF)")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(loc="lower left", fontsize=7.6, framealpha=0.95)

    # Panel B: 18-Point DVFS Efficiency (Pre-Layout vs Post-Layout PEX)
    ax = axes[0, 1]
    iloads = [0.05, 0.15, 0.30, 0.50, 0.80, 1.10]
    cols_v = {"1.3": "#059669", "0.9": "#1d4ed8", "0.7": "#d97706"}
    for vo in ["1.3", "0.9", "0.7"]:
        y_pex = [pex["efficiency_postlayout"][vo][f"{il:.2f}"]["eff_pct"] for il in iloads]
        pk_pre = pex["efficiency_prelayout_peaks"][vo]
        pk_pex = pex["efficiency_postlayout_peaks"][vo]
        ax.plot(iloads, y_pex, "o-", color=cols_v[vo], lw=2.0, ms=5.5,
                label=f"$V_O$={vo} V PEX (Peak {pk_pex:.1f}% vs Pre {pk_pre:.1f}%)")
        ax.axhline(pk_pre, color=cols_v[vo], ls=":", lw=1.0, alpha=0.55)
    ax.set_xlim(0.0, 1.15)
    ax.set_ylim(50, 94)
    ax.set_xlabel("Load Current $I_{\\mathrm{load}}$ (A)")
    ax.set_ylabel("End-to-End IVR Efficiency (%)")
    ax.set_title("B. Post-Layout PEX 18-Point DVFS Efficiency (28nm Silicon)")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower right", fontsize=7.6, framealpha=0.95)
    ax.text(0.04, 0.93, "Dotted = Pre-Layout Peak\nSolid = Calibre xRC Post-Layout\nController Power = 4.4–4.8 mW",
            transform=ax.transAxes, va="top", fontsize=7.5,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#f8fafc", edgecolor="#cbd5e1"))

    # Panel C: 0.81 A / 66 ns Post-Layout PEX Load-Step Droop (Reactive vs Proactive across TT/SS/FF)
    ax = axes[1, 0]
    cl = pex["closed_loop_postlayout"]
    wf_r = cl["reac_tt"]["waveform"]
    wf_p = cl["pro_tt_c116"]["waveform"]
    wf_ps = cl["pro_ss_c116"]["waveform"]
    wf_pf = cl["pro_ff_c116"]["waveform"]

    t_r = np.array(wf_r["t_us"]) - 2.50
    ax.plot(t_r, np.array(wf_r["vo_v"]) * 1e3, color="#dc2626", lw=2.0,
            label=f"Reactive TT $V_O$ (Droop {cl['reac_tt']['offchip_droop_mv']:.1f} mV)")
    ax.plot(t_r, np.array(wf_r["vcore_v"]) * 1e3, color="#dc2626", ls="--", lw=1.2, alpha=0.65,
            label=f"Reactive TT $V_{{\\mathrm{{core}}}}$ (2nd {cl['reac_tt']['on_die_2nd_droop_mv']:.1f} mV)")
    ax.plot(np.array(wf_p["t_us"]) - 2.50, np.array(wf_p["vo_v"]) * 1e3, color="#1d4ed8", lw=2.2,
            label=f"Proactive TT $V_O$ (Droop <1 mV / c112: {cl['pro_tt_c112']['offchip_droop_mv']:.1f} mV)")
    ax.plot(np.array(wf_p["t_us"]) - 2.50, np.array(wf_p["vcore_v"]) * 1e3, color="#1d4ed8", ls="--", lw=1.3, alpha=0.8,
            label=f"Proactive TT $V_{{\\mathrm{{core}}}}$ (2nd {cl['pro_tt_c116']['on_die_2nd_droop_mv']:.1f} mV)")
    ax.plot(np.array(wf_ps["t_us"]) - 2.50, np.array(wf_ps["vo_v"]) * 1e3, color="#9333ea", ls=":", lw=1.3,
            label="Proactive SS 125°C $V_O$")
    ax.plot(np.array(wf_pf["t_us"]) - 2.50, np.array(wf_pf["vo_v"]) * 1e3, color="#059669", ls=":", lw=1.3,
            label="Proactive FF 0°C $V_O$")

    ax.axvline(0.0, color="#475569", lw=0.9, ls="--")
    ax.axvline(-0.055, color="#0284c7", lw=0.9, ls=":")
    ax.text(-0.055, 922, "$t_{\\mathrm{lead}}$=-55ns", color="#0369a1", fontsize=7.4, ha="right")
    ax.set_xlim(-0.35, 2.2)
    ax.set_ylim(845, 932)
    ax.set_xlabel("Time Relative to 0.81 A / 66 ns Load Step (µs)")
    ax.set_ylabel("Supply Voltage (mV)")
    ax.set_title("C. Post-Layout PEX Transient Droop on 6L-PCB + QFN-64 PDN")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower right", fontsize=7.1, framealpha=0.95)

    # Panel D: Post-Layout 2-GS/s Ring-Oscillator TDC Voltage Sensor Linearity
    ax = axes[1, 1]
    sv = pex["vsensor_postlayout"]
    vs = [p["vdd_v"] for p in sv["sweep"]]
    fs = [p["f_osc_ghz"] for p in sv["sweep"]]
    ax.plot(vs, fs, "s-", color="#0e7490", lw=2.2, ms=6.5, label="Post-Layout PEX Spectre (L=90n + $C_{\\mathrm{par}}$)")
    # Linear fit line
    vfit = np.linspace(0.75, 1.05, 50)
    poly = np.polyfit([v for v in vs if 0.80 <= v <= 1.00], [f for v, f in zip(vs, fs) if 0.80 <= v <= 1.00], 1)
    ax.plot(vfit, np.polyval(poly, vfit), "--", color="#f97316", lw=1.4,
            label=f"Linear Fit: $K_{{\\mathrm{{VCO}}}}$ = {sv['kvco_ghz_per_v']:.2f} GHz/V")
    ax.scatter([0.90], [sv["f_osc_0p9v_ghz"]], color="#dc2626", s=65, zorder=5)
    ax.annotate(f"Nominal 0.90 V:\n$f_{{\\mathrm{{osc}}}}$ = {sv['f_osc_0p9v_ghz']:.3f} GHz\nRes = {sv['mv_per_lsb_4ph_10ns']:.2f} mV/LSB",
                xy=(0.90, sv["f_osc_0p9v_ghz"]), xytext=(0.73, 2.55),
                arrowprops=dict(arrowstyle="->", color="#dc2626", lw=1.2),
                fontsize=8.0, fontweight="bold", color="#7f1d1d",
                bbox=dict(boxstyle="round,pad=0.3", facecolor="#fef2f2", edgecolor="#fca5a5"))
    ax.set_xlim(0.68, 1.12)
    ax.set_ylim(1.1, 3.2)
    ax.set_xlabel("Sensed On-Die $V_{\\mathrm{DD,core}}$ (V)")
    ax.set_ylabel("15-Stage Ring-Oscillator Frequency (GHz)")
    ax.set_title("D. Post-Layout 2-GS/s On-Die Voltage Sensor Linearity")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower right", fontsize=7.8, framealpha=0.95)

    fig.tight_layout()
    out = FIGS / "ch07_ivr_postlayout_pex_signoff.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    plot_ivr_layout_and_pex_closure()
    plot_ivr_postlayout_signoff()
