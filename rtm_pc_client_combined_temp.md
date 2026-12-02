# RTM PC Client — combined project files

Generated as a temporary, read-only project snapshot. Each section identifies the original file name and location.

<!-- File: .gitignore | Location: .gitignore -->
```
.venv/
venv/
__pycache__/
*.py[cod]
.pytest_cache/
.coverage
htmlcov/
build/
dist/
*.egg-info/
.env
.env.*
.idea/
.vscode/
```

<!-- File: default_profile.json | Location: config\default_profile.json -->
```
{
  "k_cal": 2.33,
  "gamma_squared": 0.0,
  "T_rev_celsius": 25.0,
  "grid": {
    "x_min_mm": 0.0,
    "x_max_mm": 100.0,
    "y_min_mm": 0.0,
    "y_max_mm": 100.0,
    "step_mm": 5.0
  },
  "serial": {
    "port": "",
    "baudrate": 460800
  }
}
```

<!-- File: pyproject.toml | Location: pyproject.toml -->
```
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "rtm-client"
version = "0.1.0"
description = "Desktop client for the RTM STM32 radiometer"
requires-python = ">=3.11"
dependencies = [
    "azure-storage-blob>=12.19",
    "numpy>=1.26",
    "PyQt6>=6.6",
    "pyqtgraph>=0.13",
    "pyserial>=3.5",
    "scipy>=1.11",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[project.scripts]
rtm-client = "rtm_client.main:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

<!-- File: README.md | Location: README.md -->
````
# RTM PC Client

Desktop client for monitoring and analyzing telemetry from the RTM STM32
radiometer.

## Requirements

- Python 3.10 or newer
- A Windows serial port connected to the firmware for hardware operation

## Install

From this directory, create and activate a virtual environment, then install
the project and its development dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Alternatively, install dependencies from `requirements.txt`.

## Run

```powershell
rtm-client
```

The application starts with the mock telemetry simulator. Choose **Serial
port**, enter the port name (for example, `COM3`), and select **Connect** to use
the STM32 device. Firmware serial commands and telemetry frames use the
CRC-16-CCITT protocol documented by the firmware project.

## Tests

```powershell
python -m pytest
```

## Configuration and exports

The starter profile is in `config/default_profile.json`. Session data can be
exported to CSV or JSON with the storage helpers. Azure uploads require an
Azure Blob Storage connection string supplied by the calling application;
credentials should not be committed to this repository.
````

<!-- File: requirements.txt | Location: requirements.txt -->
```
azure-storage-blob>=12.19
numpy>=1.26
PyQt6>=6.6
pyqtgraph>=0.13
pyserial>=3.5
scipy>=1.11
pytest>=8.0
```

<!-- File: __init__.py | Location: src\rtm_client\__init__.py -->
```
"""Desktop client for the RTM STM32 radiometer."""

__version__ = "0.1.0"
```

<!-- File: __init__.py | Location: src\rtm_client\cloud\__init__.py -->
```
"""Cloud session-export integrations."""
```

<!-- File: azure_uploader.py | Location: src\rtm_client\cloud\azure_uploader.py -->
```
"""Asynchronous upload of a serialized session to Azure Blob Storage."""

from __future__ import annotations

import json

from rtm_client.core.models import SessionData


