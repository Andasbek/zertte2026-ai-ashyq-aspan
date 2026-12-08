"""Проверка правил подготовки данных. Запуск: python -m pytest tests"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from prepare import aggregate_shifts, clean_hourly, fill_short_gaps  # noqa: E402


def hourly_utc(start_utc: str, values) -> pd.Series:
    idx = pd.date_range(start_utc, periods=len(values), freq="h", tz="UTC", name="time_utc")
    return pd.Series(values, index=idx, dtype=float)


def test_sensor_errors_removed():
    df = pd.DataFrame({
        "time_utc": pd.date_range("2025-01-01", periods=4, freq="h", tz="UTC"),
        "pm25": [10.0, -5.0, 1500.0, 20.0],
    })
    s = clean_hourly(df)
    # -5 и 1500 удалены, пропуск из 2 часов заполнен интерполяцией
    assert np.allclose(s.values, [10, 40 / 3, 50 / 3, 20])


def test_short_gap_filled_long_gap_kept():
    s = hourly_utc("2025-01-01", [1, np.nan, np.nan, 4, np.nan, np.nan, np.nan, 8])
    out = fill_short_gaps(s, max_gap=2)
    assert np.allclose(out.iloc[:4].values, [1, 2, 3, 4])
    assert out.iloc[4:7].isna().all()  # пропуск из 3 часов не трогаем, даже частично


def test_missing_hours_reindexed_to_grid():
    df = pd.DataFrame({
        "time_utc": pd.to_datetime(["2025-01-01 00:00", "2025-01-01 05:00"], utc=True),
        "pm25": [10.0, 20.0],
    })
    s = clean_hourly(df)
    assert len(s) == 6 and s.iloc[1:5].isna().all()


def test_shift_boundaries_after_utc5():
    # 2025-01-10, Алматы UTC+5: первая смена 08–13 local = 03–08 UTC
    values = np.full(24, 10.0)
    values[3:8] = 50.0
    shifts = aggregate_shifts(hourly_utc("2025-01-10 00:00", values))
    row = shifts[(shifts["date"] == "2025-01-10") & (shifts["shift"] == "first")].iloc[0]
    assert row["pm25_mean"] == 50.0 and row["target"] == 1 and row["n_hours"] == 5


def test_shift_boundaries_before_utc6_change():
    # 2023-01-10, Алматы UTC+6: первая смена 08–13 local = 02–07 UTC
    values = np.full(24, 10.0)
    values[2:7] = 50.0
    shifts = aggregate_shifts(hourly_utc("2023-01-10 00:00", values))
    row = shifts[(shifts["date"] == "2023-01-10") & (shifts["shift"] == "first")].iloc[0]
    assert row["pm25_mean"] == 50.0


def test_incomplete_shift_has_no_target():
    values = np.full(24, 50.0)
    values[3:5] = np.nan  # 2 из 5 часов первой смены пропущены -> 3 часа
    shifts = aggregate_shifts(hourly_utc("2025-01-10 00:00", values))
    first = shifts[shifts["shift"] == "first"].iloc[0]
    assert first["n_hours"] == 3 and pd.isna(first["target"]) and pd.isna(first["pm25_mean"])


def test_four_of_five_hours_is_enough_and_threshold_strict():
    values = np.full(24, 35.5)
    values[3] = np.nan
    shifts = aggregate_shifts(hourly_utc("2025-01-10 00:00", values))
    first = shifts[shifts["shift"] == "first"].iloc[0]
    assert first["n_hours"] == 4 and first["target"] == 0  # 35.5 не выше порога
