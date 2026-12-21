# RTM PC Client - Combined Project Source

Combined snapshot of the project source, configuration, tests, and documentation.

<!-- File: .gitignore | Location: .gitignore -->

``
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

<!-- File: default_profile.json | Location: config/default_profile.json -->

``json
{
  "k_cal": 11.707272727272725,
  "gamma_squared": 0.03,
  "T_rev_celsius": 25.1,
  "grid": {
    "x_min_mm": 0.0,
    "x_max_mm": 100.0,
    "y_min_mm": 0.0,
    "y_max_mm": 100.0,
    "step_mm": 5.0
  },
  "serial": {
    "port": "COM3",
    "baudrate": 460800
  }
}
```

<!-- File: pyproject.toml | Location: pyproject.toml -->

``toml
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

``
# RTM PC Client

Desktop client for monitoring and analyzing telemetry from the RTM STM32
radiometer.

## Requirements

- Python 3.11 or newer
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

The application starts disconnected. Choose **Mock simulator** for local
testing or **Serial port**, enter the port name (for example, `COM3`), and
select **Connect** to use the STM32 device. Firmware serial commands and
telemetry frames use the CRC-16-CCITT protocol documented by the firmware
project.

## Features

- Live operational and retrospectively corrected temperature plots.
- Optional follow-live plotting with manual pan/zoom pause and resume.
- Phantom-grid point capture, temperature interpolation, and anomaly detection.
- Float64 Allan-deviation calculation and MCU/PC result comparison.
- Session export to CSV or JSON and optional Azure Blob upload.
- Mock or serial transport selection with stale transport callbacks removed
  when switching or disconnecting.
- `Reset Study` starts a fresh PC session and sends `CMD:RESET` to the active
  mock or serial transport. Calibration profile values are preserved.

## Transport behavior

The mock transport implements the same START, STOP, RESET, calibration, KCAL,
and DTDOP commands as the serial transport. Switching transports first resets
the active device or mock, resets the PC study session, and then connects the
selected transport.

## Tests

```powershell
python -m pytest
```

## Configuration and exports

The starter profile is in `config/default_profile.json`. Session data can be
exported to CSV or JSON with the storage helpers. Azure uploads require an
Azure Blob Storage connection string supplied by the calling application;
credentials should not be committed to this repository.
```

<!-- File: requirements.txt | Location: requirements.txt -->

``text
azure-storage-blob>=12.19
numpy>=1.26
PyQt6>=6.6
pyqtgraph>=0.13
pyserial>=3.5
scipy>=1.11
pytest>=8.0
```

<!-- File: dependency_links.txt | Location: src/rtm_client.egg-info/dependency_links.txt -->

``text

```

<!-- File: entry_points.txt | Location: src/rtm_client.egg-info/entry_points.txt -->

``text
[console_scripts]
rtm-client = rtm_client.main:main
```

<!-- File: requires.txt | Location: src/rtm_client.egg-info/requires.txt -->

``text
azure-storage-blob>=12.19
numpy>=1.26
PyQt6>=6.6
pyqtgraph>=0.13
pyserial>=3.5
scipy>=1.11

[dev]
pytest>=8.0
```

<!-- File: SOURCES.txt | Location: src/rtm_client.egg-info/SOURCES.txt -->

``text
README.md
pyproject.toml
src/rtm_client/__init__.py
src/rtm_client/main.py
src/rtm_client.egg-info/PKG-INFO
src/rtm_client.egg-info/SOURCES.txt
src/rtm_client.egg-info/dependency_links.txt
src/rtm_client.egg-info/entry_points.txt
src/rtm_client.egg-info/requires.txt
src/rtm_client.egg-info/top_level.txt
src/rtm_client/cloud/__init__.py
src/rtm_client/cloud/azure_uploader.py
src/rtm_client/core/__init__.py
src/rtm_client/core/allan.py
src/rtm_client/core/calibration.py
src/rtm_client/core/models.py
src/rtm_client/core/protocol.py
src/rtm_client/core/spatial.py
src/rtm_client/core/storage.py
src/rtm_client/transport/__init__.py
src/rtm_client/transport/mock_worker.py
src/rtm_client/transport/serial_worker.py
src/rtm_client/ui/__init__.py
src/rtm_client/ui/calibration_dialog.py
src/rtm_client/ui/live_plot_widget.py
src/rtm_client/ui/main_window.py
src/rtm_client/ui/thermogram_widget.py
tests/test_protocol_and_math.py
```

<!-- File: top_level.txt | Location: src/rtm_client.egg-info/top_level.txt -->

``text
rtm_client
```

<!-- File: __init__.py | Location: src/rtm_client/__init__.py -->

``python
"""Desktop client for the RTM STM32 radiometer."""

__version__ = "0.1.0"
```

<!-- File: __init__.py | Location: src/rtm_client/cloud/__init__.py -->

``python
"""Cloud session-export integrations."""
```

<!-- File: azure_uploader.py | Location: src/rtm_client/cloud/azure_uploader.py -->

``python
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

<!-- File: __init__.py | Location: src/rtm_client/core/__init__.py -->

``python
"""Data models, wire protocol, and radiometer analysis."""
```

<!-- File: allan.py | Location: src/rtm_client/core/allan.py -->

``python
"""Float64 overlapping Allan deviation with dynamic octaves and MCU verification."""

from __future__ import annotations

from dataclasses import dataclass
import math
from math import sqrt
from typing import Iterable, Sequence

import numpy as np
from scipy.stats import chi2


@dataclass(frozen=True, slots=True)
class AllanPoint:
    tau_seconds: float
    deviation: float
    confidence_low: float
    confidence_high: float
    degrees_of_freedom: float


@dataclass(frozen=True, slots=True)
class AllanOptimum:
    tau_opt_seconds: float
    sigma_t_opt: float
    is_ready: bool
    allowed_error_celsius: float


@dataclass(frozen=True, slots=True)
class AllanComparison:
    pc_tau_opt_seconds: float
    pc_sigma_t_opt: float
    mcu_tau_opt_seconds: float
    mcu_sigma_t_opt: float
    tau_ratio: float
    sigma_abs_diff: float


def allan_deviation(
    samples: Iterable[float],
    sample_period_seconds: float = 0.1,
    confidence: float = 0.95,
    min_blocks: int = 8,
    max_averaging_factor: int | None = None,
) -> list[AllanPoint]:
    """Compute overlapping Allan deviation on float64 samples across dynamic octaves.

    Uses octave factors m = 1, 2, 4, ... up to floor(N / min_blocks), matching
    the statistical reliability constraint (m_max <= N / 8..10) from Section 2.3.5.
    """
    values = np.asarray(list(samples), dtype=np.float64)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("At least three one-dimensional samples are required")
    if not np.isfinite(values).all():
        raise ValueError("Samples must be finite")
    if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
        raise ValueError("sample_period_seconds must be finite and positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    if min_blocks < 2:
        raise ValueError("min_blocks must be at least 2")
    if max_averaging_factor is not None and max_averaging_factor < 1:
        raise ValueError("max_averaging_factor must be at least 1")

    upper_m = max(1, values.size // min_blocks)
    if max_averaging_factor is not None:
        upper_m = min(upper_m, max_averaging_factor)

    cumulative = np.concatenate((np.zeros(1, dtype=np.float64), np.cumsum(values)))
    results: list[AllanPoint] = []
    tail = (1.0 - confidence) / 2.0

    averaging_factor = 1
    while averaging_factor <= upper_m and 2 * averaging_factor < values.size:
        first = (
            cumulative[averaging_factor:-averaging_factor]
            - cumulative[:-2 * averaging_factor]
        )
        second = (
            cumulative[2 * averaging_factor:]
            - cumulative[averaging_factor:-averaging_factor]
        )
        differences = (second - first) / averaging_factor
        variance = float(np.mean(np.square(differences, dtype=np.float64)) / 2.0)
        deviation = sqrt(max(variance, 0.0))

        dof = max(1.0, float(values.size // averaging_factor - 1))
        if variance <= 0.0:
            lower = 0.0
            upper = 0.0
        else:
            lower = sqrt(dof * variance / float(chi2.ppf(1.0 - tail, dof)))
            upper = sqrt(dof * variance / float(chi2.ppf(tail, dof)))

        results.append(
            AllanPoint(
                tau_seconds=averaging_factor * sample_period_seconds,
                deviation=deviation,
                confidence_low=float(lower),
                confidence_high=float(upper),
                degrees_of_freedom=dof,
            )
        )
        averaging_factor *= 2

    return results


def find_allan_optimum(
    points: Sequence[AllanPoint],
    allowed_error_celsius: float = 0.2,
) -> AllanOptimum:
    """Locate the global minimum of sigma_T(tau) and evaluate readiness."""
    if not points:
        raise ValueError("At least one AllanPoint is required")
    if not math.isfinite(allowed_error_celsius) or allowed_error_celsius <= 0:
        raise ValueError("allowed_error_celsius must be finite and positive")

    best = min(points, key=lambda item: item.deviation)
    return AllanOptimum(
        tau_opt_seconds=best.tau_seconds,
        sigma_t_opt=best.deviation,
        is_ready=best.deviation <= allowed_error_celsius,
        allowed_error_celsius=allowed_error_celsius,
    )


def compare_with_mcu(
    pc_optimum: AllanOptimum,
    mcu_tau_opt_seconds: float,
    mcu_sigma_t_opt: float,
) -> AllanComparison:
    """Compare float64 PC Allan estimate against values reported by STM32."""
    if not math.isfinite(mcu_tau_opt_seconds) or mcu_tau_opt_seconds <= 0:
        raise ValueError("mcu_tau_opt_seconds must be finite and positive")
    if not math.isfinite(mcu_sigma_t_opt) or mcu_sigma_t_opt < 0:
        raise ValueError("mcu_sigma_t_opt must be finite and non-negative")

    return AllanComparison(
        pc_tau_opt_seconds=pc_optimum.tau_opt_seconds,
        pc_sigma_t_opt=pc_optimum.sigma_t_opt,
        mcu_tau_opt_seconds=mcu_tau_opt_seconds,
        mcu_sigma_t_opt=mcu_sigma_t_opt,
        tau_ratio=pc_optimum.tau_opt_seconds / mcu_tau_opt_seconds,
        sigma_abs_diff=abs(pc_optimum.sigma_t_opt - mcu_sigma_t_opt),
    )
```

<!-- File: calibration.py | Location: src/rtm_client/core/calibration.py -->

``python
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

<!-- File: models.py | Location: src/rtm_client/core/models.py -->

``python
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

<!-- File: protocol.py | Location: src/rtm_client/core/protocol.py -->

``python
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


