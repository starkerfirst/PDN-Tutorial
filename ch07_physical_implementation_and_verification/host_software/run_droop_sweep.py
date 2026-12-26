#!/usr/bin/env python3
"""
Automated Silicon Bench Script: A/B Proactive Droop Sweep, Feedforward Phase-Lead
Calibration (0..90 ns), and Live APE PDN Parameter Convergence Logging.

Usage:
  python3 run_droop_sweep.py                   # Runs against MockNexysFPGA
  python3 run_droop_sweep.py --port /dev/ttyUSB0  # Runs on live Digilent Nexys Video
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Dict, List

import numpy as np

from shan_bench_host import ShanBenchHost


def run_all_droop_experiments(host: ShanBenchHost) -> Dict[str, Any]:
    tag, maj, min_v = host.ping()
    host.set_ibias_uA(20.0)
    host.set_dvfs_vref(0.90)
    host.set_control(rst_n=True, ivr_en=True, ff_en=True, ape_cal_en=True, ext_load_en=True, phase_sel=6)

    # 1. Automated Hardware A/B Droop Comparison (FF_EN=0 vs FF_EN=1 at optimal 60 ns lead)
    ab_res = host.run_ab_droop_capture(pre_trig=16, half_len=128)

    # 2. Programmable 10-MHz Clock Phase-Lead Sweep (phase_sel = 0..9 -> 0..90 ns)
    phase_sweep: List[Dict[str, Any]] = []
    for ph in range(10):
        host.set_control(rst_n=True, ivr_en=True, ff_en=True, ape_cal_en=False, ext_load_en=True, phase_sel=ph)
        _, codes = host.capture_single_droop(pre_trig=16, total_samples=96)
        base = float(np.median(codes[:16]))
        droop_lsb = max(0.0, base - min(codes))
        phase_sweep.append({
            "phase_sel": ph,
            "lead_ns": ph * 10,
            "droop_lsb": round(droop_lsb, 2),
            "droop_mV": round(droop_lsb * 6.0, 2),
        })
    best_phase = min(phase_sweep, key=lambda x: x["droop_mV"])

    # 3. Live APE Calibration Convergence Trace (Start from +45% C_O / -35% R_C mismatch!)
    ape_trace: List[Dict[str, Any]] = []
    if host.mock is not None:
        host.mock.inject_pdn_mismatch(co_est_uF=12.5, rc_est_mOhm=8.8)
    host.set_control(rst_n=True, ivr_en=True, ff_en=True, ape_cal_en=True, ext_load_en=True, phase_sel=6)
    for step in range(8):
        _, codes = host.capture_single_droop(pre_trig=16, total_samples=96)
        base = float(np.median(codes[:16]))
        droop_mV = round(max(0.0, base - min(codes)) * 6.0, 2)
        co_reg = host.spi_dut_read(0x02) / 10.0
        rc_reg = host.spi_dut_read(0x03) / 10.0
        ape_trace.append({
            "step": step,
            "droop_mV": droop_mV,
            "co_est_uF": round(co_reg, 2),
            "rc_est_mOhm": round(rc_reg, 2),
        })

    return {
        "fpga_firmware_id": f"{tag} v{maj}.{min_v}",
        "ab_droop_comparison": {
            "reactive_droop_mV": ab_res["reactive_droop_mV"],
            "proactive_droop_mV": ab_res["proactive_droop_mV"],
            "droop_reduction_pct": ab_res["droop_reduction_pct"],
        },
        "optimal_phase_lead": best_phase,
        "phase_lead_sweep": phase_sweep,
        "ape_calibration_trace": ape_trace,
    }


def main():
    parser = argparse.ArgumentParser(description="Run automated A/B droop & APE calibration sweep.")
    parser.add_argument("--port", default=None, help="Serial port (omit for MockNexysFPGA)")
    parser.add_argument("--out", default=None, help="Optional JSON output path")
    args = parser.parse_args()

    host = ShanBenchHost(port=args.port)
    res = run_all_droop_experiments(host)
    txt = json.dumps(res, indent=2)
    print(txt)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(txt + "\n")


if __name__ == "__main__":
    main()
