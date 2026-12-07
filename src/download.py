"""Загрузка исходных данных: PM2.5 (OpenAQ), погода и прогноз CAMS (Open-Meteo).

Примеры:
    python src/download.py                      # всё для всех точек из config.yaml
    python src/download.py --only weather cams  # только Open-Meteo, ключ не нужен
    python src/download.py --only openaq        # PM2.5 из открытого архива OpenAQ (AWS), ключ не нужен
    python src/download.py --find-stations      # станции PM2.5 в Алматы в OpenAQ
    python src/download.py --location-info 8876 # координаты, сенсоры, дата последнего измерения
    python src/download.py --waqi               # текущий PM2.5 станций aqicn (нужен WAQI_TOKEN)

Все времена сохраняются в UTC (столбец time_utc). Перевод в Asia/Almaty — в prepare.py.
Результат: data/raw/<point_id>/{pm25_openaq,weather,cams}.csv (не коммитятся).
"""
import argparse
import io
import os
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

import pandas as pd
import requests
from dotenv import load_dotenv

from config import ROOT, load_config, path

OPENAQ_URL = "https://api.openaq.org/v3"
WEATHER_ARCHIVE_URL = "https://historical-forecast-api.open-meteo.com/v1/forecast"
WEATHER_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

WEATHER_VARS = [
    "temperature_2m", "relative_humidity_2m", "dew_point_2m", "surface_pressure",
    "cloud_cover", "precipitation", "wind_speed_10m", "wind_direction_10m",
    # В архиве прогнозов есть только с 2024-09-01, раньше пусто (проверено 03.12.2026)
    "boundary_layer_height",
    # Есть с 2022 года: T850 − T2m — признак инверсии вместо пограничного слоя
    "temperature_850hPa", "wind_speed_850hPa",
]
CAMS_VARS = ["pm2_5"]

# Начало архивов Open-Meteo (проверено 03.12.2026)
WEATHER_ARCHIVE_START = date(2022, 1, 1)
CAMS_ARCHIVE_START = date(2022, 8, 4)

OPENAQ_PM25_PARAMETER_ID = 2
ALMATY_BBOX = (76.70, 43.10, 77.10, 43.40)  # min_lon, min_lat, max_lon, max_lat

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "zertte2026-ai-ashyq-aspan (school project)"


# --------------------------------------------------------------------------- HTTP

def get_json(url: str, params: dict | None = None, headers: dict | None = None,
             retries: int = 5) -> dict:
    """GET с повторами при 429 и 5xx."""
    for attempt in range(retries):
        resp = SESSION.get(url, params=params, headers=headers, timeout=60)
        if resp.status_code == 429 or resp.status_code >= 500:
            wait = int(resp.headers.get("Retry-After", 2 ** attempt * 2))
            print(f"  {resp.status_code}, повтор через {wait} с")
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp.json()
    resp.raise_for_status()
    raise RuntimeError(f"Не удалось получить {url}")


# ---------------------------------------------------------------------- Open-Meteo

def _open_meteo_frame(data: dict) -> pd.DataFrame:
    hourly = data["hourly"]
    df = pd.DataFrame(hourly).rename(columns={"time": "time_utc"})
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    values = df.columns.drop("time_utc")
    df[values] = df[values].astype(float)  # столбец из одних null иначе получает тип object
    return df


def _year_chunks(start: date, end: date):
    cur = start
    while cur <= end:
        chunk_end = min(date(cur.year, 12, 31), end)
        yield cur, chunk_end
        cur = chunk_end + timedelta(days=1)


def _open_meteo_archive(url: str, variables: list[str], lat: float, lon: float,
                        start: date, end: date) -> pd.DataFrame:
    frames = []
    for s, e in _year_chunks(start, end):
        print(f"  {s} — {e}")
        data = get_json(url, {
            "latitude": lat, "longitude": lon,
            "start_date": s.isoformat(), "end_date": e.isoformat(),
            "hourly": ",".join(variables), "timezone": "GMT",
        })
        frames.append(_open_meteo_frame(data))
    df = pd.concat(frames, ignore_index=True)
    return df.drop_duplicates("time_utc").sort_values("time_utc").reset_index(drop=True)


