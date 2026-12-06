# Документы

- `presentation.pptx` — презентация защиты на 12 слайдов, главный файл. Таблицы и графики в ней — родные объекты PowerPoint, у каждого слайда есть заметки докладчика с текстом выступления. Собирает её `src/presentation_pptx.js`, ему нужен Node.js:
  ```bash
  npm install pptxgenjs react react-dom react-icons sharp
  node src/presentation_pptx.js --team "Имя Фамилия, Имя Фамилия"
  ```
  Метрики скрипт берёт из `models/metrics.json`, а факты о данных (доли по месяцам, средние PM2.5 и CAMS) заданы в начале скрипта.
- `presentation.pdf` — та же презентация в PDF, выгружена из `presentation.pptx`: `soffice --headless --convert-to pdf --outdir docs docs/presentation.pptx`
- `app_screenshot.jpg` — снимок страницы для слайда о прототипе
- `architecture.png`, `architecture.svg` — схема решения, рисует `python src/architecture.py`
- `figures/` — матрица ошибок, кривая калибровки, важность признаков (создаёт `src/evaluate.py`)