async def upload_session(
    session: SessionData,
    connection_string: str,
    container_name: str,
    blob_name: str,
) -> None:
    """Upload session JSON; Azure SDK errors are allowed to reach the caller."""
    from azure.storage.blob.aio import BlobServiceClient

    payload = json.dumps(
        session.to_dict(), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    async with BlobServiceClient.from_connection_string(connection_string) as service:
        container = service.get_container_client(container_name)
        await container.upload_blob(blob_name, payload, overwrite=True)
```

<!-- File: __init__.py | Location: src\rtm_client\core\__init__.py -->
```
"""Data models, wire protocol, and radiometer analysis."""
```

<!-- File: allan.py | Location: src\rtm_client\core\allan.py -->
```
"""Float64 overlapping Allan deviation with approximate confidence intervals."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Iterable

import numpy as np
from scipy.stats import chi2


@dataclass(frozen=True, slots=True)
class AllanPoint:
    tau_seconds: float
    deviation: float
    confidence_low: float
    confidence_high: float
    degrees_of_freedom: float


def allan_deviation(
    samples: Iterable[float],
    sample_period_seconds: float = 0.1,
    confidence: float = 0.95,
) -> list[AllanPoint]:
    """Compute overlapping Allan deviation and chi-square confidence bounds.

    The degrees of freedom use a conservative block-count approximation; the
    intervals should be treated as estimates for finite, correlated records.
    """
    values = np.asarray(list(samples), dtype=np.float64)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("At least three one-dimensional samples are required")
    if not np.isfinite(values).all():
        raise ValueError("Samples must be finite")
    if not np.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
        raise ValueError("sample_period_seconds must be finite and positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")

    cumulative = np.concatenate((np.zeros(1, dtype=np.float64), np.cumsum(values)))
    results: list[AllanPoint] = []
    for averaging_factor in (1, 2, 4, 8, 16, 32):
        if 2 * averaging_factor >= values.size:
            break
        first = (
            cumulative[averaging_factor:-averaging_factor]
            - cumulative[:-2 * averaging_factor]
        )
        second = (
            cumulative[2 * averaging_factor:] - cumulative[averaging_factor:-averaging_factor]
        )
        differences = (second - first) / averaging_factor
        variance = float(np.mean(np.square(differences, dtype=np.float64)) / 2.0)
        deviation = sqrt(max(variance, 0.0))
        dof = max(1.0, float(values.size // averaging_factor - 1))
        tail = (1.0 - confidence) / 2.0
        lower = sqrt(dof * variance / chi2.ppf(1.0 - tail, dof))
        upper = sqrt(dof * variance / chi2.ppf(tail, dof))
        results.append(
            AllanPoint(
                tau_seconds=averaging_factor * sample_period_seconds,
                deviation=deviation,
                confidence_low=float(lower),
                confidence_high=float(upper),
                degrees_of_freedom=dof,
            )
        )
    return results
```

<!-- File: calibration.py | Location: src\rtm_client\core\calibration.py -->
```
"""Detector scale calibration and antenna reflection correction."""

from __future__ import annotations

import math


def calibrate_k_cal(
    voltage_low: float,
    temperature_low_celsius: float,
    voltage_high: float,
    temperature_high_celsius: float,
) -> float:
    """Calculate the detector scale from two known temperature/voltage points."""
    values = (voltage_low, temperature_low_celsius, voltage_high, temperature_high_celsius)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Calibration inputs must be finite")
    delta_temperature = temperature_high_celsius - temperature_low_celsius
    if delta_temperature == 0:
        raise ValueError("Calibration temperatures must be distinct")
    k_cal = (voltage_high - voltage_low) / delta_temperature
    if k_cal <= 0:
        raise ValueError("Calibration points must produce a positive k_cal")
    return k_cal


def antenna_temperature(
    dv_corrected: float,
    reference_temperature_celsius: float,
    k_cal: float,
) -> float:
    """Convert compensated linear signal to primary antenna temperature."""
    if not all(math.isfinite(value) for value in (
        dv_corrected, reference_temperature_celsius, k_cal
    )):
        raise ValueError("Temperature inputs must be finite")
    if k_cal <= 0:
        raise ValueError("k_cal must be positive")
    return reference_temperature_celsius + dv_corrected / k_cal


def correct_reflection(
    measured_temperature_celsius: float,
    gamma_squared: float,
    reverse_temperature_celsius: float,
) -> float:
    """Undo the two-temperature reflection mixture for |Γ|² in [0, 1)."""
    if not all(math.isfinite(value) for value in (
        measured_temperature_celsius, gamma_squared, reverse_temperature_celsius
    )):
        raise ValueError("Reflection-correction inputs must be finite")
    if not 0 <= gamma_squared < 1:
        raise ValueError("gamma_squared must be in [0, 1)")
    return (
        measured_temperature_celsius - gamma_squared * reverse_temperature_celsius
    ) / (1.0 - gamma_squared)
```

<!-- File: models.py | Location: src\rtm_client\core\models.py -->
```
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
class SessionData:
    session_id: str
    telemetry: list[TelemetryFrame] = field(default_factory=list)
    corrections: list[CorrectionFrame] = field(default_factory=list)
    scan_points: list[ScanPoint] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of this session."""
        return asdict(self)
```

<!-- File: protocol.py | Location: src\rtm_client\core\protocol.py -->
```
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
```

<!-- File: spatial.py | Location: src\rtm_client\core\spatial.py -->
```
"""IDW scan interpolation and a one-sided Neyman-Pearson anomaly test."""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Iterable

import numpy as np

from .models import ScanPoint


def idw_interpolate(
    points: Iterable[ScanPoint],
    x_mm: float,
    y_mm: float,
    power: float = 2.0,
) -> float:
    """Interpolate a temperature at one coordinate using inverse-distance weights."""
    data = list(points)
    if not data:
        raise ValueError("At least one scan point is required")
    if not math.isfinite(power) or power <= 0:
        raise ValueError("power must be finite and positive")
    if not math.isfinite(x_mm) or not math.isfinite(y_mm):
        raise ValueError("Coordinates must be finite")

    coordinates = np.asarray(
        [(point.x_mm, point.y_mm) for point in data], dtype=np.float64
    )
    temperatures = np.asarray(
        [point.temperature_celsius for point in data], dtype=np.float64
    )
    if not np.isfinite(coordinates).all() or not np.isfinite(temperatures).all():
        raise ValueError("Scan points must contain finite values")
    distances = np.hypot(coordinates[:, 0] - x_mm, coordinates[:, 1] - y_mm)
    exact = distances == 0
    if exact.any():
        return float(np.mean(temperatures[exact], dtype=np.float64))
    weights = np.power(distances, -power, dtype=np.float64)
    return float(np.dot(weights, temperatures) / np.sum(weights, dtype=np.float64))


def interpolate_grid(
    points: Iterable[ScanPoint],
    x_coordinates_mm: Iterable[float],
    y_coordinates_mm: Iterable[float],
    power: float = 2.0,
) -> np.ndarray:
    """Return a float64 IDW surface with rows corresponding to y coordinates."""
    data = list(points)
    xs = np.asarray(list(x_coordinates_mm), dtype=np.float64)
    ys = np.asarray(list(y_coordinates_mm), dtype=np.float64)
    if xs.ndim != 1 or ys.ndim != 1 or not xs.size or not ys.size:
        raise ValueError("Grid axes must be non-empty one-dimensional sequences")
    return np.asarray(
        [[idw_interpolate(data, x, y, power) for x in xs] for y in ys],
        dtype=np.float64,
    )


def neyman_pearson_threshold(
    background_mean: float,
    background_std: float,
    false_alarm_probability: float = 0.01,
) -> float:
    """Return an upper-tail Gaussian threshold for the requested false alarm rate."""
    if not math.isfinite(background_mean):
        raise ValueError("background_mean must be finite")
    if not math.isfinite(background_std) or background_std <= 0:
        raise ValueError("background_std must be finite and positive")
    if not 0 < false_alarm_probability < 1:
        raise ValueError("false_alarm_probability must be between zero and one")
    quantile = NormalDist().inv_cdf(1.0 - false_alarm_probability)
    return background_mean + quantile * background_std


def neyman_pearson_detect(
    value: float,
    background_mean: float,
    background_std: float,
    false_alarm_probability: float = 0.01,
) -> bool:
    """Test whether one value exceeds the Gaussian background threshold."""
    if not math.isfinite(value):
        raise ValueError("value must be finite")
    return value > neyman_pearson_threshold(
        background_mean, background_std, false_alarm_probability
    )
```

<!-- File: storage.py | Location: src\rtm_client\core\storage.py -->
```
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
        "kappa_curr", "tau_opt_sec", "sigma_t_opt", "dv_interp",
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
```

<!-- File: main.py | Location: src\rtm_client\main.py -->
```
"""Application entry point."""

from __future__ import annotations

import sys

from PyQt6.QtWidgets import QApplication

from rtm_client.transport.mock_worker import MockWorker
from rtm_client.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.set_transport(MockWorker())
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
```

<!-- File: __init__.py | Location: src\rtm_client\transport\__init__.py -->
```
"""Serial and simulated telemetry transports."""
```

<!-- File: mock_worker.py | Location: src\rtm_client\transport\mock_worker.py -->
```
"""STM32 telemetry simulator with white noise and Ornstein-Uhlenbeck drift."""

from __future__ import annotations

import math
import random
import time

from PyQt6.QtCore import QThread, pyqtSignal

from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class MockWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)

    def __init__(self, sample_period_seconds: float = 0.1, seed: int | None = None):
        super().__init__()
        if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
            raise ValueError("sample_period_seconds must be finite and positive")
        self.sample_period_seconds = sample_period_seconds
        self._random = random.Random(seed)
        self._drift = 0.0

    def run(self) -> None:
        counter = 0
        start = time.monotonic()
        next_correction = 10
        while not self.isInterruptionRequested():
            counter += 1
            timestamp_ms = int((time.monotonic() - start) * 1000)
            self._drift += -0.02 * self._drift + 0.015 * self._random.gauss(0, 1)
            noise = self._random.gauss(0, 0.03)
            temperature = 30.0 + self._drift + noise
            self.frame_received.emit(
                TelemetryFrame(
                    frame_counter=counter,
                    timestamp_ms=timestamp_ms,
                    mode=1,
                    is_ready=True,
                    v_ant_mv=1500.0 + noise,
                    v_et_mv=1498.0,
                    dv_cor_mv=2.0 + noise,
                    t_a_celsius=temperature,
                    t_et_celsius=25.0,
                    kappa_curr=1.0,
                    tau_opt_sec=0.8,
                    sigma_t_opt=0.1,
                )
            )
            if counter == next_correction:
                for offset in range(5):
                    self.frame_received.emit(
                        CorrectionFrame(
                            timestamp_ms=max(0, timestamp_ms - (4 - offset) * 100),
                            dv_interp=1.9 + noise,
                            t_a_interp_celsius=29.9 + self._drift,
                            k_interp=1.0,
                        )
                    )
                next_correction += 100
            self.msleep(max(1, round(self.sample_period_seconds * 1000)))

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)
```

<!-- File: serial_worker.py | Location: src\rtm_client\transport\serial_worker.py -->
```
"""Background serial reader for CRC-protected STM32 telemetry."""

