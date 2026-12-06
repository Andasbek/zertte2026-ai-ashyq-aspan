// Презентация защиты: docs/presentation.pptx (главный файл) и docs/presentation.pdf (выгрузка из него).
//
// 12 слайдов: таблицы и графики — родные объекты PowerPoint, у каждого слайда есть
// заметки докладчика. Метрики модели берутся из models/metrics.json.
//
// Запуск (нужен Node.js):
//   npm install pptxgenjs react react-dom react-icons sharp
//   node src/presentation_pptx.js [--team "Имя Фамилия, Имя Фамилия"]
// PDF выгружается из PowerPoint-файла, например LibreOffice:
//   soffice --headless --convert-to pdf --outdir docs docs/presentation.pptx

const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const Fa = require("react-icons/fa");

const ROOT = path.resolve(__dirname, "..");
const DOCS = path.join(ROOT, "docs");
const OUT = path.join(DOCS, "presentation.pptx");

// Факты о данных станции 8876 за 2022–2025 (data/interim, см. README «Проблема»).
// После перезагрузки данных их нужно обновить вместе с README.
const FACTS = {
  heatingRate: 0.59, pmMean: 33, camsMean: 21,
  monthly: [0.74, 0.83, 0.33, 0.08, 0.01, 0.01, 0.01, 0.0, 0.01, 0.21, 0.48, 0.66],
};

// Палитра: глубокое вечернее небо доминирует, янтарь — цвет дымки и главный акцент,
// зелёный и красный — только для смысла «чисто / грязно», как в светофоре.
const C = {
  navy: "0E2A47", navy2: "183D63", ink: "1C2733", grey: "66788A", line: "D9E1E8", mist: "F1F5F9",
  amber: "E8A33D", amberDk: "B4741A", amberBg: "FDF3E3", green: "2E8B57", greenBg: "E6F4EC",
  red: "C8433A", redBg: "FBE9E7", white: "FFFFFF", haze: "AFC3D6", steel: "9FB1C3",
};
const THEME = {
  name: "Ashyq Aspan", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: C.ink, lt1: C.white, dk2: C.navy, lt2: C.mist, accent1: C.amber, accent2: C.green,
            accent3: C.red, accent4: C.navy2, accent5: C.grey, accent6: C.steel, hlink: C.navy2,
            folHlink: C.grey },
};

const METHOD = { model: "Модель", climatology: "Климатология", cams_raw: "CAMS", persistence: "Как сегодня" };
const ORDER = ["model", "climatology", "cams_raw", "persistence"];
const FEATURE_RU = {
  w_inversion_850: "Инверсия в смену", day_of_year_cos: "Время года", day_of_year_sin: "Время года (2)",
  night_temperature_2m: "Температура ночью", heating_period: "Отопительный период",
  shift_cams_pm2_5: "Прогноз CAMS на смену", night_wind_speed_10m: "Ветер ночью", pm_mean_7d: "PM2.5 за неделю",
  w_wind_u: "Ветер запад–восток", w_wind_v: "Ветер юг–север", night_inversion_850: "Инверсия ночью",
  is_second_shift: "Вторая смена", w_wind_speed_850hPa: "Ветер на 1,5 км", w_precipitation_sum: "Осадки",
  w_relative_humidity_2m: "Влажность", pm_mean_6h: "PM2.5 за 6 часов",
};

const num = (x, d = 2) => x.toFixed(d).replace(".", ",");
const pct = (x) => `${Math.round(x * 100)} %`;  // неразрывный пробел: число не отрывается от %
const fmtDate = (iso) => iso.split("-").reverse().join(".");
const argValue = (flag) => { const i = process.argv.indexOf(flag); return i > 0 ? process.argv[i + 1] : null; };
const bestOf = (rows, key) => Math.max(...ORDER.slice(1).map((m) => rows[m][key]));

function byMethod(rows, period) {
  const out = {};
  rows.filter((r) => r.horizon === "all" && r.period === period).forEach((r) => { out[r.method] = r; });
  return out;
}

async function icon(name, color = "#FFFFFF") {
  const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(Fa[name], { size: 256, color }));
  const png = await sharp(Buffer.from(svg)).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

// ------------------------------------------------------------------- макеты

