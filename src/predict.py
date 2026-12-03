"""Прогноз для точки, даты и смены: вероятность, цвет светофора, топ-3 фактора SHAP."""
from dataclasses import dataclass


@dataclass
class Prediction:
    probability: float
    color: str            # green | yellow | red
    top_factors: list     # [(признак, вклад), ...]


def predict(point_id: str, horizon_days: int, shift: str, mode: str = "snapshot") -> Prediction:
    """mode: 'online' — данные из API; 'snapshot' — из data/snapshot/."""
    raise NotImplementedError
