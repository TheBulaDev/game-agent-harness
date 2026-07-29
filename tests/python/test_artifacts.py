from __future__ import annotations

import json
from pathlib import Path

from game_agent_harness.artifacts import ArtifactStore
from game_agent_harness.reporting import RunReport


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
