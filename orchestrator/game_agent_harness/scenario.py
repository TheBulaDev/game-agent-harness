from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypeAlias, cast

import yaml

from .errors import ConfigurationError
from .types import JSONObject, JSONValue


@dataclass(frozen=True, slots=True)
class StateAssertion:
    pointer: str
    operator: Literal["equals", "exists", "contains"]
    expected: JSONValue


@dataclass(frozen=True, slots=True)
class ResetStep:
    seed: int = 0


@dataclass(frozen=True, slots=True)
class PerformStep:
    action: str
    arguments: JSONObject
    expected_revision: int | None = None
    request_id: str | None = None


@dataclass(frozen=True, slots=True)
class WaitEventStep:
    event_type: str
    timeout_seconds: float


@dataclass(frozen=True, slots=True)
class AssertStateStep:
    assertion: StateAssertion


@dataclass(frozen=True, slots=True)
class CaptureStep:
    name: str


@dataclass(frozen=True, slots=True)
class ClickStep:
    x: float
    y: float
    button: int = 1


@dataclass(frozen=True, slots=True)
class WaitFramesStep:
    count: int = 1
    physics: bool = False


@dataclass(frozen=True, slots=True)
class WaitSecondsStep:
    seconds: float


VisualView: TypeAlias = Literal["front", "back", "left", "right", "top", "gameplay"]
RenderPass: TypeAlias = Literal["beauty", "silhouette", "depth", "normal", "object_id", "wireframe"]


@dataclass(frozen=True, slots=True)
class CaptureViewsStep:
    target: str
    views: tuple[VisualView, ...]
    render_passes: tuple[RenderPass, ...]
    width: int
    height: int
    projection: Literal["orthographic", "perspective"] = "orthographic"


@dataclass(frozen=True, slots=True)
class InspectGeometryStep:
    target: str


@dataclass(frozen=True, slots=True)
class AssertGeometryStep:
    target: str
    metric: str
    maximum: float | None = None
    minimum: float | None = None
    unavailable: bool | None = None


@dataclass(frozen=True, slots=True)
class CompareVisualStep:
    target: str
    view: VisualView
    render_pass: RenderPass
    baseline: Path
    minimum_iou: float = 0.995
    maximum_center_distance: float = 1.0
    maximum_occupancy_delta: float = 0.01
    maximum_size_delta: int = 1
    maximum_contour_distance: float = 1.0


@dataclass(frozen=True, slots=True)
class EvaluateVariantsStep:
    target: str
    parameters: dict[str, tuple[JSONValue, ...]]
    views: tuple[VisualView, ...] = ("front",)
    render_passes: tuple[RenderPass, ...] = ("silhouette",)
    width: int = 640
    height: int = 480
    projection: Literal["orthographic", "perspective"] = "orthographic"
    weights: dict[str, float] | None = None


ScenarioStep: TypeAlias = (
    ResetStep
    | PerformStep
    | WaitEventStep
    | AssertStateStep
    | CaptureStep
    | ClickStep
    | WaitFramesStep
    | WaitSecondsStep
    | CaptureViewsStep
    | InspectGeometryStep
    | AssertGeometryStep
    | CompareVisualStep
    | EvaluateVariantsStep
)


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    project_path: Path
    source_path: Path
    steps: tuple[ScenarioStep, ...]
    process_isolation: Literal["single_session", "per_variant"] = "single_session"


def _mapping(value: object, context: str) -> dict[str, Any]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ConfigurationError(f"{context} must be a mapping")
    return cast(dict[str, Any], value)


def _number(value: object, context: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigurationError(f"{context} must be a number")
    return float(value)


def _json_value(value: object, context: str) -> JSONValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_json_value(item, context) for item in value]
    if isinstance(value, dict) and all(isinstance(key, str) for key in value):
        return {
            key: _json_value(item, context) for key, item in cast(dict[str, object], value).items()
        }
    raise ConfigurationError(f"{context} must contain only JSON-compatible values")


def _parse_assertion(data: dict[str, Any]) -> AssertStateStep:
    pointer = data.get("path", data.get("pointer"))
    if not isinstance(pointer, str):
        raise ConfigurationError("assert_state.path must be a JSON Pointer string")
    operators = [name for name in ("equals", "exists", "contains") if name in data]
    if len(operators) != 1:
        raise ConfigurationError("assert_state requires exactly one assertion operator")
    operator = operators[0]
    expected = _json_value(data[operator], f"assert_state.{operator}")
    if operator == "exists" and not isinstance(expected, bool):
        raise ConfigurationError("assert_state.exists must be a boolean")
    return AssertStateStep(StateAssertion(pointer, operator, expected))