def download_open_meteo_weather(lat: float, lon: float, start: date, end: date) -> pd.DataFrame:
    """Архив прогнозов погоды (Historical Forecast API), без ключа."""
    return _open_meteo_archive(WEATHER_ARCHIVE_URL, WEATHER_VARS, lat, lon,
                               max(start, WEATHER_ARCHIVE_START), end)


def download_cams_pm25(lat: float, lon: float, start: date, end: date) -> pd.DataFrame:
    """Прогноз pm2_5 модели CAMS (Air Quality API), без ключа."""
    df = _open_meteo_archive(AIR_QUALITY_URL, CAMS_VARS, lat, lon,
                             max(start, CAMS_ARCHIVE_START), end)
    return df.rename(columns={"pm2_5": "cams_pm2_5"})


def fetch_weather_forecast(lat: float, lon: float, past_days: int = 2,
                           forecast_days: int = 3) -> pd.DataFrame:
    """Свежий прогноз погоды для режима «Онлайн»."""
    return _open_meteo_frame(get_json(WEATHER_FORECAST_URL, {
        "latitude": lat, "longitude": lon, "hourly": ",".join(WEATHER_VARS),
        "past_days": past_days, "forecast_days": forecast_days, "timezone": "GMT",
    }))


def fetch_cams_forecast(lat: float, lon: float, past_days: int = 2,
                        forecast_days: int = 3) -> pd.DataFrame:
    """Свежий прогноз CAMS pm2_5 для режима «Онлайн»."""
    df = _open_meteo_frame(get_json(AIR_QUALITY_URL, {
        "latitude": lat, "longitude": lon, "hourly": ",".join(CAMS_VARS),
        "past_days": past_days, "forecast_days": forecast_days, "timezone": "GMT",
    }))
    return df.rename(columns={"pm2_5": "cams_pm2_5"})


# -------------------------------------------------------------------------- OpenAQ

def _openaq_headers() -> dict:
    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENAQ_API_KEY")
    if not key:
        raise SystemExit("Нет OPENAQ_API_KEY: скопируйте .env.example в .env и вставьте ключ "
                         "(https://explore.openaq.org/register).")
    return {"X-API-Key": key}


def openaq_location(location_id: int) -> dict:
    """Метаданные станции: координаты, сенсоры, первая и последняя дата измерений."""
    data = get_json(f"{OPENAQ_URL}/locations/{location_id}", headers=_openaq_headers())
    return data["results"][0]


def pm25_sensor_id(location: dict) -> int:
    for sensor in location["sensors"]:
        if sensor["parameter"]["name"] == "pm25":
            return sensor["id"]
    raise ValueError(f"У станции {location['id']} нет сенсора pm25")


@lru_cache(maxsize=64)
def pm25_sensor_for_location(location_id: int) -> int:
    """Номер сенсора PM2.5 точки OpenAQ. Он не меняется, поэтому запрашивается один раз за запуск."""
    return pm25_sensor_id(openaq_location(location_id))


def find_openaq_stations(bbox=ALMATY_BBOX) -> pd.DataFrame:
    """Станции с PM2.5 в прямоугольнике (по умолчанию — Алматы)."""
    headers = _openaq_headers()
    rows, page = [], 1
    while True:
        data = get_json(f"{OPENAQ_URL}/locations", {
            "bbox": ",".join(map(str, bbox)),
            "parameters_id": OPENAQ_PM25_PARAMETER_ID,
            "limit": 1000, "page": page,
        }, headers)
        for loc in data["results"]:
            rows.append({
                "location_id": loc["id"],
                "name": loc.get("name"),
                "provider": (loc.get("provider") or {}).get("name"),
                "is_monitor": loc.get("isMonitor"),
                "lat": loc["coordinates"]["latitude"],
                "lon": loc["coordinates"]["longitude"],
                "first_utc": (loc.get("datetimeFirst") or {}).get("utc"),
                "last_utc": (loc.get("datetimeLast") or {}).get("utc"),
            })
        if len(data["results"]) < 1000:
            break
        page += 1
    return pd.DataFrame(rows).sort_values("last_utc", ascending=False, na_position="last")


OPENAQ_ARCHIVE_URL = "https://openaq-data-archive.s3.amazonaws.com"


