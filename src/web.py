"""Веб-интерфейс Ashyq Aspan: FastAPI отдаёт страницу из web/ и данные прогноза в JSON.

Модель, входные данные и тексты — те же, что у страницы Streamlit (predict.py, recent.py, i18n.py).
Один запрос /api/state собирает всё для точки: прогнозы на все доступные дни и смены,
график, блок «последние 30 дней», районы и метрики, — поэтому переключение дня, смены
и языка на странице мгновенное.

Запуск:  python src/web.py            # http://localhost:8000
         python src/web.py --port 8080
"""
import argparse
import json
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import ROOT, load_config, path  # noqa: E402
from i18n import LANGS, UI, figure_file, point_name, source_label, t  # noqa: E402
from predict import (describe_factor, fetch_online, forecast, load_bundle, load_snapshot, model_path,  # noqa: E402
                     pm_age_hours, snapshot_dir, target_options, warm_up)
from prepare import local_tz  # noqa: E402
from recent import load_recent, summarize  # noqa: E402

load_dotenv(ROOT / ".env")
WEB_DIR = ROOT / "web"
CFG = load_config()
THRESHOLD = CFG["target"]["threshold_ugm3"]
ONLINE_TTL_S = 900

app = FastAPI(title="Ashyq Aspan", docs_url=None, redoc_url=None)
_lock = threading.Lock()
_bundles: dict[bool, dict] = {}
_online: dict[tuple[str, bool], tuple[float, object]] = {}


# ------------------------------------------------------------------------ загрузка

def has_keys() -> bool:
    return bool(os.getenv("OPENAQ_API_KEY"))


def is_demo(point_id: str) -> bool:
    """Нет настоящей модели или среза для точки — работаем в демо-режиме (CAMS вместо измерений)."""
    return not (model_path(False).exists() and (snapshot_dir(point_id) / "meta.json").exists())


def bundle_for(demo: bool) -> dict:
    with _lock:
        if demo not in _bundles:
            _bundles[demo] = warm_up(load_bundle(demo))
        return _bundles[demo]


def online_data(point: dict, demo: bool):
    key = (point["id"], demo)
    cached = _online.get(key)
    if cached and time.time() - cached[0] < ONLINE_TTL_S:
        return cached[1]
    data = fetch_online(point, demo)
    _online[key] = (time.time(), data)
    return data


def get_point(point_id: str) -> dict:
    for p in CFG["points"]:
        if p["id"] == point_id:
            return p
    raise HTTPException(404, f"Нет точки {point_id}")


def local_str(ts, fmt="%d.%m.%Y %H:%M") -> str:
    return pd.Timestamp(ts).tz_convert(local_tz()).strftime(fmt)


def iso_local(ts) -> str:
    return pd.Timestamp(ts).tz_convert(local_tz()).strftime("%Y-%m-%dT%H:%M")


def fmt_proba(p: float, lang: str) -> str:
    if p < 0.01:
        return t(lang, "proba_lt1")
    if p > 0.99:
        return t(lang, "proba_gt99")
    return f"{p:.0%}"


def clean(v):
    """NaN и numpy-типы → JSON."""
    if v is None:
        return None
    if isinstance(v, (np.floating, float)):
        return None if np.isnan(v) else round(float(v), 4)
    if isinstance(v, np.integer):
        return int(v)
    return v


def series_points(s: pd.Series) -> list[list]:
    s = s.dropna()
    return [[iso_local(ts), round(float(v), 1)] for ts, v in s.items()]


def metrics_rows(rows: list[dict], lang: str) -> list[dict]:
    methods, periods = t(lang, "methods"), t(lang, "periods")
    out = []
    for r in rows or []:
        if str(r.get("horizon")) != "all":
            continue
        out.append({
            "method": methods.get(r["method"], r["method"]), "key": r["method"],
            "period": periods.get(r["period"], r["period"]),
            **{k: clean(r.get(k)) for k in ("recall", "precision", "f1", "pr_auc", "brier")},
        })
    return out


# --------------------------------------------------------------------- состояние

