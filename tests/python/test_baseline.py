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


def test_v2_baseline_binds_gameplay_image_to_projection_and_source(tmp_path: Path) -> None:
    package = _package(tmp_path)
    metadata_path = package / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["image_metadata"] = {
        "model:gameplay:beauty": {
            "projection": "perspective",
            "source": "registered_camera",
        }
    }
    metadata["renderer"] = {"projection": "perspective", "source": "registered_camera"}
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    baseline = BaselinePackage.load(package)
    baseline.validate_capture(
        {"projection": "perspective", "source": "registered_camera"},
        width=32,
        height=32,
        image_key="model:gameplay:beauty",
    )
    with pytest.raises(ConfigurationError, match="source"):
        baseline.validate_capture(
            {"projection": "perspective", "source": "SubViewport"},
            width=32,
            height=32,
            image_key="model:gameplay:beauty",
        )
