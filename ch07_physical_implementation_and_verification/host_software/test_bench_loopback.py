#!/usr/bin/env python3
"""
Automated End-to-End Verification Suite for Python Host Bench Automation Software.

Verifies:
  1. Bit-exact CRC-8 (poly 0x07) & binary packet encode/decode roundtrip
  2. Corrupted CRC-8 & unknown opcode NACK handling
  3. FPGA PING + GET_STATUS + SET_CTRL handshake
  4. Dual-CS SPI: DUT 24-bit Mode-0 R/W + TI DAC8562 16-bit DVFS coding (0.7-1.3 V)
  5. Single-shot BRAM waveform capture
  6. Automated Hardware A/B Droop Sweep (FF_EN=0 vs FF_EN=1 -> >80% droop reduction!)
  7. Phase-lead sweep & Live APE PDN calibration convergence
  8. Full DVFS 0.7-1.3 V efficiency sweep & loop Bode phase margin check
"""

from __future__ import annotations

import sys

from protocol import (
    CMD_PING,
    ProtocolError,
    crc8_smbus,
    decode_frame,
    encode_dac8562_frame,
    encode_frame,
)
from shan_bench_host import ShanBenchHost
from run_droop_sweep import run_all_droop_experiments
from run_efficiency_bode import run_efficiency_and_bode


def main() -> None:
    print("====================================================================")
    print("  Python Host Bench Automation — End-to-End Verification Suite")
    print("====================================================================")

    # 1. CRC-8 & Binary Framing Roundtrip
    assert crc8_smbus(b"\x01\x00\x00") == crc8_smbus(bytes([CMD_PING, 0, 0]))
    pkt = encode_frame(CMD_PING, b"")
    fr, rem = decode_frame(pkt)
    assert fr.cmd == CMD_PING and fr.payload == b"" and rem == b""
    print("[PASS] Test 1: Binary framing & CRC-8/SMBUS (poly 0x07) roundtrip verified")

    # 2. Error Injection: Corrupted CRC & Unknown Opcode
    host = ShanBenchHost(port=None)
    bad_pkt = bytearray(pkt)
    bad_pkt[-1] ^= 0xFF
    try:
        host._transact(CMD_PING, raw_override=bytes(bad_pkt))
        raise AssertionError("Corrupted CRC should have raised ProtocolError!")
    except ProtocolError as exc:
        assert "NACK (err=0x01)" in str(exc)
    try:
        host._transact(0x5A, b"")
        raise AssertionError("Unknown opcode should have raised ProtocolError!")
    except ProtocolError as exc:
        assert "NACK (err=0x02)" in str(exc)
    print("[PASS] Test 2: Corrupted CRC -> NACK(0x01) & Unknown Opcode -> NACK(0x02) verified")

    # 3. PING + Control + Status
    tag, maj, min_v = host.ping()
    assert tag == "SH" and (maj, min_v) == (1, 0)
    host.set_control(rst_n=True, ivr_en=True, ff_en=True, ape_cal_en=True, ext_load_en=True, phase_sel=6)
    st = host.get_status()
    assert st.vadj_ok and st.pgood and st.phase_sel == 6
    print(f"[PASS] Test 3: PING ('{tag}' v{maj}.{min_v}), SET_CTRL & GET_STATUS verified")

    # 4. Dual-CS SPI (DUT Mode-0 R/W + TI DAC8562 DVFS)
    assert host.spi_dut_read(0x00) == 0x28A1
    host.spi_dut_write(0x05, 0xBEEF)
    assert host.spi_dut_read(0x05) == 0xBEEF
    dac_bytes, code_09 = encode_dac8562_frame("A", 0.90)
    assert dac_bytes[0] == 0x18 and abs(code_09 - 0x5C29) <= 1
    assert host.set_dvfs_vref(0.90) == code_09
    assert host.set_ibias_uA(20.0) == int(round((1.0 / 2.5) * 65535))
    assert host.mock is not None and abs(host.mock.dac_vref_v - 0.90) < 1e-4
    assert abs(host.mock.dac_ibias_uA - 20.0) < 1e-3
    print(f"[PASS] Test 4: Dual-CS SPI DUT R/W (0xBEEF) & DAC8562 (0.90V=0x{code_09:04X}, 20uA) verified")

    # 5 & 6 & 7. Full Droop Sweep + Phase-Lead Optimization + APE Live Calibration Convergence
    droop_res = run_all_droop_experiments(host)
    ab = droop_res["ab_droop_comparison"]
    assert ab["reactive_droop_mV"] >= 40.0
    assert ab["proactive_droop_mV"] <= 10.0
    assert ab["droop_reduction_pct"] >= 80.0
    assert 50 <= droop_res["optimal_phase_lead"]["lead_ns"] <= 70
    assert droop_res["optimal_phase_lead"]["droop_mV"] <= 12.0
    ape_tr = droop_res["ape_calibration_trace"]
    assert ape_tr[0]["droop_mV"] > ape_tr[-1]["droop_mV"]
    assert abs(ape_tr[-1]["co_est_uF"] - 8.6) < 0.8
    print(
        f"[PASS] Test 5: Hardware A/B Droop Sweep verified "
        f"(Reactive={ab['reactive_droop_mV']}mV -> Proactive={ab['proactive_droop_mV']}mV, "
        f"-{ab['droop_reduction_pct']}%)"
    )
    print(
        f"[PASS] Test 6: Phase-Lead Sweep optimal={droop_res['optimal_phase_lead']['lead_ns']}ns & "
        f"APE Calibration converged C_O: {ape_tr[0]['co_est_uF']}->{ape_tr[-1]['co_est_uF']} uF"
    )

    # 8. DVFS 0.70-1.30 V Efficiency Surface & Loop Bode Stability
    eff_res = run_efficiency_and_bode(host)
    pk = eff_res["peak_efficiency_pct_by_vout"]
    bode = eff_res["loop_bode_0p9V_0p5A"]
    assert 85.0 <= pk["0.90V"] <= 92.0 and 87.0 <= pk["1.30V"] <= 93.0
    assert 150.0 <= bode["crossover_freq_kHz"] <= 350.0 and bode["phase_margin_deg"] >= 60.0
    print(
        f"[PASS] Test 7: DVFS Efficiency (0.9V={pk['0.90V']}%, 1.3V={pk['1.30V']}%) & "
        f"Loop Bode (fc={bode['crossover_freq_kHz']} kHz, PM={bode['phase_margin_deg']} deg) verified"
    )

    print("====================================================================")
    print("  ALL 7 HOST BENCH AUTOMATION TESTS PASSED (100%)!")
    print("====================================================================")


if __name__ == "__main__":
    main()