def build_state(point_id: str, mode: str, lang: str) -> dict:
    started = time.perf_counter()
    point = get_point(point_id)
    demo = is_demo(point_id)
    bundle = bundle_for(demo)
    notices = []
    if demo:
        notices.append({"level": "warning", "text": t(lang, "demo_warning")})

    if mode == "online":
        try:
            data = online_data(point, demo)
        except Exception as exc:  # noqa: BLE001 — сбой онлайн-источника не роняет страницу
            notices.append({"level": "warning", "text": t(lang, "online_failed", exc=exc)})
            mode = "snapshot"
            data = load_snapshot(point_id, demo)
    else:
        data = load_snapshot(point_id, demo)

    age = pm_age_hours(data)
    if age > CFG["forecast"]["max_pm_age_hours"]:
        age_text = t(lang, "stale_none") if age == float("inf") else t(lang, "stale_hours", h=f"{age:.0f}")
        notices.append({"level": "warning", "text": t(lang, "stale_warning", age=age_text)})
    if data.meta.get("from_archive"):
        notices.append({"level": "info", "text": t(lang, "archive_caption")})

    last_pm = data.pm[data.pm.index <= data.as_of_utc].dropna()
    th = bundle["thresholds"]

    # прогнозы на все доступные дни и смены — переключение на странице без запросов
    options, forecasts = [], {}
    day_names = t(lang, "day_names")
    colors = t(lang, "colors")
    for i, o in enumerate(target_options(data.as_of_utc)):
        d = o["date"]
        opt = {"date": d.isoformat(), "label": f"{day_names[i]}, {d.strftime('%d.%m')}",
               "available": o["available"], "horizon": o["horizon"]}
        if not o["available"]:
            why = t(lang, "unavail_why", time=local_str(data.as_of_utc, "%H:%M"))
            opt["unavailable_text"] = (t(lang, "unavail_online", date=d.strftime("%d.%m")) + why if mode == "online"
                                       else t(lang, "unavail_snapshot", date=d.strftime("%d.%m")) + why
                                       + t(lang, "unavail_snapshot_hint"))
        options.append(opt)
        if not o["available"]:
            continue
        for shift in CFG["shifts"]:
            pred, _ = forecast(bundle, data, d, shift)
            name, advice = colors[pred.color]
            forecasts[f"{d.isoformat()}|{shift}"] = {
                "probability": round(float(pred.probability), 4),
                "proba_text": fmt_proba(pred.probability, lang),
                "color": pred.color, "color_name": name.split(" ", 1)[-1], "advice": advice,
                "issued": t(lang, "issued", when=local_str(pred.issue_time_utc), h=pred.horizon,
                            y=f"{th['yellow_from']:.0%}", r=f"{th['red_from']:.0%}"),
                "factors": [{"text": describe_factor(n, v, c, lang), "up": bool(c > 0)}
                            for n, v, c in pred.top_factors],
            }

    # график: 72 часа измерений и CAMS до конца послезавтра
    start = data.as_of_utc - pd.Timedelta(hours=72)
    end = data.as_of_utc + pd.Timedelta(hours=60)
    measured = data.pm[(data.pm.index >= start) & (data.pm.index <= data.as_of_utc)]
    cams = data.cams["cams_pm2_5"]
    cams = cams[(cams.index >= start) & (cams.index <= end)]

    recent = None
    loaded = None if demo else load_recent(point_id)
    if loaded is not None:
        table, meta = loaded
        outcomes = t(lang, "outcomes")
        recent = {
            "days": meta.get("days", int(table["date"].nunique())),
            "summary": summarize(table),
            "as_of": local_str(meta["as_of_utc"]) if meta.get("as_of_utc") else None,
            "cells": [{"date": r.date.strftime("%Y-%m-%d"), "day": r.date.strftime("%d.%m"), "shift": r.shift,
                       "color": r.color, "probability": clean(r.probability),
                       "proba_text": fmt_proba(r.probability, lang),
                       "pm25": clean(r.pm25_mean), "exceeded": None if pd.isna(r.exceeded) else int(r.exceeded),
                       "outcome": r.outcome, "outcome_text": outcomes.get(r.outcome, r.outcome)}
                      for r in table.itertuples()],
        }

    districts, districts_note = [], None
    if data.districts is not None and len(data.districts):
        max_age = CFG["waqi"]["max_age_hours"]
        for r in data.districts.itertuples():
            age_h = (pd.Timestamp(data.as_of_utc) - r.time_utc).total_seconds() / 3600
            districts.append({"name": r.name, "pm25": clean(r.pm25_ugm3), "aqi": clean(r.pm25_aqi),
                              "time": local_str(r.time_utc, "%d.%m %H:%M"), "stale": bool(age_h > max_age),
                              "above": bool(r.pm25_ugm3 > THRESHOLD)})
        districts.sort(key=lambda d: -(d["pm25"] or 0))
    elif data.meta.get("districts_error"):
        districts_note = t(lang, "districts_error", err=data.meta["districts_error"])
    else:
        districts_note = t(lang, "districts_none")

    m = path("metrics")
    m = m.with_name(f"{m.stem}_demo_cams{m.suffix}") if demo else m
    metrics = json.loads(m.read_text(encoding="utf-8")) if m.exists() else {}
    info, t_info = metrics.get("info", {}), metrics.get("transfer_info", {})
    train_p, test_p = info.get("train_period", ["?", "?"]), info.get("test_period", ["?", "?"])
    period = t_info.get("period", ["?", "?"])
    fig_dir = path("figures") / ("demo_cams" if demo else "")
    figures = []
    for stem in ("confusion_matrix", "calibration_curve", "feature_importance"):
        for name in (figure_file(stem, lang), figure_file(stem, "ru")):
            if (fig_dir / name).exists():
                figures.append(f"/figures/{'demo_cams/' if demo else ''}{name}")
                break

    return {
        "point": point_id, "mode": mode, "demo": demo, "lang": lang, "threshold": THRESHOLD,
        "notices": notices,
        "info_line": t(lang, "info_line", badge=t(lang, f"badge_{mode}"), when=local_str(data.as_of_utc),
                       source=source_label(data.pm_source, lang)),
        "as_of": iso_local(data.as_of_utc),
        "pm_now": clean(last_pm.iloc[-1]) if len(last_pm) else None,
        "pm_now_label": t(lang, "pm_now" if mode == "online" else "pm_snapshot"),
        "pm_now_time": local_str(last_pm.index[-1], "%d.%m %H:%M") if len(last_pm) else None,
        "pm_24h": clean(last_pm.tail(24).mean()) if len(last_pm) else None,
        "thresholds": {k: float(v) for k, v in th.items()},
        "options": options, "forecasts": forecasts,
        "chart": {"measured": series_points(measured), "cams": series_points(cams),
                  "measured_label": t(lang, "series_measured_demo" if data.demo_cams else "series_measured")},
        "recent": recent,
        "districts": districts, "districts_note": districts_note,
        "model": {
            "periods": t(lang, "about_periods", a=train_p[0], b=train_p[1], c=test_p[0], d=test_p[1],
                         e=str(info.get("trained_at", "?"))[:10]) if info else None,
            "evaluation": metrics_rows(metrics.get("evaluation") or metrics.get("baselines"), lang),
            "transfer_text": t(lang, "transfer_text", src=t_info.get("source_point_id"), dst=t_info.get("point_id"),
                               a=period[0], b=period[1]) if t_info else None,
            "transfer": metrics_rows(metrics.get("transfer"), lang),
            "check": [r for r in metrics_rows(metrics.get("forecast_check"), lang) if r["key"].startswith("model")],
            "figures": figures,
        },
        "elapsed_s": round(time.perf_counter() - started, 2),
    }


