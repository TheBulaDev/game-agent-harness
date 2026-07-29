from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import Any, cast

from jsonschema import ValidationError
from jsonschema.validators import validator_for

from .errors import ContractError


@cache
def _schema(name: str) -> dict[str, Any]:
    resource = files("game_agent_harness.schemas").joinpath(f"{name}.schema.json")
    value = json.loads(resource.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RuntimeError(f"bundled {name} schema is not an object")
    return value


def validate_contract(name: str, value: object) -> None:
    schema = _schema(name)
    validator_class = validator_for(schema)
    validator_class.check_schema(schema)
    try:
        validator_class(schema).validate(cast(Any, value))
    except ValidationError as exc:
        location = "/" + "/".join(str(part) for part in exc.absolute_path)
        raise ContractError(f"invalid {name} at {location}: {exc.message}") from exc