def encode_telemetry_frame(frame: TelemetryFrame) -> str:
    """Serialize a TelemetryFrame into a CRC-protected ASCII wire line."""
    payload = (
        f"$RTM,{frame.frame_counter},{frame.timestamp_ms},{frame.mode},"
        f"{int(frame.is_ready)},{frame.v_ant_mv:.4f},{frame.v_et_mv:.4f},"
        f"{frame.dv_cor_mv:.4f},{frame.t_a_celsius:.4f},{frame.t_et_celsius:.3f},"
        f"{frame.kappa_curr:.6f},{frame.tau_opt_sec:.3f},{frame.sigma_t_opt:.4f}"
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
```

<!-- File: spatial.py | Location: src/rtm_client/core/spatial.py -->

``python
"""IDW scan interpolation and spatial-cluster Neyman-Pearson anomaly detection."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from statistics import NormalDist
from typing import Iterable

import numpy as np

from .models import ScanPoint


@dataclass(frozen=True, slots=True)
class ClusterTestResult:
    cluster_size: int
    mean_temperature_celsius: float
    background_mean_celsius: float
    contrast_celsius: float
    sigma_eff_celsius: float
    snr_eff: float
    threshold_celsius: float
    detection_probability: float
    is_anomaly: bool


@dataclass(frozen=True, slots=True)
class AnomalyCluster:
    cluster_id: int
    points: tuple[ScanPoint, ...]
    centroid_x_mm: float
    centroid_y_mm: float
    peak_temperature_celsius: float
    test_result: ClusterTestResult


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
        [[idw_interpolate(data, float(x), float(y), power) for x in xs] for y in ys],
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


def neyman_pearson_cluster_test(
    cluster_mean: float,
    background_mean: float,
    sigma_t: float,
    cluster_size: int,
    false_alarm_probability: float = 0.01,
) -> ClusterTestResult:
    """Evaluate the spatial-cluster Neyman-Pearson criterion (eq. 2.13-2.15).

    Reduces uncorrelated fluctuation noise as sigma_eff = sigma_t / sqrt(N),
    computes SNR_eff and true positive probability P_d = Q(z_th - SNR_eff).
    """
    if not all(math.isfinite(v) for v in (cluster_mean, background_mean, sigma_t)):
        raise ValueError("Temperature and noise inputs must be finite")
    if sigma_t <= 0:
        raise ValueError("sigma_t must be positive")
    if cluster_size < 1:
        raise ValueError("cluster_size must be at least 1")
    if not 0 < false_alarm_probability < 1:
        raise ValueError("false_alarm_probability must be between zero and one")

    normal = NormalDist()
    z_th = normal.inv_cdf(1.0 - false_alarm_probability)
    sigma_eff = sigma_t / math.sqrt(cluster_size)
    contrast = cluster_mean - background_mean
    snr_eff = contrast / sigma_eff
    threshold_celsius = background_mean + z_th * sigma_eff
    # Q(x) = 1 - Phi(x) = Phi(-x) -> Q(z_th - snr_eff) = Phi(snr_eff - z_th)
    detection_probability = normal.cdf(snr_eff - z_th)

    return ClusterTestResult(
        cluster_size=cluster_size,
        mean_temperature_celsius=cluster_mean,
        background_mean_celsius=background_mean,
        contrast_celsius=contrast,
        sigma_eff_celsius=sigma_eff,
        snr_eff=snr_eff,
        threshold_celsius=threshold_celsius,
        detection_probability=detection_probability,
        is_anomaly=cluster_mean > threshold_celsius,
    )


def detect_anomaly_clusters(
    points: Iterable[ScanPoint],
    sigma_t: float,
    background_mean: float | None = None,
    neighbor_radius_mm: float = 15.0,
    false_alarm_probability: float = 0.01,
    candidate_z_score: float = 1.0,
    min_cluster_size: int = 1,
) -> list[AnomalyCluster]:
    """Group spatially adjacent elevated scan points and test each cluster.

    Parameters
    ----------
    points : Iterable[ScanPoint]
        Measured scan points (e.g., on a 10 mm grid).
    sigma_t : float
        Current Allan fluctuation sensitivity sigma_T(tau_opt) in Celsius.
    background_mean : float | None
        Reference background temperature. Defaults to the median of all points.
    neighbor_radius_mm : float
        Maximum distance between adjacent points in one cluster (15 mm covers
        8-connectivity on a 10 mm scan grid).
    false_alarm_probability : float
        Target false-alarm rate P_fa (default 1e-2).
    candidate_z_score : float
        Per-point pre-selection threshold in units of sigma_t above background.
    min_cluster_size : int
        Minimum number of points required to report an anomaly cluster.
    """
    data = list(points)
    if not data:
        return []
    if not math.isfinite(sigma_t) or sigma_t <= 0:
        raise ValueError("sigma_t must be finite and positive")
    if not math.isfinite(neighbor_radius_mm) or neighbor_radius_mm <= 0:
        raise ValueError("neighbor_radius_mm must be finite and positive")
    if not math.isfinite(candidate_z_score) or candidate_z_score < 0:
        raise ValueError("candidate_z_score must be finite and non-negative")
    if min_cluster_size < 1:
        raise ValueError("min_cluster_size must be at least 1")

    temps = np.asarray([p.temperature_celsius for p in data], dtype=np.float64)
    if not np.isfinite(temps).all():
        raise ValueError("Scan point temperatures must be finite")

    coords = np.asarray([(p.x_mm, p.y_mm) for p in data], dtype=np.float64)
    if not np.isfinite(coords).all():
        raise ValueError("Scan point coordinates must be finite")

    bg_mean = float(np.median(temps)) if background_mean is None else float(background_mean)
    if not math.isfinite(bg_mean):
        raise ValueError("background_mean must be finite")

    candidate_threshold = bg_mean + candidate_z_score * sigma_t
    candidates = [p for p in data if p.temperature_celsius >= candidate_threshold]
    if not candidates:
        return []

    visited = [False] * len(candidates)
    anomalies: list[AnomalyCluster] = []
    cluster_id = 0

    for start_idx in range(len(candidates)):
        if visited[start_idx]:
            continue
        queue: deque[int] = deque([start_idx])
        visited[start_idx] = True
        members: list[ScanPoint] = []

        while queue:
            idx = queue.popleft()
            current = candidates[idx]
            members.append(current)
            for other_idx, other in enumerate(candidates):
                if visited[other_idx]:
                    continue
                if math.hypot(current.x_mm - other.x_mm, current.y_mm - other.y_mm) <= neighbor_radius_mm:
                    visited[other_idx] = True
                    queue.append(other_idx)

        if len(members) < min_cluster_size:
            continue

        member_temps = [p.temperature_celsius for p in members]
        mean_temp = float(np.mean(member_temps, dtype=np.float64))
        result = neyman_pearson_cluster_test(
            cluster_mean=mean_temp,
            background_mean=bg_mean,
            sigma_t=sigma_t,
            cluster_size=len(members),
            false_alarm_probability=false_alarm_probability,
        )
        if result.is_anomaly:
            cluster_id += 1
            anomalies.append(
                AnomalyCluster(
                    cluster_id=cluster_id,
                    points=tuple(members),
                    centroid_x_mm=float(np.mean([p.x_mm for p in members], dtype=np.float64)),
                    centroid_y_mm=float(np.mean([p.y_mm for p in members], dtype=np.float64)),
                    peak_temperature_celsius=max(member_temps),
                    test_result=result,
                )
            )

    anomalies.sort(key=lambda item: item.test_result.snr_eff, reverse=True)
    return anomalies
```

<!-- File: storage.py | Location: src/rtm_client/core/storage.py -->

``python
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

<!-- File: main.py | Location: src/rtm_client/main.py -->

``python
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

<!-- File: __init__.py | Location: src/rtm_client/transport/__init__.py -->

``python
"""Serial and simulated telemetry transports."""
```

<!-- File: mock_worker.py | Location: src/rtm_client/transport/mock_worker.py -->

``python
"""STM32 telemetry simulator with OU switch drift, CMD handling, and CRC-16 roundtrip."""

from __future__ import annotations

from collections import deque
import math
from queue import Empty, Queue
import random
import time

from PyQt6.QtCore import QThread, pyqtSignal

from rtm_client.core.models import CorrectionFrame, TelemetryFrame
from rtm_client.core.protocol import (
    FrameProtocolError,
    LinkDiagnostics,
    encode_correction_frame,
    encode_telemetry_frame,
    parse_frame,
)


class MockWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)
    status_message = pyqtSignal(str)
    connection_changed = pyqtSignal(bool)
    diagnostics_updated = pyqtSignal(dict)

    def __init__(
        self,
        sample_period_seconds: float = 0.1,
        seed: int | None = None,
        target_temp_celsius: float = 36.6,
        t_et_celsius: float = 25.0,
        k_cal: float = 2.33,
        allowed_error_celsius: float = 0.2,
    ) -> None:
        super().__init__()
        if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
            raise ValueError("sample_period_seconds must be finite and positive")
        self.sample_period_seconds = sample_period_seconds
        self._random = random.Random(seed)
        self._commands: Queue[str] = Queue()
        self.diagnostics = LinkDiagnostics()

        self.target_temp_celsius = target_temp_celsius
        self.t_et_celsius = t_et_celsius
        self.k_cal = k_cal
        self.allowed_error_celsius = allowed_error_celsius
        self._measuring = True
        self._frame_counter = 0

        # Ornstein-Uhlenbeck drift model for switch asymmetry kappa(t)
        self._kappa_nom = 1.047
        self._kappa_true = self._kappa_nom
        self._kappa_prev = self._kappa_nom
        self._kappa_curr = self._kappa_nom
        self._tau_corr_s = 110.0
        self._sigma_ou = 0.004

        # Decimated 10 Hz ring buffer (up to 30 s = 300 frames) for piecewise-linear interpolation
        self._history: deque[tuple[int, float, float, float]] = deque(maxlen=300)

    def send_command(self, command: str) -> None:
        """Queue a firmware command identical to the SerialWorker interface."""
        if not command.endswith("\n"):
            raise ValueError("Commands must end with a newline")
        self._commands.put(command)

    def set_simulated_temperature(self, temp_celsius: float) -> None:
        """Adjust simulated target temperature (e.g., over phantom hotspot)."""
        if not math.isfinite(temp_celsius):
            raise ValueError("temp_celsius must be finite")
        self.target_temp_celsius = temp_celsius

    def _emit_wire_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        raw = (
            encode_telemetry_frame(frame)
            if isinstance(frame, TelemetryFrame)
            else encode_correction_frame(frame)
        )
        try:
            parsed = parse_frame(raw)
        except FrameProtocolError as exc:
            self.diagnostics.register_error()
            self.diagnostics_updated.emit(self.diagnostics.snapshot())
            self.error_occurred.emit(str(exc))
            return

        self.diagnostics.register_frame(parsed)
        self.diagnostics_updated.emit(self.diagnostics.snapshot())
        self.frame_received.emit(parsed)

    def step_sample(self, timestamp_ms: int, elapsed_seconds: float) -> TelemetryFrame:
        """Generate one live 10 Hz sample (usable both in run() and unit tests)."""
        dt = self.sample_period_seconds
        decay = math.exp(-dt / self._tau_corr_s)
        ou_step = self._sigma_ou * math.sqrt(max(0.0, 1.0 - decay**2)) * self._random.gauss(0.0, 1.0)
        self._kappa_true = (
            self._kappa_nom + (self._kappa_true - self._kappa_nom) * decay + ou_step
        )

        # Linearized signal model matching equations (2.18)-(2.24)
        p_et = self.t_et_celsius + 273.15
        p_ant = self.target_temp_celsius + 273.15
        white_noise_k = self._random.gauss(0.0, 0.085)

        v_et_linear = p_et * self.k_cal
        v_ant_linear = (self._kappa_true * p_ant + white_noise_k) * self.k_cal

        dv_cor = v_ant_linear / self._kappa_curr - v_et_linear
        t_a = self.t_et_celsius + dv_cor / self.k_cal

        # Approximate ADL5902 detector voltage for display (mV)
        v_et_mv = 1500.0
        v_ant_mv = v_et_mv + dv_cor * 0.25

        warmed_up = elapsed_seconds >= 2.0
        sigma_t = 0.095 if warmed_up else 0.26
        tau_opt = 0.64 if warmed_up else 0.16
        is_ready = self._measuring and (sigma_t <= self.allowed_error_celsius)

        self._frame_counter += 1
        if self._measuring:
            self._history.append((timestamp_ms, v_ant_linear, v_et_linear, self.t_et_celsius))

        return TelemetryFrame(
            frame_counter=self._frame_counter,
            timestamp_ms=timestamp_ms,
            mode=1 if self._measuring else 0,
            is_ready=is_ready,
            v_ant_mv=v_ant_mv,
            v_et_mv=v_et_mv,
            dv_cor_mv=dv_cor,
            t_a_celsius=t_a,
            t_et_celsius=self.t_et_celsius,
            kappa_curr=self._kappa_curr,
            tau_opt_sec=tau_opt,
            sigma_t_opt=sigma_t,
        )

    def handle_command(self, command: str) -> list[CorrectionFrame]:
        """Process one ASCII command and return any generated CorrectionFrames."""
        cmd = command.strip()
        if cmd == "CMD:START":
            self._measuring = True
            self.status_message.emit("[Mock] Measurement started")
            return []
        if cmd == "CMD:STOP":
            self._measuring = False
            self.status_message.emit("[Mock] Measurement stopped")
            return []
        if cmd == "CMD:RESET":
            self._history.clear()
            self._frame_counter = 0
            self.diagnostics.reset()
            self.diagnostics_updated.emit(self.diagnostics.snapshot())
            self.status_message.emit("[Mock] Study reset")
            return []
        if cmd == "CMD:CAL_ASYM":
            return self._calibrate_asymmetry()
        if cmd.startswith("CMD:KCAL="):
            try:
                value = float(cmd.split("=", 1)[1])
                if not math.isfinite(value) or not (0.01 < value < 1.0e6):
                    raise ValueError("Out of range")
                self.k_cal = value
                self.status_message.emit(f"[Mock] Updated k_cal = {self.k_cal:.6g}")
            except ValueError as exc:
                self.error_occurred.emit(f"[Mock] Invalid KCAL command: {exc}")
            return []
        if cmd.startswith("CMD:DTDOP="):
            try:
                value = float(cmd.split("=", 1)[1])
                if not math.isfinite(value) or not (0.01 < value <= 5.0):
                    raise ValueError("Out of range")
                self.allowed_error_celsius = value
                self.status_message.emit(
                    f"[Mock] Updated allowed error = {self.allowed_error_celsius:.3f} °C"
                )
            except ValueError as exc:
                self.error_occurred.emit(f"[Mock] Invalid DTDOP command: {exc}")
            return []

        self.error_occurred.emit(f"[Mock] Unknown command: {cmd}")
        return []

    def _calibrate_asymmetry(self) -> list[CorrectionFrame]:
        self._kappa_prev = self._kappa_curr
        self._kappa_curr = self._kappa_true + self._random.gauss(0.0, 0.0002)

        if not self._history:
            self.status_message.emit(
                f"[Mock] Asymmetry calibrated: kappa = {self._kappa_curr:.6f}"
            )
            return []

        items = list(self._history)
        self._history.clear()
        t_start = items[0][0]
        t_end = items[-1][0]
        span = max(t_end - t_start, 1)

        corrections: list[CorrectionFrame] = []
        for ts_ms, v_ant_lin, v_et_lin, t_et in items:
            alpha = (ts_ms - t_start) / span
            k_interp = self._kappa_prev + (self._kappa_curr - self._kappa_prev) * alpha
            dv_interp = v_ant_lin / k_interp - v_et_lin
            t_a_interp = t_et + dv_interp / self.k_cal
            corrections.append(
                CorrectionFrame(
                    timestamp_ms=ts_ms,
                    dv_interp=dv_interp,
                    t_a_interp_celsius=t_a_interp,
                    k_interp=k_interp,
                )
            )

        self.status_message.emit(
            f"[Mock] Asymmetry calibrated: kappa = {self._kappa_curr:.6f}, "
            f"flushed {len(corrections)} RTM_COR frames"
        )
        return corrections

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            for cor_frame in self.handle_command(command):
                self._emit_wire_frame(cor_frame)

    def run(self) -> None:
        self.connection_changed.emit(True)
        self.status_message.emit("Connected to Mock STM32 simulator (10 Hz)")
        start = time.monotonic()

        while not self.isInterruptionRequested():
            self._drain_commands()
            elapsed = time.monotonic() - start
            timestamp_ms = int(elapsed * 1000)
            frame = self.step_sample(timestamp_ms=timestamp_ms, elapsed_seconds=elapsed)
            self._emit_wire_frame(frame)
            self.msleep(max(1, round(self.sample_period_seconds * 1000)))

        self.connection_changed.emit(False)
        self.status_message.emit("Mock STM32 simulator stopped")

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)

    def reset_diagnostics(self) -> None:
        """Clear mock diagnostics, history buffer, and frame counter."""
        self.diagnostics.reset()
        self._history.clear()
        self._frame_counter = 0
        self.diagnostics_updated.emit(self.diagnostics.snapshot())
```

<!-- File: serial_worker.py | Location: src/rtm_client/transport/serial_worker.py -->

``python
"""Background serial reader for CRC-protected STM32 telemetry."""

from __future__ import annotations

from queue import Empty, Queue

from PyQt6.QtCore import QThread, pyqtSignal
import serial
from serial.tools import list_ports

from rtm_client.core.models import CorrectionFrame, TelemetryFrame
from rtm_client.core.protocol import FrameProtocolError, LinkDiagnostics, parse_frame


def available_serial_ports() -> list[str]:
    """Return available system COM/TTY port names."""
    return [port.device for port in list_ports.comports()]


class SerialWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)
    status_message = pyqtSignal(str)
    connection_changed = pyqtSignal(bool)
    diagnostics_updated = pyqtSignal(dict)

    def __init__(self, port: str, baudrate: int = 460800, timeout_s: float = 0.1) -> None:
        super().__init__()
        self.port = port
        self.baudrate = baudrate
        self.timeout_s = timeout_s
        self._commands: Queue[str] = Queue()
        self.diagnostics = LinkDiagnostics()

    def send_command(self, command: str) -> None:
        """Queue a newline-terminated ASCII command for the serial thread."""
        if not command.endswith("\n"):
            raise ValueError("Commands must end with a newline")
        self._commands.put(command)

    def _flush_commands(self, connection: serial.Serial) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            connection.write(command.encode("ascii"))
            connection.flush()

    def run(self) -> None:
        try:
            with serial.Serial(
                self.port, self.baudrate, timeout=self.timeout_s
            ) as connection:
                self.connection_changed.emit(True)
                self.status_message.emit(
                    f"Connected to {self.port} @ {self.baudrate} baud"
                )
                while not self.isInterruptionRequested():
                    self._flush_commands(connection)
                    raw_line = connection.readline()
                    if not raw_line:
                        continue

                    text = raw_line.decode("ascii", errors="replace").strip()
                    if not text:
                        continue

                    if not text.startswith("$"):
                        self.status_message.emit(f"[MCU] {text}")
                        continue

                    try:
                        frame = parse_frame(raw_line)
                    except FrameProtocolError as exc:
                        self.diagnostics.register_error()
                        self.diagnostics_updated.emit(self.diagnostics.snapshot())
                        self.error_occurred.emit(str(exc))
                    else:
                        if isinstance(frame, (TelemetryFrame, CorrectionFrame)):
                            gap = self.diagnostics.register_frame(frame)
                            if gap > 0:
                                self.status_message.emit(
                                    f"Warning: {gap} telemetry frame(s) dropped"
                                )
                            self.diagnostics_updated.emit(self.diagnostics.snapshot())
                            self.frame_received.emit(frame)
        except (serial.SerialException, OSError, UnicodeEncodeError) as exc:
            self.error_occurred.emit(f"Serial transport failed: {exc}")
        finally:
            self.connection_changed.emit(False)
            self.status_message.emit(f"Disconnected from {self.port}")

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)

    def reset_diagnostics(self) -> None:
        """Clear serial link diagnostics without reopening the COM port."""
        self.diagnostics.reset()
        self.diagnostics_updated.emit(self.diagnostics.snapshot())
