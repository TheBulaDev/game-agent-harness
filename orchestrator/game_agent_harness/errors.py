from __future__ import annotations

from typing import Any


class HarnessError(Exception):
    """Base class for process, transport, contract, and configuration failures."""

    exit_code = 2


class ConfigurationError(HarnessError):
    """The scenario or command configuration is invalid."""


class ContractError(HarnessError):
    """The game returned data that violates the agent contract."""


class TransportError(HarnessError):
    """The Godot process or its automation transport failed."""


class ScenarioFailure(Exception):
    """A valid scenario ran but an assertion or domain action failed."""

    exit_code = 1

    def __init__(
        self,
        message: str,
        *,
        expected: Any = None,
        actual: Any = None,
    ) -> None:
        super().__init__(message)
        self.expected = expected
        self.actual = actual


class EventTimeoutError(ScenarioFailure):
    """A requested domain event was not observed before its deadline."""


def exit_code_for(error: BaseException) -> int:
    """Map known failures to the CLI contract without hiding their concrete type."""
    if isinstance(error, ScenarioFailure):
        return ScenarioFailure.exit_code
    return HarnessError.exit_code
