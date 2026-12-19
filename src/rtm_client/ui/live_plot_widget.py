"""Live plot of operational ($RTM) and retrospectively corrected ($RTM_COR) temperatures."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from rtm_client.core.calibration import correct_reflection
from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class LivePlotWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, capacity: int = 600) -> None:
        super().__init__(parent)
        self._raw: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._corrected: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._origin_ms: int | None = None

        # Reflection-correction parameters for T_A -> T_B (eq. 2.6)
        self._apply_reflection = False
        self._gamma_squared = 0.0
        self._t_rev_celsius = 25.0

        self.plot = pg.PlotWidget(title="Live temperature (T_A)")
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("bottom", "Time", units="s")
        self.plot.setLabel("left", "Temperature", units="°C")
        self.plot.addLegend()

        self._raw_curve = self.plot.plot(
            name="Operational ($RTM)", pen=pg.mkPen("#4da3ff", width=2)
        )
        self._corrected_curve = self.plot.plot(
            name="Interpolated ($RTM_COR)", pen=pg.mkPen("#ff9f43", width=2.5)
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.plot)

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

    def clear(self) -> None:
        """Reset plot buffers and shared time origin."""
        self._raw.clear()
        self._corrected.clear()
        self._origin_ms = None
        self._raw_curve.setData([], [])
        self._corrected_curve.setData([], [])

    def add_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        if self._origin_ms is None:
            self._origin_ms = frame.timestamp_ms
        elif frame.timestamp_ms < self._origin_ms:
            self._origin_ms = frame.timestamp_ms

        if isinstance(frame, TelemetryFrame):
            self._raw.append((frame.timestamp_ms, frame.t_a_celsius))
        else:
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
        if self._corrected:
            self._corrected_curve.setData(
                [(ts - origin) / 1000.0 for ts, _ in self._corrected],
                [self._transform_temp(val) for _, val in self._corrected],
            )

    def clear(self) -> None:
        """Reset plot buffers, shared time origin, and visible time axis."""
        self._raw.clear()
        self._corrected.clear()
        self._origin_ms = None
        self._raw_curve.setData([], [])
        self._corrected_curve.setData([], [])
        self.plot.enableAutoRange(axis=pg.ViewBox.XAxis, enable=True)
        self.plot.setXRange(0, 30, padding=0)
