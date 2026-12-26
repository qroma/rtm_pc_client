"""Session logging and CSV/JSON export helpers."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path

from .models import CorrectionFrame, SessionData, TelemetryFrame


def export_session_json(session: SessionData, path: str | Path) -> Path:
    """Write all session data to a UTF-8 JSON file."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(session.to_dict(), indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf-8",
    )
    return destination


def export_session_csv(session: SessionData, path: str | Path) -> Path:
    """Export telemetry, correction, and scan records as tagged CSV rows."""
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    fields = (
        "record_type", "frame_counter", "timestamp_ms", "mode", "is_ready",
        "v_ant_mv", "v_et_mv", "dv_cor_mv", "t_a_celsius", "t_et_celsius",
        "kappa_curr", "tau_opt_sec", "sigma_t_opt", "rfi_rejected",
        "rfi_reject_count", "dv_interp",
        "t_a_interp_celsius", "k_interp", "x_mm", "y_mm",
        "temperature_celsius",
    )
    with destination.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for frame in session.telemetry:
            writer.writerow({"record_type": "telemetry", **asdict(frame)})
        for correction in session.corrections:
            writer.writerow({"record_type": "correction", **asdict(correction)})
        for point in session.scan_points:
            writer.writerow({"record_type": "scan_point", **asdict(point)})
    return destination


class SessionLogger:
    """Append live telemetry and retrospective corrections to a session."""

    def __init__(self, session: SessionData) -> None:
        self.session = session

    def log_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        if isinstance(frame, TelemetryFrame):
            self.session.telemetry.append(frame)
        elif isinstance(frame, CorrectionFrame):
            self.session.corrections.append(frame)
        else:
            raise TypeError(f"Unsupported session record: {type(frame).__name__}")
