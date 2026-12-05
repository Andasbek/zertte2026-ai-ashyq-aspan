"""Прогноз для точки, даты и смены: вероятность, цвет светофора, топ-3 фактора SHAP.

Общие функции работы с обученной моделью (models/model.joblib) используются
и в train.py, и в app.py, чтобы расчёт при обучении и в работе не расходился.

Входные данные бывают двух видов:
- «Онлайн»: свежие измерения и прогнозы из API в момент запроса;
- «Сохранённый срез»: те же данные, сохранённые заранее в data/snapshot/<point>/.
Прогноз модель в обоих случаях считает сама.

Момент выпуска — последнее 18:00 по Алматы, которое уже наступило к моменту данных.
Горизонт — число дней от даты выпуска до целевой даты (1 или 2, как при обучении).

Запуск:
    python src/predict.py --make-snapshot               # сохранить срез (нужен ключ OpenAQ)
    python src/predict.py --make-snapshot --from-archive --point airgradient_6175390
                                                        # срез из открытых архивов, без ключей
    python src/predict.py --make-snapshot --demo-cams   # демо-срез: CAMS вместо измерений
    python src/predict.py --date 2026-12-11 --shift first [--online] [--demo-cams]
"""
import argparse
import json
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import joblib
import numpy as np
import pandas as pd

from config import ROOT, load_config, path


@dataclass
class Prediction:
    probability: float
    color: str            # green | yellow | red
    top_factors: list     # [(признак, значение признака, вклад SHAP), ...]
    target_date: date | None = None
    shift: str | None = None
    horizon: int | None = None
    issue_time_utc: pd.Timestamp | None = None


@dataclass
class InputData:
    """Входные данные для прогноза по одной точке."""
    pm: pd.Series                 # почасовой PM2.5, индекс UTC
    weather: pd.DataFrame         # почасовая погода (архив + прогноз), индекс UTC
    cams: pd.DataFrame            # почасовой CAMS pm2_5, индекс UTC
    as_of_utc: pd.Timestamp       # момент, на который собраны данные
    mode: str                     # online | snapshot
    pm_source: str
    demo_cams: bool = False
    meta: dict = field(default_factory=dict)
    districts: pd.DataFrame | None = None  # текущий PM2.5 станций aqicn (без прогноза)


def pm_age_hours(data: InputData) -> float:
    """Сколько часов прошло от последнего измерения PM2.5 до момента данных."""
    valid = data.pm.dropna()
    valid = valid[valid.index <= data.as_of_utc]
    if valid.empty:
        return float("inf")
    return (data.as_of_utc - valid.index.max()).total_seconds() / 3600


# --------------------------------------------------------------------------- модель

def _with_suffix(p, demo_cams: bool):
    return p.with_name(f"{p.stem}_demo_cams{p.suffix}") if demo_cams else p


def model_path(demo_cams: bool = False):
    return _with_suffix(path("model"), demo_cams)


def load_bundle(demo_cams: bool = False) -> dict:
    return joblib.load(model_path(demo_cams))


