from __future__ import annotations

from pathlib import Path

import pytest
from game_agent_harness.errors import ConfigurationError
from game_agent_harness.scenario import (
    AssertStateStep,
    PerformStep,
    ResetStep,
    load_scenario,
)


def test_load_scenario_parses_typed_steps(tmp_path: Path) -> None:
    path = tmp_path / "smoke.yaml"
    path.write_text(
        """
name: smoke
project: ../game
steps:
  - reset:
      seed: 42
  - perform:
      action: move_unit
      arguments: {unit_id: blue_1, target: [1, 2]}
  - assert_state:
      path: /revision
      equals: 1
""",
        encoding="utf-8",
    )

    scenario = load_scenario(path)

    assert scenario.name == "smoke"
    assert scenario.project_path == (tmp_path / "../game").resolve()
    assert isinstance(scenario.steps[0], ResetStep)
    assert isinstance(scenario.steps[1], PerformStep)
    assert isinstance(scenario.steps[2], AssertStateStep)


def test_load_scenario_rejects_unknown_step(tmp_path: Path) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text("project: game\nsteps:\n  - teleport: {}\n", encoding="utf-8")

    with pytest.raises(ConfigurationError, match="unsupported step"):
        load_scenario(path)


def test_assertion_requires_exactly_one_operator(tmp_path: Path) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(
        """
project: game
steps:
  - assert_state:
      pointer: /phase
      equals: blue_turn
      exists: true
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="exactly one"):
        load_scenario(path)