function defineLayouts(pres) {
  const title = (color) => ({ placeholder: { options: {
    name: "title", type: "title", x: 0.6, y: 0.42, w: 12.1, h: 0.85, fontSize: 36, bold: true, color,
    valign: "top", align: "left", margin: 0 }, text: "" } });
  const footer = (color) => ({ text: { text: "Ashyq Aspan", options: {
    x: 0.6, y: 6.98, w: 3, h: 0.28, fontSize: 10, color, margin: 0 } } });
  pres.defineSlideMaster({
    title: "TITLE_DARK", background: { color: C.navy },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.9, y: 2.15, w: 8.2, h: 1.25, fontSize: 60,
                                  bold: true, color: C.white, valign: "bottom", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 0.9, y: 3.55, w: 7.6, h: 1.1, fontSize: 26,
                                  color: C.haze, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT", background: { color: C.white }, margin: [0.5, 0.6, 0.6, 0.6],
    objects: [title(C.ink), footer(C.grey)],
    slideNumber: { x: 12.2, y: 6.98, w: 0.5, h: 0.28, fontSize: 10, color: C.grey, align: "right" },
  });
  pres.defineSlideMaster({
    title: "CLOSING_DARK", background: { color: C.navy },
    objects: [title(C.white), footer(C.haze)],
    slideNumber: { x: 12.2, y: 6.98, w: 0.5, h: 0.28, fontSize: 10, color: C.haze, align: "right" },
  });
}

// ---------------------------------------------------------------- помощники

const shadow = () => ({ type: "outer", color: "1C2733", blur: 8, offset: 2, angle: 90, opacity: 0.12 });

function box(slide, name, x, y, w, h, fill, opts = {}) {
  slide.addShape("roundRect", { x, y, w, h, rectRadius: opts.radius ?? 0.14, fill: { color: fill },
                                line: { color: opts.line || fill, width: opts.lineW || 0.75 },
                                shadow: opts.shadow ? shadow() : undefined, objectName: name });
}

function text(slide, name, value, x, y, w, h, o = {}) {
  slide.addText(value, { x, y, w, h, margin: 0, isTextBox: true, objectName: name, valign: o.valign || "top",
                         fontSize: o.size || 16, color: o.color || C.ink, bold: o.bold, align: o.align || "left",
                         italic: o.italic, lineSpacingMultiple: o.lineSpacing || 1.05 });
}

async function badge(slide, name, iconName, x, y, d, fill) {
  slide.addShape("ellipse", { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: name });
  const pad = d * 0.25;
  slide.addImage({ data: await icon(iconName), x: x + pad, y: y + pad, w: d - 2 * pad, h: d - 2 * pad,
                   objectName: `${name}: иконка`, altText: "" });
}

function chartBase(o) {
  return Object.assign({
    catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt",
    titleFontFace: "+mn-lt", catAxisLabelColor: C.ink, valAxisLabelColor: C.grey, catAxisLabelFontSize: 12,
    valAxisLabelFontSize: 11, dataLabelFontSize: 12, catGridLine: { style: "none" },
    valGridLine: { color: C.line, size: 0.75 }, showLegend: false, catAxisLineShow: false,
  }, o);
}

// ----------------------------------------------------------------- слайды

