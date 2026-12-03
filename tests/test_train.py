"""Подбор, калибровка и светофор на синтетических данных."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from predict import traffic_light  # noqa: E402
from train import cross_validate, fit_thresholds, make_model, usable_folds  # noqa: E402


def synthetic(n_days=600, seed=0):
    """Две строки на дату; превышение зависит от признака signal с шумом."""
    rng = np.random.default_rng(seed)
    dates = np.repeat(pd.date_range("2023-01-01", periods=n_days, freq="D"), 2)
    signal = rng.normal(size=len(dates))
    noise = rng.normal(scale=0.7, size=len(dates))
    return pd.DataFrame({
        "date": dates, "shift": ["first", "second"] * n_days, "horizon": 1,
        "signal": signal, "useless": rng.normal(size=len(dates)),
        "target": (signal + noise > 1.2).astype(int),
    })


def test_traffic_light_boundaries():
    colors = traffic_light([0.0, 0.29, 0.3, 0.59, 0.6, 1.0], {"yellow_from": 0.3, "red_from": 0.6})
    assert colors.tolist() == ["green", "green", "yellow", "yellow", "red", "red"]


def test_fit_thresholds_recall_targets():
    rng = np.random.default_rng(1)
    y = rng.integers(0, 2, 500)
    proba = np.clip(y * 0.4 + rng.uniform(0, 0.6, 500), 0, 1)
    t = fit_thresholds(y, proba)
    assert t["yellow_from"] <= t["red_from"]
    assert ((proba >= t["red_from"]) & (y == 1)).sum() / y.sum() >= 0.80
    assert ((proba >= t["yellow_from"]) & (y == 1)).sum() / y.sum() >= 0.95


def test_usable_folds_skip_folds_without_positives():
    df = synthetic()
    df.loc[df["date"] < "2023-06-01", "target"] = 0  # первые месяцы без превышений
    folds = usable_folds(df)
    y = df["target"].to_numpy()
    assert all(y[tr].sum() >= 5 and y[va].sum() >= 5 for tr, va in folds)


def test_cross_validate_learns_signal_and_fills_oof():
    df = synthetic()
    folds = usable_folds(df)
    res = cross_validate(df, ["signal", "useless"],
                         {"num_leaves": 7, "learning_rate": 0.08, "min_child_samples": 20}, folds)
    assert res["pr_auc"] > 0.6           # доля превышений ~10 %, случайная модель дала бы ~0.1
    assert res["n_estimators"] > 5       # ранняя остановка по logloss не обрывает обучение сразу
    va_all = np.concatenate([va for _, va in folds])
    assert not np.isnan(res["oof"][va_all]).any()


def test_model_is_deterministic():
    df = synthetic()
    p = {"num_leaves": 7, "learning_rate": 0.08, "min_child_samples": 20}
    a = make_model(p, 50).fit(df[["signal"]], df["target"]).predict_proba(df[["signal"]])[:, 1]
    b = make_model(p, 50).fit(df[["signal"]], df["target"]).predict_proba(df[["signal"]])[:, 1]
    assert np.allclose(a, b)
