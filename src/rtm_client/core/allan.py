"""Float64 overlapping Allan deviation with approximate confidence intervals."""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from typing import Iterable

import numpy as np
from scipy.stats import chi2


@dataclass(frozen=True, slots=True)
class AllanPoint:
    tau_seconds: float
    deviation: float
    confidence_low: float
    confidence_high: float
    degrees_of_freedom: float


def allan_deviation(
    samples: Iterable[float],
    sample_period_seconds: float = 0.1,
    confidence: float = 0.95,
) -> list[AllanPoint]:
    """Compute overlapping Allan deviation and chi-square confidence bounds.

    The degrees of freedom use a conservative block-count approximation; the
    intervals should be treated as estimates for finite, correlated records.
    """
    values = np.asarray(list(samples), dtype=np.float64)
    if values.ndim != 1 or values.size < 3:
        raise ValueError("At least three one-dimensional samples are required")
    if not np.isfinite(values).all():
        raise ValueError("Samples must be finite")
    if not np.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
        raise ValueError("sample_period_seconds must be finite and positive")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between zero and one")

    cumulative = np.concatenate((np.zeros(1, dtype=np.float64), np.cumsum(values)))
    results: list[AllanPoint] = []
    for averaging_factor in (1, 2, 4, 8, 16, 32):
        if 2 * averaging_factor >= values.size:
            break
        first = (
            cumulative[averaging_factor:-averaging_factor]
            - cumulative[:-2 * averaging_factor]
        )
        second = (
            cumulative[2 * averaging_factor:] - cumulative[averaging_factor:-averaging_factor]
        )
        differences = (second - first) / averaging_factor
        variance = float(np.mean(np.square(differences, dtype=np.float64)) / 2.0)
        deviation = sqrt(max(variance, 0.0))
        dof = max(1.0, float(values.size // averaging_factor - 1))
        tail = (1.0 - confidence) / 2.0
        lower = sqrt(dof * variance / chi2.ppf(1.0 - tail, dof))
        upper = sqrt(dof * variance / chi2.ppf(tail, dof))
        results.append(
            AllanPoint(
                tau_seconds=averaging_factor * sample_period_seconds,
                deviation=deviation,
                confidence_low=float(lower),
                confidence_high=float(upper),
                degrees_of_freedom=dof,
            )
        )
    return results
