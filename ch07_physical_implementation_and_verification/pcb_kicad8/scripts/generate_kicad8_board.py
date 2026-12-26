#!/usr/bin/env python3
"""
Generate a Manufacturable 6-Layer JSSC-Grade KiCad 8 DUT Evaluation PCB
for the 28nm AI SoC + Proactive 10-MHz IVR (QFN-64, 9x9 mm, 0.5 mm pitch).

Stackup: JLCPCB JLC06161H-3313 standard 6-layer 1.6 mm FR4 (1oz/0.5oz)
  - L1 (F.Cu)   : 35 um  | QFN-64 DUT, ultra-tight 10-MHz Buck hot loop (<2.5 mm SW),
                           Kelvin sense, SMA coax launches, dynamic step-load calibrator
  - L2 (In1.Cu) : 17.5um | Unbroken solid PGND/GND plane (0.0994 mm beneath L1!)
  - L3 (In2.Cu) : 17.5um | Split low-impedance Power Planes (PVDD18/AVDD18/AVDD09/VDDIO_18/3V3_AUX/VDD_CORE)
  - L4 (In3.Cu) : 17.5um | Shielded inner digital/telemetry routing (SENS_DATA[7:0], SPI, JTAG, UART, CLK)
  - L5 (In4.Cu) : 17.5um | Second solid GND shielding plane
  - L6 (B.Cu)   : 35 um  | Backside 0201 ultra-low-ESL decoupling directly under U1

Outputs (all relative to pcb_kicad8/ directory — zero hardcoded machine paths):
  - shan_ivr_qfn64_eval.kicad_pro
  - shan_ivr_qfn64_eval.kicad_sch
  - shan_ivr_qfn64_eval.kicad_pcb
  - production/gerbers/*.gbr  (14 RS-274X Gerber layers)
  - production/drill/*.drl    (Excellon PTH + NPTH drills)
  - production/bom_jlcpcb.csv
  - production/cpl_jlcpcb.csv
  - production/pcb_geometry_extract.json
"""

from __future__ import annotations

import csv
import json
import math
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Tuple, Optional


ROOT_DIR = Path(__file__).resolve().parent.parent
PROD_DIR = ROOT_DIR / "production"
GERBER_DIR = PROD_DIR / "gerbers"
DRILL_DIR = PROD_DIR / "drill"

BOARD_W = 100.0  # mm
BOARD_H = 85.0   # mm

# Deterministic UUID generator so repeated builds are bit-reproducible
_UUID_NS = uuid.UUID("7a4e10c2-8c5f-4b23-9e42-10a8c72e6401")
_UUID_COUNTER = 0


def next_uuid(tag: str = "") -> str:
    global _UUID_COUNTER
    _UUID_COUNTER += 1
    return str(uuid.uuid5(_UUID_NS, f"{_UUID_COUNTER}:{tag}"))


# ============================================================================
# Exact 65-Pin QFN-64 Pinout (Locked to INTERFACE_CONTRACT.md)
# ============================================================================
QFN64_PIN_MAP: Dict[int, Tuple[str, str]] = {
    # South Edge (Pins 1-16) — High-Current IVR Power Stage
    1: ("PVDD18", "PVDD18"),
    2: ("PVDD18", "PVDD18"),
    3: ("PVDD18", "PVDD18"),
    4: ("PVDD18", "PVDD18"),
    5: ("SW", "SW"),
    6: ("SW", "SW"),
    7: ("SW", "SW"),
    8: ("SW", "SW"),
    9: ("PGND", "GND"),
    10: ("PGND", "GND"),
    11: ("PGND", "GND"),
    12: ("PGND", "GND"),
    13: ("VDD_CORE_EXT", "VDD_CORE"),
    14: ("VDD_CORE_EXT", "VDD_CORE"),
    15: ("VO_FB_K", "VO_FB_K"),
    16: ("PGND_K", "PGND_K"),
    # East Edge (Pins 17-32) — Analog Bias, Kelvin Probes & Clocks
    17: ("AVDD18", "AVDD18"),
    18: ("AVSS18", "GND"),
    19: ("AVDD09", "AVDD09"),
    20: ("AVSS09", "GND"),
    21: ("VREF_IN", "VREF_IN"),
    22: ("IBIAS_IN", "IBIAS_IN"),
    23: ("V_CORE_SNS_K", "V_CORE_SNS_K"),
    24: ("VSS_CORE_SNS_K", "VSS_CORE_SNS_K"),
    25: ("VC_MON", "VC_MON"),
    26: ("VFF_EXT_OVR", "VFF_EXT_OVR"),
    27: ("CLK_10M_IN", "CLK_10M_IN"),
    28: ("CLK_100M_IN", "CLK_100M_IN"),
    29: ("IVR_EN", "IVR_EN"),
    30: ("FF_EN", "FF_EN"),
    31: ("APE_CAL_EN", "APE_CAL_EN"),
    32: ("PGOOD_OUT", "PGOOD_OUT"),
    # North Edge (Pins 33-48) — Digital Core Power & Host Control (FMC-LPC 1.8V)
    33: ("VDD_CORE_N", "VDD_CORE"),
    34: ("VSS_CORE_N", "GND"),
    35: ("VDDIO_18_N", "VDDIO_18"),
    36: ("VSSIO_N", "GND"),
    37: ("RST_N", "RST_N"),
    38: ("SPI_SCLK", "SPI_SCLK"),
    39: ("SPI_CS_N", "SPI_CS_N"),
    40: ("SPI_MOSI", "SPI_MOSI"),
    41: ("SPI_MISO", "SPI_MISO"),
    42: ("JTAG_TCK", "JTAG_TCK"),
    43: ("JTAG_TMS", "JTAG_TMS"),
    44: ("JTAG_TDI", "JTAG_TDI"),
    45: ("JTAG_TDO", "JTAG_TDO"),
    46: ("UART_TX", "UART_TX"),
    47: ("UART_RX", "UART_RX"),
    48: ("STRESS_TRIG_IN", "STRESS_TRIG_IN"),
    # West Edge (Pins 49-64) — High-Speed Telemetry & Core Power (FMC-LPC 1.8V)
    49: ("VDD_CORE_W", "VDD_CORE"),
    50: ("VSS_CORE_W", "GND"),
    51: ("VDDIO_18_W", "VDDIO_18"),
    52: ("VSSIO_W", "GND"),
    53: ("SENS_DATA0", "SENS_DATA0"),
    54: ("SENS_DATA1", "SENS_DATA1"),
    55: ("SENS_DATA2", "SENS_DATA2"),
    56: ("SENS_DATA3", "SENS_DATA3"),
    57: ("SENS_DATA4", "SENS_DATA4"),
    58: ("SENS_DATA5", "SENS_DATA5"),
    59: ("SENS_DATA6", "SENS_DATA6"),
    60: ("SENS_DATA7", "SENS_DATA7"),
    61: ("SENS_CLK_OUT", "SENS_CLK_OUT"),
    62: ("CAL_TRIG_OUT", "CAL_TRIG_OUT"),
    63: ("PWM_MON_OUT", "PWM_MON_OUT"),
    64: ("SOC_BUSY_OUT", "SOC_BUSY_OUT"),
    # Center Thermal/Ground Paddle
    65: ("EPAD", "GND"),
}

# Authentic ANSI/VITA 57.1 FMC-LPC 160-pin (ASP-134604-01) mapping to Digilent Nexys Video
# Columns: C, D, G, H; Rows: 1..40
FMC_SIGNAL_MAP: Dict[str, str] = {
    "G2": "SENS_CLK_OUT",     # CLK1_M2C_P -> XC7A200T C18 (MRCC Bank 16)
    "G3": "GND",              # CLK1_M2C_N -> Return
    "H4": "PWM_MON_OUT",      # CLK0_M2C_P -> XC7A200T J19 (MRCC Bank 15)
    "H5": "CAL_TRIG_OUT",     # CLK0_M2C_N -> XC7A200T H19
    "G6": "CLK_100M_IN",      # LA00_CC_P  -> XC7A200T K18 (MRCC Bank 15)
    "G7": "CLK_10M_IN",       # LA00_CC_N  -> XC7A200T K19
    "D8": "RST_N",            # LA01_CC_P  -> XC7A200T J20 (SRCC Bank 15)
    "D9": "STRESS_TRIG_IN",   # LA01_CC_N  -> XC7A200T J21
    "H7": "SPI_SCLK",         # LA02_P     -> XC7A200T M18
    "H8": "SPI_CS_N",         # LA02_N     -> XC7A200T L18
    "G9": "SPI_MOSI",         # LA03_P     -> XC7A200T N18
    "G10": "SPI_MISO",        # LA03_N     -> XC7A200T N19
    "H10": "DAC_CS_N",        # LA04_P     -> XC7A200T M19
    "H11": "LOAD_STEP_TRIG",  # LA04_N     -> XC7A200T M20
    "D11": "IVR_EN",          # LA05_P     -> XC7A200T M21
    "D12": "FF_EN",           # LA05_N     -> XC7A200T L21
    "C10": "APE_CAL_EN",      # LA06_P     -> XC7A200T N22
    "C11": "PGOOD_OUT",       # LA06_N     -> XC7A200T M22
    "H13": "JTAG_TCK",        # LA07_P     -> XC7A200T M13
    "H14": "JTAG_TMS",        # LA07_N     -> XC7A200T L13
    "G12": "JTAG_TDI",        # LA08_P     -> XC7A200T M15
    "G13": "JTAG_TDO",        # LA08_N     -> XC7A200T M16
    "D14": "UART_TX",         # LA09_P     -> XC7A200T H20
    "D15": "UART_RX",         # LA09_N     -> XC7A200T G20
    "C14": "I2C_SCL",         # LA10_P     -> XC7A200T K21
    "C15": "I2C_SDA",         # LA10_N     -> XC7A200T K22
    "H16": "SOC_BUSY_OUT",    # LA11_P     -> XC7A200T L14
    "H17": "TRIG_OUT_SYNC",   # LA11_N     -> XC7A200T L15
    "G18": "SENS_DATA0",      # LA16_P     -> XC7A200T G17
    "G19": "SENS_DATA1",      # LA16_N     -> XC7A200T G18
    "D20": "SENS_DATA2",      # LA17_CC_P  -> XC7A200T B17
    "D21": "SENS_DATA3",      # LA17_CC_N  -> XC7A200T B18
    "C22": "SENS_DATA4",      # LA18_CC_P  -> XC7A200T D17
    "C23": "SENS_DATA5",      # LA18_CC_N  -> XC7A200T C17
    "H22": "SENS_DATA6",      # LA19_P     -> XC7A200T A18
    "H23": "SENS_DATA7",      # LA19_N     -> XC7A200T A19
    "H2": "GND",              # PRSNT_M2C_L tied to GND to signal board present
    "G39": "VDDIO_18",        # VADJ_1V8 sense rail
    "H40": "VDDIO_18",        # VADJ_1V8 sense rail
    "C39": "3V3_AUX",         # 3P3V auxiliary sense
    "D40": "3V3_AUX",         # 3P3V auxiliary sense
}

FMC_GND_PINS = {
    "C1", "C4", "C5", "C8", "C9", "C12", "C13", "C16", "C17", "C20", "C21",
    "C24", "C25", "C28", "C29", "C32", "C33", "C36", "C38", "C40",
    "D2", "D3", "D6", "D7", "D10", "D13", "D16", "D19", "D22", "D25", "D28",
    "D31", "D33", "D34", "D37", "D39",
    "G1", "G4", "G5", "G8", "G11", "G14", "G17", "G20", "G23", "G26", "G29",
    "G32", "G35", "G38", "G40",
    "H3", "H6", "H9", "H12", "H15", "H18", "H21", "H24", "H27", "H30", "H33",
    "H36", "H39",
}


# ============================================================================
# Data Structures
# ============================================================================
@dataclass
class PadDef:
    num: str
    x: float          # local mm
    y: float          # local mm
    w: float          # mm
    h: float          # mm
    shape: str = "rect"       # rect, roundrect, circle
    pad_type: str = "smd"     # smd, thru_hole, np_thru_hole
    drill: float = 0.0        # mm
    net: str = ""
    pin_name: str = ""


@dataclass
class CompDef:
    ref: str
    value: str
    footprint: str
    x: float
    y: float
    rot: float
    layer: str         # "F.Cu" or "B.Cu"
    mpn: str
    manufacturer: str
    lcsc: str
    description: str
    body_w: float
    body_h: float
    pads: List[PadDef] = field(default_factory=list)
    dnp: bool = False
    section: str = "Misc"


@dataclass
class SegmentDef:
    x1: float
    y1: float
    x2: float
    y2: float
    width: float
    layer: str
    net: str


@dataclass
class ViaDef:
    x: float
    y: float
    size: float
    drill: float
    net: str
    layers: Tuple[str, str] = ("F.Cu", "B.Cu")


@dataclass
class ZoneDef:
    net: str
    layer: str
    pts: List[Tuple[float, float]]
    priority: int = 0
    clearance: float = 0.20


# ============================================================================
# Footprint Builders (All pads guaranteed >= 0.15 mm clearance!)
# ============================================================================
def make_qfn64_pads() -> List[PadDef]:
    """9x9 mm QFN-64, 0.5 mm pitch, 0.25x0.75 mm leads (0.25 mm gap > 0.15 mm!), 5.2x5.2 mm EPAD."""
    pads: List[PadDef] = []
    # South edge (Pins 1-16): left-to-right at y = +4.40
    for i in range(16):
        pin = i + 1
        px = -3.75 + i * 0.50
        pname, net = QFN64_PIN_MAP[pin]
        pads.append(PadDef(str(pin), px, 4.40, 0.25, 0.75, "roundrect", "smd", 0.0, net, pname))
    # East edge (Pins 17-32): bottom-to-top at x = +4.40
    for i in range(16):
        pin = 17 + i
        py = 3.75 - i * 0.50
        pname, net = QFN64_PIN_MAP[pin]
        pads.append(PadDef(str(pin), 4.40, py, 0.75, 0.25, "roundrect", "smd", 0.0, net, pname))
    # North edge (Pins 33-48): right-to-left at y = -4.40
    for i in range(16):
        pin = 33 + i
        px = 3.75 - i * 0.50
        pname, net = QFN64_PIN_MAP[pin]
        pads.append(PadDef(str(pin), px, -4.40, 0.25, 0.75, "roundrect", "smd", 0.0, net, pname))
    # West edge (Pins 49-64): top-to-bottom at x = -4.40
    for i in range(16):
        pin = 49 + i
        py = -3.75 + i * 0.50
        pname, net = QFN64_PIN_MAP[pin]
        pads.append(PadDef(str(pin), -4.40, py, 0.75, 0.25, "roundrect", "smd", 0.0, net, pname))
    # Center EPAD (Pin 65): 5.2 x 5.2 mm
    pname, net = QFN64_PIN_MAP[65]
    pads.append(PadDef("65", 0.0, 0.0, 5.20, 5.20, "rect", "smd", 0.0, net, pname))
    return pads


def make_2pin_smd(pkg: str, net1: str, net2: str) -> Tuple[float, float, List[PadDef]]:
    dims = {
        "0201": (0.60, 0.30, 0.26, 0.28, 0.32),   # cx, pw, ph -> gap = 2*0.26 - 0.28 = 0.24 > 0.15
        "0402": (1.00, 0.50, 0.48, 0.54, 0.62),   # gap = 0.96 - 0.54 = 0.42
        "0603": (1.60, 0.80, 0.78, 0.80, 0.95),   # gap = 0.76
        "0805": (2.00, 1.25, 0.95, 0.95, 1.35),   # gap = 0.95
        "1206": (3.20, 1.60, 1.45, 1.10, 1.75),   # gap = 1.80
        "XEL3515": (3.50, 3.20, 1.15, 1.10, 2.70),# Coilcraft XEL3515-121ME: gap = 1.20 mm
    }
    bw, bh, cx, pw, ph = dims[pkg]
    return bw, bh, [
        PadDef("1", -cx, 0.0, pw, ph, "roundrect", "smd", 0.0, net1, "1"),
        PadDef("2", +cx, 0.0, pw, ph, "roundrect", "smd", 0.0, net2, "2"),
    ]


def make_sma_pads(sig_net: str, gnd_net: str = "GND") -> List[PadDef]:
    """Amphenol 901-144-8RFX 50-Ohm straight/vertical PCB SMA jack (5-pin TH)."""
    return [
        PadDef("1", 0.0, 0.0, 1.90, 1.90, "circle", "thru_hole", 1.10, sig_net, "SIG"),
        PadDef("2", -2.54, -2.54, 2.20, 2.20, "circle", "thru_hole", 1.45, gnd_net, "GND1"),
        PadDef("3", +2.54, -2.54, 2.20, 2.20, "circle", "thru_hole", 1.45, gnd_net, "GND2"),
        PadDef("4", -2.54, +2.54, 2.20, 2.20, "circle", "thru_hole", 1.45, gnd_net, "GND3"),
        PadDef("5", +2.54, +2.54, 2.20, 2.20, "circle", "thru_hole", 1.45, gnd_net, "GND4"),
    ]


def make_fmc_lpc_pads() -> List[PadDef]:
    """Samtec ASP-134604-01 FMC-LPC 160-pin (4 rows C/D/G/H x 40 cols, 1.27 mm pitch)."""
    pads: List[PadDef] = []
    # Arrange horizontally along North edge: cols 1..40 along X, rows H,G,D,C along Y (South to North)
    row_order = ["C", "D", "G", "H"]
    for ri, row_ch in enumerate(row_order):
        py = (-1.5 + ri) * 1.27
        for col in range(1, 41):
            px = (col - 20.5) * 1.27
            pnum = f"{row_ch}{col}"
            if pnum in FMC_SIGNAL_MAP:
                net = FMC_SIGNAL_MAP[pnum]
            elif pnum in FMC_GND_PINS:
                net = "GND"
            else:
                net = ""  # Reserved / unused LPC pin
            pads.append(PadDef(pnum, round(px, 4), round(py, 4), 0.64, 0.64, "circle", "smd", 0.0, net, pnum))
    return pads


