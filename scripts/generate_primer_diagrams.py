"""
Generate 2 publication-grade zero-background primer diagrams to smooth the
steepest conceptual transitions in the tutorial:
  1. ch01_buck_power_stage/figures/ch01_mosfet_and_body_diode_primer.png
       - Panel A: Power NMOS cross-section, thick 1.8V gate oxide, parasitic Body Diode
       - Panel B: Linear (Switch) vs. Saturation (LDO Valve) I_D-V_DS + Miller C_gd / C_oss
  2. ch02_feedback_pcmc_stability/figures/ch02_bode_and_type2_primer.png
       - Panel A: 1st-order RC (-20 dB/dec, -90 deg) vs. 2nd-order LC (-40 dB/dec, -180 deg)
       - Panel B: Time-domain meaning of Phase Margin (PM = 72 deg vs. 15 deg vs. 0 deg)
       - Panel C: Type-II Compensator (Integrator + Mid-Band Zero Boost + HF Pole)

All labels are crisp English for universal font portability in Jupyter & XeLaTeX PDF.
"""

from __future__ import annotations

from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle, Polygon

ROOT = Path(__file__).resolve().parent.parent
CH01_FIG = ROOT / "ch01_buck_power_stage" / "figures"
CH02_FIG = ROOT / "ch02_feedback_pcmc_stability" / "figures"
CH01_FIG.mkdir(parents=True, exist_ok=True)
CH02_FIG.mkdir(parents=True, exist_ok=True)


def _arrow(ax, p1, p2, col="#2D3748", lw=1.6, style="-|>", rad=0.0, ls="-", z=6):
    ar = FancyArrowPatch(
        p1, p2, arrowstyle=style, mutation_scale=12,
        color=col, linewidth=lw, linestyle=ls,
        connectionstyle=f"arc3,rad={rad}", zorder=z,
    )
    ax.add_patch(ar)


