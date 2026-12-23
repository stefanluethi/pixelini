"""Battery life estimate, see "Battery model" in docs/interfaces.md."""

import json
from importlib.resources import files


def load_model() -> dict:
    return json.loads(files("weartube").joinpath("power_model.json").read_text("utf-8"))


def estimate(stats: dict, model: dict, capacity_mah: float) -> dict:
    """Average current and running time for clip_stats() on a battery of the given capacity."""
    avg_ua = (
        model["sleep_ua"]
        + model["update_uc"] * stats["updates_per_s"]
        + model["line_uc"] * stats["lines_per_s"]
    )
    return {"avg_ua": avg_ua, "days": capacity_mah * 1000 / avg_ua / 24}
