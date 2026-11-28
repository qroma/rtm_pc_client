"""STM32 telemetry simulator with white noise and Ornstein-Uhlenbeck drift."""

from __future__ import annotations

import math
import random
import time

from PyQt6.QtCore import QThread, pyqtSignal

from rtm_client.core.models import CorrectionFrame, TelemetryFrame


class MockWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)

    def __init__(self, sample_period_seconds: float = 0.1, seed: int | None = None):
        super().__init__()
        if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
            raise ValueError("sample_period_seconds must be finite and positive")
        self.sample_period_seconds = sample_period_seconds
        self._random = random.Random(seed)
        self._drift = 0.0

    def run(self) -> None:
        counter = 0
        start = time.monotonic()
        next_correction = 10
        while not self.isInterruptionRequested():
            counter += 1
            timestamp_ms = int((time.monotonic() - start) * 1000)
            self._drift += -0.02 * self._drift + 0.015 * self._random.gauss(0, 1)
            noise = self._random.gauss(0, 0.03)
            temperature = 30.0 + self._drift + noise
            self.frame_received.emit(
                TelemetryFrame(
                    frame_counter=counter,
                    timestamp_ms=timestamp_ms,
                    mode=1,
                    is_ready=True,
                    v_ant_mv=1500.0 + noise,
                    v_et_mv=1498.0,
                    dv_cor_mv=2.0 + noise,
                    t_a_celsius=temperature,
                    t_et_celsius=25.0,
                    kappa_curr=1.0,
                    tau_opt_sec=0.8,
                    sigma_t_opt=0.1,
                )
            )
            if counter == next_correction:
                for offset in range(5):
                    self.frame_received.emit(
                        CorrectionFrame(
                            timestamp_ms=max(0, timestamp_ms - (4 - offset) * 100),
                            dv_interp=1.9 + noise,
                            t_a_interp_celsius=29.9 + self._drift,
                            k_interp=1.0,
                        )
                    )
                next_correction += 100
            self.msleep(max(1, round(self.sample_period_seconds * 1000)))

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)
