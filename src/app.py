"""Страница Streamlit: можно ли завтра проводить урок на улице.

Интерфейс на казахском (по умолчанию) и русском, переключатель — в боковой панели.
Тексты — в src/i18n.py.

Запуск: streamlit run src/app.py
"""
import json
import os
import sys
import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import ROOT, load_config, path  # noqa: E402
from i18n import DEFAULT_LANG, LANGS, figure_file, point_name, source_label, t  # noqa: E402
from predict import (describe_factor, forecast, get_inputs, load_bundle, model_path,  # noqa: E402
                     pm_age_hours, snapshot_dir, target_options, warm_up)
from prepare import local_tz  # noqa: E402
from recent import load_recent, summarize  # noqa: E402

cfg = load_config()
THRESHOLD = cfg["target"]["threshold_ugm3"]
COLOR_HEX = {"green": "#2e7d32", "yellow": "#f9a825", "red": "#c62828"}

st.set_page_config(page_title="Ashyq Aspan", page_icon="🌫️", layout="centered")

# Ключи — из .env локально или из Secrets на Streamlit Cloud (они попадают в переменные окружения).
# С ключом OpenAQ страница по умолчанию открывается в онлайн-режиме.
load_dotenv(ROOT / ".env")
HAS_KEYS = bool(os.getenv("OPENAQ_API_KEY"))


# ------------------------------------------------------------------------- загрузка

def real_artifacts_exist(point_id: str) -> bool:
    return model_path(False).exists() and (snapshot_dir(point_id, False) / "meta.json").exists()


@st.cache_resource(show_spinner=False)
def cached_bundle(demo: bool):
    return warm_up(load_bundle(demo))  # SHAP готовится один раз, а не при каждом прогнозе


@st.cache_data(ttl=900, show_spinner=False)
def cached_online(point_id: str, demo: bool):
    point = next(p for p in cfg["points"] if p["id"] == point_id)
    return get_inputs(point, "online", demo)


@st.cache_data(show_spinner=False)
def cached_snapshot(point_id: str, demo: bool, version: float):
    """version — время изменения файлов среза: новый срез сбрасывает кэш без перезапуска."""
    point = next(p for p in cfg["points"] if p["id"] == point_id)
    return get_inputs(point, "snapshot", demo)


def snapshot_version(point_id: str, demo: bool) -> float:
    d = snapshot_dir(point_id, demo)
    return max((f.stat().st_mtime for f in d.glob("*") if f.is_file()), default=0.0)


def load_metrics(demo: bool) -> dict:
    p = path("metrics")
    p = p.with_name(f"{p.stem}_demo_cams{p.suffix}") if demo else p
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def show_metrics_table(rows: list[dict], lang: str):
    cols = t(lang, "cols")
    table = pd.DataFrame(rows)
    table = table[table["horizon"].astype(str) == "all"].copy()
    table[cols["method"]] = table["method"].map(t(lang, "methods")).fillna(table["method"])
    table[cols["period"]] = table["period"].map(t(lang, "periods"))
    pr80 = [c for c in table.columns if c.startswith("precision_at_recall")]
    show = table[[cols["method"], cols["period"], "recall", "precision", "f1", "pr_auc", "brier"] + pr80].rename(
        columns={"recall": cols["recall"], "precision": cols["precision"], "f1": "F1", "pr_auc": "PR-AUC",
                 "brier": "Brier", **({pr80[0]: cols["pr80"]} if pr80 else {})})
    st.dataframe(show.round(3), hide_index=True, use_container_width=True)


def fmt_proba(p: float, lang: str) -> str:
    """Вероятность для человека: без «0 %» и «100 %», которые звучат как гарантия."""
    if p < 0.01:
        return t(lang, "proba_lt1")
    if p > 0.99:
        return t(lang, "proba_gt99")
    return f"{p:.0%}"


def fmt_local(ts: pd.Timestamp, with_date: bool = True) -> str:
    local = pd.Timestamp(ts).tz_convert(local_tz())
    return local.strftime("%d.%m.%Y %H:%M" if with_date else "%H:%M")


# --------------------------------------------------------------------------- шапка

