"""Live plot of raw and retrospectively corrected temperature readings."""

from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtWidgets import QWidget

from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class LivePlotWidget(QWidget):
    def __init__(self, parent: QWidget | None = None, capacity: int = 600):
        super().__init__(parent)
        self._raw: deque[tuple[int, float]] = deque(maxlen=capacity)
        self._corrected: deque[tuple[int, float]] = deque(maxlen=capacity)
        self.plot = pg.PlotWidget(title="Live antenna temperature")
        self.plot.setLabel("bottom", "Time", units="s")
        self.plot.setLabel("left", "Temperature", units="°C")
        self._raw_curve = self.plot.plot(name="Raw", pen=pg.mkPen("#4da3ff", width=2))
        self._corrected_curve = self.plot.plot(
            name="RTM_COR", pen=pg.mkPen("#ff9f43", width=2)
        )
        self.plot.addLegend()
        from PyQt6.QtWidgets import QVBoxLayout

        layout = QVBoxLayout(self)
        layout.addWidget(self.plot)

    def add_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        if isinstance(frame, TelemetryFrame):
            self._raw.append((frame.timestamp_ms, frame.t_a_celsius))
        else:
            self._corrected.append((frame.timestamp_ms, frame.t_a_interp_celsius))
        self._update_curves()

    def _update_curves(self) -> None:
        if self._raw:
            origin = self._raw[0][0]
            self._raw_curve.setData(
                [(item[0] - origin) / 1000 for item in self._raw],
                [item[1] for item in self._raw],
            )
        if self._corrected:
            origin = self._corrected[0][0]
            self._corrected_curve.setData(
                [(item[0] - origin) / 1000 for item in self._corrected],
                [item[1] for item in self._corrected],
            )