# --------------------------------------------------------------------------- маршруты

@app.get("/api/config")
def api_config():
    langs = {}
    for lang in LANGS:
        ui = dict(UI[lang])
        ui["shift_labels"] = {n: t(lang, f"shift_{n}", start=w["start"], end=w["end"])
                              for n, w in CFG["shifts"].items()}
        ui["lead"] = t(lang, "lead", thr=THRESHOLD)
        ui["chart_caption"] = t(lang, "chart_caption", thr=THRESHOLD)
        ui["limits"] = t(lang, "limits", thr=THRESHOLD)
        langs[lang] = ui
    return {
        "langs": LANGS, "default_lang": "kk", "default_mode": "online" if has_keys() else "snapshot",
        "threshold": THRESHOLD,
        "points": [{"id": p["id"], "names": {lang: point_name(p, lang) for lang in LANGS},
                    "role": p.get("role")} for p in CFG["points"]],
        "default_point": next((p["id"] for p in CFG["points"] if p.get("role") == "serve"), CFG["points"][0]["id"]),
        "ui": langs,
    }


@app.get("/api/state")
def api_state(point: str = Query(...), mode: str = Query("snapshot", pattern="^(online|snapshot)$"),
              lang: str = Query("kk", pattern="^(kk|ru)$")):
    try:
        return JSONResponse(build_state(point, mode, lang))
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 — понятная ошибка вместо трассировки
        return JSONResponse({"error": t(lang, "load_error", mode=t(lang, f"mode_{mode}").lower(), exc=exc)},
                            status_code=503)


@app.get("/")
def index():
    return FileResponse(WEB_DIR / "index.html")


app.mount("/figures", StaticFiles(directory=path("figures")), name="figures")
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


def main():
    import uvicorn

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    args = p.parse_args()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
