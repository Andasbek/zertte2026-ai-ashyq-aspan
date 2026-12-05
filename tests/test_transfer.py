"""Роли точек, момент среза из архива и сравнение источников через CAMS."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import config  # noqa: E402
from evaluate import cams_ratio  # noqa: E402
from predict import archive_as_of  # noqa: E402


def almaty(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts, tz="Asia/Almaty").tz_convert("UTC")


def test_points_roles_from_config():
    train = config.points(role="train")
    serve = config.points(role="serve")
    assert [p["id"] for p in train] == ["openaq_8876"]
    assert all(p["role"] == "serve" for p in serve) and serve
    assert len(config.points()) == len(train) + len(serve)
    assert config.point_by_id("openaq_8876")["location_id"] == 8876


def hourly_until(last_hour_local: str) -> pd.Series:
    idx = pd.date_range(almaty("2026-11-25 00:00"), almaty(last_hour_local), freq="h", name="time_utc")
    return pd.Series(20.0, index=idx)


@pytest.mark.parametrize("last_hour, expected", [
    ("2026-12-01 23:00", "2026-12-01 18:00"),  # сутки целиком — срез на 18:00 этого дня
    ("2026-12-01 17:00", "2026-12-01 18:00"),  # час 17–18 есть — к 18:00 всё известно
    ("2026-12-01 16:00", "2026-11-30 18:00"),  # часа 17–18 нет — предыдущий вечер
])
def test_archive_as_of(last_hour, expected):
    assert archive_as_of(hourly_until(last_hour)) == almaty(expected)


def test_archive_as_of_ignores_trailing_gaps():
    s = hourly_until("2026-12-01 23:00")
    s[s.index > almaty("2026-12-01 10:00")] = np.nan
    assert archive_as_of(s) == almaty("2026-11-30 18:00")


def test_cams_ratio_uses_heating_season_and_horizon_1():
    feats = pd.DataFrame({
        "date": pd.to_datetime(["2026-01-10", "2026-01-10", "2026-07-10"]),
        "horizon": [1, 2, 1],
        "pm25_mean": [60.0, 999.0, 999.0],
        "shift_cams_pm2_5": [30.0, 1.0, 1.0],
    })
    assert cams_ratio(feats) == pytest.approx(2.0)
