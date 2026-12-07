"""aqicn: пересчёт AQI, разбор ответов API, районы в срезе."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import download  # noqa: E402
import predict  # noqa: E402
from download import aqi_to_pm25  # noqa: E402


@pytest.mark.parametrize("aqi, table, expected", [
    (0, "epa_2024", 0.0),
    (50, "epa_2024", 9.0),
    (50, "epa_2012", 12.0),
    (100, "epa_2024", 35.4),
    (101, "epa_2024", 35.5),   # порог проекта — граница AQI 101 в обеих таблицах
    (101, "epa_2012", 35.5),
    (150, "epa_2024", 55.4),
    (200, "epa_2024", 125.4),
    (200, "epa_2012", 150.4),
    (50.5, "epa_2024", 9.1),   # между категориями — нижняя граница следующей
])
def test_aqi_to_pm25(aqi, table, expected):
    assert aqi_to_pm25(aqi, table) == pytest.approx(expected)


def test_aqi_to_pm25_invalid():
    assert np.isnan(aqi_to_pm25(None, "epa_2024"))
    assert np.isnan(aqi_to_pm25(-1, "epa_2024"))


def test_aqi_monotonic():
    values = [aqi_to_pm25(a, "epa_2024") for a in range(0, 600, 5)]
    assert all(b >= a for a, b in zip(values, values[1:]))


def fake_api(monkeypatch, responses: dict):
    """Подменяет HTTP: ключ — начало пути после https://api.waqi.info/."""
    monkeypatch.setenv("WAQI_TOKEN", "test-token")

    def fake_get_json(url, params=None, headers=None, retries=5):
        assert params["token"] == "test-token"
        endpoint = url.replace(download.WAQI_URL + "/", "")
        return responses[endpoint]
    monkeypatch.setattr(download, "get_json", fake_get_json)


def test_waqi_current_parses_and_skips_stations_without_pm25(monkeypatch):
    fake_api(monkeypatch, {
        "v2/map/bounds": {"status": "ok", "data": [
            {"uid": 1, "lat": 43.2, "lon": 76.9, "station": {"name": "Алматы, Ауэзовский"}},
            {"uid": 2, "lat": 43.3, "lon": 76.95, "station": {"name": "Без PM2.5"}},
        ]},
        "feed/@1/": {"status": "ok", "data": {
            "aqi": 101, "city": {"name": "Almaty Auezov"}, "iaqi": {"pm25": {"v": 101}},
            "time": {"iso": "2026-12-04T14:00:00+05:00"},
            "attributions": [{"name": "Kazhydromet"}, {"name": "World Air Quality Index Project"}]}},
        "feed/@2/": {"status": "ok", "data": {"iaqi": {"pm10": {"v": 40}}, "time": {}}},
    })
    df = download.waqi_current()
    assert len(df) == 1
    row = df.iloc[0]
    assert row["pm25_aqi"] == 101 and row["pm25_ugm3"] == pytest.approx(35.5)
    assert row["time_utc"] == pd.Timestamp("2026-12-04 09:00", tz="UTC")
    assert "Kazhydromet" in row["attribution"]


def test_waqi_error_status_raises(monkeypatch):
    fake_api(monkeypatch, {"v2/map/bounds": {"status": "error", "data": "Invalid key"}})
    with pytest.raises(RuntimeError, match="Invalid key"):
        download.waqi_stations()


def test_waqi_without_token(monkeypatch):
    monkeypatch.setenv("WAQI_TOKEN", "")
    monkeypatch.setattr(download, "load_dotenv", lambda *a, **k: None)
    with pytest.raises(RuntimeError, match="WAQI_TOKEN"):
        download.waqi_stations()


# ------------------------------------------------------------------------ срез

def make_inputs(as_of="2026-12-04 13:00", last_pm="2026-12-04 12:00", districts=None):
    idx = pd.date_range("2026-11-25", "2026-12-08", freq="h", tz="UTC", name="time_utc")
    pm = pd.Series(20.0, index=idx)
    pm[pm.index > pd.Timestamp(last_pm, tz="UTC")] = np.nan
    frame = pd.DataFrame({"x": 1.0}, index=idx)
    return predict.InputData(pm, frame, frame.rename(columns={"x": "cams_pm2_5"}),
                             pd.Timestamp(as_of, tz="UTC"), "online", "test", districts=districts)


def test_pm_age_hours():
    assert predict.pm_age_hours(make_inputs()) == pytest.approx(1.0)
    assert predict.pm_age_hours(make_inputs(last_pm="2026-12-01 13:00")) == pytest.approx(72.0)


def test_snapshot_roundtrip_with_districts(monkeypatch, tmp_path):
    monkeypatch.setattr(predict, "snapshot_dir", lambda point_id, demo=False: tmp_path / point_id)
    monkeypatch.setattr(predict, "ROOT", tmp_path)
    districts = pd.DataFrame({
        "uid": [1], "name": ["Ауэзовский"], "lat": [43.2], "lon": [76.9],
        "time_utc": [pd.Timestamp("2026-12-04 12:00", tz="UTC")],
        "pm25_aqi": [120.0], "pm25_ugm3": [aqi_to_pm25(120, "epa_2024")], "attribution": ["test"],
    })
    predict.save_snapshot(make_inputs(districts=districts), "p")
    loaded = predict.load_snapshot("p")
    assert loaded.mode == "snapshot"
    assert loaded.as_of_utc == pd.Timestamp("2026-12-04 13:00", tz="UTC")
    pd.testing.assert_frame_equal(loaded.districts, districts, check_dtype=False)


def test_snapshot_without_districts(monkeypatch, tmp_path):
    monkeypatch.setattr(predict, "snapshot_dir", lambda point_id, demo=False: tmp_path / point_id)
    monkeypatch.setattr(predict, "ROOT", tmp_path)
    predict.save_snapshot(make_inputs(), "p")
    assert predict.load_snapshot("p").districts is None


def test_waqi_station_without_data_is_skipped(monkeypatch):
    """Станция без данных: общий AQI «-» и нулевой PM2.5 — заглушка, а не чистый воздух."""
    fake_api(monkeypatch, {
        "feed/@7/": {"status": "ok", "data": {"aqi": "-", "iaqi": {"pm25": {"v": 0}, "pm10": {"v": 0}},
                                              "time": {"iso": "2026-12-07T08:00:00Z"}}},
        "feed/@8/": {"status": "ok", "data": {"aqi": 12, "iaqi": {"pm25": {"v": 0}},
                                              "time": {"iso": "2026-12-07T08:00:00Z"}}},
    })
    assert download.waqi_station_pm25(7) is None
    assert download.waqi_station_pm25(8) is None

