import csv

import numpy as np
import pytest

from rtm_client.core.allan import (
    allan_deviation,
    compare_with_mcu,
    find_allan_optimum,
)
from rtm_client.core.models import CorrectionFrame, ScanPoint, SessionData, TelemetryFrame
from rtm_client.core.protocol import (
    FrameProtocolError,
    LinkDiagnostics,
    command_calibrate_asymmetry,
    command_reset,
    command_set_allowed_error,
    command_set_k_cal,
    crc16_ccitt,
    encode_correction_frame,
    encode_telemetry_frame,
    parse_frame,
)
from rtm_client.core.spatial import (
    detect_anomaly_clusters,
    idw_interpolate,
    neyman_pearson_cluster_test,
    neyman_pearson_detect,
    neyman_pearson_threshold,
)
from rtm_client.core.storage import export_session_csv
from rtm_client.transport.mock_worker import MockWorker
from rtm_client.ui.main_window import _estimate_sample_period_s


def _frame(payload: str) -> str:
    return f"{payload}*{crc16_ccitt(payload.encode('ascii')):04X}\r\n"


def test_crc_matches_ccitt_false_check_value() -> None:
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_parse_firmware_telemetry_and_correction_frames() -> None:
    telemetry = parse_frame(_frame("$RTM,17,1200,1,1,100.0,99.0,2.0,27.5,25.0,1.02,0.8,0.1"))
    assert isinstance(telemetry, TelemetryFrame)
    assert telemetry.frame_counter == 17
    assert telemetry.is_ready is True
    assert telemetry.t_a_celsius == 27.5
    assert telemetry.rfi_rejected is False
    assert telemetry.rfi_reject_count == 0

    telemetry_with_rfi = parse_frame(
        _frame("$RTM,18,1300,1,1,100.0,99.0,2.0,27.5,25.0,1.02,0.8,0.1,1,4")
    )
    assert isinstance(telemetry_with_rfi, TelemetryFrame)
    assert telemetry_with_rfi.rfi_rejected is True
    assert telemetry_with_rfi.rfi_reject_count == 4

    correction = parse_frame(_frame("$RTM_COR,1100,1.5,26.2,1.01"))
    assert isinstance(correction, CorrectionFrame)
    assert correction.timestamp_ms == 1100
    assert correction.k_interp == 1.01


def test_encode_and_parse_roundtrip_for_both_frame_types() -> None:
    # Arrange
    live = TelemetryFrame(
        frame_counter=42,
        timestamp_ms=4200,
        mode=1,
        is_ready=True,
        v_ant_mv=1503.25,
        v_et_mv=1500.0,
        dv_cor_mv=27.028,
        t_a_celsius=36.6,
        t_et_celsius=25.0,
        kappa_curr=1.047123,
        tau_opt_sec=0.64,
        sigma_t_opt=0.095,
        rfi_rejected=True,
        rfi_reject_count=7,
    )
    cor = CorrectionFrame(
        timestamp_ms=4200,
        dv_interp=27.15,
        t_a_interp_celsius=36.6524,
        k_interp=1.04689,
    )

    # Act
    parsed_live = parse_frame(encode_telemetry_frame(live))
    parsed_cor = parse_frame(encode_correction_frame(cor))

    # Assert
    assert isinstance(parsed_live, TelemetryFrame)
    assert parsed_live.frame_counter == 42
    assert parsed_live.t_a_celsius == pytest.approx(36.6, abs=1e-4)
    assert parsed_live.rfi_rejected is True
    assert parsed_live.rfi_reject_count == 7
    assert isinstance(parsed_cor, CorrectionFrame)
    assert parsed_cor.k_interp == pytest.approx(1.04689, abs=1e-6)


def test_csv_export_includes_rfi_telemetry_fields(tmp_path) -> None:
    frame = TelemetryFrame(
        frame_counter=1,
        timestamp_ms=100,
        mode=1,
        is_ready=True,
        v_ant_mv=1500.0,
        v_et_mv=1499.0,
        dv_cor_mv=1.0,
        t_a_celsius=26.0,
        t_et_celsius=25.0,
        kappa_curr=1.0,
        tau_opt_sec=0.5,
        sigma_t_opt=0.1,
        rfi_rejected=True,
        rfi_reject_count=3,
    )
    session = SessionData(session_id="csv-rfi", telemetry=[frame])

    path = export_session_csv(session, tmp_path / "session.csv")
    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))

    assert rows[0]["rfi_rejected"] == "True"
    assert rows[0]["rfi_reject_count"] == "3"


