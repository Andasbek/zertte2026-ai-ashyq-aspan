// Презентация защиты на казахском (основная) и русском языках.
//
//   kk → docs/presentation.pptx     (и docs/presentation.pdf — выгрузка из него)
//   ru → docs/presentation_ru.pptx  (и docs/presentation_ru.pdf)
//
// 12 слайдов: таблицы и графики — родные объекты PowerPoint, у каждого слайда есть
// заметки докладчика. Метрики модели берутся из models/metrics.json.
//
// Запуск (нужен Node.js):
//   npm install pptxgenjs react react-dom react-icons sharp
//   node src/presentation_pptx.js [--lang kk|ru] [--team "Имя Фамилия, Имя Фамилия"]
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
const ORDER = ["model", "climatology", "cams_raw", "persistence"];
const NB = " "; // неразрывный пробел: число не отрывается от единицы

// ------------------------------------------------------------------- тексты
// Каждая функция получает V — уже отформатированные числа — и возвращает все тексты слайдов.

const TEXTS = {
  kk: (V) => ({
    deckTitle: "Ashyq Aspan — сабақтарды далада өткізуге арналған смог болжамы",
    deckSubject: "Алматыдағы оқу ауысымына PM2.5 шекті мәннен асу болжамы",
    sections: ["Мәселе", "Шешім", "Нәтижелер", "Прототип және қорытынды"],
    date: "2026 жылғы желтоқсан",
    method: { model: "Модель", climatology: "Климатология", cams_raw: "CAMS", persistence: "Бүгінгідей" },
    features: {
      w_inversion_850: "Ауысымдағы инверсия", day_of_year_cos: "Жыл мезгілі", day_of_year_sin: "Жыл мезгілі (2)",
      night_temperature_2m: "Түнгі температура", heating_period: "Жылу беру маусымы",
      shift_cams_pm2_5: "Ауысымға CAMS болжамы", night_wind_speed_10m: "Түнгі жел", pm_mean_7d: "Апталық PM2.5",
      w_wind_u: "Батыс–шығыс желі", w_wind_v: "Оңтүстік–солтүстік желі", night_inversion_850: "Түнгі инверсия",
      is_second_shift: "Екінші ауысым", w_wind_speed_850hPa: "1,5 км биіктіктегі жел",
      w_precipitation_sum: "Жауын-шашын", w_relative_humidity_2m: "Ылғалдылық", pm_mean_6h: "6 сағаттық PM2.5",
    },
    s1: { body: "Ертең дене шынықтыру сабағын далада өткізуге бола ма?",
          sub: "Алматыдағы оқу ауысымына PM2.5 шекті мәннен асу болжамы. LightGBM моделі ғаламдық CAMS "
               + "болжамын жергілікті деректер бойынша түзетеді.",
          notes: "Ashyq Aspan — «ашық аспан». Біз бір сұраққа жауап береміз: ертең дене шынықтыру сабағын "
                 + "далада өткізуге бола ма?" },
    s2: { title: "Қыста Алматыда смог күн ара болады",
          cap52: "күн ластану жоғары болды, ал таза күн небәрі 19 — 2026 жылғы қаңтар–сәуір",
          capPct: `қараша–наурыздағы оқу ауысымдары 35,5${NB}мкг/м³ шегінен асады`,
          months: ["қаң", "ақп", "нау", "сәу", "мам", "мау", "шіл", "там", "қыр", "қаз", "қар", "жел"],
          series: ["Жылу беру маусымы", "Басқа айлар"],
          chart: `35,5${NB}мкг/м³ шегінен асқан оқу ауысымдарының үлесі, ай бойынша`,
          source: "Дереккөздер: Almaty Air Initiative деректері бойынша Kazinform, 2026; OpenAQ, 8876 станциясы, "
                  + "2022–2025. Шекті мән — AQI индексіндегі «сезімтал топтар үшін зиянды» санатының басы (EPA, 2024).",
          notes: "2026 жылдың төрт айында 52 ластанған күн болды, ал таза күн небәрі 19. Графиктен көрініп тұр: "
                 + "мәселе маусымдық — қаңтар мен ақпанда төрт ауысымның үшеуі ластанған, ал жазда мұндай ауысым "
                 + "жоқтың қасы. Мектепке әр ауысым бойынша жауап керек." },
    s3: { title: "Дайын болжамдар мектепке жауап бермейді",
          cols: [
            ["Қалалық AQI", "Қазіргі ауаны ғана көрсетеді — бүкіл қалаға бір сан, оқу ауысымдары да, ертеңгі күн де жоқ."],
            ["CAMS болжамы", `Торы 45${NB}км ғаламдық модель. Смогты төмендетіп көрсетеді: станцияда `
                             + `${FACTS.pmMean}${NB}мкг/м³ болса, CAMS ${FACTS.camsMean} береді және ластанған `
                             + `ауысымдардың тек ${V.camsRecall} табады.`],

            ["Ashyq Aspan", "Нақты ауысымға ертеңге және арғы күнге ықтималдық. Болжам алдыңғы күні 18:00-де "
                            + "шығады: бағдаршам және үш себеп."],
          ],
          notes: "Қалалық индекс тек қазіргі ауаны көрсетеді. CAMS ғаламдық болжамы Алматыдағы ластануды төмендетіп "
                 + "көрсетеді және ластанған ауысымдардың жартысынан азын табады. Біз нақты ауысымға алдыңғы күні "
                 + "ықтималдық береміз." },
    s4: { title: "Шешім қалай құрылған", alt: "Схема: деректер көздері, оқыту конвейері және болжам беті",
          notes: "Үш дереккөз: PM2.5 өлшемдері, ауа райы болжамы және CAMS болжамы. Оқыту бес қадамнан тұрады, "
                 + "модель файлға сақталады, ал бет болжамды жаңа деректер немесе сақталған кесінді бойынша есептейді." },
    s5: { title: "Болжам алдыңғы күні 18:00-де шығады",
          lead: `Жіктеу: ауысымдағы орташа PM2.5 35,5${NB}мкг/м³ шегінен аса ма. Модель тек 18:00-ге дейін `
                + "белгілі деректерді көреді — мұны тесттер тексереді.",
          steps: [["18:00-ге дейінгі тарих", "соңғы 7 күндегі PM2.5,\nбүгінгі сол ауысым"],
                  ["18:00 — болжам", "2 күнге ауа райы\nжәне CAMS болжамы"],
                  ["Ертең", "08–13 және 13–18\nауысымдары, 1 күн"],
                  ["Арғы күні", "сол ауысымдар,\n2 күн"]],
          dataHead: "Деректер — ашық, кілтсіз",
          data: `PM2.5 — OpenAQ, 8876 станциясы, 2022 жылдан бастап сағат сайын · ауа райы мен CAMS — Open-Meteo `
                + `болжам мұрағаттары · оқыту ${V.trainFrom} — ${V.trainTo} · тест — кейінге қалдырылған жыл `
                + `${V.testFrom} — ${V.testTo}, тек уақыт бойынша бөлу`,
          notes: "Болжам алдыңғы күні 18:00-де шығады — осы уақытта өлшемдер тарихы мен жаңа ауа райы болжамы "
                 + "белгілі. Тест — толық жылу беру маусымы бар соңғы жыл, модель оны көрген жоқ." },
    s6: { title: "Модель CAMS қатесін түзетеді",
          groups: [["PM2.5 тарихы", "соңғы сағат, тәулік, апта"],
                   ["Ауысымдағы және түнгі ауа райы", "жел, инверсия, ылғалдылық, жауын-шашын"],
                   ["CAMS болжамы", "ауысымға PM2.5 және оның ауытқуы"],
                   ["Күнтізбе", "жыл мезгілі, демалыс, мерекелер"]],
          trained: `${V.nFeatures} белгідегі LightGBM, ықтималдықты калибрлеу, SHAP — әр болжамның үш себебі`,
          chart: "Болжамға не көбірек әсер етеді (SHAP)",
          notes: "Модель белгілердің төрт тобын қарайды. Ең қатты әсер ететіні — инверсия: биіктегі ауа жердегіден "
                 + "жылы болса, смог көтеріле алмайды. Одан кейін жыл мезгілі, түнгі температура және CAMS." },
    s7: { title: "Модель үш базалық тәсілдің бәрінен жақсы",
          stats: [[V.auc, "PR-AUC", `ең жақсы базалық тәсіл — ${V.bestAuc}`],
                  [V.f1, "F1", `ең жақсы базалық тәсіл — ${V.bestF1}`],
                  [V.recallH, "қыста ластанған ауысымдарды табамыз", `мақсат — кемінде 80${NB}%`]],
          foot: `Кейінге қалдырылған жыл ${V.testFrom} — ${V.testTo}: ${V.n} болжам, шекті мәннен асқан `
                + `${V.positives} ауысым. Модельдің Brier көрсеткіші ${V.brier}, климатологияда ${V.brierClim} — `
                + "ықтималдыққа сенуге болады.",
          notes: "Кейінге қалдырылған жылда модель үш қарапайым тәсілдің бәрінен PR-AUC бойынша да, F1 бойынша да "
                 + `озады. Қыста ол ластанған ауысымдардың ${V.recallHWord} табады. Accuracy метрикасын `
                 + "қолданбаймыз: жазда ауысымдардың барлығы дерлік таза." },
    s8: { title: "Қате бағасы: өткізіп алу жалған дабылдан жаман",
          head: "Тесттегі жылу беру маусымы",
          axes: ["болжам: таза", "болжам: смог", "факт:\nтаза", "факт:\nсмог"],
          cells: ["дұрыс: таза", "жалған дабыл", "өткізіп алу", "дұрыс: смог"],
          cap: `қыста ластанған ауысымдарды модель табады — небәрі ${V.fn} өткізілді`,
          text: `Бағасы — ${V.fp} жалған дабыл: сабақ залда өтеді, бірақ далада өткізуге болар еді. Бұл саналы `
                + "таңдау: балалардың денсаулығы залдағы артық сабақтан маңыздырақ, сондықтан қызыл белгі ерте жанады.",
          notes: "Қате екі түрлі болады. Ластанған ауысымды өткізіп алу жалған дабылдан жаман, сондықтан қызыл белгі "
                 + `ластанған ауысымдардың кемінде 80 пайызын табуға бапталған. Қыста небәрі ${V.fn} ауысым өткізілді.` },
    s9: { title: "Жаңа датчикте де модель ең жақсы",
          lead: `8876 станциясы 14.11.2025-тен бастап деректер бермейді. Модель қайта оқытусыз одан 250${NB}м `
                + `жердегі AirGradient датчигінде тексерілді: ${V.trFrom} — ${V.trTo}, ${V.trN} болжам.`,
          head: ["", "8876 станциясы", "AirGradient датчигі"],
          rows: ["Модель PR-AUC", "Модель F1", "Ең жақсы базалық тәсіл, F1", "Қыстағы толықтық"],
          boxHead: "Датчик асырып көрсетпейді",
          ratio: `${V.ratioSensor} және ${V.ratioStation}`,
          ratioCap: "қыстағы PM2.5 CAMS болжамынан неше есе жоғары: датчикте және станцияда",
          foot: `Датчиктегі қыстағы толықтық — ${V.trRecallH}: дәл мақсатты деңгей, қор қалмады.`,
          notes: "Эталондық станция деректер беруді тоқтатты. Біз модельді жақын тұрған датчикте қайта оқытусыз "
                 + "тексердік — ол қарапайым тәсілдерден жақсы болып қалды. CAMS-пен салыстыру датчиктің асырып "
                 + "көрсетпейтінін көрсетеді." },
    s10: { title: "Бір таңдау — бір жауап",
           alt: "Ashyq Aspan веб-беті: бағдаршам, ықтималдық шкаласы және қазіргі PM2.5",
           items: [["Таңдау", "нүкте, күн және ауысым — басқа ештеңе"],
                   ["Жауап", "бағдаршам, ықтималдық және ұсыныс — шамамен 1,5 секундта"],
                   ["Себептер", "қарапайым тілмен үш фактор және 72 сағаттық PM2.5 графигі"],
                   ["Тексеру", `соңғы ${V.rc.days} күн: ${V.rc.dirty} ластанған ауысымның ішінен `
                               + `${V.rc.warnedAll} алдын ала ескертілді`]],
           notes: "Жаңа веб-бет бір таңдаумен жауап береді: нүкте, күн және ауысым. Аспан болжамға қарай "
                  + "өзгереді: таза, тұман немесе смог. Бет бағдаршамды, ықтималдықты және үш себепті көрсетеді. "
                  + "Онлайн режимде деректер жиналып, болжам шамамен бір жарым секундта есептеледі. "
                  + `«Соңғы ${V.rc.days} күн» блогы модельдің жаңа деректерде қалай болжағанын көрсетеді: `
                  + `${V.rc.dirty} ластанған ауысымның ішінен ${V.rc.warnedAll} алдын ала ескертілді, `
                  + `${V.rc.missed} өткізіп алынды, ал ${V.rc.clean} таза ауысымның ішінен ${V.rc.falseAlarm} `
                  + "жалған дабыл болды. Деректер режимі әрдайым жазылады, ал онлайн дереккөз жауап бермесе, бет "
                  + "сақталған кесіндіге ауысып, бұл туралы ескертеді." },
    s11: { title: "Этика және шектеулер",
           ethicsHead: "Этика",
           ethics: ["тек ауа мен ауа райы туралы ашық деректер, жеке деректерсіз",
                    "мектепке арналған ұсыныс, медициналық шешім емес — бұл бетте жазылған",
                    "тек түсті емес, ықтималдық пен метрикаларды көрсетеміз",
                    "нақты мектептерді «қауіпті» деп атамаймыз"],
           limitsHead: "Шектеулер",
           limits: [`оқытуда ауа райы мұрағаттан алынды; нақты болжамдарда PR-AUC ${V.chkReal}, 850 гПа-сыз — ${V.chkB}`,
                    `бір нүкте: CAMS-тың 45${NB}км торы аудандарды ажыратпайды`,
                    "өлшемдердің ашық мұрағаты бірнеше күнге кешігеді",
                    "35,5 шекті мәні — AQI бойынша бағдар, ауысымға арналған норматив емес"],
           notes: "Біз тек ашық деректерді қолданамыз және ықтималдық пен метрикаларды адал көрсетеміз. Негізгі "
                  + "шектеулер: болжам мұрағатында оқыту, бір нүкте және мұрағаттың кешігуі." },
    s12: { title: "Қорытынды және келесі қадамдар",
           res: [[V.auc, `PR-AUC, ең жақсы базалық\nтәсілде ${V.bestAuc}`],
                 [V.recallH, "қыста ластанған\nауысымдарды табамыз"],
                 [V.trAuc, "жаңа датчиктегі PR-AUC,\nқайта оқытусыз"]],
           nextHead: "Келесі қадамдар",
           next: ["аудандар бойынша болжам: Алматыда 100-ден астам датчик бар",
                  "«болжам мен факт» журналы: модель қаншалық дәл болғанын көрсету",
                  "бетті тұрақты сайтқа шығару және дене шынықтыру мұғалімінің пікірі"],
           thanks: "Рахмет!\nСұрақтар?",
           notes: "Модель барлық қарапайым тәсілдерден озады, қыста ластанған ауысымдардың барлығын дерлік табады "
                  + "және жаңа датчикте жұмыс істейді. Келесі қадам — аудандар бойынша болжам және мұғалімдердің "
                  + "пікірі. Рахмет, сұрақтарыңызға жауап беруге дайынбыз." },
  }),

  ru: (V) => ({
    deckTitle: "Ashyq Aspan — прогноз смога для уроков на улице",
    deckSubject: "Прогноз превышения PM2.5 за учебную смену в Алматы",
    sections: ["Проблема", "Решение", "Результаты", "Прототип и выводы"],
    date: "Декабрь 2026",
    method: { model: "Модель", climatology: "Климатология", cams_raw: "CAMS", persistence: "Как сегодня" },
    features: {
      w_inversion_850: "Инверсия в смену", day_of_year_cos: "Время года", day_of_year_sin: "Время года (2)",
      night_temperature_2m: "Температура ночью", heating_period: "Отопительный период",
      shift_cams_pm2_5: "Прогноз CAMS на смену", night_wind_speed_10m: "Ветер ночью", pm_mean_7d: "PM2.5 за неделю",
      w_wind_u: "Ветер запад–восток", w_wind_v: "Ветер юг–север", night_inversion_850: "Инверсия ночью",
      is_second_shift: "Вторая смена", w_wind_speed_850hPa: "Ветер на 1,5 км", w_precipitation_sum: "Осадки",
      w_relative_humidity_2m: "Влажность", pm_mean_6h: "PM2.5 за 6 часов",
    },
    s1: { body: "Можно ли завтра проводить урок физкультуры на улице?",
          sub: "Прогноз превышения PM2.5 за учебную смену в Алматы. Модель LightGBM исправляет глобальный "
               + "прогноз CAMS по местным данным.",
          notes: "Ashyq Aspan — «чистое небо». Мы отвечаем на один вопрос: можно ли завтра проводить урок "
                 + "физкультуры на улице." },
    s2: { title: "Зимой в Алматы смог почти через день",
          cap52: "дня с высоким загрязнением и только 19 чистых — январь–апрель 2026",
          capPct: `учебных смен с ноября по март выше порога 35,5${NB}мкг/м³`,
          months: ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"],
          series: ["Отопительный сезон", "Остальные месяцы"],
          chart: `Доля учебных смен выше 35,5${NB}мкг/м³ по месяцам`,
          source: "Kazinform по данным Almaty Air Initiative, 2026; OpenAQ, станция 8876, 2022–2025. "
                  + "Порог — начало категории AQI «вредно для чувствительных групп» (EPA, 2024).",
          notes: "За четыре месяца 2026 года было 52 грязных дня и только 19 чистых. На графике видно, что беда "
                 + "сезонная: в январе и феврале грязные три смены из четырёх, летом — почти никогда. Школе нужен "
                 + "ответ по каждой смене." },
    s3: { title: "Готовые прогнозы не отвечают на вопрос школы",
          cols: [
            ["Городской AQI", "Показывает воздух сейчас — одно число на город, без учебных смен и без завтра."],
            ["Прогноз CAMS", `Глобальная модель с сеткой 45${NB}км. Занижает смог: ${FACTS.camsMean} против `
                             + `${FACTS.pmMean}${NB}мкг/м³ на станции и находит лишь ${V.camsRecall} грязных смен.`],
            ["Ashyq Aspan", "Вероятность для конкретной смены завтра и послезавтра. Выпуск в 18:00 накануне, "
                            + "светофор и три причины."],
          ],
          notes: "Городской индекс говорит только о текущем воздухе. Глобальный прогноз CAMS занижает загрязнение "
                 + "в Алматы и находит меньше половины грязных смен. Мы даём вероятность для конкретной смены накануне." },
    s4: { title: "Как устроено решение", alt: "Схема: источники данных, конвейер обучения и страница прогноза",
          notes: "Три источника: измерения PM2.5, прогноз погоды и прогноз CAMS. Обучение идёт в пять шагов, модель "
                 + "сохраняется в файл, а страница считает прогноз по свежим данным или по сохранённому срезу." },
    s5: { title: "Прогноз выпускается в 18:00 накануне",
          lead: `Классификация: превысит ли средний PM2.5 за смену порог 35,5${NB}мкг/м³. Модель видит только то, `
                + "что известно к 18:00 — это проверяют тесты.",
          steps: [["История до 18:00", "PM2.5 за 7 дней,\nта же смена сегодня"],
                  ["18:00 — выпуск", "прогноз погоды\nи CAMS на 2 дня"],
                  ["Завтра", "смены 08–13 и 13–18\nгоризонт 1 день"],
                  ["Послезавтра", "те же смены\nгоризонт 2 дня"]],
          dataHead: "Данные — открытые, без ключей",
          data: `PM2.5 — OpenAQ, станция 8876, почасово с 2022 года · погода и CAMS — архивы прогнозов Open-Meteo · `
                + `обучение ${V.trainFrom} — ${V.trainTo} · тест — отложенный год ${V.testFrom} — ${V.testTo}, `
                + "деление только по времени",
          notes: "Прогноз выпускается в 18:00 накануне — к этому времени известна история измерений и свежий прогноз "
                 + "погоды. Тест — последний год с полным отопительным сезоном, модель его не видела." },
    s6: { title: "Модель исправляет CAMS по местным данным",
          groups: [["История PM2.5", "последний час, сутки, неделя"],
                   ["Погода на смену и ночь", "ветер, инверсия, влажность, осадки"],
                   ["Прогноз CAMS", "PM2.5 на смену и его отклонение"],
                   ["Календарь", "время года, выходные, праздники"]],
          trained: `LightGBM на ${V.nFeatures} признаках, калибровка вероятностей, SHAP — три причины каждого прогноза`,
          chart: "Что сильнее всего влияет на прогноз (SHAP)",
          notes: "Модель смотрит на четыре группы признаков. Сильнее всего влияет инверсия: когда воздух на высоте "
                 + "теплее, чем у земли, смог не может подняться. Дальше — время года, ночная температура и CAMS." },
    s7: { title: "Модель лучше всех трёх базовых вариантов",
          stats: [[V.auc, "PR-AUC", `лучший базовый вариант — ${V.bestAuc}`],
                  [V.f1, "F1", `лучший базовый вариант — ${V.bestF1}`],
                  [V.recallH, "грязных смен находим зимой", `цель — не меньше 80${NB}%`]],
          foot: `Отложенный год ${V.testFrom} — ${V.testTo}: ${V.n} прогнозов, ${V.positives} смен с превышением. `
                + `Brier модели ${V.brier} против ${V.brierClim} у климатологии — вероятностям можно верить.`,
          notes: "На отложенном годе модель обходит все три простых способа и по PR-AUC, и по F1. Зимой она находит "
                 + `${V.recallHWord} грязных смен. Accuracy мы не используем: летом почти все смены чистые.` },
    s8: { title: "Цена ошибки: пропуск хуже ложной тревоги",
          head: "Отопительный сезон на тесте",
          axes: ["прогноз: чисто", "прогноз: смог", "факт:\nчисто", "факт:\nсмог"],
          cells: ["верно: чисто", "ложная тревога", "пропуск", "верно: смог"],
          cap: `грязных смен модель находит зимой — пропущено ${V.fn}`,
          text: `Цена — ${V.fp} ложных тревог: урок в зале, хотя можно было на улице. Это осознанный выбор: здоровье `
                + "детей важнее лишнего урока в зале, поэтому красный сигнал загорается рано.",
          notes: "Ошибки бывают двух видов. Пропустить грязную смену хуже, чем объявить ложную тревогу, поэтому "
                 + `красный сигнал настроен находить не меньше 80 процентов грязных смен. Зимой пропущено всего ${V.fn}.` },
    s9: { title: "На новом датчике модель тоже лучшая",
          lead: `Станция 8876 замолчала 14.11.2025. Модель без переобучения проверена на датчике AirGradient `
                + `в 250${NB}м от неё: ${V.trFrom} — ${V.trTo}, ${V.trN} прогнозов.`,
          head: ["", "Станция 8876", "Датчик AirGradient"],
          rows: ["PR-AUC модели", "F1 модели", "Лучший базовый вариант, F1", "Полнота зимой"],
          boxHead: "Датчик не завышает",
          ratio: `${V.ratioSensor} против ${V.ratioStation}`,
          ratioCap: "во столько раз зимний PM2.5 выше прогноза CAMS у датчика и у станции",
          foot: `Полнота зимой на датчике — ${V.trRecallH}: ровно целевой уровень, запаса больше нет.`,
          notes: "Эталонная станция перестала передавать данные. Мы проверили модель на датчике рядом без "
                 + "переобучения — она осталась лучше простых способов. Сравнение с CAMS показывает, что датчик "
                 + "не завышает." },
    s10: { title: "Ответ за один выбор",
           alt: "Веб-страница Ashyq Aspan: светофор, шкала вероятности и текущий PM2.5",
           items: [["Выбор", "точка, день и смена — больше ничего"],
                   ["Ответ", "цвет светофора, вероятность и рекомендация — примерно за 1,5 секунды"],
                   ["Причины", "три фактора простыми словами и график PM2.5 за 72 часа"],
                   ["Проверка", `последние ${V.rc.days} дней: ${V.rc.warnedAll} из ${V.rc.dirty} грязных смен `
                                + "предупреждены заранее"]],
           notes: "Новая веб-страница отвечает за один выбор: точка, день и смена. Небо меняется под прогноз: чистое, "
                  + "дымка или смог. Дальше — светофор, вероятность и три причины. В онлайн-режиме данные собираются "
                  + "и прогноз считается примерно за полторы секунды. "
                  + `Блок «последние ${V.rc.days} дней» показывает, как модель угадывала на свежих данных: `
                  + `${V.rc.warnedAll} из ${V.rc.dirty} грязных смен предупреждены заранее, ${V.rc.missed} пропущена, `
                  + `ложных тревог ${V.rc.falseAlarm} из ${V.rc.clean} чистых смен. Режим данных всегда подписан, `
                  + "а если онлайн-источник не ответил, страница переходит на сохранённый срез и предупреждает об этом." },
    s11: { title: "Этика и ограничения",
           ethicsHead: "Этика",
           ethics: ["только открытые данные о воздухе и погоде, без персональных",
                    "рекомендация для школы, а не медицинское решение — так и написано на странице",
                    "показываем вероятность и метрики, а не только цвет",
                    "конкретные школы «опасными» не называем"],
           limitsHead: "Ограничения",
           limits: [`погода при обучении — из архива; на настоящих прогнозах PR-AUC ${V.chkReal}, без 850 гПа — ${V.chkB}`,
                    `одна точка: сетка CAMS 45${NB}км не различает районы`,
                    "открытый архив измерений отстаёт на несколько дней",
                    "порог 35,5 — ориентир по AQI, а не норматив для смены"],
           notes: "Мы используем только открытые данные и честно показываем вероятность и метрики. Главные "
                  + "ограничения: обучение на архиве прогнозов, одна точка и задержка архива." },
    s12: { title: "Итоги и что дальше",
           res: [[V.auc, `PR-AUC против ${V.bestAuc}\nу лучшего базового`],
                 [V.recallH, "грязных смен\nнаходим зимой"],
                 [V.trAuc, "PR-AUC на новом датчике\nбез переобучения"]],
           nextHead: "Что дальше",
           next: ["прогноз по районам: в Алматы больше 100 датчиков AirGradient",
                  "журнал «прогноз против факта»: как часто светофор угадывал",
                  "постоянный сайт для школ и отзыв учителя физкультуры"],
           thanks: "Спасибо!\nВопросы?",
           notes: "Модель обходит все простые способы, находит почти все грязные смены зимой и работает на новом "
                  + "датчике. Дальше — прогноз по районам и отзыв учителей. Спасибо, готовы ответить на вопросы." },
  }),
};

