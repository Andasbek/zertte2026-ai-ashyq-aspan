"""Разбиение по времени, метрики и базовые варианты."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from evaluate import (baseline_cams, baseline_climatology, baseline_persistence,  # noqa: E402
                      compute_metrics, date_folds, decision_threshold_for_recall,
                      evaluate_forecasts, precision_at_recall, time_split)


def frame(dates, **cols):
    n = len(dates)
    base = {"date": pd.to_datetime(dates), "shift": ["first"] * n, "horizon": [1] * n}
    base.update(cols)
    return pd.DataFrame(base)


def test_time_split_last_12_months_and_no_overlap():
    dates = pd.date_range("2023-01-01", "2025-06-30", freq="D")
    df = frame(dates, target=np.zeros(len(dates)))
    train, test = time_split(df, test_months=12)
    assert test["date"].min() == pd.Timestamp("2024-07-01")
    assert test["date"].max() == pd.Timestamp("2025-06-30")
    assert train["date"].max() < test["date"].min()


def test_time_split_drops_rows_without_target():
    df = frame(["2025-01-01", "2025-01-02"], target=[1, np.nan])
    train, test = time_split(df, test_months=12)
    assert len(train) + len(test) == 1


def test_date_folds_are_forward_and_keep_dates_together():
    dates = np.repeat(pd.date_range("2023-01-01", periods=120, freq="D"), 4)
    df = frame(dates)
    folds = date_folds(df, n_splits=3)
    assert len(folds) == 3
    for tr, va in folds:
        assert df["date"].iloc[tr].max() < df["date"].iloc[va].min()
        assert not set(df["date"].iloc[tr]) & set(df["date"].iloc[va])
    assert len(folds[0][0]) < len(folds[1][0]) < len(folds[2][0])  # окно расширяется


def test_compute_metrics_known_values():
    y = [1, 1, 1, 0, 0, 0]
    decision = [1, 1, 0, 1, 0, 0]
    m = compute_metrics(y, decision, proba=[0.9, 0.8, 0.3, 0.6, 0.2, 0.1], min_recall=0.8)
    assert m["recall"] == pytest.approx(2 / 3)
    assert m["precision"] == pytest.approx(2 / 3)
    assert m["f1"] == pytest.approx(2 / 3)
    assert m["confusion"] == {"tp": 2, "fp": 1, "fn": 1, "tn": 2}
    assert m["brier"] == pytest.approx(np.mean(np.square([0.1, 0.2, 0.7, 0.6, 0.2, 0.1])))


def test_precision_at_recall():
    y = np.array([1, 1, 0, 1, 0])
    score = np.array([0.9, 0.8, 0.7, 0.6, 0.1])
    # recall 1.0 достигается при пороге 0.6: 3 tp, 1 fp
    assert precision_at_recall(y, score, 0.8) == pytest.approx(0.75)


def test_decision_threshold_for_recall():
    y = np.array([1, 1, 1, 1, 1, 0])
    score = np.array([0.9, 0.8, 0.7, 0.6, 0.5, 0.95])
    cut = decision_threshold_for_recall(y, score, 0.8)
    assert cut == 0.6
    assert ((score >= cut) & (y == 1)).sum() / y.sum() >= 0.8


def test_persistence_uses_today_same_shift():
    test = frame(["2025-01-02", "2025-01-03"], pm_same_shift_today=[50.0, 10.0], target=[1, 0])
    fc = baseline_persistence(test)
    assert fc.decision.tolist() == [1, 0]


def test_cams_baseline_threshold_strict():
    test = frame(["2025-01-02", "2025-01-03"], shift_cams_pm2_5=[35.5, 35.6], target=[0, 1])
    assert baseline_cams(test).decision.tolist() == [0, 1]


def test_climatology_uses_only_train():
    train = frame(["2024-01-05", "2024-01-06", "2024-07-05", "2024-07-06"], target=[1, 1, 0, 0])
    test = frame(["2025-01-05", "2025-07-05"], target=[0, 1])  # тест противоположный — не должен влиять
    fc = baseline_climatology(train, test)
    assert fc.proba.tolist() == [1.0, 0.0]
    assert fc.decision.tolist() == [1, 0]


def test_methods_compared_on_common_rows():
    test = frame(["2025-01-02", "2025-01-03", "2025-01-04"],
                 pm_same_shift_today=[50.0, np.nan, 10.0],
                 shift_cams_pm2_5=[40.0, 40.0, 10.0], target=[1, 1, 0])
    table = evaluate_forecasts(test, [baseline_persistence(test), baseline_cams(test)])
    row = table[(table["period"] == "year") & (table["horizon"] == "all")]
    assert (row["n"] == 2).all()
    assert row["common_share"].iloc[0] == pytest.approx(2 / 3)
