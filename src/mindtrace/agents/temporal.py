"""A2 Temporal agent: moving average, slope and a deterioration flag over risk scores."""
from __future__ import annotations

import numpy as np

from ..config import load_config


def analyse_trend(history: list[float], current: float) -> dict:
    cfg = load_config("temporal")
    series = [*history, current]
    window = series[-cfg["window"]:]
    moving_average = float(np.mean(window))
    slope = float(np.polyfit(range(len(window)), window, 1)[0]) if len(window) >= 2 else 0.0
    deteriorating = (len(series) >= cfg["deterioration_min_entries"]
                     and slope >= cfg["slope_threshold"])
    return {
        "n_entries": len(series),
        "moving_average": round(moving_average, 4),
        "slope": round(slope, 4),
        "deteriorating": bool(deteriorating),
    }


def temporal_node(state: dict) -> dict:
    return {"trend": analyse_trend(state.get("history", []), state["risk_score"])}