def _s3_keys(prefix: str) -> list[str]:
    """Все ключи открытого бакета OpenAQ с данным префиксом (постранично)."""
    ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
    keys, token = [], None
    while True:
        params = {"list-type": 2, "prefix": prefix, "max-keys": 1000}
        if token:
            params["continuation-token"] = token
        resp = SESSION.get(OPENAQ_ARCHIVE_URL, params=params, timeout=60)
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        keys += [k.text for k in root.findall("s3:Contents/s3:Key", ns)]
        if root.findtext("s3:IsTruncated", namespaces=ns) != "true":
            return keys
        token = root.findtext("s3:NextContinuationToken", namespaces=ns)


def _read_archive_file(key: str) -> pd.DataFrame:
    for attempt in range(4):
        try:
            resp = SESSION.get(f"{OPENAQ_ARCHIVE_URL}/{key}", timeout=60)
            resp.raise_for_status()
            return pd.read_csv(io.BytesIO(resp.content), compression="gzip")
        except (requests.RequestException, OSError):
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Не удалось скачать {key}")


def download_openaq_archive(location_id: int, start: date, end: date, workers: int = 16) -> pd.DataFrame:
    """Почасовой PM2.5 станции из открытого архива OpenAQ на AWS S3 — ключ не нужен.

    Один файл — одни местные сутки. Метка datetime — конец часа (файл за сутки
    идёт от 01:00 до 00:00 следующего дня), поэтому начало часа = datetime − 1 ч.
    """
    keys = []
    for year in range(start.year, end.year + 1):
        for key in _s3_keys(f"records/csv.gz/locationid={location_id}/year={year}/"):
            if start <= _key_date(key) <= end:
                keys.append(key)
    print(f"  файлов в архиве: {len(keys)}")
    with ThreadPoolExecutor(max_workers=workers) as pool:
        frames = list(pool.map(_read_archive_file, keys))
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(
        columns=["datetime", "parameter", "units", "value"])
    df = df[df["parameter"] == "pm25"]
    units = set(df["units"].dropna())
    if units - {"µg/m³", "ug/m3"}:
        raise ValueError(f"Неожиданные единицы PM2.5 в архиве: {units}")
    out = pd.DataFrame({
        "time_utc": pd.to_datetime(df["datetime"], utc=True) - pd.Timedelta(hours=1),
        "pm25": pd.to_numeric(df["value"], errors="coerce"),
        "coverage_pct": float("nan"),
    })
    return out.drop_duplicates("time_utc").sort_values("time_utc").reset_index(drop=True)


def _key_date(key: str) -> date:
    stamp = re.search(r"-(\d{8})\.csv\.gz$", key).group(1)
    return date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))


def download_openaq_hours(sensor_id: int, start: date, end: date) -> pd.DataFrame:
    """Почасовой PM2.5 сенсора через /v3/sensors/{id}/hours. Время — начало часа, UTC."""
    headers = _openaq_headers()
    rows = []
    for s, e in _year_chunks(start, end):
        print(f"  {s} — {e}")
        page = 1
        while True:
            data = get_json(f"{OPENAQ_URL}/sensors/{sensor_id}/hours", {
                "datetime_from": f"{s.isoformat()}T00:00:00Z",
                "datetime_to": f"{(e + timedelta(days=1)).isoformat()}T00:00:00Z",
                "limit": 1000, "page": page,
            }, headers)
            for r in data["results"]:
                coverage = r.get("coverage") or {}
                rows.append({
                    "time_utc": r["period"]["datetimeFrom"]["utc"],
                    "pm25": r["value"],
                    "coverage_pct": coverage.get("percentComplete"),
                })
            if len(data["results"]) < 1000:
                break
            page += 1
            time.sleep(1)  # лимит OpenAQ — 60 запросов в минуту
    df = pd.DataFrame(rows, columns=["time_utc", "pm25", "coverage_pct"])
    df["time_utc"] = pd.to_datetime(df["time_utc"], utc=True)
    return df.drop_duplicates("time_utc").sort_values("time_utc").reset_index(drop=True)


# ------------------------------------------------------------- aqicn (WAQI)
#
# aqicn отдаёт только текущее значение станции (почасовой истории в API нет),
# причём для PM2.5 — индекс AQI, а не концентрацию. Поэтому источник служит
# для показа текущих измерений по районам, а не для признаков модели.

WAQI_URL = "https://api.waqi.info"

