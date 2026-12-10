"""Момент выпуска, выбор дня и прогноз по входным данным."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.isotonic import IsotonicRegression

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from features import build_features, feature_columns, make_targets  # noqa: E402
from predict import InputData, describe_factor, forecast, issue_time_for, target_options  # noqa: E402
from prepare import aggregate_shifts  # noqa: E402
from train import make_model  # noqa: E402


def almaty(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts, tz="Asia/Almaty").tz_convert("UTC")


@pytest.mark.parametrize("as_of, expected", [
    ("2026-12-10 18:00", "2026-12-10 18:00"),
    ("2026-12-10 21:30", "2026-12-10 18:00"),
    ("2026-12-10 17:59", "2026-12-09 18:00"),
    ("2026-12-10 00:10", "2026-12-09 18:00"),
])
def test_issue_time_is_last_passed_18(as_of, expected):
    assert issue_time_for(almaty(as_of)) == almaty(expected)


def test_target_options_after_18_both_days():
    opts = target_options(almaty("2026-12-09 19:00"))
    assert [(o["date"], o["horizon"], o["available"]) for o in opts] == [
        (date(2026, 12, 10), 1, True), (date(2026, 12, 11), 2, True)]


def test_target_options_before_18_only_tomorrow():
    # Демо на защите днём 10 декабря: «завтра» = 11.12 с выпуска 09.12 18:00 (горизонт 2)
    opts = target_options(almaty("2026-12-10 11:00"))
    assert [(o["date"], o["horizon"], o["available"]) for o in opts] == [
        (date(2026, 12, 11), 2, True), (date(2026, 12, 12), 3, False)]


def test_describe_factor_plain_words():
    assert describe_factor("pm_mean_24h", 48.3, 0.4) == \
        "Средний PM2.5 за последние сутки: 48 мкг/м³ — повышает риск смога"
    assert describe_factor("w_wind_speed_10m", 3.24, -0.2) == \
        "Скорость ветра в смену: 3.2 км/ч — снижает риск смога"
    assert describe_factor("is_day_off", 1, 0.1).startswith("Выходной или праздник: да")
    assert "нет данных" in describe_factor("w_boundary_layer_height", float("nan"), 0.1)


# ------------------------------------------------------------- сквозной прогноз

def synthetic_inputs(seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-11-01", "2026-12-14", freq="h", tz="UTC", inclusive="left", name="time_utc")
    pm = pd.Series(30 + 15 * np.sin(np.arange(len(idx)) / 30) + rng.normal(0, 5, len(idx)), index=idx)
    weather = pd.DataFrame({
        "temperature_2m": rng.normal(-3, 3, len(idx)), "relative_humidity_2m": 75.0, "dew_point_2m": -6.0,
        "surface_pressure": 920.0, "cloud_cover": 50.0, "precipitation": 0.0,
        "wind_speed_10m": rng.uniform(0, 8, len(idx)), "wind_direction_10m": 180.0,
        "boundary_layer_height": 300.0, "temperature_850hPa": 0.0, "wind_speed_850hPa": 10.0,
    }, index=idx)
    cams = pd.DataFrame({"cams_pm2_5": pm.values * 0.8}, index=idx)
    return pm, weather, cams


def tiny_bundle(pm, weather, cams):
    shifts = aggregate_shifts(pm)
    feats = build_features(make_targets(shifts.dropna(subset=["target"])), pm, shifts, weather, cams)
    features = feature_columns(feats)
    y = feats["target"].astype(int).to_numpy()
    model = make_model({"num_leaves": 7, "learning_rate": 0.1, "min_child_samples": 5}, 30)
    model.fit(feats[features], y)
    calibrator = IsotonicRegression(out_of_bounds="clip").fit(model.predict_proba(feats[features])[:, 1], y)
    return {"model": model, "calibrator": calibrator, "features": features,
            "thresholds": {"yellow_from": 0.2, "red_from": 0.5}}


def test_forecast_ignores_measurements_after_issue():
    pm, weather, cams = synthetic_inputs()
    bundle = tiny_bundle(pm, weather, cams)
    as_of = almaty("2026-12-10 11:00")
    data = InputData(pm[pm.index <= as_of], weather, cams, as_of, "snapshot", "test")
    pred, X = forecast(bundle, data, date(2026, 12, 11), "first")

    assert pred.horizon == 2 and pred.issue_time_utc == almaty("2026-12-09 18:00")
    assert pred.color in {"green", "yellow", "red"} and 0 <= pred.probability <= 1
    assert len(pred.top_factors) == 3

    # Утро 10.12 (после выпуска) «испорчено» — прогноз не должен измениться
    spoiled = data.pm.copy()
    spoiled[spoiled.index >= almaty("2026-12-09 18:00")] = 999.0
    pred2, X2 = forecast(bundle, InputData(spoiled, weather, cams, as_of, "snapshot", "test"),
                         date(2026, 12, 11), "first")
    assert pred2.probability == pred.probability
    pd.testing.assert_frame_equal(X[bundle["features"]], X2[bundle["features"]])


def test_forecast_rejects_unsupported_horizon():
    pm, weather, cams = synthetic_inputs()
    bundle = tiny_bundle(pm, weather, cams)
    as_of = almaty("2026-12-10 11:00")
    data = InputData(pm[pm.index <= as_of], weather, cams, as_of, "snapshot", "test")
    with pytest.raises(ValueError):
        forecast(bundle, data, date(2026, 12, 12), "first")


# ---------------------------------------------------------------- проверка среза для автосреза

def snapshot_at(local_time: str, pm_lag_hours: int = 1, weather_until: str = "2026-12-14"):
    from predict import check_snapshot
    pm, weather, cams = synthetic_inputs()
    as_of = almaty(local_time)
    pm = pm[pm.index <= as_of - pd.Timedelta(hours=pm_lag_hours)]
    weather = weather[weather.index < pd.Timestamp(weather_until, tz="UTC")]
    cams = cams[cams.index < pd.Timestamp(weather_until, tz="UTC")]
    return check_snapshot(InputData(pm, weather, cams, as_of, "snapshot", "test"))


def test_check_snapshot_evening_is_fine():
    assert snapshot_at("2026-12-09 18:00") == []


def test_check_snapshot_before_18_rejected():
    problems = snapshot_at("2026-12-09 13:00")
    assert len(problems) == 1 and "до 18:00" in problems[0]


def test_check_snapshot_stale_pm_rejected():
    problems = snapshot_at("2026-12-09 18:00", pm_lag_hours=10)
    assert len(problems) == 1 and "PM2.5" in problems[0]


def test_check_snapshot_short_weather_rejected():
    # прогноз погоды и CAMS кончается раньше второй смены 11.12
    problems = snapshot_at("2026-12-09 18:00", weather_until="2026-12-11 06:00")
    assert len(problems) == 2 and all("11" in p for p in problems)


# ------------------------------------------------------- срез на момент выпуска (автосрез)

@pytest.mark.parametrize("now, expected", [
    ("2026-12-09 18:05", "2026-12-09 18:00"),   # запуск вовремя
    ("2026-12-10 09:03", "2026-12-09 18:00"),   # запуск, опоздавший на 15 часов
    ("2026-12-10 17:59", "2026-12-09 18:00"),
])
def test_release_as_of_is_last_issue(now, expected):
    from predict import release_as_of
    assert release_as_of(almaty(now)) == almaty(expected)


def test_release_snapshot_cuts_measurements_and_is_valid(monkeypatch):
    """Опоздавший запуск: измерения после 18:00 не попадают в срез, срез проходит проверку."""
    import download
    from predict import check_snapshot, fetch_online

    pm, weather, cams = synthetic_inputs()
    frame = lambda df: df.rename_axis("time_utc").reset_index()  # noqa: E731
    monkeypatch.setattr(download, "pm25_sensor_for_location", lambda loc: 1)
    monkeypatch.setattr(download, "download_openaq_hours",
                        lambda sensor, start, end: frame(pm.rename("pm25").to_frame()))
    monkeypatch.setattr(download, "fetch_weather_forecast", lambda *a: frame(weather))
    monkeypatch.setattr(download, "fetch_cams_forecast", lambda *a: frame(cams))
    monkeypatch.setattr(download, "waqi_current", lambda: None)

    point = {"id": "p", "source": "openaq", "location_id": 1, "lat": 43.2, "lon": 76.9}
    as_of = almaty("2026-12-09 18:00")
    data = fetch_online(point, as_of=as_of)
    assert data.as_of_utc == as_of and data.pm.index.max() < as_of
    assert check_snapshot(data) == []


def test_snapshot_as_of_reads_meta(tmp_path, monkeypatch):
    import json

    import predict
    monkeypatch.setattr(predict, "snapshot_dir", lambda point_id, demo=False: tmp_path / point_id)
    assert predict.snapshot_as_of("p") is None
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "meta.json").write_text(json.dumps({"as_of_utc": "2026-12-09T13:00:00+00:00"}))
    assert predict.snapshot_as_of("p") == almaty("2026-12-09 18:00")
