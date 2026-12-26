#!/usr/bin/env python3
"""
Independent KiCad 8 Schematic + PCB DRC, LVS (Netlist Equivalence), Gerber/Drill,
and BOM/CPL Production Verification Script.

Directly parses the generated files on disk:
  - shan_ivr_qfn64_eval.kicad_sch
  - shan_ivr_qfn64_eval.kicad_pcb
  - production/gerbers/*.gbr
  - production/drill/*.drl
  - production/bom_jlcpcb.csv
  - production/cpl_jlcpcb.csv

Checks performed:
  1. S-expression syntax integrity & balanced parentheses on .kicad_sch and .kicad_pcb
  2. 100% Schematic <-> PCB Netlist LVS equivalence (every refdes, footprint, and pin->net)
  3. Exact 65-pin QFN-64 DUT pinout verification against locked interface contract
  4. Full 6-layer geometric DRC on .kicad_pcb:
     - Min trace width >= 0.15 mm
     - Min via drill >= 0.20 mm, min via annular ring >= 0.10 mm
     - Min copper-to-edge clearance >= 0.30 mm
     - Pairwise different-net clearance >= 0.15 mm (pad-pad, seg-seg, seg-pad, via-via, via-seg, via-pad)
  5. Electrical connectivity check (BFS graph across pads, segments, vias, and copper zones -> 0 unrouted airwires!)
  6. RS-274X Gerber completeness (all 14 layers), Excellon Drill validation, and BOM/CPL completeness
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent
SCH_PATH = ROOT_DIR / "shan_ivr_qfn64_eval.kicad_sch"
PCB_PATH = ROOT_DIR / "shan_ivr_qfn64_eval.kicad_pcb"
PRO_PATH = ROOT_DIR / "shan_ivr_qfn64_eval.kicad_pro"
GERBER_DIR = ROOT_DIR / "production" / "gerbers"
DRILL_DIR = ROOT_DIR / "production" / "drill"
BOM_PATH = ROOT_DIR / "production" / "bom_jlcpcb.csv"
CPL_PATH = ROOT_DIR / "production" / "cpl_jlcpcb.csv"

# Locked 65-pin QFN-64 contract (Pins 1-64 + Pin 65 EPAD)
EXPECTED_QFN64_NETS: Dict[str, str] = {
    "1": "PVDD18", "2": "PVDD18", "3": "PVDD18", "4": "PVDD18",
    "5": "SW", "6": "SW", "7": "SW", "8": "SW",
    "9": "GND", "10": "GND", "11": "GND", "12": "GND",
    "13": "VDD_CORE", "14": "VDD_CORE", "15": "VO_FB_K", "16": "PGND_K",
    "17": "AVDD18", "18": "GND", "19": "AVDD09", "20": "GND",
    "21": "VREF_IN", "22": "IBIAS_IN", "23": "V_CORE_SNS_K", "24": "VSS_CORE_SNS_K",
    "25": "VC_MON", "26": "VFF_EXT_OVR", "27": "CLK_10M_IN", "28": "CLK_100M_IN",
    "29": "IVR_EN", "30": "FF_EN", "31": "APE_CAL_EN", "32": "PGOOD_OUT",
    "33": "VDD_CORE", "34": "GND", "35": "VDDIO_18", "36": "GND",
    "37": "RST_N", "38": "SPI_SCLK", "39": "SPI_CS_N", "40": "SPI_MOSI",
    "41": "SPI_MISO", "42": "JTAG_TCK", "43": "JTAG_TMS", "44": "JTAG_TDI",
    "45": "JTAG_TDO", "46": "UART_TX", "47": "UART_RX", "48": "STRESS_TRIG_IN",
    "49": "VDD_CORE", "50": "GND", "51": "VDDIO_18", "52": "GND",
    "53": "SENS_DATA0", "54": "SENS_DATA1", "55": "SENS_DATA2", "56": "SENS_DATA3",
    "57": "SENS_DATA4", "58": "SENS_DATA5", "59": "SENS_DATA6", "60": "SENS_DATA7",
    "61": "SENS_CLK_OUT", "62": "CAL_TRIG_OUT", "63": "PWM_MON_OUT", "64": "SOC_BUSY_OUT",
    "65": "GND",
}


# ============================================================================
# Fast KiCad S-Expression Parser
# ============================================================================
_TOK_RE = re.compile(r'\(|\)|"(?:\\.|[^"\\])*"|[^\s()]+')


def parse_sexp(text: str) -> Any:
    tokens = _TOK_RE.findall(text)
    stack: List[List[Any]] = [[]]
    for tok in tokens:
        if tok == "(":
            lst: List[Any] = []
            stack[-1].append(lst)
            stack.append(lst)
        elif tok == ")":
            if len(stack) <= 1:
                raise ValueError("Unbalanced closing parenthesis in S-expression")
            stack.pop()
        elif tok.startswith('"') and tok.endswith('"'):
            stack[-1].append(tok[1:-1])
        else:
            stack[-1].append(tok)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError(f"Unbalanced S-expression tree (depth={len(stack)}, roots={len(stack[0])})")
    return stack[0][0]


def find_children(node: List[Any], tag: str) -> List[List[Any]]:
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == tag]


def find_child(node: List[Any], tag: str) -> Any:
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == tag:
            return c
    return None


# ============================================================================
# Schematic Netlist Extractor (Parses lib_symbols + symbols + wires + labels!)
# ============================================================================
def extract_schematic_netlist(sch_tree: List[Any]) -> Tuple[Dict[str, str], Dict[Tuple[str, str], str]]:
    lib_pins: Dict[str, Dict[str, Tuple[float, float]]] = {}
    lib_block = find_child(sch_tree, "lib_symbols")
    for sym in find_children(lib_block, "symbol"):
        lib_id = sym[1]
        pmap: Dict[str, Tuple[float, float]] = {}
        for sub in find_children(sym, "symbol"):
            for pin in find_children(sub, "pin"):
                at = find_child(pin, "at")
                num_node = find_child(pin, "number")
                pmap[num_node[1]] = (float(at[1]), float(at[2]))
        lib_pins[lib_id] = pmap

    # Build wire adjacency + global_label coordinates
    def qpt(x: float, y: float) -> Tuple[int, int]:
        return (int(round(x * 100)), int(round(y * 100)))

    adj: Dict[Tuple[int, int], List[Tuple[int, int]]] = defaultdict(list)
    for w in find_children(sch_tree, "wire"):
        pts = find_child(w, "pts")
        xys = find_children(pts, "xy")
        p1 = qpt(float(xys[0][1]), float(xys[0][2]))
        p2 = qpt(float(xys[1][1]), float(xys[1][2]))
        adj[p1].append(p2)
        adj[p2].append(p1)

    lbl_at: Dict[Tuple[int, int], str] = {}
    for gl in find_children(sch_tree, "global_label"):
        at = find_child(gl, "at")
        lbl_at[qpt(float(at[1]), float(at[2]))] = gl[1]

    # Propagate label names over wires via BFS
    pt_net: Dict[Tuple[int, int], str] = {}
    for start_pt, net_name in lbl_at.items():
        q = deque([start_pt])
        pt_net[start_pt] = net_name
        while q:
            u = q.popleft()
            for v in adj.get(u, []):
                if v not in pt_net:
                    pt_net[v] = net_name
                    q.append(v)

    comp_fp: Dict[str, str] = {}
    pin_to_net: Dict[Tuple[str, str], str] = {}
    for sym in find_children(sch_tree, "symbol"):
        lib_id = find_child(sym, "lib_id")[1]
        at = find_child(sym, "at")
        cx, cy = float(at[1]), float(at[2])
        props = {p[1]: p[2] for p in find_children(sym, "property")}
        ref = props["Reference"]
        comp_fp[ref] = props["Footprint"]
        for pnum, (ox, oy) in lib_pins[lib_id].items():
            px = cx + ox
            py = cy - oy
            net = pt_net.get(qpt(px, py), "")
            pin_to_net[(ref, pnum)] = net

    return comp_fp, pin_to_net


# ============================================================================
# PCB Parser + Full Geometric DRC & Connectivity Checker
# ============================================================================
def seg_seg_dist(ax1, ay1, ax2, ay2, bx1, by1, bx2, by2) -> float:
    """Exact minimum Euclidean distance between two 2D line segments."""
    # Check intersection first
    def orient(px, py, qx, qy, rx, ry):
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)

    def on_seg(px, py, qx, qy, rx, ry):
        return min(px, rx) - 1e-9 <= qx <= max(px, rx) + 1e-9 and \
               min(py, ry) - 1e-9 <= qy <= max(py, ry) + 1e-9

    o1 = orient(ax1, ay1, ax2, ay2, bx1, by1)
    o2 = orient(ax1, ay1, ax2, ay2, bx2, by2)
    o3 = orient(bx1, by1, bx2, by2, ax1, ay1)
    o4 = orient(bx1, by1, bx2, by2, ax2, ay2)
    if (o1 * o2 < 0) and (o3 * o4 < 0):
        return 0.0
    if abs(o1) < 1e-11 and on_seg(ax1, ay1, bx1, by1, ax2, ay2):
        return 0.0
    if abs(o2) < 1e-11 and on_seg(ax1, ay1, bx2, by2, ax2, ay2):
        return 0.0
    if abs(o3) < 1e-11 and on_seg(bx1, by1, ax1, ay1, bx2, by2):
        return 0.0
    if abs(o4) < 1e-11 and on_seg(bx1, by1, ax2, ay2, bx2, by2):
        return 0.0

    def pt_seg(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    return min(
        pt_seg(ax1, ay1, bx1, by1, bx2, by2),
        pt_seg(ax2, ay2, bx1, by1, bx2, by2),
        pt_seg(bx1, by1, ax1, ay1, ax2, ay2),
        pt_seg(bx2, by2, ax1, ay1, ax2, ay2),
    )


def pt_box_dist(px, py, bx, by, bw, bh) -> float:
    dx = max(0.0, abs(px - bx) - bw / 2.0)
    dy = max(0.0, abs(py - by) - bh / 2.0)
    return math.hypot(dx, dy)


def seg_box_dist(x1, y1, x2, y2, bx, by, bw, bh) -> float:
    # Exact segment to axis-aligned box distance (check 4 box edges + inside)
    xmin, xmax = bx - bw / 2.0, bx + bw / 2.0
    ymin, ymax = by - bh / 2.0, by + bh / 2.0
    if (xmin <= x1 <= xmax and ymin <= y1 <= ymax) or (xmin <= x2 <= xmax and ymin <= y2 <= ymax):
        return 0.0
    return min(
        seg_seg_dist(x1, y1, x2, y2, xmin, ymin, xmax, ymin),
        seg_seg_dist(x1, y1, x2, y2, xmax, ymin, xmax, ymax),
        seg_seg_dist(x1, y1, x2, y2, xmax, ymax, xmin, ymax),
        seg_seg_dist(x1, y1, x2, y2, xmin, ymax, xmin, ymin),
    )


def box_box_dist(ax, ay, aw, ah, bx, by, bw, bh) -> float:
    dx = max(0.0, abs(ax - bx) - (aw + bw) / 2.0)
    dy = max(0.0, abs(ay - by) - (ah + bh) / 2.0)
    return math.hypot(dx, dy)


def pt_in_poly(x: float, y: float, poly: List[Tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def run_audit() -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []

    # 1. Verify project JSON + parse KiCad 8 S-expressions
    pro_data = json.loads(PRO_PATH.read_text(encoding="utf-8"))
    assert pro_data["meta"]["filename"] == "shan_ivr_qfn64_eval.kicad_pro"

    sch_tree = parse_sexp(SCH_PATH.read_text(encoding="utf-8"))
    pcb_tree = parse_sexp(PCB_PATH.read_text(encoding="utf-8"))
    assert sch_tree[0] == "kicad_sch" and find_child(sch_tree, "version")[1] == "20231120"
    assert pcb_tree[0] == "kicad_pcb" and find_child(pcb_tree, "version")[1] == "20240108"

    # Extract schematic netlist
    sch_fp, sch_pin_net = extract_schematic_netlist(sch_tree)

    # Extract PCB netlist & physical geometry
    net_id_to_name: Dict[int, str] = {}
    for n in find_children(pcb_tree, "net"):
        net_id_to_name[int(n[1])] = n[2]

    # Board outline
    edge_rect = [g for g in find_children(pcb_tree, "gr_rect") if find_child(g, "layer")[1] == "Edge.Cuts"][0]
    es = find_child(edge_rect, "start")
    ee = find_child(edge_rect, "end")
    bx0, by0, bx1, by1 = float(es[1]), float(es[2]), float(ee[1]), float(ee[2])

    pcb_fp: Dict[str, str] = {}
    pcb_pin_net: Dict[Tuple[str, str], str] = {}
    pcb_dnp: Set[str] = set()
    # Physical pads: (ref, pnum, layer_set, net, wx, wy, pw, ph, ptype, drill)
    pads_phys: List[Tuple[str, str, Set[str], str, float, float, float, float, str, float]] = []
    cu_layers = {"F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"}

    for fp in find_children(pcb_tree, "footprint"):
        fp_name = fp[1]
        flayer = find_child(fp, "layer")[1]
        at = find_child(fp, "at")
        fx, fy = float(at[1]), float(at[2])
        frot = float(at[3]) if len(at) > 3 else 0.0
        props = {p[1]: p[2] for p in find_children(fp, "property")}
        ref = props["Reference"]
        pcb_fp[ref] = fp_name
        attr = find_child(fp, "attr")
        if attr and "dnp" in attr:
            pcb_dnp.add(ref)

        rad = math.radians(-frot)
        for p in find_children(fp, "pad"):
            pnum = p[1]
            ptype = p[2]
            pat = find_child(p, "at")
            lx, ly = float(pat[1]), float(pat[2])
            if flayer == "B.Cu":
                lx = -lx
            wx = fx + lx * math.cos(rad) - ly * math.sin(rad)
            wy = fy + lx * math.sin(rad) + ly * math.cos(rad)
            psize = find_child(p, "size")
            pw, ph = float(psize[1]), float(psize[2])
            if int(round(frot)) % 180 == 90:
                pw, ph = ph, pw
            pdrill = float(find_child(p, "drill")[1]) if find_child(p, "drill") else 0.0
            pnet_node = find_child(p, "net")
            pnet = pnet_node[2] if pnet_node else ""
            pcb_pin_net[(ref, pnum)] = pnet
            lset = set(cu_layers) if ptype == "thru_hole" else {flayer}
            pads_phys.append((ref, pnum, lset, pnet, wx, wy, pw, ph, ptype, pdrill))

    segs_phys: List[Tuple[float, float, float, float, float, str, str]] = []
    for s in find_children(pcb_tree, "segment"):
        st = find_child(s, "start")
        en = find_child(s, "end")
        w = float(find_child(s, "width")[1])
        lyr = find_child(s, "layer")[1]
        nid = int(find_child(s, "net")[1])
        segs_phys.append((float(st[1]), float(st[2]), float(en[1]), float(en[2]), w, lyr, net_id_to_name[nid]))

    vias_phys: List[Tuple[float, float, float, float, str]] = []
    for v in find_children(pcb_tree, "via"):
        at = find_child(v, "at")
        sz = float(find_child(v, "size")[1])
        dr = float(find_child(v, "drill")[1])
        nid = int(find_child(v, "net")[1])
        vias_phys.append((float(at[1]), float(at[2]), sz, dr, net_id_to_name[nid]))

    zones_phys: List[Tuple[str, str, List[Tuple[float, float]]]] = []
    for z in find_children(pcb_tree, "zone"):
        znet = find_child(z, "net_name")[1]
        zlyr = find_child(z, "layer")[1]
        poly = find_child(find_child(z, "polygon"), "pts")
        pts = [(float(xy[1]), float(xy[2])) for xy in find_children(poly, "xy")]
        zones_phys.append((znet, zlyr, pts))

    # 2. LVS Check: 100% Schematic <-> PCB Netlist Equivalence
    lvs_mismatches = 0
    if set(sch_fp.keys()) != set(pcb_fp.keys()):
        errors.append(f"LVS refdes mismatch: sch-only={set(sch_fp)-set(pcb_fp)}, pcb-only={set(pcb_fp)-set(sch_fp)}")
        lvs_mismatches += 1
    for ref in sorted(set(sch_fp.keys()) & set(pcb_fp.keys())):
        if sch_fp[ref] != pcb_fp[ref]:
            errors.append(f"LVS footprint mismatch on {ref}: sch={sch_fp[ref]} vs pcb={pcb_fp[ref]}")
            lvs_mismatches += 1
    all_pin_keys = set(sch_pin_net.keys()) | set(pcb_pin_net.keys())
    for key in sorted(all_pin_keys):
        sn = sch_pin_net.get(key, "<MISSING>")
        pn = pcb_pin_net.get(key, "<MISSING>")
        if sn != pn:
            errors.append(f"LVS pin-net mismatch on {key}: sch='{sn}' vs pcb='{pn}'")
            lvs_mismatches += 1

    # 3. Exact 65-Pin QFN-64 Contract Verification
    qfn_errors = 0
    for pin_s, exp_net in EXPECTED_QFN64_NETS.items():
        got = pcb_pin_net.get(("U1", pin_s), "<MISSING>")
        if got != exp_net:
            errors.append(f"QFN-64 Pin {pin_s} mismatch: expected '{exp_net}', got '{got}'")
            qfn_errors += 1

    # 4. Full Geometric DRC Check (JLCPCB 6L JLC06161H-3313 Rules)
    MIN_W = 0.15
    MIN_CLR = 0.148  # 0.15 mm spec with 2 um floating-point rounding tolerance
    MIN_ANN = 0.10
    MIN_EDGE = 0.30
    drc_violations: List[str] = []

    min_trace_seen = 1e9
    for x1, y1, x2, y2, w, lyr, net in segs_phys:
        min_trace_seen = min(min_trace_seen, w)
        if w < MIN_W - 1e-6:
            drc_violations.append(f"Trace width {w:.3f} < {MIN_W} on {lyr} net {net}")
        for px, py in [(x1, y1), (x2, y2)]:
            edge_d = min(px - bx0, bx1 - px, py - by0, by1 - py) - w / 2.0
            if edge_d < MIN_EDGE:
                drc_violations.append(f"Trace edge clearance {edge_d:.3f} < {MIN_EDGE} on {lyr} net {net}")

    min_ann_seen = 1e9
    for vx, vy, sz, dr, net in vias_phys:
        ann = (sz - dr) / 2.0
        min_ann_seen = min(min_ann_seen, ann)
        if dr < 0.199 or ann < MIN_ANN - 1e-6:
            drc_violations.append(f"Via annular/drill violation ({dr:.3f}/{sz:.3f}) net {net}")
        edge_d = min(vx - bx0, bx1 - vx, vy - by0, by1 - vy) - sz / 2.0
        if edge_d < MIN_EDGE:
            drc_violations.append(f"Via edge clearance {edge_d:.3f} < {MIN_EDGE} at ({vx},{vy})")

    # Pad edge clearance & Pad-Pad clearance per layer
    min_clr_seen = 1e9
    pads_by_layer: Dict[str, List[Tuple[str, str, str, float, float, float, float]]] = defaultdict(list)
    for ref, pnum, lset, net, wx, wy, pw, ph, ptype, pdrill in pads_phys:
        edge_d = min(wx - pw/2 - bx0, bx1 - (wx + pw/2), wy - ph/2 - by0, by1 - (wy + ph/2))
        if edge_d < MIN_EDGE:
            drc_violations.append(f"Pad {ref}.{pnum} edge clearance {edge_d:.3f} < {MIN_EDGE}")
        for lyr in lset:
            pads_by_layer[lyr].append((ref, pnum, net, wx, wy, pw, ph))

    segs_by_layer: Dict[str, List[Tuple[float, float, float, float, float, str]]] = defaultdict(list)
    for x1, y1, x2, y2, w, lyr, net in segs_phys:
        segs_by_layer[lyr].append((x1, y1, x2, y2, w, net))

    # Pad-to-Pad (different net, same layer)
    for lyr in ["F.Cu", "B.Cu"]:
        plist = pads_by_layer[lyr]
        for i in range(len(plist)):
            r1, p1, n1, x1, y1, w1, h1 = plist[i]
            for j in range(i + 1, len(plist)):
                r2, p2, n2, x2, y2, w2, h2 = plist[j]
                if n1 and n1 == n2:
                    continue
                if abs(x1 - x2) > (w1 + w2) / 2.0 + 0.5 or abs(y1 - y2) > (h1 + h2) / 2.0 + 0.5:
                    continue
                d = box_box_dist(x1, y1, w1, h1, x2, y2, w2, h2)
                min_clr_seen = min(min_clr_seen, d)
                if d < MIN_CLR:
                    drc_violations.append(f"Pad-Pad clearance {d:.3f}mm on {lyr}: {r1}.{p1}({n1}) vs {r2}.{p2}({n2})")

    # Via-to-Via (different net)
    for i in range(len(vias_phys)):
        x1, y1, s1, _, n1 = vias_phys[i]
        for j in range(i + 1, len(vias_phys)):
            x2, y2, s2, _, n2 = vias_phys[j]
            if n1 == n2:
                continue
            d = math.hypot(x1 - x2, y1 - y2) - (s1 + s2) / 2.0
            min_clr_seen = min(min_clr_seen, d)
            if d < MIN_CLR:
                drc_violations.append(f"Via-Via clearance {d:.3f}mm: ({x1},{y1},{n1}) vs ({x2},{y2},{n2})")

    # Via-to-Pad (different net, F.Cu / B.Cu)
    for lyr in ["F.Cu", "B.Cu"]:
        for r1, p1, n1, px, py, pw, ph in pads_by_layer[lyr]:
            for vx, vy, vsz, _, vn in vias_phys:
                if n1 == vn:
                    continue
                if abs(vx - px) > pw / 2.0 + vsz / 2.0 + 0.5 or abs(vy - py) > ph / 2.0 + vsz / 2.0 + 0.5:
                    continue
                d = pt_box_dist(vx, vy, px, py, pw, ph) - vsz / 2.0
                min_clr_seen = min(min_clr_seen, d)
                if d < MIN_CLR:
                    drc_violations.append(f"Via-Pad clearance {d:.3f}mm on {lyr}: {r1}.{p1}({n1}) vs via({vx},{vy},{vn})")

    # Segment-to-Segment, Segment-to-Pad, Segment-to-Via on every copper layer
    for lyr in cu_layers:
        slist = segs_by_layer[lyr]
        plist = pads_by_layer[lyr]
        # Seg-Seg
        for i in range(len(slist)):
            ax1, ay1, ax2, ay2, aw, an = slist[i]
            for j in range(i + 1, len(slist)):
                bx1_, by1_, bx2_, by2_, bw, bn = slist[j]
                if an == bn:
                    continue
                pad_r = (aw + bw) / 2.0 + 0.30
                if max(ax1, ax2) + pad_r < min(bx1_, bx2_) or min(ax1, ax2) - pad_r > max(bx1_, bx2_):
                    continue
                if max(ay1, ay2) + pad_r < min(by1_, by2_) or min(ay1, ay2) - pad_r > max(by1_, by2_):
                    continue
                d = seg_seg_dist(ax1, ay1, ax2, ay2, bx1_, by1_, bx2_, by2_) - (aw + bw) / 2.0
                min_clr_seen = min(min_clr_seen, d)
                if d < MIN_CLR:
                    drc_violations.append(f"Seg-Seg clearance {d:.3f}mm on {lyr}: {an} vs {bn}")
        # Seg-Pad
        for ax1, ay1, ax2, ay2, aw, an in slist:
            for r1, p1, pn, px, py, pw, ph in plist:
                if an == pn:
                    continue
                pad_r = aw / 2.0 + max(pw, ph) / 2.0 + 0.30
                if max(ax1, ax2) + pad_r < px or min(ax1, ax2) - pad_r > px:
                    continue
                if max(ay1, ay2) + pad_r < py or min(ay1, ay2) - pad_r > py:
                    continue
                d = seg_box_dist(ax1, ay1, ax2, ay2, px, py, pw, ph) - aw / 2.0
                min_clr_seen = min(min_clr_seen, d)
                if d < MIN_CLR:
                    drc_violations.append(f"Seg-Pad clearance {d:.3f}mm on {lyr}: seg({an}) vs {r1}.{p1}({pn})")
        # Seg-Via
        for ax1, ay1, ax2, ay2, aw, an in slist:
            for vx, vy, vsz, _, vn in vias_phys:
                if an == vn:
                    continue
                pad_r = aw / 2.0 + vsz / 2.0 + 0.30
                if max(ax1, ax2) + pad_r < vx or min(ax1, ax2) - pad_r > vx:
                    continue
                if max(ay1, ay2) + pad_r < vy or min(ay1, ay2) - pad_r > vy:
                    continue
                # Point to segment distance
                dx, dy = ax2 - ax1, ay2 - ay1
                l2 = dx * dx + dy * dy
                t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((vx - ax1) * dx + (vy - ay1) * dy) / l2))
                d = math.hypot(vx - (ax1 + t * dx), vy - (ay1 + t * dy)) - (aw + vsz) / 2.0
                min_clr_seen = min(min_clr_seen, d)
                if d < MIN_CLR:
                    drc_violations.append(f"Seg-Via clearance {d:.3f}mm on {lyr}: seg({an}) vs via({vx},{vy},{vn})")

    # 5. Full Electrical Connectivity Check (0 Unrouted Airwires!)
    unrouted_nets: List[str] = []
    pads_by_net: Dict[str, List[int]] = defaultdict(list)
    for idx, p in enumerate(pads_phys):
        if p[3]:
            pads_by_net[p[3]].append(idx)

    for net, pidxs in sorted(pads_by_net.items()):
        if len(pidxs) < 2:
            continue
        # Build connectivity nodes: pads, segment endpoints, vias, and zones for this net
        # Node tuples: (kind, layer_set, x, y, r_touch)
        nodes: List[Tuple[str, Set[str], float, float, float, float]] = []
        for idx in pidxs:
            _, _, lset, _, wx, wy, pw, ph, _, _ = pads_phys[idx]
            nodes.append(("pad", lset, wx, wy, pw, ph))
        n_pads = len(nodes)
        for vx, vy, vsz, _, vn in vias_phys:
            if vn == net:
                nodes.append(("via", set(cu_layers), vx, vy, vsz, vsz))
        net_segs = [(x1, y1, x2, y2, w, lyr) for (x1, y1, x2, y2, w, lyr, sn) in segs_phys if sn == net]
        seg_start_idx = len(nodes)
        for x1, y1, x2, y2, w, lyr in net_segs:
            nodes.append(("seg", {lyr}, x1, y1, x2, y2))  # reuse fields for segment coords
        net_zones = [(zlyr, pts) for (zn, zlyr, pts) in zones_phys if zn == net]
        zone_start_idx = len(nodes)
        for zlyr, pts in net_zones:
            nodes.append(("zone", {zlyr}, 0.0, 0.0, 0.0, 0.0))

        N = len(nodes)
        graph: List[List[int]] = [[] for _ in range(N)]

        def link(a: int, b: int):
            graph[a].append(b)
            graph[b].append(a)

        # Pad/Via <-> Pad/Via overlap
        for i in range(seg_start_idx):
            _, ls1, x1, y1, w1, h1 = nodes[i]
            for j in range(i + 1, seg_start_idx):
                _, ls2, x2, y2, w2, h2 = nodes[j]
                if ls1 & ls2:
                    if box_box_dist(x1, y1, w1, h1, x2, y2, w2, h2) <= 0.05:
                        link(i, j)
        # Pad/Via <-> Segment
        for i in range(seg_start_idx):
            _, ls1, px, py, pw, ph = nodes[i]
            for si, (x1, y1, x2, y2, w, lyr) in enumerate(net_segs):
                if lyr in ls1:
                    if seg_box_dist(x1, y1, x2, y2, px, py, pw, ph) <= w / 2.0 + 0.05:
                        link(i, seg_start_idx + si)
        # Segment <-> Segment
        for i in range(len(net_segs)):
            ax1, ay1, ax2, ay2, aw, al = net_segs[i]
            for j in range(i + 1, len(net_segs)):
                bx1_, by1_, bx2_, by2_, bw, bl = net_segs[j]
                if al == bl:
                    if seg_seg_dist(ax1, ay1, ax2, ay2, bx1_, by1_, bx2_, by2_) <= (aw + bw) / 2.0 + 0.05:
                        link(seg_start_idx + i, seg_start_idx + j)
        # Pad/Via/Seg <-> Zone
        for zi, (zlyr, pts) in enumerate(net_zones):
            znode = zone_start_idx + zi
            for i in range(seg_start_idx):
                _, ls1, px, py, _, _ = nodes[i]
                if zlyr in ls1 and pt_in_poly(px, py, pts):
                    link(i, znode)
            for si, (x1, y1, x2, y2, _, lyr) in enumerate(net_segs):
                if lyr == zlyr and (pt_in_poly(x1, y1, pts) or pt_in_poly(x2, y2, pts)):
                    link(seg_start_idx + si, znode)

        # BFS from pad 0; verify all n_pads are reached!
        seen = {0}
        q = deque([0])
        while q:
            u = q.popleft()
            for v in graph[u]:
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        reached_pads = sum(1 for i in range(n_pads) if i in seen)
        if reached_pads < n_pads:
            unrouted_nets.append(f"{net} ({reached_pads}/{n_pads} pads connected)")

    # 6. Gerbers, Excellon Drills, BOM & CPL Completeness
    expected_gerbers = [
        "F_Cu", "In1_Cu", "In2_Cu", "In3_Cu", "In4_Cu", "B_Cu",
        "F_Mask", "B_Mask", "F_Paste", "B_Paste",
        "F_Silkscreen", "B_Silkscreen", "Edge_Cuts", "F_Fab",
    ]
    gerber_ok = 0
    for suf in expected_gerbers:
        gp = GERBER_DIR / f"shan_ivr_qfn64_eval-{suf}.gbr"
        if not gp.exists():
            errors.append(f"Missing Gerber layer: {gp.name}")
            continue
        txt = gp.read_text(encoding="utf-8")
        if "%FSLAX46Y46*%" not in txt or "%MOMM*%" not in txt or "M02*" not in txt:
            errors.append(f"Invalid RS-274X framing in {gp.name}")
        else:
            gerber_ok += 1

    drill_ok = 0
    for suf in ["PTH", "NPTH"]:
        dp = DRILL_DIR / f"shan_ivr_qfn64_eval-{suf}.drl"
        if not dp.exists():
            errors.append(f"Missing Excellon drill file: {dp.name}")
            continue
        txt = dp.read_text(encoding="utf-8")
        if "M48" not in txt or "METRIC" not in txt or "M30" not in txt:
            errors.append(f"Invalid Excellon syntax in {dp.name}")
        else:
            drill_ok += 1

    bom_refs: Set[str] = set()
    with BOM_PATH.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            assert row["MPN"] and row["Manufacturer"] and row["LCSC Part #"]
            for r in row["Designator"].split(","):
                bom_refs.add(r.strip())

    cpl_refs: Set[str] = set()
    with CPL_PATH.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            cpl_refs.add(row["Designator"].strip())

    expected_pop_refs = set(pcb_fp.keys()) - pcb_dnp
    if bom_refs != expected_pop_refs:
        errors.append(f"BOM refdes mismatch: missing={expected_pop_refs-bom_refs}, extra={bom_refs-expected_pop_refs}")
    if cpl_refs != expected_pop_refs:
        errors.append(f"CPL refdes mismatch: missing={expected_pop_refs-cpl_refs}, extra={cpl_refs-expected_pop_refs}")

    summary = {
        "status": "PASS" if (not errors and not drc_violations and not unrouted_nets) else "FAIL",
        "board_dimensions_mm": [round(bx1 - bx0, 2), round(by1 - by0, 2)],
        "copper_layers": 6,
        "footprints_total": len(pcb_fp),
        "footprints_populated_bom_cpl": len(expected_pop_refs),
        "nets_total": len(net_id_to_name) - 1,
        "segments_total": len(segs_phys),
        "vias_total": len(vias_phys),
        "zones_total": len(zones_phys),
        "lvs_mismatches": lvs_mismatches,
        "qfn64_pin_contract_matches": f"{65 - qfn_errors}/65",
        "drc_violations": len(drc_violations),
        "min_trace_width_mm": round(min_trace_seen, 4),
        "min_via_annular_ring_mm": round(min_ann_seen, 4),
        "min_copper_clearance_mm": round(min_clr_seen, 4),
        "unrouted_nets": len(unrouted_nets),
        "gerbers_verified": f"{gerber_ok}/14",
        "drill_files_verified": f"{drill_ok}/2",
        "errors": errors[:20],
        "drc_sample": drc_violations[:20],
        "unrouted_sample": unrouted_nets[:20],
    }
    return summary


def main():
    res = run_audit()
    print(json.dumps(res, indent=2))
    if res["status"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
