"""Проверка модели на настоящих прогнозах погоды (Open-Meteo Previous Runs API).

При обучении погода берётся из архива прогнозов Open-Meteo: он склеен из первых часов
каждого запуска модели и потому точнее настоящего прогноза на 1–2 дня. Здесь тестовый
год пересчитывается с погодой из настоящих прогнозов:
- горизонт 1 — прогноз, выпущенный за сутки (`*_previous_day1`),
- горизонт 2 — за двое суток (`*_previous_day2`).
Заблаговременность в API не меньше, чем в нашей задаче (выпуск в 18:00 накануне),
поэтому проверка скорее строже реальности, чем мягче.

Previous Runs API не отдаёт уровни давления, поэтому признаки на 850 гПа (инверсия)
так проверить нельзя. Два варианта:
- A — текущая модель: приземная погода из настоящих прогнозов, 850 гПа — из архива;
- B — модель без признаков на 850 гПа, обученная заново: вся погода из настоящих прогнозов.
CAMS в обоих вариантах — из архива Open-Meteo Air Quality (настоящих прогнозов CAMS нет).

Запуск: python src/forecast_check.py [--refresh]
Результат: models/metrics.json, разделы forecast_check и forecast_check_info.
"""
import argparse
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression

import download
from config import ROOT, load_config, path, points
from evaluate import Forecast, baselines, evaluate_forecasts, format_table, save_metrics, time_split
from features import build_features, feature_columns, read_hourly
from predict import calibrated_proba, load_bundle, traffic_light
from train import cross_validate, fit_thresholds, make_model, usable_folds

PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
# Приземные переменные, которые есть в Previous Runs API
SURFACE_VARS = ["temperature_2m", "relative_humidity_2m", "dew_point_2m", "surface_pressure", "cloud_cover",
                "precipitation", "wind_speed_10m", "wind_direction_10m"]
PRESSURE_FEATURES = ["w_inversion_850", "night_inversion_850", "w_wind_speed_850hPa"]
REAL_WEATHER_CHECK = ["w_temperature_2m", "w_wind_speed_10m", "night_temperature_2m", "night_wind_speed_10m"]


def download_previous_runs(lat: float, lon: float, start, end, day: int) -> pd.DataFrame:
    """Почасовая приземная погода из прогноза, выпущенного за `day` суток до каждого часа."""
    names = [f"{v}_previous_day{day}" for v in SURFACE_VARS]
    df = download._open_meteo_archive(PREVIOUS_RUNS_URL, names, lat, lon, start, end)
    return df.rename(columns=dict(zip(names, SURFACE_VARS)))


def previous_runs(point: dict, start, end, refresh: bool = False) -> dict[int, pd.DataFrame]:
    out = {}
    for day in (1, 2):
        cache = path("raw") / point["id"] / f"weather_prev_day{day}.csv"
        if refresh or not cache.exists():
            print(f"  Previous Runs, прогноз за {day} сут.: {start} — {end}")
            download_previous_runs(point["lat"], point["lon"], start, end, day).to_csv(cache, index=False)
        out[day] = read_hourly(cache)
    return out


def real_weather(archive: pd.DataFrame, prev: pd.DataFrame) -> pd.DataFrame:
    """Архивная погода, в которой приземные переменные заменены настоящим прогнозом.
    Часы без настоящего прогноза становятся пустыми — такие строки потом отбрасываются."""
    w = archive.copy()
    w[SURFACE_VARS] = prev.reindex(w.index)[SURFACE_VARS]
    return w


def fit_without_pressure(train: pd.DataFrame, features: list[str], params: dict) -> dict:
    """Модель варианта B: те же параметры, признаки без уровней давления, своя калибровка и светофор."""
    folds = usable_folds(train)
    cv = cross_validate(train, features, params, folds)
    mask = ~np.isnan(cv["oof"])
    y = train["target"].to_numpy(dtype=int)
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0).fit(cv["oof"][mask], y[mask])
    model = make_model(params, cv["n_estimators"]).fit(train[features], y)
    return {"model": model, "calibrator": calibrator, "features": features,
            "thresholds": fit_thresholds(y[mask], calibrator.predict(cv["oof"][mask])),
            "cv_pr_auc": cv["pr_auc"]}


