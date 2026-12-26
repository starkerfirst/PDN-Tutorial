"""
Binary Framed UART Protocol Matching rtl/fpga_nexys_video/uart_host_bridge.v Bit-for-Bit.

Frame Format:
  [SYNC0=0xAA, SYNC1=0x55, CMD, LEN_L, LEN_H, PAYLOAD..., CRC8]

CRC-8/SMBUS:
  Polynomial: x^8 + x^2 + x + 1 (0x07), Init: 0x00, MSB-first,
  computed over [CMD, LEN_L, LEN_H, PAYLOAD...].
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Tuple

SYNC0 = 0xAA
SYNC1 = 0x55
SYNC_BYTES = bytes([SYNC0, SYNC1])

# Command Opcodes (1:1 match to uart_host_bridge.v)
CMD_PING = 0x01
CMD_SET_CTRL = 0x02
CMD_GET_STATUS = 0x03
CMD_SPI_DUT_XFER = 0x04
CMD_SPI_DAC_WRITE = 0x05
CMD_ARM_TRIG_SINGLE = 0x06
CMD_RUN_AB_DROOP = 0x07
CMD_READ_BRAM = 0x08

RSP_ACK_MASK = 0x80
RSP_NACK = 0xFF

ERR_CRC_MISMATCH = 0x01
ERR_UNKNOWN_CMD = 0x02


class ProtocolError(RuntimeError):
    """Raised on framing, CRC-8, or NACK protocol errors."""


@dataclass(frozen=True)
class Frame:
    cmd: int
    payload: bytes


def crc8_smbus(data: bytes, init: int = 0x00) -> int:
    """Bit-exact CRC-8 (poly 0x07) matching uart_host_bridge.v::crc8_next."""
    crc = init & 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def encode_frame(cmd: int, payload: bytes = b"") -> bytes:
    """Serialize a binary command or response frame with SYNC header and CRC-8."""
    if not (0 <= cmd <= 0xFF):
        raise ValueError(f"Command byte out of range: {cmd}")
    if len(payload) > 0xFFFF:
        raise ValueError(f"Payload too large: {len(payload)} bytes")
    body = struct.pack("<BH", cmd, len(payload)) + payload
    crc = crc8_smbus(body)
    return SYNC_BYTES + body + bytes([crc])


def decode_frame(raw: bytes) -> Tuple[Frame, bytes]:
    """
    Parse one complete binary frame from `raw`, returning (Frame, remaining_bytes).
    Raises ProtocolError if sync is missing, frame is truncated, or CRC-8 fails.
    """
    idx = raw.find(SYNC_BYTES)
    if idx < 0:
        raise ProtocolError("SYNC header 0xAA 0x55 not found in buffer")
    buf = raw[idx:]
    if len(buf) < 6:
        raise ProtocolError(f"Truncated frame header ({len(buf)} bytes)")
    cmd, length = struct.unpack("<BH", buf[2:5])
    total_len = 5 + length + 1
    if len(buf) < total_len:
        raise ProtocolError(f"Truncated payload: expected {total_len} bytes, got {len(buf)}")
    payload = buf[5 : 5 + length]
    rx_crc = buf[5 + length]
    calc_crc = crc8_smbus(buf[2 : 5 + length])
    if rx_crc != calc_crc:
        raise ProtocolError(f"CRC-8 mismatch: got 0x{rx_crc:02X}, expected 0x{calc_crc:02X}")
    return Frame(cmd=cmd, payload=payload), buf[total_len:]


def encode_dac8562_frame(channel: str, voltage_v: float, vref_int: float = 2.500, gain: int = 1) -> Tuple[bytes, int]:
    """
    Encode a 24-bit TI DAC8562 SPI frame (Write to Input Register & Update DAC).
    On the evaluation board, DAC8562 internal 2.5V reference with gain=1 gives 0..2.5V full scale:
      - Ch A ('A'): VREF_IN (0.70 - 1.30 V DVFS target)
      - Ch B ('B'): VOUTB -> 50.0 kOhm 0.1% resistor -> IBIAS_IN (1.000 V -> 20.0 uA)
    """
    fs = vref_int * gain
    if not (0.0 <= voltage_v <= fs):
        raise ValueError(f"DAC8562 voltage {voltage_v}V out of [0, {fs}]V range")
    code = int(round((voltage_v / fs) * 65535.0))
    code = max(0, min(65535, code))
    cmd_addr = 0x18 if channel.upper() == "A" else 0x19  # 011_000 (Ch A) / 011_001 (Ch B)
    frame_bytes = struct.pack(">BH", cmd_addr, code)
    return frame_bytes, code


def encode_dut_spi_frame(write: bool, addr: int, data: int = 0) -> bytes:
    """Encode a 24-bit Mode-0 DUT SPI transaction: [23]=RW, [22:16]=ADDR, [15:0]=DATA."""
    if not (0 <= addr <= 0x7F):
        raise ValueError(f"DUT SPI addr out of 7-bit range: 0x{addr:X}")
    hdr = (0x80 if write else 0x00) | (addr & 0x7F)
    return struct.pack(">BH", hdr, data & 0xFFFF)