_VIEWS = {"front", "back", "left", "right", "top", "gameplay"}
_RENDER_PASSES = {"beauty", "silhouette", "depth", "normal", "object_id", "wireframe"}


def _parse_name(value: object, context: str) -> str:
    if not isinstance(value, str) or not value:
        raise ConfigurationError(f"{context} must be a non-empty string")
    return value


def _parse_choice_list(value: object, *, context: str, allowed: set[str]) -> tuple[str, ...]:
    if not isinstance(value, list) or not value or not all(isinstance(item, str) for item in value):
        raise ConfigurationError(f"{context} must be a non-empty list of strings")
    if len(set(value)) != len(value) or any(item not in allowed for item in value):
        raise ConfigurationError(f"{context} contains an unsupported or duplicate value")
    return tuple(value)


def _parse_resolution(data: dict[str, Any], context: str) -> tuple[int, int]:
    resolution = _mapping(data.get("resolution"), f"{context}.resolution")
    width, height = resolution.get("width"), resolution.get("height")
    if (
        isinstance(width, bool)
        or not isinstance(width, int)
        or width < 1
        or isinstance(height, bool)
        or not isinstance(height, int)
        or height < 1
    ):
        raise ConfigurationError(f"{context}.resolution width and height must be positive integers")
    return width, height


def _baseline_path(value: object, source_path: Path) -> Path:
    baseline = _parse_name(value, "compare_visual.baseline")
    requested = Path(baseline)
    root = source_path.parent / "baselines"
    if requested.is_absolute() or ".." in requested.parts:
        raise ConfigurationError("compare_visual.baseline must stay within baselines")
    try:
        resolved_root = root.resolve(strict=True)
        candidate = root / requested
        for parent in (root, *candidate.parents):
            if parent == root.parent:
                break
            if parent.is_symlink():
                raise ConfigurationError("compare_visual.baseline cannot use symlinks")
        if candidate.is_symlink():
            raise ConfigurationError("compare_visual.baseline cannot use symlinks")
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ConfigurationError("compare_visual.baseline must be an existing package") from exc
    if not resolved.is_dir() or resolved.is_symlink():
        raise ConfigurationError("compare_visual.baseline must be an existing package")
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise ConfigurationError("compare_visual.baseline must stay within baselines") from exc
    return resolved


