from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import asdict, dataclass
from itertools import product
from pathlib import Path
from time import monotonic
from typing import cast

from .artifacts import ArtifactStore
from .assertions import assert_state
from .baseline import BaselinePackage
from .errors import HarnessError, ScenarioFailure
from .geometry import assert_geometry
from .reporting import RunReport
from .scenario import (
    AssertGeometryStep,
    AssertStateStep,
    CaptureStep,
    CaptureViewsStep,
    ClickStep,
    CompareVisualStep,
    EvaluateVariantsStep,
    InspectGeometryStep,
    PerformStep,
    ResetStep,
    Scenario,
    WaitEventStep,
    WaitFramesStep,
    WaitSecondsStep,
)
from .session import GameAgentSession
from .types import JSONObject
from .visual_analysis import compare_silhouettes, pass_oracle, silhouette_metrics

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

    def _session(
        self,
        project_path: Path,
        godot_log_path: Path,
        *,
        visual_probe_mode: bool,
    ) -> GameAgentSession:
        if self.session_factory is not None:
            return self.session_factory(project_path)
        return GameAgentSession(
            project_path,
            godot_path=self.godot_path,
            godot_log_path=godot_log_path,
            visual_probe_mode=visual_probe_mode,
        )

    def run(self, scenario: Scenario) -> RunResult:
        store = ArtifactStore.create(self.artifact_dir, scenario.name, scenario.source_path)
        started = monotonic()
        failed_step: int | None = None
        last_state: JSONObject | None = None
        visual_steps = (
            CaptureViewsStep,
            InspectGeometryStep,
            AssertGeometryStep,
            CompareVisualStep,
            EvaluateVariantsStep,
        )
        session: GameAgentSession | None = None
        reset_seeds: list[int] = []
        result = "passed"
        error: str | None = None
        expected: object = None
        actual: object = None
        logs: list[dict[str, object]] = []
        visual_metrics: list[dict[str, object]] = []
        visual_diffs: list[dict[str, object]] = []
        variants: list[dict[str, object]] = []
        visual_captures: dict[str, tuple[JSONObject, int, int]] = {}
        geometry_snapshots: dict[str, JSONObject] = {}
        event_cursor = 0

        def primary_session() -> GameAgentSession:
            nonlocal session
            if session is None:
                session = self._session(
                    scenario.project_path,
                    store.godot_log_path,
                    visual_probe_mode=any(
                        isinstance(step, visual_steps) for step in scenario.steps
                    ),
                ).start()
                self._validate_visual_steps(scenario, session)
            return session

        def close_variant_session(variant_session: GameAgentSession) -> None:
            try:
                if variant_session.is_connected:
                    with suppress(HarnessError):
                        variant_session.cleanup_visual_probe()
            finally:
                logs.extend(variant_session.collected_logs)
                variant_session.close()

        try:
            for index, step in enumerate(scenario.steps):
                failed_step = index
                if isinstance(step, ResetStep):
                    store.record_command({"step": "reset", "seed": step.seed})
                    if scenario.process_isolation == "per_variant":
                        reset_seeds.append(step.seed)
                    else:
                        response = primary_session().reset(seed=step.seed)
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
                    response = primary_session().perform_action(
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
                    event = primary_session().wait_for_event(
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
                    last_state = primary_session().get_state()
                    store.record_state(last_state)
                    assert_state(last_state, step.assertion)
                elif isinstance(step, CaptureStep):
                    path = store.screenshot_path(step.name)
                    store.record_command({"step": "capture", "name": step.name})
                    primary_session().capture(path)
                elif isinstance(step, CaptureViewsStep):
                    store.record_command(
                        {
                            "step": "capture_views",
                            "target": step.target,
                            "views": list(step.views),
                            "render_passes": list(step.render_passes),
                            "resolution": {"width": step.width, "height": step.height},
                            "projection": step.projection,
                        }
                    )
                    capture = primary_session().capture_visual(
                        target=step.target,
                        views=step.views,
                        render_passes=step.render_passes,
                        width=step.width,
                        height=step.height,
                        projection=step.projection,
                    )
                    visual_captures[step.target] = (capture.renderer, step.width, step.height)
                    for image in capture.images:
                        store.write_visual_artifact_png(
                            target=step.target,
                            view=image.view,
                            render_pass=image.render_pass,
                            png=image.png,
                        )
                        if image.render_pass not in {"beauty", "silhouette"}:
                            visual_metrics.append(
                                {
                                    "target": step.target,
                                    "view": image.view,
                                    "render_pass": image.render_pass,
                                    **pass_oracle(image.png, image.render_pass),
                                }
                            )
                elif isinstance(step, InspectGeometryStep):
                    store.record_command({"step": "inspect_geometry", "target": step.target})
                    snapshot = primary_session().inspect_geometry(step.target)
                    geometry_snapshots[step.target] = snapshot
                    store.write_json("geometry", {"targets": geometry_snapshots})
                elif isinstance(step, AssertGeometryStep):
                    store.record_command(
                        {
                            "step": "assert_geometry",
                            "target": step.target,
                            "metric": step.metric,
                            "minimum": step.minimum,
                            "maximum": step.maximum,
                            "unavailable": step.unavailable,
                        }
                    )
                    snapshot = primary_session().inspect_geometry(step.target)
                    if step.unavailable:
                        geometry_metrics = snapshot.get("metrics")
                        group = step.metric.removeprefix("/").split("/")[1:2]
                        metric_group = (
                            geometry_metrics.get(group[0])
                            if isinstance(geometry_metrics, dict) and group
                            else None
                        )
                        actual_status = (
                            metric_group.get("status") if isinstance(metric_group, dict) else None
                        )
                        if actual_status != "unavailable":
                            raise ScenarioFailure(
                                "geometry metric is expected to be unavailable",
                                expected="unavailable",
                                actual=actual_status,
                            )
                    else:
                        assert_geometry(
                            snapshot,
                            metric=step.metric,
                            minimum=step.minimum,
                            maximum=step.maximum,
                        )
                elif isinstance(step, CompareVisualStep):
                    store.record_command(
                        {
                            "step": "compare_visual",
                            "target": step.target,
                            "view": step.view,
                            "render_pass": step.render_pass,
                            "baseline": str(step.baseline.relative_to(scenario.source_path.parent)),
                        }
                    )
                    actual_path = store.visual_artifact_path(
                        target=step.target,
                        view=step.view,
                        render_pass=step.render_pass,
                    )
                    if not actual_path.is_file():
                        raise HarnessError(
                            "visual image is missing for comparison: "
                            f"{step.view}-{step.render_pass}"
                        )
                    renderer, width, height = visual_captures.get(step.target, ({}, 0, 0))
                    baseline = BaselinePackage.load(step.baseline)
                    baseline.validate_capture(
                        renderer,
                        width=width,
                        height=height,
                        image_key=f"{step.target}:{step.view}:{step.render_pass}",
                    )
                    diff = compare_silhouettes(
                        baseline.image(
                            target=step.target,
                            view=step.view,
                            render_pass=step.render_pass,
                        ),
                        actual_path.read_bytes(),
                    )
                    record = {
                        "target": step.target,
                        "view": step.view,
                        "render_pass": step.render_pass,
                        "iou": diff.iou,
                        "occupancy_delta": diff.occupancy_delta,
                        "center_distance": diff.center_distance,
                        "width_delta": diff.width_delta,
                        "height_delta": diff.height_delta,
                        "contour_mean_distance": diff.contour_mean_distance,
                        "contour_max_distance": diff.contour_max_distance,
                        "minimum_iou": step.minimum_iou,
                        "maximum_center_distance": step.maximum_center_distance,
                        "maximum_occupancy_delta": step.maximum_occupancy_delta,
                        "maximum_size_delta": step.maximum_size_delta,
                        "maximum_contour_distance": step.maximum_contour_distance,
                    }
                    visual_diffs.append(record)
                    visual_metrics.append(
                        {
                            "target": step.target,
                            "view": step.view,
                            "render_pass": step.render_pass,
                            **asdict(silhouette_metrics(actual_path.read_bytes())),
                        }
                    )
                    if (
                        diff.iou < step.minimum_iou
                        or diff.center_distance > step.maximum_center_distance
                        or abs(diff.occupancy_delta) > step.maximum_occupancy_delta
                        or max(abs(diff.width_delta), abs(diff.height_delta))
                        > step.maximum_size_delta
                        or diff.contour_max_distance > step.maximum_contour_distance
                    ):
                        raise ScenarioFailure(
                            "visual comparison threshold exceeded",
                            expected={
                                "minimum_iou": step.minimum_iou,
                                "maximum_center_distance": step.maximum_center_distance,
                                "maximum_occupancy_delta": step.maximum_occupancy_delta,
                                "maximum_size_delta": step.maximum_size_delta,
                                "maximum_contour_distance": step.maximum_contour_distance,
                            },
                            actual=record,
                        )
                elif isinstance(step, EvaluateVariantsStep):
                    for values in product(*step.parameters.values()):
                        variant = dict(zip(step.parameters, values, strict=True))
                        isolated = scenario.process_isolation == "per_variant"
                        variant_session = (
                            self._session(
                                scenario.project_path,
                                store.godot_log_path,
                                visual_probe_mode=True,
                            )
                            if isolated
                            else primary_session()
                        )
                        token: str | None = None
                        try:
                            if isolated:
                                variant_session.start()
                                self._validate_visual_steps(scenario, variant_session)
                                for seed in reset_seeds:
                                    variant_session.reset(seed=seed)
                            token = variant_session.apply_visual_variant(step.target, variant)
                            variant_id = "-".join(
                                f"{name}={value}" for name, value in sorted(variant.items())
                            )
                            capture = variant_session.capture_visual(
                                target=step.target,
                                views=step.views,
                                render_passes=step.render_passes,
                                width=step.width,
                                height=step.height,
                                projection=step.projection,
                            )
                            score = 0.0
                            metric_records: list[dict[str, object]] = []
                            for image in capture.images:
                                store.write_visual_artifact_png(
                                    target=step.target,
                                    view=image.view,
                                    render_pass=image.render_pass,
                                    variant_id=variant_id,
                                    png=image.png,
                                )
                                if image.render_pass == "silhouette":
                                    stats = silhouette_metrics(image.png)
                                    score += stats.occupancy * (step.weights or {}).get(
                                        "occupancy", 0.0
                                    )
                                    score -= stats.islands * (step.weights or {}).get(
                                        "islands", 0.0
                                    )
                                    metric_records.append(asdict(stats))
                            variants.append(
                                {
                                    "target": step.target,
                                    "id": variant_id,
                                    "values": variant,
                                    "score": score,
                                    "metrics": metric_records,
                                }
                            )
                        finally:
                            if token is not None and variant_session.is_connected:
                                try:
                                    variant_session.restore_visual_variant(token)
                                finally:
                                    if isolated:
                                        close_variant_session(variant_session)
                            elif isolated:
                                close_variant_session(variant_session)
                    variants.sort(key=lambda item: (-float(str(item["score"])), str(item["id"])))
                elif isinstance(step, ClickStep):
                    store.record_command(
                        {
                            "step": "click",
                            "x": step.x,
                            "y": step.y,
                            "button": step.button,
                        }
                    )
                    primary_session().click(step.x, step.y, step.button)
                elif isinstance(step, WaitFramesStep):
                    store.record_command(
                        {
                            "step": "wait_frames",
                            "count": step.count,
                            "physics": step.physics,
                        }
                    )
                    primary_session().wait_frames(step.count, physics=step.physics)
                elif isinstance(step, WaitSecondsStep):
                    store.record_command({"step": "wait_seconds", "seconds": step.seconds})
                    primary_session().wait_seconds(step.seconds)
                if session is not None:
                    last_state = session.last_state or last_state
            failed_step = None
        except ScenarioFailure as exc:
            result = "failed"
            error = str(exc)
            expected = exc.expected
            actual = exc.actual
        except HarnessError as exc:
            result = "error"
            error = str(exc)
        except Exception as exc:
            result = "error"
            error = f"{type(exc).__name__}: {exc}"
        finally:
            if session is not None:
                try:
                    if session.is_connected:
                        session.cleanup_visual_probe()
                except HarnessError:
                    pass
                finally:
                    logs.extend(session.collected_logs)
                    session.close()

        if visual_metrics:
            store.write_json("visual-metrics", {"metrics": visual_metrics})
        if visual_diffs:
            store.write_json("visual-diff", {"diffs": visual_diffs})
        if visual_metrics or visual_diffs or variants:
            try:
                store.write_contact_sheet()
            except RuntimeError as exc:
                if result == "passed":
                    result = "error"
                    error = str(exc)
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
            visual_metrics=visual_metrics or None,
            visual_diffs=visual_diffs or None,
            variants=variants or None,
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

    @staticmethod
    def _validate_visual_steps(scenario: Scenario, session: GameAgentSession) -> None:
        for step in scenario.steps:
            target = (
                step.target
                if isinstance(
                    step,
                    (
                        CaptureViewsStep,
                        InspectGeometryStep,
                        AssertGeometryStep,
                        CompareVisualStep,
                        EvaluateVariantsStep,
                    ),
                )
                else None
            )
            if target is None:
                continue
            target_manifest = session.visual_targets.get(target)
            if target_manifest is None:
                if not session.visual_targets:
                    raise HarnessError("visual_probe_unavailable")
                raise HarnessError(f"unknown_visual_target: {target}")
            if not isinstance(step, CaptureViewsStep):
                continue
            allowed_views = target_manifest.get("views")
            allowed_passes = target_manifest.get("render_passes")
            max_resolution = target_manifest.get("max_resolution")
            if isinstance(allowed_views, list):
                views_valid = step.projection == "orthographic" and all(
                    view in allowed_views for view in step.views
                )
            elif isinstance(allowed_views, dict):
                views_valid = all(
                    isinstance(allowed_views.get(view), dict)
                    and cast(JSONObject, allowed_views[view]).get("projection") == step.projection
                    for view in step.views
                )
            else:
                views_valid = False
            if not views_valid:
                raise HarnessError("unsupported_view")
            if not isinstance(allowed_passes, list) or any(
                render_pass not in allowed_passes for render_pass in step.render_passes
            ):
                raise HarnessError("unsupported_render_pass")
            if not isinstance(max_resolution, dict):
                raise HarnessError("visual_probe_unavailable")
            max_width, max_height = max_resolution.get("width"), max_resolution.get("height")
            if (
                not isinstance(max_width, int)
                or not isinstance(max_height, int)
                or step.width > max_width
                or step.height > max_height
            ):
                raise HarnessError("visual capture resolution exceeds manifest limit")
