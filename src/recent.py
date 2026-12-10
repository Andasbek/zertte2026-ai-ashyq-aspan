"""Как модель угадывала последние 30 дней: прогноз накануне в 18:00 против фактического PM2.5.

Для каждой смены последних дней считается прогноз с горизонтом 1 — тот, что страница
показала бы накануне в 18:00, — и сравнивается со средним PM2.5 датчика за эту смену.
Признаки строятся той же функцией, что при обучении: история PM2.5 обрезана моментом
выпуска, поэтому измерения после 18:00 накануне в прогноз не попадают.
Погода и CAMS за прошедшие дни — из Open-Meteo (past_days), то есть уточнённые данные,
как в архиве прогнозов при обучении; это делает проверку немного мягче реальности.

Результат пишется в data/snapshot/<point>/recent.csv и показывается на странице.
Пересчитывается вместе со срезом (python src/predict.py --make-snapshot) или отдельно:
    python src/recent.py --point airgradient_6175390
"""
import argparse
import json
from datetime import timedelta

import numpy as np
import pandas as pd

from config import load_config

RECENT_FILE = "recent.csv"

# Исход смены: цвет прогноза против факта (грязно = среднее за смену выше порога)
OUTCOMES = {
    ("red", 1): "caught", ("yellow", 1): "warned", ("green", 1): "missed",
    ("red", 0): "false_alarm", ("yellow", 0): "clean_ok", ("green", 0): "clean_ok",
}


def recent_check(bundle: dict, pm: pd.Series, weather: pd.DataFrame, cams: pd.DataFrame,
                 as_of_utc: pd.Timestamp, days: int = 30) -> pd.DataFrame:
    """Прогнозы с горизонтом 1 и факт для всех смен за days дней, закончившихся к as_of_utc.

    pm — сырой почасовой PM2.5 (индекс UTC), weather и cams — почасовые ряды Open-Meteo.
    """
    from features import build_features
    from predict import calibrated_proba, issue_time_for, traffic_light
    from prepare import aggregate_shifts, clean_hourly, local_tz

    pm = pm[pm.index < as_of_utc]
    clean = clean_hourly(pm.rename("pm25").rename_axis("time_utc").reset_index(), "pm25")
    shifts = aggregate_shifts(clean)

    # К 18:00 дня выпуска обе смены этого дня уже закончились
    last_day = pd.Timestamp(issue_time_for(as_of_utc).tz_convert(local_tz()).date())
    first_day = last_day - pd.Timedelta(days=days - 1)
    dates = pd.date_range(first_day, last_day, freq="D")
    rows = pd.DataFrame([(d, s, 1) for d in dates for s in load_config()["shifts"]],
                        columns=["date", "shift", "horizon"])

    X = build_features(rows, clean, shifts, weather, cams)
    proba = calibrated_proba(bundle, X)
    out = rows[["date", "shift"]].copy()
    out["probability"] = proba
    out["color"] = traffic_light(proba, bundle["thresholds"])

    fact = shifts.set_index(["date", "shift"])[["pm25_mean", "target"]]
    out = out.join(fact, on=["date", "shift"])
    out["exceeded"] = out["target"].astype("Int64")
    out["outcome"] = [OUTCOMES.get((c, int(e))) if pd.notna(e) else "no_data"
                      for c, e in zip(out["color"], out["exceeded"])]
    out["date"] = out["date"].dt.date
    return out.drop(columns="target").reset_index(drop=True)


def summarize(table: pd.DataFrame) -> dict:
    """Счёт для подписи: сколько грязных смен поймали, предупредили, пропустили, сколько ложных тревог."""
    counts = table["outcome"].value_counts()
    get = lambda k: int(counts.get(k, 0))  # noqa: E731
    return {
        "dirty": get("caught") + get("warned") + get("missed"),
        "caught": get("caught"), "warned": get("warned"), "missed": get("missed"),
        "clean": get("clean_ok") + get("false_alarm"), "false_alarm": get("false_alarm"),
        "no_data": get("no_data"),
    }


def fetch_inputs(point: dict, days: int = 30, as_of: pd.Timestamp | None = None):
    """PM2.5 из OpenAQ и погода с CAMS из Open-Meteo за days дней плюс неделя истории для признаков."""
    from concurrent.futures import ThreadPoolExecutor

    import download

    span = days + 9  # 7 дней скользящего среднего + выпуск накануне + запас
    as_of = pd.Timestamp.now(tz="UTC").floor("h") if as_of is None else pd.Timestamp(as_of)

    def pm_hours():
        sensor = download.pm25_sensor_for_location(point["location_id"])
        end = pd.Timestamp.now(tz="UTC").date()
        return download.download_openaq_hours(sensor, end - timedelta(days=span + 1), end)

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_pm = pool.submit(pm_hours)
        f_w = pool.submit(download.fetch_weather_forecast, point["lat"], point["lon"], span + 1, 1)
        f_c = pool.submit(download.fetch_cams_forecast, point["lat"], point["lon"], span + 1, 1)
        pm = f_pm.result().set_index("time_utc")["pm25"]
        weather = f_w.result().set_index("time_utc")
        cams = f_c.result().set_index("time_utc")
    return pm, weather, cams, as_of


def make_recent(point: dict, days: int = 30, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Посчитать и сохранить recent.csv в папку среза точки; as_of — момент данных (по умолчанию сейчас)."""
    from predict import load_bundle, snapshot_dir

    pm, weather, cams, as_of = fetch_inputs(point, days, as_of)
    table = recent_check(load_bundle(), pm, weather, cams, as_of, days)
    out = snapshot_dir(point["id"])
    out.mkdir(parents=True, exist_ok=True)
    table.to_csv(out / RECENT_FILE, index=False)
    (out / "recent_meta.json").write_text(json.dumps(
        {"as_of_utc": as_of.isoformat(), "days": days, "horizon": 1}, indent=2), encoding="utf-8")
    s = summarize(table)
    print(f"  последние {days} дней: грязных смен {s['dirty']} — красный {s['caught']}, жёлтый {s['warned']}, "
          f"пропущено {s['missed']}; ложных тревог {s['false_alarm']} из {s['clean']} чистых")
    return table


def load_recent(point_id: str) -> tuple[pd.DataFrame, dict] | None:
    from predict import snapshot_dir

    d = snapshot_dir(point_id)
    if not (d / RECENT_FILE).exists():
        return None
    table = pd.read_csv(d / RECENT_FILE, parse_dates=["date"])
    table["exceeded"] = table["exceeded"].astype("Int64")
    meta_file = d / "recent_meta.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    return table, meta


def main():
    from dotenv import load_dotenv

    from config import ROOT

    load_dotenv(ROOT / ".env")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--point", default="airgradient_6175390")
    p.add_argument("--days", type=int, default=30)
    args = p.parse_args()
    point = next(pt for pt in load_config()["points"] if pt["id"] == args.point)
    print(f"== {point['id']}")
    make_recent(point, args.days)


if __name__ == "__main__":
    main()