from __future__ import annotations

from queue import Empty, Queue

import serial
from PyQt6.QtCore import QThread, pyqtSignal

from rtm_client.core.models import CorrectionFrame, TelemetryFrame
from rtm_client.core.protocol import FrameProtocolError, parse_frame


class SerialWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)
    command_requested = pyqtSignal(str)

    def __init__(self, port: str, baudrate: int = 460800) -> None:
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self._commands: Queue[str] = Queue()
        self._serial: serial.Serial | None = None
        self.command_requested.connect(self._queue_command)

    def _queue_command(self, command: str) -> None:
        self._commands.put(command)

    def send_command(self, command: str) -> None:
        """Queue a newline-terminated command for the serial thread."""
        if not command.endswith("\n"):
            raise ValueError("Commands must end with a newline")
        self.command_requested.emit(command)

    def run(self) -> None:
        try:
            with serial.Serial(self.port, self.baudrate, timeout=0.1) as connection:
                self._serial = connection
                while not self.isInterruptionRequested():
                    try:
                        command = self._commands.get_nowait()
                    except Empty:
                        command = ""
                    if command:
                        connection.write(command.encode("ascii"))
                    line = connection.readline()
                    if line:
                        try:
                            frame = parse_frame(line)
                        except FrameProtocolError as exc:
                            self.error_occurred.emit(str(exc))
                        else:
                            if isinstance(frame, (TelemetryFrame, CorrectionFrame)):
                                self.frame_received.emit(frame)
        except (serial.SerialException, OSError, UnicodeEncodeError) as exc:
            self.error_occurred.emit(f"Serial transport failed: {exc}")
        finally:
            self._serial = None

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)
```

<!-- File: __init__.py | Location: src\rtm_client\ui\__init__.py -->
```
"""PyQt6 application widgets."""
```

<!-- File: calibration_dialog.py | Location: src\rtm_client\ui\calibration_dialog.py -->
```
"""Dialog for two-point detector calibration and switch-asymmetry calibration."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from rtm_client.core.calibration import calibrate_k_cal


class CalibrationDialog(QDialog):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Radiometer calibration")
        self.kappa = QDoubleSpinBox()
        self.kappa.setRange(0.0001, 1_000_000.0)
        self.kappa.setValue(1.0)
        self.voltage_low = QDoubleSpinBox()
        self.voltage_high = QDoubleSpinBox()
        self.temperature_low = QDoubleSpinBox()
        self.temperature_high = QDoubleSpinBox()
        for field in (self.voltage_low, self.voltage_high):
            field.setRange(-1_000_000.0, 1_000_000.0)
        for field in (self.temperature_low, self.temperature_high):
            field.setRange(-273.15, 1_000_000.0)
        form = QFormLayout()
        form.addRow("Asymmetry κ", self.kappa)
        form.addRow("Low-point signal", self.voltage_low)
        form.addRow("Low-point temperature (°C)", self.temperature_low)
        form.addRow("High-point signal", self.voltage_high)
        form.addRow("High-point temperature (°C)", self.temperature_high)
        self.result_label = QLabel("Enter two distinct calibration temperatures.")
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.result_label)
        layout.addWidget(buttons)
        self.voltage_low.valueChanged.connect(self._update_result)
        self.voltage_high.valueChanged.connect(self._update_result)
        self.temperature_low.valueChanged.connect(self._update_result)
        self.temperature_high.valueChanged.connect(self._update_result)

    def _update_result(self) -> None:
        try:
            value = calibrate_k_cal(
                self.voltage_low.value(),
                self.temperature_low.value(),
                self.voltage_high.value(),
                self.temperature_high.value(),
            )
        except ValueError as exc:
            self.result_label.setText(str(exc))
        else:
            self.result_label.setText(f"k_cal = {value:.6g}")

    @property
    def k_cal(self) -> float:
        return calibrate_k_cal(
            self.voltage_low.value(),
            self.temperature_low.value(),
            self.voltage_high.value(),
            self.temperature_high.value(),
        )
```

<!-- File: live_plot_widget.py | Location: src\rtm_client\ui\live_plot_widget.py -->
```
"""Live plot of raw and retrospectively corrected temperature readings."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtWidgets import QWidget