# ============================================================================
# Figure 1 (Ch01): Power MOSFET Cross-Section, Body Diode & Operating Regions
# ============================================================================
def draw_ch01_mosfet_primer():
    fig = plt.figure(figsize=(13.8, 5.9), dpi=220)
    fig.patch.set_facecolor("white")

    # Overall title
    fig.suptitle(
        "Power MOSFET Primer for Digital Engineers: Body Diode, Operating Regions & Parasitic Caps",
        fontsize=13.2, fontweight="bold", color="#122643", y=0.975,
    )

    # ---- Left Panel: Physical Cross-Section & Parasitic Body Diode ----
    ax = fig.add_axes([0.025, 0.06, 0.47, 0.84])
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 8.2)
    ax.axis("off")

    # Outer frame
    ax.add_patch(FancyBboxPatch(
        (0.15, 0.15), 9.7, 7.85, boxstyle="round,pad=0.08,rounding_size=0.18",
        fc="#F8FAFC", ec="#2B6CB0", lw=1.4, zorder=0,
    ))
    ax.text(5.0, 7.62, "A. Low-Side Power NMOS Cross-Section & Hidden Body Diode",
            ha="center", va="center", fontsize=10.6, fontweight="bold", color="#1B365D")

    # P-substrate (Body B)
    ax.add_patch(Rectangle((0.8, 2.35), 8.4, 2.45, fc="#EBF4FF", ec="#2B6CB0", lw=1.5, zorder=1))
    ax.text(5.0, 2.78, "P-Type Substrate (Body / Bulk B = GND, 0 V)",
            ha="center", va="center", fontsize=8.8, fontweight="bold", color="#1B365D", zorder=3)

    # N+ Source (left) and N+ Drain (right)
    ax.add_patch(Rectangle((1.2, 3.85), 2.1, 0.95, fc="#FED7D7", ec="#C53030", lw=1.5, zorder=2))
    ax.text(2.25, 4.32, "N+ Source (S)\nGND (0 V)", ha="center", va="center",
            fontsize=8.2, fontweight="bold", color="#9B2C2C", zorder=3)

    ax.add_patch(Rectangle((6.7, 3.85), 2.1, 0.95, fc="#FED7D7", ec="#C53030", lw=1.5, zorder=2))
    ax.text(7.75, 4.32, "N+ Drain (D)\nSW Node", ha="center", va="center",
            fontsize=8.2, fontweight="bold", color="#9B2C2C", zorder=3)

    # Conducting channel hint
    ax.add_patch(Rectangle((3.3, 4.48), 3.4, 0.32, fc="#C6F6D5", ec="#2F855A", lw=1.0, ls="--", zorder=2))
    ax.text(5.0, 4.64, "Channel (ON when V_G = 1.8 V)", ha="center", va="center",
            fontsize=7.4, fontweight="bold", color="#22543D", zorder=3)

    # Thick Gate Oxide (1.8 V I/O)
    ax.add_patch(Rectangle((3.15, 4.80), 3.7, 0.42, fc="#FEFCBF", ec="#B7791F", lw=1.3, zorder=3))
    ax.text(5.0, 5.01, "Thick Gate Oxide (1.8 V I/O, L = 150 nm)",
            ha="center", va="center", fontsize=7.6, fontweight="bold", color="#744210", zorder=4)

    # Metal Gate
    ax.add_patch(Rectangle((3.35, 5.22), 3.3, 0.55, fc="#4A5568", ec="#1A202C", lw=1.4, zorder=3))
    ax.text(5.0, 5.49, "Gate (G): g_ls", ha="center", va="center",
            fontsize=8.6, fontweight="bold", color="white", zorder=4)

    # Terminal stems (S, G, D)
    ax.plot([2.25, 2.25], [4.80, 6.50], color="#2D3748", lw=2.0, zorder=4)
    ax.text(2.25, 6.76, "S (PGND = 0 V)", ha="center", va="center",
            fontsize=8.4, fontweight="bold", color="#2D3748")

    ax.plot([5.0, 5.0], [5.77, 6.50], color="#2D3748", lw=2.0, zorder=4)
    ax.text(5.0, 6.76, "G (0 <-> 1.8 V)", ha="center", va="center",
            fontsize=8.4, fontweight="bold", color="#2D3748")

    ax.plot([8.25, 8.25], [4.80, 6.50], color="#C53030", lw=2.0, zorder=4)
    ax.text(8.25, 6.76, "D (SW Node)", ha="center", va="center",
            fontsize=8.4, fontweight="bold", color="#C53030")

    # Parasitic capacitance badges: C_gs, C_gd (Miller!), C_oss
    ax.annotate("C_gs", xy=(3.35, 5.10), xytext=(0.75, 5.85),
                arrowprops=dict(arrowstyle="->", color="#2B6CB0", lw=1.2),
                fontsize=8.0, fontweight="bold", color="#2B6CB0",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#2B6CB0", lw=0.9))
    ax.annotate("Miller C_gd\n(swings both!)", xy=(6.65, 5.10), xytext=(5.72, 6.00),
                arrowprops=dict(arrowstyle="->", color="#D69E2E", lw=1.3),
                fontsize=7.4, fontweight="bold", color="#975A16",
                bbox=dict(boxstyle="round,pad=0.2", fc="#FFFFF0", ec="#D69E2E", lw=0.9), zorder=6)

    # Draw explicit PN Body Diode symbol between P-substrate and N+ Drain!
    dx, dy = 7.75, 3.32
    ax.plot([dx, dx], [2.95, 3.85], color="#DD6B20", lw=2.0, zorder=4)
    tri = Polygon([[dx - 0.25, dy - 0.18], [dx + 0.25, dy - 0.18], [dx, dy + 0.20]],
                  closed=True, fc="#ED8936", ec="#9C4221", lw=1.3, zorder=5)
    ax.add_patch(tri)
    ax.plot([dx - 0.26, dx + 0.26], [dy + 0.20, dy + 0.20], color="#9C4221", lw=2.0, zorder=5)
    ax.annotate("Intrinsic Body Diode\n(P-Sub -> N+ Drain)\n+ Drain Cap C_oss",
                xy=(7.45, 3.35), xytext=(4.05, 3.45),
                arrowprops=dict(arrowstyle="->", color="#C05621", lw=1.4),
                fontsize=7.8, fontweight="bold", color="#9C4221",
                bbox=dict(boxstyle="round,pad=0.24", fc="#FFFAF0", ec="#DD6B20", lw=1.0), zorder=6)

    # Bottom explanation box
    ax.add_patch(FancyBboxPatch(
        (0.45, 0.35), 9.1, 1.72, boxstyle="round,pad=0.06,rounding_size=0.14",
        fc="#FFF5F5", ec="#E53E3E", lw=1.1, zorder=2,
    ))
    ax.text(
        0.68, 1.82,
        "Why Body Diode Matters During Dead-Time (Ch00 Phase 2 & Ch01 Exp 1.3):",
        ha="left", va="center", fontsize=8.3, fontweight="bold", color="#9B2C2C",
    )
    ax.text(
        0.68, 1.02,
        "1. Normal ON/OFF (V_SW >= 0 V): P(0 V) <= N(V_SW) -> PN junction is REVERSE-biased (invisible).\n"
        "2. Dead-Time (both gates OFF): Inductor current refuses to stop and yanks V_SW down to -0.7 V!\n"
        "   Now P(0 V) > N(-0.7 V) by 0.7 V -> Body Diode turns ON to freewheel (20x higher loss than NMOS!).",
        ha="left", va="center", fontsize=7.6, color="#2D3748", linespacing=1.35,
    )

    # ---- Right Panel: Linear (Switch) vs Saturation (LDO Valve) I_D-V_DS Curve ----
    ax2 = fig.add_axes([0.555, 0.14, 0.415, 0.72])
    vds = np.linspace(0.0, 1.8, 300)

    def mos_id(v_ds, v_ov, k=1.4, lam=0.06):
        id_arr = np.zeros_like(v_ds)
        lin = v_ds < v_ov
        id_arr[lin] = k * (v_ov * v_ds[lin] - 0.5 * v_ds[lin] ** 2) * (1 + lam * v_ds[lin])
        id_arr[~lin] = 0.5 * k * (v_ov ** 2) * (1 + lam * v_ds[~lin])
        return id_arr

    # Shade Linear vs Saturation regions
    ax2.axvspan(0.0, 0.28, color="#C6F6D5", alpha=0.42, zorder=0)
    ax2.axvspan(0.65, 1.80, color="#FED7D7", alpha=0.25, zorder=0)

    for v_gs, v_ov, col, lw in [
        (1.8, 1.25, "#2F855A", 2.4),
        (1.3, 0.75, "#2B6CB0", 1.8),
        (1.0, 0.45, "#805AD5", 1.5),
    ]:
        ax2.plot(vds, mos_id(vds, v_ov), color=col, lw=lw, label=f"$V_{{GS}} = {v_gs:.1f}$ V")

    # Mark Ch01 R_on measurement point (V_ds = 50 mV)
    id_50m = mos_id(np.array([0.05]), 1.25)[0]
    ax2.scatter([0.05], [id_50m], color="#22543D", s=65, zorder=6)
    ax2.annotate(
        "Ch01 Test Point:\n$V_{DS} = 50$ mV (Linear)\nSlope $= 1 / R_{on}$",
        xy=(0.05, id_50m), xytext=(0.30, 0.22),
        arrowprops=dict(arrowstyle="->", color="#22543D", lw=1.4),
        fontsize=8.0, fontweight="bold", color="#22543D",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#2F855A", lw=1.0),
    )

    # Mark LDO operating point (Saturation: V_ds = 0.9 V)
    id_ldo = mos_id(np.array([0.90]), 0.75)[0]
    ax2.scatter([0.90], [id_ldo], color="#C53030", s=65, zorder=6)
    ax2.annotate(
        "LDO Valve (Saturation):\n$V_{DS}=0.9$ V, flat $I_D$\nBurns $P = V_{DS}\\cdot I_D$ heat!",
        xy=(0.90, id_ldo), xytext=(0.95, 0.74),
        arrowprops=dict(arrowstyle="->", color="#C53030", lw=1.4),
        fontsize=8.0, fontweight="bold", color="#9B2C2C",
        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="#C53030", lw=1.0),
    )

    ax2.text(0.14, 1.38, "LINEAR\n(Switch ON:\nTiny $R_{on}$)", ha="center", va="center",
             fontsize=8.0, fontweight="bold", color="#22543D")
    ax2.text(1.28, 1.38, "SATURATION\n(Current Valve:\nHigh $V_{DS}$ Loss)", ha="center", va="center",
             fontsize=8.0, fontweight="bold", color="#9B2C2C")

    ax2.set_xlim(0.0, 1.8)
    ax2.set_ylim(0.0, 1.54)
    ax2.set_xlabel("Drain-Source Voltage $V_{DS}$ [V]", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("Normalized Drain Current $I_D$", fontsize=9.5, fontweight="bold")
    ax2.set_title("B. Switch (Linear) vs. LDO Valve (Saturation) Regions",
                  fontsize=10.6, fontweight="bold", color="#1B365D", pad=8)
    ax2.grid(True, alpha=0.3, ls="--")
    ax2.legend(loc="upper left", bbox_to_anchor=(0.23, 0.98), fontsize=8.0, framealpha=0.92)

    out_path = CH01_FIG / "ch01_mosfet_and_body_diode_primer.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


# ============================================================================
# Figure 2 (Ch02): RC vs LC Bode, Phase Margin Step Response, Type-II Anatomy
# ============================================================================
def draw_ch02_bode_primer():
    fig = plt.figure(figsize=(14.4, 6.8), dpi=220)
    fig.patch.set_facecolor("white")
    fig.suptitle(
        "Control-Loop Primer for Digital Engineers: Bode Plots, Phase Margin & Type-II Compensation",
        fontsize=13.2, fontweight="bold", color="#122643", y=0.98,
    )

    gs = fig.add_gridspec(2, 3, left=0.055, right=0.98, top=0.89, bottom=0.10,
                          hspace=0.18, wspace=0.26, height_ratios=[1.05, 1.0])

    # ------------------------------------------------------------------
    # Panel A (Left, 2 rows): 1st-Order RC vs 2nd-Order LC Bode Plot
    # ------------------------------------------------------------------
    ax_am = fig.add_subplot(gs[0, 0])
    ax_ap = fig.add_subplot(gs[1, 0], sharex=ax_am)

    f = np.logspace(3, 7, 500)
    w = 2 * np.pi * f
    s = 1j * w

    # 1st-order RC: fp = 10 kHz (like PCMC plant!)
    fp_rc = 10e3
    H_rc = 1.0 / (1.0 + s / (2 * np.pi * fp_rc))

    # 2nd-order LC: f_LC = 156.7 kHz (exact VLSI_Shan L=120nH, Co=8.6uF), Q = 4
    f_lc = 156.7e3
    w_lc = 2 * np.pi * f_lc
    zeta_lc = 0.15
    H_lc = 1.0 / (1.0 + 2 * zeta_lc * (s / w_lc) + (s / w_lc) ** 2)

    ax_am.semilogx(f, 20 * np.log10(np.abs(H_rc)), color="#2B6CB0", lw=2.3,
                   label="1st-Order RC / PCMC\n(-20 dB/dec gentle)")
    ax_am.semilogx(f, 20 * np.log10(np.abs(H_lc)), color="#C53030", lw=2.2, ls="--",
                   label="2nd-Order LC / VMC\n(-40 dB/dec cliff!)")
    ax_am.axhline(-3.0, color="gray", ls=":", lw=0.9)
    ax_am.axvline(fp_rc, color="#2B6CB0", ls=":", lw=1.0, alpha=0.7)
    ax_am.axvline(f_lc, color="#C53030", ls=":", lw=1.0, alpha=0.7)
    ax_am.text(f_lc * 1.15, 12.5, "LC Resonance\n$f_{LC}=157$ kHz", color="#C53030",
               fontsize=7.6, fontweight="bold")
    ax_am.set_ylim(-55, 22)
    ax_am.set_ylabel("Gain [dB]", fontsize=9.0, fontweight="bold")
    ax_am.set_title("A. 1st-Order (PCMC) vs. 2nd-Order (VMC)",
                    fontsize=10.0, fontweight="bold", color="#1B365D")
    ax_am.grid(True, alpha=0.3, ls="--")
    ax_am.legend(loc="lower left", fontsize=7.5, framealpha=0.92)
    plt.setp(ax_am.get_xticklabels(), visible=False)

    ph_rc = np.rad2deg(np.angle(H_rc))
    ph_lc = np.rad2deg(np.unwrap(np.angle(H_lc)))
    ax_ap.semilogx(f, ph_rc, color="#2B6CB0", lw=2.3)
    ax_ap.semilogx(f, ph_lc, color="#C53030", lw=2.2, ls="--")
    ax_ap.axhline(-90.0, color="#2B6CB0", ls=":", lw=1.0, alpha=0.7)
    ax_ap.axhline(-180.0, color="#C53030", ls=":", lw=1.2)
    ax_ap.text(1.5e3, -82, "Max -90 deg (Safe!)", color="#2B6CB0", fontsize=7.6, fontweight="bold")
    ax_ap.text(1.5e3, -171, "-180 deg Cliff (Oscillates!)", color="#C53030", fontsize=7.6, fontweight="bold")
    ax_ap.set_ylim(-200, 15)
    ax_ap.set_yticks([0, -45, -90, -135, -180])
    ax_ap.set_ylabel("Phase Lag [deg]", fontsize=9.0, fontweight="bold")
    ax_ap.set_xlabel("Frequency [Hz]", fontsize=9.0, fontweight="bold")
    ax_ap.grid(True, alpha=0.3, ls="--")

    # ------------------------------------------------------------------
    # Panel B (Middle, full height merged): What Phase Margin Looks Like!
    # ------------------------------------------------------------------
    ax_b = fig.add_subplot(gs[:, 1])
    t = np.linspace(0.0, 16.0, 800)

    def step_resp(zeta, t_arr):
        if zeta <= 1e-4:
            return 1.0 - np.cos(t_arr)
        wd = np.sqrt(1.0 - zeta ** 2)
        phi = np.arccos(zeta)
        return 1.0 - (np.exp(-zeta * t_arr) / wd) * np.sin(wd * t_arr + phi)

    # Approximate mapping: PM ≈ 100 * zeta (for PM <= 70 deg)
    y_good = step_resp(0.75, t)   # PM ≈ 72 deg
    y_bad  = step_resp(0.14, t)   # PM ≈ 15 deg
    y_osc  = step_resp(0.0,  t)   # PM = 0 deg

    ax_b.axhline(1.0, color="black", ls=":", lw=1.0, label="Target Voltage ($V_{REF}$)")
    ax_b.plot(t, y_good, color="#2F855A", lw=2.5,
              label="PM = 72 deg (Healthy!)\nCrisp & fast, ~2% overshoot")
    ax_b.plot(t, y_bad, color="#DD6B20", lw=1.9, ls="--",
              label="PM = 15 deg (Dangerous)\nViolent ringing after step!")
    ax_b.plot(t, y_osc, color="#C53030", lw=1.4, ls=":", alpha=0.88,
              label="PM = 0 deg (Unstable)\nSustained self-oscillation!")

    ax_b.annotate(
        "Shower Analogy:\nLong pipe lag (~180 deg)\n-> hot/cold screaming loop!",
        xy=(3.14, 1.65), xytext=(6.2, 1.72),
        arrowprops=dict(arrowstyle="->", color="#C53030", lw=1.3),
        fontsize=7.8, fontweight="bold", color="#9B2C2C",
        bbox=dict(boxstyle="round,pad=0.28", fc="#FFF5F5", ec="#C53030", lw=1.0),
    )

    ax_b.set_xlim(0, 16)
    ax_b.set_ylim(-0.08, 2.15)
    ax_b.set_xlabel("Normalized Time ($\\omega_0 t$)", fontsize=9.0, fontweight="bold")
    ax_b.set_ylabel("Normalized Closed-Loop Step Response", fontsize=9.0, fontweight="bold")
    ax_b.set_title("B. Time-Domain Intuition of Phase Margin",
                   fontsize=10.0, fontweight="bold", color="#1B365D")
    ax_b.grid(True, alpha=0.3, ls="--")
    ax_b.legend(loc="lower right", fontsize=7.6, framealpha=0.94)

    # ------------------------------------------------------------------
    # Panel C (Right, 2 rows): Type-II Compensator (3-Zone Anatomy)
    # ------------------------------------------------------------------
    ax_cm = fig.add_subplot(gs[0, 2])
    ax_cp = fig.add_subplot(gs[1, 2], sharex=ax_cm)

    # Exact VLSI_Shan Type-II: gm=200uS, Rz=43k, Cz=60pF, Cp=2.5pF
    gm, Rz, Cz, Cp = 200e-6, 43e3, 60e-12, 2.5e-12
    f2 = np.logspace(2, 7.3, 600)
    s2 = 1j * 2 * np.pi * f2
    Z_comp = (1.0 + s2 * Rz * Cz) / (s2 * (Cz + Cp) * (1.0 + s2 * Rz * (Cz * Cp / (Cz + Cp))))
    G_comp = gm * Z_comp
    fz = 1.0 / (2 * np.pi * Rz * Cz)
    fp2 = 1.0 / (2 * np.pi * Rz * (Cz * Cp / (Cz + Cp)))
    fc_tgt = 214e3

    ax_cm.axvspan(1e2, fz, color="#EBF8FF", alpha=0.55)
    ax_cm.axvspan(fz, fp2, color="#F0FFF4", alpha=0.65)
    ax_cm.axvspan(fp2, 2e7, color="#FFF5F5", alpha=0.55)

    ax_cm.semilogx(f2, 20 * np.log10(np.abs(G_comp)), color="#1B365D", lw=2.4,
                   label="Type-II OTA $|G_{comp}(f)|$")
    ax_cm.axvline(fz, color="#2F855A", ls="--", lw=1.2)
    ax_cm.axvline(fp2, color="#C53030", ls="--", lw=1.2)
    ax_cm.axvline(fc_tgt, color="#805AD5", ls=":", lw=1.3)
    ax_cm.text(1.8e2, 24, "1. Integrator\n(0 DC error!)", fontsize=7.5, fontweight="bold", color="#2B6CB0")
    ax_cm.text(fc_tgt * 0.95, 31, "2. Flat $g_m R_z$\n@ $f_c$", fontsize=7.5, fontweight="bold", color="#22543D", ha="center")
    ax_cm.text(fp2 * 1.35, 30, "3. HF Roll-off\n(kills 10MHz\nripple)", fontsize=7.3, fontweight="bold", color="#9B2C2C")
    ax_cm.set_ylim(-15, 70)
    ax_cm.set_ylabel("Comp Gain [dB]", fontsize=9.0, fontweight="bold")
    ax_cm.set_title("C. How Type-II ($R_z, C_z, C_p$) Rescues PM",
                    fontsize=10.0, fontweight="bold", color="#1B365D")
    ax_cm.grid(True, alpha=0.3, ls="--")
    ax_cm.legend(loc="lower left", fontsize=7.5, framealpha=0.92)
    plt.setp(ax_cm.get_xticklabels(), visible=False)

    ph_c = np.rad2deg(np.angle(G_comp))
    ax_cp.axvspan(1e2, fz, color="#EBF8FF", alpha=0.55)
    ax_cp.axvspan(fz, fp2, color="#F0FFF4", alpha=0.65)
    ax_cp.axvspan(fp2, 2e7, color="#FFF5F5", alpha=0.55)
    ax_cp.semilogx(f2, ph_c, color="#2F855A", lw=2.4)
    ax_cp.axvline(fz, color="#2F855A", ls="--", lw=1.2)
    ax_cp.axvline(fp2, color="#C53030", ls="--", lw=1.2)
    ax_cp.axvline(fc_tgt, color="#805AD5", ls=":", lw=1.3)
    ax_cp.axhline(-90.0, color="gray", ls=":", lw=0.9)

    f_peak = np.sqrt(fz * fp2)
    ph_peak = float(np.rad2deg(np.angle(
        gm * (1 + 1j * 2 * np.pi * f_peak * Rz * Cz) /
        (1j * 2 * np.pi * f_peak * (Cz + Cp) * (1 + 1j * 2 * np.pi * f_peak * Rz * Cz * Cp / (Cz + Cp)))
    )))
    ax_cp.annotate(
        f"Phase Boost Hill!\n(lifts phase +{ph_peak + 90:.0f} deg\naround $f_c = 214$ kHz)",
        xy=(f_peak, ph_peak), xytext=(3.0e2, -45),
        arrowprops=dict(arrowstyle="->", color="#2F855A", lw=1.4),
        fontsize=7.6, fontweight="bold", color="#22543D",
        bbox=dict(boxstyle="round,pad=0.24", fc="white", ec="#2F855A", lw=1.0),
    )
    ax_cp.text(fz * 0.92, -108, "$f_z=62$k", color="#2F855A", fontsize=7.3, ha="right", fontweight="bold")
    ax_cp.text(fp2 * 1.08, -108, "$f_{p2}=1.5$M", color="#C53030", fontsize=7.3, ha="left", fontweight="bold")
    ax_cp.set_ylim(-115, -5)
    ax_cp.set_yticks([-15, -45, -75, -90])
    ax_cp.set_ylabel("Comp Phase [deg]", fontsize=9.0, fontweight="bold")
    ax_cp.set_xlabel("Frequency [Hz]", fontsize=9.0, fontweight="bold")
    ax_cp.grid(True, alpha=0.3, ls="--")

    out_path = CH02_FIG / "ch02_bode_and_type2_primer.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {out_path}")


if __name__ == "__main__":
    draw_ch01_mosfet_primer()
    draw_ch02_bode_primer()
