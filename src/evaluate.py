"""Разбиение по времени, метрики и три базовых варианта.

Базовые варианты (ТЗ, раздел «Модель и оценка качества»):
1. persistence — «завтра как сегодня»: класс той же смены в день выпуска;
2. climatology — доля превышений для месяца и смены в обучающих данных;
3. cams_raw — прогноз CAMS pm2_5 за смену, сравнённый с порогом.

Метрики считаются за весь тестовый год и за отопительный сезон (ноябрь–март):
recall, precision, F1 (по решению «превышение / нет»), PR-AUC (по непрерывной оценке),
Brier (по вероятности), а также precision при recall >= 0.80 — для сравнения
при одинаковой полноте.

Запуск:
    python src/evaluate.py              # базовые варианты на тестовом годе
    python src/evaluate.py --demo-cams  # на демо-данных (CAMS вместо измерений)
Результат: models/metrics.json (раздел baselines), таблица в консоли.
"""
import argparse
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, precision_recall_curve

from config import ROOT, load_config, path, points


# ------------------------------------------------------------------------ разбиение

def time_split(df: pd.DataFrame, test_months: int | None = None):
    """Тест — последние test_months месяцев по целевой дате; обучение — всё раньше.

    Строки без целевой переменной в разбиении не участвуют.
    """
    test_months = test_months or load_config()["split"]["test_months"]
    df = df.dropna(subset=["target"]).copy()
    df["date"] = pd.to_datetime(df["date"])
    test_start = df["date"].max() - pd.DateOffset(months=test_months) + pd.Timedelta(days=1)
    train = df[df["date"] < test_start].reset_index(drop=True)
    test = df[df["date"] >= test_start].reset_index(drop=True)
    return train, test


def check_heating_season(test: pd.DataFrame) -> list[str]:
    """Предупреждения, если в тесте нет какого-то месяца отопительного сезона."""
    months = load_config()["split"]["heating_season_months"]
    present = set(pd.to_datetime(test["date"]).dt.month)
    return [f"в тесте нет месяца {m}" for m in months if m not in present]


def date_folds(df: pd.DataFrame, n_splits: int | None = None):
    """TimeSeriesSplit по уникальным датам: обе смены и оба горизонта даты — в одном фолде.

    Возвращает список (train_idx, valid_idx) — индексы строк df.
    """
    n_splits = n_splits or load_config()["split"]["cv_splits"]
    dates = np.sort(pd.to_datetime(df["date"]).unique())
    fold_size = len(dates) // (n_splits + 1)
    folds = []
    for k in range(1, n_splits + 1):
        train_end = dates[fold_size * k]
        valid_end = dates[min(fold_size * (k + 1), len(dates) - 1)]
        d = pd.to_datetime(df["date"])
        train_idx = np.where(d < train_end)[0]
        valid_idx = np.where((d >= train_end) & ((d < valid_end) | (k == n_splits)))[0]
        folds.append((train_idx, valid_idx))
    return folds


# ------------------------------------------------------------------------ метрики

def precision_at_recall(y: np.ndarray, score: np.ndarray, min_recall: float) -> float:
    """Наибольшая precision среди порогов, при которых recall >= min_recall."""
    if y.sum() == 0:
        return float("nan")
    precision, recall, _ = precision_recall_curve(y, score)
    ok = recall >= min_recall
    return float(precision[ok].max()) if ok.any() else float("nan")


def compute_metrics(y, decision, score=None, proba=None, min_recall: float | None = None) -> dict:
    """Метрики классификации.

    y — истинный класс 0/1; decision — решение 0/1;
    score — непрерывная оценка для PR-AUC (по умолчанию proba или decision);
    proba — вероятность для Brier (если нет — Brier не считается).
    """
    min_recall = min_recall or load_config()["traffic_light"]["target_recall"]
    y = np.asarray(y, dtype=int)
    decision = np.asarray(decision, dtype=int)
    score = np.asarray(score if score is not None else (proba if proba is not None else decision), dtype=float)

    tp = int(((decision == 1) & (y == 1)).sum())
    fp = int(((decision == 1) & (y == 0)).sum())
    fn = int(((decision == 0) & (y == 1)).sum())
    tn = int(((decision == 0) & (y == 0)).sum())
    recall = tp / (tp + fn) if tp + fn else float("nan")
    precision = tp / (tp + fp) if tp + fp else float("nan")
    f1 = 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else float("nan")

    has_both = 0 < y.sum() < len(y)
    return {
        "n": int(len(y)),
        "positives": int(y.sum()),
        "recall": recall,
        "precision": precision,
        "f1": f1,
        "pr_auc": float(average_precision_score(y, score)) if has_both else float("nan"),
        "brier": float(brier_score_loss(y, proba)) if proba is not None and len(y) else float("nan"),
        f"precision_at_recall_{min_recall:.2f}": precision_at_recall(y, score, min_recall),
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
    }


