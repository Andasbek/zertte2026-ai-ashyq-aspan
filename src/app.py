"""Страница Streamlit: можно ли завтра проводить урок на улице.

Запуск: streamlit run src/app.py
"""
import json
import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import load_config, path  # noqa: E402
from predict import (describe_factor, forecast, get_inputs, load_bundle, model_path,  # noqa: E402
                     pm_age_hours, snapshot_dir, target_options)
from prepare import local_tz  # noqa: E402

cfg = load_config()
THRESHOLD = cfg["target"]["threshold_ugm3"]
SHIFT_LABELS = {name: f"{'Первая' if name == 'first' else 'Вторая'} ({w['start']}–{w['end']})"
                for name, w in cfg["shifts"].items()}
COLORS = {
    "green": ("#2e7d32", "🟢 Зелёный", "Можно проводить урок на улице."),
    "yellow": ("#f9a825", "🟡 Жёлтый",
               "Урок на улице возможен, но без интенсивной нагрузки. Утром проверьте текущие показания."),
    "red": ("#c62828", "🔴 Красный", "Лучше провести урок в помещении."),
}
METHOD_LABELS = {"model": "Наша модель", "persistence": "«Завтра как сегодня»",
                 "climatology": "Климатология", "cams_raw": "CAMS без поправки"}

st.set_page_config(page_title="Ashyq Aspan — урок на улице?", page_icon="🌫️", layout="centered")


# ------------------------------------------------------------------------- загрузка

def real_artifacts_exist(point_id: str) -> bool:
    return model_path(False).exists() and (snapshot_dir(point_id, False) / "meta.json").exists()


@st.cache_resource(show_spinner=False)
def cached_bundle(demo: bool):
    return load_bundle(demo)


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


def show_metrics_table(rows: list[dict]):
    table = pd.DataFrame(rows)
    table = table[table["horizon"].astype(str) == "all"].copy()
    table["Метод"] = table["method"].map(METHOD_LABELS).fillna(table["method"])
    table["Период"] = table["period"].map({"year": "весь год", "heating": "отопительный сезон"})
    pr80 = [c for c in table.columns if c.startswith("precision_at_recall")]
    show = table[["Метод", "Период", "recall", "precision", "f1", "pr_auc", "brier"] + pr80].rename(columns={
        "recall": "Полнота", "precision": "Точность", "f1": "F1", "pr_auc": "PR-AUC",
        "brier": "Brier", **({pr80[0]: "Точность при полноте 0,8"} if pr80 else {})})
    st.dataframe(show.round(3), hide_index=True, use_container_width=True)


def fmt_proba(p: float) -> str:
    """Вероятность для человека: без «0 %» и «100 %», которые звучат как гарантия."""
    if p < 0.01:
        return "менее 1 %"
    if p > 0.99:
        return "более 99 %"
    return f"{p:.0%}"


def fmt_local(ts: pd.Timestamp, with_date: bool = True) -> str:
    local = pd.Timestamp(ts).tz_convert(local_tz())
    return local.strftime("%d.%m.%Y %H:%M" if with_date else "%H:%M")


# --------------------------------------------------------------------------- шапка

st.title("Ashyq Aspan")
st.markdown("**Можно ли завтра проводить урок физкультуры на улице?** "
            f"Прогноз вероятности того, что средний PM2.5 за смену превысит {THRESHOLD} мкг/м³.")

point_names = {p["name"]: p for p in cfg["points"]}
with st.sidebar:
    st.header("Настройки")
    point = point_names[st.selectbox("Точка", list(point_names))]
    mode_label = st.radio("Данные", ["Сохранённый срез", "Онлайн"],
                          help="Онлайн — свежие данные из API в момент запроса. "
                               "Срез — заранее сохранённые входные данные (без интернета и ключей). "
                               "Прогноз модель в обоих случаях считает сама.")
mode = "online" if mode_label == "Онлайн" else "snapshot"

