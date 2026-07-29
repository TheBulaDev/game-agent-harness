from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from time import monotonic, sleep
from typing import Any, Protocol, cast
from uuid import uuid4

from .errors import ContractError, EventTimeoutError, TransportError
from .protocol import validate_contract
from .types import JSONObject, JSONValue

PROTOCOL_VERSION = "0.1.0"
AGENT_NODE_PATH = "/root/GameAgent"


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

    @property
    def transport(self) -> GodotTransport:
        if self._transport is None:
            raise TransportError("session has not been started")
        return self._transport

    @property
    def last_state(self) -> JSONObject | None:
        return self._last_state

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
                    launched = GodotE2E.launch(
                        str(self.project_path),
                        port=0,
                        timeout=self.launch_timeout,
                        extra_args=extra_args,
                        log_verbosity="info",
                    )
                else:
                    launched = GodotE2E.launch(
                        str(self.project_path),
                        godot_path=self.godot_path,
                        port=0,
                        timeout=self.launch_timeout,
                        extra_args=extra_args,
                        log_verbosity="info",
                    )
                self._transport = cast(GodotTransport, launched)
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
            return self
        except ContractError:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise TransportError(f"failed to start Godot session: {exc}") from exc

    def close(self) -> None:
        if self._transport is None:
            return
        try:
            self._collected_logs = _normalize_logs(self._transport.collected_logs)
            self._transport.close()
        finally:
            self._transport = None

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