def model_forecast(name: str, bundle: dict, X: pd.DataFrame) -> Forecast:
    proba = calibrated_proba(bundle, X)
    return Forecast(name, (traffic_light(proba, bundle["thresholds"]) == "red").astype(int), proba, proba=proba)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--refresh", action="store_true", help="перекачать настоящие прогнозы погоды")
    args = p.parse_args()
    pd.set_option("display.width", 220)

    point = points(role="train")[0]
    pid = point["id"]
    feats = pd.read_csv(path("interim") / pid / "features.csv", parse_dates=["date"])
    train, test = time_split(feats)
    start = test["date"].min().date() - timedelta(days=2)
    end = test["date"].max().date() + timedelta(days=1)

    archive = read_hourly(path("raw") / pid / "weather.csv")
    cams = read_hourly(path("raw") / pid / "cams.csv")
    pm = read_hourly(path("interim") / pid / "pm25_hourly.csv")["pm25"]
    shifts = pd.read_csv(path("interim") / pid / "shifts.csv", parse_dates=["date"])
    prev = previous_runs(point, start, end, args.refresh)

    # Строки теста с погодой из настоящих прогнозов: горизонт h — прогноз за h суток
    keys = ["date", "shift", "horizon"]
    parts = []
    for h in (1, 2):
        rows = test.loc[test["horizon"] == h, keys + ["target", "pm25_mean", "n_hours"]]
        parts.append(build_features(rows, pm, shifts, real_weather(archive, prev[h]), cams))
    real = pd.concat(parts, ignore_index=True)
    real = real.dropna(subset=REAL_WEATHER_CHECK).reset_index(drop=True)
    arch = real[keys].merge(test, on=keys, how="left")  # те же строки с архивной погодой
    print(f"== {pid}: тестовых строк с настоящими прогнозами {len(real)} из {len(test)}, "
          f"{real['date'].min().date()} — {real['date'].max().date()}")

    bundle = load_bundle()
    exclude = set(load_config()["model"]["exclude_features"]) | set(PRESSURE_FEATURES)
    features_b = [c for c in feature_columns(feats) if c not in exclude]
    params = load_config()["model"]["param_grid"]
    best_params = (load_metrics_info().get("params")
                   or {k: v[0] for k, v in params.items()})
    bundle_b = fit_without_pressure(train, features_b, best_params)

    forecasts = [
        model_forecast("model_archive", bundle, arch),
        model_forecast("model_real", bundle, real),
        model_forecast("model_b_archive", bundle_b, arch),
        model_forecast("model_b_real", bundle_b, real),
        *baselines(train, real),
    ]
    table = evaluate_forecasts(real, forecasts)
    print(format_table(table[table["horizon"] == "all"]))

    save_metrics(table, {
        "point_id": pid,
        "period": [str(real["date"].min().date()), str(real["date"].max().date())],
        "rows": int(len(real)), "test_rows": int(len(test)),
        "surface_from_real_forecasts": SURFACE_VARS,
        "pressure_features_variant_a": "архив прогнозов (Previous Runs API их не отдаёт)",
        "variant_b_features": len(features_b), "variant_b_cv_pr_auc": bundle_b["cv_pr_auc"],
        "variant_b_thresholds": bundle_b["thresholds"],
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, section="forecast_check", info_key="forecast_check_info")


def load_metrics_info() -> dict:
    import json

    p = path("metrics")
    return json.loads(p.read_text(encoding="utf-8")).get("info", {}) if p.exists() else {}


if __name__ == "__main__":
    main()