demo = not real_artifacts_exist(point["id"])
if demo:
    st.warning("**Демо-режим.** Модель обучена на прогнозе CAMS вместо реальных измерений, "
               "потому что ряд PM2.5 ещё не загружен. Цифры служат только для проверки страницы.")

try:
    with st.spinner("Загружаем данные…"):
        data = cached_online(point["id"], demo) if mode == "online" else cached_snapshot(point["id"], demo, snapshot_version(point["id"], demo))
    bundle = cached_bundle(demo)
except Exception as exc:  # noqa: BLE001 — показываем любую ошибку загрузки понятным текстом
    st.error(f"Не удалось получить данные ({mode_label.lower()}): {exc}")
    if mode == "online":
        st.info("Переключитесь на «Сохранённый срез» в меню слева.")
    st.stop()

mode_text = "🌐 Онлайн" if mode == "online" else "💾 Сохранённый срез"
st.info(f"{mode_text} · данные на **{fmt_local(data.as_of_utc)}** (время Алматы) · источник PM2.5: {data.pm_source}")
if data.meta.get("from_archive"):
    st.caption("Срез собран из открытых архивов: измерения PM2.5 — архив OpenAQ (отстаёт на несколько дней), "
               "погода и CAMS — архивы прогнозов Open-Meteo. Даты прогноза отсчитываются от момента среза "
               "и могут быть уже прошедшими. Прогноз модель считает сама при открытии страницы.")

age = pm_age_hours(data)
if age > cfg["forecast"]["max_pm_age_hours"]:
    age_text = "нет данных" if age == float("inf") else f"{age:.0f} ч назад"
    st.warning(f"Последнее измерение PM2.5 на точке прогноза: {age_text}. "
               "Признаки истории PM2.5 неполные, поэтому прогноз менее надёжен.")

last_pm = data.pm[data.pm.index <= data.as_of_utc].dropna()
if len(last_pm):
    c1, c2 = st.columns(2)
    c1.metric("PM2.5 сейчас" if mode == "online" else "PM2.5 на момент среза", f"{last_pm.iloc[-1]:.0f} мкг/м³",
              help=f"Последнее значение: {fmt_local(last_pm.index[-1])}")
    c2.metric("Среднее за 24 часа", f"{last_pm.tail(24).mean():.0f} мкг/м³")

# ------------------------------------------------------------------------ выбор

options = target_options(data.as_of_utc)
col_day, col_shift = st.columns(2)
day_labels = [f"{o['label']}, {o['date'].strftime('%d.%m')}" for o in options]
day_idx = col_day.radio("День", range(len(options)), format_func=lambda i: day_labels[i], horizontal=True)
shift = col_shift.radio("Смена", list(SHIFT_LABELS), format_func=SHIFT_LABELS.get, horizontal=True)
choice = options[day_idx]

if not choice["available"]:
    why = (f"Модель выпускает прогноз в 18:00 накануне не дальше чем на 2 дня, "
           f"а данные получены в {fmt_local(data.as_of_utc, with_date=False)}. ")
    if mode == "online":
        st.warning(f"Прогноз на {choice['date'].strftime('%d.%m')} появится после 18:00. " + why)
    else:
        st.warning(f"В этом срезе нет прогноза на {choice['date'].strftime('%d.%m')}. " + why +
                   "Чтобы были доступны оба дня, срез нужно сохранить после 18:00.")
    st.stop()

# ----------------------------------------------------------------------- прогноз

with st.spinner("Считаем прогноз…"):
    pred, X = forecast(bundle, data, choice["date"], shift)

color, color_name, advice = COLORS[pred.color]
st.markdown(
    f"""<div style="border-radius:12px;padding:20px 24px;background:{color};color:white;margin:8px 0 4px">
    <div style="font-size:15px;opacity:.9">{choice["date"].strftime("%d.%m.%Y")} · смена: {SHIFT_LABELS[shift].lower()}</div>
    <div style="font-size:30px;font-weight:700;margin:4px 0">{color_name}: {advice}</div>
    <div style="font-size:18px">Вероятность превышения {THRESHOLD} мкг/м³: <b>{fmt_proba(pred.probability)}</b></div>
    </div>""", unsafe_allow_html=True)
