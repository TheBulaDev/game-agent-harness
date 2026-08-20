from __future__ import annotations

import base64
import binascii
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Protocol, cast
from uuid import uuid4

from .errors import ContractError, EventTimeoutError, TransportError
from .protocol import validate_contract
from .types import JSONObject, JSONValue

PROTOCOL_VERSION = "0.1.0"
AGENT_NODE_PATH = "/root/GameAgent"
MAX_VISUAL_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VISUAL_CAPTURE_BYTES = 40 * 1024 * 1024
MAX_VISUAL_IMAGES = 30
MAX_VISUAL_IMAGE_BASE64_BYTES = ((MAX_VISUAL_IMAGE_BYTES + 2) // 3) * 4
VISUAL_COMMAND_TIMEOUT_SECONDS = 30.0


@dataclass(frozen=True, slots=True)
class VisualImage:
    key: str
    view: str
    render_pass: str
    width: int
    height: int
    png: bytes
    projection: str


@dataclass(frozen=True, slots=True)
class VisualCapture:
    images: tuple[VisualImage, ...]
    renderer: JSONObject


class GodotTransport(Protocol):
    def wait_for_node(self, path: str, timeout: float = 5.0) -> None: ...

    def call(self, path: str, method: str, args: list[object] | None = None) -> Any: ...

    def click(self, x: float, y: float, button: int = 1) -> None: ...

    def wait_process_frames(self, count: int = 1) -> None: ...

    def wait_physics_frames(self, count: int = 1) -> None: ...

    def wait_seconds(self, seconds: float) -> None: ...

    def screenshot(self, save_path: str = "") -> str: ...

    def close(self) -> None: ...

    @property
    def collected_logs(self) -> list[object]: ...


def _object(value: object, context: str) -> JSONObject:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ContractError(f"{context} must be a JSON object")
    return cast(JSONObject, value)


def _normalize_logs(entries: Iterable[object]) -> list[dict[str, object]]:
    normalized: list[dict[str, object]] = []
    for entry in entries:
        if isinstance(entry, Mapping):
            normalized.append({str(key): value for key, value in entry.items()})
            continue
        normalized.append(
            {
                "level": str(getattr(entry, "level", "")),
                "message": str(getattr(entry, "message", entry)),
                "function": str(getattr(entry, "function", "")),
                "file": str(getattr(entry, "file", "")),
                "line": int(getattr(entry, "line", 0)),
            }
        )
    return normalized


class GameAgentSession:
    def __init__(
        self,
        project_path: Path,
        *,
        godot_path: str | None = None,
        launch_timeout: float = 10.0,
        node_timeout: float = 10.0,
        poll_interval: float = 0.05,
        godot_log_path: Path | None = None,
        transport: GodotTransport | None = None,
        visual_probe_mode: bool = False,
    ) -> None:
        self.project_path = project_path
        self.godot_path = godot_path
        self.launch_timeout = launch_timeout
        self.node_timeout = node_timeout
        self.poll_interval = poll_interval
        self.godot_log_path = godot_log_path
        self._transport = transport
        self._owns_transport = transport is None
        self._manifest: JSONObject | None = None
        self._last_state: JSONObject | None = None
        self._collected_logs: list[dict[str, object]] = []
        self.visual_probe_mode = visual_probe_mode

    @property
    def transport(self) -> GodotTransport:
        if self._transport is None:
            raise TransportError("session has not been started")
        return self._transport

    @property
    def last_state(self) -> JSONObject | None:
        return self._last_state

    @property
    def visual_targets(self) -> Mapping[str, JSONObject]:
        visual_probe = self._manifest_value("visual_probe")
        if not isinstance(visual_probe, dict):
            return {}
        targets = visual_probe.get("targets")
        if not isinstance(targets, dict):
            return {}
        return {
            name: target
            for name, target in targets.items()
            if isinstance(name, str) and isinstance(target, dict)
        }

    @property
    def collected_logs(self) -> list[dict[str, object]]:
        if self._transport is None:
            return self._collected_logs
        return _normalize_logs(self._transport.collected_logs)

    def start(self) -> GameAgentSession:
        try:
            if self._transport is None:
                from godot_e2e import GodotE2E

                extra_args: list[str] = []
                if self.godot_log_path is not None:
                    extra_args.extend(("--log-file", str(self.godot_log_path.resolve())))
                if self.godot_path is None:
                    launched = self._launch_godot(GodotE2E, extra_args)
                else:
                    launched = self._launch_godot(GodotE2E, extra_args, godot_path=self.godot_path)
                self._transport = cast(GodotTransport, launched)
                if self.visual_probe_mode:
                    self._set_visual_command_timeout(launched)
            self.transport.wait_for_node(AGENT_NODE_PATH, timeout=self.node_timeout)
            manifest = _object(
                self.transport.call(AGENT_NODE_PATH, "agent_get_manifest"),
                "agent manifest",
            )
            version = manifest.get("protocol_version")
            if version != PROTOCOL_VERSION:
                raise ContractError(
                    f"unsupported protocol version {version!r}; expected {PROTOCOL_VERSION!r}"
                )
            validate_contract("manifest", manifest)
            self._manifest = manifest
            if self.visual_probe_mode:
                # The persistent SubViewport joins the scene during _ready().
                # Let Godot render it once before the first synchronous capture.
                self.transport.wait_process_frames(2)
            return self
        except ContractError:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise TransportError(f"failed to start Godot session: {exc}") from exc

    def _launch_godot(
        self,
        launcher: Any,
        extra_args: list[str],
        *,
        godot_path: str | None = None,
    ) -> Any:
        """Launch Godot with a run-confined writable user directory when logging artifacts."""
        original_home = os.environ.get("HOME")
        original_visual_probe = os.environ.get("GAME_AGENT_VISUAL_PROBE")
        if self.godot_log_path is not None:
            user_home = self.godot_log_path.parent / "godot-home"
            user_home.mkdir(parents=True, exist_ok=True)
            os.environ["HOME"] = str(user_home)
        if self.visual_probe_mode:
            os.environ["GAME_AGENT_VISUAL_PROBE"] = "1"
        try:
            options: dict[str, object] = {
                "port": 0,
                "timeout": self.launch_timeout,
                "extra_args": extra_args,
                "log_verbosity": "info",
            }
            if godot_path is not None:
                options["godot_path"] = godot_path
            return launcher.launch(str(self.project_path), **options)
        finally:
            if original_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = original_home
            if original_visual_probe is None:
                os.environ.pop("GAME_AGENT_VISUAL_PROBE", None)
            else:
                os.environ["GAME_AGENT_VISUAL_PROBE"] = original_visual_probe

    @staticmethod
    def _set_visual_command_timeout(transport: object) -> None:
        """godot-e2e retains its two-second connect timeout for command reads."""
        client = getattr(transport, "_client", None)
        socket = getattr(client, "_sock", None)
        if socket is None or not hasattr(socket, "settimeout"):
            raise TransportError(
                "VisualProbe transport does not support command timeout configuration"
            )
        socket.settimeout(VISUAL_COMMAND_TIMEOUT_SECONDS)

    def close(self) -> None:
        if self._transport is None:
            return
        try:
            self._collected_logs = _normalize_logs(self._transport.collected_logs)
            self._transport.close()
        finally:
            self._transport = None

    @property
    def is_connected(self) -> bool:
        """Whether cleanup can still be sent to the running Godot agent."""
        return self._transport is not None

    def cleanup_visual_probe(self) -> None:
        """Release adapter-owned visual state before terminating a live session."""
        if self._transport is None:
            return
        try:
            self.transport.call(AGENT_NODE_PATH, "agent_cleanup_visual_probe")
        except Exception as exc:
            raise TransportError(f"agent_cleanup_visual_probe failed: {exc}") from exc

    def __enter__(self) -> GameAgentSession:
        return self.start()

    def __exit__(self, *_args: object) -> None:
        self.close()

    def _call_object(self, method: str, args: list[object] | None = None) -> JSONObject:
        try:
            return _object(self.transport.call(AGENT_NODE_PATH, method, args), method)
        except ContractError:
            raise
        except Exception as exc:
            raise TransportError(f"{method} failed: {exc}") from exc

    def reset(self, *, seed: int = 0) -> JSONObject:
        response = self._call_object("agent_reset", [{"seed": seed}])
        if response.get("ok") is not True:
            raise ContractError(f"agent_reset failed: {response.get('error')!r}")
        state = _object(response.get("state"), "agent_reset.state")
        validate_contract("state", state)
        self._last_state = state
        return response

    def get_state(self) -> JSONObject:
        state = self._call_object("agent_get_state")
        validate_contract("state", state)
        self._last_state = state
        return state

    def list_actions(self) -> JSONObject:
        return self._call_object("agent_list_actions")

    def perform_action(
        self,
        action: str,
        arguments: JSONObject,
        *,
        expected_revision: int | None = None,
        request_id: str | None = None,
    ) -> JSONObject:
        if expected_revision is None:
            state = self._last_state or self.get_state()
            revision = state.get("revision")
            if isinstance(revision, bool) or not isinstance(revision, int):
                raise ContractError("state.revision must be an integer")
            expected_revision = revision
        request: JSONObject = {
            "request_id": request_id or str(uuid4()),
            "expected_revision": expected_revision,
            "action": action,
            "arguments": arguments,
        }
        response = self._call_object("agent_perform_action", [request])
        self._update_state_from_response(response)
        return response

    def get_events(self, after_sequence: int) -> list[JSONObject]:
        response = self._call_object("agent_get_events", [after_sequence])
        raw_events = response.get("events")
        if not isinstance(raw_events, list):
            raise ContractError("agent_get_events.events must be a list")
        events = [_object(event, "event") for event in raw_events]
        for event in events:
            validate_contract("event", event)
        return events

    def wait_for_event(
        self,
        event_type: str,
        *,
        after_sequence: int,
        timeout: float,
    ) -> JSONObject:
        deadline = monotonic() + timeout
        cursor = after_sequence
        while monotonic() < deadline:
            events = self.get_events(cursor)
            for event in events:
                sequence = event.get("sequence")
                if isinstance(sequence, int) and not isinstance(sequence, bool):
                    cursor = max(cursor, sequence)
                if event.get("type") == event_type:
                    return event
            sleep(self.poll_interval)
        raise EventTimeoutError(f"timed out waiting {timeout:.3f}s for event {event_type!r}")

    def capture(self, path: Path) -> Path:
        try:
            saved_path = self.transport.screenshot(str(path))
        except Exception as exc:
            raise TransportError(f"screenshot failed: {exc}") from exc
        result = Path(saved_path) if saved_path else path
        if not result.exists():
            raise TransportError(f"screenshot was not created: {result}")
        return result

    def capture_visual(
        self,
        *,
        target: str,
        views: tuple[str, ...],
        render_passes: tuple[str, ...],
        width: int,
        height: int,
        projection: str = "orthographic",
    ) -> VisualCapture:
        return self._capture_visual(
            target=target,
            views=views,
            render_passes=render_passes,
            width=width,
            height=height,
            projection=projection,
        )

    def _capture_visual(
        self,
        *,
        target: str,
        views: tuple[str, ...],
        render_passes: tuple[str, ...],
        width: int,
        height: int,
        projection: str,
    ) -> VisualCapture:
        self._require_visual_target(target)
        self._validate_capture_target(target, views, render_passes, width, height, projection)
        request: JSONObject = {
            "target": target,
            "views": list(views),
            "render_passes": list(render_passes),
            "resolution": {"width": width, "height": height},
            "projection": projection,
        }
        validate_contract("visual-probe", request)
        prepared = self._call_object("agent_prepare_visual_capture", [request])
        validate_contract("visual-probe", prepared)
        if prepared.get("ok") is not True:
            self._raise_visual_error(prepared, "agent_prepare_visual_capture")
        if prepared.get("count") != len(views) * len(render_passes):
            raise ContractError("visual capture prepare count does not match the request")
        expected_pairs = {(view, render_pass) for view in views for render_pass in render_passes}
        raw_images: list[object] = []
        renderer: JSONObject | None = None
        for _ in expected_pairs:
            self.wait_frames(2)
            response = self._call_object("agent_read_visual_capture")
            if response.get("ok") is not True:
                self._raise_visual_error(response, "agent_read_visual_capture")
            validate_contract("visual-probe", response)
            image_batch = response.get("images")
            if not isinstance(image_batch, list) or len(image_batch) != 1:
                raise ContractError("visual capture read must contain exactly one image")
            raw_images.extend(image_batch)
            current_renderer = _object(
                response.get("renderer"), "agent_read_visual_capture.renderer"
            )
            if renderer is not None and renderer != current_renderer:
                raise ContractError("visual capture renderer changed during capture")
            renderer = current_renderer
        if renderer is None:
            raise ContractError("visual capture did not provide renderer metadata")
        if len(raw_images) != len(expected_pairs) or len(raw_images) > MAX_VISUAL_IMAGES:
            raise ContractError("visual capture must contain exactly the requested images")
        images: list[VisualImage] = []
        total_size = 0
        actual_pairs: set[tuple[str, str]] = set()
        for raw_image in raw_images:
            image = _object(raw_image, "agent_capture_visual image")
            image_width, image_height = image.get("width"), image.get("height")
            if (
                isinstance(image_width, bool)
                or not isinstance(image_width, int)
                or isinstance(image_height, bool)
                or not isinstance(image_height, int)
            ):
                raise ContractError("visual image dimensions must be integers")
            if (image_width, image_height) != (width, height):
                raise ContractError("visual image dimensions do not match the request")
            view = _string(image.get("view"), "visual image.view")
            render_pass = _string(image.get("render_pass"), "visual image.render_pass")
            if (view, render_pass) not in expected_pairs or (view, render_pass) in actual_pairs:
                raise ContractError("visual capture contains an unexpected or duplicate image")
            actual_pairs.add((view, render_pass))
            image_projection = image.get("projection", "orthographic")
            if image_projection != projection:
                raise ContractError("visual image projection does not match the request")
            png = self._decode_png(image)
            total_size += len(png)
            if total_size > MAX_VISUAL_CAPTURE_BYTES:
                raise ContractError("visual capture exceeds 40 MB decoded limit")
            images.append(
                VisualImage(
                    key=_string(image.get("key"), "visual image.key"),
                    view=view,
                    render_pass=render_pass,
                    width=image_width,
                    height=image_height,
                    png=png,
                    projection=projection,
                )
            )
        if actual_pairs != expected_pairs:
            raise ContractError("visual capture is missing a requested image")
        return VisualCapture(images=tuple(images), renderer=renderer)

    def inspect_geometry(self, target: str) -> JSONObject:
        self._require_visual_target(target)
        response = self._call_object("agent_inspect_geometry", [{"target": target}])
        if response.get("ok") is not True:
            self._raise_visual_error(response, "agent_inspect_geometry")
        snapshot = _object(
            response.get("geometry_snapshot"),
            "agent_inspect_geometry.geometry_snapshot",
        )
        validate_contract("visual-probe", {"ok": True, "geometry_snapshot": snapshot})
        return snapshot

    def apply_visual_variant(self, target: str, values: JSONObject) -> str:
        self._require_visual_target(target)
        self._validate_variant(target, values)
        response = self._call_object(
            "agent_apply_visual_variant",
            [{"target": target, "values": values}],
        )
        validate_contract("visual-probe", response)
        if response.get("ok") is not True:
            self._raise_visual_error(response, "agent_apply_visual_variant")
        return _string(response.get("token"), "agent_apply_visual_variant.token")

    def restore_visual_variant(self, token: str) -> None:
        response = self._call_object("agent_restore_visual_variant", [{"token": token}])
        validate_contract("visual-probe", response)
        if response.get("ok") is not True:
            self._raise_visual_error(response, "agent_restore_visual_variant")

    def click(self, x: float, y: float, button: int = 1) -> None:
        try:
            self.transport.click(x, y, button)
        except Exception as exc:
            raise TransportError(f"mouse click failed: {exc}") from exc

    def wait_frames(self, count: int, *, physics: bool = False) -> None:
        try:
            if physics:
                self.transport.wait_physics_frames(count)
            else:
                self.transport.wait_process_frames(count)
        except Exception as exc:
            raise TransportError(f"frame wait failed: {exc}") from exc

    def wait_seconds(self, seconds: float) -> None:
        try:
            self.transport.wait_seconds(seconds)
        except Exception as exc:
            raise TransportError(f"time wait failed: {exc}") from exc

    def _update_state_from_response(self, response: Mapping[str, JSONValue]) -> None:
        validate_contract("action-response", response)
        state = response.get("state")
        parsed_state = _object(state, "action response.state")
        validate_contract("state", parsed_state)
        events = response.get("events")
        if isinstance(events, list):
            for event in events:
                validate_contract("event", event)
        self._last_state = parsed_state

    def _manifest_value(self, name: str) -> JSONValue | None:
        if self._manifest is None:
            raise TransportError("session has not been started")
        return self._manifest.get(name)

    def _require_visual_target(self, target: str) -> None:
        if not self.visual_targets:
            raise ContractError("visual_probe_unavailable")
        if target not in self.visual_targets:
            raise ContractError(f"unknown_visual_target: {target}")

    def _validate_capture_target(
        self,
        target: str,
        views: tuple[str, ...],
        render_passes: tuple[str, ...],
        width: int,
        height: int,
        projection: str,
    ) -> None:
        probe = self._manifest_value("visual_probe")
        version = probe.get("version") if isinstance(probe, dict) else None
        definition = self.visual_targets[target]
        supported_views = definition.get("views")
        if version == 1:
            if projection != "orthographic" or not isinstance(supported_views, list):
                raise ContractError("invalid_visual_request: V1 requires orthographic views")
            declared: dict[str, str] = {
                view: "orthographic" for view in supported_views if isinstance(view, str)
            }
        elif version == 2 and isinstance(supported_views, dict):
            declared = {
                name: projection_value
                for name, spec in supported_views.items()
                if isinstance(name, str) and isinstance(spec, dict)
                for projection_value in [spec.get("projection")]
                if isinstance(projection_value, str)
            }
        else:
            raise ContractError("visual_probe_unavailable")
        if not views or len(views) > 6 or any(declared.get(view) != projection for view in views):
            raise ContractError("unsupported_view: view is not declared for requested projection")
        passes = definition.get("render_passes")
        if not isinstance(passes, list) or any(
            render_pass not in passes for render_pass in render_passes
        ):
            raise ContractError("unsupported_render_pass")
        maximum = definition.get("max_resolution")
        max_width = maximum.get("width") if isinstance(maximum, dict) else None
        max_height = maximum.get("height") if isinstance(maximum, dict) else None
        if not isinstance(max_width, int) or not isinstance(max_height, int):
            raise ContractError("invalid_visual_request: resolution exceeds target limit")
        if width > max_width or height > max_height:
            raise ContractError("invalid_visual_request: resolution exceeds target limit")

    def _validate_variant(self, target: str, values: JSONObject) -> None:
        definition = self.visual_targets[target].get("variants")
        if not isinstance(definition, dict):
            raise ContractError("invalid_visual_variant: target has no variant registry")
        for name, value in values.items():
            rule = definition.get(name)
            if not isinstance(rule, dict):
                raise ContractError(f"invalid_visual_variant: {name}")
            value_type = rule.get("type")
            if value_type == "boolean":
                valid = isinstance(value, bool)
            elif value_type == "integer":
                valid = isinstance(value, int) and not isinstance(value, bool)
            else:
                valid = isinstance(value, (int, float)) and not isinstance(value, bool)
            if not valid:
                raise ContractError(f"invalid_visual_variant: {name} has wrong type")
            minimum, maximum = rule.get("minimum"), rule.get("maximum")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if isinstance(minimum, (int, float)) and value < minimum:
                    raise ContractError(f"invalid_visual_variant: {name} is below minimum")
                if isinstance(maximum, (int, float)) and value > maximum:
                    raise ContractError(f"invalid_visual_variant: {name} exceeds maximum")

    @staticmethod
    def _raise_visual_error(response: JSONObject, context: str) -> None:
        error = _object(response.get("error"), f"{context}.error")
        code = _string(error.get("code"), f"{context}.error.code")
        message = _string(error.get("message"), f"{context}.error.message")
        raise ContractError(f"{code}: {message}")

    @staticmethod
    def _decode_png(image: JSONObject) -> bytes:
        encoded = _string(image.get("png_base64"), "visual image.png_base64")
        if len(encoded) > MAX_VISUAL_IMAGE_BASE64_BYTES:
            raise ContractError("visual image exceeds 10 MB encoded limit")
        try:
            png = base64.b64decode(encoded, validate=True)
        except binascii.Error as exc:
            raise ContractError("visual image.png_base64 is not valid base64") from exc
        if len(png) > MAX_VISUAL_IMAGE_BYTES:
            raise ContractError("visual image exceeds 10 MB decoded limit")
        if not png.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ContractError("visual image is not a PNG")
        return png


def _string(value: object, context: str) -> str:
    if not isinstance(value, str):
        raise ContractError(f"{context} must be a string")
    return value
