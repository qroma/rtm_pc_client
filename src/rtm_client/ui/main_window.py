"""Main window for live RTM monitoring, 2D phantom scanning, Allan verification, and export."""

from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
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
    SessionEvent,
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


def _estimate_sample_period_s(
    frames: list[TelemetryFrame], acquisition: dict[str, Any]
) -> float:
    dts_ms = [
        curr.timestamp_ms - prev.timestamp_ms
        for prev, curr in zip(frames, frames[1:])
        if curr.timestamp_ms > prev.timestamp_ms
    ]
    if dts_ms:
        return float(np.median(dts_ms)) / 1000.0

    freq_hz = float(acquisition.get("dicke_freq_hz", 10))
    decimation_factor = float(acquisition.get("decimation_factor", 1))
    return decimation_factor / freq_hz if freq_hz > 0 else 0.1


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
        self._rfi_reject_count = 0
        self._diagnostics_snapshot = {
            "total_live_frames": 0,
            "total_correction_frames": 0,
            "dropped_frames": 0,
            "crc_errors": 0,
        }
        self._allowed_error_c = 0.20
        self._t_rev_initialized = False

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
        self.cal_asym_btn.clicked.connect(self._calibrate_asymmetry)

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
        self.diag_label = QLabel("Live: 0 | COR: 0 | RFI: 0 | Drop: 0 | CRC err: 0")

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
            "acquisition": {
                "dicke_freq_hz": 100,
                "blanking_time_us": 2500,
                "decimation_factor": 10,
                "lna_stages": 2,
            },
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

        if isinstance(frame, TelemetryFrame) and not self._t_rev_initialized:
            if 0.0 < frame.t_et_celsius < 60.0:
                self._t_rev_initialized = True
                self.t_rev_spin.setValue(frame.t_et_celsius)

        self.logger.log_frame(frame)
        self.live_plot.add_frame(frame)

        if isinstance(frame, TelemetryFrame):
            self._rfi_reject_count = frame.rfi_reject_count
            self._update_diagnostics_label()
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

        self._diagnostics_snapshot = snapshot
        self._update_diagnostics_label()

    def _update_diagnostics_label(self) -> None:
        snapshot = self._diagnostics_snapshot
        self.diag_label.setText(
            f"Live: {snapshot['total_live_frames']} | "
            f"COR: {snapshot['total_correction_frames']} | "
            f"RFI: {self._rfi_reject_count} | "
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

    def _record_event(
        self, event_type: str, details: dict[str, Any] | None = None
    ) -> None:
        self.session.events.append(
            SessionEvent(
                event_type=event_type,
                timestamp_ms=(
                    self._latest_frame.timestamp_ms
                    if self._latest_frame is not None
                    else None
                ),
                frame_counter=(
                    self._latest_frame.frame_counter
                    if self._latest_frame is not None
                    else None
                ),
                wall_time_utc=datetime.now(timezone.utc).isoformat(),
                details=details or {},
            )
        )

    def _calibrate_asymmetry(self) -> None:
        prev_kappa = (
            self._latest_frame.kappa_curr
            if self._latest_frame is not None
            else None
        )
        self._send(command_calibrate_asymmetry())
        self._record_event("CAL_ASYM", {"kappa_before": prev_kappa})

    def _open_calibration_dialog(self) -> None:
        def _live_dv() -> float | None:
            recent = [
                frame for frame in self._recent_frames if not frame.rfi_rejected
            ][-10:]
            if not recent:
                return None
            return float(np.mean([f.dv_cor_mv for f in recent], dtype=np.float64))

        dialog = CalibrationDialog(
            parent=self,
            current_k_cal=float(self._profile.get("k_cal", 2.33)),
            current_allowed_error=self._allowed_error_c,
            live_dv_provider=_live_dv,
        )
        if dialog.exec() != CalibrationDialog.DialogCode.Accepted:
            return

        prev_k_cal = float(self._profile.get("k_cal", 2.33))
        prev_dtdop = self._allowed_error_c
        new_k_cal = dialog.k_cal
        new_dtdop = dialog.allowed_error_celsius
        self._allowed_error_c = new_dtdop
        self._profile["k_cal"] = new_k_cal
        self._save_profile()

        self._allan_limit_line.setPos(np.log10(new_dtdop))
        self._send(command_set_k_cal(new_k_cal))
        self._send(command_set_allowed_error(new_dtdop))
        event_type = "TWO_POINT_CAL_RESET" if dialog.was_reset else "TWO_POINT_CAL"
        self._record_event(
            event_type,
            {
                "k_cal_before": prev_k_cal,
                "k_cal_after": new_k_cal,
                "manual_k_cal_override": dialog.is_manual_k_cal,
                "dt_dop_before": prev_dtdop,
                "dt_dop_after": new_dtdop,
                "t_cold": dialog.temperature_low.value(),
                "dv_cold": dialog.voltage_low.value(),
                "t_hot": dialog.temperature_high.value(),
                "dv_hot": dialog.voltage_high.value(),
                "reset_to_default": dialog.was_reset,
            },
        )
        mode_tag = " (manual)" if dialog.is_manual_k_cal else ""
        self.status_bar.showMessage(
            f"Sent calibration: k_cal={new_k_cal:.6g}{mode_tag}, "
            f"ΔT_dop={new_dtdop:.2f} °C"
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
        valid_frames = [frame for frame in self._recent_frames if not frame.rfi_rejected]
        recent = valid_frames[-10:]
        if not recent:
            self.status_bar.showMessage("No valid live telemetry available to capture")
            return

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
        valid_frames = [frame for frame in self.session.telemetry if not frame.rfi_rejected]
        samples = [
            self._apply_reflection(frame.t_a_celsius) for frame in valid_frames
        ]
        if len(samples) < 16:
            self.allan_info_label.setText(
                f"Need at least 16 frames (currently {len(samples)})."
            )
            return

        acquisition = self._profile.get("acquisition", {})
        if not isinstance(acquisition, dict):
            acquisition = {}
        sample_period_s = _estimate_sample_period_s(valid_frames, acquisition)
        points = allan_deviation(samples, sample_period_seconds=sample_period_s)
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
        self.session.metadata["profile"] = dict(self._profile)
        self.session.metadata["exported_at_utc"] = datetime.now(timezone.utc).isoformat()
        if self.transport is not None and hasattr(self.transport, "diagnostics"):
            self.session.metadata["diagnostics"] = self.transport.diagnostics.snapshot()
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
        self._rfi_reject_count = 0
        self._diagnostics_snapshot = {
            "total_live_frames": 0,
            "total_correction_frames": 0,
            "dropped_frames": 0,
            "crc_errors": 0,
        }
        self._t_rev_initialized = False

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
        self.diag_label.setText("Live: 0 | COR: 0 | RFI: 0 | Drop: 0 | CRC err: 0")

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
