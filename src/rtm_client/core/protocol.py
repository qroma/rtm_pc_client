"""Parser and command helpers for the STM32 ASCII telemetry protocol."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .models import CorrectionFrame, TelemetryFrame

_CRC_RE = re.compile(r"^[0-9A-Fa-f]{4}$")


class FrameProtocolError(ValueError):
    """Raised when a telemetry frame is malformed or fails its CRC."""


def crc16_ccitt(data: bytes, initial: int = 0xFFFF) -> int:
    """Calculate CRC-16-CCITT (poly 0x1021), matching the firmware."""
    crc = initial
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def _validated_payload(line: str | bytes) -> list[str]:
    if isinstance(line, bytes):
        try:
            line = line.decode("ascii")
        except UnicodeDecodeError as exc:
            raise FrameProtocolError("Frame is not ASCII") from exc

    line = line.strip()
    payload, separator, checksum = line.rpartition("*")
    if not separator or not payload.startswith("$"):
        raise FrameProtocolError("Frame must contain a '$' payload and '*CRC16' suffix")
    if not _CRC_RE.fullmatch(checksum):
        raise FrameProtocolError("CRC must be exactly four hexadecimal digits")
    expected = crc16_ccitt(payload.encode("ascii"))
    if int(checksum, 16) != expected:
        raise FrameProtocolError(
            f"CRC mismatch: received {checksum.upper()}, expected {expected:04X}"
        )
    return payload[1:].split(",")


def parse_frame(line: str | bytes) -> TelemetryFrame | CorrectionFrame:
    """Validate a wire frame and return its typed representation."""
    fields = _validated_payload(line)
    try:
        if fields[0] == "RTM" and len(fields) == 13:
            values = [float(value) for value in fields[1:]]
            if not all(math.isfinite(value) for value in values):
                raise FrameProtocolError("Telemetry values must be finite")
            return TelemetryFrame(
                frame_counter=int(fields[1]),
                timestamp_ms=int(fields[2]),
                mode=int(fields[3]),
                is_ready=bool(int(fields[4])),
                v_ant_mv=values[4],
                v_et_mv=values[5],
                dv_cor_mv=values[6],
                t_a_celsius=values[7],
                t_et_celsius=values[8],
                kappa_curr=values[9],
                tau_opt_sec=values[10],
                sigma_t_opt=values[11],
            )
        if fields[0] == "RTM_COR" and len(fields) == 5:
            values = [float(value) for value in fields[1:]]
            if not all(math.isfinite(value) for value in values):
                raise FrameProtocolError("Correction values must be finite")
            return CorrectionFrame(
                timestamp_ms=int(fields[1]),
                dv_interp=values[1],
                t_a_interp_celsius=values[2],
                k_interp=values[3],
            )
    except (ValueError, OverflowError) as exc:
        if isinstance(exc, FrameProtocolError):
            raise
        raise FrameProtocolError(f"Invalid numeric field: {exc}") from exc
    raise FrameProtocolError(f"Unsupported frame type or field count: {fields[0]!r}")


def format_command(command: str, value: float | None = None) -> str:
    """Format a supported firmware command with its required line ending."""
    if command in {"START", "STOP", "CAL_ASYM"}:
        if value is not None:
            raise ValueError(f"{command} does not accept a value")
        return f"CMD:{command}\n"
    prefixes = {"KCAL": (0.01, 1.0e6), "DTDOP": (0.01, 5.0)}
    if command not in prefixes or value is None or not math.isfinite(value):
        raise ValueError("Expected START, STOP, CAL_ASYM, KCAL=<value>, or DTDOP=<value>")
    lower, upper = prefixes[command]
    valid_range = lower < value < upper if command == "KCAL" else lower < value <= upper
    if not valid_range:
        raise ValueError(f"{command} is outside the firmware's accepted range")
    return f"CMD:{command}={value:.6g}\n"


def command_start() -> str:
    return format_command("START")


def command_stop() -> str:
    return format_command("STOP")


def command_calibrate_asymmetry() -> str:
    return format_command("CAL_ASYM")


def command_set_k_cal(value: float) -> str:
    return format_command("KCAL", value)


def command_set_allowed_error(value: float) -> str:
    return format_command("DTDOP", value)
