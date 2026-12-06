// Презентация защиты в формате PowerPoint: docs/presentation.pptx.
//
// Те же 12 слайдов, что и docs/presentation.pdf (src/presentation.py), но таблицы
// и диаграмма — родные объекты PowerPoint, а у каждого слайда есть заметки докладчика.
// Цифры модели берутся из models/metrics.json.
//
// Запуск (нужен Node.js):
//   npm install pptxgenjs
//   node src/presentation_pptx.js [--team "Имя Фамилия, Имя Фамилия"]

const fs = require("fs");
const path = require("path");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..");
const DOCS = path.join(ROOT, "docs");
const OUT = path.join(DOCS, "presentation.pptx");

// Цифры о данных станции 8876 (2022–2025) — те же, что считает data_stats() в src/presentation.py.
// После перезагрузки данных их нужно обновить вместе с README.
const FACTS = { heatingRate: 0.59, janFeb: "74–83 %", pmMean: 33, camsMean: 21 };

// Палитра: глубокое небо, дымка и цвета светофора.
const COL = {
  ink: "1F2A33", sky: "0B3C5D", blue: "2F80C0", mist: "EEF3F7", grey: "6B7B8C", line: "D5DEE6",
  green: "2E7D32", greenBg: "E5F4E7", amber: "C77700", amberBg: "FFF1DC", red: "C62828", redBg: "FDE7E7",
  blueBg: "E3EEF9", white: "FFFFFF", light: "CADCEB", lamp: "F2A900",
};
const THEME = {
  name: "Ashyq Aspan", headFontFace: "Calibri", bodyFontFace: "Calibri",
  colors: { dk1: COL.ink, lt1: COL.white, dk2: COL.sky, lt2: COL.mist, accent1: COL.blue, accent2: COL.green,
            accent3: COL.lamp, accent4: COL.red, accent5: COL.grey, accent6: "7B3FA0", hlink: COL.blue,
            folHlink: "7B3FA0" },
};

const METHOD = { model: "Модель (LightGBM)", climatology: "Климатология", cams_raw: "CAMS без поправки",
                 persistence: "«Завтра как сегодня»" };
const ORDER = ["model", "climatology", "cams_raw", "persistence"];

const num = (x, d = 2) => x.toFixed(d).replace(".", ",");
const pct = (x) => `${Math.round(x * 100)} %`;
const fmtDate = (iso) => iso.split("-").reverse().join(".");

function byMethod(rows, period) {
  const out = {};
  rows.filter((r) => r.horizon === "all" && r.period === period).forEach((r) => { out[r.method] = r; });
  return out;
}

function parseTeam() {
  const i = process.argv.indexOf("--team");
  return i > 0 ? process.argv[i + 1] : null;
}

// ------------------------------------------------------------------- макеты

function defineLayouts(pres) {
  pres.defineSlideMaster({
    title: "TITLE_DARK",
    background: { color: COL.sky },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 1.9, y: 2.0, w: 10.6, h: 1.3, fontSize: 54,
                                  bold: true, color: COL.white, valign: "middle", align: "left", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "body", type: "body", x: 1.9, y: 3.35, w: 10.6, h: 0.8, fontSize: 26,
                                  color: COL.light, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
  });
  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: COL.white },
    margin: [0.5, 0.6, 0.6, 0.6],
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.45, w: 12.1, h: 0.8, fontSize: 34,
                                  bold: true, color: COL.ink, valign: "top", align: "left", margin: 0 }, text: "" } },
      { text: { text: "Ashyq Aspan", options: { x: 0.6, y: 6.95, w: 3, h: 0.3, fontSize: 10, color: COL.grey,
                                               margin: 0 } } },
    ],
    slideNumber: { x: 12.2, y: 6.95, w: 0.5, h: 0.3, fontSize: 10, color: COL.grey, align: "right" },
  });
  pres.defineSlideMaster({
    title: "CLOSING_DARK",
    background: { color: COL.sky },
    objects: [
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.45, w: 12.1, h: 0.8, fontSize: 34,
                                  bold: true, color: COL.white, valign: "top", align: "left", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 12.2, y: 6.95, w: 0.5, h: 0.3, fontSize: 10, color: COL.light, align: "right" },
  });
}

