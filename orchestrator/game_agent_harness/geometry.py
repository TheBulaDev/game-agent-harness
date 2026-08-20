from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .errors import ConfigurationError, ScenarioFailure

GEOMETRY_METRICS = frozenset({"instances", "surfaces", "materials", "vertices", "triangles"})


@dataclass(frozen=True, slots=True)
class GeometryAssertionResult:
    metric: str
    actual: float
    minimum: float | None
    maximum: float | None


def assert_geometry(
    snapshot: Mapping[str, object],
    *,
    metric: str,
    minimum: int | float | None,
    maximum: int | float | None,
) -> GeometryAssertionResult:
    raw_value = _metric_value(snapshot, metric)
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)) or raw_value < 0:
        raise ConfigurationError(f"geometry snapshot {metric} is unavailable")
    actual = float(raw_value)
    result = GeometryAssertionResult(metric, actual, minimum, maximum)
    if minimum is not None and actual < minimum:
        raise ScenarioFailure(
            f"geometry {metric} is below minimum",
            expected={"minimum": minimum},
            actual={"value": actual},
        )
    if maximum is not None and actual > maximum:
        raise ScenarioFailure(
            f"geometry {metric} exceeds maximum",
            expected={"maximum": maximum},
            actual={"value": actual},
        )
    return result


def _metric_value(snapshot: Mapping[str, object], metric: str) -> object:
    if metric in GEOMETRY_METRICS:
        return snapshot.get(metric)
    if not metric.startswith("/"):
        raise ConfigurationError(f"unsupported geometry metric: {metric}")
    current: object = snapshot
    for segment in metric.removeprefix("/").split("/"):
        if not isinstance(current, Mapping):
            return None
        current = current.get(segment.replace("~1", "/").replace("~0", "~"))
    if isinstance(current, Mapping) and current.get("status") == "unavailable":
        raise ConfigurationError(f"geometry snapshot {metric} is unavailable")
    return current
