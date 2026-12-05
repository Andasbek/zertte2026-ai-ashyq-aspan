"""Презентация защиты: 12 слайдов 16:9 в docs/presentation.pdf.

Цифры берутся из models/metrics.json, графики — из docs/, поэтому после
переобучения презентация пересобирается одной командой.

Запуск:
    python src/presentation.py
    python src/presentation.py --team "Имя Фамилия, Имя Фамилия" --png  # + PNG каждого слайда
"""
import argparse
import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from config import ROOT, load_config, path  # noqa: E402

W, H = 13.333, 7.5
INK = "#1F1F1F"
MUTED = "#5F6368"
BLUE = "#2F6DB5"
GREEN = "#2E7D32"
ORANGE = "#C77700"
RED = "#C62828"
LIGHT = {"blue": "#E3EEF9", "green": "#E5F4E7", "orange": "#FFF1DC", "grey": "#F1F3F4", "red": "#FDE7E7"}
METHOD = {"model": "Модель (LightGBM)", "climatology": "Климатология",
          "cams_raw": "CAMS без поправки", "persistence": "«Завтра как сегодня»"}
ORDER = ["model", "climatology", "cams_raw", "persistence"]
TOTAL = 12


def num(x, digits=2):
    return f"{x:.{digits}f}".replace(".", ",")


def pct(x):
    return f"{x * 100:.0f} %"


class Deck:
    def __init__(self, pdf: PdfPages, png_dir=None):
        self.pdf, self.png_dir, self.n = pdf, png_dir, 0

    def slide(self, title=None, kicker=None):
        self.n += 1
        fig = plt.figure(figsize=(W, H))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set_xlim(0, W)
        ax.set_ylim(0, H)
        ax.axis("off")
        if title:
            if kicker:
                ax.text(0.6, 6.95, kicker.upper(), fontsize=11, color=BLUE, fontweight="bold", va="top")
            ax.text(0.6, 6.6, title, fontsize=26, color=INK, fontweight="bold", va="top")
        ax.text(W - 0.6, 0.3, f"{self.n} / {TOTAL}", fontsize=10, color=MUTED, ha="right")
        ax.text(0.6, 0.3, "Ashyq Aspan", fontsize=10, color=MUTED)
        return fig, ax

    def save(self, fig):
        self.pdf.savefig(fig)
        if self.png_dir:
            fig.savefig(self.png_dir / f"slide_{self.n:02d}.png", dpi=80)
        plt.close(fig)


def card(ax, x, y, w, h, color="grey", edge=None):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                facecolor=LIGHT[color], edgecolor=edge or "none", linewidth=1.5))


def bullets(ax, x, y, items, size=15, gap=0.62, color=INK, width_note=None):
    for item in items:
        ax.text(x, y, "•", fontsize=size, color=BLUE, va="top")
        ax.text(x + 0.3, y, item, fontsize=size, color=color, va="top", linespacing=1.3)
        lines = item.count("\n") + 1
        y -= lines * size * 1.45 / 72 + gap * 0.55  # высота текста в дюймах + отступ
    return y


def image(fig, file, rect):
    img = mpimg.imread(file)
    a = fig.add_axes(rect)
    a.imshow(img)
    a.axis("off")


def source(ax, text):
    ax.text(0.6, 0.62, text, fontsize=9, color=MUTED, va="bottom")


def rows_by_method(rows, period):
    return {r["method"]: r for r in rows if r["horizon"] == "all" and r["period"] == period}


def metrics_table(ax, x, y, rows, cols, col_w, row_h=0.52, size=14):
    """Простая таблица: первая строка — заголовки, модель выделена."""
    header, *body = rows
    for j, text in enumerate(header):
        ax.text(x + sum(col_w[:j]) + (0 if j == 0 else col_w[j] - 0.1), y, text, fontsize=size - 2,
                color=MUTED, ha="left" if j == 0 else "right", va="center", fontweight="bold")
    ax.plot([x, x + sum(col_w)], [y - row_h / 2, y - row_h / 2], color="#DADCE0", lw=1)
    for i, row in enumerate(body):
        yy = y - row_h * (i + 1)
        bold = i == 0
        if bold:
            ax.add_patch(FancyBboxPatch((x - 0.1, yy - row_h / 2 + 0.04), sum(col_w) + 0.1, row_h - 0.08,
                                        boxstyle="round,pad=0,rounding_size=0.08", facecolor=LIGHT["green"],
                                        edgecolor="none"))
        for j, text in enumerate(row):
            ax.text(x + sum(col_w[:j]) + (0 if j == 0 else col_w[j] - 0.1), yy, text, fontsize=size,
                    color=GREEN if bold and j else INK, ha="left" if j == 0 else "right", va="center",
                    fontweight="bold" if bold else "normal")


