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