```

<!-- File: __init__.py | Location: src/rtm_client/ui/__init__.py -->

``python
"""PyQt6 application widgets."""
```

<!-- File: calibration_dialog.py | Location: src/rtm_client/ui/calibration_dialog.py -->

``python
"""Dialog for two-point detector calibration (k_cal) and readiness threshold (dT_dop)."""

from __future__ import annotations

from typing import Callable

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rtm_client.core.calibration import calibrate_k_cal


class CalibrationDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        current_k_cal: float = 2.33,
        current_allowed_error: float = 0.2,
        live_dv_provider: Callable[[], float | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Two-Point Calibration & Readiness Threshold")
        self.resize(420, 260)
        self._live_dv_provider = live_dv_provider
        self._computed_k_cal: float | None = None

        self.temperature_low = QDoubleSpinBox()
        self.temperature_low.setRange(-273.15, 200.0)
        self.temperature_low.setDecimals(2)
        self.temperature_low.setValue(25.0)

        self.voltage_low = QDoubleSpinBox()
        self.voltage_low.setRange(-1_000_000.0, 1_000_000.0)
        self.voltage_low.setDecimals(4)
        self.voltage_low.setValue(0.0)

        self.temperature_high = QDoubleSpinBox()
        self.temperature_high.setRange(-273.15, 200.0)
        self.temperature_high.setDecimals(2)
        self.temperature_high.setValue(42.0)

        self.voltage_high = QDoubleSpinBox()
        self.voltage_high.setRange(-1_000_000.0, 1_000_000.0)
        self.voltage_high.setDecimals(4)
        self.voltage_high.setValue(round(current_k_cal * 17.0, 4))

        self.allowed_error = QDoubleSpinBox()
        self.allowed_error.setRange(0.02, 5.0)
        self.allowed_error.setSingleStep(0.05)
        self.allowed_error.setDecimals(2)
        self.allowed_error.setValue(current_allowed_error)

        low_row = QHBoxLayout()
        low_row.addWidget(self.voltage_low, stretch=1)
        self.capture_low_btn = QPushButton("Capture live ΔV")
        self.capture_low_btn.setEnabled(live_dv_provider is not None)
        self.capture_low_btn.clicked.connect(lambda: self._capture_live(self.voltage_low))
        low_row.addWidget(self.capture_low_btn)

        high_row = QHBoxLayout()
        high_row.addWidget(self.voltage_high, stretch=1)
        self.capture_high_btn = QPushButton("Capture live ΔV")
        self.capture_high_btn.setEnabled(live_dv_provider is not None)
        self.capture_high_btn.clicked.connect(lambda: self._capture_live(self.voltage_high))
        high_row.addWidget(self.capture_high_btn)

        form = QFormLayout()
        form.addRow("Cold reference T_cold (°C):", self.temperature_low)
        form.addRow("Cold signal ΔV_cold:", low_row)
        form.addRow("Hot reference T_hot (°C):", self.temperature_high)
        form.addRow("Hot signal ΔV_hot:", high_row)
        form.addRow("Allowed error ΔT_dop (°C):", self.allowed_error)

        self.result_label = QLabel()
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.result_label)
        layout.addWidget(self.buttons)

        for field in (
            self.voltage_low,
            self.voltage_high,
            self.temperature_low,
            self.temperature_high,
        ):
            field.valueChanged.connect(self._update_result)

        self._update_result()

    def _capture_live(self, target: QDoubleSpinBox) -> None:
        if self._live_dv_provider is None:
            return
        value = self._live_dv_provider()
        if value is None:
            self.result_label.setText("No live telemetry frames received yet.")
            return
        target.setValue(value)

    def _update_result(self) -> None:
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        try:
            value = calibrate_k_cal(
                self.voltage_low.value(),
                self.temperature_low.value(),
                self.voltage_high.value(),
                self.temperature_high.value(),
            )
        except ValueError as exc:
            self._computed_k_cal = None
            self.result_label.setText(f"Invalid calibration: {exc}")
            if ok_button is not None:
                ok_button.setEnabled(False)
        else:
            self._computed_k_cal = value
            self.result_label.setText(f"Calculated k_cal = {value:.6g} (ready to send)")
            if ok_button is not None:
                ok_button.setEnabled(True)

    @property
    def k_cal(self) -> float:
        return calibrate_k_cal(
            self.voltage_low.value(),
            self.temperature_low.value(),
            self.voltage_high.value(),
            self.temperature_high.value(),
        )

    @property
    def allowed_error_celsius(self) -> float:
        return float(self.allowed_error.value())