with st.sidebar:
    lang = st.radio("Тіл / Язык", list(LANGS), format_func=LANGS.get, horizontal=True,
                    index=list(LANGS).index(DEFAULT_LANG))
L = lang
shift_labels = {name: t(L, f"shift_{name}", start=w["start"], end=w["end"]) for name, w in cfg["shifts"].items()}

st.title("Ashyq Aspan")
st.markdown(t(L, "lead", thr=THRESHOLD))

points_by_id = {p["id"]: p for p in cfg["points"]}
with st.sidebar:
    st.header(t(L, "settings"))
    point = points_by_id[st.selectbox(t(L, "point"), list(points_by_id),
                                      format_func=lambda pid: point_name(points_by_id[pid], L))]
    mode = st.radio(t(L, "data"), ["snapshot", "online"], format_func=lambda m: t(L, f"mode_{m}"),
                    help=t(L, "mode_help"), index=1 if HAS_KEYS else 0)

demo = not real_artifacts_exist(point["id"])
if demo:
    st.warning(t(L, "demo_warning"))

started = time.perf_counter()
try:
    bundle = cached_bundle(demo)
    with st.spinner(t(L, "loading")):
        try:
            if mode == "online":
                data = cached_online(point["id"], demo)
            else:
                data = cached_snapshot(point["id"], demo, snapshot_version(point["id"], demo))
        except Exception as exc:  # noqa: BLE001 — сбой онлайн-источника не должен ронять страницу
            if mode != "online":
                raise
            # честный запасной вариант: прогноз по сохранённому срезу, режим подписан как «срез»
            st.warning(t(L, "online_failed", exc=exc))
            mode = "snapshot"
            data = cached_snapshot(point["id"], demo, snapshot_version(point["id"], demo))
except Exception as exc:  # noqa: BLE001 — показываем любую ошибку загрузки понятным текстом
    st.error(t(L, "load_error", mode=t(L, f"mode_{mode}").lower(), exc=exc))
    if mode == "online":
        st.info(t(L, "switch_hint"))
    st.stop()

st.info(t(L, "info_line", badge=t(L, f"badge_{mode}"), when=fmt_local(data.as_of_utc),
          source=source_label(data.pm_source, L)))
if data.meta.get("from_archive"):
    st.caption(t(L, "archive_caption"))

age = pm_age_hours(data)
if age > cfg["forecast"]["max_pm_age_hours"]:
    age_text = t(L, "stale_none") if age == float("inf") else t(L, "stale_hours", h=f"{age:.0f}")
    st.warning(t(L, "stale_warning", age=age_text))

last_pm = data.pm[data.pm.index <= data.as_of_utc].dropna()
if len(last_pm):
    c1, c2 = st.columns(2)
    c1.metric(t(L, "pm_now" if mode == "online" else "pm_snapshot"), f"{last_pm.iloc[-1]:.0f} мкг/м³",
              help=t(L, "pm_last_help", when=fmt_local(last_pm.index[-1])))
    c2.metric(t(L, "pm_24h"), f"{last_pm.tail(24).mean():.0f} мкг/м³")

# ------------------------------------------------------------------------ выбор

options = target_options(data.as_of_utc)
day_names = t(L, "day_names")
col_day, col_shift = st.columns(2)
day_labels = [f"{day_names[i]}, {o['date'].strftime('%d.%m')}" for i, o in enumerate(options)]
day_idx = col_day.radio(t(L, "day"), range(len(options)), format_func=lambda i: day_labels[i], horizontal=True)
shift = col_shift.radio(t(L, "shift"), list(shift_labels), format_func=shift_labels.get, horizontal=True)
choice = options[day_idx]

if not choice["available"]:
    date_text = choice["date"].strftime("%d.%m")
    why = t(L, "unavail_why", time=fmt_local(data.as_of_utc, with_date=False))
    if mode == "online":
        st.warning(t(L, "unavail_online", date=date_text) + why)
    else:
        st.warning(t(L, "unavail_snapshot", date=date_text) + why + t(L, "unavail_snapshot_hint"))
    st.stop()

# ----------------------------------------------------------------------- прогноз

with st.spinner(t(L, "computing")):
    pred, X = forecast(bundle, data, choice["date"], shift)
elapsed = time.perf_counter() - started

