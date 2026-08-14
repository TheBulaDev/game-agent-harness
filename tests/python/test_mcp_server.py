from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from game_agent_harness.mcp_server import MAX_SOAK_RUNS, create_mcp_server
from game_agent_harness.reporting import RunReport
from game_agent_harness.scenario import Scenario
from mcp import Client


@dataclass(slots=True)
class _FakeStore:
    root: Path


@dataclass(slots=True)
class _FakeResult:
    report: RunReport
    artifact_store: _FakeStore

    @property
    def exit_code(self) -> int:
        return 0 if self.report.result == "passed" else 1


class _FakeRunner:
    def __init__(self, artifact_dir: Path) -> None:
        self.artifact_dir = artifact_dir
        self.calls = 0

    def run(self, scenario: Scenario) -> _FakeResult:
        self.calls += 1
        root = self.artifact_dir / f"run-{self.calls}"
        root.mkdir(parents=True)
        report = RunReport(
            scenario=scenario.name,
            result="passed",
            duration_seconds=0.01,
            artifact_dir=str(root),
        )
        (root / "report.json").write_text(json.dumps(report.to_dict()), encoding="utf-8")
        return _FakeResult(report, _FakeStore(root))


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    (tmp_path / "scenarios").mkdir()
    (tmp_path / "game").mkdir()
    (tmp_path / "scenarios" / "smoke.yaml").write_text(
        "name: smoke\nproject: ../game\nsteps: []\n",
        encoding="utf-8",
    )
    return tmp_path


@pytest.mark.anyio
async def test_lists_and_calls_tools_in_process(workspace: Path) -> None:
    runner = _FakeRunner(workspace / "artifacts")
    server = create_mcp_server(workspace, runner_factory=lambda _: runner)

    async with Client(server) as client:
        tools = await client.list_tools()
        listed = await client.call_tool("list_scenarios")
        result = await client.call_tool("run_scenario", {"scenario": "smoke.yaml"})

    assert {tool.name for tool in tools.tools} == {
        "compare_visual_runs",
        "list_visual_artifacts",
        "list_scenarios",
        "read_report",
        "read_visual_artifact",
        "read_visual_report",
        "run_scenario",
        "run_visual_scenario",
        "soak_scenario",
    }
    assert listed.structured_content == {"scenarios": ["smoke.yaml"]}
    assert result.is_error is False
    assert result.structured_content == {
        "result": "passed",
        "exit_code": 0,
        "artifact_dir": "artifacts/run-1",
        "report": {
            "scenario": "smoke",
            "result": "passed",
            "duration_seconds": 0.01,
            "artifact_dir": str(workspace / "artifacts" / "run-1"),
            "failed_step": None,
            "error": None,
            "expected": None,
            "actual": None,
            "last_state": None,
        },
    }


@pytest.mark.anyio
async def test_blocks_scenario_and_report_traversal(workspace: Path) -> None:
    outside = workspace.parent / "outside.yaml"
    outside.write_text("project: game\nsteps: []\n", encoding="utf-8")
    (workspace / "scenarios" / "outside-project.yaml").write_text(
        "project: ../../outside-game\nsteps: []\n",
        encoding="utf-8",
    )
    server = create_mcp_server(workspace, runner_factory=_FakeRunner)

    async with Client(server) as client:
        scenario_result = await client.call_tool(
            "run_scenario",
            {"scenario": "../outside.yaml"},
        )
        project_result = await client.call_tool(
            "run_scenario",
            {"scenario": "outside-project.yaml"},
        )
        report_result = await client.call_tool(
            "read_report",
            {"artifact_dir": "../outside"},
        )

    assert scenario_result.is_error is True
    assert project_result.is_error is True
    assert report_result.is_error is True


