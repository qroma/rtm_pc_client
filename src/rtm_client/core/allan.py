"""Float64 overlapping Allan deviation with dynamic octaves and MCU verification."""

from __future__ import annotations

from dataclasses import dataclass
import math
from math import sqrt
from typing import Iterable, Sequence

import numpy as np
from scipy.stats import chi2


@dataclass(frozen=True, slots=True)
class AllanPoint:
    tau_seconds: float
    deviation: float
    confidence_low: float
    confidence_high: float
    degrees_of_freedom: float


@dataclass(frozen=True, slots=True)
class AllanOptimum:
    tau_opt_seconds: float
    sigma_t_opt: float
    is_ready: bool
    allowed_error_celsius: float


@dataclass(frozen=True, slots=True)
class AllanComparison:
    pc_tau_opt_seconds: float
    pc_sigma_t_opt: float
    mcu_tau_opt_seconds: float
    mcu_sigma_t_opt: float
    tau_ratio: float
    sigma_abs_diff: float


def allan_deviation(
    samples: Iterable[float],
    sample_period_seconds: float = 0.1,
    confidence: float = 0.95,
    min_blocks: int = 8,
    max_averaging_factor: int | None = None,
) -> list[AllanPoint]:
    """Compute overlapping Allan deviation on float64 samples across dynamic octaves.

    Uses octave factors m = 1, 2, 4, ... up to floor(N / min_blocks), matching
    the statistical reliability constraint (m_max <= N / 8..10) from Section 2.3.5.
    """
    values = np.asarray(list(samples), dtype=np.float64)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("At least three one-dimensional samples are required")
    if not np.isfinite(values).all():
        raise ValueError("Samples must be finite")
    if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
        raise ValueError("sample_period_seconds must be finite and positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")
    if min_blocks < 2:
        raise ValueError("min_blocks must be at least 2")
    if max_averaging_factor is not None and max_averaging_factor < 1:
        raise ValueError("max_averaging_factor must be at least 1")

    upper_m = max(1, values.size // min_blocks)
    if max_averaging_factor is not None:
        upper_m = min(upper_m, max_averaging_factor)

    cumulative = np.concatenate((np.zeros(1, dtype=np.float64), np.cumsum(values)))
    results: list[AllanPoint] = []
    tail = (1.0 - confidence) / 2.0

    averaging_factor = 1
    while averaging_factor <= upper_m and 2 * averaging_factor < values.size:
        first = (
            cumulative[averaging_factor:-averaging_factor]
            - cumulative[:-2 * averaging_factor]
        )
        second = (
            cumulative[2 * averaging_factor:]
            - cumulative[averaging_factor:-averaging_factor]
        )
        differences = (second - first) / averaging_factor
        variance = float(np.mean(np.square(differences, dtype=np.float64)) / 2.0)
        deviation = sqrt(max(variance, 0.0))

        dof = max(1.0, float(values.size // averaging_factor - 1))
        if variance <= 0.0:
            lower = 0.0
            upper = 0.0
        else:
            lower = sqrt(dof * variance / float(chi2.ppf(1.0 - tail, dof)))
            upper = sqrt(dof * variance / float(chi2.ppf(tail, dof)))

        results.append(
            AllanPoint(
                tau_seconds=averaging_factor * sample_period_seconds,
                deviation=deviation,
                confidence_low=float(lower),
                confidence_high=float(upper),
                degrees_of_freedom=dof,
            )
        )
        averaging_factor *= 2

    return results


def find_allan_optimum(
    points: Sequence[AllanPoint],
    allowed_error_celsius: float = 0.2,
) -> AllanOptimum:
    """Locate the global minimum of sigma_T(tau) and evaluate readiness."""
    if not points:
        raise ValueError("At least one AllanPoint is required")
    if not math.isfinite(allowed_error_celsius) or allowed_error_celsius <= 0:
        raise ValueError("allowed_error_celsius must be finite and positive")

    best = min(points, key=lambda item: item.deviation)
    return AllanOptimum(
        tau_opt_seconds=best.tau_seconds,
        sigma_t_opt=best.deviation,
        is_ready=best.deviation <= allowed_error_celsius,
        allowed_error_celsius=allowed_error_celsius,
    )


def compare_with_mcu(
    pc_optimum: AllanOptimum,
    mcu_tau_opt_seconds: float,
    mcu_sigma_t_opt: float,
) -> AllanComparison:
    """Compare float64 PC Allan estimate against values reported by STM32."""
    if not math.isfinite(mcu_tau_opt_seconds) or mcu_tau_opt_seconds <= 0:
        raise ValueError("mcu_tau_opt_seconds must be finite and positive")
    if not math.isfinite(mcu_sigma_t_opt) or mcu_sigma_t_opt < 0:
        raise ValueError("mcu_sigma_t_opt must be finite and non-negative")

    return AllanComparison(
        pc_tau_opt_seconds=pc_optimum.tau_opt_seconds,
        pc_sigma_t_opt=pc_optimum.sigma_t_opt,
        mcu_tau_opt_seconds=mcu_tau_opt_seconds,
        mcu_sigma_t_opt=mcu_sigma_t_opt,
        tau_ratio=pc_optimum.tau_opt_seconds / mcu_tau_opt_seconds,
        sigma_abs_diff=abs(pc_optimum.sigma_t_opt - mcu_sigma_t_opt),
    )