# ------------------------------------------------------------------------- слайды

def s01_title(deck, team):
    fig, ax = deck.slide()
    ax.add_patch(FancyBboxPatch((0, 0), W, H, boxstyle="square,pad=0", facecolor="#F7FAFD", edgecolor="none",
                                zorder=-1))
    for i, c in enumerate((GREEN, "#F9A825", RED)):
        ax.add_patch(plt.Circle((1.15, 5.3 - i * 0.75), 0.28, color=c))
    ax.text(2.0, 5.55, "Ashyq Aspan", fontsize=54, fontweight="bold", color=INK, va="center")
    ax.text(2.0, 4.6, "Можно ли завтра проводить урок физкультуры на улице?", fontsize=24, color=INK,
            va="center")
    ax.text(2.0, 3.85, "Прогноз превышения PM2.5 за учебную смену в Алматы:\n"
            "модель LightGBM исправляет глобальный прогноз CAMS по местным данным",
            fontsize=16, color=MUTED, va="center", linespacing=1.4)
    if team:
        ax.text(2.0, 2.4, f"Команда: {team}", fontsize=15, color=INK)
    ax.text(2.0, 1.85, "Декабрь 2026", fontsize=13, color=MUTED)
    deck.save(fig)


def s02_problem(deck, stats):
    fig, ax = deck.slide("Зимой в Алматы смог — почти каждый второй день", "Проблема")
    cards = [
        ("52", "дня с высоким загрязнением\nи только 19 чистых —\nянварь–апрель 2026", "red"),
        (pct(stats["heating_rate"]), "учебных смен в отопительный\nсезон выше 35,5 мкг/м³\n(станция OpenAQ 8876)", "orange"),
        ("74–83 %", "смен с превышением\nв январе и феврале", "orange"),
    ]
    for i, (big, text, color) in enumerate(cards):
        x = 0.6 + i * 4.1
        card(ax, x, 2.9, 3.8, 2.9, color)
        ax.text(x + 0.3, 5.4, big, fontsize=44, fontweight="bold", color=RED if color == "red" else ORANGE,
                va="top")
        ax.text(x + 0.3, 4.15, text, fontsize=14, color=INK, va="top", linespacing=1.35)
    ax.text(0.6, 2.35, "Завуч и учитель физкультуры каждый день решают: урок на улице или в зале.\n"
            "Им нужен ответ на завтра по своей смене, а не график концентраций.",
            fontsize=16, color=INK, va="top", linespacing=1.4)
    source(ax, "Источники: Kazinform по данным Almaty Air Initiative (inform.kz, 2026); "
               "OpenAQ, станция 8876, 2022–2025; порог — начало категории AQI «вредно для чувствительных групп» (EPA, 2024).")
    deck.save(fig)


def s03_gap(deck, stats, ev):
    fig, ax = deck.slide("Готовые прогнозы не отвечают на вопрос школы", "Почему мало существующих")
    cols = [
        ("Городской AQI", "blue", ["показывает воздух сейчас,\nа не завтра", "одно число на город,\nбез учебных смен"]),
        ("Прогноз CAMS", "blue", [f"глобальная модель,\nсетка около 45 км",
                                   f"занижает: {num(stats['cams_mean'], 0)} против\n{num(stats['pm_mean'], 0)} мкг/м³ на станции",
                                   f"находит {pct(ev['cams_raw']['recall'])} грязных смен"]),
        ("Ashyq Aspan", "green", ["вероятность для смены\nзавтра и послезавтра",
                                  "выпуск в 18:00 накануне", "светофор и три причины\nпростыми словами"]),
    ]
    for i, (head, color, items) in enumerate(cols):
        x = 0.6 + i * 4.1
        card(ax, x, 1.3, 3.8, 4.4, color, edge=GREEN if color == "green" else None)
        ax.text(x + 0.3, 5.35, head, fontsize=19, fontweight="bold", color=GREEN if color == "green" else BLUE,
                va="top")
        bullets(ax, x + 0.3, 4.6, items, size=14, gap=0.5)
    deck.save(fig)


def s04_architecture(deck, fig_path):
    fig, ax = deck.slide()
    image(fig, fig_path, [0.02, 0.07, 0.96, 0.92])
    deck.save(fig)