# Таблицы EPA: (AQI от, AQI до, PM2.5 от, PM2.5 до), мкг/м³ за 24 ч.
# Граница 35.5 мкг/м³ (AQI 101) в обеих таблицах одинакова; различаются нижние
# категории: «хорошо» до 9.0 (2024) или до 12.0 (2012).
PM25_AQI_BREAKPOINTS = {
    "epa_2024": [(0, 50, 0.0, 9.0), (51, 100, 9.1, 35.4), (101, 150, 35.5, 55.4),
                 (151, 200, 55.5, 125.4), (201, 300, 125.5, 225.4), (301, 500, 225.5, 325.4)],
    "epa_2012": [(0, 50, 0.0, 12.0), (51, 100, 12.1, 35.4), (101, 150, 35.5, 55.4),
                 (151, 200, 55.5, 150.4), (201, 300, 150.5, 250.4), (301, 400, 250.5, 350.4),
                 (401, 500, 350.5, 500.4)],
}


def aqi_to_pm25(aqi: float, table: str | None = None) -> float:
    """Обратный пересчёт AQI в концентрацию PM2.5 (линейно внутри категории EPA).

    AQI между категориями (например, 50.5) относится к нижней границе следующей;
    выше 500 — продолжение последней категории.
    """
    if aqi is None or pd.isna(aqi) or aqi < 0:
        return float("nan")
    rows = PM25_AQI_BREAKPOINTS[table or load_config()["waqi"]["aqi_breakpoints"]]
    for i, (a_lo, a_hi, c_lo, c_hi) in enumerate(rows):
        if aqi <= a_hi or i == len(rows) - 1:
            a = max(aqi, a_lo)
            return round(c_lo + (a - a_lo) * (c_hi - c_lo) / (a_hi - a_lo), 1)
    return float("nan")


def _waqi_token() -> str:
    load_dotenv(ROOT / ".env")
    token = os.getenv("WAQI_TOKEN")
    if not token:
        raise RuntimeError("Нет WAQI_TOKEN: получите бесплатный токен на https://aqicn.org/data-platform/token/ "
                           "и добавьте его в .env")
    return token


def _waqi(endpoint: str, params: dict | None = None) -> dict:
    data = get_json(f"{WAQI_URL}/{endpoint}", {**(params or {}), "token": _waqi_token()})
    if data.get("status") != "ok":
        raise RuntimeError(f"aqicn: {data.get('data')}")
    return data["data"]


def waqi_stations(bbox=None) -> pd.DataFrame:
    """Станции aqicn в прямоугольнике (lat1, lon1, lat2, lon2)."""
    bbox = bbox or load_config()["waqi"]["bbox"]
    items = _waqi("v2/map/bounds", {"latlng": ",".join(map(str, bbox))})
    return pd.DataFrame([{"uid": it["uid"], "name": (it.get("station") or {}).get("name"),
                          "lat": it["lat"], "lon": it["lon"]} for it in items])


def waqi_station_pm25(uid: int) -> dict | None:
    """Текущий PM2.5 станции: время (UTC), AQI и концентрация. None, если PM2.5 нет.

    Станция без данных отдаёт общий AQI «-» и нули во всех загрязнителях — это заглушка,
    а не чистый воздух, поэтому такие ответы пропускаются.
    """
    d = _waqi(f"feed/@{uid}/")
    aqi = ((d.get("iaqi") or {}).get("pm25") or {}).get("v")
    if aqi is None or not isinstance(d.get("aqi"), (int, float)) or float(aqi) <= 0:
        return None
    t = (d.get("time") or {}).get("iso")
    return {
        "uid": uid,
        "name": (d.get("city") or {}).get("name"),
        "time_utc": pd.Timestamp(t).tz_convert("UTC") if t else pd.NaT,
        "pm25_aqi": float(aqi),
        "pm25_ugm3": aqi_to_pm25(float(aqi)),
        "attribution": "; ".join(a.get("name", "") for a in d.get("attributions") or []),
    }