async function build(pres, M, team) {
  const ev = { y: byMethod(M.evaluation, "year"), h: byMethod(M.evaluation, "heating") };
  const tr = { y: byMethod(M.transfer, "year"), h: byMethod(M.transfer, "heating") };
  const info = M.info;
  const tinfo = M.transfer_info;
  const test = info.test_period;

  // 1. Титул ---------------------------------------------------------------
  pres.addSection({ title: "Проблема" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Проблема" });
  // справа — большой светофор: корпус и три лампы
  box(s, "Корпус светофора", 10.05, 0.95, 2.15, 5.6, C.navy2, { radius: 0.5 });
  [[C.red, "Красный"], [C.amber, "Жёлтый"], [C.green, "Зелёный"]].forEach(([c, n], i) => {
    s.addShape("ellipse", { x: 10.4, y: 1.35 + i * 1.75, w: 1.45, h: 1.45, fill: { color: c }, line: { color: c },
                            objectName: `Лампа: ${n}` });
  });
  s.addText("Ashyq Aspan", { placeholder: "title" });
  s.addText("Можно ли завтра проводить урок физкультуры на улице?", { placeholder: "body" });
  text(s, "Подзаголовок", "Прогноз превышения PM2.5 за учебную смену в Алматы. Модель LightGBM исправляет "
       + "глобальный прогноз CAMS по местным данным.", 0.9, 4.85, 7.6, 0.9, { size: 16, color: C.haze });
  text(s, "Команда и дата", team ? `${team} · декабрь 2026` : "Декабрь 2026", 0.9, 6.2, 7.6, 0.4,
       { size: 14, color: C.haze });
  s.addNotes("Ashyq Aspan — «чистое небо». Мы отвечаем на один вопрос: можно ли завтра проводить урок "
             + "физкультуры на улице.");

  // 2. Проблема: месяцы ----------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема" });
  s.addText("Зимой в Алматы смог почти через день", { placeholder: "title" });
  box(s, "Панель фактов", 0.6, 1.55, 4.3, 4.95, C.navy);
  text(s, "52 дня", "52", 0.95, 1.8, 3.6, 1.1, { size: 66, bold: true, color: C.amber });
  text(s, "Подпись 52", "дня с высоким загрязнением и только 19 чистых — январь–апрель 2026",
       0.95, 2.95, 3.6, 0.9, { size: 15, color: C.white });
  text(s, "59 %", pct(FACTS.heatingRate), 0.95, 4.0, 3.6, 1.1, { size: 66, bold: true, color: C.amber });
  text(s, "Подпись 59", "учебных смен с ноября по март выше порога 35,5 мкг/м³", 0.95, 5.15, 3.6, 0.9,
       { size: 15, color: C.white });
  const months = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
  const heat = [0, 1, 2, 10, 11];
  s.addChart(pres.charts.BAR, [
    { name: "Отопительный сезон", labels: months, values: FACTS.monthly.map((v, i) => (heat.includes(i) ? v : 0)) },
    { name: "Остальные месяцы", labels: months, values: FACTS.monthly.map((v, i) => (heat.includes(i) ? 0 : v)) },
  ], chartBase({
    x: 5.3, y: 1.5, w: 7.4, h: 4.4, barDir: "col", barGrouping: "stacked", barGapWidthPct: 45,
    chartColors: [C.amber, C.steel], showValue: true, dataLabelPosition: "inEnd", dataLabelColor: C.ink,
    // доли меньше 5 % не подписываем: подписи налезают на названия месяцев
    dataLabelFormatCode: '[<0.05]"";0%',
    valAxisHidden: true, valAxisMaxVal: 1, valGridLine: { style: "none" },
    showTitle: true, title: "Доля учебных смен выше 35,5 мкг/м³ по месяцам", titleFontSize: 14, titleColor: C.ink,
    objectName: "График по месяцам",
  }));
  text(s, "Источник", "Kazinform по данным Almaty Air Initiative, 2026; OpenAQ, станция 8876, 2022–2025. "
       + "Порог — начало категории AQI «вредно для чувствительных групп» (EPA, 2024).",
       5.3, 6.05, 7.4, 0.55, { size: 11, color: C.grey });
  s.addNotes("За четыре месяца 2026 года было 52 грязных дня и только 19 чистых. На графике видно, что беда "
             + "сезонная: в январе и феврале грязные три смены из четырёх, летом — почти никогда. Школе нужен "
             + "ответ по каждой смене.");

  // 3. Разрыв ---------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема" });
  s.addText("Готовые прогнозы не отвечают на вопрос школы", { placeholder: "title" });
  const gap = [
    ["FaCity", C.steel, C.mist, "Городской AQI",
     "Показывает воздух сейчас — одно число на город, без учебных смен и без завтра."],
    ["FaGlobeAsia", C.steel, C.mist, "Прогноз CAMS",
     `Глобальная модель с сеткой 45 км. Занижает смог: ${FACTS.camsMean} против ${FACTS.pmMean} мкг/м³ на станции `
     + `и находит лишь ${pct(ev.y.cams_raw.recall)} грязных смен.`],
    ["FaTrafficLight", C.amber, C.amberBg, "Ashyq Aspan",
     "Вероятность для конкретной смены завтра и послезавтра. Выпуск в 18:00 накануне, светофор и три причины."],
  ];
  for (const [i, [ic, col, bg, head, body]] of gap.entries()) {
    const x = 0.6 + i * 4.1;
    box(s, `Колонка: ${head}`, x, 1.6, 3.8, 3.75, bg, { line: i === 2 ? C.amber : bg, lineW: 1.5 });
    await badge(s, `Значок: ${head}`, ic, x + 0.35, 1.95, 0.9, col);
    text(s, `Заголовок: ${head}`, head, x + 0.35, 3.05, 3.1, 0.5, { size: 22, bold: true,
         color: i === 2 ? C.amberDk : C.ink });
    text(s, `Текст: ${head}`, body, x + 0.35, 3.65, 3.1, 1.6, { size: 16 });
  }
  s.addNotes("Городской индекс говорит только о текущем воздухе. Глобальный прогноз CAMS занижает загрязнение "
             + "в Алматы и находит меньше половины грязных смен. Мы даём вероятность для конкретной смены накануне.");

  // 4. Схема ----------------------------------------------------------------
  pres.addSection({ title: "Решение" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Как устроено решение", { placeholder: "title" });
  // У картинки свой заголовок и подзаголовок (верхние ~12 %) — обрезаем, их заменяет заголовок слайда
  s.addImage({ path: path.join(DOCS, "architecture.png"), x: 1.22, y: 1.35, w: 10.9, h: 6.13,
               sizing: { type: "crop", x: 0, y: 0.78, w: 10.9, h: 5.25 },
               altText: "Схема: источники данных, конвейер обучения и страница прогноза", objectName: "Схема" });
  s.addNotes("Три источника: измерения PM2.5, прогноз погоды и прогноз CAMS. Обучение идёт в пять шагов, модель "
             + "сохраняется в файл, а страница считает прогноз по свежим данным или по сохранённому срезу.");

  // 5. Постановка: временная шкала ---------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Прогноз выпускается в 18:00 накануне", { placeholder: "title" });
  text(s, "Суть задачи", "Классификация: превысит ли средний PM2.5 за смену порог 35,5 мкг/м³. "
       + "Модель видит только то, что известно к 18:00 — это проверяют тесты.", 0.6, 1.4, 12.1, 0.8, { size: 17 });
  s.addShape("line", { x: 0.9, y: 3.35, w: 11.5, h: 0, line: { color: C.line, width: 3 }, objectName: "Шкала" });
  const steps = [
    [0.9, "История до 18:00", "PM2.5 за 7 дней,\nта же смена сегодня", C.steel],
    [3.9, "18:00 — выпуск", "прогноз погоды\nи CAMS на 2 дня", C.amber],
    [6.9, "Завтра", "смены 08–13 и 13–18\nгоризонт 1 день", C.navy2],
    [9.9, "Послезавтра", "те же смены\nгоризонт 2 дня", C.navy2],
  ];
  steps.forEach(([x, head, body, col], i) => {
    s.addShape("ellipse", { x: x + 1.05, y: 3.1, w: 0.5, h: 0.5, fill: { color: col },
                            line: { color: C.white, width: 3 }, objectName: `Точка ${i + 1}` });
    text(s, `Шаг ${i + 1}`, head, x, 2.45, 2.6, 0.45, { size: 18, bold: true, align: "center",
         color: col === C.amber ? C.amberDk : C.ink });
    text(s, `Описание ${i + 1}`, body, x, 3.8, 2.6, 0.8, { size: 14, align: "center", color: C.grey });
  });
  box(s, "Данные", 0.6, 4.95, 12.1, 1.55, C.mist);
  text(s, "Данные: заголовок", "Данные — открытые, без ключей", 0.9, 5.1, 6, 0.4, { size: 16, bold: true });
  text(s, "Данные: текст", `PM2.5 — OpenAQ, станция 8876, почасово с 2022 года · погода и CAMS — архивы прогнозов `
       + `Open-Meteo · обучение ${info.train_period[0].slice(0, 4)} — ${fmtDate(info.train_period[1])} · `
       + `тест — отложенный год ${fmtDate(test[0])} — ${fmtDate(test[1])}, деление только по времени`,
       0.9, 5.55, 11.5, 0.85, { size: 14 });
  s.addNotes("Прогноз выпускается в 18:00 накануне — к этому времени известна история измерений и свежий прогноз "
             + "погоды. Тест — последний год с полным отопительным сезоном, модель его не видела.");

  // 6. Модель: признаки -----------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Модель исправляет CAMS по местным данным", { placeholder: "title" });
  const groups = [
    ["FaChartLine", "История PM2.5", "последний час, сутки, неделя"],
    ["FaCloudSun", "Погода на смену и ночь", "ветер, инверсия, влажность, осадки"],
    ["FaGlobeAsia", "Прогноз CAMS", "PM2.5 на смену и его отклонение"],
    ["FaCalendarAlt", "Календарь", "время года, выходные, праздники"],
  ];
  for (const [i, [ic, head, body]] of groups.entries()) {
    const y = 1.55 + i * 1.0;
    await badge(s, `Группа: ${head}`, ic, 0.6, y, 0.72, C.navy2);
    text(s, `Группа: ${head}, название`, head, 1.5, y + 0.02, 4.2, 0.38, { size: 17, bold: true });
    text(s, `Группа: ${head}, состав`, body, 1.5, y + 0.4, 4.2, 0.35, { size: 14, color: C.grey });
  }
  box(s, "Как обучена", 0.6, 5.6, 5.3, 1.0, C.amberBg);
  text(s, "Как обучена: текст", `LightGBM на ${info.n_features} признаках, калибровка вероятностей, `
       + "SHAP — три причины каждого прогноза", 0.85, 5.72, 4.9, 0.8, { size: 14, valign: "middle" });
  const imp = Object.entries(info.feature_importance).slice(0, 8);
  s.addChart(pres.charts.BAR, [{ name: "Вклад", labels: imp.map(([k]) => FEATURE_RU[k] || k),
                                 values: imp.map(([, v]) => v) }], chartBase({
    x: 6.3, y: 1.45, w: 6.4, h: 5.2, barDir: "bar", catAxisOrientation: "maxMin", barGapWidthPct: 40,
    chartColors: [C.navy2], valAxisHidden: true, valGridLine: { style: "none" }, showValue: false,
    catAxisLabelFontSize: 13, showTitle: true, title: "Что сильнее всего влияет на прогноз (SHAP)",
    titleFontSize: 14, titleColor: C.ink, objectName: "Важность признаков",
  }));
  s.addNotes("Модель смотрит на четыре группы признаков. Сильнее всего влияет инверсия: когда воздух на высоте "
             + "теплее, чем у земли, смог не может подняться. Дальше — время года, ночная температура и CAMS.");

  // 7. Результаты --------------------------------------------------------------------
  pres.addSection({ title: "Результаты" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("Модель лучше всех трёх базовых вариантов", { placeholder: "title" });
  const stats = [
    [num(ev.y.model.pr_auc), "PR-AUC", `лучший базовый вариант — ${num(bestOf(ev.y, "pr_auc"))}`],
    [num(ev.y.model.f1), "F1", `лучший базовый вариант — ${num(bestOf(ev.y, "f1"))}`],
    [pct(ev.h.model.recall), "грязных смен находим зимой", "цель — не меньше 80 %"],
  ];
  stats.forEach(([big, label, sub], i) => {
    const y = 1.55 + i * 1.65;
    box(s, `Показатель ${i + 1}`, 0.6, y, 4.0, 1.45, i === 2 ? C.amberBg : C.mist);
    text(s, `Показатель ${i + 1}: число`, big, 0.85, y + 0.12, 1.9, 0.8, { size: 40, bold: true,
         color: i === 2 ? C.amberDk : C.navy });
    text(s, `Показатель ${i + 1}: подпись`, label, 2.75, y + 0.2, 1.75, 0.7, { size: 15, bold: true,
         valign: "middle" });
    text(s, `Показатель ${i + 1}: сравнение`, sub, 0.85, y + 0.95, 3.6, 0.35, { size: 12, color: C.grey });
  });
  s.addChart(pres.charts.BAR, [
    { name: "PR-AUC", labels: ORDER.map((m) => METHOD[m]), values: ORDER.map((m) => ev.y[m].pr_auc) },
    { name: "F1", labels: ORDER.map((m) => METHOD[m]), values: ORDER.map((m) => ev.y[m].f1) },
  ], chartBase({
    x: 5.0, y: 1.45, w: 7.7, h: 4.6, barDir: "col", barGapWidthPct: 60, chartColors: [C.navy2, C.amber],
    showValue: true, dataLabelPosition: "outEnd", dataLabelColor: C.ink, dataLabelFormatCode: "0.00",
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisHidden: true, valGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 13, legendFontFace: "+mn-lt", legendColor: C.ink,
    catAxisLabelFontSize: 14, objectName: "Сравнение методов",
  }));
  text(s, "Период теста", `Отложенный год ${fmtDate(test[0])} — ${fmtDate(test[1])}: ${ev.y.model.n} прогнозов, `
       + `${ev.y.model.positives} смен с превышением. Brier модели ${num(ev.y.model.brier, 3)} против `
       + `${num(ev.y.climatology.brier, 3)} у климатологии — вероятностям можно верить.`,
       5.0, 6.15, 7.7, 0.6, { size: 12, color: C.grey });
  s.addNotes("На отложенном годе модель обходит все три простых способа и по PR-AUC, и по F1. Зимой она находит "
             + "95 процентов грязных смен. Accuracy мы не используем: летом почти все смены чистые.");

  // 8. Цена ошибки: сетка ------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("Цена ошибки: пропуск хуже ложной тревоги", { placeholder: "title" });
  const cm = ev.h.model.confusion;
  text(s, "Сетка: заголовок", "Отопительный сезон на тесте", 0.6, 1.45, 6.6, 0.4, { size: 16, bold: true });
  text(s, "Ось: прогноз чисто", "прогноз: чисто", 2.1, 1.95, 2.45, 0.35, { size: 13, color: C.grey, align: "center" });
  text(s, "Ось: прогноз смог", "прогноз: смог", 4.7, 1.95, 2.45, 0.35, { size: 13, color: C.grey, align: "center" });
  const cells = [
    [0, 0, cm.tn, "верно: чисто", C.mist, C.ink], [0, 1, cm.fp, "ложная тревога", C.amberBg, C.amberDk],
    [1, 0, cm.fn, "пропуск", C.redBg, C.red], [1, 1, cm.tp, "верно: смог", C.greenBg, C.green],
  ];
  cells.forEach(([r, c, n, label, bg, fg]) => {
    const x = 2.1 + c * 2.6;
    const y = 2.4 + r * 2.0;
    box(s, `Клетка: ${label}`, x, y, 2.45, 1.85, bg);
    text(s, `Клетка: ${label}, число`, String(n), x, y + 0.25, 2.45, 0.85, { size: 44, bold: true, color: fg,
         align: "center" });
    text(s, `Клетка: ${label}, подпись`, label, x, y + 1.15, 2.45, 0.4, { size: 15, color: fg, align: "center" });
  });
  text(s, "Ось: факт чисто", "факт:\nчисто", 0.6, 2.95, 1.3, 0.8, { size: 13, color: C.grey });
  text(s, "Ось: факт смог", "факт:\nсмог", 0.6, 4.95, 1.3, 0.8, { size: 13, color: C.grey });
  box(s, "Вывод", 7.85, 1.45, 4.85, 5.05, C.navy);
  text(s, "Вывод: число", pct(ev.h.model.recall), 8.2, 1.75, 4.2, 1.0, { size: 54, bold: true, color: C.amber });
  text(s, "Вывод: подпись", `грязных смен модель находит зимой — пропущено ${cm.fn}`, 8.2, 2.8, 4.2, 0.8,
       { size: 16, color: C.white });
  text(s, "Вывод: текст", `Цена — ${cm.fp} ложных тревог: урок в зале, хотя можно было на улице. Это осознанный `
       + "выбор: здоровье детей важнее лишнего урока в зале, поэтому красный сигнал загорается рано.",
       8.2, 3.85, 4.2, 2.3, { size: 15, color: C.haze });
  s.addNotes("Ошибки бывают двух видов. Пропустить грязную смену хуже, чем объявить ложную тревогу, поэтому "
             + `красный сигнал настроен находить не меньше 80 процентов грязных смен. Зимой пропущено всего ${cm.fn}.`);

  // 9. Перенос ---------------------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("На новом датчике модель тоже лучшая", { placeholder: "title" });
  text(s, "Условия", "Станция 8876 замолчала 14.11.2025. Модель без переобучения проверена на датчике AirGradient "
       + `в 250 м от неё: ${fmtDate(tinfo.period[0])} — ${fmtDate(tinfo.period[1])}, ${tr.y.model.n} прогнозов.`,
       0.6, 1.4, 12.1, 0.7, { size: 16 });
  const head = ["", "Станция 8876", "Датчик AirGradient"].map((t, j) => ({ text: t, options: {
    bold: true, color: j ? C.white : C.ink, fill: { color: j ? C.navy2 : C.white }, align: j ? "center" : "left",
    fontSize: 15 } }));
  const rows = [
    ["PR-AUC модели", num(ev.y.model.pr_auc), num(tr.y.model.pr_auc)],
    ["F1 модели", num(ev.y.model.f1), num(tr.y.model.f1)],
    ["Лучший базовый вариант, F1", num(bestOf(ev.y, "f1")), num(bestOf(tr.y, "f1"))],
    ["Полнота зимой", num(ev.h.model.recall), num(tr.h.model.recall)],
  ].map((r, i) => r.map((t, j) => ({ text: t, options: {
    fontSize: 16, color: C.ink, bold: j > 0 && i < 2, align: j ? "center" : "left",
    fill: { color: i % 2 ? C.mist : C.white } } })));
  s.addTable([head, ...rows], { x: 0.6, y: 2.35, w: 7.4, colW: [3.4, 2.0, 2.0], rowH: 0.62, valign: "middle",
                                border: { type: "none" }, margin: [0, 0.12, 0, 0.12], objectName: "Сравнение точек" });
  const ratio = tinfo.pm_to_cams_ratio_heating;
  box(s, "Сравнение через CAMS", 8.4, 2.35, 4.3, 3.1, C.amberBg);
  text(s, "CAMS: заголовок", "Датчик не завышает", 8.7, 2.55, 3.8, 0.45, { size: 18, bold: true, color: C.amberDk });
  text(s, "CAMS: числа", `${num(ratio.airgradient_6175390)} против ${num(ratio.openaq_8876)}`, 8.7, 3.1, 3.8, 0.75,
       { size: 34, bold: true, color: C.ink });
  text(s, "CAMS: подпись", "во столько раз зимний PM2.5 выше прогноза CAMS у датчика и у станции",
       8.7, 3.9, 3.8, 1.2, { size: 14, color: C.grey });
  text(s, "Вывод переноса", `Полнота зимой на датчике — ${num(tr.h.model.recall)}: ровно целевой уровень, `
       + "запаса больше нет.", 0.6, 5.65, 12.1, 0.5, { size: 13, color: C.grey });
  s.addNotes("Эталонная станция перестала передавать данные. Мы проверили модель на датчике рядом без "
             + "переобучения — она осталась лучше простых способов. Сравнение с CAMS показывает, что датчик "
             + "не завышает.");

  // 10. Прототип -----------------------------------------------------------------------
  pres.addSection({ title: "Прототип и выводы" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Прототип и выводы" });
  s.addText("Ответ за один выбор", { placeholder: "title" });
  box(s, "Рамка снимка", 0.6, 1.45, 6.95, 5.25, C.mist, { shadow: true });
  s.addImage({ path: path.join(DOCS, "app_screenshot.jpg"), x: 0.78, y: 1.6, w: 6.6, h: 4.95,
               altText: "Страница Ashyq Aspan: жёлтый светофор, вероятность 45 % и три причины",
               objectName: "Снимок страницы" });
  const feats = [
    ["1", "Выбор", "точка, день и смена — больше ничего"],
    ["2", "Ответ", "цвет светофора, вероятность и рекомендация"],
    ["3", "Причины", "три фактора простыми словами и график PM2.5 за 72 часа"],
    ["4", "Честность", "режим данных всегда подписан, метрики — в разделе «О модели»"],
  ];
  feats.forEach(([n, head2, body], i) => {
    const y = 1.55 + i * 1.28;
    s.addShape("ellipse", { x: 8.0, y, w: 0.62, h: 0.62, fill: { color: C.amber }, line: { color: C.amber },
                            objectName: `Номер ${n}` });
    text(s, `Номер ${n}: цифра`, n, 8.0, y, 0.62, 0.62, { size: 18, bold: true, color: C.white, align: "center",
         valign: "middle" });
    text(s, `Пункт ${n}`, head2, 8.85, y - 0.02, 3.85, 0.4, { size: 18, bold: true });
    text(s, `Пункт ${n}: текст`, body, 8.85, y + 0.38, 3.85, 0.75, { size: 14, color: C.grey });
  });
  s.addNotes("Страница отвечает за один выбор: точка, день и смена. Дальше — цвет светофора, вероятность и три "
             + "причины. Режим данных всегда подписан.");

  // 11. Этика и ограничения ------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Прототип и выводы" });
  s.addText("Этика и ограничения", { placeholder: "title" });
  const ethics = [
    ["FaUserShield", "только открытые данные о воздухе и погоде, без персональных"],
    ["FaInfoCircle", "рекомендация для школы, а не медицинское решение — так и написано на странице"],
    ["FaPercent", "показываем вероятность и метрики, а не только цвет"],
    ["FaSchool", "конкретные школы «опасными» не называем"],
  ];
  const limits = [
    ["FaArchive", "погода при обучении — из архива прогнозов: метрики могут быть чуть оптимистичнее"],
    ["FaMapMarkerAlt", "одна точка: сетка CAMS 45 км не различает районы"],
    ["FaClock", "открытый архив измерений отстаёт на несколько дней"],
    ["FaRulerHorizontal", "порог 35,5 — ориентир по AQI, а не норматив для смены"],
  ];
  for (const [col, [title2, list, fill]] of [["Этика", ethics, C.green], ["Ограничения", limits, C.amberDk]].entries()) {
    const x = 0.6 + col * 6.25;
    text(s, `Колонка: ${title2}`, title2, x, 1.5, 5.8, 0.5, { size: 22, bold: true, color: fill });
    for (const [i, [ic, body]] of list.entries()) {
      const y = 2.2 + i * 1.08;
      await badge(s, `${title2} ${i + 1}`, ic, x, y, 0.66, fill);
      text(s, `${title2} ${i + 1}: текст`, body, x + 0.9, y - 0.02, 4.95, 0.75, { size: 16, valign: "middle" });
    }
  }
  s.addNotes("Мы используем только открытые данные и честно показываем вероятность и метрики. Главные "
             + "ограничения: обучение на архиве прогнозов, одна точка и задержка архива.");

  // 12. Итоги ----------------------------------------------------------------------------
  s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Прототип и выводы" });
  s.addText("Итоги и что дальше", { placeholder: "title" });
  const res = [
    [num(ev.y.model.pr_auc), `PR-AUC против ${num(bestOf(ev.y, "pr_auc"))}\nу лучшего базового`],
    [pct(ev.h.model.recall), "грязных смен\nнаходим зимой"],
    [num(tr.y.model.pr_auc), "PR-AUC на новом датчике\nбез переобучения"],
  ];
  res.forEach(([big, label], i) => {
    const x = 0.6 + i * 2.75;
    text(s, `Итог ${i + 1}`, big, x, 1.55, 2.6, 0.95, { size: 46, bold: true, color: C.amber });
    text(s, `Итог ${i + 1}: подпись`, label, x, 2.5, 2.6, 0.8, { size: 14, color: C.white });
  });
  box(s, "Дальше", 0.6, 3.65, 7.9, 2.15, C.navy2);
  text(s, "Дальше: заголовок", "Что дальше", 0.9, 3.85, 7.3, 0.45, { size: 20, bold: true, color: C.white });
  s.addText([
    "прогноз по районам: в Алматы больше 100 датчиков AirGradient",
    "проверка на настоящих прогнозах погоды (Previous Runs API)",
    "казахский язык страницы и отзыв учителя физкультуры",
  ].map((t, i, a) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < a.length - 1, paraSpaceAfter: 8 } })),
  { x: 0.9, y: 4.45, w: 7.3, h: 1.2, fontSize: 16, color: C.haze, margin: 0, isTextBox: true, valign: "top",
    objectName: "Дальше: список" });
  box(s, "Корпус светофора", 9.55, 1.55, 1.25, 3.3, C.navy2, { radius: 0.35 });
  [C.red, C.amber, C.green].forEach((c, i) => s.addShape("ellipse", {
    x: 9.75, y: 1.75 + i * 1.0, w: 0.85, h: 0.85, fill: { color: c }, line: { color: c }, objectName: `Лампа ${i + 1}` }));
  text(s, "Спасибо", "Спасибо!\nВопросы?", 9.1, 5.1, 3.6, 1.2, { size: 30, bold: true, color: C.white });
  s.addNotes("Модель обходит все простые способы, находит почти все грязные смены зимой и работает на новом "
             + "датчике. Дальше — прогноз по районам и отзыв учителей. Спасибо, готовы ответить на вопросы.");
}

// ------------------------------------------------------------------- main

async function main() {
  const metrics = JSON.parse(fs.readFileSync(path.join(ROOT, "models", "metrics.json"), "utf8"));
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.title = "Ashyq Aspan — прогноз смога для уроков на улице";
  pres.subject = "Прогноз превышения PM2.5 за учебную смену в Алматы";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  defineLayouts(pres);
  await build(pres, metrics, argValue("--team"));
  await pres.writeFile({ fileName: OUT });
  // --theme-json путь: сохранить палитру, чтобы записать её в тему файла (цвета темы в PowerPoint)
  const themeOut = argValue("--theme-json");
  if (themeOut) fs.writeFileSync(themeOut, JSON.stringify(THEME));
  console.log(`  сохранено ${path.relative(ROOT, OUT)}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
