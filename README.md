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