```

<!-- File: live_plot_widget.py | Location: src/rtm_client/ui/live_plot_widget.py -->

``python
"""Live plot of operational ($RTM) and retrospectively corrected ($RTM_COR) temperatures."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from rtm_client.core.calibration import correct_reflection
from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class LivePlotWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, capacity: int = 600) -> None:
        super().__init__(parent)
        self._raw: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._corrected: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._origin_ms: int | None = None
        self._follow_live = True

        # Reflection-correction parameters for T_A -> T_B (eq. 2.6)
        self._apply_reflection = False
        self._gamma_squared = 0.0
        self._t_rev_celsius = 25.0

        self.plot = pg.PlotWidget(title="Live temperature (T_A)")
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("bottom", "Time", units="s")
        self.plot.setLabel("left", "Temperature", units="°C")
        self.plot.addLegend()
        self.plot.getViewBox().sigRangeChangedManually.connect(
            self._on_manual_range_change
        )

        self._raw_curve = self.plot.plot(
            name="Operational ($RTM)", pen=pg.mkPen("#4da3ff", width=2)
        )
        self._corrected_curve = self.plot.plot(
            name="Interpolated ($RTM_COR)", pen=pg.mkPen("#ff9f43", width=2.5)
        )

        # Follow-live toggle button above the plot
        self.follow_btn = QPushButton("Follow Live: ON")
        self.follow_btn.setCheckable(True)
        self.follow_btn.setChecked(True)
        self.follow_btn.clicked.connect(self.set_follow_live)
        self._update_follow_button_style()

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.addStretch(1)
        controls.addWidget(self.follow_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(controls)
        layout.addWidget(self.plot)

        self.plot.getViewBox().enableAutoRange(x=True, y=True)

    def _on_manual_range_change(self, *_args) -> None:
        """Pause auto-follow when the user pans or zooms the plot with the mouse."""
        if self._follow_live:
            self._follow_live = False
            self.follow_btn.blockSignals(True)
            self.follow_btn.setChecked(False)
            self.follow_btn.blockSignals(False)
            self._update_follow_button_style()

    def set_follow_live(self, enabled: bool) -> None:
        """Enable or disable automatic tracking of incoming live data."""
        self._follow_live = bool(enabled)
        self.follow_btn.blockSignals(True)
        self.follow_btn.setChecked(self._follow_live)
        self.follow_btn.blockSignals(False)
        self._update_follow_button_style()

        if self._follow_live:
            self.plot.getViewBox().enableAutoRange(x=True, y=True)

    def _update_follow_button_style(self) -> None:
        if self._follow_live:
            self.follow_btn.setText("Follow Live: ON")
            self.follow_btn.setStyleSheet(
                "background-color: #1e8449; color: white; font-weight: bold; "
                "padding: 2px 10px; border-radius: 4px;"
            )
        else:
            self.follow_btn.setText("Resume Follow")
            self.follow_btn.setStyleSheet(
                "background-color: #b9770e; color: white; font-weight: bold; "
                "padding: 2px 10px; border-radius: 4px;"
            )

    def set_reflection_params(
        self,
        gamma_squared: float,
        t_rev_celsius: float,
        enabled: bool = True,
    ) -> None:
        """Toggle T_A -> T_B reflection correction on both plotted curves."""
        self._gamma_squared = gamma_squared
        self._t_rev_celsius = t_rev_celsius
        self._apply_reflection = enabled
        mode_label = "T_B (reflection-corrected)" if enabled else "T_A (antenna)"
        self.plot.setTitle(f"Live temperature ({mode_label})")
        self._update_curves()

    def add_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        if isinstance(frame, TelemetryFrame):
            if self._origin_ms is None or frame.timestamp_ms < self._origin_ms:
                self._origin_ms = frame.timestamp_ms
            self._raw.append((frame.timestamp_ms, frame.t_a_celsius))
        else:
            # Ignore stale retrospective $RTM_COR frames from before the last reset
            if self._origin_ms is None or frame.timestamp_ms < self._origin_ms:
                return
            self._corrected.append((frame.timestamp_ms, frame.t_a_interp_celsius))

        self._update_curves()

    def _transform_temp(self, temp_c: float) -> float:
        if not self._apply_reflection or self._gamma_squared == 0.0:
            return temp_c
        return correct_reflection(temp_c, self._gamma_squared, self._t_rev_celsius)

    def _update_curves(self) -> None:
        if self._origin_ms is None:
            return

        origin = self._origin_ms
        if self._raw:
            self._raw_curve.setData(
                [(ts - origin) / 1000.0 for ts, _ in self._raw],
                [self._transform_temp(val) for _, val in self._raw],
            )
        else:
            self._raw_curve.clear()

        if self._corrected:
            self._corrected_curve.setData(
                [(ts - origin) / 1000.0 for ts, _ in self._corrected],
                [self._transform_temp(val) for _, val in self._corrected],
            )
        else:
            self._corrected_curve.clear()

        if self._follow_live:
            self.plot.getViewBox().enableAutoRange(x=True, y=True)

    def clear(self) -> None:
        """Reset both curves, shared time origin, and re-enable live tracking."""
        self._raw.clear()
        self._corrected.clear()
        self._origin_ms = None
        self._raw_curve.clear()
        self._corrected_curve.clear()
        self.set_follow_live(True)
```

<!-- File: main_window.py | Location: src/rtm_client/ui/main_window.py -->

