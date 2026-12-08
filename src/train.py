"""Обучение LightGBM с поправкой к CAMS, калибровка и границы светофора.

Шаги:
1. Разбиение по времени (evaluate.time_split): тест — последние 12 месяцев,
   в подборе и калибровке он не участвует.
2. Подбор параметров по сетке из config.yaml расширяющимся окном по датам
   (evaluate.date_folds), критерий — средний PR-AUC на валидации.
3. Out-of-fold прогнозы лучшей конфигурации -> изотоническая калибровка
   и границы светофора (красный: recall >= 0.80, жёлтый+красный: recall >= 0.95).
4. Финальная модель на всём обучении, оценка на тесте вместе с базовыми вариантами.
5. SHAP и графики в docs/figures, models/model.joblib, models/metrics.json.

Запуск:
    python src/train.py              # не дольше 5 минут
    python src/train.py --demo-cams  # на демо-данных; файлы с суффиксом _demo_cams
"""
import argparse
import itertools
import time
from datetime import datetime, timezone

import joblib
import lightgbm as lgb
import matplotlib
import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.metrics import average_precision_score

import i18n
from config import ROOT, load_config, path, points
from evaluate import (Forecast, baselines, check_heating_season, date_folds,
                      decision_threshold_for_recall, evaluate_forecasts, format_table,
                      save_metrics, time_split)
from features import feature_columns
from predict import calibrated_proba, model_path, raw_proba, shap_values, traffic_light

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MIN_POSITIVES_PER_FOLD = 5


# ------------------------------------------------------------------------ обучение

def make_model(params: dict, n_estimators: int) -> lgb.LGBMClassifier:
    cfg = load_config()["model"]
    return lgb.LGBMClassifier(
        n_estimators=n_estimators,
        subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
        random_state=cfg["random_state"], verbose=-1, **params,
    )


def param_grid() -> list[dict]:
    grid = load_config()["model"]["param_grid"]
    keys = list(grid)
    return [dict(zip(keys, values)) for values in itertools.product(*grid.values())]


def cross_validate(train: pd.DataFrame, features: list[str], params: dict, folds) -> dict:
    """PR-AUC по фолдам, число деревьев после ранней остановки и out-of-fold прогнозы."""
    cfg = load_config()["model"]
    y = train["target"].to_numpy(dtype=int)
    X = train[features]
    oof = np.full(len(train), np.nan)
    scores, best_iters = [], []
    for tr_idx, va_idx in folds:
        model = make_model(params, cfg["n_estimators_max"])
        # Ранняя остановка по logloss, а не по PR-AUC: PR-AUC зависит только от порядка
        # и может «насытиться» за несколько деревьев, тогда вероятности остаются
        # недоученными и калибратор с out-of-fold прогнозов не подходит финальной модели.
        model.fit(X.iloc[tr_idx], y[tr_idx], eval_set=[(X.iloc[va_idx], y[va_idx])],
                  callbacks=[lgb.early_stopping(cfg["early_stopping_rounds"], verbose=False)])
        pred = model.predict_proba(X.iloc[va_idx])[:, 1]
        oof[va_idx] = pred
        scores.append(average_precision_score(y[va_idx], pred))
        best_iters.append(model.best_iteration_ or cfg["n_estimators_max"])
    return {"params": params, "pr_auc": float(np.mean(scores)), "pr_auc_folds": scores,
            "n_estimators": int(np.median(best_iters)), "oof": oof}


def usable_folds(train: pd.DataFrame) -> list:
    """Фолды, где и в обучении, и в валидации есть хотя бы несколько превышений."""
    y = train["target"].to_numpy(dtype=int)
    folds = []
    for tr_idx, va_idx in date_folds(train):
        if y[tr_idx].sum() >= MIN_POSITIVES_PER_FOLD and y[va_idx].sum() >= MIN_POSITIVES_PER_FOLD:
            folds.append((tr_idx, va_idx))
    if not folds:
        raise SystemExit("Нет фолдов с достаточным числом превышений: мало данных для подбора.")
    return folds


def fit_thresholds(y: np.ndarray, proba: np.ndarray) -> dict:
    """Границы светофора по калиброванным out-of-fold вероятностям."""
    cfg = load_config()["traffic_light"]
    red = decision_threshold_for_recall(y, proba, cfg["target_recall"])
    yellow = decision_threshold_for_recall(y, proba, cfg["yellow_recall"])
    return {"yellow_from": float(min(yellow, red)), "red_from": float(red)}


# ------------------------------------------------------------------------ графики

