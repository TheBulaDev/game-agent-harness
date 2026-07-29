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


ScenarioStep: TypeAlias = (
    ResetStep
    | PerformStep
    | WaitEventStep
    | AssertStateStep
    | CaptureStep
    | ClickStep
    | WaitFramesStep
    | WaitSecondsStep
)


@dataclass(frozen=True, slots=True)
class Scenario:
    name: str
    project_path: Path
    source_path: Path
    steps: tuple[ScenarioStep, ...]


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


def _parse_step(raw: object, index: int) -> ScenarioStep:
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
    return Scenario(
        name=name,
        project_path=project_path,
        source_path=source_path,
        steps=tuple(_parse_step(step, index) for index, step in enumerate(raw_steps)),
    )