``python
"""Main window for live RTM monitoring, 2D phantom scanning, Allan verification, and export."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
import json
import os
from pathlib import Path
from typing import Any

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from rtm_client.cloud.azure_uploader import upload_session
from rtm_client.core.allan import allan_deviation, compare_with_mcu, find_allan_optimum
from rtm_client.core.calibration import correct_reflection
from rtm_client.core.models import (
    CorrectionFrame,
    ScanPoint,
    SessionData,
    TelemetryFrame,
)
from rtm_client.core.protocol import (
    command_calibrate_asymmetry,
    command_reset,
    command_set_allowed_error,
    command_set_k_cal,
    command_start,
    command_stop,
)
from rtm_client.core.spatial import detect_anomaly_clusters
from rtm_client.core.storage import SessionLogger, export_session_csv, export_session_json
from rtm_client.transport.mock_worker import MockWorker
from rtm_client.transport.serial_worker import SerialWorker, available_serial_ports
from rtm_client.ui.calibration_dialog import CalibrationDialog
from rtm_client.ui.live_plot_widget import LivePlotWidget
from rtm_client.ui.thermogram_widget import ThermogramWidget


def _default_profile_path() -> Path:
    cwd_path = Path.cwd() / "config" / "default_profile.json"
    if cwd_path.exists():
        return cwd_path
    return Path(__file__).resolve().parents[3] / "config" / "default_profile.json"


class _AzureUploadWorker(QThread):
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(
        self,
        session: SessionData,
        connection_string: str,
        container_name: str,
        blob_name: str,
    ) -> None:
        super().__init__()
        self._session = session
        self._connection_string = connection_string
        self._container_name = container_name
        self._blob_name = blob_name

    def run(self) -> None:
        try:
            asyncio.run(
                upload_session(
                    self._session,
                    self._connection_string,
                    self._container_name,
                    self._blob_name,
                )
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
        else:
            self.finished_ok.emit(f"{self._container_name}/{self._blob_name}")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("RTM Radiometer Client")
        self.resize(1280, 820)

        self._profile_path = _default_profile_path()
        self._profile = self._load_profile()

        self.transport: MockWorker | SerialWorker | None = None
        self._upload_worker: _AzureUploadWorker | None = None
        self._latest_frame: TelemetryFrame | None = None
        self._recent_frames: deque[TelemetryFrame] = deque(maxlen=20)
        self._allowed_error_c = 0.20

        session_id = datetime.now().strftime("rtm_%Y%m%d_%H%M%S")
        self.session = SessionData(
            session_id=session_id,
            metadata={"profile": self._profile},
        )
        self.logger = SessionLogger(self.session)

        self._build_ui()
        self._apply_profile_to_ui()
        self._refresh_serial_ports()

    # ------------------------------------------------------------------ UI setup

    def _build_ui(self) -> None:
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Disconnected")

        # --- Row 1: Transport & commands toolbar ---
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["Mock simulator", "Serial port"])
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)

        self.port_combo = QComboBox()
        self.port_combo.setEditable(True)
        self.port_combo.setMinimumWidth(110)

        self.refresh_ports_btn = QPushButton("Refresh")
        self.refresh_ports_btn.clicked.connect(self._refresh_serial_ports)

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self._connect_selected_transport)
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.clicked.connect(self._stop_transport)

        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(lambda: self._send(command_start()))
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(lambda: self._send(command_stop()))

        self.reset_study_btn = QPushButton("Reset Study")
        self.reset_study_btn.clicked.connect(lambda: self.reset_study(restart=True))

        self.cal_asym_btn = QPushButton("Calibrate κ")
        self.cal_asym_btn.clicked.connect(lambda: self._send(command_calibrate_asymmetry()))
        self.cal_two_pt_btn = QPushButton("Two-Point Cal...")
        self.cal_two_pt_btn.clicked.connect(self._open_calibration_dialog)

        self.export_csv_btn = QPushButton("Export CSV")
        self.export_csv_btn.clicked.connect(self._export_csv)
        self.export_json_btn = QPushButton("Export JSON")
        self.export_json_btn.clicked.connect(self._export_json)
        self.azure_btn = QPushButton("Upload Azure")
        self.azure_btn.clicked.connect(self._upload_to_azure)

        toolbar = QHBoxLayout()
        for widget in (
            self.mode_combo,
            self.port_combo,
            self.refresh_ports_btn,
            self.connect_btn,
            self.disconnect_btn,
            self.start_btn,
            self.stop_btn,
            self.cal_asym_btn,
            self.cal_two_pt_btn,
            self.export_csv_btn,
            self.export_json_btn,
            self.azure_btn,
            self.reset_study_btn,
        ):
            toolbar.addWidget(widget)
        toolbar.addStretch(1)

        # --- Row 2: Live telemetry metrics & reflection correction ---
        self.ready_badge = QLabel("NOT READY")
        self.ready_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ready_badge.setMinimumWidth(95)
        self._set_ready_style(False)

        self.metrics_label = QLabel(
            "T_A: --.- °C | T_B: --.- °C | T_et: --.- °C | ΔV: -- | "
            "κ: -.---- | τ_opt: -.-- s | σ_T: -.--- °C"
        )
        self.diag_label = QLabel("Live: 0 | COR: 0 | Drop: 0 | CRC err: 0")

        self.refl_checkbox = QCheckBox("Apply |Γ|²")
        self.refl_checkbox.toggled.connect(self._on_reflection_changed)

        self.gamma_spin = QDoubleSpinBox()
        self.gamma_spin.setRange(0.0, 0.95)
        self.gamma_spin.setSingleStep(0.01)
        self.gamma_spin.setDecimals(3)
        self.gamma_spin.setPrefix("|Γ|²=")
        self.gamma_spin.valueChanged.connect(self._on_reflection_changed)

        self.t_rev_spin = QDoubleSpinBox()
        self.t_rev_spin.setRange(0.0, 60.0)
        self.t_rev_spin.setDecimals(1)
        self.t_rev_spin.setPrefix("T_rev=")
        self.t_rev_spin.setSuffix(" °C")
        self.t_rev_spin.valueChanged.connect(self._on_reflection_changed)

        self.mock_temp_spin = QDoubleSpinBox()
        self.mock_temp_spin.setRange(20.0, 45.0)
        self.mock_temp_spin.setSingleStep(0.2)
        self.mock_temp_spin.setDecimals(2)
        self.mock_temp_spin.setValue(36.6)
        self.mock_temp_spin.setPrefix("Sim T=")
        self.mock_temp_spin.setSuffix(" °C")
        self.mock_temp_spin.valueChanged.connect(self._on_mock_temp_changed)

        metrics_row = QHBoxLayout()
        metrics_row.addWidget(self.ready_badge)
        metrics_row.addWidget(self.metrics_label, stretch=1)
        metrics_row.addWidget(self.refl_checkbox)
        metrics_row.addWidget(self.gamma_spin)
        metrics_row.addWidget(self.t_rev_spin)
        metrics_row.addWidget(self.mock_temp_spin)
        metrics_row.addWidget(self.diag_label)

        # --- Tabs ---
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_live_scan_tab(), "Live & 2D Phantom Scan")
        self.tabs.addTab(self._build_allan_tab(), "Allan Deviation (float64)")

        body = QVBoxLayout()
        body.addLayout(toolbar)
        body.addLayout(metrics_row)
        body.addWidget(self.tabs, stretch=1)

        central = QWidget()
        central.setLayout(body)
        self.setCentralWidget(central)

    def _build_live_scan_tab(self) -> QWidget:
        self.live_plot = LivePlotWidget()
        self.thermogram = ThermogramWidget(isotherm_step_celsius=0.2, snap_step_mm=10.0)
        self.thermogram.cell_selected.connect(self._on_thermogram_cell_selected)

        # Right-side phantom scan control panel
        scan_box = QGroupBox("Phantom Grid Scan (10 mm step)")
        self.scan_x_spin = QDoubleSpinBox()
        self.scan_x_spin.setRange(0.0, 500.0)
        self.scan_x_spin.setSingleStep(10.0)
        self.scan_x_spin.setDecimals(1)
        self.scan_x_spin.setSuffix(" mm")

        self.scan_y_spin = QDoubleSpinBox()
        self.scan_y_spin.setRange(0.0, 500.0)
        self.scan_y_spin.setSingleStep(10.0)
        self.scan_y_spin.setDecimals(1)
        self.scan_y_spin.setSuffix(" mm")

        self.scan_x_spin.valueChanged.connect(self._sync_selected_marker)
        self.scan_y_spin.valueChanged.connect(self._sync_selected_marker)

        self.capture_point_btn = QPushButton("Capture Point (avg 1 s)")
        self.capture_point_btn.clicked.connect(self._capture_scan_point)
        self.remove_point_btn = QPushButton("Remove Last Point")
        self.remove_point_btn.clicked.connect(self._remove_last_scan_point)
        self.clear_scan_btn = QPushButton("Clear Scan")
        self.clear_scan_btn.clicked.connect(self._clear_scan_points)
        self.clear_plot_btn = QPushButton("Clear Live Plot")
        self.clear_plot_btn.clicked.connect(self.live_plot.clear)

        self.scan_summary_label = QLabel("Points: 0\nAnomalies: none")
        self.scan_summary_label.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Target X:", self.scan_x_spin)
        form.addRow("Target Y:", self.scan_y_spin)

        panel_layout = QVBoxLayout(scan_box)
        panel_layout.addLayout(form)
        panel_layout.addWidget(self.capture_point_btn)
        panel_layout.addWidget(self.remove_point_btn)
        panel_layout.addWidget(self.clear_scan_btn)
        panel_layout.addWidget(self.clear_plot_btn)
        panel_layout.addWidget(self.scan_summary_label)
        panel_layout.addStretch(1)
        scan_box.setMaximumWidth(270)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self.thermogram, stretch=1)
        bottom_row.addWidget(scan_box)
        bottom_container = QWidget()
        bottom_container.setLayout(bottom_row)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.live_plot)
        splitter.addWidget(bottom_container)
        splitter.setSizes([340, 400])

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.addWidget(splitter)
        return container

    def _build_allan_tab(self) -> QWidget:
        self.compute_allan_btn = QPushButton("Compute Allan Deviation (float64)")
        self.compute_allan_btn.clicked.connect(self._compute_allan_plot)
        self.allan_info_label = QLabel("Collect at least 16 live frames, then click Compute.")

        top = QHBoxLayout()
        top.addWidget(self.compute_allan_btn)
        top.addWidget(self.allan_info_label, stretch=1)

        self.allan_plot = pg.PlotWidget(title="Overlapping Allan Deviation (float64)")
        self.allan_plot.setLogMode(x=True, y=True)
        self.allan_plot.showGrid(x=True, y=True, alpha=0.3)
        self.allan_plot.setLabel("bottom", "Averaging time τ", units="s")
        self.allan_plot.setLabel("left", "Allan deviation σ_T(τ)", units="°C")
        self.allan_plot.addLegend()

        self._allan_curve = self.allan_plot.plot(
            name="σ_T(τ) PC float64",
            pen=pg.mkPen("#4da3ff", width=2.5),
            symbol="o",
            symbolSize=6,
        )
        self._allan_low_curve = self.allan_plot.plot(
            name="95% CI (provisional)",
            pen=pg.mkPen("#4da3ff", width=1, style=Qt.PenStyle.DashLine),
        )
        self._allan_high_curve = self.allan_plot.plot(
            pen=pg.mkPen("#4da3ff", width=1, style=Qt.PenStyle.DashLine),
        )
        self._allan_opt_scatter = pg.ScatterPlotItem(
            size=12,
            brush=pg.mkBrush("#2ecc71"),
            pen=pg.mkPen("#ffffff", width=1.5),
        )
        self.allan_plot.addItem(self._allan_opt_scatter)
        self._allan_limit_line = pg.InfiniteLine(
            pos=np.log10(self._allowed_error_c),
            angle=0,
            pen=pg.mkPen("#ff5252", width=1.5, style=Qt.PenStyle.DashLine),
        )
        self.allan_plot.addItem(self._allan_limit_line)

        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.addLayout(top)
        layout.addWidget(self.allan_plot, stretch=1)
        return tab

    # ------------------------------------------------------------------ Profile

    def _load_profile(self) -> dict[str, Any]:
        defaults: dict[str, Any] = {
            "k_cal": 2.33,
            "gamma_squared": 0.04,
            "T_rev_celsius": 25.0,
            "grid": {"step_mm": 10.0},
            "serial": {"port": "", "baudrate": 460800},
        }
        if not self._profile_path.exists():
            return defaults
        try:
            loaded = json.loads(self._profile_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                defaults.update(loaded)
        except (OSError, ValueError):
            pass
        return defaults

    def _save_profile(self) -> None:
        try:
            self._profile_path.parent.mkdir(parents=True, exist_ok=True)
            self._profile_path.write_text(
                json.dumps(self._profile, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            self.status_bar.showMessage(f"Failed to save profile: {exc}")

    def _apply_profile_to_ui(self) -> None:
        gamma_sq = float(self._profile.get("gamma_squared", 0.0))
        t_rev = float(self._profile.get("T_rev_celsius", 25.0))
        self.gamma_spin.setValue(gamma_sq)
        self.t_rev_spin.setValue(t_rev)
        self.refl_checkbox.setChecked(gamma_sq > 0.0)
        self._on_reflection_changed()

    # ------------------------------------------------------------------ Transport

    def _refresh_serial_ports(self) -> None:
        current = self.port_combo.currentText().strip()
        ports = available_serial_ports()
        self.port_combo.clear()
        if ports:
            self.port_combo.addItems(ports)
        saved_port = str(self._profile.get("serial", {}).get("port", "")).strip()
        target = current or saved_port
        if target:
            self.port_combo.setCurrentText(target)

    def _on_mode_changed(self, index: int) -> None:
        is_serial = index == 1
        self.port_combo.setEnabled(is_serial)
        self.refresh_ports_btn.setEnabled(is_serial)
        self.mock_temp_spin.setVisible(not is_serial)

    def set_transport(self, transport: MockWorker | SerialWorker) -> None:
        if self.transport is not None:
            self._send(command_reset())

        self._stop_transport()

        # Start a clean session whenever switching transport source (Mock <-> Serial)
        self.reset_study(restart=False)

        self.transport = transport
        source_name = (
            "mock"
            if isinstance(transport, MockWorker)
            else f"serial:{transport.port}"
        )
        self.session.metadata["source"] = source_name

        transport.frame_received.connect(self.handle_frame)
        transport.error_occurred.connect(self._on_transport_error)
        if hasattr(transport, "status_message"):
            transport.status_message.connect(self.status_bar.showMessage)
        if hasattr(transport, "diagnostics_updated"):
            transport.diagnostics_updated.connect(self._on_diagnostics_updated)

        is_mock = isinstance(transport, MockWorker)
        self.mock_temp_spin.setVisible(is_mock)
        if is_mock:
            transport.set_simulated_temperature(self.mock_temp_spin.value())

        transport.start()
        k_cal = float(self._profile.get("k_cal", 2.33))
        if 0.01 < k_cal < 1.0e6:
            self._send(command_set_k_cal(k_cal))

    def _stop_transport(self) -> None:
        if self.transport is not None:
            old = self.transport
            self.transport = None
            for sig, slot in (
                (old.frame_received, self.handle_frame),
                (old.error_occurred, self._on_transport_error),
                (getattr(old, "status_message", None), self.status_bar.showMessage),
                (getattr(old, "diagnostics_updated", None), self._on_diagnostics_updated),
            ):
                if sig is not None:
                    try:
                        sig.disconnect(slot)
                    except TypeError:
                        pass
            old.stop()
        self._set_ready_style(False)
        self.status_bar.showMessage("Disconnected")

    def _connect_selected_transport(self) -> None:
        if self.mode_combo.currentIndex() == 0:
            k_cal = float(self._profile.get("k_cal", 2.33))
            self.set_transport(
                MockWorker(
                    k_cal=k_cal,
                    target_temp_celsius=self.mock_temp_spin.value(),
                    allowed_error_celsius=self._allowed_error_c,
                )
            )
            return

        port = self.port_combo.currentText().strip()
        if not port:
            self.status_bar.showMessage("Enter or select a serial port (e.g. COM3)")
            return
        baudrate = int(self._profile.get("serial", {}).get("baudrate", 460800))
        self._profile.setdefault("serial", {})["port"] = port
        self._save_profile()
        self.set_transport(SerialWorker(port, baudrate=baudrate))

    def _send(self, command: str) -> None:
        if self.transport is None:
            self.status_bar.showMessage("Connect a transport before sending commands")
            return
        try:
            self.transport.send_command(command)
        except ValueError as exc:
            self.status_bar.showMessage(f"Command error: {exc}")

    # ------------------------------------------------------------------ Telemetry handling

    def handle_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        sender = self.sender()
        if sender is not None and sender is not self.transport:
            return

        self.logger.log_frame(frame)
        self.live_plot.add_frame(frame)

        if isinstance(frame, TelemetryFrame):
            self._latest_frame = frame
            self._recent_frames.append(frame)
            self._set_ready_style(frame.is_ready)

            t_b = self._apply_reflection(frame.t_a_celsius)
            self.metrics_label.setText(
                f"T_A: {frame.t_a_celsius:.2f} °C | T_B: {t_b:.2f} °C | "
                f"T_et: {frame.t_et_celsius:.2f} °C | ΔV: {frame.dv_cor_mv:.2f} | "
                f"κ: {frame.kappa_curr:.4f} | τ_opt: {frame.tau_opt_sec:.2f} s | "
                f"σ_T: {frame.sigma_t_opt:.3f} °C"
            )

    def _on_transport_error(self, message: str) -> None:
        self.status_bar.showMessage(f"Error: {message}")

    def _on_diagnostics_updated(self, snapshot: dict[str, int]) -> None:
        sender = self.sender()
        if sender is not None and sender is not self.transport:
            return

        self.diag_label.setText(
            f"Live: {snapshot['total_live_frames']} | "
            f"COR: {snapshot['total_correction_frames']} | "
            f"Drop: {snapshot['dropped_frames']} | "
            f"CRC err: {snapshot['crc_errors']}"
        )

    def _set_ready_style(self, is_ready: bool) -> None:
        if is_ready:
            self.ready_badge.setText("READY")
            self.ready_badge.setStyleSheet(
                "background-color: #1e8449; color: white; font-weight: bold; "
                "padding: 3px 8px; border-radius: 4px;"
            )
        else:
            self.ready_badge.setText("NOT READY")
            self.ready_badge.setStyleSheet(
                "background-color: #922b21; color: white; font-weight: bold; "
                "padding: 3px 8px; border-radius: 4px;"
            )

    # ------------------------------------------------------------------ Reflection & Mock

    def _apply_reflection(self, t_a: float) -> float:
        if not self.refl_checkbox.isChecked() or self.gamma_spin.value() == 0.0:
            return t_a
        return correct_reflection(t_a, self.gamma_spin.value(), self.t_rev_spin.value())

    def _on_reflection_changed(self) -> None:
        gamma_sq = float(self.gamma_spin.value())
        t_rev = float(self.t_rev_spin.value())
        enabled = self.refl_checkbox.isChecked()
        self.live_plot.set_reflection_params(gamma_sq, t_rev, enabled=enabled)
        self._profile["gamma_squared"] = gamma_sq if enabled else 0.0
        self._profile["T_rev_celsius"] = t_rev

    def _on_mock_temp_changed(self, value: float) -> None:
        if isinstance(self.transport, MockWorker):
            self.transport.set_simulated_temperature(value)

    # ------------------------------------------------------------------ Calibration

    def _open_calibration_dialog(self) -> None:
        def _live_dv() -> float | None:
            if not self._recent_frames:
                return None
            recent = list(self._recent_frames)[-10:]
            return float(np.mean([f.dv_cor_mv for f in recent], dtype=np.float64))

        dialog = CalibrationDialog(
            parent=self,
            current_k_cal=float(self._profile.get("k_cal", 2.33)),
            current_allowed_error=self._allowed_error_c,
            live_dv_provider=_live_dv,
        )
        if dialog.exec() != CalibrationDialog.DialogCode.Accepted:
            return

        new_k_cal = dialog.k_cal
        new_dtdop = dialog.allowed_error_celsius
        self._allowed_error_c = new_dtdop
        self._profile["k_cal"] = new_k_cal
        self._save_profile()

        self._allan_limit_line.setPos(np.log10(new_dtdop))
        self._send(command_set_k_cal(new_k_cal))
        self._send(command_set_allowed_error(new_dtdop))
        self.status_bar.showMessage(
            f"Sent calibration: k_cal={new_k_cal:.6g}, ΔT_dop={new_dtdop:.2f} °C"
        )

    # ------------------------------------------------------------------ 2D Phantom scan

    def _on_thermogram_cell_selected(self, x_mm: float, y_mm: float) -> None:
        self.scan_x_spin.blockSignals(True)
        self.scan_y_spin.blockSignals(True)
        self.scan_x_spin.setValue(max(0.0, x_mm))
        self.scan_y_spin.setValue(max(0.0, y_mm))
        self.scan_x_spin.blockSignals(False)
        self.scan_y_spin.blockSignals(False)

    def _sync_selected_marker(self) -> None:
        self.thermogram.set_selected_cell(
            self.scan_x_spin.value(), self.scan_y_spin.value()
        )

    def _capture_scan_point(self) -> None:
        if not self._recent_frames:
            self.status_bar.showMessage("No live telemetry available to capture")
            return

        recent = list(self._recent_frames)[-10:]
        mean_ta = float(np.mean([f.t_a_celsius for f in recent], dtype=np.float64))
        temp_c = self._apply_reflection(mean_ta)
        x_mm = float(self.scan_x_spin.value())
        y_mm = float(self.scan_y_spin.value())
        ts_ms = recent[-1].timestamp_ms

        # Replace existing point at the same coordinate if re-measured
        self.session.scan_points = [
            p
            for p in self.session.scan_points
            if not (abs(p.x_mm - x_mm) < 1e-6 and abs(p.y_mm - y_mm) < 1e-6)
        ]
        self.session.scan_points.append(
            ScanPoint(
                x_mm=x_mm,
                y_mm=y_mm,
                temperature_celsius=temp_c,
                timestamp_ms=ts_ms,
            )
        )
        self._refresh_thermogram()
        self.status_bar.showMessage(
            f"Captured ({x_mm:.0f}, {y_mm:.0f}) mm = {temp_c:.2f} °C"
        )

    def _remove_last_scan_point(self) -> None:
        if self.session.scan_points:
            self.session.scan_points.pop()
            self._refresh_thermogram()

    def _clear_scan_points(self) -> None:
        self.session.scan_points.clear()
        self._refresh_thermogram()

    def _refresh_thermogram(self) -> None:
        sigma_t = (
            self._latest_frame.sigma_t_opt
            if self._latest_frame is not None and self._latest_frame.sigma_t_opt > 0
            else 0.15
        )
        clusters = (
            detect_anomaly_clusters(
                self.session.scan_points,
                sigma_t=sigma_t,
                neighbor_radius_mm=15.0,
                false_alarm_probability=0.01,
            )
            if len(self.session.scan_points) >= 4
            else []
        )
        self.thermogram.set_scan_points(
            self.session.scan_points, grid_step_mm=2.0, clusters=clusters
        )

        if not clusters:
            summary = f"Points: {len(self.session.scan_points)}\nAnomalies: none (σ_T={sigma_t:.3f} °C)"
        else:
            lines = [f"Points: {len(self.session.scan_points)} | Anomalies: {len(clusters)}"]
            for c in clusters:
                r = c.test_result
                lines.append(
                    f"A{c.cluster_id} @ ({c.centroid_x_mm:.0f},{c.centroid_y_mm:.0f}) mm: "
                    f"+{r.contrast_celsius:.2f} °C, N={r.cluster_size}, "
                    f"SNR={r.snr_eff:.2f}, Pd≈{r.detection_probability:.2f}"
                )
            summary = "\n".join(lines)
        self.scan_summary_label.setText(summary)

    # ------------------------------------------------------------------ Allan tab

    def _compute_allan_plot(self) -> None:
        samples = [
            self._apply_reflection(f.t_a_celsius) for f in self.session.telemetry
        ]
        if len(samples) < 16:
            self.allan_info_label.setText(
                f"Need at least 16 frames (currently {len(samples)})."
            )
            return

        points = allan_deviation(samples, sample_period_seconds=0.1)
        if not points:
            return
        optimum = find_allan_optimum(points, allowed_error_celsius=self._allowed_error_c)

        taus = [p.tau_seconds for p in points]
        devs = [max(p.deviation, 1e-6) for p in points]
        lows = [max(p.confidence_low, 1e-6) for p in points]
        highs = [max(p.confidence_high, 1e-6) for p in points]

        self._allan_curve.setData(taus, devs)
        self._allan_low_curve.setData(taus, lows)
        self._allan_high_curve.setData(taus, highs)
        self._allan_opt_scatter.setData(
            [{"pos": (np.log10(optimum.tau_opt_seconds), np.log10(max(optimum.sigma_t_opt, 1e-6)))}]
        )

        info = (
            f"N={len(samples)} | PC opt: τ={optimum.tau_opt_seconds:.2f} s, "
            f"σ_T={optimum.sigma_t_opt:.4f} °C ({'READY' if optimum.is_ready else 'NOT READY'})"
        )
        if self._latest_frame is not None and self._latest_frame.tau_opt_sec > 0:
            cmp = compare_with_mcu(
                optimum,
                self._latest_frame.tau_opt_sec,
                self._latest_frame.sigma_t_opt,
            )
            info += (
                f" | MCU: τ={cmp.mcu_tau_opt_seconds:.2f} s, "
                f"σ_T={cmp.mcu_sigma_t_opt:.4f} °C (|Δσ|={cmp.sigma_abs_diff:.4f} °C)"
            )
        self.allan_info_label.setText(info)

    # ------------------------------------------------------------------ Export & Azure

    def _export_csv(self) -> None:
        default_name = f"{self.session.session_id}.csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Session CSV", default_name, "CSV Files (*.csv)"
        )
        if not path:
            return
        saved = export_session_csv(self.session, path)
        self.status_bar.showMessage(f"Exported CSV: {saved}")

    def _export_json(self) -> None:
        default_name = f"{self.session.session_id}.json"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Session JSON", default_name, "JSON Files (*.json)"
        )
        if not path:
            return
        saved = export_session_json(self.session, path)
        self.status_bar.showMessage(f"Exported JSON: {saved}")

    def _upload_to_azure(self) -> None:
        conn_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING", "").strip()
        if not conn_str:
            conn_str, ok = QInputDialog.getText(
                self,
                "Azure Blob Storage",
                "Connection string (or set AZURE_STORAGE_CONNECTION_STRING):",
                QLineEdit.EchoMode.Password,
            )
            if not ok or not conn_str.strip():
                return
            conn_str = conn_str.strip()

        container, ok = QInputDialog.getText(
            self, "Azure Blob Storage", "Container name:", text="rtm-sessions"
        )
        if not ok or not container.strip():
            return

        blob_name = f"{self.session.session_id}.json"
        self.azure_btn.setEnabled(False)
        self.status_bar.showMessage(f"Uploading {blob_name} to Azure...")

        self._upload_worker = _AzureUploadWorker(
            self.session, conn_str, container.strip(), blob_name
        )
        self._upload_worker.finished_ok.connect(self._on_azure_uploaded)
        self._upload_worker.failed.connect(self._on_azure_failed)
        self._upload_worker.start()

    def _on_azure_uploaded(self, target: str) -> None:
        self.azure_btn.setEnabled(True)
        self.status_bar.showMessage(f"Uploaded to Azure: {target}")

    def _on_azure_failed(self, error: str) -> None:
        self.azure_btn.setEnabled(True)
        self.status_bar.showMessage(f"Azure upload failed: {error}")
        QMessageBox.warning(self, "Azure Upload Failed", error)

    # ------------------------------------------------------------------ Cleanup

    def closeEvent(self, event) -> None:
        self._save_profile()
        self._stop_transport()
        if self._upload_worker is not None and self._upload_worker.isRunning():
            self._upload_worker.wait(2000)
        super().closeEvent(event)

    def reset_study(self, restart: bool = True) -> None:
        """Start a fresh study session while keeping COM connection and calibration."""
        self._latest_frame = None
        self._recent_frames.clear()

        session_id = datetime.now().strftime("rtm_%Y%m%d_%H%M%S")
        self.session = SessionData(
            session_id=session_id,
            metadata={"profile": dict(self._profile)},
        )
        self.logger = SessionLogger(self.session)

        # Clear live plot, 2D phantom scan, and Allan tab
        self.live_plot.clear()
        self.session.scan_points.clear()
        self._refresh_thermogram()

        self._allan_curve.setData([], [])
        self._allan_low_curve.setData([], [])
        self._allan_high_curve.setData([], [])
        self._allan_opt_scatter.setData([])
        self.allan_info_label.setText("Collect at least 16 live frames, then click Compute.")

        # Reset status labels without dropping transport
        self._set_ready_style(False)
        self.metrics_label.setText(
            "T_A: --.- °C | T_B: --.- °C | T_et: --.- °C | ΔV: -- | "
            "κ: -.---- | τ_opt: -.-- s | σ_T: -.--- °C"
        )
        self.diag_label.setText("Live: 0 | COR: 0 | Drop: 0 | CRC err: 0")

        if self.transport is not None and hasattr(self.transport, "reset_diagnostics"):
            self.transport.reset_diagnostics()

        if self.transport is not None:
            self._send(command_reset())
            if restart:
                self._send(command_start())
                self.status_bar.showMessage(f"New study started: {session_id}")
            else:
                self.status_bar.showMessage(f"Study reset: {session_id}")
        else:
            self.status_bar.showMessage(f"Study reset: {session_id}")
```

<!-- File: thermogram_widget.py | Location: src/rtm_client/ui/thermogram_widget.py -->

``python
"""2D IDW thermogram with colorbar, isotherms, anomaly markers, and interactive scan grid."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, pyqtSignal
from PyQt6.QtGui import QTransform
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from rtm_client.core.models import ScanPoint
from rtm_client.core.spatial import AnomalyCluster, interpolate_grid