def _parse_step(raw: object, index: int, source_path: Path) -> ScenarioStep:
    step = _mapping(raw, f"step {index}")
    if len(step) != 1:
        raise ConfigurationError(f"step {index} must contain exactly one step type")
    kind, value = next(iter(step.items()))
    data = _mapping(value or {}, f"{kind} step")

    if kind == "reset":
        seed = data.get("seed", 0)
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise ConfigurationError("reset.seed must be an integer")
        return ResetStep(seed)
    if kind == "perform":
        action = data.get("action")
        if not isinstance(action, str) or not action:
            raise ConfigurationError("perform.action must be a non-empty string")
        arguments = _json_value(data.get("arguments", {}), "perform.arguments")
        if not isinstance(arguments, dict):
            raise ConfigurationError("perform.arguments must be a mapping")
        revision = data.get("expected_revision")
        if revision is not None and (isinstance(revision, bool) or not isinstance(revision, int)):
            raise ConfigurationError("perform.expected_revision must be an integer")
        request_id = data.get("request_id")
        if request_id is not None and not isinstance(request_id, str):
            raise ConfigurationError("perform.request_id must be a string")
        return PerformStep(
            action,
            arguments,
            revision,
            request_id,
        )
    if kind == "wait_event":
        event_type = data.get("type")
        if not isinstance(event_type, str) or not event_type:
            raise ConfigurationError("wait_event.type must be a non-empty string")
        timeout_ms = _number(data.get("timeout_ms", 5000), "wait_event.timeout_ms")
        if timeout_ms <= 0:
            raise ConfigurationError("wait_event.timeout_ms must be positive")
        return WaitEventStep(event_type, timeout_ms / 1000)
    if kind == "assert_state":
        return _parse_assertion(data)
    if kind == "capture":
        name = data.get("name")
        if not isinstance(name, str) or not name:
            raise ConfigurationError("capture.name must be a non-empty string")
        return CaptureStep(name)
    if kind == "click":
        button = data.get("button", 1)
        if isinstance(button, bool) or not isinstance(button, int):
            raise ConfigurationError("click.button must be an integer")
        return ClickStep(
            _number(data.get("x"), "click.x"),
            _number(data.get("y"), "click.y"),
            button,
        )
    if kind == "wait_frames":
        count = data.get("count", 1)
        physics = data.get("physics", False)
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise ConfigurationError("wait_frames.count must be a positive integer")
        if not isinstance(physics, bool):
            raise ConfigurationError("wait_frames.physics must be a boolean")
        return WaitFramesStep(count, physics)
    if kind == "wait_seconds":
        seconds = _number(data.get("seconds"), "wait_seconds.seconds")
        if seconds < 0:
            raise ConfigurationError("wait_seconds.seconds cannot be negative")
        return WaitSecondsStep(seconds)
    if kind == "capture_views":
        projection = data.get("projection", "orthographic")
        if projection not in {"orthographic", "perspective"}:
            raise ConfigurationError("capture_views.projection is unsupported")
        width, height = _parse_resolution(data, "capture_views")
        views = cast(
            tuple[VisualView, ...],
            _parse_choice_list(data.get("views"), context="capture_views.views", allowed=_VIEWS),
        )
        render_passes = cast(
            tuple[RenderPass, ...],
            _parse_choice_list(
                data.get("render_passes"),
                context="capture_views.render_passes",
                allowed=_RENDER_PASSES,
            ),
        )
        return CaptureViewsStep(
            _parse_name(data.get("target"), "capture_views.target"),
            views,
            render_passes,
            width,
            height,
            cast(Literal["orthographic", "perspective"], projection),
        )
    if kind == "inspect_geometry":
        return InspectGeometryStep(_parse_name(data.get("target"), "inspect_geometry.target"))
    if kind == "assert_geometry":
        target = _parse_name(data.get("target"), "assert_geometry.target")
        metric = data.get("path", data.get("metric"))
        if not isinstance(metric, str) or not metric or (metric.startswith("/") and ".." in metric):
            raise ConfigurationError("assert_geometry.metric must be a metric or JSON Pointer")
        minimum, maximum = data.get("minimum"), data.get("maximum")
        unavailable = data.get("unavailable")
        if unavailable is not None and not isinstance(unavailable, bool):
            raise ConfigurationError("assert_geometry.unavailable must be a boolean")
        if minimum is None and maximum is None and unavailable is not True:
            raise ConfigurationError("assert_geometry requires minimum or maximum")
        for name, value in (("minimum", minimum), ("maximum", maximum)):
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0
            ):
                raise ConfigurationError(f"assert_geometry.{name} must be a non-negative integer")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ConfigurationError("assert_geometry.minimum cannot exceed maximum")
        return AssertGeometryStep(
            target,
            metric,
            minimum=float(minimum) if minimum is not None else None,
            maximum=float(maximum) if maximum is not None else None,
            unavailable=unavailable,
        )
    if kind == "compare_visual":
        target = _parse_name(data.get("target"), "compare_visual.target")
        view = data.get("view")
        render_pass = data.get("render_pass", "silhouette")
        if view not in _VIEWS or render_pass not in _RENDER_PASSES:
            raise ConfigurationError("compare_visual has unsupported view or render_pass")
        if render_pass != "silhouette":
            raise ConfigurationError("compare_visual currently supports only silhouette metrics")
        minimum_iou = _number(data.get("minimum_iou", 0.995), "compare_visual.minimum_iou")
        maximum_center = _number(
            data.get("maximum_center_distance", 1.0),
            "compare_visual.maximum_center_distance",
        )
        maximum_occupancy = _number(
            data.get("maximum_occupancy_delta", 0.01),
            "compare_visual.maximum_occupancy_delta",
        )
        maximum_contour = _number(
            data.get("maximum_contour_distance", 1.0),
            "compare_visual.maximum_contour_distance",
        )
        maximum_size = data.get("maximum_size_delta", 1)
        if isinstance(maximum_size, bool) or not isinstance(maximum_size, int) or maximum_size < 0:
            raise ConfigurationError("compare_visual.maximum_size_delta must be non-negative")
        if (
            not 0 <= minimum_iou <= 1
            or maximum_center < 0
            or maximum_occupancy < 0
            or maximum_contour < 0
        ):
            raise ConfigurationError("compare_visual thresholds are out of range")
        return CompareVisualStep(
            target,
            cast(VisualView, view),
            cast(RenderPass, render_pass),
            _baseline_path(data.get("baseline"), source_path),
            minimum_iou,
            maximum_center,
            maximum_occupancy,
            maximum_size,
            maximum_contour,
        )
    if kind == "evaluate_variants":
        target = _parse_name(data.get("target"), "evaluate_variants.target")
        raw_parameters = _mapping(data.get("parameters"), "evaluate_variants.parameters")
        parameters: dict[str, tuple[JSONValue, ...]] = {}
        combinations = 1
        for name, raw_values in raw_parameters.items():
            if not isinstance(raw_values, list) or not raw_values:
                raise ConfigurationError(
                    "evaluate_variants parameter values must be non-empty lists"
                )
            values = tuple(
                _json_value(value, f"evaluate_variants.parameters.{name}") for value in raw_values
            )
            parameters[name] = values
            combinations *= len(values)
        if not parameters or combinations > 16:
            raise ConfigurationError("evaluate_variants allows from 1 to 16 variants")
        views = cast(
            tuple[VisualView, ...],
            _parse_choice_list(
                data.get("views", ["front"]),
                context="evaluate_variants.views",
                allowed=_VIEWS,
            ),
        )
        render_passes = cast(
            tuple[RenderPass, ...],
            _parse_choice_list(
                data.get("render_passes", ["silhouette"]),
                context="evaluate_variants.render_passes",
                allowed=_RENDER_PASSES,
            ),
        )
        width, height = _parse_resolution(
            {"resolution": data.get("resolution", {"width": 640, "height": 480})},
            "evaluate_variants",
        )
        if len(views) * len(render_passes) > 8:
            raise ConfigurationError("evaluate_variants allows at most 8 images per variant")
        raw_weights = _mapping(data.get("weights", {"occupancy": 1.0}), "evaluate_variants.weights")
        weights: dict[str, float] = {}
        for name, value in raw_weights.items():
            if name not in {"occupancy", "islands"}:
                raise ConfigurationError("evaluate_variants weight metric is unsupported")
            weight = _number(value, f"evaluate_variants.weights.{name}")
            if weight < 0:
                raise ConfigurationError("evaluate_variants weights must be non-negative")
            weights[name] = weight
        projection = data.get("projection", "orthographic")
        if projection not in {"orthographic", "perspective"}:
            raise ConfigurationError("evaluate_variants.projection is unsupported")
        return EvaluateVariantsStep(
            target,
            parameters,
            views,
            render_passes,
            width,
            height,
            cast(Literal["orthographic", "perspective"], projection),
            weights,
        )
    raise ConfigurationError(f"unsupported step type: {kind}")


def load_scenario(path: Path) -> Scenario:
    source_path = path.resolve()
    try:
        raw = yaml.safe_load(source_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ConfigurationError(f"cannot read scenario {source_path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ConfigurationError(f"invalid YAML in {source_path}: {exc}") from exc

    data = _mapping(raw, "scenario")
    project = data.get("project")
    if not isinstance(project, str) or not project:
        raise ConfigurationError("scenario.project must be a non-empty path")
    raw_steps = data.get("steps")
    if not isinstance(raw_steps, list):
        raise ConfigurationError("scenario.steps must be a list")
    name = data.get("name", source_path.stem)
    if not isinstance(name, str) or not name:
        raise ConfigurationError("scenario.name must be a non-empty string")
    project_path = (source_path.parent / project).resolve()
    process_isolation = data.get("process_isolation", "single_session")
    if process_isolation not in {"single_session", "per_variant"}:
        raise ConfigurationError("process_isolation must be single_session or per_variant")
    return Scenario(
        name=name,
        project_path=project_path,
        source_path=source_path,
        steps=tuple(_parse_step(step, index, source_path) for index, step in enumerate(raw_steps)),
        process_isolation=cast(Literal["single_session", "per_variant"], process_isolation),
    )
