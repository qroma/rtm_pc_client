"""Typed data structures shared by the client modules."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class TelemetryFrame:
    frame_counter: int
    timestamp_ms: int
    mode: int
    is_ready: bool
    v_ant_mv: float
    v_et_mv: float
    dv_cor_mv: float
    t_a_celsius: float
    t_et_celsius: float
    kappa_curr: float
    tau_opt_sec: float
    sigma_t_opt: float
    rfi_rejected: bool = False
    rfi_reject_count: int = 0


@dataclass(slots=True)
class CorrectionFrame:
    timestamp_ms: int
    dv_interp: float
    t_a_interp_celsius: float
    k_interp: float


@dataclass(slots=True)
class ScanPoint:
    x_mm: float
    y_mm: float
    temperature_celsius: float
    timestamp_ms: int | None = None

@dataclass(slots=True)
class SessionEvent:
    event_type: str
    timestamp_ms: int | None
    frame_counter: int | None
    wall_time_utc: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SessionData:
    session_id: str
    telemetry: list[TelemetryFrame] = field(default_factory=list)
    corrections: list[CorrectionFrame] = field(default_factory=list)
    scan_points: list[ScanPoint] = field(default_factory=list)
    events: list[SessionEvent] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of this session."""
        return asdict(self)