def waqi_current(bbox=None) -> pd.DataFrame:
    """Текущий PM2.5 всех станций aqicn в Алматы, свежие сверху."""
    stations = waqi_stations(bbox)

    def one(st):
        try:
            return st, waqi_station_pm25(st.uid)
        except (requests.RequestException, RuntimeError) as exc:
            print(f"  aqicn: станция {st.uid} пропущена ({exc})")
            return st, None

    # станции запрашиваются параллельно: по одной это занимало около 2 секунд
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(one, stations.itertuples()))
    rows = [{**r, "lat": st.lat, "lon": st.lon, "name": r["name"] or st.name} for st, r in results if r]
    cols = ["uid", "name", "lat", "lon", "time_utc", "pm25_aqi", "pm25_ugm3", "attribution"]
    df = pd.DataFrame(rows, columns=cols)
    return df.sort_values("time_utc", ascending=False, na_position="last").reset_index(drop=True)


# ---------------------------------------------------------------------------- main

def _save(df: pd.DataFrame, point_id: str, name: str):
    out_dir = path("raw") / point_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{name}.csv"
    df.to_csv(out, index=False)
    span = f"{df['time_utc'].min()} — {df['time_utc'].max()}" if len(df) else "пусто"
    print(f"  сохранено {out.relative_to(ROOT)}: {len(df)} строк, {span}")


def report_missing(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Доля часов без значения по месяцам (от полной сетки часов)."""
    if df.empty:
        return pd.DataFrame()
    full = pd.date_range(df["time_utc"].min().floor("D"), df["time_utc"].max(), freq="h")
    s = df.set_index("time_utc")[column].reindex(full)
    by_month = s.isna().groupby(s.index.strftime("%Y-%m")).mean().round(3)
    return by_month.rename("missing_share").to_frame()


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", type=date.fromisoformat, default=WEATHER_ARCHIVE_START)
    p.add_argument("--end", type=date.fromisoformat,
                   default=datetime.now(timezone.utc).date() - timedelta(days=1))
    p.add_argument("--only", nargs="+", choices=["openaq", "weather", "cams"],
                   default=["openaq", "weather", "cams"])
    p.add_argument("--openaq-source", choices=["archive", "api"], default="archive",
                   help="archive — открытый архив OpenAQ на AWS без ключа (по умолчанию); api — OpenAQ v3 с ключом")
    p.add_argument("--find-stations", action="store_true")
    p.add_argument("--location-info", type=int, metavar="ID")
    p.add_argument("--waqi", action="store_true", help="текущий PM2.5 станций aqicn в Алматы")
    return p.parse_args()


def main():
    args = parse_args()
    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 200)

    if args.find_stations:
        print(find_openaq_stations().to_string(index=False))
        return
    if args.waqi:
        print(waqi_current().drop(columns="attribution").to_string(index=False))
        return
    if args.location_info:
        loc = openaq_location(args.location_info)
        print(f"{loc['id']} {loc.get('name')}: {loc['coordinates']}")
        print(f"первое: {(loc.get('datetimeFirst') or {}).get('utc')}, "
              f"последнее: {(loc.get('datetimeLast') or {}).get('utc')}")
        for s in loc["sensors"]:
            print(f"  сенсор {s['id']}: {s['parameter']['name']} ({s['parameter'].get('units')})")
        return

    cfg = load_config()
    for point in cfg["points"]:
        pid, lat, lon = point["id"], point["lat"], point["lon"]
        print(f"== {pid} ({lat}, {lon}), {args.start} — {args.end}")

        if "openaq" in args.only and point.get("source") == "openaq":
            print(f"PM2.5 OpenAQ ({args.openaq_source})")
            if args.openaq_source == "archive":
                pm = download_openaq_archive(point["location_id"], args.start, args.end)
            else:
                loc = openaq_location(point["location_id"])
                sensor = pm25_sensor_id(loc)
                print(f"  сенсор {sensor}, последнее измерение {(loc.get('datetimeLast') or {}).get('utc')}")
                pm = download_openaq_hours(sensor, args.start, args.end)
            _save(pm, pid, "pm25_openaq")
            print(report_missing(pm, "pm25").to_string())

        if "weather" in args.only:
            print("Погода Open-Meteo")
            _save(download_open_meteo_weather(lat, lon, args.start, args.end), pid, "weather")

        if "cams" in args.only:
            print("CAMS pm2_5 Open-Meteo")
            _save(download_cams_pm25(lat, lon, args.start, args.end), pid, "cams")


if __name__ == "__main__":
    main()
