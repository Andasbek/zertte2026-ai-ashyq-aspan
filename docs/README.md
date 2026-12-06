# Документы

- `presentation.pdf` — презентация на 12 слайдов, рисует `python src/presentation.py`. Цифры берутся из `models/metrics.json`, поэтому после переобучения достаточно пересобрать её. Состав команды на титульный слайд передаётся так: `--team "Имя Фамилия, Имя Фамилия"`. Флаг `--png` дополнительно сохраняет PNG каждого слайда в `docs/slides/` для проверки
- `presentation.pptx` — та же презентация в PowerPoint для правки: таблицы и диаграмма — родные объекты PowerPoint, у каждого слайда есть заметки докладчика с текстом выступления. Собирается скриптом `src/presentation_pptx.js`, ему нужен Node.js: `npm install pptxgenjs`, затем `node src/presentation_pptx.js`. Флаг `--team` добавляет состав команды
- `app_screenshot.jpg` — снимок страницы для слайда о прототипе
- `architecture.png`, `architecture.svg` — схема решения, рисует `python src/architecture.py`
- `figures/` — матрица ошибок, кривая калибровки, важность признаков (создаёт `src/evaluate.py`)