class ThermogramWidget(QWidget):
    cell_selected = pyqtSignal(float, float)

    def __init__(
        self,
        parent: QWidget | None = None,
        isotherm_step_celsius: float = 0.2,
        snap_step_mm: float = 10.0,
    ) -> None:
        super().__init__(parent)
        self._points: list[ScanPoint] = []
        self._clusters: list[AnomalyCluster] = []
        self._isotherm_step = isotherm_step_celsius
        self._snap_step_mm = snap_step_mm
        self._isocurves: list[pg.IsocurveItem] = []
        self._cluster_labels: list[pg.TextItem] = []

        self._graphics = pg.GraphicsLayoutWidget()
        self.plot: pg.PlotItem = self._graphics.addPlot(title="2D IDW Thermogram")
        self.plot.setLabel("bottom", "X", units="mm")
        self.plot.setLabel("left", "Y", units="mm")
        self.plot.setAspectLocked(True)
        self.plot.showGrid(x=True, y=True, alpha=0.25)

        self._image = pg.ImageItem()
        self.plot.addItem(self._image)

        cmap = pg.colormap.get("turbo")
        self._colorbar = pg.ColorBarItem(
            values=(34.0, 38.0),
            colorMap=cmap,
            label="Temperature (°C)",
            interactive=False,
        )
        self._colorbar.setImageItem(self._image, insert_in=self.plot)

        # Measured scan points
        self._scatter = pg.ScatterPlotItem(
            size=9,
            brush=pg.mkBrush("#ffffff"),
            pen=pg.mkPen("#111111", width=1.2),
        )
        self.plot.addItem(self._scatter)

        # Highlighted points belonging to detected anomaly clusters
        self._anomaly_scatter = pg.ScatterPlotItem(
            size=14,
            brush=pg.mkBrush(255, 50, 50, 80),
            pen=pg.mkPen("#ff2e2e", width=2.5),
            symbol="o",
        )
        self.plot.addItem(self._anomaly_scatter)

        # Active target cell selected by operator click
        self._selected_marker = pg.ScatterPlotItem(
            size=16,
            brush=pg.mkBrush(255, 230, 0, 90),
            pen=pg.mkPen("#ffe600", width=2.2),
            symbol="+",
        )
        self.plot.addItem(self._selected_marker)

        self.plot.scene().sigMouseClicked.connect(self._on_plot_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._graphics)

    def set_snap_step_mm(self, step_mm: float) -> None:
        if step_mm <= 0:
            raise ValueError("step_mm must be positive")
        self._snap_step_mm = step_mm

    def set_selected_cell(self, x_mm: float, y_mm: float) -> None:
        """Highlight the active scan grid coordinate."""
        self._selected_marker.setData([{"pos": (x_mm, y_mm)}])

    def _on_plot_clicked(self, event) -> None:
        if not self.plot.sceneBoundingRect().contains(event.scenePos()):
            return
        mouse_point = self.plot.vb.mapSceneToView(event.scenePos())
        step = self._snap_step_mm
        snapped_x = round(mouse_point.x() / step) * step
        snapped_y = round(mouse_point.y() / step) * step
        self.set_selected_cell(snapped_x, snapped_y)
        self.cell_selected.emit(float(snapped_x), float(snapped_y))

    def _clear_overlays(self) -> None:
        for curve in self._isocurves:
            self.plot.removeItem(curve)
        self._isocurves.clear()

        for label in self._cluster_labels:
            self.plot.removeItem(label)
        self._cluster_labels.clear()

    def set_scan_points(
        self,
        points: list[ScanPoint],
        grid_step_mm: float = 2.0,
        clusters: list[AnomalyCluster] | None = None,
    ) -> None:
        """Render IDW surface, isotherms, measured points, and anomaly clusters."""
        if grid_step_mm <= 0:
            raise ValueError("grid_step_mm must be positive")

        self._points = list(points)
        self._clusters = list(clusters) if clusters else []
        self._clear_overlays()

        if not self._points:
            self._image.clear()
            self._scatter.setData([])
            self._anomaly_scatter.setData([])
            return

        xs = np.asarray([p.x_mm for p in self._points], dtype=np.float64)
        ys = np.asarray([p.y_mm for p in self._points], dtype=np.float64)
        temps = np.asarray([p.temperature_celsius for p in self._points], dtype=np.float64)

        self._scatter.setData(
            [{"pos": (p.x_mm, p.y_mm)} for p in self._points]
        )

        # Render IDW surface only when points span a 2D area
        x_span = float(xs.max() - xs.min())
        y_span = float(ys.max() - ys.min())
        if x_span > 0.0 and y_span > 0.0:
            x_grid = np.arange(xs.min(), xs.max() + grid_step_mm * 0.5, grid_step_mm)
            y_grid = np.arange(ys.min(), ys.max() + grid_step_mm * 0.5, grid_step_mm)
            surface = interpolate_grid(self._points, x_grid, y_grid)  # shape (ny, nx)
            surface_xy = surface.T  # transpose to (nx, ny) for PyQtGraph ImageItem

            t_min = float(np.min(surface_xy))
            t_max = float(np.max(surface_xy))
            if t_max - t_min < 0.1:
                t_min -= 0.05
                t_max += 0.05

            self._image.setImage(surface_xy, autoLevels=False, levels=(t_min, t_max))
            self._image.setRect(
                QRectF(
                    float(x_grid[0]),
                    float(y_grid[0]),
                    float(x_grid[-1] - x_grid[0]),
                    float(y_grid[-1] - y_grid[0]),
                )
            )
            self._colorbar.setLevels((t_min, t_max))
            self._draw_isotherms(surface_xy, x_grid, y_grid, t_min, t_max)
        else:
            self._image.clear()

        self._draw_anomalies()

    def _draw_isotherms(
        self,
        surface_xy: np.ndarray,
        x_grid: np.ndarray,
        y_grid: np.ndarray,
        t_min: float,
        t_max: float,
    ) -> None:
        step = self._isotherm_step
        if step <= 0 or (t_max - t_min) < step:
            return

        levels = np.arange(
            np.ceil(t_min / step) * step,
            t_max,
            step,
            dtype=np.float64,
        )
        # Cap contour count to keep rendering responsive on large gradients
        if levels.size > 25:
            levels = np.linspace(t_min, t_max, 15)[1:-1]

        dx = (x_grid[-1] - x_grid[0]) / max(len(x_grid) - 1, 1)
        dy = (y_grid[-1] - y_grid[0]) / max(len(y_grid) - 1, 1)
        transform = QTransform()
        transform.translate(float(x_grid[0]), float(y_grid[0]))
        transform.scale(float(dx), float(dy))

        pen = pg.mkPen(color=(20, 20, 20, 170), width=1.0)
        for level in levels:
            curve = pg.IsocurveItem(data=surface_xy, level=float(level), pen=pen)
            curve.setTransform(transform)
            self.plot.addItem(curve)
            self._isocurves.append(curve)

    def _draw_anomalies(self) -> None:
        if not self._clusters:
            self._anomaly_scatter.setData([])
            return

        anomaly_spots = []
        for cluster in self._clusters:
            for pt in cluster.points:
                anomaly_spots.append({"pos": (pt.x_mm, pt.y_mm)})

            res = cluster.test_result
            label = pg.TextItem(
                text=(
                    f"A{cluster.cluster_id}: +{res.contrast_celsius:.2f}°C "
                    f"(N={res.cluster_size}, Pd≈{res.detection_probability:.2f})"
                ),
                color="#ffffff",
                fill=pg.mkBrush(180, 20, 20, 190),
                anchor=(0.5, 1.2),
            )
            label.setPos(cluster.centroid_x_mm, cluster.centroid_y_mm)
            self.plot.addItem(label)
            self._cluster_labels.append(label)

        self._anomaly_scatter.setData(anomaly_spots)
