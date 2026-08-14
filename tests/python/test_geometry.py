from __future__ import annotations

import pytest
from game_agent_harness.errors import ScenarioFailure
from game_agent_harness.geometry import assert_geometry


def test_geometry_thresholds_pass_and_fail() -> None:
    result = assert_geometry(
        {"triangles": 12}, metric="triangles", minimum=10, maximum=20
    )

    assert result.actual == 12
    with pytest.raises(ScenarioFailure, match="exceeds maximum"):
        assert_geometry({"triangles": 21}, metric="triangles", minimum=None, maximum=20)