def s05_task(deck, info):
    fig, ax = deck.slide("Постановка задачи и данные", "Задача для ИИ")
    card(ax, 0.6, 1.2, 5.9, 4.6, "blue")
    ax.text(0.9, 5.45, "Классификация", fontsize=18, fontweight="bold", color=BLUE, va="top")
    bullets(ax, 0.9, 4.75, [
        "объект: точка × дата × смена\n(08–13 и 13–18 по Алматы)",
        "цель: средний PM2.5 за смену\nвыше 35,5 мкг/м³",
        "выпуск в 18:00 накануне,\nгоризонт 1 и 2 дня",
        "признаки — только то, что известно\nк 18:00; это проверяют тесты",
    ], size=14, gap=0.48)
    card(ax, 6.9, 1.2, 5.85, 4.6, "grey")
    ax.text(7.2, 5.45, "Данные (открытые, без ключей)", fontsize=18, fontweight="bold", color=INK, va="top")
    train, test = info["train_period"], info["test_period"]
    bullets(ax, 7.2, 4.75, [
        "PM2.5: OpenAQ, станция 8876,\nпочасово, 2022 — 14.11.2025",
        "погода и CAMS: архивы\nпрогнозов Open-Meteo",
        f"обучение: {train[0][:4]} — {fmt_date(train[1])}",
        f"тест — отложенный год:\n{fmt_date(test[0])} — {fmt_date(test[1])}",
        "деление только по времени,\nподбор — расширяющимся окном",
    ], size=14, gap=0.48)
    deck.save(fig)


def fmt_date(iso):
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def s06_model(deck, fig_path, info):
    fig, ax = deck.slide("Модель исправляет CAMS по местным данным", "Как работает")
    bullets(ax, 0.6, 5.7, [
        "LightGBM: градиентный бустинг\nна " + str(info["n_features"]) + " признаках",
        "история PM2.5, погода на смену\nи ночь перед ней, прогноз CAMS,\nкалендарь и праздники",
        "калибровка вероятностей\n(изотоническая регрессия)",
        "красный сигнал настроен находить\nне меньше 80 % грязных смен",
        "SHAP: три главные причины\nкаждого прогноза",
    ], size=14, gap=0.35)
    card(ax, 0.6, 0.7, 5.6, 0.85, "orange")
    ax.text(0.85, 1.4, "Главный признак — инверсия: тёплый воздух\nна высоте 1,5 км запирает смог у земли",
            fontsize=13, color=INK, va="top", linespacing=1.35)
    image(fig, fig_path, [0.5, 0.1, 0.48, 0.72])
    deck.save(fig)


def s07_results(deck, ev, ev_h, info):
    test = info["test_period"]
    fig, ax = deck.slide("Модель лучше всех трёх базовых вариантов", "Результаты")
    ax.text(0.6, 5.85, f"Отложенный год {fmt_date(test[0])} — {fmt_date(test[1])}: "
            f"{ev['model']['n']} прогнозов, {ev['model']['positives']} смен с превышением",
            fontsize=13, color=MUTED, va="top")
    rows = [["Метод", "F1", "PR-AUC", "Brier ↓", "Полнота\nзимой"]]
    for m in ORDER:
        rows.append([METHOD[m], num(ev[m]["f1"]), num(ev[m]["pr_auc"]), num(ev[m]["brier"], 3),
                     num(ev_h[m]["recall"])])
    metrics_table(ax, 0.6, 4.75, rows, None, [3.0, 0.9, 1.15, 1.1, 1.15], row_h=0.62, size=15)

    b = plt.gcf().add_axes([0.74, 0.22, 0.23, 0.5])
    labels = ["Модель", "Климатология", "CAMS", "Как сегодня"]
    vals = [ev[m]["pr_auc"] for m in ORDER]
    colors = [GREEN] + ["#B0BEC5"] * 3
    b.barh(labels[::-1], vals[::-1], color=colors[::-1])
    for i, v in enumerate(vals[::-1]):
        b.text(v + 0.01, i, num(v), va="center", fontsize=12)
    b.set_xlim(0, 1.05)
    b.set_title("PR-AUC на тесте", fontsize=13, loc="left")
    b.spines[["top", "right"]].set_visible(False)
    b.tick_params(labelsize=11)
    ax.text(0.6, 1.25, "PR-AUC и F1 — качество при редких превышениях; Brier — насколько можно верить вероятности.\n"
            "Accuracy не используем: летом почти все смены чистые, и она завышает любую модель.",
            fontsize=12, color=MUTED, va="top", linespacing=1.4)
    deck.save(fig)