// ---------------------------------------------------------------- помощники

function card(slide, name, x, y, w, h, fill) {
  slide.addShape("roundRect", { x, y, w, h, fill: { color: fill }, line: { color: fill }, rectRadius: 0.12,
                                objectName: name });
}

// Мотив презентации — «лампа светофора»: цветной кружок у заголовка карточки.
function lamp(slide, name, x, y, color, d = 0.28) {
  slide.addShape("ellipse", { x, y, w: d, h: d, fill: { color }, line: { color }, objectName: name });
}

function heading(slide, name, text, x, y, w, color) {
  slide.addText(text, { x, y, w, h: 0.45, fontSize: 20, bold: true, color, margin: 0, isTextBox: true,
                        objectName: name, valign: "middle" });
}

function bulletList(slide, name, items, x, y, w, h, opts = {}) {
  const size = opts.fontSize || 16;
  slide.addText(items.map((t, i) => ({
    text: t, options: { bullet: { indent: 18 }, breakLine: i < items.length - 1, paraSpaceAfter: opts.space || 8 },
  })), { x, y, w, h, fontSize: size, color: opts.color || COL.ink, valign: "top", margin: 0, isTextBox: true,
         objectName: name });
}

function caption(slide, name, text, x, y, w, h = 0.5, color = COL.grey) {
  slide.addText(text, { x, y, w, h, fontSize: 12, color, margin: 0, isTextBox: true, objectName: name,
                        valign: "top" });
}

function metricsTable(slide, name, rowsData, y, h) {
  const head = ["Метод", "F1", "PR-AUC", "Brier ↓", "Полнота зимой"].map((t, j) => ({
    text: t, options: { bold: true, color: COL.grey, fontSize: 13, align: j ? "right" : "left" },
  }));
  const body = ORDER.map((m) => {
    const isModel = m === "model";
    const cell = (t, j) => ({ text: t, options: {
      bold: isModel, color: isModel && j ? COL.green : COL.ink, fontSize: 16, align: j ? "right" : "left",
      fill: { color: isModel ? COL.greenBg : COL.white } } });
    const r = rowsData.year[m];
    return [METHOD[m], num(r.f1), num(r.pr_auc), num(r.brier, 3), num(rowsData.heating[m].recall)].map(cell);
  });
  slide.addTable([head, ...body], {
    x: 0.6, y, w: 7.6, colW: [3.2, 0.95, 1.15, 1.15, 1.15], rowH: h / 5, valign: "middle",
    border: { type: "solid", pt: 0.75, color: COL.line }, margin: [0, 0.08, 0, 0.08], objectName: name,
  });
}

// ----------------------------------------------------------------- слайды

