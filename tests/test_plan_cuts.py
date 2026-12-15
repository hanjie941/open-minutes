import math

import pytest

from open_minutes.audio import BITRATE_LADDER, MAX_UPLOAD_BYTES, choose_bitrate, parse_part_selection, plan_cuts
from open_minutes.errors import TranscriptionError


def test_short_recording_is_one_span():
    assert plan_cuts(300.0, 1200.0) == [(0.0, 300.0)]


def test_exact_cap_is_not_split():
    assert plan_cuts(1200.0, 1200.0) == [(0.0, 1200.0)]


def test_exact_multiple_does_not_gain_an_extra_part():
    spans = plan_cuts(2400.0, 1200.0)
    assert len(spans) == 2
    assert spans == [(0.0, 1200.0), (1200.0, 1200.0)]


def test_remainder_is_spread_equally_not_left_as_a_stub():
    spans = plan_cuts(2500.0, 1200.0)
    assert len(spans) == 3
    lengths = [length for _, length in spans]
    assert max(lengths) - min(lengths) < 1e-6
    assert all(length <= 1200.0 for length in lengths)


@pytest.mark.parametrize("duration", [1200.01, 3599.7, 7321.123, 10800.0, 61.0])
def test_spans_are_contiguous_and_cover_exactly(duration):
    spans = plan_cuts(duration, 1200.0)
    assert spans[0][0] == 0.0
    for (start, length), (next_start, _) in zip(spans, spans[1:], strict=False):
        assert math.isclose(start + length, next_start)
    last_start, last_length = spans[-1]
    assert math.isclose(last_start + last_length, duration, abs_tol=1e-9)
    assert len(spans) == max(1, math.ceil(duration / 1200.0 - 1e-9))


def test_zero_duration_and_bad_chunk():
    assert plan_cuts(0.0, 1200.0) == []
    with pytest.raises(TranscriptionError):
        plan_cuts(100.0, 0.0)


def test_choose_bitrate_prefers_highest_that_fits():
    assert choose_bitrate(600.0) == BITRATE_LADDER[0]
    very_long = MAX_UPLOAD_BYTES * 8 / BITRATE_LADDER[1] + 10
    assert choose_bitrate(very_long) == BITRATE_LADDER[2]
    assert choose_bitrate(10**7) == BITRATE_LADDER[-1]


def test_parse_part_selection():
    assert parse_part_selection("all", 3) == {1, 2, 3}
    assert parse_part_selection("1,3", 3) == {1, 3}
    assert parse_part_selection("2-4", 5) == {2, 3, 4}
    for bad in ("0", "4", "3-2", "x"):
        with pytest.raises(TranscriptionError):
            parse_part_selection(bad, 3)
