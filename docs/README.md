# Документы

## Защита

- `presentation.pptx` — презентация защиты на казахском языке, 12 слайдов, главный файл. Таблицы и графики в ней — родные объекты PowerPoint, у каждого слайда есть заметки докладчика.
- `presentation.pdf` — та же презентация в PDF, выгружена из `presentation.pptx`.
- `presentation_ru.pptx`, `presentation_ru.pdf` — та же презентация на русском.
- `defense_speech_kk.md` — речь для защиты на казахском:
  - доклад на 5 минут по слайдам, распределённый между участниками по ролям;
  - текст живого демо на 2 минуты;
  - ответы на вероятные вопросы слушателей.

Обе презентации собирает `src/presentation_pptx.js`, ему нужен Node.js:

```bash
npm install pptxgenjs react react-dom react-icons sharp
node src/presentation_pptx.js --lang kk --team "Имя Фамилия, Имя Фамилия"   # docs/presentation.pptx
node src/presentation_pptx.js --lang ru                                     # docs/presentation_ru.pptx
soffice --headless --convert-to pdf --outdir docs docs/presentation.pptx docs/presentation_ru.pptx
```

Метрики скрипт берёт из `models/metrics.json`. Факты о данных — доли по месяцам, средние PM2.5 и CAMS — заданы в начале скрипта, там же лежат все тексты слайдов на обоих языках.

## Схема и графики

- `architecture.png`, `architecture.svg` — схема решения на русском: `python src/architecture.py`.
- `architecture_kk.png`, `architecture_kk.svg` — схема на казахском для презентации: `python src/architecture.py --lang kk`.
- `app_screenshot_kk.jpg`, `app_screenshot.jpg` — снимки страницы на казахском и русском для слайда о прототипе.
- `figures/` — матрица ошибок, кривая калибровки, важность признаков: `*.png` на русском, `*_kk.png` на казахском. Рисует `src/train.py` при обучении; перерисовать по сохранённой модели без переобучения — `python src/train.py --figures-only`.
