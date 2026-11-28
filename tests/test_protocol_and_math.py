import pytest

from rtm_client.core.allan import allan_deviation
from rtm_client.core.models import ScanPoint
from rtm_client.core.protocol import (
    FrameProtocolError,
    command_set_k_cal,
    crc16_ccitt,
    parse_frame,
)
from rtm_client.core.spatial import (
    idw_interpolate,
    neyman_pearson_detect,
    neyman_pearson_threshold,
)


def _frame(payload: str) -> str:
    return f"{payload}*{crc16_ccitt(payload.encode('ascii')):04X}\r\n"


def test_crc_matches_ccitt_false_check_value():
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_parse_firmware_telemetry_and_correction_frames():
    telemetry = parse_frame(_frame("$RTM,17,1200,1,1,100.0,99.0,2.0,27.5,25.0,1.02,0.8,0.1"))
    assert telemetry.frame_counter == 17
    assert telemetry.is_ready is True
    assert telemetry.t_a_celsius == 27.5

    correction = parse_frame(_frame("$RTM_COR,1100,1.5,26.2,1.01"))
    assert correction.timestamp_ms == 1100
    assert correction.k_interp == 1.01


def test_parser_rejects_bad_crc_and_command_validation_matches_firmware():
    with pytest.raises(FrameProtocolError, match="CRC mismatch"):
        parse_frame("$RTM,17,1200,1,1,100,99,2,27.5,25,1.02,.8,.1*0000")
    assert command_set_k_cal(2.33) == "CMD:KCAL=2.33\n"
    with pytest.raises(ValueError):
        command_set_k_cal(0.01)


def test_idw_exact_point_and_neyman_pearson_threshold():
    points = [ScanPoint(0, 0, 20), ScanPoint(10, 0, 30)]
    assert idw_interpolate(points, 0, 0) == 20
    assert 20 < idw_interpolate(points, 5, 0) < 30
    threshold = neyman_pearson_threshold(20, 1, 0.01)
    assert threshold > 22
    assert neyman_pearson_detect(threshold + 0.01, 20, 1, 0.01)
    assert not neyman_pearson_detect(20, 20, 1, 0.01)


def test_allan_calculation_uses_float64_and_returns_confidence_bounds():
    points = allan_deviation([1e-6 * (index % 7) for index in range(64)])
    assert points
    assert points[0].tau_seconds == pytest.approx(0.1)
    assert points[0].confidence_low <= points[0].deviation <= points[0].confidence_high