# ---------------------------------------------------------------- базовые варианты

@dataclass
class Forecast:
    """Прогноз одного метода на тестовых строках."""
    name: str
    decision: np.ndarray                 # 0/1
    score: np.ndarray                    # непрерывная оценка для PR-AUC
    proba: np.ndarray | None = None      # вероятность для Brier
    valid: np.ndarray = field(default=None)  # строки, где у метода есть прогноз

    def __post_init__(self):
        if self.valid is None:
            self.valid = ~np.isnan(self.score)


def baseline_persistence(test: pd.DataFrame) -> Forecast:
    """«Завтра как сегодня»: класс той же смены в день выпуска (для горизонта 2 — тоже сегодня)."""
    threshold = load_config()["target"]["threshold_ugm3"]
    score = test["pm_same_shift_today"].to_numpy(dtype=float)
    decision = (score > threshold).astype(int)
    return Forecast("persistence", decision, score, proba=decision.astype(float))


def baseline_climatology(train: pd.DataFrame, test: pd.DataFrame) -> Forecast:
    """Доля превышений для месяца и смены в обучении. Решение — порог вероятности,
    при котором на обучении recall >= target_recall (иначе климатология никогда не сработает)."""
    min_recall = load_config()["traffic_light"]["target_recall"]
    key = ["month", "shift"]
    tr = train.assign(month=pd.to_datetime(train["date"]).dt.month)
    te = test.assign(month=pd.to_datetime(test["date"]).dt.month)
    rate = tr.groupby(key)["target"].mean().rename("clim")
    overall = tr["target"].mean()

    proba_train = tr.join(rate, on=key)["clim"].to_numpy(dtype=float)
    proba = te.join(rate, on=key)["clim"].fillna(overall).to_numpy(dtype=float)
    cut = decision_threshold_for_recall(tr["target"].to_numpy(dtype=int), proba_train, min_recall)
    return Forecast("climatology", (proba >= cut).astype(int), proba, proba=proba)


def baseline_cams(test: pd.DataFrame) -> Forecast:
    """CAMS без поправки: прогноз pm2_5 за смену выше порога."""
    threshold = load_config()["target"]["threshold_ugm3"]
    score = test["shift_cams_pm2_5"].to_numpy(dtype=float)
    decision = (score > threshold).astype(int)
    return Forecast("cams_raw", decision, score, proba=decision.astype(float))


def decision_threshold_for_recall(y: np.ndarray, score: np.ndarray, min_recall: float) -> float:
    """Наибольший порог оценки, при котором recall >= min_recall."""
    if y.sum() == 0:
        return float("inf")
    pos = np.sort(score[y == 1])[::-1]
    k = int(np.ceil(min_recall * len(pos)))
    return float(pos[k - 1])


def baselines(train: pd.DataFrame, test: pd.DataFrame) -> list[Forecast]:
    return [baseline_persistence(test), baseline_climatology(train, test), baseline_cams(test)]


# ------------------------------------------------------------------ сводная таблица

def evaluate_forecasts(test: pd.DataFrame, forecasts: list[Forecast]) -> pd.DataFrame:
    """Метрики каждого метода: весь год / отопительный сезон × горизонт 1, 2, все.

    Все методы сравниваются на общих строках, где прогноз есть у каждого
    (например, у «завтра как сегодня» нет прогноза, если сегодняшняя смена неполная).
    Доля общих строк от всех — в столбце common_share.
    """
    heating = load_config()["split"]["heating_season_months"]
    months = pd.to_datetime(test["date"]).dt.month.to_numpy()
    y = test["target"].to_numpy(dtype=int)
    horizon = test["horizon"].to_numpy()
    common = np.logical_and.reduce([fc.valid for fc in forecasts])

    rows = []
    for fc in forecasts:
        for period, pmask in (("year", np.ones(len(test), bool)), ("heating", np.isin(months, heating))):
            for h in ("all", 1, 2):
                scope = pmask & ((horizon == h) if h != "all" else True)
                m = scope & common
                if not m.any():
                    continue
                metrics = compute_metrics(y[m], fc.decision[m], fc.score[m],
                                          None if fc.proba is None else fc.proba[m])
                metrics["common_share"] = float(m.sum() / scope.sum())
                rows.append({"method": fc.name, "period": period, "horizon": h, **metrics})
    return pd.DataFrame(rows)


