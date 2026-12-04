# Данные

| Папка | Что лежит | В git |
| --- | --- | --- |
| `raw/` | Полные выгрузки `src/download.py` | нет |
| `interim/` | Очищенный почасовой ряд, таблица смен (`src/prepare.py`) и таблица признаков (`src/features.py`) | нет |
| `sample/` | Небольшой образец для проверки кода | да |
| `snapshot/` | Сохранённый срез входных данных для режима без интернета и ключей | да |

## Загрузка

```bash
python src/download.py --only weather cams   # Open-Meteo, ключ не нужен (~10 с)
python src/download.py --location-info 8876  # нужен OPENAQ_API_KEY в .env
python src/download.py --find-stations       # станции PM2.5 в Алматы в OpenAQ
python src/download.py --waqi                # текущий PM2.5 станций aqicn, нужен WAQI_TOKEN в .env
python src/download.py                       # всё сразу
```

Файлы появляются в `data/raw/<point_id>/`: `pm25_openaq.csv`, `weather.csv`, `cams.csv`. Время в столбце `time_utc` хранится в UTC, в часовой пояс Asia/Almaty его переводит `prepare.py`.

## Подготовка

```bash
python src/prepare.py               # data/interim/<point>/pm25_hourly.csv и shifts.csv
python src/prepare.py --demo-cams   # тот же конвейер на CAMS: только для проверки кода
python src/features.py              # data/interim/<point>/features.csv
python -m pytest tests              # тесты подготовки и признаков
```

В `shifts.csv` одна строка — это точка × дата × смена. Столбцы: `pm25_mean`, `n_hours`, `target`. Если в смене меньше 4 часовых значений, `target` остаётся пустым.

В `features.csv` одна строка — это дата × смена × горизонт (1 или 2 дня). Признаки считаются на момент выпуска прогноза: 18:00 по Алматы за `horizon` дней до целевой даты. История PM2.5 берётся только по часам, закончившимся к этому моменту, а тесты в `tests/test_features.py` проверяют, что данные после выпуска на признаки не влияют.

| Группа | Признаки |
| --- | --- |
| История PM2.5 | `pm_last`, `pm_mean_3h/6h/24h`, `pm_mean_7d`, `pm_same_shift_today`, `pm_same_shift_yesterday` |
| Погода за смену | `w_*`: температура, влажность, точка росы, давление, облачность, ветер (компоненты u/v), ветер на 850 гПа, инверсия T850 − T2m, пограничный слой, сумма осадков |
| Погода за ночь (21:00–06:00) | `night_*`: температура, ветер, инверсия, пограничный слой, влажность |
| CAMS | `shift_cams_pm2_5`, `cams_minus_pm_last` |
| Календарь | месяц, день недели, выходной или праздник РК, отопительный период (15.10–15.04), сезонные sin/cos |
| Прочее | `horizon`, `is_second_shift` |

## Что известно об архивах (проверено 03.12.2026)

- Архив прогнозов погоды Open-Meteo начинается с 2022-01-01.
- Архив CAMS `pm2_5` начинается с 2022-08-04, пропусков нет. Значения почасовые, интерполированы из шага 3 часа.
- `boundary_layer_height` в архиве прогнозов заполнен только с 2024-09-01. Как замена на весь период загружается `temperature_850hPa`: разность T850 − T2m показывает инверсию.

## Источники и лицензии

| Набор | Источник | Лицензия |
| --- | --- | --- |
| PM2.5, станция 8876 | [OpenAQ](https://explore.openaq.org/locations/8876) | US Public Domain |
| Погода | [Open-Meteo](https://open-meteo.com/) | CC BY 4.0 |
| Прогноз PM2.5 CAMS | [Open-Meteo Air Quality](https://open-meteo.com/en/docs/air-quality-api), Copernicus Atmosphere Monitoring Service | CC BY 4.0; содержит данные Copernicus |
| Текущий PM2.5 по районам | [aqicn.org](https://aqicn.org/) (World Air Quality Index Project) и исходные агентства мониторинга | бесплатный токен; при показе обязательна ссылка на aqicn и исходный источник |
| PM2.5 по районам | [Almaty Air Initiative](https://dashboard.air.org.kz/) | по соглашению с фондом (TODO) |

## aqicn: только текущие значения

aqicn отдаёт по каждой станции только последнее значение, почасовой истории в API нет. Поэтому для признаков модели этот источник не годится: ей нужна история PM2.5 за 7 дней. На странице он показывает текущие значения по районам без прогноза.

Для PM2.5 aqicn публикует не концентрацию, а индекс AQI. `download.aqi_to_pm25` переводит его обратно в мкг/м³ по таблице EPA, таблица задаётся в `config.yaml → waqi.aqi_breakpoints`. Граница 35,5 мкг/м³ (AQI 101) одинакова в таблицах 2012 и 2024 годов. Таблицы различаются только ниже: «хорошо» заканчивается на 9,0 или на 12,0 мкг/м³. Какой таблицей пользуется сам aqicn, нужно уточнить. Для сравнения с порогом проекта это не важно, но влияет на показанные числа в зелёной зоне.