def raw_proba(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    return bundle["model"].predict_proba(X[bundle["features"]])[:, 1]


def calibrated_proba(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    """Вероятность превышения после изотонической калибровки."""
    return bundle["calibrator"].predict(raw_proba(bundle, X))


def traffic_light(proba, thresholds: dict) -> np.ndarray:
    """green < yellow_from <= yellow < red_from <= red."""
    proba = np.atleast_1d(np.asarray(proba, dtype=float))
    colors = np.full(proba.shape, "green", dtype=object)
    colors[proba >= thresholds["yellow_from"]] = "yellow"
    colors[proba >= thresholds["red_from"]] = "red"
    return colors


def shap_values(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    """Вклады признаков (в логитах некалиброванной модели), строки × признаки."""
    import shap  # импорт здесь: shap грузится несколько секунд

    explainer = bundle.get("_explainer")
    if explainer is None:
        explainer = shap.TreeExplainer(bundle["model"])
        bundle["_explainer"] = explainer
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message=".*shap values output has changed.*")
        values = explainer.shap_values(X[bundle["features"]])
    if isinstance(values, list):  # старые версии shap: [класс 0, класс 1]
        values = values[1]
    return np.asarray(values)


def top_factors(bundle: dict, X: pd.DataFrame, k: int = 3) -> list[list[tuple]]:
    """Для каждой строки — k признаков с наибольшим |вкладом|: (признак, значение, вклад)."""
    values = shap_values(bundle, X)
    feats = bundle["features"]
    result = []
    for i in range(len(X)):
        order = np.argsort(-np.abs(values[i]))[:k]
        result.append([(feats[j], X[feats[j]].iloc[i], float(values[i, j])) for j in order])
    return result


def predict_rows(bundle: dict, X: pd.DataFrame) -> list[Prediction]:
    """Прогноз для готовых строк признаков (см. features.build_features)."""
    proba = calibrated_proba(bundle, X)
    colors = traffic_light(proba, bundle["thresholds"])
    factors = top_factors(bundle, X)
    return [Prediction(float(p), str(c), f) for p, c, f in zip(proba, colors, factors)]


# --------------------------------------------------------------- момент выпуска

def issue_time_for(as_of_utc: pd.Timestamp) -> pd.Timestamp:
    """Последнее наступившее 18:00 по Алматы (в UTC)."""
    from prepare import local_tz

    hh, mm = map(int, load_config()["forecast"]["issue_time"].split(":"))
    local = pd.Timestamp(as_of_utc).tz_convert(local_tz())
    issue = local.normalize() + pd.Timedelta(hours=hh, minutes=mm)
    if issue > local:
        issue -= pd.Timedelta(days=1)
    return issue.tz_convert("UTC")


def target_options(as_of_utc: pd.Timestamp) -> list[dict]:
    """«Завтра» и «послезавтра» относительно даты данных и их горизонт от момента выпуска.

    До 18:00 последний выпуск был вчера, поэтому «завтра» — это горизонт 2,
    а «послезавтра» (горизонт 3) модель не прогнозирует.
    """
    from prepare import local_tz

    horizons = load_config()["forecast"]["horizons_days"]
    today = pd.Timestamp(as_of_utc).tz_convert(local_tz()).date()
    issue_date = issue_time_for(as_of_utc).tz_convert(local_tz()).date()
    options = []
    for label, offset in (("Завтра", 1), ("Послезавтра", 2)):
        target = today + timedelta(days=offset)
        horizon = (target - issue_date).days
        options.append({"label": label, "date": target, "horizon": horizon,
                        "available": horizon in horizons})
    return options


def forecast(bundle: dict, data: InputData, target_date: date, shift: str) -> tuple[Prediction, pd.DataFrame]:
    """Прогноз на дату и смену по входным данным. Возвращает прогноз и строку признаков."""
    from features import build_features
    from prepare import aggregate_shifts, clean_hourly, local_tz

    issue = issue_time_for(data.as_of_utc)
    horizon = (pd.Timestamp(target_date) - pd.Timestamp(issue.tz_convert(local_tz()).date())).days
    if horizon not in load_config()["forecast"]["horizons_days"]:
        raise ValueError(f"Горизонт {horizon} дн. не поддерживается моделью")

    pm = clean_hourly(data.pm.rename("pm25").reset_index(), "pm25")
    pm = pm[pm.index < issue]  # только то, что известно к моменту выпуска
    shifts = aggregate_shifts(pm)
    rows = pd.DataFrame({"date": [pd.Timestamp(target_date)], "shift": [shift], "horizon": [horizon]})
    X = build_features(rows, pm, shifts, data.weather, data.cams)

    pred = predict_rows(bundle, X)[0]
    pred.target_date, pred.shift, pred.horizon, pred.issue_time_utc = target_date, shift, horizon, issue
    return pred, X


# ---------------------------------------------------------------- входные данные

def snapshot_dir(point_id: str, demo_cams: bool = False):
    return path("snapshot") / (f"{point_id}_demo_cams" if demo_cams else point_id)


def fetch_online(point: dict, demo_cams: bool = False, history_days: int = 10) -> InputData:
    """Свежие данные из API: PM2.5 за history_days дней, погода и CAMS на 3 дня вперёд."""
    import download

    lat, lon = point["lat"], point["lon"]
    weather = download.fetch_weather_forecast(lat, lon, past_days=history_days, forecast_days=4)
    weather = weather.set_index("time_utc")
    cams = download.fetch_cams_forecast(lat, lon, past_days=history_days, forecast_days=4)
    cams = cams.set_index("time_utc")
    as_of = pd.Timestamp.now(tz="UTC").floor("h")

    if demo_cams:
        past = cams[cams.index < as_of]
        pm, source = past["cams_pm2_5"].rename("pm25"), "ДЕМО: CAMS вместо измерений"
    elif point.get("source") == "openaq":
        loc = download.openaq_location(point["location_id"])
        sensor = download.pm25_sensor_id(loc)
        end = as_of.date()
        hours = download.download_openaq_hours(sensor, end - timedelta(days=history_days), end)
        pm = hours.set_index("time_utc")["pm25"]
        source = f"OpenAQ, станция {point['location_id']}"
    else:
        raise ValueError(f"Нет онлайн-источника PM2.5 для точки {point['id']}")

    pm.index.name = "time_utc"
    meta, districts = {}, None
    try:
        districts = download.waqi_current()
    except Exception as exc:  # noqa: BLE001 — районы необязательны, прогноз от них не зависит
        meta["districts_error"] = str(exc)
    return InputData(pm, weather, cams, as_of, "online", source, demo_cams, meta, districts)


def archive_as_of(pm: pd.Series) -> pd.Timestamp:
    """Момент среза по архиву: последнее 18:00 по Алматы, к которому уже есть все часы до него."""
    last_hour = pm.dropna().index.max()
    return issue_time_for(last_hour + pd.Timedelta(hours=1))


def fetch_archive(point: dict, as_of_date: date | None = None, history_days: int = 10) -> InputData:
    """Срез из архивов: PM2.5 из открытого архива OpenAQ (без ключа, отстаёт на несколько дней),
    погода и CAMS — из архивов прогнозов Open-Meteo, как при обучении.

    Момент данных — 18:00 по Алматы: последний доступный в архиве день или as_of_date.
    """
    import download
    from prepare import local_tz

    today = datetime.now(timezone.utc).date()
    end = as_of_date or today
    hours = download.download_openaq_archive(point["location_id"], end - timedelta(days=history_days + 2), end)
    pm = hours.set_index("time_utc")["pm25"]
    if as_of_date:
        as_of = pd.Timestamp(f"{as_of_date} {load_config()['forecast']['issue_time']}").tz_localize(
            local_tz()).tz_convert("UTC")
    else:
        as_of = archive_as_of(pm)
    pm = pm[pm.index < as_of]

    lat, lon = point["lat"], point["lon"]
    start = as_of.date() - timedelta(days=history_days)
    wx_end = min(as_of.date() + timedelta(days=3), today - timedelta(days=1))
    weather = download.download_open_meteo_weather(lat, lon, start, wx_end).set_index("time_utc")
    cams = download.download_cams_pm25(lat, lon, start, wx_end).set_index("time_utc")
    meta = {"from_archive": True,
            "weather_source": "Open-Meteo Historical Forecast API (архив прогнозов)",
            "cams_source": "Open-Meteo Air Quality API (архив CAMS)"}
    return InputData(pm, weather, cams, as_of, "snapshot",
                     f"архив OpenAQ, location {point['location_id']}", False, meta)


def save_snapshot(data: InputData, point_id: str):
    out = snapshot_dir(point_id, data.demo_cams)
    out.mkdir(parents=True, exist_ok=True)
    data.pm.rename("pm25").to_frame().to_csv(out / "pm25.csv")
    data.weather.to_csv(out / "weather.csv")
    data.cams.to_csv(out / "cams.csv")
    if data.districts is not None and len(data.districts):
        data.districts.to_csv(out / "districts.csv", index=False)
    meta = {
        "as_of_utc": data.as_of_utc.isoformat(),
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "pm_source": data.pm_source, "demo_cams": data.demo_cams,
        "weather_source": "Open-Meteo Forecast API", "cams_source": "Open-Meteo Air Quality API (CAMS)",
        "districts_source": "aqicn.org (World Air Quality Index)" if data.districts is not None else None,
        **{k: v for k, v in data.meta.items()
           if k in ("districts_error", "weather_source", "cams_source", "from_archive")},
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  срез сохранён в {out.relative_to(ROOT)} на {data.as_of_utc}")


def load_snapshot(point_id: str, demo_cams: bool = False) -> InputData:
    from features import read_hourly

    d = snapshot_dir(point_id, demo_cams)
    if not (d / "meta.json").exists():
        raise FileNotFoundError(f"Нет среза в {d.relative_to(ROOT)}: "
                                f"python src/predict.py --make-snapshot{' --demo-cams' if demo_cams else ''}")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    districts = None
    if (d / "districts.csv").exists():
        districts = pd.read_csv(d / "districts.csv")
        districts["time_utc"] = pd.to_datetime(districts["time_utc"], utc=True)
    return InputData(read_hourly(d / "pm25.csv")["pm25"], read_hourly(d / "weather.csv"),
                     read_hourly(d / "cams.csv"), pd.Timestamp(meta["as_of_utc"]),
                     "snapshot", meta["pm_source"], meta.get("demo_cams", False), meta, districts)


def get_inputs(point: dict, mode: str, demo_cams: bool = False) -> InputData:
    if mode == "online":
        return fetch_online(point, demo_cams)
    return load_snapshot(point["id"], demo_cams)


# ------------------------------------------------------------- понятные объяснения

FEATURE_LABELS = {
    "pm_last": ("PM2.5 в последний час перед прогнозом", "мкг/м³"),
    "pm_mean_3h": ("средний PM2.5 за последние 3 часа", "мкг/м³"),
    "pm_mean_6h": ("средний PM2.5 за последние 6 часов", "мкг/м³"),
    "pm_mean_24h": ("средний PM2.5 за последние сутки", "мкг/м³"),
    "pm_mean_7d": ("средний PM2.5 за неделю", "мкг/м³"),
    "pm_same_shift_today": ("PM2.5 в эту же смену в день выпуска прогноза", "мкг/м³"),
    "pm_same_shift_yesterday": ("PM2.5 в эту же смену за день до выпуска прогноза", "мкг/м³"),
    "w_temperature_2m": ("температура воздуха в смену", "°C"),
    "w_relative_humidity_2m": ("влажность в смену", "%"),
    "w_dew_point_2m": ("точка росы в смену", "°C"),
    "w_surface_pressure": ("атмосферное давление в смену", "гПа"),
    "w_cloud_cover": ("облачность в смену", "%"),
    "w_wind_speed_10m": ("скорость ветра в смену", "км/ч"),
    "w_boundary_layer_height": ("высота слоя перемешивания воздуха в смену", "м"),
    "w_wind_speed_850hPa": ("ветер на высоте около 1,5 км", "км/ч"),
    "w_inversion_850": ("инверсия в смену: насколько воздух на высоте 1,5 км теплее, чем у земли", "°C"),
    "w_wind_u": ("ветер с запада на восток в смену (минус — с востока)", "км/ч"),
    "w_wind_v": ("ветер с юга на север в смену (минус — с гор, с юга)", "км/ч"),
    "w_precipitation_sum": ("осадки в смену", "мм"),
    "night_temperature_2m": ("температура ночью перед сменой", "°C"),
    "night_wind_speed_10m": ("ветер ночью перед сменой", "км/ч"),
    "night_inversion_850": ("инверсия ночью перед сменой", "°C"),
    "night_boundary_layer_height": ("высота слоя перемешивания ночью", "м"),
    "night_relative_humidity_2m": ("влажность ночью перед сменой", "%"),
    "shift_cams_pm2_5": ("прогноз PM2.5 модели CAMS на смену", "мкг/м³"),
    "cams_minus_pm_last": ("на сколько прогноз CAMS выше текущего PM2.5", "мкг/м³"),
    "month": ("месяц", ""),
    "day_of_week": ("день недели", ""),
    "is_day_off": ("выходной или праздник", ""),
    "heating_period": ("отопительный период", ""),
    "day_of_year_sin": ("время года", ""),
    "day_of_year_cos": ("время года", ""),
    "horizon": ("дальность прогноза, дней", ""),
    "is_second_shift": ("вторая смена", ""),
}


def describe_factor(name: str, value, contribution: float) -> str:
    """Одна строка простыми словами: что за фактор, его значение и куда он сдвигает прогноз."""
    label, unit = FEATURE_LABELS.get(name, (name, ""))
    effect = "повышает риск смога" if contribution > 0 else "снижает риск смога"
    if name in ("is_day_off", "heating_period", "is_second_shift"):
        shown = "да" if value == 1 else "нет"
    elif name.startswith("day_of_year"):
        shown = None
    elif value is None or (isinstance(value, float) and np.isnan(value)):
        shown = "нет данных"
    else:
        shown = f"{float(value):.0f} {unit}".strip() if abs(float(value)) >= 10 else f"{float(value):.1f} {unit}".strip()
    text = label[0].upper() + label[1:]
    return f"{text}: {shown} — {effect}" if shown is not None else f"{text} — {effect}"


# ---------------------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--make-snapshot", action="store_true")
    p.add_argument("--from-archive", action="store_true",
                   help="срез из открытых архивов OpenAQ и Open-Meteo, без ключей")
    p.add_argument("--as-of", type=date.fromisoformat, metavar="ГГГГ-ММ-ДД",
                   help="для --from-archive: дата среза (18:00 по Алматы); по умолчанию — последняя в архиве")
    p.add_argument("--point", help="id точки из config.yaml; по умолчанию все")
    p.add_argument("--online", action="store_true", help="данные из API вместо среза")
    p.add_argument("--demo-cams", action="store_true")
    p.add_argument("--date", type=date.fromisoformat)
    p.add_argument("--shift", choices=list(load_config()["shifts"]), default="first")
    args = p.parse_args()

    for point in load_config()["points"]:
        if args.point and point["id"] != args.point:
            continue
        print(f"== {point['id']}" + (" [ДЕМО: CAMS вместо измерений]" if args.demo_cams else ""))
        if args.make_snapshot:
            data = fetch_archive(point, args.as_of) if args.from_archive else fetch_online(point, args.demo_cams)
            save_snapshot(data, point["id"])
            continue
        data = get_inputs(point, "online" if args.online else "snapshot", args.demo_cams)
        bundle = load_bundle(args.demo_cams)
        targets = [o for o in target_options(data.as_of_utc) if o["available"]]
        target_date = args.date or targets[0]["date"]
        pred, _ = forecast(bundle, data, target_date, args.shift)
        print(f"  данные на {data.as_of_utc} ({data.mode}, {data.pm_source})")
        print(f"  выпуск {pred.issue_time_utc}, цель {pred.target_date} {pred.shift}, горизонт {pred.horizon}")
        print(f"  вероятность превышения {pred.probability:.0%}, светофор: {pred.color}")
        for f in pred.top_factors:
            print(f"   - {describe_factor(*f)}")


if __name__ == "__main__":
    main()