@pytest.mark.anyio
async def test_soak_enforces_hard_run_limit(workspace: Path) -> None:
    runner = _FakeRunner(workspace / "artifacts")
    server = create_mcp_server(workspace, runner_factory=lambda _: runner)

    async with Client(server) as client:
        rejected = await client.call_tool(
            "soak_scenario",
            {"scenario": "smoke.yaml", "runs": MAX_SOAK_RUNS + 1},
        )
        accepted = await client.call_tool(
            "soak_scenario",
            {"scenario": "smoke.yaml", "runs": 2},
        )

    assert rejected.is_error is True
    assert runner.calls == 2
    assert accepted.structured_content is not None
    assert accepted.structured_content["result"] == "passed"
    assert accepted.structured_content["exit_code"] == 0
    assert accepted.structured_content["artifact_dir"] == [
        "artifacts/run-1",
        "artifacts/run-2",
    ]
    assert accepted.structured_content["report"]["completed_runs"] == 2


@pytest.mark.anyio
async def test_reads_only_report_from_direct_artifact_directory(workspace: Path) -> None:
    report_dir = workspace / "artifacts" / "known-run"
    report_dir.mkdir(parents=True)
    report = RunReport(
        scenario="smoke",
        result="failed",
        duration_seconds=0.2,
        artifact_dir=str(report_dir),
        error="assertion failed",
    )
    (report_dir / "report.json").write_text(json.dumps(report.to_dict()), encoding="utf-8")
    server = create_mcp_server(workspace, runner_factory=_FakeRunner)

    async with Client(server) as client:
        result = await client.call_tool(
            "read_report",
            {"artifact_dir": "artifacts/known-run"},
        )

    assert result.structured_content is not None
    assert result.structured_content["result"] == "failed"
    assert result.structured_content["exit_code"] == 1
    assert result.structured_content["artifact_dir"] == "artifacts/known-run"
    assert result.structured_content["report"]["error"] == "assertion failed"


@pytest.mark.anyio
async def test_visual_artifacts_are_confined_to_regular_png_files(workspace: Path) -> None:
    artifact_dir = workspace / "artifacts" / "known-run"
    visual_dir = artifact_dir / "visual"
    visual_dir.mkdir(parents=True)
    (visual_dir / "front-silhouette.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    (artifact_dir / "visual-metrics.json").write_text("{}", encoding="utf-8")
    (visual_dir / "linked.png").symlink_to(workspace / "scenarios" / "smoke.yaml")
    server = create_mcp_server(workspace, runner_factory=_FakeRunner)

    async with Client(server) as client:
        listed = await client.call_tool(
            "list_visual_artifacts", {"artifact_dir": "artifacts/known-run"}
        )
        image = await client.call_tool(
            "read_visual_artifact",
            {"artifact_dir": "artifacts/known-run", "path": "front-silhouette.png"},
        )
        traversal = await client.call_tool(
            "read_visual_artifact",
            {"artifact_dir": "artifacts/known-run", "path": "../report.json"},
        )

    assert listed.structured_content == {
        "artifact_dir": "artifacts/known-run",
        "artifacts": ["front-silhouette.png"],
    }
    assert image.content[0].type == "image"
    assert image.content[0].mime_type == "image/png"
    assert traversal.is_error is True


@pytest.mark.anyio
async def test_reads_target_scoped_visual_artifacts_without_following_symlinks(
    workspace: Path,
) -> None:
    artifact_dir = workspace / "artifacts" / "known-run"
    visual_dir = artifact_dir / "visual"
    nested = visual_dir / "targets" / "model" / "variants" / "small"
    nested.mkdir(parents=True)
    (nested / "front-silhouette.png").write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    (visual_dir / "targets" / "linked").symlink_to(
        workspace / "scenarios", target_is_directory=True
    )
    server = create_mcp_server(workspace, runner_factory=_FakeRunner)

    async with Client(server) as client:
        listed = await client.call_tool(
            "list_visual_artifacts", {"artifact_dir": "artifacts/known-run"}
        )
        image = await client.call_tool(
            "read_visual_artifact",
            {
                "artifact_dir": "artifacts/known-run",
                "path": "targets/model/variants/small/front-silhouette.png",
            },
        )
        linked = await client.call_tool(
            "read_visual_artifact",
            {"artifact_dir": "artifacts/known-run", "path": "targets/linked/smoke.yaml"},
        )

    assert listed.structured_content is not None
    assert listed.structured_content["artifacts"] == [
        "targets/model/variants/small/front-silhouette.png"
    ]
    assert image.is_error is False
    assert linked.is_error is True
