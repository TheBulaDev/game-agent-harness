from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

from .artifacts import ArtifactStore
from .assertions import assert_state
from .errors import HarnessError, ScenarioFailure
from .reporting import RunReport
from .scenario import (
    AssertStateStep,
    CaptureStep,
    ClickStep,
    PerformStep,
    ResetStep,
    Scenario,
    WaitEventStep,
    WaitFramesStep,
    WaitSecondsStep,
)
from .session import GameAgentSession
from .types import JSONObject

SessionFactory = Callable[[Path], GameAgentSession]


@dataclass(slots=True)
class RunResult:
    report: RunReport
    artifact_store: ArtifactStore

    @property
    def exit_code(self) -> int:
        if self.report.result == "passed":
            return 0
        return 1 if self.report.result == "failed" else 2


class ScenarioRunner:
    def __init__(
        self,
        *,
        artifact_dir: Path = Path("artifacts"),
        godot_path: str | None = None,
        session_factory: SessionFactory | None = None,
    ) -> None:
        self.artifact_dir = artifact_dir
        self.godot_path = godot_path
        self.session_factory = session_factory

    def _session(self, project_path: Path, godot_log_path: Path) -> GameAgentSession:
        if self.session_factory is not None:
            return self.session_factory(project_path)
        return GameAgentSession(
            project_path,
            godot_path=self.godot_path,
            godot_log_path=godot_log_path,
        )

    def run(self, scenario: Scenario) -> RunResult:
        store = ArtifactStore.create(self.artifact_dir, scenario.name, scenario.source_path)
        started = monotonic()
        failed_step: int | None = None
        last_state: JSONObject | None = None
        session = self._session(scenario.project_path, store.godot_log_path)
        result = "passed"
        error: str | None = None
        expected: object = None
        actual: object = None
        logs: list[dict[str, object]] = []
        event_cursor = 0
        try:
            with session:
                for index, step in enumerate(scenario.steps):
                    failed_step = index
                    if isinstance(step, ResetStep):
                        store.record_command({"step": "reset", "seed": step.seed})
                        response = session.reset(seed=step.seed)
                        self._record_response(store, response)
                    elif isinstance(step, PerformStep):
                        command: dict[str, object] = {
                            "step": "perform",
                            "action": step.action,
                            "arguments": step.arguments,
                        }
                        if step.expected_revision is not None:
                            command["expected_revision"] = step.expected_revision
                        store.record_command(command)
                        response = session.perform_action(
                            step.action,
                            step.arguments,
                            expected_revision=step.expected_revision,
                            request_id=step.request_id,
                        )
                        self._record_response(store, response)
                        if response["ok"] is not True:
                            raise ScenarioFailure(
                                f"action {step.action!r} failed: {response.get('error')!r}",
                                expected={"ok": True},
                                actual=response,
                            )
                    elif isinstance(step, WaitEventStep):
                        store.record_command(
                            {
                                "step": "wait_event",
                                "type": step.event_type,
                                "timeout_ms": round(step.timeout_seconds * 1000),
                            }
                        )
                        event = session.wait_for_event(
                            step.event_type,
                            after_sequence=event_cursor,
                            timeout=step.timeout_seconds,
                        )
                        store.record_event(event)
                        sequence = event.get("sequence")
                        if isinstance(sequence, int) and not isinstance(sequence, bool):
                            event_cursor = sequence
                    elif isinstance(step, AssertStateStep):
                        store.record_command(
                            {
                                "step": "assert_state",
                                "path": step.assertion.pointer,
                                step.assertion.operator: step.assertion.expected,
                            }
                        )
                        last_state = session.get_state()
                        store.record_state(last_state)
                        assert_state(last_state, step.assertion)
                    elif isinstance(step, CaptureStep):
                        path = store.screenshot_path(step.name)
                        store.record_command({"step": "capture", "name": step.name})
                        session.capture(path)
                    elif isinstance(step, ClickStep):
                        store.record_command(
                            {
                                "step": "click",
                                "x": step.x,
                                "y": step.y,
                                "button": step.button,
                            }
                        )
                        session.click(step.x, step.y, step.button)
                    elif isinstance(step, WaitFramesStep):
                        store.record_command(
                            {
                                "step": "wait_frames",
                                "count": step.count,
                                "physics": step.physics,
                            }
                        )
                        session.wait_frames(step.count, physics=step.physics)
                    elif isinstance(step, WaitSecondsStep):
                        store.record_command({"step": "wait_seconds", "seconds": step.seconds})
                        session.wait_seconds(step.seconds)
                    last_state = session.last_state or last_state
                failed_step = None
                logs = session.collected_logs
        except ScenarioFailure as exc:
            result = "failed"
            error = str(exc)
            expected = exc.expected
            actual = exc.actual
            logs = session.collected_logs
        except HarnessError as exc:
            result = "error"
            error = str(exc)
            logs = session.collected_logs
        except Exception as exc:
            result = "error"
            error = f"{type(exc).__name__}: {exc}"
            logs = session.collected_logs

        report = RunReport(
            scenario=scenario.name,
            result=result,
            duration_seconds=monotonic() - started,
            artifact_dir=str(store.root),
            failed_step=failed_step,
            error=error,
            expected=expected,
            actual=actual,
            last_state=last_state,
        )
        store.finalize(report, godot_logs=logs)
        return RunResult(report, store)

    @staticmethod
    def _record_response(store: ArtifactStore, response: JSONObject) -> None:
        state = response.get("state")
        if isinstance(state, dict):
            store.record_state(state)
        events = response.get("events")
        if isinstance(events, list):
            for event in events:
                if isinstance(event, dict):
                    store.record_event(event)
