"""Веб-интерфейс: API отдаёт настройки и полное состояние страницы по срезу из репозитория."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

import web  # noqa: E402

client = TestClient(web.app)
POINT = "airgradient_6175390"


def test_index_and_static_files():
    assert client.get("/").status_code == 200
    for name in ("app.js", "styles.css"):
        assert client.get(f"/static/{name}").status_code == 200


def test_config_has_points_and_both_languages():
    cfg = client.get("/api/config").json()
    assert set(cfg["ui"]) == {"kk", "ru"}
    assert POINT in [p["id"] for p in cfg["points"]]
    assert cfg["default_point"] == POINT
    for lang in ("kk", "ru"):
        assert set(cfg["ui"][lang]["shift_labels"]) == {"first", "second"}


@pytest.mark.parametrize("lang", ["kk", "ru"])
def test_snapshot_state_is_complete(lang):
    r = client.get("/api/state", params={"point": POINT, "mode": "snapshot", "lang": lang})
    assert r.status_code == 200
    s = r.json()
    assert s["mode"] == "snapshot" and s["lang"] == lang
    available = [o for o in s["options"] if o["available"]]
    assert available, "в срезе должен быть хотя бы один доступный день"
    # прогноз на каждую доступную дату и смену, с цветом, вероятностью и тремя факторами
    for o in available:
        for shift in ("first", "second"):
            f = s["forecasts"][f"{o['date']}|{shift}"]
            assert f["color"] in ("green", "yellow", "red")
            assert 0 <= f["probability"] <= 1
            assert len(f["factors"]) == 3
    for o in s["options"]:
        if not o["available"]:
            assert o["unavailable_text"]
    assert s["chart"]["measured"] and s["chart"]["cams"]


def test_online_failure_falls_back_to_snapshot(monkeypatch):
    def boom(point, demo):
        raise RuntimeError("нет сети")
    monkeypatch.setattr(web, "online_data", boom)
    s = client.get("/api/state", params={"point": POINT, "mode": "online", "lang": "ru"}).json()
    assert s["mode"] == "snapshot"
    assert any("нет сети" in n["text"] for n in s["notices"])


def test_bad_params_rejected():
    assert client.get("/api/state", params={"point": "nope", "mode": "snapshot"}).status_code == 404
    assert client.get("/api/state", params={"point": POINT, "mode": "x"}).status_code == 422
