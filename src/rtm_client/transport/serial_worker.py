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

    