th = bundle["thresholds"]
st.caption(
    f"Прогноз выпущен {fmt_local(pred.issue_time_utc)} (горизонт {pred.horizon} дн.). "
    f"Жёлтый — от {th['yellow_from']:.0%}, красный — от {th['red_from']:.0%}. "
    "Границы низкие намеренно: пропустить грязную смену хуже, чем объявить ложную тревогу, "
    "поэтому красный сигнал настроен находить не меньше 80 % смен с превышением.")
st.caption("⚠️ Это рекомендация для школы, а не медицинское или официальное решение.")

st.subheader("Почему такой прогноз")
for name, value, contribution in pred.top_factors:
    arrow = "🔺" if contribution > 0 else "🔻"
    st.markdown(f"{arrow} {describe_factor(name, value, contribution)}")
st.caption("Три фактора с наибольшим вкладом в этот прогноз (метод SHAP).")

# ------------------------------------------------------------------------ контекст

st.subheader("PM2.5: последние 72 часа и прогноз CAMS")
start = data.as_of_utc - pd.Timedelta(hours=72)
end = data.as_of_utc + pd.Timedelta(hours=60)
measured = data.pm[(data.pm.index >= start) & (data.pm.index <= data.as_of_utc)]
cams = data.cams["cams_pm2_5"]
cams = cams[(cams.index >= start) & (cams.index <= end)]
chart_df = pd.concat([
    pd.DataFrame({"time": measured.index, "pm25": measured.values, "ряд": "Измерения" if not data.demo_cams
                  else "«Измерения» (демо: CAMS)"}),
    pd.DataFrame({"time": cams.index, "pm25": cams.values, "ряд": "Прогноз CAMS"}),
])
chart_df["time"] = chart_df["time"].dt.tz_convert(local_tz()).dt.tz_localize(None)
lines = alt.Chart(chart_df).mark_line().encode(
    x=alt.X("time:T", title="Время Алматы", axis=alt.Axis(format="%d.%m %H:%M", labelAngle=0, tickCount=6)),
    y=alt.Y("pm25:Q", title="PM2.5, мкг/м³"),
    color=alt.Color("ряд:N", title=None, legend=alt.Legend(orient="bottom", labelLimit=300)),
    strokeDash=alt.StrokeDash("ряд:N", legend=None),
    tooltip=[alt.Tooltip("time:T", title="Время", format="%d.%m %H:%M"), "ряд:N",
             alt.Tooltip("pm25:Q", title="PM2.5", format=".0f")],
)
rule = alt.Chart(pd.DataFrame({"y": [THRESHOLD]})).mark_rule(color="#c62828", strokeDash=[4, 4]).encode(y="y:Q")
now_local = pd.Timestamp(data.as_of_utc).tz_convert(local_tz()).tz_localize(None)
now_rule = alt.Chart(pd.DataFrame({"x": [now_local]})).mark_rule(color="grey").encode(x="x:T")
st.altair_chart(lines + rule + now_rule, use_container_width=True)
st.caption(f"Красная пунктирная линия — порог {THRESHOLD} мкг/м³, серая вертикальная — момент данных.")

# --------------------------------------------------------- текущие значения по районам

st.subheader("Сейчас по районам")
districts = data.districts
if districts is not None and len(districts):
    max_age = cfg["waqi"]["max_age_hours"]
    d = districts.copy()
    d_age = (pd.Timestamp(data.as_of_utc) - d["time_utc"]).dt.total_seconds() / 3600
    d["Измерено"] = d["time_utc"].dt.tz_convert(local_tz()).dt.strftime("%d.%m %H:%M") +         d_age.map(lambda h: " (устарело)" if h > max_age else "")
    d["Оценка"] = d["pm25_ugm3"].map(lambda v: "🔴 выше порога" if v > THRESHOLD else "🟢 ниже порога")
    table = d.rename(columns={"name": "Станция", "pm25_ugm3": "PM2.5, мкг/м³", "pm25_aqi": "AQI"})
    st.dataframe(table[["Станция", "PM2.5, мкг/м³", "AQI", "Оценка", "Измерено"]],
                 hide_index=True, use_container_width=True)
    st.caption("Только текущие значения станций aqicn, без прогноза. aqicn публикует индекс AQI; "
               f"концентрация пересчитана по таблице EPA ({cfg['waqi']['aqi_breakpoints'].replace('epa_', '')}). "
               "Прогноз модели дан для одной точки.")
