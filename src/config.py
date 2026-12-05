"""Загрузка настроек из config.yaml в корне репозитория."""
import warnings
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent

# joblib/loky на Windows шумно предупреждает, если не может узнать число физических ядер
warnings.filterwarnings("ignore", message="Could not find the number of physical cores")


@lru_cache(maxsize=1)
def load_config() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def points(role: str | None = None) -> list[dict]:
    """Точки из config.yaml; role='train' — точки обучения, 'serve' — точки прогноза на странице."""
    pts = load_config()["points"]
    return [p for p in pts if role is None or p.get("role", "train") == role]


def point_by_id(point_id: str) -> dict:
    return next(p for p in load_config()["points"] if p["id"] == point_id)


def path(key: str) -> Path:
    """Абсолютный путь из раздела paths конфига."""
    return ROOT / load_config()["paths"][key]
