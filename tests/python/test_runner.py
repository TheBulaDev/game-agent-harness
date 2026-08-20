from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pytest
from game_agent_harness.errors import TransportError
from game_agent_harness.runner import ScenarioRunner
from game_agent_harness.scenario import EvaluateVariantsStep, ResetStep, Scenario
from game_agent_harness.session import VisualCapture, VisualImage
from PIL import Image


def png() -> bytes:
    image = Image.new("L", (1, 1), 255)
    encoded = BytesIO()
    image.save(encoded, format="PNG")
    return encoded.getvalue()


class FakeVisualSession:
    def __init__(self, failure: str | None = None) -> None:
        self.failure = failure
        self.started = False
        self.closed = False
        self.cleaned = False
        self.resets: list[int] = []
        self.applied: list[dict[str, object]] = []
        self.restored: list[str] = []
        self._connected = True
        self.last_state = None
        self.collected_logs: list[dict[str, object]] = []
        self.visual_targets = {"worker": {"views": ["front"], "render_passes": ["silhouette"]}}

    @property
    def is_connected(self) -> bool:
        return self._connected

    def start(self) -> FakeVisualSession:
        self.started = True
        return self

    def close(self) -> None:
        self.closed = True
        self._connected = False

    def cleanup_visual_probe(self) -> None:
        self.cleaned = True

    def reset(self, *, seed: int) -> dict[str, object]:
        self.resets.append(seed)
        return {"ok": True, "state": {"revision": 0}, "events": []}

    def apply_visual_variant(self, _target: str, values: dict[str, object]) -> str:
        if self.failure == "apply":
            raise TransportError("apply failed")
        self.applied.append(values)
        return "restore-token"

    def capture_visual(self, **_kwargs: object) -> VisualCapture:
        if self.failure == "capture":
            raise TransportError("capture failed")
        if self.failure == "disconnect":
            self._connected = False
            raise TransportError("connection lost")
        return VisualCapture(
            images=(
                VisualImage(
                    key="front-silhouette",
                    view="front",
                    render_pass="silhouette",
                    width=1,
                    height=1,
                    png=png(),
                    projection="orthographic",
                ),
            ),
            renderer={},
        )

    def restore_visual_variant(self, token: str) -> None:
        self.restored.append(token)


def scenario(tmp_path: Path, *, isolation: str = "per_variant", steps: int = 1) -> Scenario:
    source = tmp_path / "scenario.yaml"
    source.write_text("steps: []\n", encoding="utf-8")
    evaluate = EvaluateVariantsStep(
        target="worker",
        parameters={"helmet_scale": (0.9, 1.1)},
        views=("front",),
        render_passes=("silhouette",),
        width=1,
        height=1,
    )
    return Scenario(
        name="per-variant",
        project_path=tmp_path,
        source_path=source,
        steps=(ResetStep(seed=0),) + (evaluate,) * steps,
        process_isolation=isolation,  # type: ignore[arg-type]
    )


def test_per_variant_uses_one_fresh_session_per_variant_and_per_step(tmp_path: Path) -> None:
    sessions: list[FakeVisualSession] = []
    runner = ScenarioRunner(
        artifact_dir=tmp_path / "artifacts",
        session_factory=lambda _project: sessions.append(FakeVisualSession()) or sessions[-1],
    )

    result = runner.run(scenario(tmp_path, steps=2))

    assert result.report.result == "passed"
    assert len(sessions) == 4
    assert all(item.started and item.closed and item.cleaned for item in sessions)
    assert all(item.resets == [0] for item in sessions)
    assert all(item.restored == ["restore-token"] for item in sessions)
    assert result.artifact_store.report_markdown_path.is_file()
    assert len(result.report.variants or []) == 4


@pytest.mark.parametrize("failure", ["apply", "capture", "disconnect"])
def test_per_variant_failure_closes_session_and_writes_error_report(
    tmp_path: Path, failure: str
) -> None:
    sessions: list[FakeVisualSession] = []
    runner = ScenarioRunner(
        artifact_dir=tmp_path / "artifacts",
        session_factory=lambda _project: (
            sessions.append(FakeVisualSession(failure)) or sessions[-1]
        ),
    )

    result = runner.run(scenario(tmp_path))

    assert result.report.result == "error"
    assert result.artifact_store.report_markdown_path.is_file()
    assert sessions and all(item.closed for item in sessions)
    if failure != "disconnect":
        assert sessions[0].cleaned


def test_single_session_keeps_the_default_lifecycle(tmp_path: Path) -> None:
    sessions: list[FakeVisualSession] = []
    runner = ScenarioRunner(
        artifact_dir=tmp_path / "artifacts",
        session_factory=lambda _project: sessions.append(FakeVisualSession()) or sessions[-1],
    )

    result = runner.run(scenario(tmp_path, isolation="single_session", steps=2))

    assert result.report.result == "passed"
    assert len(sessions) == 1
    assert len(sessions[0].applied) == 4
    assert sessions[0].closed
