# Демо

- Видео (2–3 минуты): TODO — ссылка. Сценарий с текстом озвучки по секундам: на казахском — [video_script_kk.md](video_script_kk.md), на русском — [video_script.md](video_script.md)
- Онлайн-демо: TODO — ссылка на Streamlit Community Cloud
- Локальный запуск: `bash demo/run.sh`

## Как выложить онлайн-демо на Streamlit Community Cloud

Репозиторий уже подготовлен к деплою:

- `requirements.txt` — Python-зависимости;
- `packages.txt` — системная библиотека `libgomp1`, без неё LightGBM не загружается на Linux;
- `.streamlit/config.toml` — настройки страницы;
- в `models/` и `data/snapshot/` лежат модель и срез, поэтому страница открывается без ключей и без обучения.

Шаги (делает владелец репозитория):

1. Войти на https://share.streamlit.io через GitHub-аккаунт, которому принадлежит репозиторий.
2. **Create app** → **Deploy a public app from GitHub**.
3. Repository: этот репозиторий, Branch: `main`, Main file path: `src/app.py`.
4. **Advanced settings**:
   - Python version: **3.11**, как в README;
   - Secrets — по желанию, для режима «Онлайн» с реальными измерениями:
     ```toml
     OPENAQ_API_KEY = "..."
     WAQI_TOKEN = "..."
     ```
     Streamlit передаёт такие секреты в переменные окружения, и код читает их так же, как из `.env`.
5. **Deploy**. Первая сборка занимает несколько минут.
6. Вставить адрес страницы сюда и в README, раздел «Демо».

После каждого push в `main` Streamlit Cloud пересобирает страницу сам.

## Перед защитой

- Неактивное приложение на Streamlit Cloud засыпает. За 10–15 минут до защиты откройте страницу и дождитесь загрузки.
- Сценарий демо «11 декабря, первая смена» требует среза, снятого 9 декабря после 18:00 по Алматы:
  - с ключом OpenAQ — `python src/predict.py --make-snapshot --point airgradient_6175390`;
  - без ключа — `python src/predict.py --make-snapshot --from-archive --point airgradient_6175390`. Но открытый архив отстаёт на несколько дней, поэтому так получится срез на более раннюю дату.

  Срез нужно закоммитить и отправить в `main`.
- Сейчас в репозитории срез датчика из архива на 01.12.2026 18:00, страница открывается с ним по умолчанию.
