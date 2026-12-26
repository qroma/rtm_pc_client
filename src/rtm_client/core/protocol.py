"""Parser, encoder, diagnostics, and command helpers for the STM32 ASCII protocol."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re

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
        if fields[0] == "RTM" and len(fields) in (13, 15):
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
                rfi_rejected=bool(int(fields[13])) if len(fields) > 13 else False,
                rfi_reject_count=int(fields[14]) if len(fields) > 14 else 0,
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


def encode_telemetry_frame(frame: TelemetryFrame) -> str:
    """Serialize a TelemetryFrame into a CRC-protected ASCII wire line."""
    payload = (
        f"$RTM,{frame.frame_counter},{frame.timestamp_ms},{frame.mode},"
        f"{int(frame.is_ready)},{frame.v_ant_mv:.4f},{frame.v_et_mv:.4f},"
        f"{frame.dv_cor_mv:.4f},{frame.t_a_celsius:.4f},{frame.t_et_celsius:.3f},"
        f"{frame.kappa_curr:.6f},{frame.tau_opt_sec:.3f},{frame.sigma_t_opt:.4f},"
        f"{int(frame.rfi_rejected)},{frame.rfi_reject_count}"
    )
    checksum = crc16_ccitt(payload.encode("ascii"))
    return f"{payload}*{checksum:04X}\r\n"


def encode_correction_frame(frame: CorrectionFrame) -> str:
    """Serialize a CorrectionFrame into a CRC-protected ASCII wire line."""
    payload = (
        f"$RTM_COR,{frame.timestamp_ms},{frame.dv_interp:.4f},"
        f"{frame.t_a_interp_celsius:.4f},{frame.k_interp:.6f}"
    )
    checksum = crc16_ccitt(payload.encode("ascii"))
    return f"{payload}*{checksum:04X}\r\n"


def format_command(command: str, value: float | None = None) -> str:
    """Format a supported firmware command with its required line ending."""
    if command in {"START", "STOP", "RESET", "CAL_ASYM"}:
        if value is not None:
            raise ValueError(f"{command} does not accept a value")
        return f"CMD:{command}\n"
    prefixes = {"KCAL": (0.01, 1.0e6), "DTDOP": (0.01, 5.0)}
    if command not in prefixes or value is None or not math.isfinite(value):
        raise ValueError("Expected START, STOP, RESET, CAL_ASYM, KCAL=<value>, or DTDOP=<value>")
    lower, upper = prefixes[command]
    valid_range = lower < value < upper if command == "KCAL" else lower < value <= upper
    if not valid_range:
        raise ValueError(f"{command} is outside the firmware's accepted range")
    return f"CMD:{command}={value:.6g}\n"


def command_start() -> str:
    return format_command("START")


def command_stop() -> str:
    return format_command("STOP")


def command_reset() -> str:
    return format_command("RESET")


def command_calibrate_asymmetry() -> str:
    return format_command("CAL_ASYM")


def command_set_k_cal(value: float) -> str:
    return format_command("KCAL", value)


def command_set_allowed_error(value: float) -> str:
    return format_command("DTDOP", value)


@dataclass(slots=True)
class LinkDiagnostics:
    """Tracks frame counters, dropped telemetry frames, and CRC errors."""

    total_live_frames: int = 0
    total_correction_frames: int = 0
    crc_errors: int = 0
    dropped_frames: int = 0
    _last_frame_counter: int | None = None

    def register_frame(self, frame: TelemetryFrame | CorrectionFrame) -> int:
        """Record a valid frame and return the number of missing live frames."""
        if isinstance(frame, CorrectionFrame):
            self.total_correction_frames += 1
            return 0

        self.total_live_frames += 1
        gap = 0
        if self._last_frame_counter is not None and frame.frame_counter > self._last_frame_counter + 1:
            gap = frame.frame_counter - self._last_frame_counter - 1
            self.dropped_frames += gap
        self._last_frame_counter = frame.frame_counter
        return gap

    def register_error(self) -> None:
        self.crc_errors += 1

    def snapshot(self) -> dict[str, int]:
        return {
            "total_live_frames": self.total_live_frames,
            "total_correction_frames": self.total_correction_frames,
            "crc_errors": self.crc_errors,
            "dropped_frames": self.dropped_frames,
        }

    def reset(self) -> None:
        """Reset all frame counters and drop tracking for a new study."""
        self.total_live_frames = 0
        self.total_correction_frames = 0
        self.crc_errors = 0
        self.dropped_frames = 0
        self._last_frame_counter = None
