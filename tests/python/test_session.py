from __future__ import annotations

import base64
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from game_agent_harness.errors import ContractError, EventTimeoutError
from game_agent_harness.session import GameAgentSession


class FakeTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, list[object] | None]] = []
        self.closed = False
        self.events: list[dict[str, object]] = []
        self.logs: list[object] = []
        self.state = {
            "session_id": "test",
            "revision": 0,
            "phase": "blue_turn",
            "active_team": "blue",
            "board": {},
            "units": [],
            "result": None,
        }

    def wait_for_node(self, path: str, timeout: float = 5.0) -> None:
        self.waited = (path, timeout)

    def call(self, path: str, method: str, args: list[object] | None = None) -> Any:
        self.calls.append((path, method, args))
        responses: Mapping[str, object] = {
            "agent_get_manifest": {"protocol_version": "0.1.0", "capabilities": []},
            "agent_reset": {
                "ok": True,
                "revision": 0,
                "state": self.state,
                "events": [],
            },
            "agent_get_state": self.state,
            "agent_get_events": {"events": self.events},
        }
        return responses[method]

    def click(self, x: float, y: float, button: int = 1) -> None: ...

    def wait_process_frames(self, count: int = 1) -> None: ...

    def wait_physics_frames(self, count: int = 1) -> None: ...

    def wait_seconds(self, seconds: float) -> None: ...

    def screenshot(self, save_path: str = "") -> str:
        return save_path

    def close(self) -> None:
        self.closed = True

    @property
    def collected_logs(self) -> list[object]:
        return self.logs


class ProtocolMismatchTransport(FakeTransport):
    def call(self, path: str, method: str, args: list[object] | None = None) -> object:
        return {"protocol_version": "9.9.9"}


@dataclass
class FakeLogEntry:
    level: str
    message: str
    function: str = ""
    file: str = ""
    line: int = 0


def test_session_validates_manifest_and_passes_godot_call_args() -> None:
    transport = FakeTransport()
    session = GameAgentSession(Path("project"), transport=transport)

    session.start()
    response = session.reset(seed=17)

    assert response["ok"] is True
    assert transport.waited == ("/root/GameAgent", 10.0)
    assert (
        "/root/GameAgent",
        "agent_reset",
        [{"seed": 17}],
    ) in transport.calls


def test_session_rejects_protocol_mismatch() -> None:
    with pytest.raises(ContractError, match="protocol version"):
        GameAgentSession(Path("project"), transport=ProtocolMismatchTransport()).start()


def test_wait_event_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = FakeTransport()
    session = GameAgentSession(Path("project"), transport=transport, poll_interval=0.0)
    times = iter((0.0, 0.0, 2.0))
    monkeypatch.setattr("game_agent_harness.session.monotonic", lambda: next(times))

    with pytest.raises(EventTimeoutError):
        session.wait_for_event("turn_started", after_sequence=0, timeout=1.0)


def test_session_normalizes_godot_log_entries() -> None:
    transport = FakeTransport()
    transport.logs = [FakeLogEntry("warning", "careful")]
    session = GameAgentSession(Path("project"), transport=transport)

    assert session.collected_logs == [
        {
            "level": "warning",
            "message": "careful",
            "function": "",
            "file": "",
            "line": 0,
        }
    ]


def test_visual_capture_requires_registered_target() -> None:
    transport = FakeTransport()
    session = GameAgentSession(Path("project"), transport=transport)
    session.start()

    with pytest.raises(ContractError, match="visual_probe_unavailable"):
        session.capture_visual(
            target="model",
            views=("front",),
            render_passes=("silhouette",),
            width=8,
            height=8,
        )


def test_visual_capture_validates_base64_png() -> None:
    class VisualTransport(FakeTransport):
        def call(self, path: str, method: str, args: list[object] | None = None) -> Any:
            if method == "agent_get_manifest":
                return {
                    "protocol_version": "0.1.0",
                    "visual_probe": {
                        "version": 1,
                        "targets": {
                            "model": {
                                "views": ["front"],
                                "render_passes": ["silhouette"],
                                "max_resolution": {"width": 8, "height": 8},
                            }
                        },
                    },
                }
            if method == "agent_prepare_visual_capture":
                return {"ok": True, "count": 1}
            if method == "agent_read_visual_capture":
                return {
                    "ok": True,
                    "renderer": {
                        "projection": "orthographic",
                        "source": "SubViewport",
                        "godot_version": "4.6.3",
                        "platform": "test",
                    },
                    "images": [
                        {
                            "key": "front-silhouette",
                            "view": "front",
                            "render_pass": "silhouette",
                            "width": 8,
                            "height": 8,
                            "png_base64": base64.b64encode(b"not a PNG").decode(),
                        }
                    ],
                }
            return super().call(path, method, args)

    session = GameAgentSession(Path("project"), transport=VisualTransport())
    session.start()

    with pytest.raises(ContractError, match="not a PNG"):
        session.capture_visual(
            target="model",
            views=("front",),
            render_passes=("silhouette",),
            width=8,
            height=8,
        )


def test_visual_capture_rejects_missing_or_mismatched_images() -> None:
    class VisualTransport(FakeTransport):
        def call(self, path: str, method: str, args: list[object] | None = None) -> Any:
            if method == "agent_get_manifest":
                return {
                    "protocol_version": "0.1.0",
                    "visual_probe": {
                        "version": 1,
                        "targets": {
                            "model": {
                                "views": ["front", "left"],
                                "render_passes": ["silhouette"],
                                "max_resolution": {"width": 8, "height": 8},
                            }
                        },
                    },
                }
            if method == "agent_prepare_visual_capture":
                return {"ok": True, "count": 2}
            if method == "agent_read_visual_capture":
                return {
                    "ok": True,
                    "renderer": {
                        "projection": "orthographic",
                        "source": "SubViewport",
                        "godot_version": "4.6.3",
                        "platform": "test",
                    },
                    "images": [
                        {
                            "key": "front-silhouette",
                            "view": "front",
                            "render_pass": "silhouette",
                            "width": 8,
                            "height": 8,
                            "png_base64": base64.b64encode(b"\x89PNG\r\n\x1a\n").decode(),
                        }
                    ],
                }
            return super().call(path, method, args)

    session = GameAgentSession(Path("project"), transport=VisualTransport())
    session.start()

    with pytest.raises(ContractError, match="unexpected or duplicate"):
        session.capture_visual(
            target="model",
            views=("front", "left"),
            render_passes=("silhouette",),
            width=8,
            height=8,
        )


def test_v2_gameplay_capture_is_manifest_bound() -> None:
    class V2Transport(FakeTransport):
        def call(self, path: str, method: str, args: list[object] | None = None) -> Any:
            if method == "agent_get_manifest":
                return {
                    "protocol_version": "0.1.0",
                    "visual_probe": {
                        "version": 2,
                        "targets": {
                            "model": {
                                "views": {
                                    "gameplay": {
                                        "projection": "perspective",
                                        "source": "registered_camera",
                                    }
                                },
                                "render_passes": ["beauty"],
                                "max_resolution": {"width": 8, "height": 8},
                            }
                        },
                    },
                }
            return super().call(path, method, args)

    session = GameAgentSession(Path("project"), transport=V2Transport())
    session.start()
    with pytest.raises(ContractError, match="unsupported_view"):
        session.capture_visual(
            target="model", views=("front",), render_passes=("beauty",), width=8, height=8
        )
    with pytest.raises(ContractError, match="unsupported_view"):
        session.capture_visual(
            target="model", views=("gameplay",), render_passes=("beauty",), width=8, height=8
        )