def plot_confusion(test: pd.DataFrame, decision: np.ndarray, out_path, lang: str = "ru"):
    L = i18n.FIGURES[lang]
    heating = load_config()["split"]["heating_season_months"]
    y = test["target"].to_numpy(dtype=int)
    in_heating = pd.to_datetime(test["date"]).dt.month.isin(heating).to_numpy()
    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    for ax, title, m in zip(axes, L["cm_panels"], (np.ones(len(y), bool), in_heating)):
        cm = np.array([[((y[m] == a) & (decision[m] == b)).sum() for b in (0, 1)] for a in (0, 1)])
        ax.imshow(cm, cmap="Blues")
        for i in range(2):
            for j in range(2):
                ax.text(j, i, cm[i, j], ha="center", va="center", fontsize=14,
                        color="white" if cm[i, j] > cm.max() / 2 else "black")
        ax.set_xticks([0, 1], L["cm_pred"])
        ax.set_yticks([0, 1], L["cm_fact"])
        ax.set_title(title)
    fig.suptitle(L["cm_title"])
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_calibration(y: np.ndarray, raw: np.ndarray, calibrated: np.ndarray, out_path, lang: str = "ru",
                     n_bins: int = 10):
    from sklearn.calibration import calibration_curve

    L = i18n.FIGURES[lang]
    fig, ax = plt.subplots(figsize=(5, 5))
    ax.plot([0, 1], [0, 1], "--", color="grey", label=L["cal_ideal"])
    for name, p in zip(L["cal_series"], (raw, calibrated)):
        frac, mean = calibration_curve(y, p, n_bins=n_bins, strategy="quantile")
        ax.plot(mean, frac, "o-", label=name)
    ax.set_xlabel(L["cal_x"])
    ax.set_ylabel(L["cal_y"])
    ax.set_title(L["cal_title"])
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def plot_importance(importance: pd.Series, out_path, lang: str = "ru", top: int = 15):
    L = i18n.FIGURES[lang]
    names = i18n.SHORT_FEATURES[lang]
    imp = importance.sort_values(ascending=True).tail(top)
    fig, ax = plt.subplots(figsize=(7, 0.35 * len(imp) + 1.2))
    ax.barh([names.get(k, k) for k in imp.index], imp.values, color="#4C78A8")
    ax.set_xlabel(L["imp_x"])
    ax.set_title(L["imp_title"])
    fig.tight_layout()
    fig.savefig(out_path, dpi=120)
    plt.close(fig)


def draw_figures(bundle: dict, test: pd.DataFrame, fig_dir) -> pd.Series:
    """Графики оценки на всех языках интерфейса; возвращает важность признаков по SHAP."""
    fig_dir.mkdir(parents=True, exist_ok=True)
    proba = calibrated_proba(bundle, test)
    decision = (traffic_light(proba, bundle["thresholds"]) == "red").astype(int)
    importance = pd.Series(np.abs(shap_values(bundle, test)).mean(axis=0), index=bundle["features"])
    bundle.pop("_explainer", None)
    y = test["target"].to_numpy(dtype=int)
    raw = raw_proba(bundle, test)
    for lang in i18n.LANGS:
        plot_confusion(test, decision, fig_dir / i18n.figure_file("confusion_matrix", lang), lang)
        plot_calibration(y, raw, proba, fig_dir / i18n.figure_file("calibration_curve", lang), lang)
        plot_importance(importance, fig_dir / i18n.figure_file("feature_importance", lang), lang)
    print(f"  графики ({', '.join(i18n.LANGS)}): {fig_dir.relative_to(ROOT)}")
    return importance


def redraw_figures(point_id: str, demo_cams: bool = False):
    """Перерисовать графики по сохранённой модели, без переобучения."""
    from predict import load_bundle

    suffix = "_demo_cams" if demo_cams else ""
    feats = pd.read_csv(path("interim") / point_id / f"features{suffix}.csv", parse_dates=["date"])
    _, test = time_split(feats)
    draw_figures(load_bundle(demo_cams), test, path("figures") / ("demo_cams" if demo_cams else ""))


# ---------------------------------------------------------------------------- main