def test_allan_sample_period_uses_median_timestamps_and_profile_fallback() -> None:
    frames = [
        TelemetryFrame(counter, timestamp, 1, True, 0, 0, 0, 0, 0, 0, 0, 0)
        for counter, timestamp in enumerate((0, 500, 1000, 6000, 6500), start=1)
    ]
    assert _estimate_sample_period_s(frames, {}) == pytest.approx(0.5)
    assert _estimate_sample_period_s(
        frames[:1], {"dicke_freq_hz": 2, "decimation_factor": 1}
    ) == pytest.approx(0.5)

def test_parser_rejects_bad_crc_and_command_validation_matches_firmware() -> None:
    with pytest.raises(FrameProtocolError, match="CRC mismatch"):
        parse_frame("$RTM,17,1200,1,1,100,99,2,27.5,25,1.02,.8,.1*0000")
    assert command_reset() == "CMD:RESET\n"
    assert command_set_k_cal(2.33) == "CMD:KCAL=2.33\n"
    assert command_set_allowed_error(0.2) == "CMD:DTDOP=0.2\n"
    with pytest.raises(ValueError):
        command_set_k_cal(0.01)


def test_link_diagnostics_counts_dropped_live_frames_only() -> None:
    # Arrange
    diag = LinkDiagnostics()
    f1 = TelemetryFrame(1, 100, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    f2 = TelemetryFrame(2, 200, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    f5 = TelemetryFrame(5, 500, 1, True, 1500, 1500, 0, 25, 25, 1.0, 0.6, 0.1)
    cor = CorrectionFrame(200, 0.1, 25.04, 1.01)

    # Act
    g1 = diag.register_frame(f1)
    g2 = diag.register_frame(f2)
    g5 = diag.register_frame(f5)
    g_cor = diag.register_frame(cor)
    diag.register_error()

    # Assert
    assert (g1, g2, g5, g_cor) == (0, 0, 2, 0)
    assert diag.dropped_frames == 2
    assert diag.total_live_frames == 3
    assert diag.total_correction_frames == 1
    assert diag.crc_errors == 1


def test_idw_exact_point_and_neyman_pearson_threshold() -> None:
    points = [ScanPoint(0, 0, 20), ScanPoint(10, 0, 30)]
    assert idw_interpolate(points, 0, 0) == 20
    assert 20 < idw_interpolate(points, 5, 0) < 30
    threshold = neyman_pearson_threshold(20, 1, 0.01)
    assert threshold > 22
    assert neyman_pearson_detect(threshold + 0.01, 20, 1, 0.01)
    assert not neyman_pearson_detect(20, 20, 1, 0.01)


def test_neyman_pearson_cluster_criterion_matches_dissertation_example() -> None:
    # Arrange: Section 2.2.2 example (Delta T = 0.3 °C, sigma_T = 0.15 °C, N = 4, P_fa = 1e-2)
    # Act
    single_point = neyman_pearson_cluster_test(
        cluster_mean=36.9,
        background_mean=36.6,
        sigma_t=0.15,
        cluster_size=1,
        false_alarm_probability=0.01,
    )
    cluster_4 = neyman_pearson_cluster_test(
        cluster_mean=36.9,
        background_mean=36.6,
        sigma_t=0.15,
        cluster_size=4,
        false_alarm_probability=0.01,
    )

    # Assert
    assert single_point.is_anomaly is False
    assert single_point.snr_eff == pytest.approx(2.0)
    assert cluster_4.is_anomaly is True
    assert cluster_4.sigma_eff_celsius == pytest.approx(0.075)
    assert cluster_4.snr_eff == pytest.approx(4.0)
    assert cluster_4.detection_probability >= 0.95


def test_detect_anomaly_clusters_finds_2x2_weak_hotspot_and_ignores_background() -> None:
    # Arrange: 5x5 grid (step 10 mm) with a weak 2x2 hotspot (+0.32 °C) at (20..30, 20..30)
    grid: list[ScanPoint] = []
    for y in range(0, 50, 10):
        for x in range(0, 50, 10):
            is_hot = x in (20, 30) and y in (20, 30)
            temp = 36.92 if is_hot else 36.60
            grid.append(ScanPoint(x_mm=float(x), y_mm=float(y), temperature_celsius=temp))

    # Act
    clusters = detect_anomaly_clusters(
        grid,
        sigma_t=0.15,
        background_mean=36.60,
        neighbor_radius_mm=15.0,
        false_alarm_probability=0.01,
    )

    # Assert
    assert len(clusters) == 1
    cluster = clusters[0]
    assert cluster.test_result.cluster_size == 4
    assert cluster.centroid_x_mm == pytest.approx(25.0)
    assert cluster.centroid_y_mm == pytest.approx(25.0)
    assert cluster.test_result.is_anomaly is True
    assert cluster.test_result.detection_probability >= 0.95


@pytest.mark.parametrize(
    ("x_mm", "y_mm"),
    [(float("nan"), 0.0), (0.0, float("inf"))],
)
def test_detect_anomaly_clusters_rejects_non_finite_coordinates(
    x_mm: float, y_mm: float
) -> None:
    with pytest.raises(ValueError, match="Scan point coordinates must be finite"):
        detect_anomaly_clusters(
            [ScanPoint(x_mm=x_mm, y_mm=y_mm, temperature_celsius=36.6)],
            sigma_t=0.15,
        )


def test_allan_calculation_uses_float64_dynamic_octaves_and_finds_optimum() -> None:
    # Arrange: 1024 white-noise samples -> octaves up to m = 128 (tau = 12.8 s)
    rng = np.random.default_rng(123)
    samples = rng.normal(36.6, 0.1, size=1024)

    # Act
    points = allan_deviation(samples, sample_period_seconds=0.1)
    optimum = find_allan_optimum(points, allowed_error_celsius=0.2)
    comparison = compare_with_mcu(optimum, mcu_tau_opt_seconds=0.8, mcu_sigma_t_opt=0.05)

    # Assert
    assert points[0].tau_seconds == pytest.approx(0.1)
    assert points[-1].tau_seconds == pytest.approx(12.8)
    assert all(p.confidence_low <= p.deviation <= p.confidence_high for p in points)
    assert optimum.is_ready is True
    assert comparison.tau_ratio > 0


def test_mock_worker_handles_calibration_and_emits_valid_rtm_cor_batch() -> None:
    # Arrange
    worker = MockWorker(seed=42, target_temp_celsius=37.2)
    for idx in range(15):
        frame = worker.step_sample(timestamp_ms=idx * 100, elapsed_seconds=idx * 0.1 + 3.0)
        parsed = parse_frame(encode_telemetry_frame(frame))
        assert isinstance(parsed, TelemetryFrame)

    # Act
    worker.handle_command(command_set_k_cal(3.5))
    corrections = worker.handle_command(command_calibrate_asymmetry())

    # Assert
    assert worker.k_cal == pytest.approx(3.5)
    assert len(corrections) == 15
    assert corrections[0].timestamp_ms == 0
    assert corrections[-1].timestamp_ms == 1400
    for cor in corrections:
        parsed_cor = parse_frame(encode_correction_frame(cor))
        assert isinstance(parsed_cor, CorrectionFrame)


def test_mock_worker_reset_clears_study_state() -> None:
    worker = MockWorker(seed=42, target_temp_celsius=37.2)

    for idx in range(15):
        worker.step_sample(timestamp_ms=idx * 100, elapsed_seconds=idx * 0.1 + 3.0)
        if worker._measuring:
            worker._history.append((idx * 100, 1500.0, 1490.0, 25.0))
    worker.diagnostics.register_error()

    corrections = worker.handle_command(command_reset())

    assert corrections == []
    assert worker._frame_counter == 0
    assert not worker._history
    assert worker.diagnostics.snapshot()["crc_errors"] == 0