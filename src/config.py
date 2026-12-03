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


def path(key: str) -> Path:
    """Абсолютный путь из раздела paths конфига."""
    return ROOT / load_config()["paths"][key]