from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class LivePlotWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, capacity: int = 600):
        super().__init__(parent)
        self._raw: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._corrected: deque[tuple[int, float]] = deque(maxlen=capacity)
        self.plot = pg.PlotWidget(title="Live antenna temperature")
        self.plot.setLabel("bottom", "Time", units="s")
        self.plot.setLabel("left", "Temperature", units="°C")
        self._raw_curve = self.plot.plot(name="Raw", pen=pg.mkPen("#4da3ff", width=2))
        self._corrected_curve = self.plot.plot(
            name="RTM_COR", pen=pg.mkPen("#ff9f43", width=2)
        )
        self.plot.addLegend()
        from PyQt6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(self)
        layout.addWidget(self.plot)

    def add_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        if isinstance(frame, TelemetryFrame):
            self._raw.append((frame.timestamp_ms, frame.t_a_celsius))
        else:
            self._corrected.append((frame.timestamp_ms, frame.t_a_interp_celsius))
        self._update_curves()

    def _update_curves(self) -> None:
        if self._raw:
            origin = self._raw[0][0]
            self._raw_curve.setData(
                [(item[0] - origin) / 1000 for item in self._raw],
                [item[1] for item in self._raw],
            )
        if self._corrected:
            origin = self._corrected[0][0]
            self._corrected_curve.setData(
                [(item[0] - origin) / 1000 for item in self._corrected],
                [item[1] for item in self._corrected],
            )
