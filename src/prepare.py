"""Очистка ряда PM2.5, агрегация по сменам и целевая переменная.

Правила (config.yaml -> cleaning, target, shifts):
- значения < 0 и > 1000 мкг/м³ удаляются как сбои датчика;
- ряд приводится к полной почасовой сетке, пропуски до 2 часов подряд
  интерполируются, более длинные остаются пропусками;
- время переводится в Asia/Almaty (UTC+6 до 01.03.2024, UTC+5 после);
- смена учитывается, если в ней есть >= 4 из 5 часовых значений;
- target = 1, если среднее за смену > threshold_ugm3, иначе 0.

Запуск:
    python src/prepare.py               # PM2.5 из data/raw/<point>/pm25_openaq.csv
    python src/prepare.py --demo-cams   # проверка конвейера на CAMS вместо измерений
Результат: data/interim/<point>/{pm25_hourly,shifts}.csv
"""
import argparse
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from config import ROOT, load_config, path


def local_tz() -> ZoneInfo:
    # zoneinfo берёт базу из пакета tzdata: в нём есть переход Алматы на UTC+5
    return ZoneInfo(load_config()["timezone"])


def clean_hourly(df: pd.DataFrame, column: str = "pm25") -> pd.Series:
    """Почасовой ряд на полной сетке UTC с удалёнными сбоями и заполненными короткими пропусками.

    df: столбцы time_utc и column. Возвращает Series с индексом time_utc (UTC).
    """
    cfg = load_config()["cleaning"]
    s = df.assign(time_utc=pd.to_datetime(df["time_utc"], utc=True)) \
          .set_index("time_utc")[column].astype(float)
    s = s[~s.index.duplicated(keep="first")].sort_index()
    s = s.where((s >= cfg["min_valid"]) & (s <= cfg["max_valid"]))

    grid = pd.date_range(s.index.min().floor("h"), s.index.max().floor("h"), freq="h", tz="UTC")
    s = s.reindex(grid)
    s.index.name = "time_utc"
    return fill_short_gaps(s, cfg["max_interp_gap_hours"])


def fill_short_gaps(s: pd.Series, max_gap: int) -> pd.Series:
    """Линейная интерполяция только внутри пропусков длиной <= max_gap часов.

    pandas.interpolate(limit=...) частично заполняет и длинные пропуски,
    поэтому длину каждого пропуска считаем явно.
    """
    is_na = s.isna()
    run_id = (is_na != is_na.shift()).cumsum()
    run_len = is_na.groupby(run_id).transform("sum")
    interpolated = s.interpolate(method="linear", limit_area="inside")
    fill = is_na & (run_len <= max_gap) & interpolated.notna()
    return s.where(~fill, interpolated)


def _shift_hours() -> dict[str, list[int]]:
    """Часы начала, входящие в каждую смену: 08:00–13:00 -> [8, 9, 10, 11, 12]."""
    result = {}
    for name, window in load_config()["shifts"].items():
        start = int(window["start"].split(":")[0])
        end = int(window["end"].split(":")[0])
        result[name] = list(range(start, end))
    return result


def aggregate_shifts(hourly: pd.Series) -> pd.DataFrame:
    """Среднее за смену, число часов и целевая переменная.

    hourly: Series с индексом UTC (результат clean_hourly). Значение часа
    относится к его началу: час 08:00 покрывает 08:00–09:00.
    Возвращает строки для всех дат и смен; у неполных смен target = <NA>.
    """
    cfg = load_config()["target"]
    local = hourly.copy()
    local.index = local.index.tz_convert(local_tz())

    frames = []
    for name, hours in _shift_hours().items():
        part = local[local.index.hour.isin(hours)]
        grouped = part.groupby(part.index.date)
        frames.append(pd.DataFrame({
            "date": list(grouped.groups.keys()),
            "shift": name,
            "pm25_mean": grouped.mean().values,
            "n_hours": grouped.count().values,
        }))
    out = pd.concat(frames, ignore_index=True)

    valid = out["n_hours"] >= cfg["min_hours_per_shift"]
    out.loc[~valid, "pm25_mean"] = np.nan
    out["target"] = (out["pm25_mean"] > cfg["threshold_ugm3"]).astype("Int64")
    out.loc[~valid, "target"] = pd.NA
    out["date"] = pd.to_datetime(out["date"])
    return out.sort_values(["date", "shift"]).reset_index(drop=True)


def summarize(shifts: pd.DataFrame) -> pd.DataFrame:
    """Сводка по годам: число смен, доля пригодных, доля превышений (всего и в отопительный сезон)."""
    heating = load_config()["split"]["heating_season_months"]
    df = shifts.assign(year=shifts["date"].dt.year,
                       heating=shifts["date"].dt.month.isin(heating))
    rows = []
    for year, g in df.groupby("year"):
        v = g.dropna(subset=["target"])
        vh = v[v["heating"]]
        rows.append({
            "year": year,
            "shifts": len(g),
            "valid_share": round(len(v) / len(g), 3),
            "exceed_rate": round(v["target"].mean(), 3) if len(v) else np.nan,
            "exceed_rate_heating": round(vh["target"].mean(), 3) if len(vh) else np.nan,
            "exceed_count": int(v["target"].sum()),
        })
    return pd.DataFrame(rows)


def prepare_point(point_id: str, demo_cams: bool = False) -> pd.DataFrame:
    raw_dir = path("raw") / point_id
    if demo_cams:
        raw = pd.read_csv(raw_dir / "cams.csv").rename(columns={"cams_pm2_5": "pm25"})
    else:
        raw = pd.read_csv(raw_dir / "pm25_openaq.csv")

    hourly = clean_hourly(raw, "pm25")
    shifts = aggregate_shifts(hourly)

    out_dir = path("interim") / point_id
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_demo_cams" if demo_cams else ""
    hourly.rename("pm25").to_frame().to_csv(out_dir / f"pm25_hourly{suffix}.csv")
    shifts.to_csv(out_dir / f"shifts{suffix}.csv", index=False)
    print(f"  сохранено в {out_dir.relative_to(ROOT)}: {len(hourly)} часов, {len(shifts)} смен")
    return shifts


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo-cams", action="store_true",
                   help="использовать CAMS вместо измерений (только для проверки кода)")
    args = p.parse_args()
    pd.set_option("display.width", 200)

    for point in load_config()["points"]:
        print(f"== {point['id']}" + (" [ДЕМО: CAMS вместо измерений]" if args.demo_cams else ""))
        shifts = prepare_point(point["id"], args.demo_cams)
        print(summarize(shifts).to_string(index=False))


if __name__ == "__main__":
    main()
