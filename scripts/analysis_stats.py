"""Statistics shared by the saved-result analyses."""

import math
import random
from collections.abc import Callable, Sequence
from typing import TypeVar


BOOTSTRAP_REPEATS = 10_000
BOOTSTRAP_SEED = 42
T = TypeVar("T")


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total == 0:
        return (0.0, 0.0)
    proportion = successes / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    margin = z * math.sqrt(proportion * (1 - proportion) / total + z * z / (4 * total * total)) / denominator
    return center - margin, center + margin


def proportion(successes: int, total: int) -> dict:
    lower, upper = wilson_interval(successes, total)
    return {
        "count": successes,
        "n": total,
        "value": successes / total if total else None,
        "wilson_95": [max(0.0, lower), min(1.0, upper)] if total else None,
        "undefined_reason": None if total else "empty denominator",
    }


def bootstrap_interval(
    observations: Sequence[T], statistic: Callable[[Sequence[T]], float | None]
) -> dict:
    rng = random.Random(BOOTSTRAP_SEED)
    estimates = []
    if observations:
        for _ in range(BOOTSTRAP_REPEATS):
            estimate = statistic(rng.choices(observations, k=len(observations)))
            if estimate is not None:
                estimates.append(estimate)
    estimates.sort()

    def percentile(fraction: float) -> float:
        position = (len(estimates) - 1) * fraction
        lower = math.floor(position)
        upper = math.ceil(position)
        return estimates[lower] + (estimates[upper] - estimates[lower]) * (position - lower)

    return {
        "interval_95": [percentile(0.025), percentile(0.975)] if estimates else None,
        "seed": BOOTSTRAP_SEED,
        "resamples": BOOTSTRAP_REPEATS if observations else 0,
        "defined_resamples": len(estimates),
        "undefined_reason": None if estimates else "no defined estimates",
    }
