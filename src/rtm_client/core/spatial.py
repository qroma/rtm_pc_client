"""IDW scan interpolation and a one-sided Neyman-Pearson anomaly test."""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Iterable

import numpy as np

from .models import ScanPoint


def idw_interpolate(
    points: Iterable[ScanPoint],
    x_mm: float,
    y_mm: float,
    power: float = 2.0,
) -> float:
    """Interpolate a temperature at one coordinate using inverse-distance weights."""
    data = list(points)
    if not data:
        raise ValueError("At least one scan point is required")
    if not math.isfinite(power) or power <= 0:
        raise ValueError("power must be finite and positive")
    if not math.isfinite(x_mm) or not math.isfinite(y_mm):
        raise ValueError("Coordinates must be finite")

    coordinates = np.asarray(
        [(point.x_mm, point.y_mm) for point in data], dtype=np.float64
    )
    temperatures = np.asarray(
        [point.temperature_celsius for point in data], dtype=np.float64
    )
    if not np.isfinite(coordinates).all() or not np.isfinite(temperatures).all():
        raise ValueError("Scan points must contain finite values")
    distances = np.hypot(coordinates[:, 0] - x_mm, coordinates[:, 1] - y_mm)
    exact = distances == 0
    if exact.any():
        return float(np.mean(temperatures[exact], dtype=np.float64))
    weights = np.power(distances, -power, dtype=np.float64)
    return float(np.dot(weights, temperatures) / np.sum(weights, dtype=np.float64))


def interpolate_grid(
    points: Iterable[ScanPoint],
    x_coordinates_mm: Iterable[float],
    y_coordinates_mm: Iterable[float],
    power: float = 2.0,
) -> np.ndarray:
    """Return a float64 IDW surface with rows corresponding to y coordinates."""
    data = list(points)
    xs = np.asarray(list(x_coordinates_mm), dtype=np.float64)
    ys = np.asarray(list(y_coordinates_mm), dtype=np.float64)
    if xs.ndim != 1 or ys.ndim != 1 or not xs.size or not ys.size:
        raise ValueError("Grid axes must be non-empty one-dimensional sequences")
    return np.asarray(
        [[idw_interpolate(data, x, y, power) for x in xs] for y in ys],
        dtype=np.float64,
    )


def neyman_pearson_threshold(
    background_mean: float,
    background_std: float,
    false_alarm_probability: float = 0.01,
) -> float:
    """Return an upper-tail Gaussian threshold for the requested false alarm rate."""
    if not math.isfinite(background_mean):
        raise ValueError("background_mean must be finite")
    if not math.isfinite(background_std) or background_std <= 0:
        raise ValueError("background_std must be finite and positive")
    if not 0 < false_alarm_probability < 1:
        raise ValueError("false_alarm_probability must be between zero and one")
    quantile = NormalDist().inv_cdf(1.0 - false_alarm_probability)
    return background_mean + quantile * background_std


def neyman_pearson_detect(
    value: float,
    background_mean: float,
    background_std: float,
    false_alarm_probability: float = 0.01,
) -> bool:
    """Test whether one value exceeds the Gaussian background threshold."""
    if not math.isfinite(value):
        raise ValueError("value must be finite")
    return value > neyman_pearson_threshold(
        background_mean, background_std, false_alarm_probability
    )
