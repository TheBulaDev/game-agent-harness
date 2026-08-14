from __future__ import annotations

from io import BytesIO

import pytest
from game_agent_harness.errors import ConfigurationError
from game_agent_harness.visual_analysis import (
    compare_depth_histograms,
    compare_silhouettes,
    depth_histogram,
    pass_oracle,
)

Image = pytest.importorskip("PIL.Image")


def _png(mode: str, pixels: list[int], size: tuple[int, int] = (4, 4)) -> bytes:
    image = Image.new(mode, size)
    image.putdata(pixels)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def test_silhouette_comparison_reports_shape_and_contour_changes() -> None:
    baseline = _png("L", [0, 0, 0, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 0, 0, 0])
    actual = _png("L", [0, 0, 0, 0, 0, 0, 255, 255, 0, 0, 255, 255, 0, 0, 0, 0])

    diff = compare_silhouettes(baseline, actual)

    assert 0 < diff.iou < 1
    assert diff.width_delta == 0
    assert diff.height_delta == 0
    assert diff.contour_mean_distance > 0
    assert diff.contour_max_distance == 1


def test_depth_histogram_requires_16_bit_depth() -> None:
    depth = _png("I;16", [0] * 8 + [65535] * 8)

    histogram = depth_histogram(depth, bins=2)

    assert histogram == (0.5, 0.5)
    assert compare_depth_histograms(depth, depth) == 0
    with pytest.raises(ConfigurationError, match="16-bit"):
        depth_histogram(_png("L", [0] * 16))


def test_diagnostic_pass_oracles_reject_invalid_object_id() -> None:
    object_id = _png("RGB", [(15, 50, 80)] * 16)
    wireframe = _png("RGB", [(1, 1, 1)] * 16)

    assert pass_oracle(object_id, "object_id")["status"] == "available"
    assert pass_oracle(wireframe, "wireframe")["edge_pixels"] == 16
    mixed = _png("RGB", [(0, 0, 0)] * 8 + [(15, 50, 80)] * 4 + [(16, 50, 80)] * 4)
    with pytest.raises(ConfigurationError, match="exactly one"):
        pass_oracle(mixed, "object_id")
    assert pass_oracle(_png("L", [0] * 16), "depth")["status"] == "unavailable"
