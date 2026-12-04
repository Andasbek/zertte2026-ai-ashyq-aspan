"""Схема решения для README и презентации.

Запуск: python src/architecture.py
Результат: docs/architecture.png (16:9, для слайда) и docs/architecture.svg
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from config import ROOT  # noqa: E402

# Цвета групп: источники, обучение, прогноз, результат, пользователь
SOURCE = ("#E3EEF9", "#2F6DB5")
TRAIN = ("#E5F4E7", "#2E7D32")
RUN = ("#FFF1DC", "#C77700")
ARTIFACT = ("#EEEEEE", "#616161")
USER = ("#F1E6F7", "#7B3FA0")
TEXT = "#1F1F1F"


def box(ax, x, y, w, h, title, body, colors, title_size=13, body_size=11):
    fill, edge = colors
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                linewidth=1.6, edgecolor=edge, facecolor=fill))
    if not body:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=title_size,
                fontweight="bold", color=edge)
    else:
        ax.text(x + w / 2, y + h - 0.2, title, ha="center", va="top", fontsize=title_size,
                fontweight="bold", color=edge)
        ax.text(x + w / 2, y + h - 0.62, body, ha="center", va="top", fontsize=body_size,
                color=TEXT, linespacing=1.35)
    return {"l": (x, y + h / 2), "r": (x + w, y + h / 2), "t": (x + w / 2, y + h), "b": (x + w / 2, y)}


def arrow(ax, start, end, color="#555555", style="-|>", rad=0.0, lw=1.6, ls="-"):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=14, color=color,
                                 linewidth=lw, linestyle=ls, connectionstyle=f"arc3,rad={rad}",
                                 shrinkA=2, shrinkB=2))


def lane(ax, y, h, label, colors):
    fill, edge = colors
    ax.add_patch(FancyBboxPatch((3.75, y), 12.0, h, boxstyle="round,pad=0.02,rounding_size=0.15",
                                linewidth=1.0, edgecolor=edge, facecolor="white", linestyle=(0, (4, 3))))
    ax.text(3.95, y + h - 0.12, label, ha="left", va="top", fontsize=11, fontweight="bold", color=edge)


def draw():
    fig, ax = plt.subplots(figsize=(16, 9))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 9)
    ax.axis("off")

    ax.text(0.3, 8.75, "Ashyq Aspan — как устроено решение", fontsize=20, fontweight="bold",
            va="top", color=TEXT)
    ax.text(0.3, 8.22, "Вероятность того, что средний PM2.5 за учебную смену завтра или послезавтра "
            "превысит 35,5 мкг/м³. Прогноз выпускается в 18:00 накануне.",
            fontsize=12.5, va="top", color="#444444")
    ax.plot([10.9, 11.5], [7.78, 7.78], color=SOURCE[1], lw=1.4)
    ax.text(11.6, 7.78, "архив для обучения", fontsize=10.5, va="center", color="#444444")
    ax.plot([13.4, 14.0], [7.78, 7.78], color=SOURCE[1], lw=1.2, ls=(0, (3, 3)))
    ax.text(14.1, 7.78, "свежие данные", fontsize=10.5, va="center", color="#444444")

    # --- Источники
    ax.text(1.8, 7.7, "Источники данных", ha="center", fontsize=12, fontweight="bold", color=SOURCE[1])
    pm = box(ax, 0.3, 5.75, 3.0, 1.55, "Измерения PM2.5",
             "OpenAQ, эталонная станция\nили Almaty Air Initiative\nпочасовой ряд", SOURCE)
    wx = box(ax, 0.3, 3.85, 3.0, 1.6, "Прогноз погоды",
             "Open-Meteo: ветер,\nтемпература, влажность,\nинверсия T850−T2m", SOURCE)
    cams = box(ax, 0.3, 2.1, 3.0, 1.45, "Прогноз CAMS PM2.5",
               "Open-Meteo Air Quality,\nглобальная модель ~45 км", SOURCE)
    aq = box(ax, 0.3, 0.45, 3.0, 1.3, "aqicn",
             "текущие значения\nпо районам (без прогноза)", SOURCE)

    # --- Обучение
    lane(ax, 4.55, 3.05, "Обучение · python src/train.py", TRAIN)
    w, h, y = 2.15, 2.2, 4.75
    xs = [3.95, 6.3, 8.65, 11.0, 13.35]
    s1 = box(ax, xs[0], y, w, h, "1. Загрузка", "download.py\nархив измерений,\nпогоды и CAMS\nс 2022 года", TRAIN)
    s2 = box(ax, xs[1], y, w, h, "2. Подготовка", "prepare.py\nсмены 08–13 и 13–18\nцель: среднее\nPM2.5 > 35,5", TRAIN)
    s3 = box(ax, xs[2], y, w, h, "3. Признаки", "features.py\nтолько то, что\nизвестно к 18:00\nнакануне", TRAIN)
    s4 = box(ax, xs[3], y, w, h, "4. Модель", "LightGBM исправляет\nCAMS по местным\nданным; калибровка\nи границы\nсветофора", TRAIN)
    s5 = box(ax, xs[4], y, w, h, "Проверка", "evaluate.py\nотложенный год\nпротив трёх\nбазовых вариантов", TRAIN)
    for a, b in ((s1, s2), (s2, s3), (s3, s4), (s4, s5)):
        arrow(ax, a["r"], b["l"], color=TRAIN[1])

    # --- Результат обучения
    art = box(ax, 8.3, 3.6, 4.3, 0.7, "models/model.joblib · metrics.json", None, ARTIFACT, title_size=12)
    arrow(ax, s4["b"], (art["t"][0] + 0.9, art["t"][1]), color=ARTIFACT[1])
    arrow(ax, s5["b"], (art["r"][0], art["r"][1] + 0.15), color=ARTIFACT[1], rad=-0.25)

    # --- Прогноз
    lane(ax, 0.3, 3.0, "Прогноз · страница streamlit run src/app.py", RUN)
    w2, h2, y2 = 2.75, 2.25, 0.5
    xr = [3.95, 6.95, 9.95, 12.95]
    r1 = box(ax, xr[0], y2, w2, h2, "Входные данные",
             "«Онлайн»: API в момент\nзапроса\n«Сохранённый срез»:\ndata/snapshot/", RUN)
    r2 = box(ax, xr[1], y2, w2, h2, "Расчёт прогноза",
             "predict.py: те же признаки\nна 18:00 → вероятность\n→ цвет светофора\n→ 3 фактора SHAP", RUN)
    r3 = box(ax, xr[2], y2, w2, h2, "Страница",
             "светофор и вероятность,\nобъяснение простыми\nсловами, PM2.5 за 72 ч,\nметрики «О модели»", RUN)
    u = box(ax, xr[3], y2, w2, h2, "Завуч, учитель",
            "урок физкультуры\nна улице или\nв помещении?\nРекомендация,\nне норматив", USER)
    for a, b in ((r1, r2), (r2, r3), (r3, u)):
        arrow(ax, a["r"], b["l"], color=RUN[1])
    arrow(ax, art["b"], r2["t"], color=ARTIFACT[1], rad=0.15)

    # --- Источники → этапы
    for src in (pm, wx, cams):
        arrow(ax, src["r"], (s1["l"][0], s1["l"][1] + (src["r"][1] - 5.0) * 0.25), color=SOURCE[1], lw=1.2)
        arrow(ax, src["r"], (r1["l"][0], r1["l"][1] + (src["r"][1] - 4.5) * 0.2), color=SOURCE[1],
              lw=1.0, ls=(0, (3, 3)))
    arrow(ax, aq["r"], (r1["l"][0], r1["l"][1] - 0.55), color=SOURCE[1], lw=1.0, ls=(0, (3, 3)))

    fig.tight_layout(pad=0.3)
    return fig


def main():
    fig = draw()
    out = ROOT / "docs" / "architecture"
    fig.savefig(out.with_suffix(".png"), dpi=120)
    fig.savefig(out.with_suffix(".svg"))
    plt.close(fig)
    print(f"  сохранено {out.with_suffix('.png').relative_to(ROOT)} и .svg")


if __name__ == "__main__":
    main()
