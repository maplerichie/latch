import pytest
from fastapi import HTTPException

from app.services.pricing import audio_quote, images_quote, video_quote


def test_credit_formula_matches_estimates():
    assert video_quote(600, 1080, 600_000_000) == 6
    assert video_quote(10_800, 1080, 10_800_000_000) == 58
    assert video_quote(600, 2160, 3_000_000_000) == 15
    assert video_quote(3_600, 2160, 18_000_000_000) == 80
    assert video_quote(10_800, 2160, 54_000_000_000) == 236
    assert video_quote(3_600, 4320, 45_000_000_000) == 167
    assert audio_quote(600, 24_000_000) == 3
    assert audio_quote(10_800, 432_000_000) == 12
    assert images_quote(10, 50_000_000) == 8


def test_signup_grant_covers_45_minute_full_hd_at_transfer_limit():
    assert video_quote(45 * 60, 1080, 60_000_000_000) == 74
    assert video_quote(45 * 60, 1080, 60_000_000_000) <= 450


def test_duration_and_transfer_limits():
    with pytest.raises(HTTPException) as duration:
        video_quote(10_801, 1080, 1)
    assert duration.value.status_code == 413
    with pytest.raises(HTTPException) as size:
        video_quote(600, 2160, 60_000_000_001)
    assert size.value.status_code == 413
