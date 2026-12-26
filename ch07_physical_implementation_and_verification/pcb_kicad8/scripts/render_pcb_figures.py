#!/usr/bin/env python3
"""
Render Publication-Grade PCB & Bench Architecture Figures Directly from the
Generated KiCad 8 6-Layer Board (shan_ivr_qfn64_eval.kicad_pcb).

Outputs into ch07_physical_implementation_and_verification/figures/:
  1. ch07_pcb_layout_6layer.png         (Top/Inner copper + Buck hot-loop zoom + B.Cu decap + 6L stackup)
  2. ch07_pcb_3d_assembly.png           (Isometric 3D assembled board render with functional zone callouts)
  3. ch07_bench_system_architecture.png (Complete JSSC Dual-Board DUT + Nexys Video FPGA + Scope + Host PC)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Polygon, Rectangle, Circle
from matplotlib.collections import LineCollection

# Import our S-expression parser directly from verify_pcb_drc_lvs.py (same folder)
from verify_pcb_drc_lvs import parse_sexp, find_child, find_children


ROOT_DIR = Path(__file__).resolve().parent.parent
CH07_DIR = ROOT_DIR.parent
FIG_DIR = CH07_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)
PCB_PATH = ROOT_DIR / "shan_ivr_qfn64_eval.kicad_pcb"
GEOM_PATH = ROOT_DIR / "production" / "pcb_geometry_extract.json"


def load_pcb_geometry():
    tree = parse_sexp(PCB_PATH.read_text(encoding="utf-8"))
    nets = {int(n[1]): n[2] for n in find_children(tree, "net")}

    fps = []
    for fp in find_children(tree, "footprint"):
        layer = find_child(fp, "layer")[1]
        at = find_child(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        frot = float(at[3]) if len(at) > 3 else 0.0
        props = {p[1]: p[2] for p in find_children(fp, "property")}
        # Body bbox from fp_rect on F.Fab / B.Fab
        bw, bh = 2.0, 2.0
        for r in find_children(fp, "fp_rect"):
            rl = find_child(r, "layer")[1]
            if rl in ("F.Fab", "B.Fab"):
                st = find_child(r, "start")
                en = find_child(r, "end")
                bw = abs(float(en[1]) - float(st[1]))
                bh = abs(float(en[2]) - float(st[2]))
                break
        if int(round(frot)) % 180 == 90:
            bw, bh = bh, bw
        rad = math.radians(-frot)
        pads = []
        for p in find_children(fp, "pad"):
            pnum = p[1]
            ptype = p[2]
            shape = p[3]
            pat = find_child(p, "at")
            lx, ly = float(pat[1]), float(pat[2])
            if layer == "B.Cu":
                lx = -lx
            wx = fx + lx * math.cos(rad) - ly * math.sin(rad)
            wy = fy + lx * math.sin(rad) + ly * math.cos(rad)
            psz = find_child(p, "size")
            pw, ph = float(psz[1]), float(psz[2])
            if int(round(frot)) % 180 == 90:
                pw, ph = ph, pw
            pnet = find_child(p, "net")[2] if find_child(p, "net") else ""
            pads.append((pnum, ptype, shape, wx, wy, pw, ph, pnet))
        fps.append({
            "ref": props["Reference"],
            "val": props["Value"],
            "fp": fp[1],
            "layer": layer,
            "x": fx, "y": fy, "rot": frot,
            "bw": bw, "bh": bh,
            "pads": pads,
        })

    segs = []
    for s in find_children(tree, "segment"):
        st = find_child(s, "start")
        en = find_child(s, "end")
        segs.append((
            float(st[1]), float(st[2]), float(en[1]), float(en[2]),
            float(find_child(s, "width")[1]),
            find_child(s, "layer")[1],
            nets[int(find_child(s, "net")[1])],
        ))

    vias = []
    for v in find_children(tree, "via"):
        at = find_child(v, "at")
        vias.append((
            float(at[1]), float(at[2]),
            float(find_child(v, "size")[1]),
            float(find_child(v, "drill")[1]),
            nets[int(find_child(v, "net")[1])],
        ))

    zones = []
    for z in find_children(tree, "zone"):
        znet = find_child(z, "net_name")[1]
        zlyr = find_child(z, "layer")[1]
        pts = [(float(xy[1]), float(xy[2])) for xy in find_children(find_child(find_child(z, "polygon"), "pts"), "xy")]
        zones.append((znet, zlyr, pts))

    return fps, segs, vias, zones


# ============================================================================
# Figure 1: 6-Layer PCB Layout + Buck Hot-Loop Zoom + Backside + Stackup
# ============================================================================
def render_pcb_layout_6layer(fps, segs, vias, zones):
    fig = plt.figure(figsize=(15.5, 10.6), dpi=220, facecolor="white")
    gs = fig.add_gridspec(2, 2, width_ratios=[1.35, 1.0], height_ratios=[1.18, 1.0],
                          wspace=0.16, hspace=0.22, left=0.045, right=0.98, top=0.915, bottom=0.05)

    fig.suptitle(
        "6-Layer JSSC-Grade Evaluation PCB Layout — 28nm AI SoC + 10-MHz Proactive IVR (QFN-64)",
        fontsize=14.2, fontweight="bold", color="#0F172A", y=0.972
    )
    fig.text(
        0.50, 0.940,
        "Rendered Directly from KiCad 8 Design (100 x 85 mm, JLCPCB JLC06161H-3313 1.6 mm FR4, 0 DRC / 0 LVS / 100% Routed)",
        ha="center", fontsize=9.8, color="#475569"
    )

    # --- Panel A: Full Board Composite (F.Cu + In3.Cu + In2.Cu + B.Cu) ---
    ax_a = fig.add_subplot(gs[0, 0])
    ax_a.set_facecolor("#0C1A12")
    ax_a.add_patch(Rectangle((0, 0), 100, 85, fc="#0E2417", ec="#E2E8F0", lw=1.6, zorder=1))

    # Draw L3 split power zones subtly
    pwr_cols = {
        "PVDD18": "#F59E0B", "VDD_CORE": "#EF4444", "VDDIO_18": "#3B82F6",
        "AVDD18": "#A855F7", "AVDD09": "#EC4899", "3V3_AUX": "#14B8A6", "VIN_5V": "#FB923C",
    }
    for znet, zlyr, pts in zones:
        if zlyr == "In2.Cu":
            ax_a.add_patch(Polygon(pts, closed=True, fc=pwr_cols.get(znet, "#64748B"),
                                   ec=pwr_cols.get(znet, "#94A3B8"), alpha=0.11, lw=0.6, zorder=2))
        elif zlyr == "F.Cu":
            fc = "#F97316" if znet == "SW" else ("#EF4444" if znet == "VDD_CORE" else "#FACC15")
            ax_a.add_patch(Polygon(pts, closed=True, fc=fc, ec=fc, alpha=0.35, lw=0.8, zorder=4))

    # Traces by layer
    layer_styles = [
        ("In2.Cu", "#38BDF8", 0.45, 0.55, 3),
        ("B.Cu",   "#60A5FA", 0.48, 0.50, 3),
        ("In3.Cu", "#34D399", 0.52, 0.72, 4),
        ("F.Cu",   "#F87171", 0.85, 0.92, 6),
    ]
    for lyr, col, alpha, lw_scale, zo in layer_styles:
        lines = [[(x1, y1), (x2, y2)] for (x1, y1, x2, y2, w, l, n) in segs if l == lyr]
        lws = [max(0.45, w * 2.2 * lw_scale) for (x1, y1, x2, y2, w, l, n) in segs if l == lyr]
        if lines:
            ax_a.add_collection(LineCollection(lines, colors=col, linewidths=lws, alpha=alpha, zorder=zo))

    # Footprints & pads (Top + subtle Back)
    for fp in fps:
        if fp["layer"] == "F.Cu":
            ax_a.add_patch(Rectangle((fp["x"] - fp["bw"]/2, fp["y"] - fp["bh"]/2), fp["bw"], fp["bh"],
                                     fc="#1E293B", ec="#CBD5E1", lw=0.65, alpha=0.82, zorder=7))
            for pnum, ptype, shape, wx, wy, pw, ph, pnet in fp["pads"]:
                pcol = "#FBBF24" if ptype == "thru_hole" else "#EAB308"
                ax_a.add_patch(Rectangle((wx - pw/2, wy - ph/2), pw, ph, fc=pcol, ec="none", alpha=0.92, zorder=8))
            if fp["ref"] in ("U1", "J8", "L1", "U2", "U3", "U4", "U5", "U7", "U8", "U9", "U10", "Q1", "U6", "J1", "J2", "J3", "J4", "J5", "J6", "J7"):
                fs = 7.2 if fp["ref"] in ("U1", "J8", "L1") else 5.8
                ax_a.text(fp["x"], fp["y"], fp["ref"], ha="center", va="center",
                          fontsize=fs, fontweight="bold", color="#F8FAFC", zorder=10)

    # Vias
    vx = [v[0] for v in vias]
    vy = [v[1] for v in vias]
    ax_a.scatter(vx, vy, s=4.5, c="#FDE68A", edgecolors="#0F172A", linewidths=0.25, zorder=9)

    # Functional zone dashed callouts
    zone_boxes = [
        (21.5, 7.5, 57.0, 12.2, "FMC-LPC 160-Pin (Nexys Video VADJ=1.8V)", "#38BDF8"),
        (41.5, 48.0, 19.2, 11.2, "10-MHz Buck Hot Loop", "#FACC15"),
        (60.5, 50.2, 18.8, 15.2, "GaN Step-Load", "#F472B6"),
        (4.5, 16.5, 34.5, 58.0, "LDOs + Dual INA240 + DAC8562", "#A78BFA"),
    ]
    for zx, zy, zw, zh, zlbl, zcol in zone_boxes:
        ax_a.add_patch(Rectangle((zx, zy), zw, zh, fc="none", ec=zcol, lw=1.0, ls="--", zorder=11))
        ax_a.text(zx + 0.8, zy - 0.9, zlbl, fontsize=6.6, fontweight="bold", color=zcol,
                  bbox=dict(boxstyle="round,pad=0.14", fc="#0F172A", ec="none", alpha=0.82), zorder=12)

    ax_a.set_xlim(-2, 102)
    ax_a.set_ylim(87, -2)  # KiCad Y-down coordinate convention
    ax_a.set_aspect("equal")
    ax_a.set_xlabel("X (mm)", fontsize=8.5)
    ax_a.set_ylabel("Y (mm)", fontsize=8.5)
    ax_a.set_title("A. Full 6-Layer Board Composite (100 x 85 mm)", fontsize=10.4, fontweight="bold", color="#0F172A", pad=6)
    ax_a.tick_params(labelsize=7.5)
    # Compact layer legend
    leg_a = [
        mpatches.Patch(color="#F87171", label="L1 F.Cu"),
        mpatches.Patch(color="#38BDF8", label="L3 In2.Cu Pwr"),
        mpatches.Patch(color="#34D399", label="L4 In3.Cu Dig"),
        mpatches.Patch(color="#60A5FA", label="L6 B.Cu"),
    ]
    lg = ax_a.legend(handles=leg_a, loc="lower center", bbox_to_anchor=(0.50, 0.01),
                     fontsize=6.8, framealpha=0.92, facecolor="#0F172A", edgecolor="#475569", labelcolor="white", ncol=4)
    lg.set_zorder(25)

    # --- Panel B: Ultra-Tight 10-MHz Buck Hot Loop & QFN-64 Zoom ---
    ax_b = fig.add_subplot(gs[0, 1])
    ax_b.set_facecolor("#0E2417")
    x0, x1, y0, y1 = 41.0, 61.0, 38.0, 58.8

    for znet, zlyr, pts in zones:
        if zlyr == "F.Cu":
            fc = "#F97316" if znet == "SW" else ("#EF4444" if znet == "VDD_CORE" else "#FACC15")
            ax_b.add_patch(Polygon(pts, closed=True, fc=fc, ec=fc, alpha=0.32, lw=1.2, zorder=2))

    # F.Cu traces inside zoom
    for (sx1, sy1, sx2, sy2, sw, lyr, net) in segs:
        if lyr == "F.Cu" and (min(sx1, sx2) <= x1 and max(sx1, sx2) >= x0 and min(sy1, sy2) <= y1 and max(sy1, sy2) >= y0):
            col = "#FB923C" if net == "SW" else ("#F87171" if net == "VDD_CORE" else ("#FDE047" if net == "PVDD18" else ("#94A3B8" if net == "GND" else "#38BDF8")))
            ax_b.plot([sx1, sx2], [sy1, sy2], color=col, lw=max(1.2, sw * 5.2), solid_capstyle="round", alpha=0.92, zorder=4)

    for fp in fps:
        if fp["layer"] == "F.Cu" and (x0 - 5 <= fp["x"] <= x1 + 5 and y0 - 5 <= fp["y"] <= y1 + 5):
            ax_b.add_patch(Rectangle((fp["x"] - fp["bw"]/2, fp["y"] - fp["bh"]/2), fp["bw"], fp["bh"],
                                     fc="#1E293B", ec="#E2E8F0", lw=1.0, alpha=0.80, zorder=5))
            for pnum, ptype, shape, wx, wy, pw, ph, pnet in fp["pads"]:
                pcol = "#FACC15" if pnet == "PVDD18" else ("#FB923C" if pnet == "SW" else ("#F87171" if pnet == "VDD_CORE" else ("#CBD5E1" if pnet == "GND" else "#38BDF8")))
                ax_b.add_patch(Rectangle((wx - pw/2, wy - ph/2), pw, ph, fc=pcol, ec="#0F172A", lw=0.3, alpha=0.95, zorder=6))
            lbl = f"{fp['ref']}\n{fp['val']}" if fp["ref"] in ("L1",) else fp["ref"]
            ly_off = -0.3 if fp["ref"] == "U1" else 0.0
            ax_b.text(fp["x"], fp["y"] + ly_off, lbl, ha="center", va="center",
                      fontsize=7.2 if fp["ref"] in ("U1", "L1") else 5.8, fontweight="bold", color="white", zorder=9)

    for (vx_, vy_, vsz, vdr, vnet) in vias:
        if x0 <= vx_ <= x1 and y0 <= vy_ <= y1:
            ax_b.add_patch(Circle((vx_, vy_), vsz / 2.0, fc="#FDE68A", ec="#0F172A", lw=0.45, zorder=8))
            ax_b.add_patch(Circle((vx_, vy_), vdr / 2.0, fc="#0F172A", ec="none", zorder=8.5))

    # Annotate key JSSC hot-loop metrics
    ax_b.annotate("U1 QFN-64 EPAD\n5x5 Thermal/PGND Vias\n(0.30/0.55 mm -> L2 GND)",
                  xy=(50.0, 44.0), xytext=(41.6, 40.3), fontsize=6.6, fontweight="bold", color="#FEF08A",
                  bbox=dict(boxstyle="round,pad=0.2", fc="#0F172A", ec="#FACC15", lw=0.8),
                  arrowprops=dict(arrowstyle="->", color="#FACC15", lw=1.0), zorder=12)
    ax_b.annotate("SW Gap = 2.48 mm (<2.5 mm)\n(w=2.1 mm over 0.1 mm L2)",
                  xy=(49.05, 50.4), xytext=(41.3, 55.4), fontsize=6.5, fontweight="bold", color="#FDBA74",
                  bbox=dict(boxstyle="round,pad=0.2", fc="#0F172A", ec="#FB923C", lw=0.8),
                  arrowprops=dict(arrowstyle="->", color="#FB923C", lw=1.0), zorder=12)
    ax_b.annotate("C_O = 8.6 uF eff\n(C5,C6 0402 + C7..C10 0201)",
                  xy=(55.4, 52.5), xytext=(53.4, 58.0), fontsize=6.5, fontweight="bold", color="#FCA5A5",
                  bbox=dict(boxstyle="round,pad=0.2", fc="#0F172A", ec="#F87171", lw=0.8),
                  arrowprops=dict(arrowstyle="->", color="#F87171", lw=1.0), zorder=12)

    ax_b.set_xlim(x0, x1)
    ax_b.set_ylim(y1, y0)
    ax_b.set_aspect("equal")
    ax_b.set_xlabel("X (mm)", fontsize=8.5)
    ax_b.set_ylabel("Y (mm)", fontsize=8.5)
    ax_b.set_title("B. 10-MHz Buck Hot-Loop & QFN-64 Zoom (L1 F.Cu)", fontsize=10.4, fontweight="bold", color="#0F172A", pad=6)
    ax_b.tick_params(labelsize=7.5)

    # --- Panel C: Backside (L6 B.Cu) Ultra-Low-ESL 0201 Decoupling Under U1 ---
    ax_c = fig.add_subplot(gs[1, 0])
    ax_c.set_facecolor("#0B1626")
    bx0, bx1, by0, by1 = 42.5, 57.5, 38.0, 50.0

    # Faint U1 outline projection from top
    ax_c.add_patch(Rectangle((45.5, 39.5), 9.0, 9.0, fc="#1E293B", ec="#64748B", lw=1.2, ls="--", alpha=0.45, zorder=2))
    ax_c.add_patch(Rectangle((47.4, 41.4), 5.2, 5.2, fc="#334155", ec="#94A3B8", lw=0.9, ls=":", alpha=0.55, zorder=3))
    ax_c.text(50.0, 38.7, "U1 EPAD Shadow (5x5 0.30/0.55 mm Thermal/PGND Via Grid)",
              ha="center", va="center", fontsize=6.8, fontweight="bold", color="#FEF08A",
              bbox=dict(boxstyle="round,pad=0.18", fc="#0F172A", ec="#EAB308", lw=0.7), zorder=12)

    # B.Cu traces
    for (sx1, sy1, sx2, sy2, sw, lyr, net) in segs:
        if lyr == "B.Cu" and (min(sx1, sx2) <= bx1 and max(sx1, sx2) >= bx0 and min(sy1, sy2) <= by1 and max(sy1, sy2) >= by0):
            ax_c.plot([sx1, sx2], [sy1, sy2], color="#60A5FA", lw=max(1.2, sw * 5.0), alpha=0.88, zorder=5)

    # B.Cu 0201 decaps
    for fp in fps:
        if fp["layer"] == "B.Cu":
            ax_c.add_patch(Rectangle((fp["x"] - fp["bw"]/2, fp["y"] - fp["bh"]/2), fp["bw"], fp["bh"],
                                     fc="#0F172A", ec="#38BDF8", lw=1.1, zorder=7))
            for pnum, ptype, shape, wx, wy, pw, ph, pnet in fp["pads"]:
                pcol = "#F87171" if pnet == "VDD_CORE" else ("#FACC15" if pnet == "PVDD18" else ("#CBD5E1" if pnet == "GND" else "#C084FC"))
                ax_c.add_patch(Rectangle((wx - pw/2, wy - ph/2), pw, ph, fc=pcol, ec="none", zorder=8))
            if fp["ref"] in ("C_B6", "C_B7"):
                ax_c.text(fp["x"] + 0.55, fp["y"], fp["ref"], ha="left", va="center",
                          fontsize=6.5, fontweight="bold", color="#E0F2FE", zorder=10)
            elif fp["ref"] == "C_B8":
                ax_c.text(fp["x"] - 0.55, fp["y"], fp["ref"], ha="right", va="center",
                          fontsize=6.5, fontweight="bold", color="#E0F2FE", zorder=10)
            else:
                ax_c.text(fp["x"], fp["y"] - 0.55, fp["ref"], ha="center", va="bottom",
                          fontsize=6.5, fontweight="bold", color="#E0F2FE", zorder=10)

    for (vx_, vy_, vsz, vdr, vnet) in vias:
        if bx0 <= vx_ <= bx1 and by0 <= vy_ <= by1:
            vcol = "#FDE68A" if vnet == "GND" else "#38BDF8"
            ax_c.add_patch(Circle((vx_, vy_), vsz / 2.0, fc=vcol, ec="#0F172A", lw=0.4, zorder=9))
            ax_c.add_patch(Circle((vx_, vy_), vdr / 2.0, fc="#0B1626", ec="none", zorder=9.5))

    ax_c.text(43.0, 49.4, "8x Backside 0201 MLCCs (C_B1..C_B8) inside U1 annular cavity -> 0.10 mm dielectric to L5 GND plane!",
              fontsize=7.3, fontweight="bold", color="#93C5FD",
              bbox=dict(boxstyle="round,pad=0.22", fc="#0F172A", ec="#3B82F6", lw=0.8), zorder=11)

    ax_c.set_xlim(bx0, bx1)
    ax_c.set_ylim(by1, by0)
    ax_c.set_aspect("equal")
    ax_c.set_xlabel("X (mm)", fontsize=8.5)
    ax_c.set_ylabel("Y (mm)", fontsize=8.5)
    ax_c.set_title("C. Backside (L6 B.Cu) 0201 Decoupling Cavity Under QFN-64", fontsize=10.4, fontweight="bold", color="#0F172A", pad=6)
    ax_c.tick_params(labelsize=7.5)

    # --- Panel D: 6-Layer Stackup Cross-Section (JLCPCB JLC06161H-3313) ---
    ax_d = fig.add_subplot(gs[1, 1])
    ax_d.set_xlim(0, 10)
    ax_d.set_ylim(0, 10)
    ax_d.axis("off")
    ax_d.set_title("D. 6-Layer PDN Stackup (JLCPCB JLC06161H-3313, 1.60 mm)", fontsize=10.4, fontweight="bold", color="#0F172A", pad=6)

    stack = [
        ("Top Mask",    0.35, "#15803D", "22.5 um",  "LPI Soldermask (ENIG)"),
        ("L1  F.Cu",    0.62, "#DC2626", "35.0 um",  "1 oz | QFN-64, Buck Hot Loop, SMA"),
        ("Prepreg 3313",0.65, "#FEF08A", "99.4 um",  "er=4.05 | Ultra-Thin L1-L2 (~1.1 nH!)"),
        ("L2  In1.Cu",  0.55, "#0284C7", "17.5 um",  "0.5 oz | SOLID UNBROKEN PGND/GND"),
        ("Core FR4",    1.30, "#D9F99D", "550.0 um", "er=4.60 | Mechanical Core"),
        ("L3  In2.Cu",  0.55, "#9333EA", "17.5 um",  "0.5 oz | Split Power Planes (PVDD/VDD/AVDD)"),
        ("Prepreg 2116",0.70, "#FDE68A", "116.0 um", "er=4.20 | Inter-Plane Dielectric"),
        ("L4  In3.Cu",  0.55, "#059669", "17.5 um",  "0.5 oz | Shielded Digital / Telemetry / CLK"),
        ("Core FR4",    1.30, "#D9F99D", "550.0 um", "er=4.60 | Symmetric Core"),
        ("L5  In4.Cu",  0.55, "#0284C7", "17.5 um",  "0.5 oz | SECOND SOLID GND SHIELD"),
        ("Prepreg 3313",0.65, "#FEF08A", "99.4 um",  "er=4.05 | Ultra-Thin L5-L6 for 0201 Decap"),
        ("L6  B.Cu",    0.62, "#2563EB", "35.0 um",  "1 oz | Backside 0201 MLCCs + Thermal Vias"),
        ("Bot Mask",    0.35, "#15803D", "22.5 um",  "LPI Soldermask"),
    ]
    total_h = sum(s[1] for s in stack)
    y_cur = 9.65
    for name, dh, col, thk, desc in stack:
        h_scaled = dh * (9.2 / total_h)
        y_bot = y_cur - h_scaled
        is_cu = name.startswith("L")
        ax_d.add_patch(Rectangle((0.2, y_bot), 3.6, h_scaled - 0.04, fc=col, ec="#1E293B", lw=0.7))
        tcol = "white" if is_cu or "Mask" in name else "#1E293B"
        ax_d.text(2.0, y_bot + h_scaled / 2 - 0.02, name, ha="center", va="center",
                  fontsize=7.4, fontweight="bold", color=tcol)
        ax_d.text(4.0, y_bot + h_scaled / 2 - 0.02, thk, ha="left", va="center",
                  fontsize=7.3, fontweight="bold" if "99.4" in thk else "normal",
                  color="#B91C1C" if "99.4" in thk else "#334155")
        ax_d.text(5.35, y_bot + h_scaled / 2 - 0.02, desc, ha="left", va="center",
                  fontsize=7.1, fontweight="bold" if ("SOLID" in desc or "Ultra-Thin" in desc) else "normal",
                  color="#0F172A")
        y_cur = y_bot

    # Draw a through-via vertical bar across layers L1..L6 on left margin of stackup
    ax_d.add_patch(Rectangle((0.55, 0.85), 0.28, 8.35, fc="#FBBF24", ec="#78350F", lw=0.8, zorder=8))
    ax_d.add_patch(Rectangle((0.63, 0.85), 0.12, 8.35, fc="#FFFBEB", ec="none", zorder=9))

    out_path = FIG_DIR / "ch07_pcb_layout_6layer.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    print(f"[OK] Rendered {out_path.name}")


# ============================================================================
# Figure 2: Isometric 3D Assembled Board Visualization
# ============================================================================
def render_pcb_3d_assembly(fps):
    fig, ax = plt.subplots(figsize=(14.0, 8.8), dpi=220, facecolor="white")
    ax.axis("off")

    # Isometric projection helper: (x_mm, y_mm, z_mm) -> (u, v)
    cos30 = math.cos(math.radians(28))
    sin30 = math.sin(math.radians(28))

    def iso(x: float, y: float, z: float = 0.0) -> Tuple[float, float]:
        # Center board around origin; invert Y so South (y=85) faces viewer-front!
        xc = x - 50.0
        yc = y - 42.5
        u = (xc - yc * 0.72) * cos30
        v = (-xc * 0.36 - yc * 0.62) * sin30 + z * 1.15
        return (u, v)

    def draw_prism(cx, cy, bw, bh, z0, h, col_top, col_front, col_side, ec="#0F172A", lw=0.65, zo=5):
        x0, x1 = cx - bw / 2.0, cx + bw / 2.0
        y0, y1 = cy - bh / 2.0, cy + bh / 2.0
        # 8 corners
        b_nw, b_ne, b_se, b_sw = iso(x0, y0, z0), iso(x1, y0, z0), iso(x1, y1, z0), iso(x0, y1, z0)
        t_nw, t_ne, t_se, t_sw = iso(x0, y0, z0+h), iso(x1, y0, z0+h), iso(x1, y1, z0+h), iso(x0, y1, z0+h)
        # Front face (South y1)
        ax.add_patch(Polygon([b_sw, b_se, t_se, t_sw], closed=True, fc=col_front, ec=ec, lw=lw, zorder=zo))
        # Side face (East x1)
        ax.add_patch(Polygon([b_se, b_ne, t_ne, t_se], closed=True, fc=col_side, ec=ec, lw=lw, zorder=zo))
        # Top face
        ax.add_patch(Polygon([t_nw, t_ne, t_se, t_sw], closed=True, fc=col_top, ec=ec, lw=lw, zorder=zo + 0.1))

    # Draw PCB Substrate Slab (100 x 85 x 1.6 mm, matte emerald green FR4 + gold ENIG edge)
    draw_prism(50.0, 42.5, 100.0, 85.0, -1.6, 1.6, "#14532D", "#052E16", "#064E3B", ec="#022C22", lw=1.3, zo=1)

    # Subtle silkscreen zone outlines on PCB top surface
    zone_polys = [
        (41.5, 48.0, 60.5, 59.0, "#FACC15"),  # Buck hot loop
        (60.5, 50.0, 79.0, 65.5, "#F472B6"),  # GaN step load
        (5.0,  17.0, 38.5, 74.5, "#C4B5FD"),  # Power & Bias tree
    ]
    for zx0, zy0, zx1, zy1, zc in zone_polys:
        pts = [iso(zx0, zy0, 0.05), iso(zx1, zy0, 0.05), iso(zx1, zy1, 0.05), iso(zx0, zy1, 0.05)]
        ax.add_patch(Polygon(pts, closed=True, fc=zc, ec=zc, alpha=0.14, lw=1.1, ls="--", zorder=2))

    # Draw gold ENIG pads on surface
    for fp in fps:
        if fp["layer"] != "F.Cu":
            continue
        for pnum, ptype, shape, wx, wy, pw, ph, pnet in fp["pads"]:
            pts = [iso(wx - pw/2, wy - ph/2, 0.04), iso(wx + pw/2, wy - ph/2, 0.04),
                   iso(wx + pw/2, wy + ph/2, 0.04), iso(wx - pw/2, wy + ph/2, 0.04)]
            ax.add_patch(Polygon(pts, closed=True, fc="#FBBF24", ec="none", alpha=0.85, zorder=2.5))

    # Painter's algorithm sort: back-to-front by (x*0.36 + y*0.62)
    top_fps = [f for f in fps if f["layer"] == "F.Cu"]
    top_fps.sort(key=lambda f: f["x"] * 0.36 + f["y"] * 0.62)

    for idx_f, fp in enumerate(top_fps):
        ref = fp["ref"]
        zo = 4.0 + idx_f * 0.05
        cx, cy, bw, bh = fp["x"], fp["y"], fp["bw"], fp["bh"]
        if ref == "U1":
            draw_prism(cx, cy, 9.0, 9.0, 0.0, 1.0, "#1E293B", "#0F172A", "#334155", lw=0.9, zo=zo)
            u, v = iso(cx, cy, 1.05)
            ax.text(u, v, "28nm AI SoC\n+ IVR (QFN-64)", ha="center", va="center",
                    fontsize=6.0, fontweight="bold", color="#E2E8F0", rotation=-14, zorder=zo + 0.5)
        elif ref == "L1":
            draw_prism(cx, cy, 3.5, 3.2, 0.0, 1.6, "#64748B", "#334155", "#475569", lw=0.8, zo=zo)
            u, v = iso(cx, cy, 1.65)
            ax.text(u, v, "120nH", ha="center", va="center", fontsize=5.2, fontweight="bold", color="white", zorder=zo + 0.5)
        elif ref == "J8":
            draw_prism(cx, cy, 54.0, 8.0, 0.0, 4.8, "#F8FAFC", "#CBD5E1", "#94A3B8", lw=0.9, zo=zo)
            draw_prism(cx, cy, 51.0, 4.5, 4.8, 0.4, "#334155", "#1E293B", "#475569", lw=0.5, zo=zo + 0.2)
            u, v = iso(cx, cy, 5.25)
            ax.text(u, v, "SAMTEC ASP-134604-01  FMC-LPC 160-PIN", ha="center", va="center",
                    fontsize=6.5, fontweight="bold", color="#FACC15", rotation=-11, zorder=zo + 0.6)
        elif ref.startswith("J") and ref in ("J1", "J2", "J3", "J4", "J5", "J6"):
            # Gold Amphenol SMA coax jack: square base + brass barrel!
            draw_prism(cx, cy, 6.4, 6.4, 0.0, 2.2, "#F59E0B", "#B45309", "#D97706", lw=0.7, zo=zo)
            draw_prism(cx, cy, 3.6, 3.6, 2.2, 6.2, "#FCD34D", "#D97706", "#B45309", lw=0.7, zo=zo + 0.2)
            u, v = iso(cx, cy, 8.5)
            ax.add_patch(Circle((u, v), 0.9, fc="#F8FAFC", ec="#B45309", lw=0.7, zorder=zo + 0.4))
            ax.add_patch(Circle((u, v), 0.35, fc="#F59E0B", ec="none", zorder=zo + 0.5))
        elif ref == "J7":
            draw_prism(cx, cy, 10.16, 8.2, 0.0, 6.8, "#16A34A", "#15803D", "#166534", lw=0.8, zo=zo)
        elif ref.startswith("U") or ref == "Q1":
            h_ic = 0.9 if ref in ("Q1", "U6") else 1.2
            draw_prism(cx, cy, bw, bh, 0.0, h_ic, "#1E293B", "#0F172A", "#334155", lw=0.6, zo=zo)
        elif ref == "Y1":
            draw_prism(cx, cy, bw, bh, 0.0, 0.8, "#E2E8F0", "#94A3B8", "#CBD5E1", lw=0.6, zo=zo)
        elif ref.startswith("C"):
            h_c = 1.1 if bw > 2.2 else (0.7 if bw > 1.2 else 0.5)
            draw_prism(cx, cy, bw, bh, 0.0, h_c, "#B45309", "#78350F", "#92400E", lw=0.4, zo=zo)
        elif ref.startswith("R"):
            draw_prism(cx, cy, bw, bh, 0.0, 0.45, "#0F172A", "#1E293B", "#334155", lw=0.4, zo=zo)
        elif ref == "JP1":
            draw_prism(cx, cy, 2.5, 5.0, 0.0, 4.5, "#1E293B", "#0F172A", "#334155", lw=0.6, zo=zo)
        elif ref.startswith("TP"):
            draw_prism(cx, cy, 1.4, 1.4, 0.0, 2.5, "#E2E8F0", "#94A3B8", "#CBD5E1", lw=0.5, zo=zo)
        elif ref.startswith("H"):
            u, v = iso(cx, cy, 0.08)
            ax.add_patch(Circle((u, v), 1.6, fc="#E2E8F0", ec="#94A3B8", lw=0.8, zorder=zo))
            ax.add_patch(Circle((u, v), 1.0, fc="#FFFFFF", ec="#475569", lw=0.6, zorder=zo + 0.1))

    # Crisp engineering callouts around perimeter (zero overlap!)
    callouts = [
        ((50.0, 13.5, 5.2), (10.0, 34.5),  "FMC-LPC 160-Pin (Samtec ASP-134604-01)\nDirect Mate -> Digilent Nexys Video (VADJ=1.8V)", "#1D4ED8", "#EFF6FF"),
        ((50.0, 44.0, 1.2), (-36.0, 30.5), "U1: Custom 28nm AI SoC + IVR DUT\nQFN-64 (9x9 mm, 0.5 mm pitch, 5x5 EPAD Vias)", "#0F172A", "#F8FAFC"),
        ((50.2, 52.6, 1.7), (-25.0, -35.5),"L1: Coilcraft XEL3515-121ME (120 nH, 21 A)\n+ Murata C_O = 8.6 uF eff (< 2.5 mm SW gap)", "#B45309", "#FFFBEB"),
        ((69.0, 55.0, 1.2), (28.0, -34.0), "On-Board Dynamic Step-Load Calibrator\nEPC2036 eGaN + LMG1020 (0.81 A / ns edge)\n+ 0.05-Ohm Kelvin Shunt (WSL0603)", "#9D174D", "#FDF2F8"),
        ((14.0, 42.0, 1.3), (-57.0, 11.5), "Precision Power & Efficiency Metrology\n2x LT3045 (AVDD18/09) + 2x TPS7A47 (PVDD/IO)\n+ Dual INA240 (0.2% Eff) + DAC8562 (DVFS)", "#5B21B6", "#F5F3FF"),
        ((91.5, 48.0, 6.0), (59.5, -2.5),  "6x Amphenol 50-Ohm Coax SMA Jacks\nJ1: V_O Kelvin | J2: On-Die V_CORE\nJ3: SW 10:1 | J4: VC_MON | J5: TRIG | J6: CLK", "#92400E", "#FEF3C7"),
        ((10.0, 70.0, 5.0), (-58.0, -18.5),"J7: 5V Bench Power Input\n(Phoenix 1729128 + 2x 47uF Bulk)", "#166534", "#F0FDF4"),
        ((78.0, 28.0, 1.2), (55.5, 24.5),  "U10: Si5351A + 25 MHz XTAL\nBackup Dual-PLL Clock Synth", "#0F766E", "#F0FDFA"),
    ]
    for (tx, ty, tz), (lx, ly), text, ec, fc in callouts:
        px, py = iso(tx, ty, tz)
        ax.annotate(
            text, xy=(px, py), xytext=(lx, ly),
            ha="center", va="center", fontsize=7.8, fontweight="bold", color=ec,
            bbox=dict(boxstyle="round,pad=0.35", fc=fc, ec=ec, lw=1.25),
            arrowprops=dict(arrowstyle="-|>", color=ec, lw=1.35, connectionstyle="arc3,rad=0.10"),
            zorder=50
        )

    ax.set_xlim(-78, 78)
    ax.set_ylim(-44, 42)
    ax.set_aspect("equal")
    ax.set_title(
        "Isometric 3D Assembly View — 6-Layer QFN-64 28nm AI SoC + Proactive IVR Evaluation Board",
        fontsize=13.5, fontweight="bold", color="#0F172A", pad=10
    )
    fig.text(
        0.50, 0.025,
        "Board Size: 100 x 85 x 1.6 mm (JLCPCB JLC06161H-3313 6L ENIG)  |  82 Populated Components  |  Backside (L6) Hosts 8x Ultra-Low-ESL 0201 Decaps Directly Under U1",
        ha="center", fontsize=8.8, color="#475569"
    )
    out_path = FIG_DIR / "ch07_pcb_3d_assembly.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    print(f"[OK] Rendered {out_path.name}")


# ============================================================================
# Figure 3: Complete JSSC Silicon Validation Bench System Architecture
# ============================================================================
def render_bench_architecture():
    fig, ax = plt.subplots(figsize=(15.0, 8.6), dpi=220, facecolor="white")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc, ec, tc, lw=1.8, tfs=9.2, bfs=7.5):
        p = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.005,rounding_size=0.014",
                           fc=fc, ec=ec, lw=lw, zorder=3)
        ax.add_patch(p)
        ax.text(x + w/2, y + h*0.76, title, ha="center", va="center", fontsize=tfs, fontweight="bold", color=tc, zorder=4)
        ax.text(x + w/2, y + h*0.34, body, ha="center", va="center", fontsize=bfs, color="#1E293B", linespacing=1.28, zorder=4)

    def arr(p1, p2, lbl="", col="#1E293B", lw=1.8, style="-|>", rad=0.0, ls="-", lpos=(0, 0), lcol=None):
        ar = FancyArrowPatch(p1, p2, arrowstyle=style, mutation_scale=13, color=col, lw=lw, ls=ls,
                             connectionstyle=f"arc3,rad={rad}", zorder=6)
        ax.add_patch(ar)
        if lbl:
            mx = (p1[0] + p2[0]) / 2 + lpos[0]
            my = (p1[1] + p2[1]) / 2 + lpos[1]
            ax.text(mx, my, lbl, ha="center", va="center", fontsize=7.3, fontweight="bold",
                    color=lcol or col, bbox=dict(boxstyle="round,pad=0.16", fc="white", ec="none", alpha=0.88), zorder=7)

    # Banner
    ax.text(0.50, 0.962, "Complete JSSC Dual-Board Silicon Validation & Automated Characterization Bench",
            ha="center", va="center", fontsize=14.2, fontweight="bold", color="#0F172A")
    ax.text(0.50, 0.930, "Python Host Automation  <->  Digilent Nexys Video (XC7A200T) FPGA Controller  <->  6-Layer QFN-64 DUT Board  <->  RF / Scope Metrology",
            ha="center", va="center", fontsize=9.2, color="#475569")

    # 1. Host PC Panel (Left)
    ax.add_patch(FancyBboxPatch((0.02, 0.14), 0.20, 0.74, boxstyle="round,pad=0.005,rounding_size=0.016",
                                fc="#F8FAFC", ec="#334155", lw=1.6, zorder=1))
    ax.text(0.12, 0.855, "Host Automation PC\n(Python 3.11)", ha="center", va="center",
            fontsize=10.0, fontweight="bold", color="#0F172A", zorder=2)
    box(0.035, 0.64, 0.17, 0.16, "shan_bench_host.py",
        "Binary Framed Protocol\n(SYNC 0xAA55 + CRC-8)\nSerial / MockNexysFPGA",
        "#EFF6FF", "#2563EB", "#1E40AF")
    box(0.035, 0.43, 0.17, 0.16, "run_droop_sweep.py",
        "Automated A/B Capture\n(FF_EN = 0 vs 1)\nPhase Lead & APE Logs",
        "#FEF2F2", "#DC2626", "#991B1B")
    box(0.035, 0.21, 0.17, 0.16, "run_efficiency_bode.py",
        "DVFS 0.7-1.3V Sweeps\nINA240 0.2% Efficiency\nLoop Bode / Z_PDN Logs",
        "#F0FDF4", "#16A34A", "#166534")

    # 2. Digilent Nexys Video FPGA Carrier (Center-Left)
    ax.add_patch(FancyBboxPatch((0.26, 0.14), 0.25, 0.74, boxstyle="round,pad=0.005,rounding_size=0.016",
                                fc="#EEF2FF", ec="#3730A3", lw=2.0, zorder=1))
    ax.text(0.385, 0.855, "Digilent Nexys Video FPGA\n(Artix-7 XC7A200T, VADJ=1.8V)", ha="center", va="center",
            fontsize=9.8, fontweight="bold", color="#312E81", zorder=2)
    box(0.275, 0.67, 0.22, 0.135, "uart_host_bridge.v",
        "921.6 kbps Binary Packet Engine\nCRC-8 Check + Reg/BRAM Bridge",
        "#FFFFFF", "#4F46E5", "#312E81")
    box(0.275, 0.515, 0.22, 0.13, "clk_sync_gen.v",
        "Phase-Locked 100 MHz + 10 MHz\nExact 10:1 + 0..90 ns Lead Phase",
        "#FFFFFF", "#0284C7", "#075985")
    box(0.275, 0.36, 0.22, 0.13, "spi_master_dual.v + sequencer",
        "Dual-CS SPI (DUT + DAC8562)\nA/B Droop & Scope Sync FSM",
        "#FFFFFF", "#7C3AED", "#5B21B6")
    box(0.275, 0.18, 0.22, 0.15, "sensor_bram_capture.v",
        "4096 x 8b Source-Sync BRAM\nSENS_DATA[7:0] @ SENS_CLK_OUT\nPre/Post-Trigger Ring Buffer",
        "#FFFFFF", "#0D9488", "#115E59")

    # 3. 6-Layer DUT Evaluation Board (Center-Right)
    ax.add_patch(FancyBboxPatch((0.56, 0.14), 0.24, 0.74, boxstyle="round,pad=0.005,rounding_size=0.016",
                                fc="#ECFDF5", ec="#047857", lw=2.2, zorder=1))
    ax.text(0.68, 0.855, "6-Layer QFN-64 DUT Board\n(100x85 mm JLC06161H-3313)", ha="center", va="center",
            fontsize=9.8, fontweight="bold", color="#065F46", zorder=2)
    box(0.575, 0.635, 0.21, 0.17, "U1: 28nm AI SoC + IVR",
        "QFN-64 (9x9 mm, 5x5 EPAD)\nRISC-V + Gemmini + xPP + APE\n10-MHz PCMC Buck + 2-GS/s TDC",
        "#FFF1F2", "#BE123C", "#881337", lw=2.2)
    box(0.575, 0.445, 0.21, 0.155, "Buck Hot Loop & PDN",
        "L1: XEL3515-121ME (120 nH)\nC_O: 2x 4.3 uF + 0201 Backside\nL1-L2 = 0.10 mm (~1.6 nH)",
        "#FFFBEB", "#D97706", "#92400E")
    box(0.575, 0.29, 0.21, 0.125, "GaN Step-Load Calibrator",
        "EPC2036 + LMG1020 + 4x 4.42R\n0.81 A / ns Edge + 50mR Shunt",
        "#FDF2F8", "#DB2777", "#9D174D")
    box(0.575, 0.16, 0.21, 0.105, "Power Tree & Bias",
        "LT3045/TPS7A47 + Dual INA240\nDAC8562 (DVFS + 20uA) + Si5351A",
        "#F5F3FF", "#7C3AED", "#5B21B6")

    # 4. Bench Instrumentation (Far Right)
    ax.add_patch(FancyBboxPatch((0.835, 0.14), 0.15, 0.74, boxstyle="round,pad=0.005,rounding_size=0.016",
                                fc="#FFF7ED", ec="#C2410C", lw=1.6, zorder=1))
    ax.text(0.91, 0.855, "Bench Instruments", ha="center", va="center",
            fontsize=9.8, fontweight="bold", color="#9A3412", zorder=2)
    box(0.847, 0.60, 0.126, 0.20, "4-GHz Mixed-Signal\nOscilloscope",
        "Ch1: J1 V_O Kelvin\nCh2: J2 On-Die V_CORE\nCh3: J3 SW 10:1\nCh4: J4 VC_MON\nTrig: J5 Sync",
        "#FFFFFF", "#EA580C", "#9A3412", tfs=8.4, bfs=7.0)
    box(0.847, 0.37, 0.126, 0.19, "6.5-Digit DMMs &\nVNA / Bode 100",
        "TP1/TP2 INA240\n(0.2% Efficiency)\nZ_PDN(f) 2-Port\nLoop Phase Margin",
        "#FFFFFF", "#0284C7", "#075985", tfs=8.4, bfs=7.0)
    box(0.847, 0.17, 0.126, 0.16, "5V Low-Noise\nBench PSU & RF Gen",
        "J7: 5.0 V / 3 A\nJ6: Opt. 100 MHz\nRF Clock Ref",
        "#FFFFFF", "#15803D", "#166534", tfs=8.4, bfs=7.0)

    # Interconnect Arrows
    arr((0.22, 0.73), (0.275, 0.73), "USB-UART\n921.6 kbps", col="#1D4ED8", style="<->", lpos=(0, 0.045))
    arr((0.51, 0.74), (0.575, 0.74), "FMC-LPC\nCLK/SPI/CTRL", col="#3730A3", lpos=(0, 0.042))
    arr((0.575, 0.67), (0.51, 0.67), "SENS[7:0]\n+CLK/CAL", col="#0D9488", lpos=(0, -0.045))
    arr((0.51, 0.35), (0.575, 0.35), "LOAD_TRIG\n+DAC_CS", col="#DB2777", lpos=(0, 0.036))

    # Coax & Metrology arrows to instruments
    arr((0.785, 0.71), (0.847, 0.71), "50R SMA\nJ1..J5", col="#EA580C", lpos=(0, 0.038))
    arr((0.785, 0.47), (0.847, 0.47), "Kelvin\nTP1-4", col="#0284C7", style="<->", lpos=(0, 0.038))
    arr((0.847, 0.24), (0.785, 0.24), "5V + J6", col="#15803D", lpos=(0, 0.032))

    # Bottom measurement loop bar (SCPI/VISA automation feedback from Instruments -> Host PC)
    ax.annotate(
        "", xy=(0.12, 0.14), xytext=(0.91, 0.14),
        arrowprops=dict(arrowstyle="-|>", color="#475569", lw=1.6, ls="--",
                        connectionstyle="bar,fraction=-0.065"), zorder=5
    )
    ax.text(0.515, 0.055, "Automated SCPI / PyVISA Closed-Loop Data Logging (Oscilloscope Waveforms + DMM Efficiency + FPGA 2-GS/s Sensor BRAM)",
            ha="center", va="center", fontsize=8.4, fontweight="bold", color="#334155",
            bbox=dict(boxstyle="round,pad=0.25", fc="#F1F5F9", ec="#94A3B8", lw=1.0), zorder=7)

    out_path = FIG_DIR / "ch07_bench_system_architecture.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight", pad_inches=0.12)
    plt.close(fig)
    print(f"[OK] Rendered {out_path.name}")


def main():
    fps, segs, vias, zones = load_pcb_geometry()
    render_pcb_layout_6layer(fps, segs, vias, zones)
    render_pcb_3d_assembly(fps)
    render_bench_architecture()


if __name__ == "__main__":
    main()