```

<!-- File: main_window.py | Location: src\rtm_client\ui\main_window.py -->
```
"""Main window for live RTM monitoring and transport control."""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rtm_client.core.models import CorrectionFrame, TelemetryFrame
from rtm_client.core.protocol import (
    command_calibrate_asymmetry,
    command_start,
    command_stop,
)
from rtm_client.transport.mock_worker import MockWorker
from rtm_client.transport.serial_worker import SerialWorker
from rtm_client.ui.live_plot_widget import LivePlotWidget
from rtm_client.ui.thermogram_widget import ThermogramWidget


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RTM Radiometer Client")
        self.resize(1100, 750)
        self.transport: object | None = None
        self.status = QLabel("Disconnected")
        self.status.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.ready = QLabel("Not ready")
        self.mode = QComboBox()
        self.mode.addItems(["Mock simulator", "Serial port"])
        self.port = QLineEdit()
        self.port.setPlaceholderText("Serial port (e.g. COM3)")
        self.connect_button = QPushButton("Connect")
        self.start_button = QPushButton("Start")
        self.stop_button = QPushButton("Stop")
        self.calibrate_button = QPushButton("Calibrate asymmetry")
        self.connect_button.clicked.connect(self._connect_selected_transport)
        self.start_button.clicked.connect(self._start_measurement)
        self.stop_button.clicked.connect(self._stop_measurement)
        self.calibrate_button.clicked.connect(self._calibrate_asymmetry)

        toolbar = QHBoxLayout()
        toolbar.addWidget(self.mode)
        toolbar.addWidget(self.port)
        toolbar.addWidget(self.connect_button)
        toolbar.addWidget(self.start_button)
        toolbar.addWidget(self.stop_button)
        toolbar.addWidget(self.calibrate_button)
        toolbar.addWidget(self.ready)
        toolbar.addWidget(self.status)
        self.live_plot = LivePlotWidget()
        self.thermogram = ThermogramWidget()
        body = QVBoxLayout()
        body.addLayout(toolbar)
        body.addWidget(self.live_plot, stretch=3)
        body.addWidget(self.thermogram, stretch=2)
        central = QWidget()
        central.setLayout(body)
        self.setCentralWidget(central)

    def set_transport(self, transport: object) -> None:
        self._stop_transport()
        self.transport = transport
        transport.frame_received.connect(self.handle_frame)
        transport.error_occurred.connect(self.status.setText)
        transport.start()
        self.status.setText("Connected")

    def handle_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        self.live_plot.add_frame(frame)
        if isinstance(frame, TelemetryFrame):
            self.ready.setText("Ready" if frame.is_ready else "Not ready")

    def _send(self, command: str) -> None:
        if self.transport is None:
            self.status.setText("Select a transport before sending commands")
            return
        if hasattr(self.transport, "send_command"):
            self.transport.send_command(command)
        else:
            self.status.setText("Commands are unavailable in mock mode")

    def _start_measurement(self) -> None:
        self._send(command_start())

    def _connect_selected_transport(self) -> None:
        if self.mode.currentIndex() == 0:
            self.set_transport(MockWorker())
            return
        port = self.port.text().strip()
        if not port:
            self.status.setText("Enter a serial port name")
            return
        self.set_transport(SerialWorker(port))

    def _stop_measurement(self) -> None:
        self._send(command_stop())

    def _calibrate_asymmetry(self) -> None:
        self._send(command_calibrate_asymmetry())

    def _stop_transport(self) -> None:
        if self.transport is not None and hasattr(self.transport, "stop"):
            self.transport.stop()
        self.transport = None

    def closeEvent(self, event) -> None:
        self._stop_transport()
        super().closeEvent(event)
