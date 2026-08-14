from __future__ import annotations

import json
from pathlib import Path

import pytest
from game_agent_harness.baseline import BaselinePackage
from game_agent_harness.errors import ConfigurationError


def _package(root: Path) -> Path:
    package = root / "baseline"
    (package / "images" / "model").mkdir(parents=True)
    (package / "images" / "model" / "front-silhouette.png").write_bytes(b"png")
    (package / "metadata.json").write_text(
        json.dumps(
            {
                "visual_probe_version": 1,
                "godot_version": "4.6",
                "renderer": {"projection": "orthographic"},
                "platform": "linux",
                "width": 32,
                "height": 32,
                "images": {"model:front:silhouette": "images/model/front-silhouette.png"},
            }
        ),
        encoding="utf-8",
    )
    return package


def test_baseline_package_reads_mapped_image_and_validates_capture(tmp_path: Path) -> None:
    baseline = BaselinePackage.load(_package(tmp_path))

    assert baseline.image(target="model", view="front", render_pass="silhouette") == b"png"
    baseline.validate_capture({"projection": "orthographic"}, width=32, height=32)
    with pytest.raises(ConfigurationError, match="renderer"):
        baseline.validate_capture({}, width=32, height=32)


def test_baseline_package_rejects_symlink_image(tmp_path: Path) -> None:
    package = _package(tmp_path)
    image = package / "images" / "model" / "front-silhouette.png"
    image.unlink()
    image.symlink_to(tmp_path / "outside.png")

    baseline = BaselinePackage.load(package)

    with pytest.raises(ConfigurationError, match="unavailable"):
        baseline.image(target="model", view="front", render_pass="silhouette")