```

<!-- File: test_protocol_and_math.py | Location: tests/test_protocol_and_math.py -->

``python
import numpy as np
import pytest

from rtm_client.core.allan import (
    allan_deviation,
    compare_with_mcu,
    find_allan_optimum,
)
from rtm_client.core.models import CorrectionFrame, ScanPoint, TelemetryFrame
from rtm_client.core.protocol import (
    FrameProtocolError,
    LinkDiagnostics,
    command_calibrate_asymmetry,
    command_reset,
    command_set_allowed_error,
    command_set_k_cal,
    crc16_ccitt,
    encode_correction_frame,
    encode_telemetry_frame,
    parse_frame,
)
from rtm_client.core.spatial import (
    detect_anomaly_clusters,
    idw_interpolate,
    neyman_pearson_cluster_test,
    neyman_pearson_detect,
    neyman_pearson_threshold,
)
from rtm_client.transport.mock_worker import MockWorker


def _frame(payload: str) -> str:
    return f"{payload}*{crc16_ccitt(payload.encode('ascii')):04X}\r\n"


def test_crc_matches_ccitt_false_check_value() -> None:
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_parse_firmware_telemetry_and_correction_frames() -> None:
    telemetry = parse_frame(_frame("$RTM,17,1200,1,1,100.0,99.0,2.0,27.5,25.0,1.02,0.8,0.1"))
    assert isinstance(telemetry, TelemetryFrame)
    assert telemetry.frame_counter == 17
    assert telemetry.is_ready is True
    assert telemetry.t_a_celsius == 27.5

    correction = parse_frame(_frame("$RTM_COR,1100,1.5,26.2,1.01"))
    assert isinstance(correction, CorrectionFrame)
    assert correction.timestamp_ms == 1100
    assert correction.k_interp == 1.01


def test_encode_and_parse_roundtrip_for_both_frame_types() -> None:
    # Arrange
    live = TelemetryFrame(
        frame_counter=42,
        timestamp_ms=4200,
        mode=1,
        is_ready=True,
        v_ant_mv=1503.25,
        v_et_mv=1500.0,
        dv_cor_mv=27.028,
        t_a_celsius=36.6,
        t_et_celsius=25.0,
        kappa_curr=1.047123,
        tau_opt_sec=0.64,
        sigma_t_opt=0.095,
    )
    cor = CorrectionFrame(
        timestamp_ms=4200,
        dv_interp=27.15,
        t_a_interp_celsius=36.6524,
        k_interp=1.04689,
    )

    # Act
    parsed_live = parse_frame(encode_telemetry_frame(live))
    parsed_cor = parse_frame(encode_correction_frame(cor))

    # Assert
    assert isinstance(parsed_live, TelemetryFrame)
    assert parsed_live.frame_counter == 42
    assert parsed_live.t_a_celsius == pytest.approx(36.6, abs=1e-4)
    assert isinstance(parsed_cor, CorrectionFrame)
    assert parsed_cor.k_interp == pytest.approx(1.04689, abs=1e-6)


def test_parser_rejects_bad_crc_and_command_validation_matches_firmware() -> None:
    with pytest.raises(FrameProtocolError, match="CRC mismatch"):
        parse_frame("$RTM,17,1200,1,1,100,99,2,27.5,25,1.02,.8,.1*0000")
    assert command_reset() == "CMD:RESET\n"
    assert command_set_k_cal(2.33) == "CMD:KCAL=2.33\n"
    assert command_set_allowed_error(0.2) == "CMD:DTDOP=0.2\n"
    with pytest.raises(ValueError):
        command_set_k_cal(0.01)


def test_link_diagnostics_counts_dropped_live_frames_only() -> None:
    # Arrange
    diag = LinkDiagnostics()
    f1 = TelemetryFrame(1, 100, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    f2 = TelemetryFrame(2, 200, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    f5 = TelemetryFrame(5, 500, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    cor = CorrectionFrame(200, 0.1, 25.04, 1.01)

    # Act
    g1 = diag.register_frame(f1)
    g2 = diag.register_frame(f2)
    g5 = diag.register_frame(f5)
    g_cor = diag.register_frame(cor)
    diag.register_error()

    # Assert
    assert (g1, g2, g5, g_cor) == (0, 0, 2, 0)
    assert diag.dropped_frames == 2
    assert diag.total_live_frames == 3
    assert diag.total_correction_frames == 1
    assert diag.crc_errors == 1


def test_idw_exact_point_and_neyman_pearson_threshold() -> None:
    points = [ScanPoint(0, 0, 20), ScanPoint(10, 0, 30)]
    assert idw_interpolate(points, 0, 0) == 20
    assert 20 < idw_interpolate(points, 5, 0) < 30
    threshold = neyman_pearson_threshold(20, 1, 0.01)
    assert threshold > 22
    assert neyman_pearson_detect(threshold + 0.01, 20, 1, 0.01)
    assert not neyman_pearson_detect(20, 20, 1, 0.01)


def test_neyman_pearson_cluster_criterion_matches_dissertation_example() -> None:
    # Arrange: Section 2.2.2 example (Delta T = 0.3 °C, sigma_T = 0.15 °C, N = 4, P_fa = 1e-2)
    # Act
    single_point = neyman_pearson_cluster_test(
        cluster_mean=36.9,
        background_mean=36.6,
        sigma_t=0.15,
        cluster_size=1,
        false_alarm_probability=0.01,
    )
    cluster_4 = neyman_pearson_cluster_test(
        cluster_mean=36.9,
        background_mean=36.6,
        sigma_t=0.15,
        cluster_size=4,
        false_alarm_probability=0.01,
    )

    # Assert
    assert single_point.is_anomaly is False
    assert single_point.snr_eff == pytest.approx(2.0)
    assert cluster_4.is_anomaly is True
    assert cluster_4.sigma_eff_celsius == pytest.approx(0.075)
    assert cluster_4.snr_eff == pytest.approx(4.0)
    assert cluster_4.detection_probability >= 0.95


def test_detect_anomaly_clusters_finds_2x2_weak_hotspot_and_ignores_background() -> None:
    # Arrange: 5x5 grid (step 10 mm) with a weak 2x2 hotspot (+0.32 °C) at (20..30, 20..30)
    grid: list[ScanPoint] = []
    for y in range(0, 50, 10):
        for x in range(0, 50, 10):
            is_hot = x in (20, 30) and y in (20, 30)
            temp = 36.92 if is_hot else 36.60
            grid.append(ScanPoint(x_mm=float(x), y_mm=float(y), temperature_celsius=temp))

    # Act
    clusters = detect_anomaly_clusters(
        grid,
        sigma_t=0.15,
        background_mean=36.60,
        neighbor_radius_mm=15.0,
        false_alarm_probability=0.01,
    )

    # Assert
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster.test_result.cluster_size == 4
    assert cluster.centroid_x_mm == pytest.approx(25.0)
    assert cluster.centroid_y_mm == pytest.approx(25.0)
    assert cluster.test_result.is_anomaly is True
    assert cluster.test_result.detection_probability >= 0.95


@pytest.mark.parametrize(
    ("x_mm", "y_mm"),
    [(float("nan"), 0.0), (0.0, float("inf"))],
)
def test_detect_anomaly_clusters_rejects_non_finite_coordinates(
    x_mm: float, y_mm: float
) -> None:
    with pytest.raises(ValueError, match="Scan point coordinates must be finite"):
        detect_anomaly_clusters(
            [ScanPoint(x_mm=x_mm, y_mm=y_mm, temperature_celsius=36.6)],
            sigma_t=0.15,
        )


def test_allan_calculation_uses_float64_dynamic_octaves_and_finds_optimum() -> None:
    # Arrange: 1024 white-noise samples -> octaves up to m = 128 (tau = 12.8 s)
    rng = np.random.default_rng(123)
    samples = rng.normal(36.6, 0.1, size=1024)

    # Act
    points = allan_deviation(samples, sample_period_seconds=0.1)
    optimum = find_allan_optimum(points, allowed_error_celsius=0.2)
    comparison = compare_with_mcu(optimum, mcu_tau_opt_seconds=0.8, mcu_sigma_t_opt=0.05)

    # Assert
    assert points[0].tau_seconds == pytest.approx(0.1)
    assert points[-1].tau_seconds == pytest.approx(12.8)
    assert all(p.confidence_low <= p.deviation <= p.confidence_high for p in points)
    assert optimum.is_ready is True
    assert comparison.tau_ratio > 0


def test_mock_worker_handles_calibration_and_emits_valid_rtm_cor_batch() -> None:
    # Arrange
    worker = MockWorker(seed=42, target_temp_celsius=37.2)
    for idx in range(15):
        frame = worker.step_sample(timestamp_ms=idx * 100, elapsed_seconds=idx * 0.1 + 3.0)
        parsed = parse_frame(encode_telemetry_frame(frame))
        assert isinstance(parsed, TelemetryFrame)

    # Act
    worker.handle_command(command_set_k_cal(3.5))
    corrections = worker.handle_command(command_calibrate_asymmetry())

    # Assert
    assert worker.k_cal == pytest.approx(3.5)
    assert len(corrections) == 15
    assert corrections[0].timestamp_ms == 0
    assert corrections[-1].timestamp_ms == 1400
    for cor in corrections:
        parsed_cor = parse_frame(encode_correction_frame(cor))
        assert isinstance(parsed_cor, CorrectionFrame)


def test_mock_worker_reset_clears_study_state() -> None:
    worker = MockWorker(seed=42, target_temp_celsius=37.2)

    for idx in range(15):
        worker.step_sample(timestamp_ms=idx * 100, elapsed_seconds=idx * 0.1 + 3.0)
        if worker._measuring:
            worker._history.append((idx * 100, 1500.0, 1490.0, 25.0))
    worker.diagnostics.register_error()

    corrections = worker.handle_command(command_reset())

    assert corrections == []
    assert worker._frame_counter == 0
    assert not worker._history
    assert worker.diagnostics.snapshot()["crc_errors"] == 0
```