color_name, advice = t(L, "colors")[pred.color]
header = t(L, "card_header", date=choice["date"].strftime("%d.%m.%Y"), shift=shift_labels[shift].lower())
proba_line = t(L, "card_proba", thr=THRESHOLD, p=fmt_proba(pred.probability, L))
st.markdown(
    f"""<div style="border-radius:12px;padding:20px 24px;background:{COLOR_HEX[pred.color]};color:white;margin:8px 0 4px">
    <div style="font-size:15px;opacity:.9">{header}</div>
    <div style="font-size:30px;font-weight:700;margin:4px 0">{color_name}: {advice}</div>
    <div style="font-size:18px">{proba_line}</div>
    </div>""", unsafe_allow_html=True)
th = bundle["thresholds"]
st.caption(t(L, "issued", when=fmt_local(pred.issue_time_utc), h=pred.horizon, y=f"{th['yellow_from']:.0%}",
             r=f"{th['red_from']:.0%}"))
st.caption(t(L, "disclaimer"))
st.caption(t(L, "response_time", s=f"{elapsed:.1f}"))

st.subheader(t(L, "why_header"))
for name, value, contribution in pred.top_factors:
    arrow = "🔺" if contribution > 0 else "🔻"
    st.markdown(f"{arrow} {describe_factor(name, value, contribution, L)}")
st.caption(t(L, "why_caption"))

# ------------------------------------------------------------------------ контекст

st.subheader(t(L, "chart_header"))
start = data.as_of_utc - pd.Timedelta(hours=72)
end = data.as_of_utc + pd.Timedelta(hours=60)
measured = data.pm[(data.pm.index >= start) & (data.pm.index <= data.as_of_utc)]
cams = data.cams["cams_pm2_5"]
cams = cams[(cams.index >= start) & (cams.index <= end)]
series = "series"
chart_df = pd.concat([
    pd.DataFrame({"time": measured.index, "pm25": measured.values,
                  series: t(L, "series_measured_demo" if data.demo_cams else "series_measured")}),
    pd.DataFrame({"time": cams.index, "pm25": cams.values, series: t(L, "series_cams")}),
])
chart_df["time"] = chart_df["time"].dt.tz_convert(local_tz()).dt.tz_localize(None)
# порядок рядов фиксирован: измерения — первая сплошная линия на любом языке
order = list(dict.fromkeys(chart_df[series]))
lines = alt.Chart(chart_df).mark_line().encode(
    x=alt.X("time:T", title=t(L, "axis_time"), axis=alt.Axis(format="%d.%m %H:%M", labelAngle=0, tickCount=6)),
    y=alt.Y("pm25:Q", title="PM2.5, мкг/м³"),
    color=alt.Color(f"{series}:N", title=None, scale=alt.Scale(domain=order),
                    legend=alt.Legend(orient="bottom", labelLimit=300)),
    strokeDash=alt.StrokeDash(f"{series}:N", scale=alt.Scale(domain=order, range=[[1, 0], [4, 3]]), legend=None),
    tooltip=[alt.Tooltip("time:T", title=t(L, "tooltip_time"), format="%d.%m %H:%M"), f"{series}:N",
             alt.Tooltip("pm25:Q", title="PM2.5", format=".0f")],
)
rule = alt.Chart(pd.DataFrame({"y": [THRESHOLD]})).mark_rule(color="#c62828", strokeDash=[4, 4]).encode(y="y:Q")
now_local = pd.Timestamp(data.as_of_utc).tz_convert(local_tz()).tz_localize(None)
now_rule = alt.Chart(pd.DataFrame({"x": [now_local]})).mark_rule(color="grey").encode(x="x:T")
st.altair_chart(lines + rule + now_rule, use_container_width=True)
st.caption(t(L, "chart_caption", thr=THRESHOLD))

# ------------------------------------------------------ как модель угадывала последние дни


@st.cache_data(show_spinner=False)
def cached_recent(point_id: str, version: float):
    return load_recent(point_id)


def recent_version(point_id: str) -> float:
    f = snapshot_dir(point_id) / "recent.csv"
    return f.stat().st_mtime if f.exists() else 0.0


