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
