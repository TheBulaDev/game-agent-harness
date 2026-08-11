from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol, cast

from mcp.server import MCPServer

from .runner import RunResult, ScenarioRunner
from .scenario import Scenario, load_scenario

MAX_SOAK_RUNS = 100


class _ScenarioRunnerLike(Protocol):
    def run(self, scenario: Scenario) -> RunResult: ...


RunnerFactory = Callable[[Path], _ScenarioRunnerLike]


def _default_runner_factory(artifact_dir: Path) -> _ScenarioRunnerLike:
    return ScenarioRunner(artifact_dir=artifact_dir)


class MCPFacade:
    """Workspace-confined operations published by the MCP transport."""

    def __init__(
        self,
        workspace_root: Path,
        *,
        runner_factory: RunnerFactory = _default_runner_factory,
    ) -> None:
        root = workspace_root.resolve()
        if not root.is_dir():
            raise ValueError(f"workspace root is not a directory: {workspace_root}")
        self._workspace_root = root
        self._scenario_root = self._resolve_within_workspace(root / "scenarios")
        self._artifact_root = self._resolve_within_workspace(root / "artifacts")
        self._runner = runner_factory(self._artifact_root)

    def list_scenarios(self) -> dict[str, object]:
        scenarios = [
            str(path.relative_to(self._scenario_root)) for path in self._allowed_scenario_paths()
        ]
        return {"scenarios": scenarios}

    def run_scenario(self, scenario: str) -> dict[str, object]:
        loaded = self._load_allowed_scenario(scenario)
        return self._run_result(self._runner.run(loaded))

    def soak_scenario(
        self,
        scenario: str,
        runs: int,
        minimum_pass_rate: float = 0.99,
    ) -> dict[str, object]:
        if isinstance(runs, bool) or not 1 <= runs <= MAX_SOAK_RUNS:
            raise ValueError(f"runs must be between 1 and {MAX_SOAK_RUNS}")
        if not 0.0 <= minimum_pass_rate <= 1.0:
            raise ValueError("minimum_pass_rate must be between 0 and 1")

        loaded = self._load_allowed_scenario(scenario)
        run_results: list[dict[str, object]] = []
        passed = 0
        overall_result = "passed"
        for _ in range(runs):
            result = self._run_result(self._runner.run(loaded))
            run_results.append(result)
            if result["result"] == "passed":
                passed += 1
            elif result["result"] == "error":
                overall_result = "error"
                break

        completed = len(run_results)
        pass_rate = passed / completed
        if overall_result != "error" and pass_rate < minimum_pass_rate:
            overall_result = "failed"
        exit_code = 0 if overall_result == "passed" else 2 if overall_result == "error" else 1
        return {
            "result": overall_result,
            "exit_code": exit_code,
            "artifact_dir": [result["artifact_dir"] for result in run_results],
            "report": {
                "scenario": loaded.name,
                "requested_runs": runs,
                "completed_runs": completed,
                "passed_runs": passed,
                "pass_rate": pass_rate,
                "minimum_pass_rate": minimum_pass_rate,
            },
        }

    def read_report(self, artifact_dir: str) -> dict[str, object]:
        directory = self._resolve_artifact_dir(artifact_dir)
        report_path = directory / "report.json"
        try:
            value = json.loads(report_path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ValueError(f"cannot read report for artifact directory: {artifact_dir}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid report for artifact directory: {artifact_dir}") from exc
        if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
            raise ValueError(f"invalid report for artifact directory: {artifact_dir}")
        report = cast(dict[str, Any], value)
        result = report.get("result")
        if not isinstance(result, str):
            raise ValueError(f"invalid report result for artifact directory: {artifact_dir}")
        exit_code = 0 if result == "passed" else 1 if result == "failed" else 2
        return {
            "result": result,
            "exit_code": exit_code,
            "artifact_dir": str(directory.relative_to(self._workspace_root)),
            "report": report,
        }

    def _load_allowed_scenario(self, scenario: str) -> Scenario:
        requested = Path(scenario)
        if requested.is_absolute():
            raise ValueError("scenario must be relative to the scenarios directory")
        path = (self._scenario_root / requested).resolve()
        if path not in self._allowed_scenario_paths():
            raise ValueError(f"scenario is not allowed: {scenario}")
        loaded = load_scenario(path)
        self._require_within_workspace(loaded.project_path, label="scenario project")
        return loaded

    def _allowed_scenario_paths(self) -> tuple[Path, ...]:
        if not self._scenario_root.is_dir():
            return ()
        paths: set[Path] = set()
        for pattern in ("*.yaml", "*.yml"):
            for candidate in self._scenario_root.rglob(pattern):
                resolved = candidate.resolve()
                if candidate.is_file() and self._is_within(resolved, self._scenario_root):
                    paths.add(resolved)
        return tuple(sorted(paths))

    def _run_result(self, result: RunResult) -> dict[str, object]:
        artifact_dir = result.artifact_store.root.resolve()
        self._require_within(artifact_dir, self._artifact_root, label="artifact directory")
        return {
            "result": result.report.result,
            "exit_code": result.exit_code,
            "artifact_dir": str(artifact_dir.relative_to(self._workspace_root)),
            "report": result.report.to_dict(),
        }

    def _resolve_artifact_dir(self, artifact_dir: str) -> Path:
        requested = Path(artifact_dir)
        if requested.is_absolute():
            raise ValueError("artifact_dir must be relative to the workspace")
        directory = (self._workspace_root / requested).resolve()
        self._require_within(directory, self._artifact_root, label="artifact directory")
        if directory.parent != self._artifact_root:
            raise ValueError("artifact_dir must identify a direct child of the artifacts directory")
        return directory

    def _resolve_within_workspace(self, path: Path) -> Path:
        resolved = path.resolve()
        self._require_within_workspace(resolved, label=path.name)
        return resolved

    def _require_within_workspace(self, path: Path, *, label: str) -> None:
        self._require_within(path.resolve(), self._workspace_root, label=label)

    @staticmethod
    def _require_within(path: Path, parent: Path, *, label: str) -> None:
        if not MCPFacade._is_within(path, parent):
            raise ValueError(f"{label} must stay inside {parent}")

    @staticmethod
    def _is_within(path: Path, parent: Path) -> bool:
        try:
            path.relative_to(parent)
        except ValueError:
            return False
        return True


def create_mcp_server(
    workspace_root: Path,
    *,
    runner_factory: RunnerFactory = _default_runner_factory,
) -> MCPServer[None]:
    facade = MCPFacade(workspace_root, runner_factory=runner_factory)
    mcp: MCPServer[None] = MCPServer(
        name="game-agent-harness",
        description="Workspace-confined MCP facade for deterministic game scenarios.",
    )

    @mcp.tool(structured_output=True)
    def list_scenarios() -> dict[str, object]:
        """List scenario files allowed within this workspace."""
        return facade.list_scenarios()

    @mcp.tool(structured_output=True)
    def run_scenario(scenario: str) -> dict[str, object]:
        """Run one allowlisted scenario path relative to the scenarios directory."""
        return facade.run_scenario(scenario)

    @mcp.tool(structured_output=True)
    def soak_scenario(
        scenario: str,
        runs: int,
        minimum_pass_rate: float = 0.99,
    ) -> dict[str, object]:
        """Repeat an allowlisted scenario within the server's hard run limit."""
        return facade.soak_scenario(scenario, runs, minimum_pass_rate)

    @mcp.tool(structured_output=True)
    def read_report(artifact_dir: str) -> dict[str, object]:
        """Read report.json from one direct child of the workspace artifacts directory."""
        return facade.read_report(artifact_dir)

    return mcp


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="game-agent-harness-mcp")
    parser.add_argument("--workspace-root", required=True, type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> None:
    args = _parser().parse_args(argv)
    mcp = create_mcp_server(args.workspace_root)
    mcp.run()


if __name__ == "__main__":
    main()
