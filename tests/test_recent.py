"""Блок «Как модель угадывала последние 30 дней»: период, честность прогноза, подсчёт исходов."""
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from recent import recent_check, summarize  # noqa: E402
from test_predict import almaty, synthetic_inputs, tiny_bundle  # noqa: E402


def make_table(days=10, as_of="2026-12-12 19:00", pm=None):
    pm0, weather, cams = synthetic_inputs()
    bundle = tiny_bundle(pm0, weather, cams)
    return recent_check(bundle, pm0 if pm is None else pm, weather, cams, almaty(as_of), days)


def test_period_ends_on_last_issue_day():
    # после 18:00 12.12 обе смены 12.12 уже закончились
    table = make_table(days=10, as_of="2026-12-12 19:00")
    assert table["date"].min() == date(2026, 12, 3) and table["date"].max() == date(2026, 12, 12)
    assert len(table) == 20 and set(table["shift"]) == {"first", "second"}
    # до 18:00 последний полный день — вчерашний
    assert make_table(days=10, as_of="2026-12-12 11:00")["date"].max() == date(2026, 12, 11)


def test_forecast_uses_only_data_before_issue():
    pm, weather, cams = synthetic_inputs()
    base = make_table(days=5, pm=pm)
    # испортим все измерения после выпуска на 10.12 (09.12 18:00): прогноз на 10.12 не должен измениться
    spoiled = pm.copy()
    spoiled[spoiled.index >= almaty("2026-12-09 18:00")] = 500.0
    after = make_table(days=5, pm=spoiled)
    day = date(2026, 12, 10)
    b = base[base["date"] == day]["probability"].to_numpy()
    a = after[after["date"] == day]["probability"].to_numpy()
    assert (a == b).all()
    # а факт за 10.12 считается по испорченным измерениям — значит, они действительно попали в ряд
    assert (after[after["date"] == day]["exceeded"] == 1).all()


def test_outcomes_and_summary():
    table = make_table(days=10)
    assert set(table["outcome"]) <= {"caught", "warned", "missed", "false_alarm", "clean_ok", "no_data"}
    s = summarize(table)
    assert s["dirty"] + s["clean"] + s["no_data"] == len(table)
    dirty = table[table["exceeded"] == 1]
    assert s["dirty"] == len(dirty)
    assert s["missed"] == int((dirty["color"] == "green").sum())


def test_summary_counts_by_hand():
    table = pd.DataFrame({"outcome": ["caught", "caught", "warned", "missed", "false_alarm",
                                      "clean_ok", "clean_ok", "no_data"]})
    assert summarize(table) == {"dirty": 4, "caught": 2, "warned": 1, "missed": 1,
                                "clean": 3, "false_alarm": 1, "no_data": 1}
