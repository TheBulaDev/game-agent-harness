from __future__ import annotations

from pathlib import Path

import pytest
from game_agent_harness.errors import ConfigurationError
from game_agent_harness.scenario import (
    AssertGeometryStep,
    AssertStateStep,
    CaptureViewsStep,
    CompareVisualStep,
    EvaluateVariantsStep,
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


def test_visual_steps_are_parsed_with_constrained_values(tmp_path: Path) -> None:
    path = tmp_path / "visual.yaml"
    path.write_text(
        """
project: game
steps:
  - capture_views:
      target: model
      views: [front, left]
      render_passes: [beauty, silhouette]
      resolution: {width: 640, height: 480}
  - assert_geometry: {target: model, metric: triangles, maximum: 1000}
""",
        encoding="utf-8",
    )

    scenario = load_scenario(path)

    assert isinstance(scenario.steps[0], CaptureViewsStep)
    assert isinstance(scenario.steps[1], AssertGeometryStep)


def test_v2_gameplay_and_per_variant_isolation_are_parsed(tmp_path: Path) -> None:
    path = tmp_path / "visual-v2.yaml"
    path.write_text(
        """
project: game
process_isolation: per_variant
steps:
  - capture_views:
      {target: model, views: [gameplay], projection: perspective,
       render_passes: [beauty], resolution: {width: 8, height: 8}}
  - assert_geometry: {target: model, path: /metrics/collision, unavailable: true}
""",
        encoding="utf-8",
    )
    scenario = load_scenario(path)
    assert scenario.process_isolation == "per_variant"
    assert scenario.steps[0].projection == "perspective"
    assert scenario.steps[1].metric == "/metrics/collision"


def test_visual_steps_reject_invalid_render_pass_and_resolution(tmp_path: Path) -> None:
    path = tmp_path / "invalid.yaml"
    path.write_text(
        """
project: game
steps:
  - capture_views:
      target: model
      views: [front]
      render_passes: [arbitrary_shader]
      resolution: {width: 0, height: 480}
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="resolution"):
        load_scenario(path)


def test_compare_visual_resolves_only_regular_baseline_packages(tmp_path: Path) -> None:
    baselines = tmp_path / "baselines"
    baselines.mkdir()
    (baselines / "front").mkdir()
    path = tmp_path / "visual.yaml"
    path.write_text(
        """
project: game
steps:
  - compare_visual: {target: model, view: front, baseline: front}
""",
        encoding="utf-8",
    )

    scenario = load_scenario(path)

    assert isinstance(scenario.steps[0], CompareVisualStep)
    assert scenario.steps[0].baseline == (baselines / "front")


def test_compare_visual_parses_all_silhouette_thresholds(tmp_path: Path) -> None:
    baselines = tmp_path / "baselines"
    baselines.mkdir()
    (baselines / "fixture").mkdir()
    path = tmp_path / "visual.yaml"
    path.write_text(
        """
project: game
steps:
  - compare_visual:
      target: model
      view: front
      baseline: fixture
      minimum_iou: 0.9
      maximum_center_distance: 3
      maximum_occupancy_delta: 0.2
      maximum_size_delta: 4
      maximum_contour_distance: 2.5
""",
        encoding="utf-8",
    )

    scenario = load_scenario(path)

    assert isinstance(scenario.steps[0], CompareVisualStep)
    assert scenario.steps[0].maximum_occupancy_delta == 0.2
    assert scenario.steps[0].maximum_size_delta == 4
    assert scenario.steps[0].maximum_contour_distance == 2.5


def test_compare_visual_rejects_traversal_and_variants_enforce_limit(tmp_path: Path) -> None:
    (tmp_path / "baselines").mkdir()
    path = tmp_path / "invalid.yaml"
    path.write_text(
        """
project: game
steps:
  - compare_visual: {target: model, view: front, baseline: ../outside.png}
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="baselines"):
        load_scenario(path)

    variants = tmp_path / "variants.yaml"
    variants.write_text(
        """
project: game
steps:
  - evaluate_variants:
      target: model
      parameters: {width: [1, 2], height: [3, 4]}
""",
        encoding="utf-8",
    )
    scenario = load_scenario(variants)
    assert isinstance(scenario.steps[0], EvaluateVariantsStep)