// ------------------------------------------------------------------ данные

const num = (x, d = 2) => x.toFixed(d).replace(".", ",");
const pct = (x) => `${Math.round(x * 100)}${NB}%`;
const fmtDate = (iso) => iso.split("-").reverse().join(".");
const argValue = (flag) => { const i = process.argv.indexOf(flag); return i > 0 ? process.argv[i + 1] : null; };

function byMethod(rows, period) {
  const out = {};
  rows.filter((r) => r.horizon === "all" && r.period === period).forEach((r) => { out[r.method] = r; });
  return out;
}

function values(M, lang) {
  const ev = { y: byMethod(M.evaluation, "year"), h: byMethod(M.evaluation, "heating") };
  const tr = { y: byMethod(M.transfer, "year"), h: byMethod(M.transfer, "heating") };
  const best = (rows, key) => Math.max(...ORDER.slice(1).map((m) => rows[m][key]));
  const info = M.info;
  const tinfo = M.transfer_info;
  const ratio = tinfo.pm_to_cams_ratio_heating;
  const check = byMethod(M.forecast_check, "year");
  const recallPct = Math.round(ev.h.model.recall * 100);
  return {
    ev, tr, importance: Object.entries(info.feature_importance).slice(0, 8),
    auc: num(ev.y.model.pr_auc), f1: num(ev.y.model.f1), bestAuc: num(best(ev.y, "pr_auc")),
    bestF1: num(best(ev.y, "f1")), recallH: pct(ev.h.model.recall),
    recallHWord: lang === "kk" ? `${recallPct} пайызын` : `${recallPct} процентов`,
    brier: num(ev.y.model.brier, 3), brierClim: num(ev.y.climatology.brier, 3),
    n: ev.y.model.n, positives: ev.y.model.positives, camsRecall: pct(ev.y.cams_raw.recall),
    fn: ev.h.model.confusion.fn, fp: ev.h.model.confusion.fp, confusion: ev.h.model.confusion,
    nFeatures: info.n_features, trainFrom: info.train_period[0].slice(0, 4), trainTo: fmtDate(info.train_period[1]),
    testFrom: fmtDate(info.test_period[0]), testTo: fmtDate(info.test_period[1]),
    trFrom: fmtDate(tinfo.period[0]), trTo: fmtDate(tinfo.period[1]), trN: tr.y.model.n,
    trAuc: num(tr.y.model.pr_auc), trRecallH: num(tr.h.model.recall),
    ratioSensor: num(ratio.airgradient_6175390), ratioStation: num(ratio.openaq_8876),
    chkReal: num(check.model_real.pr_auc), chkB: num(check.model_b_real.pr_auc),
    rc: recentSummary(),
    table: [
      [num(ev.y.model.pr_auc), num(tr.y.model.pr_auc)],
      [num(ev.y.model.f1), num(tr.y.model.f1)],
      [num(best(ev.y, "f1")), num(best(tr.y, "f1"))],
      [num(ev.h.model.recall), num(tr.h.model.recall)],
    ],
  };
}