def s08_errors(deck, fig_path, ev_h):
    m = ev_h["model"]["confusion"]
    fig, ax = deck.slide("Цена ошибки: пропуск хуже ложной тревоги", "Ошибки модели")
    image(fig, fig_path, [0.02, 0.12, 0.6, 0.66])
    x = 8.4
    card(ax, x, 1.3, 4.35, 4.5, "orange")
    ax.text(x + 0.3, 5.45, "Отопительный сезон", fontsize=17, fontweight="bold", color=ORANGE, va="top")
    bullets(ax, x + 0.3, 4.75, [
        f"модель находит {pct(ev_h['model']['recall'])}\nгрязных смен, пропущено {m['fn']}",
        f"{m['fp']} ложных тревог —\nурок в зале, хотя можно\nбыло на улице",
        "границы светофора низкие\nнамеренно: здоровье детей\nважнее лишнего урока в зале",
    ], size=14, gap=0.5)
    deck.save(fig)


def s09_transfer(deck, tr, tr_h, tinfo):
    period = tinfo["period"]
    ratio = tinfo["pm_to_cams_ratio_heating"]
    fig, ax = deck.slide("Перенос на датчик AirGradient без переобучения", "Проверка на новых данных")
    ax.text(0.6, 5.85, "Станция 8876 замолчала 14.11.2025. Модель проверена на датчике в 250 м от неё:\n"
            f"{fmt_date(period[0])} — {fmt_date(period[1])}, {tr['model']['n']} прогнозов.",
            fontsize=14, color=INK, va="top", linespacing=1.4)
    rows = [["Метод", "F1", "PR-AUC", "Brier ↓", "Полнота\nзимой"]]
    for mth in ORDER:
        rows.append([METHOD[mth], num(tr[mth]["f1"]), num(tr[mth]["pr_auc"]), num(tr[mth]["brier"], 3),
                     num(tr_h[mth]["recall"])])
    metrics_table(ax, 0.6, 4.4, rows, None, [3.4, 1.2, 1.4, 1.4, 1.4], row_h=0.6, size=15)
    x = 9.6
    card(ax, x, 1.3, 3.15, 3.8, "blue")
    ax.text(x + 0.25, 4.8, "PM2.5 / CAMS\nзимой", fontsize=15, fontweight="bold", color=BLUE, va="top",
            linespacing=1.3)
    vals = list(ratio.values())
    ax.text(x + 0.25, 3.75, f"датчик  {num(vals[1])}\nстанция {num(vals[0])}", fontsize=17, color=INK,
            va="top", linespacing=1.5, family="monospace")
    ax.text(x + 0.25, 2.45, "заметного завышения\nу недорогого датчика нет", fontsize=12, color=MUTED,
            va="top", linespacing=1.35)
    ax.text(0.6, 1.25, "Модель остаётся лучшей; полнота зимой снизилась до " + num(tr_h["model"]["recall"]) +
            " — ровно на целевом уровне.", fontsize=13, color=MUTED, va="top")
    deck.save(fig)


def s10_prototype(deck, shot):
    fig, ax = deck.slide("Прототип: ответ за один выбор", "Страница")
    image(fig, shot, [0.03, 0.08, 0.5, 0.72])
    bullets(ax, 7.4, 5.7, [
        "точка, день и смена",
        "цвет светофора, вероятность\nи рекомендация",
        "три причины простыми словами",
        "PM2.5 за 72 часа и прогноз CAMS",
        "«О модели»: метрики и ограничения",
        "режимы «Онлайн» и «Сохранённый\nсрез» — всегда подписаны",
        "открывается без ключей,\nпрогноз — за несколько секунд",
    ], size=14, gap=0.45)
    deck.save(fig)


def s11_ethics(deck):
    fig, ax = deck.slide("Этика и ограничения", "Честно о модели")
    card(ax, 0.6, 1.2, 5.9, 4.7, "green")
    ax.text(0.9, 5.55, "Этика", fontsize=18, fontweight="bold", color=GREEN, va="top")
    bullets(ax, 0.9, 4.85, [
        "только открытые данные о воздухе\nи погоде, без персональных",
        "рекомендация для школы, а не\nмедицинское или официальное\nрешение — это написано на странице",
        "показываем вероятность\nи метрики, а не только цвет",
        "конкретные школы «опасными»\nне называем",
    ], size=13.5, gap=0.46)
    card(ax, 6.9, 1.2, 5.85, 4.7, "orange")
    ax.text(7.2, 5.55, "Ограничения", fontsize=18, fontweight="bold", color=ORANGE, va="top")
    bullets(ax, 7.2, 4.85, [
        "погода и CAMS при обучении — из архива\nпрогнозов: метрики могут быть\nчуть оптимистичнее реальности",
        "одна точка: сетка CAMS 45 км\nне различает районы",
        "открытый архив отстаёт\nна несколько дней",
        "порог 35,5 — ориентир по AQI,\nа не норматив для смены",
    ], size=13.5, gap=0.46)
    deck.save(fig)


