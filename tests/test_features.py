"""Признаки не должны использовать данные после момента выпуска (18:00 накануне)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from features import add_issue_time, build_features, make_targets, night_aggregates  # noqa: E402
from prepare import aggregate_shifts  # noqa: E402

START, END = "2025-01-01", "2025-01-20"


def utc_grid():
    return pd.date_range(START, END, freq="h", tz="UTC", inclusive="left", name="time_utc")


def make_inputs(pm_values=None):
    idx = utc_grid()
    pm = pd.Series(pm_values if pm_values is not None else np.full(len(idx), 20.0), index=idx)
    weather = pd.DataFrame({
        "temperature_2m": -5.0, "relative_humidity_2m": 80.0, "dew_point_2m": -7.0,
        "surface_pressure": 920.0, "cloud_cover": 50.0, "precipitation": 0.1,
        "wind_speed_10m": 3.0, "wind_direction_10m": 90.0, "boundary_layer_height": np.nan,
        "temperature_850hPa": -2.0, "wind_speed_850hPa": 10.0,
    }, index=idx)
    cams = pd.DataFrame({"cams_pm2_5": 30.0}, index=idx)
    return pm, weather, cams


def features_for(pm, weather, cams, date="2025-01-15", shift="first", horizon=1):
    shifts = aggregate_shifts(pm)
    rows = pd.DataFrame({"date": [pd.Timestamp(date)], "shift": [shift], "horizon": [horizon]})
    return build_features(rows, pm, shifts, weather, cams).iloc[0]


def test_issue_time_is_18_local_on_previous_day():
    rows = add_issue_time(pd.DataFrame({"date": ["2025-01-15", "2025-01-15"],
                                        "shift": ["first", "first"], "horizon": [1, 2]}))
    # Алматы UTC+5: 18:00 local = 13:00 UTC
    assert rows["issue_time_utc"].tolist() == [pd.Timestamp("2025-01-14 13:00", tz="UTC"),
                                               pd.Timestamp("2025-01-13 13:00", tz="UTC")]


def test_issue_time_before_2024_uses_utc6():
    rows = add_issue_time(pd.DataFrame({"date": ["2023-01-15"], "shift": ["first"], "horizon": [1]}))
    assert rows["issue_time_utc"].iloc[0] == pd.Timestamp("2023-01-14 12:00", tz="UTC")


@pytest.mark.parametrize("horizon", [1, 2])
def test_pm_features_ignore_hours_after_issue(horizon):
    pm, weather, cams = make_inputs()
    base = features_for(pm, weather, cams, horizon=horizon)

    issue = pd.Timestamp("2025-01-15", tz="Asia/Almaty") - pd.Timedelta(days=horizon) + pd.Timedelta(hours=18)
    spoiled = pm.copy()
    spoiled[spoiled.index >= issue.tz_convert("UTC")] = 999.0  # всё после выпуска «испорчено»
    after = features_for(spoiled, weather, cams, horizon=horizon)

    pm_cols = [c for c in base.index if c.startswith("pm_")]
    assert len(pm_cols) == 7
    for col in pm_cols:
        assert after[col] == base[col], col


def test_last_hour_before_issue_is_used():
    pm, weather, cams = make_inputs()
    last_hour = pd.Timestamp("2025-01-14 17:00", tz="Asia/Almaty").tz_convert("UTC")
    pm[last_hour] = 77.0
    f = features_for(pm, weather, cams)
    assert f["pm_last"] == 77.0


def test_same_shift_today_and_yesterday():
    pm, weather, cams = make_inputs()
    local = pm.index.tz_convert("Asia/Almaty")
    pm[(local.normalize() == pd.Timestamp("2025-01-14", tz="Asia/Almaty")) & local.hour.isin(range(8, 13))] = 50.0
    pm[(local.normalize() == pd.Timestamp("2025-01-13", tz="Asia/Almaty")) & local.hour.isin(range(8, 13))] = 40.0
    f = features_for(pm, weather, cams, date="2025-01-15", shift="first", horizon=1)
    assert f["pm_same_shift_today"] == 50.0 and f["pm_same_shift_yesterday"] == 40.0


def test_weather_and_cams_taken_for_target_shift():
    pm, weather, cams = make_inputs()
    local = cams.index.tz_convert("Asia/Almaty")
    target = (local.normalize() == pd.Timestamp("2025-01-15", tz="Asia/Almaty")) & local.hour.isin(range(13, 18))
    cams.loc[target, "cams_pm2_5"] = 80.0
    f = features_for(pm, weather, cams, shift="second")
    assert f["shift_cams_pm2_5"] == 80.0
    assert f["w_inversion_850"] == pytest.approx(3.0)
    assert f["w_wind_u"] == pytest.approx(-3.0)  # восточный ветер дует на запад
    assert f["w_precipitation_sum"] == pytest.approx(0.5)


def test_night_window_spans_previous_evening():
    idx = utc_grid()
    df = pd.DataFrame({"x": 0.0}, index=idx)
    local = idx.tz_convert("Asia/Almaty")
    night = ((local.normalize() == pd.Timestamp("2025-01-14", tz="Asia/Almaty")) & (local.hour >= 21)) | \
            ((local.normalize() == pd.Timestamp("2025-01-15", tz="Asia/Almaty")) & (local.hour < 6))
    df.loc[night, "x"] = 1.0
    out = night_aggregates(df, ["x"])
    assert out.loc[pd.Timestamp("2025-01-15"), "night_x"] == 1.0
    assert out.loc[pd.Timestamp("2025-01-16"), "night_x"] == 0.0


def test_make_targets_duplicates_horizons():
    shifts = pd.DataFrame({"date": ["2025-01-15"], "shift": ["first"], "pm25_mean": [10.0], "target": [0]})
    rows = make_targets(shifts)
    assert sorted(rows["horizon"]) == [1, 2]


def test_holiday_and_weekend_flag():
    pm, weather, cams = make_inputs()
    shifts = aggregate_shifts(pm)
    rows = pd.DataFrame({"date": pd.to_datetime(["2025-01-02", "2025-01-08", "2025-01-11"]),
                         "shift": "first", "horizon": 1})
    f = build_features(rows, pm, shifts, weather, cams)
    assert f["is_day_off"].tolist() == [1, 0, 1]  # 2 января — праздник, 8 — среда, 11 — суббота
