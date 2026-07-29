from __future__ import annotations

import re
from typing import Final, cast

from .errors import ScenarioFailure
from .scenario import StateAssertion
from .types import JSONValue

_MISSING: Final = object()


def resolve_json_pointer(document: JSONValue, pointer: str) -> JSONValue:
    if pointer == "":
        return document
    if not pointer.startswith("/"):
        raise ValueError(f"invalid JSON Pointer: {pointer!r}")

    current: JSONValue = document
    for raw_token in pointer[1:].split("/"):
        if re.search(r"~(?:[^01]|$)", raw_token):
            raise ValueError(f"invalid JSON Pointer escape in {raw_token!r}")
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise KeyError(token)
            current = current[token]
        elif isinstance(current, list):
            if not token.isdecimal():
                raise KeyError(token)
            try:
                current = current[int(token)]
            except IndexError as exc:
                raise KeyError(token) from exc
        else:
            raise KeyError(token)
    return current


def _contains(actual: JSONValue, expected: JSONValue) -> bool:
    if isinstance(actual, list):
        if isinstance(expected, dict):
            return any(
                isinstance(item, dict)
                and all(item.get(key, _MISSING) == value for key, value in expected.items())
                for item in actual
            )
        return expected in actual
    if isinstance(actual, dict):
        if isinstance(expected, dict):
            return all(actual.get(key, _MISSING) == value for key, value in expected.items())
        return isinstance(expected, str) and expected in actual
    if isinstance(actual, str):
        return isinstance(expected, str) and expected in actual
    return False


def assert_state(state: JSONValue, assertion: StateAssertion) -> None:
    try:
        actual: JSONValue | object = resolve_json_pointer(state, assertion.pointer)
        exists = True
    except (KeyError, ValueError):
        actual = _MISSING
        exists = False

    if assertion.operator == "exists":
        passed = exists is assertion.expected
        reported_actual: JSONValue = exists
    elif assertion.operator == "equals":
        passed = exists and actual == assertion.expected
        reported_actual = cast(JSONValue, actual) if actual is not _MISSING else None
    else:
        passed = exists and _contains(cast(JSONValue, actual), assertion.expected)
        reported_actual = cast(JSONValue, actual) if actual is not _MISSING else None

    if not passed:
        raise ScenarioFailure(
            f"state assertion failed at {assertion.pointer}: "
            f"{assertion.operator} {assertion.expected!r}, got {reported_actual!r}",
            expected=assertion.expected,
            actual=reported_actual,
        )
