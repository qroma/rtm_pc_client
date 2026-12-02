"""IDW scan interpolation and spatial-cluster Neyman-Pearson anomaly detection."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from statistics import NormalDist
from typing import Iterable

import numpy as np

from .models import ScanPoint


@dataclass(frozen=True, slots=True)
class ClusterTestResult:
    cluster_size: int
    mean_temperature_celsius: float
    background_mean_celsius: float
    contrast_celsius: float
    sigma_eff_celsius: float
    snr_eff: float
    threshold_celsius: float
    detection_probability: float
    is_anomaly: bool


@dataclass(frozen=True, slots=True)
class AnomalyCluster:
    cluster_id: int
    points: tuple[ScanPoint, ...]
    centroid_x_mm: float
    centroid_y_mm: float
    peak_temperature_celsius: float
    test_result: ClusterTestResult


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
        [[idw_interpolate(data, float(x), float(y), power) for x in xs] for y in ys],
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


def neyman_pearson_cluster_test(
    cluster_mean: float,
    background_mean: float,
    sigma_t: float,
    cluster_size: int,
    false_alarm_probability: float = 0.01,
) -> ClusterTestResult:
    """Evaluate the spatial-cluster Neyman-Pearson criterion (eq. 2.13-2.15).

    Reduces uncorrelated fluctuation noise as sigma_eff = sigma_t / sqrt(N),
    computes SNR_eff and true positive probability P_d = Q(z_th - SNR_eff).
    """
    if not all(math.isfinite(v) for v in (cluster_mean, background_mean, sigma_t)):
        raise ValueError("Temperature and noise inputs must be finite")
    if sigma_t <= 0:
        raise ValueError("sigma_t must be positive")
    if cluster_size < 1:
        raise ValueError("cluster_size must be at least 1")
    if not 0 < false_alarm_probability < 1:
        raise ValueError("false_alarm_probability must be between zero and one")

    normal = NormalDist()
    z_th = normal.inv_cdf(1.0 - false_alarm_probability)
    sigma_eff = sigma_t / math.sqrt(cluster_size)
    contrast = cluster_mean - background_mean
    snr_eff = contrast / sigma_eff
    threshold_celsius = background_mean + z_th * sigma_eff
    # Q(x) = 1 - Phi(x) = Phi(-x) -> Q(z_th - snr_eff) = Phi(snr_eff - z_th)
    detection_probability = normal.cdf(snr_eff - z_th)

    return ClusterTestResult(
        cluster_size=cluster_size,
        mean_temperature_celsius=cluster_mean,
        background_mean_celsius=background_mean,
        contrast_celsius=contrast,
        sigma_eff_celsius=sigma_eff,
        snr_eff=snr_eff,
        threshold_celsius=threshold_celsius,
        detection_probability=detection_probability,
        is_anomaly=cluster_mean > threshold_celsius,
    )


def detect_anomaly_clusters(
    points: Iterable[ScanPoint],
    sigma_t: float,
    background_mean: float | None = None,
    neighbor_radius_mm: float = 15.0,
    false_alarm_probability: float = 0.01,
    candidate_z_score: float = 1.0,
    min_cluster_size: int = 1,
) -> list[AnomalyCluster]:
    """Group spatially adjacent elevated scan points and test each cluster.

    Parameters
    ----------
    points : Iterable[ScanPoint]
        Measured scan points (e.g., on a 10 mm grid).
    sigma_t : float
        Current Allan fluctuation sensitivity sigma_T(tau_opt) in Celsius.
    background_mean : float | None
        Reference background temperature. Defaults to the median of all points.
    neighbor_radius_mm : float
        Maximum distance between adjacent points in one cluster (15 mm covers
        8-connectivity on a 10 mm scan grid).
    false_alarm_probability : float
        Target false-alarm rate P_fa (default 1e-2).
    candidate_z_score : float
        Per-point pre-selection threshold in units of sigma_t above background.
    min_cluster_size : int
        Minimum number of points required to report an anomaly cluster.
    """
    data = list(points)
    if not data:
        return []
    if not math.isfinite(sigma_t) or sigma_t <= 0:
        raise ValueError("sigma_t must be finite and positive")
    if not math.isfinite(neighbor_radius_mm) or neighbor_radius_mm <= 0:
        raise ValueError("neighbor_radius_mm must be finite and positive")
    if not math.isfinite(candidate_z_score) or candidate_z_score < 0:
        raise ValueError("candidate_z_score must be finite and non-negative")
    if min_cluster_size < 1:
        raise ValueError("min_cluster_size must be at least 1")

    temps = np.asarray([p.temperature_celsius for p in data], dtype=np.float64)
    if not np.isfinite(temps).all():
        raise ValueError("Scan point temperatures must be finite")

    coords = np.asarray([(p.x_mm, p.y_mm) for p in data], dtype=np.float64)
    if not np.isfinite(coords).all():
        raise ValueError("Scan point coordinates must be finite")

    bg_mean = float(np.median(temps)) if background_mean is None else float(background_mean)
    if not math.isfinite(bg_mean):
        raise ValueError("background_mean must be finite")

    candidate_threshold = bg_mean + candidate_z_score * sigma_t
    candidates = [p for p in data if p.temperature_celsius >= candidate_threshold]
    if not candidates:
        return []

    visited = [False] * len(candidates)
    anomalies: list[AnomalyCluster] = []
    cluster_id = 0

    for start_idx in range(len(candidates)):
        if visited[start_idx]:
            continue
        queue: deque[int] = deque([start_idx])
        visited[start_idx] = True
        members: list[ScanPoint] = []

        while queue:
            idx = queue.popleft()
            current = candidates[idx]
            members.append(current)
            for other_idx, other in enumerate(candidates):
                if visited[other_idx]:
                    continue
                if math.hypot(current.x_mm - other.x_mm, current.y_mm - other.y_mm) <= neighbor_radius_mm:
                    visited[other_idx] = True
                    queue.append(other_idx)

        if len(members) < min_cluster_size:
            continue

        member_temps = [p.temperature_celsius for p in members]
        mean_temp = float(np.mean(member_temps, dtype=np.float64))
        result = neyman_pearson_cluster_test(
            cluster_mean=mean_temp,
            background_mean=bg_mean,
            sigma_t=sigma_t,
            cluster_size=len(members),
            false_alarm_probability=false_alarm_probability,
        )
        if result.is_anomaly:
            cluster_id += 1
            anomalies.append(
                AnomalyCluster(
                    cluster_id=cluster_id,
                    points=tuple(members),
                    centroid_x_mm=float(np.mean([p.x_mm for p in members], dtype=np.float64)),
                    centroid_y_mm=float(np.mean([p.y_mm for p in members], dtype=np.float64)),
                    peak_temperature_celsius=max(member_temps),
                    test_result=result,
                )
            )

    anomalies.sort(key=lambda item: item.test_result.snr_eff, reverse=True)
    return anomalies