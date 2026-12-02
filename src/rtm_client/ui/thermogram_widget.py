"""2D IDW thermogram with colorbar, isotherms, anomaly markers, and interactive scan grid."""

from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QRectF, pyqtSignal
from PyQt6.QtGui import QTransform
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from rtm_client.core.models import ScanPoint
from rtm_client.core.spatial import AnomalyCluster, interpolate_grid


class ThermogramWidget(QWidget):
    cell_selected = pyqtSignal(float, float)

    def __init__(
        self,
        parent: QWidget | None = None,
        isotherm_step_celsius: float = 0.2,
        snap_step_mm: float = 10.0,
    ) -> None:
        super().__init__(parent)
        self._points: list[ScanPoint] = []
        self._clusters: list[AnomalyCluster] = []
        self._isotherm_step = isotherm_step_celsius
        self._snap_step_mm = snap_step_mm
        self._isocurves: list[pg.IsocurveItem] = []
        self._cluster_labels: list[pg.TextItem] = []

        self._graphics = pg.GraphicsLayoutWidget()
        self.plot: pg.PlotItem = self._graphics.addPlot(title="2D IDW Thermogram")
        self.plot.setLabel("bottom", "X", units="mm")
        self.plot.setLabel("left", "Y", units="mm")
        self.plot.setAspectLocked(True)
        self.plot.showGrid(x=True, y=True, alpha=0.25)

        self._image = pg.ImageItem()
        self.plot.addItem(self._image)

        cmap = pg.colormap.get("turbo")
        self._colorbar = pg.ColorBarItem(
            values=(34.0, 38.0),
            colorMap=cmap,
            label="Temperature (°C)",
            interactive=False,
        )
        self._colorbar.setImageItem(self._image, insert_in=self.plot)

        # Measured scan points
        self._scatter = pg.ScatterPlotItem(
            size=9,
            brush=pg.mkBrush("#ffffff"),
            pen=pg.mkPen("#111111", width=1.2),
        )
        self.plot.addItem(self._scatter)

        # Highlighted points belonging to detected anomaly clusters
        self._anomaly_scatter = pg.ScatterPlotItem(
            size=14,
            brush=pg.mkBrush(255, 50, 50, 80),
            pen=pg.mkPen("#ff2e2e", width=2.5),
            symbol="o",
        )
        self.plot.addItem(self._anomaly_scatter)

        # Active target cell selected by operator click
        self._selected_marker = pg.ScatterPlotItem(
            size=16,
            brush=pg.mkBrush(255, 230, 0, 90),
            pen=pg.mkPen("#ffe600", width=2.2),
            symbol="+",
        )
        self.plot.addItem(self._selected_marker)

        self.plot.scene().sigMouseClicked.connect(self._on_plot_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._graphics)

    def set_snap_step_mm(self, step_mm: float) -> None:
        if step_mm <= 0:
            raise ValueError("step_mm must be positive")
        self._snap_step_mm = step_mm

    def set_selected_cell(self, x_mm: float, y_mm: float) -> None:
        """Highlight the active scan grid coordinate."""
        self._selected_marker.setData([{"pos": (x_mm, y_mm)}])

    def _on_plot_clicked(self, event) -> None:
        if not self.plot.sceneBoundingRect().contains(event.scenePos()):
            return
        mouse_point = self.plot.vb.mapSceneToView(event.scenePos())
        step = self._snap_step_mm
        snapped_x = round(mouse_point.x() / step) * step
        snapped_y = round(mouse_point.y() / step) * step
        self.set_selected_cell(snapped_x, snapped_y)
        self.cell_selected.emit(float(snapped_x), float(snapped_y))

    def _clear_overlays(self) -> None:
        for curve in self._isocurves:
            self.plot.removeItem(curve)
        self._isocurves.clear()

        for label in self._cluster_labels:
            self.plot.removeItem(label)
        self._cluster_labels.clear()

    def set_scan_points(
        self,
        points: list[ScanPoint],
        grid_step_mm: float = 2.0,
        clusters: list[AnomalyCluster] | None = None,
    ) -> None:
        """Render IDW surface, isotherms, measured points, and anomaly clusters."""
        if grid_step_mm <= 0:
            raise ValueError("grid_step_mm must be positive")

        self._points = list(points)
        self._clusters = list(clusters) if clusters else []
        self._clear_overlays()

        if not self._points:
            self._image.clear()
            self._scatter.setData([])
            self._anomaly_scatter.setData([])
            return

        xs = np.asarray([p.x_mm for p in self._points], dtype=np.float64)
        ys = np.asarray([p.y_mm for p in self._points], dtype=np.float64)
        temps = np.asarray([p.temperature_celsius for p in self._points], dtype=np.float64)

        self._scatter.setData(
            [{"pos": (p.x_mm, p.y_mm)} for p in self._points]
        )

        # Render IDW surface only when points span a 2D area
        x_span = float(xs.max() - xs.min())
        y_span = float(ys.max() - ys.min())
        if x_span > 0.0 and y_span > 0.0:
            x_grid = np.arange(xs.min(), xs.max() + grid_step_mm * 0.5, grid_step_mm)
            y_grid = np.arange(ys.min(), ys.max() + grid_step_mm * 0.5, grid_step_mm)
            surface = interpolate_grid(self._points, x_grid, y_grid)  # shape (ny, nx)
            surface_xy = surface.T  # transpose to (nx, ny) for PyQtGraph ImageItem

            t_min = float(np.min(surface_xy))
            t_max = float(np.max(surface_xy))
            if t_max - t_min < 0.1:
                t_min -= 0.05
                t_max += 0.05

            self._image.setImage(surface_xy, autoLevels=False, levels=(t_min, t_max))
            self._image.setRect(
                QRectF(
                    float(x_grid[0]),
                    float(y_grid[0]),
                    float(x_grid[-1] - x_grid[0]),
                    float(y_grid[-1] - y_grid[0]),
                )
            )
            self._colorbar.setLevels((t_min, t_max))
            self._draw_isotherms(surface_xy, x_grid, y_grid, t_min, t_max)
        else:
            self._image.clear()

        self._draw_anomalies()

    def _draw_isotherms(
        self,
        surface_xy: np.ndarray,
        x_grid: np.ndarray,
        y_grid: np.ndarray,
        t_min: float,
        t_max: float,
    ) -> None:
        step = self._isotherm_step
        if step <= 0 or (t_max - t_min) < step:
            return

        levels = np.arange(
            np.ceil(t_min / step) * step,
            t_max,
            step,
            dtype=np.float64,
        )
        # Cap contour count to keep rendering responsive on large gradients
        if levels.size > 25:
            levels = np.linspace(t_min, t_max, 15)[1:-1]

        dx = (x_grid[-1] - x_grid[0]) / max(len(x_grid) - 1, 1)
        dy = (y_grid[-1] - y_grid[0]) / max(len(y_grid) - 1, 1)
        transform = QTransform()
        transform.translate(float(x_grid[0]), float(y_grid[0]))
        transform.scale(float(dx), float(dy))

        pen = pg.mkPen(color=(20, 20, 20, 170), width=1.0)
        for level in levels:
            curve = pg.IsocurveItem(data=surface_xy, level=float(level), pen=pen)
            curve.setTransform(transform)
            self.plot.addItem(curve)
            self._isocurves.append(curve)

    def _draw_anomalies(self) -> None:
        if not self._clusters:
            self._anomaly_scatter.setData([])
            return

        anomaly_spots = []
        for cluster in self._clusters:
            for pt in cluster.points:
                anomaly_spots.append({"pos": (pt.x_mm, pt.y_mm)})

            res = cluster.test_result
            label = pg.TextItem(
                text=(
                    f"A{cluster.cluster_id}: +{res.contrast_celsius:.2f}°C "
                    f"(N={res.cluster_size}, Pd≈{res.detection_probability:.2f})"
                ),
                color="#ffffff",
                fill=pg.mkBrush(180, 20, 20, 190),
                anchor=(0.5, 1.2),
            )
            label.setPos(cluster.centroid_x_mm, cluster.centroid_y_mm)
            self.plot.addItem(label)
            self._cluster_labels.append(label)

        self._anomaly_scatter.setData(anomaly_spots)