def make_ic_2row(n_pins: int, pitch: float, row_span: float, pw: float, ph: float,
                 pin_nets: List[Tuple[str, str]], has_epad: Optional[Tuple[float, float, str]] = None) -> List[PadDef]:
    """Generic dual-row IC (TSSOP-8, MSOP-10, VSSOP-10, SOT-23-5/6, DSBGA-6)."""
    pads: List[PadDef] = []
    half = n_pins // 2
    for i in range(half):
        py = (-(half - 1) / 2.0 + i) * pitch
        pname, net = pin_nets[i]
        pads.append(PadDef(str(i + 1), -row_span / 2.0, round(py, 4), pw, ph, "roundrect", "smd", 0.0, net, pname))
    for i in range(half):
        py = ((half - 1) / 2.0 - i) * pitch
        pname, net = pin_nets[half + i]
        pads.append(PadDef(str(half + i + 1), +row_span / 2.0, round(py, 4), pw, ph, "roundrect", "smd", 0.0, net, pname))
    if has_epad is not None:
        ew, eh, enet = has_epad
        pads.append(PadDef(str(n_pins + 1), 0.0, 0.0, ew, eh, "rect", "smd", 0.0, enet, "EPAD"))
    return pads


def make_qfn20_pads(pin_nets: List[Tuple[str, str]]) -> List[PadDef]:
    """TPS7A4700RGWT QFN-20 (5x5 mm, 0.5 mm pitch -> 5 pins/side + EPAD)."""
    pads: List[PadDef] = []
    for i in range(5):
        py = (-2 + i) * 0.50
        pname, net = pin_nets[i]
        pads.append(PadDef(str(i + 1), -2.40, py, 0.70, 0.25, "roundrect", "smd", 0.0, net, pname))
    for i in range(5):
        px = (-2 + i) * 0.50
        pname, net = pin_nets[5 + i]
        pads.append(PadDef(str(6 + i), px, 2.40, 0.25, 0.70, "roundrect", "smd", 0.0, net, pname))
    for i in range(5):
        py = (2 - i) * 0.50
        pname, net = pin_nets[10 + i]
        pads.append(PadDef(str(11 + i), 2.40, py, 0.70, 0.25, "roundrect", "smd", 0.0, net, pname))
    for i in range(5):
        px = (2 - i) * 0.50
        pname, net = pin_nets[15 + i]
        pads.append(PadDef(str(16 + i), px, -2.40, 0.25, 0.70, "roundrect", "smd", 0.0, net, pname))
    pads.append(PadDef("21", 0.0, 0.0, 3.10, 3.10, "rect", "smd", 0.0, "GND", "EPAD"))
    return pads


def pad_world_xy(comp: CompDef, pad: PadDef) -> Tuple[float, float]:
    rad = math.radians(-comp.rot)  # KiCad CCW rotation in screen Y-down coords
    lx = -pad.x if comp.layer == "B.Cu" else pad.x
    ly = pad.y
    wx = comp.x + lx * math.cos(rad) - ly * math.sin(rad)
    wy = comp.y + lx * math.sin(rad) + ly * math.cos(rad)
    return (round(wx, 4), round(wy, 4))


