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
- RFI reject count in link diagnostics; rejected samples are omitted from the
  live plot, calibration readout, 2D point captures, and PC Allan-deviation
  calculation.
- Optional follow-live plotting with manual pan/zoom pause and resume.
- Phantom-grid point capture, temperature interpolation, and anomaly detection.
- Float64 Allan-deviation calculation with sample cadence estimated from
  telemetry timestamps, plus MCU/PC result comparison.
- Session export to CSV or JSON and optional Azure Blob upload.
- Telemetry exports preserve the per-frame RFI flag and cumulative reject
  count.
- Mock or serial transport selection with stale transport callbacks removed
  when switching or disconnecting.
- `Reset Study` starts a fresh PC session and sends `CMD:RESET` to the active
  mock or serial transport. Calibration profile values are preserved.
- `T_rev` initializes from the first valid reference-temperature reading after
  connection or study reset, then remains editable for the rest of the study.

## Transport behavior

The mock transport implements the same START, STOP, RESET, calibration, KCAL,
and DTDOP commands as the serial transport. Switching transports first resets
the active device or mock, resets the PC study session, and then connects the
selected transport.

The serial parser accepts both the original `$RTM` frame and the extended
frame with `rfi_rejected` and `rfi_reject_count` fields, so it can read logs or
devices using either format.

## Tests

```powershell
python -m pytest
```

## Configuration and exports

The starter profile is in `config/default_profile.json`. Session data can be
exported to CSV or JSON with the storage helpers. Azure uploads require an
Azure Blob Storage connection string supplied by the calling application;
credentials should not be committed to this repository.