elif data.meta.get("districts_error"):
    st.caption(f"Текущие значения по районам недоступны: {data.meta['districts_error']}")
else:
    st.caption("В этом срезе нет текущих значений по районам: срез сохранён без токена aqicn (WAQI_TOKEN).")

# ------------------------------------------------------------------------ о модели

with st.expander("О модели"):
    metrics = load_metrics(demo)
    info = metrics.get("info", {})
    rows = metrics.get("evaluation") or metrics.get("baselines") or []
    st.markdown(
        "Градиентный бустинг LightGBM уточняет глобальный прогноз CAMS по местным измерениям PM2.5 "
        "и прогнозу погоды. Вероятности откалиброваны изотонической регрессией, объяснение — SHAP.")
    if info:
        st.markdown(f"Обучение: {info.get('train_period', ['?', '?'])[0]} — {info.get('train_period', ['?', '?'])[1]}. "
                    f"Тест (отложенный год): {info.get('test_period', ['?', '?'])[0]} — "
                    f"{info.get('test_period', ['?', '?'])[1]}. "
                    f"Модель обучена {str(info.get('trained_at', '?'))[:10]}.")
    if rows:
        show_metrics_table(rows)
        st.caption("Полнота — доля найденных грязных смен; точность — доля верных тревог; "
                   "Brier — ошибка вероятностей (меньше — лучше).")
    transfer, t_info = metrics.get("transfer"), metrics.get("transfer_info", {})
    if transfer:
        period = t_info.get("period", ["?", "?"])
        ratio = t_info.get("pm_to_cams_ratio_heating", {})
        st.markdown(
            f"**Перенос на датчик AirGradient.** Модель, обученная на станции {t_info.get('source_point_id')}, "
            f"проверена без переобучения на датчике {t_info.get('point_id')} за {period[0]} — {period[1]}. "
            "Климатология для сравнения взята из обучающего периода станции.")
        show_metrics_table(transfer)
        if ratio:
            st.caption("Отношение PM2.5 к прогнозу CAMS в отопительный сезон: " +
                       ", ".join(f"{k} — {v:.2f}" for k, v in ratio.items() if v is not None) +
                       ". Близкие значения говорят, что датчик не завышает заметно относительно эталонной станции.")
    fig_dir = path("figures") / ("demo_cams" if demo else "")
    figs = [f for f in ("confusion_matrix.png", "calibration_curve.png", "feature_importance.png")
            if (fig_dir / f).exists()]
    for f in figs:
        st.image(str(fig_dir / f))
    st.markdown(
        "**Ограничения.**\n"
        "- Погодные признаки при обучении взяты из архива прогнозов, он точнее настоящего прогноза на 1–2 дня.\n"
        "- Сетка CAMS около 45 км не различает районы города.\n"
        "- Прогноз дан для точки измерения, а не для конкретной школы.\n"
        f"- Порог {THRESHOLD} мкг/м³ — ориентир по индексу AQI (EPA), а не норматив для смены.")

st.divider()
st.caption("Данные: прогноз погоды и качества воздуха — [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), "
           "содержит данные Copernicus Atmosphere Monitoring Service; измерения PM2.5 — "
           "[OpenAQ](https://openaq.org/) (эталонная станция 8876 и датчики [AirGradient](https://www.airgradient.com/)); "
           "текущие значения по районам — "
           "[World Air Quality Index Project (aqicn.org)](https://aqicn.org/) и исходные агентства мониторинга.")
