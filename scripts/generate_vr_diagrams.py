"""
Generate 3 bespoke, publication-grade pedagogical VR schematics for Chapter 00
and polish the TI SLVA057 crop. All labels are crisp English for universal font
portability in Jupyter and XeLaTeX PDF.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Polygon

FIG_DIR = Path(__file__).resolve().parent.parent / "ch00_vr_fundamentals" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)


def fix_slva057_crop():
    src = Path("/tmp/vr_refs/hi300")
    if not (src / "slva057_p-08.png").exists():
        return
    im_b2 = Image.open(src / "slva057_p-08.png").convert("RGB")
    im_b15 = Image.open(src / "slva057_p24-24.png").convert("RGB")
    W, H = im_b2.size

    def trim_pad(im, pad=18):
        inv = ImageOps.invert(im.convert("L"))
        bb = inv.point(lambda p: 255 if p > 12 else 0).getbbox()
        if bb:
            im = im.crop(bb)
        return ImageOps.expand(im, border=pad, fill=(255, 255, 255))

    b2 = trim_pad(im_b2.crop((int(0.18 * W), int(0.085 * H), int(0.75 * W), int(0.425 * H))), 18)
    b15 = trim_pad(im_b15.crop((int(0.20 * W), int(0.648 * H), int(0.76 * W), int(0.825 * H))), 18)
    b15_s = b15.resize((int(b15.width * 1.18), int(b15.height * 1.18)), Image.Resampling.LANCZOS)
    h_b = max(b2.height, b15_s.height)
    comb_b = Image.new("RGB", (b2.width + b15_s.width + 50, h_b + 20), (255, 255, 255))
    comb_b.paste(b2, (10, (h_b - b2.height) // 2 + 10))
    comb_b.paste(b15_s, (b2.width + 40, (h_b - b15_s.height) // 2 + 10))
    if comb_b.width > 1900:
        comb_b = comb_b.resize((1900, int(round(comb_b.height * 1900 / comb_b.width))), Image.Resampling.LANCZOS)
    comb_b.save(FIG_DIR / "ref_ti_slva057_buck_states.png", optimize=True)
    print("Fixed ref_ti_slva057_buck_states.png")


def draw_box(ax, x, y, w, h, title, body="", fc="#EEF5FF", ec="#1B365D", title_col="#1B365D",
             lw=1.6, title_fs=9.5, body_fs=7.8, radius=0.015):
    box = FancyBboxPatch(
        (x, y), w, h, boxstyle=f"round,pad=0.004,rounding_size={radius}",
        facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3
    )
    ax.add_patch(box)
    if body:
        ax.text(x + w / 2, y + h * 0.72, title, ha="center", va="center",
                fontsize=title_fs, fontweight="bold", color=title_col, zorder=4)
        ax.text(x + w / 2, y + h * 0.30, body, ha="center", va="center",
                fontsize=body_fs, color="#222222", linespacing=1.28, zorder=4)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center",
                fontsize=title_fs, fontweight="bold", color=title_col, zorder=4)


def arrow(ax, p1, p2, col="#2D3748", lw=1.8, style="-|>", rad=0.0, ls="-", z=4):
    ar = FancyArrowPatch(
        p1, p2, arrowstyle=style, mutation_scale=13,
        color=col, linewidth=lw, linestyle=ls,
        connectionstyle=f"arc3,rad={rad}", zorder=z
    )
    ax.add_patch(ar)


# ============================================================================
# Figure 1: VR Taxonomy + Multi-Stage AI Power Delivery Hierarchy
# ============================================================================
def draw_vr_taxonomy_and_hierarchy():
    fig, ax = plt.subplots(figsize=(13.6, 8.2), dpi=220)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Header banner
    ax.text(0.50, 0.968, "AI Processor Power Delivery Hierarchy & Voltage Regulator (VR) Taxonomy",
            ha="center", va="center", fontsize=14.0, fontweight="bold", color="#122643")
    ax.text(0.50, 0.938, "From 48 V / 54 V Datacenter Rack to Sub-1 V Compute Silicon — Locating VLSI_Shan (VLSI 2026)",
            ha="center", va="center", fontsize=9.6, color="#4A5568")

    # ---- Top Section: Multi-Stage Power Delivery Chain ----
    panel_top = FancyBboxPatch((0.015, 0.565), 0.97, 0.345, boxstyle="round,pad=0.005,rounding_size=0.015",
                               facecolor="#F8FAFC", edgecolor="#CBD5E0", linewidth=1.2, zorder=1)
    ax.add_patch(panel_top)
    ax.text(0.032, 0.888, "A. Multi-Stage Power Delivery Chain (Yue et al., TCPMT 2026 -> VLSI_Shan, VLSI 2026)",
            ha="left", va="center", fontsize=10.2, fontweight="bold", color="#1B365D", zorder=2)

    # 5 stages left to right
    stages = [
        (0.03, "Rack / Board\n48 V / 54 V DC", "Low bus current\nMinimal I^2R loss\n(e.g., 2 kW -> 42 A)", "#EDF2F7", "#4A5568", "#2D3748"),
        (0.215, "Stage 1: IBC\n(48 V -> IBV)", "LLC / DCX / Hybrid SC\n(e.g., 2LSCBC, 97-98%)\nIBV: 12V / 6V / 1.8V", "#EBF8FF", "#2B6CB0", "#1A365D"),
        (0.415, "Stage 2: PoL VRM\n(IBV -> 1.8V / 0.8V)", "Multi-Phase Buck / VPD\nDirectly under package\n(Last-Inch -> Last-mm)", "#E6FFFA", "#2C7A7B", "#234E52"),
        (0.615, "On-Die / In-Pkg IVR\n(1.8 V -> 0.7-1.3 V)", "10-MHz PCMC Buck IVR\nFast DVFS + Proactive\n[VLSI_Shan, VLSI'26!]", "#FFF5F5", "#C53030", "#9B2C2C"),
        (0.815, "AI Compute PoL\n(RISC-V + NPU)", "0.7-1.3 V, 0.4-2 GHz\nBursty dI/dt: 0.81A/66ns\nNoise Budget: < 10% Vdd", "#FAF5FF", "#6B46C1", "#44337A"),
    ]
    w_s = 0.162
    for i, (sx, ttl, bdy, fc, ec, tc) in enumerate(stages):
        lw = 2.6 if i == 3 else 1.5
        draw_box(ax, sx, 0.655, w_s, 0.195, ttl, bdy, fc=fc, ec=ec, title_col=tc, lw=lw, title_fs=8.9, body_fs=7.5)
        if i < len(stages) - 1:
            nx = stages[i + 1][0]
            arrow(ax, (sx + w_s + 0.004, 0.752), (nx - 0.004, 0.752), col="#2D3748", lw=2.0)

    # Highlight ribbon under VLSI_Shan
    ax.annotate(
        "THIS TUTORIAL'S FOCUS: 28nm 10-MHz Proactive IVR\n"
        "Bridging Digital Pipeline Look-Ahead (xPP) + PDN (APE) + Analog PCMC Buck",
        xy=(0.696, 0.653), xytext=(0.56, 0.598),
        ha="center", va="center", fontsize=8.4, fontweight="bold", color="#9B2C2C",
        bbox=dict(boxstyle="round,pad=0.32", fc="#FFF5F5", ec="#C53030", lw=1.4),
        arrowprops=dict(arrowstyle="->", color="#C53030", lw=1.8), zorder=5
    )
    ax.text(0.035, 0.605,
            "Cardinal Rule of Power Delivery:\n"
            "High voltage travels far (low I^2R); step down\n"
            "as close as possible to the transistors (PoL)!",
            ha="left", va="center", fontsize=8.0, color="#2D3748",
            bbox=dict(boxstyle="round,pad=0.28", fc="#FEFCBF", ec="#D69E2E", lw=1.0), zorder=4)

    # ---- Bottom Section: 4-Family VR Taxonomy ----
    panel_bot = FancyBboxPatch((0.015, 0.02), 0.97, 0.52, boxstyle="round,pad=0.005,rounding_size=0.015",
                               facecolor="#FFFFFF", edgecolor="#CBD5E0", linewidth=1.2, zorder=1)
    ax.add_patch(panel_bot)
    ax.text(0.032, 0.515, "B. The Four Fundamental Families of Voltage Regulators (Circuit Mechanism & Electrical Characteristics)",
            ha="left", va="center", fontsize=10.2, fontweight="bold", color="#1B365D", zorder=2)

    # Root node
    draw_box(ax, 0.365, 0.435, 0.27, 0.055, "Voltage Regulator (VR) Topologies", "",
             fc="#1B365D", ec="#122643", title_col="white", title_fs=9.6, radius=0.012)

    fams = [
        (0.030, "1. Linear Regulator\n(LDO)",
         "Medium: Resistive Pass FET\n"
         "Ratio: Continuous (< 1)\n"
         "Max Eff: V_O / V_in (poor if\n"
         "  V_in >> V_O: 0.9/1.8 = 50%)\n"
         "Speed: Ultra-fast (ns, high BW)\n"
         "Noise: Zero switching ripple\n"
         "Passives: Tiny/Zero inductor\n"
         "AI Role: Analog/PLL rails, fine\n"
         "  per-core trim (<150mV drop)",
         "#EDF2F7", "#4A5568", "#1A202C"),
        (0.270, "2. Switched-Capacitor\n(SCVR / Charge Pump)",
         "Medium: Flying Caps C_fly\n"
         "Ratio: Discrete (1/2, 2/3, 1/3)\n"
         "Max Eff: ~85-92% at exact\n"
         "  ratio; drops off-ratio\n"
         "Speed: Fast (high f_SW)\n"
         "Noise: Moderate dV/dt ripple\n"
         "Passives: On-die MIM/DTC caps\n"
         "AI Role: Silicon-interposer\n"
         "  Stage 2 (no high-Q inductor)",
         "#EBF8FF", "#2B6CB0", "#1A365D"),
        (0.510, "3. Inductive Switching\n(Sync / Multi-Phase Buck)",
         "Medium: Magnetic Inductor L\n"
         "Ratio: Continuous V_O = D*V_in\n"
         "Max Eff: 88-96% across wide\n"
         "  DVFS range (0.7-1.3 V)\n"
         "Speed: Limited by L*dI/dt &\n"
         "  loop BW (needs proactive!)\n"
         "Passives: Off-chip/pkg L + C_O\n"
         "AI Role: GPU PoL VRM, Intel\n"
         "  FIVR & VLSI_Shan 10MHz IVR",
         "#FFF5F5", "#C53030", "#9B2C2C"),
        (0.750, "4. Hybrid SC-Inductive\n(2LSCBC / 3-Level Buck)",
         "Medium: Flying Cap + Inductor\n"
         "Ratio: Continuous, high step-\n"
         "  down (48V->12V or 12V->1V)\n"
         "Max Eff: 94-98% (halved switch\n"
         "  voltage stress & L ripple)\n"
         "Speed: Moderate (C_fly balance\n"
         "  constrains full on/off slew)\n"
         "Passives: Smaller L + C_fly\n"
         "AI Role: Stage-1 48V->IBV IBC",
         "#F0FFF4", "#2F855A", "#22543D"),
    ]

    fw = 0.220
    for idx, (fx, ttl, bdy, fc, ec, tc) in enumerate(fams):
        cx = fx + fw / 2
        arrow(ax, (0.50, 0.435), (cx, 0.392), col=ec, lw=1.6)
        lw = 2.4 if idx == 2 else 1.4
        # Title bar + body box
        box = FancyBboxPatch((fx, 0.042), fw, 0.345, boxstyle="round,pad=0.004,rounding_size=0.014",
                             facecolor=fc, edgecolor=ec, linewidth=lw, zorder=3)
        ax.add_patch(box)
        hdr = FancyBboxPatch((fx, 0.322), fw, 0.065, boxstyle="round,pad=0.003,rounding_size=0.010",
                             facecolor=ec, edgecolor=ec, linewidth=0.8, zorder=4)
        ax.add_patch(hdr)
        ax.text(cx, 0.354, ttl, ha="center", va="center", fontsize=8.6, fontweight="bold", color="white", zorder=5)
        ax.text(fx + 0.010, 0.180, bdy, ha="left", va="center", fontsize=7.55, color="#1A202C",
                linespacing=1.34, family="DejaVu Sans", zorder=5)

    fig.tight_layout(pad=0.3)
    out = FIG_DIR / "ch00_vr_taxonomy_and_hierarchy.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Generated {out.name} ({out.stat().st_size/1024:.1f} KB)")


# ============================================================================
# Figure 2: 6-Stage Circuit Anatomy of Sync PCMC Buck + 4-Phase Switching Cycle
# ============================================================================
def draw_coil(ax, x0, x1, y, n_loops=4, amp=0.014, col="#1A202C", lw=1.8):
    xs = np.linspace(x0, x1, 200)
    t = np.linspace(0, n_loops * np.pi, 200)
    ys = y + amp * np.abs(np.sin(t))
    ax.plot(xs, ys, color=col, lw=lw, zorder=5)


def draw_resistor_v(ax, x, y0, y1, amp=0.007, col="#1A202C", lw=1.5):
    ys = np.linspace(y0, y1, 9)
    xs = [x, x, x - amp, x + amp, x - amp, x + amp, x - amp, x, x]
    ax.plot(xs, ys, color=col, lw=lw, zorder=5)


def draw_cap_v(ax, x, y_mid, gap=0.008, w=0.018, col="#1A202C", lw=1.8):
    ax.plot([x - w, x + w], [y_mid + gap, y_mid + gap], color=col, lw=lw, zorder=5)
    ax.plot([x - w, x + w], [y_mid - gap, y_mid - gap], color=col, lw=lw, zorder=5)


def draw_gnd(ax, x, y, col="#1A202C", lw=1.5):
    ax.plot([x - 0.012, x + 0.012], [y, y], color=col, lw=lw, zorder=5)
    ax.plot([x - 0.008, x + 0.008], [y - 0.006, y - 0.006], color=col, lw=lw, zorder=5)
    ax.plot([x - 0.004, x + 0.004], [y - 0.012, y - 0.012], color=col, lw=lw, zorder=5)


def draw_buck_6stage_and_phases():
    fig = plt.figure(figsize=(14.0, 9.2), dpi=220)
    ax = fig.add_axes([0.01, 0.01, 0.98, 0.98])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(0.50, 0.975, "Stage-by-Stage Circuit Anatomy of a 10-MHz Synchronous PCMC Buck IVR & 4-Phase Cycle Breakdown",
            ha="center", va="center", fontsize=13.2, fontweight="bold", color="#122643")

    # ==========================================================
    # TOP PANEL: Complete 6-Stage Circuit Block Anatomy
    # ==========================================================
    top_bg = FancyBboxPatch((0.015, 0.445), 0.97, 0.505, boxstyle="round,pad=0.004,rounding_size=0.015",
                            facecolor="#FAFBFD", edgecolor="#CBD5E0", lw=1.2, zorder=1)
    ax.add_patch(top_bg)
    ax.text(0.030, 0.930, "A. Complete 6-Subblock Circuit Architecture (Exact Signal & Power Flow of VLSI_Shan Fig. 7)",
            ha="left", va="center", fontsize=10.0, fontweight="bold", color="#1B365D", zorder=2)

    # Subblock zone shading
    zones = [
        (0.565, 0.565, 0.410, 0.345, "#FFF5F5", "#E53E3E", "Block 1: 28nm Power Stage + Off-Chip LC Filter", 0.010),
        (0.368, 0.680, 0.182, 0.230, "#EBF8FF", "#3182CE", "Block 2: DT / LS / Gate Driver", 0.008),
        (0.565, 0.455, 0.225, 0.095, "#FEFCBF", "#D69E2E", "Block 3: Current Sensor", 0.008),
        (0.025, 0.455, 0.280, 0.200, "#F0FFF4", "#2F855A", "Block 4: V_REF + Type-II OTA", 0.008),
        (0.320, 0.455, 0.232, 0.200, "#FAF5FF", "#805AD5", "Block 5: Slope + PWM + RS Latch", 0.048),
        (0.025, 0.680, 0.320, 0.230, "#FFF0F6", "#B83280", "Block 6: Digital Proactive Path (Ch04-Ch06)", 0.008),
    ]
    for zx, zy, zw, zh, zfc, zec, zttl, xoff in zones:
        zb = FancyBboxPatch((zx, zy), zw, zh, boxstyle="round,pad=0.003,rounding_size=0.012",
                            facecolor=zfc, edgecolor=zec, lw=1.3, ls="--", alpha=0.65, zorder=2)
        ax.add_patch(zb)
        ax.text(zx + xoff, zy + zh - 0.016, zttl, ha="left", va="center",
                fontsize=7.9, fontweight="bold", color=zec, zorder=3)

    # --- Block 1: Power Stage Circuit ---
    # PVDD rail (below Block 1 title cleanly)
    ax.plot([0.625, 0.655], [0.865, 0.865], color="#C53030", lw=2.2, zorder=4)
    ax.text(0.662, 0.865, "PVDD = 1.8 V", ha="left", va="center", fontsize=7.8, fontweight="bold", color="#C53030")
    ax.plot([0.640, 0.640], [0.865, 0.838], color="#1A202C", lw=1.8, zorder=4)
    # HS PMOS box
    draw_box(ax, 0.602, 0.774, 0.076, 0.064, "HS PMOS", "pch_18 (16mm)\nRon=132mΩ", fc="white", ec="#C53030", title_col="#C53030", title_fs=7.5, body_fs=6.4, lw=1.5)
    # SW node
    ax.plot([0.640, 0.640], [0.774, 0.696], color="#1A202C", lw=2.0, zorder=4)
    ax.add_patch(Circle((0.640, 0.735), 0.0045, color="#1A202C", zorder=6))
    ax.text(0.686, 0.742, "SW Node\n(0 / 1.8V)", ha="left", va="bottom", fontsize=6.8, fontweight="bold", color="#6B46C1")
    # LS NMOS box
    draw_box(ax, 0.602, 0.632, 0.076, 0.064, "LS NMOS", "nch_18 (8mm)\nRon=74mΩ", fc="white", ec="#2B6CB0", title_col="#2B6CB0", title_fs=7.5, body_fs=6.4, lw=1.5)
    ax.plot([0.640, 0.640], [0.632, 0.598], color="#1A202C", lw=1.8, zorder=4)
    draw_gnd(ax, 0.640, 0.598)
    # Body diode note on LS
    ax.text(0.684, 0.662, "+ Body Diode\n(-0.7V clamp)", ha="left", va="center", fontsize=6.6, color="#4A5568")

    # Inductor L = 120 nH + DCR
    ax.plot([0.640, 0.715], [0.735, 0.735], color="#1A202C", lw=2.0, zorder=4)
    draw_coil(ax, 0.715, 0.790, 0.735, n_loops=4, amp=0.015, col="#1A202C", lw=2.0)
    ax.text(0.752, 0.762, "L = 120 nH\n(DCR=160mΩ)", ha="center", va="bottom", fontsize=7.3, fontweight="bold", color="#1A202C")
    ax.plot([0.790, 0.902], [0.735, 0.735], color="#1A202C", lw=2.0, zorder=4)
    ax.add_patch(Circle((0.838, 0.735), 0.0045, color="#1A202C", zorder=6))
    ax.text(0.842, 0.752, "V_O (0.7-1.3 V)", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color="#2F855A")

    # Output cap C_O + ESR R_C (labels cleanly placed with zero overlap!)
    ax.plot([0.838, 0.838], [0.735, 0.700], color="#1A202C", lw=1.6, zorder=4)
    draw_cap_v(ax, 0.838, 0.690, gap=0.007, w=0.014)
    ax.text(0.858, 0.690, "C_O=8.6uF", ha="left", va="center", fontsize=7.0, fontweight="bold")
    ax.plot([0.838, 0.838], [0.683, 0.660], color="#1A202C", lw=1.5, zorder=4)
    draw_resistor_v(ax, 0.838, 0.660, 0.622, amp=0.0055)
    ax.text(0.858, 0.640, "R_C=13.5mΩ\n(ESR)", ha="left", va="center", fontsize=6.8, color="#C53030")
    ax.plot([0.838, 0.838], [0.622, 0.598], color="#1A202C", lw=1.5, zorder=4)
    draw_gnd(ax, 0.838, 0.598)

    # Load block (xPU + PDN) — shifted right cleanly
    draw_box(ax, 0.908, 0.690, 0.060, 0.095, "PDN &\nxPU", "I_Load\n0.1-0.91A", fc="#FAF5FF", ec="#6B46C1", title_col="#553C9A", title_fs=7.4, body_fs=6.4)
    arrow(ax, (0.845, 0.735), (0.905, 0.735), col="#2F855A", lw=2.0)

    # --- Block 2: Dead-Time + Level Shifter + Tapered Gate Driver ---
    draw_box(ax, 0.380, 0.785, 0.158, 0.088, "Non-Overlap Dead-Time", "Cross-coupled NOR + delay\nPrevents HS/LS shoot-through", fc="white", ec="#3182CE", title_col="#2B6CB0", title_fs=7.5, body_fs=6.6)
    draw_box(ax, 0.380, 0.695, 0.158, 0.072, "Level Shifter + Buffer", "Tapered chain (1x->4x->16x)\nDrives Qg=52pC in 0.4 ns", fc="white", ec="#3182CE", title_col="#2B6CB0", title_fs=7.5, body_fs=6.6)
    arrow(ax, (0.459, 0.785), (0.459, 0.769), col="#3182CE", lw=1.5)
    # g_hs and g_ls wires to power FETs
    arrow(ax, (0.540, 0.745), (0.600, 0.805), col="#C53030", lw=1.5)
    ax.text(0.568, 0.798, "g_hs", fontsize=7.3, fontweight="bold", color="#C53030")
    arrow(ax, (0.540, 0.710), (0.600, 0.665), col="#2B6CB0", lw=1.5)
    ax.text(0.568, 0.665, "g_ls", fontsize=7.3, fontweight="bold", color="#2B6CB0")

    # --- Block 3: Current Sensor ---
    draw_box(ax, 0.580, 0.466, 0.195, 0.058, "SenseFET / Current Sensor", "V_sen = R_i * I_L  (R_i = 0.5 Ω)", fc="white", ec="#B7791F", title_col="#975A16", title_fs=7.5, body_fs=6.7)
    # Tap from inductor current
    arrow(ax, (0.752, 0.728), (0.752, 0.526), col="#B7791F", lw=1.5, ls="--")
    ax.text(0.758, 0.582, "Sense I_L(t)", fontsize=7.0, color="#975A16", fontweight="bold")

    # --- Block 4: V_REF + Type-II OTA Compensator ---
    draw_box(ax, 0.036, 0.542, 0.072, 0.082, "Bandgap\nV_REF", "0.7-1.3 V\n(DVFS)", fc="white", ec="#2F855A", title_col="#276749", title_fs=7.4, body_fs=6.6)
    draw_box(ax, 0.130, 0.542, 0.162, 0.082, "Type-II OTA Compensator", "I_ea = gm*(V_REF - V_O)\nRz=43k, Cz=60p, Cp=2.5p", fc="white", ec="#2F855A", title_col="#276749", title_fs=7.4, body_fs=6.6)
    arrow(ax, (0.109, 0.583), (0.128, 0.583), col="#2F855A", lw=1.5)
    ax.text(0.165, 0.492, "Slow Outer Feedback Loop (fc ≈ 220 kHz, PM ≈ 72°)\nGuarantees zero steady-state DC voltage error!",
            ha="center", va="center", fontsize=6.9, color="#22543D")
    # Feedback line cleanly routed along the bottom perimeter into right edge of OTA!
    ax.plot([0.838, 0.838], [0.735, 0.735], color="#2F855A")
    ax.plot([0.895, 0.895, 0.980, 0.980, 0.280, 0.280], [0.735, 0.735, 0.735, 0.448, 0.448, 0.540],
            color="#2F855A", lw=1.4, ls="-", zorder=2, alpha=0.0)
    # Clean feedback path: tap from V_O at x=0.892 down right margin to y=0.448 then left to x=0.296 then up into OTA bottom-right
    ax.plot([0.892, 0.892, 0.978, 0.978, 0.298, 0.298],
            [0.735, 0.798, 0.798, 0.449, 0.449, 0.540],
            color="#2F855A", lw=1.4, ls="-", zorder=2)
    arrow(ax, (0.298, 0.520), (0.298, 0.542), col="#2F855A", lw=1.5)
    ax.text(0.892, 0.462, "Feedback V_O", fontsize=7.2, fontweight="bold", color="#2F855A")

    # --- Block 5: Slope + PWM Comparator + RS Latch ---
    # Summing node between V_C and V_FF
    ax.add_patch(Circle((0.342, 0.583), 0.014, facecolor="#FFF5F5", edgecolor="#C53030", lw=1.6, zorder=5))
    ax.text(0.342, 0.583, "+", ha="center", va="center", fontsize=11, fontweight="bold", color="#C53030", zorder=6)
    arrow(ax, (0.294, 0.583), (0.327, 0.583), col="#2F855A", lw=1.6)
    ax.text(0.308, 0.606, "V_C", fontsize=7.3, fontweight="bold", color="#2F855A",
            bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.85), zorder=6)

    draw_box(ax, 0.376, 0.548, 0.075, 0.072, "PWM\nComp", "Reset when\nV_sum>=V_C", fc="white", ec="#805AD5", title_col="#553C9A", title_fs=7.2, body_fs=6.1)
    draw_box(ax, 0.465, 0.548, 0.075, 0.072, "RS Latch\n(10MHz)", "S: CLK\nR: Comp", fc="white", ec="#805AD5", title_col="#553C9A", title_fs=7.2, body_fs=6.3)
    draw_box(ax, 0.376, 0.466, 0.164, 0.058, "10-MHz CLK + Slope Ramp", "V_sum = R_i*I_L + m_a*t (kills subharm.)", fc="white", ec="#805AD5", title_col="#553C9A", title_fs=7.1, body_fs=6.2)

    arrow(ax, (0.357, 0.583), (0.375, 0.583), col="#805AD5", lw=1.5)
    arrow(ax, (0.452, 0.585), (0.464, 0.585), col="#805AD5", lw=1.5)
    arrow(ax, (0.578, 0.495), (0.542, 0.495), col="#B7791F", lw=1.5)
    arrow(ax, (0.413, 0.525), (0.413, 0.546), col="#805AD5", lw=1.5)
    arrow(ax, (0.502, 0.525), (0.502, 0.546), col="#805AD5", lw=1.5)
    # RS Latch Q -> DT/LS
    arrow(ax, (0.502, 0.622), (0.502, 0.693), col="#3182CE", lw=1.8)
    ax.text(0.512, 0.665, "PWM", fontsize=7.4, fontweight="bold", color="#3182CE")

    # --- Block 6: Digital Proactive Path ---
    draw_box(ax, 0.036, 0.788, 0.088, 0.088, "78-TD xPP", "1-cycle RTL\nI_Core[k+1]", fc="white", ec="#B83280", title_col="#97266D", title_fs=7.5, body_fs=6.6)
    draw_box(ax, 0.142, 0.788, 0.092, 0.088, "APE (IIR)", "H_PDN filter\nI'_Load[k+1]", fc="white", ec="#B83280", title_col="#97266D", title_fs=7.5, body_fs=6.6)
    draw_box(ax, 0.252, 0.788, 0.078, 0.088, "FF DAC", "V_FF =\nk_FF*Ri*I'", fc="white", ec="#B83280", title_col="#97266D", title_fs=7.5, body_fs=6.5)
    draw_box(ax, 0.036, 0.695, 0.294, 0.072, "In-Situ Event Calibration (Window Comp + Slope)",
             "Monitors V_O vs [V_L, V_H] -> updates Co / Rc in 2 events!", fc="#FFF5F7", ec="#B83280", title_col="#97266D", title_fs=7.3, body_fs=6.6)
    arrow(ax, (0.125, 0.832), (0.140, 0.832), col="#B83280", lw=1.5)
    arrow(ax, (0.235, 0.832), (0.250, 0.832), col="#B83280", lw=1.5)
    arrow(ax, (0.188, 0.769), (0.188, 0.786), col="#B83280", lw=1.4)
    # V_FF injection into summing node (label sits cleanly in the white gap between Block 6 and Block 5!)
    ax.plot([0.330, 0.342, 0.342], [0.832, 0.832, 0.598], color="#C53030", lw=2.0, ls="-", zorder=4)
    arrow(ax, (0.342, 0.618), (0.342, 0.598), col="#C53030", lw=2.0)
    ax.text(0.354, 0.666, "V_FF", fontsize=7.5, fontweight="bold", color="#C53030",
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85), zorder=6)

    # ==========================================================
    # BOTTOM PANEL: 4-Phase Single Switching Period Decomposition
    # ==========================================================
    bot_bg = FancyBboxPatch((0.015, 0.015), 0.97, 0.410, boxstyle="round,pad=0.004,rounding_size=0.015",
                            facecolor="#FFFFFF", edgecolor="#CBD5E0", lw=1.2, zorder=1)
    ax.add_patch(bot_bg)
    ax.text(0.030, 0.402, "B. Steady-State 10-MHz Switching Cycle (T_SW = 100 ns, V_in = 1.8 V -> V_O = 0.9 V, I_Load = 0.4 A): 4 Circuit Phases",
            ha="left", va="center", fontsize=10.0, fontweight="bold", color="#1B365D", zorder=2)

    phases = [
        (0.030, "Phase 1: HS ON (0 - 50 ns)", "Energy Storage & Delivery", "#FFF5F5", "#C53030",
         "g_hs = 0V (ON), g_ls = 0V (OFF)",
         "Current Path: PVDD -> HS PMOS -> L -> V_O",
         "V_SW ≈ 1.8 - I_L*0.132 ≈ +1.74 V",
         "v_L = +0.84 V  =>  dI_L/dt = +7.0 A/us",
         "I_L ramps UP: 0.21 A -> 0.59 A\nC_O charges during upper half of ripple"),
        (0.270, "Phase 2: Dead-Time 1 (50 - 51 ns)", "Body-Diode Freewheeling", "#FFFAF0", "#DD6B20",
         "g_hs = 1.8V (OFF), g_ls = 0V (OFF)",
         "Path: GND -> LS Body Diode -> L -> V_O",
         "Inductor forces V_SW to -0.70 V!",
         "v_L = -1.60 V  =>  Body-diode loss!",
         "Prevents PVDD-to-GND shoot-through,\nbut t_dead must be short (~1 ns)!"),
        (0.510, "Phase 3: LS ON (51 - 99 ns)", "Synchronous Freewheeling", "#EBF8FF", "#2B6CB0",
         "g_hs = 1.8V (OFF), g_ls = 1.8V (ON)",
         "Path: GND -> LS NMOS ch. -> L -> V_O",
         "V_SW = -I_L*0.074 ≈ -0.03 V (20x lower!)",
         "v_L = -0.93 V  =>  dI_L/dt = -7.8 A/us",
         "I_L ramps DOWN: 0.59 A -> 0.21 A\nMagnetic energy sustains load smoothly"),
        (0.750, "Phase 4: Dead-Time 2 (99 - 100 ns)", "Safe Turn-Off -> Next Clock", "#F0FFF4", "#2F855A",
         "g_hs = 1.8V (OFF), g_ls = 0V (OFF)",
         "Path: Residual I_L via LS Body Diode",
         "V_SW briefly clamps to -0.70 V",
         "At t=100 ns: CLK sets RS Latch -> Phase 1",
         "Volt-Second Balance:\n(+0.84V)*D ≈ (-0.93V)*(1-D) -> V_O=0.9V"),
    ]

    pw = 0.220
    for idx, (px, pttl, psub, fc, ec, sw_st, path, vsw, vl, note) in enumerate(phases):
        cx = px + pw / 2
        box = FancyBboxPatch((px, 0.035), pw, 0.345, boxstyle="round,pad=0.004,rounding_size=0.012",
                             facecolor=fc, edgecolor=ec, lw=1.6, zorder=2)
        ax.add_patch(box)
        hdr = FancyBboxPatch((px, 0.318), pw, 0.062, boxstyle="round,pad=0.003,rounding_size=0.010",
                             facecolor=ec, edgecolor=ec, lw=0.8, zorder=3)
        ax.add_patch(hdr)
        ax.text(cx, 0.358, pttl, ha="center", va="center", fontsize=8.0, fontweight="bold", color="white", zorder=4)
        ax.text(cx, 0.332, psub, ha="center", va="center", fontsize=7.0, color="#EDF2F7", zorder=4)

        # Mini half-bridge + L visual schematic inside each phase card
        mx = px + 0.042
        my_top, my_mid, my_bot = 0.295, 0.248, 0.200
        ax.plot([mx, mx], [my_top, my_mid + 0.012], color="#C53030" if idx == 0 else "#A0AEC0", lw=2.4 if idx == 0 else 1.2, zorder=4)
        ax.plot([mx, mx], [my_mid - 0.012, my_bot], color="#2B6CB0" if idx == 2 else ("#DD6B20" if idx in (1, 3) else "#A0AEC0"),
                lw=2.4 if idx in (1, 2, 3) else 1.2, ls="--" if idx in (1, 3) else "-", zorder=4)
        ax.text(mx - 0.010, my_top, "1.8V", ha="right", va="center", fontsize=6.5, fontweight="bold", color="#C53030")
        ax.text(mx - 0.010, my_bot, "GND", ha="right", va="center", fontsize=6.5, color="#4A5568")
        # Switch symbols
        ax.text(mx + 0.008, 0.276, "HS ON" if idx == 0 else "HS OFF", ha="left", va="center", fontsize=6.8,
                fontweight="bold" if idx == 0 else "normal", color="#C53030" if idx == 0 else "#718096")
        ax.text(mx + 0.008, 0.220, "LS ON" if idx == 2 else ("Diode!" if idx in (1, 3) else "LS OFF"), ha="left", va="center", fontsize=6.8,
                fontweight="bold" if idx in (1, 2, 3) else "normal", color="#2B6CB0" if idx == 2 else ("#DD6B20" if idx in (1, 3) else "#718096"))
        # Inductor & current arrow to right
        ax.plot([mx, mx + 0.045], [my_mid, my_mid], color=ec, lw=2.0, zorder=4)
        draw_coil(ax, mx + 0.045, mx + 0.105, my_mid, n_loops=3, amp=0.010, col=ec, lw=1.8)
        arrow(ax, (mx + 0.105, my_mid), (mx + 0.155, my_mid), col=ec, lw=2.2)
        ax.text(mx + 0.157, my_mid, "V_O", ha="left", va="center", fontsize=7.0, fontweight="bold", color="#2F855A")

        # Circuit equations & node states
        details = f"{sw_st}\n{path}\n{vsw}\n{vl}\n{note}"
        ax.text(px + 0.009, 0.115, details, ha="left", va="center", fontsize=7.05, color="#1A202C",
                linespacing=1.34, zorder=4)

        if idx < 3:
            arrow(ax, (px + pw + 0.002, 0.22), (phases[idx + 1][0] - 0.002, 0.22), col="#4A5568", lw=1.6)

    out = FIG_DIR / "ch00_buck_6stage_anatomy_and_phases.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Generated {out.name} ({out.stat().st_size/1024:.1f} KB)")


# ============================================================================
# Figure 3: Step-by-Step Transient Circuit Action Timeline (Reactive vs Proactive)
# ============================================================================
def draw_transient_action_timeline():
    # Clean physical analytical model of 0.10A -> 0.91A in 66 ns on 120nH/8.6uF/13.5mOhm
    t = np.linspace(-0.25, 2.60, 1400)  # us
    # True core current step at t = 0
    icore = 0.10 + 0.81 * np.clip(t / 0.066, 0.0, 1.0)
    # PDN smoothed I_Load (tau ~ 110 ns)
    iload = np.zeros_like(t)
    dt = t[1] - t[0]
    iload[0] = 0.10
    for k in range(1, len(t)):
        iload[k] = iload[k - 1] + (icore[k] - iload[k - 1]) * (dt / 0.11)

    # Reactive PCMC inductor current lags due to ~220 kHz OTA integral loop
    il_reac = np.zeros_like(t)
    vc_reac = np.zeros_like(t)
    vo_reac = np.zeros_like(t)
    il_reac[0] = 0.10
    vc_reac[0] = 0.45
    vo_reac[0] = 0.900
    Co = 8.6  # uF (with t in us, I in A -> dV = I*dt/Co in V!)
    Rc = 0.0135
    # Second-order Type-II damped reactive loop response (fc ≈ 220 kHz, PM ≈ 72 deg -> nadir at ~0.65 us, recovers by ~2.0 us!)
    v_int = 0.45
    vc_cap = 0.900
    for k in range(1, len(t)):
        err = 0.900 - vo_reac[k - 1]
        v_int += 14.0 * err * dt  # integral gain matching ~220 kHz bandwidth
        vc_cmd = v_int + 11.5 * err
        vc_reac[k] = vc_cmd
        i_tgt = 0.10 + (vc_cmd - 0.45) * 1.9
        di = np.clip((i_tgt - il_reac[k - 1]) / 0.08, -7.5, 7.5)
        il_reac[k] = il_reac[k - 1] + di * dt
        ic_cap = il_reac[k] - iload[k]
        vc_cap += (ic_cap / Co) * dt
        vo_reac[k] = vc_cap + ic_cap * Rc

    # Scale visual droop amplitude gently to exact 48 mV paper benchmark
    droop_raw = (0.900 - vo_reac.min())
    vo_reac = 0.900 - (0.900 - vo_reac) * (0.048 / droop_raw)

    # Proactive VLSI_Shan: xPP predicts 32 ns early -> V_FF jumps -> I_L tracks I_Load immediately!
    il_pro = np.zeros_like(t)
    vc_pro = np.zeros_like(t)
    vo_pro = np.zeros_like(t)
    il_pro[0] = 0.10
    vc_pro[0] = 0.45
    vo_pro[0] = 0.900
    icore_lead = 0.10 + 0.81 * np.clip((t + 0.032) / 0.066, 0.0, 1.0)
    iload_lead = np.zeros_like(t)
    iload_lead[0] = 0.10
    for k in range(1, len(t)):
        iload_lead[k] = iload_lead[k - 1] + (icore_lead[k] - iload_lead[k - 1]) * (dt / 0.11)
    vc_cap_p = 0.900
    for k in range(1, len(t)):
        v_ff = 0.50 * 1.15 * (iload_lead[k] - 0.10)
        vc_pro[k] = 0.45 + v_ff
        di = np.clip((iload_lead[k] - il_pro[k - 1]) / 0.045, -7.5, 7.5)
        il_pro[k] = il_pro[k - 1] + di * dt
        ic_cap = il_pro[k] - iload[k]
        vc_cap_p += (ic_cap / Co) * dt
        vo_pro[k] = vc_cap_p + ic_cap * Rc
    vo_pro = 0.900 - (0.900 - vo_pro) * (0.005 / max(0.900 - vo_pro.min(), 1e-4))

    d1_pulse = -0.042 * np.exp(-((t - 0.018) / 0.014) ** 2) * (t > 0.0)
    vcore_reac = vo_reac + d1_pulse - 0.018 * np.clip((0.900 - vo_reac) / 0.048, 0, 1)
    vcore_pro = vo_pro + d1_pulse

    fig, axes = plt.subplots(4, 1, figsize=(13.2, 9.4), sharex=True, dpi=220)
    fig.suptitle("Circuit-Level Dynamic Action Decomposition: 0.81-A / 66-ns AI Workload Step (Reactive vs. Proactive)",
                 fontsize=13.0, fontweight="bold", color="#122643", y=0.985)

    # Shaded time-phase bands with zero-collision label positions!
    bands = [
        (-0.25, 0.00, "#FFF0F6", -0.145, 0.927, "T0 (-32ns)\nxPP Look-Ahead"),
        (0.00,  0.10, "#FFE4E6",  0.140, 0.927, "T1 (0-100ns)\n1st Droop (C_D) + ESR"),
        (0.10,  0.65, "#FEF3C7",  0.460, 0.927, "T2 (100-650ns)\nOTA Lag -> C_O Drains"),
        (0.65,  1.80, "#DBEAFE",  1.225, 0.927, "T3 (0.65-1.8us)\nI_L > I_Load Recharges C_O"),
        (1.80,  2.60, "#DCFCE7",  2.200, 0.927, "T4 (>1.8us)\nSteady State Restored"),
    ]
    for x0, x1, col, lx, ly, lbl in bands:
        for ax in axes:
            ax.axvspan(x0, x1, color=col, alpha=0.35, zorder=0)
        axes[0].text(lx, ly, lbl, ha="center", va="top",
                     fontsize=7.3, fontweight="bold", color="#1A202C",
                     bbox=dict(boxstyle="round,pad=0.18", fc="white", ec="#CBD5E0", alpha=0.90))

    # Row 1: On-Die V_Core & Off-Chip V_O
    axes[0].plot(t, vo_reac, color="#C53030", lw=2.3, label="Reactive Off-Chip $V_O$ (48 mV Droop!)")
    axes[0].plot(t, vcore_reac, color="#C53030", lw=1.3, ls=":", label="Reactive On-Die $V_{Core}$ (1st + 2nd Droop)")
    axes[0].plot(t, vo_pro, color="#2F855A", lw=2.4, label="Proactive Off-Chip $V_O$ (5 mV Droop!)")
    axes[0].plot(t, vcore_pro, color="#2F855A", lw=1.3, ls="--", label="Proactive On-Die $V_{Core}$ (2nd Droop Eliminated)")
    axes[0].axhline(0.900, color="black", ls=":", lw=0.9)
    axes[0].set_ylim(0.828, 0.935)
    axes[0].set_ylabel("Voltage [V]")
    axes[0].legend(loc="lower right", ncol=2, fontsize=7.8)

    # Row 2: Currents (I_Core, I_Load, I_L Reactive vs Proactive)
    axes[1].plot(t, icore, color="#A0AEC0", lw=1.4, ls="--", label="Processor Core Current $I_{Core}$ (0.10->0.91 A in 66 ns)")
    axes[1].plot(t, iload, color="#1A202C", lw=2.3, label="PDN-Filtered Target $I_{Load} = H_{PDN}(I_{Core})$")
    axes[1].plot(t, il_reac, color="#C53030", lw=2.1, label="Reactive Inductor Current $I_L$ (Crosses $I_{Load}$ at ~0.65 us)")
    axes[1].plot(t, il_pro, color="#2F855A", lw=2.1, ls="-.", label="Proactive Inductor Current $I_L$ (Zero-Lag Tracking!)")
    axes[1].fill_between(t, il_reac, iload, where=(iload > il_reac) & (t > 0), color="#FC8181", alpha=0.35,
                         label="Charge Deficit $\\Delta Q = \\int(I_{Load}-I_L)dt$ Drained from $C_O$")
    axes[1].fill_between(t, il_reac, iload, where=(il_reac > iload) & (t > 0.5), color="#90CDF4", alpha=0.35,
                         label="Recharge Surplus $\\int(I_L-I_{Load})dt$ Refilling $C_O$")
    axes[1].set_ylabel("Current [A]")
    axes[1].set_ylim(0.0, 1.25)
    axes[1].legend(loc="lower right", ncol=2, fontsize=7.5)

    # Row 3: Control Command V_C (Slow Type-II OTA vs Instant Feedforward V_FF)
    axes[2].plot(t, vc_reac, color="#C53030", lw=2.2, label="Reactive $V_C$ (Type-II OTA integrates droop error slowly!)")
    axes[2].plot(t, vc_pro, color="#2F855A", lw=2.3, label="Proactive $V_C + V_{FF}$ (xPP->APE->DAC jumps at $t=-32$ ns!)")
    axes[2].annotate("Proactive Jump at t=-32ns!\nBypasses 220-kHz OTA Lag",
                     xy=(-0.01, 0.58), xytext=(0.18, 1.05),
                     arrowprops=dict(arrowstyle="->", color="#2F855A", lw=1.6),
                     fontsize=8.0, fontweight="bold", color="#22543D",
                     bbox=dict(boxstyle="round,pad=0.25", fc="#F0FFF4", ec="#2F855A"))
    axes[2].set_ylabel("Command $V_C$ [V]")
    axes[2].set_ylim(0.38, 1.25)
    axes[2].legend(loc="lower right", fontsize=8.0)

    # Row 4: Effective Switching Duty Cycle D(t)
    d_reac = np.clip(0.50 + 0.14 * (il_reac - 0.10) + 0.35 * np.gradient(il_reac, dt) / 7.5, 0.45, 0.92)
    d_pro = np.clip(0.50 + 0.14 * (il_pro - 0.10) + 0.38 * np.gradient(il_pro, dt) / 7.5, 0.45, 0.92)
    axes[3].plot(t, d_reac * 100, color="#C53030", lw=2.1, label="Reactive Duty Cycle $D(t)$ (Gradually widens after droop)")
    axes[3].plot(t, d_pro * 100, color="#2F855A", lw=2.2, label="Proactive Duty Cycle $D(t)$ (Immediately jumps to slew $I_L$!)")
    axes[3].axhline(50, color="gray", ls=":", lw=0.9)
    axes[3].axhline(62, color="gray", ls=":", lw=0.9)
    axes[3].text(2.55, 64, "New steady D ≈ 62%\n(compensates I*R_eff drop)", ha="right", va="bottom", fontsize=7.5, color="#4A5568")
    axes[3].set_ylabel("Duty Cycle [%]")
    axes[3].set_ylim(42, 98)
    axes[3].set_xlabel("Time Relative to AI Core Load Step [$\\mu$s]  ($t = 0$: NPU wakes up $0.10\\to 0.91$ A in 66 ns)")
    axes[3].set_xlim(-0.25, 2.60)
    axes[3].legend(loc="upper right", fontsize=8.0)

    for ax in axes:
        ax.grid(True, alpha=0.3, ls="--")
        ax.axvline(0.0, color="#6B46C1", ls="--", lw=1.2)

    fig.tight_layout(rect=[0, 0, 1, 0.965])
    out = FIG_DIR / "ch00_transient_action_timeline.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Generated {out.name} ({out.stat().st_size/1024:.1f} KB)")


# ============================================================================
# Figure 4: Beginner-Friendly LDO & 2:1 SCVR Component Roles + Step-by-Step Flow
# ============================================================================
def draw_ldo_scvr_step_by_step():
    fig, ax = plt.subplots(figsize=(14.4, 8.2), dpi=220)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    ax.text(
        0.50, 0.968,
        "How LDO & Switched-Capacitor (SCVR) Work Inside: Component Roles & Step-by-Step Coordination",
        ha="center", va="center", fontsize=13.5, fontweight="bold", color="#122643",
    )

    def badge(x, y, txt, col):
        b = FancyBboxPatch(
            (x - 0.017, y - 0.014), 0.034, 0.028,
            boxstyle="round,pad=0.002,rounding_size=0.010",
            facecolor=col, edgecolor="white", linewidth=1.2, zorder=7,
        )
        ax.add_patch(b)
        ax.text(x, y, txt, ha="center", va="center", fontsize=7.2, fontweight="bold", color="white", zorder=8)

    # ========================================================================
    # LEFT PANEL: A. LDO (x = 0.015 .. 0.475)
    # ========================================================================
    ax.add_patch(FancyBboxPatch(
        (0.015, 0.030), 0.455, 0.900,
        boxstyle="round,pad=0.004,rounding_size=0.015",
        facecolor="#FAFBFD", edgecolor="#CBD5E0", lw=1.3, zorder=1,
    ))
    ax.text(
        0.030, 0.905, "A. Linear Regulator (LDO): Continuous Feedback Valve",
        ha="left", va="center", fontsize=10.8, fontweight="bold", color="#1B365D", zorder=2,
    )
    ax.text(
        0.030, 0.873, "5 Parts: Ruler (V_ref) | Scaler (R1,R2) | Brain (Error Amp) | Valve (Pass PMOS) | Buffer (C_O)",
        ha="left", va="center", fontsize=7.6, color="#4A5568", zorder=2,
    )

    # Input wire V_in = 1.8 V -> Pass PMOS
    ax.plot([0.035, 0.130], [0.760, 0.760], color="#C53030", lw=2.4, zorder=4)
    ax.text(0.035, 0.786, "V_in = 1.8 V", ha="left", va="center", fontsize=9.0, fontweight="bold", color="#C53030")

    # Component: Pass PMOS (Valve)
    draw_box(
        ax, 0.130, 0.700, 0.150, 0.120,
        "Pass PMOS (Valve)",
        "Variable resistance\nLower V_G -> More I_D\nBurns (Vin-Vo)*I_O as heat!",
        fc="#FFF5F5", ec="#C53030", title_col="#9B2C2C", lw=1.7, title_fs=8.8, body_fs=7.1,
    )
    badge(0.205, 0.822, "S4", "#9B2C2C")

    # Output rail V_O = 0.90 V -> Load
    ax.plot([0.280, 0.402], [0.760, 0.760], color="#2F855A", lw=2.4, zorder=4)
    ax.add_patch(Circle((0.345, 0.760), 0.0045, color="#2F855A", zorder=6))
    ax.text(0.345, 0.790, "V_O = 0.90 V", ha="center", va="center", fontsize=9.0, fontweight="bold", color="#2F855A")

    # Load box
    draw_box(
        ax, 0.402, 0.695, 0.056, 0.130,
        "Load", "10mA\n->\n100mA",
        fc="#FAF5FF", ec="#6B46C1", title_col="#553C9A", lw=1.6, title_fs=8.5, body_fs=7.2,
    )

    # Output Cap C_O branch
    ax.plot([0.382, 0.382], [0.760, 0.638], color="#2F855A", lw=1.7, zorder=4)
    ax.add_patch(Circle((0.382, 0.760), 0.0042, color="#2F855A", zorder=6))
    draw_cap_v(ax, 0.382, 0.625, gap=0.007, w=0.013, col="#2F855A", lw=1.9)
    ax.plot([0.382, 0.382], [0.618, 0.568], color="#1A202C", lw=1.5, zorder=4)
    draw_gnd(ax, 0.382, 0.568)
    ax.text(0.400, 0.625, "C_O\n(Instant\nbuffer)", ha="left", va="center", fontsize=7.5, fontweight="bold", color="#22543D")
    badge(0.382, 0.720, "S1", "#2F855A")

    # Voltage Divider R1, R2 branch (shifted cleanly to x=0.338 so gap from Error Amp x=0.258 is 0.080!)
    ax.plot([0.338, 0.338], [0.760, 0.698], color="#2B6CB0", lw=1.6, zorder=4)
    draw_box(ax, 0.314, 0.630, 0.048, 0.068, "R1", "10kΩ", fc="#F7FAFC", ec="#2B6CB0", title_col="#1A365D", title_fs=8.0, body_fs=7.0, lw=1.4)
    ax.plot([0.338, 0.338], [0.630, 0.568], color="#2B6CB0", lw=1.6, zorder=4)
    ax.add_patch(Circle((0.338, 0.592), 0.0042, color="#2B6CB0", zorder=6))
    draw_box(ax, 0.314, 0.500, 0.048, 0.068, "R2", "10kΩ", fc="#F7FAFC", ec="#2B6CB0", title_col="#1A365D", title_fs=8.0, body_fs=7.0, lw=1.4)
    ax.plot([0.338, 0.338], [0.500, 0.456], color="#1A202C", lw=1.5, zorder=4)
    draw_gnd(ax, 0.338, 0.456)
    ax.text(0.370, 0.478, "Voltage Divider\n(Scales V_O -> V_FB)", ha="left", va="center", fontsize=7.3, fontweight="bold", color="#2B6CB0")
    badge(0.366, 0.594, "S2", "#2B6CB0")

    # Bandgap V_ref (Ruler)
    draw_box(
        ax, 0.028, 0.505, 0.094, 0.125,
        "Bandgap V_ref",
        "Fixed ruler:\n0.45 V exact\n(Temp-stable)",
        fc="#FEFCBF", ec="#B7791F", title_col="#975A16", lw=1.6, title_fs=8.2, body_fs=7.1,
    )

    # Error Amp (Brain) — compact width x=0.145..0.258 leaves wide clean gap to R1/R2 (0.314)!
    draw_box(
        ax, 0.145, 0.505, 0.113, 0.125,
        "Error Amp\n(Brain)",
        "Compares V_FB\nvs V_ref (~1000x)\nDrives Gate V_G",
        fc="#EBF8FF", ec="#2B6CB0", title_col="#1A365D", lw=1.7, title_fs=8.3, body_fs=6.9,
    )
    badge(0.201, 0.632, "S3", "#C53030")

    # Arrows: V_ref -> Error Amp, Divider -> Error Amp, Error Amp -> Pass PMOS
    arrow(ax, (0.122, 0.568), (0.144, 0.568), col="#B7791F", lw=1.9)
    arrow(ax, (0.338, 0.592), (0.259, 0.592), col="#2B6CB0", lw=1.9)
    # Clean non-overlapping 2-line V_FB label centered in the gap ABOVE the arrow!
    ax.text(
        0.289, 0.602, "V_FB =\n0.5*V_O",
        ha="center", va="bottom", fontsize=7.1, fontweight="bold", color="#2B6CB0",
        linespacing=1.12,
        bbox=dict(boxstyle="round,pad=0.10", fc="#FAFBFD", ec="none", alpha=0.92), zorder=6,
    )
    arrow(ax, (0.201, 0.632), (0.201, 0.698), col="#C53030", lw=2.2)
    ax.text(0.212, 0.666, "V_G\n(drops!)", ha="left", va="center", fontsize=7.8, fontweight="bold", color="#C53030")

    # Bottom walkthrough callout box inside Panel A
    walk_box = FancyBboxPatch(
        (0.030, 0.055), 0.425, 0.365,
        boxstyle="round,pad=0.005,rounding_size=0.012",
        facecolor="#FFFFFF", edgecolor="#2B6CB0", lw=1.3, zorder=3,
    )
    ax.add_patch(walk_box)
    walk_txt = (
        "Step-by-Step Load Surge Coordination (I_Load: 10 mA -> 100 mA):\n\n"
        "[S1] Load suddenly pulls 100 mA -> PMOS is still at 10 mA, so C_O\n"
        "     instantly lends the missing 90 mA; V_O dips (0.90 -> 0.86 V).\n\n"
        "[S2] Divider R1/R2 immediately scales the dip down:\n"
        "     V_FB falls from 0.45 V to 0.43 V (< fixed ruler V_ref = 0.45 V).\n\n"
        "[S3] Error Amp spots V_FB < V_ref -> immediately pulls PMOS gate\n"
        "     V_G LOWER (1.25 V -> 0.92 V) to open the valve wider.\n\n"
        "[S4] Larger |V_GS| widens PMOS channel -> I_D surges >100 mA,\n"
        "     recharging C_O and restoring V_O back to 0.90 V!\n\n"
        "WHY LOW EFFICIENCY? All 100 mA flows straight through Pass PMOS\n"
        "dropping 0.9 V -> burns 90 mW as heat (max eff <= V_O/V_in = 50%!)."
    )
    ax.text(0.042, 0.238, walk_txt, ha="left", va="center", fontsize=7.45, color="#1A202C", linespacing=1.24, zorder=4)

    # ========================================================================
    # RIGHT PANEL: B. 2:1 SCVR (x = 0.485 .. 0.985)
    # ========================================================================
    ax.add_patch(FancyBboxPatch(
        (0.485, 0.030), 0.500, 0.900,
        boxstyle="round,pad=0.004,rounding_size=0.015",
        facecolor="#FAFBFD", edgecolor="#CBD5E0", lw=1.3, zorder=1,
    ))
    ax.text(
        0.500, 0.905, "B. 2:1 Switched-Capacitor (SCVR): Series-Charge, Parallel-Discharge",
        ha="left", va="center", fontsize=9.8, fontweight="bold", color="#1B365D", zorder=2,
    )
    ax.text(
        0.500, 0.873, "4 Parts: 4 Switches (S1-S4) | Flying Bucket (C_fly) | 2-Phase Clock (Φ1,Φ2) | Output Tank (C_O)",
        ha="left", va="center", fontsize=7.55, color="#4A5568", zorder=2,
    )

    # --- Phase 1 box (y = 0.575 .. 0.848) ---
    ax.add_patch(FancyBboxPatch(
        (0.500, 0.575), 0.470, 0.270,
        boxstyle="round,pad=0.004,rounding_size=0.012",
        facecolor="#FFF5F5", edgecolor="#C53030", lw=1.6, zorder=2,
    ))
    ax.text(
        0.514, 0.826, "Phase 1 (Clock Φ1): S1 & S3 ON, S2 & S4 OFF  ->  SERIES CHARGING",
        ha="left", va="center", fontsize=8.0, fontweight="bold", color="#9B2C2C", zorder=3,
    )
    ax.text(0.530, 0.752, "V_in\n1.8 V", ha="center", va="center", fontsize=8.5, fontweight="bold", color="#C53030", zorder=4)
    arrow(ax, (0.556, 0.752), (0.586, 0.752), col="#C53030", lw=2.2)
    draw_box(ax, 0.588, 0.720, 0.068, 0.064, "S1 ON", "", fc="#FED7D7", ec="#C53030", title_col="#9B2C2C", title_fs=8.0, lw=1.5)
    arrow(ax, (0.658, 0.752), (0.680, 0.752), col="#C53030", lw=2.2)
    draw_box(
        ax, 0.682, 0.708, 0.106, 0.088,
        "Flying Cap C_fly", "+  0.9 V  -\n(stores +Δq!)",
        fc="#FFFFFF", ec="#C53030", title_col="#9B2C2C", title_fs=8.0, body_fs=7.3, lw=1.7,
    )
    arrow(ax, (0.790, 0.752), (0.812, 0.752), col="#C53030", lw=2.2)
    draw_box(ax, 0.814, 0.720, 0.068, 0.064, "S3 ON", "", fc="#FED7D7", ec="#C53030", title_col="#9B2C2C", title_fs=8.0, lw=1.5)
    arrow(ax, (0.884, 0.752), (0.922, 0.752), col="#2F855A", lw=2.0)
    arrow(ax, (0.922, 0.752), (0.922, 0.718), col="#2F855A", lw=2.0)
    draw_box(
        ax, 0.888, 0.594, 0.072, 0.120,
        "C_O &\nLoad", "0.9 V\n(+1st Δq!)",
        fc="#F0FFF4", ec="#2F855A", title_col="#22543D", title_fs=7.9, body_fs=7.1, lw=1.6,
    )
    # Explanation pill inside Phase 1
    ax.add_patch(FancyBboxPatch(
        (0.514, 0.594), 0.360, 0.092,
        boxstyle="round,pad=0.004,rounding_size=0.010",
        facecolor="#FFFFFF", edgecolor="#FEB2B2", lw=1.1, zorder=3,
    ))
    ax.text(
        0.694, 0.640,
        "KVL: V_in (1.8 V) = V_Cfly (0.9 V) + V_O (0.9 V)\n"
        "The SAME charge packet Δq fills C_fly AND flows directly into Load!\n"
        "-> Input pays ONLY 1*Δq; Output ALREADY gets 1*Δq in Phase 1!",
        ha="center", va="center", fontsize=7.4, color="#742A2A", linespacing=1.28, zorder=4,
    )

    # --- Phase 2 box (y = 0.285 .. 0.555) ---
    ax.add_patch(FancyBboxPatch(
        (0.500, 0.285), 0.470, 0.270,
        boxstyle="round,pad=0.004,rounding_size=0.012",
        facecolor="#EBF8FF", edgecolor="#2B6CB0", lw=1.6, zorder=2,
    ))
    ax.text(
        0.514, 0.536, "Phase 2 (Clock Φ2): S2 & S4 ON, S1 & S3 OFF  ->  PARALLEL DISCHARGING",
        ha="left", va="center", fontsize=7.9, fontweight="bold", color="#1A365D", zorder=3,
    )
    ax.text(0.530, 0.478, "V_in\n(OPEN!)", ha="center", va="center", fontsize=8.0, fontweight="bold", color="#A0AEC0", zorder=4)
    ax.text(0.542, 0.422, "GND", ha="center", va="center", fontsize=7.8, fontweight="bold", color="#2B6CB0", zorder=4)
    arrow(ax, (0.562, 0.428), (0.588, 0.448), col="#2B6CB0", lw=2.0)
    draw_box(ax, 0.588, 0.430, 0.068, 0.064, "S4 ON", "", fc="#BEE3F8", ec="#2B6CB0", title_col="#1A365D", title_fs=8.0, lw=1.5)
    arrow(ax, (0.658, 0.462), (0.680, 0.462), col="#2B6CB0", lw=2.2)
    draw_box(
        ax, 0.682, 0.418, 0.106, 0.088,
        "Flying Cap C_fly", "-  0.9 V  +\n(dumps Δq!)",
        fc="#FFFFFF", ec="#2B6CB0", title_col="#1A365D", title_fs=8.0, body_fs=7.3, lw=1.7,
    )
    arrow(ax, (0.790, 0.462), (0.812, 0.462), col="#2B6CB0", lw=2.2)
    draw_box(ax, 0.814, 0.430, 0.068, 0.064, "S2 ON", "", fc="#BEE3F8", ec="#2B6CB0", title_col="#1A365D", title_fs=8.0, lw=1.5)
    arrow(ax, (0.884, 0.462), (0.922, 0.462), col="#2F855A", lw=2.0)
    arrow(ax, (0.922, 0.462), (0.922, 0.428), col="#2F855A", lw=2.0)
    draw_box(
        ax, 0.888, 0.304, 0.072, 0.120,
        "C_O &\nLoad", "0.9 V\n(+2nd Δq!)",
        fc="#F0FFF4", ec="#2F855A", title_col="#22543D", title_fs=7.9, body_fs=7.1, lw=1.6,
    )
    # Explanation pill inside Phase 2
    ax.add_patch(FancyBboxPatch(
        (0.514, 0.304), 0.360, 0.092,
        boxstyle="round,pad=0.004,rounding_size=0.010",
        facecolor="#FFFFFF", edgecolor="#90CDF4", lw=1.1, zorder=3,
    ))
    ax.text(
        0.694, 0.350,
        "V_in is completely disconnected (I_in = 0 during Φ2)!\n"
        "C_fly flips in parallel with C_O -> delivers a SECOND Δq to Load!\n"
        "-> Full cycle: Input pays 1*Δq @ 1.8V; Load gets 2*Δq @ 0.9V => 100% Ideal!",
        ha="center", va="center", fontsize=7.35, color="#1A365D", linespacing=1.28, zorder=4,
    )

    # --- Bottom Summary Box strictly inside Panel B (x = 0.500 .. 0.970, y = 0.055 .. 0.265) ---
    ax.add_patch(FancyBboxPatch(
        (0.500, 0.055), 0.470, 0.210,
        boxstyle="round,pad=0.005,rounding_size=0.012",
        facecolor="#F0FFF4", edgecolor="#2F855A", lw=1.4, zorder=3,
    ))
    scvr_summary = (
        "From Plain Mechanics to Circuit Specs (Why SCVR Shines & Where It Struggles):\n\n"
        "• Zero Inductor Required: Uses only CMOS switches + high-density on-die MIM/DTC\n"
        "  caps -> ideal for 2.5D/3D silicon interposers where magnetic inductors don't fit.\n"
        "• Equivalent Output Resistance R_out = sqrt(R_SSL^2 + R_FSL^2): Faster f_SW or\n"
        "  larger C_fly shrinks R_SSL = 1/(4*f_SW*C_fly); wider FETs shrink R_FSL ~ R_on.\n"
        "• Regulation & DVFS Limit: Ideal ratio is discrete (1/2, 2/3, 1/3). For continuous\n"
        "  0.7-1.3 V DVFS, off-ratio headroom drops like an LDO -> sawtooth efficiency!"
    )
    ax.text(0.512, 0.160, scvr_summary, ha="left", va="center", fontsize=7.35, color="#1C4532", linespacing=1.26, zorder=4)

    out = FIG_DIR / "ch00_ldo_scvr_step_by_step.png"
    fig.savefig(out, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Generated {out.name} ({out.stat().st_size/1024:.1f} KB)")


if __name__ == "__main__":
    fix_slva057_crop()
    draw_vr_taxonomy_and_hierarchy()
    draw_buck_6stage_and_phases()
    draw_transient_action_timeline()
    draw_ldo_scvr_step_by_step()