recent = None if demo else cached_recent(point["id"], recent_version(point["id"]))
if recent is not None:
    rt, rmeta = recent
    days = rmeta.get("days", rt["date"].nunique())
    st.subheader(t(L, "recent_header", days=days))
    sm = summarize(rt)
    c1, c2, c3 = st.columns(3)
    c1.metric(t(L, "recent_m_caught"), t(L, "recent_of", a=sm["caught"] + sm["warned"], b=sm["dirty"]),
              help=t(L, "recent_m_caught_help"))
    c2.metric(t(L, "recent_m_missed"), t(L, "recent_of", a=sm["missed"], b=sm["dirty"]),
              help=t(L, "recent_m_missed_help"))
    c3.metric(t(L, "recent_m_false"), t(L, "recent_of", a=sm["false_alarm"], b=sm["clean"]),
              help=t(L, "recent_m_false_help"))

    color_names = {c: t(L, "colors")[c][0].split(" ", 1)[-1] for c in COLOR_HEX}
    outcome_names = t(L, "outcomes")
    shift_short = {name: t(L, f"recent_shift_{name}") for name in cfg["shifts"]}
    cd = rt.assign(
        day=rt["date"].dt.strftime("%d.%m"),
        shift_label=rt["shift"].map(shift_short),
        forecast=rt["color"].map(color_names),
        proba_text=[fmt_proba(p, L) for p in rt["probability"]],
        fact=rt["pm25_mean"].round(0),
        outcome_text=rt["outcome"].map(outcome_names),
        fact_mark=[t(L, "recent_fact_dirty") if e == 1 else (t(L, "recent_fact_nodata") if pd.isna(e) else None)
                   for e in rt["exceeded"]],
    )
    days_order = list(dict.fromkeys(cd["day"]))
    shift_order = list(shift_short.values())
    base = alt.Chart(cd).encode(
        x=alt.X("day:O", sort=days_order, title=None,
                axis=alt.Axis(labelAngle=0, labelOverlap=True, ticks=False, domain=False)),
        y=alt.Y("shift_label:N", sort=shift_order, title=None, axis=alt.Axis(ticks=False, domain=False)),
    ).properties(height=alt.Step(34))
    tooltip = [alt.Tooltip("day:O", title=t(L, "col_date")), alt.Tooltip("shift_label:N", title=t(L, "shift")),
               alt.Tooltip("forecast:N", title=t(L, "col_forecast")),
               alt.Tooltip("proba_text:N", title=t(L, "col_probability")),
               alt.Tooltip("fact:Q", title=t(L, "col_fact")), alt.Tooltip("outcome_text:N", title=t(L, "col_outcome"))]
    cells = base.mark_rect(cornerRadius=4, stroke="white", strokeWidth=2).encode(
        color=alt.Color("forecast:N", title=t(L, "recent_legend_forecast"),
                        scale=alt.Scale(domain=[color_names[c] for c in COLOR_HEX], range=list(COLOR_HEX.values())),
                        legend=alt.Legend(orient="bottom", labelLimit=300)),
        tooltip=tooltip,
    )
    # «нет данных» — только если такие смены есть, иначе в легенде пустой пункт
    fact_domain, fact_shapes, fact_colors = [t(L, "recent_fact_dirty")], ["circle"], ["#212121"]
    if rt["exceeded"].isna().any():
        fact_domain, fact_shapes, fact_colors = (fact_domain + [t(L, "recent_fact_nodata")],
                                                 fact_shapes + ["cross"], fact_colors + ["#757575"])
    marks = base.transform_filter("datum.fact_mark != null").mark_point(filled=True, size=70, opacity=1).encode(
        shape=alt.Shape("fact_mark:N", title=t(L, "recent_legend_fact"),
                        scale=alt.Scale(domain=fact_domain, range=fact_shapes),
                        legend=alt.Legend(orient="bottom", labelLimit=300)),
        color=alt.Color("fact_mark:N", scale=alt.Scale(domain=fact_domain, range=fact_colors),
                        legend=None),
        stroke=alt.value("white"), strokeWidth=alt.value(1.5),
        tooltip=tooltip,
    )
    st.altair_chart((cells + marks).resolve_scale(color="independent"),
                    use_container_width=True)
    when = fmt_local(pd.Timestamp(rmeta["as_of_utc"])) if rmeta.get("as_of_utc") else "—"
    st.caption(t(L, "recent_caption", thr=THRESHOLD, when=when))
    with st.expander(t(L, "recent_table")):
        st.dataframe(cd.rename(columns={"day": t(L, "col_date"), "shift_label": t(L, "shift"),
                                        "forecast": t(L, "col_forecast"), "proba_text": t(L, "col_probability"),
                                        "fact": t(L, "col_fact"), "outcome_text": t(L, "col_outcome")})
                     [[t(L, "col_date"), t(L, "shift"), t(L, "col_forecast"), t(L, "col_probability"),
                       t(L, "col_fact"), t(L, "col_outcome")]],
                     hide_index=True, use_container_width=True)