function slides(pres, M, team) {
  const ev = { year: byMethod(M.evaluation, "year"), heating: byMethod(M.evaluation, "heating") };
  const tr = { year: byMethod(M.transfer, "year"), heating: byMethod(M.transfer, "heating") };
  const info = M.info;
  const tinfo = M.transfer_info;
  const test = info.test_period;
  const evM = ev.year.model;
  const evH = ev.heating.model;

  // 1. Титул
  pres.addSection({ title: "Проблема" });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: "Проблема" });
  s.addText("Ashyq Aspan", { placeholder: "title" });
  s.addText("Можно ли завтра проводить урок физкультуры на улице?", { placeholder: "body" });
  [COL.green, COL.lamp, COL.red].forEach((c, i) => lamp(s, `Лампа ${i + 1}`, 0.95, 2.05 + i * 0.75, c, 0.55));
  s.addText("Прогноз превышения PM2.5 за учебную смену в Алматы: модель LightGBM исправляет глобальный "
            + "прогноз CAMS по местным данным", { x: 1.9, y: 4.4, w: 10, h: 0.8, fontSize: 18, color: COL.light,
            margin: 0, isTextBox: true, objectName: "Подзаголовок" });
  if (team) {
    s.addText(`Команда: ${team}`, { x: 1.9, y: 5.6, w: 10, h: 0.4, fontSize: 16, color: COL.white, margin: 0,
                                    isTextBox: true, objectName: "Команда" });
  }
  s.addText("Декабрь 2026", { x: 1.9, y: 6.1, w: 4, h: 0.4, fontSize: 14, color: COL.light, margin: 0,
                              isTextBox: true, objectName: "Дата" });
  s.addNotes("Ashyq Aspan — «чистое небо». Мы отвечаем на один вопрос: можно ли завтра проводить урок "
             + "физкультуры на улице.");

  // 2. Проблема
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема" });
  s.addText("Зимой в Алматы смог почти через день", { placeholder: "title" });
  const stats = [
    ["52", "дня с высоким загрязнением и только 19 чистых — январь–апрель 2026", COL.red, COL.redBg],
    [pct(FACTS.heatingRate), "учебных смен в отопительный сезон выше 35,5 мкг/м³ (станция OpenAQ 8876)",
     COL.amber, COL.amberBg],
    [FACTS.janFeb, "смен с превышением в январе и феврале", COL.amber, COL.amberBg],
  ];
  stats.forEach(([big, text, color, bg], i) => {
    const x = 0.6 + i * 4.1;
    card(s, `Факт ${i + 1}`, x, 1.6, 3.8, 2.9, bg);
    s.addText(big, { x: x + 0.3, y: 1.85, w: 3.3, h: 1.1, fontSize: 54, bold: true, color, margin: 0,
                     isTextBox: true, objectName: `Число ${i + 1}`, valign: "middle" });
    s.addText(text, { x: x + 0.3, y: 3.05, w: 3.2, h: 1.3, fontSize: 16, color: COL.ink, margin: 0,
                      isTextBox: true, objectName: `Подпись ${i + 1}`, valign: "top" });
  });
  s.addText("Завуч и учитель физкультуры каждый день решают: урок на улице или в зале. Им нужен ответ "
            + "на завтра для своей смены, а не график концентраций.",
            { x: 0.6, y: 4.85, w: 12.1, h: 0.9, fontSize: 18, color: COL.ink, margin: 0, isTextBox: true,
              objectName: "Вывод" });
  caption(s, "Источники", "Источники: Kazinform по данным Almaty Air Initiative, 2026; OpenAQ, станция 8876, "
          + "2022–2025; порог 35,5 мкг/м³ — начало категории AQI «вредно для чувствительных групп» (EPA, 2024).",
          0.6, 6.15, 12.1, 0.6);
  s.addNotes("По данным Almaty Air Initiative, за четыре месяца 2026 года было 52 грязных дня и только 19 чистых. "
             + "На эталонной станции почти 60 процентов учебных смен зимой выше порога. Школе нужно решение "
             + "по каждой смене.");

  // 3. Разрыв
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Проблема" });
  s.addText("Готовые прогнозы не отвечают на вопрос школы", { placeholder: "title" });
  const cols = [
    ["Городской AQI", COL.blue, COL.blueBg, ["показывает воздух сейчас, а не завтра",
                                             "одно число на город, без учебных смен"]],
    ["Прогноз CAMS", COL.blue, COL.blueBg, ["глобальная модель, сетка около 45 км",
      `занижает: ${FACTS.camsMean} против ${FACTS.pmMean} мкг/м³ на станции`,
      `находит ${pct(ev.year.cams_raw.recall)} грязных смен`]],
    ["Ashyq Aspan", COL.green, COL.greenBg, ["вероятность для смены завтра и послезавтра",
                                             "выпуск в 18:00 накануне", "светофор и три причины простыми словами"]],
  ];
  cols.forEach(([head, color, bg, items], i) => {
    const x = 0.6 + i * 4.1;
    card(s, `Колонка ${i + 1}`, x, 1.6, 3.8, 3.4, bg);
    lamp(s, `Лампа ${i + 1}`, x + 0.3, 1.95, color);
    heading(s, `Заголовок ${i + 1}`, head, x + 0.7, 1.87, 2.9, color);
    bulletList(s, `Список ${i + 1}`, items, x + 0.3, 2.6, 3.25, 2.3, { fontSize: 16, space: 12 });
  });
  s.addNotes("Городской индекс показывает воздух сейчас. Глобальный прогноз CAMS занижает загрязнение в Алматы "
             + "и находит меньше половины грязных смен. Мы даём вероятность для конкретной смены накануне.");

  // 4. Схема
  pres.addSection({ title: "Решение" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Как устроено решение", { placeholder: "title" });
  // У картинки свой заголовок и подзаголовок (верхние ~12 %) — обрезаем, их заменяет заголовок слайда
  s.addImage({ path: path.join(DOCS, "architecture.png"), x: 1.22, y: 1.35, w: 10.9, h: 6.13,
               sizing: { type: "crop", x: 0, y: 0.78, w: 10.9, h: 5.25 },
               altText: "Схема: источники данных, конвейер обучения и страница прогноза", objectName: "Схема" });
  s.addNotes("Три источника данных: измерения PM2.5, прогноз погоды и прогноз CAMS. Обучение идёт в пять шагов, "
             + "модель сохраняется в файл, и страница считает прогноз по свежим данным или по сохранённому срезу.");

  // 5. Постановка и данные
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Постановка задачи и данные", { placeholder: "title" });
  card(s, "Задача", 0.6, 1.6, 5.9, 3.7, COL.blueBg);
  lamp(s, "Лампа задачи", 0.9, 1.95, COL.blue);
  heading(s, "Заголовок задачи", "Классификация", 1.3, 1.87, 5, COL.blue);
  bulletList(s, "Список задачи", [
    "объект: точка × дата × смена (08–13 и 13–18 по Алматы)",
    "цель: средний PM2.5 за смену выше 35,5 мкг/м³",
    "выпуск в 18:00 накануне, горизонт 1 и 2 дня",
    "признаки — только то, что известно к 18:00; это проверяют тесты",
  ], 0.9, 2.6, 5.3, 2.6, { space: 12 });
  card(s, "Данные", 6.85, 1.6, 5.85, 3.7, COL.mist);
  lamp(s, "Лампа данных", 7.15, 1.95, COL.grey);
  heading(s, "Заголовок данных", "Данные (открытые, без ключей)", 7.55, 1.87, 5, COL.ink);
  bulletList(s, "Список данных", [
    "PM2.5: OpenAQ, станция 8876, почасово, 2022 — 14.11.2025",
    "погода и CAMS: архивы прогнозов Open-Meteo",
    `обучение: ${info.train_period[0].slice(0, 4)} — ${fmtDate(info.train_period[1])}`,
    `тест — отложенный год: ${fmtDate(test[0])} — ${fmtDate(test[1])}`,
    "деление только по времени, подбор расширяющимся окном",
  ], 7.15, 2.6, 5.3, 2.6, { space: 12 });
  s.addNotes("Объект прогноза — смена на конкретную дату. Порог взят из индекса AQI. Признаки считаются на 18:00 "
             + "накануне, и тесты проверяют, что данные из будущего не попадают в модель. Тест — последний год "
             + "с полным отопительным сезоном.");

  // 6. Модель
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Решение" });
  s.addText("Модель исправляет CAMS по местным данным", { placeholder: "title" });
  bulletList(s, "Как работает", [
    `LightGBM: градиентный бустинг на ${info.n_features} признаках`,
    "история PM2.5, погода на смену и ночь перед ней, прогноз CAMS, календарь и праздники",
    "калибровка вероятностей (изотоническая регрессия)",
    "красный сигнал настроен находить не меньше 80 % грязных смен",
    "SHAP: три главные причины каждого прогноза",
  ], 0.6, 1.6, 5.6, 3.6, { space: 10 });
  card(s, "Инверсия", 0.6, 5.35, 5.6, 1.1, COL.amberBg);
  lamp(s, "Лампа инверсии", 0.85, 5.75, COL.lamp);
  s.addText("Главный признак — инверсия: тёплый воздух на высоте 1,5 км запирает смог у земли",
            { x: 1.3, y: 5.45, w: 4.75, h: 0.9, fontSize: 15, color: COL.ink, margin: 0, isTextBox: true,
              objectName: "Текст инверсии", valign: "middle" });
  s.addImage({ path: path.join(DOCS, "figures", "feature_importance.png"), x: 6.6, y: 1.45, w: 6.1, h: 5.21,
               altText: "Важность признаков по SHAP", objectName: "Важность признаков" });
  s.addNotes("Модель — градиентный бустинг. Сильнее всего на прогноз влияет инверсия: когда воздух на высоте "
             + "теплее, чем у земли, смог не может подняться. Дальше идут время года, ночная температура "
             + "и сам прогноз CAMS.");

  // 7. Результаты
  pres.addSection({ title: "Результаты" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("Модель лучше всех трёх базовых вариантов", { placeholder: "title" });
  caption(s, "Период теста", `Отложенный год ${fmtDate(test[0])} — ${fmtDate(test[1])}: ${evM.n} прогнозов, `
          + `${evM.positives} смен с превышением`, 0.6, 1.4, 12, 0.4);
  metricsTable(s, "Таблица результатов", ev, 2.0, 3.1);
  const auc = ORDER.map((m) => ev.year[m].pr_auc);
  s.addChart(pres.charts.BAR, [
    { name: "Модель", labels: ["Модель", "Климатология", "CAMS", "Как сегодня"], values: [auc[0], 0, 0, 0] },
    { name: "Базовые", labels: ["Модель", "Климатология", "CAMS", "Как сегодня"], values: [0, auc[1], auc[2], auc[3]] },
  ], {
    x: 8.6, y: 1.9, w: 4.1, h: 3.4, barDir: "bar", barGrouping: "stacked", catAxisOrientation: "maxMin",
    chartColors: [COL.green, "B0BEC5"], showLegend: false, showValue: true, dataLabelPosition: "inEnd",
    dataLabelFormatCode: "0.00;;;", dataLabelColor: COL.white, dataLabelFontSize: 13,
    dataLabelFontFace: "+mn-lt", catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt",
    catAxisLabelColor: COL.ink, catAxisLabelFontSize: 13, valAxisHidden: true, valAxisMinVal: 0, valAxisMaxVal: 1,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, barGapWidthPct: 50,
    showTitle: true, title: "PR-AUC на тесте", titleFontSize: 14, titleColor: COL.ink, titleFontFace: "+mn-lt",
    objectName: "Диаграмма PR-AUC",
  });
  caption(s, "Пояснение метрик", "PR-AUC и F1 — качество при редких превышениях; Brier — насколько можно верить "
          + "вероятности. Accuracy не используем: летом почти все смены чистые, и она завышает любую модель.",
          0.6, 5.55, 12.1, 0.7);
  s.addNotes(`На отложенном годе модель обходит все три простых способа. F1 ${num(evM.f1)}, PR-AUC `
             + `${num(evM.pr_auc)}. Зимой она находит ${pct(evH.recall)} грязных смен. Вероятностям можно `
             + `верить: Brier ${num(evM.brier, 3)} против ${num(ev.year.climatology.brier, 3)} у климатологии.`);

  // 8. Ошибки
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("Цена ошибки: пропуск хуже ложной тревоги", { placeholder: "title" });
  s.addImage({ path: path.join(DOCS, "figures", "confusion_matrix.png"), x: 0.6, y: 1.6, w: 7.6, h: 3.5,
               altText: "Матрица ошибок на тесте: весь год и отопительный сезон", objectName: "Матрица ошибок" });
  card(s, "Отопительный сезон", 8.6, 1.6, 4.1, 3.6, COL.amberBg);
  lamp(s, "Лампа сезона", 8.9, 1.95, COL.lamp);
  heading(s, "Заголовок сезона", "Отопительный сезон", 9.3, 1.87, 3.3, COL.amber);
  const cm = evH.confusion;
  bulletList(s, "Ошибки зимой", [
    `модель находит ${pct(evH.recall)} грязных смен, пропущено ${cm.fn}`,
    `${cm.fp} ложных тревог — урок в зале, хотя можно было на улице`,
    "границы светофора низкие намеренно: здоровье детей важнее лишнего урока в зале",
  ], 8.9, 2.6, 3.55, 2.5, { space: 12 });
  s.addNotes("Ошибки двух видов: пропустить грязную смену или поднять ложную тревогу. Пропуск хуже, поэтому "
             + "красный сигнал срабатывает рано. Зимой пропущено всего 19 грязных смен.");

  // 9. Перенос
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Результаты" });
  s.addText("Перенос на датчик AirGradient без переобучения", { placeholder: "title" });
  caption(s, "Условия переноса", `Станция 8876 замолчала 14.11.2025. Модель проверена на датчике в 250 м от неё: `
          + `${fmtDate(tinfo.period[0])} — ${fmtDate(tinfo.period[1])}, ${tr.year.model.n} прогнозов.`,
          0.6, 1.4, 12, 0.5, COL.ink);
  metricsTable(s, "Таблица переноса", tr, 2.0, 3.1);
  const ratio = tinfo.pm_to_cams_ratio_heating;
  card(s, "Сравнение источников", 8.6, 2.0, 4.1, 3.1, COL.blueBg);
  lamp(s, "Лампа сравнения", 8.9, 2.32, COL.blue);
  heading(s, "Заголовок сравнения", "PM2.5 / CAMS зимой", 9.3, 2.25, 3.3, COL.blue);
  s.addText([
    { text: `датчик  ${num(ratio.airgradient_6175390)}`, options: { breakLine: true } },
    { text: `станция ${num(ratio.openaq_8876)}` },
  ], { x: 8.9, y: 2.95, w: 3.5, h: 1.0, fontSize: 22, bold: true, color: COL.ink, margin: 0, isTextBox: true,
       objectName: "Отношения", valign: "top" });
  caption(s, "Вывод сравнения", "заметного завышения у недорогого датчика нет", 8.9, 4.2, 3.5, 0.7);
  caption(s, "Вывод переноса", `Модель остаётся лучшей; полнота зимой снизилась до `
          + `${num(tr.heating.model.recall)} — ровно на целевом уровне.`, 0.6, 5.55, 12.1, 0.5);
  s.addNotes("Эталонная станция перестала передавать данные. Мы проверили модель на датчике рядом без "
             + "переобучения, и она осталась лучшей. Сравнение с CAMS показывает, что датчик не завышает.");

  // 10. Прототип
  pres.addSection({ title: "Прототип и выводы" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Прототип и выводы" });
  s.addText("Прототип: ответ за один выбор", { placeholder: "title" });
  s.addImage({ path: path.join(DOCS, "app_screenshot.jpg"), x: 0.6, y: 1.5, w: 6.53, h: 4.9,
               altText: "Страница Ashyq Aspan: жёлтый светофор, вероятность 45 % и три причины",
               objectName: "Снимок страницы" });
  bulletList(s, "Что на странице", [
    "точка, день и смена",
    "цвет светофора, вероятность и рекомендация",
    "три причины простыми словами",
    "PM2.5 за 72 часа и прогноз CAMS",
    "«О модели»: метрики и ограничения",
    "режимы «Онлайн» и «Сохранённый срез» — всегда подписаны",
    "открывается без ключей, прогноз — за несколько секунд",
  ], 7.6, 1.6, 5.1, 4.8, { space: 10 });
  s.addNotes("Страница отвечает за один выбор: точка, день и смена. Цвет светофора, вероятность и три причины "
             + "простыми словами. Режим данных всегда подписан.");

  // 11. Этика
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Прототип и выводы" });
  s.addText("Этика и ограничения", { placeholder: "title" });
  card(s, "Этика", 0.6, 1.6, 5.9, 3.6, COL.greenBg);
  lamp(s, "Лампа этики", 0.9, 1.95, COL.green);
  heading(s, "Заголовок этики", "Этика", 1.3, 1.87, 5, COL.green);
  bulletList(s, "Список этики", [
    "только открытые данные о воздухе и погоде, без персональных",
    "рекомендация для школы, а не медицинское решение — это написано на странице",
    "показываем вероятность и метрики, а не только цвет",
    "конкретные школы «опасными» не называем",
  ], 0.9, 2.6, 5.3, 2.5, { space: 12 });
  card(s, "Ограничения", 6.85, 1.6, 5.85, 3.6, COL.amberBg);
  lamp(s, "Лампа ограничений", 7.15, 1.95, COL.lamp);
  heading(s, "Заголовок ограничений", "Ограничения", 7.55, 1.87, 5, COL.amber);
  bulletList(s, "Список ограничений", [
    "погода и CAMS при обучении — из архива прогнозов: метрики могут быть чуть оптимистичнее реальности",
    "одна точка: сетка CAMS 45 км не различает районы",
    "открытый архив измерений отстаёт на несколько дней",
    "порог 35,5 — ориентир по AQI, а не норматив для смены",
  ], 7.15, 2.6, 5.3, 2.5, { space: 12 });
  s.addNotes("Мы используем только открытые данные и честно показываем вероятность и метрики. Главные "
             + "ограничения: обучение на архиве прогнозов, одна точка и задержка архива.");

  // 12. Итоги
  s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: "Прототип и выводы" });
  s.addText("Итоги и что дальше", { placeholder: "title" });
  const bestF1 = Math.max(...ORDER.slice(1).map((m) => ev.year[m].f1));
  const bestAuc = Math.max(...ORDER.slice(1).map((m) => ev.year[m].pr_auc));
  [["Сделано", COL.green, [
     `F1 ${num(evM.f1)} и PR-AUC ${num(evM.pr_auc)} против ${num(bestF1)} и ${num(bestAuc)} у лучшего `
     + "базового варианта",
     `зимой находим ${pct(evH.recall)} грязных смен`,
     "модель переносится на новый датчик без переобучения",
     "страница со светофором и объяснением работает без ключей"]],
   ["Дальше", COL.blue, [
     "прогноз по районам: в Алматы больше 100 датчиков AirGradient",
     "проверка на настоящих прогнозах погоды (Previous Runs API)",
     "казахский язык страницы",
     "отзыв учителя физкультуры своей школы"]],
  ].forEach(([head, color, items], i) => {
    const x = 0.6 + i * 6.25;
    card(s, `Итог ${i + 1}`, x, 1.6, 5.85, 3.85, COL.white);
    lamp(s, `Лампа итога ${i + 1}`, x + 0.3, 1.95, color);
    heading(s, `Заголовок итога ${i + 1}`, head, x + 0.7, 1.87, 4.8, color);
    bulletList(s, `Список итога ${i + 1}`, items, x + 0.3, 2.6, 5.25, 2.7, { space: 12 });
  });
  s.addText("Спасибо! Вопросы?", { x: 0.6, y: 5.9, w: 12.1, h: 0.6, fontSize: 26, bold: true, color: COL.white,
                                   align: "center", margin: 0, isTextBox: true, objectName: "Спасибо" });
  s.addNotes("Модель обходит все простые способы и находит почти все грязные смены зимой. Дальше — прогноз "
             + "по районам и отзыв учителей. Спасибо, готовы ответить на вопросы.");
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
  slides(pres, metrics, parseTeam());
  await pres.writeFile({ fileName: OUT });
  // --theme-json путь: сохранить палитру, чтобы записать её в тему файла (цвета темы в PowerPoint)
  const t = process.argv.indexOf("--theme-json");
  if (t > 0) fs.writeFileSync(process.argv[t + 1], JSON.stringify(THEME));
  console.log(`  сохранено ${path.relative(ROOT, OUT)}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