def _clean_json(obj):
    if isinstance(obj, dict):
        return {k: _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean_json(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        return None if np.isnan(obj) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def metrics_path(demo_cams: bool = False):
    p = path("metrics")
    return p.with_name(f"{p.stem}_demo_cams{p.suffix}") if demo_cams else p


def save_metrics(table: pd.DataFrame, info: dict, section: str = "baselines", demo_cams: bool = False,
                 info_key: str = "info"):
    """Обновляет раздел в models/metrics.json, не трогая остальные.
    Демо-прогон пишет в metrics_demo_cams.json, чтобы не подменить настоящие метрики."""
    out = metrics_path(demo_cams)
    out.parent.mkdir(parents=True, exist_ok=True)
    current = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    current[section] = table.to_dict(orient="records")
    current.setdefault(info_key, {}).update(info)
    out.write_text(json.dumps(_clean_json(current), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  сохранено {out.relative_to(ROOT)} (раздел {section})")


def format_table(table: pd.DataFrame) -> str:
    cols = ["method", "period", "horizon", "n", "positives", "recall", "precision", "f1",
            "pr_auc", "brier", [c for c in table.columns if c.startswith("precision_at_recall")][0]]
    return table[cols].round(3).to_string(index=False)


# ------------------------------------------------------------------ перенос модели

def cams_ratio(feats: pd.DataFrame) -> float:
    """Во сколько раз среднее PM2.5 за смену выше прогноза CAMS в отопительный сезон.

    CAMS — общая точка отсчёта для двух источников без общего периода: если у датчика
    это отношение выше, чем у эталонной станции, датчик, вероятно, завышает.
    """
    heating = load_config()["split"]["heating_season_months"]
    v = feats.dropna(subset=["pm25_mean", "shift_cams_pm2_5"])
    v = v[(v["horizon"] == 1) & pd.to_datetime(v["date"]).dt.month.isin(heating)]
    return float(v["pm25_mean"].mean() / v["shift_cams_pm2_5"].mean()) if len(v) else float("nan")


def evaluate_transfer(point_id: str) -> pd.DataFrame:
    """Модель, обученная на train-точке, на всех сменах другой точки, вместе с базовыми вариантами.

    Климатология берётся из обучающего периода train-точки — как и для самой модели.
    """
    from predict import calibrated_proba, load_bundle, traffic_light

    bundle = load_bundle()
    src_id = bundle["point_id"]
    src = pd.read_csv(path("interim") / src_id / "features.csv", parse_dates=["date"])
    src_train, _ = time_split(src)
    feats = pd.read_csv(path("interim") / point_id / "features.csv", parse_dates=["date"])
    rows = feats.dropna(subset=["target"]).reset_index(drop=True)

    proba = calibrated_proba(bundle, rows)
    model_fc = Forecast("model", (traffic_light(proba, bundle["thresholds"]) == "red").astype(int),
                        proba, proba=proba)
    table = evaluate_forecasts(rows, [model_fc, *baselines(src_train, rows)])

    ratio_src, ratio_dst = cams_ratio(src), cams_ratio(feats)
    print(f"== перенос модели {src_id} → {point_id}")
    print(f"  период: {rows['date'].min().date()} — {rows['date'].max().date()}, {len(rows)} строк, "
          f"превышений {rows['target'].mean():.1%}")
    print(f"  PM2.5 / CAMS в отопительный сезон: {src_id} {ratio_src:.2f}, {point_id} {ratio_dst:.2f}")
    print(format_table(table[table["horizon"] == "all"]))
    save_metrics(table, {
        "source_point_id": src_id, "point_id": point_id,
        "period": [str(rows["date"].min().date()), str(rows["date"].max().date())],
        "pm_to_cams_ratio_heating": {src_id: ratio_src, point_id: ratio_dst},
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }, section="transfer", info_key="transfer_info")
    return table


# ---------------------------------------------------------------------------- main

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo-cams", action="store_true")
    p.add_argument("--transfer", metavar="POINT_ID",
                   help="проверить обученную модель на другой точке (например, airgradient_6175390)")
    args = p.parse_args()
    pd.set_option("display.width", 220)

    if args.transfer:
        evaluate_transfer(args.transfer)
        return

    suffix = "_demo_cams" if args.demo_cams else ""
    for point in points(role="train"):
        feats = pd.read_csv(path("interim") / point["id"] / f"features{suffix}.csv", parse_dates=["date"])
        train, test = time_split(feats)
        print(f"== {point['id']}" + (" [ДЕМО: CAMS вместо измерений]" if args.demo_cams else ""))
        print(f"  обучение: {train['date'].min().date()} — {train['date'].max().date()}, {len(train)} строк")
        print(f"  тест:     {test['date'].min().date()} — {test['date'].max().date()}, {len(test)} строк, "
              f"превышений {test['target'].mean():.1%}")
        for warning in check_heating_season(test):
            print(f"  ВНИМАНИЕ: {warning}")

        table = evaluate_forecasts(test, baselines(train, test))
        print(format_table(table[table["horizon"] == "all"]))
        save_metrics(table, {
            "point_id": point["id"],
            "demo_cams": args.demo_cams,
            "train_period": [str(train["date"].min().date()), str(train["date"].max().date())],
            "test_period": [str(test["date"].min().date()), str(test["date"].max().date())],
            "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }, demo_cams=args.demo_cams)


if __name__ == "__main__":
    main()
