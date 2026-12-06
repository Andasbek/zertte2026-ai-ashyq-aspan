"""Тексты страницы на казахском и русском: полнота словарей и объяснения прогноза."""
import re
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))
import i18n  # noqa: E402
from predict import describe_factor  # noqa: E402


def test_both_languages_have_same_keys():
    assert set(i18n.UI["kk"]) == set(i18n.UI["ru"])
    assert set(i18n.FEATURE_LABELS["kk"]) == set(i18n.FEATURE_LABELS["ru"])
    for key in ("colors", "methods", "periods", "cols"):
        assert set(i18n.UI["kk"][key]) == set(i18n.UI["ru"][key]), key


def test_every_key_used_on_page_exists():
    code = (SRC / "app.py").read_text(encoding="utf-8")
    keys = set(re.findall(r't\(L, "([a-z0-9_]+)"', code))
    # ключи, собираемые из переменных: mode_{m}, badge_{mode}, shift_{name}, pm_now/pm_snapshot
    keys |= {"mode_snapshot", "mode_online", "badge_snapshot", "badge_online", "shift_first", "shift_second",
             "pm_now", "pm_snapshot", "series_measured", "series_measured_demo", "stale_mark", "above", "below"}
    assert keys, "в app.py не нашлось вызовов t()"
    for lang in i18n.LANGS:
        missing = keys - set(i18n.UI[lang])
        assert not missing, f"{lang}: нет ключей {sorted(missing)}"


def test_format_placeholders_match():
    for key, ru in i18n.UI["ru"].items():
        if isinstance(ru, str):
            assert set(re.findall(r"{(\w+)}", ru)) == set(re.findall(r"{(\w+)}", i18n.UI["kk"][key])), key


def test_t_formats_and_falls_back_to_russian():
    assert i18n.t("kk", "stale_hours", h="5") == "5 сағат бұрын"
    assert i18n.t("ru", "stale_hours", h="5") == "5 ч назад"
    assert i18n.t("xx", "stale_none") == "нет данных"


def test_describe_factor_in_kazakh():
    assert describe_factor("pm_mean_24h", 48.3, 0.4, "kk") == \
        "Соңғы тәуліктегі орташа PM2.5: 48 мкг/м³ — смог қаупін арттырады"
    assert describe_factor("w_wind_speed_10m", 3.24, -0.2, "kk") == \
        "Ауысымдағы жел жылдамдығы: 3.2 км/сағ — смог қаупін азайтады"
    assert describe_factor("is_day_off", 1, 0.1, "kk").startswith("Демалыс немесе мереке: иә")
    assert "деректер жоқ" in describe_factor("w_boundary_layer_height", float("nan"), 0.1, "kk")


def test_describe_factor_defaults_to_russian():
    assert describe_factor("pm_mean_24h", 48.3, 0.4).endswith("повышает риск смога")


@pytest.mark.parametrize("source, expected", [
    ("архив OpenAQ, location 6175390", "OpenAQ мұрағаты, location 6175390"),
    ("OpenAQ, станция 8876", "OpenAQ, 8876 станциясы"),
    ("ДЕМО: CAMS вместо измерений", "ДЕМО: өлшемдердің орнына CAMS"),
])
def test_source_label_kk(source, expected):
    assert i18n.source_label(source, "kk") == expected
    assert i18n.source_label(source, "ru") == source


def test_point_names():
    point = {"name": "Алматы", "name_kk": "Алматы қ."}
    assert i18n.point_name(point, "kk") == "Алматы қ."
    assert i18n.point_name(point, "ru") == "Алматы"
    assert i18n.point_name({"name": "X"}, "kk") == "X"


def test_figure_labels_complete():
    assert set(i18n.FIGURES["kk"]) == set(i18n.FIGURES["ru"])
    assert set(i18n.SHORT_FEATURES["kk"]) == set(i18n.SHORT_FEATURES["ru"])
    # подписи есть для всех признаков, по которым считается важность
    assert set(i18n.FEATURE_LABELS["ru"]) <= set(i18n.SHORT_FEATURES["ru"]) | {
        "w_boundary_layer_height", "night_boundary_layer_height"}


def test_figure_file():
    assert i18n.figure_file("confusion_matrix", "ru") == "confusion_matrix.png"
    assert i18n.figure_file("confusion_matrix", "kk") == "confusion_matrix_kk.png"

