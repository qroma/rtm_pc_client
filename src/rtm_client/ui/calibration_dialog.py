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
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from rtm_client.core.calibration import calibrate_k_cal

DEFAULT_K_CAL = 2.33
DEFAULT_ALLOWED_ERROR_C = 0.20


class CalibrationDialog(QDialog):
    def __init__(
        self,
        parent: QWidget | None = None,
        current_k_cal: float = DEFAULT_K_CAL,
        current_allowed_error: float = DEFAULT_ALLOWED_ERROR_C,
        live_dv_provider: Callable[[], float | None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Two-Point Calibration & Readiness Threshold")
        self.resize(420, 260)
        self._live_dv_provider = live_dv_provider
        self._computed_k_cal: float | None = None
        self._was_reset = False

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

        self.manual_k_cal = QLineEdit()
        self.manual_k_cal.setPlaceholderText("Leave empty to use two-point calculation")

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
        form.addRow("Manual k_cal override:", self.manual_k_cal)

        self.result_label = QLabel()
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel
            | QDialogButtonBox.StandardButton.RestoreDefaults
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        reset_button = self.buttons.button(
            QDialogButtonBox.StandardButton.RestoreDefaults
        )
        if reset_button is not None:
            reset_button.setText("Reset to Default")
            reset_button.clicked.connect(self._reset_to_default)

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
        self.manual_k_cal.textChanged.connect(self._update_result)

        self._update_result()

    def _reset_to_default(self) -> None:
        self.temperature_low.setValue(25.0)
        self.voltage_low.setValue(0.0)
        self.temperature_high.setValue(42.0)
        self.voltage_high.setValue(round(DEFAULT_K_CAL * 17.0, 4))
        self.allowed_error.setValue(DEFAULT_ALLOWED_ERROR_C)
        self.manual_k_cal.clear()
        self._was_reset = True
        self.accept()

    def _capture_live(self, target: QDoubleSpinBox) -> None:
        if self._live_dv_provider is None:
            return
        value = self._live_dv_provider()
        if value is None:
            self.result_label.setText("No live telemetry frames received yet.")
            return
        target.setValue(value)

    def _parse_manual_k_cal(self) -> float | None:
        raw = self.manual_k_cal.text().strip().replace(",", ".")
        if not raw:
            return None
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError("Manual k_cal must be a number") from exc
        if not (0.01 < value < 1.0e6):
            raise ValueError("Manual k_cal must be strictly between 0.01 and 1e6")
        return value

    def _update_result(self) -> None:
        ok_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        try:
            manual_value = self._parse_manual_k_cal()
            if manual_value is not None:
                self._computed_k_cal = manual_value
                self.result_label.setText(
                    f"Manual override k_cal = {manual_value:.6g} (ready to send)"
                )
                if ok_button is not None:
                    ok_button.setEnabled(True)
                return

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
    def is_manual_k_cal(self) -> bool:
        return bool(self.manual_k_cal.text().strip())

    @property
    def k_cal(self) -> float:
        manual_value = self._parse_manual_k_cal()
        if manual_value is not None:
            return manual_value
        return calibrate_k_cal(
            self.voltage_low.value(),
            self.temperature_low.value(),
            self.voltage_high.value(),
            self.temperature_high.value(),
        )

    @property
    def allowed_error_celsius(self) -> float:
        return float(self.allowed_error.value())

    @property
    def was_reset(self) -> bool:
        return self._was_reset