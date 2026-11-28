"""Detector scale calibration and antenna reflection correction."""

from __future__ import annotations

import math


def calibrate_k_cal(
    voltage_low: float,
    temperature_low_celsius: float,
    voltage_high: float,
    temperature_high_celsius: float,
) -> float:
    """Calculate the detector scale from two known temperature/voltage points."""
    values = (voltage_low, temperature_low_celsius, voltage_high, temperature_high_celsius)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Calibration inputs must be finite")
    delta_temperature = temperature_high_celsius - temperature_low_celsius
    if delta_temperature == 0:
        raise ValueError("Calibration temperatures must be distinct")
    k_cal = (voltage_high - voltage_low) / delta_temperature
    if k_cal <= 0:
        raise ValueError("Calibration points must produce a positive k_cal")
    return k_cal


def antenna_temperature(
    dv_corrected: float,
    reference_temperature_celsius: float,
    k_cal: float,
) -> float:
    """Convert compensated linear signal to primary antenna temperature."""
    if not all(math.isfinite(value) for value in (
        dv_corrected, reference_temperature_celsius, k_cal
    )):
        raise ValueError("Temperature inputs must be finite")
    if k_cal <= 0:
        raise ValueError("k_cal must be positive")
    return reference_temperature_celsius + dv_corrected / k_cal


def correct_reflection(
    measured_temperature_celsius: float,
    gamma_squared: float,
    reverse_temperature_celsius: float,
) -> float:
    """Undo the two-temperature reflection mixture for |Γ|² in [0, 1)."""
    if not all(math.isfinite(value) for value in (
        measured_temperature_celsius, gamma_squared, reverse_temperature_celsius
    )):
        raise ValueError("Reflection-correction inputs must be finite")
    if not 0 <= gamma_squared < 1:
        raise ValueError("gamma_squared must be in [0, 1)")
    return (
        measured_temperature_celsius - gamma_squared * reverse_temperature_celsius
    ) / (1.0 - gamma_squared)