def s12_next(deck, ev, ev_h):
    fig, ax = deck.slide("Итоги и что дальше", "Вывод")
    card(ax, 0.6, 1.4, 6.1, 4.5, "green")
    ax.text(0.9, 5.55, "Сделано", fontsize=18, fontweight="bold", color=GREEN, va="top")
    best_f1 = max(ev[m]["f1"] for m in ORDER[1:])
    best_auc = max(ev[m]["pr_auc"] for m in ORDER[1:])
    bullets(ax, 0.9, 4.85, [
        f"F1 {num(ev['model']['f1'])} и PR-AUC {num(ev['model']['pr_auc'])} против\n"
        f"{num(best_f1)} и {num(best_auc)} у лучшего базового варианта",
        f"зимой находим {pct(ev_h['model']['recall'])} грязных смен",
        "модель переносится на новый\nдатчик без переобучения",
        "страница со светофором\nи объяснением работает без ключей",
    ], size=14, gap=0.48)
    card(ax, 7.1, 1.4, 5.65, 4.5, "blue")
    ax.text(7.4, 5.55, "Дальше", fontsize=18, fontweight="bold", color=BLUE, va="top")
    bullets(ax, 7.4, 4.85, [
        "прогноз по районам: в Алматы\nбольше 100 датчиков AirGradient",
        "проверка на настоящих прогнозах\nпогоды (Previous Runs API)",
        "казахский язык страницы",
        "отзыв учителя физкультуры\nсвоей школы",
    ], size=14, gap=0.48)
    ax.text(W / 2, 0.85, "Спасибо! Вопросы?", fontsize=20, fontweight="bold", color=INK, ha="center")
    deck.save(fig)


# ---------------------------------------------------------------------------- main

def data_stats() -> dict:
    """Цифры о данных станции обучения: доля превышений зимой, средние PM2.5 и CAMS."""
    import pandas as pd

    from config import points

    pid = points(role="train")[0]["id"]
    f = pd.read_csv(path("interim") / pid / "features.csv", parse_dates=["date"])
    v = f.dropna(subset=["target"])
    v1 = v[v["horizon"] == 1]
    heating = load_config()["split"]["heating_season_months"]
    h = v1[v1["date"].dt.month.isin(heating)]
    both = v1.dropna(subset=["shift_cams_pm2_5"])
    return {"heating_rate": float(h["target"].mean()),
            "pm_mean": float(both["pm25_mean"].mean()), "cams_mean": float(both["shift_cams_pm2_5"].mean())}


def build(team: str | None = None, png: bool = False):
    metrics = json.loads(path("metrics").read_text(encoding="utf-8"))
    info, tinfo = metrics["info"], metrics.get("transfer_info", {})
    ev, ev_h = rows_by_method(metrics["evaluation"], "year"), rows_by_method(metrics["evaluation"], "heating")
    tr, tr_h = rows_by_method(metrics["transfer"], "year"), rows_by_method(metrics["transfer"], "heating")
    stats = data_stats()
    docs = ROOT / "docs"
    out = docs / "presentation.pdf"
    png_dir = None
    if png:
        png_dir = docs / "slides"
        png_dir.mkdir(exist_ok=True)

    with PdfPages(out) as pdf:
        deck = Deck(pdf, png_dir)
        s01_title(deck, team)
        s02_problem(deck, stats)
        s03_gap(deck, stats, ev)
        s04_architecture(deck, docs / "architecture.png")
        s05_task(deck, info)
        s06_model(deck, path("figures") / "feature_importance.png", info)
        s07_results(deck, ev, ev_h, info)
        s08_errors(deck, path("figures") / "confusion_matrix.png", ev_h)
        s09_transfer(deck, tr, tr_h, tinfo)
        s10_prototype(deck, docs / "app_screenshot.jpg")
        s11_ethics(deck)
        s12_next(deck, ev, ev_h)
        d = pdf.infodict()
        d["Title"] = "Ashyq Aspan — прогноз смога для уроков на улице"
    assert deck.n == TOTAL, deck.n
    print(f"  сохранено {out.relative_to(ROOT)}: {deck.n} слайдов")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--team", help="состав команды для титульного слайда")
    p.add_argument("--png", action="store_true", help="сохранить PNG каждого слайда в docs/slides/")
    args = p.parse_args()
    build(args.team, args.png)


if __name__ == "__main__":
    main()