```

<!-- File: thermogram_widget.py | Location: src\rtm_client\ui\thermogram_widget.py -->
```
"""Display sampled scan points and their IDW-interpolated thermogram."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from rtm_client.core.models import ScanPoint
from rtm_client.core.spatial import interpolate_grid


class ThermogramWidget(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._points: list[ScanPoint] = []
        self.plot = pg.PlotWidget(title="Spatial temperature scan")
        self.plot.setLabel("bottom", "X", units="mm")
        self.plot.setLabel("left", "Y", units="mm")
        self._image = pg.ImageItem()
        self.plot.addItem(self._image)
        self._scatter = pg.ScatterPlotItem(size=8, brush=pg.mkBrush("#ffffff"))
        self.plot.addItem(self._scatter)
        layout = QVBoxLayout(self)
        layout.addWidget(self.plot)

    def set_scan_points(self, points: list[ScanPoint], grid_step_mm: float = 2.0) -> None:
        if grid_step_mm <= 0:
            raise ValueError("grid_step_mm must be positive")
        self._points = list(points)
        if not self._points:
            self._image.clear()
            self._scatter.setData([])
            return
        xs = np.asarray([point.x_mm for point in self._points], dtype=np.float64)
        ys = np.asarray([point.y_mm for point in self._points], dtype=np.float64)
        x_grid = np.arange(xs.min(), xs.max() + grid_step_mm, grid_step_mm)
        y_grid = np.arange(ys.min(), ys.max() + grid_step_mm, grid_step_mm)
        surface = interpolate_grid(self._points, x_grid, y_grid)
        self._image.setImage(surface, autoLevels=True)
        self._image.setRect(
            QRectF(
                float(x_grid[0]),
                float(y_grid[0]),
                float(grid_step_mm * max(len(x_grid) - 1, 1)),
                float(grid_step_mm * max(len(y_grid) - 1, 1)),
            )
        )
        self._scatter.setData(
            [{"pos": (point.x_mm, point.y_mm)} for point in self._points]
        )
```

<!-- File: test_protocol_and_math.py | Location: tests\test_protocol_and_math.py -->
```
import pytest

from rtm_client.core.allan import allan_deviation
from rtm_client.core.models import ScanPoint
from rtm_client.core.protocol import (
    FrameProtocolError,
    command_set_k_cal,
    crc16_ccitt,
    parse_frame,
)
from rtm_client.core.spatial import (
    idw_interpolate,
    neyman_pearson_detect,
    neyman_pearson_threshold,
)


def _frame(payload: str) -> str:
    return f"{payload}*{crc16_ccitt(payload.encode('ascii')):04X}\r\n"


def test_crc_matches_ccitt_false_check_value():
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_parse_firmware_telemetry_and_correction_frames():
    telemetry = parse_frame(_frame("$RTM,17,1200,1,1,100.0,99.0,2.0,27.5,25.0,1.02,0.8,0.1"))
    assert telemetry.frame_counter == 17
    assert telemetry.is_ready is True
    assert telemetry.t_a_celsius == 27.5

    correction = parse_frame(_frame("$RTM_COR,1100,1.5,26.2,1.01"))
    assert correction.timestamp_ms == 1100
    assert correction.k_interp == 1.01


def test_parser_rejects_bad_crc_and_command_validation_matches_firmware():
    with pytest.raises(FrameProtocolError, match="CRC mismatch"):
        parse_frame("$RTM,17,1200,1,1,100,99,2,27.5,25,1.02,.8,.1*0000")
    assert command_set_k_cal(2.33) == "CMD:KCAL=2.33\n"
    with pytest.raises(ValueError):
        command_set_k_cal(0.01)


def test_idw_exact_point_and_neyman_pearson_threshold():
    points = [ScanPoint(0, 0, 20), ScanPoint(10, 0, 30)]
    assert idw_interpolate(points, 0, 0) == 20
    assert 20 < idw_interpolate(points, 5, 0) < 30
    threshold = neyman_pearson_threshold(20, 1, 0.01)
    assert threshold > 22
    assert neyman_pearson_detect(threshold + 0.01, 20, 1, 0.01)
    assert not neyman_pearson_detect(20, 20, 1, 0.01)


def test_allan_calculation_uses_float64_and_returns_confidence_bounds():
    points = allan_deviation([1e-6 * (index % 7) for index in range(64)])
    assert points
    assert points[0].tau_seconds == pytest.approx(0.1)
    assert points[0].confidence_low <= points[0].deviation <= points[0].confidence_high
```