# --------------------------------------------------------- текущие значения по районам

st.subheader(t(L, "districts_header"))
districts = data.districts
if districts is not None and len(districts):
    max_age = cfg["waqi"]["max_age_hours"]
    d = districts.copy()
    d_age = (pd.Timestamp(data.as_of_utc) - d["time_utc"]).dt.total_seconds() / 3600
    measured_col, rating_col, station_col = t(L, "col_measured"), t(L, "col_rating"), t(L, "col_station")
    d[measured_col] = d["time_utc"].dt.tz_convert(local_tz()).dt.strftime("%d.%m %H:%M") + \
        d_age.map(lambda h: t(L, "stale_mark") if h > max_age else "")
    d[rating_col] = d["pm25_ugm3"].map(lambda v: t(L, "above") if v > THRESHOLD else t(L, "below"))
    table = d.rename(columns={"name": station_col, "pm25_ugm3": "PM2.5, мкг/м³", "pm25_aqi": "AQI"})
    st.dataframe(table[[station_col, "PM2.5, мкг/м³", "AQI", rating_col, measured_col]],
                 hide_index=True, use_container_width=True)
    st.caption(t(L, "districts_caption", table=cfg["waqi"]["aqi_breakpoints"].replace("epa_", "")))
elif data.meta.get("districts_error"):
    st.caption(t(L, "districts_error", err=data.meta["districts_error"]))
else:
    st.caption(t(L, "districts_none"))

# ------------------------------------------------------------------------ о модели

with st.expander(t(L, "about")):
    metrics = load_metrics(demo)
    info = metrics.get("info", {})
    rows = metrics.get("evaluation") or metrics.get("baselines") or []
    st.markdown(t(L, "about_text"))
    if info:
        train_p, test_p = info.get("train_period", ["?", "?"]), info.get("test_period", ["?", "?"])
        st.markdown(t(L, "about_periods", a=train_p[0], b=train_p[1], c=test_p[0], d=test_p[1],
                      e=str(info.get("trained_at", "?"))[:10]))
    if rows:
        show_metrics_table(rows, L)
        st.caption(t(L, "metrics_caption"))
    transfer, t_info = metrics.get("transfer"), metrics.get("transfer_info", {})
    if transfer:
        period = t_info.get("period", ["?", "?"])
        ratio = t_info.get("pm_to_cams_ratio_heating", {})
        st.markdown(t(L, "transfer_text", src=t_info.get("source_point_id"), dst=t_info.get("point_id"),
                      a=period[0], b=period[1]))
        show_metrics_table(transfer, L)
        if ratio:
            pairs = ", ".join(f"{k} — {v:.2f}" for k, v in ratio.items() if v is not None)
            st.caption(t(L, "ratio_caption", pairs=pairs))
    check = [r for r in metrics.get("forecast_check") or [] if r["method"].startswith("model")]
    if check:
        st.markdown(t(L, "check_text"))
        show_metrics_table(check, L)
    fig_dir = path("figures") / ("demo_cams" if demo else "")
    for stem in ("confusion_matrix", "calibration_curve", "feature_importance"):
        # график на языке страницы; если его нет (старая модель) — русский
        for name in (figure_file(stem, L), figure_file(stem, "ru")):
            if (fig_dir / name).exists():
                st.image(str(fig_dir / name))
                break
    st.markdown(t(L, "limits", thr=THRESHOLD))

st.divider()
st.caption(t(L, "footer"))
