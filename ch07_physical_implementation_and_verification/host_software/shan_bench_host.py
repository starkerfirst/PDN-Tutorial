"""
High-Level Python Silicon Validation Bench Driver (`ShanBenchHost`) &
Byte-Accurate In-Memory FPGA Simulator (`MockNexysFPGA`).

Speaks the exact binary CRC-8 UART protocol implemented in:
  rtl/fpga_nexys_video/uart_host_bridge.v

Supports:
  1. Live hardware connection to Digilent Nexys Video FT2232H USB-UART via `pyserial`
  2. Deterministic in-memory `MockNexysFPGA` transport for CI/offline testing & tutorial notebooks
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from protocol import (
    CMD_ARM_TRIG_SINGLE,
    CMD_GET_STATUS,
    CMD_PING,
    CMD_READ_BRAM,
    CMD_RUN_AB_DROOP,
    CMD_SET_CTRL,
    CMD_SPI_DAC_WRITE,
    CMD_SPI_DUT_XFER,
    ERR_CRC_MISMATCH,
    ERR_UNKNOWN_CMD,
    RSP_ACK_MASK,
    RSP_NACK,
    Frame,
    ProtocolError,
    crc8_smbus,
    decode_frame,
    encode_dac8562_frame,
    encode_dut_spi_frame,
    encode_frame,
)


@dataclass
class BenchStatus:
    pgood: bool
    soc_busy: bool
    cal_seen: bool
    seq_busy: bool
    cap_done: bool
    ab_done: bool
    vadj_ok: bool
    ctrl_byte: int
    phase_sel: int
    last_cap_count: int
    ab_state: int


class MockNexysFPGA:
    """
    Byte-accurate behavioral simulator of the Nexys Video XC7A200T FPGA +
    6-layer QFN-64 DUT board (U1 IVR + 2-GS/s TDC sensor + TI DAC8562 + Dual INA240).

    Consumes raw UART TX bytes and emits bit-exact binary CRC-8 UART RX responses!
    """

    def __init__(self, seed: int = 2026):
        self.rng = np.random.default_rng(seed)
        self.rx_queue = bytearray()
        self.dut_regs: Dict[int, int] = {
            0x00: 0x28A1,  # Chip ID
            0x01: 0x0001,  # IVR mode
            0x02: 0x0056,  # APE C_O estimate (8.6 uF -> 86 in 0.1 uF units)
            0x03: 0x0087,  # APE R_C estimate (13.5 mOhm -> 135 in 0.1 mOhm units)
            0x04: 0x00D8,  # K_FF gain register
        }
        self.dac_vref_v = 0.900
        self.dac_ibias_uA = 20.0
        self.ctrl_byte = 0x01  # rst_n=1
        self.phase_sel = 0
        self.step_width_cycles = 16
        self.cal_seen = False
        self.cap_done = False
        self.ab_done = False
        self.last_cap_count = 0
        self.ab_state = 0
        self.bram = bytearray([175] * 4096)

        # Simulated APE parameter mismatch for live calibration experiments
        self.co_true_uF = 8.6
        self.rc_true_mOhm = 13.5
        self.co_est_uF = 8.6
        self.rc_est_mOhm = 13.5

    def inject_pdn_mismatch(self, co_est_uF: float, rc_est_mOhm: float) -> None:
        """Seed initial APE parameter mismatch to verify live calibration convergence."""
        self.co_est_uF = co_est_uF
        self.rc_est_mOhm = rc_est_mOhm

    def _synth_tdc_waveform(self, n_samples: int, pre_trig: int, ff_en: bool,
                            step_a: float = 0.81) -> Tuple[List[int], float]:
        """
        Physics-backed 2-GS/s TDC sensor capture (6 mV/LSB, nominal code = 175 @ 0.90 V):
          - Reactive (FF=0): ~47 mV off-chip/2nd droop (~8 LSB)
          - Proactive (FF=1): ~5 mV residual droop (~1 LSB), modulated by phase_sel lead error
                              and APE C_O/R_C estimation error!
        """
        v_nom = self.dac_vref_v
        code_nom = int(round(175.0 + (v_nom - 0.90) / 0.006))

        # Optimal feedforward phase_sel is ~6 (60 ns lead matching 65 ns optimal lead!)
        lead_err = abs(self.phase_sel - 6) * 0.28  # ~5 mV extra droop per 10 ns lead error
        co_err = abs(self.co_est_uF - self.co_true_uF) / self.co_true_uF
        rc_err = abs(self.rc_est_mOhm - self.rc_true_mOhm) / self.rc_true_mOhm
        ape_err = 0.65 * co_err + 0.35 * rc_err

        if not ff_en:
            peak_droop_mV = 47.5 * (step_a / 0.81)
        else:
            # Base proactive residual ~4.8 mV + lead-time mismatch + APE parameter error
            peak_droop_mV = (4.8 + 18.0 * lead_err + 48.0 * ape_err) * (step_a / 0.81)

        samples: List[int] = []
        for i in range(n_samples):
            dt = i - pre_trig
            if dt < 0:
                dv_mV = 0.0
            else:
                # 1st droop fast spike (1..2 samples) + 2nd droop damped envelope
                env_2nd = math.exp(-dt / 14.0) * (1.0 - math.exp(-dt / 2.2)) * 1.48
                dv_mV = peak_droop_mV * env_2nd
            # 6 mV/LSB quantization + tiny +/-0.15 LSB thermal jitter
            code = int(round(code_nom - dv_mV / 6.0 + float(self.rng.normal(0.0, 0.12))))
            samples.append(max(0, min(255, code)))

        # If APE calibration is enabled and droop > 10.5 mV window, perform 1 adaptive step!
        ape_cal_en = bool(self.ctrl_byte & 0x08)
        if ff_en and ape_cal_en and peak_droop_mV > 10.5:
            self.cal_seen = True
            self.co_est_uF += 0.45 * (self.co_true_uF - self.co_est_uF)
            self.rc_est_mOhm += 0.45 * (self.rc_true_mOhm - self.rc_est_mOhm)
            self.dut_regs[0x02] = int(round(self.co_est_uF * 10))
            self.dut_regs[0x03] = int(round(self.rc_est_mOhm * 10))

        return samples, peak_droop_mV

    def _status_byte(self) -> int:
        return (
            (1 << 6)                         # vadj_ok = 1
            | ((1 if self.ab_done else 0) << 5)
            | ((1 if self.cap_done else 0) << 4)
            | (0 << 3)                       # seq_busy = 0
            | ((1 if self.cal_seen else 0) << 2)
            | (0 << 1)                       # soc_busy = 0
            | 1                              # pgood = 1
        )

    def write(self, data: bytes) -> int:
        """Process raw binary UART request bytes identically to uart_host_bridge.v."""
        # Validate header & CRC manually so corrupted CRC triggers exact NACK(0x01)
        if len(data) < 6 or data[0] != 0xAA or data[1] != 0x55:
            self.rx_queue.extend(encode_frame(RSP_NACK, bytes([ERR_CRC_MISMATCH])))
            return len(data)
        cmd, length = struct.unpack("<BH", data[2:5])
        payload = data[5 : 5 + length]
        rx_crc = data[5 + length]
        if rx_crc != crc8_smbus(data[2 : 5 + length]):
            self.rx_queue.extend(encode_frame(RSP_NACK, bytes([ERR_CRC_MISMATCH])))
            return len(data)

        if cmd == CMD_PING:
            rsp = encode_frame(CMD_PING | RSP_ACK_MASK, bytes([0x53, 0x48, 0x01, 0x00]))
        elif cmd == CMD_SET_CTRL:
            self.ctrl_byte = payload[0]
            self.phase_sel = payload[1] & 0x0F
            self.step_width_cycles = struct.unpack("<H", payload[2:4])[0]
            rsp = encode_frame(CMD_SET_CTRL | RSP_ACK_MASK, bytes([self._status_byte()]))
        elif cmd == CMD_GET_STATUS:
            pay = struct.pack(
                "<BBBHB",
                self._status_byte(),
                self.ctrl_byte,
                self.phase_sel,
                self.last_cap_count,
                self.ab_state,
            )
            rsp = encode_frame(CMD_GET_STATUS | RSP_ACK_MASK, pay)
        elif cmd == CMD_SPI_DUT_XFER:
            hdr, val = struct.unpack(">BH", payload[:3])
            is_wr = bool(hdr & 0x80)
            addr = hdr & 0x7F
            if is_wr:
                self.dut_regs[addr] = val
                rx_val = val
            else:
                rx_val = self.dut_regs.get(addr, 0x0000)
            rsp = encode_frame(CMD_SPI_DUT_XFER | RSP_ACK_MASK, struct.pack(">BH", 0xA5, rx_val))
        elif cmd == CMD_SPI_DAC_WRITE:
            cmd_addr, code = struct.unpack(">BH", payload[:3])
            v_out = 2.500 * code / 65535.0
            if cmd_addr == 0x18:
                self.dac_vref_v = v_out
            elif cmd_addr == 0x19:
                self.dac_ibias_uA = (v_out / 50_000.0) * 1e6
            rsp = encode_frame(CMD_SPI_DAC_WRITE | RSP_ACK_MASK, bytes([0x00]))
        elif cmd == CMD_ARM_TRIG_SINGLE:
            pre_trig, total = struct.unpack("<HH", payload[:4])
            ff_en = bool(self.ctrl_byte & 0x04)
            samples, _ = self._synth_tdc_waveform(total, pre_trig, ff_en)
            for i, s in enumerate(samples):
                self.bram[i & 0xFFF] = s
            self.last_cap_count = total
            self.cap_done = True
            self.ab_done = False
            rsp = encode_frame(CMD_ARM_TRIG_SINGLE | RSP_ACK_MASK, struct.pack("<H", pre_trig))
        elif cmd == CMD_RUN_AB_DROOP:
            pre_trig, half_len = struct.unpack("<HH", payload[:4])
            samp_a, _ = self._synth_tdc_waveform(half_len, pre_trig, ff_en=False)
            samp_b, _ = self._synth_tdc_waveform(half_len, pre_trig, ff_en=True)
            for i, s in enumerate(samp_a):
                self.bram[i & 0x7FF] = s
            for i, s in enumerate(samp_b):
                self.bram[0x800 | (i & 0x7FF)] = s
            self.last_cap_count = half_len
            self.cap_done = True
            self.ab_done = True
            self.ab_state = 5
            rsp = encode_frame(CMD_RUN_AB_DROOP | RSP_ACK_MASK, struct.pack("<HH", pre_trig, 0x800 + pre_trig))
        elif cmd == CMD_READ_BRAM:
            start, count = struct.unpack("<HH", payload[:4])
            out = bytes(self.bram[(start + i) & 0xFFF] for i in range(count))
            rsp = encode_frame(CMD_READ_BRAM | RSP_ACK_MASK, out)
        else:
            rsp = encode_frame(RSP_NACK, bytes([ERR_UNKNOWN_CMD]))

        self.rx_queue.extend(rsp)
        return len(data)

    def read(self, n: int = 4096) -> bytes:
        chunk = bytes(self.rx_queue[:n])
        del self.rx_queue[:n]
        return chunk

    def read_ina240_efficiency_point(self, vout_v: float, iout_a: float, vin_v: float = 1.80) -> Dict[str, float]:
        """
        Model onboard dual INA240A2PWR (50 V/V across 0.02 Ohm shunt -> 1.000 V/A)
        high-side current sense readout matching post-layout 28nm Buck IVR loss model:
          - Peak ~89.5% @ 1.3 V, ~87.4% @ 0.9 V (10-MHz, XEL3515-121ME DCR=3.6 mOhm).
        """
        f_sw = 10e6
        l_h = 120e-9
        duty = max(0.25, min(0.85, vout_v / vin_v))
        di_pp = (vin_v - vout_v) * duty / (f_sw * l_h)
        i_rms2 = iout_a * iout_a + (di_pp * di_pp) / 12.0

        # Conduction (power FETs + inductor DCR + PCB) + switching + gate + core + quiescent losses
        r_cond = duty * 0.068 + (1.0 - duty) * 0.052 + 0.0036 + 0.006
        p_cond = i_rms2 * r_cond
        p_sw = 0.5 * vin_v * iout_a * (1.2e-9) * f_sw + 0.5 * 220e-12 * vin_v * vin_v * f_sw
        p_gate = 1.8e-9 * vin_v * f_sw
        p_quiesc = 0.0035
        p_out = vout_v * iout_a
        p_in = p_out + p_cond + p_sw + p_gate + p_quiesc
        i_in = p_in / vin_v
        eff_pct = (p_out / p_in) * 100.0
        return {
            "vin_V": round(vin_v, 4),
            "vout_V": round(vout_v, 4),
            "iout_A": round(iout_a, 4),
            "iin_A": round(i_in, 4),
            "ina240_vin_sense_V": round(i_in * 1.0, 4),   # 0.02 Ohm * 50 V/V = 1.0 V/A
            "ina240_vout_sense_V": round(iout_a * 1.0, 4),
            "pout_W": round(p_out, 4),
            "pin_W": round(p_in, 4),
            "efficiency_pct": round(eff_pct, 2),
        }


class ShanBenchHost:
    """
    Production host driver for the 28nm AI SoC + Proactive IVR bench platform.
    Pass `port="/dev/ttyUSB0"` for live Digilent Nexys Video hardware, or `port=None`
    to run against the byte-accurate `MockNexysFPGA` simulator.
    """

    def __init__(self, port: Optional[str] = None, baudrate: int = 921600, timeout: float = 2.0):
        self.mock: Optional[MockNexysFPGA] = None
        if port is None:
            self.mock = MockNexysFPGA()
            self._ser = self.mock
        else:
            import serial  # type: ignore
            self._ser = serial.Serial(port=port, baudrate=baudrate, timeout=timeout)

    def _transact(self, cmd: int, payload: bytes = b"", raw_override: Optional[bytes] = None) -> Frame:
        pkt = raw_override if raw_override is not None else encode_frame(cmd, payload)
        self._ser.write(pkt)
        raw_rsp = self._ser.read(8192)
        frame, _ = decode_frame(raw_rsp)
        if frame.cmd == RSP_NACK:
            err = frame.payload[0] if frame.payload else 0xFF
            raise ProtocolError(f"FPGA returned NACK (err=0x{err:02X}) for cmd 0x{cmd:02X}")
        if frame.cmd != (cmd | RSP_ACK_MASK):
            raise ProtocolError(f"Unexpected response opcode 0x{frame.cmd:02X} for cmd 0x{cmd:02X}")
        return frame

    def ping(self) -> Tuple[str, int, int]:
        rsp = self._transact(CMD_PING)
        tag = rsp.payload[:2].decode("ascii")
        return tag, rsp.payload[2], rsp.payload[3]

    def set_control(
        self,
        rst_n: bool = True,
        ivr_en: bool = True,
        ff_en: bool = True,
        ape_cal_en: bool = True,
        ext_load_en: bool = False,
        phase_sel: int = 6,
        step_width_cycles: int = 16,
    ) -> int:
        ctrl = (
            (1 if rst_n else 0)
            | ((1 if ivr_en else 0) << 1)
            | ((1 if ff_en else 0) << 2)
            | ((1 if ape_cal_en else 0) << 3)
            | ((1 if ext_load_en else 0) << 4)
        )
        pay = struct.pack("<BBH", ctrl, phase_sel & 0x0F, step_width_cycles & 0xFFFF)
        rsp = self._transact(CMD_SET_CTRL, pay)
        return rsp.payload[0]

    def get_status(self) -> BenchStatus:
        rsp = self._transact(CMD_GET_STATUS)
        st, ctrl, phase, cnt, ab_st = struct.unpack("<BBBHB", rsp.payload[:6])
        return BenchStatus(
            pgood=bool(st & 0x01),
            soc_busy=bool(st & 0x02),
            cal_seen=bool(st & 0x04),
            seq_busy=bool(st & 0x08),
            cap_done=bool(st & 0x10),
            ab_done=bool(st & 0x20),
            vadj_ok=bool(st & 0x40),
            ctrl_byte=ctrl,
            phase_sel=phase,
            last_cap_count=cnt,
            ab_state=ab_st,
        )

    def spi_dut_write(self, addr: int, data: int) -> None:
        self._transact(CMD_SPI_DUT_XFER, encode_dut_spi_frame(True, addr, data))

    def spi_dut_read(self, addr: int) -> int:
        rsp = self._transact(CMD_SPI_DUT_XFER, encode_dut_spi_frame(False, addr, 0))
        return struct.unpack(">H", rsp.payload[1:3])[0]

    def set_dvfs_vref(self, vref_v: float) -> int:
        """Set DUT VREF_IN (0.70 - 1.30 V) via TI DAC8562 Ch A."""
        frame_bytes, code = encode_dac8562_frame("A", vref_v)
        self._transact(CMD_SPI_DAC_WRITE, frame_bytes)
        return code

    def set_ibias_uA(self, ibias_uA: float = 20.0) -> int:
        """Set DUT IBIAS_IN via TI DAC8562 Ch B across 50.0 kOhm 0.1% resistor."""
        v_dac = (ibias_uA * 1e-6) * 50_000.0
        frame_bytes, code = encode_dac8562_frame("B", v_dac)
        self._transact(CMD_SPI_DAC_WRITE, frame_bytes)
        return code

    def read_bram(self, start: int, count: int) -> List[int]:
        rsp = self._transact(CMD_READ_BRAM, struct.pack("<HH", start, count))
        return list(rsp.payload)

    def capture_single_droop(self, pre_trig: int = 16, total_samples: int = 128) -> Tuple[int, List[int]]:
        rsp = self._transact(CMD_ARM_TRIG_SINGLE, struct.pack("<HH", pre_trig, total_samples))
        trig_addr = struct.unpack("<H", rsp.payload[:2])[0]
        samples = self.read_bram(0, total_samples)
        return trig_addr, samples

    def run_ab_droop_capture(self, pre_trig: int = 16, half_len: int = 128) -> Dict[str, object]:
        """Run hardware-sequenced A/B capture: Bank A (FF_EN=0) vs Bank B (FF_EN=1)."""
        rsp = self._transact(CMD_RUN_AB_DROOP, struct.pack("<HH", pre_trig, half_len))
        trig_a, trig_b = struct.unpack("<HH", rsp.payload[:4])
        bank_a = self.read_bram(0, half_len)
        bank_b = self.read_bram(2048, half_len)
        base_a = float(np.median(bank_a[: max(1, pre_trig)]))
        base_b = float(np.median(bank_b[: max(1, pre_trig)]))
        droop_a_lsb = base_a - min(bank_a)
        droop_b_lsb = base_b - min(bank_b)
        return {
            "trig_addr_a": trig_a,
            "trig_addr_b": trig_b,
            "bank_a_codes": bank_a,
            "bank_b_codes": bank_b,
            "reactive_droop_lsb": round(droop_a_lsb, 2),
            "reactive_droop_mV": round(droop_a_lsb * 6.0, 2),
            "proactive_droop_lsb": round(droop_b_lsb, 2),
            "proactive_droop_mV": round(droop_b_lsb * 6.0, 2),
            "droop_reduction_pct": round((1.0 - droop_b_lsb / max(droop_a_lsb, 1e-6)) * 100.0, 1),
        }
