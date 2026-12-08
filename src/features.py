"""Признаки на момент выпуска прогноза (18:00 по Алматы накануне).

Объект прогноза: дата × смена × горизонт (1 или 2 дня).
Момент выпуска: (дата − горизонт) 18:00 по Алматы.

Группы признаков:
- история PM2.5 — только часы, закончившиеся к моменту выпуска;
- прогноз погоды на целевую смену и на ночь перед ней (21:00–06:00);
- прогноз CAMS pm2_5 за целевую смену;
- календарь и горизонт.

Погода и CAMS берутся из архива прогнозов Open-Meteo: это то, что модель
«видела бы» в момент выпуска, с оговоркой из README (архив склеен из первых
часов каждого запуска, поэтому он точнее настоящего прогноза на 1–2 дня).

Запуск:
    python src/features.py              # data/interim/<point>/features.csv
    python src/features.py --demo-cams  # на демо-таблице смен из CAMS
"""
import argparse

import holidays
import numpy as np
import pandas as pd

from config import ROOT, load_config, path
from prepare import _shift_hours, local_tz

WEATHER_SHIFT_MEAN = ["temperature_2m", "relative_humidity_2m", "dew_point_2m",
                      "surface_pressure", "cloud_cover", "wind_speed_10m",
                      "boundary_layer_height", "wind_speed_850hPa",
                      "inversion_850", "wind_u", "wind_v"]
WEATHER_NIGHT_MEAN = ["temperature_2m", "wind_speed_10m", "inversion_850",
                      "boundary_layer_height", "relative_humidity_2m"]


# ------------------------------------------------------------------ подготовка рядов

def read_hourly(csv_path, value_cols=None) -> pd.DataFrame:
    """CSV со столбцом time_utc -> DataFrame с индексом UTC."""
    df = pd.read_csv(csv_path)
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    df = df.set_index("time_utc").sort_index()
    return df[value_cols] if value_cols else df


def add_derived_weather(weather: pd.DataFrame) -> pd.DataFrame:
    """Инверсия T850 − T2m и компоненты ветра (направление нельзя усреднять напрямую)."""
    w = weather.copy()
    w["inversion_850"] = w["temperature_850hPa"] - w["temperature_2m"]
    rad = np.deg2rad(w["wind_direction_10m"])
    # Метеонаправление — откуда дует; u > 0 — ветер на восток, v > 0 — на север
    w["wind_u"] = -w["wind_speed_10m"] * np.sin(rad)
    w["wind_v"] = -w["wind_speed_10m"] * np.cos(rad)
    return w


def _to_local(df: pd.DataFrame | pd.Series):
    out = df.copy()
    out.index = out.index.tz_convert(local_tz())
    return out


def shift_aggregates(hourly: pd.DataFrame, columns: list[str], how: str = "mean",
                     prefix: str = "") -> pd.DataFrame:
    """Агрегат по часам каждой смены. Индекс — (date, shift)."""
    local = _to_local(hourly[columns])
    frames = []
    for name, hours in _shift_hours().items():
        part = local[local.index.hour.isin(hours)]
        agg = part.groupby(pd.to_datetime(part.index.date)).agg(how)
        agg["shift"] = name
        frames.append(agg)
    out = pd.concat(frames)
    out.index.name = "date"
    out = out.set_index("shift", append=True)
    return out.add_prefix(prefix)


def night_aggregates(hourly: pd.DataFrame, columns: list[str], prefix: str = "night_") -> pd.DataFrame:
    """Агрегат за ночь перед датой: с 21:00 предыдущего дня до 06:00 (не включая)."""
    cfg = load_config()["features"]["night"]
    start, end = int(cfg["start"].split(":")[0]), int(cfg["end"].split(":")[0])
    local = _to_local(hourly[columns])
    hours = local.index.hour
    part = local[(hours >= start) | (hours < end)]
    night_date = pd.to_datetime(part.index.date) + pd.to_timedelta(
        (part.index.hour >= start).astype(int), unit="D")
    out = part.groupby(night_date).mean()
    out.index.name = "date"
    return out.add_prefix(prefix)


# --------------------------------------------------------------------- объекты прогноза

def make_targets(shifts: pd.DataFrame, horizons=None) -> pd.DataFrame:
    """Строки дата × смена × горизонт с моментом выпуска (UTC)."""
    horizons = horizons or load_config()["forecast"]["horizons_days"]
    rows = pd.concat([shifts.assign(horizon=h) for h in horizons], ignore_index=True)
    return add_issue_time(rows)


def add_issue_time(rows: pd.DataFrame) -> pd.DataFrame:
    """issue_date = date − horizon; issue_time_utc = issue_date 18:00 по Алматы."""
    hh, mm = map(int, load_config()["forecast"]["issue_time"].split(":"))
    rows = rows.copy()
    rows["date"] = pd.to_datetime(rows["date"])
    rows["issue_date"] = rows["date"] - pd.to_timedelta(rows["horizon"], unit="D")
    local = (rows["issue_date"] + pd.Timedelta(hours=hh, minutes=mm)).dt.tz_localize(local_tz())
    rows["issue_time_utc"] = local.dt.tz_convert("UTC")
    return rows


# ------------------------------------------------------------------------ признаки

