"""Загрузка PM2.5 из открытого архива OpenAQ (без сети: S3 подменён)."""
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import download  # noqa: E402

PREFIX = "records/csv.gz/locationid=8876"


def day_file(day: str, offset: str, parameter="pm25", units="µg/m³"):
    """Файл архива за местные сутки: метки от 01:00 до 00:00 следующего дня (конец часа)."""
    start = pd.Timestamp(f"{day} 01:00")
    rows = [{"location_id": 8876, "sensors_id": 25903, "location": "Almaty-8876",
             "datetime": (start + pd.Timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%S") + offset,
             "lat": 43.25, "lon": 76.93, "parameter": parameter, "units": units, "value": float(h)}
            for h in range(24)]
    return pd.DataFrame(rows)


@pytest.fixture
def fake_archive(monkeypatch):
    files = {
        f"{PREFIX}/year=2023/month=01/location-8876-20230105.csv.gz": day_file("2023-01-05", "+06:00"),
        f"{PREFIX}/year=2025/month=01/location-8876-20250105.csv.gz": day_file("2025-01-05", "+05:00"),
        f"{PREFIX}/year=2025/month=01/location-8876-20250106.csv.gz": day_file("2025-01-06", "+05:00", "pm10"),
        f"{PREFIX}/year=2025/month=02/location-8876-20250201.csv.gz": day_file("2025-02-01", "+05:00"),
    }
    monkeypatch.setattr(download, "_s3_keys", lambda prefix: [k for k in files if k.startswith(prefix)])
    monkeypatch.setattr(download, "_read_archive_file", lambda key: files[key])
    return files


def test_key_date():
    assert download._key_date(f"{PREFIX}/year=2025/month=11/location-8876-20251114.csv.gz") == date(2025, 11, 14)


def test_archive_hour_start_in_utc(fake_archive):
    df = download.download_openaq_archive(8876, date(2025, 1, 1), date(2025, 1, 31))
    # 01:00 по Алматы (UTC+5) — конец первого часа суток; начало часа 00:00 местного = 19:00 UTC накануне
    assert df["time_utc"].iloc[0] == pd.Timestamp("2025-01-04 19:00", tz="UTC")
    assert df["pm25"].iloc[0] == 0.0
    assert len(df) == 24  # только pm25 и только даты из диапазона


def test_archive_respects_utc6_before_march_2024(fake_archive):
    df = download.download_openaq_archive(8876, date(2023, 1, 1), date(2023, 1, 31))
    assert df["time_utc"].iloc[0] == pd.Timestamp("2023-01-04 18:00", tz="UTC")


def test_archive_spans_years_and_filters_dates(fake_archive):
    df = download.download_openaq_archive(8876, date(2023, 1, 1), date(2025, 1, 5))
    assert len(df) == 48
    assert df["time_utc"].is_monotonic_increasing


def test_archive_rejects_unexpected_units(monkeypatch):
    bad = {f"{PREFIX}/year=2025/month=01/location-8876-20250105.csv.gz":
           day_file("2025-01-05", "+05:00", units="ppm")}
    monkeypatch.setattr(download, "_s3_keys", lambda prefix: [k for k in bad if k.startswith(prefix)])
    monkeypatch.setattr(download, "_read_archive_file", lambda key: bad[key])
    with pytest.raises(ValueError, match="единицы"):
        download.download_openaq_archive(8876, date(2025, 1, 1), date(2025, 1, 31))
