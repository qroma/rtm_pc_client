"""Display sampled scan points and their IDW-interpolated thermogram."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from rtm_client.core.models import ScanPoint
from rtm_client.core.spatial import interpolate_grid


class ThermogramWidget(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._points: list[ScanPoint] = []
        self.plot = pg.PlotWidget(title="Spatial temperature scan")
        self.plot.setLabel("bottom", "X", units="mm")
        self.plot.setLabel("left", "Y", units="mm")
        self._image = pg.ImageItem()
        self.plot.addItem(self._image)
        self._scatter = pg.ScatterPlotItem(size=8, brush=pg.mkBrush("#ffffff"))
        self.plot.addItem(self._scatter)
        layout = QVBoxLayout(self)
        layout.addWidget(self.plot)

    def set_scan_points(self, points: list[ScanPoint], grid_step_mm: float = 2.0) -> None:
        if grid_step_mm <= 0:
            raise ValueError("grid_step_mm must be positive")
        self._points = list(points)
        if not self._points:
            self._image.clear()
            self._scatter.setData([])
            return
        xs = np.asarray([point.x_mm for point in self._points], dtype=np.float64)
        ys = np.asarray([point.y_mm for point in self._points], dtype=np.float64)
        x_grid = np.arange(xs.min(), xs.max() + grid_step_mm, grid_step_mm)
        y_grid = np.arange(ys.min(), ys.max() + grid_step_mm, grid_step_mm)
        surface = interpolate_grid(self._points, x_grid, y_grid)
        self._image.setImage(surface, autoLevels=True)
        self._image.setRect(
            QRectF(
                float(x_grid[0]),
                float(y_grid[0]),
                float(grid_step_mm * max(len(x_grid) - 1, 1)),
                float(grid_step_mm * max(len(y_grid) - 1, 1)),
            )
        )
        self._scatter.setData(
            [{"pos": (point.x_mm, point.y_mm)} for point in self._points]
        )