def pm_history_features(rows: pd.DataFrame, pm_hourly: pd.Series,
                        shifts: pd.DataFrame) -> pd.DataFrame:
    """История PM2.5 на момент выпуска. Последний известный час начинается в issue − 1 ч."""
    cfg = load_config()["features"]
    s = pm_hourly.asfreq("h")
    last_hour = rows["issue_time_utc"] - pd.Timedelta(hours=1)

    feats = pd.DataFrame(index=rows.index)
    feats["pm_last"] = s.ffill(limit=cfg["pm_last_max_age_hours"]).reindex(last_hour).values
    for k in (3, 6, 24, 168):
        rolled = s.rolling(k, min_periods=max(1, k // 2)).mean()
        name = "pm_mean_7d" if k == 168 else f"pm_mean_{k}h"
        feats[name] = rolled.reindex(last_hour).values

    # Та же смена в день выпуска и накануне — обе смены заканчиваются к 18:00
    by_shift = shifts.assign(date=pd.to_datetime(shifts["date"])) \
                     .set_index(["date", "shift"])["pm25_mean"]
    today = pd.MultiIndex.from_arrays([rows["issue_date"], rows["shift"]])
    yesterday = pd.MultiIndex.from_arrays([rows["issue_date"] - pd.Timedelta(days=1), rows["shift"]])
    feats["pm_same_shift_today"] = by_shift.reindex(today).values
    feats["pm_same_shift_yesterday"] = by_shift.reindex(yesterday).values
    return feats


def calendar_features(rows: pd.DataFrame) -> pd.DataFrame:
    cfg = load_config()["features"]["heating_period"]
    d = rows["date"]
    years = range(d.dt.year.min() - 1, d.dt.year.max() + 2)
    kz = holidays.country_holidays("KZ", years=years)

    start_m, start_d = map(int, cfg["start"].split("-"))
    end_m, end_d = map(int, cfg["end"].split("-"))
    md = d.dt.month * 100 + d.dt.day

    feats = pd.DataFrame(index=rows.index)
    feats["month"] = d.dt.month
    feats["day_of_week"] = d.dt.dayofweek
    feats["is_day_off"] = ((d.dt.dayofweek >= 5) | d.dt.date.map(lambda x: x in kz)).astype(int)
    feats["heating_period"] = ((md >= start_m * 100 + start_d) | (md <= end_m * 100 + end_d)).astype(int)
    feats["day_of_year_sin"] = np.sin(2 * np.pi * d.dt.dayofyear / 365.25)
    feats["day_of_year_cos"] = np.cos(2 * np.pi * d.dt.dayofyear / 365.25)
    return feats


def build_features(rows: pd.DataFrame, pm_hourly: pd.Series, shifts: pd.DataFrame,
                   weather: pd.DataFrame, cams: pd.DataFrame) -> pd.DataFrame:
    """Таблица признаков для строк с date, shift, horizon (и issue_time_utc).

    pm_hourly — очищенный почасовой ряд (UTC); shifts — результат prepare.aggregate_shifts;
    weather, cams — почасовые ряды Open-Meteo с индексом UTC.
    """
    if "issue_time_utc" not in rows:
        rows = add_issue_time(rows)
    rows = rows.reset_index(drop=True)

    w = add_derived_weather(weather)
    key = pd.MultiIndex.from_arrays([rows["date"], rows["shift"]])
    w_shift = shift_aggregates(w, WEATHER_SHIFT_MEAN, prefix="w_").reindex(key)
    w_shift["w_precipitation_sum"] = shift_aggregates(w, ["precipitation"], how="sum").reindex(key).values[:, 0]
    w_night = night_aggregates(w, WEATHER_NIGHT_MEAN).reindex(rows["date"])
    cams_shift = shift_aggregates(cams, ["cams_pm2_5"], prefix="shift_").reindex(key)

    out = pd.concat([
        rows,
        pm_history_features(rows, pm_hourly, shifts),
        w_shift.reset_index(drop=True),
        w_night.reset_index(drop=True),
        cams_shift.reset_index(drop=True),
        calendar_features(rows),
    ], axis=1)
    out["is_second_shift"] = (out["shift"] == "second").astype(int)
    out["cams_minus_pm_last"] = out["shift_cams_pm2_5"] - out["pm_last"]
    return out


def feature_columns(df: pd.DataFrame) -> list[str]:
    """Столбцы, которые идут в модель (без ключей и целевой переменной)."""
    exclude = {"date", "shift", "issue_date", "issue_time_utc", "pm25_mean", "n_hours", "target"}
    return [c for c in df.columns if c not in exclude]


# ---------------------------------------------------------------------------- main

def build_for_point(point_id: str, demo_cams: bool = False) -> pd.DataFrame:
    suffix = "_demo_cams" if demo_cams else ""
    interim = path("interim") / point_id
    raw = path("raw") / point_id

    pm = read_hourly(interim / f"pm25_hourly{suffix}.csv")["pm25"]
    shifts = pd.read_csv(interim / f"shifts{suffix}.csv", parse_dates=["date"])
    weather = read_hourly(raw / "weather.csv")
    cams = read_hourly(raw / "cams.csv")

    feats = build_features(make_targets(shifts), pm, shifts, weather, cams)
    out = interim / f"features{suffix}.csv"
    feats.to_csv(out, index=False)
    print(f"  сохранено {out.relative_to(ROOT)}: {len(feats)} строк, "
          f"{len(feature_columns(feats))} признаков")
    return feats


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo-cams", action="store_true")
    args = p.parse_args()
    pd.set_option("display.width", 200)
    for point in load_config()["points"]:
        print(f"== {point['id']}" + (" [ДЕМО: CAMS вместо измерений]" if args.demo_cams else ""))
        feats = build_for_point(point["id"], args.demo_cams)
        na = feats[feature_columns(feats)].isna().mean().round(3)
        print("  доля пропусков по признакам (> 0):")
        print(na[na > 0].to_string())


if __name__ == "__main__":
    main()