// Блок «Как модель угадывала последние 30 дней» — из recent.csv в срезе датчика (src/recent.py)
function recentSummary() {
  const file = path.join(ROOT, "data", "snapshot", "airgradient_6175390", "recent.csv");
  const [header, ...rows] = fs.readFileSync(file, "utf8").trim().split(/\r?\n/);
  const col = header.split(",").indexOf("outcome");
  const n = (k) => rows.filter((r) => r.split(",")[col] === k).length;
  const days = new Set(rows.map((r) => r.split(",")[0])).size;
  const caught = n("caught"), warned = n("warned"), missed = n("missed");
  return { days, dirty: caught + warned + missed, warnedAll: caught + warned, missed,
           falseAlarm: n("false_alarm"), clean: n("false_alarm") + n("clean_ok") };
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
                         lineSpacingMultiple: o.lineSpacing || 1.05 });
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

async function build(pres, V, T, lang, team) {
  const [secProblem, secSolution, secResults, secProto] = T.sections;

  // 1. Титул ---------------------------------------------------------------
  pres.addSection({ title: secProblem });
  let s = pres.addSlide({ masterName: "TITLE_DARK", sectionTitle: secProblem });
  box(s, "Корпус светофора", 10.05, 0.95, 2.15, 5.6, C.navy2, { radius: 0.5 });
  [C.red, C.amber, C.green].forEach((c, i) => {
    s.addShape("ellipse", { x: 10.4, y: 1.35 + i * 1.75, w: 1.45, h: 1.45, fill: { color: c }, line: { color: c },
                            objectName: `Лампа ${i + 1}` });
  });
  s.addText("Ashyq Aspan", { placeholder: "title" });
  s.addText(T.s1.body, { placeholder: "body" });
  text(s, "Подзаголовок", T.s1.sub, 0.9, 4.85, 7.6, 0.9, { size: 16, color: C.haze });
  text(s, "Команда и дата", team ? `${team} · ${T.date}` : T.date, 0.9, 6.2, 7.6, 0.4, { size: 14, color: C.haze });
  s.addNotes(T.s1.notes);

  // 2. Проблема: месяцы ----------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secProblem });
  s.addText(T.s2.title, { placeholder: "title" });
  box(s, "Панель фактов", 0.6, 1.55, 4.3, 4.95, C.navy);
  text(s, "52", "52", 0.95, 1.8, 3.6, 1.1, { size: 66, bold: true, color: C.amber });
  text(s, "Подпись 52", T.s2.cap52, 0.95, 2.95, 3.6, 0.9, { size: 15, color: C.white });
  text(s, "Доля смен", pct(FACTS.heatingRate), 0.95, 4.0, 3.6, 1.1, { size: 66, bold: true, color: C.amber });
  text(s, "Подпись доли", T.s2.capPct, 0.95, 5.15, 3.6, 0.9, { size: 15, color: C.white });
  const heat = [0, 1, 2, 10, 11];
  s.addChart(pres.charts.BAR, [
    { name: T.s2.series[0], labels: T.s2.months, values: FACTS.monthly.map((v, i) => (heat.includes(i) ? v : 0)) },
    { name: T.s2.series[1], labels: T.s2.months, values: FACTS.monthly.map((v, i) => (heat.includes(i) ? 0 : v)) },
  ], chartBase({
    x: 5.3, y: 1.5, w: 7.4, h: 4.4, barDir: "col", barGrouping: "stacked", barGapWidthPct: 45,
    chartColors: [C.amber, C.steel], showValue: true, dataLabelPosition: "inEnd", dataLabelColor: C.ink,
    // доли меньше 5 % не подписываем: подписи налезают на названия месяцев
    dataLabelFormatCode: '[<0.05]"";0%',
    valAxisHidden: true, valAxisMaxVal: 1, valGridLine: { style: "none" },
    showTitle: true, title: T.s2.chart, titleFontSize: 14, titleColor: C.ink, objectName: "График по месяцам",
  }));
  text(s, "Источник", T.s2.source, 5.3, 6.05, 7.4, 0.6, { size: 11, color: C.grey });
  s.addNotes(T.s2.notes);

  // 3. Разрыв ---------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secProblem });
  s.addText(T.s3.title, { placeholder: "title" });
  const gapStyle = [["FaCity", C.steel, C.mist], ["FaGlobeAsia", C.steel, C.mist], ["FaTrafficLight", C.amber, C.amberBg]];
  for (const [i, [head, body]] of T.s3.cols.entries()) {
    const [ic, col, bg] = gapStyle[i];
    const x = 0.6 + i * 4.1;
    box(s, `Колонка ${i + 1}`, x, 1.6, 3.8, 4.05, bg, { line: i === 2 ? C.amber : bg, lineW: 1.5 });
    await badge(s, `Значок ${i + 1}`, ic, x + 0.35, 1.95, 0.9, col);
    text(s, `Заголовок ${i + 1}`, head, x + 0.35, 3.05, 3.1, 0.5, { size: 22, bold: true,
         color: i === 2 ? C.amberDk : C.ink });
    text(s, `Текст ${i + 1}`, body, x + 0.35, 3.65, 3.1, 1.85, { size: 16 });
  }
  s.addNotes(T.s3.notes);

  // 4. Схема ----------------------------------------------------------------
  pres.addSection({ title: secSolution });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secSolution });
  s.addText(T.s4.title, { placeholder: "title" });
  // У картинки свой заголовок и подзаголовок (верхние ~12 %) — обрезаем, их заменяет заголовок слайда
  const arch = lang === "ru" ? "architecture.png" : `architecture_${lang}.png`;
  s.addImage({ path: path.join(DOCS, arch), x: 1.22, y: 1.35, w: 10.9, h: 6.13,
               sizing: { type: "crop", x: 0, y: 0.78, w: 10.9, h: 5.25 }, altText: T.s4.alt, objectName: "Схема" });
  s.addNotes(T.s4.notes);

  // 5. Постановка: временная шкала ---------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secSolution });
  s.addText(T.s5.title, { placeholder: "title" });
  text(s, "Суть задачи", T.s5.lead, 0.6, 1.4, 12.1, 0.8, { size: 17 });
  s.addShape("line", { x: 0.9, y: 3.35, w: 11.5, h: 0, line: { color: C.line, width: 3 }, objectName: "Шкала" });
  const stepColors = [C.steel, C.amber, C.navy2, C.navy2];
  T.s5.steps.forEach(([head, body], i) => {
    const x = 0.9 + i * 3.0;
    const col = stepColors[i];
    s.addShape("ellipse", { x: x + 1.05, y: 3.1, w: 0.5, h: 0.5, fill: { color: col },
                            line: { color: C.white, width: 3 }, objectName: `Точка ${i + 1}` });
    text(s, `Шаг ${i + 1}`, head, x - 0.1, 2.45, 2.8, 0.45, { size: 18, bold: true, align: "center",
         color: col === C.amber ? C.amberDk : C.ink });
    text(s, `Описание ${i + 1}`, body, x - 0.1, 3.8, 2.8, 0.8, { size: 14, align: "center", color: C.grey });
  });
  box(s, "Данные", 0.6, 4.95, 12.1, 1.55, C.mist);
  text(s, "Данные: заголовок", T.s5.dataHead, 0.9, 5.1, 6, 0.4, { size: 16, bold: true });
  text(s, "Данные: текст", T.s5.data, 0.9, 5.55, 11.5, 0.85, { size: 14 });
  s.addNotes(T.s5.notes);

  // 6. Модель: признаки -----------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secSolution });
  s.addText(T.s6.title, { placeholder: "title" });
  const groupIcons = ["FaChartLine", "FaCloudSun", "FaGlobeAsia", "FaCalendarAlt"];
  for (const [i, [head, body]] of T.s6.groups.entries()) {
    const y = 1.55 + i * 1.0;
    await badge(s, `Группа ${i + 1}`, groupIcons[i], 0.6, y, 0.72, C.navy2);
    text(s, `Группа ${i + 1}: название`, head, 1.5, y + 0.02, 4.4, 0.38, { size: 17, bold: true });
    text(s, `Группа ${i + 1}: состав`, body, 1.5, y + 0.4, 4.4, 0.35, { size: 14, color: C.grey });
  }
  box(s, "Как обучена", 0.6, 5.6, 5.3, 1.0, C.amberBg);
  text(s, "Как обучена: текст", T.s6.trained, 0.85, 5.72, 4.9, 0.8, { size: 14, valign: "middle" });
  s.addChart(pres.charts.BAR, [{ name: "SHAP", labels: V.importance.map(([k]) => T.features[k] || k),
                                 values: V.importance.map(([, v]) => v) }], chartBase({
    x: 6.3, y: 1.45, w: 6.4, h: 5.2, barDir: "bar", catAxisOrientation: "maxMin", barGapWidthPct: 40,
    chartColors: [C.navy2], valAxisHidden: true, valGridLine: { style: "none" }, showValue: false,
    catAxisLabelFontSize: 13, showTitle: true, title: T.s6.chart, titleFontSize: 14, titleColor: C.ink,
    objectName: "Важность признаков",
  }));
  s.addNotes(T.s6.notes);

  // 7. Результаты --------------------------------------------------------------------
  pres.addSection({ title: secResults });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secResults });
  s.addText(T.s7.title, { placeholder: "title" });
  T.s7.stats.forEach(([big, label, sub], i) => {
    const y = 1.55 + i * 1.65;
    box(s, `Показатель ${i + 1}`, 0.6, y, 4.0, 1.45, i === 2 ? C.amberBg : C.mist);
    text(s, `Показатель ${i + 1}: число`, big, 0.85, y + 0.12, 1.9, 0.8, { size: 40, bold: true,
         color: i === 2 ? C.amberDk : C.navy });
    text(s, `Показатель ${i + 1}: подпись`, label, 2.75, y + 0.15, 1.75, 0.8, { size: 15, bold: true,
         valign: "middle" });
    text(s, `Показатель ${i + 1}: сравнение`, sub, 0.85, y + 0.98, 3.6, 0.35, { size: 12, color: C.grey });
  });
  s.addChart(pres.charts.BAR, [
    { name: "PR-AUC", labels: ORDER.map((m) => T.method[m]), values: ORDER.map((m) => V.ev.y[m].pr_auc) },
    { name: "F1", labels: ORDER.map((m) => T.method[m]), values: ORDER.map((m) => V.ev.y[m].f1) },
  ], chartBase({
    x: 5.0, y: 1.45, w: 7.7, h: 4.6, barDir: "col", barGapWidthPct: 60, chartColors: [C.navy2, C.amber],
    showValue: true, dataLabelPosition: "outEnd", dataLabelColor: C.ink, dataLabelFormatCode: "0.00",
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisHidden: true, valGridLine: { style: "none" },
    showLegend: true, legendPos: "t", legendFontSize: 13, legendFontFace: "+mn-lt", legendColor: C.ink,
    catAxisLabelFontSize: 14, objectName: "Сравнение методов",
  }));
  text(s, "Период теста", T.s7.foot, 5.0, 6.15, 7.7, 0.6, { size: 12, color: C.grey });
  s.addNotes(T.s7.notes);

  // 8. Цена ошибки: сетка ------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secResults });
  s.addText(T.s8.title, { placeholder: "title" });
  const cm = V.confusion;
  text(s, "Сетка: заголовок", T.s8.head, 0.6, 1.45, 6.6, 0.4, { size: 16, bold: true });
  text(s, "Ось: прогноз 1", T.s8.axes[0], 2.1, 1.95, 2.45, 0.35, { size: 13, color: C.grey, align: "center" });
  text(s, "Ось: прогноз 2", T.s8.axes[1], 4.7, 1.95, 2.45, 0.35, { size: 13, color: C.grey, align: "center" });
  const cells = [
    [0, 0, cm.tn, C.mist, C.ink], [0, 1, cm.fp, C.amberBg, C.amberDk],
    [1, 0, cm.fn, C.redBg, C.red], [1, 1, cm.tp, C.greenBg, C.green],
  ];
  cells.forEach(([r, c, n, bg, fg], i) => {
    const x = 2.1 + c * 2.6;
    const y = 2.4 + r * 2.0;
    box(s, `Клетка ${i + 1}`, x, y, 2.45, 1.85, bg);
    text(s, `Клетка ${i + 1}: число`, String(n), x, y + 0.25, 2.45, 0.85, { size: 44, bold: true, color: fg,
         align: "center" });
    text(s, `Клетка ${i + 1}: подпись`, T.s8.cells[i], x, y + 1.15, 2.45, 0.4, { size: 15, color: fg,
         align: "center" });
  });
  text(s, "Ось: факт 1", T.s8.axes[2], 0.6, 2.95, 1.4, 0.8, { size: 13, color: C.grey });
  text(s, "Ось: факт 2", T.s8.axes[3], 0.6, 4.95, 1.4, 0.8, { size: 13, color: C.grey });
  box(s, "Вывод", 7.85, 1.45, 4.85, 5.05, C.navy);
  text(s, "Вывод: число", V.recallH, 8.2, 1.75, 4.2, 1.0, { size: 54, bold: true, color: C.amber });
  text(s, "Вывод: подпись", T.s8.cap, 8.2, 2.8, 4.2, 0.9, { size: 16, color: C.white });
  text(s, "Вывод: текст", T.s8.text, 8.2, 3.85, 4.2, 2.4, { size: 15, color: C.haze });
  s.addNotes(T.s8.notes);

  // 9. Перенос ---------------------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secResults });
  s.addText(T.s9.title, { placeholder: "title" });
  text(s, "Условия", T.s9.lead, 0.6, 1.4, 12.1, 0.7, { size: 16 });
  const head = T.s9.head.map((t, j) => ({ text: t, options: {
    bold: true, color: j ? C.white : C.ink, fill: { color: j ? C.navy2 : C.white }, align: j ? "center" : "left",
    fontSize: 15 } }));
  const rows = T.s9.rows.map((label, i) => [label, ...V.table[i]].map((t, j) => ({ text: t, options: {
    fontSize: 16, color: C.ink, bold: j > 0 && i < 2, align: j ? "center" : "left",
    fill: { color: i % 2 ? C.mist : C.white } } })));
  s.addTable([head, ...rows], { x: 0.6, y: 2.35, w: 7.4, colW: [3.4, 2.0, 2.0], rowH: 0.62, valign: "middle",
                                border: { type: "none" }, margin: [0, 0.12, 0, 0.12], objectName: "Сравнение точек" });
  box(s, "Сравнение через CAMS", 8.4, 2.35, 4.3, 3.1, C.amberBg);
  text(s, "CAMS: заголовок", T.s9.boxHead, 8.7, 2.55, 3.8, 0.45, { size: 18, bold: true, color: C.amberDk });
  text(s, "CAMS: числа", T.s9.ratio, 8.7, 3.1, 3.8, 0.75, { size: 34, bold: true, color: C.ink });
  text(s, "CAMS: подпись", T.s9.ratioCap, 8.7, 3.9, 3.8, 1.3, { size: 14, color: C.grey });
  text(s, "Вывод переноса", T.s9.foot, 0.6, 5.65, 12.1, 0.5, { size: 13, color: C.grey });
  s.addNotes(T.s9.notes);

  // 10. Прототип -----------------------------------------------------------------------
  pres.addSection({ title: secProto });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secProto });
  s.addText(T.s10.title, { placeholder: "title" });
  box(s, "Рамка снимка", 0.6, 1.45, 6.95, 5.25, C.mist, { shadow: true });
  const shot = lang === "ru" ? "app_screenshot.jpg" : `app_screenshot_${lang}.jpg`;
  s.addImage({ path: path.join(DOCS, shot), x: 0.78, y: 1.6, w: 6.6, h: 4.95,
               altText: T.s10.alt, objectName: "Снимок страницы" });
  T.s10.items.forEach(([head2, body], i) => {
    const y = 1.55 + i * 1.28;
    const n = String(i + 1);
    s.addShape("ellipse", { x: 8.0, y, w: 0.62, h: 0.62, fill: { color: C.amber }, line: { color: C.amber },
                            objectName: `Номер ${n}` });
    text(s, `Номер ${n}: цифра`, n, 8.0, y, 0.62, 0.62, { size: 18, bold: true, color: C.white, align: "center",
         valign: "middle" });
    text(s, `Пункт ${n}`, head2, 8.85, y - 0.02, 3.85, 0.4, { size: 18, bold: true });
    text(s, `Пункт ${n}: текст`, body, 8.85, y + 0.38, 3.85, 0.8, { size: 14, color: C.grey });
  });
  s.addNotes(T.s10.notes);

  // 11. Этика и ограничения ------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: secProto });
  s.addText(T.s11.title, { placeholder: "title" });
  const columns = [
    [T.s11.ethicsHead, T.s11.ethics, ["FaUserShield", "FaInfoCircle", "FaPercent", "FaSchool"], C.green],
    [T.s11.limitsHead, T.s11.limits, ["FaArchive", "FaMapMarkerAlt", "FaClock", "FaRulerHorizontal"], C.amberDk],
  ];
  for (const [col, [title2, list, icons, fill]] of columns.entries()) {
    const x = 0.6 + col * 6.25;
    text(s, `Колонка ${col + 1}`, title2, x, 1.5, 5.8, 0.5, { size: 22, bold: true, color: fill });
    for (const [i, body] of list.entries()) {
      const y = 2.2 + i * 1.08;
      await badge(s, `Колонка ${col + 1}, пункт ${i + 1}`, icons[i], x, y, 0.66, fill);
      text(s, `Колонка ${col + 1}, пункт ${i + 1}: текст`, body, x + 0.9, y - 0.06, 4.95, 0.82,
           { size: 16, valign: "middle" });
    }
  }
  s.addNotes(T.s11.notes);

  // 12. Итоги ----------------------------------------------------------------------------
  s = pres.addSlide({ masterName: "CLOSING_DARK", sectionTitle: secProto });
  s.addText(T.s12.title, { placeholder: "title" });
  T.s12.res.forEach(([big, label], i) => {
    const x = 0.6 + i * 2.75;
    text(s, `Итог ${i + 1}`, big, x, 1.55, 2.6, 0.95, { size: 46, bold: true, color: C.amber });
    text(s, `Итог ${i + 1}: подпись`, label, x, 2.5, 2.65, 0.8, { size: 14, color: C.white });
  });
  box(s, "Дальше", 0.6, 3.65, 7.9, 2.3, C.navy2);
  text(s, "Дальше: заголовок", T.s12.nextHead, 0.9, 3.85, 7.3, 0.45, { size: 20, bold: true, color: C.white });
  s.addText(T.s12.next.map((t, i, a) => ({
    text: t, options: { bullet: { indent: 18 }, breakLine: i < a.length - 1, paraSpaceAfter: 8 } })),
  { x: 0.9, y: 4.45, w: 7.3, h: 1.2, fontSize: 16, color: C.haze, margin: 0, isTextBox: true, valign: "top",
    objectName: "Дальше: список" });
  box(s, "Корпус светофора", 9.55, 1.55, 1.25, 3.3, C.navy2, { radius: 0.35 });
  [C.red, C.amber, C.green].forEach((c, i) => s.addShape("ellipse", {
    x: 9.75, y: 1.75 + i * 1.0, w: 0.85, h: 0.85, fill: { color: c }, line: { color: c }, objectName: `Лампа ${i + 1}` }));
  text(s, "Спасибо", T.s12.thanks, 9.1, 5.1, 3.6, 1.2, { size: 30, bold: true, color: C.white });
  s.addNotes(T.s12.notes);
}

// ------------------------------------------------------------------- main

async function main() {
  const lang = argValue("--lang") || "kk";
  if (!TEXTS[lang]) throw new Error(`Неизвестный язык ${lang}: есть ${Object.keys(TEXTS).join(", ")}`);
  const metrics = JSON.parse(fs.readFileSync(path.join(ROOT, "models", "metrics.json"), "utf8"));
  const V = values(metrics, lang);
  const T = TEXTS[lang](V);
  const out = path.join(DOCS, lang === "kk" ? "presentation.pptx" : `presentation_${lang}.pptx`);

  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.title = T.deckTitle;
  pres.subject = T.deckSubject;
  pres.lang = lang === "kk" ? "kk-KZ" : "ru-RU";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  defineLayouts(pres);
  await build(pres, V, T, lang, argValue("--team"));
  await pres.writeFile({ fileName: out });
  // --theme-json путь: сохранить палитру, чтобы записать её в тему файла (цвета темы в PowerPoint)
  const themeOut = argValue("--theme-json");
  if (themeOut) fs.writeFileSync(themeOut, JSON.stringify(THEME));
  console.log(`  сохранено ${path.relative(ROOT, out)}`);
}

main().catch((e) => { console.error(e); process.exit(1); });
