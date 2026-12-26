#!/usr/bin/env python3.11
"""
Generate NDA-Safe High-Resolution Chapter 07 Full-Chip Physical Implementation
& Closed-Loop Post-Layout Verification Figures.

Reads ONLY public NDA-clean JSON files from ../data/:
  - fullchip_floorplan_public.json
  - soc_pnr_signoff_summary.json
  - fullchip_closed_loop_and_fom.json (when available)
Outputs:
  - ../figures/ch07_fullchip_floorplan_2x2mm.png
  - ../figures/ch07_fullchip_closedloop_postlayout.png (when Step 7 JSON exists)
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
    "font.size": 9.2,
    "axes.titlesize": 10.6,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.2,
    "xtick.labelsize": 8.2,
    "ytick.labelsize": 8.2,
    "legend.fontsize": 7.6,
    "figure.dpi": 220,
})


def plot_fullchip_floorplan_and_dig_signoff():
    fp = json.loads((DATA / "fullchip_floorplan_public.json").read_text())
    pnr = json.loads((DATA / "soc_pnr_signoff_summary.json").read_text())

    fig = plt.figure(figsize=(15.0, 7.3))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.35, 1.0], height_ratios=[1.0, 1.0], wspace=0.22, hspace=0.34)

    # Panel A (Left, spans both rows): Exact 2.0 x 2.0 mm Real Silicon Die Floorplan
    ax = fig.add_subplot(gs[:, 0])
    W, H = fp["die_width_um"], fp["die_height_um"]

    # 1P9M Sealring band [0..25] & [1975..2000]
    ax.add_patch(patches.Rectangle((0, 0), W, H, facecolor="#e2e8f0", edgecolor="#0f172a", lw=2.2))
    ax.add_patch(patches.Rectangle((25, 25), W - 50, H - 50, facecolor="#f8fafc", edgecolor="#64748b", lw=1.0, ls="--"))

    # Core Power Ring
    pr = fp["digital_power_ring_box_um"]
    ax.add_patch(patches.Rectangle((pr[0], pr[1]), pr[2] - pr[0], pr[3] - pr[1],
                                   facecolor="none", edgecolor="#f59e0b", lw=2.4, alpha=0.85))

    # Real Innovus 20x20 stdcell placement density heatmap inside digital core!
    dg = fp["stdcell_density_grid"]
    grid = np.array(dg["rows_y0_to_y19"], dtype=float) * 100.0
    gb = dg["bbox_um"]
    im = ax.imshow(grid, origin="lower", extent=[gb[0], gb[2], gb[1], gb[3]],
                   cmap="YlGnBu", alpha=0.58, vmin=0, vmax=max(45.0, float(grid.max())))
    cbar = fig.colorbar(im, ax=ax, fraction=0.036, pad=0.015, shrink=0.72)
    cbar.set_label("Stdcell Active Density (%)", fontsize=8.0)
    cbar.ax.tick_params(labelsize=7.5)

    # 64 QFN-64 IO cells & 64 CUP bondpads
    io_cols = {
        "IVR_PWR": ("#fca5a5", "#991b1b"),
        "ANA_BIAS": ("#93c5fd", "#1e40af"),
        "DIG_PWR": ("#fde68a", "#92400e"),
        "DIG_IO": ("#bbf7d0", "#166534"),
    }
    for io in fp["io_pads"]:
        fc, ec = io_cols[io["role"]]
        x0, y0, x1, y1 = io["box"]
        ax.add_patch(patches.Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=fc, edgecolor=ec, lw=0.6))
    for bp in fp["bondpads"]:
        x0, y0, x1, y1 = bp["box"]
        ax.add_patch(patches.Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor="none", edgecolor="#475569", lw=0.45, ls=":"))

    # 15 Real Hard SRAM Macros (color-coded by architectural role)
    sram_cols = {
        "32 KiB System SRAM (SP 2048x64)": ("#c7d2fe", "#3730a3", "Sys\nSRAM"),
        "32 KiB Gemmini SPAD (SP 1024x64)": ("#ddd6fe", "#6d28d9", "SPAD"),
        "16 KiB Gemmini Acc (DP 256x128)": ("#fbcfe8", "#be185d", "Acc\nDP"),
        "4 KiB Rocket L1 D$ (SP 512x64)": ("#fed7aa", "#c2410c", "D$"),
        "4 KiB Rocket L1 I$ (SP 512x32)": ("#fef08a", "#a16207", "I$"),
        "Rocket L1 Tag (SP 64x32)": ("#e2e8f0", "#475569", ""),
    }
    for s in fp["sram_macros"]:
        fc, ec, tag = sram_cols.get(s["role"], ("#cbd5e1", "#334155", "SRAM"))
        x0, y0, x1, y1 = s["box"]
        ax.add_patch(patches.Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=fc, edgecolor=ec, lw=1.1))
        if tag and (x1 - x0) > 35:
            ax.text(0.5 * (x0 + x1), 0.5 * (y0 + y1), tag, ha="center", va="center",
                    fontsize=6.4, fontweight="bold", color="#0f172a")

    # Custom 28nm IVR Hard Macro (shan_ivr_macro, 1380 x 700 um, South Core!)
    ib = fp["ivr_macro"]["box"]
    ax.add_patch(patches.Rectangle((ib[0], ib[1]), ib[2] - ib[0], ib[3] - ib[1],
                                   facecolor="#fee2e2", edgecolor="#b91c1c", lw=2.0, alpha=0.92))
    ax.text(0.5 * (ib[0] + ib[2]), 0.5 * (ib[1] + ib[3]),
            "Full-Custom 28nm Proactive IVR Macro\nshan_ivr_macro (1380 × 700 µm = 0.966 mm²)\n"
            "14,334 Real Devices | 50,722 Vias | AP||M9 Mesh\n"
            "16mm MP_HS / 8mm MN_LS + 60pF OTA + 8b FF-DAC + 2-GS/s TDC",
            ha="center", va="center", fontsize=7.6, fontweight="bold", color="#7f1d1d")

    # Direct M8/M9 power straps from South QFN-64 pads to IVR macro
    for sx, col, lbl in [(390, "#dc2626", "PVDD18"), (660, "#d97706", "SW"), (950, "#334155", "PGND")]:
        ax.annotate("", xy=(sx, ib[1] + 5), xytext=(sx, 140),
                    arrowprops=dict(arrowstyle="<->", color=col, lw=1.8))
        ax.text(sx + 18, 162, lbl, ha="left", va="center", fontsize=6.0, fontweight="bold", color=col)

    # Digital SoC core callout
    ax.text(1000, 1270,
            "Chipyard AI SoC Core (Placed & Routed)\nRV64IMAC Rocket + 8×8 INT8 Gemmini\n"
            "+ 78-TD xPP + Q2.14 APE + 8-Bank Stressor\n"
            "224,157 Logic Cells + 215,060 Thin-Ox DCAPs (~6.75 nF)",
            ha="center", va="center", fontsize=7.5, fontweight="bold", color="#0f172a",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="#0284c7", alpha=0.90, lw=1.2))

    # Edge labels
    ax.text(1000, -55, "South Edge (Pins 1–16): 4× PVDD18 | 4× SW | 4× PGND | 2× VDD_CORE_EXT | VO_FB_K | PGND_K",
            ha="center", va="top", fontsize=7.2, fontweight="bold", color="#991b1b")
    ax.text(1000, 2045, "North Edge (Pins 33–48): SPI + JTAG + UART + STRESS_TRIG + Core/IO Supplies (FMC-LPC 1.8V)",
            ha="center", va="bottom", fontsize=7.2, fontweight="bold", color="#166534")
    ax.text(-55, 1000, "West (49–64): 8b SENS_DATA + Telemetry", rotation=90, ha="right", va="center", fontsize=7.2, fontweight="bold", color="#166534")
    ax.text(2045, 1000, "East (17–32): Analog Bias, Kelvin Probes & Clocks", rotation=270, ha="left", va="center", fontsize=7.2, fontweight="bold", color="#1e40af")

    # Legend patches cleanly placed above the die frame without overlapping North Edge text
    leg_el = [
        patches.Patch(facecolor="#fca5a5", edgecolor="#991b1b", label="IVR Power IOs"),
        patches.Patch(facecolor="#93c5fd", edgecolor="#1e40af", label="Analog Bias/Probe IOs"),
        patches.Patch(facecolor="#bbf7d0", edgecolor="#166534", label="1.8V Digital IOs"),
        patches.Patch(facecolor="#c7d2fe", edgecolor="#3730a3", label="Hard SRAMs (15×, 88.5 KiB)"),
        patches.Patch(facecolor="#e2e8f0", edgecolor="#0f172a", label="1P9M Sealring (25 µm)"),
    ]
    ax.legend(handles=leg_el, loc="upper center", bbox_to_anchor=(0.50, 1.00), fontsize=6.7, framealpha=0.96, ncol=3)

    ax.set_xlim(-110, W + 110)
    ax.set_ylim(-115, H + 285)
    ax.set_aspect("equal")
    ax.set_xlabel("Die X (µm)")
    ax.set_ylabel("Die Y (µm)")
    ax.set_title("A. Real 2.0 × 2.0 mm QFN-64 Full-Chip Silicon Floorplan (Cadence Innovus 21.13)", fontsize=10.3)

    # Panel B (Top Right): 3-Corner PrimeTime Signoff STA @ 200 MHz
    ax2 = fig.add_subplot(gs[0, 1])
    corners = ["SS\n(0.81V, 0°C,\ncworst_T)", "TT\n(0.90V, 25°C,\ntypical)", "FF\n(0.99V, 0°C,\ncbest_T)"]
    setup_wns = [0.1132, 1.2906, 1.9622]
    hold_wns = [0.0799, 0.0322, 0.0045]
    fmax_mhz = [204.6, 269.6, 329.2]
    x = np.arange(len(corners))
    w = 0.34
    b1 = ax2.bar(x - w / 2, setup_wns, width=w, color="#2563eb", edgecolor="#1e3a8a", label="Setup WNS @ 200 MHz (ns)")
    b2 = ax2.bar(x + w / 2, hold_wns, width=w, color="#10b981", edgecolor="#064e3b", label="Hold WNS (ns)")
    ax2.axhline(0.0, color="#dc2626", lw=1.2, ls="--", label="Signoff Pass Floor (0.000 ns)")
    for i, bar in enumerate(b1):
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.05, f"+{h:.3f}ns\n({fmax_mhz[i]:.0f}MHz)",
                 ha="center", va="bottom", fontsize=7.1, fontweight="bold", color="#1e3a8a")
    for bar in b2:
        h = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width() / 2, h + 0.04, f"+{h*1e3:.1f}ps",
                 ha="center", va="bottom", fontsize=6.9, fontweight="bold", color="#065f46")
    ax2.set_xticks(x)
    ax2.set_xticklabels(corners, fontsize=8.0)
    ax2.set_ylim(0, 2.55)
    ax2.set_ylabel("Worst Negative Slack (ns)")
    ax2.set_title("B. 3-Corner PrimeTime STA @ 200 MHz (0/0 Violations)")
    ax2.grid(True, axis="y", alpha=0.28)
    ax2.legend(loc="upper left", fontsize=7.3, framealpha=0.95)

    # Panel C (Bottom Right): Post-PnR Power Breakdown & Voltus IR-Drop / IRCX EM Signoff
    ax3 = fig.add_subplot(gs[1, 1])
    phases = ["Rocket\nIdle", "Gemmini\n8×8 Active", "Gemmini +\n8-Bank Peak", "Post-Burst\nRecovery"]
    p_soc = [5.20, 10.04, 12.48, 9.91]
    p_ivr_io = [12.55 - 5.20, 16.90 - 10.04, 19.33 - 12.48, 16.72 - 9.91]
    x3 = np.arange(len(phases))
    ax3.bar(x3, p_soc, width=0.52, color="#0284c7", edgecolor="#0c4a6e", label="Digital Core u_soc_core (100 MHz VCD)")
    ax3.bar(x3, p_ivr_io, bottom=p_soc, width=0.52, color="#f59e0b", edgecolor="#78350f", alpha=0.85, label="IVR Bias + IO Padring Overhead")
    for i, (ps, po) in enumerate(zip(p_soc, p_ivr_io)):
        ax3.text(i, ps + po + 0.5, f"{ps+po:.1f} mW\n(Core {ps:.1f})", ha="center", va="bottom", fontsize=7.2, fontweight="bold")
    ax3.set_xticks(x3)
    ax3.set_xticklabels(phases, fontsize=8.0)
    ax3.set_ylim(0, 27.5)
    ax3.set_ylabel("Post-PnR Total Power (mW)")
    ax3.set_title("C. PrimeTime PX Workload Power & Voltus IR/EM Signoff")
    ax3.grid(True, axis="y", alpha=0.28)
    ax3.legend(loc="upper left", fontsize=7.2, framealpha=0.95)
    ax3.text(0.5, 0.04,
             "Voltus Static IR: 3.99 mV (0.44% VDD) | Avg EM: 5.45% | Dyn RMS EM: 33.9% | 0 Viols\n"
             "Xcelium Gate+SDF: PASS (0 errors, 0 timing viols) | 60 ps CTS Skew | 3.23 m Wirelength",
             transform=ax3.transAxes, ha="center", va="bottom", fontsize=6.7, fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.25", facecolor="#f0fdf4", edgecolor="#86efac"))

    fig.subplots_adjust(left=0.05, right=0.98, top=0.93, bottom=0.08)
    out = FIGS / "ch07_fullchip_floorplan_2x2mm.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out}")


def plot_closedloop_step7():
    p7 = DATA / "fullchip_closed_loop_and_fom.json"
    if not p7.exists():
        print("Step 7 JSON not ready yet; skipping ch07_fullchip_closedloop_postlayout.png")
        return
    d = json.loads(p7.read_text())
    sc = d["scenarios"]
    r_reac = sc["reactive_postpnr"]
    r_pro = sc["proactive_postpnr"]
    r_m0 = sc["mismatch_before_ape"]
    r_m1 = sc["mismatch_after_ape"]

    fig, axes = plt.subplots(2, 2, figsize=(14.0, 9.2))

    # Panel A: Post-PnR AI SoC Workload Current (Rocket -> Gemmini -> 8-Bank 0.81A/66ns Step) & Inductor Current
    ax = axes[0, 0]
    tr = np.array(r_reac["waveform"]["t_rel_us"])
    ax.plot(tr, r_reac["waveform"]["icore_a"], color="#334155", lw=1.4, label="Post-PnR SoC+Stressor Load $I_{\\mathrm{core}}(t)$ (5-ns VCD)")
    ax.plot(tr, r_reac["waveform"]["il_a"], color="#dc2626", lw=1.9, ls="--", label="Inductor $I_L(t)$ — Reactive (FF_EN=0)")
    ax.plot(tr, r_pro["waveform"]["il_a"], color="#1d4ed8", lw=2.1, label="Inductor $I_L(t)$ — Proactive (xPP+APE, $t_{\\mathrm{lead}}$=55ns)")
    ax.axvline(0.0, color="#64748b", ls=":", lw=1.0)
    ax.set_xlim(-0.25, 2.2)
    ax.set_ylim(-0.05, 1.55)
    ax.set_xlabel("Time Relative to 8-Bank Stressor Burst Onset (µs)")
    ax.set_ylabel("Current (A)")
    ax.set_title("A. Post-PnR AI SoC Current vs Proactive IVR Inductor Pre-Charge")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="upper right", fontsize=7.4, framealpha=0.95)

    # Panel B: Off-Chip V_O & On-Die V_core Post-Layout Closed-Loop Droop Suppression
    ax = axes[0, 1]
    ax.plot(tr, r_reac["waveform"]["vo_mv"], color="#dc2626", lw=2.0,
            label=f"Reactive Off-Chip $V_O$ (Droop {r_reac['offchip_droop_mv']:.2f} mV)")
    ax.plot(tr, r_reac["waveform"]["vcore_mv"], color="#ef4444", lw=1.2, ls="--", alpha=0.75,
            label=f"Reactive On-Die $V_{{\\mathrm{{core}}}}$ (2nd {r_reac['on_die_2nd_droop_mv']:.1f} mV)")
    ax.plot(tr, r_pro["waveform"]["vo_mv"], color="#1d4ed8", lw=2.2,
            label=f"Proactive Off-Chip $V_O$ (Droop {r_pro['offchip_droop_mv']:.2f} mV, -{d['droop_summary']['offchip_reduction_pct']:.1f}%)")
    ax.plot(tr, r_pro["waveform"]["vcore_mv"], color="#0284c7", lw=1.3, ls="--", alpha=0.85,
            label=f"Proactive On-Die $V_{{\\mathrm{{core}}}}$ (2nd {r_pro['on_die_2nd_droop_mv']:.1f} mV)")
    ax.axhline(900.0, color="#475569", lw=0.8, ls=":")
    ax.set_xlim(-0.25, 2.2)
    ax.set_ylim(845, 928)
    ax.set_xlabel("Time Relative to Load Step (µs)")
    ax.set_ylabel("Supply Voltage (mV)")
    ax.set_title("B. Closed-Loop Post-Layout Voltage Regulation (PEX IVR + 6L PCB)")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower right", fontsize=7.2, framealpha=0.95)

    # Panel C: Live On-Die 2-GS/s Transistor-Level Ring-Oscillator TDC Sensor Burst Readout
    ax = axes[1, 0]
    tdc_r = r_reac.get("tdc_burst_readout")
    tdc_p = r_pro.get("tdc_burst_readout")
    if tdc_r and tdc_p:
        ax.step(tdc_r["t_rel_ns"], tdc_r["v_tdc_mv"], where="mid", color="#dc2626", lw=2.0,
                label=f"Reactive On-Die TDC Readout (2nd Droop {tdc_r['max_2nd_droop_lsb']:.1f} LSB)")
        ax.step(tdc_p["t_rel_ns"], tdc_p["v_tdc_mv"], where="mid", color="#1d4ed8", lw=2.2,
                label=f"Proactive On-Die TDC Readout (2nd Droop {tdc_p['max_2nd_droop_lsb']:.1f} LSB)")
        ax.axhline(900.0, color="#475569", ls=":", lw=0.9)
        ax.axhspan(893.9, 906.1, color="#dcfce7", alpha=0.55, label="±1 LSB Resolution Band (±6.13 mV)")
    ax.set_xlabel("Time Relative to Load Step (ns)")
    ax.set_ylabel("Digitized On-Die $V_{\\mathrm{core}}$ from 2-GS/s TDC (mV)")
    ax.set_title("C. Real Transistor-Level 2-GS/s Ring-Oscillator Sensor Capture")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower left", fontsize=7.3, framealpha=0.96)

    # Panel D: Board Component Tolerance Mismatch (-35% C_O / +50% R_C) — APE Online Self-Healing
    ax = axes[1, 1]
    ax.plot(tr, r_m0["waveform"]["vo_mv"], color="#d97706", lw=2.0, ls="--",
            label=f"Mismatched PCB (-35% $C_O$, +50% $R_C$) Before APE Cal ({r_m0['offchip_droop_mv']:.2f} mV)")
    ax.plot(tr, r_m1["waveform"]["vo_mv"], color="#059669", lw=2.2,
            label=f"Mismatched PCB After Online APE Cal ({r_m1['offchip_droop_mv']:.2f} mV, -{d['droop_summary']['ape_heal_reduction_pct']:.1f}%)")
    ax.axhspan(889.5, 910.5, color="#f0fdf4", alpha=0.65, label="APE Window Comparator Deadband (±10.5 mV)")
    ax.set_xlim(-0.25, 2.2)
    ax.set_ylim(865, 926)
    ax.set_xlabel("Time Relative to Load Step (µs)")
    ax.set_ylabel("Off-Chip Regulated $V_O$ (mV)")
    ax.set_title("D. Online APE Auto-Calibration Under Severe PCB Component Drift")
    ax.grid(True, alpha=0.28)
    ax.legend(loc="lower right", fontsize=7.2, framealpha=0.95)

    fig.tight_layout()
    out = FIGS / "ch07_fullchip_closedloop_postlayout.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out}")


if __name__ == "__main__":
    plot_fullchip_floorplan_and_dig_signoff()
    plot_closedloop_step7()
