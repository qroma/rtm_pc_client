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
            if frame.rfi_rejected:
                return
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