# ============================================================================
# Complete Board Design Assembly
# ============================================================================
def build_design() -> Tuple[List[CompDef], List[SegmentDef], List[ViaDef], List[ZoneDef], Dict[str, int]]:
    comps: List[CompDef] = []

    def add_2pin(ref, val, pkg, x, y, rot, layer, net1, net2, mpn, mfr, lcsc, desc, section="Passives"):
        bw, bh, pads = make_2pin_smd(pkg, net1, net2)
        fp_map = {
            "0201": "Capacitor_SMD:C_0201_0603Metric" if ref.startswith("C") else "Resistor_SMD:R_0201_0603Metric",
            "0402": "Capacitor_SMD:C_0402_1005Metric" if ref.startswith("C") else "Resistor_SMD:R_0402_1005Metric",
            "0603": "Capacitor_SMD:C_0603_1608Metric" if ref.startswith("C") else "Resistor_SMD:R_0603_1608Metric",
            "0805": "Resistor_SMD:R_0805_2012Metric",
            "1206": "Capacitor_SMD:C_1206_3216Metric",
            "XEL3515": "Inductor_SMD:L_Coilcraft_XEL3515_3.5x3.2mm",
        }
        comps.append(CompDef(ref, val, fp_map[pkg], x, y, rot, layer, mpn, mfr, lcsc, desc, bw, bh, pads, section=section))

    # --- 1. U1: Custom 28nm AI SoC + Proactive IVR DUT (QFN-64 9x9 mm) ---
    comps.append(CompDef(
        "U1", "SHAN_28NM_SOC_IVR", "Package_DFN_QFN:QFN-64-1EP_9x9mm_P0.5mm_EP5.2x5.2mm",
        50.0, 44.0, 0.0, "F.Cu",
        "SHAN-IVR-QFN64-ES1", "Custom Tapeout DUT", "CUSTOM-DUT",
        "28nm AI SoC + 10-MHz Proactive IVR DUT (QFN-64 9x9mm, 0.5mm pitch)",
        9.0, 9.0, make_qfn64_pads(), section="DUT Core"
    ))

    # --- 2. Ultra-Tight 10-MHz Buck Hot Loop (South of U1) ---
    add_2pin("L1", "120nH 21A", "XEL3515", 50.2, 52.6, 0.0, "F.Cu",
             "SW", "VDD_CORE", "XEL3515-121ME", "Coilcraft", "C5182941",
             "120nH 21A 3.6mOhm Shielded Molded Power Inductor (alt: PFL2015-121ME)", "Buck Power Stage")

    # Input hot-loop MLCCs (PVDD18 -> GND, rot=270 => Pad 1 PVDD18 North facing U1, Pad 2 GND South!)
    add_2pin("C1", "4.7uF 6.3V", "0402", 46.8, 52.0, 270.0, "F.Cu",
             "PVDD18", "GND", "GRM155R60J475ME47D", "Murata", "C23733",
             "4.7uF 6.3V X5R 0402 MLCC (PVDD18 Hot-Loop Bulk)", "Buck Power Stage")
    add_2pin("C2", "4.7uF 6.3V", "0402", 45.4, 52.0, 270.0, "F.Cu",
             "PVDD18", "GND", "GRM155R60J475ME47D", "Murata", "C23733",
             "4.7uF 6.3V X5R 0402 MLCC (PVDD18 Hot-Loop Bulk)", "Buck Power Stage")
    add_2pin("C3", "100nF 10V", "0201", 44.2, 52.0, 270.0, "F.Cu",
             "PVDD18", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 10V X5R 0201 Ultra-Low-ESL MLCC (PVDD18 HF)", "Buck Power Stage")
    add_2pin("C4", "100nF 10V", "0201", 43.2, 52.0, 270.0, "F.Cu",
             "PVDD18", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 10V X5R 0201 Ultra-Low-ESL MLCC (PVDD18 HF)", "Buck Power Stage")

    # Output PDN MLCC bank C_O = 2x 4.3uF effective @ 0.9V bias = 8.6 uF + 0201 HF bank
    # rot=270 => Pad 1 VDD_CORE North facing U1/L1, Pad 2 GND South to solid GND via row!
    add_2pin("C5", "4.7uF 6.3V", "0402", 53.4, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM155R60J475ME47D", "Murata", "C23733",
             "4.7uF 6.3V X5R 0402 MLCC (~4.3uF eff @ 0.9V, C_O Bank A)", "Buck Power Stage")
    add_2pin("C6", "4.7uF 6.3V", "0402", 54.8, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM155R60J475ME47D", "Murata", "C23733",
             "4.7uF 6.3V X5R 0402 MLCC (~4.3uF eff @ 0.9V, C_O Bank B)", "Buck Power Stage")
    add_2pin("C7", "100nF 10V", "0201", 56.0, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 10V X5R 0201 MLCC (V_O Mid-Band PDN)", "Buck Power Stage")
    add_2pin("C8", "100nF 10V", "0201", 57.0, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 10V X5R 0201 MLCC (V_O Mid-Band PDN)", "Buck Power Stage")
    add_2pin("C9", "10nF 50V", "0201", 58.0, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM0335C1H103JA01D", "Murata", "C118590",
             "10nF 50V C0G 0201 Ultra-Low-ESL MLCC (V_O HF Decap)", "Buck Power Stage")
    add_2pin("C10", "10nF 50V", "0201", 59.0, 52.0, 270.0, "F.Cu",
             "VDD_CORE", "GND", "GRM0335C1H103JA01D", "Murata", "C118590",
             "10nF 50V C0G 0201 Ultra-Low-ESL MLCC (V_O HF Decap)", "Buck Power Stage")

    # Kelvin zero-ohm sense bridges right at C5 (keeps VO_FB_K & PGND_K distinct in schematic & layout!)
    add_2pin("R_KELV_P", "0R 0402", "0402", 52.6, 56.6, 0.0, "F.Cu",
             "VDD_CORE", "VO_FB_K", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Kelvin Positive Sense Tap at C_O (C5)", "Kelvin Sense")
    add_2pin("R_KELV_N", "0R 0402", "0402", 56.4, 56.6, 0.0, "F.Cu",
             "GND", "PGND_K", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Kelvin Ground Sense Tap at C_O (C5)", "Kelvin Sense")

    # SW node 10:1 resistive divider probe (450 Ohm + 50 Ohm scope termination)
    add_2pin("R_SW_P", "450R 1%", "0402", 46.5, 57.4, 0.0, "F.Cu",
             "SW", "SW_PROBE_50", "ERJ-2RKF4530X", "Panasonic", "C25077",
             "453 Ohm 1% 0402 10:1 50-Ohm Coax Probe Resistor for SW Node", "Probing")

    # --- 3. Backside (B.Cu) Ultra-Low-ESL 0201 Decaps Directly Under U1 ---
    # Placed inside the 1.4mm annular cavity between U1's 5.2x5.2mm EPAD (+/-2.6mm)
    # and the QFN-64 perimeter leads (+/-4.025mm) for ultra-low-ESL direct via-to-plane return!
    add_2pin("C_B1", "100nF 10V", "0201", 52.5, 47.1, 0.0, "B.Cu",
             "VDD_CORE", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 VDD_CORE_EXT", "Backside Decap")
    add_2pin("C_B2", "100nF 10V", "0201", 52.5, 40.9, 0.0, "B.Cu",
             "VDD_CORE", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 VDD_CORE_N", "Backside Decap")
    add_2pin("C_B3", "10nF 50V", "0201", 47.5, 40.9, 0.0, "B.Cu",
             "VDD_CORE", "GND", "GRM0335C1H103JA01D", "Murata", "C118590",
             "10nF C0G 0201 Backside Decap directly under U1 VDD_CORE_W", "Backside Decap")
    add_2pin("C_B4", "10nF 50V", "0201", 50.0, 47.1, 0.0, "B.Cu",
             "VDD_CORE", "GND", "GRM0335C1H103JA01D", "Murata", "C118590",
             "10nF C0G 0201 Backside Decap directly under U1 South Core", "Backside Decap")
    add_2pin("C_B5", "100nF 10V", "0201", 47.5, 47.1, 0.0, "B.Cu",
             "PVDD18", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 PVDD18", "Backside Decap")
    add_2pin("C_B6", "100nF 10V", "0201", 53.1, 45.6, 90.0, "B.Cu",
             "AVDD18", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 AVDD18", "Backside Decap")
    add_2pin("C_B7", "100nF 10V", "0201", 53.1, 43.0, 90.0, "B.Cu",
             "AVDD09", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 AVDD09", "Backside Decap")
    add_2pin("C_B8", "100nF 10V", "0201", 46.9, 43.0, 90.0, "B.Cu",
             "VDDIO_18", "GND", "GRM033R61A104KE84D", "Murata", "C107145",
             "100nF 0201 Backside Decap directly under U1 VDDIO_18", "Backside Decap")

    # --- 4. On-Board High-Speed Dynamic Step-Load Calibrator (0.81 A @ 0.90 V) ---
    # 4x parallel 4.42 Ohm = 1.105 Ohm -> 0.81 A step @ 0.90 V!
    for idx, ly in enumerate([52.0, 53.8, 55.6, 57.4], start=1):
        add_2pin(f"R_LOAD{idx}", "4.42R 0.1%", "0402", 62.5, ly, 0.0, "F.Cu",
                 "STEP_LOAD_TOP", "STEP_LOAD_D", "ERJ-2RKF4R42X", "Panasonic", "C105640",
                 "4.42 Ohm 0.1% 0402 Low-Inductance Step-Load Resistor (4x parallel = 1.105 Ohm)", "Step-Load Calibrator")

    # Isolation jumper JP1 between VDD_CORE and STEP_LOAD_TOP
    comps.append(CompDef(
        "JP1", "STEP_LOAD_EN", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
        62.5, 62.5, 0.0, "F.Cu", "M20-9990246", "Harwin", "C492401",
        "2-Pin 2.54mm Shunt Header to Enable On-Board Dynamic Step-Load Bank",
        2.54, 5.08, [
            PadDef("1", 0.0, -1.27, 1.70, 1.70, "circle", "thru_hole", 1.00, "VDD_CORE", "VO"),
            PadDef("2", 0.0, +1.27, 1.70, 1.70, "circle", "thru_hole", 1.00, "STEP_LOAD_TOP", "LOAD"),
        ], section="Step-Load Calibrator"
    ))

    # Q1: EPC2036 eGaN FET (100V 1.7A, ultra-low C_oss, 0.9x0.9 mm WLCSP-4, 0.45mm pitch)
    comps.append(CompDef(
        "Q1", "EPC2036", "Package_BGA:EPC_WLCSP-4_0.9x0.9mm_P0.45mm",
        68.0, 54.8, 0.0, "F.Cu", "EPC2036", "EPC", "C2891430",
        "100V 1.7A eGaN FET (Ultra-Fast ns Step-Load Switch)",
        0.95, 0.95, [
            PadDef("A1", -0.225, -0.225, 0.22, 0.22, "circle", "smd", 0.0, "STEP_LOAD_G", "G"),
            PadDef("A2", +0.225, -0.225, 0.22, 0.22, "circle", "smd", 0.0, "STEP_LOAD_D", "D"),
            PadDef("B1", -0.225, +0.225, 0.22, 0.22, "circle", "smd", 0.0, "STEP_LOAD_S", "S"),
            PadDef("B2", +0.225, +0.225, 0.22, 0.22, "circle", "smd", 0.0, "STEP_LOAD_D", "D2"),
        ], section="Step-Load Calibrator"
    ))

    # R_SHUNT: 0.05 Ohm 1% 0603 Kelvin current-sense shunt
    add_2pin("R_SHUNT", "0.05R 1%", "0603", 68.0, 58.6, 0.0, "F.Cu",
             "STEP_LOAD_S", "GND", "WSL0603R0500FEA", "Vishay Dale", "C412897",
             "0.05 Ohm 1% 0603 Low-ESL Metal Strip Current-Sense Shunt", "Step-Load Calibrator")

    # U6: TI LMG1020YFFR nanosecond low-side GaN gate driver (DSBGA-6, 0.45mm pitch)
    comps.append(CompDef(
        "U6", "LMG1020YFFR", "Package_BGA:Texas_DSBGA-6_0.8x1.2mm_Layout2x3_P0.45mm",
        74.0, 54.8, 0.0, "F.Cu", "LMG1020YFFR", "Texas Instruments", "C2062472",
        "5V 7A 1ns-Pulse Low-Side GaN Gate Driver",
        1.20, 1.50, [
            PadDef("A1", -0.35, -0.45, 0.24, 0.24, "circle", "smd", 0.0, "VIN_5V", "VDD"),
            PadDef("A2", +0.35, -0.45, 0.24, 0.24, "circle", "smd", 0.0, "LOAD_STEP_TRIG", "IN+"),
            PadDef("B1", -0.35,  0.00, 0.24, 0.24, "circle", "smd", 0.0, "GATE_DRV_OUT", "OUTH"),
            PadDef("B2", +0.35,  0.00, 0.24, 0.24, "circle", "smd", 0.0, "GND", "IN-"),
            PadDef("C1", -0.35, +0.45, 0.24, 0.24, "circle", "smd", 0.0, "GATE_DRV_OUT", "OUTL"),
            PadDef("C2", +0.35, +0.45, 0.24, 0.24, "circle", "smd", 0.0, "GND", "GND"),
        ], section="Step-Load Calibrator"
    ))
    add_2pin("R_GDRV", "2.2R 1%", "0402", 71.0, 53.0, 0.0, "F.Cu",
             "GATE_DRV_OUT", "STEP_LOAD_G", "RC0402FR-072R2L", "Yageo", "C25090",
             "2.2 Ohm 0402 GaN Gate Damping Resistor", "Step-Load Calibrator")
    add_2pin("C_DRV1", "1uF 10V", "0402", 77.5, 54.8, 0.0, "F.Cu",
             "VIN_5V", "GND", "GRM155R61A105KE15D", "Murata", "C52923",
             "1uF 10V X5R 0402 LMG1020 Local Decoupling Cap", "Step-Load Calibrator")

    # --- 5. Six Amphenol 901-144-8RFX 50-Ohm Coax SMA Ports ---
    sma_specs = [
        ("J1", "SMA_VO_KELVIN", 52.0, 77.5, "VO_FB_K", "V_O Off-Chip Kelvin Sense Coax SMA"),
        ("J2", "SMA_VCORE_DIE", 91.5, 62.0, "V_CORE_SNS_K", "V_CORE On-Die Kelvin Sense Coax SMA"),
        ("J3", "SMA_SW_10TO1",  36.0, 77.5, "SW_PROBE_50", "SW Node 10:1 50-Ohm Probe Coax SMA"),
        ("J4", "SMA_VC_MON",    91.5, 48.0, "VC_MON_ISO", "Type-II OTA V_C Compensation Monitor SMA"),
        ("J5", "SMA_TRIG_OUT",  91.5, 34.0, "TRIG_OUT_SYNC", "Oscilloscope Sync Trigger Coax SMA"),
        ("J6", "SMA_EXT_CLK",   91.5, 20.0, "EXT_CLK_SMA", "External 100-MHz RF Clock Input SMA"),
    ]
    for ref, val, sx, sy, snet, desc in sma_specs:
        gnd_for_sma = "VSS_CORE_SNS_K" if ref == "J2" else ("PGND_K" if ref == "J1" else "GND")
        comps.append(CompDef(
            ref, val, "Connector_Coaxial:SMA_Amphenol_901-144-8RFX_Vertical",
            sx, sy, 0.0, "F.Cu", "901-144-8RFX", "Amphenol RF", "C496550",
            desc, 7.6, 7.6, make_sma_pads(snet, gnd_for_sma), section="SMA Coax Probes"
        ))

    # SMA support components
    add_2pin("R_VC_ISO", "1.0k 1%", "0402", 83.5, 48.0, 0.0, "F.Cu",
             "VC_MON", "VC_MON_ISO", "RC0402FR-071KL", "Yageo", "C11702",
             "1.0 kOhm 0402 Isolation Resistor for VC_MON Scope Probe", "Probing")
    add_2pin("R_CLK_TERM", "49.9R 1%", "0402", 84.0, 20.0, 0.0, "F.Cu",
             "EXT_CLK_SMA", "GND", "ERJ-2RKF49R9X", "Panasonic", "C25076",
             "49.9 Ohm 1% 0402 50-Ohm RF Termination for EXT_CLK_100M", "Clocking")
    add_2pin("C_CLK_AC", "100nF 16V", "0402", 80.5, 20.0, 0.0, "F.Cu",
             "EXT_CLK_SMA", "EXT_CLK_AC", "GRM155R71C104KA88D", "Murata", "C1525",
             "100nF 0402 AC Coupling Cap for External Clock SMA", "Clocking")
    add_2pin("R_VSS_K_TIE", "0R 0402", "0402", 83.5, 62.0, 0.0, "F.Cu",
             "VSS_CORE_SNS_K", "GND", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Optional Shield Return Tie for On-Die Kelvin SMA J2", "Kelvin Sense")
    add_2pin("R_VFF_PD", "10k 1%", "0402", 66.0, 45.0, 0.0, "F.Cu",
             "VFF_EXT_OVR", "GND", "RC0402FR-0710KL", "Yageo", "C25744",
             "10 kOhm Pull-Down on External Analog Feedforward Override Pin", "Analog Bias")

    # --- 6. Precision Power Tree, Dual INA240 Efficiency Monitors & DAC8562 ---
    # J7: 5V Bench Power Input Terminal Block (Phoenix 1729128)
    comps.append(CompDef(
        "J7", "VIN_5V_BENCH", "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm",
        10.0, 70.0, 0.0, "F.Cu", "1729128", "Phoenix Contact", "C395909",
        "2-Pos 5.08mm 5V Bench Power Input Terminal Block",
        10.16, 8.20, [
            PadDef("1", -2.54, 0.0, 2.50, 2.50, "circle", "thru_hole", 1.30, "VIN_5V", "5V_IN"),
            PadDef("2", +2.54, 0.0, 2.50, 2.50, "circle", "thru_hole", 1.30, "GND", "GND"),
        ], section="Power Tree"
    ))
    add_2pin("C_BULK1", "47uF 10V", "1206", 18.5, 67.5, 0.0, "F.Cu",
             "VIN_5V", "GND", "GRM31CR61A476ME15L", "Murata", "C96123",
             "47uF 10V X5R 1206 5V Rail Bulk Input Capacitor", "Power Tree")
    add_2pin("C_BULK2", "47uF 10V", "1206", 18.5, 72.5, 0.0, "F.Cu",
             "VIN_5V", "GND", "GRM31CR61A476ME15L", "Murata", "C96123",
             "47uF 10V X5R 1206 5V Rail Bulk Input Capacitor", "Power Tree")

    # U2: TPS7A4700RGWT (PVDD18_RAW -> R_SNS_IN -> PVDD18, 1.8V 1A Ultra-Low-Noise LDO)
    u2_pins = [
        ("OUT1", "PVDD18_RAW"), ("OUT2", "PVDD18_RAW"), ("SENSE", "PVDD18_RAW"), ("GND1", "GND"), ("NC1", "GND"),
        ("1P6V", "GND"), ("0P8V", "GND"), ("0P4V", "GND"), ("0P2V", "GND"), ("0P1V", "GND"),
        ("NC2", "GND"), ("6P4V", "GND"), ("EN", "VIN_5V"), ("IN1", "VIN_5V"), ("IN2", "VIN_5V"),
        ("IN3", "VIN_5V"), ("NR", "U2_NR"), ("GND2", "GND"), ("0P05V", "GND"), ("3P2V", "GND"),
    ]
    comps.append(CompDef(
        "U2", "TPS7A4700RGWT", "Package_DFN_QFN:VQFN-20-1EP_5x5mm_P0.5mm_EP3.1x3.1mm",
        14.0, 54.0, 0.0, "F.Cu", "TPS7A4700RGWT", "Texas Instruments", "C140844",
        "1.8V 1A 4uVrms Ultra-Low-Noise RF LDO for PVDD18",
        5.0, 5.0, make_qfn20_pads(u2_pins), section="Power Tree"
    ))
    add_2pin("C_U2_IN", "10uF 10V", "0603", 8.5, 54.0, 0.0, "F.Cu",
             "VIN_5V", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 LDO Input Cap (U2)", "Power Tree")
    add_2pin("C_U2_OUT", "10uF 10V", "0603", 19.5, 54.0, 0.0, "F.Cu",
             "PVDD18_RAW", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 LDO Output Cap (U2)", "Power Tree")
    add_2pin("C_U2_NR", "1uF 10V", "0402", 14.0, 49.0, 0.0, "F.Cu",
             "U2_NR", "GND", "GRM155R61A105KE15D", "Murata", "C52923",
             "1uF 0402 Noise Reduction Cap (U2)", "Power Tree")

    # U3: TPS7A4700RGWT (VDDIO_18, 1.8V 1A LDO)
    u3_pins = [
        ("OUT1", "VDDIO_18"), ("OUT2", "VDDIO_18"), ("SENSE", "VDDIO_18"), ("GND1", "GND"), ("NC1", "GND"),
        ("1P6V", "GND"), ("0P8V", "GND"), ("0P4V", "GND"), ("0P2V", "GND"), ("0P1V", "GND"),
        ("NC2", "GND"), ("6P4V", "GND"), ("EN", "VIN_5V"), ("IN1", "VIN_5V"), ("IN2", "VIN_5V"),
        ("IN3", "VIN_5V"), ("NR", "U3_NR"), ("GND2", "GND"), ("0P05V", "GND"), ("3P2V", "GND"),
    ]
    comps.append(CompDef(
        "U3", "TPS7A4700RGWT", "Package_DFN_QFN:VQFN-20-1EP_5x5mm_P0.5mm_EP3.1x3.1mm",
        14.0, 41.5, 0.0, "F.Cu", "TPS7A4700RGWT", "Texas Instruments", "C140844",
        "1.8V 1A Low-Noise LDO for VDDIO_18 Digital IO Ring",
        5.0, 5.0, make_qfn20_pads(u3_pins), section="Power Tree"
    ))
    add_2pin("C_U3_IN", "10uF 10V", "0603", 8.5, 41.5, 0.0, "F.Cu",
             "VIN_5V", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 LDO Input Cap (U3)", "Power Tree")
    add_2pin("C_U3_OUT", "10uF 10V", "0603", 19.5, 41.5, 0.0, "F.Cu",
             "VDDIO_18", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 LDO Output Cap (U3)", "Power Tree")
    add_2pin("C_U3_NR", "1uF 10V", "0402", 14.0, 36.5, 0.0, "F.Cu",
             "U3_NR", "GND", "GRM155R61A105KE15D", "Murata", "C52923",
             "1uF 0402 Noise Reduction Cap (U3)", "Power Tree")

    # U4: LT3045EMSE (AVDD18 = 1.8V, 0.8 uVrms Ultra-Low-Noise Analog LDO, MSOP-10)
    u4_pins = [
        ("IN1", "VIN_5V"), ("IN2", "VIN_5V"), ("EN", "VIN_5V"), ("PG", "U4_PG"), ("ILIM", "GND"),
        ("PGFB", "AVDD18"), ("SET", "U4_SET"), ("GND", "GND"), ("OUTS", "AVDD18"), ("OUT", "AVDD18"),
    ]
    comps.append(CompDef(
        "U4", "LT3045EMSE", "Package_SO:MSOP-10-1EP_3x3mm_P0.5mm_EP1.68x1.88mm",
        14.0, 30.5, 0.0, "F.Cu", "LT3045EMSE#PBF", "Analog Devices", "C655290",
        "1.8V 500mA 0.8uVrms Ultra-Low-Noise Analog LDO for AVDD18",
        3.0, 3.0, make_ic_2row(10, 0.50, 4.40, 1.00, 0.25, u4_pins, (1.68, 1.88, "GND")), section="Power Tree"
    ))
    add_2pin("R_SET_U4", "18.0k 0.1%", "0402", 19.5, 32.0, 0.0, "F.Cu",
             "U4_SET", "GND", "ERA-2AEB183X", "Panasonic", "C25761",
             "18.0 kOhm 0.1% LT3045 Voltage-Set Resistor (100uA x 18k = 1.80V)", "Power Tree")
    add_2pin("C_U4_OUT", "10uF 10V", "0603", 19.5, 29.0, 0.0, "F.Cu",
             "AVDD18", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 Quiet Analog Output Cap (AVDD18)", "Power Tree")

    # U5: LT3045EMSE (AVDD09 = 0.9V, 0.8 uVrms Ultra-Low-Noise Analog LDO, MSOP-10)
    u5_pins = [
        ("IN1", "VIN_5V"), ("IN2", "VIN_5V"), ("EN", "VIN_5V"), ("PG", "U5_PG"), ("ILIM", "GND"),
        ("PGFB", "AVDD09"), ("SET", "U5_SET"), ("GND", "GND"), ("OUTS", "AVDD09"), ("OUT", "AVDD09"),
    ]
    comps.append(CompDef(
        "U5", "LT3045EMSE", "Package_SO:MSOP-10-1EP_3x3mm_P0.5mm_EP1.68x1.88mm",
        14.0, 20.5, 0.0, "F.Cu", "LT3045EMSE#PBF", "Analog Devices", "C655290",
        "0.9V 500mA 0.8uVrms Ultra-Low-Noise Analog LDO for AVDD09 Sensor Rail",
        3.0, 3.0, make_ic_2row(10, 0.50, 4.40, 1.00, 0.25, u5_pins, (1.68, 1.88, "GND")), section="Power Tree"
    ))
    add_2pin("R_SET_U5", "9.09k 0.1%", "0402", 19.5, 22.0, 0.0, "F.Cu",
             "U5_SET", "GND", "ERA-2AEB9091X", "Panasonic", "C25915",
             "9.09 kOhm 0.1% LT3045 Voltage-Set Resistor (100uA x 9.09k = 0.909V)", "Power Tree")
    add_2pin("C_U5_OUT", "10uF 10V", "0603", 19.5, 19.0, 0.0, "F.Cu",
             "AVDD09", "GND", "GRM188R61A106KAAL", "Murata", "C19702",
             "10uF 0603 Quiet Analog Output Cap (AVDD09)", "Power Tree")

    # U11: TLV75533PDBVR (3.3V Auxiliary LDO for DAC8562, INA240, Si5351A)
    comps.append(CompDef(
        "U11", "TLV75533PDBVR", "Package_TO_SOT_SMD:SOT-23-5",
        26.0, 41.5, 0.0, "F.Cu", "TLV75533PDBVR", "Texas Instruments", "C475285",
        "3.3V 500mA Auxiliary LDO for DAC8562 / INA240 / Si5351A",
        2.9, 1.6, [
            PadDef("1", -1.20, -0.95, 0.95, 0.55, "roundrect", "smd", 0.0, "VIN_5V", "IN"),
            PadDef("2", -1.20,  0.00, 0.95, 0.55, "roundrect", "smd", 0.0, "GND", "GND"),
            PadDef("3", -1.20, +0.95, 0.95, 0.55, "roundrect", "smd", 0.0, "VIN_5V", "EN"),
            PadDef("4", +1.20, +0.95, 0.95, 0.55, "roundrect", "smd", 0.0, "GND", "NC"),
            PadDef("5", +1.20, -0.95, 0.95, 0.55, "roundrect", "smd", 0.0, "3V3_AUX", "OUT"),
        ], section="Power Tree"
    ))
    add_2pin("C_U11_OUT", "4.7uF 6.3V", "0402", 30.5, 41.5, 0.0, "F.Cu",
             "3V3_AUX", "GND", "GRM155R60J475ME47D", "Murata", "C23733",
             "4.7uF 0402 3V3_AUX Output Cap", "Power Tree")

    # U7 & U8: Dual INA240A2PWR (50 V/V High-Side Current Monitors for 0.2% Efficiency Metrology)
    add_2pin("R_SNS_IN", "0.02R 0.5%", "0805", 25.5, 51.0, 0.0, "F.Cu",
             "PVDD18_RAW", "PVDD18", "WSL0805R0200FEA", "Vishay Dale", "C412894",
             "0.02 Ohm 0.5% 0805 Kelvin Shunt for PVDD18 Input Current Measurement", "Efficiency Metrology")
    u7_pins = [
        ("IN+", "PVDD18_RAW"), ("GND", "GND"), ("REF2", "GND"), ("NC", "GND"),
        ("OUT", "IIN_MON_V"), ("VS", "3V3_AUX"), ("REF1", "GND"), ("IN-", "PVDD18"),
    ]
    comps.append(CompDef(
        "U7", "INA240A2PWR", "Package_SO:TSSOP-8_4.4x3mm_P0.65mm",
        26.5, 56.5, 0.0, "F.Cu", "INA240A2PWR", "Texas Instruments", "C413850",
        "50V/V Precision Bidirectional Current Sense Amp (PVDD18 Input Current)",
        4.4, 3.0, make_ic_2row(8, 0.65, 5.80, 1.25, 0.40, u7_pins), section="Efficiency Metrology"
    ))

    add_2pin("R_SNS_OUT", "0.02R 0.5%", "0805", 25.5, 62.0, 0.0, "F.Cu",
             "VDD_CORE", "VO_AUX_LOAD", "WSL0805R0200FEA", "Vishay Dale", "C412894",
             "0.02 Ohm 0.5% 0805 Kelvin Shunt for V_O Output Current Bench Sweep", "Efficiency Metrology")
    u8_pins = [
        ("IN+", "VDD_CORE"), ("GND", "GND"), ("REF2", "GND"), ("NC", "GND"),
        ("OUT", "IOUT_MON_V"), ("VS", "3V3_AUX"), ("REF1", "GND"), ("IN-", "VO_AUX_LOAD"),
    ]
    comps.append(CompDef(
        "U8", "INA240A2PWR", "Package_SO:TSSOP-8_4.4x3mm_P0.65mm",
        26.5, 67.5, 0.0, "F.Cu", "INA240A2PWR", "Texas Instruments", "C413850",
        "50V/V Precision Bidirectional Current Sense Amp (V_O Output Current)",
        4.4, 3.0, make_ic_2row(8, 0.65, 5.80, 1.25, 0.40, u8_pins), section="Efficiency Metrology"
    ))

    # U9: TI DAC8562SDGSR (16-bit Dual SPI DAC -> VREF_IN 0.7-1.3V DVFS + IBIAS_IN 20uA)
    u9_pins = [
        ("VOUTA", "DAC_VOUTA"), ("VREFIN", "DAC_VREF_INT"), ("VDD", "3V3_AUX"), ("VOUTB", "DAC_VOUTB"), ("GND", "GND"),
        ("CLR", "3V3_AUX"), ("LDAC", "GND"), ("SCLK", "SPI_SCLK"), ("SYNC", "DAC_CS_N"), ("DIN", "SPI_MOSI"),
    ]
    comps.append(CompDef(
        "U9", "DAC8562SDGSR", "Package_SO:VSSOP-10_3x3mm_P0.5mm",
        28.0, 30.5, 0.0, "F.Cu", "DAC8562SDGSR", "Texas Instruments", "C481885",
        "16-Bit Dual SPI DAC (Ch A: VREF_IN 0.7-1.3V DVFS; Ch B: IBIAS_IN 20uA)",
        3.0, 3.0, make_ic_2row(10, 0.50, 4.40, 1.00, 0.25, u9_pins), section="Analog Bias"
    ))
    add_2pin("C_DAC_REF", "100nF 16V", "0402", 28.0, 26.2, 0.0, "F.Cu",
             "DAC_VREF_INT", "GND", "GRM155R71C104KA88D", "Murata", "C1525",
             "100nF 0402 Internal 2.5V Reference Bypass Cap for DAC8562", "Analog Bias")
    add_2pin("R_VREF_F", "1.0k 0.1%", "0402", 34.0, 32.0, 0.0, "F.Cu",
             "DAC_VOUTA", "VREF_IN", "ERA-2AEB102X", "Panasonic", "C25740",
             "1.0 kOhm 0.1% RC Low-Pass Filter Resistor for VREF_IN", "Analog Bias")
    add_2pin("C_VREF_F", "100nF C0G", "0402", 37.5, 32.0, 0.0, "F.Cu",
             "VREF_IN", "GND", "GRM1555C1E104JA01D", "Murata", "C307331",
             "100nF C0G 0402 Low-Noise Filter Cap for VREF_IN", "Analog Bias")
    add_2pin("R_IBIAS", "50.0k 0.1%", "0402", 34.0, 29.0, 0.0, "F.Cu",
             "DAC_VOUTB", "IBIAS_IN", "ERA-2AEB503X", "Panasonic", "C25824",
             "50.0 kOhm 0.1% Precision Bias Resistor (1.000V / 50k = 20.0 uA IBIAS_IN)", "Analog Bias")

    # U10: Si5351A-B-GT Backup PLL Clock Generator + 25 MHz Crystal Y1
    u10_pins = [
        ("VDD", "3V3_AUX"), ("XA", "XTAL_XA"), ("XB", "XTAL_XB"), ("SCL", "I2C_SCL"), ("SDA", "I2C_SDA"),
        ("CLK2", "SI_CLK_AUX"), ("VDDO", "VDDIO_18"), ("GND", "GND"), ("CLK1", "SI_CLK10M"), ("CLK0", "SI_CLK100M"),
    ]
    comps.append(CompDef(
        "U10", "Si5351A-B-GT", "Package_SO:MSOP-10_3x3mm_P0.5mm",
        78.0, 28.0, 0.0, "F.Cu", "Si5351A-B-GT", "Skyworks / Silicon Labs", "C107428",
        "I2C Programmable Backup Dual-Output PLL Clock Generator (100MHz + 10MHz)",
        3.0, 3.0, make_ic_2row(10, 0.50, 4.40, 1.00, 0.25, u10_pins), section="Clocking"
    ))
    comps.append(CompDef(
        "Y1", "25MHz 10ppm", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
        78.0, 35.0, 0.0, "F.Cu", "ABM8-25.000MHZ-B2-T", "Abracon", "C9006",
        "25.000 MHz 10ppm 18pF SMD Crystal for Si5351A",
        3.2, 2.5, [
            PadDef("1", -1.10, -0.85, 1.00, 0.90, "roundrect", "smd", 0.0, "XTAL_XA", "X1"),
            PadDef("2", +1.10, -0.85, 1.00, 0.90, "roundrect", "smd", 0.0, "GND", "GND1"),
            PadDef("3", +1.10, +0.85, 1.00, 0.90, "roundrect", "smd", 0.0, "XTAL_XB", "X2"),
            PadDef("4", -1.10, +0.85, 1.00, 0.90, "roundrect", "smd", 0.0, "GND", "GND2"),
        ], section="Clocking"
    ))
    add_2pin("C_U10", "100nF 16V", "0402", 72.5, 28.0, 0.0, "F.Cu",
             "3V3_AUX", "GND", "GRM155R71C104KA88D", "Murata", "C1525",
             "100nF 0402 Bypass Cap for Si5351A", "Clocking")
    # 0-Ohm DNP clock selection resistors (default: clocks driven from Nexys Video FMC-LPC!)
    add_2pin("R_CLK_M1", "0R DNP", "0402", 72.5, 23.0, 0.0, "F.Cu",
             "SI_CLK100M", "CLK_100M_IN", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Option Resistor: Si5351A 100MHz Backup Clock Mux (DNP default)", "Clocking")
    comps[-1].dnp = True
    add_2pin("R_CLK_M2", "0R DNP", "0402", 72.5, 25.2, 0.0, "F.Cu",
             "SI_CLK10M", "CLK_10M_IN", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Option Resistor: Si5351A 10MHz Backup Clock Mux (DNP default)", "Clocking")
    comps[-1].dnp = True
    add_2pin("R_CLK_M3", "0R DNP", "0402", 76.5, 20.0, 0.0, "F.Cu",
             "EXT_CLK_AC", "CLK_100M_IN", "RC0402JR-070RL", "Yageo", "C17168",
             "0 Ohm Option Resistor: External RF SMA 100MHz Clock Mux (DNP default)", "Clocking")
    comps[-1].dnp = True

    # --- 7. J8: Samtec ASP-134604-01 FMC-LPC 160-Pin FPGA Mezzanine Connector ---
    comps.append(CompDef(
        "J8", "ASP-134604-01", "Connector_Samtec_SEARAY:Samtec_ASP-134604-01_FMC-LPC_4x40_P1.27mm",
        50.0, 13.5, 0.0, "F.Cu", "ASP-134604-01", "Samtec", "C5142891",
        "160-Pin FMC-LPC Connector (Mates Directly with Digilent Nexys Video VADJ=1.8V)",
        54.0, 8.0, make_fmc_lpc_pads(), section="FPGA Interface"
    ))

    # --- 8. Precision Test Points for Bench Efficiency & Shunt Calibration ---
    tp_specs = [
        ("TP1", "TP_IIN",  32.5, 58.0, "IIN_MON_V",  "INA240 PVDD18 Input Current Monitor (1 V/A)"),
        ("TP2", "TP_IOUT", 32.5, 69.0, "IOUT_MON_V", "INA240 V_O Output Current Monitor (1 V/A)"),
        ("TP3", "TP_SHUNT", 72.0, 62.5, "STEP_LOAD_S", "Step-Load 0.05-Ohm Shunt Kelvin Scope Probe"),
        ("TP4", "TP_VO",    59.5, 68.0, "VDD_CORE",    "DMM V_O DC Accuracy Test Point"),
        ("TP5", "TP_GND",   64.0, 68.0, "GND",         "DMM Ground Return Test Point"),
        ("TP6", "TP_AUXLD", 32.5, 62.0, "VO_AUX_LOAD", "External Electronic Load Tap (via R_SNS_OUT)"),
    ]
    for ref, val, tx, ty, net, desc in tp_specs:
        comps.append(CompDef(
            ref, val, "TestPoint:TestPoint_THTPad_D1.5mm_Drill0.9mm",
            tx, ty, 0.0, "F.Cu", "5001", "Keystone Electronics", "C238126",
            desc, 2.0, 2.0, [
                PadDef("1", 0.0, 0.0, 1.60, 1.60, "circle", "thru_hole", 0.90, net, "TP")
            ], section="Test Points"
        ))

    # --- 9. Four M3 Corner Mounting Holes ---
    for idx, (mx, my) in enumerate([(5.0, 5.0), (95.0, 5.0), (5.0, 80.0), (95.0, 80.0)], start=1):
        comps.append(CompDef(
            f"H{idx}", "MountingHole_M3", "MountingHole:MountingHole_3.2mm_M3_Pad",
            mx, my, 0.0, "F.Cu", "M3-STANDOFF-NPTH", "Generic", "N/A",
            "M3 Corner Mounting Hole (3.2 mm Drill)", 6.0, 6.0, [
                PadDef("1", 0.0, 0.0, 5.60, 5.60, "circle", "thru_hole", 3.20, "GND", "MH")
            ], dnp=True, section="Mechanical"
        ))

    # ========================================================================
    # Build Net Registry
    # ========================================================================
    net_names_set = set()
    for c in comps:
        for p in c.pads:
            if p.net:
                net_names_set.add(p.net)
    net_names = [""] + sorted(net_names_set)
    net_ids: Dict[str, int] = {name: idx for idx, name in enumerate(net_names)}

    # ========================================================================
    # Build Zones (Solid Planes + Split Power Planes + Buck Hot-Loop Pours)
    # ========================================================================
    zones: List[ZoneDef] = [
        # L2 (In1.Cu): Unbroken solid PGND/GND plane (0.0994 mm beneath L1!)
        ZoneDef("GND", "In1.Cu", [(0.6, 0.6), (99.4, 0.6), (99.4, 84.4), (0.6, 84.4)], priority=0, clearance=0.20),
        # L5 (In4.Cu): Second solid GND shielding plane
        ZoneDef("GND", "In4.Cu", [(0.6, 0.6), (99.4, 0.6), (99.4, 84.4), (0.6, 84.4)], priority=0, clearance=0.20),
        # L3 (In2.Cu): Split low-impedance Power Planes (non-overlapping, >= 0.5 mm gap!)
        ZoneDef("VIN_5V",   "In2.Cu", [(1.0, 46.0), (22.0, 46.0), (22.0, 83.5), (1.0, 83.5)], priority=1, clearance=0.25),
        ZoneDef("PVDD18",   "In2.Cu", [(23.0, 46.0), (49.0, 46.0), (49.0, 60.0), (23.0, 60.0)], priority=1, clearance=0.25),
        ZoneDef("VDD_CORE", "In2.Cu", [(49.8, 38.0), (66.0, 38.0), (66.0, 71.0), (49.8, 71.0)], priority=1, clearance=0.25),
        ZoneDef("VDDIO_18", "In2.Cu", [(1.0, 35.0), (49.0, 35.0), (49.0, 45.2), (1.0, 45.2)], priority=1, clearance=0.25),
        ZoneDef("AVDD18",   "In2.Cu", [(1.0, 26.0), (57.0, 26.0), (57.0, 34.2), (1.0, 34.2)], priority=1, clearance=0.25),
        ZoneDef("AVDD09",   "In2.Cu", [(1.0, 16.0), (57.0, 16.0), (57.0, 25.2), (1.0, 25.2)], priority=1, clearance=0.25),
        ZoneDef("3V3_AUX",  "In2.Cu", [(23.0, 61.0), (49.0, 61.0), (49.0, 74.0), (23.0, 74.0)], priority=1, clearance=0.25),
        # L1 (F.Cu): Ultra-tight Buck Hot-Loop Local Copper Pours
        ZoneDef("SW",       "F.Cu", [(48.0, 48.2), (50.1, 48.2), (50.1, 54.0), (48.0, 54.0)], priority=2, clearance=0.18),
        ZoneDef("VDD_CORE", "F.Cu", [(50.9, 48.2), (55.2, 48.2), (55.2, 55.6), (50.9, 55.6)], priority=2, clearance=0.18),
        ZoneDef("PVDD18",   "F.Cu", [(45.4, 48.2), (47.9, 48.2), (47.9, 54.2), (45.4, 54.2)], priority=2, clearance=0.18),
    ]

    # ========================================================================
    # Build Vias & Conflict-Free DRC-Clean Traces Across All 6 Layers
    # ========================================================================
    segments: List[SegmentDef] = []
    vias: List[ViaDef] = []

    # 1) 5x5 Thermal & PGND Via Array directly inside U1 EPAD (0.30 mm drill / 0.55 mm pad)
    for gx in (-1.90, -0.95, 0.0, 0.95, 1.90):
        for gy in (-1.90, -0.95, 0.0, 0.95, 1.90):
            vias.append(ViaDef(round(50.0 + gx, 3), round(44.0 + gy, 3), 0.55, 0.30, "GND"))

    # Helper to gather every world pad position per net
    net_pads: Dict[str, List[Tuple[CompDef, PadDef, float, float]]] = {}
    for c in comps:
        for p in c.pads:
            if p.net:
                wx, wy = pad_world_xy(c, p)
                net_pads.setdefault(p.net, []).append((c, p, wx, wy))

    # Build a spatial obstacle map of all existing pads and vias per layer so every placed
    # via & trace maintains strict >= 0.15 mm clearance to every other net!
    GRID = 0.35  # mm -> 0.35 - 0.18 = 0.17 mm clearance (> 0.15 mm JLCPCB 6L min!)
    NX = int(round(BOARD_W / GRID)) + 1
    NY = int(round(BOARD_H / GRID)) + 1

    def snap_g(val: float) -> float:
        return round(round(val / GRID) * GRID, 4)

    all_pads_world: List[Tuple[str, str, float, float, float, float]] = []
    for c in comps:
        for p in c.pads:
            wx, wy = pad_world_xy(c, p)
            pw, ph = (p.h, p.w) if int(round(c.rot)) % 180 == 90 else (p.w, p.h)
            layer_tag = "TH" if p.pad_type == "thru_hole" else c.layer
            all_pads_world.append((layer_tag, p.net, wx, wy, pw, ph))

    def seg_to_pt_dist(x1: float, y1: float, x2: float, y2: float, px: float, py: float) -> float:
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    def seg_is_clear_on_layer(x1: float, y1: float, x2: float, y2: float,
                              w: float, layer: str, net: str, min_clr: float = 0.155) -> bool:
        half_w = w / 2.0
        # Check against all pads on same layer (or TH)
        for ltag, pnet, px, py, pw, ph in all_pads_world:
            if pnet == net:
                continue
            if ltag != "TH" and ltag != layer:
                continue
            # Sample along segment for accurate box distance
            steps = max(2, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 0.10)))
            for k in range(steps + 1):
                t = k / steps
                sx = x1 + t * (x2 - x1)
                sy = y1 + t * (y2 - y1)
                ddx = max(0.0, abs(sx - px) - pw / 2.0)
                ddy = max(0.0, abs(sy - py) - ph / 2.0)
                if math.hypot(ddx, ddy) < half_w + min_clr:
                    return False
        # Check against existing vias
        for v in vias:
            if v.net == net:
                continue
            if seg_to_pt_dist(x1, y1, x2, y2, v.x, v.y) < half_w + v.size / 2.0 + min_clr:
                return False
        # Check against existing segments on same layer
        for s in segments:
            if s.layer != layer or s.net == net:
                continue
            # Quick bbox reject
            pad_r = half_w + s.width / 2.0 + min_clr
            if max(x1, x2) + pad_r < min(s.x1, s.x2) or min(x1, x2) - pad_r > max(s.x1, s.x2):
                continue
            if max(y1, y2) + pad_r < min(s.y1, s.y2) or min(y1, y2) - pad_r > max(s.y1, s.y2):
                continue
            steps = max(2, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 0.10)))
            for k in range(steps + 1):
                t = k / steps
                sx = x1 + t * (x2 - x1)
                sy = y1 + t * (y2 - y1)
                if seg_to_pt_dist(s.x1, s.y1, s.x2, s.y2, sx, sy) < pad_r:
                    return False
        return True

    def via_is_clear(vx: float, vy: float, r_via: float, net: str, min_clr: float = 0.165) -> bool:
        if vx < 1.4 or vx > BOARD_W - 1.4 or vy < 1.4 or vy > BOARD_H - 1.4:
            return False
        for ltag, pnet, px, py, pw, ph in all_pads_world:
            if pnet == net:
                continue
            dx = max(0.0, abs(vx - px) - pw / 2.0)
            dy = max(0.0, abs(vy - py) - ph / 2.0)
            if math.hypot(dx, dy) < r_via + min_clr:
                return False
        for v in vias:
            if v.net == net:
                continue
            if math.hypot(vx - v.x, vy - v.y) < max(0.80, r_via + v.size / 2.0 + min_clr):
                return False
        for s in segments:
            if s.net == net:
                continue
            if seg_to_pt_dist(s.x1, s.y1, s.x2, s.y2, vx, vy) < r_via + s.width / 2.0 + min_clr:
                return False
        return True

    def place_fanout_via(wx: float, wy: float, layer: str, net: str,
                         v_size: float = 0.45, v_drill: float = 0.20,
                         prefer_pts: Optional[List[Tuple[float, float, Optional[Tuple[float, float]]]]] = None) -> Tuple[float, float]:
        """Place a clean grid-snapped fanout via + guaranteed DRC-clear escape trace."""
        r_v = v_size / 2.0
        w_tr = 0.20 if net in ("GND", "PVDD18", "VDD_CORE", "VIN_5V") else 0.16
        candidates: List[Tuple[float, float, Optional[Tuple[float, float]]]] = []
        if prefer_pts:
            candidates.extend(prefer_pts)
        # Add systematic grid-snapped spiral around pad (always using 0.16 mm escape trace for tight pitches)
        if wx > 44.0 and wx < 56.0 and wy > 38.0 and wy < 50.0:
            w_tr = 0.16
        for rad in [0.70, 1.05, 1.40, 1.75, 2.10, 2.60, 3.20, 4.00]:
            for ang_deg in range(0, 360, 15):
                ang = math.radians(ang_deg)
                candidates.append((snap_g(wx + rad * math.cos(ang)), snap_g(wy + rad * math.sin(ang)), None))

        for vx_raw, vy_raw, elbow in candidates:
            vx, vy = snap_g(vx_raw), snap_g(vy_raw)
            if not via_is_clear(vx, vy, r_v, net):
                continue
            if elbow is not None:
                ex, ey = elbow
                if seg_is_clear_on_layer(wx, wy, ex, ey, w_tr, layer, net) and \
                   seg_is_clear_on_layer(ex, ey, vx, vy, w_tr, layer, net):
                    vias.append(ViaDef(vx, vy, v_size, v_drill, net))
                    if math.hypot(ex - wx, ey - wy) > 1e-4:
                        segments.append(SegmentDef(wx, wy, ex, ey, w_tr, layer, net))
                    if math.hypot(vx - ex, vy - ey) > 1e-4:
                        segments.append(SegmentDef(ex, ey, vx, vy, w_tr, layer, net))
                    return (vx, vy)
            else:
                if seg_is_clear_on_layer(wx, wy, vx, vy, w_tr, layer, net):
                    vias.append(ViaDef(vx, vy, v_size, v_drill, net))
                    if math.hypot(vx - wx, vy - wy) > 1e-4:
                        segments.append(SegmentDef(wx, wy, vx, vy, w_tr, layer, net))
                    return (vx, vy)
        raise RuntimeError(f"Could not place clear fanout via for net {net} near ({wx}, {wy})")

    # 2) Direct heavy F.Cu traces for the 10-MHz Buck Hot Loop (SW, PVDD18, VDD_CORE)
    #    SW: U1 Pins 5..8 -> L1 Pad 1 (49.05, 52.6) -> R_SW_P Pad 1 (46.02, 57.4)
    for pin_num in ("5", "6", "7", "8"):
        u1 = comps[0]
        p = next(pp for pp in u1.pads if pp.num == pin_num)
        wx, wy = pad_world_xy(u1, p)
        segments.append(SegmentDef(wx, wy, wx, 49.4, 0.22, "F.Cu", "SW"))
    segments.append(SegmentDef(48.35, 49.4, 49.75, 49.4, 0.34, "F.Cu", "SW"))
    segments.append(SegmentDef(49.05, 49.4, 49.05, 52.6, 1.30, "F.Cu", "SW"))
    # Tap SW cleanly from L1 pad 1 south-west to R_SW_P pad 1
    segments.append(SegmentDef(49.05, 52.6, 49.05, 55.8, 0.30, "F.Cu", "SW"))
    segments.append(SegmentDef(49.05, 55.8, 46.02, 55.8, 0.25, "F.Cu", "SW"))
    segments.append(SegmentDef(46.02, 55.8, 46.02, 57.4, 0.25, "F.Cu", "SW"))

    #    PVDD18 Hot Loop: U1 Pins 1..4 -> clean North bus bar -> C1, C2, C3, C4 Pad 1 (all North!)
    for pin_num in ("1", "2", "3", "4"):
        p = next(pp for pp in comps[0].pads if pp.num == pin_num)
        wx, wy = pad_world_xy(comps[0], p)
        segments.append(SegmentDef(wx, wy, wx, 49.6, 0.22, "F.Cu", "PVDD18"))
    segments.append(SegmentDef(43.20, 49.6, 47.65, 49.6, 0.34, "F.Cu", "PVDD18"))
    for cref in ("C1", "C2", "C3", "C4"):
        cc = next(x for x in comps if x.ref == cref)
        p1x, p1y = pad_world_xy(cc, cc.pads[0])
        segments.append(SegmentDef(p1x, 49.6, p1x, p1y, 0.28, "F.Cu", "PVDD18"))

    #    VDD_CORE Hot Loop: L1 Pad 2 (51.35, 52.6) -> U1 Pins 13..14 -> North bus bar -> C5..C10 Pad 1 (all North!)
    for pin_num in ("13", "14"):
        p = next(pp for pp in comps[0].pads if pp.num == pin_num)
        wx, wy = pad_world_xy(comps[0], p)
        segments.append(SegmentDef(wx, wy, wx, 50.6, 0.25, "F.Cu", "VDD_CORE"))
    segments.append(SegmentDef(51.35, 50.6, 59.00, 50.6, 0.50, "F.Cu", "VDD_CORE"))
    segments.append(SegmentDef(51.35, 50.6, 51.35, 52.6, 1.00, "F.Cu", "VDD_CORE"))
    for cref in ("C5", "C6", "C7", "C8", "C9", "C10"):
        cc = next(x for x in comps if x.ref == cref)
        p1x, p1y = pad_world_xy(cc, cc.pads[0])
        segments.append(SegmentDef(p1x, 50.6, p1x, p1y, 0.28, "F.Cu", "VDD_CORE"))
    # Tap VDD_CORE from L1 Pad 2 south to R_KELV_P Pad 1 (52.12, 56.6)
    segments.append(SegmentDef(51.35, 52.6, 51.35, 56.6, 0.30, "F.Cu", "VDD_CORE"))
    segments.append(SegmentDef(51.35, 56.6, 52.12, 56.6, 0.25, "F.Cu", "VDD_CORE"))

    #    PGND Pins 9..12 directly into EPAD / L2 solid GND via bar
    for pin_num in ("9", "10", "11", "12"):
        p = next(pp for pp in comps[0].pads if pp.num == pin_num)
        wx, wy = pad_world_xy(comps[0], p)
        segments.append(SegmentDef(wx, wy, wx, 46.6, 0.25, "F.Cu", "GND"))

    # Helper to generate smart outward escape candidates for any component pad
    def escape_candidates(c: CompDef, p: PadDef, wx: float, wy: float) -> List[Tuple[float, float, Optional[Tuple[float, float]]]]:
        cands: List[Tuple[float, float, Optional[Tuple[float, float]]]] = []
        if c.ref == "U1":
            pnum = int(p.num)
            if 1 <= pnum <= 16:      # South edge (only Pins 15-16 VO_FB_K/PGND_K need signal fanout!)
                # Place clean vias in the 1.6mm channel between U1 South pads (48.775) and VDD_CORE bus (50.35),
                # or flare cleanly East past x=60!
                if pnum == 15:
                    # Go straight down to y=49.70 (passing clear of Pin 14 x=52.75 & Pin 16 bent east at 49.05), then East!
                    cands.append((54.60, 49.70, (53.25, 49.70)))
                    cands.append((55.30, 49.70, (53.25, 49.70)))
                    cands.append((56.35, 49.70, (53.25, 49.70)))
                elif pnum == 16:
                    # Bend immediately East at y=49.05 right outside pad edge (48.775) to leave room for Pin 15!
                    cands.append((56.00, 49.00, (53.75, 49.05)))
                    cands.append((57.05, 49.00, (53.75, 49.05)))
                    cands.append((58.10, 49.00, (53.75, 49.05)))
                else:
                    for st in [1.05, 1.75, 2.45]:
                        cands.append((wx, wy + st, (wx, wy + st)))
            elif 17 <= pnum <= 32:   # East edge -> exact parallel-45deg diverging radial fanout (0.71mm pitch!)
                idx_e = pnum - 17    # 0..15 from South (+3.75) to North (-3.75)
                d = 7.5 - idx_e
                s = 1.0 if d > 0 else -1.0
                x_elbow = 55.10 + (7.5 - abs(d)) * 0.50
                flare = abs(d) * 0.55 + 0.80
                for extra in (0.0, 0.70, 1.40, 2.10, 2.80):
                    dist = flare + (idx_e % 2) * 0.70 + extra
                    cands.append((x_elbow + dist, wy + s * dist, (x_elbow, wy)))
            elif 33 <= pnum <= 48:   # North edge -> exact parallel-45deg diverging radial fanout (0.71mm pitch!)
                idx_n = pnum - 33    # 0..15 from East (+3.75) to West (-3.75)
                d = 7.5 - idx_n
                s = 1.0 if d > 0 else -1.0
                y_elbow = 38.90 - (7.5 - abs(d)) * 0.50
                flare = abs(d) * 0.55 + 0.80
                for extra in (0.0, 0.70, 1.40, 2.10, 2.80):
                    dist = flare + (idx_n % 2) * 0.70 + extra
                    cands.append((wx + s * dist, y_elbow - dist, (wx, y_elbow)))
            elif 49 <= pnum <= 64:   # West edge -> exact parallel-45deg diverging radial fanout (0.71mm pitch!)
                idx_w = pnum - 49    # 0..15 from North (-3.75) to South (+3.75)
                d = idx_w - 7.5
                s = 1.0 if d > 0 else -1.0
                x_elbow = 44.90 - (7.5 - abs(d)) * 0.50
                flare = abs(d) * 0.55 + 0.80
                for extra in (0.0, 0.70, 1.40, 2.10, 2.80):
                    dist = flare + (idx_w % 2) * 0.70 + extra
                    cands.append((x_elbow - dist, wy + s * dist, (x_elbow, wy)))
        elif c.layer == "B.Cu":
            # Keep backside 0201 vias inside the annular cavity directly under U1!
            for dx, dy in [(0.0, 0.0), (0.55, 0.0), (-0.55, 0.0), (0.0, 0.55), (0.0, -0.55),
                           (0.90, 0.0), (-0.90, 0.0), (0.0, 0.90), (0.0, -0.90)]:
                cands.append((wx + dx, wy + dy, None))
        elif c.ref == "J8":
            # FMC-LPC 4 rows (C,D,G,H):
            # Row C (top) goes straight North; Row D ducks 0.635mm between cols then North!
            # Row H (bottom) goes straight South; Row G ducks 0.635mm between cols then South!
            row_ch = p.num[0]
            col_num = int(p.num[1:])
            dx_lane = 0.635 if (col_num % 2 == 1) else -0.635
            if row_ch == "C":
                for yo in [9.80, 8.75, 7.70, 6.65, 5.60]:
                    cands.append((wx, yo, (wx, yo)))
                    cands.append((wx + dx_lane, yo, (wx, 10.20)))
                    cands.append((wx - dx_lane, yo, (wx, 10.20)))
            elif row_ch == "D":
                for yo in [8.75, 7.70, 6.65, 5.60, 9.80]:
                    cands.append((wx + dx_lane, yo, (wx + dx_lane, wy)))
                    cands.append((wx - dx_lane, yo, (wx - dx_lane, wy)))
            elif row_ch == "H":
                for yo in [17.15, 18.20, 19.25, 20.30, 21.35]:
                    cands.append((wx, yo, (wx, yo)))
                    cands.append((wx + dx_lane, yo, (wx, 16.80)))
                    cands.append((wx - dx_lane, yo, (wx, 16.80)))
            else:  # Row G
                for yo in [18.20, 19.25, 20.30, 21.35, 17.15]:
                    cands.append((wx + dx_lane, yo, (wx + dx_lane, wy)))
                    cands.append((wx - dx_lane, yo, (wx - dx_lane, wy)))
        else:
            dx_p = 0.0 if abs(wx - c.x) < 0.15 else (0.75 if wx > c.x else -0.75)
            dy_p = 0.0 if abs(wy - c.y) < 0.15 else (0.75 if wy > c.y else -0.75)
            cands.append((wx + dx_p, wy + dy_p, None))
            cands.append((wx + dx_p * 1.6, wy + dy_p * 1.6, None))
            cands.append((wx, wy, None))
        return cands

    # 3) Connect ALL GND pads directly to L2/L5 unbroken solid GND planes!
    #    Skip U1 pins 9..12 (already tied into EPAD), U1 pin 65 (5x5 via grid), and TH pads
    #    For J8 GND pads: stitch every 3rd GND pad with a dedicated via (or all outer C/H GND pads)
    #    Wait: we want 100% electrical connectivity on every single pad, so give EVERY GND pad a clean via!
    for c, p, wx, wy in net_pads.get("GND", []):
        if p.pad_type == "thru_hole":
            continue
        if c.ref == "U1" and p.num in ("9", "10", "11", "12", "65"):
            continue
        if c.ref == "J8":
            # J8 GND pads can place a via right at their own 0.64 mm pad center (via-in-pad on GND!)
            # Wait: 0.45 mm via inside 0.64 mm pad is 100% inside the GND pad! And keeps 0.64mm clearance to neighbors!
            vias.append(ViaDef(wx, wy, 0.45, 0.20, "GND"))
            continue
        place_fanout_via(wx, wy, c.layer, "GND", v_size=0.45, v_drill=0.20,
                         prefer_pts=escape_candidates(c, p, wx, wy))

    # 4) Connect ALL Power Plane Nets via fanout vias to L3 (In2.Cu)
    plane_nets = ["PVDD18", "VDD_CORE", "VDDIO_18", "AVDD18", "AVDD09", "VIN_5V", "3V3_AUX"]
    for pnet in plane_nets:
        via_pts: List[Tuple[float, float]] = []
        for c, p, wx, wy in net_pads.get(pnet, []):
            if c.ref == "U1" and pnet == "PVDD18" and p.num in ("2", "3", "4"):
                continue
            if c.ref == "U1" and pnet == "VDD_CORE" and p.num == "14":
                continue
            if c.ref in ("C2", "C3", "C4") and pnet == "PVDD18":
                continue
            if c.ref in ("C6", "C7", "C8", "C9", "C10", "R_KELV_P") and pnet == "VDD_CORE":
                continue
            if p.pad_type == "thru_hole":
                via_pts.append((wx, wy))
                continue
            vx, vy = place_fanout_via(wx, wy, c.layer, pnet, v_size=0.45, v_drill=0.20,
                                      prefer_pts=escape_candidates(c, p, wx, wy))
            via_pts.append((vx, vy))
        net_pads[f"__VIAS_{pnet}"] = [(None, None, vx, vy) for vx, vy in via_pts]  # type: ignore

    # 5) Fan out EVERY remaining signal net's SMD pads cleanly to L4 (In3.Cu) vias
    skip_nets = {"GND", "SW"} | set(plane_nets)
    signal_nets = sorted(n for n in net_pads.keys() if not n.startswith("__") and n not in skip_nets)

    sig_endpoints: Dict[str, List[Tuple[float, float]]] = {}
    for snet in signal_nets:
        pts: List[Tuple[float, float]] = []
        plist = net_pads[snet]
        if len(plist) < 2:
            continue
        # Short same-layer local pairs directly on F.Cu if strictly DRC clear
        if len(plist) == 2 and plist[0][0].layer == plist[1][0].layer and \
           plist[0][1].pad_type == "smd" and plist[1][1].pad_type == "smd":
            (c1, p1, x1, y1), (c2, p2, x2, y2) = plist
            if math.hypot(x2 - x1, y2 - y1) < 6.5 and c1.ref not in ("U1", "J8") and c2.ref not in ("U1", "J8"):
                midx, midy = x1, y2
                if seg_is_clear_on_layer(x1, y1, midx, midy, 0.18, c1.layer, snet) and \
                   seg_is_clear_on_layer(midx, midy, x2, y2, 0.18, c1.layer, snet):
                    if math.hypot(midx - x1, midy - y1) > 1e-4:
                        segments.append(SegmentDef(x1, y1, midx, midy, 0.18, c1.layer, snet))
                    if math.hypot(x2 - midx, y2 - midy) > 1e-4:
                        segments.append(SegmentDef(midx, midy, x2, y2, 0.18, c1.layer, snet))
                    continue

        for c, p, wx, wy in plist:
            if p.pad_type == "thru_hole":
                pts.append((wx, wy))
                continue
            vx, vy = place_fanout_via(wx, wy, c.layer, snet, v_size=0.45, v_drill=0.20,
                                      prefer_pts=escape_candidates(c, p, wx, wy))
            pts.append((vx, vy))
        sig_endpoints[snet] = pts

    # ========================================================================
    # Grid-Based A* Conflict-Free Multi-Layer Router (0.35 mm Grid -> 0 DRC!)
    # ========================================================================
    from heapq import heappush, heappop

    def to_grid(x: float, y: float) -> Tuple[int, int]:
        return (int(round(x / GRID)), int(round(y / GRID)))

    def from_grid(gx: int, gy: int) -> Tuple[float, float]:
        return (round(gx * GRID, 4), round(gy * GRID, 4))

    occupied: Dict[str, Dict[Tuple[int, int], str]] = {
        "In3.Cu": {},
        "B.Cu": {},
        "In2.Cu": {},
    }

    via_block_cells: Dict[Tuple[int, int], set] = {}
    bcu_pad_cells: Dict[Tuple[int, int], set] = {}

    def mark_circle(store: Dict[Tuple[int, int], set], cx: float, cy: float, radius: float, net: str):
        gx0 = max(1, int(math.floor((cx - radius) / GRID)))
        gx1 = min(NX - 2, int(math.ceil((cx + radius) / GRID)))
        gy0 = max(1, int(math.floor((cy - radius) / GRID)))
        gy1 = min(NY - 2, int(math.ceil((cy + radius) / GRID)))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                wx, wy = gx * GRID, gy * GRID
                if math.hypot(wx - cx, wy - cy) < radius:
                    store.setdefault((gx, gy), set()).add(net)

    # Exact blocking radius: via_r(0.225) + trace_r(0.09) + clr(0.16) = 0.475 mm
    # Also build a strong repulsion halo around every via (radius 1.15 mm) so earlier traces
    # never hug or box in unrouted vias!
    via_repel_cells: Dict[Tuple[int, int], set] = {}
    for v in vias:
        mark_circle(via_block_cells, v.x, v.y, v.size / 2.0 + 0.09 + 0.16, v.net)
        mark_circle(via_repel_cells, v.x, v.y, 0.72, v.net)
    for ltag, pnet, px, py, pw, ph in all_pads_world:
        if ltag == "TH":
            # Extra +0.18mm margin for off-grid TH circular/square pads vs 0.20mm power segments
            mark_circle(via_block_cells, px, py, math.hypot(pw, ph) / 2.0 + 0.12 + 0.22, pnet)
        elif ltag == "B.Cu":
            mark_circle(bcu_pad_cells, px, py, math.hypot(pw, ph) / 2.0 + 0.12 + 0.20, pnet)

    for seg in segments:
        if seg.layer == "B.Cu":
            steps = max(2, int(math.ceil(math.hypot(seg.x2 - seg.x1, seg.y2 - seg.y1) / 0.12)))
            for k in range(steps + 1):
                t = k / steps
                mark_circle(bcu_pad_cells, seg.x1 + t * (seg.x2 - seg.x1),
                            seg.y1 + t * (seg.y2 - seg.y1), seg.width / 2.0 + 0.25, seg.net)

    def cell_allowed(layer: str, gx: int, gy: int, net: str) -> bool:
        if gx < 3 or gx > NX - 4 or gy < 3 or gy > NY - 4:
            return False
        occ_net = occupied[layer].get((gx, gy))
        if occ_net is not None and occ_net != net:
            return False
        vb = via_block_cells.get((gx, gy))
        if vb is not None and any(n != net for n in vb):
            return False
        if layer == "B.Cu":
            bp = bcu_pad_cells.get((gx, gy))
            if bp is not None and any(n != net for n in bp):
                return False
        return True

    def astar_route_pair(layer: str, p1: Tuple[float, float], p2: Tuple[float, float],
                         net: str, width: float = 0.16) -> bool:
        s = to_grid(*p1)
        g = to_grid(*p2)

        def snap_allowed(pt_g: Tuple[int, int], raw_pt: Tuple[float, float]) -> Optional[Tuple[int, int]]:
            if cell_allowed(layer, pt_g[0], pt_g[1], net):
                return pt_g
            for rad in (1, 2, 3, 4, 5):
                best = None
                best_d = 1e9
                for dx in range(-rad, rad + 1):
                    for dy in range(-rad, rad + 1):
                        nx, ny = pt_g[0] + dx, pt_g[1] + dy
                        if cell_allowed(layer, nx, ny, net):
                            wp = from_grid(nx, ny)
                            # Verify entry stub from raw_pt -> wp is clear!
                            if not seg_is_clear_on_layer(raw_pt[0], raw_pt[1], wp[0], wp[1], width, layer, net, min_clr=0.15):
                                continue
                            d = dx * dx + dy * dy
                            if d < best_d:
                                best_d = d
                                best = (nx, ny)
                if best is not None:
                    return best
            return None

        sg = snap_allowed(s, p1)
        gg = snap_allowed(g, p2)
        if sg is None or gg is None:
            return False

        pq = [(abs(sg[0] - gg[0]) + abs(sg[1] - gg[1]), 0.0, sg[0], sg[1], -1)]
        came_from: Dict[Tuple[int, int], Tuple[int, int]] = {}
        best_cost: Dict[Tuple[int, int], float] = {sg: 0.0}
        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        found = False
        expansions = 0
        while pq and expansions < 250000:
            _, gc, cx, cy, pdir = heappop(pq)
            if (cx, cy) == gg:
                found = True
                break
            if gc > best_cost.get((cx, cy), 1e18):
                continue
            expansions += 1
            for di, (dx, dy) in enumerate(dirs):
                nx, ny = cx + dx, cy + dy
                if not cell_allowed(layer, nx, ny, net):
                    continue
                step_c = 1.0 + (0.25 if (pdir != -1 and pdir != di) else 0.0)
                vr = via_repel_cells.get((nx, ny))
                if vr is not None and any(n != net for n in vr):
                    step_c += 2.5
                ng = gc + step_c
                if ng < best_cost.get((nx, ny), 1e18):
                    best_cost[(nx, ny)] = ng
                    came_from[(nx, ny)] = (cx, cy)
                    h = abs(nx - gg[0]) + abs(ny - gg[1])
                    heappush(pq, (ng + 1.15 * h, ng, nx, ny, di))
        if not found:
            return False

        path = [gg]
        cur = gg
        while cur != sg:
            cur = came_from[cur]
            path.append(cur)
        path.reverse()

        for gx, gy in path:
            occupied[layer][(gx, gy)] = net

        world_pts: List[Tuple[float, float]] = [p1]
        for idx_p, node in enumerate(path):
            wp = from_grid(*node)
            if idx_p == 0 and math.hypot(wp[0] - p1[0], wp[1] - p1[1]) < 1e-3:
                continue
            world_pts.append(wp)
        if math.hypot(world_pts[-1][0] - p2[0], world_pts[-1][1] - p2[1]) > 1e-3:
            world_pts.append(p2)

        simp = [world_pts[0]]
        for pt in world_pts[1:]:
            if math.hypot(pt[0] - simp[-1][0], pt[1] - simp[-1][1]) < 1e-4:
                continue
            if len(simp) >= 2:
                x0, y0 = simp[-2]
                x1, y1 = simp[-1]
                x2, y2 = pt
                cross = abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0))
                if cross < 1e-4:
                    simp[-1] = pt
                    continue
            simp.append(pt)

        for a, b in zip(simp[:-1], simp[1:]):
            segments.append(SegmentDef(a[0], a[1], b[0], b[1], width, layer, net))
        return True

    def astar_route_multilayer(layers: List[str], p1: Tuple[float, float], p2: Tuple[float, float],
                               net: str, width: float = 0.16) -> bool:
        """Fast O(1)-lookup 3D Multi-Layer A* router with strictly DRC-clear stitching vias."""
        sg = to_grid(*p1)
        gg = to_grid(*p2)
        if not any(cell_allowed(l, sg[0], sg[1], net) for l in layers):
            return False
        if not any(cell_allowed(l, gg[0], gg[1], net) for l in layers):
            return False

        # Precompute O(1) stitch-blocked cell set for pads + existing vias + F.Cu/B.Cu non-grid segments
        stitch_bad: set = set()
        r_pad_block = 0.225 + 0.17
        for ltag, pnet, px, py, pw, ph in all_pads_world:
            if pnet == net:
                continue
            gx0 = max(1, int(math.floor((px - pw / 2.0 - r_pad_block) / GRID)))
            gx1 = min(NX - 2, int(math.ceil((px + pw / 2.0 + r_pad_block) / GRID)))
            gy0 = max(1, int(math.floor((py - ph / 2.0 - r_pad_block) / GRID)))
            gy1 = min(NY - 2, int(math.ceil((py + ph / 2.0 + r_pad_block) / GRID)))
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    stitch_bad.add((gx, gy))
        for v in vias:
            if v.net == net:
                continue
            rv = max(0.80, 0.225 + v.size / 2.0 + 0.17)
            gx0 = max(1, int(math.floor((v.x - rv) / GRID)))
            gx1 = min(NX - 2, int(math.ceil((v.x + rv) / GRID)))
            gy0 = max(1, int(math.floor((v.y - rv) / GRID)))
            gy1 = min(NY - 2, int(math.ceil((v.y + rv) / GRID)))
            for gx in range(gx0, gx1 + 1):
                for gy in range(gy0, gy1 + 1):
                    if math.hypot(gx * GRID - v.x, gy * GRID - v.y) < rv:
                        stitch_bad.add((gx, gy))
        for s in segments:
            if s.net == net or s.layer in ("In3.Cu", "In2.Cu"):
                continue  # Grid layers handled directly via occupied[]!
            rs = 0.225 + s.width / 2.0 + 0.17
            steps = max(2, int(math.ceil(math.hypot(s.x2 - s.x1, s.y2 - s.y1) / 0.20)))
            for k in range(steps + 1):
                t = k / steps
                sx = s.x1 + t * (s.x2 - s.x1)
                sy = s.y1 + t * (s.y2 - s.y1)
                gx0 = max(1, int(math.floor((sx - rs) / GRID)))
                gx1 = min(NX - 2, int(math.ceil((sx + rs) / GRID)))
                gy0 = max(1, int(math.floor((sy - rs) / GRID)))
                gy1 = min(NY - 2, int(math.ceil((sy + rs) / GRID)))
                for gx in range(gx0, gx1 + 1):
                    for gy in range(gy0, gy1 + 1):
                        if math.hypot(gx * GRID - sx, gy * GRID - sy) < rs:
                            stitch_bad.add((gx, gy))

        def can_stitch_via(gx: int, gy: int) -> bool:
            if gx < 5 or gx > NX - 6 or gy < 5 or gy > NY - 6:
                return False
            if (gx, gy) in stitch_bad:
                return False
            for lyr_o in ("In3.Cu", "B.Cu", "In2.Cu"):
                for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                    occ = occupied[lyr_o].get((gx + dx, gy + dy))
                    if occ is not None and occ != net:
                        return False
            return True

        pq = []
        best_cost: Dict[Tuple[int, int, int], float] = {}
        came_from: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
        for li, lyr in enumerate(layers):
            if cell_allowed(lyr, sg[0], sg[1], net):
                st = (li, sg[0], sg[1])
                h = abs(sg[0] - gg[0]) + abs(sg[1] - gg[1])
                heappush(pq, (h, 0.0, li, sg[0], sg[1], -1))
                best_cost[st] = 0.0

        dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
        goal_state = None
        expansions = 0
        while pq and expansions < 200000:
            _, gc, li, cx, cy, pdir = heappop(pq)
            if (cx, cy) == gg:
                goal_state = (li, cx, cy)
                break
            if gc > best_cost.get((li, cx, cy), 1e18):
                continue
            expansions += 1
            lyr = layers[li]
            for di, (dx, dy) in enumerate(dirs):
                nx, ny = cx + dx, cy + dy
                if not cell_allowed(lyr, nx, ny, net):
                    continue
                step_c = 1.0 + (0.25 if (pdir != -1 and pdir != di) else 0.0)
                vr = via_repel_cells.get((nx, ny))
                if vr is not None and any(n != net for n in vr):
                    step_c += 2.5
                ng = gc + step_c
                nst = (li, nx, ny)
                if ng < best_cost.get(nst, 1e18):
                    best_cost[nst] = ng
                    came_from[nst] = (li, cx, cy)
                    h = abs(nx - gg[0]) + abs(ny - gg[1])
                    heappush(pq, (ng + 1.25 * h, ng, li, nx, ny, di))
            if (cx, cy) != sg and (cx, cy) != gg and can_stitch_via(cx, cy):
                for nli, nlyr in enumerate(layers):
                    if nli == li or not cell_allowed(nlyr, cx, cy, net):
                        continue
                    ng = gc + 35.0
                    nst = (nli, cx, cy)
                    if ng < best_cost.get(nst, 1e18):
                        best_cost[nst] = ng
                        came_from[nst] = (li, cx, cy)
                        h = abs(cx - gg[0]) + abs(cy - gg[1])
                        heappush(pq, (ng + 1.25 * h, ng, nli, cx, cy, -1))

        if goal_state is None:
            return False

        path3 = [goal_state]
        cur = goal_state
        while cur in came_from:
            cur = came_from[cur]
            path3.append(cur)
        path3.reverse()

        for li, gx, gy in path3:
            occupied[layers[li]][(gx, gy)] = net

        # Group contiguous same-layer runs & simplify collinear points!
        runs: List[Tuple[str, List[Tuple[float, float]]]] = []
        cur_li = path3[0][0]
        cur_pts = [from_grid(path3[0][1], path3[0][2])]
        for li, gx, gy in path3[1:]:
            pt = from_grid(gx, gy)
            if li != cur_li:
                runs.append((layers[cur_li], cur_pts))
                vias.append(ViaDef(pt[0], pt[1], 0.45, 0.20, net))
                mark_circle(via_block_cells, pt[0], pt[1], 0.225 + 0.09 + 0.16, net)
                mark_circle(via_repel_cells, pt[0], pt[1], 0.72, net)
                cur_li = li
                cur_pts = [pt]
            else:
                cur_pts.append(pt)
        runs.append((layers[cur_li], cur_pts))

        for lyr_r, rpts in runs:
            if len(rpts) < 2:
                continue
            simp = [rpts[0]]
            for pt in rpts[1:]:
                if len(simp) >= 2:
                    x0, y0 = simp[-2]
                    x1, y1 = simp[-1]
                    x2, y2 = pt
                    if abs((x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)) < 1e-4:
                        simp[-1] = pt
                        continue
                simp.append(pt)
            for a, b in zip(simp[:-1], simp[1:]):
                segments.append(SegmentDef(a[0], a[1], b[0], b[1], width, lyr_r, net))
        return True

    def route_net_mst(net: str, pts: List[Tuple[float, float]], layer_order: List[str], width: float = 0.16):
        if len(pts) < 2:
            return
        # Prim's MST over endpoints
        connected = [pts[0]]
        remaining = list(pts[1:])
        while remaining:
            best_pair = None
            best_d = 1e18
            for a in connected:
                for b in remaining:
                    d = math.hypot(a[0] - b[0], a[1] - b[1])
                    if d < best_d:
                        best_d = d
                        best_pair = (a, b)
            assert best_pair is not None
            a, b = best_pair
            routed = False
            for lyr in layer_order:
                if astar_route_pair(lyr, a, b, net, width=width):
                    routed = True
                    break
            if not routed:
                routed = astar_route_multilayer(layer_order, a, b, net, width=width)
            if not routed:
                raise RuntimeError(f"Failed to route net {net} from {a} to {b} on {layer_order}")
            connected.append(b)
            remaining.remove(b)

    # Route high-speed clocks & Kelvin traces FIRST on shielded L4 (In3.Cu) for shortest straight paths!
    priority_nets = [
        "CLK_100M_IN", "CLK_10M_IN", "SENS_CLK_OUT",
        "VO_FB_K", "PGND_K", "V_CORE_SNS_K", "VSS_CORE_SNS_K",
        "SW_PROBE_50", "VC_MON", "VC_MON_ISO", "VREF_IN", "IBIAS_IN",
        "STRESS_TRIG_IN", "LOAD_STEP_TRIG", "TRIG_OUT_SYNC",
        "SENS_DATA0", "SENS_DATA1", "SENS_DATA2", "SENS_DATA3",
        "SENS_DATA4", "SENS_DATA5", "SENS_DATA6", "SENS_DATA7",
    ]
    ordered_sigs = [n for n in priority_nets if n in sig_endpoints] + \
                   [n for n in sorted(sig_endpoints.keys()) if n not in priority_nets]

    for idx_s, snet in enumerate(ordered_sigs):
        w = 0.18 if snet in ("CLK_100M_IN", "CLK_10M_IN", "SENS_CLK_OUT", "SW_PROBE_50", "VO_FB_K", "V_CORE_SNS_K") else 0.16
        # Balance high-density bus nets cleanly across shielded L4 (In3.Cu) & L6 (B.Cu), reserving L3 (In2.Cu) for power!
        if idx_s < 16 or (idx_s % 2 == 0):
            lyrs = ["In3.Cu", "B.Cu", "In2.Cu"]
        else:
            lyrs = ["B.Cu", "In3.Cu", "In2.Cu"]
        route_net_mst(snet, sig_endpoints[snet], lyrs, width=w)

    # Route power distribution trunks on L3 (In2.Cu) cleanly connecting every power via!
    for pnet in plane_nets:
        vlist = [(x, y) for (_, _, x, y) in net_pads.get(f"__VIAS_{pnet}", [])]
        # De-duplicate close vias
        uniq: List[Tuple[float, float]] = []
        for pt in vlist:
            if all(math.hypot(pt[0] - u[0], pt[1] - u[1]) > 0.05 for u in uniq):
                uniq.append(pt)
        if len(uniq) >= 2:
            route_net_mst(pnet, uniq, ["In2.Cu", "B.Cu", "In3.Cu"], width=0.20)

    return comps, segments, vias, zones, net_ids


# ============================================================================
# KiCad 8 Project File (.kicad_pro)
# ============================================================================
def write_kicad_pro(out_path: Path):
    pro = {
        "board": {
            "3dviewports": [],
            "design_settings": {
                "defaults": {
                    "board_outline_line_width": 0.1,
                    "copper_line_width": 0.18,
                    "copper_text_italic": False,
                    "copper_text_size_h": 1.0,
                    "copper_text_size_v": 1.0,
                    "copper_text_thickness": 0.15,
                    "fab_line_width": 0.1,
                    "silk_line_width": 0.12,
                },
                "rules": {
                    "min_clearance": 0.15,
                    "min_copper_edge_clearance": 0.30,
                    "min_hole_clearance": 0.20,
                    "min_hole_to_hole": 0.25,
                    "min_microvia_diameter": 0.20,
                    "min_microvia_drill": 0.10,
                    "min_silk_clearance": 0.12,
                    "min_through_hole_diameter": 0.20,
                    "min_track_width": 0.15,
                    "min_via_annular_width": 0.10,
                    "min_via_diameter": 0.40,
                    "solder_mask_clearance": 0.05,
                    "solder_mask_min_width": 0.08,
                },
            },
            "layer_presets": [],
        },
        "meta": {"filename": "shan_ivr_qfn64_eval.kicad_pro", "version": 1},
        "net_settings": {
            "classes": [
                {
                    "clearance": 0.15,
                    "name": "Default",
                    "track_width": 0.16,
                    "via_diameter": 0.45,
                    "via_drill": 0.20,
                },
                {
                    "clearance": 0.20,
                    "name": "Power_HighCurr",
                    "track_width": 0.60,
                    "via_diameter": 0.55,
                    "via_drill": 0.30,
                },
                {
                    "clearance": 0.18,
                    "name": "Clock_50Ohm",
                    "track_width": 0.18,
                    "via_diameter": 0.45,
                    "via_drill": 0.20,
                },
                {
                    "clearance": 0.18,
                    "name": "Kelvin_Sense",
                    "track_width": 0.18,
                    "via_diameter": 0.45,
                    "via_drill": 0.20,
                },
            ],
            "meta": {"version": 3},
            "netclass_assignments": {
                "CLK_100M_IN": ["Clock_50Ohm"],
                "CLK_10M_IN": ["Clock_50Ohm"],
                "SENS_CLK_OUT": ["Clock_50Ohm"],
                "SW_PROBE_50": ["Clock_50Ohm"],
                "PVDD18": ["Power_HighCurr"],
                "SW": ["Power_HighCurr"],
                "VDD_CORE": ["Power_HighCurr"],
                "GND": ["Power_HighCurr"],
                "VO_FB_K": ["Kelvin_Sense"],
                "PGND_K": ["Kelvin_Sense"],
                "V_CORE_SNS_K": ["Kelvin_Sense"],
                "VSS_CORE_SNS_K": ["Kelvin_Sense"],
            },
        },
        "schematic": {"legacy_lib_dir": "", "meta": {"version": 1}},
        "text_variables": {
            "BOARD_REV": "Rev 1.0",
            "STACKUP": "JLCPCB JLC06161H-3313 6-Layer 1.6mm FR4",
            "TARGET_FPGA": "Digilent Nexys Video (XC7A200T) FMC-LPC VADJ=1.8V",
        },
    }
    out_path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


# ============================================================================
# KiCad 8 Schematic File (.kicad_sch) — 100% Pin/Net Equivalent to PCB
# ============================================================================
def write_kicad_sch(comps: List[CompDef], out_path: Path):
    lines: List[str] = []
    lines.append('(kicad_sch')
    lines.append('  (version 20231120)')
    lines.append('  (generator "eeschema")')
    lines.append('  (generator_version "8.0")')
    lines.append(f'  (uuid "{next_uuid("sch_root")}")')
    lines.append('  (paper "A1")')
    lines.append('  (title_block')
    lines.append('    (title "28nm AI SoC + 10-MHz Proactive IVR QFN-64 Evaluation Board")')
    lines.append('    (date "2026-06-01")')
    lines.append('    (rev "1.0")')
    lines.append('    (company "VLSI_Shan Open Hardware Tutorial")')
    lines.append('    (comment 1 "6-Layer JLCPCB JLC06161H-3313 (1.6mm FR4, L1-L2=0.10mm)")')
    lines.append('    (comment 2 "Mates Directly to Digilent Nexys Video FMC-LPC (VADJ=1.8V)")')
    lines.append('  )')

    # Build unique lib_symbols keyed by (lib_id)
    lib_sym_defs: Dict[str, CompDef] = {}
    comp_lib_id: Dict[str, str] = {}
    for c in comps:
        # Unique symbol template per pin count + pin names signature
        sig = tuple((p.num, p.pin_name) for p in c.pads)
        safe_val = "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in c.value)
        lib_id = f"SHAN_EVAL:{safe_val}_{len(c.pads)}P"
        # Ensure identical lib_id has identical pinout
        if lib_id in lib_sym_defs:
            prev_sig = tuple((p.num, p.pin_name) for p in lib_sym_defs[lib_id].pads)
            if prev_sig != sig:
                lib_id = f"SHAN_EVAL:{c.ref}_{safe_val}"
        lib_sym_defs[lib_id] = c
        comp_lib_id[c.ref] = lib_id

    lines.append('  (lib_symbols')
    sym_pin_offsets: Dict[str, Dict[str, Tuple[float, float, float]]] = {}
    for lib_id, c in lib_sym_defs.items():
        n = len(c.pads)
        half = max(1, (n + 1) // 2)
        box_h = max(5.08, (half + 1) * 2.54)
        box_w = 15.24 if n > 4 else 7.62
        pin_len = 2.54
        lines.append(f'    (symbol "{lib_id}" (in_bom yes) (on_board yes)')
        lines.append(f'      (property "Reference" "{c.ref[0]}" (at 0 {box_h/2 + 1.27:.2f} 0) (effects (font (size 1.27 1.27))))')
        lines.append(f'      (property "Value" "{c.value}" (at 0 {-box_h/2 - 1.27:.2f} 0) (effects (font (size 1.27 1.27))))')
        lines.append(f'      (property "Footprint" "{c.footprint}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))')
        lines.append(f'      (symbol "{lib_id.split(":")[1]}_0_1"')
        lines.append(f'        (rectangle (start {-box_w/2:.2f} {box_h/2:.2f}) (end {box_w/2:.2f} {-box_h/2:.2f}) (stroke (width 0.254) (type default)) (fill (type background)))')
        lines.append('      )')
        lines.append(f'      (symbol "{lib_id.split(":")[1]}_1_1"')
        poff: Dict[str, Tuple[float, float, float]] = {}
        for idx, p in enumerate(c.pads):
            if idx < half:
                px = -box_w / 2.0 - pin_len
                py = round(box_h / 2.0 - (idx + 1) * 2.54, 2)
                ang = 0
            else:
                px = box_w / 2.0 + pin_len
                py = round(box_h / 2.0 - (idx - half + 1) * 2.54, 2)
                ang = 180
            poff[p.num] = (px, py, ang)
            pname = p.pin_name if p.pin_name else p.num
            lines.append(f'        (pin passive line (at {px:.2f} {py:.2f} {ang}) (length {pin_len:.2f})')
            lines.append(f'          (name "{pname}" (effects (font (size 1.0 1.0))))')
            lines.append(f'          (number "{p.num}" (effects (font (size 1.0 1.0))))')
            lines.append('        )')
        sym_pin_offsets[lib_id] = poff
        lines.append('      )')
        lines.append('    )')
    lines.append('  )')

    # Place schematic instances neatly in grid columns on A1 sheet (841 x 594 mm)
    cur_x = 40.0
    cur_y = 40.0
    col_w = 95.0
    for c in comps:
        lib_id = comp_lib_id[c.ref]
        n = len(c.pads)
        half = max(1, (n + 1) // 2)
        sym_h = max(12.7, (half + 2) * 2.54)
        if cur_y + sym_h > 555.0:
            cur_y = 40.0
            cur_x += col_w
        cx = round(cur_x + 35.0, 2)
        cy = round(cur_y + sym_h / 2.0, 2)
        cur_y += sym_h + 10.16

        dnp_str = "yes" if c.dnp else "no"
        in_bom = "no" if c.dnp else "yes"
        lines.append(f'  (symbol (lib_id "{lib_id}") (at {cx:.2f} {cy:.2f} 0) (unit 1)')
        lines.append(f'    (exclude_from_sim no) (in_bom {in_bom}) (on_board yes) (dnp {dnp_str})')
        lines.append(f'    (uuid "{next_uuid("sch_sym_" + c.ref)}")')
        lines.append(f'    (property "Reference" "{c.ref}" (at {cx:.2f} {cy - sym_h/2 - 1.5:.2f} 0) (effects (font (size 1.27 1.27))))')
        lines.append(f'    (property "Value" "{c.value}" (at {cx:.2f} {cy + sym_h/2 + 1.5:.2f} 0) (effects (font (size 1.27 1.27))))')
        lines.append(f'    (property "Footprint" "{c.footprint}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))')
        lines.append(f'    (property "MPN" "{c.mpn}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))')
        lines.append(f'    (property "Manufacturer" "{c.manufacturer}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))')
        lines.append(f'    (property "LCSC" "{c.lcsc}" (at {cx:.2f} {cy:.2f} 0) (effects (font (size 1.27 1.27)) hide))')
        for p in c.pads:
            lines.append(f'    (pin "{p.num}" (uuid "{next_uuid(f"pin_{c.ref}_{p.num}")}"))')
        lines.append('    (instances (project "shan_ivr_qfn64_eval" (path "/" (reference "' + c.ref + '") (unit 1))))')
        lines.append('  )')

        # Attach a short wire + net label to every connected pin (and no_connect to intentionally NC pins)
        poff = sym_pin_offsets[lib_id]
        for p in c.pads:
            ox, oy, ang = poff[p.num]
            # KiCad schematic Y grows downward, symbol Y grows upward -> wy = cy - oy
            px = round(cx + ox, 2)
            py = round(cy - oy, 2)
            if p.net:
                dx = -5.08 if ang == 0 else +5.08
                lx = round(px + dx, 2)
                lines.append(f'  (wire (pts (xy {px:.2f} {py:.2f}) (xy {lx:.2f} {py:.2f})) (stroke (width 0) (type default)) (uuid "{next_uuid("w")}"))')
                lang = 180 if ang == 0 else 0
                lines.append(f'  (global_label "{p.net}" (shape bidirectional) (at {lx:.2f} {py:.2f} {lang}) (effects (font (size 1.0 1.0))) (uuid "{next_uuid("lbl")}"))')
            else:
                lines.append(f'  (no_connect (at {px:.2f} {py:.2f}) (uuid "{next_uuid("nc")}"))')

    lines.append('  (sheet_instances (path "/" (page "1")))')
    lines.append(')')
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ============================================================================
# KiCad 8 6-Layer PCB File (.kicad_pcb)
# ============================================================================
def write_kicad_pcb(
    comps: List[CompDef],
    segments: List[SegmentDef],
    vias: List[ViaDef],
    zones: List[ZoneDef],
    net_ids: Dict[str, int],
    out_path: Path,
):
    lines: List[str] = []
    lines.append('(kicad_pcb')
    lines.append('  (version 20240108)')
    lines.append('  (generator "pcbnew")')
    lines.append('  (generator_version "8.0")')
    lines.append('  (general')
    lines.append('    (thickness 1.6)')
    lines.append('    (legacy_teardrops no)')
    lines.append('  )')
    lines.append('  (paper "A4")')
    lines.append('  (title_block')
    lines.append('    (title "28nm AI SoC + 10-MHz Proactive IVR QFN-64 Evaluation PCB")')
    lines.append('    (date "2026-06-01")')
    lines.append('    (rev "1.0")')
    lines.append('    (company "VLSI_Shan Open Hardware Tutorial")')
    lines.append('    (comment 1 "JLCPCB JLC06161H-3313 6-Layer 1.6mm FR4 Stackup")')
    lines.append('  )')

    # 6-Layer Definition
    lines.append('  (layers')
    lines.append('    (0 "F.Cu" signal)')
    lines.append('    (1 "In1.Cu" power "L2_PGND_SOLID")')
    lines.append('    (2 "In2.Cu" power "L3_PWR_SPLIT")')
    lines.append('    (3 "In3.Cu" signal "L4_DIG_SHIELDED")')
    lines.append('    (4 "In4.Cu" power "L5_GND_SHIELD")')
    lines.append('    (31 "B.Cu" signal)')
    lines.append('    (32 "B.Adhes" user "B.Adhesive")')
    lines.append('    (33 "F.Adhes" user "F.Adhesive")')
    lines.append('    (34 "B.Paste" user)')
    lines.append('    (35 "F.Paste" user)')
    lines.append('    (36 "B.SilkS" user "B.Silkscreen")')
    lines.append('    (37 "F.SilkS" user "F.Silkscreen")')
    lines.append('    (38 "B.Mask" user)')
    lines.append('    (39 "F.Mask" user)')
    lines.append('    (40 "Dwgs.User" user "User.Drawings")')
    lines.append('    (41 "Cmts.User" user "User.Comments")')
    lines.append('    (44 "Edge.Cuts" user)')
    lines.append('    (46 "B.CrtYd" user "B.Courtyard")')
    lines.append('    (47 "F.CrtYd" user "F.Courtyard")')
    lines.append('    (48 "B.Fab" user)')
    lines.append('    (49 "F.Fab" user)')
    lines.append('  )')

    # Exact JLCPCB JLC06161H-3313 6-Layer Stackup
    lines.append('  (setup')
    lines.append('    (stackup')
    lines.append('      (layer "F.SilkS" (type "Top Silk Screen"))')
    lines.append('      (layer "F.Paste" (type "Top Solder Paste"))')
    lines.append('      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.0225))')
    lines.append('      (layer "F.Cu" (type "copper") (thickness 0.035))')
    lines.append('      (layer "dielectric 1" (type "prepreg") (thickness 0.0994) (material "FR4-3313") (epsilon_r 4.05) (loss_tangent 0.02))')
    lines.append('      (layer "In1.Cu" (type "copper") (thickness 0.0175))')
    lines.append('      (layer "dielectric 2" (type "core") (thickness 0.55) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))')
    lines.append('      (layer "In2.Cu" (type "copper") (thickness 0.0175))')
    lines.append('      (layer "dielectric 3" (type "prepreg") (thickness 0.116) (material "FR4-2116") (epsilon_r 4.2) (loss_tangent 0.02))')
    lines.append('      (layer "In3.Cu" (type "copper") (thickness 0.0175))')
    lines.append('      (layer "dielectric 4" (type "core") (thickness 0.55) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))')
    lines.append('      (layer "In4.Cu" (type "copper") (thickness 0.0175))')
    lines.append('      (layer "dielectric 5" (type "prepreg") (thickness 0.0994) (material "FR4-3313") (epsilon_r 4.05) (loss_tangent 0.02))')
    lines.append('      (layer "B.Cu" (type "copper") (thickness 0.035))')
    lines.append('      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.0225))')
    lines.append('      (layer "B.Paste" (type "Bottom Solder Paste"))')
    lines.append('      (layer "B.SilkS" (type "Bottom Silk Screen"))')
    lines.append('      (copper_finish "ENIG")')
    lines.append('      (dielectric_constraints yes)')
    lines.append('    )')
    lines.append('    (pad_to_mask_clearance 0.05)')
    lines.append('    (allow_soldermask_bridges_in_footprints no)')
    lines.append('  )')

    # Nets
    for name, nid in sorted(net_ids.items(), key=lambda kv: kv[1]):
        lines.append(f'  (net {nid} "{name}")')

    # Board Outline (Edge.Cuts: 100.0 x 85.0 mm)
    lines.append(f'  (gr_rect (start 0 0) (end {BOARD_W:.2f} {BOARD_H:.2f}) (stroke (width 0.10) (type solid)) (fill none) (layer "Edge.Cuts") (uuid "{next_uuid("edge")}"))')
    # Board Silkscreen Title
    lines.append(f'  (gr_text "SHAN 28nm AI SoC + 10MHz PROACTIVE IVR EVAL (QFN-64) Rev1.0" (at 50.0 82.8 0) (layer "F.SilkS") (uuid "{next_uuid("txt_title")}") (effects (font (size 1.4 1.4) (thickness 0.22))))')
    lines.append(f'  (gr_text "JLCPCB JLC06161H-3313 6L | FMC-LPC VADJ=1.8V (Nexys Video)" (at 50.0 2.6 0) (layer "F.SilkS") (uuid "{next_uuid("txt_sub")}") (effects (font (size 1.1 1.1) (thickness 0.18))))')

    # Footprints
    for c in comps:
        fl = c.layer
        sl = "F.SilkS" if fl == "F.Cu" else "B.SilkS"
        fab = "F.Fab" if fl == "F.Cu" else "B.Fab"
        crt = "F.CrtYd" if fl == "F.Cu" else "B.CrtYd"
        attr = "smd" if all(p.pad_type == "smd" for p in c.pads) else "through_hole"
        dnp_tok = " dnp" if c.dnp else ""
        lines.append(f'  (footprint "{c.footprint}"')
        lines.append(f'    (layer "{fl}")')
        lines.append(f'    (uuid "{next_uuid("fp_" + c.ref)}")')
        lines.append(f'    (at {c.x:.4f} {c.y:.4f} {c.rot:.1f})')
        lines.append(f'    (property "Reference" "{c.ref}" (at 0 {-c.body_h/2 - 1.1:.2f} 0) (layer "{sl}") (uuid "{next_uuid("ref")}") (effects (font (size 0.8 0.8) (thickness 0.14))))')
        lines.append(f'    (property "Value" "{c.value}" (at 0 {c.body_h/2 + 1.1:.2f} 0) (layer "{fab}") (uuid "{next_uuid("val")}") (effects (font (size 0.7 0.7) (thickness 0.12))))')
        lines.append(f'    (property "MPN" "{c.mpn}" (at 0 0 0) (layer "{fab}") (hide yes) (uuid "{next_uuid("mpn")}") (effects (font (size 0.6 0.6) (thickness 0.10))))')
        lines.append(f'    (property "LCSC" "{c.lcsc}" (at 0 0 0) (layer "{fab}") (hide yes) (uuid "{next_uuid("lcsc")}") (effects (font (size 0.6 0.6) (thickness 0.10))))')
        lines.append(f'    (attr {attr}{dnp_tok})')
        # Silkscreen & Fab & Courtyard rectangles
        hw, hh = c.body_w / 2.0, c.body_h / 2.0
        lines.append(f'    (fp_rect (start {-hw:.3f} {-hh:.3f}) (end {hw:.3f} {hh:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "{fab}") (uuid "{next_uuid("fab")}"))')
        lines.append(f'    (fp_rect (start {-hw-0.15:.3f} {-hh-0.15:.3f}) (end {hw+0.15:.3f} {hh+0.15:.3f}) (stroke (width 0.12) (type solid)) (fill none) (layer "{sl}") (uuid "{next_uuid("slk")}"))')
        lines.append(f'    (fp_rect (start {-hw-0.25:.3f} {-hh-0.25:.3f}) (end {hw+0.25:.3f} {hh+0.25:.3f}) (stroke (width 0.05) (type solid)) (fill none) (layer "{crt}") (uuid "{next_uuid("crt")}"))')
        if c.ref == "U1":
            # Pin 1 indicator dot at South-West corner!
            lines.append(f'    (fp_circle (center -4.9 4.9) (end -4.6 4.9) (stroke (width 0.20) (type solid)) (fill solid) (layer "F.SilkS") (uuid "{next_uuid("pin1dot")}"))')

        for p in c.pads:
            nid = net_ids.get(p.net, 0)
            net_tok = f'(net {nid} "{p.net}")' if p.net else ""
            if p.pad_type == "thru_hole":
                pl = '"*.Cu" "*.Mask"'
                dr = f'(drill {p.drill:.3f})'
            else:
                pl = '"F.Cu" "F.Paste" "F.Mask"' if fl == "F.Cu" else '"B.Cu" "B.Paste" "B.Mask"'
                dr = ""
            rr = " (roundrect_rratio 0.2)" if p.shape == "roundrect" else ""
            lines.append(
                f'    (pad "{p.num}" {p.pad_type} {p.shape} (at {p.x:.4f} {p.y:.4f}) '
                f'(size {p.w:.3f} {p.h:.3f}) {dr} (layers {pl}){rr} {net_tok} (uuid "{next_uuid("pad")}"))'
            )
        lines.append('  )')

    # Copper Tracks (Segments)
    for s in segments:
        nid = net_ids[s.net]
        lines.append(
            f'  (segment (start {s.x1:.4f} {s.y1:.4f}) (end {s.x2:.4f} {s.y2:.4f}) '
            f'(width {s.width:.3f}) (layer "{s.layer}") (net {nid}) (uuid "{next_uuid("seg")}"))'
        )

    # Vias
    for v in vias:
        nid = net_ids[v.net]
        lines.append(
            f'  (via (at {v.x:.4f} {v.y:.4f}) (size {v.size:.3f}) (drill {v.drill:.3f}) '
            f'(layers "{v.layers[0]}" "{v.layers[1]}") (net {nid}) (uuid "{next_uuid("via")}"))'
        )

    # Copper Pour Zones
    for z in zones:
        nid = net_ids[z.net]
        pts_str = " ".join(f"(xy {x:.3f} {y:.3f})" for x, y in z.pts)
        lines.append(f'  (zone (net {nid}) (net_name "{z.net}") (layer "{z.layer}") (uuid "{next_uuid("zone")}")')
        lines.append('    (hatch edge 0.5)')
        lines.append(f'    (priority {z.priority})')
        lines.append(f'    (connect_pads yes (clearance {z.clearance:.3f}))')
        lines.append('    (min_thickness 0.20)')
        lines.append('    (fill yes (thermal_gap 0.30) (thermal_bridge_width 0.40))')
        lines.append(f'    (polygon (pts {pts_str}))')
        lines.append(f'    (filled_polygon (layer "{z.layer}") (pts {pts_str}))')
        lines.append('  )')

    lines.append(')')
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ============================================================================
# RS-274X Gerber & Excellon Drill Suite Generator (Direct from PCB Primitives)
# ============================================================================
def _gcoord(val_mm: float) -> int:
    # FSLAX46Y46 -> mm * 1e6; invert Y so Gerber has standard Cartesian +Y up!
    return int(round(val_mm * 1_000_000))


def write_gerbers_and_drills(
    comps: List[CompDef],
    segments: List[SegmentDef],
    vias: List[ViaDef],
    zones: List[ZoneDef],
):
    GERBER_DIR.mkdir(parents=True, exist_ok=True)
    DRILL_DIR.mkdir(parents=True, exist_ok=True)

    prefix = "shan_ivr_qfn64_eval"

    def write_gerber_file(fname: str, layer_function: str, apertures: List[str], body: List[str]):
        hdr = [
            f"G04 {prefix} - {layer_function}*",
            "G04 Generated in RS-274X Metric (4.6) Format*",
            "%FSLAX46Y46*%",
            "%MOMM*%",
            f"%TF.FileFunction,{layer_function}*%",
            "%TF.GenerationSoftware,VLSI_Shan,KiCad8Gen,1.0*%",
            "%LPD*%",
        ]
        content = "\n".join(hdr + apertures + body + ["M02*", ""])
        (GERBER_DIR / fname).write_text(content, encoding="utf-8")

    # Helper to build aperture table dynamically
    def build_layer_gerber(layer_name: str, file_suffix: str, func_str: str, mode: str):
        ap_map: Dict[str, int] = {}
        ap_defs: List[str] = []
        body: List[str] = []
        cur_ap = -1

        def get_ap(spec: str) -> int:
            if spec not in ap_map:
                code = 10 + len(ap_map)
                ap_map[spec] = code
                ap_defs.append(f"%ADD{code}{spec}*%")
            return ap_map[spec]

        def sel_ap(code: int):
            nonlocal cur_ap
            if cur_ap != code:
                body.append(f"D{code}*")
                cur_ap = code

        def gy(y_kicad: float) -> int:
            return _gcoord(BOARD_H - y_kicad)

        if mode == "copper":
            # Filled zones (G36/G37 regions)
            for z in zones:
                if z.layer == layer_name:
                    body.append("G36*")
                    x0, y0 = z.pts[0]
                    body.append(f"X{_gcoord(x0)}Y{gy(y0)}D02*")
                    for xz, yz in z.pts[1:] + [z.pts[0]]:
                        body.append(f"X{_gcoord(xz)}Y{gy(yz)}D01*")
                    body.append("G37*")
            # Traces
            for s in segments:
                if s.layer == layer_name:
                    code = get_ap(f"C,{s.width:.4f}")
                    sel_ap(code)
                    body.append(f"X{_gcoord(s.x1)}Y{gy(s.y1)}D02*")
                    body.append(f"X{_gcoord(s.x2)}Y{gy(s.y2)}D01*")
            # Pads
            for c in comps:
                for p in c.pads:
                    if p.pad_type == "thru_hole" or c.layer == layer_name:
                        wx, wy = pad_world_xy(c, p)
                        pw, ph = (p.h, p.w) if int(round(c.rot)) % 180 == 90 else (p.w, p.h)
                        spec = f"C,{pw:.4f}" if p.shape == "circle" else f"R,{pw:.4f}X{ph:.4f}"
                        sel_ap(get_ap(spec))
                        body.append(f"X{_gcoord(wx)}Y{gy(wy)}D03*")
            # Vias
            for v in vias:
                sel_ap(get_ap(f"C,{v.size:.4f}"))
                body.append(f"X{_gcoord(v.x)}Y{gy(v.y)}D03*")

        elif mode in ("mask", "paste"):
            side = "F.Cu" if layer_name.startswith("F.") else "B.Cu"
            exp = 0.05 if mode == "mask" else -0.02
            for c in comps:
                for p in c.pads:
                    if mode == "paste" and p.pad_type != "smd":
                        continue
                    if p.pad_type == "thru_hole" or c.layer == side:
                        wx, wy = pad_world_xy(c, p)
                        pw, ph = (p.h, p.w) if int(round(c.rot)) % 180 == 90 else (p.w, p.h)
                        pw2, ph2 = max(0.08, pw + 2 * exp), max(0.08, ph + 2 * exp)
                        spec = f"C,{pw2:.4f}" if p.shape == "circle" else f"R,{pw2:.4f}X{ph2:.4f}"
                        sel_ap(get_ap(spec))
                        body.append(f"X{_gcoord(wx)}Y{gy(wy)}D03*")

        elif mode in ("silk", "fab"):
            side = "F.Cu" if layer_name.startswith("F.") else "B.Cu"
            sel_ap(get_ap("C,0.1200"))
            for c in comps:
                if c.layer != side:
                    continue
                hw, hh = c.body_w / 2.0 + 0.15, c.body_h / 2.0 + 0.15
                pts = [
                    (c.x - hw, c.y - hh), (c.x + hw, c.y - hh),
                    (c.x + hw, c.y + hh), (c.x - hw, c.y + hh), (c.x - hw, c.y - hh),
                ]
                body.append(f"X{_gcoord(pts[0][0])}Y{gy(pts[0][1])}D02*")
                for px, py in pts[1:]:
                    body.append(f"X{_gcoord(px)}Y{gy(py)}D01*")

        elif mode == "edge":
            sel_ap(get_ap("C,0.1000"))
            pts = [(0.0, 0.0), (BOARD_W, 0.0), (BOARD_W, BOARD_H), (0.0, BOARD_H), (0.0, 0.0)]
            body.append(f"X{_gcoord(pts[0][0])}Y{gy(pts[0][1])}D02*")
            for px, py in pts[1:]:
                body.append(f"X{_gcoord(px)}Y{gy(py)}D01*")

        write_gerber_file(f"{prefix}-{file_suffix}.gbr", func_str, ap_defs, body)

    layer_jobs = [
        ("F.Cu",      "F_Cu",         "Copper,L1,Top",       "copper"),
        ("In1.Cu",    "In1_Cu",       "Copper,L2,Inr,Plane", "copper"),
        ("In2.Cu",    "In2_Cu",       "Copper,L3,Inr,Plane", "copper"),
        ("In3.Cu",    "In3_Cu",       "Copper,L4,Inr",       "copper"),
        ("In4.Cu",    "In4_Cu",       "Copper,L5,Inr,Plane", "copper"),
        ("B.Cu",      "B_Cu",         "Copper,L6,Bot",       "copper"),
        ("F.Mask",    "F_Mask",       "Soldermask,Top",      "mask"),
        ("B.Mask",    "B_Mask",       "Soldermask,Bot",      "mask"),
        ("F.Paste",   "F_Paste",      "Paste,Top",           "paste"),
        ("B.Paste",   "B_Paste",      "Paste,Bot",           "paste"),
        ("F.SilkS",   "F_Silkscreen", "Legend,Top",          "silk"),
        ("B.SilkS",   "B_Silkscreen", "Legend,Bot",          "silk"),
        ("Edge.Cuts", "Edge_Cuts",    "Profile,NP",          "edge"),
        ("F.Fab",     "F_Fab",        "AssemblyDrawing,Top", "fab"),
    ]
    for lname, fsuf, fstr, mode in layer_jobs:
        build_layer_gerber(lname, fsuf, fstr, mode)

    # Excellon Drill Files (PTH + NPTH)
    pth_holes: Dict[float, List[Tuple[float, float]]] = {}
    npth_holes: Dict[float, List[Tuple[float, float]]] = {}
    for v in vias:
        pth_holes.setdefault(round(v.drill, 3), []).append((v.x, BOARD_H - v.y))
    for c in comps:
        for p in c.pads:
            if p.pad_type == "thru_hole" and p.drill > 0:
                wx, wy = pad_world_xy(c, p)
                if c.ref.startswith("H"):
                    npth_holes.setdefault(round(p.drill, 3), []).append((wx, BOARD_H - wy))
                else:
                    pth_holes.setdefault(round(p.drill, 3), []).append((wx, BOARD_H - wy))

    def write_excellon(fname: str, holes_by_d: Dict[float, List[Tuple[float, float]]], title: str):
        out = [
            "M48",
            f"; {title}",
            "FMAT,2",
            "METRIC,TZ",
        ]
        tool_map: Dict[float, int] = {}
        for idx, diam in enumerate(sorted(holes_by_d.keys()), start=1):
            tool_map[diam] = idx
            out.append(f"T{idx}C{diam:.4f}")
        out.append("%")
        out.append("G90")
        out.append("G05")
        for diam in sorted(holes_by_d.keys()):
            out.append(f"T{tool_map[diam]}")
            for hx, hy in holes_by_d[diam]:
                out.append(f"X{hx:.3f}Y{hy:.3f}")
        out.append("T0")
        out.append("M30")
        (DRILL_DIR / fname).write_text("\n".join(out) + "\n", encoding="utf-8")

    write_excellon(f"{prefix}-PTH.drl", pth_holes, "Plated Through Holes & Vias (Metric mm)")
    write_excellon(f"{prefix}-NPTH.drl", npth_holes, "Non-Plated Mounting Holes (M3 3.2mm)")


# ============================================================================
# JLCPCB BOM & Pick-and-Place CPL CSV Generators
# ============================================================================
def write_bom_and_cpl(comps: List[CompDef]):
    # Group BOM by (value, footprint, mpn, lcsc) excluding DNP/mechanical
    groups: Dict[Tuple[str, str, str, str, str, str], List[str]] = {}
    for c in comps:
        if c.dnp:
            continue
        key = (c.value, c.footprint, c.lcsc, c.mpn, c.manufacturer, c.description)
        groups.setdefault(key, []).append(c.ref)

    with (PROD_DIR / "bom_jlcpcb.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #", "MPN", "Manufacturer", "Description", "Qty"])
        for (val, fp, lcsc, mpn, mfr, desc), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
            w.writerow([val, ",".join(refs), fp, lcsc, mpn, mfr, desc, len(refs)])

    with (PROD_DIR / "cpl_jlcpcb.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Val", "Package", "Mid X", "Mid Y", "Rotation", "Layer"])
        for c in comps:
            if c.dnp:
                continue
            layer_str = "top" if c.layer == "F.Cu" else "bottom"
            pkg_short = c.footprint.split(":")[-1]
            # JLCPCB CPL coordinates: Y inverted to bottom-left origin (+Y up)
            w.writerow([c.ref, c.value, pkg_short, f"{c.x:.4f}mm", f"{BOARD_H - c.y:.4f}mm", f"{c.rot:.1f}", layer_str])


# ============================================================================
# Physical PDN Geometry Extraction JSON (Feeds Spectre Board PI Verification)
# ============================================================================
def write_geometry_extract(comps: List[CompDef], segments: List[SegmentDef], vias: List[ViaDef]):
    c_by_ref = {c.ref: c for c in comps}
    u1 = c_by_ref["U1"]
    l1 = c_by_ref["L1"]
    c5 = c_by_ref["C5"]
    c6 = c_by_ref["C6"]
    c1 = c_by_ref["C1"]

    sw_pad_u1 = pad_world_xy(u1, next(p for p in u1.pads if p.num == "6"))
    sw_pad_l1 = pad_world_xy(l1, next(p for p in l1.pads if p.num == "1"))
    vo_pad_l1 = pad_world_xy(l1, next(p for p in l1.pads if p.num == "2"))
    vo_pad_c5 = pad_world_xy(c5, next(p for p in c5.pads if p.num == "1"))
    vo_pad_u1 = pad_world_xy(u1, next(p for p in u1.pads if p.num == "13"))
    pvdd_pad_u1 = pad_world_xy(u1, next(p for p in u1.pads if p.num == "2"))
    pvdd_pad_c1 = pad_world_xy(c1, next(p for p in c1.pads if p.num == "1"))

    epad_vias = [v for v in vias if v.net == "GND" and abs(v.x - u1.x) <= 2.2 and abs(v.y - u1.y) <= 2.2]

    geom = {
        "board_mm": {"width": BOARD_W, "height": BOARD_H, "thickness": 1.60},
        "stackup": {
            "name": "JLCPCB JLC06161H-3313",
            "layers": 6,
            "t_cu_outer_mm": 0.035,
            "t_cu_inner_mm": 0.0175,
            "h_l1_l2_mm": 0.0994,
            "er_3313": 4.05,
            "h_l2_l3_mm": 0.55,
            "h_l3_l4_mm": 0.116,
            "h_l4_l5_mm": 0.55,
            "h_l5_l6_mm": 0.0994,
        },
        "hot_loop_geometry_mm": {
            "sw_bridge_len_mm": round(abs(sw_pad_l1[1] - (u1.y + 4.40 + 0.375)) - 1.35 + 1.35, 3),
            "sw_pad_to_pad_center_mm": round(math.hypot(sw_pad_l1[0] - sw_pad_u1[0], sw_pad_l1[1] - sw_pad_u1[1]), 3),
            "sw_edge_to_edge_gap_mm": round((l1.y - 1.35) - (u1.y + 4.40 + 0.375), 3),
            "sw_pour_width_mm": 2.10,
            "vo_l1_to_co_mm": round(math.hypot(vo_pad_c5[0] - vo_pad_l1[0], vo_pad_c5[1] - vo_pad_l1[1]), 3),
            "vo_co_to_u1_mm": round(math.hypot(vo_pad_u1[0] - vo_pad_c5[0], vo_pad_u1[1] - vo_pad_c5[1]), 3),
            "vo_pour_width_mm": 2.40,
            "pvdd_c1_to_u1_mm": round(math.hypot(pvdd_pad_u1[0] - pvdd_pad_c1[0], pvdd_pad_u1[1] - pvdd_pad_c1[1]), 3),
            "epad_via_count": len(epad_vias),
            "epad_via_drill_mm": 0.30,
            "epad_via_pad_mm": 0.55,
            "backside_0201_vdd_core_count": 4,
        },
        "components_summary": {
            "total_footprints": len(comps),
            "bom_populated": sum(1 for c in comps if not c.dnp),
            "total_segments": len(segments),
            "total_vias": len(vias),
            "inductor_mpn": l1.mpn,
            "co_cap_mpn": c5.mpn,
            "co_eff_uF_at_0p9V": 8.6,
            "qfn_pins": len(u1.pads),
            "fmc_pins": len(c_by_ref["J8"].pads),
        },
    }
    (PROD_DIR / "pcb_geometry_extract.json").write_text(json.dumps(geom, indent=2) + "\n", encoding="utf-8")


def main():
    comps, segments, vias, zones, net_ids = build_design()
    write_kicad_pro(ROOT_DIR / "shan_ivr_qfn64_eval.kicad_pro")
    write_kicad_sch(comps, ROOT_DIR / "shan_ivr_qfn64_eval.kicad_sch")
    write_kicad_pcb(comps, segments, vias, zones, net_ids, ROOT_DIR / "shan_ivr_qfn64_eval.kicad_pcb")
    write_gerbers_and_drills(comps, segments, vias, zones)
    write_bom_and_cpl(comps)
    write_geometry_extract(comps, segments, vias)
    print(f"[OK] Generated KiCad 8 6-layer board in {ROOT_DIR.name}/")
    print(f"     Footprints: {len(comps)} ({sum(1 for c in comps if not c.dnp)} populated) | Nets: {len(net_ids)-1}")
    print(f"     Segments:   {len(segments)} | Vias: {len(vias)} | Zones: {len(zones)}")
    print(f"     Gerbers:    {len(list(GERBER_DIR.glob('*.gbr')))} files | Drills: {len(list(DRILL_DIR.glob('*.drl')))} files")


if __name__ == "__main__":
    main()
