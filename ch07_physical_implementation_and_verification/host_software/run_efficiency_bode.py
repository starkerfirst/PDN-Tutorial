#!/usr/bin/env python3
"""
Automated Silicon Bench Script: DVFS Efficiency Surface (0.70 - 1.30 V x 0.10 - 1.10 A)
via TI DAC8562 + Dual INA240A2PWR (0.2% Metrology) and Loop Stability / Bode Orchestration.

Usage:
  python3 run_efficiency_bode.py
  python3 run_efficiency_bode.py --port /dev/ttyUSB0
"""

from __future__ import annotations

import argparse
import json
import math
from typing import Any, Dict, List

from shan_bench_host import ShanBenchHost


def run_efficiency_and_bode(host: ShanBenchHost) -> Dict[str, Any]:
    host.ping()
    host.set_ibias_uA(20.0)
    host.set_control(rst_n=True, ivr_en=True, ff_en=True, ape_cal_en=True, phase_sel=6)

    vout_grid = [0.70, 0.90, 1.10, 1.30]
    iout_grid = [0.10, 0.30, 0.50, 0.70, 0.90, 1.10]

    eff_records: List[Dict[str, Any]] = []
    peak_by_vout: Dict[str, float] = {}

    for vout in vout_grid:
        dac_code = host.set_dvfs_vref(vout)
        v_effs = []
        for iout in iout_grid:
            if host.mock is not None:
                pt = host.mock.read_ina240_efficiency_point(vout, iout)
            else:
                # Hook for PyVISA 6.5-digit DMM readout across TP1 (INA240 PVDD18) & TP2 (INA240 V_O)
                raise NotImplementedError("Attach PyVISA DMM reader for live INA240 voltage acquisition")
            pt["dac8562_code"] = dac_code
            eff_records.append(pt)
            v_effs.append(pt["efficiency_pct"])
        peak_by_vout[f"{vout:.2f}V"] = round(max(v_effs), 2)

    # Analytical Type-II PCMC loop Bode check at nominal 0.90 V / 0.50 A (matches Ch02/Ch06)
    gm_ea, rz, cz, cp = 200e-6, 42e3, 60e-12, 2.5e-12
    ri_sen, co, r_load = 0.50, 8.6e-6, 0.90 / 0.50
    bode_pts = []
    fc_kHz = 0.0
    pm_deg = 0.0
    prev_mag_db = None
    for exp in [k * 0.05 for k in range(20, 121)]:  # 100 Hz -> 10 MHz
        f = 10.0 ** exp
        w = 2.0 * math.pi * f
        s = 1j * w
        z_comp = (1.0 + s * rz * cz) / (s * (cz + cp) * (1.0 + s * rz * cz * cp / (cz + cp)))
        a_ea = gm_ea * z_comp
        # PCMC power stage control-to-output G_vc(s) with sampling double-pole at f_sw/2 = 5 MHz
        w_n = math.pi * 10e6
        q_p = 0.85
        g_vc = (r_load / ri_sen) / ((1.0 + s * r_load * co) * (1.0 + s / (w_n * q_p) + (s / w_n) ** 2))
        loop_t = a_ea * g_vc
        mag_db = 20.0 * math.log10(abs(loop_t))
        ph_deg = math.degrees(math.atan2(loop_t.imag, loop_t.real))
        if ph_deg > 0:
            ph_deg -= 360.0
        if prev_mag_db is not None and prev_mag_db >= 0.0 and mag_db < 0.0:
            fc_kHz = f / 1e3
            pm_deg = 180.0 + ph_deg
        prev_mag_db = mag_db
        if abs(exp - round(exp * 2) / 2) < 1e-6:
            bode_pts.append({"freq_kHz": round(f / 1e3, 2), "mag_dB": round(mag_db, 2), "phase_deg": round(ph_deg, 1)})

    return {
        "dvfs_range_V": [vout_grid[0], vout_grid[-1]],
        "iout_range_A": [iout_grid[0], iout_grid[-1]],
        "peak_efficiency_pct_by_vout": peak_by_vout,
        "loop_bode_0p9V_0p5A": {
            "crossover_freq_kHz": round(fc_kHz, 1),
            "phase_margin_deg": round(pm_deg, 1),
            "sampled_points": bode_pts,
        },
        "efficiency_sweep_points_count": len(eff_records),
    }


def main():
    parser = argparse.ArgumentParser(description="Run DVFS efficiency & loop Bode sweep.")
    parser.add_argument("--port", default=None, help="Serial port (omit for MockNexysFPGA)")
    args = parser.parse_args()

    host = ShanBenchHost(port=args.port)
    res = run_efficiency_and_bode(host)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
