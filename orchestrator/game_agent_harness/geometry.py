from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from .errors import ConfigurationError, ScenarioFailure

GEOMETRY_METRICS = frozenset({"instances", "surfaces", "materials", "vertices", "triangles"})


@dataclass(frozen=True, slots=True)
class GeometryAssertionResult:
    metric: str
    actual: int
    minimum: int | None
    maximum: int | None


def assert_geometry(
    snapshot: Mapping[str, object],
    *,
    metric: str,
    minimum: int | None,
    maximum: int | None,
) -> GeometryAssertionResult:
    if metric not in GEOMETRY_METRICS:
        raise ConfigurationError(f"unsupported geometry metric: {metric}")
    raw_value = snapshot.get(metric)
    if isinstance(raw_value, bool) or not isinstance(raw_value, int) or raw_value < 0:
        raise ConfigurationError(f"geometry snapshot {metric} is unavailable")
    result = GeometryAssertionResult(metric, raw_value, minimum, maximum)
    if minimum is not None and raw_value < minimum:
        raise ScenarioFailure(
            f"geometry {metric} is below minimum",
            expected={"minimum": minimum},
            actual={"value": raw_value},
        )
    if maximum is not None and raw_value > maximum:
        raise ScenarioFailure(
            f"geometry {metric} exceeds maximum",
            expected={"maximum": maximum},
            actual={"value": raw_value},
        )
    return result