def train_point(point_id: str, demo_cams: bool = False, exclude: list[str] | None = None) -> dict:
    t0 = time.time()
    cfg = load_config()
    suffix = "_demo_cams" if demo_cams else ""
    feats = pd.read_csv(path("interim") / point_id / f"features{suffix}.csv", parse_dates=["date"])
    drop = set(cfg["model"]["exclude_features"]) | set(exclude or [])
    unknown = drop - set(feature_columns(feats))
    if unknown:
        raise SystemExit(f"Неизвестные признаки в exclude: {sorted(unknown)}")
    features = [c for c in feature_columns(feats) if c not in drop]
    if drop:
        print(f"  исключены признаки: {sorted(drop)}")

    train, test = time_split(feats)
    print(f"  обучение: {train['date'].min().date()} — {train['date'].max().date()}, "
          f"{len(train)} строк, превышений {train['target'].mean():.1%}")
    print(f"  тест:     {test['date'].min().date()} — {test['date'].max().date()}, "
          f"{len(test)} строк, превышений {test['target'].mean():.1%}")
    for warning in check_heating_season(test):
        print(f"  ВНИМАНИЕ: {warning}")

    # 1. Подбор параметров
    folds = usable_folds(train)
    print(f"  подбор: {len(param_grid())} конфигураций × {len(folds)} фолдов")
    results = [cross_validate(train, features, p, folds) for p in param_grid()]
    best = max(results, key=lambda r: r["pr_auc"])
    print(f"  лучшая: {best['params']}, деревьев {best['n_estimators']}, PR-AUC CV {best['pr_auc']:.3f}")

    # 2. Калибровка и светофор на out-of-fold прогнозах
    oof_mask = ~np.isnan(best["oof"])
    y_oof = train["target"].to_numpy(dtype=int)[oof_mask]
    calibrator = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    calibrator.fit(best["oof"][oof_mask], y_oof)
    thresholds = fit_thresholds(y_oof, calibrator.predict(best["oof"][oof_mask]))
    print(f"  светофор: жёлтый от {thresholds['yellow_from']:.2f}, красный от {thresholds['red_from']:.2f}")

    # 3. Финальная модель на всём обучении
    model = make_model(best["params"], best["n_estimators"])
    model.fit(train[features], train["target"].to_numpy(dtype=int))
    bundle = {
        "model": model, "calibrator": calibrator, "features": features, "thresholds": thresholds,
        "params": best["params"], "n_estimators": best["n_estimators"], "point_id": point_id,
        "demo_cams": demo_cams,
        "train_period": [str(train["date"].min().date()), str(train["date"].max().date())],
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    # 4. Оценка на тесте
    proba = calibrated_proba(bundle, test)
    colors = traffic_light(proba, thresholds)
    model_fc = Forecast("model", (colors == "red").astype(int), proba, proba=proba)
    table = evaluate_forecasts(test, [model_fc, *baselines(train, test)])
    print(format_table(table[table["horizon"] == "all"]))
    print("  доля цветов на тесте:", pd.Series(colors).value_counts(normalize=True).round(3).to_dict())

    # 5. SHAP и графики на всех языках интерфейса
    importance = draw_figures(bundle, test, path("figures") / ("demo_cams" if demo_cams else ""))

    out = model_path(demo_cams)
    joblib.dump(bundle, out)
    print(f"  сохранено {out.relative_to(ROOT)}")

    elapsed = time.time() - t0
    save_metrics(table, {
        "point_id": point_id, "demo_cams": demo_cams,
        "train_period": bundle["train_period"],
        "test_period": [str(test["date"].min().date()), str(test["date"].max().date())],
        "trained_at": bundle["trained_at"], "train_seconds": round(elapsed, 1),
        "thresholds": thresholds, "params": best["params"], "n_estimators": best["n_estimators"],
        "cv_pr_auc": best["pr_auc"], "n_features": len(features),
        "feature_importance": importance.sort_values(ascending=False).round(4).to_dict(),
        "cv_results": [{"params": r["params"], "pr_auc": r["pr_auc"]} for r in results],
    }, section="evaluation", demo_cams=demo_cams)
    print(f"  время: {elapsed:.0f} с")
    return bundle


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--demo-cams", action="store_true")
    p.add_argument("--exclude", nargs="+", default=[], metavar="FEATURE",
                   help="исключить признаки (в дополнение к model.exclude_features)")
    p.add_argument("--figures-only", action="store_true",
                   help="только перерисовать графики по сохранённой модели, без переобучения")
    args = p.parse_args()
    pd.set_option("display.width", 220)
    for point in points(role="train"):
        print(f"== {point['id']}" + (" [ДЕМО: CAMS вместо измерений]" if args.demo_cams else ""))
        if args.figures_only:
            redraw_figures(point["id"], args.demo_cams)
        else:
            train_point(point["id"], args.demo_cams, args.exclude)


if __name__ == "__main__":
    main()
