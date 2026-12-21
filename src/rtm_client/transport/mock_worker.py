"""STM32 telemetry simulator with OU switch drift, CMD handling, and CRC-16 roundtrip."""

from __future__ import annotations

from collections import deque
import math
from queue import Empty, Queue
import random
import time

from PyQt6.QtCore import QThread, pyqtSignal

from rtm_client.core.models import CorrectionFrame, TelemetryFrame
from rtm_client.core.protocol import (
    FrameProtocolError,
    LinkDiagnostics,
    encode_correction_frame,
    encode_telemetry_frame,
    parse_frame,
)


class MockWorker(QThread):
    frame_received = pyqtSignal(object)
    error_occurred = pyqtSignal(str)
    status_message = pyqtSignal(str)
    connection_changed = pyqtSignal(bool)
    diagnostics_updated = pyqtSignal(dict)

    def __init__(
        self,
        sample_period_seconds: float = 0.1,
        seed: int | None = None,
        target_temp_celsius: float = 36.6,
        t_et_celsius: float = 25.0,
        k_cal: float = 2.33,
        allowed_error_celsius: float = 0.2,
    ) -> None:
        super().__init__()
        if not math.isfinite(sample_period_seconds) or sample_period_seconds <= 0:
            raise ValueError("sample_period_seconds must be finite and positive")
        self.sample_period_seconds = sample_period_seconds
        self._random = random.Random(seed)
        self._commands: Queue[str] = Queue()
        self.diagnostics = LinkDiagnostics()

        self.target_temp_celsius = target_temp_celsius
        self.t_et_celsius = t_et_celsius
        self.k_cal = k_cal
        self.allowed_error_celsius = allowed_error_celsius
        self._measuring = True
        self._frame_counter = 0

        # Ornstein-Uhlenbeck drift model for switch asymmetry kappa(t)
        self._kappa_nom = 1.047
        self._kappa_true = self._kappa_nom
        self._kappa_prev = self._kappa_nom
        self._kappa_curr = self._kappa_nom
        self._tau_corr_s = 110.0
        self._sigma_ou = 0.004

        # Decimated 10 Hz ring buffer (up to 30 s = 300 frames) for piecewise-linear interpolation
        self._history: deque[tuple[int, float, float, float]] = deque(maxlen=300)

    def send_command(self, command: str) -> None:
        """Queue a firmware command identical to the SerialWorker interface."""
        if not command.endswith("\n"):
            raise ValueError("Commands must end with a newline")
        self._commands.put(command)

    def set_simulated_temperature(self, temp_celsius: float) -> None:
        """Adjust simulated target temperature (e.g., over phantom hotspot)."""
        if not math.isfinite(temp_celsius):
            raise ValueError("temp_celsius must be finite")
        self.target_temp_celsius = temp_celsius

    def _emit_wire_frame(self, frame: TelemetryFrame | CorrectionFrame) -> None:
        raw = (
            encode_telemetry_frame(frame)
            if isinstance(frame, TelemetryFrame)
            else encode_correction_frame(frame)
        )
        try:
            parsed = parse_frame(raw)
        except FrameProtocolError as exc:
            self.diagnostics.register_error()
            self.diagnostics_updated.emit(self.diagnostics.snapshot())
            self.error_occurred.emit(str(exc))
            return

        self.diagnostics.register_frame(parsed)
        self.diagnostics_updated.emit(self.diagnostics.snapshot())
        self.frame_received.emit(parsed)

    def step_sample(self, timestamp_ms: int, elapsed_seconds: float) -> TelemetryFrame:
        """Generate one live 10 Hz sample (usable both in run() and unit tests)."""
        dt = self.sample_period_seconds
        decay = math.exp(-dt / self._tau_corr_s)
        ou_step = self._sigma_ou * math.sqrt(max(0.0, 1.0 - decay**2)) * self._random.gauss(0.0, 1.0)
        self._kappa_true = (
            self._kappa_nom + (self._kappa_true - self._kappa_nom) * decay + ou_step
        )

        # Linearized signal model matching equations (2.18)-(2.24)
        p_et = self.t_et_celsius + 273.15
        p_ant = self.target_temp_celsius + 273.15
        white_noise_k = self._random.gauss(0.0, 0.085)

        v_et_linear = p_et * self.k_cal
        v_ant_linear = (self._kappa_true * p_ant + white_noise_k) * self.k_cal

        dv_cor = v_ant_linear / self._kappa_curr - v_et_linear
        t_a = self.t_et_celsius + dv_cor / self.k_cal

        # Approximate ADL5902 detector voltage for display (mV)
        v_et_mv = 1500.0
        v_ant_mv = v_et_mv + dv_cor * 0.25

        warmed_up = elapsed_seconds >= 2.0
        sigma_t = 0.095 if warmed_up else 0.26
        tau_opt = 0.64 if warmed_up else 0.16
        is_ready = self._measuring and (sigma_t <= self.allowed_error_celsius)

        self._frame_counter += 1
        if self._measuring:
            self._history.append((timestamp_ms, v_ant_linear, v_et_linear, self.t_et_celsius))

        return TelemetryFrame(
            frame_counter=self._frame_counter,
            timestamp_ms=timestamp_ms,
            mode=1 if self._measuring else 0,
            is_ready=is_ready,
            v_ant_mv=v_ant_mv,
            v_et_mv=v_et_mv,
            dv_cor_mv=dv_cor,
            t_a_celsius=t_a,
            t_et_celsius=self.t_et_celsius,
            kappa_curr=self._kappa_curr,
            tau_opt_sec=tau_opt,
            sigma_t_opt=sigma_t,
        )

    def handle_command(self, command: str) -> list[CorrectionFrame]:
        """Process one ASCII command and return any generated CorrectionFrames."""
        cmd = command.strip()
        if cmd == "CMD:START":
            self._measuring = True
            self.status_message.emit("[Mock] Measurement started")
            return []
        if cmd == "CMD:STOP":
            self._measuring = False
            self.status_message.emit("[Mock] Measurement stopped")
            return []
        if cmd == "CMD:RESET":
            self._history.clear()
            self._frame_counter = 0
            self.diagnostics.reset()
            self.diagnostics_updated.emit(self.diagnostics.snapshot())
            self.status_message.emit("[Mock] Study reset")
            return []
        if cmd == "CMD:CAL_ASYM":
            return self._calibrate_asymmetry()
        if cmd.startswith("CMD:KCAL="):
            try:
                value = float(cmd.split("=", 1)[1])
                if not math.isfinite(value) or not (0.01 < value < 1.0e6):
                    raise ValueError("Out of range")
                self.k_cal = value
                self.status_message.emit(f"[Mock] Updated k_cal = {self.k_cal:.6g}")
            except ValueError as exc:
                self.error_occurred.emit(f"[Mock] Invalid KCAL command: {exc}")
            return []
        if cmd.startswith("CMD:DTDOP="):
            try:
                value = float(cmd.split("=", 1)[1])
                if not math.isfinite(value) or not (0.01 < value <= 5.0):
                    raise ValueError("Out of range")
                self.allowed_error_celsius = value
                self.status_message.emit(
                    f"[Mock] Updated allowed error = {self.allowed_error_celsius:.3f} °C"
                )
            except ValueError as exc:
                self.error_occurred.emit(f"[Mock] Invalid DTDOP command: {exc}")
            return []

        self.error_occurred.emit(f"[Mock] Unknown command: {cmd}")
        return []

    def _calibrate_asymmetry(self) -> list[CorrectionFrame]:
        self._kappa_prev = self._kappa_curr
        self._kappa_curr = self._kappa_true + self._random.gauss(0.0, 0.0002)

        if not self._history:
            self.status_message.emit(
                f"[Mock] Asymmetry calibrated: kappa = {self._kappa_curr:.6f}"
            )
            return []

        items = list(self._history)
        self._history.clear()
        t_start = items[0][0]
        t_end = items[-1][0]
        span = max(t_end - t_start, 1)

        corrections: list[CorrectionFrame] = []
        for ts_ms, v_ant_lin, v_et_lin, t_et in items:
            alpha = (ts_ms - t_start) / span
            k_interp = self._kappa_prev + (self._kappa_curr - self._kappa_prev) * alpha
            dv_interp = v_ant_lin / k_interp - v_et_lin
            t_a_interp = t_et + dv_interp / self.k_cal
            corrections.append(
                CorrectionFrame(
                    timestamp_ms=ts_ms,
                    dv_interp=dv_interp,
                    t_a_interp_celsius=t_a_interp,
                    k_interp=k_interp,
                )
            )

        self.status_message.emit(
            f"[Mock] Asymmetry calibrated: kappa = {self._kappa_curr:.6f}, "
            f"flushed {len(corrections)} RTM_COR frames"
        )
        return corrections

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except Empty:
                return
            for cor_frame in self.handle_command(command):
                self._emit_wire_frame(cor_frame)

    def run(self) -> None:
        self.connection_changed.emit(True)
        self.status_message.emit("Connected to Mock STM32 simulator (10 Hz)")
        start = time.monotonic()

        while not self.isInterruptionRequested():
            self._drain_commands()
            elapsed = time.monotonic() - start
            timestamp_ms = int(elapsed * 1000)
            frame = self.step_sample(timestamp_ms=timestamp_ms, elapsed_seconds=elapsed)
            self._emit_wire_frame(frame)
            self.msleep(max(1, round(self.sample_period_seconds * 1000)))

        self.connection_changed.emit(False)
        self.status_message.emit("Mock STM32 simulator stopped")

    def stop(self) -> None:
        self.requestInterruption()
        if self.isRunning():
            self.wait(1500)

    def reset_diagnostics(self) -> None:
        """Clear mock diagnostics, history buffer, and frame counter."""
        self.diagnostics.reset()
        self._history.clear()
        self._frame_counter = 0
        self.diagnostics_updated.emit(self.diagnostics.snapshot())
