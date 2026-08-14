from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

from game_agent_harness.artifacts import ArtifactStore
from game_agent_harness.reporting import RunReport
from PIL import Image


def test_artifact_store_writes_jsonl_and_report(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text("project: game\nsteps: []\n", encoding="utf-8")
    store = ArtifactStore.create(tmp_path / "artifacts", "smoke", scenario)
    store.record_command({"action": "reset"})
    store.record_event({"sequence": 1, "type": "reset"})
    store.record_state({"revision": 0})
    report = RunReport(
        scenario="smoke",
        result="passed",
        duration_seconds=0.1,
        artifact_dir=str(store.root),
        last_state={"revision": 0},
    )

    store.finalize(report, godot_logs=[{"level": "info", "message": "ready"}])

    assert json.loads(store.commands_path.read_text(encoding="utf-8"))["action"] == "reset"
    assert json.loads(store.report_json_path.read_text(encoding="utf-8"))["result"] == "passed"
    assert "passed" in store.report_markdown_path.read_text(encoding="utf-8")
    assert "ready" in store.godot_log_path.read_text(encoding="utf-8")


def test_capture_path_blocks_directory_traversal(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text("steps: []\n", encoding="utf-8")
    store = ArtifactStore.create(tmp_path / "artifacts", "smoke", scenario)

    assert store.screenshot_path("../../outside.png").parent == store.screenshots_dir


def test_visual_artifacts_are_confined_and_written_atomically(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text("steps: []\n", encoding="utf-8")
    store = ArtifactStore.create(tmp_path / "artifacts", "smoke", scenario)

    path = store.write_visual_png("../../front-silhouette", b"png")
    metadata = store.write_json("geometry", {"triangles": 12})

    assert path.parent == store.visual_dir
    assert path.read_bytes() == b"png"
    assert json.loads(metadata.read_text(encoding="utf-8")) == {"triangles": 12}


def test_visual_artifact_paths_keep_targets_and_variants_separate(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text("steps: []\n", encoding="utf-8")
    store = ArtifactStore.create(tmp_path / "artifacts", "smoke", scenario)

    first = store.write_visual_artifact_png(
        target="first target",
        view="front",
        render_pass="silhouette",
        png=b"first",
    )
    second = store.write_visual_artifact_png(
        target="second target",
        view="front",
        render_pass="silhouette",
        variant_id="variant 1",
        png=b"second",
    )

    assert first.read_bytes() == b"first"
    assert second.read_bytes() == b"second"
    assert first != second
    assert first.relative_to(store.visual_dir).parts == (
        "targets",
        "first-target",
        "front-silhouette.png",
    )
    assert second.relative_to(store.visual_dir).parts == (
        "targets",
        "second-target",
        "variants",
        "variant-1",
        "front-silhouette.png",
    )


def test_contact_sheet_contains_target_scoped_images(tmp_path: Path) -> None:
    scenario = tmp_path / "scenario.yaml"
    scenario.write_text("steps: []\n", encoding="utf-8")
    store = ArtifactStore.create(tmp_path / "artifacts", "smoke", scenario)
    image = Image.new("RGB", (4, 3), "red")
    encoded = BytesIO()
    image.save(encoded, format="PNG")
    store.write_visual_artifact_png(
        target="model", view="front", render_pass="silhouette", png=encoded.getvalue()
    )

    contact_sheet = store.write_contact_sheet()

    assert contact_sheet == store.visual_dir / "contact-sheet.png"
    with Image.open(contact_sheet) as result:
        assert result.size == (4, 23)
