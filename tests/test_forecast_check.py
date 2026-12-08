"""Подстановка настоящих прогнозов погоды вместо архива (src/forecast_check.py)."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from forecast_check import PRESSURE_FEATURES, SURFACE_VARS, real_weather  # noqa: E402


def hourly(start, n, **cols):
    idx = pd.date_range(start, periods=n, freq="h", tz="UTC", name="time_utc")
    return pd.DataFrame(cols, index=idx)


def test_real_weather_replaces_surface_and_keeps_pressure():
    archive = hourly("2025-01-10", 6, **{v: 1.0 for v in SURFACE_VARS},
                     temperature_850hPa=-2.0, wind_speed_850hPa=10.0, boundary_layer_height=np.nan)
    prev = hourly("2025-01-10", 4, **{v: 5.0 for v in SURFACE_VARS})  # прогноза нет для двух последних часов
    w = real_weather(archive, prev)
    assert (w[SURFACE_VARS].iloc[:4] == 5.0).all().all()
    assert w[SURFACE_VARS].iloc[4:].isna().all().all()
    assert (w["temperature_850hPa"] == -2.0).all() and (w["wind_speed_850hPa"] == 10.0).all()
    assert archive[SURFACE_VARS].eq(1.0).all().all()  # архив не изменён


def test_pressure_features_are_the_850_hpa_ones():
    assert all("850" in f for f in PRESSURE_FEATURES)
