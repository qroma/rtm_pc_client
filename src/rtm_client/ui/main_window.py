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
